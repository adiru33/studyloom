import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  BookOpen, Bookmark, ClipboardCopy, Plus,
  RotateCcw, Send, Sparkles, Square,
} from 'lucide-react'
import { type FormEvent, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import { api, json, streamTurn } from '../api'
import { MessageBody, QuizCards, SourceDialog } from '../components/Answer'
import { Button, Empty, ErrorLine, Loading, PageTitle, ScopeFields } from '../components/ui'
import type { Citation, Message, Mode, Scope, Thread, ThreadDetail } from '../types'
import { modes } from '../modes'
import { useCatalog } from './Student'

export function Assistant() {
  const { threadId } = useParams()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const cache = useQueryClient()
  const catalog = useCatalog()
  const thread = useQuery({
    queryKey: ['thread', threadId], enabled: Boolean(threadId),
    queryFn: () => api<ThreadDetail>(`/conversations/${threadId}`),
  })
  const [scope, setScope] = useState<Scope>({
    subject_id: params.get('subject') ?? '', chapter_id: params.get('chapter'), topic_id: params.get('topic'),
  })
  const [mode, setMode] = useState<Mode>(modes.find(item => item.id === params.get('mode'))?.id ?? 'source')
  const [draft, setDraft] = useState('')
  const [status, setStatus] = useState('')
  const [partial, setPartial] = useState('')
  const [question, setQuestion] = useState('')
  const [error, setError] = useState<unknown>()
  const [source, setSource] = useState<Citation | null>(null)
  const [copied, setCopied] = useState('')
  const abort = useRef<AbortController | null>(null)
  const latest = useRef<HTMLDivElement>(null)
  const composer = useRef<HTMLTextAreaElement>(null)
  const endRequested = useRef(false)
  const messages = thread.data?.messages ?? []
  const busy = !!status
  const selected = catalog.data?.find(item => item.id === scope.subject_id)
  const selector = selected ? scope : { subject_id: catalog.data?.[0]?.id ?? '', chapter_id: null, topic_id: null }
  const existingSubject = catalog.data?.find(item => item.id === thread.data?.conversation.subject_id)
  const existingChapter = existingSubject?.chapters.find(item => item.id === thread.data?.conversation.chapter_id)
  const existingTopic = existingChapter?.topics.find(item => item.id === thread.data?.conversation.topic_id)

  useEffect(() => () => abort.current?.abort(), [])
  useEffect(() => {
    if (endRequested.current) latest.current?.scrollIntoView({ block: 'nearest' })
  }, [question, partial, status, messages.length])

  const save = useMutation({
    mutationFn: (message: Message) => message.saved
      ? api(`/notes/${message.id}`, json('DELETE'))
      : api('/notes', json('PUT', { message_id: message.id })),
    onSuccess: () => {
      void cache.invalidateQueries({ queryKey: ['thread', threadId] })
      void cache.invalidateQueries({ queryKey: ['notes'] })
    },
  })

  async function run(text: string, regenerate = false) {
    if (abort.current || (!regenerate && text.trim().length < 3)) return
    const controller = new AbortController()
    abort.current = controller
    endRequested.current = true
    setError(null)
    setPartial('')
    setQuestion(regenerate ? '' : text)
    setStatus(regenerate ? 'Revisiting your question…' : 'Preparing your session…')
    let id = threadId
    try {
      if (!id) {
        const created = await api<Thread>('/conversations', { ...json('POST', selector), signal: controller.signal })
        id = created.id
      }
      const path = `/conversations/${id}/${regenerate ? 'regenerate' : 'turns'}`
      const result = await streamTurn(path, regenerate ? undefined : { question: text, mode },
        setStatus, delta => {
          setStatus(mode === 'source' ? 'Opening matching passages…' : 'Preparing the explanation…')
          setPartial(previous => previous + delta)
        }, controller.signal)
      const next = regenerate ? [...messages.slice(0, -1), result.message]
        : [...messages, ...(result.question ? [result.question] : []), result.message]
      cache.setQueryData<ThreadDetail>(['thread', id], { conversation: result.conversation, messages: next })
      void cache.invalidateQueries({ queryKey: ['threads'] })
      void cache.invalidateQueries({ queryKey: ['notes'] })
      if (id !== threadId) navigate(`/assistant/${id}`, { replace: true })
      if (!regenerate) setDraft('')
    } catch (err) {
      if (!controller.signal.aborted) setError(err)
      if (id) {
        void cache.invalidateQueries({ queryKey: ['threads'] })
        void cache.invalidateQueries({ queryKey: ['thread', id] })
        if (id !== threadId && !controller.signal.aborted) navigate(`/assistant/${id}`, { replace: true })
      }
    } finally {
      abort.current = null
      setStatus('')
      setPartial('')
      setQuestion('')
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    void run(draft.trim())
  }

  async function copy(message: Message) {
    try {
      await navigator.clipboard.writeText(message.content.replace(/\s*〔\d+〕/g, ''))
      setCopied(message.id)
    } catch (err) { setError(err) }
  }

  return <>
    <PageTitle title="AI tutor" action={threadId && <Button variant="secondary" disabled={busy} onClick={() => {
      navigate('/assistant'); setDraft(''); setError(null); setScope({ subject_id: '', chapter_id: null, topic_id: null })
    }}><Plus size={17} /> New session</Button>}>Ask questions and get explanations grounded in your study materials.</PageTitle>
    <ErrorLine error={catalog.error ?? thread.error} />
    {catalog.isPending || (threadId && thread.isPending) ? <Loading /> :
      !catalog.data?.length && !threadId ? <Empty title="Choose an assigned subject first" description="The tutor uses materials assigned to your account." icon={<Sparkles size={22} />}
        actions={<Link className="button button-secondary" to="/subjects">My subjects</Link>} /> :
      <div className="chat-layout">
        <div className="panel chat-panel">
          <div className="chat-heading"><div className="chat-brand"><span className="subject-icon tone-indigo"><Sparkles size={21} /></span>
            <span><strong>{thread.data?.conversation.title ?? 'New study session'}</strong>
            <small>{threadId ? [existingSubject?.name, existingChapter?.name, existingTopic?.name].filter(Boolean).join(' / ') || 'Subject unavailable' : 'Select what you want to study'}</small></span></div>
          </div>
          {!threadId && catalog.data && <div className="chat-scope"><ScopeFields catalog={catalog.data} value={selector} onChange={setScope} /></div>}
          <div className="chat-transcript" aria-label="Conversation">
            {!messages.length && !busy && <div className="chat-welcome">
              <span className="empty-icon"><Sparkles size={26} /></span><h2>What would you like to study?</h2>
              <p>Start with a specific concept, problem, or chapter.</p>
              <div className="starter-prompts">
                {modes.filter(item => ['source', 'notes', 'quiz'].includes(item.id)).map(item => <button key={item.id}
                  onClick={() => { setMode(item.id); setDraft(item.prompt); composer.current?.focus() }}><item.icon size={16} />{item.prompt}</button>)}
              </div>
            </div>}
            {messages.map((message, index) => <article key={message.id} className={`message message-${message.role}`}>
              {message.role === 'user' ? <div className="user-bubble">{message.content}</div> : <>
                <div className="tutor-name"><span className="action-icon tone-indigo"><Sparkles size={16} /></span><strong>Studyloom tutor</strong></div>
                <MessageBody content={message.content} citations={message.citations} onSource={setSource} />
                <QuizCards message={message} />
                {!message.unavailable && <div className="message-actions">
                  <button className="icon-button" title="Copy answer" aria-label="Copy answer" onClick={() => void copy(message)}><ClipboardCopy size={17} /></button>
                  {copied === message.id && <small role="status">Copied</small>}
                  {!message.insufficient && <button className={`icon-button ${message.saved ? 'is-saved' : ''}`} title={message.saved ? 'Remove saved note' : 'Save answer'}
                    aria-label={message.saved ? 'Remove saved note' : 'Save answer'} disabled={save.isPending} onClick={() => save.mutate(message)}>
                    <Bookmark size={17} fill={message.saved ? 'currentColor' : 'none'} /></button>}
                  {index === messages.length - 1 && <button className="icon-button" aria-label="Regenerate reply" title="Regenerate reply" disabled={busy} onClick={() => void run('', true)}><RotateCcw size={17} /></button>}
                </div>}
                {index === messages.length - 1 && !!message.followups.length && <div className="starter-prompts">
                  {message.followups.map((item, index) => <button key={index} disabled={busy} onClick={() => { setDraft(item); composer.current?.focus() }}>{item}</button>)}
                </div>}
              </>}
            </article>)}
            {question && <div className="message message-user"><div className="user-bubble">{question}</div></div>}
            {busy && <div className="message message-assistant" aria-live="polite">
              {partial ? <MessageBody content={partial} /> : <Loading label={status} />}
            </div>}
            <div ref={latest} />
          </div>
          <div className="composer-wrap">
            <ErrorLine error={error ?? save.error} />
            <form className="composer" onSubmit={submit}>
              <label className="sr-only" htmlFor="question">Ask a question</label>
              <textarea id="question" ref={composer} placeholder="Ask about your study materials…" rows={2} maxLength={1500} value={draft}
                onChange={event => setDraft(event.target.value)} onKeyDown={event => {
                  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault(); if (!busy && (thread.data || selector.subject_id)) void run(draft.trim())
                  }
                }} />
              {busy ? <Button aria-label="Stop waiting" title="Stop waiting" onClick={() => abort.current?.abort()}><Square size={17} /></Button> :
                <Button type="submit" aria-label="Send question" title="Send question" disabled={draft.trim().length < 3 || (threadId ? !existingSubject : !selector.subject_id)}><Send size={18} /></Button>}
            </form>
            <div className="composer-note">Use the source links to verify explanations.</div>
          </div>
        </div>
        <aside className="panel mode-panel"><h2>Learning mode</h2>
          {modes.map(item => <button key={item.id} onClick={() => setMode(item.id)} aria-pressed={mode === item.id}
            disabled={busy} className={mode === item.id ? 'chosen' : ''}><item.icon size={18} />{item.title}</button>)}
          <div className="mode-tip"><BookOpen size={18} /><p>{mode === 'source'
            ? 'Quick answer cites matching passages directly from your materials.'
            : 'This mode uses the language model and can take longer.'}</p></div>
        </aside>
      </div>}
    {source && <SourceDialog citation={source} onClose={() => setSource(null)} />}
  </>
}

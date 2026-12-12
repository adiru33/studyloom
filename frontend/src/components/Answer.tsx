import { useQuery } from '@tanstack/react-query'
import { BookOpen, Download, FileText, ListChecks } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import Markdown from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import 'katex/dist/katex.min.css'

import { api, download, json } from '../api'
import type { Citation, Message, Source } from '../types'
import { Button, ErrorLine, Loading, Modal } from './ui'

export function MessageBody({ content, citations = [], onSource }: {
  content: string; citations?: Citation[]; onSource?: (citation: Citation) => void
}) {
  return <div className="answer-body">
    <div className="markdown">
      <Markdown remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[[rehypeKatex, { trust: false }]]}
        urlTransform={value => /^#source-\d+$/.test(value) ? value : ''}
        components={{
          img: () => null,
          a: ({ href, children }) => {
            const id = Number(href?.match(/^#source-(\d+)$/)?.[1])
            const citation = citations.find(entry => entry.position === id)
            return citation && onSource
              ? <button className="inline-cite" onClick={() => onSource(citation)} aria-label={`Read citation ${id}`}>{id}</button>
              : <span>{children}</span>
          },
        }}>
        {content.replace(/〔(\d+)〕/g, (_, index: string) =>
          citations.some(item => item.position === Number(index)) ? `[${index}](#source-${index})` : '')}
      </Markdown>
    </div>
    {!!citations.length && onSource && <div className="sources">
      <div className="sources-label"><BookOpen size={15} /> Sources</div>
      <div className="source-buttons">{citations.map(item => <button key={item.position} onClick={() => onSource(item)}
        className="source-button" title={item.document_title}><span>{item.position}</span>{item.document_title}
        {item.page !== null && <small>· {item.page}</small>}</button>)}</div>
    </div>}
  </div>
}

export function SourceDialog({ citation, onClose }: { citation: Citation; onClose: () => void }) {
  const [error, setError] = useState<unknown>()
  const query = useQuery({
    queryKey: ['source', citation.document_id, citation.chunk_id],
    enabled: !!(citation.document_id && citation.chunk_id),
    queryFn: () => api<Source>(`/materials/${citation.document_id}/source/${citation.chunk_id}`),
    staleTime: 0,
  })
  const source = query.data
  const location = source?.page != null ? `${source.document.file_type === 'pptx' ? 'Slide' : 'Page'} ${source.page}` : source?.section || 'Source passage'
  return <Modal title={source?.document.title ?? citation.document_title} onClose={onClose} wide>
    <ErrorLine error={error ?? query.error} />
    {query.isFetching ? <Loading label="Opening source…" /> : source && !query.isError ? <>
      <div className="source-location"><FileText size={17} />{location}</div>
      <h3 className="source-subhead">Cited excerpt</h3><blockquote className="source-quote">{citation.quote}</blockquote>
      <h3 className="source-subhead">{source.page != null ? 'Extracted page text' : 'Extracted section'}</h3>
      <div className="source-content">{source.passages.map((text, index) => <p key={index}>{text}</p>)}</div>
      <div className="form-footer"><Button variant="secondary" onClick={() => {
        setError(null); void download(source.document.id, source.document.filename).catch(setError)
      }}><Download size={17} /> Download original</Button></div>
    </> : !query.isError && <p className="muted">This source passage is unavailable.</p>}
  </Modal>
}

export function QuizCards({ message }: { message: Message }) {
  if (!message.quiz.length) return null
  return <div className="quiz-cards">
    {message.quiz.map((item, index) => <QuizCard key={index} item={item} index={index} messageId={message.id} />)}
  </div>
}

function QuizCard({ item, index, messageId }: { item: Message['quiz'][number]; index: number; messageId: string }) {
  const [answer, setAnswer] = useState('')
  const [feedback, setFeedback] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>()
  async function check(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setFeedback('')
    try {
      const result = await api<{ feedback: string }>('/quiz/check', json('POST', { message_id: messageId, index, answer }))
      setFeedback(result.feedback)
    } catch (err) { setError(err) } finally { setBusy(false) }
  }
  return <section className="quiz-card">
    <div className="quiz-question"><ListChecks size={19} /><h3>{item.question}</h3></div>
    {item.answer ? <details><summary>Show answer</summary><MessageBody content={item.answer} /></details> :
      <form onSubmit={check} className="form-stack"><label className="field">Your answer
        <textarea value={answer} onChange={event => setAnswer(event.target.value)} minLength={3} maxLength={1500} rows={2} required />
      </label><Button variant="secondary" type="submit" disabled={busy || answer.trim().length < 3}>{busy ? 'Checking…' : 'Check answer'}</Button></form>}
    <ErrorLine error={error} />
    {feedback && <div className="quiz-feedback" aria-live="polite"><MessageBody content={feedback} /></div>}
  </section>
}

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowUpRight, BookOpen, Bookmark, ChevronRight, Clock3, Download, FileText,
  LibraryBig, ListChecks, MessagesSquare, Sparkles, Trash2, Upload,
} from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { api, download, json } from '../api'
import { useAuth } from '../auth'
import { Button, Empty, ErrorLine, FileIcon, formatDate, Loading, Modal, PageTitle, PanelTitle, SubjectIcon } from '../components/ui'
import type { Material, SavedNote, Subject, Thread } from '../types'

export const useCatalog = () => useQuery({ queryKey: ['catalog'], queryFn: () => api<Subject[]>('/catalog') })
export const useThreads = () => useQuery({ queryKey: ['threads'], queryFn: () => api<Thread[]>('/conversations') })
export const useNotes = () => useQuery({ queryKey: ['notes'], queryFn: () => api<SavedNote[]>('/notes') })
export const assistantPath = (subject: string, chapter?: string, topic?: string) => {
  const params = new URLSearchParams({ subject })
  if (chapter) params.set('chapter', chapter)
  if (topic) params.set('topic', topic)
  return `/assistant?${params}`
}

function SubjectCard({ subject }: { subject: Subject }) {
  return <Link to={`/subjects/${subject.id}`} className={`subject-card tone-${subject.color}`}>
    <div className="subject-card-top"><SubjectIcon name={subject.name} color={subject.color} /><ArrowUpRight size={18} /></div>
    <h3>{subject.name}</h3><p>{subject.description || 'Browse chapters and study materials.'}</p>
    <div className="subject-card-foot"><BookOpen size={15} />{subject.chapters.length} {subject.chapters.length === 1 ? 'chapter' : 'chapters'}
      <span /> <FileText size={15} />{subject.material_count} {subject.material_count === 1 ? 'material' : 'materials'}</div>
  </Link>
}

export function StudentHome() {
  const { user } = useAuth()
  const catalog = useCatalog()
  const threads = useThreads()
  const notes = useNotes()
  const latest = threads.data?.slice(0, 3) ?? []
  const name = user?.name.trim().split(/\s+/)[0]
  return <>
    <PageTitle title={`Welcome, ${name}!`}>Pick up where you left off or explore your assigned subjects.</PageTitle>
    <section className="hero">
      <div className="hero-copy">
        <div className="hero-kicker"><Sparkles size={15} /> AI study companion</div>
        <h2>Study smarter with<br className="hero-break" /> your AI tutor.</h2>
        <p>Get clear explanations, make revision notes, and quiz yourself using your course materials.</p>
        <Link className="button hero-button" to="/assistant"><Sparkles size={16} /> Open AI tutor</Link>
      </div><div className="hero-art" aria-hidden />
    </section>
    <div className="dashboard-grid">
      <section className="dashboard-subjects">
        <PanelTitle title="My subjects" action={<Link className="text-link" to="/subjects">View subjects <ChevronRight size={16} /></Link>} />
        <ErrorLine error={catalog.error} />
        {catalog.isPending ? <Loading /> : catalog.data?.length ?
          <div className="subject-grid">{catalog.data.slice(0, 6).map(subject => <SubjectCard key={subject.id} subject={subject} />)}</div> :
          !catalog.isError && <Empty title="No subjects assigned yet" description="Your subjects and materials will appear here after an administrator assigns them." icon={<LibraryBig size={23} />} />}
      </section>
      <aside className="dashboard-side">
        <PanelTitle title="Quick actions" />
        <div className="panel action-list">
          <Link to="/assistant?mode=quiz"><span className="action-icon tone-mint"><ListChecks size={20} /></span><span><strong>Practice quiz</strong><small>Check what you know</small></span><ChevronRight size={17} /></Link>
          <Link to="/notes"><span className="action-icon tone-peach"><Bookmark size={19} /></span><span><strong>Saved notes</strong><small>{notes.data ? `${notes.data.length} saved` : 'Review explanations'}</small></span><ChevronRight size={17} /></Link>
          <Link to="/history"><span className="action-icon tone-sky"><Clock3 size={19} /></span><span><strong>Study history</strong><small>Reopen a conversation</small></span><ChevronRight size={17} /></Link>
        </div>
      </aside>
      <section className="dashboard-recent">
        <PanelTitle title="Recent sessions" action={<Link className="text-link" to="/history">View history <ChevronRight size={16} /></Link>} />
        <ErrorLine error={threads.error} />
        {threads.isPending ? <Loading /> : latest.length ?
          <div className="panel sessions-list">{latest.map(thread => <SessionRow key={thread.id} thread={thread} subject={catalog.data?.find(item => item.id === thread.subject_id)?.name} />)}</div> :
          !threads.isError && <Empty title="No study sessions yet" description="Start a conversation to see it here." icon={<MessagesSquare size={21} />} />}
      </section>
    </div>
  </>
}

export function Subjects() {
  const query = useCatalog()
  const [search, setSearch] = useState('')
  const subjects = query.data?.filter(item =>
    `${item.name} ${item.description}`.toLowerCase().includes(search.trim().toLowerCase())) ?? []
  return <>
    <PageTitle title="My subjects">Browse your assigned courses and study materials.</PageTitle>
    <ErrorLine error={query.error} />
    {!!query.data?.length && <label className="field search-field">Find a subject<input type="search" placeholder="Search by name" value={search} onChange={e => setSearch(e.target.value)} /></label>}
    {query.isPending ? <Loading /> : subjects.length ? <div className="subject-grid subject-grid-full">
      {subjects.map(subject => <SubjectCard key={subject.id} subject={subject} />)}
    </div> : !query.isError && <Empty title={search ? 'No matching subjects' : 'No subjects assigned yet'}
      description={search ? 'Try a different search.' : 'Your administrator can assign courses to your account.'} />}
  </>
}

export function SubjectDetail() {
  const catalog = useCatalog()
  const { subjectId = '' } = useParams()
  const subject = catalog.data?.find(item => item.id === subjectId)
  const docs = useQuery({
    queryKey: ['materials', subjectId], enabled: !!subject,
    queryFn: () => api<Material[]>(`/materials?subject_id=${subjectId}`),
  })
  const [selected, setSelected] = useState({ chapter: '', topic: '' })
  const [error, setError] = useState<unknown>()
  const chapter = subject?.chapters.find(item => item.id === selected.chapter)
  const materials = docs.data?.filter(doc => (!selected.chapter || doc.chapter_id === selected.chapter)
    && (!selected.topic || doc.topic_id === selected.topic)) ?? []

  if (catalog.isPending) return <Loading />
  if (catalog.isError) return <ErrorLine error={catalog.error} />
  if (!subject) return <Empty title="Subject unavailable" actions={<Link className="button button-primary" to="/subjects">My subjects</Link>} />
  return <>
    <Link to="/subjects" className="text-link compact-back">My subjects</Link>
    <PageTitle title={subject.name} action={<Link className="button button-primary" to={assistantPath(subject.id, selected.chapter, selected.topic)}><Sparkles size={17} /> Study with AI</Link>}>{subject.description}</PageTitle>
    <div className="subject-detail-grid">
      <section className="panel chapter-panel"><h2>Chapters</h2>
        <button className={!selected.chapter ? 'chosen' : ''} onClick={() => setSelected({ chapter: '', topic: '' })}>All materials</button>
        {subject.chapters.map(item => <div key={item.id}>
          <button className={item.id === selected.chapter && !selected.topic ? 'chosen' : ''}
            onClick={() => setSelected({ chapter: item.id, topic: '' })}><BookOpen size={17} />{item.name}</button>
          {item.id === chapter?.id && item.topics.map(topic => <button key={topic.id}
            className={`topic-link ${selected.topic === topic.id ? 'chosen' : ''}`}
            onClick={() => setSelected({ chapter: item.id, topic: topic.id })}>{topic.name}</button>)}
        </div>)}
      </section>
      <section><PanelTitle title="Study materials" action={<Link className="text-link" to={`/community?subject=${subject.id}`}><Upload size={16} /> Class notes</Link>} />
        <ErrorLine error={error ?? docs.error} />
        {docs.isPending ? <Loading /> : materials.length ? <div className="panel files-list">
          {materials.map(file => <div className="file-row" key={file.id}>
            <FileIcon kind={file.file_type} /><span><strong>{file.title}</strong><small>{file.student_note ? 'Student note · ' : ''}{file.file_type.toUpperCase()}{file.details.pages ? ` · ${file.details.pages} pages` : file.details.slides ? ` · ${file.details.slides} slides` : ''}</small></span>
            <Button variant="ghost" aria-label={`Download ${file.title}`} title="Download original" onClick={() => {
              setError(null); void download(file.id, file.filename).catch(setError)
            }}><Download size={18} /></Button>
          </div>)}
        </div> : !docs.isError && <Empty title="No materials here yet" description="Choose another chapter or check back after more materials are assigned." icon={<FileText size={21} />} />}
      </section>
    </div>
  </>
}

function SessionRow({ thread, subject, onDelete }: { thread: Thread; subject?: string; onDelete?: () => void }) {
  return <div className="session-row">
    <Link to={`/assistant/${thread.id}`}><span className="action-icon tone-indigo"><MessagesSquare size={18} /></span>
      <span><strong>{thread.title}</strong><small>{[subject, formatDate(thread.updated_at)].filter(Boolean).join(' · ')}</small></span>
      <ChevronRight size={17} />
    </Link>
    {onDelete && <button className="icon-button destructive-icon" title="Delete conversation" aria-label={`Delete ${thread.title}`} onClick={onDelete}><Trash2 size={17} /></button>}
  </div>
}

export function History() {
  const threads = useThreads()
  const catalog = useCatalog()
  const cache = useQueryClient()
  const [selected, setSelected] = useState<Thread | null>(null)
  const deleteThread = useMutation({
    mutationFn: (id: string) => api(`/conversations/${id}`, json('DELETE')),
    onSuccess: () => {
      setSelected(null)
      void cache.invalidateQueries({ queryKey: ['threads'] })
      void cache.invalidateQueries({ queryKey: ['notes'] })
    },
  })
  return <>
    <PageTitle title="Study history" action={<Link className="button button-primary" to="/assistant"><Sparkles size={17} /> New session</Link>}>Return to a previous conversation and keep learning.</PageTitle>
    <ErrorLine error={threads.error} />
    {threads.isPending ? <Loading /> : threads.data?.length ?
      <div className="panel sessions-list">{threads.data.map(thread => <SessionRow key={thread.id} thread={thread} subject={catalog.data?.find(item => item.id === thread.subject_id)?.name}
        onDelete={() => { deleteThread.reset(); setSelected(thread) }} />)}</div> :
      !threads.isError && <Empty title="No conversations yet" icon={<MessagesSquare size={21} />} description="Conversations appear here after you start a session." />}
    {selected && <Modal title="Delete conversation?" onClose={() => setSelected(null)} busy={deleteThread.isPending}>
      <p className="muted">This removes “{selected.title}” and notes saved from it.</p>
      <ErrorLine error={deleteThread.error} />
      <div className="form-footer"><Button variant="secondary" disabled={deleteThread.isPending} onClick={() => setSelected(null)}>Cancel</Button>
        <Button variant="danger" disabled={deleteThread.isPending} onClick={() => deleteThread.mutate(selected.id)}>Delete conversation</Button></div>
    </Modal>}
  </>
}

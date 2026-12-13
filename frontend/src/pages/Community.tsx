import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell, Download, FileText, NotebookPen, Sparkles, Trash2, Upload } from 'lucide-react'
import { type FormEvent, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'

import { api, download, json } from '../api'
import { useNoteInbox } from '../community'
import {
  Button, Empty, ErrorLine, FileIcon, formatDate, FormFooter, Loading, Modal,
  PageTitle, PanelTitle, ScopeFields, Select,
} from '../components/ui'
import type { Material, NoteActivity, Scope, Subject } from '../types'
import { assistantPath, useCatalog } from './Student'

type CommunityData = { mine: Material[]; shared: Material[] }
const roomParams = (subject: string, note?: string) => new URLSearchParams({
  ...(subject ? { subject } : {}),
  ...(note ? { note } : {}),
})

export function Community() {
  const catalog = useCatalog()
  const cache = useQueryClient()
  const [params, setParams] = useSearchParams()
  const [uploadOpen, setUploadOpen] = useState(false)
  const [removal, setRemoval] = useState<Material | null>(null)
  const [problem, setProblem] = useState<unknown>()
  const [notice, setNotice] = useState('')
  const subjectId = params.get('subject') ?? ''
  const noteId = params.get('note')
  const selected = useRef<HTMLDivElement>(null)
  const query = useQuery({
    queryKey: ['community', subjectId],
    queryFn: () => api<CommunityData>(`/community${subjectId ? `?subject_id=${encodeURIComponent(subjectId)}` : ''}`),
    refetchInterval: state => state.state.data?.mine.some(note => ['queued', 'processing'].includes(note.status)) ? 4000 : 12000,
  })
  const selectedNote = query.data?.shared.find(note => note.id === noteId)
  useEffect(() => {
    if (selectedNote) selected.current?.scrollIntoView({ block: 'nearest' })
  }, [selectedNote])

  function refresh() {
    void cache.invalidateQueries({ queryKey: ['community'] })
    void cache.invalidateQueries({ queryKey: ['catalog'] })
    void cache.invalidateQueries({ queryKey: ['materials'] })
    void cache.invalidateQueries({ queryKey: ['note-inbox'] })
    void cache.invalidateQueries({ queryKey: ['thread'] })
    void cache.invalidateQueries({ queryKey: ['notes'] })
  }

  const change = useMutation({
    mutationFn: ({ note, action }: { note: Material; action: 'visibility' | 'delete' | 'retry' }) => {
      const path = `/community/${note.id}`
      if (action === 'delete') return api(path, json('DELETE'))
      if (action === 'retry') return api(`${path}/retry`, json('POST'))
      return api(`${path}/visibility`, json('PATCH', { shared: !note.shared }))
    },
    onSuccess: (_, { note, action }) => {
      if (action === 'delete') setRemoval(null)
      setNotice(action === 'delete' ? 'Note removed.' : action === 'retry' ? 'Note queued again.'
        : note.shared ? 'Note is now private.' : 'Note will be available to classmates when ready.')
      refresh()
    },
  })

  function getOriginal(note: Material) {
    setProblem(null)
    void download(note.id, note.filename).catch(setProblem)
  }

  function mutate(note: Material, action: 'visibility' | 'delete' | 'retry') {
    setNotice('')
    setProblem(null)
    change.mutate({ note, action })
  }

  const subjects = catalog.data ?? []
  function label(note: Material) {
    return subjects.find(subject => subject.id === note.subject_id)?.name ?? 'Subject unavailable'
  }

  return <>
    <PageTitle title="Class notes" action={<Button onClick={() => setUploadOpen(true)} disabled={!subjects.length}><Upload size={17} /> Upload a note</Button>}>
      Add your own materials or study from notes shared by classmates.
    </PageTitle>
    <ErrorLine error={catalog.error ?? query.error ?? problem ?? (!removal && change.error)} />
    {notice && <p className="notice" role="status">{notice}</p>}
    {!!subjects.length && <div className="community-filter"><Select label="Filter by subject" value={subjectId} onChange={value => setParams(roomParams(value))}>
      <option value="">All assigned subjects</option>
      {subjects.map(subject => <option key={subject.id} value={subject.id}>{subject.name}</option>)}
    </Select></div>}
    {query.isPending ? <Loading /> : query.data && <div className="community-grid">
      <section>
        <PanelTitle title="Shared by classmates" />
        {query.data.shared.length ? <div className="panel files-list">
          {query.data.shared.map(note => <div ref={noteId === note.id ? selected : undefined} key={note.id}
            className={`file-row community-row ${noteId === note.id ? 'community-highlight' : ''}`}>
            <FileIcon kind={note.file_type} />
            <span><strong>{note.title}</strong><small>{note.contributor} · {label(note)}</small></span>
            <div className="community-actions">
              <Link className="icon-button" to={assistantPath(note.subject_id, note.chapter_id ?? undefined, note.topic_id ?? undefined)}
                aria-label={`Ask the tutor about ${note.title}`} title="Open tutor in this topic"><Sparkles size={18} /></Link>
              <button className="icon-button" onClick={() => getOriginal(note)} aria-label={`Download ${note.title}`}><Download size={18} /></button>
            </div>
          </div>)}
        </div> : <Empty title="No class notes yet" description="Ready notes shared with your assigned subjects will appear here." icon={<FileText size={22} />} />}
      </section>
      <section>
        <PanelTitle title="Your uploads" />
        {query.data.mine.length ? <div className="panel files-list">
          {query.data.mine.map(note => <div key={note.id} className="file-row community-row">
            <FileIcon kind={note.file_type} />
            <span><strong>{note.title}</strong><small>{label(note)} · {note.shared ? 'Shared' : 'Private'}</small>
              {note.error && <small className="community-error">{note.error}</small>}
            </span>
            <div className="community-actions">
              <span className={`status status-${note.status}`}>{note.status}</span>
              {note.status === 'ready' && <button className="icon-button" onClick={() => getOriginal(note)} aria-label={`Download ${note.title}`}><Download size={17} /></button>}
              {note.status === 'failed' && subjects.some(subject => subject.id === note.subject_id) &&
                <Button variant="secondary" disabled={change.isPending} onClick={() => mutate(note, 'retry')}>Retry</Button>}
              {(note.shared || subjects.some(subject => subject.id === note.subject_id)) &&
                <Button variant="secondary" disabled={change.isPending} onClick={() => mutate(note, 'visibility')}
                  aria-label={`${note.shared ? 'Make private' : 'Share'} ${note.title}`}>{note.shared ? 'Make private' : 'Share'}</Button>}
              <button className="icon-button destructive-icon" aria-label={`Delete ${note.title}`} onClick={() => { change.reset(); setRemoval(note) }}><Trash2 size={17} /></button>
            </div>
          </div>)}
        </div> : <Empty title="You haven’t uploaded any notes" description="Your private uploads can be used by your tutor after processing."
          icon={<NotebookPen size={22} />} />}
      </section>
    </div>}
    {uploadOpen && <UploadNote subjects={subjects} subjectId={subjectId} close={() => setUploadOpen(false)} done={() => {
      setUploadOpen(false)
      setNotice('Note uploaded. Processing will start shortly.')
      refresh()
    }} />}
    {removal && <Modal title="Delete your note?" onClose={() => setRemoval(null)} busy={change.isPending}>
      <p className="muted">“{removal.title}” will be removed from the library and any tutor citations to it will become unavailable.</p>
      <ErrorLine error={change.error} />
      <div className="form-footer"><Button variant="secondary" disabled={change.isPending} onClick={() => setRemoval(null)}>Cancel</Button>
        <Button variant="danger" disabled={change.isPending} onClick={() => mutate(removal, 'delete')}>Delete note</Button></div>
    </Modal>}
  </>
}

function UploadNote({ subjects, subjectId, close, done }: {
  subjects: Subject[]; subjectId: string; close: () => void; done: () => void
}) {
  const [scope, setScope] = useState<Scope>({ subject_id: subjectId || subjects[0]?.id || '', chapter_id: null, topic_id: null })
  const config = useQuery({ queryKey: ['community-config'], queryFn: () => api<{ max_upload_mb: number; note_limit: number }>('/community/config') })
  const upload = useMutation({
    mutationFn: async (body: FormData) => {
      for (const [key, value] of Object.entries(scope)) if (value) body.set(key, value)
      await api('/community', { method: 'POST', body })
    },
    onSuccess: done,
  })
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    upload.mutate(new FormData(event.currentTarget))
  }
  return <Modal title="Upload a study note" onClose={close} busy={upload.isPending} wide>
    <form className="form-stack" onSubmit={submit}>
      <ScopeFields catalog={subjects} value={scope} onChange={setScope} />
      <label className="field">Title <small>Optional. Defaults to the filename.</small><input name="title" maxLength={180} /></label>
      <label className="field">Note file
        <small>PDF, DOCX, PPTX, or TXT{config.data ? ` · up to ${config.data.max_upload_mb} MB` : ''}</small>
        <input name="file" type="file" accept=".pdf,.docx,.pptx,.txt" required />
      </label>
      <label className="check-label"><input type="checkbox" name="shared" value="true" /> Share with students assigned to this subject</label>
      <p className="muted community-privacy">Shared notes show your display name and notify classmates when ready. Private notes stay in your own tutor library.</p>
      <ErrorLine error={upload.error} />
      <FormFooter cancel={close} submit="Upload note" busy={upload.isPending} />
    </form>
  </Modal>
}

export function NoteNotifications() {
  const inbox = useNoteInbox()
  const cache = useQueryClient()
  const navigate = useNavigate()
  const read = useMutation({
    mutationFn: (note: NoteActivity) => api(`/notifications/${note.id}/read`, json('PUT')),
    onSuccess: (_, note) => {
      void cache.invalidateQueries({ queryKey: ['note-inbox'] })
      navigate(`/community?${roomParams(note.subject_id, note.id)}`)
    },
  })
  return <>
    <PageTitle title="Notifications">See new notes shared in your assigned subjects.</PageTitle>
    <ErrorLine error={inbox.error ?? read.error} />
    {inbox.isPending ? <Loading /> : inbox.data?.items.length ? <div className="panel files-list">
      {inbox.data.items.map(note => <div key={note.id} className="file-row community-row">
        <span className={`action-icon ${note.read ? 'tone-sky' : 'tone-indigo'}`}><Bell size={18} /></span>
        <span><strong>{note.title}{!note.read && <span className="unread-dot" aria-label="Unread" />}</strong>
          <small>{note.author_name} · {note.subject_name} · {formatDate(note.created_at)}</small>
        </span>
        <Button variant="secondary" disabled={read.isPending} onClick={() => read.mutate(note)}>View note</Button>
      </div>)}
    </div> : !inbox.isError && <Empty title="You’re all caught up" icon={<Bell size={21} />} />}
  </>
}

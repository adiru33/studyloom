import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, FileStack, History, Pencil, RotateCcw, Trash2, Upload } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { api, download, errorText, json } from '../api'
import { Button, Empty, ErrorLine, FileIcon, formatDate, FormFooter, Loading, Modal, Pager, PageTitle, ScopeFields } from '../components/ui'
import type { Job, Material, Scope, Subject } from '../types'
import { useCatalog } from './Student'

type Action = 'edit' | 'replace' | 'delete' | 'jobs'
const PAGE_SIZE = 50
const initialScope = (subject_id = ''): Scope => ({ subject_id, chapter_id: null, topic_id: null })

export function Documents() {
  const catalog = useCatalog()
  const cache = useQueryClient()
  const [params, setParams] = useSearchParams()
  const [offset, setOffset] = useState(0)
  const [problem, setProblem] = useState<unknown>()
  const [notice, setNotice] = useState('')
  const [selection, setSelection] = useState<{ doc: Material; action: Action } | null>(null)
  const docs = useQuery({
    queryKey: ['documents', offset],
    queryFn: () => api<Material[]>(`/admin/documents?offset=${offset}&limit=${PAGE_SIZE}`),
    refetchInterval: query => query.state.data?.some(doc => ['queued', 'processing'].includes(doc.status)) ? 4000 : 15000,
  })
  const invalidate = () => {
    void cache.invalidateQueries({ queryKey: ['documents'] })
    void cache.invalidateQueries({ queryKey: ['catalog'] })
    void cache.invalidateQueries({ queryKey: ['overview'] })
  }
  const reprocess = useMutation({
    mutationFn: (doc: Material) => api<Material>(`/admin/documents/${doc.id}/reprocess`, json('POST')),
    onSuccess: () => { setNotice('Document queued for reprocessing.'); invalidate() },
  })
  const upload = params.has('upload')
  const closeUpload = () => setParams({}, { replace: true })
  const title = (doc: Material) => {
    const subject = catalog.data?.find(item => item.id === doc.subject_id)
    const chapter = subject?.chapters.find(item => item.id === doc.chapter_id)
    const topic = chapter?.topics.find(item => item.id === doc.topic_id)
    return [subject?.name, chapter?.name, topic?.name].filter(Boolean).join(' / ')
  }
  return <>
    <PageTitle title="Document library" action={<Button onClick={() => setParams({ upload: '1' })}><Upload size={17} /> Upload documents</Button>}>
      Upload and manage the materials that power the tutor.
    </PageTitle>
    <ErrorLine error={problem ?? docs.error ?? catalog.error ?? reprocess.error} />
    {notice && <p className="notice" role="status">{notice}</p>}
    {docs.isPending ? <Loading /> : docs.data?.length ? <>
      <div className="panel table-wrap"><table>
        <thead><tr><th>Document</th><th>Curriculum</th><th>Status</th><th>Added</th><th><span className="sr-only">Actions</span></th></tr></thead>
        <tbody>{docs.data.map(doc => <tr key={doc.id}>
          <td><div className="table-name"><FileIcon kind={doc.file_type} /><span><strong>{doc.title}</strong><small>{doc.student_note ? 'Shared student note · ' : ''}{doc.file_type.toUpperCase()}{doc.details.chunks ? ` · ${doc.details.chunks} passages` : ''}</small></span></div></td>
          <td>{title(doc)}</td>
          <td><span className={`status status-${doc.status}`}>{doc.status}</span>{doc.error && <small className="table-error">{doc.error}</small>}</td>
          <td>{formatDate(doc.created_at)}</td>
          <td><div className="table-actions">
            <button className="icon-button" aria-label={`Download ${doc.title}`} title="Download original" onClick={() => { setProblem(null); void download(doc.id, doc.filename).catch(setProblem) }}><Download size={17} /></button>
            {!doc.student_note && <>
            <button className="icon-button" aria-label={`Organize ${doc.title}`} title="Organize document" onClick={() => setSelection({ doc, action: 'edit' })}><Pencil size={16} /></button>
            <button className="icon-button" aria-label={`Replace ${doc.title}`} title="Replace file" onClick={() => setSelection({ doc, action: 'replace' })}><Upload size={17} /></button>
            <button className="icon-button" aria-label={`Reprocess ${doc.title}`} title="Reprocess" disabled={doc.status === 'queued' || doc.status === 'processing' || reprocess.isPending} onClick={() => reprocess.mutate(doc)}><RotateCcw size={16} /></button>
            </>}
            <button className="icon-button" aria-label={`Processing history for ${doc.title}`} title="Processing history" onClick={() => setSelection({ doc, action: 'jobs' })}><History size={17} /></button>
            <button className="icon-button destructive-icon" aria-label={`Delete ${doc.title}`} title="Delete document" onClick={() => setSelection({ doc, action: 'delete' })}><Trash2 size={17} /></button>
          </div></td>
        </tr>)}</tbody>
      </table></div>
      <Pager offset={offset} count={docs.data.length} size={PAGE_SIZE} onChange={setOffset} />
    </> : !docs.isError && <><Empty title={offset ? 'No documents on this page' : 'No documents uploaded yet'} description="Add PDF, DOCX, PPTX, or TXT study materials." icon={<FileStack size={22} />} />
      {offset > 0 && <Pager offset={offset} count={0} size={PAGE_SIZE} onChange={setOffset} />}</>}
    {upload && <UploadDialog catalog={catalog.data ?? []} close={closeUpload} updated={() => { setOffset(0); invalidate() }} />}
    {selection && <DocumentDialog {...selection} catalog={catalog.data ?? []} close={() => setSelection(null)} done={message => {
      setSelection(null); setNotice(message); invalidate()
    }} />}
  </>
}

function UploadDialog({ catalog, close, updated }: { catalog: Subject[]; close: () => void; updated: () => void }) {
  const [scope, setScope] = useState(initialScope(catalog[0]?.id))
  const [files, setFiles] = useState<File[]>([])
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<string[]>([])
  const [problem, setProblem] = useState('')
  const config = useQuery({ queryKey: ['upload-config'], queryFn: () => api<{ max_upload_mb: number }>('/admin/documents/config') })

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!scope.subject_id || !files.length) return
    const title = String(new FormData(event.currentTarget).get('title') ?? '').trim()
    const done: string[] = []
    const failed: File[] = []
    setBusy(true)
    setResult([])
    setProblem('')
    for (const file of files) {
      const body = new FormData()
      body.set('file', file)
      for (const [key, value] of Object.entries(scope)) if (value) body.set(key, value)
      if (files.length === 1 && title) body.set('title', title)
      try {
        await api('/admin/documents', { method: 'POST', body })
        done.push(`${file.name} was queued.`)
      } catch (error) {
        failed.push(file)
        done.push(`${file.name} — ${errorText(error)}`)
      }
      setResult([...done])
    }
    setFiles(failed)
    setBusy(false)
    if (failed.length) setProblem(`${failed.length} of ${files.length} files could not be uploaded.`)
    updated()
  }

  return <Modal title="Upload documents" onClose={close} busy={busy} wide>
    {!catalog.length ? <Empty title="Create a subject first" actions={<Link className="button button-primary" to="/subjects">Open curriculum</Link>} /> :
      <form className="form-stack" onSubmit={submit}>
        <ScopeFields catalog={catalog} value={scope} onChange={setScope} />
        <label className="field upload-area"><Upload size={24} /><strong>Choose study files</strong>
          <small>PDF, DOCX, PPTX, or TXT{config.data ? ` · up to ${config.data.max_upload_mb} MB per file` : ''}</small>
          <input aria-label="Study files" type="file" accept=".pdf,.docx,.pptx,.txt" multiple disabled={busy}
            onChange={event => { setFiles(Array.from(event.target.files ?? [])); setResult([]); setProblem('') }} />
        </label>
        {files.length === 1 && <label className="field">Document title <small>Optional</small><input name="title" maxLength={180} /></label>}
        <ErrorLine error={problem} />
        {!!result.length && <ul className="upload-results" aria-live="polite">{result.map((item, index) => <li key={index}>{item}</li>)}</ul>}
        <div className="form-footer"><Button variant="secondary" onClick={close} disabled={busy}>{result.length && !files.length ? 'Done' : 'Close'}</Button>
          <Button type="submit" disabled={busy || !files.length || !scope.subject_id}>{busy ? 'Uploading…' : 'Upload files'}</Button></div>
      </form>}
  </Modal>
}

function DocumentDialog({ doc, action, catalog, close, done }: {
  doc: Material; action: Action; catalog: Subject[]; close: () => void; done: (notice: string) => void
}) {
  const [scope, setScope] = useState<Scope>(doc)
  const jobs = useQuery({
    queryKey: ['jobs', doc.id], enabled: action === 'jobs',
    queryFn: () => api<Job[]>(`/admin/documents/${doc.id}/jobs`),
  })
  const save = useMutation({
    mutationFn: async (form: FormData) => {
      const path = `/admin/documents/${doc.id}`
      if (action === 'delete') await api(path, json('DELETE'))
      if (action === 'edit') await api(path, json('PATCH', {
        subject_id: scope.subject_id, chapter_id: scope.chapter_id, topic_id: scope.topic_id,
        title: String(form.get('title')).trim(),
      }))
      if (action === 'replace') await api(`${path}/content`, { method: 'PUT', body: form })
    },
    onSuccess: () => done(action === 'delete' ? 'Document deleted.' : action === 'replace' ? 'Replacement queued for processing.' : 'Document updated.'),
  })
  const heading = { delete: 'Delete document?', edit: 'Organize document', replace: 'Replace file', jobs: 'Processing history' }
  return <Modal title={heading[action]} onClose={close} busy={save.isPending}>
    {action === 'jobs' ? <>
      <p className="muted">{doc.title}</p><ErrorLine error={jobs.error} />
      {jobs.isPending ? <Loading /> : <div className="job-list">{jobs.data?.map(job => <div key={job.id}>
        <strong>Version {job.version}</strong><span className={`status status-${job.status}`}>{job.status}</span><small>{job.attempts} attempts</small>
        {job.error && <p>{job.error}</p>}</div>)}</div>}
    </> : <form className="form-stack" onSubmit={event => { event.preventDefault(); save.mutate(new FormData(event.currentTarget)) }}>
      {action === 'delete' && <p className="muted">Delete “{doc.title}” and remove it from the tutor’s study materials?</p>}
      {action === 'replace' && <><p className="muted">Upload a new version of “{doc.title}”. It will be available to students after processing.</p>
        <label className="field">Replacement file<input type="file" name="file" accept=".pdf,.docx,.pptx,.txt" required /></label></>}
      {action === 'edit' && <>
        <label className="field">Title<input name="title" maxLength={180} required defaultValue={doc.title} /></label>
        <ScopeFields catalog={catalog} value={scope} onChange={setScope} />
      </>}
      <ErrorLine error={save.error} />
      {action === 'delete' ? <div className="form-footer"><Button variant="secondary" disabled={save.isPending} onClick={close}>Cancel</Button>
        <Button variant="danger" type="submit" disabled={save.isPending}>Delete document</Button></div> :
        <FormFooter cancel={close} submit={action === 'replace' ? 'Replace file' : 'Save changes'} busy={save.isPending} />}
    </form>}
  </Modal>
}

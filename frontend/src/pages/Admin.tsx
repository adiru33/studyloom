import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  BookOpen, ChevronDown, FileStack, GraduationCap, MessagesSquare, Pencil, Plus, Trash2, Upload,
} from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, json } from '../api'
import { Button, Empty, ErrorLine, FormFooter, Loading, Modal, PageTitle, PanelTitle, Select, SubjectIcon } from '../components/ui'
import type { Chapter, Color, Overview, Subject, Topic } from '../types'
import { modes } from '../modes'
import { useCatalog } from './Student'

export function AdminHome() {
  const overview = useQuery({
    queryKey: ['overview'], queryFn: () => api<Overview>('/admin/overview'), refetchInterval: 15000,
  })
  const data = overview.data
  const stats = data ? [
    { label: 'Subjects', value: data.subjects, icon: BookOpen, color: 'indigo' },
    { label: 'Documents', value: data.documents, icon: FileStack, color: 'mint' },
    { label: 'Students', value: data.students, icon: GraduationCap, color: 'peach' },
    { label: 'Tutor replies', value: data.answers, icon: MessagesSquare, color: 'sky' },
  ] : []
  return <>
    <PageTitle title="Admin overview" action={<Link className="button button-primary" to="/documents?upload=1"><Upload size={17} /> Upload documents</Link>}>
      Manage curriculum and see how your study workspace is being used.
    </PageTitle>
    <ErrorLine error={overview.error} />
    {overview.isPending && <Loading />}
    {data && <>
      <div className="stat-grid">{stats.map(({ label, value, icon: Icon, color }) => <div className="panel stat" key={label}>
        <span className={`action-icon tone-${color}`}><Icon size={21} /></span><small>{label}</small><strong>{value.toLocaleString()}</strong>
      </div>)}</div>
      <div className="admin-grid">
        <section className="panel metric-panel">
          <PanelTitle title="Document processing" />
          {(['ready', 'processing', 'queued', 'failed'] as const).map(state => <div className="metric-row" key={state}>
            <span className={`status status-${state}`}>{state}</span>
            <progress aria-label={`${state} documents`} className={`progress-${state}`} value={data.states[state] ?? 0} max={Math.max(1, data.documents)} />
            <strong>{data.states[state] ?? 0}</strong>
          </div>)}
        </section>
        <section className="panel metric-panel">
          <PanelTitle title="Tutor usage by mode" />
          {data.answers ? modes.map(mode => <div className="metric-row" key={mode.id}>
            <span>{mode.title}</span>
            <progress aria-label={`${mode.title} replies`} value={data.modes[mode.id] ?? 0} max={data.answers} /><strong>{data.modes[mode.id] ?? 0}</strong>
          </div>) : <Empty title="No tutor activity yet" description="Usage appears after students receive replies." icon={<MessagesSquare size={21} />} />}
        </section>
      </div>
    </>}
  </>
}

type Edit = {
  type: 'subject' | 'chapter' | 'topic'
  item?: Subject | Chapter | Topic
  parent?: string
  delete?: boolean
}

export function Curriculum() {
  const catalog = useCatalog()
  const cache = useQueryClient()
  const [edit, setEdit] = useState<Edit | null>(null)
  const [expanded, setExpanded] = useState<string[]>([])
  const toggle = (id: string) => setExpanded(previous =>
    previous.includes(id) ? previous.filter(item => item !== id) : [...previous, id])

  return <>
    <PageTitle title="Curriculum" action={<Button onClick={() => setEdit({ type: 'subject' })}><Plus size={18} /> New subject</Button>}>Organize subjects, chapters, and topics for your students.</PageTitle>
    <ErrorLine error={catalog.error} />
    {catalog.isPending ? <Loading /> : catalog.data?.length ? <div className="curriculum-list">
      {catalog.data.map(subject => <section key={subject.id} className="panel curriculum-panel">
        <div className="curriculum-head">
          <button className="curriculum-toggle" onClick={() => toggle(subject.id)} aria-expanded={expanded.includes(subject.id)}>
            <SubjectIcon name={subject.name} color={subject.color} /><span><strong>{subject.name}</strong><small>{subject.chapters.length} chapters · {subject.material_count} materials</small></span>
            <ChevronDown size={18} />
          </button>
          <button className="icon-button" title="Edit subject" aria-label={`Edit ${subject.name}`} onClick={() => setEdit({ type: 'subject', item: subject })}><Pencil size={17} /></button>
          <button className="icon-button destructive-icon" title="Delete subject" aria-label={`Delete ${subject.name}`} onClick={() => setEdit({ type: 'subject', item: subject, delete: true })}><Trash2 size={17} /></button>
        </div>
        {expanded.includes(subject.id) && <div className="curriculum-body">
          {subject.description && <p className="muted">{subject.description}</p>}
          {subject.chapters.map(chapter => <div key={chapter.id} className="chapter-group">
            <div className="category-row"><BookOpen size={17} /><strong>{chapter.name}</strong>
              <button className="icon-button" aria-label={`Edit ${chapter.name}`} onClick={() => setEdit({ type: 'chapter', item: chapter })}><Pencil size={16} /></button>
              <button className="icon-button destructive-icon" aria-label={`Delete ${chapter.name}`} onClick={() => setEdit({ type: 'chapter', item: chapter, delete: true })}><Trash2 size={16} /></button>
            </div>
            {chapter.topics.map(topic => <div key={topic.id} className="category-row category-topic"><span>{topic.name}</span>
              <button className="icon-button" aria-label={`Edit ${topic.name}`} onClick={() => setEdit({ type: 'topic', item: topic })}><Pencil size={16} /></button>
              <button className="icon-button destructive-icon" aria-label={`Delete ${topic.name}`} onClick={() => setEdit({ type: 'topic', item: topic, delete: true })}><Trash2 size={16} /></button>
            </div>)}
            <Button variant="ghost" onClick={() => setEdit({ type: 'topic', parent: chapter.id })}><Plus size={16} /> Add topic</Button>
          </div>)}
          <Button variant="secondary" onClick={() => setEdit({ type: 'chapter', parent: subject.id })}><Plus size={16} /> Add chapter</Button>
        </div>}
      </section>)}
    </div> : !catalog.isError && <Empty title="Your curriculum is empty" description="Create a subject to start organizing study materials."
      actions={<Button onClick={() => setEdit({ type: 'subject' })}><Plus size={17} /> Create subject</Button>} />}
    {edit && <CategoryDialog edit={edit} close={() => setEdit(null)} done={() => {
      setEdit(null)
      void cache.invalidateQueries({ queryKey: ['catalog'] })
      void cache.invalidateQueries({ queryKey: ['overview'] })
    }} />}
  </>
}

const colors: Color[] = ['indigo', 'mint', 'peach', 'sky', 'rose']
const categoryPaths = { subject: 'subjects', chapter: 'chapters', topic: 'topics' }

function CategoryDialog({ edit, close, done }: { edit: Edit; close: () => void; done: () => void }) {
  const subject = edit.type === 'subject' ? edit.item as Subject | undefined : undefined
  const [color, setColor] = useState<Color>(subject?.color ?? 'indigo')
  const mutation = useMutation({
    mutationFn: (body?: unknown) => {
      const collection = categoryPaths[edit.type]
      const path = edit.item ? `/admin/${collection}/${edit.item.id}`
        : edit.type === 'subject' ? '/admin/subjects' : edit.type === 'chapter'
          ? `/admin/subjects/${edit.parent}/chapters` : `/admin/chapters/${edit.parent}/topics`
      return api(path, json(edit.delete ? 'DELETE' : edit.item ? 'PUT' : 'POST', body))
    },
    onSuccess: done,
  })
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    mutation.mutate(edit.delete ? undefined : {
      name: String(data.get('name')).trim(),
      ...(edit.type === 'subject' ? { description: String(data.get('description')), color } : {}),
    })
  }
  return <Modal title={`${edit.delete ? 'Delete' : edit.item ? 'Edit' : 'New'} ${edit.type}`} onClose={close} busy={mutation.isPending}>
    <form className="form-stack" onSubmit={submit}>
      {edit.delete ? <p className="muted">Remove “{edit.item?.name}” from the curriculum? Related curriculum entries may also be removed.</p> : <>
        <label className="field">Name<input name="name" defaultValue={edit.item?.name} required maxLength={120} /></label>
        {edit.type === 'subject' && <>
          <label className="field">Description<textarea name="description" defaultValue={subject?.description} rows={3} maxLength={600} /></label>
          <Select label="Color" value={color} onChange={value => setColor(value as Color)}>{colors.map(item => <option key={item} value={item}>{item}</option>)}</Select>
        </>}
      </>}
      <ErrorLine error={mutation.error} />
      {edit.delete ? <div className="form-footer"><Button variant="secondary" disabled={mutation.isPending} onClick={close}>Cancel</Button>
        <Button variant="danger" type="submit" disabled={mutation.isPending}>Delete {edit.type}</Button></div> :
        <FormFooter cancel={close} submit={edit.item ? 'Save changes' : `Create ${edit.type}`} busy={mutation.isPending} />}
    </form>
  </Modal>
}

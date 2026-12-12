import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { GraduationCap } from 'lucide-react'
import { type FormEvent, useState } from 'react'

import { api, json } from '../api'
import { Button, Empty, ErrorLine, FormFooter, Loading, Modal, PageTitle, Pager, Select } from '../components/ui'
import type { Assignment, Material, Student, Subject } from '../types'
import { useCatalog } from './Student'

const PAGE_SIZE = 50

export function Students() {
  const [offset, setOffset] = useState(0)
  const [target, setTarget] = useState<Student | null>(null)
  const catalog = useCatalog()
  const cache = useQueryClient()
  const query = useQuery({
    queryKey: ['students', offset],
    queryFn: () => api<Student[]>(`/admin/students?offset=${offset}&limit=${PAGE_SIZE}`),
  })
  const status = useMutation({
    mutationFn: (student: Student) => api(`/admin/students/${student.id}`, json('PATCH', { active: !student.active })),
    onSuccess: () => void cache.invalidateQueries({ queryKey: ['students'] }),
  })
  return <>
    <PageTitle title="Students">Manage student access and assign subjects or individual materials.</PageTitle>
    <ErrorLine error={query.error ?? catalog.error ?? status.error} />
    {query.isPending ? <Loading /> : query.data?.length ? <>
      <div className="panel table-wrap"><table>
        <thead><tr><th>Student</th><th>Status</th><th>Access</th></tr></thead>
        <tbody>{query.data.map(student => <tr key={student.id}>
          <td><div className="table-name"><span className="avatar">{student.name.slice(0, 2).toUpperCase()}</span><span><strong>{student.name}</strong><small>{student.email}</small></span></div></td>
          <td><span className={`status status-${student.active ? 'ready' : 'failed'}`}>{student.active ? 'Active' : 'Disabled'}</span></td>
          <td><div className="table-actions"><Button variant="secondary" onClick={() => setTarget(student)}>Assignments</Button>
            <Button variant="ghost" disabled={status.isPending} onClick={() => status.mutate(student)}>{student.active ? 'Disable' : 'Enable'}</Button></div></td>
        </tr>)}</tbody>
      </table></div>
      <Pager offset={offset} count={query.data.length} size={PAGE_SIZE} onChange={setOffset} />
    </> : !query.isError && <><Empty title={offset ? 'No students on this page' : 'No students yet'} description="Registered students appear here." icon={<GraduationCap size={24} />} />
      {offset > 0 && <Pager offset={offset} count={0} size={PAGE_SIZE} onChange={setOffset} />}</>}
    {target && <Assignments student={target} catalog={catalog.data ?? []} close={() => setTarget(null)} />}
  </>
}

function Assignments({ student, catalog, close }: { student: Student; catalog: Subject[]; close: () => void }) {
  const assignments = useQuery({
    queryKey: ['assignments', student.id],
    queryFn: () => api<Assignment[]>(`/admin/students/${student.id}/assignments`),
  })
  const [subjectId, setSubjectId] = useState(catalog[0]?.id ?? '')
  const assignment = assignments.data?.find(item => item.subject_id === subjectId)
  return <Modal title={`Assignments for ${student.name}`} onClose={close} wide>
    <ErrorLine error={assignments.error} />
    {assignments.isPending ? <Loading /> : !catalog.length ? <Empty title="Create a subject first" /> : <>
      <div className="assigned-list">{assignments.data?.map(item => <button key={item.subject_id} type="button" onClick={() => setSubjectId(item.subject_id)}
        className={item.subject_id === subjectId ? 'chosen' : ''}>{catalog.find(subject => subject.id === item.subject_id)?.name ?? 'Subject'}</button>)}</div>
      <Select label="Subject" onChange={setSubjectId} value={subjectId}>{catalog.map(subject => <option value={subject.id} key={subject.id}>{subject.name}</option>)}</Select>
      {!assignments.isError && subjectId && <AssignmentForm key={JSON.stringify([subjectId, assignment])}
        studentId={student.id} subjectId={subjectId} assignment={assignment} close={close} />}
    </>}
  </Modal>
}

function AssignmentForm({ studentId, subjectId, assignment, close }: {
  studentId: string; subjectId: string; assignment?: Assignment; close: () => void
}) {
  const cache = useQueryClient()
  const [all, setAll] = useState(assignment?.all_materials ?? true)
  const [ids, setIds] = useState(assignment?.document_ids ?? [])
  const [notice, setNotice] = useState('')
  const files = useQuery({
    queryKey: ['assignment-materials', subjectId], enabled: !all,
    queryFn: () => api<Material[]>(`/admin/subjects/${subjectId}/documents`),
  })
  const change = useMutation({
    mutationFn: (remove: boolean) => api(`/admin/students/${studentId}/assignments/${subjectId}`,
      remove ? json('DELETE') : json('PUT', { all_materials: all, document_ids: all ? [] : ids })),
    onSuccess: (_, removed) => {
      setNotice(removed ? 'Assignment removed.' : 'Assignment saved.')
      void cache.invalidateQueries({ queryKey: ['assignments', studentId] })
    },
  })
  function submit(event: FormEvent) {
    event.preventDefault()
    change.mutate(false)
  }
  return <form className="form-stack assignment-form" onSubmit={submit}>
    <label className="check-label"><input type="checkbox" checked={all} onChange={event => setAll(event.target.checked)} /> Assign all current and future materials</label>
    {!all && <div className="assignment-files">
      {files.isPending ? <Loading /> : files.data?.map(file => <label className="check-label" key={file.id}>
        <input type="checkbox" checked={ids.includes(file.id)} onChange={event => setIds(previous =>
          event.target.checked ? [...previous, file.id] : previous.filter(id => id !== file.id))} />{file.title}
      </label>)}
      {files.data?.length === 0 && <p className="muted">This subject has no documents.</p>}
    </div>}
    <ErrorLine error={change.error ?? files.error} />
    {notice && <p className="notice" role="status">{notice}</p>}
    {assignment && <Button variant="ghost" disabled={change.isPending} onClick={() => change.mutate(true)}>Remove assignment</Button>}
    <FormFooter cancel={close} submit={assignment ? 'Save changes' : 'Assign subject'} busy={change.isPending} />
  </form>
}

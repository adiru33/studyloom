import {
  Atom, BookOpen, Calculator, ChevronDown, ChevronLeft, ChevronRight, CircleAlert, FileText,
  FlaskConical, Leaf, LoaderCircle, Monitor, X,
} from 'lucide-react'
import {
  type ButtonHTMLAttributes, type FormEvent, type ReactNode, useEffect, useId, useRef,
} from 'react'

import { errorText } from '../api'
import type { Color, Scope, Subject } from '../types'

export function Button({ children, variant = 'primary', className = '', type = 'button', ...props }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'ghost' | 'danger' }) {
  return <button type={type} className={`button button-${variant} ${className}`} {...props}>{children}</button>
}

export function ErrorLine({ error }: { error: unknown }) {
  if (!error) return null
  return <div className="error-line" role="alert"><CircleAlert size={17} />{typeof error === 'string' ? error : errorText(error)}</div>
}

export function Loading({ label = 'Loading…' }: { label?: string }) {
  return <div className="loading" role="status"><LoaderCircle className="spin" size={18} />{label}</div>
}

export function Empty({ title, description, icon, actions }: {
  title: string; description?: string; icon?: ReactNode; actions?: ReactNode
}) {
  return <div className="empty">
    <span className="empty-icon">{icon ?? <BookOpen size={21} />}</span>
    <strong>{title}</strong>{description && <p>{description}</p>}{actions}
  </div>
}

export function PageTitle({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return <div className="page-title"><div><h1>{title}</h1>{children && <p>{children}</p>}</div>{action}</div>
}

export function PanelTitle({ title, action }: { title: string; action?: ReactNode }) {
  return <div className="panel-title"><h2>{title}</h2>{action}</div>
}

export function SubjectIcon({ name, color = 'indigo', size = 20 }: { name: string; color?: Color; size?: number }) {
  const icon = name.toLowerCase()
  const Icon = icon.includes('physic') ? Atom : icon.includes('math') ? Calculator :
    icon.includes('bio') ? Leaf : icon.includes('chem') ? FlaskConical :
    icon.includes('comput') ? Monitor : BookOpen
  return <span className={`subject-icon tone-${color}`}><Icon size={size} strokeWidth={1.9} /></span>
}

export function FileIcon({ kind }: { kind: string }) {
  return <span className={`file-icon file-${kind}`}><FileText size={19} /></span>
}

export function Select({ label, children, value, onChange, required, disabled }: {
  label: string; children: ReactNode; value: string; onChange: (value: string) => void
  required?: boolean; disabled?: boolean
}) {
  const id = useId()
  return <div className="field"><label htmlFor={id}>{label}</label><span className="select-wrap">
    <select id={id} value={value} onChange={e => onChange(e.target.value)} required={required} disabled={disabled}>{children}</select>
    <ChevronDown aria-hidden size={16} />
  </span></div>
}

export function ScopeFields({ catalog, value, onChange, disableSubject }: {
  catalog: Subject[]; value: Scope; onChange: (scope: Scope) => void; disableSubject?: boolean
}) {
  const subject = catalog.find(item => item.id === value.subject_id)
  const chapter = subject?.chapters.find(item => item.id === value.chapter_id)
  return <div className="scope-fields">
    <Select label="Subject" value={value.subject_id} required disabled={disableSubject}
      onChange={subject_id => onChange({ subject_id, chapter_id: null, topic_id: null })}>
      <option value="">Select subject</option>
      {catalog.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
    </Select>
    <Select label="Chapter" value={value.chapter_id ?? ''} disabled={!subject?.chapters.length}
      onChange={chapter_id => onChange({ ...value, chapter_id: chapter_id || null, topic_id: null })}>
      <option value="">All chapters</option>
      {subject?.chapters.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
    </Select>
    <Select label="Topic" value={value.topic_id ?? ''} disabled={!chapter?.topics.length}
      onChange={topic_id => onChange({ ...value, topic_id: topic_id || null })}>
      <option value="">All topics</option>
      {chapter?.topics.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
    </Select>
  </div>
}

export function Modal({ title, onClose, children, wide, busy }: {
  title: string; onClose: () => void; children: ReactNode; wide?: boolean; busy?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])
  return <dialog ref={ref} aria-labelledby={id} className={wide ? 'modal modal-wide' : 'modal'}
    onCancel={event => { event.preventDefault(); if (!busy) onClose() }}
    onClick={event => { if (event.target === ref.current && !busy) {
      const bounds = ref.current.getBoundingClientRect()
      if (event.clientX < bounds.left || event.clientX > bounds.right ||
          event.clientY < bounds.top || event.clientY > bounds.bottom) onClose()
    } }}>
    <div className="modal-heading"><h2 id={id}>{title}</h2>
      <button className="icon-button" aria-label="Close dialog" onClick={onClose} disabled={busy}><X size={20} /></button>
    </div>{children}
  </dialog>
}

export function FormFooter({ cancel, submit, busy }: { cancel: () => void; submit: string; busy?: boolean }) {
  return <div className="form-footer">
    <Button variant="secondary" onClick={cancel} disabled={busy}>Cancel</Button>
    <Button type="submit" disabled={busy}>{busy && <LoaderCircle className="spin" size={16} />}{submit}</Button>
  </div>
}

export function stopSubmit(event: FormEvent) {
  event.preventDefault()
}

export function Pager({ offset, count, size, onChange }: {
  offset: number; count: number; size: number; onChange: (offset: number) => void
}) {
  return <div className="pager">
    <span>{count ? `${offset + 1}–${offset + count}` : 'No results'}</span>
    <Button variant="secondary" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - size))} aria-label="Previous page"><ChevronLeft size={17} /></Button>
    <Button variant="secondary" disabled={count < size} onClick={() => onChange(offset + size)} aria-label="Next page"><ChevronRight size={17} /></Button>
  </div>
}

export function formatDate(value: string) {
  return new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' }).format(new Date(value))
}

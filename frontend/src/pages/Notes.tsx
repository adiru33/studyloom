import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Bookmark, ChevronRight, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import { api, json } from '../api'
import { MessageBody, SourceDialog } from '../components/Answer'
import { Empty, ErrorLine, formatDate, Loading, PageTitle } from '../components/ui'
import type { Citation } from '../types'
import { useNotes } from './Student'

export function Notes() {
  const notes = useNotes()
  const cache = useQueryClient()
  const [citation, setCitation] = useState<Citation | null>(null)
  const remove = useMutation({
    mutationFn: (id: string) => api(`/notes/${id}`, json('DELETE')),
    onSuccess: () => {
      void cache.invalidateQueries({ queryKey: ['notes'] })
      void cache.invalidateQueries({ queryKey: ['thread'] })
    },
  })
  return <>
    <PageTitle title="Saved notes">Keep useful explanations within reach for revision.</PageTitle>
    <ErrorLine error={notes.error ?? remove.error} />
    {notes.isPending ? <Loading /> : notes.data?.length ? <div className="notes-grid">
      {notes.data.map(note => <article className="panel note-card" key={note.id}>
        <div className="note-head"><span className="action-icon tone-peach"><Bookmark size={18} /></span>
          <div><h2>{note.title}</h2><small>Saved {formatDate(note.saved_at)}</small></div>
          <button className="icon-button destructive-icon" aria-label={`Remove note ${note.title}`} disabled={remove.isPending} onClick={() => remove.mutate(note.id)}><Trash2 size={17} /></button>
        </div>
        <MessageBody content={note.content} citations={note.citations} onSource={setCitation} />
        <Link className="text-link" to={`/assistant/${note.conversation_id}`}>Open conversation <ChevronRight size={15} /></Link>
      </article>)}
    </div> : !notes.isError && <Empty title="No saved explanations yet" description="Save a helpful tutor response to review it here." icon={<Bookmark size={21} />} />}
    {citation && <SourceDialog citation={citation} onClose={() => setCitation(null)} />}
  </>
}

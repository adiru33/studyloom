import { useQuery } from '@tanstack/react-query'
import { api } from './api'
import type { NoteInbox } from './types'

export function useNoteInbox(enabled = true) {
  return useQuery({
    queryKey: ['note-inbox'],
    queryFn: () => api<NoteInbox>('/notifications'),
    enabled,
    refetchInterval: 12000,
  })
}

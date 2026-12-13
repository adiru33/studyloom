export type User = { id: string; name: string; email: string; role: 'admin' | 'student' }
export type Student = User & { active: boolean }
export type Color = 'indigo' | 'mint' | 'peach' | 'sky' | 'rose'
export type Topic = { id: string; name: string }
export type Chapter = Topic & { topics: Topic[] }
export type Subject = Topic & {
  description: string
  color: Color
  chapters: Chapter[]
  material_count: number
}
export type Scope = {
  subject_id: string
  chapter_id: string | null
  topic_id: string | null
}
export type Material = Scope & {
  id: string
  title: string
  filename: string
  file_type: 'pdf' | 'docx' | 'pptx' | 'txt'
  status: 'queued' | 'processing' | 'ready' | 'failed'
  version: number
  details: { pages?: number; slides?: number; chunks?: number }
  error?: string | null
  created_at: string
  student_note?: boolean
  shared?: boolean
  contributor?: string | null
}
export type NoteActivity = {
  id: string
  title: string
  subject_id: string
  subject_name: string
  author_name: string
  created_at: string
  read: boolean
}
export type NoteInbox = { unread: number; items: NoteActivity[] }
export type Job = Pick<Material, 'version' | 'created_at' | 'error'> & {
  id: string
  attempts: number
  status: Material['status'] | 'cancelled'
}
export type Overview = {
  subjects: number; students: number; documents: number; answers: number
  states: Partial<Record<Material['status'], number>>
  modes: Partial<Record<Mode, number>>
}
export type Assignment = {
  subject_id: string
  all_materials: boolean
  document_ids: string[]
}
export type Thread = Scope & { id: string; title: string; updated_at: string }
export type Mode = 'source' | 'explain' | 'detailed' | 'solve' | 'notes' | 'practice' | 'quiz'
export type Citation = {
  position: number
  chunk_id: string | null
  document_id: string | null
  document_title: string
  page: number | null
  section: string | null
  quote: string
}
export type QuizItem = { question: string; answer: string | null; citation: number }
export type Message = {
  id: string
  role: 'assistant' | 'user'
  content: string
  mode: Mode
  created_at: string
  followups: string[]
  insufficient: boolean
  citations: Citation[]
  quiz: QuizItem[]
  saved: boolean
  unavailable: boolean
}
export type ThreadDetail = { conversation: Thread; messages: Message[] }
export type SavedNote = Message & { title: string; saved_at: string; conversation_id: string }
export type TurnResult = { conversation: Thread; message: Message; question: Message | null }
export type Source = {
  document: Material; page: number | null; section: string | null; passages: string[]; excerpt: string
}

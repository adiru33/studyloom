import { FileQuestion, ListChecks, NotebookPen, Search, ScrollText, Sparkles, Sigma } from 'lucide-react'

export const modes = [
  { id: 'source', title: 'Quick answer', icon: Search, prompt: 'Find the answer in my study materials' },
  { id: 'explain', title: 'Explain', icon: Sparkles, prompt: 'Explain a concept from my materials' },
  { id: 'detailed', title: 'Go deeper', icon: ScrollText, prompt: 'Give me a detailed explanation of a concept' },
  { id: 'solve', title: 'Solve a problem', icon: Sigma, prompt: 'Help me solve a problem step by step' },
  { id: 'notes', title: 'Revision notes', icon: NotebookPen, prompt: 'Make revision notes on this topic' },
  { id: 'practice', title: 'Practice', icon: FileQuestion, prompt: 'Give me practice questions on this topic' },
  { id: 'quiz', title: 'Quiz', icon: ListChecks, prompt: 'Quiz me on the key concepts in this topic' },
] as const

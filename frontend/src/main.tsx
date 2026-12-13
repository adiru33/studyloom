import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Route, Routes } from 'react-router-dom'

import { ApiError } from './api'
import { AuthProvider, useAuth } from './auth'
import { Layout } from './components/Layout'
import { Empty, Loading } from './components/ui'
import { AdminHome, Curriculum } from './pages/Admin'
import { Documents } from './pages/Documents'
import { Community, NoteNotifications } from './pages/Community'
import { Login } from './pages/Login'
import { History, StudentHome, SubjectDetail, Subjects } from './pages/Student'
import { Students } from './pages/Students'
import '@fontsource-variable/inter'
import '@fontsource-variable/manrope'
import './style.css'

const Assistant = lazy(() => import('./pages/Assistant').then(module => ({ default: module.Assistant })))
const Notes = lazy(() => import('./pages/Notes').then(module => ({ default: module.Notes })))

const query = new QueryClient({
  defaultOptions: { queries: {
    staleTime: 10000,
    retry: (failures, error) => failures < 1 && (!(error instanceof ApiError) || error.status >= 500),
  } },
})

function App() {
  const { user, pending } = useAuth()
  if (pending) return <div className="full-loading"><Loading label="Opening Studyloom…" /></div>
  if (!user) return <Login />
  return <Routes>
    <Route element={<Layout />}>
      {user.role === 'admin' ? <>
        <Route index element={<AdminHome />} />
        <Route path="subjects" element={<Curriculum />} />
        <Route path="documents" element={<Documents />} />
        <Route path="students" element={<Students />} />
      </> : <>
        <Route index element={<StudentHome />} />
        <Route path="subjects" element={<Subjects />} />
        <Route path="subjects/:subjectId" element={<SubjectDetail />} />
        <Route path="assistant/:threadId?" element={<Suspense fallback={<Loading />}><Assistant /></Suspense>} />
        <Route path="history" element={<History />} />
        <Route path="community" element={<Community />} />
        <Route path="notifications" element={<NoteNotifications />} />
        <Route path="notes" element={<Suspense fallback={<Loading />}><Notes /></Suspense>} />
      </>}
      <Route path="*" element={<Empty title="Page unavailable" actions={<Link className="button button-primary" to="/">Go to overview</Link>} />} />
    </Route>
  </Routes>
}

createRoot(document.getElementById('root')!).render(
  <StrictMode><BrowserRouter><QueryClientProvider client={query}><AuthProvider><App /></AuthProvider></QueryClientProvider></BrowserRouter></StrictMode>,
)

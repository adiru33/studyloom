import { useQueryClient } from '@tanstack/react-query'
import { createContext, type ReactNode, useContext, useEffect, useState } from 'react'

import { api, errorText, json, refresh, setAccess } from './api'
import type { User } from './types'

type AuthState = {
  user: User | null; pending: boolean; problem: string; restore: () => void
  authenticate: (data: { email: string; password: string; name?: string }) => Promise<void>
  signOut: () => Promise<void>
}
const Auth = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const cache = useQueryClient()
  const [user, setUser] = useState<User | null>(null)
  const [pending, setPending] = useState(true)
  const [problem, setProblem] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let current = true
    const expired = () => {
      setAccess(null)
      cache.clear()
      setUser(null)
    }
    window.addEventListener('studyloom-session-expired', expired)
    refresh().then(auth => {
      if (current) setUser(auth?.user ?? null)
    }).catch(error => {
      if (current) setProblem(errorText(error))
    }).finally(() => {
      if (current) setPending(false)
    })
    return () => {
      current = false
      window.removeEventListener('studyloom-session-expired', expired)
    }
  }, [attempt, cache])

  async function authenticate(data: { email: string; password: string; name?: string }) {
    const auth = await api<{ access_token: string; user: User }>(
      data.name ? '/auth/register' : '/auth/login', json('POST', data),
    )
    cache.clear()
    setAccess(auth.access_token)
    setUser(auth.user)
  }

  async function signOut() {
    await api('/auth/logout', json('POST'))
    setAccess(null)
    cache.clear()
    setUser(null)
  }

  const restore = () => {
    setPending(true)
    setProblem('')
    setAttempt(value => value + 1)
  }

  return <Auth.Provider value={{ user, pending, problem, restore, authenticate, signOut }}>
    {children}
  </Auth.Provider>
}

export function useAuth() {
  const auth = useContext(Auth)
  if (!auth) throw new Error('Authentication requires its provider.')
  return auth
}

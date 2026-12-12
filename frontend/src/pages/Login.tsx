import { useQuery } from '@tanstack/react-query'
import { BookOpen, Eye, EyeOff, Fingerprint, Sparkles } from 'lucide-react'
import { type FormEvent, useState } from 'react'

import { api } from '../api'
import { useAuth } from '../auth'
import { Brand } from '../components/Layout'
import { Button, ErrorLine } from '../components/ui'

export function Login() {
  const { authenticate, problem, restore } = useAuth()
  const config = useQuery({
    queryKey: ['auth-config'],
    queryFn: () => api<{ registration_open: boolean }>('/auth/config'),
  })
  const [register, setRegister] = useState(false)
  const [show, setShow] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true)
    setError(null)
    try {
      await authenticate({
        email: String(fields.get('email')), password: String(fields.get('password')),
        ...(register ? { name: String(fields.get('name')).trim() } : {}),
      })
    } catch (err) { setError(err) } finally { setBusy(false) }
  }

  return <div className="login-layout">
    <div className="login-main">
      <Brand />
      <div className="login-form">
        <span className="auth-icon"><Fingerprint size={26} /></span>
        <h1>{register ? 'Create your account' : 'Welcome to Studyloom'}</h1>
        <p>{register ? 'Create a student account to access your assigned materials.' : 'Sign in to your learning workspace.'}</p>
        {problem && <><ErrorLine error={problem} /><Button variant="ghost" onClick={restore}>Retry session check</Button></>}
        <form onSubmit={submit} className="form-stack">
          {register && <label className="field">Full name<input name="name" autoComplete="name" maxLength={100} required /></label>}
          <label className="field">Email address<input type="email" name="email" autoComplete="email" placeholder="you@example.com" maxLength={254} required /></label>
          <div className="field"><label htmlFor="login-password">Password</label><span className="password-field">
            <input id="login-password" name="password" aria-describedby={register ? "password-length" : undefined} type={show ? 'text' : 'password'}
              autoComplete={register ? 'new-password' : 'current-password'} minLength={register ? 12 : 1} maxLength={128} required />
            <button type="button" className="icon-button" aria-label={show ? 'Hide password' : 'Show password'} onClick={() => setShow(!show)}>{show ? <EyeOff size={18} /> : <Eye size={18} />}</button>
          </span>{register && <small id="password-length">Use at least 12 characters.</small>}</div>
          <ErrorLine error={error} />
          <Button type="submit" disabled={busy}>{busy ? 'Please wait…' : register ? 'Create account' : 'Sign in'}</Button>
        </form>
        {config.data?.registration_open && <div className="switch-auth">
          {register ? 'Already have an account?' : 'New to Studyloom?'} <button type="button" onClick={() => { setRegister(!register); setError(null) }}>
            {register ? 'Sign in' : 'Create a student account'}
          </button>
        </div>}
      </div>
    </div>
    <aside className="login-aside">
      <div className="login-art" aria-hidden />
      <div className="login-caption"><BookOpen size={26} /><h2>Study from the source.</h2>
        <p>Ask questions, practice concepts, and find the exact passage behind an explanation.</p>
        <span><Sparkles size={16} /> Grounded in your course materials</span>
      </div>
    </aside>
  </div>
}

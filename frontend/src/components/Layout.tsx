import {
  Bell, BookOpen, Bookmark, ChartNoAxesCombined, ChevronRight, FileStack, GraduationCap,
  House, LogOut, Menu, MessagesSquare, NotebookPen, Sparkles, X,
} from 'lucide-react'
import { useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'

import { useAuth } from '../auth'
import { useNoteInbox } from '../community'
import { ErrorLine } from './ui'

const studentNav = [
  { path: '/', title: 'Overview', icon: House },
  { path: '/subjects', title: 'My subjects', icon: BookOpen },
  { path: '/assistant', title: 'AI tutor', icon: Sparkles },
  { path: '/community', title: 'Class notes', icon: NotebookPen },
  { path: '/history', title: 'Study history', icon: MessagesSquare },
  { path: '/notes', title: 'Saved notes', icon: Bookmark },
]
const adminNav = [
  { path: '/', title: 'Overview', icon: ChartNoAxesCombined },
  { path: '/subjects', title: 'Curriculum', icon: BookOpen },
  { path: '/documents', title: 'Document library', icon: FileStack },
  { path: '/students', title: 'Students', icon: GraduationCap },
]

export function Brand() {
  return <Link className="brand" to="/"><span className="brand-mark"><BookOpen size={21} strokeWidth={2.15} /></span><span>Studyloom<span className="brand-period">.</span></span></Link>
}

export function Layout() {
  const { user, signOut } = useAuth()
  const inbox = useNoteInbox(user?.role === 'student')
  const unread = inbox.data?.unread ?? 0
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const [menu, setMenu] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  if (!user) return null
  const navigation = user.role === 'admin' ? adminNav : studentNav
  const section = navigation.find(n => n.path === '/' ? pathname === '/' : pathname.startsWith(n.path))
  const initials = user.name.split(/\s+/).slice(0, 2).map(word => word[0]).join('').toUpperCase()

  async function leave() {
    setBusy(true)
    setError(null)
    try { await signOut(); navigate('/', { replace: true }) } catch (err) { setError(err) } finally { setBusy(false) }
  }

  return <div className="app-shell">
    <a className="skip-link" href="#main">Skip to content</a>
    {menu && <button className="nav-overlay" aria-label="Close navigation" onClick={() => setMenu(false)} />}
    <aside className={`sidebar ${menu ? 'sidebar-open' : ''}`}>
      <div className="sidebar-head"><Brand /><button className="icon-button nav-close" aria-label="Close menu" onClick={() => setMenu(false)}><X size={21} /></button></div>
      <div className="workspace-label">{user.role === 'admin' ? 'Administration' : 'Workspace'}</div>
      <nav aria-label="Main navigation">
        {navigation.map(({ path, title, icon: Icon }) => <NavLink key={path} to={path} end={path === '/'}
          onClick={() => setMenu(false)}><Icon strokeWidth={1.8} size={19} /><span>{title}</span></NavLink>)}
      </nav>
      <div className="sidebar-bottom">
        <ErrorLine error={error} />
        <div className="account"><span className="avatar" aria-hidden>{initials}</span>
          <span className="account-name"><strong>{user.name}</strong><small>{user.role === 'admin' ? 'Administrator' : 'Student'}</small></span>
          <button onClick={leave} disabled={busy} aria-label="Sign out" title="Sign out" className="icon-button"><LogOut size={18} /></button>
        </div>
      </div>
    </aside>
    <div className="app-body">
      <header className="topbar">
        <button type="button" className="icon-button nav-toggle" aria-label="Open menu" aria-expanded={menu} onClick={() => setMenu(!menu)}><Menu size={22} /></button>
        <div className="breadcrumbs"><Link to="/">Workspace</Link><ChevronRight size={15} /><span>{section?.title ?? (pathname === '/notifications' ? 'Notifications' : 'Page')}</span></div>
        {user.role === 'student' && <Link className="icon-button notification-bell" to="/notifications"
          aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'} title="Notifications">
          <Bell size={19} />{unread > 0 && <span aria-hidden>{unread > 99 ? '99+' : unread}</span>}
        </Link>}
        <span className="topbar-avatar avatar" title={user.name} aria-label={user.name}>{initials}</span>
      </header>
      <main id="main" className="main-content" tabIndex={-1}><Outlet /></main>
    </div>
  </div>
}

import { useEffect, useState } from 'react'
import { Building2, LockKeyhole } from 'lucide-react'
import { Home, Submit, Track } from './pages/Public'
import { Officer } from './pages/Officer'
import { useQuery } from './api'

const currentPath = () => window.location.hash.slice(1) || '/'

export default function App() {
  const [path, setPath] = useState(currentPath)
  const [session, setSession] = useState<{ token: string; officer: string }>()
  const health = useQuery<{ status: string }>('/health')
  const officerArea = path === '/officer' || path.startsWith('/officer/')
  useEffect(() => {
    const changed = () => { setPath(currentPath()); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', changed)
    return () => window.removeEventListener('hashchange', changed)
  }, [])

  return <div className="app">
    <a className="skip-link" href="#main-content" onClick={event => {
      event.preventDefault()
      document.getElementById('main-content')?.focus()
    }}>Skip to content</a>
    <div className="utility"><div className="shell utility-inner">
      <span className="prototype-label">Academic prototype</span>
      <span className="utility-context">Case Study 137 <span aria-hidden="true">/</span> Variant B</span>
    </div></div>
    <header className="masthead"><div className="shell masthead-inner">
      <a className="brand" href="#/">
        <span className="brand-mark"><Building2 size={25} strokeWidth={1.7} aria-hidden="true" /></span>
        <span><strong>CityCare Portal</strong><small>Sanitation Grievance System</small></span>
      </a>
      <a className="officer-link" href="#/officer"><LockKeyhole size={16} /><span>{session ? 'Officer workspace' : 'Officer access'}</span></a>
    </div></header>
    <div className="nav-strip"><div className="shell nav-inner">
      <nav aria-label="Resident services">{[['/', 'Home'], ['/submit', 'Submit Grievance'], ['/track', 'Track Ticket']].map(([link, title]) =>
        <a href={`#${link}`} key={link} aria-current={path === link ? 'page' : undefined}>{title}</a>)}</nav>
      <span className="system-state" role="status"><span data-live={health.data?.status === 'ready'} />
        {health.loading ? 'Checking service' : health.data?.status === 'ready' ? 'Service online' : 'Service unavailable'}</span>
    </div></div>
    <main id="main-content" tabIndex={-1}>
      {officerArea ? <Officer path={path} session={session} setSession={setSession} />
        : path === '/submit' ? <Submit /> : path === '/track' ? <Track /> : <Home />}
    </main>
    <footer className="portal-footer"><div className="shell footer-inner">
      <div><strong>CityCare Portal</strong><p>Academic prototype for Indore sanitation services.</p></div>
      <a href="https://creativecommons.org/licenses/by-sa/3.0/" title="Rajwada Palace photograph by Bernard Gagnon">Photography licence · CC BY-SA 3.0</a>
    </div></footer>
  </div>
}

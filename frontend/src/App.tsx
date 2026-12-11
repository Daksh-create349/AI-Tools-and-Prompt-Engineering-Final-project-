import { useEffect, useState } from 'react'
import { ArrowUpRight, Building2, Languages, LockKeyhole } from 'lucide-react'
import { Home, Submit, Track } from './pages/Public'
import { Officer } from './pages/Officer'
import { useI18n } from './i18n'
import type { StringKey } from './i18n'

const currentPath = () => window.location.hash.slice(1) || '/'
const links: readonly [string, StringKey][] = [
  ['/', 'navHome'],
  ['/submit', 'navSubmit'],
  ['/track', 'navTrack'],
]

export default function App() {
  const [path, setPath] = useState(currentPath)
  const [session, setSession] = useState<{ token: string; officer: string }>()
  const { lang, setLang, t } = useI18n()
  const officerArea = path === '/officer' || path.startsWith('/officer/')

  useEffect(() => {
    const changed = () => { setPath(currentPath()); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', changed)
    return () => window.removeEventListener('hashchange', changed)
  }, [])

  useEffect(() => {
    const key = officerArea ? 'officerWorkspace' : links.find(([link]) => link === path)?.[1]
    document.title = !key || path === '/' ? t('siteTitleHome') : `${t(key)} | CityCare`
  }, [officerArea, path, lang])

  return <div className="app">
    <a className="skip-link" href="#main-content" onClick={event => {
      event.preventDefault()
      document.getElementById('main-content')?.focus()
    }}>{t('skipToContent')}</a>
    <header className="masthead"><div className="shell masthead-inner">
      <a className="brand" href="#/" aria-label="CityCare home">
        <span className="brand-mark"><Building2 size={24} strokeWidth={1.7} aria-hidden="true" /></span>
        <strong>CityCare<span className="brand-period">.</span></strong>
      </a>
      <nav className="resident-nav" aria-label="Resident services">{links.map(([link, key]) =>
        <a href={`#${link}`} key={link} aria-current={path === link ? 'page' : undefined}>{t(key)}</a>)}</nav>
      <div className="masthead-actions">
        <div className="lang-toggle" role="group" aria-label={t('langSwitchLabel')}>
          <Languages size={15} aria-hidden="true" className="lang-icon" />
          <button type="button" className={lang === 'en' ? 'active' : undefined}
            aria-pressed={lang === 'en'} onClick={() => setLang('en')}>EN</button>
          <button type="button" className={lang === 'hi' ? 'active' : undefined}
            aria-pressed={lang === 'hi'} onClick={() => setLang('hi')}>हिंदी</button>
        </div>
        <a className="officer-link" href="#/officer"><LockKeyhole size={15} aria-hidden="true" />
          {session ? t('officerWorkspace') : t('officerSignIn')}<ArrowUpRight className="officer-arrow" size={14} aria-hidden="true" />
        </a>
      </div>
    </div></header>
    <main id="main-content" tabIndex={-1}>
      {officerArea ? <Officer path={path} session={session} setSession={setSession} />
        : path === '/submit' ? <Submit /> : path === '/track' ? <Track /> : <Home />}
    </main>
    <footer className="portal-footer"><div className="shell footer-inner">
      <div><strong>CityCare<span className="brand-period">.</span></strong><p>{t('footerTagline')}</p></div>
      <nav aria-label="Footer"><a href="#/submit">{t('navSubmit')}</a><a href="#/track">{t('navTrack')}</a><a href="#/officer">{t('officerAccess')}</a></nav>
    </div></footer>
  </div>
}

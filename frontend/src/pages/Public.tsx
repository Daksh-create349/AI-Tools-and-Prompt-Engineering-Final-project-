import { ArrowRight, ClipboardCheck, ClipboardList, FilePlus2, MapPin, Search, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { api, body, label, languages, saveFile, useTask, dateTime } from '../api'
import type { DraftReply, Receipt } from '../api'
import { Badge, Notice, PageTitle } from '../ui'

const photoSource = 'https://commons.wikimedia.org/wiki/File:Rajwada_Palace,_Indore.jpg'
const receiptStorage = 'citycare-latest-receipt'

export function Home() {
  return <>
    <section className="hero" aria-labelledby="home-title">
      <div className="shell hero-grid">
        <div className="hero-content">
          <p className="eyebrow"><MapPin size={16} aria-hidden="true" /> Indore · Madhya Pradesh</p>
          <h1 id="home-title">Sanitation<br className="desktop-break" /> Grievance Portal</h1>
          <p className="hero-summary">Report an issue with waste collection, street cleanliness, or drains. Track its progress from registration to officer review.</p>
          <div className="button-row hero-actions">
            <a className="button button-primary" href="#/submit"><FilePlus2 size={18} aria-hidden="true" /> Submit a grievance <ArrowRight size={17} aria-hidden="true" /></a>
            <a className="button" href="#/track"><Search size={18} aria-hidden="true" /> Track a ticket</a>
          </div>
          <p className="hero-note"><ShieldCheck size={16} aria-hidden="true" /> For synthetic complaints only</p>
        </div>
        <figure className="hero-photo">
          <img src="/rajwada-indore.jpg" alt="The façade of Rajwada Palace in Indore" width={1280} height={881} fetchPriority="high" />
          <figcaption><span><MapPin size={14} aria-hidden="true" /> Rajwada Palace, Indore</span>
            <a href={photoSource} title="Photo by Bernard Gagnon. Resized and cropped for display.">Photo credit</a>
          </figcaption>
        </figure>
      </div>
    </section>
    <section className="shell workflow-overview" aria-labelledby="workflow-heading">
      <h2 id="workflow-heading">How it works</h2>
      <div className="step-grid">
        <article><FilePlus2 aria-hidden="true" /><div><h3>Register a report</h3><p>Describe an invented sanitation issue in English, Hindi or Hinglish.</p></div></article>
        <article><ClipboardList aria-hidden="true" /><div><h3>Save your receipt</h3><p>Keep the ticket ID and private tracking key to check progress.</p></div></article>
        <article><ClipboardCheck aria-hidden="true" /><div><h3>Read the officer’s reply</h3><p>An officer checks the draft before it appears on your ticket.</p></div></article>
      </div>
    </section>
  </>
}

export function Submit() {
  const [language, setLanguage] = useState('english')
  const [description, setDescription] = useState('')
  const [synthetic, setSynthetic] = useState(false)
  const [receipt, setReceipt] = useState<Receipt>()
  const task = useTask()

  return <div className="shell public-page">
    <PageTitle title="Submit a sanitation grievance" description="Describe an invented issue in Indore. A public landmark or synthetic ward helps an officer understand where it is." />
    {receipt ? <section className="panel receipt">
      <Badge value={receipt.status} />
      <h2>Grievance registered</h2>
      <p>Save both details. Your tracking key gives access to the status and any approved reply.</p>
      <dl className="definition-grid"><div><dt>Ticket ID</dt><dd className="mono">{receipt.case_id}</dd></div>
        <div><dt>Private tracking key</dt><dd className="mono">{receipt.tracking_key}</dd></div></dl>
      <div className="button-row"><a href="#/track" className="button button-primary">Track this ticket <ArrowRight size={17} /></a>
        <button type="button" className="button" onClick={() => saveFile(new Blob([
          `CityCare Portal · Academic prototype\nTicket ID: ${receipt.case_id}\nPrivate tracking key: ${receipt.tracking_key}\n`,
        ], { type: 'text/plain' }), `${receipt.case_id}-receipt.txt`)}>Save receipt</button>
        <button type="button" className="text-button" onClick={() => { setReceipt(undefined); setDescription(''); setSynthetic(false) }}>Submit another</button>
      </div>
    </section> : <div className="form-layout">
      <form className="panel form-stack" onSubmit={async event => {
        event.preventDefault()
        const result = await task.run(() => api<Receipt>('/public/grievances', body({
          complaint_text: description.trim(), language, synthetic,
        })))
        if (result) {
          try { sessionStorage.setItem(receiptStorage, JSON.stringify(result.data)) } catch { /* Private storage may be unavailable. */ }
          setReceipt(result.data)
        }
      }}>
        <h2>Grievance details</h2>
        <label className="field"><span>Language</span><select aria-label="Language" value={language} onChange={event => setLanguage(event.target.value)}>
          {languages.map(item => <option value={item} key={item}>{label(item)}</option>)}
        </select></label>
        <label className="field"><span>Describe the sanitation issue</span><textarea aria-label="Describe the sanitation issue" required rows={7} maxLength={8000}
          value={description} onChange={event => setDescription(event.target.value)} aria-describedby="description-help"
          placeholder="Example: A blocked drain near the fictional Sector 2 market entrance has caused shallow water to collect." />
          <small id="description-help">{description.length.toLocaleString('en-IN')} / 8,000 characters</small></label>
        <label className="check-field"><input type="checkbox" required checked={synthetic} onChange={event => setSynthetic(event.target.checked)} />
          <span>I confirm this is an invented grievance for the academic prototype.</span></label>
        {task.error && <Notice error>{task.error}</Notice>}
        <div><button className="button button-primary" disabled={task.pending || !description.trim()}>{task.pending ? 'Registering…' : 'Register grievance'} <ArrowRight size={17} /></button></div>
      </form>
      <aside className="panel guide"><h2>Before you submit</h2>
        <ul><li>Describe what happened and where.</li><li>Use a fictional location and leave out names, phone numbers and email addresses.</li><li>Your ticket will enter an officer’s queue for processing.</li></ul>
      </aside>
    </div>}
  </div>
}

type PublicTicket = { case_id: string; status: string; language: string; created_at: string; updated_at: string; approved_reply?: DraftReply }

function getReceipt(): Partial<Receipt> {
  try { return JSON.parse(sessionStorage.getItem(receiptStorage) ?? '{}') } catch { return {} }
}

export function Track() {
  const [caseId, setCaseId] = useState(() => getReceipt().case_id ?? '')
  const [trackingKey, setTrackingKey] = useState(() => getReceipt().tracking_key ?? '')
  const [ticket, setTicket] = useState<PublicTicket>()
  const task = useTask()

  return <div className="shell public-page">
    <PageTitle title="Track a ticket" description="Enter your ticket ID and private key from the grievance receipt." />
    <div className="form-layout">
      <form className="panel form-stack" onSubmit={async event => {
        event.preventDefault()
        setTicket(undefined)
        const result = await task.run(() => api<PublicTicket>(`/public/grievances/${encodeURIComponent(caseId.trim().toUpperCase())}`,
          { headers: { 'X-Tracking-Key': trackingKey.trim() } }))
        if (result) setTicket(result.data)
      }}>
        <label className="field"><span>Ticket ID</span><input autoComplete="off" pattern="CCG-[0-9]{4}" required maxLength={8}
          value={caseId} onChange={event => { setTicket(undefined); setCaseId(event.target.value.toUpperCase()) }} placeholder="CCG-4000" /></label>
        <label className="field"><span>Private tracking key</span><input required type="password" autoComplete="off" maxLength={32}
          value={trackingKey} onChange={event => { setTicket(undefined); setTrackingKey(event.target.value) }} /></label>
        {task.error && <Notice error>{task.error}</Notice>}
        <div><button className="button button-primary" disabled={task.pending}><Search size={17} /> {task.pending ? 'Looking up…' : 'Look up ticket'}</button></div>
      </form>
      <aside className="panel guide"><h2>What you can see</h2><p>Your ticket status and any reply approved for release by an officer.</p></aside>
    </div>
    {ticket && <section className="panel tracked-result" aria-live="polite">
      <div className="panel-heading"><h2>{ticket.case_id}</h2><Badge value={ticket.status} /></div>
      <dl className="definition-grid"><div><dt>Registered</dt><dd>{dateTime(ticket.created_at)}</dd></div>
        <div><dt>Last updated</dt><dd>{dateTime(ticket.updated_at)}</dd></div><div><dt>Language</dt><dd>{label(ticket.language)}</dd></div></dl>
      {ticket.approved_reply ? <div className="reply-preview"><h3>Officer-approved reply</h3>
        <p>{ticket.approved_reply.message}</p><small>{ticket.approved_reply.transparency_line}</small></div>
        : <p className="muted">An approved reply is not available for this ticket yet.</p>}
    </section>}
  </div>
}

import { Activity, ArrowLeft, ArrowRight, ChartNoAxesColumn, ClipboardList, Files, LayoutDashboard, LockKeyhole, LogOut, Scale, SearchCheck } from 'lucide-react'
import { useState } from 'react'
import { api, body, dateTime, label, languages, statuses, urgencies, useQuery, useTask } from '../api'
import type { Analytics, Detail, Ticket } from '../api'
import { Badge, DataTable, ExportButton, Filter, Notice, Pager, PageTitle, QueryState, SearchField } from '../ui'
import { BatchPage } from './Batch'
import { DecisionLog, FairnessAudit, ModelComparison, UrgencyAnalytics } from './Reports'
import { AssessmentForm } from './Assessment'
import { PreparedReplies } from './PreparedReplies'

const nav = [
  ['/officer', 'Overview', LayoutDashboard], ['/officer/tickets', 'Ticket queue', ClipboardList],
  ['/officer/batch', 'Batch processing', Files], ['/officer/models', 'Model comparison', Activity],
  ['/officer/fairness', 'Fairness audit', Scale], ['/officer/urgency', 'Urgency analytics', ChartNoAxesColumn],
  ['/officer/decisions', 'Decision log', SearchCheck],
] as const
type Session = { token: string; officer: string }

export function Officer({ path, session, setSession }: {
  path: string; session?: Session; setSession: (value: Session | undefined) => void
}) {
  const [credential, setCredential] = useState('')
  const task = useTask()
  if (!session) return <div className="shell public-page">
    <PageTitle title="Officer access" description="Sign in to process tickets, review drafts and view audit records." />
    <form className="panel form-stack compact-form" onSubmit={async event => {
      event.preventDefault()
      const token = credential.trim()
      const result = await task.run(() => api<{ officer_id: string }>('/session', { token }))
      if (result) { setSession({ token, officer: result.data.officer_id }); setCredential('') }
    }}>
      <label className="field"><span>Local officer token</span><input required type="password" autoComplete="off"
        value={credential} onChange={event => setCredential(event.target.value)} /></label>
      {task.error && <Notice error>{task.error}</Notice>}
      <div><button className="button button-primary" disabled={task.pending || !credential.trim()}><LockKeyhole size={17} />
        {task.pending ? 'Signing in…' : 'Sign in'}</button></div>
    </form>
  </div>

  const token = session.token
  const reviewId = path.match(/^\/officer\/tickets\/(CCG-[0-9]{4})$/)?.[1]
  let page
  if (reviewId) page = <Review key={reviewId} token={token} id={reviewId} />
  else if (path === '/officer/tickets') page = <Queue token={token} />
  else if (path === '/officer/prepared-replies') page = <PreparedReplies token={token} />
  else if (path === '/officer/batch') page = <BatchPage token={token} />
  else if (path === '/officer/models') page = <ModelComparison token={token} />
  else if (path === '/officer/fairness') page = <FairnessAudit token={token} />
  else if (path === '/officer/urgency') page = <UrgencyAnalytics token={token} />
  else if (path === '/officer/decisions') page = <DecisionLog token={token} />
  else page = <Overview token={token} />

  return <div className="shell workspace">
    <aside className="sidebar"><div className="sidebar-heading"><strong>Officer workspace</strong><small>{session.officer}</small></div>
      <nav aria-label="Officer workspace">{nav.map(([link, title, ItemIcon]) =>
        <a key={link} href={`#${link}`} aria-current={path === link || ((reviewId || path === '/officer/prepared-replies') && link === '/officer/tickets') ? 'page' : undefined}>
          <ItemIcon size={17} aria-hidden="true" /> {title}
        </a>)}</nav>
      <button type="button" className="text-button signout" onClick={() => setSession(undefined)}><LogOut size={17} /> Sign out</button>
    </aside>
    <div className="workspace-content">{page}</div>
  </div>
}

function QueueTable({ tickets }: { tickets: Ticket[] }) {
  return <DataTable headers={['Ticket ID', 'Status', 'Urgency', 'Language', 'Assigned queue', 'Updated', 'Action']}
    rows={tickets.map(ticket => ({
      key: ticket.case_id, cells: [
        <a className="table-link mono" href={`#/officer/tickets/${ticket.case_id}`}>{ticket.case_id}</a>,
        <Badge value={ticket.status} />, <Badge value={ticket.urgency} />, label(ticket.language),
        ticket.current_queue ?? '—', dateTime(ticket.updated_at),
        <a className="text-button" href={`#/officer/tickets/${ticket.case_id}`}>Open <ArrowRight size={15} /></a>,
      ],
    }))} empty="No tickets match these filters." />
}

function Overview({ token }: { token: string }) {
  const stats = useQuery<Analytics>('/analytics', token)
  const recent = useQuery<Ticket[]>('/grievances?limit=5', token)
  return <>
    <PageTitle title="Officer dashboard" description="Process synthetic grievances and review replies before release.">
      <a className="text-button" href="#/officer/urgency">View urgency analytics <ArrowRight size={15} /></a>
    </PageTitle>
    <QueryState {...stats} retry={stats.reload} />
    {stats.data && <div className="metric-grid">{[
      ['Registered tickets', stats.data.total], ['Queued', stats.data.counts.status?.queued ?? 0],
      ['Awaiting officer review', stats.data.counts.status?.awaiting_review ?? 0],
      ['Manual review', stats.data.counts.status?.manual_review ?? 0],
    ].map(([title, value]) => <div className="metric" key={title}><span>{title}</span><strong>{value}</strong></div>)}</div>}
    <section className="panel"><div className="panel-heading"><h2>Recent tickets</h2><a className="text-button" href="#/officer/tickets">View queue <ArrowRight size={15} /></a></div>
      <QueryState {...recent} retry={recent.reload} />
      {recent.data && <QueueTable tickets={recent.data} />}
    </section>
  </>
}

function Queue({ token }: { token: string }) {
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [language, setLanguage] = useState('')
  const [urgency, setUrgency] = useState('')
  const [page, setPage] = useState(0)
  const size = 10
  const params = new URLSearchParams({ offset: String(page * size), limit: String(size), search })
  if (status) params.set('status', status)
  if (language) params.set('language', language)
  if (urgency) params.set('urgency', urgency)
  const tickets = useQuery<Ticket[]>(`/grievances?${params}`, token)

  return <>
    <PageTitle title="Ticket queue" description="Open a ticket to process, review or record an officer decision.">
      <div className="button-row"><a className="button" href="#/officer/prepared-replies">Review prepared replies</a>
        <ExportButton token={token} kind="tickets" text="Export all tickets" /></div>
    </PageTitle>
    <section className="panel">
      <div className="filters">
        <SearchField value={search} change={value => { setSearch(value); setPage(0) }} placeholder="Ticket ID, issue or queue" />
        <Filter title="Status" value={status} values={statuses} change={value => { setStatus(value); setPage(0) }} />
        <Filter title="Language" value={language} values={languages} change={value => { setLanguage(value); setPage(0) }} />
        <Filter title="Urgency" value={urgency} values={urgencies} change={value => { setUrgency(value); setPage(0) }} />
      </div>
      <QueryState {...tickets} retry={tickets.reload} />
      {tickets.data && <><QueueTable tickets={tickets.data} />
        <Pager page={page} size={size} total={tickets.total ?? 0} change={setPage} /></>}
    </section>
  </>
}

function Review({ token, id }: { token: string; id: string }) {
  const request = useQuery<Detail>(`/grievances/${id}`, token)
  const [updated, setUpdated] = useState<Detail>()
  const ticket = updated ?? request.data
  const task = useTask()

  return <>
    <a className="text-button back-link" href="#/officer/tickets"><ArrowLeft size={16} /> Back to queue</a>
    <PageTitle title={`Review ${id}`} description="Check the reported evidence and the current draft before recording a decision.">
      <button type="button" className="button button-small" onClick={() => { setUpdated(undefined); request.reload() }}>Reload ticket</button>
    </PageTitle>
    {!ticket && <QueryState {...request} retry={request.reload} />}
    {ticket && <>
      <div className="review-grid">
        <section className="panel">
          <div className="panel-heading"><h2>Complaint</h2><Badge value={ticket.status} /></div>
          <p className="complaint">{ticket.complaint_text}</p>
          <dl className="definition-grid"><div><dt>Language</dt><dd>{label(ticket.language)}</dd></div>
            <div><dt>Ward</dt><dd>{ticket.ward ?? 'Unresolved'}</dd></div>
            <div><dt>Urgency</dt><dd><Badge value={ticket.urgency} /></dd></div>
            <div><dt>Assigned queue</dt><dd>{ticket.current_queue ?? 'Unassigned'}</dd></div></dl>
          {ticket.urgency_reason && <p><strong>Urgency reason</strong><br />{ticket.urgency_reason}</p>}
          {Boolean(ticket.restricted) && <Notice>Restricted review</Notice>}
          {ticket.failure_code && <Notice>Manual handling required: {label(ticket.failure_code)}.</Notice>}
          {ticket.status === 'queued' && <button type="button" className="button button-primary" disabled={task.pending} onClick={async () => {
            const response = await task.run(() => api<Detail>(`/grievances/${id}/process`, { token, method: 'POST' }))
            if (response) setUpdated(response.data)
          }}>{task.pending ? 'Processing grievance…' : 'Process grievance'}</button>}
          {task.error && <Notice error>{task.error}</Notice>}
        </section>
        <DraftReview key={ticket.version} ticket={ticket} token={token} onUpdate={setUpdated} />
      </div>
      {['manual_review', 'returned', 'awaiting_review'].includes(ticket.status) &&
        <AssessmentForm key={`assessment-${ticket.version}`} ticket={ticket} token={token} onUpdate={setUpdated} />}
      {!!ticket.assessment_issues?.length && <section className="panel"><h2>Evidence used for triage</h2>
        <DataTable headers={['Issue', 'Issue excerpt', 'Location excerpts', 'Urgency excerpt', 'Sensitivity excerpts']}
          rows={ticket.assessment_issues.map(issue => ({
            key: issue.issue_id,
            cells: [issue.issue_id, issue.issue_evidence, issue.location?.evidence.join(' · ') || '—',
              issue.urgency_evidence || '—', issue.triggers.map(trigger => trigger.evidence).join(' · ') || '—'],
          }))} />
      </section>}
      <section className="panel"><h2>Issue routing</h2>
        <DataTable headers={['Issue', 'Category', 'Urgency', 'Proposed department', 'Queue']}
          rows={ticket.routes.map(route => ({ key: route.issue_id, cells: [route.issue_id, label(route.input.category_code),
            <Badge value={route.input.urgency} />, route.decision.proposed_department, route.decision.current_queue] }))}
          empty="No route is recorded yet." />
      </section>
      <section className="panel"><h2>Validation gates</h2>
        <DataTable headers={['Stage', 'Outcome', 'Code', 'Time']}
          rows={ticket.stages.map((stage, index) => ({ key: index, cells: [label(stage.stage), <Badge value={stage.gate} />, label(stage.code), `${stage.elapsed_ms} ms`] }))} />
      </section>
    </>}
  </>
}

function DraftReview({ ticket, token, onUpdate }: { ticket: Detail; token: string; onUpdate: (ticket: Detail) => void }) {
  const draft = ticket.draft
  const [message, setMessage] = useState(draft?.reply.message ?? '')
  const [reason, setReason] = useState('')
  const task = useTask()
  const open = ['manual_review', 'returned', 'awaiting_review'].includes(ticket.status)
  const canEdit = open && ticket.routes.length > 0
  const id = ticket.case_id

  async function perform(name: 'draft' | 'decision', payload: Record<string, unknown>) {
    const result = await task.run(() => api<Detail>(`/grievances/${id}/${name}`, {
      token, ...body({ expected_version: ticket.version, reason: reason.trim(), ...payload }, name === 'draft' ? 'PUT' : 'POST'),
    }))
    if (result) onUpdate(result.data)
  }

  async function decide(decision: string) {
    await perform('decision', { decision, ...(draft ? {
      route_revision: draft.route_revision, draft_revision: draft.revision, draft_sha256: draft.digest,
    } : {}) })
  }

  return <section className="panel form-stack">
    <div className="panel-heading"><h2>Citizen reply</h2>{draft && <span className="small muted">Revision {draft.revision}</span>}</div>
    {ticket.approved_reply ? <div className="reply-preview"><h3>Approved reply</h3><p>{ticket.approved_reply.message}</p>
      <small>{ticket.approved_reply.transparency_line}</small></div>
      : canEdit ? <label className="field"><span>Reply wording</span><textarea rows={4} maxLength={600} value={message} onChange={event => setMessage(event.target.value)} />
        <small>{draft?.reply.transparency_line ?? 'The disclosure will be added when you save the draft.'}</small></label>
      : draft ? <div className="reply-preview"><p>{draft.reply.message}</p><small>{draft.reply.transparency_line}</small></div>
      : <p className="muted">No draft has been saved.</p>}
    {open && <>
      <label className="field"><span>Reason for this action</span><input value={reason} maxLength={500} onChange={event => setReason(event.target.value)} /></label>
      {canEdit && <div><button type="button" className="button" disabled={task.pending || !message.trim() || !reason.trim() || message.trim() === draft?.reply.message}
        onClick={() => void perform('draft', { message: message.trim() })}>Save draft</button></div>}
      <div className="button-row">
        <button type="button" className="button button-primary" disabled={task.pending || !reason.trim() || !draft || ticket.status !== 'awaiting_review' || message.trim() !== draft.reply.message}
          onClick={() => void decide('approved')}>Approve reply</button>
        <button type="button" className="button" disabled={task.pending || !reason.trim()}
          onClick={() => void decide('returned')}>Return for edits</button>
        <button type="button" className="button button-danger" disabled={task.pending || !reason.trim()}
          onClick={() => void decide('rejected')}>Reject</button>
      </div>
    </>}
    {task.pending && <p className="loading" role="status">Saving decision…</p>}
    {task.error && <Notice error>{task.error}</Notice>}
  </section>
}

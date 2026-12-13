import { Activity, ArrowLeft, ArrowRight, ChartNoAxesColumn, ClipboardList, Files, LayoutDashboard, LoaderCircle, LockKeyhole, LogOut, Scale, SearchCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, body, dateTime, languages, statuses, urgencies, useQuery, useTask } from '../api'
import type { Analytics, Detail, Ticket } from '../api'
import { useI18n } from '../i18n'
import type { StringKey } from '../i18n'
import { Badge, DataTable, ExportButton, Filter, Notice, Pager, PageTitle, QueryState, SearchField } from '../ui'
import { BatchPage } from './Batch'
import { DecisionLog, FairnessAudit, ModelComparison, UrgencyAnalytics } from './Reports'
import { AssessmentForm } from './Assessment'
import { PreparedReplies } from './PreparedReplies'
import { FollowUps } from './FollowUps'

const nav: readonly [string, StringKey, typeof LayoutDashboard][] = [
  ['/officer', 'navOverview', LayoutDashboard],
  ['/officer/tickets', 'navQueue', ClipboardList],
  ['/officer/batch', 'navBatch', Files],
  ['/officer/models', 'navModels', Activity],
  ['/officer/fairness', 'navFairness', Scale],
  ['/officer/urgency', 'navUrgency', ChartNoAxesColumn],
  ['/officer/decisions', 'navDecisions', SearchCheck],
]
type Session = { token: string; officer: string }

export function Officer({ path, session, setSession }: {
  path: string; session?: Session; setSession: (value: Session | undefined) => void
}) {
  const [credential, setCredential] = useState('')
  const task = useTask()
  const { t } = useI18n()

  if (!session) return <div className="shell public-page">
    <PageTitle title={t('officerAccessTitle')} description={t('officerAccessDesc')} />
    <form className="panel form-stack compact-form" onSubmit={async event => {
      event.preventDefault()
      const token = credential.trim()
      const result = await task.run(() => api<{ officer_id: string }>('/session', { token }))
      if (result) { setSession({ token, officer: result.data.officer_id }); setCredential('') }
    }}>
      <label className="field"><span>{t('localOfficerToken')}</span><input required type="password" autoComplete="off"
        value={credential} onChange={event => setCredential(event.target.value)} /></label>
      {task.error && <Notice error>{task.error}</Notice>}
      <div><button className="button button-primary" disabled={task.pending || !credential.trim()}><LockKeyhole size={17} />
        {task.pending ? t('signingIn') : t('signIn')}</button></div>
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
    <aside className="sidebar"><div className="sidebar-heading"><strong>{t('officerWorkspace')}</strong><small>{session.officer}</small></div>
      <nav aria-label={t('officerWorkspace')}>{nav.map(([link, key, ItemIcon]) =>
        <a key={link} href={`#${link}`} aria-current={path === link || ((reviewId || path === '/officer/prepared-replies') && link === '/officer/tickets') ? 'page' : undefined}>
          <ItemIcon size={17} aria-hidden="true" /> {t(key)}
        </a>)}</nav>
      <button type="button" className="text-button signout" onClick={() => setSession(undefined)}><LogOut size={17} /> {t('signOut')}</button>
    </aside>
    <div className="workspace-content">{page}</div>
  </div>
}

function QueueTable({ tickets }: { tickets: Ticket[] }) {
  const { t, trLabel } = useI18n()
  return <DataTable headers={[t('ticketId'), t('status'), t('urgency'), t('languageLabel'), t('assignedQueue'), t('updated'), t('action')]}
    rows={tickets.map(ticket => ({
      key: ticket.case_id, cells: [
        <a className="table-link mono" href={`#/officer/tickets/${ticket.case_id}`}>{ticket.case_id}</a>,
        <div className="queue-status"><Badge value={ticket.status} />
          {!!ticket.pending_follow_ups && <small>{t('followUpNew')} · {ticket.pending_follow_ups}</small>}</div>, <Badge value={ticket.urgency} />, trLabel(ticket.language),
        ticket.current_queue ?? '—', dateTime(ticket.updated_at),
        <a className="text-button" href={`#/officer/tickets/${ticket.case_id}`}>{t('open')} <ArrowRight size={15} /></a>,
      ],
    }))} empty={t('noTicketsMatch')} />
}

function Overview({ token }: { token: string }) {
  const stats = useQuery<Analytics>('/analytics', token)
  const recent = useQuery<Ticket[]>('/grievances?limit=5', token)
  const { t, trLabel } = useI18n()
  const hasPending = ((stats.data?.counts.status?.queued ?? 0) + (stats.data?.counts.status?.processing ?? 0)) > 0
    || Boolean(recent.data?.some(item => item.status === 'queued' || item.status === 'processing'))
  useEffect(() => {
    if (!hasPending) return
    const timer = window.setInterval(() => { stats.silentReload(); recent.silentReload() }, 4000)
    return () => window.clearInterval(timer)
  }, [hasPending])
  return <>
    <PageTitle title={t('officerDashboard')} description={t('officerDashboardDesc')}>
      <a className="text-button" href="#/officer/urgency">{t('viewUrgencyAnalytics')} <ArrowRight size={15} /></a>
    </PageTitle>
    <QueryState {...stats} retry={stats.reload} />
    {stats.data && <div className="metric-grid">{[
      [t('registeredTickets'), stats.data.total], [trLabel('queued'), stats.data.counts.status?.queued ?? 0],
      [t('awaitingOfficerReview'), stats.data.counts.status?.awaiting_review ?? 0],
      [trLabel('manual_review'), stats.data.counts.status?.manual_review ?? 0],
    ].map(([title, value]) => <div className="metric" key={String(title)}><span>{title}</span><strong>{value}</strong></div>)}</div>}
    <section className="panel"><div className="panel-heading"><h2>{t('recentTickets')}</h2><a className="text-button" href="#/officer/tickets">{t('viewQueue')} <ArrowRight size={15} /></a></div>
      <QueryState {...recent} retry={recent.reload} />
      {hasPending && <div className="processing-banner" role="status"><LoaderCircle size={17} className="spin" aria-hidden="true" /><span>{t('processingAutoBanner')}</span></div>}
      {recent.data && <QueueTable tickets={recent.data} />}
    </section>
  </>
}

function Queue({ token }: { token: string }) {
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [language, setLanguage] = useState('')
  const [urgency, setUrgency] = useState('')
  const [pendingFollowUps, setPendingFollowUps] = useState(false)
  const [page, setPage] = useState(0)
  const { t } = useI18n()
  const size = 10
  const params = new URLSearchParams({ offset: String(page * size), limit: String(size), search })
  if (status) params.set('status', status)
  if (language) params.set('language', language)
  if (pendingFollowUps) params.set('follow_up_pending', 'true')
  if (urgency) params.set('urgency', urgency)
  const tickets = useQuery<Ticket[]>(`/grievances?${params}`, token)
  const queuePending = Boolean(tickets.data?.some(item => item.status === 'queued' || item.status === 'processing'))
  useEffect(() => {
    if (!queuePending) return
    const timer = window.setInterval(() => tickets.silentReload(), 4000)
    return () => window.clearInterval(timer)
  }, [queuePending])

  return <>
    <PageTitle title={t('ticketQueueTitle')} description={t('ticketQueueDesc')}>
      <div className="button-row"><a className="button" href="#/officer/prepared-replies">{t('reviewPreparedReplies')}</a>
        <ExportButton token={token} kind="tickets" text={t('exportAllTickets')} /></div>
    </PageTitle>
    <section className="panel">
      <div className="filters">
        <SearchField value={search} change={value => { setSearch(value); setPage(0) }} placeholder={t('searchQueuePlaceholder')} />
        <Filter title={t('status')} value={status} values={statuses} change={value => { setStatus(value); setPage(0) }} />
        <Filter title={t('languageLabel')} value={language} values={languages} change={value => { setLanguage(value); setPage(0) }} />
        <Filter title={t('urgency')} value={urgency} values={urgencies} change={value => { setUrgency(value); setPage(0) }} />
      </div>
      <label className="check-field follow-up-filter"><input type="checkbox" checked={pendingFollowUps}
        onChange={event => { setPendingFollowUps(event.target.checked); setPage(0) }} />{t('followUpPendingFilter')}</label>
      <QueryState {...tickets} retry={tickets.reload} />
      {queuePending && <div className="processing-banner" role="status"><LoaderCircle size={17} className="spin" aria-hidden="true" /><span>{t('processingAutoBanner')}</span></div>}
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
  const { t, trLabel } = useI18n()
  const isPending = ticket?.status === 'queued' || ticket?.status === 'processing'

  useEffect(() => {
    if (!ticket || !isPending) return
    const timer = window.setInterval(async () => {
      try {
        const res = await api<Detail>(`/grievances/${id}`, { token })
        setUpdated(res.data)
      } catch {
        // Ignore transient poll errors; reload button remains available.
      }
    }, 3000)
    return () => window.clearInterval(timer)
  }, [id, token, isPending])

  return <>
    <a className="text-button back-link" href="#/officer/tickets"><ArrowLeft size={16} /> {t('backToQueue')}</a>
    <PageTitle title={`${t('reviewPrefix')} ${id}`} description={t('reviewDesc')}>
      <button type="button" className="button button-small" disabled={request.loading} onClick={() => { setUpdated(undefined); request.reload() }}>{t('reloadTicket')}</button>
    </PageTitle>
    {!ticket && <QueryState {...request} retry={request.reload} />}
    {ticket && <>
      <div className="review-grid">
        <section className="panel">
          <div className="panel-heading"><h2>{t('complaint')}</h2><Badge value={ticket.status} /></div>
          <p className="complaint">{ticket.complaint_text}</p>
          <dl className="definition-grid"><div><dt>{t('languageLabel')}</dt><dd>{trLabel(ticket.language)}</dd></div>
            <div><dt>{t('ward')}</dt><dd>{ticket.ward ?? t('unresolved')}</dd></div>
            <div><dt>{t('urgency')}</dt><dd><Badge value={ticket.urgency} /></dd></div>
            <div><dt>{t('assignedQueue')}</dt><dd>{ticket.current_queue ?? t('unassigned')}</dd></div>
            {ticket.routes[0]?.decision.proposed_department && (
              <div><dt>{t('proposedDepartment')}</dt><dd>{ticket.routes[0].decision.proposed_department}</dd></div>
            )}</dl>
          {ticket.urgency_reason && <p><strong>{t('urgencyReason')}</strong><br />{ticket.urgency_reason}</p>}
          {isPending && <div className="processing-banner" role="status"><LoaderCircle size={17} className="spin" aria-hidden="true" /><span>{t('processingAutoBanner')}</span></div>}
          {Boolean(ticket.restricted) && <Notice>{t('restrictedReview')}</Notice>}
          {ticket.failure_code && <Notice>{t('manualHandlingRequired')} {trLabel(ticket.failure_code)}.</Notice>}
          {ticket.status === 'queued' && <button type="button" className="button button-primary" disabled={task.pending} onClick={async () => {
            const response = await task.run(() => api<Detail>(`/grievances/${id}/process`, { token, method: 'POST' }))
            if (response) setUpdated(response.data)
          }}>{task.pending ? t('processingGrievance') : t('processGrievance')}</button>}
          {task.error && <Notice error>{task.error}</Notice>}
        </section>
        <DraftReview key={ticket.version} ticket={ticket} token={token} onUpdate={setUpdated} />
      </div>
      {ticket.has_public_receipt && <FollowUps officer messages={ticket.follow_ups ?? []}
        send={async (message, requestId) => {
          const result = await api<Detail>(`/grievances/${id}/follow-ups`, {
            token, ...body({ message, request_id: requestId }),
          })
          setUpdated(result.data)
        }}
        markReviewed={async throughId => {
          const result = await api<Detail>(`/grievances/${id}/follow-ups/review`, {
            token, ...body({ through_id: throughId }),
          })
          setUpdated(result.data)
        }} />}
      {['manual_review', 'returned', 'awaiting_review'].includes(ticket.status) &&
        <AssessmentForm key={`assessment-${ticket.version}`} ticket={ticket} token={token} onUpdate={setUpdated} />}
      {!!ticket.assessment_issues?.length && <section className="panel"><h2>{t('evidenceForTriage')}</h2>
        <DataTable headers={[t('issue'), t('issueExcerpt'), t('locationExcerpts'), t('urgencyExcerpt'), t('sensitivityExcerpts')]}
          rows={ticket.assessment_issues.map(issue => ({
            key: issue.issue_id,
            cells: [issue.issue_id, issue.issue_evidence, issue.location?.evidence.join(' · ') || '—',
              issue.urgency_evidence || '—', issue.triggers.map(trigger => trigger.evidence).join(' · ') || '—'],
          }))} />
      </section>}
      <section className="panel"><h2>{t('issueRouting')}</h2>
        <DataTable headers={[t('issue'), t('category'), t('urgency'), t('proposedDepartment'), t('queue')]}
          rows={ticket.routes.map(route => ({ key: route.issue_id, cells: [route.issue_id, trLabel(route.input.category_code),
            <Badge value={route.input.urgency} />, route.decision.proposed_department, route.decision.current_queue] }))}
          empty={t('noRouteYet')} />
      </section>
      <section className="panel"><h2>{t('validationGates')}</h2>
        <DataTable headers={[t('stage'), t('outcome'), t('code'), t('time')]}
          rows={ticket.stages.map((stage, index) => ({ key: index, cells: [trLabel(stage.stage), <Badge value={stage.gate} />, trLabel(stage.code), `${stage.elapsed_ms} ms`] }))} />
      </section>
    </>}
  </>
}

function DraftReview({ ticket, token, onUpdate }: { ticket: Detail; token: string; onUpdate: (ticket: Detail) => void }) {
  const draft = ticket.draft
  const { t } = useI18n()
  const [message, setMessage] = useState(draft?.reply.message ?? '')
  const [reason, setReason] = useState(ticket.status === 'awaiting_review' ? t('defaultApprovalReason') : '')
  const task = useTask()
  const open = ['manual_review', 'returned', 'awaiting_review'].includes(ticket.status)
  const canEdit = open && ticket.routes.length > 0
  const id = ticket.case_id
  const cleanMessage = message.replace(/\s*\r?\n\s*/g, ' ').trim()
  const activeReason = reason.trim() || t('defaultApprovalReason')

  async function perform(name: 'draft' | 'decision', payload: Record<string, unknown>, base = ticket) {
    const result = await task.run(() => api<Detail>(`/grievances/${id}/${name}`, {
      token, ...body({ expected_version: base.version, reason: activeReason, ...payload }, name === 'draft' ? 'PUT' : 'POST'),
    }))
    if (result) onUpdate(result.data)
    return result?.data
  }

  async function approveOneClick() {
    let latest = ticket
    if (canEdit && cleanMessage && (latest.status !== 'awaiting_review' || !draft || cleanMessage !== draft.reply.message.trim())) {
      const saved = await perform('draft', { message: cleanMessage }, latest)
      if (!saved) return
      latest = saved
    }
    const latestDraft = latest.draft
    if (!latestDraft) return
    await perform('decision', {
      decision: 'approved',
      route_revision: latestDraft.route_revision,
      draft_revision: latestDraft.revision,
      draft_sha256: latestDraft.digest,
    }, latest)
  }

  async function decide(decision: string) {
    await perform('decision', { decision, ...(draft ? {
      route_revision: draft.route_revision, draft_revision: draft.revision, draft_sha256: draft.digest,
    } : {}) })
  }

  return <section className="panel form-stack">
    <div className="panel-heading"><h2>{t('citizenReply')}</h2>{draft && <span className="small muted">{t('revisionPrefix')} {draft.revision}</span>}</div>
    {ticket.approved_reply ? <div className="reply-preview"><h3>{t('approvedReply')}</h3><p>{ticket.approved_reply.message}</p>
      <small>{ticket.approved_reply.transparency_line}</small></div>
      : canEdit ? <label className="field"><span>{t('replyWording')}</span><textarea rows={4} maxLength={600} value={message} onChange={event => setMessage(event.target.value)} />
        <small>{draft?.reply.transparency_line ?? t('disclosureNote')}</small></label>
      : draft ? <div className="reply-preview"><p>{draft.reply.message}</p><small>{draft.reply.transparency_line}</small></div>
      : <p className="muted">{t('noDraftSaved')}</p>}
    {canEdit && /awaiting officer review|officer review ke liye pending|अधिकारी की समीक्षा के लिए लंबित/i.test(message)
      && <Notice>{t('pendingDraftWordingHint')}</Notice>}
    {ticket.status === 'returned' && <Notice>{t('returnedEditHint')}</Notice>}
    {open && <>
      <label className="field"><span>{t('reasonForAction')}</span><input value={reason} maxLength={500} placeholder={t('defaultApprovalReason')} onChange={event => setReason(event.target.value)} /></label>
      <div className="button-row">
        <button type="button" className="button button-primary" disabled={task.pending || (!draft && (!canEdit || !cleanMessage))}
          onClick={() => void approveOneClick()}>{t('approveReply')}</button>
        {canEdit && <button type="button" className="button" disabled={task.pending || !cleanMessage || cleanMessage === draft?.reply.message.trim()}
          onClick={() => void perform('draft', { message: cleanMessage })}>{t('saveDraft')}</button>}
        <button type="button" className="button" disabled={task.pending}
          onClick={() => void decide('returned')}>{t('returnForEdits')}</button>
        <button type="button" className="button button-danger" disabled={task.pending}
          onClick={() => void decide('rejected')}>{t('reject')}</button>
      </div>
    </>}
    {task.pending && <p className="loading" role="status">{t('savingDecision')}</p>}
    {task.error && <Notice error>{task.error}</Notice>}
  </section>
}

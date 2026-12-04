import { useState } from 'react'
import { dateTime, label, languages, urgencies, useQuery } from '../api'
import type { Analytics } from '../api'
import { Badge, DataTable, ExportButton, Filter, Notice, Pager, PageTitle, QueryState, SearchField } from '../ui'
import { EvaluationAnalytics } from './EvaluationAnalytics'

type ModelCheck = {
  date: string; check: string; model: string; thinking_level: string; case_id: string; attempt: string;
  http_status: string; status: string; attempt_ms: string; input_tokens: string; output_tokens: string;
  thinking_tokens: string; total_tokens: string
}
type ModelData = { models: { role: string; identifier: string; thinking_level: string }[]; checks: ModelCheck[] }

export function ModelComparison({ token }: { token: string }) {
  const data = useQuery<ModelData>('/model-comparison', token)
  const [model, setModel] = useState('')
  const [kind, setKind] = useState('')
  const [page, setPage] = useState(0)
  const rows = (data.data?.checks ?? []).filter(check => (!model || check.model === model) && (!kind || check.check === kind))
  const configurations = data.data?.models ?? []
  const successful = (data.data?.checks ?? []).filter(check => check.check === 'main_v1_development' && check.status === 'ok' && check.case_id)
  const sharedCase = configurations.length > 1 ? successful.find(check => configurations.every(profile => successful.some(result =>
    result.case_id === check.case_id && result.model === profile.identifier && result.thinking_level === profile.thinking_level
  )))?.case_id : undefined
  const sharedRows = sharedCase ? configurations.flatMap(profile => {
    const result = [...successful].reverse().find(check => check.case_id === sharedCase && check.model === profile.identifier &&
      check.thinking_level === profile.thinking_level)
    return result ? [{ key: profile.role, cells: [label(profile.role), result.attempt_ms ? `${result.attempt_ms} ms` : '—',
      result.input_tokens || '—', result.output_tokens || '—', result.thinking_tokens || '—', result.total_tokens || '—'] }] : []
  }) : []
  return <>
    <PageTitle title="Model comparison" description="Pinned model settings and observed API connectivity checks."><ExportButton token={token} kind="model-checks" /></PageTitle>
    <QueryState {...data} retry={data.reload} />
    {data.data && <>
      <section className="panel"><h2>Pinned configurations</h2>
        <DataTable headers={['Role', 'Model ID', 'Thinking']} rows={data.data.models.map(item => ({
          key: item.role, cells: [label(item.role), <span className="mono">{item.identifier}</span>, label(item.thinking_level.toLowerCase())],
        }))} />
      </section>
      {sharedCase && <section className="panel">
        <h2>Same-case integration check</h2>
        <p className="muted small">Observed results on development ticket {sharedCase}.</p>
        <DataTable headers={['Role', 'Request time', 'Input tokens', 'Output tokens', 'Thinking tokens', 'Total tokens']} rows={sharedRows} />
      </section>}
      <section className="panel">
        <div className="panel-heading"><h2>Connection and contract checks</h2></div>
        <Notice>These checks record connectivity and schema handling. <a href="#/officer/urgency">View the measured held-out model comparison in Evaluation charts.</a></Notice>
        <div className="filters">
          <Filter title="Model" value={model} values={[...new Set(data.data.checks.map(row => row.model))]}
            change={value => { setModel(value); setPage(0) }} />
          <Filter title="Check" value={kind} values={[...new Set(data.data.checks.map(row => row.check))]}
            change={value => { setKind(value); setPage(0) }} />
        </div>
        <DataTable headers={['Model', 'Check', 'Outcome', 'HTTP', 'Time', 'Input', 'Output', 'Thinking']}
          rows={rows.slice(page * 8, page * 8 + 8).map((row, index) => ({
            key: index, cells: [<span className="mono">{row.model}</span>, label(row.check), <Badge value={row.status} />,
              row.http_status || '—', row.attempt_ms ? `${row.attempt_ms} ms` : '—',
              row.input_tokens || '—', row.output_tokens || '—', row.thinking_tokens || '—'],
          }))} />
        <Pager page={page} size={8} total={rows.length} change={setPage} />
      </section>
    </>}
  </>
}

type Fairness = {
  planned_cases: number; planned_groups: number
  groups: { language: string; ward: string | null; passed: number; review: number; failed: number }[]
  cases: { case_id: string; language: string; ward: string | null; gate: string; code: string;
    findings: { code: string; reason: string }[] }[]
}

export function FairnessAudit({ token }: { token: string }) {
  const data = useQuery<Fairness>('/fairness', token)
  const [language, setLanguage] = useState('')
  const [ward, setWard] = useState('')
  const [outcome, setOutcome] = useState('')
  const [page, setPage] = useState(0)
  const rows = (data.data?.cases ?? []).filter(row => (!language || row.language === language) &&
    (!ward || (row.ward ?? 'unknown') === ward) && (!outcome || row.gate === outcome))

  return <>
    <PageTitle title="Fairness audit" description="Review case-level fairness checks by complaint language and ward."><ExportButton token={token} kind="fairness" /></PageTitle>
    <QueryState {...data} retry={data.reload} />
    {data.data && <>
      <Notice>These are live case-level checks. <a href="#/officer/urgency">View the measured language and ward accuracy in Evaluation charts.</a></Notice>
      <section className="panel"><h2>Recorded checks by language and ward</h2>
        <DataTable headers={['Language', 'Ward', 'Passed', 'Needs review', 'Failed']}
          rows={data.data.groups.map(group => ({ key: `${group.language}:${group.ward}`, cells: [
            label(group.language), group.ward ?? 'Unknown', group.passed, group.review, group.failed,
          ] }))} empty="There are no recorded fairness checks yet." />
      </section>
      <section className="panel"><h2>Case findings</h2>
        <div className="filters">
          <Filter title="Language" value={language} values={languages} change={value => { setLanguage(value); setPage(0) }} />
          <Filter title="Ward" value={ward} values={['CW-01', 'CW-02', 'CW-03', 'CW-04', 'unknown']} change={value => { setWard(value); setPage(0) }} />
          <Filter title="Outcome" value={outcome} values={['passed', 'review', 'failed']} change={value => { setOutcome(value); setPage(0) }} />
        </div>
        <DataTable headers={['Ticket ID', 'Language', 'Ward', 'Outcome', 'Finding']}
          rows={rows.slice(page * 10, page * 10 + 10).map(row => ({
            key: row.case_id, cells: [<a className="table-link" href={`#/officer/tickets/${row.case_id}`}>{row.case_id}</a>,
              label(row.language), row.ward ?? 'Unknown', <Badge value={row.gate} />,
              row.findings.length ? <ul className="finding-list">{row.findings.map(item => <li key={item.code + item.reason}>{item.reason}</li>)}</ul>
                : row.gate === 'failed' ? label(row.code) : '—'],
          }))} />
        <Pager page={page} size={10} total={rows.length} change={setPage} />
      </section>
    </>}
  </>
}

export function UrgencyAnalytics({ token }: { token: string }) {
  const data = useQuery<Analytics>('/analytics', token)
  const [category, setCategory] = useState('')
  const [urgency, setUrgency] = useState('')
  const [page, setPage] = useState(0)
  const counts = data.data?.counts.urgency ?? {}
  const chart = [...urgencies, 'unknown'].map(key => ({ key, value: counts[key] ?? 0 }))
  const maximum = Math.max(1, ...chart.map(row => row.value))
  const issues = data.data?.provisional_issue_urgency ?? []
  const rows = issues.filter(row => (!category || row.category === category) && (!urgency || row.urgency === urgency))

  return <>
    <PageTitle title="Urgency analytics" description="Held-out evaluation results and current ticket activity.">
      <ExportButton token={token} kind="routes" text="Export issue routes" />
    </PageTitle>
    <EvaluationAnalytics token={token} />
    <h2 className="live-analytics-heading">Current ticket activity</h2>
    <QueryState {...data} retry={data.reload} />
    {data.data && <>
      <div className="review-grid">
        <section className="panel"><h2>Tickets by urgency</h2>
          {data.data.total ? <ul className="bar-list">{chart.map(row => <li key={row.key}>
            <span>{label(row.key)}</span><div className="bar-track" aria-hidden="true"><div data-level={row.key} style={{ width: `${100 * row.value / maximum}%` }} /></div>
            <strong>{row.value}</strong>
          </li>)}</ul> : <p className="empty">No tickets have been recorded yet.</p>}
        </section>
        <section className="panel"><h2>Current routing</h2>
          <DataTable headers={['Proposed department', 'Issues']} rows={Object.entries(data.data.issue_routes).map(([key, count]) => ({
            key, cells: [key, count],
          }))} empty="No routes have been recorded yet." />
        </section>
      </div>
      <section className="panel"><h2>Urgency by issue category</h2>
        <div className="filters">
          <Filter title="Category" value={category} values={[...new Set(issues.map(item => item.category))]}
            change={value => { setCategory(value); setPage(0) }} />
          <Filter title="Urgency" value={urgency} values={urgencies} change={value => { setUrgency(value); setPage(0) }} />
        </div>
        <DataTable headers={['Category', 'Urgency', 'Issues']} rows={rows.slice(page * 10, page * 10 + 10).map(item => ({
          key: `${item.category}:${item.urgency}`, cells: [label(item.category), <Badge value={item.urgency} />, item.count],
        }))} empty="No classified issues match these filters." />
        <Pager page={page} size={10} total={rows.length} change={setPage} />
      </section>
    </>}
  </>
}

type Decision = { id: number; case_id: string; officer_id: string; action: string; reason: string; created_at: string }

export function DecisionLog({ token }: { token: string }) {
  const [search, setSearch] = useState('')
  const [action, setAction] = useState('')
  const [page, setPage] = useState(0)
  const size = 10
  const params = new URLSearchParams({ search, limit: String(size), offset: String(page * size) })
  if (action) params.set('action', action)
  const decisions = useQuery<Decision[]>(`/decision-log?${params}`, token)
  return <>
    <PageTitle title="Decision log" description="Review recorded officer actions and their reasons."><div className="button-row">
      <ExportButton token={token} kind="officer-actions" text="Export decisions" /><ExportButton token={token} kind="audit" text="Export audit trail" />
    </div></PageTitle>
    <section className="panel">
      <div className="filters">
        <SearchField value={search} change={value => { setSearch(value); setPage(0) }} placeholder="Ticket, officer or reason" />
        <Filter title="Action" value={action} values={['assess', 'edit', 'approved', 'rejected', 'returned']}
          change={value => { setAction(value); setPage(0) }} />
      </div>
      <QueryState {...decisions} retry={decisions.reload} />
      {decisions.data && <>
        <DataTable headers={['Ticket ID', 'Action', 'Officer', 'Reason', 'Recorded (IST)']}
          rows={decisions.data.map(row => ({ key: row.id, cells: [
            <a className="table-link" href={`#/officer/tickets/${row.case_id}`}>{row.case_id}</a>,
            <Badge value={row.action} />, row.officer_id, row.reason, dateTime(row.created_at),
          ] }))} empty="No officer actions match these filters." />
        <Pager page={page} size={size} total={decisions.total ?? 0} change={setPage} />
      </>}
    </section>
  </>
}

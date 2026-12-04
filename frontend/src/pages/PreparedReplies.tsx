import { useState } from 'react'
import { ArrowLeft } from 'lucide-react'
import { api, body, useQuery } from '../api'
import type { DraftReply } from '../api'
import { Badge, Notice, PageTitle, QueryState } from '../ui'

type PreparedReply = {
  case_id: string; version: number; complaint_text: string; urgency: string; urgency_reason: string
  ward: string | null; current_queue: string; department: string; restricted: number
  draft: DraftReply; draft_revision: number; route_revision: number; draft_sha256: string
}

export function PreparedReplies({ token }: { token: string }) {
  const report = useQuery<PreparedReply[]>('/officer/prepared-replies', token)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [reason, setReason] = useState('')
  const [pending, setPending] = useState(false)
  const [result, setResult] = useState<{ approved: number; failures: string[] }>()
  const rows = report.data ?? []
  const choices = rows.filter(row => selected.has(row.case_id))

  function choose(caseId: string, checked: boolean) {
    setSelected(old => {
      const next = new Set(old)
      if (checked) next.add(caseId)
      else next.delete(caseId)
      return next
    })
  }

  async function approve() {
    const rationale = reason.trim()
    if (!choices.length || !rationale || pending) return
    setPending(true)
    setResult(undefined)
    let approved = 0
    const failures: string[] = []
    for (const row of choices) {
      try {
        await api(`/grievances/${row.case_id}/decision`, {
          token, ...body({
            decision: 'approved',
            reason: `${rationale}\nCase basis: ${row.urgency_reason}`,
            expected_version: row.version, route_revision: row.route_revision,
            draft_revision: row.draft_revision, draft_sha256: row.draft_sha256,
          }),
        })
        approved++
      } catch (error) {
        failures.push(`${row.case_id} · ${error instanceof Error ? error.message : 'Could not save approval.'}`)
      }
    }
    setResult({ approved, failures })
    setSelected(new Set())
    setPending(false)
    report.reload()
  }

  return <>
    <a className="text-button back-link" href="#/officer/tickets"><ArrowLeft size={16} /> Back to queue</a>
    <PageTitle title="Review prepared replies"
      description="Read the AI-assisted assessments and drafts, then choose which replies you approve." />
    <QueryState {...report} retry={report.reload} />
    {result && <>
      {result.approved > 0 && <Notice>{result.approved} {result.approved === 1 ? 'approval' : 'approvals'} recorded.</Notice>}
      {result.failures.map(failure => <Notice key={failure} error>{failure}</Notice>)}
    </>}
    {report.data && !rows.length && <p className="panel empty">No prepared draft is awaiting review.</p>}
    {rows.length > 0 && <form onSubmit={event => { event.preventDefault(); void approve() }}>
      {rows.map(row => <section className="panel form-stack" key={row.case_id}>
        <div className="panel-heading"><h2><a className="table-link" href={`#/officer/tickets/${row.case_id}`}>{row.case_id}</a></h2>
          <Badge value={row.urgency} />
        </div>
        <p className="complaint">{row.complaint_text}</p>
        <p className="small">{row.urgency_reason}</p>
        <p className="small muted">{[row.ward, row.department, row.current_queue === row.department ? null : row.current_queue,
          row.restricted ? 'Restricted review' : null].filter(Boolean).join(' · ')}</p>
        <div className="reply-preview"><p>{row.draft.message}</p><small>{row.draft.transparency_line}</small></div>
        <label className="approval-choice"><input type="checkbox" checked={selected.has(row.case_id)} disabled={pending}
          onChange={event => choose(row.case_id, event.target.checked)} /> I approve this reply</label>
      </section>)}
      <section className="panel form-stack">
        <label className="approval-choice"><input type="checkbox" checked={choices.length === rows.length} disabled={pending}
          onChange={event => setSelected(new Set(event.target.checked ? rows.map(row => row.case_id) : []))} />
          I have reviewed all {rows.length} replies above and approve them</label>
        <label className="field"><span>Reason for this sign-off</span><input required maxLength={200} value={reason} disabled={pending}
          onChange={event => setReason(event.target.value)} /></label>
        <div><button className="button button-primary" disabled={pending || !choices.length || !reason.trim()}>
          {pending ? 'Recording approvals…' : `Approve selected (${choices.length})`}
        </button></div>
      </section>
    </form>}
  </>
}

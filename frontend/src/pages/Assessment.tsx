import { useState } from 'react'
import { api, body, label, urgencies, useQuery, useTask } from '../api'
import type { Detail } from '../api'
import { Notice, QueryState } from '../ui'

type Issue = {
  category: string; issueEvidence: string; locationStatus: string; ward: string; locationEvidence: string
  urgency: string; urgencyEvidence: string; urgencyReason: string; triggers: { code: string; evidence: string }[]
}
const blank = (): Issue => ({ category: 'unclassified', issueEvidence: '', locationStatus: 'unknown',
  ward: '', locationEvidence: '', urgency: 'medium', urgencyEvidence: '', urgencyReason: '',
  triggers: [] })

type Catalog = { categories: { code: string; name: string }[]; sensitivity_codes: string[] }

export function AssessmentForm({ ticket, token, onUpdate }: { ticket: Detail; token: string; onUpdate: (ticket: Detail) => void }) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [issues, setIssues] = useState<Issue[]>(() => ticket.assessment_issues?.length
    ? ticket.assessment_issues.map(issue => ({
      category: issue.category_code, issueEvidence: issue.issue_evidence,
      locationStatus: issue.location?.status ?? 'unknown', ward: issue.location?.ward ?? '',
      locationEvidence: issue.location?.evidence.join('\n') ?? '',
      urgency: issue.urgency ?? 'medium', urgencyEvidence: issue.urgency_evidence ?? '',
      urgencyReason: issue.urgency_reason ?? '', triggers: issue.triggers,
    }))
    : ticket.routes.length ? ticket.routes.map(route => ({
    ...blank(), category: route.input.category_code, locationStatus: route.input.location_status,
    ward: ticket.routes.length === 1 ? ticket.ward ?? '' : '', urgency: route.input.urgency,
    urgencyEvidence: route.input.urgency_evidence, urgencyReason: route.input.urgency_reason,
  })) : [blank()])
  const catalog = useQuery<Catalog>(open ? '/routing-catalog' : null, token)
  const task = useTask()
  const [error, setError] = useState('')

  function update(index: number, key: keyof Issue, value: string | Issue['triggers']) {
    setIssues(items => items.map((item, position) => position === index ? { ...item, [key]: value } : item))
  }

  return <section className="panel">
    <div className="panel-heading"><h2>Officer assessment</h2><button type="button" className="button button-small"
      aria-expanded={open} onClick={() => setOpen(value => !value)}>{open ? 'Close assessment' : 'Edit assessment'}</button></div>
    {open && <><QueryState {...catalog} retry={catalog.reload} />{catalog.data && <form className="form-stack" onSubmit={async event => {
      event.preventDefault()
      setError('')
      const case_id = ticket.case_id
      const evidence = (text: string) => text.split('\n').map(line => line.trim()).filter(Boolean)
      for (const issue of issues) {
        if ([issue.issueEvidence, issue.urgencyEvidence, ...evidence(issue.locationEvidence), ...issue.triggers.map(item => item.evidence)]
          .some(excerpt => excerpt.trim() && !ticket.complaint_text.includes(excerpt.trim()))) {
          setError('Copy evidence exactly as it appears in the complaint.')
          return
        }
      }
      const summary = issues.reduce((best, issue, position) =>
        urgencies.indexOf(issue.urgency) > urgencies.indexOf(issues[best].urgency) ? position : best, 0)
      const result = await task.run(() => api<Detail>(`/grievances/${case_id}/assessment`, { token, ...body({
        expected_version: ticket.version, reason: reason.trim(),
        classification: { case_id, issues: issues.map((item, index) => ({
          issue_id: `I${index + 1}`, category_code: item.category, issue_evidence: item.issueEvidence.trim(),
        })) },
        extraction: { case_id, summary_issue_id: `I${summary + 1}`, issues: issues.map((item, index) => ({
          issue_id: `I${index + 1}`, location: { status: item.locationStatus,
            ward: item.locationStatus === 'unknown' ? null : item.ward || null,
            evidence: item.locationStatus === 'unknown' ? [] : evidence(item.locationEvidence) },
          urgency: item.urgency, urgency_evidence: item.urgencyEvidence.trim(), urgency_reason: item.urgencyReason.trim(),
        })) },
        sensitivity: { case_id, issues: issues.map((item, index) => ({ issue_id: `I${index + 1}`,
          sensitive: item.triggers.length > 0, triggers: item.triggers.map(trigger => ({
            code: trigger.code, evidence: trigger.evidence.trim(),
          })),
        })) },
      }, 'PUT') }))
      if (result) onUpdate(result.data)
    }}>
      <p className="muted">Use a short, exact excerpt for each evidence field. A new assessment requires a fresh draft and decision.</p>
      {issues.map((issue, index) => <fieldset className="assessment-issue" key={index}>
        <legend>Issue {index + 1}</legend>
        <div className="editor-grid">
          <label className="field"><span>Category</span><select aria-label="Category" value={issue.category} onChange={event => update(index, 'category', event.target.value)}>
            {catalog.data!.categories.map(category => <option key={category.code} value={category.code}>{category.name}</option>)}
          </select></label>
          <label className="field"><span>Issue evidence</span><input required maxLength={700} value={issue.issueEvidence} onChange={event => update(index, 'issueEvidence', event.target.value)} /></label>
          <label className="field"><span>Location status</span><select aria-label="Location status" value={issue.locationStatus} onChange={event => update(index, 'locationStatus', event.target.value)}>
            {['unknown', 'dispatchable', 'ward_only', 'conflicting'].map(value => <option key={value} value={value}>{label(value)}</option>)}
          </select></label>
          <label className="field"><span>Ward</span><select aria-label="Ward" required={issue.locationStatus === 'ward_only'} disabled={issue.locationStatus === 'unknown'} value={issue.ward} onChange={event => update(index, 'ward', event.target.value)}>
            <option value="">Unknown</option>{['CW-01', 'CW-02', 'CW-03', 'CW-04'].map(ward => <option key={ward}>{ward}</option>)}
          </select></label>
          {issue.locationStatus !== 'unknown' && <label className="field field-wide"><span>Location evidence</span>
            <textarea rows={2} required aria-label="Location evidence" aria-describedby={`location-help-${index}`} value={issue.locationEvidence} onChange={event => update(index, 'locationEvidence', event.target.value)} />
            <small id={`location-help-${index}`}>Use one exact excerpt per line. Conflicting locations require two excerpts.</small>
          </label>}
          <label className="field"><span>Urgency</span><select aria-label="Urgency" value={issue.urgency} onChange={event => update(index, 'urgency', event.target.value)}>
            {urgencies.map(item => <option key={item} value={item}>{label(item)}</option>)}
          </select></label>
          <label className="field"><span>Urgency evidence</span><input required maxLength={700} value={issue.urgencyEvidence} onChange={event => update(index, 'urgencyEvidence', event.target.value)} /></label>
          <label className="field field-wide"><span>One-sentence urgency reason</span><input required maxLength={240} value={issue.urgencyReason} onChange={event => update(index, 'urgencyReason', event.target.value)} /></label>
        </div>
        <div className="assessment-triggers form-stack">
          {ticket.routes[index]?.input.sensitive && issue.triggers.length === 0 &&
            <Notice>The existing route is marked sensitive. Add any triggers that still apply.</Notice>}
          {issue.triggers.map((trigger, position) => <div className="editor-grid" key={position}>
            <label className="field"><span>Sensitivity trigger {position + 1}</span><select aria-label={`Sensitivity trigger ${position + 1}`} required value={trigger.code}
              onChange={event => update(index, 'triggers', issue.triggers.map((item, i) => i === position ? { ...item, code: event.target.value } : item))}>
              <option value="" disabled>Select a trigger</option>{catalog.data!.sensitivity_codes.map(code => <option value={code} key={code}>{label(code)}</option>)}
            </select></label>
            <label className="field"><span>Sensitivity evidence {position + 1}</span><input required maxLength={700} value={trigger.evidence}
              onChange={event => update(index, 'triggers', issue.triggers.map((item, i) => i === position ? { ...item, evidence: event.target.value } : item))} /></label>
            <button type="button" className="text-button" onClick={() => update(index, 'triggers', issue.triggers.filter((_, i) => i !== position))}>Remove trigger {position + 1}</button>
          </div>)}
          {issue.triggers.length < 12 && <div><button className="text-button" type="button"
            onClick={() => update(index, 'triggers', [...issue.triggers, { code: '', evidence: '' }])}>Add sensitivity trigger</button></div>}
        </div>
        {issues.length > 1 && <button type="button" className="text-button" onClick={() => setIssues(items => items.filter((_, position) => position !== index))}>Remove issue {index + 1}</button>}
      </fieldset>)}
      {issues.length < 12 && <div><button type="button" className="button button-small" onClick={() => setIssues(items => [...items, blank()])}>Add issue</button></div>}
      <label className="field"><span>Reason for your assessment</span><input required value={reason} maxLength={500} onChange={event => setReason(event.target.value)} /></label>
      {(task.error || error) && <Notice error>{task.error || error}</Notice>}
      <div><button className="button button-primary" disabled={task.pending}>{task.pending ? 'Saving…' : 'Save assessment'}</button></div>
    </form>}</>}
  </section>
}

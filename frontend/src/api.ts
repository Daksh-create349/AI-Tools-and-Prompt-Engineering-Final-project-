import { useEffect, useState } from 'react'

export const labels: Record<string, string> = {
  queued: 'Queued', processing: 'Processing', awaiting_review: 'Awaiting officer review',
  manual_review: 'Manual review', approved: 'Approved', rejected: 'Rejected', returned: 'Returned for edits',
  english: 'English', hindi: 'Hindi', hinglish: 'Hinglish', low: 'Low', medium: 'Medium',
  high: 'High', critical: 'Critical', passed: 'Passed', review: 'Needs review', failed: 'Failed',
  assess: 'Assessment saved', edit: 'Draft edited', fast: 'Fast', reasoning: 'Reasoning',
  ok: 'Passed', timeout: 'Timed out', metadata_verified: 'Metadata verified', unknown: 'Unknown',
}

export const label = (value: string | null | undefined) => value
  ? labels[value] ?? value.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase())
  : '—'

export const statuses = ['queued', 'processing', 'awaiting_review', 'manual_review', 'approved', 'rejected', 'returned']
export const languages = ['english', 'hindi', 'hinglish']
export const urgencies = ['low', 'medium', 'high', 'critical']

export type Ticket = {
  case_id: string; status: string; language: string; model: string; version: number;
  pending_follow_ups?: number; urgency: string | null; ward: string | null; current_queue: string | null; restricted: number; updated_at: string
}
export type DraftReply = { message: string; transparency_line: string }
export type Route = {
  issue_id: string
  input: { category_code: string; urgency: string; urgency_reason: string; urgency_evidence: string; location_status: string; sensitive: boolean }
  decision: { proposed_department: string; current_queue: string; routing_rule_id: string }
}
export type AssessmentIssue = {
  issue_id: string; category_code: string; issue_evidence: string
  urgency?: string; urgency_reason?: string; urgency_evidence?: string
  location?: { status: string; ward: string | null; evidence: string[] }
  triggers: { code: string; evidence: string }[]
}
export type FollowUp = {
  id: number; sender: 'resident' | 'officer'; message: string; created_at: string; reviewed_at?: string | null
}
export type Detail = Ticket & {
  complaint_text: string; urgency_reason: string | null; failure_code: string | null; handoff_ready: number
  stages: { stage: string; gate: string; code: string; elapsed_ms: number }[]
  draft: { revision: number; route_revision: number; digest: string; reply: DraftReply } | null
  approved_reply?: DraftReply
  officer_actions: { officer_id: string; action: string; reason: string; created_at: string }[]
  routes: Route[]
  assessment_issues?: AssessmentIssue[]
  follow_ups?: FollowUp[]
  has_public_receipt?: boolean
}
export type Receipt = { case_id: string; tracking_key: string; status: string }
export type Analytics = {
  total: number; average_processing_ms: number | null;
  counts: Record<string, Record<string, number>>
  issue_routes: Record<string, number>
  provisional_issue_urgency: { category: string; urgency: string; count: number }[]
}

const errors: Record<string, string> = {
  tracking_receipt_not_found: 'We couldn’t find this ticket with the details provided. Check both fields and try again.',
  officer_authentication_required: 'The officer token was not accepted. Sign in with a valid access token.',
  officer_access_unconfigured: 'Officer access has not been configured on this backend.',
  stale_ticket_version: 'This ticket changed. Reload it and check for new follow-ups before saving.',
  stale_draft_or_route: 'The version under review has changed. Reload the ticket and review it again.',
  possible_personal_data: 'Remove real contact information or links and use invented details only.',
  case_id_already_used: 'A different grievance already uses this case ID.',
  prototype_intake_full: 'This preview has reached its report limit.',
  storage_unavailable: 'The ticket database is temporarily unavailable.',
  schema_validation_failed: 'Some fields do not match the expected format. Check the entered details.',
  unsafe_reply: 'Remove contact details, named departments, deadlines or unsupported promises from the reply.',
  public_receipt_required: 'This ticket has no resident tracking receipt.',
  follow_up_request_already_used: 'This message was already submitted. Reload the ticket to check the conversation.',
  draft_wording_unchanged: 'Change the reply wording before saving a new draft.',
  current_draft_required: 'Save a current draft before recording approval.',
  unsupported_issue_evidence: 'Copy the issue evidence directly from the complaint.',
  unsupported_extraction_evidence: 'Location and urgency excerpts must match the complaint exactly.',
}

export async function api<T>(path: string, options: RequestInit & { token?: string } = {}) {
  const { token, ...init } = options
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.body) headers.set('Content-Type', 'application/json')
  let response: Response
  try { response = await fetch(`/api${path}`, { ...init, headers, cache: 'no-store' }) }
  catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new Error('CityCare is temporarily unavailable. Please try again.')
  }
  if (!response.ok) {
    const result = await response.json().catch(() => null)
    const detail = result?.detail
    if (Array.isArray(detail)) {
      const fields = detail.map(item => item.location?.slice(1).join('.') || 'input').join(', ')
      throw new Error(`Check the following fields: ${fields}.`)
    }
    throw new Error(errors[detail] ?? (response.status === 404
      ? 'The requested record could not be found.'
      : response.status >= 500 ? 'The backend could not complete this request. Try again.'
        : typeof detail === 'string' ? label(detail) + '.' : 'The request could not be completed.'))
  }
  const header = response.headers.get('X-Total-Count')
  return { data: await response.json() as T, total: header === null ? undefined : Number(header) }
}

export const body = (value: unknown, method = 'POST') => ({ method, body: JSON.stringify(value) })

export function useQuery<T>(path: string | null, token?: string) {
  type State = { data?: T; total?: number; loading: boolean; error?: string }
  const [state, setState] = useState<State>({ loading: Boolean(path) })
  const [reloadState, setReload] = useState({ count: 0, silent: false })
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    setState(old => (reloadState.silent && old.data !== undefined ? old : { loading: true }))
    api<T>(path, { token, signal: controller.signal }).then(result => {
      if (!controller.signal.aborted) setState({ ...result, loading: false })
    }).catch(error => {
      if (!controller.signal.aborted) setState({ loading: false, error: error.message })
    })
    return () => controller.abort()
  }, [path, token, reloadState])
  return {
    ...state,
    reload: () => setReload(s => ({ count: s.count + 1, silent: false })),
    silentReload: () => setReload(s => ({ count: s.count + 1, silent: true })),
  }
}

export function useTask() {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  async function run<T>(action: () => Promise<T>) {
    setPending(true)
    setError('')
    try { return await action() }
    catch (problem) { setError(problem instanceof Error ? problem.message : 'Something went wrong.'); return undefined }
    finally { setPending(false) }
  }
  return { pending, error, run }
}

export function saveFile(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export async function download(kind: string, token: string) {
  const response = await fetch(`/api/exports/${kind}.csv`, { headers: { Authorization: `Bearer ${token}` }, cache: 'no-store' })
  if (!response.ok) throw new Error('The CSV could not be downloaded. Check your session and try again.')
  saveFile(await response.blob(), `citycare-${kind}.csv`)
}

export function dateTime(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat('en-IN', {
    dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata',
  }).format(date)
}

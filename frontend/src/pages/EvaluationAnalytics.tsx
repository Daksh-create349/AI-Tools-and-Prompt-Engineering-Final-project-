import { useEffect, useState } from 'react'
import { Download } from 'lucide-react'
import { saveFile, useQuery, useTask } from '../api'
import { useI18n } from '../i18n'
import { DataTable, Notice, QueryState } from '../ui'

type Counts = {
  source: string; total: number; low: number; medium: number; high: number; critical: number
  urgent: number; unavailable: number; urgent_pct: number | null; urgent_pct_known: number | null
}
type Category = Counts & { category_code: string; category: string; urgent_count_rank: number | null; urgent_pct_rank: number | null }
type Chart = { file: string; title: string; table: string }
type Evaluation = { totals: (Counts & { label: string })[]; categories: Category[]; charts: Chart[] }
type Sort = 'urgent_count_rank' | 'urgent_pct_rank'

const percent = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 })
const share = (value: number | null) => value === null ? '—' : `${percent.format(value)}%`

async function evaluationFile(token: string, file: string, signal?: AbortSignal) {
  const response = await fetch(`/api/analytics/evaluation/files/${encodeURIComponent(file)}`, {
    signal, cache: 'no-store', headers: { Authorization: `Bearer ${token}` },
  })
  if (!response.ok) throw new Error('Could not load the evaluation file. Try again with an active officer session.')
  return response.blob()
}

function EvidenceDownload({ token, file, children }: { token: string; file: string; children: string }) {
  const task = useTask()
  const { t } = useI18n()
  return <div>
    <button className="text-button" type="button" disabled={task.pending}
      onClick={() => task.run(async () => saveFile(await evaluationFile(token, file), file))}>
      <Download size={15} aria-hidden="true" />{task.pending ? t('downloading') : children}
    </button>
    {task.error && <Notice error>{task.error}</Notice>}
  </div>
}

function EvaluationChart({ token, chart }: { token: string; chart: Chart }) {
  const [state, setState] = useState<{ url?: string; error?: string }>({})
  const [attempt, setAttempt] = useState(0)
  const { t } = useI18n()
  useEffect(() => {
    const controller = new AbortController()
    let objectUrl: string | undefined
    setState({})
    evaluationFile(token, chart.file, controller.signal).then(blob => {
      if (controller.signal.aborted) return
      objectUrl = URL.createObjectURL(blob)
      setState({ url: objectUrl })
    }).catch((error: Error) => {
      if (!controller.signal.aborted) setState({ error: error.message })
    })
    return () => {
      controller.abort()
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [token, chart.file, attempt])

  return <>
    <QueryState loading={!state.url && !state.error} error={state.error} retry={() => setAttempt(value => value + 1)} />
    {state.url && <div className="evaluation-chart-frame" role="region" aria-label={chart.title} tabIndex={0}>
      <img className="evaluation-chart" src={state.url} alt={chart.title} />
    </div>}
    <div className="button-row">
      <EvidenceDownload token={token} file={chart.file}>{t('downloadPng')}</EvidenceDownload>
      <EvidenceDownload token={token} file={chart.table}>{t('downloadChartData')}</EvidenceDownload>
    </div>
  </>
}

export function EvaluationAnalytics({ token }: { token: string }) {
  const report = useQuery<Evaluation>('/analytics/evaluation', token)
  const [source, setSource] = useState('reference')
  const [sort, setSort] = useState<Sort>('urgent_count_rank')
  const [figure, setFigure] = useState('urgency_by_category.png')
  const { t, trLabel } = useI18n()
  const reference = report.data?.categories.filter(row => row.source === 'reference') ?? []
  const rows = (report.data?.categories.filter(row => row.source === source) ?? []).sort((a, b) =>
    (a[sort] ?? Infinity) - (b[sort] ?? Infinity) || b.urgent - a.urgent || a.category.localeCompare(b.category))
  const volume = reference.filter(row => row.urgent_count_rank === 1)
  const rate = reference.filter(row => row.urgent_pct_rank === 1)
  const critical = reference.filter(row => row.critical).sort((a, b) => b.critical - a.critical)
  const chart = report.data?.charts.find(item => item.file === figure)
  const headers = [t('cases'), t('urgency'), '%', trLabel('low'), trLabel('medium'), trLabel('high'), trLabel('critical'), 'N/A']
  const cells = (row: Counts) => [row.total, <strong>{row.urgent}</strong>, share(row.urgent_pct),
    row.low, row.medium, row.high, row.critical, row.unavailable]

  return <>
    <QueryState {...report} retry={report.reload} />
    {report.data && <>
      <section className="panel evaluation-panel"><h2>{t('whichUrgentQuestion')}</h2>
        <Notice>{t('evalChartNotice')}</Notice>
        <div className="evaluation-leaders">
          {[{ title: t('mostUrgentComplaints'), items: volume }, { title: t('highestUrgentShare'), items: rate }]
            .map(({ title, items }) => (
            <div key={title}>
              <h3>{title}</h3>
              {items.map(row => <p key={row.category_code}><strong>{trLabel(row.category_code)}</strong>
                <span>{row.urgent} / {row.total} · {share(row.urgent_pct)}</span></p>)}
            </div>
          ))}
        </div>
        {critical.length > 0 && <p className="muted small"><strong>{trLabel('critical')}</strong> · {
          critical.map(row => `${trLabel(row.category_code)} (${row.critical})`).join(', ')
        }</p>}
        <DataTable headers={[t('evidenceSource'), ...headers]} rows={report.data.totals.map(row => ({
          key: row.source, cells: [row.label, ...cells(row)],
        }))} />
      </section>
      <section className="panel evaluation-panel"><div className="panel-heading"><h2>{t('categoryRankings')}</h2>
        <EvidenceDownload token={token} file="urgency_by_category.csv">{t('exportRankings')}</EvidenceDownload>
      </div>
        <div className="filters">
          <label className="field">{t('evidenceSource')}
            <select value={source} onChange={event => setSource(event.target.value)}>
              {report.data.totals.map(item => <option key={item.source} value={item.source}>{item.label}</option>)}
            </select>
          </label>
          <label className="field">{t('rankBy')}
            <select value={sort} onChange={event => setSort(event.target.value as Sort)}>
              <option value="urgent_count_rank">{t('urgentComplaintCount')}</option>
              <option value="urgent_pct_rank">{t('urgentComplaintShare')}</option>
            </select>
          </label>
        </div>
        <DataTable headers={[t('category'), ...headers, '#1', '#2']} rows={rows.map(row => ({
          key: row.category_code,
          cells: [trLabel(row.category_code), ...cells(row), row.urgent_count_rank ?? '—', row.urgent_pct_rank ?? '—'],
        }))} />
      </section>
      <section className="panel"><h2>{t('figure')}</h2>
        <div className="filters"><label className="field">{t('figure')}
          <select value={figure} onChange={event => setFigure(event.target.value)}>
            {report.data.charts.map(item => <option value={item.file} key={item.file}>{item.title}</option>)}
          </select>
        </label></div>
        {chart && <EvaluationChart key={chart.file} chart={chart} token={token} />}
      </section>
    </>}
  </>
}

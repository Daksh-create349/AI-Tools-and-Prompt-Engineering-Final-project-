import { useEffect, useState } from 'react'
import { Download } from 'lucide-react'
import { saveFile, useQuery, useTask } from '../api'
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
  return <div>
    <button className="text-button" type="button" disabled={task.pending}
      onClick={() => task.run(async () => saveFile(await evaluationFile(token, file), file))}>
      <Download size={15} aria-hidden="true" />{task.pending ? 'Downloading…' : children}
    </button>
    {task.error && <Notice error>{task.error}</Notice>}
  </div>
}

function EvaluationChart({ token, chart }: { token: string; chart: Chart }) {
  const [state, setState] = useState<{ url?: string; error?: string }>({})
  const [attempt, setAttempt] = useState(0)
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
      <EvidenceDownload token={token} file={chart.file}>Download PNG</EvidenceDownload>
      <EvidenceDownload token={token} file={chart.table}>Download chart data</EvidenceDownload>
    </div>
  </>
}

export function EvaluationAnalytics({ token }: { token: string }) {
  const report = useQuery<Evaluation>('/analytics/evaluation', token)
  const [source, setSource] = useState('reference')
  const [sort, setSort] = useState<Sort>('urgent_count_rank')
  const [figure, setFigure] = useState('urgency_by_category.png')
  const reference = report.data?.categories.filter(row => row.source === 'reference') ?? []
  const rows = (report.data?.categories.filter(row => row.source === source) ?? []).sort((a, b) =>
    (a[sort] ?? Infinity) - (b[sort] ?? Infinity) || b.urgent - a.urgent || a.category.localeCompare(b.category))
  const volume = reference.filter(row => row.urgent_count_rank === 1)
  const rate = reference.filter(row => row.urgent_pct_rank === 1)
  const critical = reference.filter(row => row.critical).sort((a, b) => b.critical - a.critical)
  const chart = report.data?.charts.find(item => item.file === figure)
  const headers = ['Complaints', 'Urgent', 'Urgent share', 'Low', 'Medium', 'High', 'Critical', 'Unavailable']
  const cells = (row: Counts) => [row.total, <strong>{row.urgent}</strong>, share(row.urgent_pct),
    row.low, row.medium, row.high, row.critical, row.unavailable]

  return <>
    <QueryState {...report} retry={report.reload} />
    {report.data && <>
      <section className="panel evaluation-panel"><h2>Which complaint types were most urgent?</h2>
        <Notice>Synthetic case study results. The evidence does not describe actual sanitation conditions in Indore.</Notice>
        <div className="evaluation-leaders">
          {[{ title: 'Most urgent complaints', items: volume }, { title: 'Highest urgent share', items: rate }]
            .map(({ title, items }) => (
            <div key={title}>
              <h3>{title}</h3>
              {items.map(row => <p key={row.category_code}><strong>{row.category}</strong>
                <span>{row.urgent} of {row.total} urgent · {share(row.urgent_pct)}</span></p>)}
            </div>
          ))}
        </div>
        {critical.length > 0 && <p className="muted small"><strong>Critical cases</strong> by category · {
          critical.map(row => `${row.category} (${row.critical})`).join(', ')
        }</p>}
        <p className="muted small">Urgent means high or critical. The same 60 held-out complaints appear in each row.
          The project owner approved the AI-assisted reference labels. Independent blind human labels are pending.</p>
        <DataTable headers={['Evidence source', ...headers]} rows={report.data.totals.map(row => ({
          key: row.source, cells: [row.label, ...cells(row)],
        }))} />
      </section>
      <section className="panel evaluation-panel"><div className="panel-heading"><h2>Category rankings</h2>
        <EvidenceDownload token={token} file="urgency_by_category.csv">Export rankings</EvidenceDownload>
      </div>
        <div className="filters">
          <label className="field">Evidence source
            <select value={source} onChange={event => setSource(event.target.value)}>
              {report.data.totals.map(item => <option key={item.source} value={item.source}>{item.label}</option>)}
            </select>
          </label>
          <label className="field">Rank by
            <select value={sort} onChange={event => setSort(event.target.value as Sort)}>
              <option value="urgent_count_rank">Urgent complaint count</option>
              <option value="urgent_pct_rank">Urgent share</option>
            </select>
          </label>
        </div>
        <p className="muted small">Urgent share uses all complaints in the category, including any with missing urgency.
          The export also includes percentages among cases with a validated urgency. Ties share a rank.</p>
        <p className="muted small evaluation-scroll-hint">Scroll across the table to see every urgency level and rank.</p>
        <DataTable headers={['Category', ...headers, 'Count rank', 'Share rank']} rows={rows.map(row => ({
          key: row.category_code,
          cells: [row.category, ...cells(row), row.urgent_count_rank ?? '—', row.urgent_pct_rank ?? '—'],
        }))} />
      </section>
      <section className="panel"><h2>Evaluation charts</h2>
        <div className="filters"><label className="field">Chart to display
          <select value={figure} onChange={event => setFigure(event.target.value)}>
            {report.data.charts.map(item => <option value={item.file} key={item.file}>{item.title}</option>)}
          </select>
        </label></div>
        <p className="muted small evaluation-scroll-hint">Scroll across the chart to read the full figure.</p>
        {chart && <EvaluationChart key={chart.file} chart={chart} token={token} />}
      </section>
    </>}
  </>
}

import Papa from 'papaparse'
import { Upload } from 'lucide-react'
import { useState } from 'react'
import { api, body, dateTime, languages, saveFile, statuses, useQuery, useTask } from '../api'
import { useI18n } from '../i18n'
import { Badge, DataTable, Filter, Notice, Pager, PageTitle, QueryState, SearchField } from '../ui'

type BatchRow = { case_id: string; complaint_text: string; language: string; model: string; synthetic: true }
type Batch = { batch_id: string; pause_until: number | null; cases: {
  case_id: string; status: string; current_queue: string | null; failure_code: string | null
}[] }
type BatchSummary = { batch_id: string; created_at: string; total: number; queued: number }
const sample = 'case_id,complaint_text,language,model\nCCG-9101,"An invented blockage at mock site CC-03 in pilot ward CW-02 caused ponding.",english,fast\n'

export function BatchPage({ token }: { token: string }) {
  const batches = useQuery<BatchSummary[]>('/batches', token)
  const [selected, setSelected] = useState('')
  const current = useQuery<Batch>(selected ? `/batches/${selected}` : null, token)
  const [rows, setRows] = useState<BatchRow[]>([])
  const [fileError, setFileError] = useState('')
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(0)
  const [size, setSize] = useState(3)
  const [summaryPage, setSummaryPage] = useState(0)
  const [previewPage, setPreviewPage] = useState(0)
  const task = useTask()
  const { t, trLabel } = useI18n()

  async function loadFile(file?: File) {
    setRows([]); setFileError(''); setPreviewPage(0)
    if (!file) return
    try {
      if (file.size > 4_000_000) throw new Error('Choose a CSV smaller than 4 MB.')
      const parsed = Papa.parse<Record<string, string>>(await file.text(), { header: true, skipEmptyLines: 'greedy', transformHeader: h => h.trim() })
      if (parsed.errors.length) throw new Error('Check the CSV column count and quoted values.')
      const headers = parsed.meta.fields ?? []
      if (!['case_id', 'complaint_text', 'language'].every(column => headers.includes(column)))
        throw new Error('CSV requires case_id, complaint_text and language columns.')
      if (!parsed.data.length || parsed.data.length > 360) throw new Error('A batch must contain 1–360 grievances.')
      const seen = new Set<string>()
      const grievances = parsed.data.map((row, index): BatchRow => {
        const case_id = row.case_id?.trim().toUpperCase()
        const language = row.language?.trim().toLowerCase()
        const model = row.model?.trim().toLowerCase() || 'fast'
        const complaint_text = row.complaint_text?.trim()
        if (!/^CCG-\d{4}$/.test(case_id) || seen.has(case_id) || !languages.includes(language) ||
            !['fast', 'reasoning'].includes(model) || !complaint_text || complaint_text.length > 8000)
          throw new Error(`Check the ID, complaint, language and model in CSV row ${index + 2}.`)
        seen.add(case_id)
        return { case_id, complaint_text, language, model, synthetic: true }
      })
      setRows(grievances)
    } catch (error) { setFileError(error instanceof Error ? error.message : 'The CSV could not be read.') }
  }

  const filtered = (current.data?.cases ?? []).filter(ticket =>
    (!status || ticket.status === status) && ticket.case_id.toLowerCase().includes(search.trim().toLowerCase()))
  function select(id: string) { setSelected(id); setPage(0); setStatus(''); setSearch('') }

  return <>
    <PageTitle title={t('batchTitle')} description={t('batchDesc')} />
    <section className="panel form-stack">
      <div className="panel-heading"><h2>{t('importGrievances')}</h2><button type="button" className="button button-small"
        onClick={() => saveFile(new Blob([sample], { type: 'text/csv' }), 'citycare-batch-template.csv')}>{t('downloadTemplate')}</button></div>
      <label className="field"><span>{t('grievanceCsv')}</span><input type="file" accept=".csv,text/csv" disabled={task.pending}
        onChange={event => void loadFile(event.target.files?.[0])} /><small>{t('batchCsvHelp')}</small></label>
      {fileError && <Notice error>{fileError}</Notice>}
      {rows.length > 0 && <>
        <DataTable headers={[t('ticketId'), t('complaint'), t('languageLabel'), t('model')]} rows={rows.slice(previewPage * 5, previewPage * 5 + 5).map(row => ({
          key: row.case_id, cells: [row.case_id, row.complaint_text, trLabel(row.language), trLabel(row.model)],
        }))} />
        <Pager page={previewPage} size={5} total={rows.length} change={setPreviewPage} />
        <div><button type="button" className="button button-primary" disabled={task.pending} onClick={async () => {
          const result = await task.run(() => api<Batch>('/batches', { token, ...body({ grievances: rows }) }))
          if (result) { select(result.data.batch_id); setRows([]); batches.reload() }
        }}><Upload size={17} /> {task.pending ? t('registering') : `${t('registerGrievance')} (${rows.length})`}</button></div>
      </>}
      {task.error && <Notice error>{task.error}</Notice>}
    </section>
    <section className="panel"><h2>{t('registeredBatches')}</h2>
      <QueryState {...batches} retry={batches.reload} />
      {batches.data && <><DataTable headers={[t('batchId'), t('created'), t('cases'), trLabel('queued'), t('action')]}
        rows={batches.data.slice(summaryPage * 8, summaryPage * 8 + 8).map(batch => ({
          key: batch.batch_id, cells: [<span className="mono">{batch.batch_id.slice(0, 12)}</span>, dateTime(batch.created_at), batch.total, batch.queued,
            <button type="button" className="text-button" aria-pressed={selected === batch.batch_id} onClick={() => select(batch.batch_id)}>{t('openBatch')}</button>],
        }))} empty={t('noBatches')} />
        <Pager page={summaryPage} size={8} total={batches.data.length} change={setSummaryPage} /></>}
    </section>
    {selected && <section className="panel">
      <div className="panel-heading"><h2>{t('batchPrefix')} <span className="mono">{selected.slice(0, 12)}</span></h2>
        <button type="button" className="button button-small" onClick={current.reload}>{t('refreshBatch')}</button></div>
      <QueryState {...current} retry={current.reload} />
      {current.data && <>
        {current.data.pause_until && current.data.pause_until * 1000 > Date.now() &&
          <Notice>Provider quota pause until {dateTime(new Date(current.data.pause_until * 1000).toISOString())}.</Notice>}
        <div className="filters batch-filters">
          <SearchField value={search} change={value => { setSearch(value); setPage(0) }} placeholder={t('ticketId')} />
          <Filter title={t('status')} value={status} values={statuses} change={value => { setStatus(value); setPage(0) }} />
          <label className="field"><span>{t('casesPerRun')}</span><select aria-label={t('casesPerRun')} value={size} onChange={event => setSize(Number(event.target.value))}>
            {[1, 3, 5, 10, 20].map(number => <option key={number}>{number}</option>)}
          </select></label>
          <button type="button" className="button button-primary" disabled={task.pending || !current.data.cases.some(item => item.status === 'queued')}
            onClick={async () => {
              await task.run(() => api<Batch>(`/batches/${selected}/process?limit=${size}`, { token, method: 'POST' }))
              current.reload(); batches.reload()
            }}>{task.pending ? t('processingBatch') : t('processQueuedCases')}</button>
        </div>
        <DataTable headers={[t('ticketId'), t('status'), t('queue'), t('processingNote')]} rows={filtered.slice(page * 10, page * 10 + 10).map(ticket => ({
          key: ticket.case_id, cells: [<a className="table-link" href={`#/officer/tickets/${ticket.case_id}`}>{ticket.case_id}</a>,
            <Badge value={ticket.status} />, ticket.current_queue ?? '—', trLabel(ticket.failure_code)],
        }))} />
        <Pager page={page} size={10} total={filtered.length} change={setPage} />
      </>}
    </section>}
  </>
}

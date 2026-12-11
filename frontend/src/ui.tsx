import { ArrowLeft, ArrowRight, Download, Info, LoaderCircle, Search } from 'lucide-react'
import type { ReactNode } from 'react'
import { download, useTask } from './api'
import { useI18n } from './i18n'

export function Badge({ value }: { value: string | null }) {
  const { trLabel } = useI18n()
  return <span className="badge" data-value={value ?? 'unknown'}>{trLabel(value)}</span>
}

export function Notice({ children, error = false }: { children: ReactNode; error?: boolean }) {
  return <div className={`notice ${error ? 'notice-error' : ''}`} role={error ? 'alert' : 'status'}>
    <Info size={18} aria-hidden="true" /><div>{children}</div>
  </div>
}

export function QueryState({ loading, error, retry }: { loading: boolean; error?: string; retry: () => void }) {
  const { t } = useI18n()
  if (loading) return <p className="loading" role="status"><LoaderCircle size={17} aria-hidden="true" /> {t('loading')}</p>
  if (error) return <Notice error>{error} <button className="text-button" onClick={retry}>{t('tryAgain')}</button></Notice>
  return null
}

export function PageTitle({ title, description, children }: { title: string; description?: string; children?: ReactNode }) {
  return <div className="page-title"><div><h1>{title}</h1>{description && <p>{description}</p>}</div>{children}</div>
}

export function DataTable({ headers, rows, empty }: {
  headers: string[]; rows: { key: string | number; cells: ReactNode[] }[]; empty?: string
}) {
  const { t } = useI18n()
  if (!rows.length) return <p className="empty">{empty ?? t('noRecords')}</p>
  return <div className="table-wrap" tabIndex={0} role="region" aria-label={t('resultsTable')}>
    <table><thead><tr>{headers.map(header => <th key={header} scope="col">{header}</th>)}</tr></thead>
      <tbody>{rows.map(row => <tr key={row.key}>{row.cells.map((cell, index) => <td key={index}>{cell}</td>)}</tr>)}</tbody>
    </table>
  </div>
}

export function Pager({ page, size, total, change }: { page: number; size: number; total: number; change: (page: number) => void }) {
  const { t } = useI18n()
  if (!total) return null
  return <div className="pagination">
    <span>{page * size + 1}–{Math.min(total, (page + 1) * size)} {t('of')} {total}</span>
    <div className="button-row">
      <button className="button button-small" type="button" disabled={!page} onClick={() => change(page - 1)}><ArrowLeft size={15} /> {t('previous')}</button>
      <button className="button button-small" type="button" disabled={(page + 1) * size >= total} onClick={() => change(page + 1)}>{t('next')} <ArrowRight size={15} /></button>
    </div>
  </div>
}

export function Filter({ title, value, values, change }: { title: string; value: string; values: string[]; change: (value: string) => void }) {
  const { t, trLabel } = useI18n()
  return <label className="field"><span>{title}</span><select aria-label={title} value={value} onChange={event => change(event.target.value)}>
    <option value="">{t('all')}</option>{values.map(item => <option key={item} value={item}>{trLabel(item)}</option>)}
  </select></label>
}

export function SearchField({ value, change, placeholder, title }: {
  value: string; change: (value: string) => void; placeholder: string; title?: string
}) {
  const { t } = useI18n()
  return <label className="field search-field"><span>{title ?? t('search')}</span><div><Search size={17} aria-hidden="true" />
    <input type="search" value={value} onChange={event => change(event.target.value)} maxLength={100} placeholder={placeholder} />
  </div></label>
}

export function ExportButton({ token, kind, text }: { token: string; kind: string; text?: string }) {
  const task = useTask()
  const { t } = useI18n()
  return <div className="export-control">
    <button type="button" className="button button-small" disabled={task.pending} onClick={() => void task.run(() => download(kind, token))}>
      <Download size={16} aria-hidden="true" /> {task.pending ? t('downloading') : (text ?? t('exportCsv'))}
    </button>
    {task.error && <small className="error-text" role="alert">{task.error}</small>}
  </div>
}

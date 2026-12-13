import { ArrowRight, ClipboardCheck, ClipboardList, FilePlus2, Globe, LoaderCircle, MapPin, Search, ShieldCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, body, languages, saveFile, useQuery, useTask, dateTime } from '../api'
import type { DraftReply, FollowUp, Receipt } from '../api'
import { useI18n } from '../i18n'
import { Badge, Notice, PageTitle } from '../ui'

import { FollowUps } from './FollowUps'
import { TelegramGuide, TelegramLogo } from './TelegramGuide'

const photoSource = 'https://commons.wikimedia.org/wiki/File:Rajwada_Palace,_Indore.jpg'
const receiptStorage = 'citycare-latest-receipt'

type ChannelsInfo = { telegram_enabled: boolean; telegram_bot_url: string | null }

export function Home() {
  const { t } = useI18n()
  const channels = useQuery<ChannelsInfo>('/channels')
  const tgUrl = channels.data?.telegram_bot_url

  return <>
    <section className="hero" aria-labelledby="home-title">
      <div className="shell hero-grid">
        <div className="hero-content">
          <p className="eyebrow"><MapPin size={16} aria-hidden="true" /> {t('heroEyebrow')}</p>
          <h1 id="home-title">{t('heroTitle1')}<br className="desktop-break" /> {t('heroTitle2')}</h1>
          <p className="hero-summary">{t('heroSummary')}</p>
          <div className="button-row hero-actions">
            <a className="button button-primary" href="#/submit"><FilePlus2 size={18} aria-hidden="true" /> {t('heroSubmitCta')} <ArrowRight size={17} aria-hidden="true" /></a>
            {tgUrl && <a className="button" href={tgUrl} target="_blank" rel="noopener noreferrer"><TelegramLogo /> {t('heroTelegramCta')}</a>}
            <a className="button" href="#/track"><Search size={18} aria-hidden="true" /> {t('heroTrackCta')}</a>
          </div>
          <p className="hero-note"><ShieldCheck size={16} aria-hidden="true" /> {t('heroNote')}</p>
        </div>
        <figure className="hero-photo">
          <img src="/rajwada-indore.jpg" alt={t('heroPhotoAlt')} width={1280} height={881} fetchPriority="high" />
          <figcaption><span><MapPin size={14} aria-hidden="true" /> {t('heroPhotoCaption')}</span>
            <a href={photoSource} title="Photo by Bernard Gagnon. Resized and cropped for display.">{t('heroPhotoCredit')}</a>
          </figcaption>
        </figure>
      </div>
    </section>
    <section className="shell channel-overview" aria-labelledby="channels-heading">
      <h2 id="channels-heading">{t('channelsHeading')}</h2>
      <div className="channel-grid">
        <article className="panel channel-card">
          <div className="channel-head"><Globe size={20} aria-hidden="true" /><h3>{t('channelWebTitle')}</h3></div>
          <p>{t('channelWebDesc')}</p>
          <div><a className="button button-primary" href="#/submit">{t('channelWebBtn')} <ArrowRight size={16} aria-hidden="true" /></a></div>
        </article>
        <article className="panel channel-card">
          <div className="channel-head"><TelegramLogo /><h3>{t('channelTgTitle')}</h3></div>
          <p>{t('channelTgDesc')}</p>
          {tgUrl ? <div><a className="button" href={tgUrl} target="_blank" rel="noopener noreferrer"><TelegramLogo /> {t('channelTgBtn')}</a></div>
            : <p className="small muted">{t('channelTgUnconfigured')}</p>}
        </article>
      </div>
    </section>
    <TelegramGuide />
    <section className="shell workflow-overview" aria-labelledby="workflow-heading">
      <h2 id="workflow-heading">{t('workflowHeading')}</h2>
      <div className="step-grid">
        <article><FilePlus2 aria-hidden="true" /><div><h3>{t('step1Title')}</h3><p>{t('step1Desc')}</p></div></article>
        <article><ClipboardList aria-hidden="true" /><div><h3>{t('step2Title')}</h3><p>{t('step2Desc')}</p></div></article>
        <article><ClipboardCheck aria-hidden="true" /><div><h3>{t('step3Title')}</h3><p>{t('step3Desc')}</p></div></article>
      </div>
    </section>
  </>
}

export function Submit() {
  const [language, setLanguage] = useState('english')
  const [zone, setZone] = useState('')
  const [description, setDescription] = useState('')
  const [synthetic, setSynthetic] = useState(false)
  const [receipt, setReceipt] = useState<Receipt>()
  const task = useTask()
  const { t, trLabel } = useI18n()
  const channels = useQuery<ChannelsInfo>('/channels')
  const tgUrl = channels.data?.telegram_bot_url

  return <div className="shell public-page">
    <PageTitle title={t('submitTitle')} description={t('submitDesc')}>
      {tgUrl && <a className="button button-small" href={tgUrl} target="_blank" rel="noopener noreferrer"><TelegramLogo /> {t('heroTelegramCta')}</a>}
    </PageTitle>
    {tgUrl && !receipt && <Notice>{t('preferTelegramNote')} <a className="table-link" href={tgUrl} target="_blank" rel="noopener noreferrer">{t('channelTgBtn')}</a></Notice>}
    {receipt ? <section className="panel receipt">
      <Badge value={receipt.status} />
      <h2>{t('grievanceRegistered')}</h2>
      <p>{t('saveBothDetails')}</p>
      <dl className="definition-grid"><div><dt>{t('ticketId')}</dt><dd className="mono">{receipt.case_id}</dd></div>
        <div><dt>{t('privateTrackingKey')}</dt><dd className="mono">{receipt.tracking_key}</dd></div></dl>
      <div className="button-row"><a href="#/track" className="button button-primary">{t('trackThisTicket')} <ArrowRight size={17} /></a>
        <button type="button" className="button" onClick={() => saveFile(new Blob([
          `CityCare Portal\nTicket ID: ${receipt.case_id}\nPrivate tracking key: ${receipt.tracking_key}\n`,
        ], { type: 'text/plain' }), `${receipt.case_id}-receipt.txt`)}>{t('saveReceipt')}</button>
        <button type="button" className="text-button" onClick={() => { setReceipt(undefined); setDescription(''); setZone(''); setSynthetic(false) }}>{t('submitAnother')}</button>
      </div>
    </section> : <div className="form-layout">
      <form className="panel form-stack" onSubmit={async event => {
        event.preventDefault()
        const baseText = description.trim()
        const tag = zone && !baseText.includes(zone) ? `\nPilot ward: ${zone}` : ''
        const maxBase = 8000 - tag.length
        const complaint_text = (baseText.length > maxBase ? baseText.slice(0, maxBase).trimEnd() : baseText) + tag
        const result = await task.run(() => api<Receipt>('/public/grievances', body({
          complaint_text, language, synthetic,
        })))
        if (result) {
          try { sessionStorage.setItem(receiptStorage, JSON.stringify(result.data)) } catch { /* Private storage may be unavailable. */ }
          setReceipt(result.data)
        }
      }}>
        <h2>{t('grievanceDetails')}</h2>
        <label className="field"><span>{t('languageLabel')}</span><select aria-label={t('languageLabel')} value={language} onChange={event => setLanguage(event.target.value)}>
          {languages.map(item => <option value={item} key={item}>{trLabel(item)}</option>)}
        </select></label>
        <label className="field"><span>{t('syntheticZoneLabel')}</span><select aria-label={t('syntheticZoneLabel')} value={zone} onChange={event => setZone(event.target.value)}>
          <option value="">{t('syntheticZoneAuto')}</option>
          <option value="CW-01">{t('zoneCW01')}</option>
          <option value="CW-02">{t('zoneCW02')}</option>
          <option value="CW-03">{t('zoneCW03')}</option>
          <option value="CW-04">{t('zoneCW04')}</option>
        </select><small>{t('syntheticZoneHelp')}</small></label>
        <label className="field"><span>{t('describeIssue')}</span><textarea aria-label={t('describeIssue')} required rows={7} maxLength={8000}
          value={description} onChange={event => setDescription(event.target.value)} aria-describedby="description-help"
          placeholder={t('issuePlaceholder')} />
          <small id="description-help">{description.length.toLocaleString('en-IN')} / {t('charsLimit')}</small></label>
        <label className="check-field"><input type="checkbox" required checked={synthetic} onChange={event => setSynthetic(event.target.checked)} />
          <span>{t('syntheticConfirm')}</span></label>
        {task.error && <Notice error>{task.error}</Notice>}
        <div><button className="button button-primary" disabled={task.pending || !description.trim()}>{task.pending ? t('registering') : t('registerGrievance')} <ArrowRight size={17} /></button></div>
      </form>
      <aside className="panel guide"><h2>{t('beforeSubmit')}</h2>
        <ul><li>{t('beforeSubmit1')}</li><li>{t('beforeSubmit2')}</li><li>{t('beforeSubmit3')}</li></ul>
      </aside>
    </div>}
  </div>
}

type PublicTicket = { case_id: string; status: string; language: string; created_at: string; updated_at: string; follow_ups?: FollowUp[]; approved_reply?: Pick<DraftReply, 'message'> & Partial<Pick<DraftReply, 'transparency_line'>> }

function getReceipt(): Partial<Receipt> {
  try { return JSON.parse(sessionStorage.getItem(receiptStorage) ?? '{}') } catch { return {} }
}

export function Track() {
  const [caseId, setCaseId] = useState(() => getReceipt().case_id ?? '')
  const [trackingKey, setTrackingKey] = useState(() => getReceipt().tracking_key ?? '')
  const [ticket, setTicket] = useState<PublicTicket>()
  const task = useTask()
  const { t, trLabel } = useI18n()
  const isPending = ticket?.status === 'queued' || ticket?.status === 'processing'

  useEffect(() => {
    if (!ticket || !isPending) return
    const targetId = ticket.case_id
    const key = trackingKey.trim()
    const timer = window.setInterval(async () => {
      try {
        const res = await api<PublicTicket>(`/public/grievances/${encodeURIComponent(targetId)}`,
          { headers: { 'X-Tracking-Key': key } })
        setTicket(res.data)
      } catch {
        // Ignore transient poll errors; user can still refresh manually.
      }
    }, 3000)
    return () => window.clearInterval(timer)
  }, [ticket?.case_id, isPending, trackingKey])

  return <div className="shell public-page">
    <PageTitle title={t('trackTitle')} description={t('trackDesc')} />
    <div className="form-layout">
      <form className="panel form-stack" onSubmit={async event => {
        event.preventDefault()
        setTicket(undefined)
        const result = await task.run(() => api<PublicTicket>(`/public/grievances/${encodeURIComponent(caseId.trim().toUpperCase())}`,
          { headers: { 'X-Tracking-Key': trackingKey.trim() } }))
        if (result) setTicket(result.data)
      }}>
        <label className="field"><span>{t('ticketId')}</span><input autoComplete="off" pattern="CCG-[0-9]{4}" required maxLength={8} disabled={task.pending}
          value={caseId} onChange={event => { setTicket(undefined); setCaseId(event.target.value.toUpperCase()) }} placeholder="CCG-4000" /></label>
        <label className="field"><span>{t('privateTrackingKey')}</span><input required type="password" autoComplete="off" maxLength={32} disabled={task.pending}
          value={trackingKey} onChange={event => { setTicket(undefined); setTrackingKey(event.target.value) }} /></label>
        {task.error && <Notice error>{task.error}</Notice>}
        <div><button className="button button-primary" disabled={task.pending}><Search size={17} /> {task.pending ? t('lookingUp') : t('lookUpTicket')}</button></div>
      </form>
      <aside className="panel guide"><h2>{t('whatYouSee')}</h2><p>{t('whatYouSeeDesc')}</p></aside>
    </div>
    {ticket && <>
    <section className="panel tracked-result" aria-live="polite">
      <div className="panel-heading"><h2>{ticket.case_id}</h2>{ticket.status === 'returned' ? <Badge value="awaiting_review" /> : <Badge value={ticket.status} />}</div>
      <dl className="definition-grid"><div><dt>{t('registered')}</dt><dd>{dateTime(ticket.created_at)}</dd></div>
        <div><dt>{t('lastUpdated')}</dt><dd>{dateTime(ticket.updated_at)}</dd></div><div><dt>{t('languageLabel')}</dt><dd>{trLabel(ticket.language)}</dd></div></dl>
      {isPending && <div className="processing-banner" role="status"><LoaderCircle size={17} className="spin" aria-hidden="true" /><span>{t('processingPublicBanner')}</span></div>}
      {ticket.approved_reply ? <div className="reply-preview"><h3>{t('officerApprovedReply')}</h3>
        <p>{ticket.approved_reply.message}</p>{ticket.approved_reply.transparency_line && <small>{ticket.approved_reply.transparency_line}</small>}</div>
        : <p className="muted">{t('noApprovedReplyYet')}</p>}
    </section>
    <FollowUps key={ticket.case_id} messages={ticket.follow_ups ?? []} send={async (message, requestId) => {
      const { data } = await api<PublicTicket>(
        `/public/grievances/${encodeURIComponent(caseId.trim().toUpperCase())}/follow-ups`,
        { headers: { 'X-Tracking-Key': trackingKey.trim() }, ...body({ message, request_id: requestId }) },
      )
      setTicket(current => current === ticket ? data : current)
    }} />
    </>}
  </div>
}

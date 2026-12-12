import { useRef, useState } from 'react'
import { dateTime, useTask } from '../api'
import type { FollowUp } from '../api'
import { useI18n } from '../i18n'
import { Notice } from '../ui'

export function FollowUps({ messages, officer = false, send, markReviewed }: {
  messages: FollowUp[]
  officer?: boolean
  send: (message: string, requestId: string) => Promise<void>
  markReviewed?: (throughId: number) => Promise<void>
}) {
  const { t } = useI18n()
  const [message, setMessage] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const attempt = useRef<{ text: string; id: string } | undefined>(undefined)
  const task = useTask()
  const pending = messages.filter(item => item.sender === 'resident' && !item.reviewed_at)
  const throughId = pending.at(-1)?.id

  return <section className="panel form-stack follow-ups" aria-labelledby="follow-ups-heading">
    <h2 id="follow-ups-heading">{t('followUps')}</h2>
    {messages.length ? <ol className="follow-up-list">
      {messages.map(item => <li key={item.id} data-sender={item.sender}>
        <div className="follow-up-meta">
          <strong>{t(item.sender === 'officer' ? 'followUpOfficer' : 'followUpResident')}</strong>
          <small>{dateTime(item.created_at)}</small>
          {officer && item.sender === 'resident' && !item.reviewed_at && <strong>{t('followUpNew')}</strong>}
        </div>
        <p>{item.message}</p>
      </li>)}
    </ol> : <p className="muted">{t('followUpEmpty')}</p>}
    {markReviewed && throughId !== undefined && <div><button type="button" className="button button-small"
      disabled={task.pending} onClick={() => void task.run(async () => {
        setConfirmation('')
        await markReviewed(throughId)
        setConfirmation(t('followUpReviewed'))
      })}>{t('followUpMarkReviewed')}</button></div>}
    <form className="form-stack" onSubmit={event => {
      event.preventDefault()
      if (task.pending || !message.trim()) return
      void task.run(async () => {
        const text = message.trim()
        const request = attempt.current?.text === text ? attempt.current : { text, id: crypto.randomUUID() }
        attempt.current = request
        setConfirmation('')
        await send(text, request.id)
        attempt.current = undefined
        setMessage('')
        setConfirmation(t('followUpSent'))
      })
    }}>
      <label className="field"><span>{t(officer ? 'followUpReply' : 'followUpAdd')}</span>
        <textarea rows={3} maxLength={1000} required disabled={task.pending} value={message}
          aria-describedby="follow-ups-help" onChange={event => setMessage(event.target.value)} />
        <small id="follow-ups-help">{t(officer ? 'followUpOfficerHelp' : 'followUpResidentHelp')}</small>
      </label>
      <div><button className="button button-primary" disabled={task.pending || !message.trim()}>
        {t(officer ? 'followUpSendReply' : 'followUpSend')}
      </button></div>
      {confirmation && <Notice>{confirmation}</Notice>}
      {task.error && <Notice error>{task.error}</Notice>}
    </form>
  </section>
}

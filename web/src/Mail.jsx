import { useEffect } from 'react'
import { post, useResource } from './api'
import Triage from './Triage'

// the job messages found in Gmail that need the user, kept fresh while the page is open
export function useMail() {
  const mail = useResource('/gmail/mail')
  const checking = mail.data?.checking
  useEffect(() => {
    const timer = setInterval(mail.reload, checking ? 5000 : 60000)
    return () => clearInterval(timer)
  }, [checking, mail.reload])
  return mail
}

// one of them opened: the same window as a pasted message, read with its sender, subject and date
export default function Mail({ item, leads, offer, notify, onClose, onChange }) {
  const done = (text, undo) => {
    onClose()
    onChange()
    undo ? offer(text, () => undo().then(onChange)) : notify(text)
  }
  return (
    item && (
      <Triage
        key={item.id}
        mail={item}
        leads={leads}
        onClose={onClose}
        onDismiss={() => post('/gmail/dismiss', { id: item.id }).then(() => done('Removed the email from Your move', () => post('/gmail/restore', { id: item.id })))}
        onSaved={(lead) => done(lead.stage === 'Closed' ? `Logged ${lead.company} as declined` : `Saved the message on ${lead.company}`)}
        onDone={({ lead, requestId, text }) => done(text, () => post(`/leads/${encodeURIComponent(lead.id)}/undo`, { requestId, version: lead.version }))}
      />
    )
  )
}

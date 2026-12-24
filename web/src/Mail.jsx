import { useEffect, useState } from 'react'
import { post, useResource } from './api'
import Toasts from './Toast'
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
export default function Mail({ item, leads, onClose, onChange }) {
  const [notice, setNotice] = useState(null)
  const done = (text, undo) => {
    onClose()
    onChange()
    setNotice({ id: Date.now(), text, saved: Boolean(undo), undo })
  }
  const undo = () =>
    notice.undo().then(
      () => (setNotice(null), onChange()),
      () => setNotice({ id: Date.now(), error: 'Couldn’t undo that. The application changed since.' }),
    )

  // while this notice shows, U undoes it and not the last role passed or saved
  useEffect(() => {
    if (!notice?.undo) return
    const onKey = (event) => {
      if (event.key.toLowerCase() !== 'u' || event.metaKey || event.ctrlKey || event.altKey || event.repeat || event.target.closest('input, textarea, select, [contenteditable], dialog')) return
      event.preventDefault()
      event.stopImmediatePropagation()
      undo()
    }
    addEventListener('keydown', onKey, true)
    return () => removeEventListener('keydown', onKey, true)
  }, [notice])

  return (
    <>
      {item && (
        <Triage
          key={item.id}
          mail={item}
          leads={leads}
          onClose={onClose}
          onDismiss={() => post('/gmail/dismiss', { id: item.id }).then(() => (onClose(), onChange()))}
          onSaved={(lead) => done(lead.stage === 'Closed' ? `Logged ${lead.company} as declined` : `Saved the message on ${lead.company}`)}
          onDone={({ lead, requestId, text }) => done(text, () => post(`/leads/${encodeURIComponent(lead.id)}/undo`, { requestId, version: lead.version }))}
        />
      )}
      {notice && (
        <Toasts
          toasts={[notice]}
          undoWindow={6000}
          onUndo={undo}
          onClose={() => setNotice(null)}
        />
      )}
    </>
  )
}

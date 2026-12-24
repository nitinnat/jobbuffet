import { useEffect, useRef, useState } from 'react'
import { post, useResource } from './api'
import Info from './Info'
import { Notice } from './Modal'
import { short } from './stages'
import { Failure } from './ui'
import { Tile, button } from './ui/bento'

const google = 'https://console.cloud.google.com'
const time = (at) => `${short(at)}, ${new Date(at).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })}`

function Step({ href, children }) {
  return (
    <a href={google + href} target="_blank" rel="noopener noreferrer" className="font-semibold underline underline-offset-2">
      {children}
    </a>
  )
}

export default function Gmail() {
  const gmail = useResource('/gmail')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const picker = useRef(null)
  const data = gmail.data
  const waiting = data && (data.checking || (data.client && !data.connected))
  useEffect(() => {
    if (!waiting) return
    const timer = setInterval(gmail.reload, 2000)
    return () => clearInterval(timer)
  }, [waiting, gmail.reload])

  if (!data)
    return gmail.error ? (
      <Tile>
        <Failure what="Gmail settings" retry={gmail.retry} />
      </Tile>
    ) : (
      <div aria-busy="true" aria-label="Loading Gmail settings" className="skeleton h-56 rounded-[20px]" />
    )

  function act(route, body = {}) {
    setBusy(true)
    setError(null)
    return post(`/gmail/${route}`, body)
      .then(gmail.reload, (failure) => setError(failure.body?.reason ?? 'That didn’t work. Try again.'))
      .finally(() => setBusy(false))
  }
  const add = (event) => {
    const [file] = event.target.files
    event.target.value = ''
    file?.text().then((text) => act('client', { file: text }))
  }

  return (
    <Tile aria-labelledby="gmail-title">
      <h2 id="gmail-title" className="text-heading font-black tracking-[-0.03em]">
        Gmail
        <Info label="Gmail">
          Searches for mail from companies you applied to, job application systems and recruiters, back 30 days and then every 10 minutes while the app is open. To add any other email, give it the
          label {data.label} in Gmail.
        </Info>
      </h2>
      <p className="mt-1 max-w-[62ch] text-muted">
        Read-only. Your job emails are sorted on this computer{data.reads ? ', and unclear ones by the AI you allowed' : ''}.
      </p>
      <input ref={picker} type="file" accept=".json,application/json" onChange={add} aria-label="Google client file" className="hidden" />
      {data.connected ? (
        <>
          <p className="mt-4 font-semibold wrap-anywhere">{data.address}</p>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <button type="button" disabled={busy || data.checking} onClick={() => act('check')} className={`${button('quiet')} disabled:opacity-50`}>
              {data.checking ? 'Checking…' : 'Check now'}
            </button>
            <button type="button" disabled={busy} onClick={() => act('disconnect')} className={`${button('quiet')} disabled:opacity-50`}>
              Disconnect
            </button>
            <p role="status" className="text-muted">
              {!data.checking && data.checked && `Checked ${time(data.checked)}`}
            </p>
            {data.waiting > 0 && (
              <a href="#today" className="font-semibold underline underline-offset-2">
                {data.waiting} to review
              </a>
            )}
          </div>
        </>
      ) : data.client ? (
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <a href="/gmail/connect" target="_blank" rel="noopener" className={button('primary')}>
            Connect Gmail
          </a>
          <button type="button" disabled={busy} onClick={() => picker.current.click()} className={`${button('quiet')} disabled:opacity-50`}>
            Use another Google file
          </button>
        </div>
      ) : (
        <>
          <ol className="mt-4 grid list-decimal gap-2 pl-5">
            <li>
              <Step href="/auth/overview/personal">Set up a personal Google project</Step>, or use one you have
              <Info label="using a project you have">If its publishing status is Testing, Google ends the sign-in every 7 days. A personal project has no such limit.</Info>
            </li>
            <li>
              <Step href="/apis/library/gmail.googleapis.com">Turn on the Gmail API</Step> in it
            </li>
            <li>
              <Step href="/auth/clients/create">Create a new client</Step> of the type Desktop app, and download its file
              <Info label="the client file">Google offers the file only when a client is created, so an older client’s can’t be downloaded again.</Info>
            </li>
          </ol>
          <button type="button" disabled={busy} onClick={() => picker.current.click()} className={`${button('primary')} mt-4 disabled:opacity-50`}>
            Add the file
          </button>
        </>
      )}
      <div className="mt-3 empty:hidden">
        <Notice>{error ?? (!data.checking && data.error)}</Notice>
      </div>
    </Tile>
  )
}

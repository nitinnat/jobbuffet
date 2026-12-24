import { useEffect, useRef, useState } from 'react'
import { useLeaveGuard } from './Saved'
import { Arrow } from './ui'
import { Button, Label } from './ui/bento'

// only the desktop app has it; Docker and an ordinary browser open the posting in a new tab
export const applying = window.applying

const icons = {
  back: 'M15 5l-7 7 7 7',
  reload: 'M19 12a7 7 0 1 1-2.1-5M19 4v4h-4',
  close: 'M6 6l12 12M18 6 6 18',
}

function Tool({ name, label, ...props }) {
  return (
    <button type="button" aria-label={label} title={label} className="flex size-9 flex-none items-center justify-center rounded-[10px] hover:bg-ink/[0.06] disabled:opacity-30" {...props}>
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d={icons[name]} />
      </svg>
    </button>
  )
}

function List({ label, tone, items }) {
  return (
    items.length > 0 && (
      <section aria-label={label}>
        <h2 className="flex items-center gap-2 font-bold">
          <i className={`size-2.5 rounded-full ${tone}`} />
          {label}
          <span className="text-muted tabular-nums">{items.length}</span>
        </h2>
        <ul className="mt-1 space-y-1 pl-[18px] text-meta text-muted">
          {items.map((item, at) => (
            <li key={at} className="line-clamp-2">
              {item.question}
              {item.required && ' *'}
            </li>
          ))}
        </ul>
      </section>
    )
  )
}

// the employer's own page in the app, beside what was filled. The page itself is drawn by the shell over `frame`
export default function Apply({ job, onApplied, onClose }) {
  const [state, setState] = useState({ loading: true, filled: [], check: [], left: [] })
  const [leaving, setLeaving] = useState(null)
  const dialog = useRef(null)
  const frame = useRef(null)
  useLeaveGuard(Boolean(state.started))

  useEffect(() => {
    dialog.current.showModal()
    const stop = applying.watch((next) => setState((previous) => ({ ...previous, ...next })))
    const place = () => {
      const { x, y, width, height } = frame.current.getBoundingClientRect()
      applying.place({ x, y, width, height })
    }
    const sizes = new ResizeObserver(place)
    applying.open(job.id).then((opened) => (opened ? sizes.observe(frame.current) : setState((previous) => ({ ...previous, loading: false, failed: true }))))
    addEventListener('resize', place)
    return () => {
      stop()
      sizes.disconnect()
      removeEventListener('resize', place)
      applying.close(true)
    }
  }, [])

  const leave = (action, then) => applying[action]().then((left) => (left ? then?.() : setLeaving({ action, then })))
  const sure = () => {
    const { action, then } = leaving
    setLeaving(null)
    applying[action](true).then(then)
  }
  const { host, rest } = URL.canParse(state.url) ? { host: new URL(state.url).origin.replace('https://', ''), rest: state.url.slice(new URL(state.url).origin.length) } : { host: '', rest: '' }
  const { filled, check, left } = state
  const any = filled.length + check.length > 0

  return (
    <dialog
      ref={dialog}
      aria-label={`Application form for ${job.title} at ${job.company}`}
      onCancel={(event) => {
        event.preventDefault()
        leave('close', onClose)
      }}
      // a second Escape closes a dialog whatever the page says
      onClose={() => dialog.current.showModal()}
      className="m-0 h-dvh max-h-none w-full max-w-none bg-page text-ink"
    >
      <div className="flex h-full flex-col">
        <header className="flex flex-none items-center gap-1 border-b border-tile-line bg-white px-2 py-1.5">
          <Tool name="close" label="Close" onClick={() => leave('close', onClose)} />
          <Tool name="back" label="Back" disabled={!state.back} onClick={() => leave('back')} />
          <Tool name="reload" label="Reload" onClick={() => leave('reload')} />
          <p aria-label="Address" title={state.url} className="mx-1 min-w-0 flex-1 truncate rounded-[10px] bg-page px-3 py-2">
            <b className="font-bold">{host}</b>
            <span className="text-muted">{rest}</span>
          </p>
          <Button variant="ghost" aria-label="Open in my browser" title="Open in my browser" onClick={applying.external} className="px-2.5">
            <span className="max-sm:hidden">Open in my browser</span>
            <Arrow />
          </Button>
        </header>
        <div className="flex min-h-0 flex-1 max-[900px]:flex-col-reverse">
          <aside className="flex flex-none flex-col gap-3 overflow-y-auto border-tile-line bg-white p-3 max-[900px]:max-h-[38%] max-[900px]:border-t min-[900px]:w-[270px] min-[900px]:border-r min-[900px]:p-4">
            <div className="max-[900px]:hidden">
              <Label>{job.company}</Label>
              <p className="mt-1 text-title leading-tight font-black">{job.title}</p>
            </div>
            {leaving ? (
              <div role="alertdialog" aria-label="Leave this form?" className="flex flex-wrap items-center gap-2">
                <p className="mr-auto font-bold">Leave this form? What’s in it will be lost.</p>
                <Button variant="quiet" autoFocus onClick={() => setLeaving(null)}>
                  Stay
                </Button>
                <Button variant="urgent" onClick={sure}>
                  Leave
                </Button>
              </div>
            ) : (
              <div className="flex flex-wrap gap-2 min-[900px]:flex-col">
                <Button disabled={!state.fillable || state.loading || state.busy} onClick={() => applying.fill('answers')}>
                  {state.busy ? 'Filling…' : 'Fill'}
                </Button>
                {state.saves && <p className="w-full text-meta text-muted">{state.saves} saves each answer as soon as it is filled in.</p>}
                {state.resume && (
                  <Button variant="quiet" disabled={state.busy} onClick={() => applying.fill('resume')} className="h-auto py-1.5 whitespace-normal">
                    {state.resume === 'tailored' ? 'Upload tailored résumé now' : 'Upload master résumé now'}
                  </Button>
                )}
                {state.place && (
                  <Button variant="quiet" disabled={state.busy} onClick={() => applying.fill('place')} className="h-auto py-1.5 whitespace-normal">
                    Send location to look it up
                  </Button>
                )}
                {any && (
                  <Button variant="quiet" disabled={state.busy} onClick={() => applying.clear()}>
                    Clear
                  </Button>
                )}
                {(any || state.attached || state.tried) && (
                  <Button variant="quiet" onClick={() => leave('close', onApplied)}>
                    Record applied
                  </Button>
                )}
              </div>
            )}
            {state.tried && !state.busy && !any && !left.length && <p role="status">No form to fill on this page.</p>}
            {any && <p role="status" className="font-bold">Check it, then submit it on the page.</p>}
            {(any || state.tried) && (
              <div className="flex flex-col gap-3 max-[900px]:grid max-[900px]:grid-cols-[repeat(auto-fit,minmax(140px,1fr))]">
                <List label="Needs checking" tone="bg-warm" items={check} />
                <List label="Left empty" tone="ring-2 ring-muted ring-inset" items={left} />
                <List label="Filled" tone="bg-people" items={filled} />
              </div>
            )}
            {state.attached && <p className="text-meta break-words text-muted">Résumé uploaded: {state.attached}</p>}
          </aside>
          <div ref={frame} className="min-h-0 min-w-0 flex-1">
            {state.failed && (
              <div role="alert" className="flex h-full flex-col items-center justify-center gap-3 p-6">
                <p className="font-bold">This page didn’t open.</p>
                <Button variant="quiet" onClick={() => applying.reload(true)}>
                  Try again
                </Button>
              </div>
            )}
          </div>
        </div>
      </div>
    </dialog>
  )
}

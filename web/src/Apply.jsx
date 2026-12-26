import { useEffect, useRef, useState } from 'react'
import { get, post, useResource } from './api'
import { useLeaveGuard } from './Saved'
import { resumeName } from './SentResume'
import { Targets, lengths } from './TargetPicker'
import { Arrow, Pages, Segmented } from './ui'
import { Button, Label } from './ui/bento'

// only the desktop app has it; Docker and an ordinary browser open the posting in a new tab
export const applying = window.applying

// whether the desktop app can open and fill this role's form
export function useForm(id) {
  const [form, setForm] = useState(false)
  useEffect(() => void (applying && get(`/application-form/${encodeURIComponent(id)}`).then(() => setForm(true), () => {})), [id])
  return form
}

// can still be focused while it can't be pressed, so the keyboard keeps its place
const Act = ({ off, onClick, className = '', ...props }) => <Button aria-disabled={Boolean(off)} onClick={() => off || onClick()} className={`aria-disabled:opacity-40 ${className}`} {...props} />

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

// the résumé to be uploaded, drawn where the form is, and the others to pick from
function Look({ id, onUpload, onClose }) {
  const [state, setState] = useState({})
  const latest = useRef(0)
  const show = (choice = {}) => {
    const mine = ++latest.current
    setState((previous) => ({ ...previous, ...choice, loading: true, failed: false }))
    post(`/application-form/${encodeURIComponent(id)}/resume`, choice).then(
      (resume) => mine === latest.current && resume && setState({ resume, target: resume.target, length: resume.length ?? 'short' }),
      () => mine === latest.current && setState((previous) => ({ ...previous, loading: false, failed: true })),
    )
  }
  useEffect(() => show(), [])
  const { resume, target, length, loading, failed } = state
  return (
    <section aria-label="Résumé to upload" className="flex h-full flex-col">
      <div className="flex flex-none flex-wrap items-center gap-2 border-b border-tile-line bg-white p-3">
        <Targets master value={target} onChange={(target) => show({ target, length })} />
        {target && target !== 'master' && <Segmented label="Length" value={length} options={lengths(resume?.pages ? resume.pages.length - (resume.length === 'long' ? 1 : 0) : 1)} onChange={(length) => show({ target, length })} />}
        <span className="ml-auto flex gap-2">
          <Button variant="quiet" onClick={onClose}>
            Back to the form
          </Button>
          {resume?.pages && (
            <Act off={loading || failed} onClick={() => onUpload(resume.held)}>
              Upload {resumeName(resume)}
            </Act>
          )}
        </span>
      </div>
      <div tabIndex={0} aria-label="Pages" className="min-h-0 flex-1 overflow-y-auto p-4">
        <div className="mx-auto flex max-w-[720px] flex-col gap-4">
          {failed && <p role="alert">Couldn’t load the résumé.</p>}
          {resume?.problem ? <Problem resume={resume} /> : <Pages images={resume?.pages} label={resume ? resumeName(resume) : 'the résumé'} stale={loading} />}
        </div>
      </div>
    </section>
  )
}
const Problem = ({ resume }) => (
  <p role="alert">
    {resume.targetName ? `The ${resumeName(resume)}` : 'The résumé you chose'} can’t be built: {resume.problem}
  </p>
)

// the employer's own page in the app, beside what was filled. The page itself is drawn by the shell over `frame`
export default function Apply({ job, onApplied, onClose }) {
  const [state, setState] = useState({ loading: true, filled: [], check: [], left: [] })
  const [leaving, setLeaving] = useState(null)
  const [looking, setLooking] = useState(false)
  const dialog = useRef(null)
  const frame = useRef(null)
  const first = useRef(null)
  const recent = useRef(null)
  useLeaveGuard(Boolean(state.started))

  useEffect(() => {
    dialog.current.showModal()
    first.current.focus()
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

  const controls = () => [...dialog.current.querySelectorAll('button:not(:disabled), select, [tabindex="0"]:not([data-edge])')]
  // back from the form: to where the keyboard was, or past the end it left by to the other end of the bar
  useEffect(() => {
    const from = state.focus?.from
    if (!from) return
    const kept = recent.current?.isConnected ? recent.current : first.current
    ;(from === 'form' ? kept : from === 'end' ? first.current : controls().at(-1)).focus()
  }, [state.focus?.at])
  const edge = (other) =>
    state.open && (
      <span
        data-edge
        tabIndex={0}
        onFocus={(event) => {
          event.target.blur()
          applying.focus().then((entered) => entered || controls().at(other).focus())
        }}
      />
    )
  const look = (on) => {
    setLooking(on)
    return applying.look(on)
  }

  const leave = (action, then) =>
    applying[action]().then((left) => {
      if (!left) return setLeaving({ action, then, held: true })
      then?.()
    })
  // asked once: a form that was used and not recorded may have been sent
  const close = () => (state.started || !state.worked ? leave('close', onClose) : setLeaving({ action: 'close', then: onClose }))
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
        close()
      }}
      onFocus={({ target }) => 'edge' in target.dataset || (recent.current = target)}
      // a second Escape closes a dialog whatever the page says
      onClose={() => dialog.current.showModal()}
      className="m-0 h-dvh max-h-none w-full max-w-none bg-page text-ink"
    >
      <div className="flex h-full flex-col">
        <header className="flex flex-none items-center gap-1 border-b border-tile-line bg-white px-2 py-1.5">
          {edge(-1)}
          <button
            ref={first}
            type="button"
            aria-keyshortcuts="F6"
            onClick={() => applying.focus()}
            className="flex-none rounded-[10px] bg-decide px-3 py-2 font-bold text-page not-focus-visible:sr-only"
          >
            To the form and back: F6
          </button>
          <Tool name="close" label="Close" onClick={close} />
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
              <div role="alertdialog" aria-label={leaving.held ? 'Leave this form?' : 'Did you apply?'} className="flex flex-wrap items-center gap-2">
                <p className="mr-auto font-bold">
                  {leaving.held ? `Leave this form? ${state.saves ? `${state.saves} already has what’s in it.` : 'What’s in it will be lost.'}` : 'Did you apply?'}
                </p>
                <Button
                  variant="quiet"
                  autoFocus
                  onClick={() => {
                    setLeaving(null)
                    requestAnimationFrame(() => first.current.focus())
                  }}
                >
                  Stay
                </Button>
                {leaving.action === 'close' && state.worked && leaving.then !== onApplied && (
                  <Button onClick={() => applying.close(true).then(onApplied)}>Record applied</Button>
                )}
                <Button variant={leaving.held ? 'urgent' : 'quiet'} onClick={sure}>
                  {leaving.held ? 'Leave' : 'Not yet'}
                </Button>
              </div>
            ) : (
              <div className="flex flex-wrap gap-2 min-[900px]:flex-col">
                <Act off={!state.fillable || state.loading || state.busy || looking} onClick={() => applying.fill('answers')}>
                  {state.busy ? 'Filling…' : 'Fill'}
                </Act>
                {state.saves && <p className="w-full text-meta text-muted">Each answer is sent to {state.saves} as it is filled in, before you submit.</p>}
                {state.resume && !looking && (
                  <>
                    {state.resume.problem ? (
                      <Problem resume={state.resume} />
                    ) : state.resume.changed ? (
                      <p role="status">The {resumeName(state.resume)} changed since you last saw it.</p>
                    ) : (
                      <Act variant="quiet" off={state.busy} onClick={() => applying.fill('resume')} className="h-auto py-1.5 whitespace-normal">
                        Upload {resumeName(state.resume)}
                      </Act>
                    )}
                    <Act variant={state.resume.problem || state.resume.changed ? 'quiet' : 'ghost'} off={state.busy} onClick={() => look(true)}>
                      {state.resume.problem ? 'Choose another' : 'Look at it'}
                    </Act>
                  </>
                )}
                {state.place && (
                  <Act variant="quiet" off={state.busy} onClick={() => applying.fill('place')} className="h-auto py-1.5 whitespace-normal">
                    Send location to look it up
                  </Act>
                )}
                {any && (
                  <Act variant="quiet" off={state.busy} onClick={() => applying.clear()}>
                    Clear
                  </Act>
                )}
                {(state.open || state.worked) && (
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
            {state.uploaded && (
              <p role="status" className="text-meta break-words text-muted">
                Uploaded: {resumeName(state.uploaded)}, {state.uploaded.fileName}
              </p>
            )}
            {state.unkept && <p role="alert">Not saved in Applications yet. Trying again…</p>}
          </aside>
          <div ref={frame} className="min-h-0 min-w-0 flex-1">
            {looking && (
              <Look
                id={job.id}
                // another window can have picked or edited since
                onUpload={(held) => look(false).then((now) => (now === held ? applying.fill('resume') : look(true)))}
                onClose={() => look(false)}
              />
            )}
            {state.failed && !looking && (
              <div role="alert" className="flex h-full flex-col items-center justify-center gap-3 p-6">
                <p className="font-bold">This page didn’t open.</p>
                <Button variant="quiet" onClick={() => applying.reload(true)}>
                  Try again
                </Button>
              </div>
            )}
          </div>
        </div>
        {edge(0)}
      </div>
    </dialog>
  )
}

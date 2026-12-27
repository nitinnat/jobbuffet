import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

const verbs = { pass: 'Passed on', save: 'Saved', apply: 'Applied to' }
const message = (toast) => toast.error ?? toast.text ?? `${verbs[toast.kind]} ${toast.job.company}`
const reasons = ['Not a fit', 'Compensation', 'Location', 'Work or industry', 'Seniority', 'Team scope', 'Already reviewed']
const choice = (on) =>
  `rounded-full px-2.5 py-1 text-[12px] font-medium whitespace-nowrap transition-colors focus-visible:outline-[#f6cf85] ${
    on ? 'bg-white text-ink' : 'bg-white/10 text-white/85 hover:bg-white/20 hover:text-white'
  }`

// the toast holds still while it has focus or the pointer, so a reason can be picked without racing the countdown
function Toast({ toast, undoWindow, onUndo, onClose, onReason }) {
  const { job, kind, saved } = toast
  const [reason, setReason] = useState(null)
  const [focused, setFocused] = useState(false)
  const [hovered, setHovered] = useState(false)
  // a touch starts the countdown again: a finger can't hold it as a pointer does
  const [touched, setTouched] = useState(0)
  const left = useRef(undoWindow)
  const counted = useRef(0)
  const held = focused || hovered
  const asking = kind === 'pass' && saved && !toast.error

  useEffect(() => {
    if (counted.current !== touched) {
      counted.current = touched
      left.current = undoWindow
    }
    if (held) return
    const start = Date.now()
    const timer = setTimeout(() => onClose(toast.id), left.current)
    return () => {
      clearTimeout(timer)
      left.current -= Date.now() - start
    }
  }, [held, touched])

  // a click or a typed reason hands focus back to the page so the countdown resumes; a chip picked by keyboard keeps focus
  function note(text, release) {
    if (release) document.activeElement.blur()
    if (!text || text === reason) return
    setReason(text)
    onReason(toast, text).catch(() => setReason(null))
  }

  return (
    <div
      onFocus={() => setFocused(true)}
      onBlur={(event) => !event.currentTarget.contains(event.relatedTarget) && setFocused(false)}
      onPointerEnter={(event) => event.pointerType === 'mouse' && setHovered(true)}
      onPointerLeave={() => setHovered(false)}
      onPointerDown={(event) => {
        if (event.pointerType !== 'mouse') setTouched((count) => count + 1)
      }}
      className={`pointer-events-auto relative max-w-full animate-rise overflow-hidden rounded-2xl bg-ink py-3 pr-3 pl-5 text-white shadow-[0_16px_40px_-12px_#000a] ${asking ? 'w-[460px]' : ''}`}
    >
      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1">
          <p className={`text-[13.5px] ${toast.error ? '' : 'truncate'}`}>
            {toast.error ?? toast.text ?? (
              <>
                {verbs[kind]} <b className="font-semibold">{job.company}</b>
              </>
            )}
          </p>
          {kind === 'apply' && <p className="mt-0.5 text-[12px] text-white/70">Follow-up reminders are on</p>}
        </div>
        {saved && (
          <button
            onClick={() => onUndo(toast)}
            aria-keyshortcuts="U"
            className="rounded-lg px-2.5 py-1.5 font-semibold text-[#f6cf85] transition-colors hover:bg-white/10 focus-visible:outline-[#f6cf85]"
          >
            Undo
            <kbd className="ml-2 hidden rounded border border-current px-[5px] py-px font-mono text-[10.5px] opacity-80 sm:pointer-fine:inline">U</kbd>
          </button>
        )}
        <button
          onClick={() => onClose(toast.id)}
          aria-label="Dismiss"
          className="flex size-7 flex-none items-center justify-center rounded-lg text-white/70 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-[#f6cf85]"
        >
          <svg width="12" height="12" viewBox="0 0 12 12" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
            <path d="m2 2 8 8m0-8-8 8" />
          </svg>
        </button>
      </div>
      {asking && (
        <div role="group" aria-label="Why pass?" aria-keyshortcuts="R" data-reasons className="mt-2.5 mr-2 mb-1 flex flex-wrap items-center gap-1.5">
          <kbd title="Press R to pick a reason" className="hidden rounded border border-white/40 px-[5px] py-px font-mono text-[10.5px] text-white/70 sm:pointer-fine:inline">
            R
          </kbd>
          {reasons.map((text) => (
            <button key={text} aria-pressed={reason === text} onClick={(event) => note(text, event.detail > 0)} className={choice(reason === text)}>
              {text}
            </button>
          ))}
          <form
            onSubmit={(event) => {
              event.preventDefault()
              note(event.currentTarget.elements.reason.value.trim(), true)
            }}
            className="min-w-36 flex-1"
          >
            <input
              name="reason"
              maxLength={120}
              placeholder="Other reason, then Enter"
              aria-label="Other reason"
              className="w-full rounded-full bg-white/10 px-3 py-1 text-[12px] text-white outline-none placeholder:text-white/50 focus-visible:ring-2 focus-visible:ring-[#f6cf85]"
            />
          </form>
        </div>
      )}
      {saved && (
        <i
          key={touched}
          className="warm-gradient absolute inset-x-0 bottom-0 h-0.5 origin-left animate-countdown"
          style={{ animationDuration: undoWindow + 'ms', animationPlayState: held ? 'paused' : 'running' }}
        />
      )}
    </div>
  )
}

// an open modal dialog makes the rest of the page inert, so the stack renders inside the topmost one to stay above it and usable,
// at the top where it covers no panel action
export default function Toasts({ toasts, ...handlers }) {
  const [host, setHost] = useState(null)
  const latest = useRef()
  latest.current = { toast: toasts.findLast((toast) => toast.saved), undo: handlers.onUndo }
  useEffect(() => {
    const find = () => setHost([...document.querySelectorAll('dialog[open]')].at(-1) ?? null)
    const watch = new MutationObserver(find)
    watch.observe(document.body, { subtree: true, childList: true, attributeFilter: ['open'] })
    find()
    return () => watch.disconnect()
  }, [])
  useEffect(() => {
    const onKey = (event) => {
      const key = event.key.toLowerCase()
      if (!['r', 'u'].includes(key) || event.metaKey || event.ctrlKey || event.altKey || event.repeat || event.defaultPrevented) return
      if (event.target.closest('input, textarea, select, [contenteditable]')) return
      if (key === 'u') {
        const { toast, undo } = latest.current
        if (!toast) return
        event.preventDefault()
        return undo(toast)
      }
      const chip = [...document.querySelectorAll('[data-reasons]')].at(-1)?.querySelector('button')
      if (!chip) return
      event.preventDefault()
      chip.focus()
    }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  }, [])

  return (
    <>
      <p role="status" className="sr-only">
        {toasts.map(message).join('. ')}
      </p>
      {createPortal(
        <div
          className={`pointer-events-none fixed inset-x-0 top-3 z-50 flex flex-col items-center gap-2 px-4 ${host ? '' : 'sm:top-auto sm:bottom-5 sm:items-end sm:px-10'}`}
        >
          {toasts.map((toast) => (
            <Toast key={toast.id} toast={toast} {...handlers} />
          ))}
        </div>,
        host ?? document.body,
      )}
    </>
  )
}

import { useEffect, useRef, useState } from 'react'

export const input =
  'w-full rounded-xl bg-page px-3 py-2 text-[13px] text-ink placeholder:text-muted/70 shadow-[inset_0_0_0_1px_#0000000f] transition-shadow focus:shadow-[inset_0_0_0_1.5px_#111318] focus:outline-none'
export const primary =
  'rounded-full bg-ink px-4 py-2 font-semibold text-white transition-colors hover:bg-ink/85 active:scale-[0.98]'
export const quiet = 'rounded-full bg-page px-4 py-2 font-semibold transition-colors hover:bg-pill active:scale-[0.98]'

export function Notice({ children }) {
  return (
    children && (
      <p role="alert" className="rounded-xl bg-amber-50 px-3 py-2 text-[12.5px] text-amber-900 ring-1 ring-amber-200">
        {children}
      </p>
    )
  )
}

export function Close({ onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label="Close"
      className="flex size-8 flex-none items-center justify-center rounded-full text-muted transition-colors hover:bg-page hover:text-ink"
    >
      <svg width="12" height="12" viewBox="0 0 12 12" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
        <path d="m2 2 8 8m0-8-8 8" />
      </svg>
    </button>
  )
}

export default function Modal({ label, onClose, mayClose = () => true, drawer, size = 'm-auto w-[calc(100%-2rem)] max-w-[400px]', children }) {
  const ref = useRef(null)
  const [opener] = useState(() => document.activeElement)
  const agreed = useRef(false)
  const leave = () => (agreed.current = mayClose())
  useEffect(() => {
    ref.current.showModal()
    // autoFocus acts before the dialog is open, when nothing in it can be focused
    ref.current.querySelector('[data-focus]')?.focus()
    return () => (document.getElementById(opener.id) ?? opener).focus()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-label={label}
      // a browser lets only the first Escape be refused; a second one closes the dialog, so staying opens it again
      onClose={(event) => (agreed.current || leave() ? onClose(event) : ref.current.showModal())}
      onCancel={(event) => event.target === ref.current && event.cancelable && !leave() && event.preventDefault()}
      onClick={(event) => event.target === ref.current && leave() && ref.current.close()}
      className={`animate-rise bg-transparent text-ink backdrop:bg-ink/35 ${
        drawer ? 'my-0 mr-0 ml-auto h-dvh max-h-none w-full max-w-[480px]' : size
      }`}
    >
      {children}
    </dialog>
  )
}

import { useEffect, useId, useRef } from 'react'

// a small "i" for what a number or setting means when its name can't carry it; opens on hover, click or tap, in the top
// layer so a card or window never clips it. Prefer a clearer label: this is for what would otherwise mislead
export default function Info({ label, trigger, children }) {
  const id = useId()
  const button = useRef(null)
  const tip = useRef(null)
  const timer = useRef(null)
  useEffect(() => () => clearTimeout(timer.current), [])
  const show = () => {
    const box = tip.current
    if (box.matches(':popover-open')) return
    box.showPopover()
    const at = button.current.getBoundingClientRect()
    const below = at.bottom + 6
    box.style.left = `${Math.max(12, Math.min(at.left - 12, innerWidth - box.offsetWidth - 12))}px`
    box.style.top = `${below + box.offsetHeight > innerHeight - 12 ? at.top - 6 - box.offsetHeight : below}px`
  }
  const hover = (on) => (event) => {
    if (event.pointerType !== 'mouse') return
    clearTimeout(timer.current)
    timer.current = setTimeout(() => (on ? show() : tip.current.matches(':popover-open') && tip.current.hidePopover()), on ? 200 : 150)
  }
  return (
    <span className="inline-flex align-middle" onPointerEnter={hover(true)} onPointerLeave={hover(false)}>
      <button ref={button} type="button" onClick={show} aria-label={trigger ? label : `About ${label}`} aria-describedby={id} className={trigger ? 'tap font-semibold text-ink underline decoration-pill underline-offset-2 hover:decoration-ink' : 'tap ml-1.5 flex size-4 items-center justify-center rounded-full opacity-60 hover:opacity-100'}>
        {trigger ?? <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
          <circle cx="12" cy="12" r="9.5" />
          <path d="M12 11v5.5M12 7.5v.01" />
        </svg>}
      </button>
      <span
        ref={tip}
        id={id}
        popover="auto"
        className="fixed inset-auto m-0 w-max max-w-[min(20rem,calc(100vw-1.5rem))] rounded-xl bg-ink px-3.5 py-2.5 text-left text-[12.5px] leading-[1.45] font-normal tracking-normal text-white normal-case"
      >
        {children}
      </span>
    </span>
  )
}

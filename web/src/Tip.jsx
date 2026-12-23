import { useEffect, useId, useRef, useState } from 'react'

// a disclosure that opens on click or tap, and on hover after a short delay with a mouse; Escape or a press outside closes it
export default function Tip({ label, trigger, className = '', place = 'left-0', tone = 'bg-ink text-white', wide, children }) {
  const [open, setOpen] = useState(false)
  const root = useRef(null)
  const timer = useRef(null)
  const id = useId()

  useEffect(() => {
    if (!open) return
    const away = (event) => !root.current.contains(event.target) && setOpen(false)
    document.addEventListener('pointerdown', away)
    return () => document.removeEventListener('pointerdown', away)
  }, [open])
  useEffect(() => () => clearTimeout(timer.current), [])

  const hover = (on) => (event) => {
    if (event.pointerType !== 'mouse') return
    clearTimeout(timer.current)
    timer.current = setTimeout(() => setOpen(on), on ? 350 : 150)
  }

  return (
    <span ref={root} className="relative inline-flex flex-none" onPointerEnter={hover(true)} onPointerLeave={hover(false)} onKeyDown={(event) => event.key === 'Escape' && setOpen(false)}>
      <button type="button" aria-expanded={open} aria-controls={id} aria-label={label} onClick={() => setOpen(!open)} className={`tap ${className}`}>
        {trigger}
      </button>
      <span
        id={id}
        hidden={!open}
        className={`absolute top-full z-30 mt-1.5 rounded-xl px-3.5 py-3 text-left text-[12.5px] leading-[1.45] font-normal whitespace-normal shadow-card max-sm:fixed max-sm:inset-x-3 max-sm:top-auto max-sm:bottom-3 max-sm:max-h-[70dvh] max-sm:w-auto max-sm:overflow-y-auto ${
          wide ? 'w-[min(26rem,calc(100vw-2rem))]' : 'w-[min(20rem,calc(100vw-2rem))]'
        } ${tone} ${place}`}
      >
        {open && children}
      </span>
    </span>
  )
}

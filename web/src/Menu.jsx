import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { Arrow } from './ui'

const item =
  'flex w-full items-center gap-2 rounded-[8px] px-2.5 py-1.5 text-left font-medium outline-none transition-colors hover:bg-page focus:bg-page disabled:opacity-50 pointer-coarse:min-h-11'
const label = 'px-2.5 py-1 text-meta font-semibold text-muted'
const edge = 12

function Mark({ on }) {
  return (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={`flex-none ${on ? '' : 'invisible'}`}>
      <path d="m5 12.5 4.5 4.5L19 7.5" />
    </svg>
  )
}

function Item({ entry: { text, onSelect, href, external, checked, radio, danger, disabled }, onDone }) {
  const role = checked === undefined ? 'menuitem' : radio ? 'menuitemradio' : 'menuitemcheckbox'
  const props = { role, tabIndex: -1, 'aria-checked': checked, className: `${item} ${danger ? 'text-red-700' : ''}` }
  const content = (
    <>
      {(checked || radio) && <Mark on={checked} />}
      <span className="min-w-0 flex-1">{text}</span>
      {external && <Arrow />}
    </>
  )
  return href ? (
    <a {...props} href={href} {...(external && { target: '_blank', rel: 'noopener' })} onClick={() => onDone()}>
      {content}
    </a>
  ) : (
    <button {...props} type="button" disabled={disabled} onClick={() => onDone(onSelect)}>
      {content}
    </button>
  )
}

// what a card or row can do beyond its one button, behind "⋯". Each of `items` is { text, onSelect } or { text, href, external },
// with `checked` for one that is on or off, `radio` for one of a set, and `confirm` for a question asked before it runs;
// { heading, items } sets some apart, and a false one is left out. It opens in the top layer, so a column or window never clips it
export default function Menu({ id, label: name, items, className = 'text-muted hover:bg-page hover:text-ink' }) {
  const own = useId()
  const [open, setOpen] = useState(false)
  const [asking, setAsking] = useState(null)
  const trigger = useRef(null)
  const box = useRef(null)
  const last = useRef(false)
  const typed = useRef({ text: '', at: 0 })
  const choices = () => [...box.current.querySelectorAll('[role^="menuitem"]:not(:disabled)')]

  useLayoutEffect(() => {
    if (!open) return
    const { style, offsetWidth: width, offsetHeight: height } = box.current
    const at = trigger.current.getBoundingClientRect()
    const [below, above] = [at.bottom + 4, at.top - 4 - height]
    // with no room below or above it opens beside its button, which stays in reach
    const beside = below + height > innerHeight - edge && above < edge
    const left = beside ? at.left - 4 - width : at.right - width
    style.left = `${Math.max(edge, Math.min(left, innerWidth - width - edge))}px`
    style.top = `${Math.max(edge, beside ? Math.min(at.top, innerHeight - height - edge) : below + height > innerHeight - edge ? above : below)}px`
    choices().at(last.current && !asking ? -1 : 0)?.focus({ preventScroll: true })
  }, [open, asking])

  useEffect(() => {
    if (!open) return
    const place = () => trigger.current.getBoundingClientRect()
    const { top, right } = place()
    // what it hangs from has moved away
    const away = () => (Math.abs(place().top - top) > 4 || Math.abs(place().right - right) > 4) && box.current.hidePopover()
    addEventListener('scroll', away, true)
    const close = () => box.current.hidePopover()
    addEventListener('resize', close)
    return () => {
      removeEventListener('scroll', away, true)
      removeEventListener('resize', close)
    }
  }, [open])

  function done(run) {
    box.current.hidePopover()
    // a window opened from here gives focus back to the button
    trigger.current.focus({ preventScroll: true })
    run?.()
  }

  function onKeyDown(event) {
    // the page's own single-key shortcuts wait while a menu is open
    event.stopPropagation()
    const all = choices()
    const at = all.indexOf(document.activeElement)
    const go = { ArrowDown: (at + 1) % all.length, ArrowUp: (at - 1 + all.length) % all.length, Home: 0, End: all.length - 1 }[event.key]
    if (go !== undefined) {
      event.preventDefault()
      all[go].focus()
    } else if (event.key === 'Tab') {
      event.preventDefault()
      done()
    } else if (event.key === ' ' && document.activeElement.matches('a')) {
      event.preventDefault()
      document.activeElement.click()
    } else if (/^\S$/.test(event.key) && !event.metaKey && !event.ctrlKey && !event.altKey) {
      const text = (event.timeStamp - typed.current.at < 700 ? typed.current.text : '') + event.key.toLowerCase()
      typed.current = { text, at: event.timeStamp }
      const from = text.length === 1 ? at + 1 : at
      ;[...all.slice(from), ...all.slice(0, from)].find((choice) => choice.textContent.trim().toLowerCase().startsWith(text))?.focus()
    }
  }

  const render = (entry) =>
    entry.items ? (
      <div key={entry.items[0].text} role="group" aria-label={entry.heading} className="mt-1 border-t border-line pt-1 first:mt-0 first:border-t-0 first:pt-0">
        {entry.heading && <p aria-hidden="true" className={label}>{entry.heading}</p>}
        {entry.items.map(render)}
      </div>
    ) : (
      <Item key={entry.text} entry={entry} onDone={entry.confirm ? () => setAsking(entry) : done} />
    )

  return (
    <span className="relative z-[1] inline-flex flex-none">
      <button
        ref={trigger}
        id={id}
        type="button"
        popoverTarget={own}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={name}
        onClick={() => (last.current = false)}
        onKeyDown={(event) => {
          if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return
          event.preventDefault()
          last.current = event.key === 'ArrowUp'
          box.current.showPopover()
        }}
        className={`tap flex size-7 items-center justify-center rounded-full transition-colors aria-expanded:bg-page aria-expanded:text-ink ${className}`}
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
          <circle cx="5" cy="12" r="2" />
          <circle cx="12" cy="12" r="2" />
          <circle cx="19" cy="12" r="2" />
        </svg>
      </button>
      <div
        ref={box}
        id={own}
        popover="auto"
        onToggle={(event) => {
          setOpen(event.newState === 'open')
          setAsking(null)
        }}
        onKeyDown={onKeyDown}
        // a card that can be dragged is not dragged by its menu
        draggable
        onDragStart={(event) => (event.preventDefault(), event.stopPropagation())}
        className="fixed inset-auto m-0 max-h-[calc(100dvh-1.5rem)] w-max max-w-[min(18rem,calc(100vw-1.5rem))] min-w-44 overflow-y-auto overscroll-contain rounded-[12px] bg-white text-[13px] font-normal tracking-normal text-ink normal-case shadow-[0_16px_40px_-12px_#0006,0_0_0_1px_#0000000f]"
      >
        {open &&
          (asking ? (
            <div role="menu" aria-label={asking.confirm} className="p-1.5">
              <p aria-hidden="true" className={label}>{asking.confirm}</p>
              <Item entry={{ text: 'Keep' }} onDone={done} />
              <Item entry={{ text: asking.action ?? asking.text, onSelect: asking.onSelect, danger: true }} onDone={done} />
            </div>
          ) : (
            <div role="menu" aria-label={name} className="p-1.5">
              {items.filter(Boolean).map(render)}
            </div>
          ))}
      </div>
    </span>
  )
}

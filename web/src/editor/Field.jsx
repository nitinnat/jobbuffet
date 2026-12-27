import { useLayoutEffect, useRef } from 'react'
import { toHtml, toMarkup } from './doc'

export const short = (violation) => violation.replace(/(?::| in) ".*"$/, '')

export function Issues({ id, issues }) {
  return (
    issues?.length > 0 && (
      <ul id={id} dir="auto" className="mt-1 space-y-0.5 text-[12px] font-medium text-amber-800">
        {issues.map((issue) => (
          <li key={issue} className="flex items-baseline gap-1.5">
            <i className="relative -top-px size-1.5 flex-none rounded-full bg-amber-500" />
            {short(issue)}
          </li>
        ))}
      </ul>
    )
  )
}

const advice = (hint) => short(hint).replace(/^Banned/, 'Weak')

// how a line could read better; it never stops a publish, and each can be dismissed
export function Hints({ id, hints, onDismiss }) {
  return (
    hints?.length > 0 && (
      <ul id={id} dir="auto" className="mt-1 space-y-0.5 text-[12px] text-muted">
        {hints.map((hint) => (
          <li key={hint} className="flex items-baseline gap-1.5">
            <i className="relative -top-px size-1.5 flex-none rounded-full bg-muted/50" />
            {advice(hint)}
            <button type="button" onClick={() => onDismiss(hint)} aria-label={`Dismiss: ${advice(hint)}`} className="tap font-semibold underline decoration-pill underline-offset-2 hover:text-ink">
              Dismiss
            </button>
          </li>
        ))}
      </ul>
    )
  )
}

export default function Field({ name, value, label, onChange, bold, issues, hints, changed, marked, unsure, onSeen, onEnter, onKeyDown, placeholder, className = '', inline, upper }) {
  const ref = useRef(null)
  // upper: kept in capitals however it is typed, and shown so by its style
  const written = () => (upper ? toMarkup(ref.current).toUpperCase() : toMarkup(ref.current))
  useLayoutEffect(() => {
    if (written() !== value) ref.current.innerHTML = toHtml(value)
  }, [value])
  const Tag = inline ? 'span' : 'div'
  return (
    <Tag
      ref={ref}
      id={`field-${name}`}
      contentEditable={bold ? true : 'plaintext-only'}
      suppressContentEditableWarning
      role="textbox"
      dir="auto"
      tabIndex={0}
      aria-label={label}
      aria-invalid={issues?.length > 0 || undefined}
      aria-describedby={issues?.length ? `issues-${name}` : hints?.length ? `hints-${name}` : unsure ? 'unsure-help' : undefined}
      data-bold={bold || undefined}
      data-placeholder={placeholder}
      spellCheck
      onInput={() => onChange(written())}
      onBlur={unsure ? onSeen : undefined}
      onPaste={(event) => {
        event.preventDefault()
        document.execCommand('insertText', false, event.clipboardData.getData('text/plain').replace(/\s+/g, ' '))
      }}
      onKeyDown={(event) => {
        if (event.key === 'Enter') {
          event.preventDefault()
          onEnter?.()
        }
        if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'b') {
          event.preventDefault()
          if (bold) document.execCommand('bold')
        }
        onKeyDown?.(event)
      }}
      className={`relative -mx-1.5 rounded-md px-1.5 py-0.5 break-words whitespace-pre-wrap transition-[background-color,box-shadow] outline-none empty:before:text-muted/60 empty:before:content-[attr(data-placeholder)] hover:bg-page focus:bg-white focus:shadow-[inset_0_0_0_1.5px_#111318] [&_b]:font-semibold ${
        issues?.length ? 'bg-amber-50 shadow-[inset_0_0_0_1px_#fcd34d]' : unsure ? 'bg-urgent/15 shadow-[inset_3px_0_0_var(--color-urgent)]' : marked ? 'bg-lime/25 shadow-[inset_0_0_0_1px_#00696299]' : changed ? 'bg-lime/10 shadow-[inset_2px_0_0_#006962]' : ''
      } ${inline ? 'inline-block min-w-[2ch]' : 'block'} ${className}`}
    />
  )
}

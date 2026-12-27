import { startTransition, useEffect, useState } from 'react'
import { comingBack } from './place'

export const heading = 'text-[11px] font-medium tracking-[0.1em] text-muted uppercase'
export const link = 'font-semibold underline decoration-pill underline-offset-2 hover:decoration-ink'

// a long list: the first `size` rows are drawn with the view and the rest a part at a time, so nothing waits for all of them
export function Parts({ size, children }) {
  const [count, setCount] = useState(() => (comingBack() ? children.length : size))
  const { length } = children
  useEffect(() => void (count < length && startTransition(() => setCount(count + size))), [count, length])
  return children.slice(0, count)
}

export async function copyText(text, area) {
  try {
    await navigator.clipboard.writeText(text)
    return 'Copied'
  } catch {
    area.select()
    return document.execCommand('copy') ? 'Copied' : 'Selected. Press ⌘C or Ctrl+C to copy.'
  }
}

export const chip = (on) =>
  `flex flex-none items-baseline gap-1.5 rounded-full px-3 py-1.5 text-[12px] font-medium whitespace-nowrap transition-colors ${
    on ? 'bg-ink text-white' : 'bg-page text-muted hover:bg-pill hover:text-ink'
  }`

export function JevPill({ screen }) {
  const sure = Math.round(screen.confidence * 100)
  return (
    <span
      title={`Jev pre-screen, not a full read: ${screen.fit} fit, ${sure}% sure.${screen.skip ? ' The AI read skips it.' : ''}${
        screen.stale ? ' Your résumé facts changed since, so it is screened again on the next run.' : ''
      }`}
      className={`flex-none rounded-full bg-[#dcebf3] px-1.5 py-px text-[10px] font-bold tracking-wide whitespace-nowrap text-[#1f4a63] uppercase ${
        screen.stale ? 'opacity-60' : ''
      }`}
    >
      Jev {screen.fit} {sure}%
    </span>
  )
}

export function Researched({ dark, className = '' }) {
  return (
    <span
      title="The daily web research found this role"
      className={`flex-none rounded-full px-1.5 py-px text-[10px] font-bold tracking-wide whitespace-nowrap uppercase ${dark ? 'bg-white/15 text-white' : 'bg-ink/[0.07] text-ink/80'} ${className}`}
    >
      Found by research
    </span>
  )
}

export function NoAi() {
  return (
    <p className="mt-2 text-[12px] text-muted">
      Turn on an AI provider in{' '}
      <a href="#settings/ai" className="font-semibold text-ink underline underline-offset-2">
        Settings
      </a>{' '}
      to use this.
    </p>
  )
}

export function Card({ className = '', tone = 'bg-white', ...props }) {
  return <section className={`rounded-[20px] p-[22px] shadow-card ${tone} ${className}`} {...props} />
}

export function Arrow() {
  return (
    <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="flex-none">
      <path d="M3 1h6v6M9 1 1 9" />
    </svg>
  )
}

export function Initial({ name, size = 28, radius = 8 }) {
  const hue = [...name].reduce((hash, char) => (hash * 33) ^ char.charCodeAt(0), 5381) % 360
  return (
    <span
      aria-hidden="true"
      className="inline-flex flex-none items-center justify-center font-bold text-white"
      style={{ width: size, height: size, borderRadius: radius, fontSize: size * 0.44, background: `hsl(${Math.abs(hue)} 45% 38%)` }}
    >
      {name.trim()[0]?.toUpperCase()}
    </span>
  )
}

export function Failure({ what, reason, retry, dark }) {
  return (
    <div className="flex h-full min-h-28 flex-col items-center justify-center gap-3 text-center" role="alert">
      <p className={`max-w-[60ch] break-words ${dark ? 'text-deck-body' : 'text-muted'}`}>
        Couldn’t load {what}.{reason && ` ${reason}`}
      </p>
      <button
        onClick={retry}
        className={`rounded-full px-4 py-1.5 font-semibold transition-colors ${
          dark ? 'border border-white/15 bg-white/5 hover:bg-white/10' : 'bg-page hover:bg-pill'
        }`}
      >
        Try again
      </button>
    </div>
  )
}

export function Tile({ resource, what, title, note, lines = 2, className = '', tone, children }) {
  return (
    <Card tone={tone} className={`flex flex-col ${className}`}>
      <h2 className="flex items-baseline justify-between gap-3 text-[14px] font-semibold">
        {title}
        {note && <span className="text-[12px] font-medium text-muted">{note}</span>}
      </h2>
      {resource.loading ? (
        <div aria-busy="true" aria-label={`Loading ${what}`} className="mt-3">
          {lines === 2 ? (
            <>
              <div className="skeleton h-[42px] w-16" />
              <div className="skeleton mt-2 h-3.5 w-24" />
            </>
          ) : (
            [...Array(lines).keys()].map((line) => <div key={line} className="skeleton mb-2 h-[30px]" />)
          )}
        </div>
      ) : resource.error ? (
        <Failure what={what} retry={resource.retry} />
      ) : (
        children
      )}
    </Card>
  )
}

export function Segmented({ label, value, options, onChange }) {
  return (
    <div role="group" aria-label={label} className="inline-flex max-w-full flex-none flex-wrap rounded-[18px] bg-pill p-0.5">
      {options.map(([key, text]) => (
        <button
          key={key}
          type="button"
          aria-pressed={key === value}
          onClick={() => onChange(key)}
          className={`rounded-full px-3 py-1 text-[12px] font-medium whitespace-nowrap transition-colors ${
            key === value ? 'bg-white text-ink shadow-[0_1px_2px_#0002]' : 'text-muted hover:text-ink'
          }`}
        >
          {text}
        </button>
      ))}
    </div>
  )
}

export function Pages({ images, label, stale }) {
  return images ? (
    images.map((image, index) => (
      <img
        key={index}
        src={`data:image/png;base64,${image}`}
        alt={`${label}, page ${index + 1}`}
        className={`w-full rounded-md bg-white shadow-[0_0_0_1px_#0000000d,0_18px_40px_-24px_#0a0f1e66] transition-opacity duration-200 ${
          stale ? 'opacity-40' : ''
        }`}
      />
    ))
  ) : (
    <div aria-busy="true" aria-label={`Rendering ${label}`} className="aspect-[8.5/11] w-full rounded-md bg-white p-[8%] shadow-card">
      <div className="skeleton h-[4%] w-2/5" />
      <div className="skeleton mt-[3%] h-[2%] w-3/5" />
      {[92, 100, 84, 96, 70, 100, 88, 94, 62, 98, 80, 90].map((width, row) => (
        <div key={row} className="skeleton mt-[4.5%] h-[1.6%]" style={{ width: width + '%' }} />
      ))}
    </div>
  )
}

export function Gate({ gate }) {
  return gate.passed ? (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-page px-2 py-0.5 text-[11px] font-medium whitespace-nowrap">
      <i className="size-1.5 rounded-full bg-lime" />
      Checks passed
    </span>
  ) : (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap text-amber-900 ring-1 ring-amber-200">
      <i className="size-1.5 rounded-full bg-amber-500" />
      {gate.unfinished ? 'Unfinished' : `${gate.violations.length} ${gate.violations.length === 1 ? 'problem' : 'problems'}`}
    </span>
  )
}

import { useEffect, useId, useRef, useState } from 'react'
import { Copy } from './Answers'
import { get } from './api'

const kinds = { engineer: 'Engineer', manager: 'Manager', recruiter: 'Recruiter', other: 'Other' }
const plural = (count, word) => `${count} ${word}${count === 1 ? '' : 's'}`
const day = (iso) => new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })

function Person({ person, company }) {
  return (
    <li className="flex flex-col items-start gap-2 border-t border-line py-2.5 first:border-t-0 sm:flex-row sm:gap-3">
      <div className="w-full min-w-0 flex-1">
        <p className="flex min-w-0 items-baseline gap-2">
          <a href={person.url} target="_blank" rel="noopener" className="truncate font-semibold hover:underline">
            {person.name}
          </a>
          <span className="flex-none rounded-full bg-page px-1.5 py-px text-[10.5px] font-semibold text-ink/75">{kinds[person.kind]}</span>
        </p>
        <p className="truncate text-[12px] text-muted" title={person.title}>
          {person.title || 'No title listed'}
        </p>
        <p className="text-[11.5px] text-muted">
          {person.messaged ? `Messaged ${plural(person.messaged.count, 'time')}${person.messaged.last ? `, last ${day(person.messaged.last)}` : ''}` : 'Not messaged yet'}
        </p>
      </div>
      <Copy text={person.intro ?? ''} idle="Draft intro" label={`referral request to ${person.name} at ${company}`} className="px-3" />
    </li>
  )
}

export default function Connections({ job, dark, place = 'left-0' }) {
  const [open, setOpen] = useState(false)
  const [found, setFound] = useState(null)
  const root = useRef(null)
  const closing = useRef(null)
  const id = useId()

  useEffect(() => {
    if (!open) return
    if (!found) get(`/people/network/${encodeURIComponent(job.id)}`).then(setFound, () => setFound({ failed: true }))
    const away = (event) => !root.current.contains(event.target) && setOpen(false)
    document.addEventListener('pointerdown', away)
    return () => document.removeEventListener('pointerdown', away)
  }, [open, found, job.id])

  const show = () => {
    clearTimeout(closing.current)
    setOpen(true)
  }
  const hide = () => (closing.current = setTimeout(() => setOpen(false), 200))

  if (!job.connections) return null
  return (
    <span ref={root} className="flex-none" onMouseEnter={show} onMouseLeave={hide} onKeyDown={(event) => event.key === 'Escape' && setOpen(false)}>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={show}
        className={`tap inline-flex items-center gap-1 rounded-full px-1.5 py-px text-[11px] font-semibold whitespace-nowrap ring-1 ring-inset ${
          dark ? 'bg-white/10 text-deck-text ring-white/20' : 'bg-[#eaf3f8] text-[#2c6485] ring-[#b5d3e3]'
        }`}
      >
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="9" cy="8" r="3.5" />
          <path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M18.5 14a6.5 6.5 0 0 1 3 6" />
        </svg>
        {plural(job.connections, 'connection')}
      </button>
      <div
        id={id}
        hidden={!open}
        className={`absolute top-full z-30 mt-1 w-[min(24rem,calc(100vw-7.5rem))] rounded-2xl bg-white p-4 text-left text-[13px] font-normal text-ink shadow-card ring-1 ring-line ${place}`}
      >
        <p className="text-[12px] text-muted">
          {plural(job.connections, '1st-degree connection')} at <b className="font-semibold text-ink">{job.company}</b>
          {found?.messaged > 0 && `, ${found.messaged} messaged before`}
        </p>
        {!found ? (
          <div aria-busy="true" aria-label="Loading connections" className="mt-3 space-y-2">
            <div className="skeleton h-4 w-3/5" />
            <div className="skeleton h-3 w-4/5" />
          </div>
        ) : found.failed ? (
          <p role="alert" className="mt-3 text-muted">
            Couldn’t load the connections.
          </p>
        ) : (
          <>
            <ul className="mt-1">
              {found.people.map((person) => (
                <Person key={person.url || person.name} person={person} company={job.company} />
              ))}
            </ul>
            <p className="mt-1 flex items-center justify-between gap-3 border-t border-line pt-2.5 text-[11.5px] text-muted">
              {found.people[0]?.intro ? 'Draft intro copies a message to your clipboard. Nothing is sent.' : 'Publish a master résumé to draft intros.'}
              <a href={`#role/${encodeURIComponent(job.id)}?tab=who`} className="flex-none font-medium text-ink underline decoration-pill underline-offset-2 hover:decoration-ink">
                Who to ask
              </a>
            </p>
          </>
        )}
      </div>
    </span>
  )
}

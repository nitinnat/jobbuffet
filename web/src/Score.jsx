import { useEffect, useState } from 'react'
import { get } from './api'
import Tip from './Tip'
import { JevPill } from './ui'

const flagText = {
  citizenship: 'citizenship required',
  clearance: 'clearance required',
  no_sponsorship: 'no sponsorship',
  onsite_only: 'on-site only',
}
export const why = (read) =>
  [`${read.fit} fit`, !read.handsOn && 'outside agent and LLM engineering', ...read.flags.map((flag) => flagText[flag])].filter(Boolean).join(', ')
export const explained = 'Match is 0 to 100: the factors below, adjusted by the AI read when there is one.'

export function Badge({ read, dark }) {
  return (
    <span
      title={`Read by ${read.model}${read.stale ? '. An older read: the posting or your résumé facts changed since, and it is queued to be read again.' : ''}`}
      className={`flex items-center gap-2 text-[11.5px] ${dark ? 'text-deck-muted' : 'text-muted'}`}
    >
      <b className="warm-gradient rounded-full px-1.5 py-px text-[10px] font-bold tracking-wide text-[#2b1d05] uppercase">AI fit</b>
      {read.score} · {read.fit}
      {read.stale && ' · older read'}
    </span>
  )
}

function Adjusted({ job, dark, label, delta, text }) {
  return (
    <li className={`col-span-full rounded-xl px-3 py-2.5 ${dark ? 'bg-white/[0.06]' : 'bg-page'}`}>
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        {label}
        <span className="text-[13px] font-medium tabular-nums whitespace-nowrap">
          {job.ruleScore} {delta < 0 ? '−' : '+'} {Math.abs(delta)}
          {job.boost && ` + ${job.boost.points}`} = {job.score}
          {job.ruleScore + delta + (job.boost?.points ?? 0) !== job.score && ' (capped)'}
        </span>
      </div>
      <p className={`mt-1 text-[12px] ${dark ? 'text-deck-muted' : 'text-muted'}`}>{text}</p>
    </li>
  )
}

// the factors behind a match score, with the AI read or Jev pre-screen that moved it
export function Breakdown({ job, dark, columns = 'grid-cols-2 sm:grid-cols-3' }) {
  const ai = job.judge
  const muted = dark ? 'text-deck-muted' : 'text-muted'
  return (
    <ul className={`grid gap-x-4 gap-y-3 pt-1 sm:gap-x-7 ${columns}`}>
      {ai && (
        <Adjusted
          job={job}
          dark={dark}
          label={<Badge read={ai} dark={dark} />}
          delta={ai.delta}
          text={`Rule score ${job.ruleScore}, adjusted for the AI read: ${why(ai)}. It scores the fit ${ai.score} of 100.${job.boost ? ` Your connections there add ${job.boost.points}.` : ''}`}
        />
      )}
      {!ai && job.screen && (
        <Adjusted
          job={job}
          dark={dark}
          label={<JevPill screen={job.screen} />}
          delta={job.screen.delta}
          text={`Rule score ${job.ruleScore}, moved toward the Jev pre-screen’s ${job.screen.fit} fit as far as it is sure. No AI read yet.`}
        />
      )}
      {[...job.factors, ...(job.boost ? [job.boost] : [])].map((factor) => (
        <li key={factor.name}>
          <div className="flex justify-between gap-2 text-[13px]">
            <span className="font-medium">{factor.name}</span>
            <span className={`tabular-nums whitespace-nowrap ${muted}`}>
              {factor.points} / {factor.max}
            </span>
          </div>
          <div className={`my-1.5 h-1 rounded-full ${dark ? 'bg-white/10' : 'bg-line'}`}>
            <i className="warm-gradient block h-1 rounded-full" style={{ width: `${(100 * Math.max(0, factor.points)) / factor.max}%` }} />
          </div>
          <p className={`text-[12px] ${muted}`}>
            {factor.reason}
            {factor.cap && `. Caps the match at ${factor.cap}`}
          </p>
        </li>
      ))}
    </ul>
  )
}

function Loaded({ job }) {
  const [full, setFull] = useState(job.factors ? job : null)
  useEffect(() => void (full || get(`/role/${encodeURIComponent(job.id)}`).then(setFull, () => setFull({ failed: true }))), [])
  if (!full) return <span aria-busy="true" className="skeleton block h-24" />
  if (full.failed) return <span role="alert">Couldn’t load the breakdown.</span>
  return <Breakdown job={full} columns="grid-cols-1" />
}

// the one look of a match score: a pill whose breakdown opens on click, tap or hover
export default function Score({ job, muted, place = 'right-0' }) {
  return (
    <Tip
      label={`Match ${job.score} of 100. See the breakdown`}
      place={place}
      tone="bg-white text-ink ring-1 ring-line"
      wide
      className={`inline-flex min-w-9 justify-center rounded-full px-2 py-0.5 text-[12.5px] font-semibold tabular-nums ring-1 ring-line transition-colors ring-inset hover:bg-page ${
        muted ? 'text-muted' : 'text-ink'
      }`}
      trigger={job.score}
    >
      <b className="mb-2 block text-[14px] font-semibold">Match {job.score}</b>
      <Loaded job={job} />
    </Tip>
  )
}

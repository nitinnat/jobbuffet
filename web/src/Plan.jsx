import { useEffect, useState } from 'react'
import Modal, { Close } from './Modal'
import { dayOf, today, when } from './stages'
import { Button, Tile } from './ui/bento'

const before = (day, count) => {
  const date = when(day)
  date.setDate(date.getDate() - count)
  return date.toLocaleDateString('en-CA')
}
const clock = (ms) => {
  const seconds = Math.floor(ms / 1000)
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

// applied events by local day; re-reads at local midnight so the day's count starts again from zero
export function usePlan(leads, preferences) {
  const [, setDay] = useState(today)
  useEffect(() => {
    const midnight = new Date()
    midnight.setHours(24, 0, 0, 0)
    const timer = setTimeout(() => setDay(today()), midnight - Date.now())
    return () => clearTimeout(timer)
  })
  const applied = (leads.data ?? []).flatMap((lead) => (lead.events ?? []).filter((event) => event.type === 'applied' && event.at).map((event) => dayOf(event.at)))
  const days = new Set(applied)
  const now = today()
  const offset = days.has(now) ? 0 : 1
  let streak = 0
  while (days.has(before(now, offset + streak))) streak++
  return {
    goal: preferences.data?.goal ?? 5,
    applied: applied.filter((day) => day === now).length,
    week: [6, 5, 4, 3, 2, 1, 0].map((count) => days.has(before(now, count))),
    streak,
  }
}

export function sprintList(jobs, done, leads) {
  const ids = new Set(jobs.map((job) => job.id))
  const saved = (leads ?? [])
    .filter((lead) => lead.stage === 'Saved' && !lead.appliedAt && !ids.has(lead.id))
    .sort((a, b) => (b.score ?? 0) - (a.score ?? 0))
    .map((lead) => ({ ...lead, reasons: lead.reasons ?? [] }))
  return [...jobs.filter((job) => !done[job.id]), ...saved]
}

function Timer({ started }) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  return <span className="tabular-nums">{clock(now - started)}</span>
}

const tallied = (tally) =>
  [
    [tally.apply, 'applied'],
    [tally.save, 'saved'],
    [tally.pass, 'passed'],
    [tally.skip, 'skipped'],
  ]
    .filter(([count]) => count)
    .map((pair) => pair.join(' '))
    .join(', ') || 'nothing recorded'


export const panel = 'rounded-[18px] bg-white p-4 shadow-panel'

function Ring({ goal, applied }) {
  const share = Math.min(1, applied / goal) * 100
  return (
    <span
      aria-hidden="true"
      className="flex size-[70px] flex-none items-center justify-center rounded-full"
      style={{ background: `conic-gradient(var(--color-kit-from) 0 ${share / 2}%, var(--color-kit-to) ${share / 2}% ${share}%, var(--color-panel-line) ${share}% 100%)` }}
    >
      <span className="flex size-[54px] items-center justify-center rounded-full bg-white text-title font-black tabular-nums">
        {applied}/{goal}
      </span>
    </span>
  )
}

export default function Plan({ plan, sprint, ended, onStart, onStop, onDismiss, className = '' }) {
  const { goal, applied, week, streak } = plan
  const met = applied >= goal

  return (
    <section aria-label="Today’s goal" className={`${panel} ${className}`}>
      <div className="flex items-center gap-3">
        <Ring goal={goal} applied={applied} />
        <div>
          <h2 className="text-title font-black tracking-[-0.02em]">{met ? 'Goal met' : 'Today’s goal'}</h2>
          <p className="text-muted">
            {met ? `${applied} applied today` : `${goal - applied} more to go`}
            <span className="sr-only">. Applied {applied} of {goal} today</span>
          </p>
        </div>
      </div>
      <ol aria-label="Days with an application, the last 7 days" className="mt-3 flex gap-1">
        {week.map((on, index) => (
          <li key={index} className={`size-[22px] rounded-[7px] ${on ? 'kit-gradient' : 'bg-panel-line'}`}>
            <span className="sr-only">{on ? 'applied' : 'none'}</span>
          </li>
        ))}
      </ol>
      <p className="mt-1.5 text-meta text-muted">{streak ? `${streak}-day streak` : 'Apply today to start a streak'}</p>
      <div className="mt-3 flex flex-wrap items-center gap-2" role="status">
        {sprint ? (
          <>
            <p className="font-bold">
              Sprint · <Timer started={sprint.started} />
            </p>
            <Button onClick={onStop} variant="decide" className="ml-auto">
              End sprint
            </Button>
          </>
        ) : ended ? (
          <>
            <p className="min-w-0 flex-1 text-meta font-semibold">
              Sprint over in {clock(ended.time)}: {tallied(ended.tally)}.{ended.met ? ' Goal met.' : ended.empty ? ' The list ran out.' : ''}
            </p>
            <Close onClick={onDismiss} />
          </>
        ) : (
          <Button onClick={onStart} disabled={!onStart} title={onStart ? undefined : 'No unapplied roles today or in Saved'} variant="decide" className="w-full">
            {met ? 'Keep going' : 'Start apply sprint'}
          </Button>
        )}
      </div>
    </section>
  )
}

const keys = [
  ['j', 'Next role'],
  ['k', 'Previous role'],
  ['↵', 'Apply kit: open the role (a saved role in a sprint opens its tailoring panel)'],
  ['o', 'Open the posting'],
  ['a', 'Record “I applied” today, after a confirm'],
  ['x', 'Pass, then on to the next role'],
  ['s', 'Save for later, then on to the next role'],
  ['u', 'Undo the last action'],
  ['?', 'Show these shortcuts'],
]

export function Shortcuts({ onClose }) {
  return (
    <Modal label="Keyboard shortcuts" onClose={onClose}>
      <Tile>
        <div className="flex items-center justify-between">
          <h2 className="text-title font-black tracking-[-0.02em]">Keyboard shortcuts</h2>
          <Close onClick={onClose} />
        </div>
        <dl className="mt-3 grid grid-cols-[auto_1fr] items-center gap-x-4 gap-y-2.5 text-[13px]">
          {keys.map(([key, text]) => (
            <div key={key} className="contents">
              <dt>
                <kbd className="inline-flex min-w-7 justify-center rounded-md bg-page px-1.5 py-0.5 font-mono text-[12px] shadow-[inset_0_-1px_0_#0000001a]">{key}</kbd>
              </dt>
              <dd className="text-muted">{text}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-4 text-[12px] text-muted">
          Keys are off while typing. With the tailoring panel open, x, s and a act on its role and close it, and u, j and k still work. In
          a sprint, x and s skip a role you already saved.
        </p>
      </Tile>
    </Modal>
  )
}

import { useRef, useState } from 'react'
import { useSponsored } from './api'
import Connections from './Connections'
import { ReferralChip, warm } from './Referrals'
import { Breakdown, explained } from './Score'
import Sponsor, { tierOf } from './Sponsor'
import { Failure, Researched } from './ui'

function age(job) {
  if (!job.posted) return {}
  const days = Math.max(0, Math.floor((Date.now() - Date.parse(job.posted)) / 864e5))
  return {
    days,
    text: days === 0 ? 'posted today' : days === 1 ? 'posted yesterday' : `posted ${days}d ago`,
    date: new Date(job.posted).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' }),
  }
}

const frost = 'rounded-full bg-white/15 px-2.5 py-1 text-meta font-semibold text-white backdrop-blur-sm'
const round = 'flex items-center justify-center rounded-full shadow-[0_10px_25px_-8px_#3c1e7873] transition active:scale-95'

// the top card and the two cards peeking behind it, which say more roles wait in the queue
export function Deck({ className = '', stacked = true, children, ...props }) {
  return (
    <div className="relative isolate h-full min-h-[440px] pb-9">
      {stacked && (
        <>
          <div aria-hidden="true" className="absolute inset-0 bottom-9 -z-10 translate-x-[22px] translate-y-[22px] rotate-[4deg] rounded-[24px] bg-peek-far max-sm:translate-x-3 max-sm:translate-y-3 max-sm:rotate-2" />
          <div aria-hidden="true" className="absolute inset-0 bottom-9 -z-10 translate-x-[11px] translate-y-[11px] rotate-[2deg] rounded-[24px] bg-peek max-sm:translate-x-1.5 max-sm:translate-y-1.5 max-sm:rotate-1" />
        </>
      )}
      <article
        className={`card-gradient relative flex h-full flex-col rounded-[24px] p-5 pb-12 text-white shadow-card-deck sm:p-6 sm:pb-12 [&_:focus-visible]:outline-white ${className}`}
        {...props}
      >
        {children}
      </article>
    </div>
  )
}

export function DeckSkeleton() {
  return (
    <Deck>
      <div aria-busy="true" aria-label="Loading today’s roles" className="flex flex-1 flex-col">
        <div className="flex justify-between">
          <div className="skeleton-dark size-[42px] rounded-[12px]" />
          <div className="skeleton-dark h-11 w-16" />
        </div>
        <div className="skeleton-dark mt-5 h-8 w-4/5" />
        <div className="skeleton-dark mt-3 h-4 w-2/5" />
        <div className="mt-4 flex gap-2">
          {[0, 1, 2].map((item) => (
            <div key={item} className="skeleton-dark h-6 w-24 rounded-full" />
          ))}
        </div>
        <div className="skeleton-dark mt-4 h-20 rounded-[14px]" />
      </div>
    </Deck>
  )
}

export function DeckMessage({ title, icon, children }) {
  return (
    <Deck stacked={false} className="motion-safe:animate-deal items-center justify-center text-center">
      <span className="flex size-14 items-center justify-center rounded-full bg-white text-card-from">
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d={icon === 'wait' ? 'M12 7v5l3 2M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z' : 'm5 12.5 4.5 4.5L19 7.5'} />
        </svg>
      </span>
      <h2 className="mt-6 text-[24px] font-black tracking-[-0.03em]">{title}</h2>
      <div className="mt-2 max-w-sm text-white/90">{children}</div>
    </Deck>
  )
}

export function DeckFailure({ retry }) {
  return (
    <Deck stacked={false}>
      <Failure dark what="today’s roles" retry={retry} />
    </Deck>
  )
}

const stale = 21
const swipe = 90

export default function FocusCard({ job, position, stacked, leaving, still, focus, onPass, onSave, onOpen, onHelp }) {
  const [breakdown, setBreakdown] = useState(false)
  const [dealt] = useState(!still)
  const [drag, setDrag] = useState(0)
  const start = useRef(null)
  const read = (name) => job.factors.find((item) => item.name === name)?.reason
  // with no pay target there is no pay factor, only what the posting lists
  const pay = (read('Pay') ?? job.pay ?? '').match(/\$.*/)?.[0].replace('-', '–')
  const posted = age(job)
  const sponsored = useSponsored()
  const ai = job.judge
  const old = posted.days > stale && read('Freshness')
  const cautions = job.reasons.filter((reason) => reason === job.caveat || reason === old)
  const reasons = job.reasons.filter((reason) => !cautions.includes(reason))
  const sponsors = sponsored && ['strong', 'some'].includes(tierOf(job.sponsor))
  const motion = { pass: 'motion-safe:-translate-x-[120%] motion-safe:-rotate-12', save: 'motion-safe:translate-x-[120%] motion-safe:rotate-12', apply: 'motion-safe:-translate-y-6' }[leaving]

  // a touch swipe past the threshold passes (left) or saves (right); a short one springs back
  const touch = {
    onPointerDown: (event) => event.pointerType === 'touch' && !event.target.closest('button, a') && (start.current = event.clientX),
    onPointerMove: (event) => start.current !== null && setDrag(event.clientX - start.current),
    onPointerUp: () => {
      if (start.current === null) return
      start.current = null
      setDrag(0)
      if (drag > swipe) onSave()
      else if (drag < -swipe) onPass()
    },
    onPointerCancel: () => ((start.current = null), setDrag(0)),
  }

  return (
    <Deck
      stacked={stacked}
      className={`touch-pan-y transition duration-200 ease-in ${leaving ? `${motion} opacity-0` : drag ? 'duration-0' : dealt ? 'motion-safe:animate-deal' : ''}`}
      style={drag ? { transform: `translateX(${drag}px) rotate(${drag / 20}deg)` } : undefined}
      {...touch}
    >
      <header className="flex items-start justify-between gap-3">
        <span aria-hidden="true" className="flex size-[42px] flex-none items-center justify-center rounded-[12px] bg-white text-[18px] font-black text-card-from">
          {job.company.trim()[0]?.toUpperCase()}
        </span>
        <button onClick={() => setBreakdown(!breakdown)} aria-expanded={breakdown} aria-controls="score-detail" title={explained} className="-m-1 rounded-[10px] p-1 text-right">
          <b className="block text-[44px] leading-none font-black tracking-[-0.04em] tabular-nums">{job.score}</b>
          <span className="text-meta font-semibold">match · {breakdown ? 'hide' : 'breakdown'}</span>
        </button>
      </header>
      <p className="mt-3 text-meta font-semibold text-white/90">
        Next decision{position && ` · ${position}`}
      </p>
      <h2 title={job.title} className="mt-1 line-clamp-3 text-[24px] leading-[1.05] font-black tracking-[-0.02em] text-balance sm:text-[28px]">
        <a href={`#role/${encodeURIComponent(job.id)}`} className="rounded underline decoration-transparent underline-offset-4 transition-colors hover:decoration-white/50">
          {job.title}
        </a>
      </h2>
      <p title={job.location} className="mt-1.5 line-clamp-2 text-white/90">
        {job.company} · {read('Location')}
        {pay && ` · ${pay}`}
        {job.requisition && ` · ${job.requisition}`}
        {job.similar > 0 && ` · +${job.similar} similar`}
      </p>

      <div className="relative mt-3 flex flex-wrap items-center gap-1.5">
        {sponsors && (
          <span className={frost}>
            <Sponsor sponsor={job.sponsor} dol={job.dol} company={job.company} dark place="left-0" />
          </span>
        )}
        {warm(job.referral) && <ReferralChip referral={job.referral} dark />}
        <Connections job={job} dark />
        {job.researchId && <Researched dark />}
        {posted.text && (
          <span className={frost} title={posted.date}>
            {posted.text}
          </span>
        )}
      </div>

      <div
        id="score-detail"
        key={breakdown}
        tabIndex={breakdown ? 0 : undefined}
        className={`mt-4 rounded-[14px] p-3 sm:max-h-[240px] sm:overflow-y-auto ${dealt || breakdown ? 'motion-safe:animate-rise' : ''} ${breakdown ? 'bg-white text-ink' : 'bg-white/[0.14]'}`}
      >
        {breakdown ? (
          <Breakdown job={job} />
        ) : ai ? (
          <>
            <p>
              <b className="font-bold">Why this job:</b> {ai.reason}
              {ai.gaps.length > 0 && <> Gap{ai.gaps.length > 1 && 's'}: {ai.gaps.join(', ')}.</>}
            </p>
            <p title={`Read by ${ai.model}`} className="mt-1.5 text-meta font-semibold text-white/90">
              AI fit {ai.score} · {ai.fit}
              {ai.stale && ' · older read'}
            </p>
          </>
        ) : (
          <p>
            <b className="font-bold">Why this job:</b> {reasons.slice(0, 3).join('. ')}.
          </p>
        )}
        {!breakdown &&
          cautions.map((reason) => (
            <p key={reason} className="mt-2 rounded-[10px] bg-black/25 px-2.5 py-1.5 font-semibold">
              <span className="sr-only">Caution: </span>
              {reason === old ? `${reason}: check it is still open` : reason}
            </p>
          ))}
      </div>

      <p className="mt-auto flex justify-center gap-3 pt-4 text-meta text-white/90 pointer-coarse:hidden">
        <span>x pass</span>
        <span>↵ tailor résumé</span>
        <span>s save</span>
        <button onClick={onHelp} aria-keyshortcuts="?" className="rounded font-semibold underline underline-offset-2">
          ? all keys
        </button>
      </p>
      <div className="absolute inset-x-0 -bottom-9 flex items-center justify-center gap-4">
        <button onClick={onPass} autoFocus={focus === 'pass'} aria-label="Pass" aria-keyshortcuts="X" className={`${round} size-[58px] bg-white text-card-from hover:scale-105`}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" aria-hidden="true">
            <path d="M6 6l12 12M18 6 6 18" />
          </svg>
        </button>
        <button
          onClick={onOpen}
          autoFocus={focus === 'apply'}
          id="open-role"
          aria-keyshortcuts="Enter"
          className={`${round} kit-gradient size-[72px] text-meta leading-tight font-black text-white hover:scale-105`}
        >
          Tailor
          <br />
          résumé
        </button>
        <button onClick={onSave} autoFocus={focus === 'save'} aria-label="Save for later" aria-keyshortcuts="S" className={`${round} size-[58px] bg-white text-card-from hover:scale-105`}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <path d="M12 21s-7.5-4.6-9.6-9.2C1 8.6 3 5 6.6 5c2 0 3.6 1.1 5.4 3 1.8-1.9 3.4-3 5.4-3C21 5 23 8.6 21.6 11.8 19.5 16.4 12 21 12 21Z" />
          </svg>
        </button>
      </div>
    </Deck>
  )
}

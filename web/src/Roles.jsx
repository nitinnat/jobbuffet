import mascot from './brand/mascot.svg'
import { memo, useEffect, useId, useMemo, useRef, useState } from 'react'
import { undoWindow, useVerdicts } from './actions'
import { reloadSearches, useMarkets, useProfile, useResource, useSearches, useSetup, useSponsored } from './api'
import Connections from './Connections'
import { ShowNew, stillLooking, useFirstScan } from './FirstScan'
import Info from './Info'
import { input } from './Modal'
import Score from './Score'
import { amountOf } from './amount'
import Keys from './Keys'
import { useKept } from './place'
import { addressOf, arrange, closed, countNew, defaults, elsewhere, find, fitOf, fold, newSince, pack, passes, same, says, tierOf, unpack, views as found } from './search'
import { Name, saveSearch } from './Searches'
import Sponsor, { tierChips } from './Sponsor'
import { ScanProgress } from './Sources'
import { short } from './stages'
import Tailor from './Tailor'
import { number, plural } from './terms'
import Toasts from './Toast'
import { Arrow, Failure, Initial, JevPill, Researched } from './ui'
import { button, Segmented, Tile } from './ui/bento'
import { useCommands, verdictOf } from './voice/commands'

const page = 50
const fits = { strong: 'Strong', good: 'Good', stretch: 'Stretch', poor: 'Poor', unread: 'Not read yet' }
const days = (job) => (job.posted ? Math.max(0, Math.floor((Date.now() - Date.parse(job.posted)) / 864e5)) : null)
const age = (value) => (value === null ? '–' : value === 0 ? 'Today' : `${value}d`)
// the last visit is the scan time All roles last showed, read once per browser tab so reloads keep it; before a first one nothing is new
const since = Number(sessionStorage.getItem('since')) || Date.parse(localStorage.getItem('visit')) || Infinity
sessionStorage.setItem('since', since)
const fresh = (job) => Date.parse(job.firstSeen) > since
const views = {
  open: ['Open', 'Open', found.open],
  new: ['New since your last visit', 'New', (job, status) => status !== 'Passed' && fresh(job)],
  lead: ['Founding and lead', 'Founding, lead', found.lead],
  passed: ['Passed', 'Passed', found.passed],
}
if (since === Infinity) delete views.new
const empty = {
  new: ['Nothing new since your last visit', ''],
  passed: ['No passed roles', 'Roles you pass on from Today or this list can be restored here.'],
}
const keys = [
  ['/', 'Search'],
  ['J', 'Next role'],
  ['K', 'Previous role'],
  ['↵', 'Open'],
  ['S', 'Save'],
  ['X', 'Pass'],
  ['R', 'Reason for the pass'],
  ['U', 'Undo'],
]
const sorts = {
  score: ['Best match', (a, b) => b.score - a.score],
  age: ['Newest', (a, b) => (days(a) ?? Infinity) - (days(b) ?? Infinity) || b.score - a.score],
  fit: ['AI fit', (a, b) => (b.judge?.score ?? -1) - (a.judge?.score ?? -1) || b.score - a.score],
}
const action =
  'rounded-[8px] px-3 py-1 text-meta font-bold transition-colors active:scale-[0.97] disabled:pointer-events-none disabled:opacity-40 pointer-coarse:min-h-11 pointer-coarse:px-4'
const choice = (on) =>
  `flex flex-none items-baseline gap-1.5 rounded-[8px] px-3 py-1.5 text-meta font-semibold whitespace-nowrap transition-colors pointer-coarse:min-h-11 pointer-coarse:items-center ${
    on ? 'bg-decide text-progress' : 'bg-ink/[0.05] text-ink/75 hover:bg-ink/10 hover:text-ink'
  }`
const asked = () => {
  const params = new URLSearchParams(location.hash.startsWith('#find?') ? location.hash.slice(6) : '')
  const filters = unpack(params)
  return { size: params.size, saved: params.get('saved'), filters: { ...filters, sort: filters.sort in sorts ? filters.sort : 'score', view: filters.view in views ? filters.view : 'open' } }
}
// the scan each search was last looked at from when it was opened, so its new roles stay marked until this page is loaded again
const marked = new Map()
const quiet = 'flex-none font-semibold text-ink underline decoration-pill underline-offset-2 hover:decoration-ink pointer-coarse:min-h-11'
const columns = (sponsored) =>
  sponsored ? 'md:grid-cols-[28px_minmax(0,1fr)_140px_48px_44px_212px] xl:grid-cols-[28px_minmax(0,1fr)_196px_48px_44px_212px]' : 'md:grid-cols-[28px_minmax(0,1fr)_48px_44px_212px]'
const sponsorOf = (job, count) => <Sponsor sponsor={job.sponsor} dol={job.dol} company={job.company} count={count} />

function Read({ read }) {
  const [shown, setShown] = useState(false)
  const id = useId()
  return (
    <span className="flex-none" onMouseEnter={() => setShown(true)} onMouseLeave={() => setShown(false)}>
      <button
        type="button"
        aria-describedby={id}
        onFocus={() => setShown(true)}
        onBlur={() => setShown(false)}
        onClick={() => setShown(true)}
        onKeyDown={(event) => event.key === 'Escape' && setShown(false)}
        className={`warm-gradient rounded-full px-1.5 py-px text-[10px] font-bold tracking-wide whitespace-nowrap text-[#2b1d05] uppercase ${
          read.stale ? 'opacity-60' : ''
        }`}
      >
        AI {read.fit}
        {read.stale && <span className="sr-only"> (older read)</span>}
      </button>
      {read.disagrees && (
        <span className="ml-1 rounded-full bg-[#fcf0d6] px-1.5 py-px text-[10px] font-bold tracking-wide text-[#7f5200] uppercase">Check</span>
      )}
      <span
        id={id}
        role="tooltip"
        hidden={!shown}
        className="absolute top-full left-0 z-20 mt-1 w-[min(22rem,calc(100vw-7.5rem))] rounded-xl bg-ink px-3 py-2.5 text-[12.5px] font-normal text-white shadow-card"
      >
        <span className="block">{read.reason}</span>
        {read.gaps.length > 0 && <span className="mt-1 block text-white/70">Gaps: {read.gaps.join(' · ')}</span>}
        {read.disagrees && <span className="mt-1 block text-[#ffb27a]">The read and the rules disagree by 30 or more: check the posting.</span>}
        {read.stale && <span className="mt-1 block text-white/70">An older read: the posting or your résumé facts changed since, and it is queued to be read again.</span>}
        <span className="mt-1 block text-[11px] text-white/50">
          AI score {read.score} · read by {read.model}
        </span>
      </span>
    </span>
  )
}

// a row re-renders only when its own props change, so showing 50 more or narrowing the list leaves the other rows alone
const Row = memo(function Row({ job, status, reason, member, expanded, fresh, on }) {
  const posted = days(job)
  const sponsored = useSponsored()
  return (
    <li className={`grid grid-cols-[28px_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-2 border-t border-line py-3 first:border-t-0 ${columns(sponsored)} ${member ? 'pl-5 md:pl-8' : ''}`}>
      <span className={status ? 'opacity-40 grayscale' : ''}>
        <Initial name={job.company} />
      </span>
      <div className="min-w-0">
        <p className="relative flex min-w-0 items-baseline gap-2">
          <b className={`truncate font-semibold ${status ? 'text-muted' : ''}`}>{job.company}</b>
          {fresh && (
            <span title={`First seen ${short(job.firstSeen)}`} className="flex-none rounded-full bg-[#fcf0d6] px-1.5 py-px text-[10px] font-bold tracking-wide text-[#7f5200] uppercase">
              New
            </span>
          )}
          {job.closed && !status && <span className="flex-none rounded-full bg-page px-1.5 py-px text-[10px] font-bold tracking-wide text-muted uppercase">Closed</span>}
          {job.judge && <Read read={job.judge} />}
          {!job.judge && job.screen && <JevPill screen={job.screen} />}
          {job.research && <Researched className="hidden md:inline" />}
          <Connections job={job} />
          {job.similar > 0 && (
            <button onClick={() => on.current.expand(job)} aria-expanded={expanded} className="tap flex-none text-[12px] font-medium whitespace-nowrap text-ink/70 underline decoration-pill underline-offset-2 hover:decoration-ink">
              +{job.similar} similar
            </button>
          )}
        </p>
        <a href={`#role/${encodeURIComponent(job.id)}`} title={job.title} className="line-clamp-2 max-w-full text-left text-ink/85 hover:underline md:block md:truncate pointer-coarse:py-[12.5px]">
          {job.title}
        </a>
        <p className="relative flex min-w-0 flex-wrap items-center gap-x-1.5 text-[12px] text-muted md:flex-nowrap">
          {status === 'Passed' && reason && (
            <span title={reason} className="max-w-[45%] flex-none truncate font-medium text-ink/75">
              {reason} ·
            </span>
          )}
          <span title={job.location} className="max-w-full truncate">{job.location || 'Location not listed'}</span>
          <span className="flex flex-none items-center gap-1.5 md:hidden">
            {sponsored && <>· {sponsorOf(job, true)}</>} · {age(posted)}
          </span>
          {job.research && <Researched className="md:hidden" />}
        </p>
      </div>
      {sponsored && <span className="relative hidden text-[12px] text-muted md:block">{sponsorOf(job, 'hidden xl:inline')}</span>}
      <span className="hidden text-right text-[12px] text-muted tabular-nums md:block" title={job.posted ? `Posted ${short(job.posted)}` : 'Posting date not listed'}>
        {age(posted)}
      </span>
      <span className="relative text-right">
        <Score job={job} muted={Boolean(status)} />
      </span>
      <div className="col-span-3 flex items-center justify-end gap-1 md:col-span-1">
        {status === 'Passed' ? (
          <button onClick={() => on.current.restore(job)} aria-label={`Restore ${job.company}, ${job.title}`} className={`${action} mr-auto bg-page hover:bg-pill md:mr-0`}>
            Restore
          </button>
        ) : status === 'Saved' ? (
          <button onClick={() => on.current.unsave(job)} aria-label={`Unsave ${job.company}, ${job.title}`} className={`${action} mr-auto bg-page hover:bg-pill md:mr-0`}>
            Unsave
          </button>
        ) : status ? (
          <span className="mr-auto rounded-full bg-page px-2 py-0.5 text-[11px] font-medium text-muted md:mr-0">{status}</span>
        ) : (
          <>
            <button onClick={() => on.current.pass(job)} aria-label={`Pass on ${job.company}, ${job.title}`} className={`${action} text-muted hover:bg-page hover:text-ink`}>
              Pass
            </button>
            <button onClick={() => on.current.save(job)} aria-label={`Save ${job.company}, ${job.title}`} className={`${action} bg-page hover:bg-pill`}>
              Save
            </button>
          </>
        )}
        <button onClick={() => on.current.tailor(job)} aria-label={`Tailor résumé for ${job.company}, ${job.title}`} className={`${action} bg-page hover:bg-pill`}>
          Tailor
        </button>
        <a href={job.url} target="_blank" rel="noopener" aria-label={`Open the ${job.company} posting`} className="flex size-7 flex-none items-center justify-center rounded-full text-muted transition-colors hover:bg-page hover:text-ink pointer-coarse:size-11">
          <Arrow />
        </a>
      </div>
    </li>
  )
})

// as wide as it can get, so a choice elsewhere doesn't move the ones after it
function Count({ of, most }) {
  return (
    <span className="text-[11px] tabular-nums opacity-70" style={{ minWidth: `${number(most).length}ch` }}>
      {number(of)}
    </span>
  )
}

// the field is in thousands; a whole salary typed into it counts as that
const thousands = (text) => {
  const pay = amountOf(text.replace(/k/i, ''))
  return Math.min(2000, Math.round(pay > 2000 ? pay / 1000 : pay)) || null
}

// the line between two groups is cut off where a group starts a row
const line = 'xl:before:absolute xl:before:-left-3 xl:before:h-5 xl:before:w-px xl:before:bg-line'

function Group({ label, divided, children }) {
  return (
    <div role="group" aria-label={label} className={`relative flex flex-wrap items-center gap-1.5 ${divided ? line : ''}`}>
      <span className="mr-1 text-[11px] font-medium tracking-[0.06em] text-muted uppercase">{label}</span>
      {children}
    </div>
  )
}

function LeftOut({ rows }) {
  return (
    <details open className="mb-3 rounded-tile bg-neutral px-4 py-3 ring-1 ring-tile-line ring-inset sm:px-5">
      <summary className="cursor-pointer font-semibold">{plural(rows.length, 'researched role')} left out by your rules</summary>
      <ul className="mt-2">
        {rows.map((row) => (
          <li key={row.id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-t border-line py-2.5">
            <span className="min-w-0 flex-1 basis-64 break-words">
              <b className="font-semibold">{row.company || 'No company given'}</b> · {row.title || 'No title given'}
              {row.location && <span className="block text-[12px] text-muted">{row.location}</span>}
              {row.visa && <span className="block text-[12px] text-muted">Visa wording: {row.visa}</span>}
            </span>
            <span className="text-[12px] font-medium text-[#b45309]">{row.reasons.join(' · ')}</span>
            {row.url && (
              <a href={row.url} target="_blank" rel="noopener noreferrer" aria-label={`Open the ${row.company} posting`} className="tap text-[12px] font-semibold underline underline-offset-2">
                Posting
              </a>
            )}
          </li>
        ))}
      </ul>
    </details>
  )
}

function Skeleton() {
  return (
    <div aria-busy="true" aria-label="Loading roles">
      {[...Array(10).keys()].map((row) => (
        <div key={row} className="flex h-[66px] items-center gap-3 border-t border-line first:border-t-0">
          <div className="skeleton size-7" />
          <div className="flex-1">
            <div className="skeleton h-3.5 w-1/4" />
            <div className="skeleton mt-1.5 h-3 w-2/3" />
          </div>
          <div className="skeleton h-6 w-40" />
        </div>
      ))}
    </div>
  )
}

export default function Roles() {
  const feed = useResource('/feed')
  const sponsored = useSponsored()
  const markets = useMarkets()
  const searches = useSearches()
  const setup = useSetup()
  const profile = useProfile()
  const [{ filters, saved }, setFound] = useState(asked)
  const [limit, setLimit] = useKept('rows', page)
  const setSearch = (next) => {
    setFound(next)
    setLimit(page)
  }
  const { q: query, market, family, company, tier, fit, pay, research, since: newer, sort, view } = filters
  const set = (change) => setSearch((search) => ({ ...search, filters: { ...search.filters, ...change } }))
  const [naming, setNaming] = useState(null)
  const [shown, setShown] = useState(false)
  const [notes, setNotes] = useState({})
  const [open, setOpen] = useKept('groups', {})
  const [panel, setPanel] = useState(null)
  const { done, toasts, act, undo, unsave, offer, notify, dismiss, reason, reopen, locked } = useVerdicts({ where: 'the list' })
  // the filters live in the address, so a reload or a shared link keeps them
  useEffect(() => {
    if (location.hash.startsWith('#find')) history.replaceState(history.state, '', addressOf(filters, saved))
  }, [filters, saved])
  useEffect(() => void (feed.data?.checked && localStorage.setItem('visit', feed.data.checked)), [feed.data])
  const on = useRef()
  on.current = {
    expand: (job) => setOpen({ ...open, [job.id]: !open[job.id] }),
    tailor: (job) => !locked.current && setPanel(job),
    pass,
    save: (job) => act('save', job),
    restore: reopen,
    unsave,
  }
  const statusOf = (job) => (job.id in done ? done[job.id] : job.status)
  const note = (job, text) => setNotes((all) => ({ ...all, [job.id]: text }))

  function pass(job) {
    note(job, null)
    act('pass', job)
  }

  function filter({ query, city, remote, family, pay, tier, view, sort: order }) {
    setSearch({ saved: null, filters: { ...defaults, sort: order ?? sort, tier: tier ?? null, view: view ?? 'open', q: query ?? '', market: city ?? (remote && markets.includes('Remote') ? 'Remote' : null), family, pay } })
  }

  // #find?market=…&family=…&q=… opens the list filtered, as Insights and Today link it
  useEffect(() => {
    const sync = () => {
      const next = asked()
      if (!next.size) return
      setFound(next)
      setLimit(history.state?.rows ?? page)
    }
    addEventListener('hashchange', sync)
    return () => removeEventListener('hashchange', sync)
  }, [])

  useEffect(() => {
    const onKey = (event) => {
      if (panel || naming || event.metaKey || event.ctrlKey || event.altKey || event.repeat) return
      if (event.target.closest('input, textarea, select, [contenteditable], dialog')) return
      const key = event.key.toLowerCase()
      const row = event.target.closest?.('li')
      const titles = () => [...document.querySelectorAll('main ol a[href^="#role/"]')]
      const at = titles().indexOf(row?.querySelector('a[href^="#role/"]'))
      if (event.key === '/') {
        event.preventDefault()
        document.getElementById('role-search')?.focus()
      } else if (event.shiftKey) {
        return
      } else if (key === 'j' || key === 'k') {
        // j and k move between row titles; Enter opens the focused role, x and s pass on or save it
        event.preventDefault()
        titles()[at < 0 ? 0 : Math.max(0, at + (key === 'j' ? 1 : -1))]?.focus()
      } else if ((key === 'x' || key === 's') && at >= 0) {
        event.preventDefault()
        row.querySelector(`button[aria-label^="${key === 'x' ? 'Pass on' : 'Save'}"]`)?.click()
        requestAnimationFrame(() => titles()[at + (key === 'x' ? 0 : 1)]?.focus())
      }
    }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  })

  const jobs = feed.data?.jobs ?? []
  const known = (role) => jobs.find((job) => job.id === role.id) ?? role
  useCommands(
    {
      'roles.filter': (slots) => (markets.length ? filter(slots) : false),
      'role.open': ({ role }) => void (location.hash = `#role/${encodeURIComponent(role.id)}`),
      verdict: ({ role }, { action }) => {
        if (!feed.data) return false
        if (action === 'pass_role') pass(known(role))
        else act(verdictOf[action], known(role))
      },
      'role.tailor': ({ role }) => (feed.data ? on.current.tailor(known(role)) : false),
    },
    { roleId: panel?.id },
  )

  const matched = useMemo(() => jobs.filter((job) => passes(job, filters, markets, 'tier', 'fit')), [jobs, filters, markets])
  const viewed = useMemo(() => matched.filter((job) => views[view][2](job, statusOf(job))), [matched, view, done])
  const byFit = useMemo(() => viewed.filter((job) => passes(job, { fit })), [viewed, fit])
  const byTier = useMemo(() => viewed.filter((job) => passes(job, { tier })), [viewed, tier])
  const picking = searches?.find((search) => search.id === saved)
  const current = picking && same(picking.filters, filters) ? picking : null
  const seen = current && (marked.get(current.id) ?? current.seen)
  const isNew = useMemo(() => (current && feed.data ? newSince(feed.data, seen, statusOf) : () => false), [current?.id, seen, feed.data, done])
  const filtered = useMemo(
    () => (view === 'new' ? byFit.filter((job) => passes(job, { tier })) : find(jobs, filters, markets, statusOf)).sort((a, b) => closed(a) - closed(b) || sorts[sort][1](a, b)),
    [byFit, jobs, filters, markets, done],
  )
  const { rows: folded, fresh: added } = useMemo(() => arrange(filtered, isNew), [filtered, isNew])
  const rows = useMemo(() => {
    const leaders = new Set(folded)
    const members = Object.groupBy(filtered.filter((job) => !leaders.has(job)), (job) => job.similarTo)
    return folded.flatMap((job) => [{ job }, ...(open[job.id] ? (members[job.id] ?? []).map((member) => ({ job: member, member: true })) : [])])
  }, [filtered, folded, open])
  const first = useFirstScan('/feed', feed, rows.length > 0)
  const hidden = filtered.length - folded.length
  const read = jobs.some((job) => job.judge)
  const researched = jobs.some((job) => job.research) || Boolean(feed.data?.leftOut)
  const leftOut = research ? (feed.data?.leftOut ?? []).filter((row) => says(row, query)) : []
  // a choice no role in the feed answers is not offered
  const held = useMemo(() => new Set(jobs.filter((job) => statusOf(job) !== 'Passed').flatMap((job) => [tierOf(job.sponsor), passes(job, { market: elsewhere }, markets) && elsewhere])), [jobs, markets, done])
  const narrowed = Boolean(query.trim() || market || family || company || tier || fit || pay || research || newer)
  const picked = [market, tier, fit, pay, research].filter(Boolean).length
  const counts = useMemo(() => new Map(feed.data && profile ? searches?.map((search) => [search.id, countNew(feed.data, search, markets, statusOf)]) : []), [feed.data, profile, searches, markets, done])
  // opening a search is looking at it: its roles stay marked here, and later scans count from this one
  useEffect(() => {
    if (!current || !feed.data?.checked || !profile || !setup || setup.demo.on) return
    if (!marked.has(current.id) || counts.get(current.id)) marked.set(current.id, current.seen)
    if (!(Date.parse(current.seen) >= Date.parse(feed.data.checked))) saveSearch({ seen: feed.data.checked }, current.id).catch(() => {})
  }, [current, feed.data, profile, setup])
  // on a phone the chips scroll sideways, and the open one is brought into view
  useEffect(() => {
    const chip = current && document.getElementById(`search-${current.id}`)
    chip?.parentElement.scrollTo({ left: chip.offsetLeft - chip.parentElement.offsetLeft - 8 })
  }, [current?.id, counts])
  const now = { filters: pack(filters), seen: feed.data?.checked ?? null }
  const savable = feed.data && searches && !newer && ['open', 'lead'].includes(view) && (narrowed || view === 'lead')
  const suggested = [query.trim(), market, family, company, view === 'lead' && views.lead[0], tier && `${tierChips[tier]} sponsor`, fit && `${fits[fit]} fit`, pay && `$${pay}K+`, research && 'Found by research']
    .filter(Boolean)
    .join(' · ')
    .slice(0, 60)
  const focus = (id) => requestAnimationFrame(() => document.getElementById(`search-${id}`)?.focus())
  const failed = (error) => {
    if (error.status === 404) reloadSearches()
    if (error.body?.error !== 'demo') notify('Couldn’t save that search. Try again.')
  }

  function save(name) {
    return saveSearch({ name, ...now }).then((all) => {
      const { id } = all.find((search) => search.name.toLowerCase() === name.replace(/\s+/g, ' ').toLowerCase())
      setSearch((search) => ({ ...search, saved: id }))
      focus(id)
    })
  }

  function update() {
    marked.delete(picking.id)
    saveSearch(now, picking.id).then(() => focus(picking.id), failed)
  }

  function remove() {
    const gone = picking
    saveSearch({ deleted: true }, gone.id).then(() => {
      setSearch((search) => ({ ...search, saved: null }))
      offer(`Deleted ${gone.name}`, () => saveSearch(gone).then(() => (setSearch({ saved: gone.id, filters: { ...defaults, ...gone.filters } }), focus(gone.id))))
    }, failed)
  }

  const [nothing, hint] = narrowed ? ['No roles match', 'Loosen the filters or check the spelling.'] : (empty[view] ?? ['No roles yet', 'New ones arrive with the next scan.'])

  return (
    <>
      <Tile className="mb-3 animate-rise">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h1 className="text-[length:var(--text-page)] leading-tight font-black tracking-[-0.03em]">All roles</h1>
            <p className="mt-0.5 flex min-h-[1.45em] items-baseline gap-3 text-muted tabular-nums">
              {feed.data?.checked
                ? `Updated ${short(feed.data.checked)}, ${new Date(feed.data.checked).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })}`
                : feed.data && stillLooking(first.scan)}
              <ShowNew {...first} />
              <a href="#settings/sources" className="tap font-semibold text-ink underline decoration-pill underline-offset-2 hover:decoration-ink">
                Job boards
              </a>
              <Keys keys={keys} />
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label className="relative min-w-0 flex-1 basis-full sm:basis-72 lg:flex-none">
              <span className="sr-only">Search roles</span>
              <svg className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-muted" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true">
                <circle cx="11" cy="11" r="7" />
                <path d="m20 20-3.5-3.5" />
              </svg>
              <input
                id="role-search"
                type="search"
                value={query}
                onChange={(event) => set({ q: event.target.value })}
                placeholder="Company, title or location"
                aria-keyshortcuts="/"
                className={`${input} rounded-[10px] py-2 pl-9`}
              />
            </label>
            <Segmented
              label="Sort"
              value={sort}
              onChange={(sort) => set({ sort })}
              className="flex-1 sm:flex-none"
              options={Object.entries(sorts)
                .filter(([name]) => read || name !== 'fit')
                .map(([value, [label]]) => ({ value, label }))}
            />
          </div>
        </div>
        {searches?.length > 0 && (
          <div role="group" aria-label="Saved searches" className="-mx-1 mt-3 flex items-center gap-1.5 overflow-x-auto p-1">
            <span className="mr-1 flex-none text-[11px] font-medium tracking-[0.06em] text-muted uppercase">Saved searches</span>
            {searches.map((search) => {
              const count = search.id === current?.id ? added : counts.get(search.id)
              return (
                <button
                  key={search.id}
                  id={`search-${search.id}`}
                  aria-pressed={search.id === current?.id}
                  title={search.name}
                  onClick={() => setSearch(search.id === current?.id ? { saved: null, filters: defaults } : { saved: search.id, filters: { ...defaults, ...search.filters } })}
                  className={choice(search.id === current?.id)}
                >
                  <span className="max-w-56 truncate">{search.name}</span>
                  {count > 0 && <span className="text-[11px] tabular-nums opacity-70">{number(count)} new</span>}
                </button>
              )
            })}
          </div>
        )}
        <Segmented
          label="Show"
          value={view}
          onChange={(view) => set({ view })}
          className="mt-4 w-fit max-w-full"
          options={Object.entries(views).map(([value, [label, brief, keep]]) => ({
            value,
            label: (
              <>
                <span className="sm:hidden">{brief}</span>
                <span className="hidden sm:inline">{label}</span>
                <span className="ml-1 text-meta tabular-nums opacity-70 sm:ml-1.5">{number(fold(matched.filter((job) => keep(job, statusOf(job)))).length)}</span>
              </>
            ),
          }))}
        />
        <button onClick={() => setShown(!shown)} aria-expanded={shown} className={`${choice(shown || picked > 0)} mt-3 sm:hidden`}>
          Filters{picked > 0 && ` (${picked})`}
        </button>
        <div className={`mt-3 border-t border-line pt-3 ${shown ? '' : 'max-sm:hidden'}`}>
          <div className="flex flex-col gap-3 xl:-ml-2 xl:flex-row xl:flex-wrap xl:items-center xl:gap-x-6 xl:overflow-x-clip xl:pl-2">
            <Group label="Market">
              <button aria-pressed={!market} onClick={() => set({ market: null })} className={choice(!market)}>
                Any
              </button>
              {[...new Set([...markets, ...(!feed.data || held.has(elsewhere) ? [elsewhere] : []), ...(market && profile ? [market] : [])])].map((name) => (
                <button key={name} aria-pressed={market === name} onClick={() => set({ market: market === name ? null : name })} className={choice(market === name)}>
                  {name}
                </button>
              ))}
            </Group>
            {(sponsored || tier) && (
              <Group label="H-1B sponsor" divided>
                <button aria-pressed={!tier} onClick={() => set({ tier: null })} className={choice(!tier)}>
                  Any
                </button>
                {Object.entries(tierChips).filter(([name]) => !feed.data || held.has(name) || tier === name).map(([name, label]) => (
                  <button key={name} aria-pressed={tier === name} onClick={() => set({ tier: tier === name ? null : name })} className={choice(tier === name)}>
                    {label}
                    <Count of={fold(byFit.filter((job) => tierOf(job.sponsor) === name)).length} most={jobs.length} />
                  </button>
                ))}
              </Group>
            )}
            {(read || fit) && (
              <Group label="AI fit" divided>
                <button aria-pressed={!fit} onClick={() => set({ fit: null })} className={choice(!fit)}>
                  Any
                </button>
                {Object.entries(fits).map(([name, label]) => (
                  <button key={name} aria-pressed={fit === name} onClick={() => set({ fit: fit === name ? null : name })} className={choice(fit === name)}>
                    {label}
                    <Count of={fold(byTier.filter((job) => fitOf(job) === name)).length} most={jobs.length} />
                  </button>
                ))}
              </Group>
            )}
            <Group label="Least pay" divided>
              <label className="flex items-center gap-1 rounded-[8px] bg-ink/[0.05] px-3 text-meta font-semibold text-ink/75 focus-within:outline-2 focus-within:outline-ink">
                <span className="sr-only">Least pay, in thousands of dollars</span>
                <span aria-hidden="true">$</span>
                <input
                  inputMode="numeric"
                  maxLength={9}
                  value={pay ?? ''}
                  onChange={(event) => set({ pay: thousands(event.target.value) })}
                  placeholder="0"
                  className="w-10 bg-transparent py-1.5 text-meta text-ink tabular-nums outline-none pointer-coarse:min-h-11"
                />
                <span aria-hidden="true">K</span>
              </label>
              <Info label="least pay">Compared with the top of the range a posting gives. Roles that give no pay are left out.</Info>
            </Group>
            {(researched || research) && (
              <Group label="Source" divided>
                <button aria-pressed={!research} onClick={() => set({ research: null })} className={choice(!research)}>
                  Any
                </button>
                <button aria-pressed={Boolean(research)} onClick={() => set({ research: research ? null : 1 })} className={choice(research)}>
                  Found by research
                </button>
              </Group>
            )}
          </div>
        </div>
      </Tile>

      <div className={narrowed || hidden > 0 || savable || picking ? 'mb-3 flex flex-wrap items-baseline gap-x-3 gap-y-1 px-1 text-[12px] text-muted' : 'sr-only'}>
        <p role="status">
          {feed.data && (
            <>
              {plural(folded.length, 'role')}
              {narrowed ? ' match' : ''}
              {newer && `, new since ${short(newer)}`}
              {added > 0 && ` · ${number(added)} new`}
              {company && ` at ${company}`}
              {family ? ` in the ${family} family` : ''}
              {hidden > 0 && ` · ${number(hidden)} similar grouped`}
            </>
          )}
        </p>
        {narrowed && (
          <button onClick={() => setSearch({ saved: null, filters: { ...defaults, sort, view } })} className={quiet}>
            Clear filters
          </button>
        )}
        {savable && !current && picking && (
          <button onClick={update} className={quiet}>
            Update “{picking.name}”
          </button>
        )}
        {savable && !current && (
          <button onClick={() => setNaming('new')} className={quiet}>
            {picking ? 'Save as new' : 'Save search'}
          </button>
        )}
        {picking && (
          <>
            <button onClick={() => setNaming('rename')} className={quiet}>
              Rename
            </button>
            <button onClick={remove} className={quiet}>
              Delete
            </button>
          </>
        )}
      </div>

      {leftOut.length > 0 && <LeftOut rows={leftOut} />}
      <Tile className="py-2 sm:py-2">
        {rows.length > 0 && (
          <div aria-hidden="true" className={`hidden gap-x-3 border-b border-line pt-1 pb-2 text-[11px] font-medium tracking-[0.06em] text-muted uppercase md:grid ${columns(sponsored)}`}>
            <span className="col-span-2">Role</span>
            {sponsored && <span>H-1B sponsor</span>}
            <span className="text-right">Posted</span>
            <span className="text-right">Match</span>
            <span className="text-right">Actions</span>
          </div>
        )}
        {feed.loading ? (
          <Skeleton />
        ) : feed.error ? (
          <Failure what="the roles" retry={feed.retry} />
        ) : rows.length ? (
          <ol>
            {rows.slice(0, limit).map(({ job, member }) => (
              <Row
                key={job.id}
                job={job}
                member={member}
                status={statusOf(job)}
                fresh={current ? isNew(job) : Boolean(newer) || fresh(job)}
                reason={job.id in notes ? notes[job.id] : job.reason}
                expanded={Boolean(open[job.id])}
                on={on}
              />
            ))}
          </ol>
        ) : first.running && !narrowed && view === 'open' ? (
          <div role="status" className="mx-auto max-w-80 py-12 text-center">
            <img src={mascot} alt="" className="mx-auto mb-3 w-36" />
            <ScanProgress scan={first.scan} />
          </div>
        ) : (
          <div className="py-12 text-center">
            <img src={mascot} alt="" className="mx-auto mb-3 w-36" />
            <p className="font-semibold">{nothing}</p>
            <p className="mt-1 text-muted">{hint}</p>
          </div>
        )}
      </Tile>
      {rows.length > limit && (
        <div className="mt-4 flex items-center justify-center gap-3">
          <span className="text-[12px] text-muted tabular-nums">
            {number(limit)} of {plural(rows.length, 'row')} shown
          </span>
          <button onClick={() => setLimit(limit + page)} className={button('quiet')}>
            Show {Math.min(page, rows.length - limit)} more
          </button>
        </div>
      )}
      <div aria-hidden="true" className="h-20" />
      {naming && (
        <Name
          title={naming === 'new' ? 'Save search' : 'Rename search'}
          start={naming === 'new' ? suggested : picking.name}
          onSave={naming === 'new' ? save : (name) => saveSearch({ name }, picking.id)}
          onClose={() => setNaming(null)}
        />
      )}
      {panel && (
        <Tailor
          id={panel.id}
          job={panel}
          status={statusOf(panel)}
          onClose={() => setPanel(null)}
          onRecord={(kind, options) => {
            setPanel(null)
            act(kind, panel, options)
          }}
        />
      )}
      <Toasts toasts={toasts} undoWindow={undoWindow} onUndo={undo} onClose={dismiss} onReason={(toast, text) => reason(toast, text).then(() => note(toast.job, text))} />
    </>
  )
}

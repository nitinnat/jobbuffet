import mascot from './brand/mascot.svg'
import { memo, useEffect, useId, useMemo, useRef, useState } from 'react'
import { undoWindow, useVerdicts } from './actions'
import { get, useMarkets, useResource, useSponsored } from './api'
import Connections from './Connections'
import { input } from './Modal'
import Score from './Score'
import Sponsor, { tierChips, tierOf } from './Sponsor'
import { ScanProgress } from './Sources'
import { short } from './stages'
import Tailor from './Tailor'
import { number, plural } from './terms'
import Toasts from './Toast'
import { Arrow, Failure, Initial, JevPill, Researched } from './ui'
import { button, Segmented, Tile } from './ui/bento'
import { useCommands, verdictOf } from './voice/commands'

const page = 50
const elsewhere = 'Elsewhere'
const fits = { strong: 'Strong', good: 'Good', stretch: 'Stretch', poor: 'Poor', unread: 'Not read yet' }
const fitOf = (job) => job.judge?.fit ?? 'unread'
const marketsOf = (job, markets) => {
  const named = (job.cities ?? []).filter((city) => markets.includes(city))
  return named.length ? named : [elsewhere]
}
const days = (job) => (job.posted ? Math.max(0, Math.floor((Date.now() - Date.parse(job.posted)) / 864e5)) : null)
const age = (value) => (value === null ? '–' : value === 0 ? 'Today' : `${value}d`)
const plain = (text) => (text ?? '').toLowerCase()
// the last visit is the scan time All roles last showed, read once per browser tab so reloads keep it; before a first one nothing is new
const since = Number(sessionStorage.getItem('since')) || Date.parse(localStorage.getItem('visit')) || Infinity
sessionStorage.setItem('since', since)
const fresh = (job) => Date.parse(job.firstSeen) > since
const leading = /\bfounding\b|\blead\b|\bhead of\b/i
const views = {
  open: ['Open', 'Open', (job, status) => status !== 'Passed'],
  new: ['New since your last visit', 'New', (job, status) => status !== 'Passed' && fresh(job)],
  lead: ['Founding and lead', 'Lead', (job, status) => status !== 'Passed' && leading.test(job.title)],
  passed: ['Passed', 'Passed', (job, status) => status === 'Passed'],
}
if (since === Infinity) delete views.new
const empty = {
  new: ['Nothing new since your last visit', ''],
  passed: ['No passed roles', 'Roles you pass on from Today or this list can be restored here.'],
}
const sorts = {
  score: ['Best match', (a, b) => b.score - a.score],
  age: ['Newest', (a, b) => (days(a) ?? Infinity) - (days(b) ?? Infinity) || b.score - a.score],
  fit: ['AI fit', (a, b) => (b.judge?.score ?? -1) - (a.judge?.score ?? -1) || b.score - a.score],
}
// a closed role stays in the list once saved or applied to, below every open one
const closed = (job) => job.status === 'Closed' || Boolean(job.closed)
const action =
  'rounded-[8px] px-3 py-1 text-meta font-bold transition-colors active:scale-[0.97] disabled:pointer-events-none disabled:opacity-40 pointer-coarse:min-h-11 pointer-coarse:px-4'
const choice = (on) =>
  `flex flex-none items-baseline gap-1.5 rounded-[8px] px-3 py-1.5 text-meta font-semibold whitespace-nowrap transition-colors pointer-coarse:min-h-11 pointer-coarse:items-center ${
    on ? 'bg-decide text-progress' : 'bg-ink/[0.05] text-ink/75 hover:bg-ink/10 hover:text-ink'
  }`
// one row per group of similar requisitions: a role whose best requisition is in the list folds under it
const fold = (jobs) => {
  const leaders = new Set(jobs.filter((job) => !job.similarTo).map((job) => job.id))
  return jobs.filter((job) => !leaders.has(job.similarTo))
}
const keys = ['q', 'market', 'family', 'tier', 'fit', 'sort', 'view', 'research']
const asked = () => new URLSearchParams(location.hash.startsWith('#find?') ? location.hash.slice(6) : '')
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
const Row = memo(function Row({ job, status, reason, member, expanded, on }) {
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
          {fresh(job) && (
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

function Group({ label, divided, children }) {
  return (
    <>
      {divided && <i className="mx-1.5 hidden h-5 w-px bg-line xl:block" />}
      <div role="group" aria-label={label} className="flex flex-wrap items-center gap-1.5">
        <span className="mr-1 text-[11px] font-medium tracking-[0.06em] text-muted uppercase">{label}</span>
        {children}
      </div>
    </>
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
  const [initial] = useState(asked)
  const [query, setQuery] = useState(initial.get('q') ?? '')
  const [market, setMarket] = useState(initial.get('market'))
  const [family, setFamily] = useState(initial.get('family'))
  const [tier, setTier] = useState(initial.get('tier'))
  const [fit, setFit] = useState(initial.get('fit'))
  const [sort, setSort] = useState(initial.get('sort') in sorts ? initial.get('sort') : 'score')
  const [view, setView] = useState(initial.get('view') in views ? initial.get('view') : 'open')
  const [research, setResearch] = useState(initial.has('research'))
  const [filters, setFilters] = useState(false)
  const [notes, setNotes] = useState({})
  const [open, setOpen] = useState({})
  const [limit, setLimit] = useState(page)
  const [panel, setPanel] = useState(null)
  const { done, toasts, act, undo, dismiss, reason, reopen, locked } = useVerdicts({ where: 'the list' })
  useEffect(() => setLimit(page), [query, market, family, tier, fit, sort, view, research])
  // the filters live in the address, so a reload or a shared link keeps them
  useEffect(() => {
    if (!location.hash.startsWith('#find')) return
    const state = { q: query.trim(), market, family, tier, fit, sort: sort === 'score' ? null : sort, view: view === 'open' ? null : view, research: research ? 1 : null }
    const search = new URLSearchParams(keys.filter((key) => state[key]).map((key) => [key, state[key]])).toString()
    history.replaceState(history.state, '', '#find' + (search ? '?' + search : ''))
  }, [query, market, family, tier, fit, sort, view, research])
  useEffect(() => feed.data && localStorage.setItem('visit', feed.data.checked), [feed.data])
  // before the first scan ends there is nothing to list, only how far it is
  const searching = Boolean(feed.data) && !feed.data.checked
  const [scan, setScan] = useState(null)
  useEffect(() => {
    if (!searching) return
    const look = () =>
      get('/health').then(
        (health) => {
          setScan(health.scan)
          if (health.checked) feed.reload()
        },
        () => {},
      )
    look()
    const timer = setInterval(look, 1500)
    return () => clearInterval(timer)
  }, [searching, feed.reload])
  const on = useRef()
  on.current = {
    expand: (job) => setOpen((all) => ({ ...all, [job.id]: !all[job.id] })),
    tailor: (job) => !locked.current && setPanel(job),
    pass,
    save: (job) => act('save', job),
    restore: reopen,
  }
  const statusOf = (job) => (job.id in done ? done[job.id] : job.status)
  const note = (job, text) => setNotes((all) => ({ ...all, [job.id]: text }))

  function pass(job) {
    note(job, null)
    act('pass', job)
  }

  function filter({ query = null, city = null, remote = false, family = null, research = false }) {
    setQuery(query ?? '')
    setMarket(city ?? (remote && markets.includes('Remote') ? 'Remote' : null))
    setFamily(family)
    setTier(null)
    setFit(null)
    setResearch(research)
    setView('open')
  }

  // #find?market=…&family=…&q=… opens the list filtered, as Insights links it
  useEffect(() => {
    const sync = () => {
      const params = new URLSearchParams(location.hash.split('?')[1] ?? '')
      if (params.size) filter({ query: params.get('q'), city: params.get('market'), family: params.get('family'), research: params.has('research') })
    }
    sync()
    addEventListener('hashchange', sync)
    return () => removeEventListener('hashchange', sync)
  }, [])

  useEffect(() => {
    const onKey = (event) => {
      if (panel || event.metaKey || event.ctrlKey || event.altKey || event.repeat) return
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
      } else if (key === 'u') {
        event.preventDefault()
        undo()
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

  const words = plain(query).split(/\s+/).filter(Boolean)
  const matched = useMemo(
    () =>
      jobs.filter((job) => {
        const text = plain(`${job.company} ${job.title} ${job.location}`)
        return words.every((word) => text.includes(word)) && (!market || marketsOf(job, markets).includes(market)) && (!family || job.families?.includes(family)) && (!research || job.research)
      }),
    [jobs, query, market, family, markets, research],
  )
  const viewed = useMemo(() => matched.filter((job) => views[view][2](job, statusOf(job))), [matched, view, done])
  const byFit = useMemo(() => viewed.filter((job) => !fit || fitOf(job) === fit), [viewed, fit])
  const byTier = useMemo(() => viewed.filter((job) => !tier || tierOf(job) === tier), [viewed, tier])
  const filtered = useMemo(() => byFit.filter((job) => !tier || tierOf(job) === tier).sort((a, b) => closed(a) - closed(b) || sorts[sort][1](a, b)), [byFit, tier, sort])
  const folded = useMemo(() => fold(filtered), [filtered])
  const rows = useMemo(() => {
    const leaders = new Set(folded)
    const members = Object.groupBy(filtered.filter((job) => !leaders.has(job)), (job) => job.similarTo)
    return folded.flatMap((job) => [{ job }, ...(open[job.id] ? (members[job.id] ?? []).map((member) => ({ job: member, member: true })) : [])])
  }, [filtered, folded, open])
  const hidden = filtered.length - folded.length
  const read = jobs.some((job) => job.judge)
  const researched = jobs.some((job) => job.research) || Boolean(feed.data?.leftOut)
  const leftOut = research ? (feed.data?.leftOut ?? []).filter((row) => words.every((word) => plain(`${row.company} ${row.title} ${row.location}`).includes(word))) : []
  const narrowed = Boolean(words.length || market || family || tier || fit || research)
  const picked = [market, tier, fit, research].filter(Boolean).length
  const [nothing, hint] = narrowed ? ['No roles match', 'Loosen the filters or check the spelling.'] : (empty[view] ?? ['No roles yet', 'New ones arrive with the next scan.'])

  return (
    <>
      <Tile className="mb-3 animate-rise">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h1 className="text-[length:var(--text-page)] leading-tight font-black tracking-[-0.03em]">All roles</h1>
            <p className="mt-0.5 min-h-[1.45em] text-muted">
              {feed.data?.checked
                ? `Updated ${short(feed.data.checked)}, ${new Date(feed.data.checked).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })}`
                : feed.data && 'First scan running'}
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
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Company, title or location"
                aria-keyshortcuts="/"
                className={`${input} rounded-[10px] py-2 pl-9`}
              />
            </label>
            <Segmented
              label="Sort"
              value={sort}
              onChange={setSort}
              className="flex-1 sm:flex-none"
              options={Object.entries(sorts)
                .filter(([name]) => read || name !== 'fit')
                .map(([value, [label]]) => ({ value, label }))}
            />
          </div>
        </div>
        <Segmented
          label="Show"
          value={view}
          onChange={setView}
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
        <button onClick={() => setFilters(!filters)} aria-expanded={filters} className={`${choice(filters || picked > 0)} mt-3 sm:hidden`}>
          Filters{picked > 0 && ` (${picked})`}
        </button>
        <div className={`mt-3 flex-col gap-3 border-t border-line pt-3 xl:flex-row xl:items-center ${filters ? 'flex' : 'hidden sm:flex'}`}>
          <Group label="Market">
            <button aria-pressed={!market} onClick={() => setMarket(null)} className={choice(!market)}>
              Any
            </button>
            {[...markets, elsewhere].map((name) => (
              <button key={name} aria-pressed={market === name} onClick={() => setMarket(market === name ? null : name)} className={choice(market === name)}>
                {name}
              </button>
            ))}
          </Group>
          {sponsored && (
            <Group label="H-1B sponsor" divided>
              <button aria-pressed={!tier} onClick={() => setTier(null)} className={choice(!tier)}>
                Any
              </button>
              {Object.entries(tierChips).map(([name, label]) => (
                <button key={name} aria-pressed={tier === name} onClick={() => setTier(tier === name ? null : name)} className={choice(tier === name)}>
                  {label}
                  <span className="text-[11px] tabular-nums opacity-70">{number(fold(byFit.filter((job) => tierOf(job.sponsor) === name)).length)}</span>
                </button>
              ))}
            </Group>
          )}
          {read && (
            <Group label="AI fit" divided>
              <button aria-pressed={!fit} onClick={() => setFit(null)} className={choice(!fit)}>
                Any
              </button>
              {Object.entries(fits).map(([name, label]) => (
                <button key={name} aria-pressed={fit === name} onClick={() => setFit(fit === name ? null : name)} className={choice(fit === name)}>
                  {label}
                  <span className="text-[11px] tabular-nums opacity-70">{number(fold(byTier.filter((job) => fitOf(job) === name)).length)}</span>
                </button>
              ))}
            </Group>
          )}
          {researched && (
            <Group label="Source" divided>
              <button aria-pressed={!research} onClick={() => setResearch(false)} className={choice(!research)}>
                Any
              </button>
              <button aria-pressed={research} onClick={() => setResearch(!research)} className={choice(research)}>
                Found by research
              </button>
            </Group>
          )}
        </div>
      </Tile>

      <p role="status" className={narrowed || hidden > 0 ? 'mb-3 flex items-baseline gap-3 px-1 text-[12px] text-muted' : 'sr-only'}>
        {feed.data && (
          <span>
            {plural(folded.length, 'role')}
            {narrowed ? ' match' : ''}
            {family ? ` in the ${family} family` : ''}
            {hidden > 0 && ` · ${number(hidden)} similar grouped`}
          </span>
        )}
        {narrowed && (
          <button
            onClick={() => {
              setQuery('')
              setMarket(null)
              setFamily(null)
              setTier(null)
              setFit(null)
              setResearch(false)
            }}
            className="flex-none font-semibold text-ink underline decoration-pill underline-offset-2 hover:decoration-ink"
          >
            Clear filters
          </button>
        )}
      </p>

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
                reason={job.id in notes ? notes[job.id] : job.reason}
                expanded={Boolean(open[job.id])}
                on={on}
              />
            ))}
          </ol>
        ) : searching ? (
          <div role="status" className="mx-auto max-w-80 py-12 text-center">
            <img src={mascot} alt="" className="mx-auto mb-3 w-36" />
            <ScanProgress scan={scan} />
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

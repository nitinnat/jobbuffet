import { useEffect, useRef, useState } from 'react'
import { get, post, reasonOf, useResource, useSponsored } from './api'
import { verbs } from './actions'
import { AddRole, addRole, useCapture } from './Capture'
import Confirm from './Confirm'
import LeadDrawer, { Due } from './LeadDrawer'
import { moment, upcoming } from './Interviews'
import { ReferralChip, warm } from './Referrals'
import FollowUps, { dueNow } from './FollowUps'
import Funnel from './Funnel'
import Modal, { Notice, input, primary, quiet } from './Modal'
import Toasts from './Toast'
import useSentResume from './SentResume'
import Tailor from './Tailor'
import Unpublished from './editor/Unpublished'
import Triage from './Triage'
import { Failure, Initial } from './ui'
import { BigNumber, Button, Label, Segmented, Tile } from './ui/bento'
import { useCommands } from './voice/commands'
import { openPalette } from './voice/Talk'
import { ago, daysSince, direct, entered, eventOf, short, stages, tiers, today, zone } from './stages'

const messages = {
  409: 'This role changed elsewhere. The latest version is loaded, so check it and try again.',
  422: 'That was not accepted. Check that the date is not in the future.',
  404: 'No live posting matches this role. Try again after the next scan.',
}
const address = (lead, action) => `/leads/${encodeURIComponent(lead.id)}/${action}`
const linked = () => new URLSearchParams(location.hash.split('?')[1] ?? '').get('lead')
const active = ['Applied', 'Recruiter', 'Interview', 'Offer']
const columns = {
  Saved: 'bg-pill text-ink',
  Applied: 'bg-progress text-ink',
  Recruiter: 'bg-people text-white',
  Interview: 'bg-warm text-ink',
  Offer: 'bg-decide text-page',
  Closed: 'bg-pill text-ink',
}
const percent = (rate) => (rate === null || rate === undefined ? '–' : `${Math.round(rate * 100)}%`)
const deferred = {
  snooze: (lead) => `Snoozed the follow-up for ${lead.company} 3 days`,
  dismiss: (lead) => `Dismissed the follow-up for ${lead.company}`,
  done: (lead) => `Marked the next step for ${lead.company} done`,
}

const postings = {
  live: ['Posting live', 'bg-lime'],
  closed: ['Posting closed', 'bg-red-500'],
  unchecked: ['Posting not checked', 'ring-1 ring-[#b6bbc6] ring-inset'],
  none: ['No posting link', 'ring-1 ring-[#b6bbc6] ring-inset'],
}

function meta(lead, later) {
  const since = entered(lead)
  if (lead.stage === 'Interview' && upcoming([lead])[0]) return `Next: ${moment(upcoming([lead])[0].round.at)}`
  if (lead.stage === 'Interview' && later) return `Follow up ${short(later.due)}`
  if (lead.stage === 'Saved') {
    const saved = lead.events?.find((event) => event.type === 'saved')?.at
    return saved ? `Saved ${ago(daysSince(saved))}` : lead.location
  }
  if (lead.stage === 'Applied')
    return lead.appliedAt ? `Applied ${short(lead.appliedAt)} · ${ago(daysSince(lead.appliedAt))}` : 'Applied, date not recorded'
  if (since) return `In ${lead.stage} since ${daysSince(since) ? short(since) : 'today'}`
  return lead.appliedAt ? `Applied ${short(lead.appliedAt)}` : lead.location
}

function LeadCard({ lead, due, later, onOpen, onDetails, onMove, onDrag, picked, onPick, onTailor }) {
  const tier = useSponsored() && tiers[lead.sponsor?.tier]
  const [posting, dot] = postings[lead.posting ?? 'none']
  return (
    <li
      draggable
      onDragStart={(event) => {
        event.dataTransfer.setData('text/plain', lead.id)
        event.dataTransfer.effectAllowed = 'move'
        onDrag(lead)
      }}
      onDragEnd={() => onDrag(null)}
      className="group relative rounded-[12px] bg-neutral p-3 text-ink transition-shadow hover:shadow-[0_6px_16px_-8px_#0000002e,0_0_0_1px_#0000000f] has-[>button:focus-visible]:outline-2 has-[>button:focus-visible]:outline-offset-2 has-[>button:focus-visible]:outline-ink"
    >
      <button
        id={`lead-${lead.id}`}
        onClick={() => onOpen(lead)}
        className="block w-full text-left after:absolute after:inset-0 after:rounded-[12px] focus-visible:outline-none"
      >
        <span className="flex items-center gap-2.5">
          <Initial name={lead.company} />
          <b className="min-w-0 flex-1 truncate font-bold">{lead.company}</b>
          <span className="relative z-[1] flex-none rounded-[7px] bg-decide px-1.5 py-0.5 text-meta font-black text-progress tabular-nums" title="Match score">
            <span className="sr-only">Match score </span>
            {lead.score}
          </span>
        </span>
        <span className="mt-2 line-clamp-2 text-[12.5px] leading-[1.35] text-ink/80">{lead.title}</span>
      </button>
      {(tier || due || warm(lead.referral)) && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          {due && <Due row={due} />}
          {warm(lead.referral) && <ReferralChip referral={lead.referral} />}
          {tier && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-page px-2 py-0.5 text-[11px] font-medium whitespace-nowrap text-muted">
              <i className={`size-1.5 rounded-full ${tier[1]}`} />
              {tier[0]}
            </span>
          )}
        </div>
      )}
      <p className="mt-2 text-[11.5px] text-muted">{meta(lead, later)}</p>
      <div className="mt-1 -mr-1.5 flex items-center justify-end gap-1">
        <button
          onClick={() => onDetails(lead.id)}
          aria-label={`Details and log for ${lead.company}, ${lead.title}`}
          className="relative flex-none rounded-full px-1.5 py-0.5 text-[11px] font-medium text-muted transition-colors hover:bg-page hover:text-ink pointer-coarse:min-h-11"
        >
          Details
        </button>
        <label className="relative flex flex-none items-center gap-1 rounded-full px-1.5 py-0.5 text-[11px] font-medium text-muted transition-colors hover:bg-page hover:text-ink has-[:focus-visible]:bg-page has-[:focus-visible]:text-ink has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-ink">
          Move
          <svg width="8" height="8" viewBox="0 0 8 8" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="m1 2.5 3 3 3-3" />
          </svg>
          <select
            id={`move-${lead.id}`}
            aria-label={`Move ${lead.company}, ${lead.title} to`}
            value={lead.stage}
            onChange={(event) => onMove(lead, event.target.value)}
            className="absolute inset-0 cursor-pointer text-[16px] opacity-0"
          >
            {stages.map((stage) => (
              <option key={stage}>{stage}</option>
            ))}
          </select>
        </label>
      </div>
      {onTailor && (
        <div className="mt-2 flex items-center justify-between gap-2 text-[11.5px] text-muted">
          <label className="relative flex min-w-0 items-center gap-1.5 rounded-full px-1.5 py-0.5 leading-tight transition-colors hover:bg-page hover:text-ink has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-ink">
            <input
              type="checkbox"
              checked={picked}
              onChange={() => onPick(lead.id)}
              aria-label={`Select ${lead.company}, ${lead.title}`}
              className="size-3.5 flex-none cursor-pointer accent-ink"
            />
            <i className={`size-1.5 flex-none rounded-full ${dot}`} />
            {posting}
          </label>
          <button
            onClick={() => onTailor(lead.id)}
            aria-label={`Tailor résumé for ${lead.company}, ${lead.title}`}
            className="relative flex-none rounded-full bg-page px-3 py-1 font-semibold text-ink transition-colors hover:bg-pill active:scale-[0.97]"
          >
            Tailor
          </button>
        </div>
      )}
    </li>
  )
}

function Column({ stage, leads, total, filtered, collapsed, hidden, onToggle, actions, dragging, onDrop, children }) {
  const [over, setOver] = useState(false)
  const target = dragging && dragging.stage !== stage
  const count = filtered && total ? `${leads.length} of ${total}` : total
  const drop = {
    onDragOver: (event) => {
      if (!target) return
      event.preventDefault()
      setOver(true)
    },
    onDragLeave: (event) => event.currentTarget.contains(event.relatedTarget) || setOver(false),
    onDrop: (event) => {
      event.preventDefault()
      setOver(false)
      onDrop(stage)
    },
  }
  const ring = `${columns[stage]} ${over ? 'ring-4 ring-ink/40' : target ? 'ring-2 ring-ink/15' : ''}`

  if (collapsed)
    return (
      <section aria-label={`${stage}, ${total} roles, collapsed`} {...drop} className={`rounded-tile transition ${ring} ${hidden ? 'max-md:hidden' : ''}`}>
        <button
          onClick={onToggle}
          aria-expanded="false"
          className="flex h-full w-full items-center justify-between gap-2 rounded-tile px-4 py-3 text-muted transition-colors hover:text-ink xl:w-12 xl:flex-col xl:justify-start xl:px-0 xl:py-4"
        >
          <span className="flex items-center gap-2 xl:flex-col">
            <b id={`stage-${stage}`} className="text-meta font-bold tracking-[0.08em] uppercase xl:[writing-mode:vertical-rl]">{stage}</b>
            <span className="text-[12px] tabular-nums">{count}</span>
          </span>
          <span className="text-[12px] font-medium xl:sr-only">Show</span>
        </button>
      </section>
    )

  return (
    <section aria-labelledby={`stage-${stage}`} {...drop} className={`flex min-w-0 scroll-mt-3 flex-col rounded-tile p-2 transition ${ring} ${hidden ? 'max-md:hidden' : ''}`}>
      <header className="flex items-center justify-between gap-2 px-2 pt-1.5 pb-2.5">
        <h2 id={`stage-${stage}`} className="flex scroll-mt-4 items-baseline gap-1.5 text-meta font-bold tracking-[0.08em] uppercase">
          {stage}
          <span className="tabular-nums">· {count}</span>
        </h2>
        {actions}
        {onToggle && (
          <button onClick={onToggle} aria-expanded="true" className="rounded-full px-2 text-meta font-bold hover:underline pointer-coarse:min-h-11">
            Hide
          </button>
        )}
      </header>
      {leads.length ? (
        <ul className="flex flex-col gap-2 xl:max-h-[calc(100dvh-250px)] xl:min-h-40 xl:overflow-y-auto xl:rounded-[12px] xl:p-px">{children}</ul>
      ) : (
        <p className="flex flex-1 items-center justify-center rounded-[12px] border border-dashed border-current/30 px-4 py-4 text-center text-meta text-balance xl:min-h-40">
          {filtered && total ? 'No roles match the filters.' : 'None yet'}
        </p>
      )}
    </section>
  )
}

function AppliedPrompt({ lead, notice, onSubmit, onClose }) {
  const [at, setAt] = useState(today)
  const [resume, picker] = useSentResume(`mt-1 ${input}`, lead.uploaded)
  const refused = notice?.status === 422 && notice.reason
  const late = at > today() || (refused && refused.startsWith('at must'))
  return (
    <Modal label={`Applied to ${lead.company}`} onClose={onClose}>
      <form
        className="rounded-[20px] bg-white p-[22px] shadow-deck"
        onSubmit={(event) => {
          event.preventDefault()
          onSubmit(at, resume)
        }}
      >
        <h2 className="text-[16px] font-semibold tracking-[-0.01em]">When did you apply?</h2>
        <p className="mt-1 text-muted">
          {lead.company} · {lead.title}. Follow-up reminders count from this date.
        </p>
        <label className="mt-4 block text-[12px] font-medium text-muted">
          Applied on
          <input
            type="date"
            required
            autoFocus
            max={today()}
            value={at}
            onChange={(event) => setAt(event.target.value)}
            aria-invalid={late}
            aria-describedby={late ? 'applied-on-error' : undefined}
            className={`mt-1 ${input}`}
          />
        </label>
        {late && (
          <p id="applied-on-error" className="mt-1.5 text-[12px] text-red-700">
            Pick {short(today())} or earlier. Dates follow your timezone in Settings, {zone()}.
          </p>
        )}
        {picker && (
          <label className="mt-4 block text-[12px] font-medium text-muted">
            Résumé you sent
            {picker}
          </label>
        )}
        <Unpublished id={lead.id} onOpen={onClose} className="mt-3" />
        <div className="mt-3 empty:hidden">
          <Notice>{!late && (refused ? `Nothing was recorded: ${refused}` : notice?.error)}</Notice>
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" onClick={onClose} className={quiet}>
            Cancel
          </button>
          <button className={primary}>Record application</button>
        </div>
      </form>
    </Modal>
  )
}

export { AddRole, addRole }

function Skeleton() {
  return (
    <div aria-busy="true" aria-label="Loading applications" className="grid gap-3 md:grid-cols-3 xl:grid-cols-5">
      {[3, 1, 2, 1, 1].map((cards, column) => (
        <div key={column} className={`rounded-tile p-2 ${columns[stages[column]]}`}>
          <div className="skeleton mx-2 mt-2 mb-3 h-4 w-20" />
          {[...Array(cards).keys()].map((card) => (
            <div key={card} className="mb-2 rounded-[12px] bg-neutral p-3">
              <div className="flex items-center gap-2.5">
                <div className="skeleton size-7" />
                <div className="skeleton h-3.5 flex-1" />
              </div>
              <div className="skeleton mt-3 h-3 w-4/5" />
              <div className="skeleton mt-3 h-3 w-2/5" />
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}

export default function Pipeline() {
  const [state, setState] = useState({ loading: true })
  const [query, setQuery] = useState('')
  const [dueOnly, setDueOnly] = useState(false)
  const [closedOpen, setClosedOpen] = useState(false)
  const [open, setLinked] = useState(linked)
  const [mobileStage, setMobileStage] = useState(null)
  const [statsOpen, setStatsOpen] = useState(false)
  const [applying, setApplying] = useState(null)
  const [adding, setAdding] = useState(false)
  const [triaging, setTriaging] = useState(false)
  const [dragging, setDragging] = useState(null)
  const [notice, setNotice] = useState(null)
  const [tailoring, setTailoring] = useState(null)
  const [picked, setPicked] = useState([])
  const busy = useRef(false)
  const refocus = useRef(null)
  const metrics = useResource('/metrics')
  const preferences = useResource('/preferences')
  useCapture(setAdding)
  useEffect(() => {
    const sync = () => setLinked(linked())
    addEventListener('hashchange', sync)
    return () => removeEventListener('hashchange', sync)
  }, [])
  const setOpen = (id) => {
    location.hash = id ? `#applications?lead=${encodeURIComponent(id)}` : '#applications'
  }

  const load = () =>
    Promise.all(['/leads', '/followups', '/pipeline/summary'].map(get)).then(
      ([leads, followups, summary]) => setState({ leads, followups, summary }),
      (error) => setState((previous) => (previous.leads ? previous : { error })),
    )
  useEffect(() => {
    load()
  }, [])
  useEffect(() => {
    if (document.activeElement === document.body) document.getElementById(refocus.current)?.focus()
    refocus.current = null
  }, [state])
  const { reload: restat } = metrics
  useEffect(() => void (state.leads && restat()), [state.leads, restat])

  async function run(write, done) {
    if (busy.current) return false
    busy.current = true
    refocus.current = document.activeElement?.id
    setNotice(null)
    const failure = await write().then(
      () => null,
      (error) => ({ id: Date.now(), status: error.status, reason: reasonOf(error), error: messages[error.status] ?? 'Could not save that change. Try again.' }),
    )
    await load()
    setNotice(failure ?? (done && { id: Date.now(), text: done }))
    busy.current = false
    return !failure
  }

  const record = (lead, body) => run(() => post(address(lead, 'event'), { ...body, version: lead.version ?? 0 }))
  const edit = (lead, fields) => run(() => post('/leads', { id: lead.id, version: lead.version ?? 0, ...fields }))
  const defer = (lead, action, kind) => run(() => post(address(lead, 'followup'), { action, kind, version: lead.version ?? 0 }), deferred[action](lead))
  const withdraw = (lead, body) => run(() => post(address(lead, 'withdraw'), { ...body, version: lead.version ?? 0 }), 'Deleted the entry')
  const interview = (lead, body) => run(() => post(address(lead, 'interview'), { ...body, version: lead.version ?? 0 }))

  useCommands(
    {
      'role.open': ({ role }) => (state.leads ? setOpen(role.id) : false),
      'lead.triage': (seed) => setTriaging(seed),
      'lead.add': ({ url }) => setAdding({ url, description: '', page: '' }),
      'lead.note': ({ role, note }, { action }) => {
        const lead = state.leads?.find((item) => item.id === role.id)
        if (!state.leads) return false
        if (!lead) return
        setOpen(lead.id)
        record(lead, action === 'add_follow_up' ? { type: 'follow_up_sent', note: note ?? '' } : { type: 'note', note: action === 'add_note' ? note : `Interview: ${note}` })
      },
    },
    { leadId: open },
  )

  useEffect(() => {
    if (!notice?.undo) return
    const onKey = (event) => {
      if (event.key.toLowerCase() !== 'u' || event.metaKey || event.ctrlKey || event.altKey || event.repeat || event.target.closest('input, textarea, select, dialog')) return
      run(notice.undo, 'Undone')
    }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  }, [notice])

  function move(lead, stage) {
    if (stage === lead.stage) return
    if (stage === 'Closed') setClosedOpen(true)
    if (!direct(lead, stage)) return edit(lead, { stage })
    if (stage === 'Applied') return setApplying(lead.id)
    return record(lead, { type: eventOf[stage] })
  }

  if (state.loading)
    return (
      <>
        <h1 className="sr-only">Applications</h1>
        <Tile className="mt-1 mb-3">
          <div className="skeleton h-7 w-32" />
          <div className="skeleton mt-2 h-4 w-56" />
        </Tile>
        <Skeleton />
      </>
    )
  if (state.error)
    return (
      <Tile className="mx-auto mt-10 max-w-md animate-rise">
        <h1 className="sr-only">Applications</h1>
        <Failure
          what="applications"
          retry={() => {
            setState({ loading: true })
            load()
          }}
        />
      </Tile>
    )

  const { leads, followups, summary } = state
  const dueRows = new Map(followups.due.map((row) => [row.lead.id, row]))
  const dueIds = dueNow(followups, leads)
  const words = query.trim().toLowerCase()
  const filtered = Boolean(words || dueOnly)
  const shown = leads
    .filter((lead) => (!dueOnly || dueIds.has(lead.id)) && (!words || `${lead.company} ${lead.title}`.toLowerCase().includes(words)))
    .sort((a, b) => dueIds.has(b.id) - dueIds.has(a.id) || b.score - a.score)
  const find = (id) => leads.find((lead) => lead.id === id)
  const selected = picked.filter((id) => find(id)?.stage === 'Saved')
  const toggle = (id) => setPicked((ids) => (ids.includes(id) ? ids.filter((other) => other !== id) : [...ids, id]))

  const roles = selected.length === 1 ? 'role' : 'roles'
  function archive() {
    const batch = leads.filter((lead) => selected.includes(lead.id))
    setClosedOpen(true)
    run(async () => {
      for (const lead of batch) await post(address(lead, 'event'), { type: 'closed', version: lead.version ?? 0 })
    }, `Archived ${batch.length} saved ${roles} to Closed`).then((saved) => saved && setPicked([]))
  }
  const closedCollapsed = !closedOpen && !(filtered && shown.some((lead) => lead.stage === 'Closed'))
  const modal = find(open) || find(applying) || find(tailoring) || adding || triaging
  const tab = mobileStage ?? active.find((stage) => summary.stages[stage]) ?? 'Saved'
  const openRole = (lead) => (lead.link?.live ? (location.hash = `#role/${encodeURIComponent(lead.link.id)}`) : setOpen(lead.id))
  const goal = preferences.data?.extras?.includes('goal')
  const weekGoal = (preferences.data?.goal ?? 5) * 5
  const stats = metrics.data

  return (
    <>
      <Tile className="mt-1 mb-3 flex animate-rise flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h1 className="text-[24px] leading-tight font-black tracking-[-0.03em]">Applications</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="relative min-w-0 flex-1 basis-full sm:basis-56 lg:flex-none">
            <span className="sr-only">Search company or title</span>
            <svg className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-muted" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true">
              <circle cx="11" cy="11" r="7" />
              <path d="m20 20-3.5-3.5" />
            </svg>
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search company or title"
              className={`${input} rounded-[10px] py-2 pl-9`}
            />
          </label>
          <Button onClick={() => setDueOnly(!dueOnly)} aria-pressed={dueOnly} variant={dueOnly ? 'decide' : 'quiet'}>
            Due
            <span className={`rounded-chip px-1.5 text-meta tabular-nums ${dueOnly ? 'bg-white/20' : dueIds.size ? 'bg-urgent text-ink' : 'bg-pill text-muted'}`}>
              {dueIds.size}
            </span>
          </Button>
          <div className="flex w-full flex-wrap gap-2 sm:ml-auto sm:w-auto">
            <Button id="add-message" onClick={() => openPalette()} variant="quiet" className="flex-1">
              Add from recruiter message
            </Button>
            <Button id="add-role" onClick={() => setAdding({})}>
              Add role
            </Button>
          </div>
        </div>
      </Tile>

      <div className="sticky top-0 z-[1] -mx-4 mb-3 bg-page/90 px-4 py-1.5 backdrop-blur md:hidden">
        <Segmented
          label="Stage to show"
          value={tab}
          onChange={(stage) => {
            setMobileStage(stage)
            if (stage === 'Closed') setClosedOpen(true)
          }}
          options={stages.map((stage) => ({
            value: stage,
            label: (
              <>
                {stage}
                <span className="ml-1.5 text-meta tabular-nums opacity-70">{filtered ? shown.filter((lead) => lead.stage === stage).length : summary.stages[stage]}</span>
              </>
            ),
          }))}
        />
      </div>

      <div
        className={`grid items-start gap-3 md:grid-cols-3 xl:items-stretch ${
          closedCollapsed ? 'xl:grid-cols-[repeat(5,minmax(0,1fr))_auto]' : 'xl:grid-cols-6'
        }`}
      >
        {stages.map((stage) => {
          const cards = shown.filter((lead) => lead.stage === stage)
          const closed = stage === 'Closed'
          return (
            <Column
              key={stage}
              stage={stage}
              leads={cards}
              total={summary.stages[stage]}
              filtered={filtered}
              collapsed={closed && closedCollapsed}
              hidden={stage !== tab}
              onToggle={closed ? () => setClosedOpen(!closedOpen) : undefined}
              actions={
                stage === 'Offer' && cards.length > 0 ? (
                  <a href="#offers" className="rounded-full px-2 text-meta font-bold underline underline-offset-2">
                    Decide
                  </a>
                ) : stage === 'Saved' &&
                selected.length > 0 && (
                  <Confirm question={`Move ${selected.length} saved ${roles} to Closed?`} action="Archive" onConfirm={archive} className={`${quiet} whitespace-nowrap`}>
                    Archive {selected.length} selected
                  </Confirm>
                )
              }
              dragging={dragging}
              onDrop={(target) => {
                setDragging(null)
                move(dragging, target)
              }}
            >
              {cards.map((lead) => (
                <LeadCard
                  key={lead.id}
                  lead={lead}
                  due={dueRows.get(lead.id)}
                  later={followups.upcoming.find((row) => row.lead.id === lead.id && row.kind === 'planned')}
                  onOpen={openRole}
                  onDetails={setOpen}
                  onMove={move}
                  onDrag={setDragging}
                  {...(stage === 'Saved' && { picked: picked.includes(lead.id), onPick: toggle, onTailor: setTailoring })}
                />
              ))}
            </Column>
          )
        })}
      </div>

      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Tile>
          <Label as="h2">Reply rate</Label>
          <BigNumber value={stats ? percent(stats.rate) : '–'} size="md" className="mt-2" />
          <p className="mt-1 text-meta text-muted">{stats && `${stats.responses} of ${stats.applied}, all time`}</p>
        </Tile>
        <Tile>
          <Label as="h2">Median days to reply</Label>
          <BigNumber value={stats?.medianDaysToReply ?? '–'} size="md" className="mt-2" />
        </Tile>
        <Tile tone="progress">
          <Label as="h2">Applied this week</Label>
          <BigNumber value={summary.week.applied} unit={goal ? `/${weekGoal}` : undefined} size="md" className="mt-2" />
        </Tile>
      </div>
      <FollowUps
        className="mt-3"
        followups={{ data: followups, reload: load }}
        notify={(error) => setNotice({ id: Date.now(), error })}
        offer={(text, undo) => setNotice({ id: Date.now(), text, saved: true, undo })}
      />
      <Funnel metrics={metrics} onOpen={setOpen} open={statsOpen} onToggle={() => setStatsOpen(!statsOpen)} />

      {find(open) && (
        <LeadDrawer
          key={open}
          lead={find(open)}
          due={followups.due.find((row) => row.lead.id === open && !row.kind)}
          planned={followups.due.find((row) => row.lead.id === open && row.kind)}
          upcoming={followups.upcoming.find((row) => row.lead.id === open && !row.kind)}
          notice={!find(applying) && notice?.error}
          status={notice?.text}
          onClose={() => setOpen(null)}
          onMove={move}
          onRecord={record}
          onEdit={edit}
          onDefer={defer}
          onRound={interview}
          onWithdraw={withdraw}
          onRemove={(lead) => run(() => post('/leads', { id: lead.id, version: lead.version ?? 0, deleted: true }))}
          onUnlink={(lead) => run(() => post(address(lead, 'unlink'), { version: lead.version ?? 0 }))}
          onRelink={(lead) => run(() => post(address(lead, 'link'), { version: lead.version ?? 0 }))}
        />
      )}
      {find(tailoring) && (
        <Tailor
          key={tailoring}
          id={tailoring}
          status="Saved"
          onClose={() => setTailoring(null)}
          onRecord={(kind, { job: posting, ...options }) => {
            setTailoring(null)
            return run(() => verbs[kind].save(posting, options))
          }}
        />
      )}
      {find(applying) && (
        <AppliedPrompt
          lead={find(applying)}
          notice={notice}
          onClose={() => setApplying(null)}
          onSubmit={(at, resume) => run(() => verbs.apply.save(find(applying), { at, lead: find(applying), resume })).then((saved) => saved && setApplying(null))}
        />
      )}
      {adding && (
        <AddRole
          capture={adding}
          notice={notice?.error}
          onClose={() => setAdding(false)}
          canApply
          onSubmit={(fields, applied) =>
            run(async () => {
              const lead = await addRole(fields)
              if (applied) await verbs.apply.save(lead, { at: applied === today() ? undefined : applied, lead })
            }).then((saved) => saved && setAdding(false))
          }
        />
      )}
      {triaging && (
        <Triage
          seed={triaging === true ? null : triaging}
          leads={state.leads}
          onDone={({ lead, requestId, text }) =>
            load().then(() => {
              setTriaging(false)
              setNotice({ id: Date.now(), text, saved: true, undo: () => post(address(lead, 'undo'), { requestId, version: lead.version }) })
            })
          }
          onClose={() => setTriaging(false)}
          onSaved={(lead) =>
            load().then(() => {
              setTriaging(false)
              if (lead.stage !== 'Closed') return setOpen(lead.id)
              setClosedOpen(true)
              setNotice({ id: Date.now(), text: `Logged ${lead.company} as declined, with no follow-up` })
            })
          }
        />
      )}
      {!modal && notice && <Toasts toasts={[notice]} undoWindow={6000} onUndo={(toast) => run(toast.undo, 'Undone')} onClose={() => setNotice(null)} />}
    </>
  )
}

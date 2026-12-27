import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { post } from './api'
import { moment, unlogged, upcoming } from './Interviews'
import Menu from './Menu'
import { kinds } from './MessageStep'
import { input } from './Modal'
import { daysSince, rounds, short } from './stages'
import { copyText, Failure } from './ui'
import { Chip, Label, Tile } from './ui/bento'

const shown = 5
const ordinal = ['First', 'Second', 'Third']
export const shortDate = (iso, year) =>
  new Date(iso + 'T00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', ...(year && { year: 'numeric' }) })
const quiet = 'rounded-[8px] bg-page px-3 py-1.5 text-meta font-bold transition-colors hover:bg-pill disabled:opacity-50 pointer-coarse:min-h-11'

function template({ lead, reminder, applied }) {
  const role = `${lead.title ? `the ${lead.title} role` : 'the open role'} at ${lead.company}`
  return reminder === 1
    ? `Hi,\n\nI applied for ${role} on ${shortDate(applied, true)} and wanted to follow up. I’m still very interested, and I’d be glad to share anything that would help with the review.\n\nThank you for your time.`
    : `Hi,\n\nI’m following up once more on my application for ${role}, sent on ${shortDate(applied, true)}. I remain interested and would welcome a short conversation if the role is still open.\n\nThank you.`
}

function Note({ item }) {
  const [text, setText] = useState(() => template(item))
  const [status, setStatus] = useState('')
  const area = useRef(null)
  return (
    <div className="basis-full rounded-xl bg-page p-3">
      <textarea
        ref={area}
        autoFocus
        aria-label={`Follow-up note for ${item.lead.company}`}
        rows={6}
        value={text}
        onChange={(event) => setText(event.target.value)}
        className={`${input} resize-y bg-white leading-[1.5]`}
      />
      <div className="mt-2 flex flex-wrap items-center justify-end gap-x-3 gap-y-2">
        <span role="status" className="mr-auto text-[12px] text-muted">
          {status || 'Nothing is sent. Copy it into your email or message.'}
        </span>
        <button onClick={() => copyText(text, area.current).then(setStatus)} className="rounded-[8px] bg-white px-3 py-1.5 text-meta font-bold transition-colors hover:bg-pill pointer-coarse:min-h-11">
          Copy
        </button>
      </div>
    </div>
  )
}

const link = 'rounded-[8px] px-3 py-1.5 text-meta font-bold transition-colors pointer-coarse:min-h-11 inline-flex items-center'
const at = (lead) => `#applications?lead=${encodeURIComponent(lead.id)}`
const days = (iso) => Math.round((new Date(iso.slice(0, 10) + 'T00:00') - new Date(new Date().setHours(0, 0, 0, 0))) / 864e5)
const count = (number) => `${number} ${number === 1 ? 'day' : 'days'}`
const until = (iso) => (days(iso) < 0 ? `${count(-days(iso))} overdue` : days(iso) === 0 ? 'due today' : `by ${shortDate(iso)}`)

// what waits on the user, most pressing first: each move's order, whether it is due now, and how it reads
const pressing = ['interview', 'offer', 'assessment', 'reply', 'rejection']
const soon = 3
// the step triage.act sets for an assessment, whose date is a deadline and no day to follow up on
const assessment = 'Complete the assessment'
const near = (day) => Boolean(day) && days(day) <= soon
const senderOf = (item) => item.sender.replace(/\s*<.*/, '').replaceAll('"', '') || item.sender.replace(/[<>]/g, '')

function moves({ due = [], upcoming: later = [] } = {}, leads, mail) {
  const offers = (leads ?? []).filter((lead) => lead.stage === 'Offer')
  const tests = later.filter((item) => item.kind === 'planned' && item.lead.next === assessment && near(item.due))
  return [
    ...upcoming(leads)
      .filter(({ round }) => days(round.at) <= 7)
      .map(({ lead, round }) => ({ key: round.id, order: days(round.at) <= 1 ? 0 : 4, day: round.at, now: days(round.at) === 0, kind: 'interview', lead, round })),
    ...[...due, ...tests]
      .filter((item) => !(item.kind === 'planned' && offers.some((lead) => lead.id === item.lead.id)))
      .map((item) => ({
        key: `${item.lead.id}-${item.kind}-${item.person?.id}`,
        order: item.lead.next === assessment && item.kind === 'planned' && !item.reply ? 0 : item.reply ? 1 : item.kind === 'planned' ? 3 : 6,
        day: item.due,
        now: days(item.due) <= 0,
        kind: 'due',
        lead: item.lead,
        item,
      })),
    ...offers.map((lead) => ({ key: `${lead.id}-offer`, order: near(lead.due) ? 0 : 2, day: lead.due || '9999', now: Boolean(lead.due) && days(lead.due) <= 0, kind: 'offer', lead })),
    ...mail.map((item) => ({ key: `mail-${item.id}`, order: pressing.includes(item.kind) ? 1.5 : item.kind ? 5.5 : 2.5, day: item.received, now: false, kind: 'mail', item })),
    ...unlogged(leads).map(({ lead, round }) => ({ key: `${round.id}-log`, order: 5, day: round.at, now: false, kind: 'log', lead, round })),
  ].sort((a, b) => a.order - b.order || a.day.localeCompare(b.day))
}

const plain = (name) => (name ?? '').toLowerCase().replace(/[^\p{L}\p{N}]/gu, '')

// one row per company, its most pressing move, with how many more wait behind it; they follow it once the company is opened
function grouped(list, opened) {
  const rows = new Map()
  for (const move of list) {
    const company = plain(move.lead?.company ?? move.item.company) || move.key
    if (rows.has(company)) rows.get(company).push({ ...move, behind: true })
    else rows.set(company, [{ ...move, company }])
  }
  return [...rows].flatMap(([company, [first, ...rest]]) => [{ ...first, waiting: rest.length }, ...(opened.includes(company) ? rest : [])])
}

// the applications with something due today or earlier, which Today and Applications both count
export const dueNow = (followups, leads) => {
  const known = new Set((leads ?? []).map((lead) => lead.id))
  return new Set(moves(followups, leads, []).filter((move) => move.now && known.has(move.lead.id)).map((move) => move.lead.id))
}

// a row acted on stays where it was, without its buttons, until the pointer leaves the list, so a second click finds nothing to
// press; when rows do move, clicks are dropped for a moment
const settling = 700
const resting = 6000

const cross = 'flex size-7 items-center justify-center rounded-full text-muted transition-colors hover:bg-page hover:text-ink disabled:opacity-50 pointer-coarse:size-11'

function Cross() {
  return (
    <svg width="10" height="10" viewBox="0 0 12 12" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
      <path d="m2 2 8 8m0-8-8 8" />
    </svg>
  )
}

function Move({ id, dot, href, onOpen, title, note, more, children, below }) {
  const name = 'block max-w-full truncate text-left font-bold hover:underline'
  return (
    <li data-move={id} className={`flex min-h-14 flex-wrap items-center gap-x-3 gap-y-1.5 px-2 py-2 ${more ? '' : 'pl-7'}`}>
      <i aria-hidden="true" className={`size-2.5 flex-none rounded-full ${dot}`} />
      <span className="min-w-0 flex-1 basis-32">
        {onOpen ? (
          <button type="button" onClick={onOpen} className={name}>
            {title}
          </button>
        ) : (
          <a href={href} className={name}>
            {title}
          </a>
        )}
        <span className="flex gap-1.5 text-meta text-muted">
          <span className="line-clamp-2 sm:line-clamp-1">{note}</span>
          {more?.count > 0 && (
            <button type="button" onClick={more.toggle} aria-expanded={more.open} className="tap flex-none font-semibold text-ink underline decoration-pill underline-offset-2 hover:decoration-ink">
              {more.open ? 'Show less' : `+${more.count} more`}
            </button>
          )}
        </span>
      </span>
      <span className="flex flex-wrap items-center gap-1.5">{children}</span>
      {below}
    </li>
  )
}

export default function FollowUps({ followups, leads, mail, className = '', notify, offer, onChange, onMail }) {
  const [busy, setBusy] = useState({})
  const [noted, setNoted] = useState(null)
  const [all, setAll] = useState(false)
  const [held, setHeld] = useState(null)
  const [opened, setOpened] = useState([])
  const area = useRef(null)
  const over = useRef(false)
  const moved = useRef(0)
  const found = grouped(moves(followups.data, leads, mail?.data?.mail ?? []), opened)
  const fresh = new Map(found.map((move) => [move.key, move]))
  const list = held
    ? held.keys.map((key) => ({ ...(key in held.done || !fresh.has(key) ? { key, kind: 'done' } : fresh.get(key)), behind: held.behind.includes(key) }))
    : found
  const companies = list.filter((move) => !move.behind).length
  let seen = 0
  const visible = list.filter((move) => (seen += !move.behind) <= shown || all)
  const now = dueNow(followups.data, leads).size
  const order = visible.map((move) => move.key).join()
  useLayoutEffect(() => void (moved.current = performance.now()), [order])
  useEffect(() => {
    if (!held) return
    const timer = setTimeout(() => !over.current && setHeld(null), resting)
    return () => clearTimeout(timer)
  }, [held])

  // the row stays in place, as tall as it was
  function hold(key, text) {
    const height = area.current?.querySelector(`[data-move="${CSS.escape(key)}"]`)?.offsetHeight
    setHeld((state) => ({
      keys: state?.keys ?? list.map((move) => move.key),
      behind: state?.behind ?? list.filter((move) => move.behind).map((move) => move.key),
      done: { ...state?.done, [key]: { text, height } },
    }))
  }
  function toggle(company) {
    setHeld(null)
    setOpened(opened.includes(company) ? opened.filter((other) => other !== company) : [...opened, company])
  }
  const release = (key) => setHeld((state) => state && { ...state, done: Object.fromEntries(Object.entries(state.done).filter(([other]) => other !== key)) })

  // every action of the list ends the same way: the row rests, and the message has Undo, which U runs too
  function carry(key, id, run, revert, text, failure) {
    setBusy((all) => ({ ...all, [id]: true }))
    run()
      .then(
        (result) => {
          hold(key, text)
          offer(text, () =>
            revert(result).then(() => {
              release(key)
              return refresh()
            }),
          )
          return refresh()
        },
        () => notify(failure),
      )
      .finally(() => setBusy(({ [id]: _, ...rest }) => rest))
  }
  function refresh() {
    mail?.reload()
    followups.reload()
    onChange?.()
  }

  function send({ lead, person, version }, key, route, body, failure, done) {
    const people = `/people/outcome/${encodeURIComponent(lead.id)}`
    const own = `/leads/${encodeURIComponent(lead.id)}`
    const requestId = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
    carry(
      key,
      lead.id,
      () => (person ? post(people, { ...body, contact: person.id, version }) : post(`${own}/${route}`, { ...body, requestId })),
      (saved) => (person ? post(people, { action: 'undo', contact: person.id, version: version + 1 }) : post(`${own}/undo`, { requestId, version: saved.version })),
      `${done} ${lead.company}`,
      `Couldn’t ${failure} ${lead.company}.`,
    )
  }

  function due(item, key, more) {
    const planned = item.kind === 'planned'
    const referral = item.kind === 'referral'
    const reminder = !planned && !referral
    const late = until(item.due)
    const deadline = planned && !item.reply && item.lead.next === assessment
    const snooze = () => send(item, key, 'followup', referral ? { action: 'snooze' } : { action: 'snooze', kind: item.kind }, 'snooze', 'Snoozed for 3 days:')
    return (
      <Move
        key={key}
        id={key}
        more={more}
        dot={item.reply || referral ? 'bg-people' : item.daysOverdue ? 'bg-urgent' : 'bg-ink'}
        href={at(item.lead)}
        title={referral ? `${item.person.name} · ${item.lead.company}` : item.lead.company}
        note={
          referral ? (
            <>
              {ordinal[item.reminder - 1]} referral follow-up, {late} ·{' '}
              <a href={`#people?job=${encodeURIComponent(item.lead.id)}`} className="underline decoration-pill underline-offset-2 hover:text-ink">
                {item.lead.title || 'the role'}
              </a>
            </>
          ) : planned ? (
            `${item.held ? `Follow up on the ${shortDate(item.held)} interview` : item.lead.next || (item.reply ? 'Reply to the recruiter' : 'Follow up')} · ${late}`
          ) : (
            `${ordinal[item.reminder - 1]} follow-up, ${late} · applied ${shortDate(item.applied)}`
          )
        }
        below={noted === key && <Note item={item} />}
      >
        <button
          disabled={busy[item.lead.id]}
          onClick={() =>
            referral
              ? send(item, key, null, { action: 'followed' }, 'mark the follow-up sent to', 'Marked the referral follow-up sent for')
              : planned
                ? send(item, key, 'followup', { action: 'done', kind: 'planned' }, 'mark done', 'Marked done:')
                : send(item, key, 'event', { type: 'follow_up_sent' }, 'mark the follow-up sent for', 'Marked followed up:')
          }
          className="rounded-[8px] bg-decide px-3 py-1.5 text-meta font-bold text-page transition-colors hover:bg-decide/85 disabled:opacity-50 pointer-coarse:min-h-11"
        >
          {planned ? 'Done' : reminder ? 'Mark followed up' : 'Mark sent'}
        </button>
        {reminder ? (
          <Menu
            label={`Options for the ${item.lead.company} follow-up`}
            items={[
              { text: noted === key ? 'Hide the follow-up note' : 'Follow-up note', onSelect: () => setNoted(noted === key ? null : key) },
              { text: 'Snooze 3 days', disabled: busy[item.lead.id], onSelect: snooze },
              {
                text: 'Mark ghosted',
                disabled: busy[item.lead.id],
                onSelect: () => send(item, key, 'event', { type: 'ghosted', note: `No reply ${daysSince(item.applied)} days after applying` }, 'mark ghosted', 'Moved to Closed as ghosted:'),
              },
              { text: 'Dismiss', disabled: busy[item.lead.id], onSelect: () => send(item, key, 'followup', { action: 'dismiss' }, 'dismiss the reminder for', 'Dismissed the reminder for') },
            ]}
          />
        ) : (
          !deadline && (
            <button disabled={busy[item.lead.id]} onClick={snooze} aria-label={`Snooze ${item.lead.company} for 3 days`} title="3 days" className={quiet}>
              Snooze
            </button>
          )
        )}
      </Move>
    )
  }

  const dismiss = (item, key) =>
    carry(
      key,
      item.id,
      () => post('/gmail/dismiss', { id: item.id }),
      () => post('/gmail/restore', { id: item.id }),
      `Dismissed the email from ${senderOf(item)}`,
      'Couldn’t dismiss that email.',
    )

  const rows = {
    mail: ({ key, item, more }) => (
      <Move
        key={key}
        id={key}
        more={more}
        dot="bg-people"
        onOpen={() => onMail(item)}
        title={`${item.company || senderOf(item)} · ${kinds[item.kind] ?? 'Not sure what this is'}`}
        note={[short(item.received), item.subject || item.title].filter(Boolean).join(' · ')}
      >
        <button onClick={() => onMail(item)} aria-label={`Review the email from ${senderOf(item)}`} className={`${link} bg-decide text-page hover:bg-decide/85`}>
          Review
        </button>
        <button disabled={busy[item.id]} onClick={() => dismiss(item, key)} aria-label={`Dismiss the email from ${senderOf(item)}`} title="Dismiss" className={cross}>
          <Cross />
        </button>
      </Move>
    ),
    interview: ({ key, lead, round, more }) => (
      <Move key={key} id={key} more={more} dot="bg-warm" href={at(lead)} title={`${lead.company} · ${rounds[round.kind]}`} note={[moment(round.at), ...round.interviewers].join(' · ')}>
        <a href={`#prep?job=${encodeURIComponent(lead.id)}`} aria-label={`Prep for the ${lead.company} ${rounds[round.kind].toLowerCase()} round`} className={`${link} bg-warm hover:brightness-95`}>
          Prep
        </a>
      </Move>
    ),
    offer: ({ key, lead, more }) => (
      <Move key={key} id={key} more={more} dot="bg-decide" href={at(lead)} title={`${lead.company} · Offer`} note={[lead.title, lead.due && `answer ${until(lead.due)}`].filter(Boolean).join(' · ')}>
        <a href="#offers" aria-label={`Decide on the ${lead.company} offer`} className={`${link} bg-decide text-page hover:bg-decide/85`}>
          Decide
        </a>
      </Move>
    ),
    log: ({ key, lead, round, more }) => (
      <Move key={key} id={key} more={more} dot="bg-warm" href={at(lead)} title={`${lead.company} · ${rounds[round.kind]}`} note={`Held ${shortDate(round.at.slice(0, 10))}`}>
        <a href={at(lead)} aria-label={`Log how the ${lead.company} ${rounds[round.kind].toLowerCase()} round went`} className={`${link} bg-page hover:bg-pill`}>
          Log how it went
        </a>
      </Move>
    ),
    due: ({ key, item, more }) => due(item, key, more),
    done: ({ key }) => (
      <li key={key} data-rest className="flex min-h-14 items-center px-2 py-2 text-muted" style={{ minHeight: held.done[key]?.height }}>
        {held.done[key]?.text}
      </li>
    ),
  }

  const ended = mail?.data?.ended
  if (!list.length && !followups.error && !ended) return null
  return (
    <Tile className={`flex flex-col ${className}`}>
      <div className="flex items-baseline justify-between gap-3">
        <Label as="h2">Your move</Label>
        {now > 0 && <Chip tone="urgent">{now} due</Chip>}
      </div>
      {followups.error && <Failure what="follow-ups" retry={followups.retry} />}
      {ended && (
        <p className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-page px-3 py-2 font-medium">
          Gmail is disconnected
          <a href="#settings/email" className="font-bold underline underline-offset-2">
            Reconnect
          </a>
        </p>
      )}
      <ol
        ref={area}
        onPointerEnter={(event) => (over.current = event.pointerType === 'mouse')}
        onPointerLeave={(event) => event.pointerType === 'mouse' && ((over.current = false), setHeld(null))}
        onClickCapture={(event) => {
          if (!event.detail || performance.now() - moved.current > settling) return
          event.preventDefault()
          event.stopPropagation()
        }}
        className="-mx-2 mt-2 divide-y divide-line"
      >
        {visible.map((move) =>
          rows[move.kind]({ ...move, more: !move.behind && { count: move.waiting, open: opened.includes(move.company), toggle: () => toggle(move.company) } }),
        )}
      </ol>
      {companies > shown && (
        <button onClick={() => setAll(!all)} className="mt-1 self-start rounded-[8px] py-1.5 text-meta font-bold text-muted hover:text-ink pointer-coarse:min-h-11">
          {all ? 'Show less' : `${companies - shown} more`}
        </button>
      )}
    </Tile>
  )
}

import { useRef, useState } from 'react'
import { post } from './api'
import { moment, unlogged, upcoming } from './Interviews'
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
const senderOf = (item) => item.sender.replace(/\s*<.*/, '').replaceAll('"', '') || item.sender.replace(/[<>]/g, '')

function moves(due, leads, mail) {
  const offers = (leads ?? []).filter((lead) => lead.stage === 'Offer')
  return [
    ...upcoming(leads)
      .filter(({ round }) => days(round.at) <= 7)
      .map(({ lead, round }) => ({ key: round.id, order: days(round.at) <= 1 ? 0 : 4, day: round.at, now: days(round.at) === 0, kind: 'interview', lead, round })),
    ...due
      .filter((item) => !(item.kind === 'planned' && offers.some((lead) => lead.id === item.lead.id)))
      .map((item) => ({ key: `${item.lead.id}-${item.kind}-${item.person?.id}`, order: item.reply ? 1 : item.kind === 'planned' ? 3 : 6, day: item.due, now: true, kind: 'due', lead: item.lead, item })),
    ...offers.map((lead) => ({ key: `${lead.id}-offer`, order: 2, day: lead.due || '9999', now: Boolean(lead.due) && days(lead.due) <= 0, kind: 'offer', lead })),
    ...mail.map((item) => ({ key: `mail-${item.id}`, order: pressing.includes(item.kind) ? 1.5 : 5.5, day: item.received, now: false, kind: 'mail', item })),
    ...unlogged(leads).map(({ lead, round }) => ({ key: `${round.id}-log`, order: 5, day: round.at, now: false, kind: 'log', lead, round })),
  ].sort((a, b) => a.order - b.order || a.day.localeCompare(b.day))
}

const cross = 'flex size-7 items-center justify-center rounded-full text-muted transition-colors hover:bg-page hover:text-ink disabled:opacity-50 pointer-coarse:size-11'

function Cross() {
  return (
    <svg width="10" height="10" viewBox="0 0 12 12" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
      <path d="m2 2 8 8m0-8-8 8" />
    </svg>
  )
}

function Move({ dot, href, onOpen, title, note, children, below }) {
  const name = 'block max-w-full truncate text-left font-bold hover:underline'
  return (
    <li className="flex min-h-14 flex-wrap items-center gap-x-3 gap-y-1.5 px-2 py-2">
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
        <span className="block truncate text-meta text-muted">{note}</span>
      </span>
      <span className="flex flex-wrap items-center gap-1.5">{children}</span>
      {below}
    </li>
  )
}

export default function FollowUps({ followups, leads, mail, title = 'Follow up', className = '', notify, onChange, onMail }) {
  const [busy, setBusy] = useState({})
  const [noted, setNoted] = useState(null)
  const [all, setAll] = useState(false)
  const list = moves(followups.data?.due ?? [], leads, mail?.data?.mail ?? [])
  const now = list.filter((move) => move.now).length

  function send({ lead, person, version }, route, body, failure, done) {
    setBusy((all) => ({ ...all, [lead.id]: true }))
    post(person ? `/people/outcome/${encodeURIComponent(lead.id)}` : `/leads/${encodeURIComponent(lead.id)}/${route}`, person ? { ...body, contact: person.id, version } : body)
      .then(() => (followups.reload(), onChange?.(`${done} ${lead.company}`)), () => notify(`Couldn’t ${failure} ${lead.company}.`))
      .finally(() => setBusy(({ [lead.id]: _, ...rest }) => rest))
  }

  function due(item, key) {
    const planned = item.kind === 'planned'
    const referral = item.kind === 'referral'
    const reminder = !planned && !referral
    const late = until(item.due)
    return (
      <Move
        key={key}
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
            `${item.lead.next || (item.reply ? 'Reply to the recruiter' : 'Follow up')} · ${late}`
          ) : (
            `${ordinal[item.reminder - 1]} follow-up, ${late} · applied ${shortDate(item.applied)}`
          )
        }
        below={noted === key && <Note item={item} />}
      >
        {reminder && (
          <button onClick={() => setNoted(noted === key ? null : key)} aria-expanded={noted === key} className={quiet}>
            Follow-up note
          </button>
        )}
        <button
          disabled={busy[item.lead.id]}
          onClick={() =>
            referral
              ? send(item, null, { action: 'followed' }, 'mark the follow-up sent to', 'Marked the referral follow-up sent for')
              : planned
                ? send(item, 'followup', { action: 'done', kind: 'planned' }, 'mark done', 'Marked done:')
                : send(item, 'event', { type: 'follow_up_sent' }, 'mark the follow-up sent for', 'Marked followed up:')
          }
          className="rounded-[8px] bg-decide px-3 py-1.5 text-meta font-bold text-page transition-colors hover:bg-decide/85 disabled:opacity-50 pointer-coarse:min-h-11"
        >
          {planned ? 'Done' : reminder ? 'Mark followed up' : 'Mark sent'}
        </button>
        <button
          disabled={busy[item.lead.id]}
          onClick={() => send(item, 'followup', referral ? { action: 'snooze' } : { action: 'snooze', kind: item.kind }, 'snooze', 'Snoozed for 3 days:')}
          className={quiet}
        >
          Snooze 3 days
        </button>
        {reminder && (
          <button
            disabled={busy[item.lead.id]}
            onClick={() => send(item, 'event', { type: 'ghosted', note: `No reply ${daysSince(item.applied)} days after applying` }, 'mark ghosted', 'Moved to Closed as ghosted:')}
            className={quiet}
          >
            Mark ghosted
          </button>
        )}
        {reminder && (
          <button
            disabled={busy[item.lead.id]}
            onClick={() => send(item, 'followup', { action: 'dismiss' }, 'dismiss the reminder for', 'Dismissed the reminder for')}
            aria-label={`Dismiss the reminder for ${item.lead.company}`}
            title="Dismiss"
            className={cross}
          >
            <Cross />
          </button>
        )}
      </Move>
    )
  }

  function dismiss(item) {
    setBusy((all) => ({ ...all, [item.id]: true }))
    post('/gmail/dismiss', { id: item.id })
      .then(mail.reload, () => notify('Couldn’t dismiss that email.'))
      .finally(() => setBusy(({ [item.id]: _, ...rest }) => rest))
  }

  const rows = {
    mail: ({ key, item }) => (
      <Move
        key={key}
        dot="bg-people"
        onOpen={() => onMail(item)}
        title={`${item.company || senderOf(item)} · ${kinds[item.kind] ?? 'Not sure what this is'}`}
        note={[short(item.received), item.subject || item.title].filter(Boolean).join(' · ')}
      >
        <button onClick={() => onMail(item)} aria-label={`Review the email from ${senderOf(item)}`} className={`${link} bg-decide text-page hover:bg-decide/85`}>
          Review
        </button>
        <button disabled={busy[item.id]} onClick={() => dismiss(item)} aria-label={`Dismiss the email from ${senderOf(item)}`} title="Dismiss" className={cross}>
          <Cross />
        </button>
      </Move>
    ),
    interview: ({ key, lead, round }) => (
      <Move key={key} dot="bg-warm" href={at(lead)} title={`${lead.company} · ${rounds[round.kind]}`} note={[moment(round.at), ...round.interviewers].join(' · ')}>
        <a href={`#prep?job=${encodeURIComponent(lead.id)}`} aria-label={`Prep for the ${lead.company} ${rounds[round.kind].toLowerCase()} round`} className={`${link} bg-warm hover:brightness-95`}>
          Prep
        </a>
      </Move>
    ),
    offer: ({ key, lead }) => (
      <Move key={key} dot="bg-decide" href={at(lead)} title={`${lead.company} · Offer`} note={[lead.title, lead.due && `answer ${until(lead.due)}`].filter(Boolean).join(' · ')}>
        <a href={at(lead)} aria-label={`Open the ${lead.company} offer`} className={`${link} bg-decide text-page hover:bg-decide/85`}>
          Decide
        </a>
      </Move>
    ),
    log: ({ key, lead, round }) => (
      <Move key={key} dot="bg-warm" href={at(lead)} title={`${lead.company} · ${rounds[round.kind]}`} note={`Held ${shortDate(round.at.slice(0, 10))}`}>
        <a href={at(lead)} aria-label={`Log how the ${lead.company} ${rounds[round.kind].toLowerCase()} round went`} className={`${link} bg-page hover:bg-pill`}>
          Log how it went
        </a>
      </Move>
    ),
    due: ({ key, item }) => due(item, key),
  }

  const ended = mail?.data?.ended
  if (!list.length && !followups.error && !ended) return null
  return (
    <Tile className={`flex flex-col ${className}`}>
      <div className="flex items-baseline justify-between gap-3">
        <Label as="h2">{title}</Label>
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
      <ol className="-mx-2 mt-2 divide-y divide-line">{(all ? list : list.slice(0, shown)).map((move) => rows[move.kind](move))}</ol>
      {list.length > shown && (
        <button onClick={() => setAll(!all)} className="mt-1 self-start rounded-[8px] py-1.5 text-meta font-bold text-muted hover:text-ink pointer-coarse:min-h-11">
          {all ? 'Show less' : `${list.length - shown} more`}
        </button>
      )}
    </Tile>
  )
}

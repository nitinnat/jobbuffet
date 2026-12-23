import { useRef, useState } from 'react'
import { post } from './api'
import { moment } from './Interviews'
import { input } from './Modal'
import { daysSince, rounds } from './stages'
import { copyText, Failure } from './ui'
import { Button, Chip, Label, Tile } from './ui/bento'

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

function Body({ resource, what, children }) {
  return resource.loading ? (
    <div aria-busy="true" aria-label={`Loading ${what}`} className="mt-3">
      {[0, 1, 2].map((line) => (
        <div key={line} className="skeleton mb-2 h-[30px]" />
      ))}
    </div>
  ) : resource.error ? (
    <Failure what={what} retry={resource.retry} />
  ) : (
    children
  )
}

export default function FollowUps({ followups, interviews = [], title = 'Follow up', className = '', notify, onChange, hideEmpty }) {
  const [busy, setBusy] = useState({})
  const [noted, setNoted] = useState(null)
  const due = followups.data?.due ?? []
  const next = followups.data?.upcoming[0]
  const count = due.length + interviews.length

  function send({ lead, person, version }, route, body, failure, done) {
    setBusy((all) => ({ ...all, [lead.id]: true }))
    post(person ? `/people/outcome/${encodeURIComponent(lead.id)}` : `/leads/${encodeURIComponent(lead.id)}/${route}`, person ? { ...body, contact: person.id, version } : body)
      .then(() => (followups.reload(), onChange?.(`${done} ${lead.company}`)), () => notify(`Couldn’t ${failure} ${lead.company}.`))
      .finally(() => setBusy(({ [lead.id]: _, ...rest }) => rest))
  }

  if (hideEmpty && !due.length) return null
  return (
    <Tile className={`flex flex-col ${className}`}>
      <div className="flex items-baseline justify-between gap-3">
        <Label as="h2">{title}</Label>
        {count > 0 && <Chip tone="urgent">{count} due</Chip>}
      </div>
      <Body resource={followups} what="follow-ups">
        {count ? (
          <ol className="-mx-2 mt-2 flex-1 divide-y divide-line lg:max-h-[360px] lg:overflow-y-auto">
            {interviews.map(({ lead, round }) => (
              <li key={round.id} className="flex min-h-14 items-center gap-3 px-2 py-2">
                <i aria-hidden="true" className="size-2.5 flex-none rounded-full bg-urgent" />
                <span className="min-w-0 flex-1">
                  <b className="block truncate font-bold">
                    {lead.company} · {rounds[round.kind]}
                  </b>
                  <span className="block truncate text-meta text-muted">
                    Interview {moment(round.at)}
                    {round.interviewers.length > 0 && ` · ${round.interviewers.join(', ')}`}
                  </span>
                </span>
                <Button as="a" variant="interview" href={`#prep?job=${encodeURIComponent(lead.id)}`} aria-label={`Prep for the ${lead.company} ${rounds[round.kind].toLowerCase()} round`}>
                  Prep
                </Button>
              </li>
            ))}
            {due.map((item) => {
              const planned = item.kind === 'planned'
              const referral = item.kind === 'referral'
              const late = item.daysOverdue ? `${item.daysOverdue} ${item.daysOverdue === 1 ? 'day' : 'days'} overdue` : 'due today'
              const key = `${item.lead.id}-${item.kind}-${item.person?.id}`
              const reminder = !planned && !referral
              return (
                <li key={key} className="flex min-h-14 flex-wrap items-center gap-x-3 gap-y-1.5 px-2 py-2">
                  <i aria-hidden="true" className={`size-2.5 flex-none rounded-full ${item.reply || referral ? 'bg-people' : 'bg-ink'}`} />
                  <span className="min-w-0 flex-1 basis-32">
                    <b className="block truncate font-bold">{referral ? `${item.person.name} · ${item.lead.company}` : item.lead.company}</b>
                    <span className="block truncate text-meta text-muted">
                      {referral ? (
                        <>
                          {ordinal[item.reminder - 1]} referral follow-up, {late} ·{' '}
                          <a href={`#people?job=${encodeURIComponent(item.lead.id)}`} className="underline decoration-pill underline-offset-2 hover:text-ink">
                            {item.lead.title || 'the role'}
                          </a>
                        </>
                      ) : planned
                        ? `${item.lead.next || (item.reply ? 'Reply to the recruiter' : 'Follow up')} · ${late}`
                        : `${ordinal[item.reminder - 1]} follow-up, ${late} · applied ${shortDate(item.applied)}`}
                    </span>
                  </span>
                  <span className="flex flex-wrap items-center gap-1.5">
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
                        className="flex size-7 items-center justify-center rounded-full text-muted transition-colors hover:bg-page hover:text-ink disabled:opacity-50 pointer-coarse:size-11"
                      >
                        <svg width="10" height="10" viewBox="0 0 12 12" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
                          <path d="m2 2 8 8m0-8-8 8" />
                        </svg>
                      </button>
                    )}
                  </span>
                  {noted === key && <Note item={item} />}
                </li>
              )
            })}
          </ol>
        ) : (
          <p className="flex flex-col pt-3 text-muted">
            <span className="font-bold text-ink">Nothing due</span>
            {next
              ? `Next follow-up: ${next.lead.company}, ${shortDate(next.snoozedUntil > next.due ? next.snoozedUntil : next.due)}`
              : `Reminders appear ${followups.data?.intervals.join(' and ')} days after you apply, and on follow-up dates you set. Interviews you log show here too.`}
          </p>
        )}
      </Body>
    </Tile>
  )
}

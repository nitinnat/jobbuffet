import { useRef, useState } from 'react'
import { useSponsored } from './api'
import Confirm from './Confirm'
import { RoundLog } from './Interviews'
import Menu from './Menu'
import Modal, { Close, Notice, input, primary, quiet } from './Modal'
import { Initial, copyText, heading, link } from './ui'
import { dayOf, labels, short, stages, tiers, today } from './stages'
import { useDraft } from './useUnsaved'

const dots = {
  applied: 'bg-ink',
  interview: 'bg-ink',
  offer: 'bg-lime',
  follow_up_sent: 'warm-gradient',
  recruiter_reply: 'warm-gradient',
  inbound: 'warm-gradient',
}
const ordinal = ['1st', '2nd', '3rd']
// a menu on a grey panel
const bare = 'text-muted hover:bg-pill hover:text-ink'

export function Due({ row, brief }) {
  const late = row.daysOverdue && `${row.daysOverdue}d overdue`
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-orange-50 px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap text-orange-800 ring-1 ring-orange-200">
      <i className="warm-gradient size-1.5 rounded-full" />
      {brief ? late || 'Due today' : late ? `Follow-up ${late}` : 'Follow-up due'}
    </span>
  )
}

export function Score({ lead }) {
  return (
    <span className="relative z-[1] flex-none rounded-md bg-page px-1.5 py-0.5 text-[12px] font-semibold tabular-nums" title="Match score">
      <span className="sr-only">Match score </span>
      {lead.score}
    </span>
  )
}

function Section({ title, children }) {
  return (
    <section className="rounded-[16px] bg-white p-4 shadow-card">
      {title && <h3 className={`mb-3 ${heading}`}>{title}</h3>}
      {children}
    </section>
  )
}

function Clamp({ text, className }) {
  const [open, setOpen] = useState(false)
  const long = text.length > 360 || text.split('\n').length > 6
  return (
    <>
      <p className={`break-words whitespace-pre-wrap ${className} ${long && !open ? 'line-clamp-6' : ''}`}>{text}</p>
      {long && (
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className={`mt-1 text-[12px] ${link}`}>
          {open ? 'Show less' : 'Show more'}
        </button>
      )}
    </>
  )
}

// what goes with an entry when it is deleted, asked before anything is
const loses = (lead, event) => {
  if (event.type === 'applied' && lead.sent?.some((record) => record.request === event.request)) return 'and the résumé you sent'
  if (event.type === 'interview' && lead.interviews?.some((round) => event.request === `round-${round.id}`)) return 'and its interview'
  return ''
}

export function Timeline({ lead, listed, onWithdraw }) {
  const events = lead.events ?? []
  const rows = events
    .map((event, recorded) => ({ ...event, recorded, day: event.at ? dayOf(event.at) : '' }))
    .sort((a, b) => b.day.localeCompare(a.day) || b.recorded - a.recorded)
  return (
    <ol aria-label="Event timeline" className="ml-1 border-l border-line">
      {rows.map((event) => (
        <li key={event.recorded} className="relative pb-4 pl-5 last:pb-0">
          <i className={`absolute top-[5px] -left-[4.5px] size-2 rounded-full ring-4 ring-white ${dots[event.type] ?? 'bg-[#c5c9d1]'}`} />
          <div className="flex items-baseline justify-between gap-3">
            <b className="font-semibold">
              {labels[event.type]}
              {event.stage && event.stage !== labels[event.type] && <span className="font-normal text-muted"> · moved to {event.stage}</span>}
            </b>
            <span className="flex flex-none items-center gap-1">
              <time dateTime={event.at ?? undefined} className="text-[12px] text-muted tabular-nums">
                {event.at ? short(event.at) : 'Earlier'}
              </time>
              {events.length > 1 && !(event.recorded === 0 && event.type === 'saved') && (
                <Menu
                  label={`Options for the ${labels[event.type].toLowerCase()} entry${event.at ? ` of ${short(event.at)}` : ''}`}
                  items={[
                    {
                      text: 'Delete',
                      danger: true,
                      confirm: `Delete this entry${loses(lead, event) && ` ${loses(lead, event)}`}?`,
                      onSelect: () => onWithdraw(lead, { entry: event.recorded, type: event.type, ...(loses(lead, event).includes('résumé') && { resume: true }) }),
                    },
                  ]}
                />
              )}
            </span>
          </div>
          {event.note && <Clamp text={event.note} className="mt-0.5 text-[12.5px] text-muted" />}
          {event.resumePdf && !listed && (
            <a href={`/applications/${event.resumePdf}`} target="_blank" rel="noopener" className={`mt-1 inline-block text-[12.5px] ${link}`}>
              Résumé you sent
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          )}
        </li>
      ))}
    </ol>
  )
}

export function EventForm({ lead, onRecord }) {
  const [type, setType] = useState('note')
  const [at, setAt] = useState(today)
  const note = useDraft(`lead:${lead.id}:event`, '')
  return (
    <form
      className="mb-5"
      onSubmit={(event) => {
        event.preventDefault()
        onRecord(lead, { type, at: at === today() ? undefined : at, note: note.value }).then((saved) => saved && note.discard())
      }}
    >
      <div className="grid grid-cols-[1fr_auto] gap-2">
        <select aria-label="Event type" value={type} onChange={(event) => setType(event.target.value)} className={input}>
          {Object.entries(labels)
            .filter(([kind]) => kind !== 'saved')
            .map(([kind, text]) => (
              <option key={kind} value={kind}>
                {text}
              </option>
            ))}
        </select>
        <input type="date" required aria-label="Event date" max={today()} value={at} onChange={(event) => setAt(event.target.value)} className={`${input} w-[136px]`} />
        <input
          aria-label="Note"
          required={type === 'note'}
          maxLength={8000}
          value={note.value}
          onChange={(event) => note.set(event.target.value)}
          placeholder={type === 'note' ? 'What happened?' : 'Note (optional)'}
          className={`${input} col-span-2`}
        />
      </div>
      <button className={`mt-2.5 w-full ${primary}`}>{type === 'note' ? 'Add note' : `Record ${labels[type].toLowerCase()}`}</button>
    </form>
  )
}

const editable = [
  ['company', 'Company', { required: true }],
  ['title', 'Title', { required: true }],
  ['url', 'Posting URL', { type: 'url', pattern: 'https?://.+', title: 'A link starting with http:// or https://', placeholder: 'https://', wide: true }],
  ['location', 'Location', {}],
  ['pay', 'Pay', { placeholder: '$200k – $240k' }],
  ['source', 'Source', {}],
  ['due', 'Follow up on', { type: 'date' }],
  ['visa', 'Work authorization note', { wide: true }],
  ['next', 'Next step', { wide: true }],
]

function FactsForm({ lead, onSave, onCancel }) {
  const sponsored = useSponsored()
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        const fields = [...new FormData(event.target)].map(([name, value]) => [name, value.trim()])
        const changed = Object.fromEntries(fields.filter(([name, value]) => value !== (lead[name] ?? '')))
        Object.keys(changed).length ? onSave(changed) : onCancel()
      }}
    >
      <div className="grid grid-cols-2 gap-3">
        {editable.filter(([name]) => sponsored || name !== 'visa').map(([name, label, { wide, required, ...props }]) => (
          <label key={name} className={`text-[11.5px] text-muted ${wide || required ? 'col-span-2' : ''}`}>
            {label}
            <input name={name} required={required} maxLength={300} defaultValue={lead[name] ?? ''} className={`mt-1 ${input}`} {...props} />
          </label>
        ))}
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <button type="button" onClick={onCancel} className={quiet}>
          Cancel
        </button>
        <button className={primary}>Save</button>
      </div>
    </form>
  )
}

export function TextForm({ lead, name, label, placeholder, rows, copy, onEdit }) {
  const draft = useDraft(`lead:${lead.id}:${name}`, lead[name] ?? '')
  const [status, setStatus] = useState('')
  const area = useRef(null)
  const text = draft.value

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        onEdit(lead, { [name]: text })
      }}
    >
      <textarea
        ref={area}
        aria-label={label}
        rows={rows}
        value={text}
        onChange={(event) => {
          draft.set(event.target.value)
          setStatus('')
        }}
        placeholder={placeholder}
        className={`${input} resize-y leading-[1.5]`}
      />
      <div className="mt-2 flex flex-wrap items-center justify-end gap-x-3 gap-y-2">
        <span role="status" className="mr-auto text-[12px] text-muted empty:hidden">
          {status || (draft.restored ? 'Unsaved draft restored' : draft.dirty ? 'Unsaved, kept in this browser' : '')}
        </span>
        {draft.dirty && (
          <Confirm question={`Discard this ${label.toLowerCase()}?`} action="Discard" onConfirm={draft.discard} className="text-[12px] font-medium text-muted hover:text-ink">
            Discard
          </Confirm>
        )}
        {copy && (
          <button type="button" disabled={!text} onClick={() => copyText(text, area.current).then(setStatus)} className={`${quiet} disabled:cursor-default disabled:opacity-50`}>
            Copy
          </button>
        )}
        <button disabled={!draft.dirty} className={`${quiet} disabled:cursor-default disabled:opacity-50 disabled:hover:bg-page`}>
          Save {label.toLowerCase()}
        </button>
      </div>
    </form>
  )
}

function Linked({ posting, url, unchecked, onUnlink }) {
  const [confirming, setConfirming] = useState(false)
  return (
    <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-xl bg-page px-3 py-2.5 text-[12.5px]">
      <i className={`size-1.5 flex-none rounded-full ${posting.live ? 'bg-lime' : 'bg-[#c5c9d1]'}`} />
      {confirming ? (
        <span className="min-w-0 flex-1 text-muted">Unlink and drop the posting text it added?</span>
      ) : (
        <span className="min-w-0 flex-1">
          <b className="font-semibold">{posting.live ? 'Linked to the live posting' : unchecked ? 'The linked posting isn’t checked' : 'The linked posting has closed'}</b>
          <span className="text-muted">
            {' '}
            · {posting.live ? `matched by ${posting.by === 'url' ? 'its URL' : 'company and title'}` : 'its text is kept here'}
          </span>
        </span>
      )}
      <span className="flex gap-3 text-[12px]">
        {confirming ? (
          <>
            <button onClick={() => setConfirming(false)} className={link}>
              Keep
            </button>
            <button onClick={onUnlink} className={`${link} text-red-700`}>
              Unlink
            </button>
          </>
        ) : (
          <>
            {posting.live && posting.url !== url && (
              <a href={posting.url} target="_blank" rel="noopener" className={link}>
                View posting
              </a>
            )}
            <button onClick={() => setConfirming(true)} className={link}>
              Unlink
            </button>
          </>
        )}
      </span>
    </div>
  )
}

function Sent({ record, at }) {
  const posting = record.posting
  return (
    <div className="flex flex-col gap-2.5 border-t border-line pt-3 first:border-t-0 first:pt-0">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <div className="min-w-0 flex-1">
          <a href={`/applications/${record.file}.pdf`} target="_blank" rel="noopener" className={`break-all ${link}`}>
            {record.fileName}
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
          <p className="mt-0.5 text-[12px] text-muted">
            {record.targetName} · {record.length && `${record.length === 'short' ? 'One page' : 'With projects'} · `}master v{record.version}
            {at && ` · sent ${short(at)}`}
          </p>
        </div>
        <a href={`/applications/${record.file}.pdf`} download={record.fileName} className={quiet}>
          Download
        </a>
      </div>
      {posting.description && (
        <details className="rounded-xl bg-page px-3 py-2.5">
          <summary className="cursor-pointer text-[12px] font-medium">Posting as applied</summary>
          <p className="mt-2 text-[12px] text-muted">{[posting.title, posting.company, posting.location, posting.pay].filter(Boolean).join(' · ')}</p>
          <Clamp text={posting.description} className="mt-1.5 text-[12.5px]" />
        </details>
      )}
    </div>
  )
}

export default function LeadDrawer({ lead, due, planned, upcoming, notice, status, onClose, onMove, onRecord, onEdit, onDefer, onRound, onWithdraw, onRemove, onUnlink, onRelink }) {
  const [editing, setEditing] = useState(false)
  const sponsored = useSponsored()
  const sponsor = lead.sponsor
  const reminder = due ?? upcoming
  const facts = [
    ['Location', lead.location],
    ['Pay', lead.pay],
    ['Applied', lead.appliedAt && short(lead.appliedAt)],
    ['Source', lead.source],
    ['Follow up on', lead.due && short(lead.due)],
    sponsored && ['H-1B record', sponsor ? `${tiers[sponsor.tier]?.[0] ?? 'No filing data'}${sponsor.filings ? ` · ${sponsor.filings.toLocaleString('en-US')} filings, ${sponsor.aiFilings.toLocaleString('en-US')} AI roles` : sponsor.approvals ? ` · ${sponsor.approvals.total.toLocaleString('en-US')} approved petitions, ${sponsor.approvals.period}` : ''}` : 'Not in the filing data', true],
    sponsored && ['Work authorization note', lead.visa, true],
    ['Next step', lead.next, true],
  ].filter((fact) => fact?.[1])

  return (
    <Modal drawer label={`${lead.company}, ${lead.title}`} onClose={onClose}>
      <div className="flex h-full flex-col bg-page shadow-deck sm:rounded-l-[24px]">
        <header className="flex items-start gap-3 bg-white px-5 pt-5 pb-4 shadow-card sm:rounded-tl-[24px]">
          <Initial name={lead.company} size={44} radius={12} />
          <div className="min-w-0 flex-1">
            <p className="flex items-center gap-2 text-muted">
              <span className="truncate">{lead.company}</span>
              <Score lead={lead} />
            </p>
            <h2 className="mt-0.5 text-[18px] leading-[1.2] font-semibold tracking-[-0.015em] text-balance">{lead.title}</h2>
          </div>
          <Close onClick={onClose} />
        </header>

        <div className="px-3 pt-3 empty:hidden sm:px-4">
          <Notice>{notice}</Notice>
          {status && (
            <p role="status" className="rounded-xl bg-white px-3 py-2 text-[12.5px] shadow-card">
              {status}
            </p>
          )}
        </div>
        <div className="flex flex-1 flex-col gap-3 overflow-y-auto overscroll-contain p-3 sm:p-4">

          <Section title="Stage">
            <div role="group" aria-label="Move to stage" className="grid grid-cols-3 gap-1 rounded-2xl bg-pill p-1 sm:grid-cols-6 sm:rounded-full">
              {stages.map((stage) => (
                <button
                  key={stage}
                  aria-pressed={stage === lead.stage}
                  onClick={() => onMove(lead, stage)}
                  className={`rounded-full py-1.5 text-[12px] font-medium transition-colors ${
                    stage === lead.stage ? 'bg-white text-ink shadow-[0_1px_2px_#0002]' : 'text-muted hover:text-ink'
                  }`}
                >
                  {stage}
                </button>
              ))}
            </div>
            {lead.stage === 'Offer' && (
              <a href="#offers" className={`mt-3 inline-block ${link}`}>
                Decide on this offer
              </a>
            )}
            {reminder && (
              <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl bg-page px-3 py-2.5">
                {due ? <Due row={due} /> : <span className="font-medium">{ordinal[reminder.reminder - 1]} follow-up · due {short(reminder.due)}</span>}
                {due && <span className="text-[12px] text-muted">{ordinal[due.reminder - 1]} follow-up of 2, due {short(due.due)}</span>}
                <span className="ml-auto flex items-center gap-2 text-[12px]">
                  <button onClick={() => onRecord(lead, { type: 'follow_up_sent' })} className={link}>
                    Mark sent
                  </button>
                  <Menu
                    label="Options for the follow-up"
                    className={bare}
                    items={[
                      { text: 'Snooze 3 days', onSelect: () => onDefer(lead, 'snooze') },
                      { text: 'Dismiss', onSelect: () => onDefer(lead, 'dismiss') },
                    ]}
                  />
                </span>
              </div>
            )}
            {planned && (
              <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl bg-page px-3 py-2.5">
                <Due row={planned} />
                <span className="min-w-0 text-[12px] text-muted">{planned.held ? `Follow up on the ${short(planned.held)} interview` : lead.next || (planned.reply ? 'Reply to the recruiter' : `Planned for ${short(planned.due)}`)}</span>
                <span className="ml-auto flex gap-3 text-[12px]">
                  <button onClick={() => onDefer(lead, 'done', 'planned')} className={link}>
                    Done
                  </button>
                  <button onClick={() => onDefer(lead, 'snooze', 'planned')} className={link}>
                    Snooze
                  </button>
                </span>
              </div>
            )}
          </Section>

          <Section title="Interviews">
            <RoundLog lead={lead} onRound={onRound} />
          </Section>

          <Section>
            {editing ? (
              <FactsForm lead={lead} onCancel={() => setEditing(false)} onSave={(fields) => onEdit(lead, fields).then((saved) => saved && setEditing(false))} />
            ) : (
              <div className="flex items-start gap-3">
                <dl className="grid flex-1 grid-cols-2 gap-x-4 gap-y-3">
                  {facts.map(([label, value, wide]) => (
                    <div key={label} className={wide ? 'col-span-2' : ''}>
                      <dt className="text-[11.5px] text-muted">{label}</dt>
                      <dd className="mt-px font-medium break-words">{value}</dd>
                    </div>
                  ))}
                </dl>
                <button onClick={() => setEditing(true)} className={`-mt-1 flex-none text-[12px] ${link}`}>
                  Edit
                </button>
              </div>
            )}
            {lead.link && <Linked posting={lead.link} url={lead.url} unchecked={lead.posting === 'unchecked'} onUnlink={() => onUnlink(lead)} />}
            {!lead.link && lead.unlinked && (
              <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-xl bg-page px-3 py-2.5 text-[12.5px]">
                <span className="min-w-0 flex-1 text-muted">Not linked to a posting. You unlinked it, so it is not matched again on its own.</span>
                <button onClick={() => onRelink(lead)} className={`text-[12px] ${link}`}>
                  Find the posting again
                </button>
              </div>
            )}
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
              {lead.url && (
                <a href={lead.url} target="_blank" rel="noopener" className={`${quiet} inline-flex items-center gap-1.5`}>
                  Open posting
                  <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M3 1h6v6M9 1 1 9" />
                  </svg>
                </a>
              )}
              <a href={`#resume?job=${encodeURIComponent(lead.id)}`} className={quiet}>
                Tailor résumé
              </a>
              <Menu
                label="More for this role"
                items={[
                  { text: 'Role page', href: `#role/${encodeURIComponent(lead.link?.live ? lead.link.id : lead.id)}` },
                  { text: 'Who to ask', href: `#people?job=${encodeURIComponent(lead.id)}` },
                  { text: 'Prepare for the interview', href: `#prep?job=${encodeURIComponent(lead.id)}` },
                ]}
              />
            </div>
          </Section>

          {lead.sent?.length > 0 && (
            <Section title="Résumé you sent">
              <div className="flex flex-col gap-3">
                {lead.sent.toReversed().map((record) => (
                  <Sent key={record.file} record={record} at={lead.events?.find((event) => event.type === 'applied' && event.request === record.request)?.at} />
                ))}
              </div>
            </Section>
          )}

          <Section title="Notes">
            <TextForm lead={lead} name="notes" label="Notes" rows={4} placeholder="Contacts, referral, what to mention…" onEdit={onEdit} />
          </Section>

          <Section title="Reply draft">
            <TextForm lead={lead} name="draft" label="Draft" rows={6} placeholder="The message you plan to send" copy onEdit={onEdit} />
          </Section>

          <Section title="Timeline">
            <EventForm lead={lead} onRecord={onRecord} />
            <Timeline lead={lead} listed onWithdraw={onWithdraw} />
          </Section>

          <div className="flex items-center justify-end px-1 pb-2 text-[12px]">
            <Confirm question="Remove this role and its history?" action="Remove" onConfirm={() => onRemove(lead)}>
              Remove role
            </Confirm>
          </div>
        </div>
      </div>
    </Modal>
  )
}

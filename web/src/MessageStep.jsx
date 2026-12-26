import { useRef, useState } from 'react'
import { post, reasonOf } from './api'
import Modal, { Close, Notice, input, primary, quiet } from './Modal'
import { moment } from './Interviews'
import { rounds, today, zone as ownZone } from './stages'
import { Initial, Segmented, chip, copyText, heading } from './ui'

export const kinds = {
  pitch: 'New pitch',
  reply: 'Reply',
  confirmation: 'Application received',
  assessment: 'Assessment',
  interview: 'Interview',
  rejection: 'Rejection',
  offer: 'Offer',
  other: 'Something else',
}
const does = {
  rejection: ['Close the role', 'Closed'],
  assessment: ['Set as next step', 'Set the assessment as next step for'],
  offer: ['Record offer', 'Recorded the offer from'],
  confirmation: ['Mark as applied', 'Marked as applied:'],
  reply: ['Record reply', 'Recorded the reply from'],
}
const changes = {
  new: ['Add interview', 'Added the interview with'],
  same: ['Update interview', 'Updated the interview with'],
  move: ['Move interview', 'Moved the interview with'],
  cancel: ['Cancel interview', 'Cancelled the interview with'],
}
const draftNames = { thanks: 'Thank you', accept: 'Accept', times: 'Suggest times', time: 'Ask for time', details: 'Ask for details', answer: 'Answer' }
const zoneNames = {
  'America/New_York': 'Eastern (ET)',
  'America/Chicago': 'Central (CT)',
  'America/Denver': 'Mountain (MT)',
  'America/Los_Angeles': 'Pacific (PT)',
  UTC: 'UTC / GMT',
  'Europe/London': 'London',
  'Europe/Berlin': 'Central Europe (CET)',
  'Asia/Kolkata': 'India (IST)',
}
const added = 'new'
const field = `mt-1 ${input}`
const missing = `${field} bg-amber-50! shadow-[inset_0_0_0_1.5px_#fcd34d]!`

function converted({ date, time, zone }, to) {
  const shift = (name, at) => Date.parse(new Date(at).toLocaleString('sv-SE', { timeZone: name }).replace(' ', 'T') + 'Z') - at
  const wall = Date.parse(`${date}T${time}:00Z`)
  return new Date(wall - shift(zone, wall)).toLocaleString('en-US', { timeZone: to, weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
}

function Labelled({ label, className = '', children }) {
  return (
    <label className={`block text-[12px] font-medium text-muted ${className}`}>
      {label}
      {children}
    </label>
  )
}

export function KindPicker({ kind, guesses = [], disabled, onPick }) {
  const names = Object.keys(kinds).sort((a, b) => (guesses.indexOf(a) + 1 || 99) - (guesses.indexOf(b) + 1 || 99))
  return (
    <div role="group" aria-label="Kind of message" className="flex flex-wrap gap-1.5">
      {(kind ? Object.keys(kinds) : names).map((name) => (
        <button key={name} type="button" disabled={disabled} aria-pressed={name === kind} onClick={() => name !== kind && onPick(name)} className={chip(name === kind)}>
          {kinds[name]}
        </button>
      ))}
    </div>
  )
}

// a message that is not a pitch: what it is, the application it is about, and the one step it calls for, which runs on a click
export default function MessageStep({ text, result, leads, loading, error, onRead, onEdit, onOpen, onClose, onDone, onDismiss }) {
  const { message } = result
  const plan = message.action
  const own = ownZone()
  const [edits, setEdits] = useState({})
  const [drafts, setDrafts] = useState({})
  const [tab, setTab] = useState(null)
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState(null)
  const [copied, setCopied] = useState('')
  const [target, setTarget] = useState(message.match ?? '')
  // one id for this message, so a second click or a resend after a lost reply records nothing more
  const [requestId] = useState(() => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`)
  const area = useRef(null)
  const values = { company: message.company, title: message.title, received: message.received, ...plan, ...edits }
  const set = (fields) => setEdits((current) => ({ ...current, ...fields }))
  const change = (name) => (event) => set({ [name]: event.target.value })

  const near = message.candidates.map((row) => row.id)
  const others = (leads ?? []).filter((lead) => !near.includes(lead.id)).sort((a, b) => a.company.localeCompare(b.company))
  const tab_ = message.drafts[tab] ? tab : Object.keys(message.drafts)[0]
  const draft = drafts[tab_] ?? message.drafts[tab_]?.text
  const [verb, done] = plan?.type === 'interview' ? changes[values.change === 'new' && values.roundId ? 'same' : values.change] : (does[plan?.type] ?? [])
  const again = plan?.type === 'confirmation' && plan.applied
  const timed = plan?.type === 'interview' && values.change !== 'cancel'
  const whole = values.date && values.time && values.zone
  const ready = target && (target !== added || values.company.trim()) && (!timed || (whole && values.round)) && values.received
  const evidence = message.evidence[message.kind ?? message.guesses[0]]

  function read(changed) {
    setNotice(null)
    onRead({ kind: message.kind ?? undefined, received: values.received, ...(target ? { leadId: target === added ? '' : target } : {}), ...changed })
  }
  function pick(kind) {
    setEdits(({ company, title, received }) => Object.fromEntries(Object.entries({ company, title, received }).filter(([, value]) => value !== undefined)))
    setDrafts({})
    read({ kind })
  }
  function choose(id) {
    setTarget(id)
    // another application can have another round to move, so what was picked for the last one goes
    setEdits(({ roundId, ...rest }) => rest)
    if (id) read({ leadId: id === added ? '' : id })
  }

  function save() {
    if (saving) return
    setSaving(true)
    setNotice(null)
    const about = target === added ? { company: values.company, title: values.title } : { leadId: target, version: message.version }
    const { type, date, applied, options, unsure, rounds: _, ...step } = values
    const send = () =>
      post('/triage/act', { ...step, ...about, ...(timed ? { date } : {}), text, kind: message.kind, requestId, recruiter: message.recruiter })
    send()
      .catch((failure) => (failure.status ? Promise.reject(failure) : send()))
      .then(
        (lead) => onDone({ lead, requestId, text: again ? `Saved the message on ${lead.company}` : `${done} ${lead.company}` }),
        (failure) => {
          setSaving(false)
          setNotice(
            failure.status === 409
              ? 'That application changed elsewhere, so nothing was recorded. Check it and try again.'
              : failure.status === 422
                ? `Nothing was recorded. ${reasonOf(failure) ?? 'Check the dates and the time zone.'}`
                : 'Couldn’t save that. Try again.',
          )
          if (failure.status === 409) read({})
        },
      )
  }

  const received = (label) => (
    <Labelled label={label}>
      <input type="date" max={today()} value={values.received} onChange={(event) => (set({ received: event.target.value }), event.target.value && read({ received: event.target.value }))} className={field} />
    </Labelled>
  )

  return (
    <Modal label="Read message" onClose={onClose} size="m-0 h-dvh max-h-none w-full max-w-none overflow-visible sm:m-auto sm:h-fit sm:w-[calc(100%-2rem)] sm:max-w-[680px]">
      <div className="flex h-dvh flex-col overflow-hidden bg-white sm:h-auto sm:max-h-[calc(100dvh-2rem)] sm:rounded-[24px] sm:shadow-deck">
        <header className="flex items-center gap-3.5 border-b border-line px-4 py-3.5 sm:px-6 sm:py-4">
          {values.company && <Initial name={values.company} size={40} radius={12} />}
          <div className="min-w-0 flex-1">
            <h2 className="text-[16px] leading-tight font-semibold tracking-[-0.01em]">{message.kind ? kinds[message.kind] : 'Not sure what this is'}</h2>
            {(values.title || values.company) && <p className="mt-0.5 truncate text-[12.5px] text-muted">{[values.title, values.company].filter(Boolean).join(' · ')}</p>}
          </div>
          <span role="status" className="hidden text-[12px] text-muted sm:block">
            {loading ? 'Updating…' : message.by === 'ai' ? 'Read by the AI helper' : ''}
          </span>
          <Close onClick={onClose} />
        </header>

        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto bg-page px-4 py-5 sm:px-6">
          <section className="rounded-[16px] bg-white p-4 shadow-card">
            <h3 className={`mb-2.5 ${heading}`}>{message.kind ? 'Kind' : 'What kind of message is it?'}</h3>
            <KindPicker kind={message.kind} guesses={message.guesses} disabled={loading || saving} onPick={pick} />
            {evidence && <p className="mt-3 border-l-2 border-line pl-2.5 text-[12.5px] leading-[1.45] wrap-anywhere text-muted">{evidence}</p>}
            <details className="mt-3 text-[12.5px]">
              <summary className="cursor-pointer font-medium text-muted hover:text-ink">Whole message</summary>
              <p className="mt-2 max-h-56 overflow-y-auto rounded-xl bg-page px-3 py-2.5 leading-[1.5] wrap-anywhere whitespace-pre-wrap">{text}</p>
              {onEdit && (
                <button type="button" onClick={onEdit} className="mt-2 font-semibold underline decoration-pill underline-offset-2 hover:decoration-ink">
                  Edit message
                </button>
              )}
            </details>
          </section>

          {plan && !result.stored && (
            <section aria-labelledby="step-title" className="rounded-[16px] bg-white p-4 shadow-card">
              <h3 id="step-title" className={`mb-2.5 ${heading}`}>
                {again ? 'Already marked as applied' : verb}
              </h3>
              <div className="grid grid-cols-[minmax(0,1fr)] gap-3 sm:grid-cols-[repeat(2,minmax(0,1fr))]">
                <Labelled
                  className="sm:col-span-2"
                  label={target ? 'Application' : near.length > 1 ? 'Application: which of these?' : near.length ? 'Application: is it this one?' : 'Application: no match found'}
                >
                  <select value={target} disabled={saving} onChange={(event) => choose(event.target.value)} className={target ? field : missing}>
                    <option value="">Choose…</option>
                    {message.candidates.map((lead) => (
                      <option key={lead.id} value={lead.id}>
                        {lead.company}, {lead.title} ({lead.stage})
                      </option>
                    ))}
                    <option value={added}>Add a new application</option>
                    {others.length > 0 && (
                      <optgroup label="All applications">
                        {others.map((lead) => (
                          <option key={lead.id} value={lead.id}>
                            {lead.company}, {lead.title} ({lead.stage})
                          </option>
                        ))}
                      </optgroup>
                    )}
                  </select>
                </Labelled>
                {target === added && (
                  <>
                    <Labelled label="Company">
                      <input maxLength={300} value={values.company} onChange={change('company')} className={values.company.trim() ? field : missing} />
                    </Labelled>
                    <Labelled label="Role title">
                      <input maxLength={300} value={values.title} onChange={change('title')} className={field} />
                    </Labelled>
                  </>
                )}
                {plan.type === 'rejection' && received('Rejected on')}
                {plan.type === 'confirmation' && !again && received('Applied on')}
                {plan.type === 'interview' && (
                  <>
                    {plan.rounds.length > 0 && (
                      <Labelled label={values.change === 'new' ? 'Looks like an interview you have' : 'Which interview'} className="sm:col-span-2">
                        <select value={values.roundId} onChange={change('roundId')} className={field}>
                          <option value="">{values.change === 'cancel' ? 'None of these' : 'Add as a new one'}</option>
                          {plan.rounds.map((round) => (
                            <option key={round.id} value={round.id}>
                              {rounds[round.kind]}, {moment(round.at)}
                            </option>
                          ))}
                        </select>
                      </Labelled>
                    )}
                    {timed && (
                      <>
                        {plan.options.length > 1 && (
                          <div role="group" aria-label="Times in the message" className="flex flex-wrap gap-1.5 sm:col-span-2">
                            {plan.options.map(({ date, time, zone }) => (
                              <button
                                key={date + time + zone}
                                type="button"
                                aria-pressed={values.date === date && values.time === time}
                                onClick={() => set({ date, time, ...(zone ? { zone } : {}) })}
                                className={chip(values.date === date && values.time === time)}
                              >
                                {moment(`${date}T${time}`)}
                              </button>
                            ))}
                          </div>
                        )}
                        <Labelled label="Date">
                          <input type="date" value={values.date} onChange={change('date')} className={values.date ? field : missing} />
                        </Labelled>
                        <Labelled label="Time">
                          <input type="time" value={values.time} onChange={change('time')} className={values.time ? field : missing} />
                        </Labelled>
                        <Labelled label="Time zone">
                          <select value={values.zone} onChange={change('zone')} className={values.zone ? field : missing}>
                            <option value="">Choose…</option>
                            {[...new Set([own, values.zone, ...Object.keys(zoneNames)])].filter(Boolean).map((name) => (
                              <option key={name} value={name}>
                                {zoneNames[name] ?? name}
                                {name === own ? ', yours' : ''}
                              </option>
                            ))}
                          </select>
                        </Labelled>
                        <Labelled label="Round">
                          <select value={values.round} onChange={change('round')} className={values.round ? field : missing}>
                            <option value="">Choose…</option>
                            {Object.entries(rounds).map(([key, label]) => (
                              <option key={key} value={key}>
                                {label}
                              </option>
                            ))}
                          </select>
                        </Labelled>
                        {whole && own && values.zone !== own && <p className="text-[12.5px] font-medium sm:col-span-2">{converted(values, own)} your time</p>}
                      </>
                    )}
                  </>
                )}
                {plan.type === 'offer' && (
                  <Labelled label="Pay">
                    <input maxLength={300} value={values.pay} placeholder="Not in the message" onChange={change('pay')} className={field} />
                  </Labelled>
                )}
                {['offer', 'assessment'].includes(plan.type) && (
                  <Labelled label={plan.type === 'offer' ? 'Answer by' : 'Due'}>
                    <input type="date" value={values.due} onChange={change('due')} className={values.due ? field : missing} />
                  </Labelled>
                )}
                {!['rejection', 'confirmation'].includes(plan.type) && received('Received')}
              </div>
            </section>
          )}

          {draft !== undefined && (
            <section aria-labelledby="reply-title" className="rounded-[16px] bg-white p-4 shadow-card">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 id="reply-title" className={heading}>
                  Reply draft
                </h3>
                {Object.keys(message.drafts).length > 1 && (
                  <Segmented label="Reply draft" value={tab_} options={Object.keys(message.drafts).map((name) => [name, draftNames[name]])} onChange={(name) => (setCopied(''), setTab(name))} />
                )}
              </div>
              <textarea
                ref={area}
                aria-label={`${draftNames[tab_]} reply`}
                rows={7}
                maxLength={4000}
                value={draft}
                onChange={(event) => (setCopied(''), setDrafts({ ...drafts, [tab_]: event.target.value }))}
                className={`mt-2.5 ${input} resize-y leading-[1.55]`}
              />
              <div className="mt-2 flex items-center justify-between gap-3">
                <span role="status" className="text-[12px] font-medium text-amber-900">
                  {/\[[^\]\n]+\]/.test(draft) && 'Fill in the [brackets]'}
                </span>
                <button type="button" onClick={() => copyText(draft, area.current).then(setCopied)} className={quiet}>
                  {copied || 'Copy'}
                </button>
              </div>
            </section>
          )}
        </div>

        <footer className="flex flex-wrap items-center justify-end gap-2 border-t border-line px-4 py-3 sm:px-6 sm:py-3.5">
          {(notice || error) && (
            <div className="w-full">
              <Notice>{notice ?? error}</Notice>
            </div>
          )}
          {result.stored ? (
            <>
              <p className="mr-auto text-[12.5px] text-muted">
                Already saved on {result.stored.company}, {result.stored.title}
              </p>
              <button type="button" onClick={() => onOpen(result.stored)} className={primary}>
                Open the role
              </button>
            </>
          ) : (
            <>
              <button type="button" onClick={onClose} className={quiet}>
                {plan ? 'Cancel' : 'Close'}
              </button>
              {!plan && onDismiss && (
                <button type="button" onClick={() => onDismiss().catch(() => setNotice('Couldn’t remove that. Try again.'))} className={primary}>
                  Remove from Your move
                </button>
              )}
              {plan && (
                <button type="button" disabled={!ready || saving || loading} onClick={save} className={`${primary} disabled:cursor-default disabled:opacity-50`}>
                  {saving ? 'Saving…' : again ? 'Save message' : verb}
                </button>
              )}
            </>
          )}
        </footer>
      </div>
    </Modal>
  )
}

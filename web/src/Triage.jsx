import { useEffect, useRef, useState } from 'react'
import { post, useSponsored } from './api'
import MessageStep, { kinds as messageKinds } from './MessageStep'
import Modal, { Close, Notice, input, primary, quiet } from './Modal'
import { tiers } from './stages'
import { Initial, Segmented, heading } from './ui'

const layout = [
  ['company', 'Company'],
  ['title', 'Role title'],
  ['level', 'Level'],
  ['recruiter', 'Recruiter'],
  ['recruiterType', 'Recruiter type', ['In-house', 'Agency']],
  ['agency', 'Agency'],
  ['location', 'Location'],
  ['pay', 'Pay'],
  ['employment', 'Employment', ['Full-time', 'Contract', 'Contract-to-hire']],
  ['sponsorship', 'Sponsorship', ['Offered', 'Not offered']],
  ['url', 'Posting URL'],
]
const kinds = [
  ['interested', 'Interested'],
  ['ask', 'Need more info'],
  ['decline', 'Decline'],
]
const verdicts = {
  reply: ['Worth a reply', 'score-text'],
  ask_first: ['Ask for details first', 'text-white'],
  decline: ['Decline', 'text-[#fca5a5]'],
}
const tones = {
  good: ['bg-lime text-ink', 'm5 12.5 4.5 4.5L19 7.5', 'For: '],
  bad: ['bg-[#f87171] text-ink', 'm7 7 10 10m0-10L7 17', 'Against: '],
  unknown: ['text-deck-muted ring-1 ring-white/25', 'M7 12h10', 'Note: '],
}
const failures = {
  409: 'That application changed elsewhere, so nothing was recorded. The latest version is loaded: check it and try again.',
  422: 'That was not accepted. An application needs a company, and each field at most 300 characters.',
}
const wide = 'm-0 h-dvh max-h-none w-full max-w-none overflow-visible sm:m-auto sm:h-auto sm:w-[calc(100%-2rem)] sm:max-w-[1180px]'
function Mark() {
  return (
    <span aria-hidden="true" className="warm-gradient flex size-10 flex-none items-center justify-center rounded-xl text-[#2b1d05]">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M4 5h16v11H9l-5 4z" />
        <path d="M8 9.5h8M8 12.5h5" />
      </svg>
    </span>
  )
}

function Field({ name, label, options, row, value, low, onChange }) {
  const own = row.value === value
  const unsure = own && Boolean(value) && row.confidence < low
  const tone = unsure ? 'bg-amber-50 shadow-[inset_0_0_0_1.5px_#fcd34d]' : ''
  return (
    <div className={name === 'url' ? 'sm:col-span-2' : ''}>
      <label htmlFor={`triage-${name}`} className="flex items-center justify-between gap-2 text-[12px] font-medium text-muted">
        {label}
        {unsure && (
          <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-1.5 text-[10.5px] font-semibold text-amber-900 ring-1 ring-amber-200">
            <i className="size-1 rounded-full bg-amber-500" />
            Check this
          </span>
        )}
      </label>
      {options ? (
        <span className="relative mt-1 block">
          <select id={`triage-${name}`} value={value} onChange={(event) => onChange(name, event.target.value)} className={`${input} ${tone}`}>
            <option value="">Not stated</option>
            {options.map((option) => (
              <option key={option}>{option}</option>
            ))}
          </select>
        </span>
      ) : (
        <input
          id={`triage-${name}`}
          value={value}
          maxLength={300}
          placeholder="Not in the message"
          onChange={(event) => onChange(name, event.target.value)}
          className={`mt-1 ${input} ${tone}`}
        />
      )}
      {own && row.source && row.source !== value && (
        <p title={row.source} className="mt-1.5 line-clamp-2 border-l-2 border-line pl-2 text-[11.5px] leading-[1.35] wrap-anywhere text-muted">
          {row.source}
        </p>
      )}
    </div>
  )
}

function Verdict({ result }) {
  const [label, tone] = verdicts[result.verdict]
  return (
    <section aria-labelledby="verdict-title" className="deck relative overflow-hidden rounded-[18px] p-5 shadow-deck">
      <i className="glow pointer-events-none absolute -top-16 -right-10 size-44 opacity-60" />
      <p className="relative text-[11px] font-medium tracking-[0.1em] text-deck-muted uppercase">Recommendation</p>
      <h3 id="verdict-title" className={`relative mt-1 text-[24px] leading-tight font-semibold tracking-[-0.02em] ${tone}`}>
        {label}
      </h3>
      <ul className="relative mt-3.5 space-y-2">
        {result.reasons.map((reason) => {
          const [mark, path, spoken] = tones[reason.tone]
          return (
            <li key={reason.text} className="flex gap-2.5 text-[12.5px] leading-[1.4] text-deck-body">
              <span className={`mt-px flex size-4 flex-none items-center justify-center rounded-full ${mark}`}>
                <svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d={path} />
                </svg>
              </span>
              <span className="min-w-0 break-words">
                <span className="sr-only">{spoken}</span>
                {reason.text}
              </span>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function Record({ result, company, onUse }) {
  const sponsored = useSponsored()
  const { sponsor, roles, leads } = result
  const tier = tiers[sponsor?.tier]
  if (!company)
    return (
      <p className="rounded-xl bg-page px-3.5 py-3 text-[12.5px] text-muted">
        Name the company to see {sponsored && 'its H-1B record, '}its open roles in your feed and any application you already have.
      </p>
    )
  return (
    <div className="space-y-3">
      {sponsored && (
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-page px-2 py-0.5 text-[11px] font-medium whitespace-nowrap">
            <i className={`size-1.5 rounded-full ${tier?.[1] ?? 'bg-[#c5c9d1]'}`} />
            {tier?.[0] ?? 'No H-1B record'}
          </span>
          <span className="text-[12.5px] text-muted">
            {sponsor?.filings
              ? `${sponsor.filings.toLocaleString('en-US')} filings, ${sponsor.aiFilings.toLocaleString('en-US')} for AI roles`
              : (sponsor?.note ?? `${company} is not in the filing data`)}
          </span>
        </p>
      )}
      {roles.length > 0 && (
        <ul aria-label={`Open roles at ${company} in your feed`} className="divide-y divide-line rounded-xl bg-page px-3">
          {roles.map((role) => (
            <li key={role.id} className="flex items-center gap-2.5 py-2">
              <span className="w-8 flex-none rounded-md bg-white py-0.5 text-center text-[12px] font-semibold tabular-nums shadow-card" title="Match score">
                <span className="sr-only">Match score </span>
                {role.score}
              </span>
              <span className="min-w-0 flex-1">
                <a href={role.url} target="_blank" rel="noopener" className="block truncate font-medium underline decoration-pill underline-offset-2 hover:decoration-ink">
                  {role.title}
                </a>
                <span className="block truncate text-[11.5px] text-muted">{[role.location, role.pay].filter(Boolean).join(' · ')}</span>
              </span>
              <button type="button" onClick={() => onUse(role)} className="flex-none rounded-full bg-white px-2.5 py-1 text-[11.5px] font-semibold shadow-card transition-colors hover:bg-pill">
                Use<span className="sr-only"> {role.title} as the posting</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {leads.length > 0 && (
        <p className="text-[12.5px] text-muted">
          Already in Applications:{' '}
          {leads.map((lead, index) => (
            <span key={lead.id}>
              {index > 0 && ', '}
              <b className="font-medium text-ink">{lead.title}</b> ({lead.stage})
            </span>
          ))}
        </p>
      )}
    </div>
  )
}

// seed: a message the ⌘K box already read, as { text, result, reply }; reply puts the cursor in the reply
// mail: a message found in Gmail, read on opening with its sender, subject and date
export default function Triage({ seed, mail, leads, onClose, onSaved, onDone, onDismiss }) {
  const sponsored = useSponsored()
  const [text, setText] = useState(seed?.text ?? mail?.text ?? '')
  const [read, setRead] = useState(null)
  const [values, setValues] = useState({})
  const [edits, setEdits] = useState({})
  const [drafts, setDrafts] = useState({})
  const [tab, setTab] = useState(null)
  const [target, setTarget] = useState('')
  const [state, setState] = useState({})
  const [copied, setCopied] = useState(false)
  const request = useRef(0)
  const chosen = useRef(false)
  const box = useRef(null)
  const reply = useRef(null)
  const result = read?.result
  const message = text.trim()
  const draft = drafts[tab]

  function show(body, next, fresh) {
    setRead({ text: body, result: next })
    if (fresh) setValues(Object.fromEntries(Object.entries(next.extracted).map(([key, row]) => [key, row.value])))
    setDrafts((current) => Object.fromEntries(Object.entries(next.drafts).map(([kind, made]) => [kind, !fresh && current[kind]?.custom ? current[kind] : made])))
    setTab((current) => (fresh || !chosen.current || !next.drafts[current] ? next.recommended : current))
    setTarget((current) => (next.leads.some((lead) => lead.id === current) ? current : (next.match ?? next.leads[0]?.id ?? '')))
  }

  // options: the kind, application and date the user picked, which the server reads the message with
  async function propose(body, overrides, fresh, options = result?.message.kind === 'pitch' ? { kind: 'pitch' } : {}) {
    const id = ++request.current
    setState((previous) => ({ ...previous, loading: true, error: null }))
    try {
      const next = await post('/triage', { text: body, fields: overrides, ...(mail && { sender: mail.sender, subject: mail.subject, received: mail.received }), ...options })
      if (id !== request.current) return
      show(body, next, fresh)
      setState((previous) => ({ ...previous, loading: false }))
    } catch (error) {
      if (id === request.current)
        setState((previous) => ({
          ...previous,
          loading: false,
          error: error.status === 422 ? 'That could not be read. Paste a message of up to 8,000 characters.' : 'Couldn’t read the message. Try again.',
        }))
    }
  }

  function start() {
    chosen.current = false
    setEdits({})
    propose(message, {}, true, {})
  }

  const open = () => propose(mail.text, {}, true, { ...(mail.kind && { kind: mail.kind }), ...(mail.lead && { leadId: mail.lead }) })
  useEffect(() => void (seed ? show(seed.text, seed.result, true) : mail && open()), [])
  useEffect(() => void (!read && !seed && box.current?.focus()), [read])
  useEffect(() => {
    if (result?.message.kind !== 'pitch') return
    if (seed?.reply) return reply.current?.focus()
    const unsure = Object.entries(result.extracted).find(([, row]) => row.value && row.confidence < result.lowConfidence)
    document.getElementById(`triage-${unsure?.[0] ?? 'company'}`)?.focus()
  }, [read?.text, result?.message.kind])
  useEffect(() => {
    if (!read || !Object.keys(edits).length) return
    const timer = setTimeout(() => propose(read.text, edits, false), 450)
    return () => clearTimeout(timer)
  }, [edits])

  useEffect(() => {
    if (!draft?.custom || draft.gate) return
    let current = true
    const timer = setTimeout(
      () =>
        post('/triage/gate', { draft: draft.text, text: read.text, fields: values, kind: tab }).then(
          (gate) => current && setDrafts((all) => (all[tab].text === draft.text ? { ...all, [tab]: { ...all[tab], gate } } : all)),
          () => {},
        ),
      350,
    )
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [draft, tab])

  function edit(name, value) {
    setValues((current) => ({ ...current, [name]: value }))
    setEdits((current) => ({ ...current, [name]: value }))
  }

  function copy() {
    const show = (outcome) => {
      setCopied(outcome)
      if (outcome === 'failed') reply.current.select()
      else setTimeout(() => setCopied(false), 1600)
    }
    Promise.resolve()
      .then(() => navigator.clipboard.writeText(draft.text))
      .then(() => show('done'), () => show('failed'))
  }

  function save(lead, declined = false) {
    setState((previous) => ({ ...previous, saving: declined ? 'decline' : lead ? 'attach' : 'create', notice: null }))
    post('/triage/apply', { text: read.text, fields: values, draft: draft?.text ?? '', declined, ...(lead ? { leadId: lead.id, version: lead.version } : {}) }).then(
      onSaved,
      (error) => {
        setState((previous) => ({ ...previous, saving: null, notice: failures[error.status] ?? 'Couldn’t save that. Try again.' }))
        if (error.status === 409) propose(read.text, edits, false)
      },
    )
  }

  const submit = (event) => {
    if (event.key === 'Enter' && (event.metaKey || event.ctrlKey) && message && !state.loading) start()
  }

  if (!result && mail)
    return (
      <Modal label="Read message" onClose={onClose} size="m-auto w-[calc(100%-2rem)] max-w-[680px] overflow-visible">
        <div className="flex min-h-40 items-center gap-3.5 rounded-[24px] bg-white p-[22px] shadow-deck">
          <div role="status" className="min-w-0 flex-1 text-muted">
            {state.error ? 'Couldn’t read the message.' : 'Reading…'}
          </div>
          {state.error && (
            <button type="button" onClick={open} className={quiet}>
              Try again
            </button>
          )}
          <Close onClick={onClose} />
        </div>
      </Modal>
    )

  if (!result)
    return (
      <Modal label="Add from recruiter message" onClose={onClose} size="m-auto w-[calc(100%-2rem)] max-w-[560px] overflow-visible">
        <form
          className="rounded-[24px] bg-white p-[22px] shadow-deck"
          onSubmit={(event) => {
            event.preventDefault()
            start()
          }}
        >
          <div className="flex items-start gap-3.5">
            <Mark />
            <div className="min-w-0 flex-1">
              <h2 className="text-[16px] leading-tight font-semibold tracking-[-0.01em]">Add from recruiter message</h2>
              <p className="mt-1 text-muted">Paste a LinkedIn or email message. You get what it is, the next step and a reply to edit.</p>
            </div>
            <Close onClick={onClose} />
          </div>
          <textarea
            ref={box}
            aria-label="Recruiter message"
            required
            rows={11}
            maxLength={8000}
            value={text}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={submit}
            placeholder="Hi, I’m a recruiter at…"
            className={`mt-4 ${input} resize-y leading-[1.5]`}
          />
          <div className="mt-3 empty:hidden">
            <Notice>{state.error}</Notice>
          </div>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
            <p className="flex items-center gap-2 text-[12px] text-muted">
              <i className="size-1.5 flex-none rounded-full bg-lime" />
              Stays in your local tracker. Nothing is sent to the AI helper unless you allowed it in Settings.
            </p>
            <div className="ml-auto flex gap-2">
              <button type="button" onClick={onClose} className={quiet}>
                Cancel
              </button>
              <button disabled={!message || state.loading} className={`${primary} disabled:opacity-50`}>
                {state.loading ? 'Reading…' : 'Read message'}
                <kbd className="ml-2 hidden font-sans text-[11px] font-medium text-white/60 sm:pointer-fine:inline">⌘↵</kbd>
              </button>
            </div>
          </div>
        </form>
      </Modal>
    )

  if (result.message.kind !== 'pitch')
    return (
      <MessageStep
        text={read.text}
        result={result}
        leads={leads}
        loading={state.loading}
        error={state.error}
        onRead={(options) => propose(read.text, {}, true, options)}
        onEdit={mail ? null : () => setRead(null)}
        onDismiss={onDismiss}
        onOpen={onSaved}
        onClose={onClose}
        onDone={onDone}
      />
    )

  const company = values.company.trim()
  const attach = result.leads.find((lead) => lead.id === target)
  const declining = tab === 'decline' && Boolean(draft) && !result.stored
  const flagged = layout.filter(([name]) => result.extracted[name].value === values[name] && values[name] && result.extracted[name].confidence < result.lowConfidence)
  const shown = layout.filter(
    ([name]) => (name !== 'agency' || values.recruiterType === 'Agency' || values.agency) && (sponsored || name !== 'sponsorship'),
  )
  const action = 'flex-1 whitespace-nowrap disabled:cursor-default disabled:opacity-50 sm:flex-none'
  const warm = 'warm-gradient rounded-full px-5 py-2 font-semibold text-[#2b1d05] shadow-[0_10px_30px_-12px_#f0b03f] transition hover:brightness-110 active:scale-[0.98]'

  return (
    <Modal label="Add from recruiter message" onClose={onClose} size={wide}>
      <div className="flex h-dvh flex-col overflow-hidden bg-white sm:h-[calc(100dvh-2rem)] sm:max-h-[900px] sm:rounded-[24px] sm:shadow-deck">
        <header className="flex items-center gap-3.5 border-b border-line px-4 py-3.5 sm:px-6 sm:py-4">
          {company ? <Initial name={company} size={40} radius={12} /> : <Mark />}
          <div className="min-w-0 flex-1">
            <p className={heading}>Recruiter message</p>
            <h2 className="line-clamp-2 text-[15px] leading-tight font-semibold tracking-[-0.01em] sm:line-clamp-1 sm:text-[16px]">
              {values.title.trim() || 'Role not stated'}
              <span className="font-normal text-muted"> · {company || 'Company not named'}</span>
            </h2>
          </div>
          <span role="status" className="hidden text-[12px] text-muted sm:block">
            {state.loading ? 'Updating…' : result.llm ? '' : result.jev ? 'Read with AI' : 'Read without AI'}
          </span>
          <Close onClick={onClose} />
        </header>

        <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)] overflow-x-hidden overflow-y-auto lg:grid-cols-[minmax(0,1fr)_minmax(0,480px)] lg:overflow-hidden">
          <div className="space-y-4 bg-page px-4 py-5 sm:px-6 lg:overflow-y-auto">
            <a href="#verdict-title" onClick={(event) => (event.preventDefault(), document.getElementById('verdict-title').scrollIntoView({ behavior: 'smooth', block: 'center' }))} className="deck flex items-center justify-between gap-3 rounded-[14px] px-4 py-3 lg:hidden">
              <span className={`text-[15px] font-semibold ${verdicts[result.verdict]?.[1] ?? 'text-white'}`}>{verdicts[result.verdict]?.[0] ?? 'Not a recruiter message'}</span>
              <span className="text-[12px] font-medium text-deck-muted">{result.recognised ? 'Reasons and reply' : 'Why'} ↓</span>
            </a>
            <section aria-labelledby="message-title" className="rounded-[16px] bg-white p-4 shadow-card">
              <div className="flex items-center justify-between gap-3">
                <h3 id="message-title" className={heading}>
                  Message
                </h3>
                <div className="flex items-center gap-2">
                  <select
                    aria-label="Kind of message"
                    value="pitch"
                    disabled={state.loading || Boolean(state.saving)}
                    onChange={(event) => propose(read.text, {}, true, { kind: event.target.value })}
                    className="flex-none rounded-full bg-page px-3 py-1.5 text-[12px] font-medium"
                  >
                    {Object.entries(messageKinds).map(([kind, label]) => (
                      <option key={kind} value={kind}>
                        {label}
                      </option>
                    ))}
                  </select>
                  {message !== read.text && (
                    <button type="button" disabled={!message || state.loading} onClick={start} className="rounded-full bg-ink px-3 py-1 text-[12px] font-semibold text-white transition-colors hover:bg-ink/85 disabled:opacity-50">
                      Read again
                    </button>
                  )}
                </div>
              </div>
              <textarea
                aria-label="Recruiter message"
                rows={5}
                maxLength={8000}
                value={text}
                onChange={(event) => setText(event.target.value)}
                onKeyDown={submit}
                className={`mt-2.5 ${input} resize-y leading-[1.5]`}
              />
              {message !== read.text && <p className="mt-1.5 text-[12px] text-muted">The message changed. Reading it again replaces the fields and drafts below.</p>}
              <div className="mt-2 empty:hidden">
                <Notice>{state.error}</Notice>
              </div>
            </section>

            <section aria-labelledby="fields-title" className="rounded-[16px] bg-white p-4 shadow-card">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                <h3 id="fields-title" className={heading}>
                  What it says
                </h3>
                <p className="text-[12px] text-muted" role="status">
                  {flagged.length ? `${flagged.length} to check: ${flagged.map(([, label]) => label.toLowerCase()).join(', ')}` : 'Each field shows the line it came from'}
                </p>
              </div>
              <div className="mt-3 grid grid-cols-[minmax(0,1fr)] gap-x-3 gap-y-3.5 sm:grid-cols-[repeat(2,minmax(0,1fr))]">
                {shown.map(([name, label, options]) => (
                  <Field key={name} name={name} label={label} options={options} row={result.extracted[name]} value={values[name]} low={result.lowConfidence} onChange={edit} />
                ))}
              </div>
            </section>

            {result.recognised && result.jev && (
              <section aria-labelledby="jev-title" className="rounded-[16px] bg-white p-4 shadow-card">
                <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                  <h3 id="jev-title" className={heading}>
                    The AI helper’s read
                  </h3>
                  <p className="text-[12px] text-muted">Fills a field only where the rules were unsure</p>
                </div>
                <dl className="mt-2.5 grid grid-cols-[minmax(0,1fr)] gap-2 sm:grid-cols-[repeat(3,minmax(0,1fr))]">
                  {[['Sender', result.jev.sender], ['Employment', result.jev.employment], ['Fit to your targets', result.jev.relevance]].map(([label, row]) => (
                    <div key={label} className="rounded-xl bg-page px-3 py-2">
                      <dt className="text-[11.5px] text-muted">{label}</dt>
                      <dd className="mt-0.5 flex items-baseline justify-between gap-2 font-medium">
                        {row.value}
                        <span className="text-[12px] font-normal text-muted tabular-nums">{Math.round(row.confidence * 100)}%</span>
                      </dd>
                    </div>
                  ))}
                </dl>
              </section>
            )}

            {result.flags.length > 0 && (
              <section aria-labelledby="flags-title" className="rounded-[16px] bg-white p-4 shadow-card">
                <h3 id="flags-title" className={heading}>
                  Red flags
                </h3>
                <ul className="mt-2 divide-y divide-line">
                  {result.flags.map((flag) => (
                    <li key={flag.key} className="flex gap-2.5 py-2.5 first:pt-1 last:pb-0">
                      <span className="mt-px flex size-[18px] flex-none items-center justify-center rounded-full bg-amber-50 text-amber-700 ring-1 ring-amber-300">
                        <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round" aria-hidden="true">
                          <path d="M12 6v7m0 4.5v.5" />
                        </svg>
                      </span>
                      <div className="min-w-0">
                        <p className="font-medium">{flag.label}</p>
                        {flag.source && (
                          <p title={flag.source} className="mt-0.5 line-clamp-2 text-[12px] text-muted">
                            {flag.source}
                          </p>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>

          <div className={`space-y-6 border-line px-4 py-5 transition-opacity sm:px-6 lg:overflow-y-auto lg:border-l ${state.loading ? 'opacity-60' : ''}`}>
            {!result.recognised && (
              <section aria-labelledby="verdict-title" className="rounded-[18px] bg-page p-5">
                <p className={heading}>Recommendation</p>
                <h3 id="verdict-title" className="mt-1 text-[18px] leading-tight font-semibold tracking-[-0.01em]">
                  This does not look like a recruiter message
                </h3>
                <p className="mt-2 text-[12.5px] text-muted">
                  It names no role, employer, pay or job link, so there is no recommendation and no reply draft. If it is about a job, fill in the company or the role title and the rest follows.
                </p>
              </section>
            )}
            {result.recognised && <Verdict result={result} />}

            <section aria-labelledby="record-title" className={result.recognised ? '' : 'hidden'}>
              <h3 id="record-title" className={`mb-2.5 ${heading}`}>
                On record
              </h3>
              <Record
                result={result}
                company={company}
                onUse={(role) => {
                  edit('url', role.url)
                  if (!values.title.trim()) edit('title', role.title)
                }}
              />
            </section>

            {draft && (
            <section aria-labelledby="reply-title">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 id="reply-title" className={heading}>
                  Reply draft
                </h3>
                <Segmented
                  label="Reply draft"
                  value={tab}
                  options={kinds.filter(([kind]) => drafts[kind])}
                  onChange={(kind) => {
                    chosen.current = true
                    setTab(kind)
                  }}
                />
              </div>
              <textarea
                ref={reply}
                aria-label={`${kinds.find(([kind]) => kind === tab)[1]} reply`}
                rows={12}
                maxLength={4000}
                value={draft.text}
                onChange={(event) => (setCopied(false), setDrafts({ ...drafts, [tab]: { text: event.target.value, custom: true } }))}
                className={`mt-2.5 ${input} resize-y leading-[1.55]`}
              />
              <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-2">
                <p className="flex items-center gap-2 text-[12px] text-muted" role="status">
                  {draft.gate ? (
                    <>
                      <i className={`size-1.5 rounded-full ${draft.gate.passed ? 'bg-lime' : 'bg-amber-500'}`} />
                      {draft.gate.words} of {draft.gate.limit} words · {draft.gate.passed ? 'passes the style check' : 'fails the style check (length, claims, filler)'}
                    </>
                  ) : (
                    'Checking the wording…'
                  )}
                </p>
                {tab === result.recommended && !draft.custom && <span className="rounded-full bg-page px-2 py-0.5 text-[11px] font-medium text-muted">Suggested</span>}
                <span className="ml-auto flex items-center gap-3">
                  {draft.custom && (
                    <button type="button" onClick={() => setDrafts({ ...drafts, [tab]: result.drafts[tab] })} className="text-[12px] font-medium text-muted underline decoration-pill underline-offset-2 hover:text-ink">
                      Reset
                    </button>
                  )}
                  <button type="button" onClick={copy} className={`${quiet} min-w-[84px]`}>
                    {copied === 'done' ? 'Copied' : 'Copy'}
                  </button>
                </span>
              </div>
              {copied === 'failed' && (
                <p role="alert" className="mt-2.5 rounded-xl bg-amber-50 px-3.5 py-2.5 text-[12.5px] text-amber-900 ring-1 ring-amber-200">
                  Copy failed. The text is selected, so copy it from the keyboard.
                </p>
              )}
              {draft.gate && !draft.gate.passed && (
                <div role="alert" className="mt-2.5 rounded-xl bg-amber-50 px-3.5 py-3 text-[12.5px] text-amber-900 ring-1 ring-amber-200">
                  <ul className="list-disc space-y-1 pl-4">
                    {draft.gate.violations.map((violation) => (
                      <li key={violation}>{violation}</li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
            )}
          </div>
        </div>

        <footer className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line px-4 py-3 sm:px-6 sm:py-3.5">
          {state.notice ? (
            <p role="alert" className="w-full text-[12.5px] text-amber-800 lg:w-auto lg:max-w-[440px]">
              {state.notice}
            </p>
          ) : (
            <p className={`items-center gap-2 text-[12px] text-muted lg:flex ${company && !result.stored ? 'hidden' : 'flex w-full lg:w-auto'}`}>
              <i className={`size-1.5 flex-none rounded-full ${company && !result.stored ? 'bg-lime' : 'bg-amber-500'}`} />
              {result.stored
                ? `This message is already saved on ${result.stored.company}, ${result.stored.title}.`
                : company
                  ? 'The message and the reply are stored only in your local tracker.'
                  : 'Name the company to create a lead.'}
            </p>
          )}
          <div className="flex w-full flex-wrap items-center gap-2 sm:ml-auto sm:w-auto">
            {declining && (
              <>
                <button type="button" onClick={() => (copy(), onClose())} title="Copies the reply and keeps nothing" className={`${quiet} ${action}`}>
                  Copy, don’t track
                </button>
                <button
                  type="button"
                  disabled={!company || Boolean(state.saving) || state.loading}
                  title={company ? `Copies the reply and records ${attach && result.match ? attach.title : 'an application'} as declined, with no follow-up` : 'Name the company first'}
                  onClick={() => (copy(), save(attach && result.match ? attach : null, true))}
                  className={`${warm} ${action}`}
                >
                  {state.saving === 'decline' ? 'Logging…' : 'Copy and log as declined'}
                </button>
              </>
            )}
            {result.stored && (
              <button type="button" onClick={() => onSaved(result.stored)} className={`${primary} ${action}`}>
                Open the application
              </button>
            )}
            {attach && !result.stored && !declining && (
              <>
                {result.leads.length > 1 && (
                  <span className="relative w-full sm:w-56">
                    <select aria-label="Existing application" value={target} onChange={(event) => setTarget(event.target.value)} className={`${input} rounded-full`}>
                      {result.leads.map((lead) => (
                        <option key={lead.id} value={lead.id}>
                          {lead.title} ({lead.stage})
                        </option>
                      ))}
                    </select>
                  </span>
                )}
                <button
                  type="button"
                  disabled={Boolean(state.saving) || state.loading}
                  title={`Records a recruiter reply on ${attach.title}`}
                  onClick={() => save(attach)}
                  className={`${result.match ? warm : quiet} ${action}`}
                >
                  {state.saving === 'attach' ? 'Attaching…' : 'Attach to existing application'}
                </button>
              </>
            )}
            {!declining && (
              <button
                type="button"
                disabled={!company || Boolean(result.stored) || Boolean(state.saving) || state.loading}
                title={company ? 'Adds an application at the Recruiter stage' : 'Name the company first'}
                onClick={() => save(null)}
                className={`${attach && result.match ? quiet : warm} ${action}`}
              >
                {state.saving === 'create' ? 'Creating…' : 'Create application'}
              </button>
            )}
          </div>
        </footer>
      </div>
    </Modal>
  )
}

import { useEffect, useRef, useState } from 'react'
import { get, post } from './api'
import { Notice, input, primary, quiet } from './Modal'
import { Arrow, Gate, Segmented } from './ui'
import { ago, daysSince, short, today } from './stages'

export const statuses = {
  to_ask: ['To ask', 'bg-page text-ink'],
  asked: ['Asked', 'bg-amber-50 text-amber-900 ring-1 ring-amber-200 ring-inset'],
  agreed: ['Agreed to refer', 'bg-lime/25 text-[#365314] ring-1 ring-lime/70 ring-inset'],
  referred: ['Referred', 'bg-ink text-white'],
  no_reply: ['No reply', 'bg-page text-muted'],
  declined: ['Declined', 'bg-page text-muted line-through decoration-muted/50'],
}
const relationships = {
  colleague: ['Former colleague', 'Worked together at', 'Company'],
  alumni: ['Alumni', 'School', 'School'],
  second: ['2nd-degree', 'Connected via', 'A mutual connection'],
  recruiter: ['Recruiter', 'Context', 'How you know them'],
  first: ['1st-degree', 'Context', 'How you know them'],
  none: ['No known tie', 'Context', 'How you found them'],
}
const kinds = { colleague: 'Colleague', weak: 'Weak tie', recruiter: 'Recruiter', followup: 'Follow-up' }
const messages = {
  404: 'That contact was removed elsewhere. The latest list is loaded.',
  409: 'This company changed elsewhere. The latest version is loaded, so try again.',
  422: 'That was not accepted. The profile link must start with https:// and the date cannot be in the future.',
}
const blank = { name: '', relationship: 'colleague', via: '', url: '', status: 'to_ask', contactedOn: '', notes: '' }
const followUpAfter = 7
const link = 'font-semibold underline decoration-pill underline-offset-2 hover:decoration-ink'
const label = 'block text-[12px] font-medium text-muted'
const field = `mt-1 ${input}`
const address = (company, part) => `/companies/${encodeURIComponent(company.key)}/${part}`
const escape = (cancel) => (event) => {
  if (event.key !== 'Escape') return
  event.preventDefault()
  cancel()
}
export const warm = (referral) => ['agreed', 'referred'].includes(referral?.status)

export function ReferralChip({ referral, dark }) {
  const first = referral.name?.split(' ')[0]
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap ring-1 ring-inset ${
        dark ? 'bg-lime/15 text-lime ring-lime/40' : 'bg-lime/25 text-[#365314] ring-lime/70'
      }`}
    >
      <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="9" cy="8" r="4" />
        <path d="M2 21a7 7 0 0 1 14 0M17 11l2 2 4-4" />
      </svg>
      {referral.status === 'referred' ? (first ? `Referred by ${first}` : 'Referred') : first ? `${first} agreed to refer` : 'Agreed to refer'}
    </span>
  )
}

export function Avatar({ name }) {
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .map((word) => word[0])
  return (
    <span aria-hidden="true" className="flex size-8 flex-none items-center justify-center rounded-full bg-pill text-[11.5px] font-semibold tracking-[0.02em] text-ink/75 uppercase">
      {initials[0]}
      {initials.length > 1 && initials.at(-1)}
    </span>
  )
}

function ContactForm({ contact, saving, onSubmit, onCancel, onRemove }) {
  const [fields, setFields] = useState(contact ?? blank)
  const [confirming, setConfirming] = useState(false)
  const bind = (name) => ({ value: fields[name], onChange: (event) => setFields({ ...fields, [name]: event.target.value }) })
  return (
    <form
      aria-label={contact ? `Edit ${contact.name}` : 'Add a contact'}
      className="animate-rise rounded-[14px] p-3 shadow-[inset_0_0_0_1px_#0000001a]"
      onKeyDown={escape(onCancel)}
      onSubmit={(event) => {
        event.preventDefault()
        onSubmit(fields)
      }}
    >
      <div className="grid grid-cols-2 gap-x-2.5 gap-y-3">
        <label className={`${label} col-span-2`}>
          Name
          <input required autoFocus maxLength={120} className={field} {...bind('name')} />
        </label>
        <label className={label}>
          Relationship
          <select className={field} {...bind('relationship')}>
            {Object.entries(relationships).map(([key, [text]]) => (
              <option key={key} value={key}>
                {text}
              </option>
            ))}
          </select>
        </label>
        <label className={label}>
          {relationships[fields.relationship][1]}
          <input maxLength={120} placeholder={relationships[fields.relationship][2]} className={field} {...bind('via')} />
        </label>
        <label className={`${label} col-span-2`}>
          Profile link
          <input type="url" pattern="https://.+" title="A link that starts with https://" maxLength={500} placeholder="https://www.linkedin.com/in/…" className={field} {...bind('url')} />
        </label>
        <label className={label}>
          Status
          <select className={field} {...bind('status')}>
            {Object.entries(statuses).map(([key, [text]]) => (
              <option key={key} value={key}>
                {text}
              </option>
            ))}
          </select>
        </label>
        <label className={label}>
          Last contacted
          <input type="date" max={today()} className={field} {...bind('contactedOn')} />
        </label>
        <label className={`${label} col-span-2`}>
          Notes
          <textarea rows={2} maxLength={1000} placeholder="How you know them, what they said…" className={`${field} resize-y leading-[1.5]`} {...bind('notes')} />
        </label>
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
        {contact && (
          <span className="mr-auto flex items-center gap-3 text-[12px]">
            {confirming ? (
              <>
                <button type="button" onClick={() => setConfirming(false)} className={link}>
                  Keep
                </button>
                <button type="button" onClick={onRemove} className={`${link} text-red-700`}>
                  Remove
                </button>
              </>
            ) : (
              <button type="button" onClick={() => setConfirming(true)} className="font-medium text-muted hover:text-ink">
                Remove contact
              </button>
            )}
          </span>
        )}
        <button type="button" onClick={onCancel} className={quiet}>
          Cancel
        </button>
        <button disabled={saving} className={`${primary} disabled:opacity-60`}>
          {contact ? 'Save' : 'Add contact'}
        </button>
      </div>
    </form>
  )
}

export function Drafts({ company, contact, roles, from = (role) => `${address(company, 'drafts')}?contact=${contact.id}&role=${encodeURIComponent(role)}` }) {
  const [role, setRole] = useState(roles[0].id)
  const [state, setState] = useState({ loading: true })
  const [kind, setKind] = useState(null)
  const [edits, setEdits] = useState({})
  const [gates, setGates] = useState({})
  const [copied, setCopied] = useState(false)
  const area = useRef(null)

  const load = () => {
    setState({ loading: true })
    get(from(role)).then(
      (data) => {
        setState({ data })
        setEdits({})
        setGates({})
        setKind((current) => (data.drafts.some((item) => item.kind === current) ? current : data.suggested))
      },
      (error) => setState({ error }),
    )
  }
  useEffect(load, [role, contact.relationship, contact.via, contact.status, contact.name])

  const draft = state.data?.drafts.find((item) => item.kind === kind)
  const text = edits[kind] ?? draft?.text ?? ''
  const edited = draft && text !== draft.text
  useEffect(() => {
    if (!edited) return
    const timer = setTimeout(
      () => post(address(company, 'drafts'), { text }).then(({ gate }) => setGates((current) => ({ ...current, [kind]: { text, gate } })), () => {}),
      350,
    )
    return () => clearTimeout(timer)
  }, [text, edited])
  const gate = edited ? gates[kind]?.text === text && gates[kind].gate : draft?.gate

  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
    } catch {
      area.current.select()
      document.execCommand('copy')
    }
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div className="mt-3 animate-rise rounded-[14px] bg-page p-3">
      <label className={roles.length > 1 ? label : 'hidden'}>
        Role to name
        <select value={role} onChange={(event) => setRole(event.target.value)} className={`${field} bg-white`}>
          {roles.map((item) => (
            <option key={item.id} value={item.id}>
              {item.title}
            </option>
          ))}
        </select>
      </label>
      {state.loading ? (
        <div aria-busy="true" aria-label="Writing drafts" className={roles.length > 1 ? 'mt-3' : ''}>
          <div className="skeleton h-7 w-56" />
          <div className="skeleton mt-2.5 h-48" />
        </div>
      ) : state.error ? (
        <p role="alert" className="mt-3 text-[12.5px] text-muted">
          Couldn’t write the drafts.{' '}
          <button onClick={load} className={`text-ink ${link}`}>
            Try again
          </button>
        </p>
      ) : (
        <>
          <div className={`${roles.length > 1 ? 'mt-3' : ''} flex flex-wrap items-center justify-between gap-2`}>
            <Segmented label="Draft" value={kind} options={state.data.drafts.map((item) => [item.kind, kinds[item.kind]])} onChange={setKind} />
            {edited && (
              <button onClick={() => setEdits({ ...edits, [kind]: undefined })} className={`text-[12px] ${link}`}>
                Reset draft
              </button>
            )}
          </div>
          <textarea
            ref={area}
            aria-label={`${draft.label} draft to ${contact.name}`}
            rows={13}
            value={text}
            onChange={(event) => {
              setCopied(false)
              setEdits({ ...edits, [kind]: event.target.value })
            }}
            className={`${input} mt-2.5 resize-y bg-white leading-[1.55]`}
          />
          {gate && !gate.passed && (
            <ul className="mt-2 list-disc space-y-0.5 rounded-xl bg-amber-50 py-2 pr-3 pl-7 text-[12px] text-amber-900 ring-1 ring-amber-200">
              {gate.violations.map((violation) => (
                <li key={violation}>{violation}</li>
              ))}
            </ul>
          )}
          <div className="mt-2.5 flex items-center justify-between gap-3">
            <span className="flex min-w-0 items-center gap-2 text-[12px] text-muted">
              {gate ? <Gate gate={gate} /> : <span>Checking wording…</span>}
              <span className="truncate">{text.trim().split(/\s+/).filter(Boolean).length} words</span>
            </span>
            <button onClick={copy} className={`${primary} flex-none`}>
              {copied ? 'Copied' : 'Copy draft'}
            </button>
          </div>
          <p role="status" className="sr-only">
            {copied && 'Draft copied to the clipboard'}
          </p>
          <p className="mt-2.5 border-t border-ink/[0.07] pt-2.5 text-[12px] text-muted">
            The two lines about you are copied from your master résumé’s headline and summary. Nothing is sent from here: paste it where you message {contact.name.split(' ')[0]}.
          </p>
        </>
      )}
    </div>
  )
}

function Contact({ company, contact, roles, drafting, onDraft, onEdit, onSave }) {
  const [text, tone] = statuses[contact.status]
  const waited = contact.contactedOn && daysSince(contact.contactedOn)
  const [relationship, connective] = relationships[contact.relationship]
  return (
    <li className="py-3 first:pt-0 last:pb-0">
      <div className="flex items-start gap-2.5">
        <Avatar name={contact.name} />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            {contact.url ? (
              <a href={contact.url} target="_blank" rel="noopener" className="flex min-w-0 items-center gap-1.5 font-semibold hover:underline">
                <span className="truncate">{contact.name}</span>
                <span className="text-muted">
                  <Arrow />
                </span>
                <span className="sr-only"> profile, opens in a new tab</span>
              </a>
            ) : (
              <b className="min-w-0 truncate font-semibold">{contact.name}</b>
            )}
            <label className={`relative ml-auto flex flex-none items-center gap-1 rounded-full py-0.5 pr-2 pl-2.5 text-[11px] font-semibold whitespace-nowrap has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-ink ${tone}`}>
              {text}
              <svg width="8" height="8" viewBox="0 0 8 8" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="m1 2.5 3 3 3-3" />
              </svg>
              <select
                id={`status-${contact.id}`}
                aria-label={`Referral status of ${contact.name}`}
                value={contact.status}
                onChange={(event) =>
                  onSave({ ...contact, status: event.target.value, contactedOn: event.target.value === 'asked' ? today() : contact.contactedOn }, true)
                }
                className="absolute inset-0 cursor-pointer opacity-0"
              >
                {Object.entries(statuses).map(([key, [option]]) => (
                  <option key={key} value={key}>
                    {option}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p className="truncate text-[12px] text-muted">
            {relationship}
            {contact.via && (contact.relationship === 'second' ? ` via ${contact.via}` : ` · ${contact.via}`)}
            <span className="sr-only">{contact.via && `, ${connective.toLowerCase()} ${contact.via}`}</span>
          </p>
          {contact.notes && <p className="mt-1.5 text-[12.5px] leading-[1.45] break-words whitespace-pre-line">{contact.notes}</p>}
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[12px]">
            {roles.length > 0 && (
              <button id={`draft-${contact.id}`} aria-expanded={drafting} onClick={onDraft} className={link}>
                {drafting ? 'Hide drafts' : 'Draft a request'}
                <span className="sr-only"> to {contact.name}</span>
              </button>
            )}
            <button id={`edit-${contact.id}`} onClick={onEdit} className="font-medium text-muted hover:text-ink">
              Edit<span className="sr-only"> {contact.name}</span>
            </button>
            <span className="ml-auto flex items-center gap-2 text-muted">
              {contact.status === 'asked' && waited >= followUpAfter && (
                <span className="inline-flex items-center gap-1 rounded-full bg-orange-50 px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap text-orange-800 ring-1 ring-orange-200">
                  <i className="warm-gradient size-1.5 rounded-full" />
                  Follow up
                </span>
              )}
              {contact.contactedOn ? `${short(contact.contactedOn)} · ${ago(waited)}` : 'Not contacted yet'}
            </span>
          </div>
        </div>
      </div>
      {drafting && <Drafts company={company} contact={contact} roles={roles} />}
    </li>
  )
}

function Schools({ current, onSaved, onCancel }) {
  const [value, setValue] = useState(current.join(', '))
  const [failed, setFailed] = useState(false)
  async function save(event) {
    event.preventDefault()
    setFailed(false)
    const schools = value
      .split(',')
      .map((school) => school.trim())
      .filter(Boolean)
    const preferences = await get('/preferences').catch(() => ({}))
    post('/preferences', { version: preferences.version ?? 0, schools }).then(onSaved, () => setFailed(true))
  }
  return (
    <form onSubmit={save} onKeyDown={escape(onCancel)} className="mt-3 animate-rise rounded-[14px] p-3 shadow-[inset_0_0_0_1px_#0000001a]">
      <label className={label}>
        Your schools, separated by commas
        <input autoFocus maxLength={500} value={value} onChange={(event) => setValue(event.target.value)} placeholder="State University, Tech Institute" className={field} />
      </label>
      {failed && (
        <p role="alert" className="mt-2 text-[12px] text-amber-900">
          Couldn’t save. Use up to 5 names of at most 100 characters.
        </p>
      )}
      <div className="mt-3 flex items-center justify-between gap-2">
        <span className="text-[12px] text-muted">Kept on this computer only.</span>
        <span className="flex gap-2">
          <button type="button" onClick={onCancel} className={quiet}>
            Cancel
          </button>
          <button className={primary}>Save</button>
        </span>
      </div>
    </form>
  )
}

export default function Referrals({ company, onChange }) {
  const [editing, setEditing] = useState(null)
  const [drafting, setDrafting] = useState(null)
  const [schooling, setSchooling] = useState(false)
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState(null)
  const [local, setLocal] = useState({})
  const refocus = useRef(null)
  const version = useRef(company.version)
  const waiting = useRef(0)
  const queue = useRef(Promise.resolve())
  const { referral } = company
  const contacts = company.contacts.map((contact) => local[contact.id] ?? contact)
  const roles = [...company.openRoles.roles, ...company.leads].filter((role, index, all) => role.url && all.findIndex((other) => other.url === role.url) === index)

  useEffect(() => {
    if (!waiting.current) version.current = company.version
  }, [company.version])
  useEffect(() => {
    if (editing) return
    document.getElementById(refocus.current)?.focus()
    refocus.current = null
  }, [editing])

  // saves run one at a time, each on the version the previous one returned, so a second change made before the first lands is not lost
  function save(body, shown) {
    if (shown) setLocal((current) => ({ ...current, [body.id]: body }))
    waiting.current += 1
    setSaving(true)
    setNotice(null)
    queue.current = queue.current
      .then(() => post(address(company, 'contacts'), { ...body, version: version.current }))
      .then(
        (saved) => void (version.current = saved.version),
        (error) => messages[error.status] ?? 'Could not save that change. Try again.',
      )
      .then(async (failure) => {
        waiting.current -= 1
        if (failure) setNotice(failure)
        if (waiting.current) return failure
        const rows = await onChange()
        if (waiting.current) return failure
        version.current = rows?.find((row) => row.key === company.key)?.version ?? version.current
        setLocal({})
        setSaving(false)
        return failure
      })
    return queue.current
  }
  const submit = (body) => save(body).then((failure) => failure || close())
  function open(id) {
    refocus.current = id === 'new' ? 'referral-add' : `edit-${id}`
    setEditing(id)
  }
  const close = () => setEditing(null)

  return (
    <>
      <div className="flex flex-wrap gap-2">
        <a href={referral.search} target="_blank" rel="noopener" className={`${primary} inline-flex items-center gap-1.5`}>
          Find people you know
          <Arrow />
        </a>
        {referral.alumni.map(({ school, url }) => (
          <a key={school} href={url} target="_blank" rel="noopener" className={`${quiet} inline-flex max-w-full items-center gap-1.5`}>
            <span className="truncate">{school} alumni</span>
            <Arrow />
          </a>
        ))}
      </div>
      <p className="mt-2.5 text-[12px] text-muted">
        Opens LinkedIn search in your browser. Find people you know: your 1st- and 2nd-degree connections whose profiles mention {company.name}, now or in the past.
        {referral.alumni.length > 0 && ' School links search everyone who mentions both.'} This app never contacts LinkedIn.{' '}
        {!schooling && (
          <button id="referral-schools" onClick={() => setSchooling(true)} className={`text-ink ${link}`}>
            {referral.alumni.length ? 'Edit schools' : 'Add your schools'}
          </button>
        )}
        {!schooling && !referral.alumni.length && ' for an alumni search.'}
      </p>
      {schooling && (
        <Schools
          current={referral.alumni.map(({ school }) => school)}
          onCancel={() => setSchooling(false)}
          onSaved={() => onChange().then(() => setSchooling(false))}
        />
      )}

      <div className="mt-4 border-t border-line pt-4">
        <div className="mb-3 empty:hidden">
          <Notice>{notice}</Notice>
        </div>
        {contacts.length > 0 && (
          <ul className="mb-3 divide-y divide-line">
            {contacts.map((contact) =>
              editing === contact.id ? (
                <li key={contact.id} className="py-3 first:pt-0 last:pb-0">
                  <ContactForm
                    contact={contact}
                    saving={saving}
                    onSubmit={(fields) => submit({ ...fields, id: contact.id })}
                    onCancel={close}
                    onRemove={() => {
                      refocus.current = 'referral-add'
                      submit({ id: contact.id, deleted: true })
                    }}
                  />
                </li>
              ) : (
                <Contact
                  key={contact.id}
                  company={company}
                  contact={contact}
                  roles={roles}
                  drafting={drafting === contact.id}
                  onDraft={() => setDrafting(drafting === contact.id ? null : contact.id)}
                  onEdit={() => open(contact.id)}
                  onSave={save}
                />
              ),
            )}
          </ul>
        )}
        {editing === 'new' ? (
          <ContactForm saving={saving} onSubmit={submit} onCancel={close} />
        ) : (
          <div className="flex items-center justify-between gap-3">
            <span className="text-[12px] text-muted">
              {contacts.length
                ? roles.length
                  ? 'Kept on this computer only.'
                  : 'Drafts name a specific role. Add one below to draft a request.'
                : 'No contacts yet. Record who you find and track the ask here.'}
            </span>
            <button id="referral-add" onClick={() => open('new')} className={`${quiet} flex-none`}>
              Add a contact
            </button>
          </div>
        )}
      </div>
    </>
  )
}

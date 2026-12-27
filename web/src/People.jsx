import { useEffect, useRef, useState } from 'react'
import Info from './Info'
import { get, importNetwork, post, useResource } from './api'
import { connections } from './Known'
import ConfirmAction from './Confirm'
import Modal, { Close, Notice, input, primary, quiet } from './Modal'
import { Avatar, Drafts, statuses } from './Referrals'
import { poll } from './prep/shared'
import { short } from './stages'
import { Arrow, Card, Failure, heading, link } from './ui'

const pill = 'inline-flex items-center gap-1.5 rounded-full bg-page px-2 py-0.5 text-[11px] font-medium whitespace-nowrap'
const remembered = 'people-role'
const query = () => new URLSearchParams(location.hash.split('?')[1] ?? '')
const plural = (count, word) => `${count} ${word === 'person' && count !== 1 ? 'people' : word + (count === 1 ? '' : 's')}`
const ties = {
  messaged: ['Messaged before', 'bg-lime/25 text-[#1f4a63] ring-1 ring-lime/70 ring-inset'],
  connected: ['1st degree', 'bg-ink text-white'],
  colleague: ['Former colleague', 'bg-sky-50 text-sky-900 ring-1 ring-sky-200 ring-inset'],
  alumni: ['Alumni', 'bg-violet-50 text-violet-900 ring-1 ring-violet-200 ring-inset'],
  second: ['2nd degree', 'bg-page text-ink'],
}
const kinds = { engineer: 'Engineer', manager: 'Manager', recruiter: 'Recruiter', other: 'Other role' }
const groups = [
  ['known', 'Already connected'],
  ['team', 'On the team'],
  ['colleague', 'Former colleagues'],
  ['alumni', 'Alumni'],
  ['recruiter', 'Recruiters, ask last'],
]

// runs on the LinkedIn page, so it may use nothing from this module
function send(origin) {
  const seen = new Set()
  const lines = []
  for (const anchor of document.querySelectorAll('a[href*="/in/"]')) {
    const url = anchor.href.split(/[?#]/)[0].replace(/\/$/, '')
    if (!/^https:\/\/([a-z]{2,3}\.)?linkedin\.com\/in\/[^/]+$/i.test(url) || seen.has(url)) continue
    const name = ((anchor.querySelector('span[aria-hidden=true]') || anchor).innerText || '').trim().split('\n')[0].trim()
    if (!name || /^(view|linkedin member)\b/i.test(name)) continue
    const card = anchor.closest('li, .org-people-profile-card, .artdeco-card') || anchor.parentElement
    const rows = card.innerText.split('\n').map((line) => line.trim()).filter(Boolean)
    const degree = (rows.join(' ').match(/\b(1st|2nd|3rd)\b/) || [''])[0]
    const headline = rows.find((line) => !line.includes(name) && !/^[•·]?\s*(1st|2nd|3rd\+?)$|degree connection$|^view\b.*profile|^(connect|message|follow|pending|status is \w+)$|mutual connection|followers$/i.test(line)) || ''
    seen.add(url)
    lines.push([name, headline, url, degree].map((value) => value.replace(/\s+/g, ' ').slice(0, 300)).join('\t'))
  }
  if (!lines.length) return alert('No people found here. Open a LinkedIn people search or a company’s People page, then click again.')
  const sent = { url: location.href.split('#')[0].slice(0, 2048), page: document.title.slice(0, 300), text: lines.slice(0, 50).join('\n').slice(0, 20000) }
  // a site whose content security policy limits form-action blocks the post, so the people go in the app's address instead
  const blocked = (event) => {
    if (event.effectiveDirective !== 'form-action') return
    document.removeEventListener('securitypolicyviolation', blocked)
    const tab = open(origin + '/#people?' + new URLSearchParams({ people: sent.text.slice(0, 6000) }), '_blank')
    if (tab) tab.opener = null
    else alert('This site blocked sending the list. Copy the names and paste them into Jobbuffet’s People page.')
  }
  document.addEventListener('securitypolicyviolation', blocked)
  setTimeout(() => document.removeEventListener('securitypolicyviolation', blocked), 5000)
  const form = Object.assign(document.createElement('form'), {
    method: 'post',
    action: origin + '/capture/people',
    target: '_blank',
    rel: 'noopener noreferrer',
    acceptCharset: 'UTF-8',
  })
  for (const [name, value] of Object.entries(sent)) form.append(Object.assign(document.createElement('input'), { type: 'hidden', name, value }))
  document.body.append(form)
  form.submit()
  form.remove()
}

export const bookmarklet = (origin) => 'javascript:' + encodeURIComponent(`(${send})(${JSON.stringify(origin)})`)

function Dot({ className }) {
  return <i aria-hidden="true" className={`size-1.5 flex-none rounded-full ${className}`} />
}

export function Summary({ overview }) {
  const { roles } = overview
  const referred = roles.filter((role) => ['agreed', 'referred'].includes(role.status)).length
  const asked = roles.reduce((sum, role) => sum + role.asked, 0)
  const due = roles.filter((role) => role.due).length
  if (!referred && !asked && !due) return null
  return (
    <p className="text-meta text-muted">
      <b className="text-ink">{referred}</b> of {plural(roles.length, 'role')} referred · <b className="text-ink">{asked}</b> asks waiting · <b className="text-ink">{due}</b> follow-ups due
    </p>
  )
}

function TeamRead({ role, reload }) {
  const { read } = role
  const [run, setRun] = useState(null)
  const path = `/people/read/${encodeURIComponent(role.id)}`
  const [asked, setAsked] = useState(null)
  const open = role.llm && role.text && read.source !== 'ai'
  // on its own only while the fit read's switch is on; otherwise once per press
  const wanted = open && (role.auto || asked === path)
  useEffect(() => {
    if (!wanted) return
    let live = true
    setRun({ state: 'running' })
    post(path, {})
      .then(() => poll(path))
      .then(
        (found) => live && (found.state === 'done' ? reload() : setRun(found)),
        (error) => live && setRun({ state: 'failed', error: error.body?.error ?? 'Couldn’t reach the server.' }),
      )
    return () => {
      live = false
    }
  }, [path, wanted, reload])
  const facts = [
    ['Team', read.team],
    ['Organisation', read.org],
    ['Product area', read.product],
    ['Likely hiring manager', read.manager],
    ['Level', read.seniority],
  ].filter(([, value]) => value)
  const note = !role.text
    ? 'No posting text is saved for this role, so the read uses the title alone.'
    : !role.llm
      ? (
          <>
            Turn on AI for a fuller read, in{' '}
            <a href="#settings" className={link}>
              Settings
            </a>
            .
          </>
        )
      : run?.state === 'running'
        ? 'Reading the team from the posting…'
        : run?.state === 'failed' && `The AI read failed, so this one uses the posting’s own words. ${run.error}`
  return (
    <div className="mt-4 rounded-xl bg-page px-3.5 py-3">
      <h3 className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <span className={heading}>The team this role is on</span>
        {read.source === 'ai' ? (
          <span className="flex items-center gap-2 text-[11.5px] text-muted">
            <b className="warm-gradient rounded-full px-1.5 py-px text-[10px] font-bold tracking-wide text-[#2b1d05] uppercase">AI read</b>
            {read.model}
          </span>
        ) : (
          <span className={`${pill} bg-white`}>Keyword read</span>
        )}
      </h3>
      {facts.length ? (
        <dl className="mt-2.5 grid grid-cols-2 gap-x-5 gap-y-2.5 md:grid-cols-3">
          {facts.map(([label, value]) => (
            <div key={label} className="min-w-0">
              <dt className="text-[11.5px] text-muted">{label}</dt>
              <dd className="mt-px font-medium break-words">{value}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <p className="mt-1.5 text-muted">The posting doesn’t name a team. The searches use the company and the title.</p>
      )}
      {read.keywords.length > 0 && (
        <p className="mt-3 flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-[11.5px] text-muted">Headline words</span>
          {read.keywords.map((word) => (
            <span key={word} className={`${pill} bg-white`}>
              {word}
            </span>
          ))}
        </p>
      )}
      {read.evidence && <p className="mt-3 border-l-2 border-line pl-3 text-[12.5px] text-muted">“{read.evidence}”</p>}
      {open && !wanted && (
        <button type="button" onClick={() => setAsked(path)} className={`${quiet} mt-2.5 bg-white py-1.5 text-[12.5px]`}>
          Read with AI
        </button>
      )}
      {note && (
        <p role="status" className={`mt-2.5 border-t border-line pt-2 text-[12px] ${run?.state === 'failed' ? 'text-amber-900' : 'text-muted'}`}>
          {note}
        </p>
      )}
    </div>
  )
}

function Tie({ tie }) {
  const [text, tone] = ties[tie]
  return <span className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap ${tone}`}>{text}</span>
}

function Status({ person, onChange }) {
  const [status, setStatus] = useState(person.outcome.status)
  useEffect(() => setStatus(person.outcome.status), [person.outcome.status])
  const [text, tone] = statuses[status]
  return (
    <label className={`relative flex flex-none items-center gap-1 rounded-full py-0.5 pr-2 pl-2.5 text-[11px] font-semibold whitespace-nowrap has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-ink ${tone}`}>
      {text}
      <svg width="8" height="8" viewBox="0 0 8 8" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="m1 2.5 3 3 3-3" />
      </svg>
      <select
        aria-label={`Outcome with ${person.name} for this role`}
        value={status}
        onChange={(event) => {
          setStatus(event.target.value)
          onChange({ action: 'status', status: event.target.value })
        }}
        className="absolute inset-0 cursor-pointer opacity-0"
      >
        {Object.entries(statuses).map(([key, [option]]) => (
          <option key={key} value={key}>
            {option}
          </option>
        ))}
      </select>
    </label>
  )
}

function PersonForm({ person, onSave, onCancel }) {
  return (
    <form
      className="mt-3 grid animate-rise gap-2 rounded-xl bg-page p-3"
      onSubmit={(event) => {
        event.preventDefault()
        const fields = Object.fromEntries([...new FormData(event.target)].map(([name, value]) => [name, value.trim()]))
        onSave({ action: 'edit', ...fields }).then((ok) => ok && onCancel())
      }}
    >
      {[
        ['name', 'Name', { required: true, maxLength: 120 }],
        ['headline', 'Headline', { maxLength: 200, placeholder: 'Their job, such as Staff Engineer, Search' }],
        ['url', 'LinkedIn profile', { type: 'url', placeholder: 'https://www.linkedin.com/in/…', pattern: person.url && !/linkedin\.com\/in\//.test(person.url) ? undefined : 'https?://([a-z]+\\.)?linkedin\\.com/in/[^\\/?#]+.*', title: 'A linkedin.com/in/ link' }],
      ].map(([name, label, props]) => (
        <label key={name} className="text-[11.5px] text-muted">
          {label}
          <input name={name} defaultValue={person[name]} autoFocus={name === 'name'} className={`mt-1 ${input} bg-white`} {...props} />
        </label>
      ))}
      <div className="mt-1 flex justify-end gap-2">
        <button type="button" onClick={onCancel} className={`${quiet} bg-white`}>
          Cancel
        </button>
        <button className={primary}>Save</button>
      </div>
    </form>
  )
}

function Person({ role, person, step, open, onToggle, onOutcome, onPerson }) {
  const { outcome } = person
  const [drafting, setDrafting] = useState(false)
  const [editing, setEditing] = useState(false)
  const asked = outcome.status === 'asked' && outcome.on
  const nudges = outcome.followed?.length ?? 0
  return (
    <li className="py-3.5 first:pt-0 last:pb-0">
      <div className="flex items-start gap-3">
        <span className="relative">
          <Avatar name={person.name} />
          {step && (
            <b aria-hidden="true" className="warm-gradient absolute -right-1.5 -bottom-1.5 flex size-[18px] items-center justify-center rounded-full text-[10px] text-[#2b1d05] ring-2 ring-white">
              {step}
            </b>
          )}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            {step && <span className="sr-only">Step {step}:</span>}
            {person.url ? (
              <a href={person.url} target="_blank" rel="noopener noreferrer" className="flex min-w-0 items-center gap-1.5 font-semibold hover:underline">
                <span className="truncate">{person.name}</span>
                <span className="text-muted">
                  <Arrow />
                </span>
                <span className="sr-only"> LinkedIn profile, opens in a new tab</span>
              </a>
            ) : (
              <b className="min-w-0 truncate font-semibold">{person.name}</b>
            )}
            <span className="ml-auto">
              <Status person={person} onChange={onOutcome} />
            </span>
          </div>
          <p className="truncate text-[12px] text-muted" title={person.headline}>
            {person.headline || kinds[person.kind]}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            {person.team && <span className="rounded-full bg-orange-50 px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap text-orange-800 ring-1 ring-orange-200 ring-inset">On the team</span>}
            <span className={pill}>{kinds[person.kind]}</span>
            {person.ties.map((tie) => (
              <Tie key={tie} tie={tie} />
            ))}
          </div>
          {open && (
            <ul aria-label={`Why ${person.name} ranks here`} className="mt-2.5 animate-rise space-y-1 rounded-xl bg-page px-3 py-2.5 text-[12.5px]">
              {person.reasons.map((reason) => (
                <li key={reason} className="flex gap-2">
                  <Dot className="mt-[7px] bg-muted/60" />
                  {reason}
                </li>
              ))}
              {outcome.inherited && <li className="text-muted">Status carried over from this company’s contacts, recorded before roles were tracked.</li>}
            </ul>
          )}
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[12px]">
            <button aria-expanded={open} onClick={onToggle} className="font-medium text-muted hover:text-ink">
              {open ? 'Hide reasons' : 'Why here'}
              <span className="sr-only"> for {person.name}</span>
            </button>
            {role.url && (
              <button aria-expanded={drafting} onClick={() => setDrafting(!drafting)} className={link}>
                {drafting ? 'Hide drafts' : outcome.status === 'asked' ? 'Draft a follow-up' : 'Draft a request'}
                <span className="sr-only"> to {person.name}</span>
              </button>
            )}
            {outcome.status === 'to_ask' && (
              <button onClick={() => onOutcome({ action: 'status', status: 'asked' })} className="font-medium text-muted hover:text-ink">
                Mark asked<span className="sr-only"> {person.name}</span>
              </button>
            )}
            <button aria-expanded={editing} onClick={() => setEditing(!editing)} className="font-medium text-muted hover:text-ink">
              Edit<span className="sr-only"> {person.name}</span>
            </button>
            <ConfirmAction question={`Remove from ${role.company}?`} action="Remove" label={`Remove ${person.name}`} onConfirm={() => onPerson({ action: 'remove' })}>
              Remove
            </ConfirmAction>
            {asked && !outcome.inherited && (
              <span className="ml-auto flex flex-wrap items-center justify-end gap-2 text-muted">
                Asked {short(outcome.on)}
                {nudges > 0 && ` · ${plural(nudges, 'follow-up')}`}
                {nudges < 2 && (
                  <button onClick={() => onOutcome({ action: 'followed' })} className="rounded-full bg-page px-2.5 py-0.5 font-semibold text-ink transition-colors hover:bg-pill">
                    Sent a follow-up
                  </button>
                )}
              </span>
            )}
          </div>
        </div>
      </div>
      {editing && <PersonForm person={person} onSave={onPerson} onCancel={() => setEditing(false)} />}
      {drafting && (
        <Drafts
          company={{ key: role.company_key }}
          contact={{ ...person, status: outcome.status, contactedOn: outcome.on }}
          roles={[role]}
          from={() => `/people/drafts/${encodeURIComponent(role.id)}?contact=${person.id}`}
        />
      )}
    </li>
  )
}

function Plan({ role, onOutcome, onPerson }) {
  const [open, setOpen] = useState(null)
  const byId = Object.fromEntries(role.people.map((person) => [person.id, person]))
  const steps = role.plan.steps
  const numbered = Object.fromEntries(steps.flatMap((step, index) => step.people.map((id) => [id, index + 1])))
  const winner = byId[role.plan.done]
  const row = (person) => (
    <Person
      key={person.id}
      role={role}
      person={person}
      step={numbered[person.id]}
      open={open === person.id}
      onToggle={() => setOpen(open === person.id ? null : person.id)}
      onOutcome={(change) => onOutcome(person, change)}
      onPerson={(change) => onPerson(person, change)}
    />
  )
  return (
    <Card>
      <h3 className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-[14px] font-semibold">
        Who to ask, in order
        {role.people.length > 0 && <span className="text-[12px] font-medium text-muted">{plural(role.people.length, 'person')} at {role.company}</span>}
      </h3>
      {!role.people.length ? (
        <div className="mt-3 rounded-xl bg-page px-4 py-6 text-center">
          <p className="font-semibold">No one picked to ask at {role.company} yet</p>
          <p className="mx-auto mt-1 max-w-[46ch] text-[12.5px] text-muted">
            {role.nearby.length ? 'Add someone from the list above, or paste' : 'Search LinkedIn, then paste'} a profile link under Add people.
          </p>
        </div>
      ) : winner ? (
        <p className="mt-3 flex items-center gap-2.5 rounded-xl bg-lime/20 px-3.5 py-3 font-medium text-[#1f4a63] ring-1 ring-lime/60 ring-inset">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="m5 12.5 4.5 4.5L19 7.5" />
          </svg>
          {winner.name} {winner.outcome.status === 'referred' ? 'referred you' : 'agreed to refer you'}. No one else needs asking for this role.
        </p>
      ) : (
        <ol className="mt-3 grid gap-2 sm:grid-cols-2">
          {steps.map((step, index) => (
            <li key={step.when} className="flex gap-3 rounded-xl bg-page px-3 py-2.5">
              <b className={`flex size-6 flex-none items-center justify-center rounded-full text-[11.5px] ${index ? 'bg-white text-ink shadow-card' : 'warm-gradient text-[#2b1d05]'}`}>{index + 1}</b>
              <div className="min-w-0">
                <p className="text-[12px] font-semibold">
                  {step.when}: <span className="font-medium">{step.people.map((id) => byId[id].name.split(' ')[0]).join(' and ')}</span>
                </p>
                <p className="mt-0.5 text-[12px] leading-[1.4] text-muted">{step.why}</p>
              </div>
            </li>
          ))}
        </ol>
      )}
      {role.people.length > 0 && <ul className="mt-4 divide-y divide-line border-t border-line pt-4">{role.people.map(row)}</ul>}
    </Card>
  )
}

function Searches({ role }) {
  return (
    <Card>
      <h3 className="text-[14px] font-semibold">
        Search LinkedIn
        <Info label="these searches">They open LinkedIn in your browser. This app never contacts LinkedIn itself.</Info>
      </h3>
      {groups.map(([group, title]) => {
        const links = role.searches.filter((search) => search.group === group)
        return (
          links.length > 0 && (
            <section key={group} className="mt-3.5">
              <h4 className={heading}>{title}</h4>
              <ul className="mt-1.5 flex flex-col gap-1">
                {links.map((search) => (
                  <li key={search.label}>
                    <a
                      href={search.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      onClick={() => localStorage.setItem(remembered, role.id)}
                      className="flex items-center gap-2 rounded-xl bg-page px-3 py-2 transition-colors hover:bg-pill"
                    >
                      <span className="min-w-0 flex-1 font-medium">{search.label}</span>
                      <span className="flex-none text-[11.5px] text-muted">{search.note}</span>
                      <Arrow />
                      <span className="sr-only"> (LinkedIn, opens in a new tab)</span>
                    </a>
                  </li>
                ))}
              </ul>
            </section>
          )
        )
      })}
      {!role.searches.some((search) => search.group === 'alumni') && (
        <p className="mt-3 text-[12px] text-muted">
          Add your schools on a company in{' '}
          <a href="#companies" className={link}>
            Companies
          </a>{' '}
          for alumni searches.
        </p>
      )}
    </Card>
  )
}

function Preview({ people, chosen, onChoose }) {
  return (
    <ul className="max-h-[320px] divide-y divide-line overflow-y-auto rounded-xl shadow-[inset_0_0_0_1px_#0000000f]">
      {people.map((person, index) => (
        <li key={person.url || person.name}>
          <label className="flex cursor-pointer items-center gap-3 px-3 py-2.5">
            <input type="checkbox" checked={chosen.has(index)} onChange={() => onChoose(index)} className="size-4 flex-none accent-ink" />
            <span className="min-w-0 flex-1">
              <b className="block truncate font-semibold">{person.name}</b>
              <span className="block truncate text-[12px] text-muted">{person.headline || 'No headline'}</span>
            </span>
            {person.degree && <span className={pill}>{person.degree}</span>}
          </label>
        </li>
      ))}
    </ul>
  )
}

function Capture({ role, onAdd }) {
  const [text, setText] = useState('')
  const [found, setFound] = useState(null)
  const [chosen, setChosen] = useState(new Set())
  useEffect(() => {
    if (!text.trim()) return setFound(null)
    const timer = setTimeout(
      () =>
        post('/people/parse', { text }).then(({ people }) => {
          setFound(people)
          setChosen(new Set(people.map((_, index) => index)))
        }),
      300,
    )
    return () => clearTimeout(timer)
  }, [text])
  const picked = (found ?? []).filter((_, index) => chosen.has(index))
  return (
    <Card>
      <h3 className="text-[14px] font-semibold">Add people</h3>
      <form
        className="mt-2"
        onSubmit={(event) => {
          event.preventDefault()
          onAdd(picked, 'paste').then((ok) => ok && setText(''))
        }}
      >
        <label className="block text-[12px] font-medium text-muted">
          Paste names or profile links
          <textarea
            value={text}
            rows={3}
            maxLength={20000}
            onChange={(event) => setText(event.target.value)}
            placeholder={'Name, headline, https://www.linkedin.com/in/…\nOne person per line, or just the profile links'}
            className={`mt-1 resize-y ${input}`}
          />
        </label>
        {found && (
          <div className="mt-3">
            {found.length ? (
              <Preview people={found} chosen={chosen} onChoose={(index) => setChosen((current) => new Set(current.has(index) ? [...current].filter((i) => i !== index) : [...current, index]))} />
            ) : (
              <p className="text-[12.5px] text-muted">No names or linkedin.com/in/ links found in that text.</p>
            )}
          </div>
        )}
        {picked.length > 0 && (
          <div className="mt-3 flex justify-end">
            <button className={primary}>Add {plural(picked.length, 'person')}</button>
          </div>
        )}
      </form>
      {!window.applying && <details className="mt-4 border-t border-line pt-3 text-[12.5px] text-muted">
        <summary className="cursor-pointer font-medium hover:text-ink">Use a bookmark instead</summary>
        <p className="mt-2">
          Drag this to your bookmarks bar. On a LinkedIn people search or a company’s People page, click it: the names, headlines and profile links you can see open
          here to confirm.
        </p>
        <a
          ref={(node) => node?.setAttribute('href', bookmarklet(location.origin))}
          draggable
          onClick={(event) => event.preventDefault()}
          className="mt-2.5 inline-flex cursor-grab items-center gap-2 rounded-full bg-white px-3 py-1.5 font-semibold text-ink shadow-card active:cursor-grabbing"
        >
          <i className="size-2 rounded-full bg-ink" />
          People to Jobbuffet
        </a>
        <p className="mt-2.5">
          LinkedIn{' '}
          <a href="https://www.linkedin.com/help/linkedin/answer/a1341387" target="_blank" rel="noopener noreferrer" className={link}>
            doesn’t allow tools that copy its pages
          </a>{' '}
          and can restrict accounts that use them, so using this is your call.
        </p>
      </details>}
      <p className="sr-only" role="status">
        {found && `${plural(found.length, 'person')} found in the pasted text`}
      </p>
    </Card>
  )
}

function Network({ role, onImported }) {
  const [state, setState] = useState(null)
  const field = useRef(null)
  async function upload(files) {
    setState({ busy: true })
    try {
      setState({ done: await importNetwork(files) })
      onImported()
    } catch (error) {
      setState({ error: typeof error === 'string' ? error : 'Couldn’t import that file.' })
    }
    field.current.value = ''
  }
  const network = state?.done ?? role.network
  return (
    <Card>
      <h3 className="flex items-baseline justify-between gap-3 text-[14px] font-semibold">
        Your network
        {network && <span className="text-[12px] font-medium text-muted">Imported {short(network.imported)}</span>}
      </h3>
      <p className="mt-1 text-[12.5px] text-muted">
        {network
          ? `${network.connections.toLocaleString('en-US')} connections · ${network.messages.toLocaleString('en-US')} conversations`
          : (
              <>
                Mark people you already know with a file from LinkedIn.{' '}
                <a href="#settings/data" className={link}>
                  How to get it
                </a>
              </>
            )}
      </p>
      <label className={`${quiet} mt-3 inline-flex cursor-pointer items-center gap-2 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-ink`}>
        {state?.busy ? 'Importing…' : network ? 'Import a newer export' : 'Choose the export'}
        <input ref={field} type="file" multiple accept=".zip,.csv" disabled={state?.busy} onChange={(event) => event.target.files.length && upload([...event.target.files])} className="sr-only" />
      </label>
      <div className="mt-3 empty:hidden">
        <Notice>{state?.error}</Notice>
      </div>
      {network && !network.companies && <p className="mt-3 text-[12px] text-muted">This file doesn’t say where people work, so connections are matched only to people you add here.</p>}
    </Card>
  )
}

function Nearby({ role, onAdd }) {
  const [all, setAll] = useState(false)
  const [filter, setFilter] = useState('')
  const [adding, setAdding] = useState({})
  const [said, setSaid] = useState('')
  const words = filter.trim().toLowerCase()
  const matching = role.nearby.filter((person) => !words || `${person.name} ${person.title}`.toLowerCase().includes(words))
  const shown = all ? matching : matching.slice(0, 5)
  const add = (person) => {
    setAdding((current) => ({ ...current, [person.url]: true }))
    onAdd([{ name: person.name, headline: person.title, url: person.url, degree: '1st' }], 'network').then((ok) => {
      setAdding((current) => ({ ...current, [person.url]: false }))
      setSaid(ok ? `Added ${person.name} to who to ask.` : `Couldn’t add ${person.name}.`)
    })
  }
  return (
    <Card>
      <h3 className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-[14px] font-semibold">
        You already know {plural(role.nearby.length, 'person')} at {role.company}
        <span className="text-[12px] font-medium text-muted">1st-degree, best to ask first</span>
      </h3>
      {all && role.nearby.length > 5 && (
        <input
          type="search"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
          placeholder="Filter by name or title"
          aria-label="Filter your connections"
          className={`mt-3 ${input}`}
        />
      )}
      <ul className="mt-3 flex flex-col gap-2.5">
        {shown.map((person) => (
          <li key={person.url || person.name} className="flex items-center gap-2.5">
            <Avatar name={person.name} />
            <span className="min-w-0 flex-1">
              <b className="block truncate font-semibold">{person.name}</b>
              <span className="block truncate text-[12px] text-muted">
                {person.title || 'Position not in the export'}
                {person.messaged && ` · messaged ${plural(person.messaged.count, 'time')}`}
              </span>
            </span>
            {person.added ? (
              <span className="flex flex-none items-center gap-1 rounded-full bg-lime/25 px-3 py-1.5 text-[12px] font-semibold text-[#1f4a63]">
                <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="m5 12.5 4.5 4.5L19 7.5" />
                </svg>
                Added
              </span>
            ) : (
              <button
                onClick={() => add(person)}
                disabled={adding[person.url]}
                className="min-h-8 flex-none rounded-full bg-page px-3 py-1.5 text-[12px] font-semibold transition-colors hover:bg-pill disabled:opacity-60"
              >
                {adding[person.url] ? 'Adding…' : 'Add'}
                <span className="sr-only"> {person.name}</span>
              </button>
            )}
          </li>
        ))}
        {!shown.length && <li className="text-[12.5px] text-muted">No one matches “{filter.trim()}”.</li>}
      </ul>
      {role.nearby.length > 5 && (
        <button onClick={() => setAll(!all)} aria-expanded={all} className={`mt-3 text-[12px] ${link}`}>
          {all ? 'Show the top 5' : `Show all ${role.nearby.length.toLocaleString('en-US')}`}
        </button>
      )}
      <p className="sr-only" role="status">
        {said}
      </p>
    </Card>
  )
}

export function WhoToAsk({ id, onChange }) {
  const role = useResource(`/people/role/${encodeURIComponent(id)}`)
  const [notice, setNotice] = useState(null)
  const queue = useRef(Promise.resolve())
  const data = role.data
  const save = (path, body) =>
    (queue.current = queue.current.then(() =>
      get(`/people/role/${encodeURIComponent(id)}`)
        .then((latest) => post(path, { ...body, version: latest.version }))
        .then(
          () => {
            setNotice(null)
            onChange()
            return role.reload().then(() => true)
          },
          () => {
            setNotice('Couldn’t save that change. The latest list is loaded, so try again.')
            role.reload()
            return false
          },
        ),
    ))
  const add = (people, source) => save(`/people/people/${encodeURIComponent(id)}`, { people, source })
  if (role.error)
    return (
      <Card>
        <Failure what="this role" retry={role.retry} />
      </Card>
    )
  if (!data)
    return (
      <Card aria-busy="true" aria-label="Loading people for this role">
        <div className="skeleton h-11 w-3/5" />
        {[...Array(6).keys()].map((row) => (
          <div key={row} className="skeleton mt-3 h-12" />
        ))}
      </Card>
    )
  return (
    <div className="flex animate-rise flex-col gap-4">
      <Card>
        <TeamRead role={data} reload={role.reload} />
      </Card>
      <Notice>{notice}</Notice>
      <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="flex min-w-0 flex-col gap-4">
          {data.nearby.length > 0 && <Nearby role={data} onAdd={add} />}
          <Plan role={data} onOutcome={(person, change) => save(`/people/outcome/${encodeURIComponent(id)}`, { contact: person.id, ...change })} onPerson={(person, change) => save(`/people/person/${encodeURIComponent(id)}`, { contact: person.id, ...change })} />
        </div>
        <div className="flex flex-col gap-4">
          <Searches role={data} />
          <Capture role={data} onAdd={add} />
          <Network role={data} onImported={() => role.reload().then(onChange)} />
        </div>
      </div>
    </div>
  )
}

function Confirm({ capture, roles, onClose, onSaved }) {
  const [found, setFound] = useState(null)
  const [chosen, setChosen] = useState(new Set())
  const [target, setTarget] = useState(() => (roles.some((role) => role.id === localStorage.getItem(remembered)) ? localStorage.getItem(remembered) : roles[0]?.id))
  const [problem, setProblem] = useState(null)
  useEffect(() => {
    const request = capture.id ? post(`/people/claim/${encodeURIComponent(capture.id)}`, {}) : post('/people/parse', { text: capture.text })
    request.then(
      (sent) => {
        setFound(sent)
        setChosen(new Set(sent.people.map((_, index) => index)))
      },
      () => setProblem('That capture was already opened or has expired. Click the bookmark on the LinkedIn page again.'),
    )
  }, [])
  const picked = (found?.people ?? []).filter((_, index) => chosen.has(index))
  const role = roles.find((row) => row.id === target)
  return (
    <Modal label="Confirm people" onClose={onClose} size="m-auto w-[calc(100%-2rem)] max-w-[560px]">
      <form
        className="rounded-[20px] bg-white p-[22px] shadow-deck"
        onSubmit={async (event) => {
          event.preventDefault()
          const latest = await get(`/people/role/${encodeURIComponent(target)}`).catch(() => null)
          post(`/people/people/${encodeURIComponent(target)}`, { people: picked, source: capture.id ? 'capture' : 'paste', version: latest?.version ?? 0 }).then(
            () => onSaved(target),
            () => setProblem('Couldn’t save them. Try again.'),
          )
        }}
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-[16px] font-semibold tracking-[-0.01em]">Add people from LinkedIn</h2>
            <p className="mt-1 text-muted">Nothing is saved until you add them. Untick anyone you don’t want.</p>
          </div>
          <Close onClick={onClose} />
        </div>
        <div className="mt-4 flex flex-col gap-3">
          <Notice>{problem}</Notice>
          {roles.length > 0 && (
            <label className="text-[12px] font-medium text-muted">
              For the role
              <select value={target} onChange={(event) => setTarget(event.target.value)} className={`mt-1 ${input}`}>
                {roles.map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.company}: {row.title}
                  </option>
                ))}
              </select>
            </label>
          )}
          {!found && !problem ? (
            <div aria-busy="true" aria-label="Reading the capture">
              {[0, 1, 2].map((row) => (
                <div key={row} className="skeleton mb-2 h-12" />
              ))}
            </div>
          ) : (
            found && (
              <>
                {found.page && <p className="truncate text-[12px] text-muted">From “{found.page}”</p>}
                <Preview people={found.people} chosen={chosen} onChoose={(index) => setChosen((current) => new Set(current.has(index) ? [...current].filter((i) => i !== index) : [...current, index]))} />
              </>
            )
          )}
        </div>
        <div className="mt-4 flex justify-end gap-2">
          <button type="button" onClick={onClose} className={quiet}>
            Cancel
          </button>
          <button disabled={!picked.length || !role} className={`${primary} disabled:opacity-50`}>
            {picked.length ? `Add ${plural(picked.length, 'person')} to ${role?.company ?? 'the role'}` : 'Choose people'}
          </button>
        </div>
      </form>
    </Modal>
  )
}

// the LinkedIn bookmark lands here (#people?capture=… or ?people=…); the people are added to a role's Who to ask
export default function People() {
  const overview = useResource('/people')
  const [capture] = useState(() => {
    const found = query()
    return (found.get('capture') || found.get('people')) && { id: found.get('capture'), text: found.get('people')?.slice(0, 20000) }
  })
  return (
    <>
      <h1 className="sr-only">Add people from LinkedIn</h1>
      {overview.error && (
        <Card>
          <Failure what="your roles" retry={overview.retry} />
        </Card>
      )}
      {capture && overview.data && (
        <Confirm
          capture={capture}
          roles={overview.data.roles}
          onClose={() => location.replace('#find')}
          onSaved={(id) => location.replace(`#role/${encodeURIComponent(id)}?tab=who`)}
        />
      )}
    </>
  )
}

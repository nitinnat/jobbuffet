import { useEffect, useState } from 'react'
import { post, useMarkets, useProfile, useSponsored } from './api'
import Info from './Info'
import Modal, { Close, Notice, input, primary, quiet } from './Modal'
import { today } from './stages'
import { Arrow } from './ui'

const limit = 20000
const searches = ['AI engineer', 'ML infrastructure', 'founding AI engineer', 'AI tech lead']
// LinkedIn's names for the profile's markets come with /profile; a market without one gets no link
const remote = ['United States', { f_WT: '2' }]
const fields = [
  ['url', 'Posting URL', { required: true, type: 'url', placeholder: 'https://', maxLength: 2048 }],
  ['company', 'Company', { required: true }],
  ['title', 'Title', { required: true }],
  ['location', 'Location', {}],
  ['pay', 'Pay', { placeholder: '$200k – $240k' }],
]

// runs on the job page, so it may use nothing from this module
function send(origin) {
  if (!/^https?:$/.test(location.protocol)) return alert('Open a job posting first.')
  const text = (getSelection().toString().trim() || (document.querySelector('main,[role=main],article') || document.body).innerText.trim()).slice(0, 20000)
  if (!text) return alert('This page has no text to send. Select the job description and try again.')
  const page = new URL(location.href)
  for (const key of [...page.searchParams.keys()])
    if (!/^(?:gh_jid|job_?id|id|jk|vjk|reqid|job|requisitionid|currentJobId)$/i.test(key)) page.searchParams.delete(key)
  page.hash = ''
  const id = /(^|\.)linkedin\.com$/i.test(page.hostname) && page.searchParams.get('currentJobId')
  const sent = { url: id && /^\d+$/.test(id) ? 'https://www.linkedin.com/jobs/view/' + id + '/' : page.href, page: document.title.slice(0, 300), text }
  // a site whose content security policy limits form-action blocks the post, so the capture goes in the app's address instead
  const blocked = (event) => {
    if (event.effectiveDirective !== 'form-action') return
    document.removeEventListener('securitypolicyviolation', blocked)
    const tab = open(origin + '/#capture?' + new URLSearchParams(sent), '_blank')
    if (tab) tab.opener = null
    else alert('This site blocked sending the posting. Copy it and paste it into Add role.')
  }
  document.addEventListener('securitypolicyviolation', blocked)
  setTimeout(() => document.removeEventListener('securitypolicyviolation', blocked), 5000)
  const form = Object.assign(document.createElement('form'), {
    method: 'post',
    action: origin + '/capture',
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

export const search = (query, [place, extra]) => 'https://www.linkedin.com/jobs/search/?' + new URLSearchParams({ keywords: query, location: place, f_TPR: 'r86400', sortBy: 'DD', ...extra })

export function take() {
  if (!location.hash.startsWith('#capture')) return null
  const params = new URLSearchParams(location.hash.split('?')[1] ?? '')
  history.replaceState(null, '', '#applications')
  if (params.get('id')) return { id: params.get('id') }
  const url = params.get('url') ?? ''
  const text = params.get('text')?.trim().slice(0, limit)
  return /^https?:\/\/\S+$/i.test(url) && URL.canParse(url) && text ? { url, description: text, page: params.get('page')?.slice(0, 300) ?? '' } : {}
}

export function useCapture(open) {
  useEffect(() => {
    const check = () => {
      const found = take()
      if (found) open(found)
    }
    check()
    addEventListener('hashchange', check)
    return () => removeEventListener('hashchange', check)
  }, [])
}

export const addRole = (fields) => post('/capture/save', fields)

function Anywhere() {
  const [query, setQuery] = useState(searches[0])
  const markets = useMarkets()
  const linkedin = useProfile()?.linkedin ?? {}
  const place = (market) => (market === 'Remote' ? remote : linkedin[market] && [linkedin[market]])
  return (
    <aside className="flex flex-col gap-5 rounded-2xl bg-page p-4 text-[12.5px] leading-[1.45] text-muted">
      {!window.applying && <section>
        <h3 className="text-[13px] font-semibold text-ink">Save from any page</h3>
        <p className="mt-1">
          Drag this to your bookmarks bar, then click it on a posting.
          <Info label="the bookmark">It sends the text you selected, or the whole page. The role opens here to check before it is saved.</Info>
        </p>
        <a
          ref={(node) => node?.setAttribute('href', bookmarklet(location.origin))}
          draggable
          onClick={(event) => event.preventDefault()}
          className="mt-2.5 inline-flex cursor-grab items-center gap-2 rounded-full bg-white px-3 py-1.5 font-semibold text-ink shadow-card active:cursor-grabbing"
        >
          <i className="size-2 rounded-sm bg-ink" />
          Save to Jobbuffet
        </a>
      </section>}
      <section>
        <h3 className="text-[13px] font-semibold text-ink">
          LinkedIn, past 24 hours
          <Info label="these searches">They open LinkedIn in your browser, newest first. The app sends it nothing.</Info>
        </h3>
        <div role="group" aria-label="Search for" className="mt-2.5 flex flex-wrap gap-1.5">
          {searches.map((name) => (
            <button key={name} type="button" aria-pressed={name === query} onClick={() => setQuery(name)} className={`rounded-full px-3 py-1.5 text-[12px] font-medium capitalize transition-colors ${name === query ? 'bg-ink text-white' : 'bg-white text-muted shadow-card hover:text-ink'}`}>
              {name}
            </button>
          ))}
        </div>
        <ul className="mt-3 flex flex-wrap gap-1.5 border-t border-line pt-3">
          {markets.filter(place).map((market) => (
            <li key={market}>
              <a
                href={search(query, place(market))}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-full bg-white px-3 py-1.5 font-medium text-ink shadow-card transition-colors hover:bg-pill"
              >
                {market === 'Remote' ? 'Remote US' : market}
                <Arrow />
              </a>
            </li>
          ))}
        </ul>
      </section>
    </aside>
  )
}

function Check({ check }) {
  const sponsored = useSponsored()
  if (!check) return null
  return (
    <div className="flex flex-col gap-2">
      {check.reasons.length > 0 && (
        <Notice>The daily scan would skip this role: {check.reasons.join(' · ')}. Save it only if you have checked.</Notice>
      )}
      {check.score != null && (
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12.5px] text-muted">
          <b className="rounded-full bg-ink px-2 py-0.5 text-[12px] font-semibold text-white tabular-nums">{check.score}</b>
          {check.factors.find((factor) => factor.name === 'Role family').reason}
          {sponsored && check.sponsor && <span>· {check.sponsor.name}: {check.sponsor.tier} sponsor record</span>}
          {check.caution && <span>· {check.caution}</span>}
        </p>
      )}
    </div>
  )
}

export function AddRole({ company = '', capture = {}, notice, canApply, onSubmit, onClose }) {
  const [values, setValues] = useState({ url: '', company, title: '', location: '', pay: '', description: '', page: '' })
  const [found, setFound] = useState({})
  const [check, setCheck] = useState(null)
  const [reading, setReading] = useState(false)
  const [lost, setLost] = useState(null)
  const [problem, setProblem] = useState(null)
  const [applied, setApplied] = useState(null)
  const change = (name, value) => {
    setProblem(null)
    setValues((previous) => ({ ...previous, [name]: value }))
  }

  useEffect(() => {
    if (capture.id)
      post('/capture/claim', { id: capture.id }).then(
        (sent) => setValues((previous) => ({ ...previous, ...sent })),
        () => setLost('That capture was already opened or has expired. Click the bookmark on the posting again.'),
      )
    else if (capture.url) setValues((previous) => ({ ...previous, url: capture.url, description: capture.description, page: capture.page }))
  }, [])

  useEffect(() => {
    if (!values.description.trim() && !values.title.trim()) return setCheck(null)
    setReading(true)
    const timer = setTimeout(
      () =>
        post('/capture/read', values).then(
          (result) => {
            setFound(result.found)
            setValues((previous) => {
              const filled = Object.fromEntries(
                Object.entries(result.found).filter(([key]) => !previous[key] || previous[key] === found[key]?.value).map(([key, row]) => [key, row.value]),
              )
              return Object.entries(filled).some(([key, value]) => previous[key] !== value) ? { ...previous, ...filled } : previous
            })
            setCheck(result)
            setReading(false)
          },
          () => setReading(false),
        ),
      350,
    )
    return () => clearTimeout(timer)
  }, [values])

  return (
    <Modal label="Add a role" onClose={onClose} size="m-auto w-[calc(100%-2rem)] max-w-[860px]">
      <div className="rounded-[20px] bg-white p-[22px] shadow-deck">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-[16px] font-semibold tracking-[-0.01em]">Add a role</h2>
            <p className="mt-1 text-muted">Paste the posting and the fields fill in. Nothing is saved until you add it.</p>
          </div>
          <Close onClick={onClose} />
        </div>
        <div className="mt-4 grid gap-5 md:grid-cols-[minmax(0,1fr)_260px]">
          <form
            className="flex min-w-0 flex-col gap-3"
            onSubmit={async (event) => {
              event.preventDefault()
              const { page, ...role } = Object.fromEntries(Object.entries(values).map(([name, value]) => [name, value.trim()]))
              setProblem(null)
              const result = await post('/capture/read', values).catch((error) => error)
              if (result.status === 422)
                return setProblem('Check the fields: the posting URL must be a full http or https address with no spaces.')
              if (result.reasons?.length && result.reasons.join() !== check?.reasons.join()) return setCheck(result)
              onSubmit({ ...role, override: Boolean(result.reasons?.length) }, applied)
            }}
          >
            <label className="text-[12px] font-medium text-muted">
              <span className="flex justify-between gap-2">
                Posting text
                <span className="tabular-nums">{values.description.length ? `${values.description.length.toLocaleString()} / 20,000` : 'Optional'}</span>
              </span>
              <textarea
                autoFocus={!company}
                value={values.description}
                maxLength={limit}
                rows={6}
                onChange={(event) => change('description', event.target.value)}
                placeholder="Paste the whole posting: title, company, location, pay and requirements. Tailoring checks the requirements against your résumé."
                className={`mt-1 resize-y ${input}`}
              />
            </label>
            <Notice>{lost}</Notice>
            <div className="grid grid-cols-2 gap-3">
              {fields.map(([name, label, props]) => (
                <label key={name} className={`min-w-0 text-[12px] font-medium text-muted ${props.required ? 'col-span-2' : 'col-span-2 sm:col-span-1'}`}>
                  {label}
                  <input
                    name={name}
                    value={values[name]}
                    maxLength={300}
                    autoFocus={name === 'title' && Boolean(company)}
                    onChange={(event) => change(name, event.target.value)}
                    className={`mt-1 ${input}`}
                    {...props}
                  />
                  {found[name] && found[name].value === values[name] && (
                    <span title={found[name].source} className="mt-1.5 block truncate border-l-2 border-line pl-2 text-[11.5px] font-normal text-muted">
                      From “{found[name].source}”
                    </span>
                  )}
                </label>
              ))}
            </div>
            <Check check={check} />
            <Notice>{problem}</Notice>
            <div className="empty:hidden">
              <Notice>{notice}</Notice>
            </div>
            <div className="mt-2 flex flex-wrap items-center justify-end gap-2">
              {canApply && (
                <label className="mr-auto flex min-h-10 flex-wrap items-center gap-2 text-[12.5px] font-medium">
                  <input type="checkbox" checked={applied !== null} onChange={() => setApplied(applied === null ? today() : null)} className="size-4 accent-ink" />
                  I already applied
                  {applied !== null && (
                    <input type="date" required aria-label="Applied on" max={today()} value={applied} onChange={(event) => setApplied(event.target.value)} className={`${input} w-[150px] py-1.5`} />
                  )}
                </label>
              )}
              <button type="button" onClick={onClose} className={quiet}>
                Cancel
              </button>
              <button disabled={reading} className={`${primary} disabled:opacity-60`}>
                {check?.reasons.length ? 'Save anyway' : applied !== null ? 'Add to Applied' : 'Add to Saved'}
              </button>
            </div>
          </form>
          <Anywhere />
        </div>
      </div>
    </Modal>
  )
}

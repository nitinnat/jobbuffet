import { useEffect, useRef, useState } from 'react'
import Info from './Info'
import { undoWindow } from './actions'
import { useKept } from './place'
import { useDraft } from './useUnsaved'
import { kept, post, recent, renew, useProfile, useResource, useSponsored } from './api'
import Known from './Known'
import { Notice, input } from './Modal'
import { AddRole, addRole } from './Pipeline'
import Toasts from './Toast'
import Referrals, { Avatar, ReferralChip, warm } from './Referrals'
import { Arrow, Card, Failure, Initial, Parts, chip, heading, link } from './ui'
import { Button, Chip, Label, Segmented, Tile } from './ui/bento'
import { compact } from './vet/charts'
import Dossier from './vet/Dossier'
import { trust, vetOf } from './vet/match'
import { ago, daysSince, disclosed, lcas, short, tierChips, tierLabel, tiers, unknown } from './stages'
import { useCommands } from './voice/commands'

const flags = {
  roles: ['Open roles', (company) => company.openRoles.count > 0],
  leads: ['In Applications', (company) => company.leads.length > 0],
}
const sorts = {
  score: ['Best match', (company) => company.openRoles.best[0]?.score ?? -1],
  roles: ['Open roles', (company) => company.openRoles.count],
  filings: ['Filings', (company) => company.filings ?? -1],
}
const messages = { 409: 'This company changed elsewhere. The latest version is loaded, so check it and try again.' }

const count = (value) => value.toLocaleString('en-US')
const sum = (values) => values.reduce((total, value) => total + value, 0)
const plural = (value, noun) => `${count(value)} ${noun}${value === 1 ? '' : 's'}`
const wage = (value) => `$${Math.round(value / 1000)}k`
const period = (company) => company.period?.replace(/\D*(\d{4})-\d{2}(\d{2})/, '$1–$2')
const tierOf = (company) => (company.tier in tiers ? company.tier : 'unknown')
const plain = (text) => text.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{M}\p{N}]/gu, '')
const targeted = (company, sponsored) =>
  company.target || ((!sponsored || company.tier === 'strong') && (company.openRoles.count > 0 || company.careersUrl))
function opened() {
  try {
    return decodeURIComponent(location.hash.split(/[/?]/)[1] ?? '')
  } catch {
    return ''
  }
}
const show = (key) => (location.hash = key ? `#companies/${encodeURIComponent(key)}` : '#companies')
const inApp = (role) => `#role/${encodeURIComponent(role.id)}`

function Tier({ company }) {
  const sponsored = useSponsored()
  if (!sponsored) return null
  const [label, dot] = tiers[company.tier] ?? unknown
  return (
    <span className="inline-flex items-center gap-1.5 text-[12px] whitespace-nowrap text-muted">
      <i className={`size-1.5 rounded-full ${dot}`} />
      {label}
    </span>
  )
}

function Target({ company, onToggle, labelled }) {
  return (
    <button
      aria-pressed={company.target}
      aria-label={labelled ? undefined : `Star ${company.name}`}
      title={company.target ? 'Unstar' : 'Star: always on your shortlist'}
      onClick={() => onToggle(company)}
      className={`relative z-10 flex flex-none items-center justify-center gap-1.5 rounded-full transition-colors ${
        labelled ? 'bg-page px-3 py-1.5 text-[12px] font-semibold hover:bg-pill' : 'size-8 hover:bg-page'
      } ${company.target ? 'text-ink' : 'text-muted hover:text-ink'}`}
    >
      <svg width="15" height="15" viewBox="0 0 24 24" fill={company.target ? '#f0b03f' : 'none'} stroke={company.target ? '#f0b03f' : 'currentColor'} strokeWidth="2" strokeLinejoin="round" aria-hidden="true">
        <path d="m12 3 2.7 5.6 6.1.8-4.5 4.3 1.1 6.1L12 16.9l-5.4 2.9 1.1-6.1-4.5-4.3 6.1-.8z" />
      </svg>
      {labelled && (company.target ? 'Starred' : 'Star')}
    </button>
  )
}

function Bar({ share }) {
  return <span className="block h-2 rounded-full bg-line">{share > 0 && <i className="block h-2 min-w-1 rounded-full bg-ink" style={{ width: `${100 * share}%` }} />}</span>
}

function Score({ role }) {
  return (
    <span className="w-8 flex-none rounded-md bg-page py-0.5 text-center text-[12px] font-semibold tabular-nums" title="Match score">
      <span className="sr-only">Match score </span>
      {role.score}
    </span>
  )
}

function Posting({ role }) {
  return (
    role.url && (
      <a
        href={role.url}
        target="_blank"
        rel="noopener"
        title="Open the posting"
        className="relative z-10 flex size-8 flex-none items-center justify-center rounded-full text-muted transition-colors hover:bg-page hover:text-ink"
      >
        <Arrow />
        <span className="sr-only">Open the posting for {role.title} (new tab)</span>
      </a>
    )
  )
}

function Role({ role, queued }) {
  return (
    <>
      <a href={inApp(role)} className="flex min-w-0 flex-1 items-start gap-2.5 rounded-xl px-2 py-2 transition-colors hover:bg-page">
        <Score role={role} />
        <span className="min-w-0 flex-1">
          <b className="block leading-[1.35] font-medium">{role.title}</b>
          <span className="block truncate text-[12px] text-muted">
            {[role.location, role.posted && `posted ${ago(daysSince(role.posted))}`].filter(Boolean).join(' · ')}
          </span>
        </span>
      </a>
      <Posting role={role} />
      {queued && (
        <a href="#today" className="mr-2 flex-none rounded-full bg-orange-50 px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap text-orange-800 ring-1 ring-orange-200 hover:bg-orange-100">
          On Today
        </a>
      )}
    </>
  )
}

function stagesOf(company) {
  const counts = {}
  for (const lead of company.leads) counts[lead.stage] = (counts[lead.stage] ?? 0) + 1
  return Object.entries(counts)
    .map(([stage, total]) => `${total} ${stage.toLowerCase()}`)
    .join(', ')
}

// the user's markets that sponsor filings are counted in, and the one holding their cost-of-living baseline
function useRegions() {
  const profile = useProfile()?.profile
  const markets = profile?.markets.filter((market) => market.region) ?? []
  return [markets, markets.find((market) => market.places.includes(profile.baseline))]
}

function CompanyCard({ company, most, onToggle, onAdd }) {
  const sponsored = useSponsored()
  const [, home] = useRegions()
  const { count: total, best } = company.openRoles
  const details = [
    company.aiFilings > 0 && `${count(company.aiFilings)} AI-role filings`,
    company.medianWage && `${wage(company.medianWage)} median`,
    company.regions?.[home?.region] > 0 && `${count(company.regions[home.region])} in ${home.name}`,
  ].filter(Boolean)
  return (
    <li className="relative flex min-w-0 flex-col rounded-[20px] bg-white p-[18px] shadow-card transition-shadow hover:shadow-[0_8px_20px_-10px_#0000002e,0_0_0_1px_#0000000f] has-[>div>button:focus-visible]:outline-2 has-[>div>button:focus-visible]:outline-offset-2 has-[>div>button:focus-visible]:outline-ink">
      <div className="flex items-center gap-3">
        <Initial name={company.name} size={40} radius={12} />
        <button
          id={`company-${company.key}`}
          onClick={() => show(company.key)}
          className="min-w-0 flex-1 text-left after:absolute after:inset-0 after:rounded-[20px] focus-visible:outline-none"
        >
          <b className="block truncate text-[15px] leading-tight font-semibold tracking-[-0.01em]">{company.name}</b>
          <Tier company={company} />
        </button>
        {best[0] && (
          <span className="flex-none rounded-[10px] bg-ink px-2 py-1 text-[14px] leading-none font-bold text-white tabular-nums" title="Best open role score">
            <span className="sr-only">Best open role score </span>
            {best[0].score}
          </span>
        )}
        <Target company={company} onToggle={onToggle} />
      </div>

      {!sponsored ? null : company.filings ? (
        <div className="mt-4">
            <div className="mb-1.5 flex items-baseline justify-between text-[12px]">
              <span className="text-muted">H-1B filings {period(company)}</span>
              <b className="font-semibold tabular-nums">{count(company.filings)}</b>
            </div>
            <Bar share={Math.log1p(company.filings) / Math.log1p(most)} />
            <p className="mt-1.5 truncate text-[12px] text-muted">{details.join(' · ') || 'No AI-role filings'}</p>
        </div>
      ) : (
        (company.policy || company.approvals) && (
          <p className="mt-4 rounded-xl bg-page px-3 py-2.5 text-[12px] text-muted">
            {company.policy ?? `${count(company.approvals.total)} approved H-1B petitions in ${company.approvals.period}`}
          </p>
        )
      )}
      {sponsored && company.dol && <p className="mt-2 truncate text-[12px] text-muted">{disclosed(company.dol)}</p>}

      <div className="mt-4 flex-1 border-t border-line pt-3">
        <h3 className="flex items-baseline justify-between text-[12px] font-semibold">
          {total ? plural(total, 'open role') : company.careersUrl ? 'Careers site not scanned' : 'No open roles in the feed'}
          {total > best.length && <span className="font-medium text-muted">top {best.length}</span>}
        </h3>
        {total > 0 && (
          <ul className="-mx-1.5 mt-1.5">
            {best.map((role, index) => (
              <li key={role.id} className={`flex items-center ${index ? 'max-sm:hidden' : ''}`}>
                <a href={inApp(role)} className="relative z-10 flex min-h-9 min-w-0 flex-1 items-center gap-2 rounded-lg px-1.5 py-1 transition-colors hover:bg-page">
                  <Score role={role} />
                  <span className="truncate text-[12.5px]">{role.title}</span>
                </a>
                <Posting role={role} />
              </li>
            ))}
          </ul>
        )}
        {!total && company.careersUrl && (
          <p className="mt-2 flex gap-4 text-[12px]">
            <a href={company.careersUrl} target="_blank" rel="noopener" className={`relative z-10 ${link}`}>
              Search careers site
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
            <button onClick={() => onAdd(company)} className={`relative z-10 ${link}`}>
              Add a role
            </button>
          </p>
        )}
      </div>

      {(company.leads.length > 0 || company.contacts.length > 0 || company.known.count > 0 || company.note) && (
        <div className="mt-3 flex flex-col gap-2">
          <div className="flex flex-wrap gap-1.5 empty:hidden">
            {company.leads.length > 0 && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-page px-2 py-0.5 text-[11px] font-medium whitespace-nowrap text-ink">
                <i className="warm-gradient size-1.5 rounded-full" />
                Applications: {stagesOf(company)}
              </span>
            )}
            {company.known.count > 0 && <Known count={company.known.count} title={`You already know ${count(company.known.count)} at ${company.name}`} />}
            {company.contacts.length > 0 &&
              (warm(company.referral) ? (
                <ReferralChip referral={company.referral} />
              ) : (
                <span className="rounded-full bg-page px-2 py-0.5 text-[11px] font-medium whitespace-nowrap text-muted">
                  {plural(company.contacts.length, 'contact')}
                </span>
              ))}
          </div>
          {company.note && <p className="line-clamp-2 rounded-xl bg-amber-50 px-3 py-2 text-[12px] break-words text-amber-950 ring-1 ring-amber-100">{company.note}</p>}
        </div>
      )}
    </li>
  )
}

function Section({ title, aside, className = '', children }) {
  return (
    <Tile className={className}>
      <h3 className="mb-3 flex items-baseline justify-between gap-3">
        <Label as="span">{title}</Label>
        {aside && <span className="text-meta text-muted">{aside}</span>}
      </h3>
      {children}
    </Tile>
  )
}

function Disclosures({ dol }) {
  if (!dol)
    return (
      <Section title="Government filings">
        <p className="text-muted">None for tech roles under this name</p>
      </Section>
    )
  const rate = (share) => (share === null ? '–' : `${Math.round(share * 100)}%`)
  const stats = [
    ['H-1B filings', count(dol.h1b)],
    ['Approved', rate(dol.h1bCertified)],
    ['Green card filings', count(dol.perm)],
  ]
  return (
    <Section
      title={
        <>
          Government filings
          <Info label="these filings">
            H-1B filings are Labor Condition Applications (LCAs), which an employer makes before each petition. Green card filings are PERM applications
            {dol.perm > 0 && `, ${rate(dol.permCertified)} of them certified`}; they don’t change the match score. Both are for tech roles, from the U.S. Department of Labor.
          </Info>
        </>
      }
      aside={dol.year}
    >
      <dl className="grid grid-cols-3 gap-2">
        {stats.map(([label, value]) => (
          <div key={label} className="flex flex-col-reverse rounded-xl bg-page px-3 py-2.5">
            <dt className="text-[11.5px] text-muted">{label}</dt>
            <dd className="text-[20px] leading-tight font-bold tracking-[-0.02em] tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      {dol.roles.length > 0 && (
        <dl className="mt-3 grid grid-cols-[1fr_auto_auto] gap-x-3 gap-y-1 text-[12px]">
          {dol.roles.map((role) => (
            <div key={role.title} className="contents">
              <dt>{role.title}</dt>
              <dd className="text-right text-muted tabular-nums">{plural(role.count, 'filing')}</dd>
              <dd className="text-right tabular-nums">{wage(role.wage)} median</dd>
            </div>
          ))}
        </dl>
      )}
      <p className="mt-3 text-[12.5px] text-muted">
        Filed as {dol.entities.join(' · ')}
      </p>
    </Section>
  )
}

const year = 365 * 864e5

// `begin` starts the check at once, for a button that asked for it
function Background({ company, vetted, loading, begin, onBuilt }) {
  const [key, setKey] = useState(vetted?.key)
  const [error, setError] = useState(null)
  const [sending, setSending] = useState(false)
  useEffect(() => void (vetted && setKey(vetted.key)), [vetted?.key])
  // `known`: the check is of this page's company, so the server settles its site and never asks which one
  function start() {
    setSending(true)
    setError(null)
    post('/vet', { text: company.name, known: true })
      .then(
        (found) => {
          setKey(found.key)
          onBuilt()
        },
        (failure) => setError(failure.body?.error === 'demo' ? 'Checks are off in the demo' : (failure.body?.error ?? 'Couldn’t start. Try again.')),
      )
      .finally(() => setSending(false))
  }
  useEffect(() => void (begin && !loading && !vetted && start()), [])
  if (key) return <Dossier key={key} id={key} onChange={onBuilt} embedded />
  if (loading) return <div aria-busy="true" aria-label="Loading the background check" className="skeleton h-96 rounded-[20px]" />
  return (
    <Tile className="flex flex-col items-start gap-3 py-8">
      <h3 className="text-title font-black tracking-[-0.02em]">No background check yet</h3>
      <Notice>{error}</Notice>
      <Button disabled={sending} onClick={start}>
        {sending ? 'Searching the web…' : `Check ${company.name}`}
      </Button>
    </Tile>
  )
}

function Loaded({ path, children }) {
  return children(useResource(path).data)
}

// the headline tiles: sponsorship from the filings, money and recent events from the background check
function Headlines({ company, dossier, loading, onBackground }) {
  const sponsored = useSponsored()
  const sec = dossier?.sections.sec
  const round = sec?.formD?.[0]
  const recent = (dossier?.timeline ?? []).filter((event) => Date.now() - Date.parse(event.date) < year).toReversed()
  const layoffs = recent.some((event) => event.kind === 'layoffs')
  const press = [...(dossier?.sections.news?.articles ?? []), ...(dossier?.sections.gnews?.articles ?? [])].filter((row) => row.date && Date.now() - Date.parse(row.date) < year).length
  // what the SEC said, and only that: nothing on file is claimed when it was asked and had nothing
  const money = sec?.public
    ? [`${sec.exchange} ${sec.ticker}`, 'Public company · SEC 10-K']
    : round
      ? [`${typeof round.sold === 'number' ? compact(round.sold) : 'Amount not stated'} raised`, `Form D, ${round.date.slice(0, 7)} · SEC`]
      : sec?.status === 'empty'
        ? ['No SEC record', 'Nothing filed with the SEC under this name']
        : sec?.status === 'ok'
          ? ['No raise on file', 'No Form D filed with the SEC']
          : sec?.status === 'skipped' && !dossier.secContact
            ? ['SEC lookups off', <a href="#settings/data" className={link}>Add an SEC contact</a>]
            : ['SEC not checked', sec?.status === 'error' ? 'The SEC gave no answer' : null]
  return (
    <div className="grid gap-3 md:grid-cols-3">
      {sponsored && (
        <Tile>
          <Label>Sponsorship</Label>
          <p className="mt-2 text-title font-black tracking-[-0.02em]">{tierLabel(company.tier)}</p>
          <p className="mt-1 text-muted">
            {company.filings
              ? `${count(company.filings)} H-1B filings, ${count(company.aiFilings ?? 0)} for AI roles (${period(company)})`
              : company.approvals
                ? `${count(company.approvals.total)} approved petitions, ${company.approvals.period}`
                : (company.policy ?? (company.dol ? null : 'Not in the DOL filings on record'))}
          </p>
          {company.dol && <p className="mt-1 text-meta text-muted">{disclosed(company.dol)}</p>}
        </Tile>
      )}
      {loading && <div aria-busy="true" aria-label="Loading the background check" className={`skeleton h-28 rounded-[20px] ${sponsored ? 'md:col-span-2' : 'md:col-span-3'}`} />}
      {!dossier && !loading && (
        <Tile className={sponsored ? 'md:col-span-2' : 'md:col-span-3'}>
          <Label>Money and news</Label>
          <p className="mt-2 text-muted">Not checked yet</p>
          <button onClick={onBackground} className={`mt-2 text-meta ${link}`}>
            Run the background check
          </button>
        </Tile>
      )}
      {dossier && (
        <Tile>
          <Label>Money</Label>
          <p className="mt-2 text-title font-black tracking-[-0.02em]">{money[0]}</p>
          <p className="mt-1 text-meta text-muted">{money[1]}</p>
        </Tile>
      )}
      {dossier && <Tile className={sponsored ? '' : 'md:col-span-2'}>
        <Label>Recent</Label>
        {recent.length ? (
          <>
            <ul className="mt-2 space-y-1">
              {recent.slice(0, 3).map((event) => (
                <li key={event.date + event.label} className="flex gap-2">
                  <span className="flex-none text-meta text-muted tabular-nums">{event.date.slice(0, 7)}</span>
                  <span className="line-clamp-1">{event.label}</span>
                </li>
              ))}
            </ul>
            <p className={`mt-1 text-meta ${layoffs ? 'font-semibold text-amber-800' : 'text-muted'}`}>{layoffs ? 'Layoff news in the last year' : 'No layoff news in the last year'}</p>
          </>
        ) : press ? (
          <button onClick={onBackground} className={`mt-2 text-left ${link}`}>
            {count(press)} press {press === 1 ? 'article' : 'articles'} in the last year
          </button>
        ) : (
          <p className="mt-2 text-muted">No funding, launches, layoffs or press dated in the last year</p>
        )}
      </Tile>}
    </div>
  )
}

const tabs = { overview: 'Overview', roles: 'Open roles', people: 'People', background: 'Background' }
const tabOf = () => {
  const asked = new URLSearchParams(location.hash.split('?')[1] ?? '').get('tab')
  return asked in tabs ? asked : 'overview'
}

// a company in full at #companies/<key>: overview, its open roles, who you know there, and the background check (Vet's
// dossier)
function Page({ company, queue, notice, onSave, onToggle, onAdd, onReload }) {
  const note = useDraft(`company:${company.key}`, company.note)
  const [all, setAll] = useState(false)
  const [expanded, setExpanded] = useState(null)
  const [tab, setTab] = useState(tabOf)
  const [begin, setBegin] = useState(false)
  const sponsored = useSponsored()
  const [markets, home] = useRegions()
  const vet = useResource('/vet')
  const vetted = vetOf(vet.data?.history, company.name)
  const latest = vetOf(vet.data?.history, company.name, true)
  const { roles } = company.openRoles
  const leading = roles.filter((role) => !role.similarTo)
  const { approvals } = company
  const mine = markets.map((market) => [market.name, company.regions?.[market.region] ?? 0, market === home])
  const filings = company.regions && [...mine, ['Elsewhere', sum(Object.values(company.regions)) - sum(mine.map(([, value]) => value))]]
  const most = filings && Math.max(1, ...filings.map(([, value]) => value))
  const stats = [
    ['Filings', count(company.filings ?? 0)],
    ['AI-role filings', count(company.aiFilings ?? 0)],
    ['Median AI pay', company.medianWage ? wage(company.medianWage) : '–'],
  ]
  const links = [
    [company.careersUrl, 'Search careers site'],
    [company.boardUrl, 'Job board'],
  ].filter(([url]) => url)
  const ask = company.leads[0] ?? roles[0]
  const people = company.known.count + company.contacts.length
  useEffect(() => {
    const sync = () => setTab(tabOf())
    addEventListener('hashchange', sync)
    return () => removeEventListener('hashchange', sync)
  }, [])
  useEffect(() => void (document.title = `${company.name} · Companies · Jobbuffet`), [company.name])
  const pick = (name, begin = false) => {
    setBegin(begin)
    history.replaceState(history.state, '', `#companies/${encodeURIComponent(company.key)}${name === 'overview' ? '' : '?tab=' + name}`)
    setTab(name)
  }
  const counts = { roles: roles.length, people }

  return (
    <div className="flex flex-col gap-3">
      <Tile tone="decide" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-start gap-3">
          <Initial name={company.name} size={44} radius={12} />
          <div className="min-w-0 flex-1 basis-[220px]">
            <Label>Company</Label>
            <h1 className="mt-1 text-heading leading-[1.1] font-black tracking-[-0.03em] text-balance sm:text-[length:var(--text-page)]">{company.name}</h1>
            <p className="mt-2 flex flex-wrap items-center gap-1.5">
              {sponsored && <Chip tone="inverse">{tierLabel(company.tier)}</Chip>}
              {vetted && (
                <Chip tone={vetted.level === 'green' ? 'progress' : vetted.level ? 'urgent' : 'inverse'}>
                  Trust: {trust[vetted.level] ?? 'not enough to check'}
                  {vetted.score != null && ` · ${vetted.score}`}
                </Chip>
              )}
              {vetted?.domain && <span className="text-meta text-[#c8c8c2]">{vetted.domain}</span>}
            </p>
          </div>
          <span className="rounded-full bg-white text-ink">
            <Target labelled company={company} onToggle={onToggle} />
          </span>
        </div>
        <Segmented
          label="Sections"
          value={tab}
          onChange={(name) => pick(name)}
          options={Object.entries(tabs).map(([value, label]) => ({ value, label: counts[value] ? `${label} · ${count(counts[value])}` : label }))}
        />
      </Tile>
      <Notice>{notice}</Notice>

      {tab === 'overview' && (
        <>
          {vetted ? (
            <Loaded key={vetted.key} path={`/vet/${vetted.key}`}>
              {(dossier) => <Headlines company={company} dossier={dossier} loading={!dossier} onBackground={() => pick('background', true)} />}
            </Loaded>
          ) : (
            <Headlines company={company} loading={vet.loading} onBackground={() => pick('background', true)} />
          )}
          <div className="grid items-start gap-3 lg:grid-cols-2">
            {sponsored && (
              <Section title="H-1B record" aside={company.filings ? period(company) : approvals?.period}>
                {company.filings ? (
                  <>
                    <dl className="grid grid-cols-3 gap-2">
                      {stats.map(([label, value]) => (
                        <div key={label} className="flex flex-col-reverse rounded-[10px] bg-page px-3 py-2.5">
                          <dt className="text-meta text-muted">{label}</dt>
                          <dd className="text-title font-black tracking-[-0.02em] tabular-nums">{value}</dd>
                        </div>
                      ))}
                    </dl>
                    <ol aria-label="Filings by region" className="mt-3 grid grid-cols-[auto_1fr_auto] items-center gap-x-3 text-meta">
                      {filings.map(([label, value, bold]) => (
                        <li key={label} className="contents">
                          <span className={`py-[5px] ${bold && value ? 'font-semibold' : ''}`}>{label}</span>
                          <Bar share={value / most} />
                          <span className="text-right text-muted tabular-nums">{count(value)}</span>
                        </li>
                      ))}
                    </ol>
                  </>
                ) : approvals ? (
                  <>
                    <p className="font-medium">{count(approvals.total)} approved H-1B petitions in {approvals.period}
                      <Info label="these petitions">From U.S. immigration (USCIS). The Department of Labor data has no filings under these names, which is a gap in the data. How many were for AI roles isn’t known.</Info>
                    </p>
                    <dl className="mt-3 grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 text-meta">
                      {Object.entries(approvals.entities).map(([entity, total]) => (
                        <div key={entity} className="contents">
                          <dt className="text-muted">{entity}</dt>
                          <dd className="text-right tabular-nums">{count(total)}</dd>
                        </div>
                      ))}
                    </dl>
                  </>
                ) : (
                  <>
                    <p className="font-medium">{company.policy ?? tierLabel(company.tier)}</p>
                    {!company.policy && (
                      <p className="mt-1 text-meta text-muted">
                        {company.dol ? `From its ${lcas(company.dol)} in ${company.dol.year}` : 'Not in the filings on record. A gap in the data, not a no.'}
                      </p>
                    )}
                  </>
                )}
              </Section>
            )}
            {sponsored && <Disclosures dol={company.dol} />}
            <Section title="Applications" aside={company.lastActivity && `Last activity ${short(company.lastActivity)}`}>
              {company.leads.length ? (
                <ul className="flex flex-col gap-1">
                  {company.leads.map((lead) => (
                    <li key={lead.id}>
                      <a href={inApp(lead)} className="flex min-h-10 items-center gap-2.5 rounded-[10px] px-2 py-1.5 transition-colors hover:bg-page">
                        <Chip>{lead.stage}</Chip>
                        <span className="min-w-0 flex-1 truncate font-medium">{lead.title}</span>
                        {lead.appliedAt && <span className="flex-none text-meta text-muted">Applied {short(lead.appliedAt)}</span>}
                      </a>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-muted">Nothing saved or applied here yet.</p>
              )}
              {company.leads.length > 0 && (
                <a href="#applications" className={`mt-3 inline-block text-meta ${link}`}>
                  Open Applications
                </a>
              )}
            </Section>
            <Section title="Notes">
              <form
                onSubmit={(event) => {
                  event.preventDefault()
                  onSave(company, { note: note.value.trim() }).then((saved) => saved && note.discard())
                }}
              >
                <textarea
                  aria-label={`Notes on ${company.name}`}
                  rows={4}
                  maxLength={4000}
                  value={note.value}
                  onChange={(event) => note.set(event.target.value)}
                  placeholder="A contact’s advice, a stated policy, when to reapply…"
                  className={`${input} resize-y leading-[1.5]`}
                />
                <div className="mt-2 flex items-center justify-between gap-3">
                  <span role="status" className="text-meta text-muted">
                    {note.restored ? 'Unsaved draft restored' : note.dirty && 'Unsaved, kept in this browser'}
                  </span>
                  {note.dirty && (
                    <button type="button" onClick={note.discard} className="ml-auto text-meta font-medium text-muted hover:text-ink">
                      Discard
                    </button>
                  )}
                  <Button type="submit" variant="quiet" disabled={!note.dirty}>
                    Save notes
                  </Button>
                </div>
              </form>
            </Section>
            {links.length > 0 && <Section title="Links" className="lg:col-span-2">
              <div className="flex flex-wrap gap-2">
                {links.map(([url, label]) => (
                  <Button key={label} as="a" variant="quiet" href={url} target="_blank" rel="noopener">
                    {label}
                    <Arrow />
                  </Button>
                ))}
              </div>
            </Section>}
          </div>
        </>
      )}

      {tab === 'roles' && (
        <Section title="Open roles" aside={roles.length > 0 && `${roles.length} ranked by match${leading.length < roles.length ? ', similar grouped' : ''}`}>
          {roles.length ? (
            <>
              <ol className="-mx-2 -my-1">
                {leading.slice(0, all ? undefined : 12).map((role) => (
                  <li key={role.id}>
                    <div className="flex items-center gap-1">
                      <Role role={role} queued={queue.has(role.id)} />
                      {role.similar > 0 && (
                        <button
                          onClick={() => setExpanded(expanded === role.id ? null : role.id)}
                          aria-expanded={expanded === role.id}
                          className="mr-2 flex-none rounded-chip bg-page px-2 py-0.5 text-meta font-semibold whitespace-nowrap text-muted hover:bg-pill hover:text-ink"
                        >
                          +{role.similar} similar
                        </button>
                      )}
                    </div>
                    {expanded === role.id && (
                      <ol aria-label={`Similar to ${role.title}`} className="mb-1 ml-[18px] border-l border-line pl-2">
                        {roles.filter((other) => other.similarTo === role.id).map((other) => (
                          <li key={other.id} className="flex items-center gap-1">
                            <Role role={other} queued={queue.has(other.id)} />
                          </li>
                        ))}
                      </ol>
                    )}
                  </li>
                ))}
              </ol>
              {leading.length > 12 && (
                <button onClick={() => setAll(!all)} aria-expanded={all} className={`mt-3 text-meta ${link}`}>
                  {all ? 'Show fewer' : `Show all ${leading.length}`}
                </button>
              )}
            </>
          ) : (
            <p className="text-muted">{company.careersUrl ? 'Their careers site is not scanned, so roles here are added by hand.' : 'No matching roles in the feed right now.'}</p>
          )}
          <Button id="company-add" variant="quiet" onClick={() => onAdd(company)} className="mt-3">
            Add a role
          </Button>
        </Section>
      )}

      {tab === 'people' && (
        <div className="grid items-start gap-3 lg:grid-cols-2">
          <Section title="You know here" aside={company.known.count > 0 && plural(company.known.count, 'connection')}>
            {company.known.count > 0 ? (
              <>
                <p className="font-medium">You already know {count(company.known.count)} {company.known.count === 1 ? 'person' : 'people'} here</p>
                <ul className="mt-2 flex flex-col gap-2">
                  {company.known.people.map((person) => (
                    <li key={person.url || person.name} className="flex items-center gap-2.5">
                      <Avatar name={person.name} />
                      <span className="min-w-0 flex-1">
                        <b className="block truncate font-semibold">{person.name}</b>
                        <span className="block truncate text-meta text-muted">{person.title || 'Position not in the export'}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <p className="text-muted">No 1st-degree connections here, or the LinkedIn export isn’t imported yet.</p>
            )}
            {ask && (
              <a href={`${inApp(ask)}?tab=who`} className={`mt-3 inline-block text-meta ${link}`}>
                {company.known.count > company.known.people.length ? `See all ${count(company.known.count)} and pick who to ask for ${ask.title}` : `Who to ask for ${ask.title}`}
              </a>
            )}
          </Section>
          <Section title="Referrals" aside={company.contacts.length > 0 && plural(company.contacts.length, 'contact')}>
            <Referrals company={company} onChange={onReload} />
          </Section>
        </div>
      )}

      {tab === 'background' && <Background company={company} vetted={latest} loading={vet.loading} begin={begin} onBuilt={vet.reload} />}
    </div>
  )
}

function Skeleton() {
  return (
    <div aria-busy="true" aria-label="Loading companies">
      <Card className="mt-2 mb-4">
        <div className="skeleton h-7 w-36" />
        <div className="skeleton mt-2 h-4 w-64" />
        <div className="skeleton mt-5 h-8 w-full max-w-xl" />
      </Card>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {[...Array(6).keys()].map((card) => (
          <div key={card} className="rounded-[20px] bg-white p-[18px] shadow-card">
            <div className="flex items-center gap-3">
              <div className="skeleton size-10" />
              <div className="flex-1">
                <div className="skeleton h-4 w-2/5" />
                <div className="skeleton mt-2 h-3 w-1/4" />
              </div>
            </div>
            <div className="skeleton mt-5 h-2 w-full" />
            <div className="skeleton mt-5 h-3 w-1/3" />
            <div className="skeleton mt-3 h-3 w-4/5" />
            <div className="skeleton mt-2 h-3 w-3/5" />
          </div>
        ))}
      </div>
    </div>
  )
}

const listed = (rows, today) => ({ rows, today, queue: new Set(today.jobs.map((job) => job.id)) })

export default function Companies() {
  const [state, setState] = useState(() => (kept('/companies') && kept('/today') ? listed(kept('/companies'), kept('/today')) : { loading: true }))
  const [open, setOpen] = useState(opened)
  const [query, setQuery] = useKept('company.query', '')
  const [view, setView] = useKept('company.view', 'targets')
  const [tier, setTier] = useKept('company.tier', null)
  const [on, setOn] = useKept('company.flags', {})
  const sponsored = useSponsored()
  const [, home] = useRegions()
  const filters = { ...flags, ...(sponsored && home && { home: [`Sponsors in ${home.name}`, (company) => company.regions?.[home.region] > 0] }) }
  const [sort, setSort] = useKept('company.sort', 'score')
  const [adding, setAdding] = useState(null)
  const [notice, setNotice] = useState(null)
  const [filtering, setFiltering] = useState(false)
  const busy = useRef(false)

  const load = (age) =>
    Promise.all([renew('/companies', age), renew('/today', age).catch(() => ({ jobs: [] }))]).then(
      ([rows, today]) => {
        setState((previous) => (previous.rows === rows && previous.today === today ? previous : listed(rows, today)))
        return rows
      },
      (error) => setState((previous) => (previous.rows ? previous : { error })),
    )
  useEffect(() => {
    load(recent)
    const sync = () => setOpen(opened())
    addEventListener('hashchange', sync)
    return () => removeEventListener('hashchange', sync)
  }, [])

  useCommands({}, { companyKey: open || undefined })

  async function run(write, refresh = true) {
    if (busy.current) return false
    busy.current = true
    setNotice(null)
    const failure = await write().then(
      () => null,
      (error) => ({ id: Date.now(), error: messages[error.status] ?? 'Could not save that change. Try again.' }),
    )
    if (failure || refresh) await load()
    setNotice(failure)
    busy.current = false
    return !failure
  }
  const save = (company, fields) =>
    run(async () => {
      const saved = await post(`/companies/${encodeURIComponent(company.key)}`, { ...fields, version: company.version })
      setState((previous) => ({ ...previous, rows: previous.rows.map((row) => (row.key === company.key ? { ...row, ...saved } : row)) }))
    }, false)
  const toggle = (company) => save(company, { target: !company.target })

  if (state.loading)
    return (
      <>
        <h1 className="sr-only">Companies</h1>
        <Skeleton />
      </>
    )
  if (state.error)
    return (
      <Card className="mx-auto mt-10 max-w-md animate-rise">
        <h1 className="sr-only">Companies</h1>
        <Failure
          what="companies"
          retry={() => {
            setState({ loading: true })
            load()
          }}
        />
      </Card>
    )

  const { rows, queue } = state
  const words = plain(query)
  const targets = rows.filter((company) => targeted(company, sponsored))
  const pool = words ? rows.filter((company) => plain(company.name).includes(words)) : view === 'targets' ? targets : rows
  const flagged = pool.filter((company) => Object.keys(filters).every((flag) => !on[flag] || filters[flag][1](company)))
  const shown = flagged
    .filter((company) => !tier || tierOf(company) === tier)
    .sort((a, b) => b.target - a.target || sorts[sort][1](b) - sorts[sort][1](a) || a.name.localeCompare(b.name))
  const most = Math.max(1, ...rows.map((company) => company.filings ?? 0))
  const current = open && rows.find((company) => company.key === open || plain(company.name) === plain(open))
  const filtered = Boolean(words || tier || Object.values(on).some(Boolean))

  return (
    <>
      {current ? (
        <Page
          key={current.key}
          company={current}
          queue={queue}
          notice={!adding && notice?.error}
          onSave={save}
          onToggle={toggle}
          onAdd={(item) => setAdding(item.name)}
          onReload={load}
        />
      ) : (
        <>
          {open && (
            <div role="alert" className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-amber-50 px-3.5 py-2.5 text-amber-900 ring-1 ring-amber-200">
              <span className="font-semibold">No company at “{open}”</span>
              <Button as="a" href={`#vet?company=${encodeURIComponent(open)}`}>
                Check “{open}”
              </Button>
            </div>
          )}
          <Tile className="mb-3">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
              <div>
                <h1 className="text-[length:var(--text-page)] leading-tight font-black tracking-[-0.03em]">
                  Companies
                  <Info label="the shortlist">Your shortlist holds the companies you star, then {sponsored ? 'strong sponsors' : 'employers'} with open roles or a careers search.</Info>
                </h1>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <label className="relative min-w-0 flex-1 basis-full sm:basis-64 lg:flex-none">
                  <span className="sr-only">Search companies</span>
                  <svg className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-muted" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true">
                    <circle cx="11" cy="11" r="7" />
                    <path d="m20 20-3.5-3.5" />
                  </svg>
                  <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search every company" className={`${input} rounded-full py-2 pl-9`} />
                </label>
                <Segmented
                  label="View"
                  value={view}
                  onChange={setView}
                  className="max-sm:basis-full"
                  options={[
                    { value: 'targets', label: `Shortlist ${count(targets.length)}` },
                    { value: 'all', label: `All ${count(rows.length)}` },
                  ]}
                />
              </div>
            </div>

            <button
              onClick={() => setFiltering(!filtering)}
              aria-expanded={filtering}
              className={`mt-3 min-h-10 w-full rounded-full bg-page text-[13px] font-semibold sm:hidden ${filtered ? 'text-ink' : 'text-muted'}`}
            >
              {filtering ? 'Hide filters and sort' : `Filters and sort${filtered ? ' (on)' : ''}`}
            </button>
            <div className={`mt-4 flex flex-col gap-3 border-t border-line pt-4 xl:flex-row xl:items-center xl:justify-between ${filtering ? '' : 'max-sm:hidden'}`}>
              <div className="flex flex-wrap items-center gap-1.5">
                {sponsored && (tier || new Set(flagged.map(tierOf)).size > 1) && (
                  <>
                    <div role="group" aria-label="Sponsor tier" className="flex flex-wrap gap-1.5">
                      <button aria-pressed={!tier} onClick={() => setTier(null)} className={chip(!tier)}>
                        Any tier
                      </button>
                      {Object.entries(tierChips).map(([name, label]) => {
                        const total = flagged.filter((company) => tierOf(company) === name).length
                        return (
                          (total > 0 || tier === name) && (
                            <button key={name} aria-pressed={tier === name} onClick={() => setTier(tier === name ? null : name)} className={chip(tier === name)}>
                              {label}
                              <span className={`text-[11px] tabular-nums ${tier === name ? 'text-white/70' : ''}`}>{total}</span>
                            </button>
                          )
                        )
                      })}
                    </div>
                    <i className="mx-1.5 hidden h-5 w-px bg-line sm:block" />
                  </>
                )}
                <div role="group" aria-label="Show only" className="flex flex-wrap gap-1.5">
                  {Object.entries(filters).map(([flag, [label]]) => (
                    <button key={flag} aria-pressed={Boolean(on[flag])} onClick={() => setOn({ ...on, [flag]: !on[flag] })} className={chip(on[flag])}>
                      {label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="flex items-center gap-2.5">
                <span aria-hidden="true" className="text-meta font-semibold text-muted">
                  Sort
                </span>
                <Segmented
                  label="Sort"
                  value={sort}
                  onChange={setSort}
                  className="flex-1 sm:flex-none"
                  options={Object.entries(sorts)
                    .filter(([name]) => sponsored || name !== 'filings')
                    .map(([value, [label]]) => ({ value, label }))}
                />
              </div>
            </div>
          </Tile>

          <p role="status" className={words || filtered ? 'mb-3 flex items-baseline gap-3 px-1 text-[12px] text-muted' : 'sr-only'}>
            {words
              ? `${shown.length} ${shown.length === 1 ? 'company' : 'companies'} matching “${query.trim()}”`
              : `${shown.length} of ${view === 'targets' ? targets.length : rows.length} companies`}
            {filtered && (
              <button
                onClick={() => {
                  setQuery('')
                  setTier(null)
                  setOn({})
                }}
                className={`flex-none text-ink ${link}`}
              >
                Clear filters
              </button>
            )}
          </p>

          {shown.length ? (
            <ul className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
              <Parts size={12}>
                {shown.map((company) => (
                  <CompanyCard key={company.key} company={company} most={most} onToggle={toggle} onAdd={(item) => setAdding(item.name)} />
                ))}
              </Parts>
            </ul>
          ) : (
            <Tile className="py-12 text-center">
              <p className="font-semibold">No companies match</p>
              <p className="mt-1 text-muted">{view === 'targets' && !words ? 'Try the All view, or loosen the filters.' : 'Loosen the filters or check the spelling.'}</p>
            </Tile>
          )}
        </>
      )}

      {adding && (
        <AddRole
          company={adding}
          notice={notice?.error}
          onClose={() => setAdding(null)}
          onSubmit={(fields) => run(() => addRole(fields)).then((saved) => saved && setAdding(null))}
        />
      )}
      {!current && !adding && notice && <Toasts toasts={[notice]} undoWindow={undoWindow} onClose={() => setNotice(null)} />}
    </>
  )
}

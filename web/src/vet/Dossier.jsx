import { useEffect, useMemo, useState } from 'react'
import { Label } from '../ui/bento'
import { get, post, useAi, useSponsored } from '../api'
import { Notice, quiet } from '../Modal'
import { tierChips } from '../stages'
import { Arrow, Card, chip, Failure, NoAi, Segmented } from '../ui'
import { Bars, Columns, Gauge, Spark, Timeline, compact, status } from './charts'

const sources = {
  wiki: 'Wikidata',
  trust: 'Domain and message checks',
  sec: 'SEC EDGAR',
  news: 'GDELT',
  gnews: 'Google News',
  hn: 'Hacker News',
  github: 'GitHub',
  blog: 'Company blog',
}
const link = 'underline decoration-pill underline-offset-2 hover:decoration-ink'
const heading = 'text-[14px] font-semibold'
const origins = {
  input: 'your input',
  sender: 'the sender’s address',
  chosen: 'your pick',
  Wikidata: 'Wikidata',
  'your roles': 'roles in your feed',
  'its home page': 'its home page',
}
const levels = { green: 'Looks genuine', amber: 'Check before replying', red: 'Red flags', unknown: 'Not enough to check' }
const tones = { positive: 'bg-emerald-50 text-emerald-800 ring-emerald-200', neutral: 'bg-page text-muted ring-line', negative: 'bg-rose-50 text-rose-800 ring-rose-200' }
const count = (value) => (value == null ? '—' : value.toLocaleString('en-US'))
const year = 365.25 * 864e5

function Source({ href, children = 'source' }) {
  return href ? (
    <a href={href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[11px] font-medium text-muted hover:text-ink">
      {children}
      <Arrow />
    </a>
  ) : null
}

function Missing({ section, what }) {
  if (!section) return <div aria-busy="true" aria-label={`Loading ${what}`} className="skeleton mt-3 h-16" />
  const text =
    section.status === 'error'
      ? `Could not check ${what} (${section.error}).`
      : section.status === 'skipped' || section.status === 'retrying'
        ? section.note
        : `Not found in ${what}.`
  return <p className="mt-2 text-[12.5px] text-muted">{text}</p>
}

function Stat({ label, value, note, href, busy, children }) {
  return (
    <Card className="flex min-w-0 flex-col !p-4" aria-busy={busy || undefined}>
      <span className="text-[11px] font-medium tracking-[0.08em] text-muted uppercase">{label}</span>
      {busy ? (
        <span className="skeleton mt-1.5 h-[26px] w-16" />
      ) : children ?? (
        <b className="mt-1 truncate text-[22px] leading-tight font-bold tracking-[-0.02em]">
          {href ? (
            <a href={href} target="_blank" rel="noreferrer" className={link}>
              {value}
            </a>
          ) : (
            value
          )}
        </b>
      )}
      {(busy || note) && (
        <span className="mt-0.5 truncate text-[12px] text-muted" title={note}>
          {busy ? 'Checking…' : note}
        </span>
      )}
    </Card>
  )
}

function Scorecard({ dossier, evidence }) {
  const { trust = {}, sec = {}, wiki = {} } = dossier.sections
  const local = dossier.local
  const sponsored = useSponsored()
  const lastRound = sec.formD?.[0]
  const size = sec.employees ?? wiki.employees
  const waiting = !local && dossier.status === 'running'
  const stage = sec.public
    ? { value: `${sec.exchange} ${sec.ticker}`, note: 'Public company', href: evidence[sec.id]?.url }
    : lastRound
      ? { value: compact(lastRound.sold), note: `Form D · ${lastRound.date.slice(0, 7)}`, href: lastRound.url }
      : { value: '—', note: sec.status === 'skipped' ? 'SEC lookups off' : 'No SEC record found' }
  return (
    <div className={`grid grid-cols-2 gap-3 sm:grid-cols-3 ${sponsored ? 'xl:grid-cols-6' : 'xl:grid-cols-5'}`}>
      <Stat label="Trust" note={levels[trust.level ?? 'unknown']} busy={!trust.status}>
        <div className="mt-1 flex items-center">
          <Gauge score={trust.score} level={trust.level} />
        </div>
      </Stat>
      <Stat label={sec.public ? 'Listed' : 'Last raise'} busy={!sec.status} {...stage} />
      <Stat
        label="Employees"
        busy={!size && !(sec.status && wiki.status)}
        value={size ? count(size.value) : '—'}
        note={size ? `${sec.employees ? 'SEC 10-K' : 'Wikidata'}${size.date ? `, ${String(size.date).slice(0, 4)}` : ''}` : 'Headcount not found'}
        href={size && evidence[size.id]?.url}
      />
      {sponsored && (
        // TODO: use the shared H-1B sponsor formatter from fix/ux-today-roles once it lands
        <Stat
          label="H-1B sponsor"
          busy={waiting}
          value={!local ? '—' : local.tier ? tierChips[local.tier] : local.dol ? `${count(local.dol.h1b)} LCAs` : 'No data'}
          note={local?.dol ? `${count(local.dol.h1b)} H-1B · ${count(local.dol.perm)} PERM (${local.dol.year})` : local ? 'No DOL filings found' : 'No company name to match'}
          href={local?.known ? `#companies/${encodeURIComponent(local.key)}` : undefined}
        />
      )}
      <Stat label="Open roles" busy={waiting} value={local ? count(local.roles.count) : '—'} note="in your feed" />
      <Stat
        label="Connections"
        busy={waiting}
        value={local ? count(local.connections.count) : '—'}
        note={local && !local.connections.imported ? 'LinkedIn export not imported' : '1st-degree on LinkedIn'}
      />
    </div>
  )
}

function Trust({ trust, evidence }) {
  if (!trust || trust.status !== 'ok') return <Missing section={trust} what="the trust checks" />
  const order = ['critical', 'warning', 'good', 'info']
  return (
    <>
      {trust.note && <p className="mt-1 text-[12px] text-muted">{trust.note}</p>}
      <ul className="mt-3 flex flex-col gap-2">
        {[...trust.checks]
          .sort((a, b) => order.indexOf(a.level) - order.indexOf(b.level))
          .map((check) => (
            <li key={check.id} className="flex items-start gap-2.5">
              <span
                className="mt-0.5 inline-flex size-4 flex-none items-center justify-center rounded-full text-[10px] font-bold text-white"
                style={{ background: status[check.level][0], color: check.level === 'warning' ? '#111318' : undefined }}
                aria-label={status[check.level][1]}
              >
                {{ good: '✓', info: 'i', warning: '!', critical: '×' }[check.level]}
              </span>
              <span className="min-w-0 flex-1">
                {check.text}
                {check.excerpt && <q className="mt-0.5 block text-[12px] text-muted italic">{check.excerpt}</q>}
              </span>
              <Source href={evidence[check.id]?.url} />
            </li>
          ))}
      </ul>
    </>
  )
}

function Cited({ ids, evidence }) {
  return ids.map((id) =>
    evidence[id]?.url ? (
      <a key={id} href={evidence[id].url} target="_blank" rel="noreferrer" title={evidence[id].label} className="ml-1 rounded bg-page px-1 text-[10.5px] font-medium text-muted hover:bg-pill hover:text-ink">
        {id}
      </a>
    ) : (
      <span key={id} title={evidence[id]?.label ?? 'from this app'} className="ml-1 rounded bg-page px-1 text-[10.5px] font-medium text-muted">
        {id}
      </span>
    ),
  )
}

function Read({ dossier, onRead }) {
  const [state, setState] = useState({})
  const ai = useAi()
  const read = dossier.read
  const ask = () => {
    setState({ busy: true })
    post(`/vet/${dossier.key}/read`, {}).then(
      () => {
        setState({})
        onRead()
      },
      (error) => setState({ error: error.body?.error ?? 'The AI read failed. Try again.' }),
    )
  }
  return (
    <Card className="flex flex-col">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className={heading}>AI read</h2>
        {read && <span className="text-[11px] text-muted">{read.model} · from {read.evidence} evidence lines</span>}
      </div>
      {read ? (
        <>
          <p className="mt-2 text-[15px] font-semibold capitalize">{read.verdict}</p>
          <p className="mt-1 text-muted">{read.summary}</p>
          {[
            ['Strengths', read.strengths],
            ['Risks', read.risks],
            ['Ask the recruiter', read.questions],
          ].map(([title, rows]) => (
            <div key={title} className="mt-3">
              <h3 className="text-[11px] font-medium tracking-[0.08em] text-muted uppercase">{title}</h3>
              {rows.length ? (
                <ul className="mt-1 flex list-disc flex-col gap-1 pl-4">
                  {rows.map((row, index) => (
                    <li key={index}>
                      {row.text}
                      <Cited ids={row.evidence} evidence={dossier.evidence} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1 text-[12px] text-muted">None tied to the evidence.</p>
              )}
            </div>
          ))}
        </>
      ) : null}
      <div className="mt-auto pt-4">
        <button onClick={ask} disabled={state.busy || dossier.status !== 'done' || ai === false} className={`${quiet} disabled:opacity-40`}>
          {state.busy ? 'Reading…' : read ? 'Read again' : 'Get AI read'}
        </button>
        {ai === false && <NoAi />}
        {state.error && (
          <div className="mt-2">
            <Notice>{state.error}</Notice>
          </div>
        )}
      </div>
    </Card>
  )
}

function Events({ dossier }) {
  const events = dossier.timeline
  const [range, setRange] = useState('all')
  const now = Date.now()
  const first = events.length ? new Date(events[0].date + 'T00:00:00Z').getTime() : now - year
  const from = { '1y': now - year, '3y': now - 3 * year, all: Math.min(first - 0.05 * (now - first), now - year) }[range]
  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className={heading}>Timeline</h2>
        <Segmented
          label="Time range"
          value={range}
          onChange={setRange}
          options={[
            ['1y', '1 year'],
            ['3y', '3 years'],
            ['all', 'All'],
          ]}
        />
      </div>
      {events.length ? (
        <div className="mt-3">
          <Timeline events={events} from={from} to={now + 0.02 * (now - from)} />
        </div>
      ) : dossier.status === 'running' ? (
        <div aria-busy="true" aria-label="Loading timeline" className="skeleton mt-3 h-32" />
      ) : (
        <p className="mt-2 text-[12.5px] text-muted">No dated funding, filings, press spikes, launches or layoffs found.</p>
      )}
    </Card>
  )
}

function Money({ sec, contact }) {
  if (!sec || sec.status !== 'ok') return (
    <Card>
      <h2 className={heading}>Financials and funding</h2>
      {sec?.status === 'skipped' && !contact ? (
        <p className="mt-2 text-[12.5px] text-muted">
          SEC lookups off ·{' '}
          <a href="#settings/data" className={link}>
            Add an SEC contact
          </a>
        </p>
      ) : (
        <Missing section={sec} what="SEC EDGAR" />
      )}
    </Card>
  )
  if (sec.public) {
    const charts = [
      ['revenue', 'Revenue'],
      ['netIncome', 'Net income'],
      ['cash', 'Cash and equivalents'],
      ['operatingCash', 'Operating cash flow'],
    ]
    return (
      <Card>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className={heading}>Financials · annual 10-K</h2>
          <Source href={`https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${sec.cik}`}>EDGAR</Source>
        </div>
        <div className="mt-3 grid gap-x-6 gap-y-4 sm:grid-cols-2">
          {charts.map(([name, label]) => (
            <div key={name}>
              <h3 className="text-[12px] font-medium text-muted">{label}</h3>
              {sec.series[name]?.length ? <Columns points={sec.series[name]} label={label} /> : <p className="mt-2 text-[12px] text-muted">Not reported in XBRL.</p>}
            </div>
          ))}
        </div>
        <Filings sec={sec} />
      </Card>
    )
  }
  const rounds = [...sec.formD].reverse().flatMap((row) => (typeof row.sold === 'number' ? [{ ...row, value: row.sold }] : []))
  return (
    <Card>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className={heading}>Funding · SEC Form D</h2>
        <Source href={`https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${sec.cik}&type=D`}>EDGAR</Source>
      </div>
      <p className="mt-0.5 text-[12px] text-muted">Amount sold per filing. A D/A amends an earlier offering, so it can repeat a round.</p>
      {rounds.length ? (
        <Columns points={rounds} label="Sold" color="#8c456a" date={(point) => point.date.slice(0, 7)} />
      ) : (
        <p className="mt-2 text-[12px] text-muted">No Form D with a stated amount.</p>
      )}
      <ul className="mt-3 divide-y divide-line">
        {sec.formD.map((row) => (
          <li key={row.id} className="flex flex-wrap items-baseline gap-x-3 py-1.5 text-[12.5px]">
            <span className="w-20 text-muted tabular-nums">{row.date}</span>
            <span className="font-medium">{row.form}</span>
            <span>
              {typeof row.sold === 'number' ? compact(row.sold) : 'amount not stated'} sold of {typeof row.offered === 'number' ? compact(row.offered) : row.offered ?? 'unstated'}
            </span>
            <span className="ml-auto">
              <Source href={row.url}>filing</Source>
            </span>
          </li>
        ))}
      </ul>
    </Card>
  )
}

function Filings({ sec }) {
  return (
    <>
      <h3 className="mt-4 text-[12px] font-medium text-muted">Recent filings</h3>
      <ul className="mt-1 divide-y divide-line">
        {sec.filings.slice(0, 8).map((row) => (
          <li key={row.id} className="flex items-baseline gap-3 py-1.5 text-[12.5px]">
            <span className="w-20 text-muted tabular-nums">{row.date}</span>
            <span className="w-10 font-medium">{row.form}</span>
            <span className="min-w-0 flex-1 truncate text-muted">{row.items && `Items ${row.items}`}</span>
            <Source href={row.url}>filing</Source>
          </li>
        ))}
      </ul>
    </>
  )
}

function News({ news, gnews }) {
  const [tone, setTone] = useState('all')
  const [via, setVia] = useState('all')
  const articles = useMemo(
    () =>
      [...(news?.articles ?? []), ...(gnews?.articles ?? [])]
        .filter((row, index, rows) => rows.findIndex((other) => other.title === row.title) === index)
        .sort((a, b) => (b.date ?? '').localeCompare(a.date ?? '')),
    [news, gnews],
  )
  const shown = articles.filter((row) => (tone === 'all' || row.tone.label === tone) && (via === 'all' || row.via === via))
  return (
    <Card className="flex flex-col">
      <h2 className={heading}>Press</h2>
      {news?.volume?.length > 0 && (
        <div className="mt-2">
          <h3 className="text-[12px] font-medium text-muted">Articles a week, last 12 months · GDELT</h3>
          <Spark values={weekly(news.volume)} label="Weekly article count" end={news.volume.at(-1).date} color="#f0b03f" unit="articles" />
        </div>
      )}
      <div className="mt-3 flex gap-1.5 overflow-x-auto pb-1" role="group" aria-label="Filter headlines">
        {['all', 'positive', 'neutral', 'negative'].map((name) => (
          <button key={name} type="button" aria-pressed={tone === name} onClick={() => setTone(name)} className={chip(tone === name)}>
            {name === 'all' ? 'All tones' : name[0].toUpperCase() + name.slice(1)}
          </button>
        ))}
        <span className="mx-1 w-px flex-none bg-line" />
        {['all', 'GDELT', 'Google News'].map((name) => (
          <button key={name} type="button" aria-pressed={via === name} onClick={() => setVia(name)} className={chip(via === name)}>
            {name === 'all' ? 'All sources' : name}
          </button>
        ))}
      </div>
      {!news || !gnews ? (
        <div aria-busy="true" aria-label="Loading headlines" className="skeleton mt-3 h-24" />
      ) : (
        <>
          {[news, gnews].map(
            (section, index) =>
              section.status !== 'ok' && <Missing key={index} section={section} what={index ? 'Google News' : 'GDELT'} />,
          )}
          <ul className="mt-2 max-h-[420px] divide-y divide-line overflow-y-auto">
            {shown.slice(0, 40).map((row) => (
              <li key={row.id} className="py-2">
                <a href={row.url} target="_blank" rel="noreferrer" className="font-medium hover:underline">
                  {row.title}
                </a>
                <span className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-muted">
                  {row.source && <span className="rounded-full bg-page px-2 py-0.5 ring-1 ring-line">{row.source}</span>}
                  <span className={`rounded-full px-2 py-0.5 ring-1 ${tones[row.tone.label]}`} title={`Tone from ${row.tone.by}`}>
                    {row.tone.label}
                  </span>
                  <span className="tabular-nums">{row.date}</span>
                  <span>· {row.via}</span>
                </span>
              </li>
            ))}
            {!shown.length && <li className="py-2 text-[12.5px] text-muted">No headlines match.</li>}
          </ul>
        </>
      )}
    </Card>
  )
}

function weekly(volume) {
  const weeks = []
  for (let index = volume.length % 7; index < volume.length; index += 7) weeks.push(volume.slice(index, index + 7).reduce((sum, row) => sum + row.count, 0))
  return weeks
}

function HackerNews({ hn }) {
  const [kind, setKind] = useState('all')
  if (!hn || hn.status !== 'ok') return (
    <Card>
      <h2 className={heading}>Hacker News</h2>
      <Missing section={hn} what="Hacker News" />
    </Card>
  )
  const names = { company: 'From the company', launch: 'Launch', layoffs: 'Layoffs', mention: 'Mention' }
  const shown = hn.stories.filter((row) => kind === 'all' || row.kind === kind)
  return (
    <Card className="flex flex-col">
      <h2 className={heading}>Hacker News</h2>
      <div className="mt-2 flex gap-1.5 overflow-x-auto pb-1" role="group" aria-label="Filter stories">
        {['all', ...Object.keys(names).filter((name) => hn.stories.some((row) => row.kind === name))].map((name) => (
          <button key={name} type="button" aria-pressed={kind === name} onClick={() => setKind(name)} className={chip(kind === name)}>
            {name === 'all' ? `All ${hn.stories.length}` : names[name]}
          </button>
        ))}
      </div>
      <ul className="mt-2 max-h-[360px] divide-y divide-line overflow-y-auto">
        {shown.map((row) => (
          <li key={row.id} className="flex items-baseline gap-3 py-2">
            <span className="w-12 flex-none text-right text-[12px] font-semibold tabular-nums">{count(row.points)}</span>
            <span className="min-w-0 flex-1">
              <a href={row.url} target="_blank" rel="noreferrer" className="font-medium hover:underline">
                {row.title}
              </a>
              <span className="mt-0.5 flex flex-wrap gap-x-2 text-[11px] text-muted">
                <span>{names[row.kind]}</span>
                <span className="tabular-nums">{row.date}</span>
                <a href={row.thread} target="_blank" rel="noreferrer" className="hover:text-ink">
                  {count(row.comments)} comments
                </a>
              </span>
            </span>
          </li>
        ))}
      </ul>
    </Card>
  )
}

function Engineering({ github, blog, name, finished }) {
  const query = encodeURIComponent(name ?? '')
  return (
    <Card className="flex flex-col">
      <h2 className={heading}>Engineering and people</h2>
      <h3 className="mt-3 text-[12px] font-medium text-muted">GitHub</h3>
      {github?.status === 'ok' ? (
        <>
          <p className="mt-1">
            <a href={github.url} target="_blank" rel="noreferrer" className={`font-semibold ${link}`}>
              github.com/{github.org}
            </a>{' '}
            <span className="text-[12px] text-muted">· {github.how}</span>
          </p>
          <div className="mt-2 grid grid-cols-3 gap-2">
            {[
              ['Public repos', github.repos],
              ['Stars', github.stars],
              ['Followers', github.followers],
            ].map(([label, value]) => (
              <div key={label} className="rounded-xl bg-page px-3 py-2">
                <b className="block text-[16px] tabular-nums">{count(value)}</b>
                <span className="text-[11px] text-muted">{label}</span>
              </div>
            ))}
          </div>
          {github.weekly ? (
            <div className="mt-3">
              <h3 className="text-[12px] text-muted">Commits a week, last 52 weeks, in {github.counted.join(', ')}</h3>
              <Spark values={github.weekly} label="Weekly commits" end={finished} />
            </div>
          ) : (
            <p className="mt-2 text-[12px] text-muted">GitHub had no commit stats ready for its active repos. Refresh later.</p>
          )}
        </>
      ) : (
        <Missing section={github} what="GitHub" />
      )}
      <h3 className="mt-4 text-[12px] font-medium text-muted">Company blog</h3>
      {blog?.status === 'ok' ? (
        <ul className="mt-1 divide-y divide-line">
          {blog.posts.slice(0, 5).map((row) => (
            <li key={row.id} className="flex items-baseline gap-3 py-1.5">
              <a href={row.url} target="_blank" rel="noreferrer" className="min-w-0 flex-1 truncate hover:underline" title={row.title}>
                {row.title}
              </a>
              <span className="text-[11px] text-muted tabular-nums">{row.date}</span>
            </li>
          ))}
        </ul>
      ) : (
        <Missing section={blog} what="a feed linked from the company site" />
      )}
      <h3 className="mt-4 text-[12px] font-medium text-muted">Not read here: these need a sign-in</h3>
      <div className="mt-1 flex flex-wrap gap-2">
        <a href={`https://www.linkedin.com/search/results/content/?keywords=${query}`} target="_blank" rel="noreferrer" className={`${quiet} inline-flex items-center gap-1.5 !px-3 !py-1.5 text-[12px]`}>
          Open on LinkedIn <Arrow />
        </a>
        <a href={`https://wellfound.com/search?query=${query}`} target="_blank" rel="noreferrer" className={`${quiet} inline-flex items-center gap-1.5 !px-3 !py-1.5 text-[12px]`}>
          Open on Wellfound <Arrow />
        </a>
      </div>
    </Card>
  )
}

function InApp({ local, done, embedded }) {
  const sponsored = useSponsored()
  if (!local) return (
    <Card>
      <h2 className={heading}>In this app</h2>
      {done ? <p className="mt-2 text-[12.5px] text-muted">No company name to match against your data.</p> : <div aria-busy="true" aria-label="Loading" className="skeleton mt-3 h-24" />}
    </Card>
  )
  const dol = local.dol
  return (
    <Card className="flex flex-col">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className={heading}>In this app</h2>
        {local.known && !embedded && (
          <a href={`#companies/${encodeURIComponent(local.key)}`} className="text-[11px] font-medium text-muted hover:text-ink">
            Open in Companies
          </a>
        )}
      </div>
      {sponsored && <h3 className="mt-3 text-[12px] font-medium text-muted">H-1B and green card filings</h3>}
      {!sponsored ? null : dol ? (
        <>
          <div className="mt-2">
            <Bars
              label="DOL filings"
              rows={[
                { label: `H-1B LCAs ${dol.year}`, value: dol.h1b, title: dol.h1bCertified != null ? `${Math.round(dol.h1bCertified * 100)}% certified` : undefined },
                { label: `PERM ${dol.year}`, value: dol.perm, title: dol.permCertified != null ? `${Math.round(dol.permCertified * 100)}% certified` : undefined },
                ...(local.filings != null ? [{ label: `H-1B ${local.period}`, value: local.filings, title: 'Sponsor list filings' }] : []),
              ]}
            />
          </div>
          <p className="mt-2 text-[11px] text-muted">
            One fiscal year of DOL data is on file, so there is no multi-year trend yet. Entities: {dol.entities.join(', ')}.
          </p>
          {dol.roles.length > 0 && (
            <ul className="mt-2 flex flex-col gap-0.5 text-[12px]">
              {dol.roles.map((role) => (
                <li key={role.title} className="flex justify-between gap-2">
                  <span>{role.title}</span>
                  <span className="text-muted tabular-nums">
                    {count(role.count)} · median ${Math.round(role.wage / 1000)}k
                  </span>
                </li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <p className="mt-1 text-[12.5px] text-muted">No DOL H-1B or PERM filings found under this name.</p>
      )}
      {sponsored && local.policy && <p className="mt-2 text-[12px] font-medium text-rose-800">{local.policy}</p>}
      <h3 className={`${sponsored ? 'mt-4' : 'mt-3'} text-[12px] font-medium text-muted`}>Open roles in your feed</h3>
      {local.roles.top.length ? (
        <ul className="mt-1 divide-y divide-line">
          {local.roles.top.map((role) => (
            <li key={role.id} className="flex items-baseline gap-3 py-1.5">
              <a href={role.url} target="_blank" rel="noreferrer" className="min-w-0 flex-1 truncate hover:underline">
                {role.title}
              </a>
              <span className="text-[12px] font-semibold tabular-nums">{role.score}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-1 text-[12.5px] text-muted">None open right now.</p>
      )}
      {local.leads.length > 0 && (
        <>
          <h3 className="mt-4 text-[12px] font-medium text-muted">Your applications</h3>
          <ul className="mt-1 flex flex-col gap-1">
            {local.leads.map((lead) => (
              <li key={lead.id} className="flex items-baseline justify-between gap-3">
                <span className="truncate">{lead.title}</span>
                <span className="rounded-full bg-page px-2 py-0.5 text-[11px] font-medium">{lead.stage}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      <h3 className="mt-4 text-[12px] font-medium text-muted">Your connections{local.connections.count > 0 && ` · ${count(local.connections.count)}`}</h3>
      {local.connections.people.length ? (
        <ul className="mt-1 flex flex-col gap-1">
          {local.connections.people.map((person) => (
            <li key={person.url || person.name} className="flex items-baseline justify-between gap-3">
              <a href={person.url} target="_blank" rel="noreferrer" className="truncate hover:underline">
                {person.name}
              </a>
              <span className="truncate text-[11px] text-muted">{person.title}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-1 text-[12.5px] text-muted">
          {local.connections.imported ? (
            'No 1st-degree connections work here.'
          ) : (
            <a href="#settings/data" className={link}>
              Import your LinkedIn connections
            </a>
          )}
        </p>
      )}
    </Card>
  )
}

function About({ wiki, sec }) {
  if (!wiki || wiki.status !== 'ok') return (
    <Card>
      <h2 className={heading}>About</h2>
      <Missing section={wiki} what="Wikidata" />
    </Card>
  )
  const facts = [
    ['Founded', wiki.founded?.value, wiki.url],
    ['Headquarters', wiki.hq?.value, wiki.url],
    ['Listed', wiki.listing && `${wiki.listing.exchange}${wiki.listing.ticker ? ` · ${wiki.listing.ticker}` : ''}`, wiki.url],
    ['Industry (SEC)', sec?.sic || null, null],
  ].filter((row) => row[1])
  return (
    <Card>
      <div className="flex items-baseline justify-between gap-2">
        <h2 className={heading}>About</h2>
        <Source href={wiki.url}>Wikidata</Source>
      </div>
      {wiki.description && <p className="mt-1 text-muted first-letter:uppercase">{wiki.description}</p>}
      <dl className="mt-3 grid grid-cols-2 gap-2">
        {facts.map(([label, value, href]) => (
          <div key={label} className="rounded-xl bg-page px-3 py-2">
            <dt className="text-[11px] text-muted">{label}</dt>
            <dd className="font-semibold">{href ? <a href={href} target="_blank" rel="noreferrer" className={link}>{value}</a> : value}</dd>
          </div>
        ))}
      </dl>
      {wiki.wikipedia && (
        <p className="mt-3 text-[12.5px] leading-relaxed">
          {wiki.wikipedia.extract}{' '}
          <Source href={wiki.wikipedia.url}>Wikipedia</Source>
        </p>
      )}
    </Card>
  )
}

// a dropped poll while the dossier builds is retried, backing off, before it counts as a failure
function usePolled(id, onDone) {
  const [state, setState] = useState({ loading: true })
  const [again, setAgain] = useState(0)
  useEffect(() => {
    let stop = false
    let timer
    let misses = 0
    const load = () =>
      get(`/vet/${id}`).then(
        (data) => {
          if (stop) return
          misses = 0
          setState({ data })
          if (data.status === 'running') timer = setTimeout(load, 1200)
          else onDone?.()
        },
        (error) => {
          if (stop) return
          if (error.status !== 404 && ++misses < 4) timer = setTimeout(load, 1200 * 2 ** misses)
          else setState({ error })
        },
      )
    load()
    return () => {
      stop = true
      clearTimeout(timer)
    }
  }, [id, again])
  return [state, () => setAgain((count) => count + 1)]
}

function Elapsed({ since }) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  return <span className="tabular-nums">{Math.max(0, Math.round((now - Date.parse(since)) / 1000))} s</span>
}

// embedded: shown as a company page's Background, so it does not link to that page. onMissing: no check has this address
export default function Dossier({ id, onChange, embedded, onMissing }) {
  const [state, reload] = usePolled(id, onChange)
  const [refreshing, setRefreshing] = useState(false)
  const missing = state.error?.status === 404
  useEffect(() => void (missing && onMissing?.()), [missing])
  if (missing) return (
    <Card className="py-10 text-center">
      <p className="font-semibold">No check at “{id}”</p>
    </Card>
  )
  if (state.error) return (
    <Card>
      <Failure what={`this dossier (the server answered ${state.error.status ?? 'nothing'})`} retry={reload} />
    </Card>
  )
  if (!state.data) return <div aria-busy="true" aria-label="Loading dossier" className="skeleton h-96 rounded-[20px]" />
  const stopped = { status: 'skipped', note: 'Not checked: the build stopped. Refresh to finish it.' }
  const dossier = state.data.status === 'stopped' ? { ...state.data, sections: { ...Object.fromEntries(Object.keys(sources).map((name) => [name, stopped])), ...state.data.sections } } : state.data
  const { identity, sections, evidence } = dossier
  const name = sections.wiki?.label ?? identity.name ?? identity.domain
  const unchecked = Object.keys(sources).filter((key) => sections[key]?.status === 'error').map((key) => sources[key])
  const refresh = () => {
    setRefreshing(true)
    post(`/vet/${id}/refresh`, {})
      .then(() => {
        reload()
        onChange()
      })
      .finally(() => setRefreshing(false))
  }
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <Card className="!py-4">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <div className="min-w-0 flex-1">
            {dossier.message && <Label>Message check</Label>}
            <h1 className="truncate text-[22px] font-bold tracking-[-0.02em]">{name ?? 'No company named'}</h1>
            <p className="text-[12px] text-muted">
              {identity.domain ? (
                <>
                  <a href={`https://${identity.domain}`} target="_blank" rel="noreferrer" className={link}>
                    {identity.domain}
                  </a>{' '}
                  (site from {origins[identity.domainFrom] ?? identity.domainFrom ?? 'Wikidata'})
                </>
              ) : (
                'No company website found'
              )}
              {identity.senderAddress && ` · sender ${identity.senderAddress}`}
              {dossier.finished && ` · built ${dossier.finished.slice(0, 16).replace('T', ' ')} UTC`}
            </p>
          </div>
          <button onClick={refresh} disabled={refreshing || dossier.status === 'running'} className={`${quiet} disabled:opacity-40`}>
            {dossier.status === 'running' ? 'Building…' : 'Refresh'}
          </button>
        </div>
        {dossier.status !== 'done' && (
          <ul className="mt-3 flex flex-wrap gap-1.5" aria-label="Sources">
            {Object.entries(sources).map(([key, label]) => (
              <li key={key} className="inline-flex items-center gap-1.5 rounded-full bg-page px-2.5 py-1 text-[11px] text-muted">
                <i
                  className={`size-1.5 rounded-full ${sections[key] ? '' : 'animate-pulse bg-[#c9cdd4]'}`}
                  style={sections[key] ? { background: { retrying: status.warning[0], ok: status.good[0] }[sections[key].status] ?? '#c9cdd4' } : undefined}
                />
                {label}
                {sections[key]?.status === 'error' && <span className="sr-only"> could not be checked</span>}
              </li>
            ))}
            {dossier.status === 'running' && (
              <li className="self-center text-[12px] text-muted" role="status">
                {Object.keys(sources).filter((name) => sections[name] && sections[name].status !== 'retrying' && !sections[name].more).length} of {Object.keys(sources).length} sources ·{' '}
                <Elapsed since={dossier.started} />
              </li>
            )}
            {dossier.status === 'stopped' && <li className="text-[12px] text-muted">The build stopped when the app restarted. Refresh to finish it.</li>}
          </ul>
        )}
        {dossier.status === 'done' && unchecked.length > 0 && <p className="mt-2 text-[12px] text-muted">Could not check: {unchecked.join(', ')}</p>}
      </Card>
      <Scorecard dossier={dossier} evidence={evidence} />
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-2">
        <Card>
          <h2 className={heading}>Is this real?</h2>
          <Trust trust={sections.trust} evidence={evidence} />
        </Card>
        <Read dossier={dossier} onRead={reload} />
      </div>
      <Events dossier={dossier} />
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-2">
        <Money sec={sections.sec} contact={dossier.secContact} />
        <About wiki={sections.wiki} sec={sections.sec} />
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-2">
        <News news={sections.news} gnews={sections.gnews} />
        <HackerNews hn={sections.hn} />
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-2">
        <Engineering github={sections.github} blog={sections.blog} name={name} finished={dossier.finished ?? dossier.started} />
        <InApp local={dossier.local} done={dossier.status !== 'running'} embedded={embedded} />
      </div>
      <p className="text-center text-[11px] text-muted">
        Public sources only: SEC EDGAR, Wikidata and Wikipedia, GDELT, Google News, Hacker News, GitHub, RDAP and public DNS. {Object.keys(evidence).length} linked facts.
      </p>
    </div>
  )
}

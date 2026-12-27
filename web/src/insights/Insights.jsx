import { useMarkets, useResource, useSponsored } from '../api'
import Info from '../Info'
import { count as countIn } from '../search'
import { number, plural } from '../terms'
import { Arrow, Failure } from '../ui'
import Calculators from './Calculators'
import Community from './Community'
import Locations from './Locations'
import Pay from './Pay'
import Skills from './Skills'
import { Heading, rolesIn } from './shared'
import { BigNumber, Label, Tile } from '../ui/bento'

const sections = [
  ['locations', 'Locations'],
  ['pay', 'Pay'],
  ['calculators', 'Calculators'],
  ['skills', 'Skills'],
]
const last = [['sources', 'Sources']]
const percent = (rate) => `${+(rate * 100).toFixed(3)}%`
const top = (brackets) => (brackets.length ? `${percent(brackets[0][1])}–${percent(brackets.at(-1)[1])}` : 'None on wages')

function Source({ href, children }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 underline decoration-pill underline-offset-2 hover:decoration-ink">
      {children}
      <Arrow />
    </a>
  )
}

function Sources({ reference }) {
  const rows = [
    ...Object.values(reference.places).map((place) => [
      `${place.label} prices`,
      `${place.rpp} · ${place.rppArea}`,
      `${reference.rpp.year}`,
      place.rppSource,
    ]),
    ['Federal income tax', `${top(reference.federal.brackets)} · $${reference.federal.deduction.toLocaleString('en-US')} standard deduction`, reference.federal.year, reference.federal.source],
    ['Social Security and Medicare', `6.2% to $${reference.payroll.wageBase.toLocaleString('en-US')} · 1.45% · 0.9% over $200,000`, reference.payroll.year, reference.payroll.source],
    ...Object.values(reference.states).map((state) => [`${state.label} income tax`, state.note ?? top(state.brackets), state.year, state.source]),
    ['California disability insurance', percent(reference.states.CA.payroll), reference.states.CA.year, reference.states.CA.payrollSource],
    ...Object.values(reference.cities).map((city) => [`${city.label} income tax`, top(city.brackets), city.year, city.source]),
  ]
  return (
    <Tile>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <Label as="h3">Reference figures</Label>
        <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-900 ring-1 ring-amber-200">Estimates</span>
      </div>
      <p className="mt-1 max-w-[90ch] text-[12px] text-muted">
        {reference.note} Prices are {reference.rpp.name}; “{reference.places[reference.baseline].label} prices” restates an amount at the {reference.places[reference.baseline].label} metro’s price level.
      </p>
      <ul className="mt-3 grid gap-x-8 text-[12.5px] md:grid-cols-2">
        {rows.map(([name, value, year, href]) => (
          <li key={name} className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-4 border-b border-line py-2">
            <span>
              <span className="block font-medium">{name}</span>
              <span className="text-muted tabular-nums">{value}</span>
            </span>
            <span className="flex items-baseline gap-2 whitespace-nowrap text-muted tabular-nums">
              {year}
              <Source href={href}>Source</Source>
            </span>
          </li>
        ))}
      </ul>
    </Tile>
  )
}

function Numbers({ data, count }) {
  const sponsored = useSponsored()
  const pick = data.recommendation
  const tiles = [
    ['decide', 'Open roles', number(count({})), rolesIn({}), 'See them'],
    ['neutral', 'Postings scanned', data.scanned.toLocaleString('en-US')],
    ['neutral', 'Markets compared', data.markets.length],
    pick && ['progress', `Most strong matches${sponsored ? ' at sponsors' : ''}`, pick.depth.count, rolesIn({ market: pick.depth.name }), `See all ${plural(count({ market: pick.depth.name }), 'role')} in ${pick.depth.name}`],
  ].filter(Boolean)
  return (
    <div className="mt-2 grid grid-cols-2 gap-3 lg:grid-cols-4">
      {tiles.map(([tone, name, value, href, more]) => (
        <Tile key={name} tone={tone} className="flex min-h-[132px] flex-col">
          <Label as="h2">
            {name}
            {tone === 'decide' && (
              <Info label={name}>
                Every role in Find you haven’t passed on, with similar ones grouped.
              </Info>
            )}
          </Label>
          <BigNumber value={value} className="mt-auto pt-3" />
          {href && (
            <a href={href} className="mt-2 self-start font-bold underline underline-offset-2">
              {more}
            </a>
          )}
        </Tile>
      ))}
    </div>
  )
}

function Skeleton() {
  return (
    <div aria-busy="true" aria-label="Loading the market" className="grid grid-cols-1 gap-3 lg:grid-cols-12">
      {['lg:col-span-3', 'lg:col-span-3', 'lg:col-span-3', 'lg:col-span-3', 'lg:col-span-4', 'lg:col-span-8'].map((span, index) => (
        <Tile key={index} className={span}>
          <div className="skeleton h-4 w-32" />
          {[...Array(5).keys()].map((line) => (
            <div key={line} className="skeleton mt-3 h-6" />
          ))}
        </Tile>
      ))}
    </div>
  )
}

export default function Insights() {
  const insights = useResource('/insights')
  const feed = useResource('/feed')
  const markets = useMarkets()
  const count = (filters) => countIn(feed.data.jobs, filters, markets)
  const notes = useResource('/community').data?.notes ?? []
  const data = insights.data
  const checked = data?.checked && new Date(data.checked).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4 pt-4 pb-1">
        <div>
          <h1 className="text-[26px] leading-tight font-black tracking-[-0.03em]">Market</h1>
          {checked && <p className="mt-0.5 text-muted">Updated {checked}</p>}
        </div>
      </div>
      <nav aria-label="Market sections" className="top-0 z-10 -mx-4 bg-page px-4 py-2 sm:sticky sm:-mx-10 sm:px-10">
        <div className="flex w-full flex-wrap gap-1 rounded-[12px] bg-neutral p-1 ring-1 ring-tile-line ring-inset sm:w-max sm:flex-nowrap">
          {[...sections, ...(notes.length ? [['community', 'Community']] : []), ...last].map(([id, name]) => (
            <button
              key={id}
              type="button"
              onClick={() => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' })}
              className="flex min-h-9 flex-1 items-center justify-center rounded-[8px] px-3.5 font-semibold whitespace-nowrap text-muted transition-colors hover:bg-page hover:text-ink pointer-coarse:min-h-11"
            >
              {name}
            </button>
          ))}
        </div>
      </nav>
      {insights.loading || feed.loading || !markets.length ? (
        <div className="pt-6">
          <Skeleton />
        </div>
      ) : insights.error || feed.error ? (
        <Tile className="mt-6">
          <Failure what="the market" retry={() => [insights, feed].forEach((one) => one.error && one.retry())} />
        </Tile>
      ) : (
        <div key={JSON.stringify([data.inputs, data.markets.map((market) => market.name)])}>
          <Numbers data={data} count={count} />
          <Heading
            id="locations"
            title="Locations"
            note={`A role listed in several of your markets counts in each${data.multiMarket ? ` (${data.multiMarket.toLocaleString('en-US')} are)` : ''}, so the rows add up to more than ${number(count({}))}.`}
          />
          <Locations data={data} count={count} />
          <Heading id="pay" title="Pay" note="Only postings in your role families that list a base range, from the best-ranked market each one lists." />
          <Pay data={data} count={count} />
          <Heading id="calculators" title="Calculators" note="Estimates, from the tax and price figures under Sources." />
          <Calculators data={data} />
          <Heading id="skills" title="Skills market" />
          <Skills skills={data.skills} />
          {notes.length > 0 && (
            <>
              <Heading id="community" title="Community notes" note="From forums and blogs, found by the daily web research. Each is one person’s view, so check the source before you act on it." />
              <Community notes={notes} />
            </>
          )}
          <Heading id="sources" title="Sources" />
          <Sources reference={data.reference} />
        </div>
      )}
    </>
  )
}

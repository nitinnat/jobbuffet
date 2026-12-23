import { useResource, useSponsored } from '../api'
import { counted, terms } from '../terms'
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
const count = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten']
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

function Numbers({ data }) {
  const sponsored = useSponsored()
  const pick = data.recommendation
  const tiles = [
    ['decide', 'Eligible roles', data.roles.toLocaleString('en-US'), '#roles', 'See them'],
    ['neutral', 'Postings scanned', data.scanned.toLocaleString('en-US')],
    ['neutral', 'Markets compared', data.markets.length],
    pick && ['progress', `Most strong matches${sponsored ? ' at sponsors' : ''}`, pick.depth.count, rolesIn({ market: pick.depth.name }), `See ${pick.depth.name}`],
  ].filter(Boolean)
  return (
    <div className="mt-2 grid grid-cols-2 gap-3 lg:grid-cols-4">
      {tiles.map(([tone, name, value, href, more]) => (
        <Tile key={name} tone={tone} className="flex min-h-[132px] flex-col">
          <Label as="h2">{name}</Label>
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
  const notes = useResource('/community').data?.notes ?? []
  const sponsored = useSponsored()
  const filings = sponsored ? ', H-1B filings' : ''
  const data = insights.data
  const checked = data?.checked && new Date(data.checked).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4 pt-4 pb-1">
        <div>
          <h1 className="text-[26px] leading-tight font-black tracking-[-0.03em]">Market</h1>
          <p className="mt-1 max-w-[66ch] text-muted">Where and what to apply to, from your open roles{filings} and estimated tax and prices.</p>
          {data && (
            <p className="mt-1 max-w-[76ch] text-[12px] text-muted">
              <a href="#roles" className="font-semibold text-ink underline underline-offset-2">
                {counted(data.roles, 'eligible')}
              </a>{' '}
              {checked && `as of ${checked}`}: the {data.scanned.toLocaleString('en-US')} live postings scanned, less the ones you passed, saved or applied to,
              old postings and management roles{sponsored && ', and employers on record as not sponsoring'}, with duplicate requisitions folded into one.
            </p>
          )}
        </div>
      </div>
      <nav aria-label="Market sections" className="sticky top-0 z-10 -mx-4 bg-page px-4 py-2 sm:-mx-10 sm:px-10">
        <div className="flex w-full gap-1 overflow-x-auto rounded-[12px] bg-neutral p-1 ring-1 ring-tile-line ring-inset sm:w-max">
          {[...sections, ...(notes.length ? [['community', 'Community']] : [])].map(([id, name]) => (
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
      {insights.loading ? (
        <div className="pt-6">
          <Skeleton />
        </div>
      ) : insights.error ? (
        <Tile className="mt-6">
          <Failure what="the market" retry={insights.retry} />
        </Tile>
      ) : (
        <div className="animate-rise">
          <Numbers data={data} />
          <Heading
            id="locations"
            title="Locations"
            note={`Your ${count[data.markets.length] ?? data.markets.length} markets side by side: depth of matching roles, ${sponsored ? 'sponsor strength ' : ''}and what a typical base is worth after tax and prices. A role listed in several of your markets counts in each${data.multiMarket ? ` (${data.multiMarket.toLocaleString('en-US')} are)` : ''}, so the rows add up to more than ${data.roles.toLocaleString('en-US')}.`}
          />
          <Locations data={data} />
          <Heading id="pay" title="Pay" note="Posted base ranges in your role families, from the best-ranked market each posting lists." />
          <Pay data={data} />
          <Heading id="calculators" title="Calculators" note="Tax and prices come from the reference figures below. Your inputs are saved on this computer only." />
          <Calculators data={data} />
          <Heading id="skills" title="Skills market" />
          <Skills skills={data.skills} />
          {notes.length > 0 && (
            <>
              <Heading id="community" title="Community notes" note="Tips the daily web research picked up from forums and blogs, newest first. They are one person’s view: check the source before you act on one." />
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

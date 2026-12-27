import Info from '../Info'
import { useSponsored } from '../api'
import { useKept } from '../place'
import { number, plural } from '../terms'
import { chip } from '../ui'
import { Axis, Mix, MixLegend, PayLegend, Range, domain, label, rolesIn, short } from './shared'
import { Label, Tile } from '../ui/bento'

const names = { Remote: 'Remote US', NYC: 'New York' }
const tiers = { strong: 'Likely sponsor', some: 'Sometimes sponsors', thin: 'Rarely sponsors', none: 'Doesn’t sponsor' }
const shown = (name) => names[name] ?? name
const baseline = (reference) => reference.places[reference.baseline].label
const filed = (row) => (row.filings ? `${plural(row.filings, 'filing')} here` : (tiers[row.tier] ?? 'No sponsor record'))

function Adjusted({ places }) {
  return places.map((place) => (
    <span key={place.place} className="block whitespace-nowrap">
      <b className="font-semibold tabular-nums">{short(place.adjusted)}</b>
      {places.length > 1 && <span className="text-[11px] text-muted"> {place.label}</span>}
    </span>
  ))
}

function Recommendation({ data, count }) {
  const pick = data.recommendation
  const reference = data.reference
  const remote = reference.places[reference.markets.Remote?.[0]]
  const sponsored = useSponsored()
  return (
    <Tile tone="decide" className="flex flex-col gap-4 lg:col-span-4">
      <Label as="h3">
        Where to look first
        <Info label="where to look first">
          Strong matches score {data.strong}+{sponsored && ' at employers with strong or some H-1B filings'}. Pay is each market’s median posted midpoint, less estimated tax,
          at regional prices.{remote && ` Remote assumes you live in ${reference.states[remote.state].label}.`}
        </Info>
      </Label>
      {pick ? (
        <>
          <p className="text-[19px] leading-[1.3] font-semibold tracking-[-0.01em] text-balance">
            <span className="score-text">{shown(pick.depth.name)}</span> has the most strong matches{sponsored && ' at established sponsors'}, {pick.depth.count}.
          </p>
          <a href={rolesIn({ market: pick.depth.name })} className="-mt-2 self-start rounded-full bg-white/10 px-3 py-1.5 text-[12.5px] font-semibold text-deck-text hover:bg-white/15">
            See all {plural(count({ market: pick.depth.name }), 'role')} in {shown(pick.depth.name)}
          </a>
          {pick.pay && (
            <p className="text-[15px] leading-[1.4] text-deck-body">
              {pick.pay.name === 'Remote' ? `Remote work from ${remote.label.replace('Remote, ', '')}` : shown(pick.pay.name)} keeps the most of a typical posted base:{' '}
              <b className="text-deck-text">{short(pick.pay.amount)}</b> after tax, in {baseline(reference)} prices.
            </p>
          )}
        </>
      ) : (
        <p className="text-deck-body">No live roles yet. Run a scan to see where they are.</p>
      )}
    </Tile>
  )
}

function Comparison({ data, count }) {
  const sponsored = useSponsored()
  const strong = sponsored ? 'Strong at sponsors' : 'Strong matches'
  const adjusted = `After tax, ${baseline(data.reference)} prices`
  const columns = 'lg:grid-cols-[minmax(7rem,1fr)_4.5rem_minmax(8rem,1.4fr)_6.5rem_5.5rem_6.5rem_8rem]'
  return (
    <Tile className="lg:col-span-8">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <Label as="h3">Your markets</Label>
        <MixLegend parts={data.markets[0].scores} />
      </div>
      <div role="table" aria-label="Market comparison" className="mt-3 text-[13px]">
        <div role="row" className={`hidden gap-4 border-b border-line pb-2 lg:grid ${columns} ${label}`}>
          {['Market', 'Roles', 'Score mix', strong, 'Employers', 'Median base', adjusted].map((name) => (
            <span role="columnheader" key={name} className="text-[11.5px]">
              {name}
            </span>
          ))}
        </div>
        {data.markets.map((market) => (
          <div role="row" key={market.name} className={`grid grid-cols-2 gap-x-4 gap-y-2.5 border-b border-line py-3 last:border-0 lg:items-center ${columns}`}>
            <span role="cell" className="col-span-2 flex items-baseline justify-between font-semibold lg:col-span-1">
              <a href={rolesIn({ market: market.name })} className="underline decoration-pill underline-offset-2 hover:decoration-ink">
                {shown(market.name)}
              </a>
              <span className="text-[12px] font-medium text-muted tabular-nums lg:hidden">{plural(count({ market: market.name }), 'role')}</span>
            </span>
            {[
              ['Roles', <b className="font-semibold tabular-nums">{number(count({ market: market.name }))}</b>, 'hidden lg:flex'],
              ['Score mix', <Mix parts={market.scores} name={shown(market.name)} />, 'flex col-span-2 lg:col-span-1'],
              [
                strong,
                sponsored ? (
                  <span className="tabular-nums">
                    {market.strongSponsored} <span className="text-muted">/ {market.strong} strong</span>
                  </span>
                ) : (
                  <span className="tabular-nums">{market.strong}</span>
                ),
              ],
              ['Employers', <span className="tabular-nums">{market.employers}</span>],
              ['Median base', <span className="tabular-nums">{market.pay ? `${short(market.pay.low)}–${short(market.pay.high)}` : '—'}</span>],
              [adjusted, market.pay && market.places.length ? <Adjusted places={market.places} /> : '—'],
            ].map(([name, value, span = '']) => (
              <span role="cell" key={name} className={`flex-col gap-0.5 ${span || 'flex'}`}>
                <span className={`${label} text-[11px] lg:sr-only`}>{name}</span>
                {value}
              </span>
            ))}
          </div>
        ))}
      </div>
    </Tile>
  )
}

function PayByMarket({ data }) {
  const markets = data.markets.filter((market) => market.pay)
  const scale = domain(markets.map((market) => market.pay), data.pay.floor)
  return (
    <Tile className="flex flex-col lg:col-span-7">
      <Label as="h3">Posted base pay by market</Label>
      <div className="mt-1.5">
        <PayLegend line={data.pay.floor} />
      </div>
      <ul className="mt-4 flex flex-1 flex-col justify-center gap-1.5">
        {markets.map((market) => (
          <li key={market.name} className="grid grid-cols-[5.5rem_1fr_3.5rem] items-center gap-3 sm:grid-cols-[7rem_1fr_5.5rem]">
            <span className="truncate">{shown(market.name)}</span>
            <Range range={market.pay} scale={scale} line={data.pay.floor} name={shown(market.name)} />
            <span className="text-right text-[12px] whitespace-nowrap text-muted tabular-nums">{market.pay.n}<span className="hidden sm:inline"> posted</span></span>
          </li>
        ))}
        <li className="grid grid-cols-[5.5rem_1fr_3.5rem] gap-3 sm:grid-cols-[7rem_1fr_5.5rem]">
          <span />
          <Axis scale={scale} />
        </li>
      </ul>
    </Tile>
  )
}

function Detail({ data, count }) {
  const [name, setName] = useKept('market', data.recommendation?.depth.name ?? data.markets[0].name)
  const market = data.markets.find((row) => row.name === name) ?? data.markets[0]
  const most = Math.max(1, ...market.top.map((row) => row.roles))
  const sponsored = useSponsored()
  return (
    <Tile className="lg:col-span-5">
      <Label as="h3">Who is hiring</Label>
      <div role="group" aria-label="Market" className="mt-3 flex flex-wrap gap-1.5">
        {data.markets.map((row) => (
          <button key={row.name} type="button" aria-pressed={row.name === name} onClick={() => setName(row.name)} className={chip(row.name === name)}>
            {shown(row.name)}
            <span className={`text-[11px] tabular-nums ${row.name === name ? 'text-white/70' : ''}`}>{number(count({ market: row.name }))}</span>
          </button>
        ))}
      </div>
      <p className="mt-2 text-[12px] text-muted">
        <a href={rolesIn({ market: market.name })} className="font-semibold text-ink underline underline-offset-2">
          {plural(count({ market: market.name }), 'role')}
        </a>{' '}
        at {market.employers} employers
        {sponsored && ` · ${market.sponsoredShare ?? 0}% at strong or some sponsors`}
        {sponsored && market.regionFilings != null && ` · ${market.regionFilings.toLocaleString('en-US')} H-1B filings here by employers hiring`}
      </p>
      {market.top.length ? (
        <ol className="mt-3 grid grid-cols-[minmax(0,7.5rem)_1fr] items-center gap-x-3 gap-y-2 text-[12.5px] sm:grid-cols-[minmax(0,8rem)_1fr_auto]">
          {market.top.map((row) => (
            <li key={row.name} className="contents">
              <span className="flex min-w-0 flex-col">
                <a href={`#companies/${encodeURIComponent(row.name)}`} className="truncate underline-offset-2 hover:underline">
                  {row.name}
                </a>
                {sponsored && <span className="truncate text-[11px] text-muted sm:hidden">{filed(row)}</span>}
              </span>
              <span className="flex items-center gap-2">
                <span className="h-2 flex-1 rounded-full bg-line">
                  <i className="block h-2 min-w-1 rounded-full bg-ink" style={{ width: `${(100 * row.roles) / most}%` }} />
                </span>
                <a href={rolesIn({ market: market.name, company: row.name })} aria-label={`${plural(count({ market: market.name, company: row.name }), 'role')} at ${row.name} in ${shown(market.name)}`} className="tap w-6 text-right tabular-nums underline decoration-pill underline-offset-2 hover:decoration-ink">
                  {number(count({ market: market.name, company: row.name }))}
                </a>
              </span>
              <span className="hidden text-right text-[11.5px] whitespace-nowrap text-muted sm:block">{sponsored && filed(row)}</span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="py-6 text-center text-muted">No live roles in this market.</p>
      )}
    </Tile>
  )
}

export default function Locations({ data, count }) {
  return (
    <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
      <Recommendation data={data} count={count} />
      <Comparison data={data} count={count} />
      <PayByMarket data={data} />
      <Detail data={data} count={count} />
    </div>
  )
}

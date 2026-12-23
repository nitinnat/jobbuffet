import { useEffect, useRef, useState } from 'react'
import { post } from '../api'
import { label, money, signed } from './shared'
import { Label, Tile } from '../ui/bento'

const field = 'w-full rounded-xl border border-line bg-page px-3 py-2 text-[14px] tabular-nums transition-colors outline-none focus:border-ink focus:bg-white'
const blankOffer = (place) => ({ place, base: null, bonus: null, equity: null, years: 4, signOn: null })

function Amount({ name, value, onChange, suffix }) {
  return (
    <label className="flex flex-col gap-1">
      <span className={label}>{name}</span>
      <span className="relative">
        {!suffix && <span className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted">$</span>}
        <input
          inputMode="numeric"
          value={value == null ? '' : value.toLocaleString('en-US')}
          onChange={(event) => {
            const digits = event.target.value.replace(/[^\d]/g, '').slice(0, 8)
            onChange(digits ? Number(digits) : null)
          }}
          className={`${field} ${suffix ? '' : 'pl-6'}`}
        />
        {suffix && <span className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-muted">{suffix}</span>}
      </span>
    </label>
  )
}

function Place({ name, value, places, onChange }) {
  return (
    <label className="flex flex-col gap-1">
      <span className={label}>{name}</span>
      <select value={value} onChange={(event) => onChange(event.target.value)} className={`${field} appearance-none bg-[url('data:image/svg+xml;utf8,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%2210%22 height=%2210%22 viewBox=%220 0 10 10%22><path d=%22M2 4l3 3 3-3%22 fill=%22none%22 stroke=%22%235b616e%22 stroke-width=%221.5%22/></svg>')] bg-[position:right_12px_center] bg-no-repeat pr-8`}>
        {Object.entries(places).map(([key, place]) => (
          <option key={key} value={key}>
            {place.label}
          </option>
        ))}
      </select>
    </label>
  )
}

function Line({ name, value, strong, note }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1.5">
      <dt className={strong ? 'font-semibold' : 'text-muted'}>
        {name}
        {note && <span className="ml-1 text-[11px] text-muted">{note}</span>}
      </dt>
      <dd className={`whitespace-nowrap tabular-nums ${strong ? 'text-[16px] font-bold tracking-[-0.01em]' : ''}`}>{value}</dd>
    </div>
  )
}

function useSaved(initial, results) {
  const [inputs, setInputs] = useState(initial)
  const [state, setState] = useState({ results })
  const timer = useRef()
  const first = useRef(true)
  useEffect(() => {
    if (first.current) return void (first.current = false)
    clearTimeout(timer.current)
    setState((previous) => ({ ...previous, saving: true }))
    timer.current = setTimeout(
      () =>
        post('/insights/calculate', inputs).then(
          (saved) => setState({ results: saved.results }),
          () => setState((previous) => ({ ...previous, saving: false, error: true })),
        ),
      350,
    )
    return () => clearTimeout(timer.current)
  }, [inputs])
  return [inputs, setInputs, state]
}

function Offers({ inputs, setInputs, results, reference, saving }) {
  const offers = inputs.offers
  const set = (index, key, value) => setInputs({ ...inputs, offers: offers.map((offer, at) => (at === index ? { ...offer, [key]: value } : offer)) })
  const done = results.offers ?? []
  const best = done.filter(Boolean).length > 1 ? done.indexOf(done.filter(Boolean).reduce((a, b) => (b.adjusted > a.adjusted ? b : a))) : -1
  const baseline = reference.places[reference.baseline].label
  return (
    <Tile className="lg:col-span-7">
      <Label as="h3">Compare offers</Label>
      <p className="mt-0.5 text-[12px] text-muted">Annual figures. Equity is the grant’s value spread over its vesting years; the sign-on counts in year one only.</p>
      <div className={`mt-4 grid gap-4 sm:grid-cols-2 ${saving ? 'opacity-90' : ''}`}>
        {offers.map((offer, index) => {
          const result = done[index]
          return (
            <section key={index} aria-label={`Offer ${'AB'[index]}`} className={`rounded-2xl p-4 ring-1 ${index === best ? 'ring-ink' : 'ring-line'}`}>
              <div className="mb-3 flex items-center justify-between">
                <h4 className="font-semibold">Offer {'AB'[index]}</h4>
                {index === best && (
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-page px-2 py-0.5 text-[11px] font-medium">
                    <i className="size-1.5 rounded-full bg-lime" />
                    Keeps more
                  </span>
                )}
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="col-span-2">
                  <Place name="Where you would live" value={offer.place} places={reference.places} onChange={(value) => set(index, 'place', value)} />
                </div>
                <div className="col-span-2">
                  <Amount name="Base salary" value={offer.base} onChange={(value) => set(index, 'base', value)} />
                </div>
                <Amount name="Annual bonus" value={offer.bonus} onChange={(value) => set(index, 'bonus', value)} />
                <Amount name="Sign-on" value={offer.signOn} onChange={(value) => set(index, 'signOn', value)} />
                <Amount name="Equity grant" value={offer.equity} onChange={(value) => set(index, 'equity', value)} />
                <Amount name="Vesting" suffix="years" value={offer.years} onChange={(value) => set(index, 'years', value)} />
              </div>
              <dl className="mt-4 border-t border-line pt-2 text-[13px]">
                {result ? (
                  <>
                    <Line name="Yearly pay" value={money(result.recurring)} />
                    <Line name="First year" note="with sign-on" value={money(result.first)} />
                    <Line name="Federal and payroll tax" value={money(result.taxes.federal + result.taxes.payroll)} />
                    <Line name="State and city tax" value={money(result.taxes.state + result.taxes.city)} />
                    <Line name="Take-home, yearly" value={money(result.net)} />
                    <Line name={`In ${baseline} prices`} value={money(result.adjusted)} strong />
                  </>
                ) : (
                  <p className="py-6 text-center text-muted">Enter a base salary to see take-home pay.</p>
                )}
              </dl>
            </section>
          )
        })}
      </div>
      {best >= 0 && (
        <p className="mt-4 text-[13px]">
          Offer {'AB'[best]} keeps <b className="tabular-nums">{money(Math.abs(done[0].adjusted - done[1].adjusted))}</b> more a year once tax and prices are counted.
        </p>
      )}
    </Tile>
  )
}

function Move({ inputs, setInputs, results, reference }) {
  const move = inputs.move
  const set = (key, value) => setInputs({ ...inputs, move: { ...move, [key]: value } })
  const result = results.move
  const places = reference.places
  return (
    <Tile className="flex flex-col lg:col-span-5">
      <Label as="h3">Relocation break-even</Label>
      <p className="mt-0.5 text-[12px] text-muted">How long a move takes to pay for itself, counting tax and the price level of each place.</p>
      <div className="mt-4 grid grid-cols-2 gap-3">
        <Place name="From" value={move.from} places={places} onChange={(value) => set('from', value)} />
        <Place name="To" value={move.to} places={places} onChange={(value) => set('to', value)} />
        <Amount name="Pay now" value={move.current} onChange={(value) => set('current', value)} />
        <Amount name="Pay there" value={move.offered} onChange={(value) => set('offered', value)} />
        <Amount name="Monthly spending now" value={move.spending} onChange={(value) => set('spending', value)} />
        <Amount name="Moving cost, net" value={move.cost} onChange={(value) => set('cost', value)} />
      </div>
      <dl className="mt-4 border-t border-line pt-2 text-[13px]">
        {result ? (
          <>
            <Line name="Take-home change" value={signed(result.netChange)} />
            <Line name="Same spending, new prices" value={signed(-result.prices)} note={`${places[move.to].rpp} vs ${places[move.from].rpp}`} />
            <Line name="Better off each year" value={signed(result.yearly)} />
            <Line name="Over five years" note="after the move" value={signed(result.fiveYear)} />
            <Line
              name="Break-even"
              strong
              value={result.months == null ? 'Never' : result.months === 0 ? 'Right away' : `${result.months} months`}
            />
          </>
        ) : (
          <p className="py-6 text-center text-muted">Enter both salaries to see the break-even.</p>
        )}
      </dl>
    </Tile>
  )
}

export default function Calculators({ data }) {
  const saved = data.inputs
  const blank = (stored = {}) => ({
    offers: stored.offers?.length === 2 ? stored.offers : data.reference.homes.map(blankOffer),
    move: { from: data.reference.homes[0], to: data.reference.homes[1], current: null, offered: null, spending: null, cost: null, ...stored.move },
  })
  const [inputs, setInputs, state] = useSaved(blank(saved), data.results)
  const results = state.results
  return (
    <>
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
        <Offers inputs={inputs} setInputs={setInputs} results={results} reference={data.reference} saving={state.saving} />
        <Move inputs={inputs} setInputs={setInputs} results={results} reference={data.reference} />
      </div>
      <p className="mt-2 flex flex-wrap items-center gap-3 text-[12px] text-muted">
        <span role="status">
          {state.error ? 'Couldn’t save or calculate. Check the figures and try again.' : state.saving ? 'Saving…' : 'Saved on this computer only.'}
        </span>
        <button type="button" onClick={() => setInputs(blank())} className="font-semibold underline underline-offset-2 hover:text-ink">
          Clear
        </button>
      </p>
    </>
  )
}

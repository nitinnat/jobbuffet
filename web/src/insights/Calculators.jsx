import { useEffect, useRef, useState } from 'react'
import { amountOf } from '../amount'
import Info from '../Info'
import { post } from '../api'
import { label, money, signed } from './shared'
import { Button, Label, Tile } from '../ui/bento'

const field = 'w-full rounded-xl border border-line bg-page px-3 py-2 text-[14px] tabular-nums transition-colors outline-none focus:border-ink focus:bg-white'

function Amount({ name, value, onChange, about }) {
  // what is being typed, such as "200k", stays as typed until the field is left
  const [typed, setTyped] = useState(null)
  return (
    <label className="flex flex-col gap-1">
      <span className={label}>
        {name}
        {about && <Info label={name}>{about}</Info>}
      </span>
      <span className="relative">
        <span className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted">$</span>
        <input
          data-no-dictation
          inputMode="decimal"
          value={typed ?? (value == null ? '' : value.toLocaleString('en-US'))}
          onChange={(event) => {
            setTyped(event.target.value)
            const amount = amountOf(event.target.value)
            onChange(amount && Math.min(amount, 100_000_000))
          }}
          onBlur={() => setTyped(null)}
          className={`${field} pl-6`}
        />
      </span>
    </label>
  )
}

function Place({ name, value, places, onChange }) {
  return (
    <label className="flex flex-col gap-1">
      <span className={label}>{name}</span>
      <select value={value} onChange={(event) => onChange(event.target.value)} className={field}>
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

function Offers() {
  return (
    <Tile className="flex flex-col items-start gap-4 lg:col-span-5">
      <Label as="h3">Compare offers</Label>
      <Button as="a" href="#offers">
        Open your offers
      </Button>
    </Tile>
  )
}

function Move({ inputs, setInputs, results, reference }) {
  const move = inputs.move
  const set = (key, value) => setInputs({ ...inputs, move: { ...move, [key]: value } })
  const result = results.move
  const places = reference.places
  return (
    <Tile className="flex flex-col lg:col-span-7">
      <Label as="h3">Relocation break-even</Label>
      <div className="mt-4 grid grid-cols-2 gap-3">
        <Place name="From" value={move.from} places={places} onChange={(value) => set('from', value)} />
        <Place name="To" value={move.to} places={places} onChange={(value) => set('to', value)} />
        <Amount name="Pay now" value={move.current} onChange={(value) => set('current', value)} />
        <Amount name="Pay there" value={move.offered} onChange={(value) => set('offered', value)} />
        <Amount name="Monthly spending now" value={move.spending} onChange={(value) => set('spending', value)} />
        <Amount name="Moving cost you pay" about="After what the new employer covers." value={move.cost} onChange={(value) => set('cost', value)} />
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
    move: { from: data.reference.homes[0], to: data.reference.homes[1], current: null, offered: null, spending: null, cost: null, ...stored.move },
  })
  const [inputs, setInputs, state] = useSaved(blank(saved), data.results)
  const results = state.results
  return (
    <>
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
        <Offers />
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

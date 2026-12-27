import { useSponsored } from '../api'
import Info from '../Info'
import { Axis, PayLegend, Range, domain, label, rolesIn, short } from './shared'
import { Label, Tile } from '../ui/bento'
import { number } from '../terms'

function Floor({ row }) {
  const parts = [
    [row.above, 'bg-ink', 'start at or above'],
    [row.straddle, 'bg-lime', 'reach it'],
    [row.below, 'bg-warm', 'top out below'],
  ]
  return (
    <span
      role="img"
      aria-label={`${row.label}: ${parts.map(([count, , text]) => `${count} ${text} the floor`).join(', ')}`}
      title={parts.map(([count, , text]) => `${count} ${text}`).join(' · ')}
      className="flex h-2 gap-0.5 overflow-hidden rounded-full"
    >
      {parts.map(([count, tone]) => count > 0 && <i key={tone} className={tone} style={{ width: `${(100 * count) / row.n}%` }} />)}
    </span>
  )
}

function Ranges({ title, rows, pay }) {
  const scale = domain(rows, pay.floor)
  return (
    <Tile className="flex flex-col">
      <Label as="h3">{title}</Label>
      <div className="mt-2">
        <PayLegend line={pay.floor} />
      </div>
      <ul className="mt-4 flex flex-col gap-1.5">
        {rows.map((row) => (
          <li key={row.label} className="grid grid-cols-[6.5rem_1fr_3rem] items-center gap-3 sm:grid-cols-[8.5rem_1fr_4.5rem]">
            <span className="truncate" title={row.label}>
              {row.label}
            </span>
            <Range range={row} scale={scale} line={pay.floor} name={row.label} />
            <span className="text-right text-[12px] text-muted tabular-nums">{short(row.mid)}</span>
          </li>
        ))}
        <li className="grid grid-cols-[6.5rem_1fr_3rem] gap-3 sm:grid-cols-[8.5rem_1fr_4.5rem]">
          <span />
          <Axis scale={scale} />
        </li>
      </ul>
    </Tile>
  )
}

function FloorCard({ pay }) {
  const all = pay.all
  return (
    <Tile className="flex flex-col">
      <Label as="h3">Where your floor sits</Label>
      <p className="mt-0.5 text-[12px] text-muted">
        {pay.floor === null ? 'No pay floor set.' : `Your pay floor: ${short(pay.floor)} base.`}{' '}
        <a href="#settings/profile" className="font-semibold text-ink underline underline-offset-2">
          {pay.floor === null ? 'Set one' : 'Change it'}
        </a>
      </p>
      {all && pay.floor !== null && (
        <>
          <b className="mt-3 block text-[40px] leading-[1.15] font-bold tracking-[-0.03em]">{Math.round((100 * all.above) / all.n)}%</b>
          <span className="text-[12px] text-muted">of {all.n} posted ranges start at or above it</span>
          <ul className="mt-5 flex flex-col gap-3">
            {pay.levels.map((row) => (
              <li key={row.label} className="grid grid-cols-[5.5rem_1fr_2.5rem] items-center gap-3 text-[12.5px]">
                <span>{row.label}</span>
                <Floor row={row} />
                <span className="text-right text-muted tabular-nums">{row.n}</span>
              </li>
            ))}
          </ul>
          <span className="mt-4 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-muted">
            {[
              ['bg-ink', 'Starts at or above'],
              ['bg-lime', 'Range reaches it'],
              ['bg-warm', 'Tops out below'],
            ].map(([tone, text]) => (
              <span key={text} className="inline-flex items-center gap-1.5">
                <i className={`size-2 rounded-full ${tone}`} />
                {text}
              </span>
            ))}
          </span>
        </>
      )}
    </Tile>
  )
}

function Families({ families, strong, count }) {
  const sponsored = useSponsored()
  const columns = `grid-cols-[minmax(0,1fr)_3rem_3.5rem_4.5rem] ${
    sponsored ? 'sm:grid-cols-[minmax(0,1.3fr)_4rem_5rem_5rem_5.5rem_7rem]' : 'sm:grid-cols-[minmax(0,1.3fr)_4rem_5rem_5rem_7rem]'
  }`
  return (
    <Tile className="lg:col-span-12">
      <Label as="h3">
        What to apply to
        <Info label="strong matches">A strong match scores {strong} or more. A role in two families counts in both.</Info>
      </Label>
      <div role="table" aria-label="Role families" className="mt-3 text-[13px]">
        <div role="row" className={`grid gap-3 border-b border-line pb-2 text-[11.5px] ${columns} ${label}`}>
          <span role="columnheader">Family</span>
          <span role="columnheader" className="text-right">Roles</span>
          <span role="columnheader" className="text-right">Strong</span>
          <span role="columnheader" className="hidden text-right sm:block">Median score</span>
          {sponsored && <span role="columnheader" className="hidden text-right sm:block">Sponsored</span>}
          <span role="columnheader" className="text-right">Median base</span>
        </div>
        {families.slice(0, 10).map((row) => (
          <div role="row" key={row.name} className={`grid items-center gap-3 border-b border-line py-2 tabular-nums last:border-0 ${columns}`}>
            <span role="cell" className="truncate font-medium">
              {row.name === 'Other' ? (
                row.name
              ) : (
                <a href={rolesIn({ family: row.name })} className="underline decoration-pill underline-offset-2 hover:decoration-ink">
                  {row.name}
                </a>
              )}
            </span>
            <span role="cell" className="text-right">{number(row.name === 'Other' ? row.roles : count({ family: row.name }))}</span>
            <span role="cell" className="text-right font-semibold">
              {row.strong}
            </span>
            <span role="cell" className="hidden text-right sm:block">{row.score}</span>
            {sponsored && <span role="cell" className="hidden text-right sm:block">{row.sponsoredShare}%</span>}
            <span role="cell" className="text-right">{row.pay ? short(row.pay.mid) : '—'}</span>
          </div>
        ))}
      </div>
    </Tile>
  )
}

export default function Pay({ data, count }) {
  const pay = data.pay
  return (
    <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
      <div className="lg:col-span-4">
        <FloorCard pay={pay} />
      </div>
      <div className="grid gap-3 lg:col-span-8">
        <Ranges title="Posted base by level" rows={pay.levels} pay={pay} />
      </div>
      <div className="lg:col-span-12">
        <Ranges title="Posted base, top ten companies" rows={pay.companies} pay={pay} />
      </div>
      <Families families={data.families} strong={data.strong} count={count} />
    </div>
  )
}

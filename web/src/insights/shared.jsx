export const money = (value) => (value == null ? '—' : '$' + Math.round(value).toLocaleString('en-US'))
export const short = (value) => (value == null ? '—' : `$${Math.round(value / 1000)}K`)
export const signed = (value) => (value == null ? '—' : (value < 0 ? '−' : '+') + money(Math.abs(value)))
export const label = 'text-[12px] font-medium text-muted'
export const rolesIn = (filters) => `#roles?${new URLSearchParams(filters)}`

export function Heading({ id, title, note }) {
  return (
    <div id={id} className="flex scroll-mt-16 flex-wrap items-baseline justify-between gap-x-4 gap-y-1 pt-8 pb-3">
      <h2 className="text-heading font-black tracking-[-0.03em]">{title}</h2>
      {note && <p className="max-w-[70ch] text-[12px] text-muted">{note}</p>}
    </div>
  )
}

export function domain(ranges, line) {
  const values = ranges.flatMap((range) => (range ? [range.low, range.high] : [])).concat(line ?? [])
  const step = 50000
  return [Math.floor(Math.min(...values) / step) * step, Math.ceil(Math.max(...values) / step) * step]
}

const at = ([least, most], value) => `${(100 * (value - least)) / (most - least)}%`

export function Axis({ scale }) {
  const ticks = []
  for (let value = scale[0]; value <= scale[1]; value += scale[1] - scale[0] > 200000 ? 100000 : 50000) ticks.push(value)
  return (
    <div aria-hidden="true" className="relative h-4 text-[11px] text-muted tabular-nums">
      {ticks.map((value, index) => (
        <span key={value} className={`absolute -translate-x-1/2 ${index % 2 && ticks.length > 4 ? 'hidden sm:inline' : ''}`} style={{ left: at(scale, value) }}>
          {short(value)}
        </span>
      ))}
    </div>
  )
}

export function Range({ range, scale, line, name }) {
  if (!range) return <span className="text-[12px] text-muted">No posted pay</span>
  return (
    <span
      role="img"
      aria-label={`${name}: typical posted base ${short(range.low)} to ${short(range.high)}, median midpoint ${short(range.mid)}, ${range.n} postings`}
      title={`${range.n} postings · median ${short(range.low)}–${short(range.high)} · middle half of midpoints ${short(range.p25)}–${short(range.p75)}`}
      className="relative block h-6"
    >
      <i className="absolute inset-x-0 top-1/2 h-px bg-line" />
      {line != null && <i className="absolute top-0 bottom-0 w-px bg-warm" style={{ left: at(scale, line) }} />}
      <i className="absolute top-1/2 h-2 -translate-y-1/2 rounded-full bg-pill" style={{ left: at(scale, range.low), right: `calc(100% - ${at(scale, range.high)})` }} />
      <i className="absolute top-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-ink ring-2 ring-white" style={{ left: at(scale, range.mid) }} />
    </span>
  )
}

const tones = ['bg-pill', 'bg-[#aeb4bf]', 'bg-[#5b616e]', 'bg-ink']

// the counts sit under the bar, so they read on touch screens too
export function Mix({ parts, name }) {
  const total = parts.reduce((sum, part) => sum + part.count, 0)
  return (
    <span role="img" aria-label={`${name} score mix: ${parts.map((part) => `${part.count} scoring ${part.label}`).join(', ')}`} className="flex w-full flex-col gap-1">
      <span className="flex h-2 w-full gap-0.5 overflow-hidden rounded-full">
        {total ? (
          parts.map((part, index) => part.count > 0 && <i key={part.label} className={tones[index]} style={{ width: `${(100 * part.count) / total}%` }} />)
        ) : (
          <i className="w-full bg-line" />
        )}
      </span>
      <span aria-hidden="true" className="flex gap-2.5 text-[11px] text-muted tabular-nums">
        {parts.map((part, index) => (
          <span key={part.label} className="inline-flex items-center gap-1">
            <i className={`size-1.5 rounded-full ${tones[index]}`} />
            {part.count}
          </span>
        ))}
      </span>
    </span>
  )
}

export function MixLegend({ parts }) {
  return (
    <span className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-muted">
      {parts.map((part, index) => (
        <span key={part.label} className="inline-flex items-center gap-1.5">
          <i className={`size-2 rounded-full ${tones[index]}`} />
          {part.label}
        </span>
      ))}
    </span>
  )
}

export function PayLegend({ line }) {
  return (
    <span className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-muted">
      <span className="inline-flex items-center gap-1.5">
        <i className="h-2 w-4 rounded-full bg-pill" />
        Median posted low to high
      </span>
      <span className="inline-flex items-center gap-1.5">
        <i className="size-2.5 rounded-full bg-ink" />
        Median midpoint
      </span>
      {line != null && (
        <span className="inline-flex items-center gap-1.5">
          <i className="h-3 w-px bg-warm" />
          Your floor {short(line)}
        </span>
      )}
    </span>
  )
}

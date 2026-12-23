import { useLayoutEffect, useRef, useState } from 'react'

export const kinds = {
  founded: ['Founded', '#008a17'],
  funding: ['Funding', '#8c456a'],
  filing: ['Filings', '#3f87b0'],
  press: ['Press spikes', '#f0b03f'],
  launch: ['Launches', '#00b894'],
  layoffs: ['Layoffs', '#e2939f'],
}
export const status = {
  good: ['#0aac23', 'Pass'],
  info: ['#8a909c', 'Note'],
  warning: ['#fbb315', 'Warning'],
  critical: ['#dc3c3d', 'Red flag'],
}
const grid = '#eceef1'
const axis = '#c9cdd4'

export function compact(value) {
  if (value == null) return '—'
  const size = Math.abs(value)
  const [unit, suffix] = size >= 1e9 ? [1e9, 'B'] : size >= 1e6 ? [1e6, 'M'] : size >= 1e3 ? [1e3, 'K'] : [1, '']
  return `${value < 0 ? '−' : ''}$${(size / unit).toFixed(size / unit >= 100 || unit === 1 ? 0 : 1)}${suffix}`
}

export function useWidth() {
  const ref = useRef(null)
  const [width, setWidth] = useState(0)
  useLayoutEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(Math.round(entry.contentRect.width)))
    observer.observe(ref.current)
    return () => observer.disconnect()
  }, [])
  return [ref, width]
}

export function Tip({ tip }) {
  if (!tip) return null
  return (
    <div
      role="status"
      className="pointer-events-none absolute z-20 w-max max-w-64 -translate-x-1/2 -translate-y-full rounded-xl bg-ink px-3 py-2 text-[12px] text-white shadow-lg"
      style={{ left: tip.x, top: tip.y - 10 }}
    >
      <b className="block text-[13px]">{tip.value}</b>
      <span className="block text-white/75">{tip.label}</span>
    </div>
  )
}

export function Gauge({ score, level }) {
  const colors = { green: status.good[0], amber: status.warning[0], red: status.critical[0] }
  const arc = (from, to) => {
    const point = (value) => {
      const angle = Math.PI * (1 - value / 100)
      return [60 + 48 * Math.cos(angle), 58 - 48 * Math.sin(angle)]
    }
    const [x1, y1] = point(from)
    const [x2, y2] = point(to)
    return `M${x1} ${y1}A48 48 0 0 1 ${x2} ${y2}`
  }
  const angle = Math.PI * (1 - (score ?? 0) / 100)
  return (
    <svg viewBox="0 0 120 66" className="w-full max-w-[150px]" role="img" aria-label={score == null ? 'Trust not checked' : `Trust ${level}, ${score} of 100`}>
      <path d={arc(0, 39.5)} stroke={status.critical[0]} strokeOpacity={level === 'red' ? 1 : 0.25} strokeWidth="9" fill="none" />
      <path d={arc(40.5, 74.5)} stroke={status.warning[0]} strokeOpacity={level === 'amber' ? 1 : 0.25} strokeWidth="9" fill="none" />
      <path d={arc(75.5, 100)} stroke={status.good[0]} strokeOpacity={level === 'green' ? 1 : 0.25} strokeWidth="9" fill="none" />
      {score != null && (
        <circle cx={60 + 48 * Math.cos(angle)} cy={58 - 48 * Math.sin(angle)} r="6.5" fill={colors[level] ?? '#8a909c'} stroke="#fff" strokeWidth="2.5" />
      )}
      <text x="60" y="56" textAnchor="middle" className="fill-ink text-[20px] font-bold">
        {score ?? '—'}
      </text>
    </svg>
  )
}

const day = (text) => new Date(text + 'T00:00:00Z').getTime()

export function Timeline({ events, from, to }) {
  const [ref, width] = useWidth()
  const [tip, setTip] = useState(null)
  const lanes = Object.keys(kinds).filter((kind) => events.some((event) => event.kind === kind))
  const left = width < 500 ? 74 : 96
  const lane = 30
  const height = lanes.length * lane + 26
  const x = (when) => left + ((day(when) - from) / (to - from)) * (width - left - 12)
  const years = []
  for (let year = new Date(from).getUTCFullYear() + 1; year <= new Date(to).getUTCFullYear(); year++) years.push(year)
  const step = Math.ceil(years.length / Math.max(1, Math.floor((width - left) / 56)))
  const shown = events.filter((event) => day(event.date) >= from && day(event.date) <= to)
  const show = (event, target) => setTip({ x: x(event.date), y: lanes.indexOf(event.kind) * lane + 14, value: event.label, label: `${kinds[event.kind][0]} · ${event.date}` })
  return (
    <div ref={ref} className="relative" onPointerLeave={() => setTip(null)}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={`Timeline of ${shown.length} events`}>
          {years.map(
            (year, index) =>
              index % step === 0 && (
                <g key={year}>
                  <line x1={x(`${year}-01-01`)} x2={x(`${year}-01-01`)} y1={0} y2={height - 20} stroke={grid} />
                  <text x={x(`${year}-01-01`)} y={height - 6} textAnchor="middle" className="fill-muted text-[11px] tabular-nums">
                    {year}
                  </text>
                </g>
              ),
          )}
          {lanes.map((kind, row) => (
            <g key={kind}>
              <line x1={left} x2={width - 12} y1={row * lane + 14} y2={row * lane + 14} stroke={axis} strokeWidth="1" />
              <text x={0} y={row * lane + 18} className="fill-muted text-[11.5px]">
                {kinds[kind][0]}
              </text>
            </g>
          ))}
          {shown.map((event, index) => (
            <a
              key={index}
              href={event.url ?? undefined}
              target="_blank"
              rel="noreferrer"
              aria-label={`${kinds[event.kind][0]}, ${event.date}: ${event.label}`}
              onPointerEnter={() => show(event)}
              onFocus={() => show(event)}
              onBlur={() => setTip(null)}
            >
              <circle cx={x(event.date)} cy={lanes.indexOf(event.kind) * lane + 14} r="12" fill="transparent" />
              <circle
                cx={x(event.date)}
                cy={lanes.indexOf(event.kind) * lane + 14}
                r="5"
                fill={kinds[event.kind][1]}
                stroke="#fff"
                strokeWidth="2"
                className="transition-[r] hover:[r:7]"
              />
            </a>
          ))}
        </svg>
      )}
      <Tip tip={tip} />
    </div>
  )
}

export function Columns({ points, label, color = '#3f87b0', format = compact, date = (point) => point.end.slice(0, 4) }) {
  const [ref, width] = useWidth()
  const [tip, setTip] = useState(null)
  const height = 150
  const values = points.map((point) => point.value)
  const top = Math.max(0, ...values)
  const bottom = Math.min(0, ...values)
  const plot = height - 34
  const y = (value) => 16 + ((top - value) / (top - bottom || 1)) * plot
  const band = width / Math.max(points.length, 1)
  const bar = Math.min(24, band * 0.6)
  const show = (point, index) => setTip({ x: band * index + band / 2, y: Math.min(y(point.value), y(0)), value: format(point.value), label: `${label} · ${date(point)}` })
  return (
    <div ref={ref} className="relative" onPointerLeave={() => setTip(null)}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={`${label}: ${points.map((point) => `${date(point)} ${format(point.value)}`).join(', ')}`}>
          <line x1={0} x2={width} y1={y(0)} y2={y(0)} stroke={axis} />
          {points.map((point, index) => {
            const center = band * index + band / 2
            const up = point.value >= 0
            const length = Math.max(1, Math.abs(y(point.value) - y(0)))
            const r = Math.min(4, length)
            const edge = up ? y(0) - length : y(0) + length
            const path = up
              ? `M${center - bar / 2} ${y(0)}V${edge + r}Q${center - bar / 2} ${edge} ${center - bar / 2 + r} ${edge}H${center + bar / 2 - r}Q${center + bar / 2} ${edge} ${center + bar / 2} ${edge + r}V${y(0)}Z`
              : `M${center - bar / 2} ${y(0)}V${edge - r}Q${center - bar / 2} ${edge} ${center - bar / 2 + r} ${edge}H${center + bar / 2 - r}Q${center + bar / 2} ${edge} ${center + bar / 2} ${edge - r}V${y(0)}Z`
            const last = index === points.length - 1
            return (
              <a key={index} href={point.url} target="_blank" rel="noreferrer" aria-label={`${label} ${date(point)}: ${format(point.value)}`} onPointerEnter={() => show(point, index)} onFocus={() => show(point, index)} onBlur={() => setTip(null)}>
                <rect x={band * index} y={0} width={band} height={height - 18} fill="transparent" />
                <path d={path} fill={color} className="transition-opacity hover:opacity-80" />
                {last && (
                  <text x={Math.min(center, width - format(point.value).length * 3.4)} y={up ? edge - 5 : edge + 13} textAnchor="middle" className="fill-ink text-[11px] font-semibold tabular-nums">
                    {format(point.value)}
                  </text>
                )}
                {(points.length - 1 - index) % Math.ceil(54 / band) === 0 && (
                  <text x={center} y={height - 4} textAnchor="middle" className="fill-muted text-[11px] tabular-nums">
                    {date(point)}
                  </text>
                )}
              </a>
            )
          })}
        </svg>
      )}
      <Tip tip={tip} />
    </div>
  )
}

export function Spark({ values, label, end, color = '#3f87b0', unit = 'commits' }) {
  const [ref, width] = useWidth()
  const [tip, setTip] = useState(null)
  const height = 64
  const top = Math.max(1, ...values)
  const x = (index) => 4 + (index / (values.length - 1)) * (width - 8)
  const y = (value) => 6 + (1 - value / top) * (height - 12)
  const line = values.map((value, index) => `${index ? 'L' : 'M'}${x(index)} ${y(value)}`).join('')
  const week = (index) => new Date(new Date(end).getTime() - (values.length - 1 - index) * 7 * 864e5).toISOString().slice(0, 10)
  const move = (event) => {
    const box = event.currentTarget.getBoundingClientRect()
    const index = Math.max(0, Math.min(values.length - 1, Math.round(((event.clientX - box.left - 4) / (width - 8)) * (values.length - 1))))
    setTip({ x: x(index), y: y(values[index]), index, value: `${values[index].toLocaleString('en-US')} ${unit}`, label: `Week of ${week(index)}` })
  }
  return (
    <div ref={ref} className="relative" onPointerLeave={() => setTip(null)}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={`${label}: ${values.reduce((sum, value) => sum + value, 0)} ${unit} over ${values.length} weeks`} onPointerMove={move}>
          <path d={`${line}L${x(values.length - 1)} ${height}L${x(0)} ${height}Z`} fill={color} fillOpacity="0.1" />
          <path d={line} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
          {tip && <line x1={tip.x} x2={tip.x} y1={0} y2={height} stroke={axis} />}
          {tip && <circle cx={tip.x} cy={tip.y} r="4" fill={color} stroke="#fff" strokeWidth="2" />}
        </svg>
      )}
      <Tip tip={tip} />
    </div>
  )
}

export function Bars({ rows, label }) {
  const top = Math.max(1, ...rows.map((row) => row.value))
  return (
    <ul className="flex flex-col gap-2" aria-label={label}>
      {rows.map((row) => (
        <li key={row.label} className="grid grid-cols-[minmax(0,8rem)_1fr_3.5rem] items-center gap-3 text-[12.5px]" title={row.title}>
          <span className="truncate">{row.label}</span>
          <span className="h-2.5 rounded-r-[4px] bg-[#3f87b0]" style={{ width: `${Math.max(2, (100 * row.value) / top)}%` }} />
          <span className="text-right tabular-nums text-muted">{row.shown ?? row.value.toLocaleString('en-US')}</span>
        </li>
      ))}
    </ul>
  )
}

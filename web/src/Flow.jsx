import { Failure } from './ui'
import { Label, Tile } from './ui/bento'

const height = 120
const gap = 8
const band = (x0, [a0, a1], x1, [b0, b1]) => {
  const mid = (x0 + x1) / 2
  return `M${x0},${a0} C${mid},${a0} ${mid},${b0} ${x1},${b0} L${x1},${b1} C${mid},${b1} ${mid},${a1} ${x0},${a1} Z`
}

// the last 30 days as a flow: roles added to Applications, the ones you applied to, and what came back
export default function Flow({ metrics, className = '' }) {
  const recent = metrics.data?.recent
  const outcomes = recent
    ? [
        ['Interview', recent.interview, 'fill-warm', 'bg-warm'],
        ['Replied', recent.replied, 'fill-people', 'bg-people'],
        ['No reply yet', recent.silent, 'fill-[#d6d6cf]', 'bg-[#d6d6cf]'],
      ].filter(([, count]) => count)
    : []
  const scale = (height - gap * Math.max(0, outcomes.length - 1)) / Math.max(1, recent?.added ?? 0)
  const applied = (recent?.applied ?? 0) * scale
  const middle = [(height - applied) / 2, (height + applied) / 2]
  const stacked = outcomes.length * gap - gap + applied
  let [left, right] = [middle[0], (height - stacked) / 2]
  const bands = outcomes.map(([name, count, fill]) => {
    const size = count * scale
    const path = band(152, [left, left + size], 300, [right, right + size])
    left += size
    right += size + gap
    return [name, path, fill]
  })

  return (
    <Tile className={`flex flex-col ${className}`}>
      <Label as="h2">Your funnel · last {recent?.days ?? 30} days</Label>
      {metrics.loading ? (
        <div aria-busy="true" aria-label="Loading the funnel" className="skeleton mt-3 h-[140px]" />
      ) : metrics.error ? (
        <Failure what="the funnel" retry={metrics.retry} />
      ) : !recent.added ? (
        <p className="flex flex-1 flex-col justify-center pt-3 text-muted">
          <span className="font-bold text-ink">No roles added in the last {recent.days} days</span>
          Roles you save or apply to flow through here.
        </p>
      ) : (
        <>
          <svg viewBox={`0 0 300 ${height}`} preserveAspectRatio="none" width="100%" height="140" className="mt-3" aria-hidden="true">
            <rect x="0" y="0" width="4" height={recent.added * scale} className="fill-ink" />
            {applied > 0 && <path d={band(4, [0, applied], 148, middle)} className="fill-progress" />}
            {applied > 0 && <rect x="148" y={middle[0]} width="4" height={applied} className="fill-ink" />}
            {bands.map(([name, path, fill]) => (
              <path key={name} d={path} className={fill} opacity=".9" />
            ))}
          </svg>
          <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-meta">
            {[
              ['Saved', recent.added, 'bg-ink'],
              ['Applied', recent.applied, 'bg-progress ring-1 ring-ink/20'],
              ...(recent.interview + recent.replied ? [['Replied', recent.interview + recent.replied, 'bg-people']] : []),
              ...outcomes.filter(([name]) => name !== 'Replied').map(([name, count, , dot]) => [name, count, dot]),
            ].map(([name, count, dot]) => (
              <li key={name} className="flex items-center gap-1.5">
                <i className={`size-2.5 rounded-full ${dot}`} />
                <span className="text-muted">{name}</span>
                <b className="font-black tabular-nums">{count}</b>
              </li>
            ))}
          </ul>
        </>
      )}
    </Tile>
  )
}

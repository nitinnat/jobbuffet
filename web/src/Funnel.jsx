import { shortDate } from './FollowUps'
import { Failure } from './ui'
import { stages } from './stages'
import { Button, Label, Tile } from './ui/bento'

const percent = (rate) => (rate === null ? '—' : `${Math.round(rate * 100)}%`)
const plural = (count, word, many = word + 's') => `${count} ${count === 1 ? word : many}`

// the weekly bars share one scale with this floor, so a single application does not fill the chart
const weekFloor = 5

export default function Funnel({ metrics, onOpen, open, onToggle }) {
  const data = metrics.data
  const reachedMax = Math.max(1, ...stages.map((stage) => data?.reached[stage] ?? 0))
  const weekMax = Math.max(weekFloor, ...(data?.weekly.map((week) => week.applied) ?? []))
  const strip = data && [
    plural(data.applied, 'application'),
    plural(data.responses, 'reply', 'replies'),
    plural(data.interviews.reached, 'interview'),
    data.ghosted.length > 0 && `${data.ghosted.length} likely ghosted`,
  ]

  return (
    <Tile id="pipeline-stats" aria-label="Application stats" className="mt-3 scroll-mt-4">
      <button onClick={onToggle} aria-expanded={open} className="flex w-full flex-wrap items-baseline gap-x-3 gap-y-1 text-left pointer-coarse:min-h-11">
        <Label as="h2">More stats</Label>
        <span className="min-w-0 flex-1 text-[12.5px] text-muted">{strip ? strip.filter(Boolean).join(' · ') : metrics.error ? 'Couldn’t load' : 'Loading…'}</span>
        <span className="text-[12px] font-medium text-muted">{open ? 'Hide' : 'Show'}</span>
      </button>
      {open && metrics.error && <Failure what="the stats" retry={metrics.retry} />}
      {open && data && (
        <>
          <div className="mt-4 grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-4">
            <section>
              <h3 className="text-[12px] font-medium text-muted">Roles that ever reached each stage</h3>
              <ol className="mt-2 flex flex-col gap-2">
                {stages.map((stage) => (
                  <li key={stage} className="flex items-center gap-3 text-[13px]">
                    <span className="w-20 flex-none text-muted">{stage}</span>
                    <span className="h-2 flex-1 rounded-full bg-page">
                      <span className="block h-2 rounded-full bg-ink" style={{ width: `${(data.reached[stage] / reachedMax) * 100}%` }} />
                    </span>
                    <b className="w-6 text-right tabular-nums">{data.reached[stage]}</b>
                  </li>
                ))}
              </ol>
              <p className="mt-2 text-[12px] text-muted">The board shows where each role is now.</p>
            </section>

            <section>
              <h3 className="mb-2 text-[12px] font-medium text-muted">Applications per week</h3>
              <div className="flex h-24 items-end gap-1.5">
                {data.weekly.map((week) => (
                  <div key={week.week} className="flex h-full min-w-0 flex-1 flex-col justify-end gap-1 text-center">
                    <span className="text-[11px] font-medium tabular-nums">{week.applied}</span>
                    <span className="w-full rounded-t-md bg-ink" style={{ height: `${(week.applied / weekMax) * 70}%` }} title={`Week of ${shortDate(week.week)}`} />
                    <span className="truncate text-[10px] text-muted">{shortDate(week.week)}</span>
                  </div>
                ))}
              </div>
            </section>

            <section>
              <h3 className="mb-2 text-[12px] font-medium text-muted">Response</h3>
              <b className="block text-[28px] leading-tight font-bold tracking-[-0.02em] tabular-nums">
                {data.applied < 5 ? `${data.responses} of ${data.applied}` : percent(data.rate)}
              </b>
              <span className="text-[12px] text-muted">
                {data.responses} of {data.applied} applications got a reply
                {data.medianDaysToReply !== null && ` · median ${data.medianDaysToReply} days to reply`}
              </span>
              <p className="mt-2 text-[12.5px]">
                <b className="font-semibold tabular-nums">{data.interviews.reached}</b> reached interview
                <span className="text-muted">
                  {data.interviews.rate !== null && ` · ${percent(data.interviews.rate)} of applications`} · {plural(data.interviews.rounds, 'round')} logged
                </span>
              </p>
              <table className="mt-3 w-full text-[12.5px]">
                <thead>
                  <tr className="text-left text-muted">
                    <th className="pb-1 font-medium">Source</th>
                    <th className="pb-1 text-right font-medium">Applied</th>
                    <th className="pb-1 text-right font-medium">Replied</th>
                    <th className="pb-1 text-right font-medium">Rate</th>
                  </tr>
                </thead>
                <tbody>
                  {data.sources.map((row) => (
                    <tr key={row.source} className="border-t border-page">
                      <td className="max-w-40 truncate py-1">{row.source}</td>
                      <td className="text-right tabular-nums">{row.applied}</td>
                      <td className="text-right tabular-nums">{row.responses}</td>
                      <td className="text-right tabular-nums">{percent(row.rate)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>

            <section>
              <h3 className="mb-2 text-[12px] font-medium text-muted">
                Likely ghosted{data.markedGhosted > 0 && ` · ${data.markedGhosted} marked`}
              </h3>
              {data.ghosted.length ? (
                <ul className="flex max-h-44 flex-col gap-1.5 overflow-y-auto">
                  {data.ghosted.map((item) => (
                    <li key={item.id} className="flex items-center justify-between gap-2 text-[12.5px]">
                      <span className="min-w-0 truncate">
                        <b className="font-semibold">{item.company}</b> <span className="text-muted">{item.title}</span>
                      </span>
                      <span className="flex flex-none items-center gap-2 text-muted tabular-nums">
                        {item.days}d
                        <button onClick={() => onOpen(item.id)} className="underline decoration-pill underline-offset-2 transition-colors hover:text-ink">
                          Mark closed
                        </button>
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[12.5px] text-muted">Nothing silent for 21+ days. Applications with no reply after 21 days show here.</p>
              )}
            </section>
          </div>

          <div className="mt-5 flex flex-wrap gap-2">
            <Button as="a" href="/metrics.csv" download variant="quiet">
              Export applications CSV
            </Button>
            <Button as="a" href="/contacts.csv" download variant="quiet">
              Export contacts CSV
            </Button>
          </div>
        </>
      )}
    </Tile>
  )
}

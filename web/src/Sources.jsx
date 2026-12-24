import { useEffect, useRef, useState } from 'react'
import Info from './Info'
import { get, post, useResource } from './api'
import { Notice } from './Modal'
import { short } from './stages'
import { plural } from './terms'
import { Failure } from './ui'
import { Tile, button } from './ui/bento'

const clock = (at) => new Date(at).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })
const minutes = (from, to) => Math.round((Date.parse(to) - from) / 6e4)
const elapsed = (seconds) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`

function Fact({ label, value, note }) {
  return (
    <div className="rounded-[14px] bg-page px-4 py-3">
      <p className="text-[11.5px] text-muted">{label}</p>
      <p className="mt-1 flex flex-wrap items-baseline gap-x-2">
        <b className="text-[18px] font-semibold tabular-nums">{value}</b>
        <span className="text-muted">{note}</span>
      </p>
    </div>
  )
}

export function ScanProgress({ scan }) {
  const share = scan?.total ? scan.done / scan.total : 0
  return (
    <>
      <p className="font-medium tabular-nums">{scan?.total ? `Read ${scan.done} of ${scan.total} job boards · ${plural(scan.matches, 'match', 'matches')}` : 'Starting the scan…'}</p>
      <div role="progressbar" aria-label="Job boards read" aria-valuemin={0} aria-valuemax={scan?.total || 1} aria-valuenow={scan?.done ?? 0} className="mt-2 h-1 overflow-hidden rounded-full bg-pill">
        <i className="block h-1 rounded-full bg-ink transition-[width] duration-500" style={{ width: `${100 * share}%` }} />
      </div>
    </>
  )
}

export default function Sources() {
  const feed = useResource('/feed')
  const [scan, setScan] = useState(null)
  const [error, setError] = useState(null)
  const [now, setNow] = useState(Date.now)
  const started = useRef(null)
  const running = scan?.running ?? feed.data?.running

  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => {
      setNow(Date.now())
      get('/health').then(
        (health) => {
          setScan(health)
          if (!health.running) feed.reload()
        },
        () => setError('Lost touch with the server while scanning. The scan may still be running.'),
      )
    }, 1500)
    return () => clearInterval(timer)
  }, [running, feed.reload])

  function start() {
    setError(null)
    started.current = Date.now()
    setNow(Date.now())
    post('/refresh', {}).then(
      () => setScan({ running: true }),
      () => setError('Couldn’t start a scan. Try again.'),
    )
  }

  if (feed.loading)
    return (
      <Tile aria-busy="true" aria-label="Loading sources">
        <div className="skeleton h-5 w-24" />
        <div className="mt-5 grid gap-3 sm:grid-cols-3">
          {[0, 1, 2].map((tile) => (
            <div key={tile} className="skeleton h-[66px] rounded-[14px]" />
          ))}
        </div>
        <div className="skeleton mt-5 h-24" />
      </Tile>
    )
  if (feed.error)
    return (
      <Tile>
        <Failure what="the sources" retry={feed.retry} />
      </Tile>
    )

  const { checked, nextScan, sources } = feed.data
  const failing = sources.filter((source) => !source.ok)
  const reached = sources.filter((source) => source.ok)
  const read = reached.reduce((total, source) => total + (source.total ?? 0), 0)
  const due = nextScan && minutes(now, nextScan)

  return (
    <Tile aria-labelledby="sources-title">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="sources-title" className="text-heading font-black tracking-[-0.03em]">
            Sources
            <Info label="sources">Read every hour. A board that fails keeps its last roles, marked stale, until it answers again.</Info>
          </h2>
        </div>
        <button onClick={start} disabled={running} className={`${button('primary')} disabled:opacity-60`}>
          {running ? 'Scanning…' : 'Scan now'}
        </button>
      </div>
      {running && (
        <div role="status" className="mt-4 rounded-[14px] bg-page px-4 py-3">
          {started.current && <span className="float-right text-[12px] text-muted tabular-nums">{elapsed(Math.max(0, Math.round((now - started.current) / 1000)))}</span>}
          <ScanProgress scan={scan?.scan} />
        </div>
      )}
      {error && (
        <div className="mt-4">
          <Notice>{error}</Notice>
        </div>
      )}
      <div className="mt-5 grid gap-3 sm:grid-cols-3">
        <Fact label="Last scan" value={checked ? clock(checked) : '–'} note={checked ? short(checked) : 'first scan running'} />
        <Fact
          label="Next scan"
          value={nextScan ? clock(nextScan) : '–'}
          note={!nextScan ? 'hourly' : due > 0 ? `in ${due} min` : 'due now'}
        />
        <Fact label="Boards reached" value={checked ? `${reached.length} of ${sources.length}` : '–'} note={checked && `${read.toLocaleString('en-US')} postings read`} />
      </div>

      {checked && (
        <>
          <h3 className="mt-6 text-meta font-bold tracking-[0.08em] text-muted uppercase">Failing at the last scan</h3>
          {failing.length ? (
            <ul className="mt-2">
              {failing.map((source) => (
                <li key={source.name} className="flex flex-col gap-0.5 border-t border-line py-2.5 first:border-t-0 sm:flex-row sm:items-baseline sm:gap-4">
                  <span className="flex flex-none items-center gap-2 font-medium sm:w-64">
                    <i className="size-1.5 flex-none rounded-full bg-amber-500" />
                    <span className="truncate">{source.name}</span>
                  </span>
                  <span className="min-w-0 text-[12px] break-words text-[#b45309]">{source.result}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-muted">Every source answered.</p>
          )}

          <details className="group mt-4 border-t border-line pt-3">
            <summary className="cursor-pointer list-none text-[12px] font-semibold select-none">
              <span className="underline decoration-pill underline-offset-2 group-hover:decoration-ink">Reached ({reached.length})</span>
            </summary>
            <ul className="mt-2 grid gap-x-8 sm:grid-cols-2">
              {reached.map((source) => (
                <li key={source.name} className="flex min-w-0 items-baseline justify-between gap-3 border-t border-line py-2 text-[12px]">
                  <span className="flex min-w-0 items-center gap-2">
                    <i className="size-1.5 flex-none rounded-full bg-lime" />
                    <span className="truncate">{source.name}</span>
                  </span>
                  <span className="flex-none text-muted tabular-nums">{source.result}</span>
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
    </Tile>
  )
}

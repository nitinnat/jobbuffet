import { useEffect, useRef, useState } from 'react'
import Confirm from './Confirm'
import Info from './Info'
import { get, post, reasonOf, useResource } from './api'
import { input, Notice } from './Modal'
import { short } from './stages'
import { number, plural } from './terms'
import { Arrow, Failure } from './ui'
import { Segmented, Tile, button } from './ui/bento'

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

export function ScanProgress({ scan, counted = true }) {
  const share = scan?.total ? scan.done / scan.total : 0
  return (
    <>
      <p className="font-medium tabular-nums">{scan?.total ? `Read ${scan.done} of ${scan.total} job boards${counted ? ` · ${plural(scan.matches, 'match', 'matches')}` : ''}` : 'Starting the scan…'}</p>
      <div role="progressbar" aria-label="Job boards read" aria-valuemin={0} aria-valuemax={scan?.total || 1} aria-valuenow={scan?.done ?? 0} className="mt-2 h-1 overflow-hidden rounded-full bg-pill">
        <i className="block h-1 rounded-full bg-ink transition-[width] duration-500" style={{ width: `${100 * share}%` }} />
      </div>
    </>
  )
}

function Switch({ on, label, onChange }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label} onClick={() => onChange(!on)} className="tap relative flex-none">
      <span className={`block h-6 w-10 rounded-full p-0.5 transition-colors ${on ? 'bg-ink' : 'bg-pill'}`}>
        <i className={`block size-5 rounded-full bg-white shadow-[0_1px_2px_#0003] transition-transform ${on ? 'translate-x-4' : ''}`} />
      </span>
    </button>
  )
}

function Board({ board, reading, onTurn, onRemove }) {
  const failed = board.ok === false
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line py-2.5 first:border-t-0">
      <div className={`min-w-0 flex-1 basis-44 ${board.on ? '' : 'text-muted'}`}>
        <p className="flex min-w-0 items-baseline gap-2">
          <b className="truncate font-semibold">{board.name}</b>
          <a href={board.url} target="_blank" rel="noopener noreferrer" className="tap inline-flex flex-none items-center gap-1 text-[12px] text-muted hover:text-ink">
            {board.platform}
            <Arrow />
          </a>
        </p>
        <p className={`text-[12px] break-words tabular-nums empty:hidden ${failed ? 'text-[#b45309]' : 'text-muted'}`}>
          {failed ? `Failed: ${board.result}` : board.ok ? `${plural(board.total ?? 0, 'posting')} · ${plural(parseInt(board.result), 'match', 'matches')}` : board.on && reading ? 'Reading…' : null}
        </p>
      </div>
      <div className="ml-auto flex items-center gap-3">
        {board.added && (
          <Confirm question="Remove it?" action="Remove" onConfirm={onRemove} className="tap text-[12px] font-semibold text-muted hover:text-ink">
            Remove
          </Confirm>
        )}
        <Switch on={board.on} label={`Check ${board.name}`} onChange={onTurn} />
      </div>
    </li>
  )
}

const shows = {
  all: ['All', () => true],
  failed: ['Failed', (board) => board.ok === false],
  off: ['Off', (board) => !board.on],
  added: ['Added', (board) => board.added],
}

function Boards({ list, reading, change }) {
  const [query, setQuery] = useState('')
  const [show, setShow] = useState('all')
  const [error, setError] = useState(null)
  const { boards } = list.data
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  const named = boards.filter((board) => words.every((word) => board.name.toLowerCase().includes(word)))
  const rows = named.filter(shows[show][1])
  const act = (path, body) => {
    setError(null)
    change(path, body).catch((failure) => setError(reasonOf(failure) ?? 'Couldn’t save that. Try again.'))
  }
  return (
    <Tile aria-labelledby="boards-title">
      <h2 id="boards-title" className="text-heading font-black tracking-[-0.03em]">
        Companies
        <Info label="turning a company off">Its roles leave Find and Today. Roles you saved, applied to or passed on stay as they are.</Info>
      </h2>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} aria-label="Search companies" placeholder="Company" className={`${input} min-w-0 flex-1 basis-56`} />
        <Segmented
          label="Show"
          value={show}
          onChange={setShow}
          options={Object.entries(shows).map(([value, [label, keep]]) => ({
            value,
            label: (
              <>
                {label} <span className="ml-0.5 text-meta tabular-nums opacity-70">{number(named.filter(keep).length)}</span>
              </>
            ),
          }))}
        />
      </div>
      <div className="mt-3 empty:hidden">
        <Notice>{error}</Notice>
      </div>
      {rows.length ? (
        <ul className="mt-2">
          {rows.map((board) => (
            <Board
              key={`${board.platform} ${board.url}`}
              board={board}
              reading={reading}
              onTurn={(on) => act('/sources/set', { key: board.key, on })}
              onRemove={() => act('/sources/remove', { key: board.key })}
            />
          ))}
        </ul>
      ) : (
        <p className="mt-4 text-muted">No companies here.</p>
      )}
    </Tile>
  )
}

function AddCompany({ change }) {
  const [url, setUrl] = useState('')
  const [state, setState] = useState({})
  const { busy, found, listed, error, name, added } = state
  const failed = (failure) => setState((now) => ({ ...now, busy: null, error: reasonOf(failure) ?? 'Something went wrong. Try again.' }))

  function look(event) {
    event.preventDefault()
    if (busy) return
    setState({ busy: 'look' })
    post('/sources/find', { url }).then((reply) => setState({ ...reply, name: reply.found?.name }), failed)
  }
  function add(event) {
    event.preventDefault()
    if (busy) return
    setState({ ...state, busy: 'add', error: null })
    change('/sources/add', { key: found.key, name }).then(() => {
      setUrl('')
      setState({ added: name })
    }, failed)
  }

  return (
    <Tile aria-labelledby="add-title">
      <h2 id="add-title" className="text-heading font-black tracking-[-0.03em]">
        Add a company
        <Info label="links that work">Greenhouse, Ashby, Lever, SmartRecruiters, Workable and Workday boards, or a company page that links to one. LinkedIn, Indeed and Glassdoor don’t let apps read them.</Info>
      </h2>
      <form onSubmit={look} className="mt-3 flex flex-wrap gap-2">
        <input
          type="text"
          inputMode="url"
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          required
          maxLength={2000}
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          aria-label="Link to a careers page or a posting"
          placeholder="Link to a careers page or a posting"
          className={`${input} min-w-0 flex-1 basis-64`}
        />
        <button disabled={Boolean(busy)} className={`${button('primary')} disabled:opacity-60`}>
          {busy === 'look' ? 'Looking…' : 'Look up'}
        </button>
      </form>
      <div role="status" className="mt-3 empty:hidden">
        {found && (
          <form onSubmit={add} className="flex flex-wrap items-end gap-3 rounded-[14px] bg-page px-4 py-3">
            <label className="min-w-0 flex-1 basis-56 text-[12px] text-muted">
              Company
              <input value={name} required maxLength={80} onChange={(event) => setState({ ...state, name: event.target.value })} className={`${input} mt-1 bg-white font-semibold`} />
              <span className="mt-1.5 block tabular-nums">
                {found.platform} · {plural(found.total, 'posting')} ·{' '}
                {found.matches === undefined ? 'matches counted once added' : <b className="font-semibold text-ink">{plural(found.matches, 'match', 'matches')}</b>}
              </span>
            </label>
            <button disabled={Boolean(busy)} className={`${button('primary')} disabled:opacity-60`}>
              {busy === 'add' ? 'Adding…' : 'Add'}
            </button>
          </form>
        )}
        {listed && (
          <p>
            <b className="font-semibold">{listed.name}</b> is already on the list{listed.on ? '.' : ', turned off.'}
          </p>
        )}
        {added && (
          <p>
            <b className="font-semibold">{added}</b> was added.
          </p>
        )}
      </div>
      <div className="mt-3 empty:hidden">
        <Notice>{error}</Notice>
      </div>
    </Tile>
  )
}

export default function Sources() {
  const feed = useResource('/feed')
  const list = useResource('/sources')
  const [scan, setScan] = useState(null)
  const [error, setError] = useState(null)
  const [now, setNow] = useState(Date.now)
  const started = useRef(null)
  const running = scan?.running ?? feed.data?.running
  // a board just added or turned on, which the running scan has yet to read
  const waiting = Boolean(feed.data?.checked) && list.data?.boards.some((board) => board.on && board.ok === undefined)

  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => {
      setNow(Date.now())
      get('/health').then(
        (health) => {
          setScan(health)
          if (health.running && !waiting) return
          list.reload()
          if (!health.running) feed.reload()
        },
        () => setError('Lost touch with the server while scanning. The scan may still be running.'),
      )
    }, 1500)
    return () => clearInterval(timer)
  }, [running, waiting, feed.reload, list.reload])

  function start() {
    setError(null)
    started.current = Date.now()
    setNow(Date.now())
    post('/refresh', {}).then(
      () => setScan({ running: true }),
      () => setError('Couldn’t start a scan. Try again.'),
    )
  }

  const change = (path, body) =>
    post(path, body).then((data) => {
      list.show(data)
      if (path === '/sources/add' || body.on) setScan({ running: true })
      else feed.reload()
    })

  if (feed.loading || list.loading)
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
  if (feed.error || list.error)
    return (
      <Tile>
        <Failure what="the job boards" retry={() => (feed.retry(), list.retry())} />
      </Tile>
    )

  const { checked, nextScan, sources } = feed.data
  const keys = new Set(list.data.boards.map((board) => board.key))
  const failing = sources.filter((source) => !source.ok && !keys.has(source.key))
  const reached = sources.filter((source) => source.ok)
  const read = reached.reduce((total, source) => total + (source.total ?? 0), 0)
  const due = nextScan && minutes(now, nextScan)

  return (
    <>
      <AddCompany change={change} />
      <Tile aria-labelledby="sources-title">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1 basis-64">
            <h2 id="sources-title" className="text-heading font-black tracking-[-0.03em]">
              Scan
              <Info label="scans">Read every hour. A board that fails keeps its last roles, marked stale, until it answers again.</Info>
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

        {failing.length > 0 && (
          <ul className="mt-4">
            {failing.map((source) => (
              <li key={source.name} className="border-t border-line py-2.5 text-[12px] break-words text-[#b45309]">
                <b className="font-semibold">{source.name}</b> failed: {source.result}
              </li>
            ))}
          </ul>
        )}
      </Tile>
      <Boards list={list} reading={running} change={change} />
    </>
  )
}

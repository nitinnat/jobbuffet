import { useEffect, useState } from 'react'
import { undoWindow, useVerdicts, verbs } from './actions'
import { useResource } from './api'
import FocusCard, { DeckFailure, DeckMessage, DeckSkeleton } from './FocusCard'
import ComingUp from './ComingUp'
import Flow from './Flow'
import FollowUps from './FollowUps'
import { upcoming } from './Interviews'
import Plan, { Shortcuts, sprintList, usePlan } from './Plan'
import Queue from './Queue'
import Tailor from './Tailor'
import Tiles from './Tiles'
import Toasts from './Toast'
import { rounds } from './stages'
import { counted, number, terms } from './terms'
import { BigNumber, Button, Label, Tile } from './ui/bento'
import { useCommands, verdictOf } from './voice/commands'

const deckButton = 'mt-5 bg-white text-card-from hover:bg-white/90'
const weekday = (at) => new Date(at).toLocaleDateString('en-US', { weekday: 'short' })
const time = (at) => new Date(at).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })

export default function Today() {
  const today = useResource('/today')
  const leads = useResource('/leads')
  const followups = useResource('/followups')
  const metrics = useResource('/metrics')
  const plan = usePlan(leads, useResource('/preferences'))
  const [sprint, setSprint] = useState(null)
  const [ended, setEnded] = useState(null)
  const [help, setHelp] = useState(false)
  const [panel, setPanel] = useState(null)
  const [selected, setSelected] = useState(null)
  const [leaving, setLeaving] = useState(null)
  const [focus, setFocus] = useState(null)
  const { done, toasts, act: record, undo, dismiss, notify, reason, locked } = useVerdicts({
    where: 'the queue',
    onAct: (job, kind, previous) => {
      if (!previous) {
        setFocus(document.activeElement?.closest('article') ? kind : null)
        setLeaving({ job, kind })
        setTimeout(() => setLeaving(null), 200)
      }
      setSelected(null)
      if (sprint) step(1, kind, kind === 'apply' && plan.applied + 1 >= plan.goal)
    },
    onReturn: (job) => {
      setSelected(job.id)
      setSprint((state) => {
        const index = state?.jobs.findIndex((item) => item.id === job.id) ?? -1
        return index < 0 ? state : { ...state, index }
      })
      setFocus(null)
    },
    onChange: () => {
      leads.reload()
      followups.reload()
      metrics.reload()
    },
  })

  useEffect(() => {
    if (today.data?.scanned !== 0) return
    const timer = setInterval(today.reload, 15000)
    return () => clearInterval(timer)
  }, [today.data?.scanned])

  const jobs = today.data?.jobs ?? []
  const pending = jobs.filter((job) => !done[job.id])
  const current = sprint ? sprint.jobs[sprint.index] : (pending.find((job) => job.id === selected) ?? pending[0])
  const shown = leaving?.job ?? current
  // with the tailoring panel open, a key acts on the role it shows and closes it
  const target = panel ?? current
  const tailor = (job = current) => job && !locked.current && setPanel(job)
  // a saved role may have no live posting for the workspace to show, so it opens its tailoring panel
  const open = (job = current) => job && (job.events ? tailor(job) : (location.hash = `#role/${encodeURIComponent(job.id)}`))
  const act = (kind, job = target, options) => {
    setPanel(null)
    record(kind, job, options)
  }
  // a saved lead has nothing to pass or save in a sprint, so those verbs move past it
  const verdict = (kind) => (sprint && target?.events ? (setPanel(null), step(1, 'skip')) : act(kind))

  const list = sprintList(jobs, done, leads.data)
  const known = (role) => jobs.find((job) => job.id === role.id) ?? role
  useCommands(
    {
      verdict: ({ role }, { action }) => act(verdictOf[action], known(role), action === 'mark_applied' && known(role).events ? { lead: known(role) } : undefined),
      'role.tailor': ({ role }) => tailor(known(role)),
      'sprint.start': () => (today.data && leads.data ? start() : false),
    },
    { roleId: current?.id },
  )

  function start() {
    setEnded(null)
    setSprint({ jobs: list, index: 0, started: Date.now(), tally: { apply: 0, save: 0, pass: 0, skip: 0 } })
    requestAnimationFrame(() => document.getElementById('open-role')?.focus())
  }

  function finish(state, reason) {
    setSprint(null)
    setPanel(null)
    setEnded({ time: Date.now() - state.started, tally: state.tally, met: reason === 'met', empty: reason === 'empty' })
  }

  // a verdict moves the card to the next role and leaves the panel closed, so the keys keep working; Enter opens it
  function step(direction, kind, met) {
    const tally = kind ? { ...sprint.tally, [kind]: sprint.tally[kind] + 1 } : sprint.tally
    let index = sprint.index + direction
    while (sprint.jobs[index] && done[sprint.jobs[index].id]) index += direction
    const next = sprint.jobs[index]
    if (met || (kind && !next)) return finish({ ...sprint, tally }, met ? 'met' : 'empty')
    if (!next) return
    setSprint({ ...sprint, index, tally })
  }

  function move(direction) {
    if (sprint) return step(direction)
    const next = pending[pending.indexOf(current) + direction]
    if (next) setSelected(next.id)
  }

  function applied() {
    if (target && !locked.current && confirm(`Record that you applied to ${target.title} at ${target.company} today?`))
      act('apply', target, { lead: target.events ? target : undefined })
  }

  function select(id) {
    const index = sprint?.jobs.findIndex((job) => job.id === id)
    if (!sprint) setSelected(id)
    else if (index >= 0) setSprint({ ...sprint, index })
  }

  function close() {
    setPanel(null)
    requestAnimationFrame(() => document.activeElement === document.body && document.getElementById('open-role')?.focus())
  }

  useEffect(() => {
    const onKey = (event) => {
      if (help || event.metaKey || event.ctrlKey || event.altKey || event.repeat) return
      if (event.target.closest('input, textarea, select, [contenteditable]')) return
      const key = event.key === '?' ? '?' : event.key.toLowerCase()
      if ((event.shiftKey && key !== '?') || (key === 'enter' && event.target.closest('button, a'))) return
      if (panel ? !['x', 's', 'u', 'a', 'j', 'k'].includes(key) : event.target.closest('dialog')) return
      const run = {
        // after a key, focus waits on Open so Enter opens the next role
        x: () => (verdict('pass'), setFocus('apply')),
        s: () => (verdict('save'), setFocus('apply')),
        enter: () => open(),
        u: () => undo(),
        j: () => (setPanel(null), move(1)),
        k: () => (setPanel(null), move(-1)),
        o: () => current?.url && window.open(current.url, '_blank', 'noopener'),
        a: applied,
        '?': () => setHelp(true),
      }[key]
      if (!run) return
      event.preventDefault()
      run()
    }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  })

  const tally = Object.values(verbs)
    .map(({ done: label }) => [Object.values(done).filter((status) => status === label).length, label.toLowerCase()])
    .filter(([count]) => count)
    .map((pair) => pair.join(' '))
    .join(', ')

  const position = sprint ? `${sprint.index + 1}/${sprint.jobs.length}` : current && `${jobs.indexOf(current) + 1}/${jobs.length}`
  const interviews = upcoming(leads.data)
  const next = interviews[0]
  const replies = (followups.data?.due ?? []).filter((row) => row.reply)
  const refresh = () => {
    leads.reload()
    metrics.reload()
  }

  return (
    <>
      <h1 className="sr-only">Today</h1>
      {today.data?.resume === false && (
        <Tile className="mb-3 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-title font-black tracking-[-0.02em]">Add your résumé</h2>
            <p className="mt-1 max-w-[62ch] text-muted">Tailoring a résumé for a role, form answers and the fit read all start from it.</p>
          </div>
          <Button as="a" href="#resume?start=blank" className="flex-none">
            Start a blank résumé
          </Button>
        </Tile>
      )}
      <div className="grid gap-6 pt-1 lg:grid-cols-[minmax(0,1fr)_minmax(300px,0.7fr)]">
        <div className="min-w-0 pr-3 sm:pr-6">
          {today.loading ? (
            <DeckSkeleton />
          ) : today.error ? (
            <DeckFailure retry={today.retry} />
          ) : shown ? (
            <FocusCard
              key={shown.id}
              job={shown}
              position={position}
              stacked={sprint ? sprint.index < sprint.jobs.length - 1 : pending.length > 1}
              leaving={leaving?.kind}
              focus={focus}
              onPass={() => verdict('pass')}
              onSave={() => verdict('save')}
              onOpen={() => open()}
              onHelp={() => setHelp(true)}
            />
          ) : !today.data.scanned ? (
            <DeckMessage title="Your first roles are on the way" icon="wait">
              <p>The first scan reads your job boards in the background and takes a few minutes. Today’s queue fills in here when it finishes.</p>
              <Button as="a" href="#settings/sources" className={deckButton}>
                See the job boards
              </Button>
            </DeckMessage>
          ) : jobs.length ? (
            <DeckMessage title="You’re through today’s queue">
              <p>{tally ? `${tally[0].toUpperCase()}${tally.slice(1)}. ` : ''}New roles arrive with the next scan.</p>
              <Button as="a" href="#find" className={deckButton}>
                Browse every role
              </Button>
            </DeckMessage>
          ) : (
            <DeckMessage title="Nothing new to review today" icon="wait">
              <p>None of the {number(today.data.scanned)} roles in the feed is waiting on a decision. New roles arrive with the next scan.</p>
              <Button as="a" href="#find" className={deckButton}>
                Browse every role
              </Button>
            </DeckMessage>
          )}
        </div>
        <div className="flex flex-col gap-3">
          <Plan
            plan={plan}
            sprint={sprint}
            ended={ended}
            onStart={list.length ? start : null}
            onStop={() => finish(sprint)}
            onDismiss={() => setEnded(null)}
          />
          <ComingUp interviews={interviews} followups={followups} />
        </div>
      </div>
      <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-3">
        <Tile as="a" href="#find" className="flex flex-col transition-colors hover:bg-page">
          <Label as="h2">New since yesterday</Label>
          {today.loading ? <div className="skeleton mt-2 h-10 w-16" /> : <BigNumber value={number(today.data?.fresh)} size="md" className="mt-2" />}
          <span title={terms.feed[1]} className="mt-auto pt-2 text-meta text-muted">
            of {counted(today.data?.scanned, 'feed')}
          </span>
        </Tile>
        <Tile tone={next ? 'interview' : 'neutral'} className="flex flex-col">
          <Label as="h2">Next interview</Label>
          {next ? (
            <>
              <p className="mt-2 text-title leading-tight font-black tracking-[-0.02em]">
                {next.lead.company} · {weekday(next.round.at)}
              </p>
              <p className="mt-0.5 text-meta">
                {rounds[next.round.kind]} · {time(next.round.at)}
              </p>
              <a href={`#prep?job=${encodeURIComponent(next.lead.id)}`} className="tap mt-auto pt-2 text-meta font-bold underline underline-offset-2">
                Prep for it
              </a>
            </>
          ) : (
            <p className="mt-2 text-muted">None scheduled. Log rounds on a role in Applications.</p>
          )}
        </Tile>
        <Tile tone={replies.length ? 'people' : 'neutral'} className="flex flex-col max-sm:col-span-2">
          <Label as="h2">Replies waiting</Label>
          <BigNumber value={followups.loading ? '–' : replies.length} size="md" className="mt-2" />
          {replies.length > 0 ? (
            <a href={`#applications?lead=${encodeURIComponent(replies[0].lead.id)}`} className="tap mt-auto truncate pt-2 text-meta font-bold underline underline-offset-2">
              {replies[0].lead.company} recruiter
              {replies.length > 1 && ` +${replies.length - 1}`}
            </a>
          ) : (
            <span className="mt-auto pt-2 text-meta text-muted">No recruiter waiting on you</span>
          )}
        </Tile>
      </div>
      <div className="mt-3 grid items-start gap-3 lg:grid-cols-2">
        <Queue today={today} done={done} current={current} onSelect={select} onTailor={tailor} />
        <div className="grid gap-3">
          <FollowUps followups={followups} interviews={interviews} title="Due" notify={notify} onChange={refresh} />
          <Flow metrics={metrics} />
        </div>
      </div>
      <div className="mt-3">
        <Tiles today={today} />
      </div>
      {panel && (
        <Tailor
          key={panel.id}
          id={panel.id}
          job={panel}
          status={done[panel.id]}
          onClose={close}
          onRecord={(kind, options) => {
            setPanel(null)
            act(kind, panel, options)
          }}
        />
      )}
      {help && <Shortcuts onClose={() => setHelp(false)} />}
      <Toasts toasts={toasts} undoWindow={undoWindow} onUndo={undo} onClose={dismiss} onReason={reason} />
    </>
  )
}

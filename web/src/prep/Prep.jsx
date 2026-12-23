import { useEffect, useState } from 'react'
import { post, useResource } from '../api'
import { moment, upcoming } from '../Interviews'
import { rounds } from '../stages'
import { Failure } from '../ui'
import { BigNumber, Label, Segmented, Tile, button } from '../ui/bento'
import Practice from './Practice'
import Questions from './Questions'
import Stories from './Stories'
import { href, statuses, timed } from './shared'

const views = [
  ['stories', 'Stories'],
  ['questions', 'Questions'],
  ['practice', 'Practice'],
]
const query = () => new URLSearchParams(location.hash.split('?')[1] ?? '')

function Stat({ label, value, of, tone, className = '', children }) {
  return (
    <Tile tone={tone} className={`flex flex-col ${className}`}>
      <Label as="h2">{label}</Label>
      <BigNumber value={value} unit={`of ${of}`} className="mt-2" />
      <span className="mt-auto pt-2 text-meta">{children}</span>
    </Tile>
  )
}

function Bar({ parts }) {
  const total = parts.reduce((sum, [count]) => sum + count, 0)
  return (
    <span aria-hidden="true" className="mt-2.5 flex h-1.5 gap-0.5 overflow-hidden rounded-full">
      {parts.map(([count, colour]) => count > 0 && <i key={colour} className={`rounded-full ${colour}`} style={{ width: `${(100 * count) / total}%` }} />)}
    </span>
  )
}

function Next({ lead, round }) {
  const days = Math.round((new Date(round.at.slice(0, 10) + 'T00:00') - new Date(new Date().setHours(0, 0, 0, 0))) / 864e5)
  return (
    <a
      href={`#role/${encodeURIComponent(lead.id)}?tab=prep`}
      className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-tile bg-urgent px-5 py-3.5 text-ink transition hover:brightness-95 print:hidden"
    >
      <Label as="span">Next interview</Label>
      <b className="font-semibold">
        {lead.company} · {rounds[round.kind]}
      </b>
      <span>
        {moment(round.at)} · {days === 0 ? 'today' : days === 1 ? 'tomorrow' : `in ${days} days`}
        {round.interviewers.length > 0 && ` · ${round.interviewers.join(', ')}`}
      </span>
      <span className="ml-auto font-black">Prepare →</span>
    </a>
  )
}

function Summary({ prep }) {
  const needing = prep.prompts.filter((prompt) => prompt.status)
  const count = (status) => needing.filter((prompt) => prompt.status === status).length
  const practised = prep.prompts.filter((prompt) => prompt.practice)
  const confident = practised.filter((prompt) => prompt.practice.rating === 'confident').length
  const written = prep.stories.filter((story) => story.ready).length
  const first = !written && prep.stories[0]
  return (
    <div className="mb-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
      <Stat tone="progress" label="Stories written" value={written} of={prep.stories.length}>
        {written ? 'With a situation, an action and a result' : 'Start with the one you would tell first'}
      </Stat>
      <Stat label="Prompts with a story" value={count('ready') + count('linked')} of={needing.length}>
        <Bar parts={Object.entries(statuses).map(([status, [, colour]]) => [count(status), status === 'uncovered' ? 'bg-pill' : status === 'suggested' ? 'bg-amber-200' : colour])} />
        <span className="mt-2 block text-muted">
          {count('ready')} ready · {count('suggested')} suggested · {count('uncovered')} with none. Counts the prompts a story can answer.
        </span>
      </Stat>
      <Stat className="col-span-2 lg:col-span-1" label="Practised" value={practised.length} of={prep.prompts.filter((prompt) => timed[prompt.kind]).length}>
        <span className="text-muted">
          {practised.length ? `${confident} confident · ${practised.length - confident} need work` : 'Out loud, against the clock'}. Counts the timed prompts, not guides or questions to ask.
        </span>
      </Stat>
      <Tile tone="decide" className="col-span-2 flex flex-col justify-between gap-4 lg:col-span-1">
        <div>
          <Label as="h2">Practice</Label>
          <p className="mt-1.5 text-title leading-[1.3] font-black text-balance">
            {first ? 'Practice works best with a story behind it. Write the one you would tell first.' : 'One prompt, a timer, then check yourself against a strong answer.'}
          </p>
        </div>
        <a href={first ? href({ story: first.id }) : href({ view: 'practice' })} className={button('primary')}>
          {first ? 'Write your first story' : 'Start practice'}
        </a>
      </Tile>
    </div>
  )
}

function Skeleton() {
  return (
    <div aria-busy="true" aria-label="Loading prep">
      <div className="mb-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[...Array(4).keys()].map((tile) => (
          <Tile key={tile}>
            <div className="skeleton h-4 w-24" />
            <div className="skeleton mt-3 h-[42px] w-20" />
            <div className="skeleton mt-2 h-3.5 w-32" />
          </Tile>
        ))}
      </div>
      <Tile>
        {[...Array(5).keys()].map((row) => (
          <div key={row} className="skeleton mb-3 h-14 last:mb-0" />
        ))}
      </Tile>
    </div>
  )
}

export default function Prep() {
  const prep = useResource('/prep')
  const leads = useResource('/leads')
  const next = upcoming(leads.data)[0]
  const [params, setParams] = useState(query)
  useEffect(() => {
    const sync = () => setParams(query())
    addEventListener('hashchange', sync)
    return () => removeEventListener('hashchange', sync)
  }, [])
  const view = views.find(([key]) => key === params.get('view'))?.[0] ?? 'stories'
  const save = (path, body) => post(path, body).then((saved) => prep.reload().then(() => saved))
  const data = prep.data

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4 pt-4 pb-4 print:hidden">
        <div>
          <h1 className="text-[26px] leading-tight font-black tracking-[-0.03em]">Stories</h1>
          <p className="mt-1 max-w-[62ch] text-muted">
            {data?.master
              ? 'A story for each résumé bullet, the questions these roles ask, and what each posting wants to hear.'
              : 'Stories, questions and company prep.'}
          </p>
        </div>
        <Segmented
          label="Story sections"
          value={view}
          className="w-full sm:w-auto"
          options={views.map(([key, label]) => ({ value: key, label, href: key === 'stories' ? '#prep' : href({ view: key }) }))}
        />
      </div>
      {next && <Next {...next} />}
      {prep.error ? (
        <Tile>
          <Failure what="prep" retry={prep.retry} />
        </Tile>
      ) : !data ? (
        <Skeleton />
      ) : view === 'practice' ? (
        <Practice prep={data} selected={params.get('prompt')} save={save} />
      ) : (
        <>
          <div className={params.get('story') ? 'hidden lg:block' : ''}>
            <Summary prep={data} />
          </div>
          {view === 'questions' ? <Questions prep={data} selected={params.get('prompt')} /> : <Stories prep={data} selected={params.get('story')} save={save} />}
        </>
      )}
    </>
  )
}

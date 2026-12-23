import { useEffect, useState } from 'react'
import { Answer, Empty, Rating, Status, heading, href, kinds, lead, link, pill, statuses, timed } from './shared'
import { Tile } from '../ui/bento'

const filters = [['all', 'All'], ...Object.entries(kinds)]
const chip = (active) =>
  `rounded-full px-3 py-1.5 text-[12px] font-medium whitespace-nowrap transition-colors ${
    active ? 'bg-ink text-white' : 'bg-white text-muted shadow-card hover:text-ink'
  }`

function Coverage({ prompts }) {
  return (
    <Tile className="mb-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <h2 className="text-[14px] font-semibold">Coverage</h2>
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-muted">
          {Object.values(statuses).map(([text, dot]) => (
            <li key={text} className="flex items-center gap-1.5">
              <i className={`size-2.5 rounded-[3px] ${dot}`} />
              {text}
            </li>
          ))}
        </ul>
      </div>
      <dl className="mt-3 grid gap-x-5 gap-y-3 sm:grid-cols-[auto_1fr_auto] sm:items-center">
        {['behavioural', 'design'].map((kind) => {
          const rows = prompts.filter((prompt) => prompt.kind === kind && prompt.status)
          return (
            <div key={kind} className="contents">
              <dt className="font-medium">{kinds[kind]}</dt>
              <dd className="flex flex-wrap gap-1.5">
                {rows.map((prompt) => (
                  <a
                    key={prompt.id}
                    href={href({ view: 'questions', prompt: prompt.id })}
                    title={prompt.prompt}
                    aria-label={`${prompt.prompt} ${statuses[prompt.status][0]}`}
                    className={`size-6 rounded-md transition-transform hover:scale-110 ${statuses[prompt.status][1]}`}
                  />
                ))}
              </dd>
              <dd className="text-[12px] text-muted tabular-nums">
                {rows.filter((prompt) => prompt.stories.length).length} of {rows.length} with a story
              </dd>
            </div>
          )
        })}
      </dl>
      <p className="mt-3 text-[12px] text-muted">Only prompts a story can answer count here, so the filter counts below can be higher.</p>
    </Tile>
  )
}

function Prompt({ prompt, stories, open, marked, onToggle }) {
  const linked = stories.filter((story) => prompt.stories.includes(story.id))
  const guessed = stories.filter((story) => prompt.suggested.includes(story.id))
  return (
    <Tile id={`prompt-${prompt.id}`} className={`scroll-mt-4 p-0 ${marked ? 'ring-2 ring-ink' : ''}`}>
      <h3>
        <button onClick={onToggle} aria-expanded={open} aria-controls={`answer-${prompt.id}`} className="flex w-full items-start gap-3 rounded-[20px] p-[18px] text-left">
          <span className="min-w-0 flex-1">
            <span className="block text-[11.5px] font-normal text-muted">
              {kinds[prompt.kind]} · {prompt.theme}
            </span>
            <b className="mt-1 block text-[14.5px] leading-[1.4] font-semibold text-pretty">{prompt.prompt}</b>
            {(prompt.status || prompt.practice) && (
              <span className="mt-2.5 flex flex-wrap gap-1.5">
                {prompt.status && <Status status={prompt.status} />}
                {prompt.practice && <Rating practice={prompt.practice} />}
              </span>
            )}
          </span>
          <svg className={`mt-1 flex-none text-muted transition-transform ${open ? 'rotate-180' : ''}`} width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="m6 9 6 6 6-6" />
          </svg>
        </button>
      </h3>
      {open && (
        <div id={`answer-${prompt.id}`} className="animate-rise border-t border-line p-[18px]">
          <Answer prompt={prompt} />
          <div className="mt-5 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line pt-4">
            {prompt.status && (
              <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1.5">
                <span className={heading}>Your stories</span>
                {linked.map((story) => (
                  <a key={story.id} href={href({ story: story.id })} className={`${pill} max-w-full hover:bg-pill`}>
                    <i className={`size-1.5 flex-none rounded-full ${story.ready ? 'bg-lime' : 'bg-amber-400'}`} />
                    <span className="truncate">{lead(story.bullet)}</span>
                  </a>
                ))}
                {linked.length === 0 &&
                  (guessed.length ? (
                    <>
                      <span className="text-[12.5px] text-muted">None confirmed. Open one to accept the theme:</span>
                      {guessed.map((story) => (
                        <a key={story.id} href={href({ story: story.id })} className="inline-flex max-w-full rounded-full border border-dashed border-amber-400 px-2 py-0.5 text-[11px] font-medium hover:bg-page">
                          <span className="truncate">{lead(story.bullet)}</span>
                        </a>
                      ))}
                    </>
                  ) : (
                    <span className="text-[12.5px] text-muted">
                      None yet.{' '}
                      <a href="#prep" className={link}>
                        Tag a story or add one
                      </a>
                    </span>
                  ))}
              </div>
            )}
            {timed[prompt.kind] && (
              <a href={href({ view: 'practice', prompt: prompt.id })} className="ml-auto rounded-full bg-page px-4 py-2 font-semibold transition-colors hover:bg-pill">
                Practise this
              </a>
            )}
          </div>
        </div>
      )}
    </Tile>
  )
}

export default function Questions({ prep, selected }) {
  const [kind, setKind] = useState('all')
  const [gaps, setGaps] = useState(false)
  const [open, setOpen] = useState(() => new Set())
  useEffect(() => {
    if (!selected) return
    setKind('all')
    setGaps(false)
    setOpen((current) => new Set(current).add(selected))
    requestAnimationFrame(() => document.getElementById(`prompt-${selected}`)?.scrollIntoView({ block: 'start', behavior: 'smooth' }))
  }, [selected])
  const shown = prep.prompts.filter((prompt) => (kind === 'all' || prompt.kind === kind) && (!gaps || (prompt.status && !prompt.stories.length)))

  return (
    <>
      <Coverage prompts={prep.prompts} />
      <div className="-mx-4 mb-4 flex items-center gap-1.5 overflow-x-auto px-4 py-1 sm:mx-0 sm:flex-wrap sm:px-0">
        <div role="group" aria-label="Kind of prompt" className="flex gap-1.5">
          {filters.map(([key, label]) => (
            <button key={key} aria-pressed={key === kind} onClick={() => setKind(key)} className={chip(key === kind)}>
              {label}
              <span className="ml-1.5 tabular-nums opacity-60">{prep.prompts.filter((prompt) => key === 'all' || prompt.kind === key).length}</span>
            </button>
          ))}
        </div>
        <button aria-pressed={gaps} onClick={() => setGaps(!gaps)} className={`${chip(gaps)} sm:ml-auto`}>
          Only prompts with no story
        </button>
      </div>
      {shown.length ? (
        <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
          {shown.map((prompt) => (
            <Prompt
              key={prompt.id}
              prompt={prompt}
              stories={prep.stories}
              open={open.has(prompt.id)}
              marked={prompt.id === selected}
              onToggle={() =>
                setOpen((current) => {
                  const next = new Set(current)
                  next.delete(prompt.id) || next.add(prompt.id)
                  return next
                })
              }
            />
          ))}
        </div>
      ) : (
        <Tile>
          <Empty title="Every prompt here has a story">Turn the filter off to see them all.</Empty>
        </Tile>
      )}
    </>
  )
}

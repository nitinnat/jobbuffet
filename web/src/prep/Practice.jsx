import { useEffect, useState } from 'react'
import { Deck } from '../FocusCard'
import { Answer, gradient, heading, href, kinds, lead, link, ratings, star, timed as targets } from './shared'
import { Tile } from '../ui/bento'

const pools = [['all', 'All'], ...Object.entries(kinds).filter(([kind]) => targets[kind])]
const quiet =
  'rounded-[14px] border border-white/15 bg-white/[0.06] px-5 py-3 text-[14px] font-semibold transition hover:border-white/25 hover:bg-white/[0.12] active:scale-[0.98] disabled:opacity-50'
const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
// uncovered and shaky prompts come up more often; a confident one still returns now and then
const weight = (prompt) => (prompt.status && !prompt.stories.length ? 3 : 1) + (prompt.practice?.rating === 'work' ? 2 : prompt.practice ? 0 : 1)

function pick(prompts, current) {
  const rows = prompts.filter((prompt) => prompt.id !== current)
  let roll = Math.random() * rows.reduce((sum, prompt) => sum + weight(prompt), 0)
  return (rows.find((prompt) => (roll -= weight(prompt)) < 0) ?? prompts[0])?.id
}

function Kbd({ children }) {
  return <kbd className="ml-2 hidden rounded border border-current px-[5px] py-px font-mono text-[10.5px] opacity-80 sm:inline">{children}</kbd>
}

function Story({ story }) {
  const rows = [...star, ['numbers', 'Numbers']].filter(([field]) => story[field].trim())
  return (
    <section className="mt-6 rounded-[14px] bg-white/[0.06] px-4 py-3.5">
      <h4 className="text-[11px] font-medium tracking-[0.1em] text-deck-muted uppercase">Your story</h4>
      <a href={href({ story: story.id })} className="mt-1 block font-semibold underline-offset-2 hover:underline">
        {lead(story.bullet)}
      </a>
      {rows.length ? (
        <dl className="mt-2.5 grid gap-x-4 gap-y-2 sm:grid-cols-[auto_1fr]">
          {rows.map(([field, label]) => (
            <div key={field} className="contents">
              <dt className="text-[12px] text-deck-muted">{label}</dt>
              <dd className="whitespace-pre-wrap text-deck-body">{story[field]}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <p className="mt-1 text-[12.5px] text-deck-muted">Tagged for this prompt, but the outline is still empty.</p>
      )}
    </section>
  )
}

export default function Practice({ prep, selected, save }) {
  const [pool, setPool] = useState('all')
  const candidates = prep.prompts.filter((prompt) => targets[prompt.kind] && (pool === 'all' || prompt.kind === pool))
  const [id, setId] = useState(() => selected ?? pick(candidates))
  const [revealed, setRevealed] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const [running, setRunning] = useState(false)
  const [state, setState] = useState({})
  const prompt = prep.prompts.find((item) => item.id === id && targets[item.kind]) ?? candidates[0]
  const target = targets[prompt.kind]
  const stories = prep.stories.filter((story) => prompt.stories.includes(story.id))
  const story = stories.find((item) => item.ready) ?? stories[0]

  const show = (next) => {
    setId(next)
    setRevealed(false)
    setElapsed(0)
    setRunning(false)
    setState({})
  }
  const next = (from = candidates) => show(pick(from, prompt.id))
  const rate = (rating) => {
    if (state.saving) return
    setState({ saving: true })
    save(`/prep/practice/${prompt.id}`, { rating }).then(
      () => next(),
      () => setState({ error: 'Couldn’t save that. Try again.' }),
    )
  }

  useEffect(() => {
    if (selected && selected !== id) show(selected)
  }, [selected])
  useEffect(() => {
    if (!running || revealed) return
    const timer = setInterval(() => setElapsed((seconds) => seconds + 1), 1000)
    return () => clearInterval(timer)
  }, [running, revealed, id])
  useEffect(() => {
    const press = (event) => {
      if (event.metaKey || event.ctrlKey || event.altKey || event.shiftKey || event.repeat) return
      if (event.target.closest('input, textarea, select, [contenteditable], dialog')) return
      const key = event.key.toLowerCase()
      if (key === ' ' && !revealed && !event.target.closest('button, a')) {
        event.preventDefault()
        setRevealed(true)
      } else if (key === 's') next()
      else if (key === 'p' && !revealed) setRunning(!running)
      else if (key === 'c' && revealed) rate('confident')
      else if (key === 'n' && revealed) rate('work')
    }
    addEventListener('keydown', press)
    return () => removeEventListener('keydown', press)
  })

  const practised = prep.prompts.filter((item) => targets[item.kind])
  const tally = Object.keys(ratings).map((rating) => practised.filter((item) => item.practice?.rating === rating))
  const rest = practised.length - tally[0].length - tally[1].length

  return (
    <div className="grid gap-x-4 gap-y-6 pt-2 lg:grid-cols-12">
      <div className="min-w-0 lg:col-span-8">
        <Deck key={prompt.id} className="animate-deal">
          <header className="flex items-start justify-between gap-4">
            <div>
              <p className="text-[11px] font-medium tracking-[0.1em] text-deck-muted uppercase">
                {kinds[prompt.kind]} · {prompt.theme}
              </p>
              <p className="mt-2 text-[12.5px] text-deck-muted">
                {prompt.status && !prompt.stories.length ? (
                  <>
                    No story confirmed for this one yet.{' '}
                    <a href={href({ view: 'questions', prompt: prompt.id })} className="text-white underline decoration-white/30 underline-offset-2 hover:decoration-white">
                      Find or write one
                    </a>
                  </>
                ) : prompt.practice ? `Last time: ${ratings[prompt.practice.rating][0].toLowerCase()}` : 'Not practised yet'}
              </p>
            </div>
            <button
              onClick={() => setRunning(!running)}
              disabled={revealed}
              aria-label={`${running && !revealed ? 'Pause' : elapsed ? 'Resume' : 'Start'} the timer, ${clock(elapsed)} of ${clock(target)}`}
              aria-keyshortcuts="P"
              className="group -m-2 rounded-xl p-2 text-right disabled:cursor-default"
            >
              <b role="timer" className={`block text-[44px] leading-none font-bold tracking-[-0.04em] tabular-nums ${elapsed > target ? 'text-amber-300' : 'score-text'}`}>{clock(elapsed)}</b>
              <span className="text-[12px] text-deck-muted">
                {revealed ? 'stopped' : running ? `of ${clock(target)}` : elapsed ? 'paused' : 'tap or press P to start'}
              </span>
            </button>
          </header>
          <span aria-hidden="true" className="mt-5 block h-1 rounded-full bg-white/10">
            <i className="warm-gradient block h-1 rounded-full transition-[width] duration-1000 ease-linear" style={{ width: `${Math.min(100, (100 * elapsed) / target)}%` }} />
          </span>
          <h2 className="mt-7 text-[24px] leading-[1.18] font-semibold tracking-[-0.025em] text-balance sm:text-[30px]">{prompt.prompt}</h2>

          <div className="mt-7 flex-1" aria-live="polite">
            {revealed ? (
              <div className="animate-rise text-[14px]">
                <Answer prompt={prompt} dark />
                {story && <Story story={story} />}
              </div>
            ) : (
              <p className="max-w-[52ch] text-[14.5px] text-deck-muted">
                Answer out loud, as you would in the room. {prompt.kind === 'design' ? 'Ten minutes is enough for the outline: requirements, the main parts, the two hardest problems.' : 'Stop when you have made your point.'}
                {story && (
                  <>
                    {' '}
                    Your story for this is <b className="font-semibold text-deck-body">{lead(story.bullet)}</b>.
                  </>
                )}
              </p>
            )}
          </div>

          {state.error && <p role="alert" className="mt-4 text-[13px] text-amber-200">{state.error}</p>}
          <div className="mt-auto grid grid-cols-2 gap-2.5 pt-6 sm:grid-cols-[auto_auto_1fr]">
            <button onClick={() => next()} aria-keyshortcuts="S" className={quiet}>
              Skip <Kbd>S</Kbd>
            </button>
            {revealed ? (
              <>
                <button onClick={() => rate('work')} disabled={state.saving} aria-keyshortcuts="N" className={quiet}>
                  Needs work <Kbd>N</Kbd>
                </button>
                <button onClick={() => rate('confident')} disabled={state.saving} aria-keyshortcuts="C" className={`${gradient} order-first col-span-2 py-3.5 sm:order-none sm:col-span-1`}>
                  Confident <Kbd>C</Kbd>
                </button>
              </>
            ) : (
              <>
                <button onClick={() => setRunning(!running)} aria-keyshortcuts="P" className={quiet}>
                  {running ? 'Pause' : elapsed ? 'Resume' : 'Start timer'} <Kbd>P</Kbd>
                </button>
                <button onClick={() => setRevealed(true)} aria-keyshortcuts="Space" className={`${gradient} order-first col-span-2 py-3.5 sm:order-none sm:col-span-1`}>
                  Show what a strong answer covers <Kbd>Space</Kbd>
                </button>
              </>
            )}
          </div>
        </Deck>
      </div>

      <div className="flex min-w-0 flex-col gap-4 lg:col-span-4">
        <Tile>
          <h2 className="text-[14px] font-semibold">Progress</h2>
          <dl className="mt-3 grid grid-cols-3 gap-2">
            {[
              ['Confident', tally[0].length],
              ['Needs work', tally[1].length],
              ['Not yet', rest],
            ].map(([label, value]) => (
              <div key={label} className="rounded-xl bg-page px-3 py-2.5">
                <dt className="text-[11.5px] text-muted">{label}</dt>
                <dd className="mt-px text-[20px] font-bold tracking-[-0.02em] tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>
          <span aria-hidden="true" className="mt-3 flex h-1.5 gap-0.5 overflow-hidden rounded-full">
            {[
              [tally[0].length, 'bg-lime'],
              [tally[1].length, 'warm-gradient'],
              [rest, 'bg-pill'],
            ].map(([value, colour]) => value > 0 && <i key={colour} className={`rounded-full ${colour}`} style={{ width: `${(100 * value) / practised.length}%` }} />)}
          </span>
          <h3 className={`mt-5 ${heading}`}>Draw from</h3>
          <div role="group" aria-label="Kinds of prompt to draw from" className="mt-2 flex flex-wrap gap-1.5">
            {pools.map(([key, label]) => (
              <button
                key={key}
                aria-pressed={key === pool}
                onClick={() => {
                  setPool(key)
                  if (key !== 'all' && key !== prompt.kind) next(prep.prompts.filter((item) => item.kind === key))
                }}
                className={`rounded-full px-3 py-1.5 text-[12px] font-medium transition-colors ${
                  key === pool ? 'bg-ink text-white' : 'bg-page text-muted hover:bg-pill hover:text-ink'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          <p className="mt-3 text-[12px] text-muted">Prompts with no story and ones you marked as needing work come up more often.</p>
        </Tile>
        <Tile>
          <h2 className="flex items-baseline justify-between text-[14px] font-semibold">
            Needs work
            {tally[1].length > 0 && <span className="text-[12px] font-medium text-muted tabular-nums">{tally[1].length}</span>}
          </h2>
          {tally[1].length ? (
            <ol className="-mx-2 mt-2">
              {tally[1].map((item) => (
                <li key={item.id}>
                  <button onClick={() => show(item.id)} className="block w-full rounded-xl px-2 py-2 text-left transition-colors hover:bg-page">
                    <span className="block text-[11.5px] text-muted">{item.theme}</span>
                    <span className="line-clamp-2 font-medium">{item.prompt}</span>
                  </button>
                </li>
              ))}
            </ol>
          ) : (
            <p className="mt-2 text-muted">Prompts you mark as needing work collect here, so you can come back to them.</p>
          )}
          <a href={href({ view: 'questions' })} className={`mt-3 inline-block text-[12px] ${link}`}>
            Browse every prompt
          </a>
        </Tile>
      </div>
    </div>
  )
}

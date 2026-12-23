import { get } from '../api'

export const heading = 'text-[11px] font-medium tracking-[0.1em] text-muted uppercase'
export const link = 'font-semibold underline decoration-pill underline-offset-2 hover:decoration-ink'
export const pill = 'inline-flex items-center gap-1.5 rounded-full bg-page px-2 py-0.5 text-[11px] font-medium whitespace-nowrap'
export const gradient =
  'warm-gradient rounded-[14px] px-5 py-3 text-[14px] font-semibold text-[#1a0f0a] shadow-[0_10px_30px_-12px_#f472b6] transition hover:brightness-110 active:scale-[0.98]'
export const kinds = { guide: 'Guides', behavioural: 'Behavioural', design: 'System design', fundamentals: 'Fundamentals', coding: 'Coding', ask: 'Ask them' }
export const statuses = {
  ready: ['Story ready', 'bg-lime'],
  linked: ['Story to write', 'bg-amber-400'],
  suggested: ['Suggested, not confirmed', 'bg-amber-50 shadow-[inset_0_0_0_1.5px_#f59e0b]'],
  uncovered: ['No story', 'bg-white shadow-[inset_0_0_0_1.5px_#9aa1ad]'],
}
export const timed = { behavioural: 180, design: 600, fundamentals: 180, coding: 300 }
export const ratings = { confident: ['Confident', 'bg-lime'], work: ['Needs work', 'warm-gradient'] }
export const star = [
  ['situation', 'Situation', 'Where were you, what was at stake, and for whom? Two sentences.'],
  ['task', 'Task', 'What were you, specifically, responsible for?'],
  ['action', 'Action', 'The two or three decisions you made, and what you rejected. Say “I”.'],
  ['result', 'Result', 'What changed, with the number and how it was measured. Then what you would do differently.'],
]

export const href = (params) => '#prep?' + new URLSearchParams(params)
export const settings = (
  <a href="#settings" className={link}>
    Settings
  </a>
)

export async function poll(path) {
  for (;;) {
    const found = await get(path)
    // the server keeps runs in memory, so idle after a request means it restarted
    if (found.state === 'idle') return { state: 'failed', error: 'The server restarted before the draft finished. Try again.' }
    if (found.state !== 'running') return found
    await new Promise((done) => setTimeout(done, 1000))
  }
}
export const lead = (bullet) => bullet.split(/: | – /)[0]

export function Status({ status }) {
  const [text, dot] = statuses[status]
  return (
    <span className={pill}>
      <i className={`size-1.5 rounded-full ${dot}`} />
      {text}
    </span>
  )
}

export function Rating({ practice }) {
  const [text, dot] = ratings[practice.rating]
  return (
    <span className={pill}>
      <i className={`size-1.5 rounded-full ${dot}`} />
      {text}
    </span>
  )
}

export function Mark({ wrong, className = '' }) {
  return (
    <svg className={`mt-[3px] flex-none ${className}`} width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={wrong ? 'M6 6l12 12M18 6 6 18' : 'M20 6 9 17l-5-5'} />
    </svg>
  )
}

export function Answer({ prompt, dark }) {
  const body = dark ? 'text-deck-body' : ''
  const label = dark ? 'text-[11px] font-medium tracking-[0.1em] text-deck-muted uppercase' : heading
  return (
    <div className={`grid gap-x-8 gap-y-5 ${prompt.mistakes ? 'md:grid-cols-[3fr_2fr]' : ''}`}>
      <div>
        <h4 className={label}>{prompt.kind === 'ask' ? 'Listen for' : prompt.kind === 'guide' ? 'What to expect' : 'A strong answer covers'}</h4>
        <ul className={`mt-2 space-y-2 ${body}`}>
          {prompt.covers.map((item) => (
            <li key={item} className="flex gap-2.5">
              <Mark className={dark ? 'text-warm' : 'text-ink'} />
              {item}
            </li>
          ))}
        </ul>
      </div>
      {prompt.mistakes && (
        <div>
          <h4 className={label}>Common mistakes</h4>
          <ul className={`mt-2 space-y-2 ${dark ? 'text-deck-muted' : 'text-muted'}`}>
            {prompt.mistakes.map((item) => (
              <li key={item} className="flex gap-2.5">
                <Mark wrong className={dark ? 'text-deck-muted' : 'text-[#9aa1ad]'} />
                {item}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

export function Empty({ title, children }) {
  return (
    <div className="flex h-full min-h-40 flex-col items-center justify-center px-6 py-10 text-center">
      <p className="font-semibold">{title}</p>
      <p className="mt-1 max-w-[46ch] text-muted">{children}</p>
    </div>
  )
}

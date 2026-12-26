import { useEffect, useState } from 'react'
import { post, useAi } from '../api'
import { input, primary, quiet } from '../Modal'
import { accept, applies, local } from './changes'
import { describe, diff, lines, plain } from './doc'
import { Issues } from './Field'
import { NoAi, heading } from '../ui'

const marks = { '-': 'rounded-[3px] bg-rose-100 text-rose-900 line-through decoration-rose-400', '+': 'rounded-[3px] bg-lime/30 text-ink' }

function Runs({ runs, hide }) {
  return runs.map(([kind, text], index) =>
    kind === hide ? null : (
      <span key={index} className={marks[kind]}>
        {kind !== '=' && <span className="sr-only">{kind === '+' ? '[added] ' : '[removed] '}</span>}
        {text}
      </span>
    ),
  )
}

const count = (number, word) => `${number} ${word}${number === 1 ? '' : 's'}`
const span = ['', 'one page', 'two pages']
const look = ({ pages, text, margin, spacing }, other) =>
  [pages !== other.pages && span[pages], `${text} pt text`, `${margin} in margins`, spacing !== other.spacing && `${spacing} pt line spacing`].filter(Boolean).join(' · ')

function named(change, doc) {
  if (change.op === 'layout') return 'Layout'
  if (change.op === 'add') return `Add · ${change.where ?? plain(change.after)}`
  const label = describe(change.key, doc)
  if (change.op === 'remove') return `Remove · ${label}${change.lines.length > 1 ? ` and ${lines(change.lines.length - 1)}` : ''}`
  return change.op === 'merge' ? `Merge ${lines(change.lines.length)} · ${label}` : change.op === 'move' ? `Move · ${label}` : label
}

// what a change reads like before and after it, as blocks of text
function sides({ op, before, after, text, blocks, look: next }) {
  if (op === 'layout') return [[look(before, next)], [look(next, before)]]
  if (op === 'move') return after ? [[before, plain(text)], [after, plain(text)]] : [[plain(text)], ['Moved']]
  if (op === 'add') return [['Not on the résumé'], blocks.map((block) => plain(block.text))]
  if (op === 'remove') return [before.split('\n').map(plain), ['Removed']]
  if (op === 'merge') return [before.split('\n').map(plain), [plain(after)]]
}

function Change({ change, doc, onAccept, onReject }) {
  const runs = change.op === 'rewrite' && diff(plain(change.before), plain(change.after))
  const [now, proposed] = sides(change) ?? []
  const stale = change.state === 'open' && !applies(doc, change)
  const blocked = change.issues.length > 0 || stale
  const paragraphs = (rows) => rows.map((row, index) => <span key={index} className={`block ${index ? 'mt-1' : ''}`}>{row}</span>)
  return (
    <li className={`py-3.5 ${change.state === 'open' ? '' : 'opacity-60'}`}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <p title={change.label} className="min-w-0 flex-1 truncate text-[12px] font-semibold">
          {change.label}
        </p>
        {change.state === 'open' ? (
          <span className="flex gap-1.5">
            <button onClick={onReject} className={`${quiet} px-3 py-1 text-[12px]`} aria-label={`Reject: ${change.label}`}>
              Reject
            </button>
            <button
              onClick={onAccept}
              disabled={blocked}
              aria-label={`Accept: ${change.label}`}
              className={`${primary} px-3 py-1 text-[12px] disabled:cursor-not-allowed disabled:bg-pill disabled:text-muted`}
            >
              Accept
            </button>
          </span>
        ) : (
          <span className="inline-flex items-center gap-1.5 text-[12px] font-medium text-muted">
            <i className={`size-1.5 rounded-full ${change.state === 'accepted' ? 'bg-lime' : 'bg-pill'}`} />
            {change.state === 'accepted' ? 'Accepted' : 'Rejected'}
          </span>
        )}
      </div>
      <div className="mt-2 grid gap-2 text-[12.5px] leading-[1.5] sm:grid-cols-2">
        <p className="min-w-0 rounded-xl bg-page px-3 py-2 break-words">
          <span className="mb-0.5 block text-[10.5px] font-medium tracking-[0.08em] text-muted uppercase">Now</span>
          {runs ? <Runs runs={runs} hide="+" /> : change.op === 'remove' ? <span className={marks['-']}>{paragraphs(now)}</span> : paragraphs(now)}
        </p>
        <p className="min-w-0 rounded-xl bg-page px-3 py-2 break-words ring-1 ring-lime/50">
          <span className="mb-0.5 block text-[10.5px] font-medium tracking-[0.08em] text-muted uppercase">Proposed</span>
          {runs ? <Runs runs={runs} hide="-" /> : paragraphs(proposed)}
        </p>
      </div>
      {change.state === 'open' && (
        <Issues issues={stale ? ['This line was edited after the proposal, so it can’t be applied'] : change.issues} />
      )}
      {change.state === 'open' && !stale && change.check && <p className="mt-2 text-[12.5px] font-medium text-amber-900">{change.check}</p>}
    </li>
  )
}

// what the page holds once every change that passes is accepted, as the server drew it
function Result({ result, accepted }) {
  const { over, pages, allowed, before, rows, problems, suggestions } = result
  const page = over ? `${lines(over)} over ${span[allowed]}` : span[pages]
  return (
    <p className={`mt-1.5 text-[12.5px] font-semibold ${over ? 'text-amber-900' : ''}`}>
      {accepted ? 'Now' : 'With all accepted'}: {page}, {before === rows ? lines(rows) : `${before} → ${lines(rows)}`}
      {problems > 0 && `, ${count(problems, 'problem')}`}
      {suggestions > 0 && `, ${count(suggestions, 'suggestion')}`}
    </p>
  )
}

export default function Ask({
  doc,
  onApply,
  name = 'ask',
  title = 'Ask for an edit',
  placeholder = 'Fit it on one page, or lead the summary with your current role',
  send = (instruction) => post('/document/edit', { document: doc, instruction }),
  className = 'rounded-[20px] bg-white p-[18px] shadow-card sm:p-[22px]',
  children,
  actions = [],
  task,
  off,
}) {
  const [instruction, setInstruction] = useState('')
  const [state, setState] = useState({})
  const ai = useAi()
  const { proposal } = state

  function propose(found, snapshot) {
    const changes = local(found.changes, snapshot).map((change) => ({ ...change, label: named(change, snapshot) }))
    return { note: found.note, result: found.result, more: found.more, changes }
  }

  function run(request, instead) {
    if (state.asking) return
    const snapshot = doc
    setState({ asking: true })
    request(snapshot).then(
      (found) => setState({ proposal: propose(found, snapshot) }),
      (error) => setState({ failed: { ...error.body, provider: error.status === 503, instead } }),
    )
  }

  function ask(event) {
    event.preventDefault()
    if (instruction.trim()) run(() => send(instruction))
  }

  // a request made elsewhere in the editor, such as its button to fit the page
  useEffect(() => {
    if (task) run(task)
  }, [task])

  function settle(targets, outcome) {
    const marked = (from, to) => (previous) =>
      previous.proposal === undefined ? previous : { proposal: { ...previous.proposal, changes: previous.proposal.changes.map((change) => (ids.has(change.id) && change.state === from ? { ...change, state: to } : change)) } }
    const ids = new Set(targets.map((change) => change.id))
    if (outcome === 'accepted') {
      const done = proposal.changes.filter((change) => change.state === 'accepted')
      onApply(accept(doc, targets, proposal.changes, done), targets.length === 1 ? targets[0].label : count(targets.length, 'change'), () => setState(marked('accepted', 'open')))
    }
    setState(marked('open', outcome))
  }

  const open = proposal?.changes.filter((change) => change.state === 'open') ?? []
  const ready = open.filter((change) => !change.issues.length && applies(doc, change))
  const passing = proposal?.changes.filter((change) => !change.issues.length) ?? []
  const accepted = passing.length > 0 && passing.every((change) => change.state === 'accepted')

  if (off && !proposal && !state.asking)
    return (
      <div className="rounded-tile bg-neutral ring-1 ring-tile-line ring-inset px-4 py-2.5">
        <span className="text-[12.5px] font-semibold">AI edits are off.</span>
        <NoAi />
      </div>
    )
  return (
    <section aria-labelledby={`${name}-title`} aria-busy={state.asking} className={className}>
      <div className="flex items-baseline justify-between gap-3">
        <h2 id={`${name}-title`} className="text-[15px] font-semibold tracking-[-0.01em]">
          {off ? 'Proposed changes' : title}
        </h2>
        <span className="hidden text-[12px] text-muted sm:inline">Nothing changes until you accept it</span>
      </div>
      {children}
      {actions.length > 0 && ai && (
        <p className="mt-2.5 flex flex-wrap gap-1.5">
          {actions.map(([label, text]) => (
            <button key={label} type="button" disabled={state.asking} onClick={() => run(() => send(text))} className={`${quiet} px-3 py-1 text-[12px] disabled:opacity-50`}>
              {label}
            </button>
          ))}
        </p>
      )}
      {!off && (
        <form onSubmit={ask} className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-start">
          <label htmlFor={`${name}-input`} className="sr-only">
            Describe the change
          </label>
          <textarea
            id={`${name}-input`}
            rows={1}
            maxLength={500}
            value={instruction}
            onChange={(event) => setInstruction(event.target.value)}
            onKeyDown={(event) => event.key === 'Enter' && !event.shiftKey && ask(event)}
            placeholder={placeholder}
            className={`${input} field-sizing-content max-h-32 min-h-[38px] resize-none`}
          />
          <button disabled={!instruction.trim() || state.asking || ai === false} className={`${primary} flex-none whitespace-nowrap disabled:opacity-50`}>
            {state.asking ? 'Asking…' : 'Propose edit'}
          </button>
        </form>
      )}
      {ai === false && !off && <NoAi />}
      <div>
        {state.failed && (
          <div role="alert" className="mt-3 rounded-xl bg-amber-50 px-3.5 py-3 text-[12.5px] text-amber-900 ring-1 ring-amber-200">
            <p className="font-semibold">
              {state.failed.allowed === false
                ? 'AI edits need a provider you allow to receive your résumé.'
                : state.failed.provider
                  ? 'The AI provider couldn’t answer.'
                  : (state.failed.reason ?? 'The edit request failed. Try again.')}
            </p>
            {state.failed.provider && (
              <p className="mt-0.5">
                {state.failed.allowed === false
                  ? 'In Settings, set Claude API or Codex CLI to Allowed under “Send your data”. The fit read can stay off. Only your instruction and the résumé lines, without your name or links, are sent. '
                  : `${state.failed.reason} Check the provider in Settings. `}
                The editor below works without it.{' '}
                <a href="#settings" className="font-semibold underline underline-offset-2">
                  Open Settings
                </a>
              </p>
            )}
            {state.failed.instead && (
              <button onClick={() => run(state.failed.instead)} className="mt-2 rounded-full bg-white px-3 py-1 font-semibold ring-1 ring-amber-200 hover:bg-amber-100">
                Show lines to cut
              </button>
            )}
          </div>
        )}
        {proposal && (
          <div className="mt-4 border-t border-line pt-3">
            <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
              <p role="status" className={heading}>
                {proposal.changes.length === 0 ? 'No changes proposed' : count(proposal.changes.length, 'proposed change')}
              </p>
              {open.length > 0 && (
                <span className="flex gap-1.5">
                  <button onClick={() => settle(open, 'rejected')} className={`${quiet} px-3 py-1 text-[12px]`}>
                    Reject all
                  </button>
                  {ready.length > 0 && (
                    <button onClick={() => settle(ready, 'accepted')} className={`${primary} px-3 py-1 text-[12px]`}>
                      Accept {ready.length === open.length ? 'all' : `${ready.length} that pass`}
                    </button>
                  )}
                </span>
              )}
            </div>
            {proposal.result && (accepted || (passing.length > 0 && passing.every((change) => change.state === 'open'))) && <Result result={proposal.result} accepted={accepted} />}
            {proposal.more && (
              <button onClick={() => run(proposal.more.send, proposal.more.instead)} disabled={state.asking} className={`${primary} mt-2 px-3 py-1 text-[12px]`}>
                {proposal.more.label}
              </button>
            )}
            {proposal.note && <p className="mt-1.5 text-[12.5px] text-muted">{proposal.note}</p>}
            <ul className="divide-y divide-line">
              {proposal.changes.map((change) => (
                <Change
                  key={change.id}
                  change={change}
                  doc={doc}
                  onAccept={() => settle([change], 'accepted')}
                  onReject={() => settle([change], 'rejected')}
                />
              ))}
            </ul>
          </div>
        )}
      </div>
    </section>
  )
}

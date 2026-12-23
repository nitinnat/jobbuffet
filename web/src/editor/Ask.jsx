import { useState } from 'react'
import { post, useAi } from '../api'
import { input, primary, quiet } from '../Modal'
import { describe, diff, keyAt, plain, read } from './doc'
import { Issues } from './Field'
import { NoAi } from '../ui'

const heading = 'text-[11px] font-medium tracking-[0.1em] text-muted uppercase'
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

function Change({ change, current, onAccept, onReject }) {
  const runs = diff(plain(change.before), plain(change.after))
  const stale = change.state === 'open' && current !== change.before
  const blocked = change.issues.length > 0 || stale
  return (
    <li className={`py-3.5 ${change.state === 'open' ? '' : 'opacity-60'}`}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <p className="min-w-0 flex-1 truncate text-[12px] font-semibold">{change.label}</p>
        {change.state === 'open' ? (
          <span className="flex gap-1.5">
            <button onClick={onReject} className={`${quiet} px-3 py-1 text-[12px]`} aria-label={`Reject change to ${change.label}`}>
              Reject
            </button>
            <button
              onClick={onAccept}
              disabled={blocked}
              aria-label={`Accept change to ${change.label}`}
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
        <p className="rounded-xl bg-page px-3 py-2">
          <span className="mb-0.5 block text-[10.5px] font-medium tracking-[0.08em] text-muted uppercase">Now</span>
          <Runs runs={runs} hide="+" />
        </p>
        <p className="rounded-xl bg-page px-3 py-2 ring-1 ring-lime/50">
          <span className="mb-0.5 block text-[10.5px] font-medium tracking-[0.08em] text-muted uppercase">Proposed</span>
          <Runs runs={runs} hide="-" />
        </p>
      </div>
      {change.state === 'open' && (
        <Issues issues={stale ? ['This line was edited after the proposal, so it can’t be applied'] : change.issues} />
      )}
    </li>
  )
}

export default function Ask({
  doc,
  onApply,
  name = 'ask',
  title = 'Ask for an edit',
  placeholder = 'Shorten the second bullet, or lead the summary with your current role',
  send = (instruction) => post('/document/edit', { document: doc, instruction }),
  className = 'rounded-[20px] bg-white p-[18px] shadow-card sm:p-[22px]',
  children,
}) {
  const [instruction, setInstruction] = useState('')
  const [state, setState] = useState({})
  const ai = useAi()
  const { proposal } = state

  function ask(event) {
    event.preventDefault()
    if (!instruction.trim() || state.asking) return
    const snapshot = doc
    setState({ asking: true })
    send(instruction).then(
      (found) =>
        setState({
          proposal: {
            note: found.note,
            changes: found.changes.map((change) => {
              const key = keyAt(change.line, snapshot)
              return { ...change, key, label: describe(key, snapshot), state: 'open' }
            }),
          },
        }),
      (error) => setState({ failed: { ...error.body, provider: error.status === 503 } }),
    )
  }

  function settle(targets, outcome) {
    for (const change of targets) if (outcome === 'accepted') onApply(change.key, change.after)
    setState({
      proposal: { ...proposal, changes: proposal.changes.map((change) => (targets.includes(change) ? { ...change, state: outcome } : change)) },
    })
  }

  const ready = proposal?.changes.filter((change) => change.state === 'open' && !change.issues.length && read(doc, change.key) === change.before) ?? []
  const open = proposal?.changes.filter((change) => change.state === 'open') ?? []

  return (
    <section aria-labelledby={`${name}-title`} className={className}>
      <div className="flex items-baseline justify-between gap-3">
        <h2 id={`${name}-title`} className="text-[15px] font-semibold tracking-[-0.01em]">
          {title}
        </h2>
        <span className="hidden text-[12px] text-muted sm:inline">Nothing changes until you accept it</span>
      </div>
      {children}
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
      {ai === false && <NoAi />}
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
          </div>
        )}
        {proposal && (
          <div className="mt-4 border-t border-line pt-3">
            <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
              <p role="status" className={heading}>
                {proposal.changes.length === 0 ? 'No changes proposed' : `${proposal.changes.length} proposed ${proposal.changes.length === 1 ? 'change' : 'changes'}`}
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
            {proposal.note && <p className="mt-1.5 text-[12.5px] text-muted">{proposal.note}</p>}
            <ul className="divide-y divide-line">
              {proposal.changes.map((change) => (
                <Change
                  key={change.key}
                  change={change}
                  current={read(doc, change.key)}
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

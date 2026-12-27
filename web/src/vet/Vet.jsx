import mascot from '../brand/mascot.svg'
import { useEffect, useState } from 'react'
import { get, post, useResource, useSponsored } from '../api'
import { input, Notice, quiet } from '../Modal'
import { short } from '../stages'
import { Card, Failure } from '../ui'
import Dossier from './Dossier'
import { home } from './match'
import { status } from './charts'
import { useCommands } from '../voice/commands'
import { button } from '../ui/bento'

const dots = { green: [status.good[0], 'Looks genuine'], amber: [status.warning[0], 'Check before replying'], red: [status.critical[0], 'Red flags'] }
const opened = () => location.hash.split(/[/?]/)[1] ?? ''
const asked = () => new URLSearchParams(location.hash.split('?')[1] ?? '').get('company')
const titled = (name) => name[0].toUpperCase() + name.slice(1)

function History({ history, current }) {
  if (!history.length) return <p className="mt-2 text-[12px] text-muted">Nothing vetted yet.</p>
  return (
    <ul className="mt-2 flex flex-col">
      {history.map((row) => {
        const [color, level] = dots[row.level] ?? ['#c9cdd4', 'Not enough to check']
        return (
          <li key={row.key}>
            <a
              href={`#vet/${row.key}`}
              aria-current={row.key === current ? 'page' : undefined}
              className={`flex min-h-10 items-center gap-2.5 rounded-xl px-2.5 py-2 transition-colors hover:bg-page ${row.key === current ? 'bg-page' : ''}`}
            >
              <i className="size-2 flex-none rounded-full" style={{ background: color }} title={`Trust: ${level}`} />
              <span className="sr-only">Trust: {level}. </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate font-medium">{titled(row.name || row.domain || row.key)}</span>
                {row.domain && row.domain !== row.name && <span className="block truncate text-[11px] text-muted">{row.domain}</span>}
              </span>
              <span className="text-[11px] text-muted tabular-nums">{row.status === 'running' ? 'building…' : short(row.started)}</span>
            </a>
          </li>
        )
      })}
    </ul>
  )
}

export function Choices({ name, candidates, resolver, note, busy, onPick, onCancel }) {
  return (
    <Card>
      <h1 className="text-[18px] font-semibold tracking-[-0.01em]">Which {name}?</h1>
      <p className="mt-1 text-[12px] text-muted">
        {candidates.length > 1 ? 'More than one company goes by this name.' : 'One company found, not with certainty.'} Pick the one that contacted
        you, or paste its website instead.
      </p>
      <p className="mt-1 text-[11px] text-muted">
        Found by {resolver}, each site checked live.{note && ` ${note}`}
      </p>
      <ul className="mt-3 grid grid-cols-[minmax(0,1fr)] gap-2 sm:grid-cols-2">
        {candidates.map((row) => (
          <li key={row.domain}>
            <button
              type="button"
              disabled={busy}
              onClick={() => onPick(row.domain)}
              className="flex h-full w-full items-start gap-3 rounded-xl border border-line px-3 py-3 text-left transition-colors hover:border-ink disabled:opacity-40"
            >
              {row.icon ? (
                <img src={row.icon} alt="" className="size-8 flex-none rounded-lg object-contain" />
              ) : (
                <span className="grid size-8 flex-none place-items-center rounded-lg bg-page font-semibold" aria-hidden="true">
                  {row.domain[0].toUpperCase()}
                </span>
              )}
              <span className="min-w-0 flex-1">
                <span className="block font-semibold">{row.domain}</span>
                {row.label && <span className="block truncate text-[12px]">{row.label}{row.hq && ` · ${row.hq}`}</span>}
                {row.description && <span className="mt-0.5 line-clamp-2 block text-[12px] text-muted">{row.description}</span>}
                {row.sender && (
                  <span className="mt-1 inline-block rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-800 ring-1 ring-emerald-200">
                    Matches the sender’s address
                  </span>
                )}
                <span className="mt-1 block text-[11px] text-muted">
                  From {row.sources.join(', ')}
                  {row.confidence && ` · ${row.confidence} confidence`}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      <button type="button" onClick={onCancel} className={`${quiet} mt-3`}>
        Cancel
      </button>
    </Card>
  )
}

export default function Vet() {
  const sponsored = useSponsored()
  const [key, setKey] = useState(opened)
  const [error, setError] = useState(null)
  const [sending, setSending] = useState(false)
  const [text, setText] = useState('')
  const [choices, setChoices] = useState(null)
  const [another, setAnother] = useState(false)
  const list = useResource('/vet')
  useEffect(() => {
    const sync = () => {
      const company = asked()
      if (company) {
        history.replaceState(null, '', '#vet')
        start({ text: company })
      }
      setKey(opened())
      setChoices(null)
      setAnother(false)
    }
    sync()
    addEventListener('hashchange', sync)
    return () => removeEventListener('hashchange', sync)
  }, [])

  function start(body) {
    setSending(true)
    setError(null)
    post('/vet', body)
      .then(
        (found) => {
          if (found.candidates) return setChoices({ ...found, text: body.text })
          setChoices(null)
          // a company in the app keeps its dossier as its page's Background
          list.reload()
          return Promise.all([get('/vet'), get('/companies')]).then(
            ([vet, companies]) => (location.hash = home(vet.history.find((row) => row.key === found.key) ?? { key: found.key }, companies)),
            () => (location.hash = `#vet/${found.key}`),
          )
        },
        (failure) => setError(failure.body?.error ?? 'Couldn’t start. Try again.'),
      )
      .finally(() => setSending(false))
  }

  useCommands({ 'company.vet': ({ company }) => start({ text: company.name }) }, {})

  const compact = Boolean(key) && !another

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
      <div className="flex flex-col gap-4 lg:sticky lg:top-4">
        {compact && (
          <Card className="flex items-center justify-between gap-3 !py-3 lg:hidden">
            <h1 className="text-[15px] font-semibold">Vet a company</h1>
            <button type="button" onClick={() => setAnother(true)} className={quiet}>
              Vet another
            </button>
          </Card>
        )}
        <Card className={compact ? 'max-lg:hidden' : ''}>
          <h1 className="text-[18px] font-semibold tracking-[-0.01em]">Vet a company</h1>
          <form
            onSubmit={(event) => {
              event.preventDefault()
              if (text.trim() && !sending) start({ text: text.trim() })
            }}
          >
            <textarea
              autoFocus={!key && matchMedia('(pointer: fine)').matches}
              rows={2}
              value={text}
              onChange={(event) => setText(event.target.value)}
              onKeyDown={(event) => {
                if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
                event.preventDefault()
                event.currentTarget.form.requestSubmit()
              }}
              aria-label="Company name, website, recruiter’s email or message"
              placeholder="Company name, website, recruiter’s email or message"
              className={`${input} mt-3 max-h-[40vh] resize-none [field-sizing:content]`}
            />
            <button disabled={sending || !text.trim()} className={`${button('primary')} mt-2 w-full disabled:opacity-40`}>
              {sending ? 'Searching the web…' : 'Check'}
            </button>
          </form>
          {error && (
            <div className="mt-2">
              <Notice>{error}</Notice>
            </div>
          )}
        </Card>
        <Card className={key ? 'max-lg:hidden' : ''}>
          <h2 className="text-[14px] font-semibold">Vetted companies</h2>
          {list.error ? <Failure what="history" retry={list.retry} /> : list.data && <History history={list.data.history} current={key} />}
        </Card>
      </div>
      {choices ? (
        <Choices
          name={choices.name}
          candidates={choices.candidates}
          resolver={choices.resolver}
          note={choices.note}
          busy={sending}
          onPick={(domain) => start({ text: choices.text, domain })}
          onCancel={() => setChoices(null)}
        />
      ) : key ? (
        <Dossier key={key} id={key} onChange={list.reload} />
      ) : (
        <Card className="flex min-h-64 flex-col justify-center text-center">
          <img src={mascot} alt="" className="mx-auto mb-3 w-36" />
          <p className="text-[15px] font-semibold">Check a company in about half a minute</p>
          <p className="mx-auto mt-1 max-w-[56ch] text-muted">
            Trust checks, funding, press{sponsored && ', H-1B filings'} and who you know there.
          </p>
        </Card>
      )}
      {key && list.data?.history.length > 0 && (
        <Card className="lg:hidden">
          <h2 className="text-[14px] font-semibold">History</h2>
          <History history={list.data.history} current={key} />
        </Card>
      )}
    </div>
  )
}

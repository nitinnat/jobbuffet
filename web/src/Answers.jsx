import { useEffect, useRef, useState } from 'react'
import Info from './Info'
import { post } from './api'
import { Notice, input, primary, quiet } from './Modal'
import { Gate, heading } from './ui'

const count = (text) => text.trim().split(/\s+/).filter(Boolean).length

async function writeClipboard(text) {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    return false
  }
}

export function Copy({ text, label, idle = 'Copy', className = '' }) {
  const [status, setStatus] = useState(null)
  const hidden = useRef(null)

  function flash(next) {
    setStatus(next)
    setTimeout(() => setStatus(null), 2000)
  }

  async function copy() {
    if (await writeClipboard(text)) return flash('copied')
    hidden.current.select()
    flash(document.execCommand('copy') ? 'copied' : 'manual')
  }

  return (
    <>
      <button onClick={copy} disabled={!text.trim()} aria-label={`${idle} ${label}`} className={`${quiet} flex-none py-1.5 text-[12.5px] disabled:opacity-50 ${className}`}>
        {status === 'copied' ? 'Copied' : status === 'manual' ? 'Press ⌘C to copy' : idle}
      </button>
      <textarea ref={hidden} readOnly tabIndex={-1} aria-hidden value={text} className="pointer-events-none fixed top-0 left-0 h-px w-px opacity-0" />
      <span role="status" className="sr-only">
        {status === 'copied' && `${label} copied to the clipboard`}
      </span>
    </>
  )
}

function Answer({ id, item, locked, onChange }) {
  const area = useRef(null)
  const [checked, setChecked] = useState({ text: item.text, gate: item.gate })
  const [unsaved, setUnsaved] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const edited = item.text !== checked.text
  useEffect(() => {
    if (!edited) return
    setUnsaved(false)
    const timer = setTimeout(
      () =>
        post('/answers/edit', { id, kind: item.kind, text: item.text }).then(
          (saved) => {
            setChecked({ text: item.text, gate: saved.gate })
            onChange({ edited: saved.edited })
          },
          (error) => setUnsaved(error.body?.error === 'demo' ? 'demo' : 'failed'),
        ),
      400,
    )
    return () => clearTimeout(timer)
  }, [item.text, edited, attempt])
  const words = count(item.text)

  return (
    <li className="rounded-[16px] bg-white p-4 shadow-card">
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={`answer-${item.kind}`} className="text-[13.5px] font-semibold">
          {item.question}
        </label>
        {item.edited && item.draft && (
          <button onClick={() => onChange({ text: item.draft })} className="text-[12px] font-medium whitespace-nowrap text-muted underline decoration-pill underline-offset-2 hover:text-ink">
            Back to the draft
          </button>
        )}
      </div>
      <textarea
        id={`answer-${item.kind}`}
        ref={area}
        value={item.text}
        readOnly={locked}
        placeholder={item.hint}
        onChange={(event) => onChange({ text: event.target.value })}
        className={`${input} mt-2.5 min-h-[104px] resize-y leading-[1.55] [field-sizing:content]`}
      />
      {checked.gate && !edited && !checked.gate.passed && (
        <ul role="alert" className="mt-2 list-disc space-y-0.5 rounded-xl bg-amber-50 py-2 pr-3 pl-7 text-[12px] text-amber-900 ring-1 ring-amber-200">
          {checked.gate.violations.map((violation) => (
            <li key={violation}>{violation}</li>
          ))}
        </ul>
      )}
      <div className="mt-2.5 flex items-center justify-between gap-3">
        <span className="flex min-w-0 items-center gap-2 text-[12px] text-muted">
          {unsaved === 'demo' ? (
            <span role="alert">Not saved, this is the demo</span>
          ) : unsaved ? (
            <span role="alert" className="font-medium text-amber-800">
              Not saved.{' '}
              <button onClick={() => setAttempt(attempt + 1)} className="underline underline-offset-2">
                Retry
              </button>
            </span>
          ) : edited ? (
            <span>Checking…</span>
          ) : (
            checked.gate && <Gate gate={checked.gate} />
          )}
          <span className={`tabular-nums ${words && (words < item.least || words > item.limit) ? 'font-semibold text-amber-800' : ''}`}>
            {words} words · {item.least}–{item.limit}
          </span>
        </span>
        <Copy text={item.text} label={item.question} />
      </div>
    </li>
  )
}

function Outline({ outline }) {
  return (
    <div className="rounded-[16px] bg-white p-4 shadow-card">
      <h4 className="text-[13.5px] font-semibold">Outline to write from</h4>
      {outline.points.length === 0 && outline.gaps.length === 0 ? (
        <p className="mt-3 rounded-xl bg-page px-3.5 py-3 text-[12.5px] text-muted">No requirement in the stored posting text matches a résumé line. Open the posting and write from it.</p>
      ) : (
        <ol className="mt-3 space-y-3">
          {outline.points.map((point) => (
            <li key={point.requirement} className="text-[12.5px] leading-[1.45]">
              <p className="font-medium">{point.requirement}</p>
              <p className="mt-1 border-l-2 border-lime pl-2.5 text-muted">{point.evidence}</p>
            </li>
          ))}
          {outline.gaps.map((gap) => (
            <li key={gap.requirement} className="text-[12.5px] leading-[1.45]">
              <p className="font-medium">{gap.requirement}</p>
              <p className="mt-1 border-l-2 border-amber-300 pl-2.5 text-amber-900">Not on the résumé: {gap.missing.join(', ')}. Leave it out or answer it honestly.</p>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

// resume names the version shown beside these, which they are checked against
export default function Answers({ id, resume }) {
  const [state, setState] = useState({ loading: true })

  function load(draft) {
    return post('/answers', { id, draft }).then(
      (data) => setState({ data }),
      (error) => setState((previous) => (previous.data ? { ...previous, failed: true } : { error })),
    )
  }
  useEffect(() => {
    setState({ loading: true })
    load(false)
  }, [id])

  const { data } = state
  useEffect(() => {
    if (data) load(false)
  }, [resume])
  const drafting = Boolean(data?.drafting)
  useEffect(() => {
    if (!drafting) return
    const timer = setTimeout(() => load(false), 1500)
    return () => clearTimeout(timer)
  }, [data])
  const drafted = data?.answers.some((item) => item.draft)
  const update = (kind, change) =>
    setState((previous) => ({
      ...previous,
      data: { ...previous.data, answers: previous.data.answers.map((item) => (item.kind === kind ? { ...item, ...change } : item)) },
    }))

  return (
    <section aria-labelledby="answers-title" className="mt-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 id="answers-title" className={heading}>
            Answers
            <Info label="answers">For the form’s free-text questions. Each one is checked for wording, and for claims that neither your résumé nor the posting contains.</Info>
          </h3>
          <p className="mt-1 text-[12px] text-muted" role="status">
            {state.loading
              ? 'Loading…'
              : drafting
                ? 'Drafting from your résumé and this posting…'
                : drafted
                  ? `Drafted by ${data.model}`
                  : ''}
          </p>
        </div>
        {data?.llm && data.posting && (!drafted || data.outdated) && (
          <button onClick={() => load(true)} disabled={drafting} className={`${primary} flex-none disabled:opacity-60`}>
            {drafting ? 'Drafting…' : drafted ? 'Draft again' : 'Draft answers'}
          </button>
        )}
      </div>
      {state.error ? (
        <p role="alert" className="mt-3 text-[12.5px] text-muted">
          Couldn’t load the answers.{' '}
          <button onClick={() => load(false)} className="font-medium text-ink underline underline-offset-2">
            Try again
          </button>
        </p>
      ) : state.loading ? (
        <div aria-busy="true" aria-label="Loading answers" className="mt-3 space-y-3">
          {[0, 1].map((row) => (
            <div key={row} className="skeleton h-40 rounded-[16px]" />
          ))}
        </div>
      ) : (
        <div className="mt-3 space-y-3">
          {!data.posting && (
            <Notice>No posting text is stored for this role, so there is nothing to draft or outline from. Open the posting and write from it.</Notice>
          )}
          {data.posting && !data.llm && !drafted && (
            <Notice>
              AI drafts are off, so nothing is written for you. Write from the outline below, or turn drafts on in{' '}
              <a href="#settings" className="font-semibold underline underline-offset-2">
                Settings
              </a>
              .
            </Notice>
          )}
          {data.error && <Notice>Couldn’t draft: {data.error} Write from the outline below.</Notice>}
          {state.failed && <Notice>Couldn’t reach the server. Try again.</Notice>}
          {data.posting && !drafted && <Outline outline={data.outline} />}
          <ul className="space-y-3">
            {data.answers.map((item) => (
              <Answer key={`${data.master}-${data.at}-${item.kind}`} id={id} item={item} locked={drafting} onChange={(change) => update(item.kind, change)} />
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}

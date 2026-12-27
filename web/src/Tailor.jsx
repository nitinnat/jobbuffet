import { useEffect, useMemo, useState } from 'react'
import AddResume from './AddResume'
import Answers from './Answers'
import FormAnswers from './FormAnswers'
import Copy from './editor/Copy'
import Unpublished from './editor/Unpublished'
import { useUnpublished } from './editor/unpublished'
import { post, useResource } from './api'
import LeftOut from './LeftOut'
import Modal, { Close, Notice, primary, quiet } from './Modal'
import { short, today } from './stages'
import { useLatest } from './Saved'
import { resumeName } from './SentResume'
import { Targets, lengths } from './TargetPicker'
import { Failure, Initial, Pages, Segmented, heading } from './ui'

const arrow = (
  <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M3 1h6v6M9 1 1 9" />
  </svg>
)

const marks = {
  covered: ['bg-ink text-white', 'm5 12.5 4.5 4.5L19 7.5', 'Covered: '],
  partial: ['bg-amber-50 text-amber-700 ring-1 ring-amber-300', 'm5 12.5 4.5 4.5L19 7.5', 'Partly covered: '],
  gap: ['bg-amber-50 text-amber-700 ring-1 ring-amber-300', 'M6 12h12', 'Gap: '],
  unchecked: ['bg-page text-muted ring-1 ring-pill', 'M12 12h.01', 'Not checked: '],
}

function Requirement({ item }) {
  const [tone, path, spoken] = marks[item.status]
  return (
    <li className="flex gap-3 py-2.5">
      <span className={`mt-px flex size-[18px] flex-none items-center justify-center rounded-full ${tone}`}>
        <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d={path} />
        </svg>
      </span>
      <div className="min-w-0 flex-1">
        <p title={item.text} className={`line-clamp-4 text-[13px] leading-[1.4] ${item.status === 'unchecked' ? 'text-muted' : ''}`}>
          <span className="sr-only">{spoken}</span>
          {item.text}
        </p>
        {(item.matched.length > 0 || item.missing.length > 0 || item.note) && (
          <p className="mt-1.5 flex flex-wrap items-center gap-1">
            {item.matched.map((term) => (
              <span key={term} className="rounded-md bg-page px-1.5 py-px text-[11px] font-medium">
                {term}
              </span>
            ))}
            {item.missing.map((term) => (
              <span key={term} className="rounded-md bg-amber-50 px-1.5 py-px text-[11px] font-medium text-amber-900 ring-1 ring-amber-200">
                <span className="sr-only">Not on the résumé: </span>
                {term}
              </span>
            ))}
            {item.note && <span className="text-[11.5px] font-medium text-amber-800">{item.note}</span>}
          </p>
        )}
        {item.evidence && (
          <p title={item.evidence} className="mt-1.5 line-clamp-2 border-l-2 border-line pl-2.5 text-[12px] text-muted">
            {item.evidence}
          </p>
        )}
      </div>
    </li>
  )
}

function Coverage({ coverage, before }) {
  const count = (rows, status = 'covered') => rows.filter((item) => item.status === status).length
  const checked = coverage.items.filter((item) => item.status !== 'unchecked')
  const musts = checked.filter((item) => item.kind === 'required')
  const groups = [
    ['Required', musts, true],
    ['Preferred', checked.filter((item) => item.kind === 'preferred'), true],
    ['Not checked', coverage.items.filter((item) => item.status === 'unchecked')],
  ]

  return (
    <section aria-labelledby="coverage-title">
      <div className="flex items-baseline justify-between gap-3">
        <h3 id="coverage-title" className={heading}>
          Must-haves
        </h3>
        {musts.length > 0 && (
          <span className="text-[12px] text-muted tabular-nums">
            {before && before.after[0] === count(musts) && `${before.before[0]} → `}
            <b className="text-[15px] font-semibold text-ink">{count(musts)}</b> of {musts.length} on the résumé
          </span>
        )}
      </div>
      {musts.length > 0 && (
        <div className="mt-2.5 h-1 rounded-full bg-line">
          <i className="warm-gradient block h-1 rounded-full transition-[width] duration-500 ease-out" style={{ width: `${(100 * count(musts)) / musts.length}%` }} />
        </div>
      )}
      <div className="mt-3 space-y-2">
        {coverage.cut && <Notice>The stored posting text was cut short, so later requirements may be missing. Read the posting before you apply.</Notice>}
        {coverage.items.length === 0 ? (
          <p className="rounded-xl bg-page px-3.5 py-3 text-[12.5px] text-muted">
            {coverage.source === 'absent'
              ? 'No posting text stored for this role. Open the posting to read its requirements.'
              : 'No requirement lines in the stored posting text. Open the posting to read them.'}
          </p>
        ) : (
          <p className="text-[12px] text-muted">
            {coverage.source === 'sentences'
              ? 'No requirements heading in the posting, so these are its sentences that state experience. '
              : musts.length === 0
                ? 'No checkable must-haves were found in the posting text, so there is no score. '
                : ''}
          </p>
        )}
      </div>
      {groups.map(
        ([label, rows, scored]) =>
          rows.length > 0 && (
            <div key={label} className="mt-4">
              <h4 className="flex items-baseline justify-between gap-3 text-[12.5px] font-semibold">
                {label}
                <span className="text-right font-normal text-muted tabular-nums">
                  {scored ? `${count(rows)} of ${rows.length}${count(rows, 'partial') ? `, ${count(rows, 'partial')} partly` : ''}` : `${rows.length} to judge yourself`}
                </span>
              </h4>
              <ul className="mt-1 divide-y divide-line">
                {rows.map((item) => (
                  <Requirement key={item.text} item={item} />
                ))}
              </ul>
            </div>
          ),
      )}
    </section>
  )
}

// inline, it renders as a section of the role's page, which has Save, Record applied and Posting itself
export default function Tailor({ id, job: known, status, onClose, onRecord, onDownload, inline }) {
  // a link here can ask for this role's copy to be opened, to save what was edited
  const unpublished = useUnpublished(id)
  const [editing] = useState(() => Boolean(unpublished) && new URLSearchParams(location.hash.split('?')[1] ?? '').has('edit') && location.hash.startsWith('#role/'))
  // nothing picked here yet shows the target and length last seen for this role
  const [choice, setChoice] = useState({ ...(editing && { target: unpublished }) })
  const [attempt, setAttempt] = useState(0)
  const [state, setState] = useState({ loading: true })
  const [at, setAt] = useState(today)
  const [recording, setRecording] = useState(null)
  const [open, setOpen] = useState(false)
  const [downloaded, setDownloaded] = useState(false)
  // the must-haves covered before and after the last edit of this role's copy
  const [edited, setEdited] = useState(null)

  const last = useLatest()
  const health = useResource('/health')
  const resume = health.data?.resume ?? (health.error ? true : null)
  useEffect(() => {
    if (!resume) return
    let current = true
    setState((previous) => ({ kit: previous.kit, failed: previous.failed, loading: true }))
    last(() => post('/kit', { id, ...choice, preview: true })).then(
      (kit) => current && kit && setState((previous) => ({ kit, failed: previous.failed })),
      (error) => current && setState(error.body?.gate ? { kit: error.body } : { error }),
    )
    return () => (current = false)
  }, [id, choice, attempt, resume])

  const { kit, loading, error } = state
  const missing = resume === false || error?.body?.error === 'no_master'
  const length = choice.length ?? kit?.length ?? 'short'
  const target = 'target' in choice ? choice.target : kit?.chosen ? kit.target : null
  const job = known ?? kit?.job
  const lead = kit?.job?.lead
  const applied = status === 'Applied' || Boolean(lead?.appliedAt)
  const saved = applied || status === 'Saved' || Boolean(lead)
  const file = useMemo(() => {
    if (!kit?.pdf) return null
    const bytes = Uint8Array.from(atob(kit.pdf), (char) => char.charCodeAt(0))
    return URL.createObjectURL(new Blob([bytes], { type: 'application/pdf' }))
  }, [kit?.pdf])
  useEffect(() => () => URL.revokeObjectURL(file), [file])

  const json = useMemo(() => kit?.pdf && URL.createObjectURL(new Blob([JSON.stringify(kit.json, null, 2)], { type: 'application/json' })), [kit])
  useEffect(() => () => URL.revokeObjectURL(json), [json])

  function record(kind) {
    setRecording(kind)
    const shown = file ? { version: kit.version, target: kit.target, length: kit.length } : undefined
    const resume = kind === 'apply' ? (lead?.uploaded && !downloaded ? { kind: 'uploaded' } : shown) : undefined
    Promise.resolve(onRecord(kind, { at: at === today() ? undefined : at, lead, job: kit.job, resume }))
      .then(
        () => setState((previous) => ({ ...previous, failed: null })),
        (failure) =>
          setState((previous) => ({
            ...previous,
            failed: failure.status === 409 ? 'This role changed elsewhere, so nothing was recorded. The panel has reloaded.' : 'Couldn’t record that. Try again.',
          })),
      )
      .then(() => setAttempt((count) => count + 1))
      .finally(() => setRecording(null))
  }

  const panel = (
    <div className={inline ? 'flex flex-col overflow-clip rounded-tile bg-white ring-1 ring-tile-line ring-inset' : 'flex h-dvh flex-col overflow-hidden bg-white sm:h-[calc(100dvh-2rem)] sm:max-h-[900px] sm:rounded-[24px] sm:shadow-deck'}>
      {!inline && (
        <header className="flex items-center gap-3.5 border-b border-line px-4 py-3.5 sm:px-6 sm:py-4">
          {job ? <Initial name={job.company} size={40} radius={12} /> : !error && <div className="skeleton size-10 flex-none rounded-xl" />}
          <div className="min-w-0 flex-1">
            <p className={heading}>Tailor résumé</p>
            {job ? (
              <h2 title={job.title} className="line-clamp-2 text-[15px] leading-tight font-semibold tracking-[-0.01em] sm:line-clamp-1 sm:text-[16px]">
                {job.title}
                <span className="font-normal text-muted"> · {job.company}</span>
              </h2>
            ) : error && !missing ? (
              <h2 className="text-[15px] leading-tight font-semibold sm:text-[16px]">This role couldn’t be loaded</h2>
            ) : (
              <div className="skeleton mt-1 h-5 w-64 max-w-full" />
            )}
          </div>
          {applied && (
            <span className="hidden items-center gap-1.5 rounded-full bg-page px-2.5 py-1 text-[12px] font-medium whitespace-nowrap sm:inline-flex">
              <i className="size-1.5 rounded-full bg-lime" />
              Applied{lead?.appliedAt ? ` ${short(lead.appliedAt)}` : ''}
            </span>
          )}
          <Close onClick={onClose} />
        </header>
      )}

      {missing ? (
        <AddResume onClick={onClose} />
      ) : error ? (
        <div className="flex-1 p-6">
          {error.body?.error ? (
            <div className="flex flex-col items-start gap-3">
              <p role="alert">This résumé can’t be built: {error.body.error}</p>
              <Targets value={target} onChange={(target) => setChoice({ target, length })} />
              {length === 'long' && (
                <button onClick={() => setChoice({ target, length: 'short' })} className={quiet}>
                  Without projects
                </button>
              )}
            </div>
          ) : (
            <Failure what="the tailored résumé" retry={() => setAttempt((count) => count + 1)} />
          )}
        </div>
      ) : (
        <div className={`grid min-h-0 flex-1 lg:grid-cols-[minmax(0,1fr)_minmax(0,460px)] ${inline ? '' : 'overflow-y-auto lg:overflow-hidden'}`}>
          <div className={`bg-page px-4 py-5 sm:px-6 ${inline ? '' : 'lg:overflow-y-auto'}`}>
            <div className="mx-auto flex max-w-[640px] flex-col gap-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-[12px] text-muted" role="status">
                  {loading
                    ? 'Tailoring…'
                    : `${kit.edits.number ? `Your copy for this role (v${kit.edits.number}) of the ${kit.targetName} target` : `${kit.targetName} target`}, from master v${kit.version} · ${kit.pages.length} ${kit.pages.length === 1 ? 'page' : 'pages'}`}
                  {!loading && kit.left?.length > 0 && (
                    <>
                      {' · '}
                      <button type="button" onClick={() => document.getElementById('left-out').scrollIntoView({ behavior: 'smooth', block: 'center' })} className="font-semibold text-amber-800 underline underline-offset-2">
                        {kit.left.length} left out
                      </button>
                    </>
                  )}
                </p>
                {kit?.projects && (
                  <Segmented label="Length" value={length} options={lengths(kit.pages.length - (kit.length === 'long' ? 1 : 0), true)} onChange={(length) => setChoice({ target, length })} />
                )}
              </div>
              <div className={`relative flex flex-col gap-4 ${open ? '' : 'max-lg:max-h-[300px] max-lg:overflow-hidden'}`}>
                <Pages images={kit?.pages} label="Tailored résumé" stale={loading} />
                {!open && <span className="pointer-events-none absolute inset-x-0 bottom-0 h-20 bg-gradient-to-t from-page to-transparent lg:hidden" />}
              </div>
              <button onClick={() => setOpen(!open)} aria-expanded={open} className={`${quiet} self-center bg-white shadow-card lg:hidden`}>
                {open ? 'Show less' : 'Show the full page'}
              </button>
              <FormAnswers id={id} />
              {resume && <Answers id={id} resume={kit && `${kit.version} ${kit.target} ${kit.edits.number}`} />}
            </div>
          </div>

          <div className={`space-y-7 border-line px-4 py-5 sm:px-6 lg:border-l ${inline ? '' : 'lg:overflow-y-auto'}`}>
            <section aria-labelledby="target-title">
              <h3 id="target-title" className={heading}>
                Résumé target
              </h3>
              {kit ? (
                <p className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1">
                  <b className="text-[15px] font-semibold">{kit.targetName}</b>
                  <span className="rounded-full bg-page px-2 py-0.5 text-[11px] font-medium text-muted">
                    {target ? 'Your choice' : kit.targetReason}
                  </span>
                </p>
              ) : (
                <div className="skeleton mt-2 h-6 w-56" />
              )}
              <Targets className="mt-3" value={kit?.target} onChange={(target) => setChoice({ target, length })} />
              {target && (
                <button onClick={() => setChoice({ target: null, length })} className="mt-2.5 text-[12px] font-medium text-muted underline decoration-pill underline-offset-2 hover:text-ink">
                  Back to the suggested target
                </button>
              )}
              {kit &&
                (kit.gate.passed ? (
                  <p className="mt-3 flex items-center gap-2 text-[12px] text-muted">
                    <i className="size-1.5 rounded-full bg-lime" />
                    Passes the checks
                    {kit.gate.suggestions.length > 0 && (
                      <a href={`#resume?edit=${kit.target}&line=${encodeURIComponent(kit.gate.suggestions[0].line)}`} onClick={onClose} className="font-semibold underline underline-offset-2">
                        {kit.gate.suggestions.length} {kit.gate.suggestions.length === 1 ? 'suggestion' : 'suggestions'}
                      </a>
                    )}
                  </p>
                ) : (
                  <div role="alert" className="mt-3 rounded-xl bg-amber-50 px-3.5 py-3 text-[12.5px] text-amber-900 ring-1 ring-amber-200">
                    <p className="font-semibold">This résumé fails the gate, so there is no download. Fix these lines first:</p>
                    <ul className="mt-1.5 list-disc space-y-1 pl-4">
                      {kit.gate.violations.map((violation) => {
                        const line = kit.gate.lines?.find((found) => found.text === violation)?.line
                        return (
                          <li key={violation}>
                            {violation}
                            {line && (
                              <>
                                {' '}
                                <a
                                  href={`#resume?edit=${kit.target}&line=${encodeURIComponent(line)}`}
                                  onClick={onClose}
                                  className="font-semibold whitespace-nowrap underline underline-offset-2"
                                >
                                  Edit this line
                                </a>
                              </>
                            )}
                          </li>
                        )
                      })}
                    </ul>
                    {kit.edits.number > 0 && <p className="mt-2">A line you changed only for this role is fixed with “Edit copy” below.</p>}
                  </div>
                ))}
              {kit && (
                <LeftOut
                  id="left-out"
                  className="mt-3"
                  lines={kit.left}
                  copy={{ target: kit.target, posting: id }}
                  base={kit.edits.number}
                  onSaved={(entry) => (setEdited(entry.coverage), setAttempt((count) => count + 1))}
                />
              )}
              {kit && <Copy id={id} kit={kit} start={editing} company={job.company} onSaved={(coverage) => (setEdited(coverage), setAttempt((count) => count + 1))} />}
            </section>

            {kit ? (
              <Coverage coverage={kit.coverage} before={edited} />
            ) : (
              <div aria-busy="true" aria-label="Checking must-haves">
                <div className="skeleton h-4 w-24" />
                {[0, 1, 2, 3, 4].map((row) => (
                  <div key={row} className="skeleton mt-3 h-12" />
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      <footer className={`flex-wrap items-center gap-2 border-t border-line px-3 py-2.5 max-sm:text-[13px] sm:px-6 sm:py-3.5 ${inline ? 'sticky z-10 bg-white max-sm:bottom-[calc(-1*max(1rem,env(safe-area-inset-bottom)))] max-sm:pb-[max(0.625rem,env(safe-area-inset-bottom))] sm:bottom-0' : ''} ${error || missing || (inline && !file && !applied) ? 'hidden' : 'flex'}`}>
        {file && (
          <a
            href={file}
            download={kit.fileName}
            onClick={() => {
              setDownloaded(true)
              onDownload?.()
            }}
            className={`${primary} flex-1 text-center whitespace-nowrap max-sm:px-3 sm:flex-none`}
          >
            <span className={inline ? '' : 'max-sm:sr-only'}>Download </span>PDF
          </a>
        )}
        {json && (
          <a href={json} download={kit.fileName.replace(/pdf$/, 'json')} aria-label="Download JSON Resume" className={`${quiet} text-center max-sm:px-3`}>
            JSON
          </a>
        )}
        {!inline && job?.url && (
          <a href={job.url} target="_blank" rel="noopener" className={`${quiet} inline-flex items-center justify-center gap-1.5 whitespace-nowrap max-sm:px-3 sm:flex-none`}>
            <span className="sm:hidden">Posting</span>
            <span className="max-sm:hidden">Open posting</span>
            {arrow}
          </a>
        )}
        {!inline && (
          <a href={`#role/${encodeURIComponent(id)}?tab=who`} className={`${quiet} text-center whitespace-nowrap max-sm:px-3 sm:flex-none`}>
            Who to ask
          </a>
        )}
        {state.failed && <span className="text-[12px] text-amber-800" role="alert">{state.failed}</span>}
        {!applied && !inline && <Unpublished id={id} onOpen={onClose} className="w-full" />}
        <div className="flex w-full flex-wrap items-center gap-2 empty:hidden sm:ml-auto sm:w-auto sm:flex-nowrap">
          {applied ? (
            <p className="py-2 text-[12.5px] text-muted">Recorded as applied. Follow-up reminders are on.</p>
          ) : !inline && (
            <>
              {lead?.uploaded && !downloaded && <p className="text-[12px] text-muted">Uploaded: {resumeName(lead.uploaded)}</p>}
              {!saved && (
                <button onClick={() => record('save')} disabled={!kit || Boolean(recording)} className={`${quiet} whitespace-nowrap disabled:opacity-50`}>
                  Save<span className="hidden sm:inline"> for later</span>
                </button>
              )}
              <label className="flex items-center gap-2 text-[12px] font-medium whitespace-nowrap text-muted">
                <span className="max-sm:sr-only">Applied on</span>
                <input
                  type="date"
                  required
                  max={today()}
                  value={at}
                  onChange={(event) => setAt(event.target.value)}
                  className="w-[132px] flex-none rounded-full bg-page px-3 py-2 text-[13px] text-ink shadow-[inset_0_0_0_1px_#0000000f] transition-shadow focus:shadow-[inset_0_0_0_1.5px_#111318] focus:outline-none"
                />
              </label>
              <button
                onClick={() => record('apply')}
                disabled={!kit || !at || Boolean(recording)}
                className={`flex-1 whitespace-nowrap disabled:opacity-50 sm:flex-none ${
                  file && !downloaded
                    ? quiet
                    : 'warm-gradient rounded-full px-5 py-2 font-semibold text-[#2b1d05] shadow-[0_10px_30px_-12px_#f0b03f] transition hover:brightness-110 active:scale-[0.98]'
                }`}
              >
                {recording === 'apply' ? 'Recording…' : 'I applied'}
              </button>
            </>
          )}
        </div>
      </footer>
    </div>
  )
  return inline ? (
    panel
  ) : (
    <Modal
      label={job ? `Tailor résumé for ${job.company}` : 'Tailor résumé'}
      onClose={onClose}
      size="m-0 h-dvh max-h-none w-full max-w-none overflow-visible sm:m-auto sm:h-auto sm:w-[calc(100%-2rem)] sm:max-w-[1180px]"
    >
      {panel}
    </Modal>
  )
}

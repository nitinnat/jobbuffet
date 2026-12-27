import { useEffect, useState } from 'react'
import { get, post, useResource } from './api'
import Modal, { Close, Notice } from './Modal'
import { short } from './stages'
import { Failure, Pages } from './ui'
import { Tile, button } from './ui/bento'

const shown = 6
const count = (number, word) => `${number} ${word}${number === 1 ? '' : 's'}`
const time = (at) => new Date(at).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })

function Preview({ version, address, current, restoring, onRestore, onClose }) {
  const [images, setImages] = useState(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    get(address(version.number)).then((found) => setImages(found.images), () => setFailed(true))
  }, [version.number])
  const label = `Version ${version.number}`
  return (
    <Modal label={`${label} preview`} onClose={onClose} size="m-auto w-[calc(100%-1.5rem)] max-w-[820px] max-h-none overflow-visible">
      <div className="flex max-h-[calc(100dvh-1.5rem)] flex-col overflow-hidden rounded-tile bg-neutral shadow-deck">
        <header className="flex items-center gap-3 border-b border-line px-5 py-3.5">
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-[15px] font-semibold">
              {label} · {version.label}
            </h2>
            <p className="text-[12px] text-muted">
              {short(version.created)}, {time(version.created)}
            </p>
          </div>
          {!current && (
            <button onClick={onRestore} disabled={restoring} className={`${button('primary')} disabled:opacity-50`}>
              {restoring ? 'Restoring…' : 'Restore'}
            </button>
          )}
          <Close onClick={onClose} />
        </header>
        <div className="flex flex-col gap-4 overflow-y-auto bg-page p-4 sm:p-6">
          {failed ? <p className="py-16 text-center text-muted">Couldn’t load this version.</p> : <Pages images={images} label={label} />}
        </div>
      </div>
    </Modal>
  )
}

// restoring an old master can leave targets citing what it no longer says; this shows which before anything changes
function Impact({ version, latest, onRestore, onClose }) {
  const impact = useResource(`/document/impact?version=${version.number}`)
  const failing = impact.data?.filter((target) => target.facts.length) ?? []
  return (
    <Modal label={`Restore version ${version.number}`} onClose={onClose} size="m-auto w-[calc(100%-1.5rem)] max-w-[560px]">
      <div className="flex max-h-[calc(100dvh-1.5rem)] flex-col overflow-hidden rounded-tile bg-neutral shadow-deck">
        <header className="flex items-start gap-3 px-5 pt-5">
          <div className="min-w-0 flex-1">
            <h2 className="text-[16px] font-semibold tracking-[-0.01em]">
              Restore v{version.number} as the master?
            </h2>
            <p className="mt-1 text-[12.5px] text-muted">
              It is saved as v{latest + 1}, “{version.label}”. v{latest} stays in Versions.
            </p>
          </div>
          <Close onClick={onClose} />
        </header>
        <div className="min-h-0 overflow-y-auto px-5 py-4" aria-busy={impact.loading}>
          {impact.loading ? (
            <p className="text-[12.5px] text-muted">Checking the targets against v{version.number}…</p>
          ) : impact.error ? (
            <Failure what="the check of the targets" retry={impact.retry} />
          ) : failing.length === 0 ? (
            <p className="flex items-center gap-2 text-[12.5px]">
              <i className="size-1.5 rounded-full bg-lime" />
              Every target still passes every check with v{version.number}.
            </p>
          ) : (
            <>
              <p role="alert" className="font-semibold text-amber-900">
                {count(failing.length, 'target')} would fail a check and lose {failing.length === 1 ? 'its' : 'their'} downloads: {failing.length === 1 ? 'it cites' : 'they cite'} facts v
                {version.number} doesn’t have.
              </p>
              <ul className="mt-3 space-y-3">
                {failing.map((target) => (
                  <li key={target.key} className="rounded-xl bg-amber-50 px-3.5 py-2.5 text-[12.5px] text-amber-900 ring-1 ring-amber-200">
                    <p className="font-semibold">{target.name}</p>
                    <ul className="mt-1 space-y-1">
                      {Object.entries(Object.fromEntries(target.facts.map((fact) => [fact.where, target.facts.filter((other) => other.where === fact.where)]))).map(
                        ([where, facts]) => (
                          <li key={where}>
                            {where} cites {facts.map((fact) => fact.text.split(' is not')[0]).join(', ')}
                          </li>
                        ),
                      )}
                    </ul>
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-[12.5px] text-muted">
                “Restore and update targets” puts v{version.number}’s own wording into those lines, as a new version of each target’s edits.
              </p>
            </>
          )}
        </div>
        <footer className="flex flex-wrap justify-end gap-2 border-t border-line px-5 py-3.5">
          <button onClick={onClose} className={button('quiet')}>
            Cancel
          </button>
          {failing.length > 0 && (
            <button onClick={() => onRestore(false, failing.length)} className={button('quiet')}>
              Restore anyway
            </button>
          )}
          <button onClick={() => onRestore(failing.length > 0)} disabled={impact.loading} className={`${button('primary')} disabled:opacity-50`}>
            {failing.length > 0 ? 'Restore and update targets' : 'Restore'}
          </button>
        </footer>
      </div>
    </Modal>
  )
}

// copy: a target's or a posting copy's versions of its own edits, as Editor takes it; none for the master
export default function Versions({ stamp, onRestored, copy }) {
  const query = copy && new URLSearchParams(copy).toString()
  const versions = useResource(copy ? `/document/copy?${query}` : '/document')
  const address = (number) => (copy ? `/document/copy?${query}&version=${number}` : `/document?${number}`)
  const [confirming, setConfirming] = useState(false)
  const [all, setAll] = useState(false)
  const [preview, setPreview] = useState(null)
  const [restoring, setRestoring] = useState(null)
  const [asking, setAsking] = useState(null)
  const [notice, setNotice] = useState(null)
  const latest = copy ? versions.data?.number : versions.data?.latest
  const history = versions.data?.history ?? []
  useEffect(() => {
    if (stamp) versions.reload()
  }, [stamp])

  function restore(version, align, failing) {
    setAsking(null)
    setRestoring(version?.number ?? 0)
    setNotice(null)
    post(copy ? '/document/copy' : '/document', { ...copy, base: latest, ...(version ? { restore: version.number } : { reset: true }), ...(align && { align }) })
      .then(
        (saved) => {
          setPreview(null)
          if (!copy)
            return onRestored({
              text: `Restored v${version.number} as v${saved.number}. It is the master now.`,
              detail: align
                ? `${saved.aligned.length ? `Updated ${count(saved.aligned.length, 'target')} to its wording.` : 'No target could be updated automatically.'} Check the targets below.`
                : failing && `${count(failing, 'target')} now ${failing === 1 ? 'fails' : 'fail'} a check and can’t be downloaded. Each one below links to the lines to fix.`,
              warn: !align && Boolean(failing),
            })
          setNotice({
            text: !version
              ? `Saved version ${saved.number} with no edits. It follows the master line for line again.`
              : `Restored version ${version.number} as version ${saved.number}.`,
          })
          onRestored()
        },
        (error) =>
          setNotice({
            error: error.status === 409 ? 'A newer version was saved meanwhile. The list has reloaded, so check it and try again.' : 'Couldn’t restore that version. Try again.',
          }),
      )
      .then(versions.reload)
      .finally(() => setRestoring(null))
  }

  function reset() {
    if (confirming) return restore(null)
    setConfirming(true)
    setTimeout(() => setConfirming(false), 4000)
  }

  // nothing to go back to before the first save
  if (!copy && !versions.loading && !versions.error && !history.length) return null
  return (
    <Tile id="versions" className="mt-4 scroll-mt-4" aria-labelledby="versions-title">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h2 id="versions-title" className="text-title font-black tracking-[-0.02em]">
          Versions
        </h2>
        <p className="mr-auto text-[12px] text-muted sm:mr-0 sm:ml-auto">
          {copy && !versions.loading && !versions.error && !history.length
            ? 'No edits saved yet. This is the generated version.'
            : ''}
        </p>
        {copy && latest > 0 && (
          <button
            onClick={reset}
            disabled={restoring !== null}
            className={`${button(confirming ? 'urgent' : 'quiet')} disabled:opacity-50`}
          >
            {restoring === 0 ? 'Resetting…' : confirming ? 'Reset all edits?' : 'Reset to generated'}
          </button>
        )}
      </div>
      {notice && (
        <div className="mt-3">
          {notice.error ? (
            <Notice>{notice.error}</Notice>
          ) : (
            <p role="status" className="rounded-xl bg-page px-3 py-2 text-[12.5px]">
              {notice.text}
            </p>
          )}
        </div>
      )}
      {versions.loading ? (
        <div aria-busy="true" aria-label="Loading versions" className="mt-3">
          {[...Array(4).keys()].map((row) => (
            <div key={row} className="skeleton mb-2 h-9" />
          ))}
        </div>
      ) : versions.error ? (
        <Failure what="the versions" reason={versions.error.body?.reason} retry={versions.retry} />
      ) : (
        <>
          <ol className="mt-2">
            {(all ? history : history.slice(0, shown)).map((version) => (
              <li key={version.number} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t border-line py-2.5 first:border-t-0">
                <b className="w-9 flex-none font-semibold tabular-nums">v{version.number}</b>
                <span className="min-w-0 flex-1 basis-40 truncate">{version.label}</span>
                <span className="text-[12px] text-muted tabular-nums">
                  {short(version.created)}, {time(version.created)}
                </span>
                <span className="ml-auto flex w-full flex-none justify-end gap-1.5 sm:w-[168px]">
                  <button onClick={() => setPreview(version)} aria-label={`Preview version ${version.number}`} className={button('quiet')}>
                    Preview
                  </button>
                  {version.number === latest ? (
                    <span className="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[12px] font-medium text-muted">
                      <i className="size-1.5 rounded-full bg-lime" />
                      Current
                    </span>
                  ) : (
                    <button
                      onClick={() => (copy ? restore(version) : setAsking(version))}
                      disabled={restoring !== null}
                      aria-label={`Restore version ${version.number}`}
                      className={`${button('quiet')} disabled:opacity-50`}
                    >
                      {restoring === version.number ? 'Restoring…' : 'Restore'}
                    </button>
                  )}
                </span>
              </li>
            ))}
          </ol>
          {history.length > shown && (
            <button onClick={() => setAll(!all)} className="mt-1 text-[12px] font-semibold underline decoration-pill underline-offset-2 hover:decoration-ink">
              {all ? 'Show fewer' : `Show all ${history.length}`}
            </button>
          )}
        </>
      )}
      {asking && <Impact version={asking} latest={latest} onRestore={(align, failing) => restore(asking, align, failing)} onClose={() => setAsking(null)} />}
      {preview && (
        <Preview
          version={preview}
          address={address}
          current={preview.number === latest}
          restoring={restoring === preview.number}
          onRestore={() => (copy ? restore(preview) : setAsking(preview))}
          onClose={() => setPreview(null)}
        />
      )}
    </Tile>
  )
}

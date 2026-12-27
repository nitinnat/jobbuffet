import { useState } from 'react'
import Modal, { Close, quiet } from '../Modal'
import Versions from '../Versions'
import Editor from './Editor'
import { useUnpublished } from './unpublished'

// the tailoring panel's own copy of the résumé for one posting, edited over the target it was made for
export default function Copy({ id, kit, company, onSaved, start = false }) {
  const [open, setOpen] = useState(start)
  const unpublished = useUnpublished(id) === kit.target
  const [stamp, setStamp] = useState(0)
  const { number, conflicts } = kit.edits
  const copy = { target: kit.target, posting: id }
  const saved = (entry) => {
    setStamp((count) => count + 1)
    onSaved(entry?.coverage)
  }
  return (
    <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl bg-page px-3.5 py-3">
      <p className="min-w-0 flex-1 basis-48 text-[12.5px] text-muted">
        {number ? (
          <>
            <b className="font-semibold text-ink">Your edited copy, v{number}.</b> It is what you download and record as sent.
            {conflicts > 0 && <span className="font-medium text-amber-800"> The master changed {conflicts === 1 ? 'a line' : `${conflicts} lines`} you edited.</span>}
          </>
        ) : (
          'Reword, reorder or drop lines for this role only. The target stays as it is.'
        )}
      </p>
      {unpublished && <p role="alert" className="basis-full text-[12.5px] font-medium text-amber-900">Your latest edits aren’t saved, so this résumé is without them.</p>}
      <button onClick={() => setOpen(true)} className={`${quiet} bg-white px-3 py-1.5 text-[12px] shadow-card`}>
        {unpublished ? 'Review and save' : number ? 'Edit copy' : 'Edit for this role'}
      </button>
      {open && (
        <Modal
          label={`Edit the résumé for ${company}`}
          onClose={() => setOpen(false)}
          size="m-0 h-dvh max-h-none w-full max-w-none overflow-visible sm:m-auto sm:h-auto sm:w-[calc(100%-2rem)] sm:max-w-[1280px]"
        >
          <div className="flex h-dvh flex-col overflow-hidden bg-page sm:h-[calc(100dvh-2rem)] sm:rounded-[24px] sm:shadow-deck">
            <header className="flex items-center gap-3 border-b border-line bg-white px-4 py-3.5 sm:px-6">
              <div className="min-w-0 flex-1">
                <p className="text-[11px] font-medium tracking-[0.1em] text-muted uppercase">Copy for this role</p>
                <h2 className="truncate text-[15px] font-semibold tracking-[-0.01em]">
                  {company} · {kit.targetName}
                </h2>
              </div>
              <Close onClick={() => setOpen(false)} />
            </header>
            <div className="flex-1 overflow-y-auto px-3 py-4 [--room:calc(100dvh-6.75rem)] sm:px-6 sm:py-5">
              <Editor copy={copy} stamp={stamp} onPublished={saved} />
              <Versions copy={copy} stamp={stamp} onRestored={saved} />
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}

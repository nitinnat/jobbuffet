import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { kept, post, renew, useAi } from '../api'
import Modal, { Close, Notice, input } from '../Modal'
import Info from '../Info'
import { Failure, Segmented, heading } from '../ui'
import Ask from './Ask'
import { accept, local } from './changes'
import { blank, changes, describe, fresh as newId, heading as called, keyAt, lines, paragraph, plain, read, role, same, set, withIds, write } from './doc'
import { drag } from './drag'
import Field, { Hints, Issues } from './Field'
import { linked, wanted } from './links'
import { Marked, Request, useStudio } from './Studio'
import { addable, form, most, moved, restored, section as made, shifted, siblings, topped, unit } from './structure'
import { button } from '../ui/bento'
import { keepDraft, stored } from './unpublished'

const span = ['', 'one page', 'two pages']
const lengths = [
  [1, '1 page'],
  [2, '2 pages'],
]
const keyed = (rows, doc) => {
  const found = {}
  for (const row of rows) (found[keyAt(row.at, doc)] ??= []).push(row.text)
  return found
}

function groups(blocks) {
  const found = []
  for (const block of blocks) {
    if (block.kind !== 'paragraph' || !found.length) found.push({ head: block.kind === 'paragraph' ? null : block, items: [] })
    if (block.kind === 'paragraph') found.at(-1).items.push(block)
  }
  return found
}
const settling = ({ key, master }) => JSON.stringify([key, master])

function useBoldState() {
  const [state, setState] = useState({ on: false, able: false })
  useEffect(() => {
    const sync = () => {
      const able = Boolean(document.activeElement?.dataset?.bold)
      setState({ able, on: able && document.queryCommandState('bold') })
    }
    document.addEventListener('selectionchange', sync)
    document.addEventListener('focusin', sync)
    return () => {
      document.removeEventListener('selectionchange', sync)
      document.removeEventListener('focusin', sync)
    }
  }, [])
  return state
}

function Handle({ label, onMove, onDrag }) {
  return (
    <button
      type="button"
      aria-label={`Move ${label}`}
      aria-describedby="reorder-help"
      onKeyDown={(event) => {
        const delta = { ArrowUp: -1, ArrowDown: 1 }[event.key]
        if (delta) {
          event.preventDefault()
          onMove(delta)
        }
      }}
      onPointerDown={onDrag}
      className="mt-[3px] flex h-6 w-5 flex-none cursor-grab touch-none items-center justify-center rounded-md text-muted/70 transition select-none hover:bg-page hover:text-ink active:cursor-grabbing sm:pointer-fine:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100 sm:focus-visible:opacity-100"
    >
      <svg width="8" height="14" viewBox="0 0 8 14" fill="currentColor" aria-hidden="true">
        {[2, 7, 12].flatMap((y) => [<circle key={`a${y}`} cx="2" cy={y} r="1.3" />, <circle key={`b${y}`} cx="6" cy={y} r="1.3" />])}
      </svg>
    </button>
  )
}

// confirm: what the second click deletes, for a block of several lines; a single line goes at once and Undo brings it back
function Remove({ label, confirm, onClick }) {
  const [asking, setAsking] = useState(false)
  useEffect(() => {
    if (!asking) return
    const timer = setTimeout(() => setAsking(false), 4000)
    return () => clearTimeout(timer)
  }, [asking])
  if (asking)
    return (
      <button
        type="button"
        autoFocus
        onClick={onClick}
        onBlur={() => setAsking(false)}
        className="flex-none rounded-full bg-rose-50 px-2.5 py-1 text-[12px] font-semibold whitespace-nowrap text-rose-800 ring-1 ring-rose-200 hover:bg-rose-100"
      >
        {confirm}
      </button>
    )
  return (
    <button
      type="button"
      onClick={confirm ? () => setAsking(true) : onClick}
      aria-label={`Delete ${label}`}
      title={`Delete ${label}`}
      className="flex size-8 flex-none items-center justify-center rounded-md text-muted/70 transition hover:bg-rose-50 hover:text-rose-700 sm:mt-[3px] sm:size-6 sm:pointer-fine:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100 sm:focus-visible:opacity-100"
    >
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M4 7h16M10 11v6M14 11v6M5 7l1 12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-12M9 7V4h6v3" />
      </svg>
    </button>
  )
}

const lifted = 'data-dragging:relative data-dragging:z-10 data-dragging:bg-white data-dragging:shadow-[0_12px_30px_-12px_#0a0f1e59,0_0_0_1px_#0000000f]'

function Rows({ doc, group, hint, field, onMove, onDrag, onRemove, onAdd }) {
  return (
    <ol className={group.head ? 'mt-1 space-y-0.5' : 'space-y-0.5'}>
      {group.items.map((block, index) => {
        const label = describe(block.id, doc)
        return (
          <li
            key={block.id}
            data-id={block.id}
            className={`group flex items-start gap-1 rounded-lg transition-shadow sm:-ms-[26px] ${lifted}`}
          >
            <Handle label={label} onMove={(delta) => onMove(block.id, index + delta, 'handle')} onDrag={(event) => onDrag(event, block.id)} />
            {block.bullet && <i aria-hidden="true" className="mt-[9.5px] size-[5px] flex-none rounded-full bg-[#006962]" />}
            <div className="min-w-0 flex-1 ps-1">
              {field(block.id, label, {
                bold: true,
                placeholder: block.bullet ? 'Describe what you did and what changed' : hint,
                onEnter: () => onAdd(block.id),
                onKeyDown: (event) => {
                  const delta = event.altKey && { ArrowUp: -1, ArrowDown: 1 }[event.key]
                  if (delta) {
                    event.preventDefault()
                    onMove(block.id, index + delta, 'field')
                  }
                  if (event.key === 'Backspace' && !event.currentTarget.textContent) {
                    event.preventDefault()
                    onRemove(block.id, group.items[index - 1]?.id)
                  }
                },
              })}
            </div>
            <Remove label={label} onClick={() => onRemove(block.id, group.items[index + 1]?.id ?? group.items[index - 1]?.id)} />
          </li>
        )
      })}
    </ol>
  )
}

function Add({ onClick, className = '', children }) {
  return (
    <button
      onClick={onClick}
      type="button"
      className={`inline-flex flex-none items-center gap-1.5 rounded-full px-2 py-1 text-[12px] font-medium whitespace-nowrap text-muted transition-colors hover:bg-page hover:text-ink ${className}`}
    >
      <svg width="10" height="10" viewBox="0 0 10 10" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
        <path d="M5 1v8M1 5h8" />
      </svg>
      {children}
    </button>
  )
}

// the address behind a contact, typed the way a person writes it
function Link({ id, url, ...props }) {
  const shown = url.replace(/^(?:mailto:|tel:)/, '')
  const [text, setText] = useState(shown)
  useEffect(() => {
    if ((linked(text) || text.trim()) !== url) setText(shown)
  }, [url])
  return (
    <input
      id={id}
      value={text}
      onChange={(event) => {
        setText(event.target.value)
        props.onChange(linked(event.target.value) || event.target.value.trim())
      }}
      onBlur={() => setText(shown)}
      placeholder="Web address, email or phone"
      aria-invalid={props.invalid || undefined}
      aria-describedby={props.describedby}
      className={`${input} mt-1 bg-white`}
    />
  )
}

function AddSection({ kinds, onAdd }) {
  const [open, setOpen] = useState(false)
  return (
    <div role="group" aria-label="Add a section" className="mt-8 flex flex-wrap items-center gap-1.5 border-t border-line pt-3">
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className={button('quiet')}>
        Add section
      </button>
      {open &&
        kinds.map((kind) => (
          <button
            key={kind.name}
            type="button"
            onClick={() => {
              setOpen(false)
              onAdd(kind)
            }}
            className="rounded-full bg-page px-3 py-1.5 text-[12.5px] font-medium hover:bg-pill"
          >
            {kind.name}
          </button>
        ))}
    </div>
  )
}

function Contact({ doc, base, issues, problem, update, onAdd, onRemove }) {
  const [open, setOpen] = useState(null)
  const labels = doc.contact.flatMap((_, index) => issues[`contact.${index}`] ?? [])
  const hints = wanted(doc.contact)
  const small = 'flex size-6 items-center justify-center rounded-md transition'
  const quiet = 'text-muted/50 sm:pointer-fine:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100'
  return (
    <>
      <div className="mt-2 flex flex-wrap items-center gap-x-1 gap-y-1 text-[12.5px] text-muted" role="group" aria-label="Contact">
        {doc.contact.map((item, index) => (
          <span key={index} className="group relative flex max-w-full items-center">
            {index > 0 && <i aria-hidden="true" className="mx-1.5 size-[3px] flex-none rounded-full bg-muted/50" />}
            <Field
              name={`contact.${index}`}
              inline
              label={`Contact ${index + 1}`}
              value={item[0]}
              placeholder={hints[index]}
              onChange={(text) => update(`contact.${index}`, text)}
              onKeyDown={(event) => {
                if (event.key !== 'Backspace' || event.currentTarget.textContent) return
                event.preventDefault()
                onRemove(index)
              }}
              issues={issues[`contact.${index}`]}
              changed={base && !base.contact.some(([label]) => label === item[0])}
              className={item[1] ? 'text-[#006962]' : ''}
            />
            <button
              type="button"
              onClick={() => setOpen(open === index ? null : index)}
              aria-expanded={open === index || Boolean(issues[`contact.${index}.url`])}
              aria-label={`Edit the link for contact ${index + 1}`}
              title={item[1] || 'No link'}
              className={`ml-0.5 ${small} hover:bg-page hover:text-ink ${issues[`contact.${index}.url`] ? 'text-amber-600' : item[1] ? 'text-[#006962]/60' : quiet}`}
            >
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7" />
              </svg>
            </button>
            <button
              type="button"
              onClick={() => {
                setOpen(null)
                onRemove(index)
              }}
              aria-label={`Delete ${plain(item[0]) || `contact ${index + 1}`}`}
              className={`${small} ${quiet} hover:bg-rose-50 hover:text-rose-700 sm:pointer-fine:absolute sm:pointer-fine:-top-3 sm:pointer-fine:right-0 sm:pointer-fine:size-5 sm:pointer-fine:rounded-full sm:pointer-fine:bg-white sm:pointer-fine:shadow-card`}
            >
              <svg width="10" height="10" viewBox="0 0 12 12" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
                <path d="m2 2 8 8m0-8-8 8" />
              </svg>
            </button>
          </span>
        ))}
        {doc.contact.length < 8 && <Add onClick={onAdd}>Add contact</Add>}
      </div>
      <Issues issues={problem ? [...labels, problem] : labels} />
      {doc.contact.map(
        (item, index) =>
          (open === index || issues[`contact.${index}.url`]) && (
            <div key={index} className="mt-2 max-w-[440px] rounded-xl bg-page px-3 py-2.5">
              <label htmlFor={`field-contact.${index}.url`} className="block truncate text-[11.5px] font-medium text-muted">
                Link for “{plain(item[0]) || `contact ${index + 1}`}”
              </label>
              <Link
                id={`field-contact.${index}.url`}
                url={item[1]}
                onChange={(url) => update(`contact.${index}.url`, url)}
                invalid={Boolean(issues[`contact.${index}.url`])}
                describedby={`issues-contact.${index}.url`}
              />
              <Issues id={`issues-contact.${index}.url`} issues={issues[`contact.${index}.url`]} />
            </div>
          ),
      )}
    </>
  )
}

// the second page while nothing is on it, with what the app has that could go there
function Unused({ left, onFill, projects, onRole }) {
  return (
    <div id="unused-page" className="mt-2.5 flex min-h-[150px] flex-col items-center justify-center gap-3 rounded-md border-2 border-dashed border-muted/40 p-4 text-center">
      <p className="font-medium text-muted">Page 2 is empty</p>
      <span className="flex flex-wrap justify-center gap-2">
        {left > 0 && (
          <button type="button" onClick={onFill} className={button('primary')}>
            Add {lines(left)} left out
          </button>
        )}
        {projects && (
          <a href={projects} download className={button('quiet')}>
            Download with projects
          </a>
        )}
        {onRole && (
          <button type="button" onClick={onRole} className={button('quiet')}>
            Add role
          </button>
        )}
      </span>
    </div>
  )
}

function Preview({ check, pages, current, doc, number, studio, ai, editing, className, onApply, onLayout, onFit, unused }) {
  const pane = useRef(null)
  const chosen = useRef(null)
  const room = check?.room
  const allowed = doc.layout?.pages ?? 1
  const empty = check?.images && check.look.pages > check.pages
  // a second page just asked for comes into sight once it is drawn
  useEffect(() => {
    if (!current || chosen.current !== allowed) return
    chosen.current = null
    const second = allowed > 1 && (document.getElementById('unused-page') ?? pane.current.querySelectorAll('img')[1])
    if (second) second.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [current])
  return (
    <section
      id="editor-preview"
      aria-labelledby="preview-title"
      className={`flex flex-col rounded-tile bg-neutral ring-1 ring-tile-line ring-inset p-[18px] sm:p-[22px] lg:sticky lg:top-2 lg:max-h-[calc(var(--room,100dvh)-1rem)] lg:pb-0 ${className}`}
    >
      <div className="flex items-center justify-between gap-3">
        <h2 id="preview-title" className="text-[15px] font-semibold tracking-[-0.01em]">
          Your PDF
        </h2>
        {current || check?.failed ? <Fit check={check} current={current} /> : <span className="py-0.5 text-[11.5px] font-medium text-muted">Updating…</span>}
      </div>
      <div className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <span className="flex items-center gap-2 text-[12px] font-medium text-muted">
          Up to
          <Segmented
            label="Most pages"
            value={allowed}
            options={lengths}
            onChange={(pages) => {
              if (pages === allowed) return
              chosen.current = pages
              onLayout({ pages })
            }}
          />
        </span>
        {current && check.over > 0 && (
          <button type="button" onClick={onFit} className="rounded-full bg-ink px-3 py-1 text-[12px] font-semibold whitespace-nowrap text-white hover:bg-ink/85">
            Fit to {span[allowed]}
          </button>
        )}
        {check?.look?.tight > 0 && (
          <span className="flex items-center text-[12px] text-muted">
            {check.look.text} pt text
            <button type="button" onClick={() => onLayout({ pages: check.look.pages })} aria-label="Reset the layout" className="tap ml-2 font-semibold text-ink underline decoration-pill underline-offset-2">
              Reset
            </button>
            <Info label="the layout">Fitting tightens the spacing, then the margins, then the text: never under 9 pt text or 0.44 in side margins.</Info>
          </span>
        )}
      </div>
      <div ref={pane} tabIndex={0} role="region" aria-label="Pages" className="mt-3 rounded-[14px] lg:min-h-0 lg:overflow-y-auto lg:pb-[22px]">
        <div className="rounded-[14px] bg-page p-3 sm:p-4">
          {check?.problem ? (
            <p className="py-16 text-center text-muted">{check.problem}. Shorten it to see the page.</p>
          ) : check && !check.images ? (
            <p className="py-16 text-center text-muted">
              {check.failed ? 'Couldn’t check this draft, so there is no page to show.' : 'Fix the marked lines to see the page.'}
            </p>
          ) : (
            <>
              <div className="relative">
                <Marked studio={studio} images={check ? check.images : pages} stale={check && !current} tools={ai !== false} editing={editing} pane={pane} />
                {room < 0 && (
                  <div className="pointer-events-none absolute inset-x-0 bottom-0 flex h-[8%] items-end justify-end bg-gradient-to-t from-rose-500/20 to-transparent p-2">
                    <span className="rounded-full bg-rose-600 px-2.5 py-0.5 text-[11px] font-semibold text-white">Page ends here</span>
                  </div>
                )}
              </div>
              {empty && <Unused {...unused} />}
            </>
          )}
        </div>
        {ai !== false && <Request studio={studio} doc={doc} number={number} onApply={onApply} />}
      </div>
    </section>
  )
}

function Fit({ check, current, compact }) {
  if (!check || check.failed || check.room === null || check.room === undefined) return null
  const { over, pages, look } = check
  const used = look.pages > 1 ? `${pages} of ${look.pages} pages` : '1 page'
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11.5px] font-medium whitespace-nowrap ${
        over ? 'bg-rose-50 text-rose-800 ring-1 ring-rose-200' : 'bg-page'
      } ${current ? '' : 'opacity-60'}`}
    >
      <i className={`size-1.5 rounded-full ${over ? 'bg-rose-500' : 'bg-lime'}`} />
      {over ? (
        <>
          {compact && <span className="sm:hidden">+{lines(over)}</span>}
          <span className={compact ? 'max-sm:hidden' : ''}>
            Over {span[look.pages]} by about {lines(over)}
          </span>
        </>
      ) : (
        used
      )}
    </span>
  )
}

// the must-haves a role's own copy covers, before and after an edit
function Covered({ coverage: { before, after, lost, gained } }) {
  return (
    <span className="mt-1 block text-[12.5px]">
      <b className="font-semibold">
        Must-haves covered: {before[0]} of {before[1]} → {after[0]} of {after[1]}
      </b>
      {lost.map((text) => (
        <span key={text} className="block font-medium text-amber-900">
          No longer covered: {text}
        </span>
      ))}
      {gained.map((text) => (
        <span key={text} className="block">
          Now covered: {text}
        </span>
      ))}
    </span>
  )
}

function Conflict({ conflict, onKeep, onTake }) {
  const [text, date] = [conflict.master].flat()
  return (
    <div role="group" aria-label="Conflict with the master" className="mt-1.5 rounded-xl bg-amber-50 px-3 py-2.5 text-[12.5px] text-amber-900 ring-1 ring-amber-200">
      <p className="font-semibold">{conflict.master === null ? 'The master removed this line after you edited it.' : 'The master changed this line after you edited it.'}</p>
      {conflict.master !== null && (
        <p className="mt-1 leading-[1.5]">
          <span className="mr-1.5 text-[10.5px] font-medium tracking-[0.08em] uppercase">Master now</span>
          {plain(text)}
          {date && <span className="text-amber-800/80"> · {date}</span>}
        </p>
      )}
      <span className="mt-2 flex flex-wrap gap-1.5">
        <button type="button" onClick={onKeep} className="rounded-full bg-amber-900 px-3 py-1 text-[12px] font-semibold text-white hover:bg-amber-800">
          Keep mine
        </button>
        <button type="button" onClick={onTake} className="rounded-full bg-white px-3 py-1 text-[12px] font-semibold ring-1 ring-amber-200 hover:bg-amber-100">
          {conflict.master === null ? 'Remove it' : 'Use the master’s'}
        </button>
      </span>
    </div>
  )
}

function Publish({ number, base, doc, kept, copy, name, onClose, onSave }) {
  const [label, setLabel] = useState(() => (!number ? 'First version' : kept && same(base, doc) ? `Kept ${lines(kept)} the master changed` : changes(base, doc)))
  const [state, setState] = useState({})
  function submit(event) {
    event.preventDefault()
    setState({ busy: true })
    onSave(label.trim()).catch((error) => setState({ error }))
  }
  return (
    <Modal label="Save a new version" onClose={onClose}>
      <form onSubmit={submit} className="rounded-tile bg-neutral p-5 shadow-deck">
        <div className="flex items-start gap-3">
          <div className="min-w-0 flex-1">
            <h2 className="text-[16px] font-semibold tracking-[-0.01em]">Save v{number + 1}</h2>
            <p className="mt-1 text-[12.5px] text-muted">
              {copy
                ? `${copy.posting ? 'It becomes the résumé for this role only' : `It becomes the ${name} résumé`}. Lines you did not edit keep following the master${number ? `, and v${number} stays in Versions` : ''}.`
                : `It becomes the master. Targets are rebuilt from it, and v${number} stays in Versions.`}
            </p>
          </div>
          <Close onClick={onClose} />
        </div>
        <label htmlFor="publish-label" className="mt-4 block text-[12px] font-medium">
          What changed
        </label>
        <input
          id="publish-label"
          data-focus
          onFocus={(event) => event.target.select()}
          required
          maxLength={80}
          value={label}
          onChange={(event) => setLabel(event.target.value)}
          placeholder="Shortened the summary"
          className={`${input} mt-1.5`}
        />
        {state.error && (
          <div className="mt-3">
            <Notice>{state.error}</Notice>
          </div>
        )}
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" onClick={onClose} className={button('quiet')}>
            Cancel
          </button>
          <button disabled={!label.trim() || state.busy} className={`${button('primary')} disabled:opacity-50`}>
            {state.busy ? 'Saving…' : 'Save'}
          </button>
        </div>
      </form>
    </Modal>
  )
}

// the pages last drawn of each document, shown when it is opened again until the first check draws them
const drawn = new Map()
const content = (doc) => JSON.stringify(doc, (name, value) => (name === 'id' ? undefined : value))

// copy: { target } for a target, { target, posting } for a posting's copy; none for the master
export default function Editor({ stamp, onPublished, copy, start, goTo, name, projects }) {
  const query = copy && new URLSearchParams(copy).toString()
  const saving = copy ? `${stored}:${query}` : stored
  const [base, setBase] = useState(null)
  const [source, setSource] = useState(null)
  // the conflicts with the master that were chosen on, until the choices are saved or discarded
  const [settled, setSettled] = useState([])
  const [doc, setDoc] = useState(null)
  const [failed, setFailed] = useState(false)
  const [check, setCheck] = useState(null)
  const [pages, setPages] = useState(null)
  const [seen, setSeen] = useState(0)
  const [publishing, setPublishing] = useState(false)
  // the first save of a first résumé, which asks nothing: whether it runs, and what stopped it for which document
  const [first, setFirst] = useState(null)
  const request = useRef({})
  const [notice, setNotice] = useState(null)
  const [said, setSaid] = useState('')
  const [confirming, setConfirming] = useState(false)
  const [round, setRound] = useState(0)
  const [undo, setUndo] = useState(null)
  // the fields an import was unsure of, until the person has been to each
  const [unsure, setUnsure] = useState([])
  // what was read from the file, which Discard goes back to: { doc, unsure, text }
  const [imported, setImported] = useState(null)
  const [view, setView] = useState('edit')
  const focus = useRef(null)
  const root = useRef(null)
  const sequence = useRef(0)
  const shown = useRef(null)
  const latest = useRef({})
  const bold = useBoldState()
  const ai = useAi()
  const studio = useStudio(check?.images && check.doc)
  const [editing, setEditing] = useState(null)

  const [task, setTask] = useState(null)

  function takeBack(entry) {
    entry.run()
    setUndo(entry.under ? { ...entry.under, hidden: true } : null)
    setSaid(`${entry.verb} ${entry.label}, undone.`)
  }
  // accepted changes can be taken back until the next edit, a deletion also after it
  useEffect(() => {
    if (undo?.after && !undo.lasting && undo.after !== doc) setUndo(null)
  }, [doc, undo])
  useEffect(() => {
    if (!undo || undo.hidden || (undo.after && !undo.lasting)) return
    const timer = setTimeout(() => setUndo({ ...undo, hidden: true }), 10000)
    return () => clearTimeout(timer)
  }, [undo])
  useEffect(() => {
    if (!undo) return
    const onKey = (event) => {
      if (!(event.metaKey || event.ctrlKey) || event.shiftKey || event.key.toLowerCase() !== 'z') return
      const typing = event.target.closest?.('input, textarea, [contenteditable]')
      const line = typing?.isContentEditable && root.current.contains(typing)
      // in a line the keys take back what was typed there, if anything was since
      if ((typing || undo.hidden) && !((line || !typing) && undo.after === doc)) return
      event.preventDefault()
      takeBack(undo)
    }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  }, [undo, doc])

  // a gate message links here with the line's key in the master (or its address in this document)
  useEffect(() => {
    if (!goTo || !doc || shown.current === goTo) return
    shown.current = goTo
    const [key, date] = goTo.split(/\.(?=date$)/)
    const id = doc.sections.flatMap((section) => section.blocks).find((block) => block.key === key)?.id
    const element = root.current?.querySelector(`[id="field-${id ? `${id}${date ? '.date' : ''}` : keyAt(goTo, doc)}"]`)
    element?.scrollIntoView({ block: 'center' })
    element?.focus({ preventScroll: true })
  }, [goTo, doc])

  latest.current.doc = doc
  const address = copy ? `/document/copy?${query}` : '/document'
  // follow: only a version newer than the one shown, and only while nothing is typed
  function load(keep, follow) {
    if (!follow) setFailed(false)
    return renew(address).then(
      (found) => {
        if (follow && (found.latest === null || found.number <= base.number || latest.current.doc !== doc)) return
        take(found, keep)
      },
      () => follow || setFailed('error'),
    )
  }
  function take(found, keep) {
    const saved = keep && JSON.parse(localStorage.getItem(saving) ?? 'null')
    if (found.latest === null && !saved && !start) return setFailed('empty')
    const fresh = found.latest === null ? { number: 0, doc: saved?.original ?? blank(name) } : { number: found.number, doc: withIds(found.document) }
    const conflicts = found.conflicts ?? []
    setSource(copy && { name: found.name, generated: found.generated })
    setSettled(saved?.settled ?? [])
    setUndo(null)
    if (saved && saved.base <= fresh.number) {
      // drafts of older versions have sections without ids
      const ids = {}
      const known = (kept) => ({ ...kept, sections: kept.sections.map((section) => ({ ...section, id: section.id ?? (ids[section.title] ??= newId('t')) })) })
      setBase({ number: saved.base, doc: known(saved.original), conflicts })
      setDoc(known(saved.doc))
      setUnsure(saved.unsure ?? [])
      setImported(saved.imported ?? null)
      setNotice({ text: saved.imported ? 'Restored the résumé you added. It is not saved yet.' : saved.base ? `Restored your unsaved edits to v${saved.base}.` : 'Restored your unsaved draft.' })
    } else {
      setNotice(null)
      open({ ...fresh, conflicts }, keep && start?.document)
      const last = drawn.get(saving)
      setPages(last?.content === content(fresh.doc) ? last.images : found.images)
    }
  }
  // a kept copy opens in the first frame, and gives way below if a newer version was saved elsewhere
  useLayoutEffect(() => {
    const found = kept(address)
    if (!found) return void load(true)
    take(found, true)
    renew(address).then(({ number }) => setSeen(number ?? 0), () => {})
  }, [])

  // an imported document is an unsaved draft over the saved version, whose number of pages it keeps
  function open(fresh, file) {
    setBase(fresh)
    if (!file) {
      setImported(null)
      setUnsure([])
      return setDoc(fresh.doc)
    }
    const read = withIds(file, fresh.doc)
    const found = fresh.doc.layout ? set(read, { pages: fresh.doc.layout.pages }) : read
    const unsure = start.check.map((at) => keyAt(at, found))
    setDoc(found)
    setUnsure(unsure)
    setImported({ doc: found, unsure, text: start.text })
  }

  // the edits go over the newest version, so discarding them shows that one
  function keepEdits() {
    renew(address).then(
      (found) => {
        setSource(copy && { name: found.name, generated: found.generated })
        setBase({ number: found.number, doc: withIds(found.document, doc, base.doc), conflicts: found.conflicts ?? [] })
      },
      () => setNotice({ text: 'Couldn’t load the newer version. Try again.', failed: true }),
    )
  }

  const conflicts = (base?.conflicts ?? []).filter((conflict) => !settled.includes(settling(conflict)))
  const dirty = base && doc && (!same(base.doc, doc) || settled.length > 0)
  const reworked = imported && !same(imported.doc, doc)
  useEffect(() => {
    if (!base) return
    keepDraft(saving, dirty && { base: base.number, original: base.doc, doc, unsure, settled, imported })
  }, [doc, base, unsure, settled, imported])

  useEffect(() => {
    if (!doc) return
    const timer = setTimeout(() => {
      const sent = ++sequence.current
      post(copy ? '/document/copy/draft' : '/document/draft', { ...copy, document: doc }).then(
        (found) => {
          if (sent !== sequence.current) return
          if (found.images) drawn.set(saving, { content: content(doc), images: found.images })
          setCheck({ ...found, doc, issues: keyed(found.violations, doc), hints: keyed(found.suggestions, doc) })
        },
        () => sent === sequence.current && setCheck((previous) => ({ ...previous, doc, failed: true, room: null, issues: {}, hints: {} })),
      )
    }, sequence.current ? 400 : 0)
    return () => clearTimeout(timer)
  }, [doc, stamp, round])

  const saved = Math.max(seen, check?.latest ?? 0)
  const newer = base && saved > base.number ? saved : null
  useEffect(() => {
    if (newer) setNotice(null)
    if (newer && !dirty) load(false, true)
  }, [newer, dirty])
  useEffect(() => {
    if (stamp && base && !dirty) load(false, true)
  }, [stamp])

  useEffect(() => {
    const target = focus.current
    if (!target) return
    focus.current = null
    const element = root.current?.querySelector(`[id="${target}"]`)
    element?.focus()
    if (element?.isContentEditable) {
      const range = document.createRange()
      range.selectNodeContents(element)
      range.collapse(false)
      getSelection().removeAllRanges()
      getSelection().addRange(range)
    }
  })

  if (failed === 'empty')
    return (
      <section className="rounded-tile bg-neutral ring-1 ring-tile-line ring-inset px-[22px] py-12 text-center">
        <h2 className="text-[15px] font-semibold">Add your résumé</h2>
        <p className="mx-auto mt-1 max-w-[52ch] text-muted">Tailoring, form answers and the fit read all start from it.</p>
        <a href="#resume?start=add" className={`${button('primary')} mt-5`}>
          Upload or write it
        </a>
      </section>
    )
  if (failed)
    return (
      <section className="rounded-tile bg-neutral ring-1 ring-tile-line ring-inset p-[22px]">
        <Failure what={copy ? 'this résumé' : 'the master résumé'} retry={() => load(true)} />
      </section>
    )
  if (!doc)
    return (
      <div aria-busy="true" aria-label="Loading the editor" className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(340px,480px)]">
        <div className="skeleton h-[640px] rounded-[20px]" />
        <div className="skeleton h-[640px] rounded-[20px]" />
      </div>
    )

  const current = check?.doc === doc && !check.failed
  const unchecked = check?.doc === doc && check.failed
  const issues = current ? check.issues : {}
  const issueCount = Object.values(issues).flat().length
  const hints = current ? check.hints : {}
  const hintCount = Object.values(hints).flat().length
  const over = current && check.over > 0
  const length = span[doc.layout?.pages ?? 1]
  const experience = doc.sections.findIndex((section) => section.title === 'EXPERIENCE')
  const layout = (chosen) => setDoc((previous) => set(previous, chosen))
  function apply(next, label, restore) {
    if (!next) return setUndo({ verb: 'Rejected', label, run: restore })
    setUndo({ verb: 'Accepted', label, after: next, run: () => (setDoc(doc), restore()) })
    setDoc(next)
    setSaid(`Accepted ${label}. Undo or ⌘Z takes it back.`)
  }
  function fill() {
    const found = local(check.left, doc)
    const next = accept(doc, found)
    const label = lines(found.flatMap((change) => change.blocks).length)
    setUndo({ verb: 'Added', label, after: next, run: () => setDoc(doc) })
    setDoc(next)
    setSaid(`Added ${label}. Undo or ⌘Z takes it back.`)
  }
  function dismiss(text, gone = true) {
    post('/document/dismiss', { text, gone }).then(() => setRound((previous) => previous + 1), () => {})
    if (gone) setUndo({ verb: 'Dismissed', label: 'a suggestion', run: () => dismiss(text, false) })
  }
  // the layout first; with a provider on, the lines to cut are its to propose, else the oldest and longest ones
  const fit = (cut) => (current) =>
    post('/document/fit', { document: current }).then((found) => {
      if (!found.result?.over) return found
      if (cut) return { changes: [...found.changes, ...found.cuts], result: found.cut, note: 'These are the oldest and longest lines.' }
      const instruction = `Fit the résumé on ${length} by cutting, merging and shortening lines.`
      return { ...found, more: { label: 'Propose cuts with AI', send: (current) => post('/document/edit', { document: current, instruction }), instead: fit(true) } }
    })
  function startFit() {
    setView('edit')
    setTask(() => fit(ai === false))
    requestAnimationFrame(() => document.getElementById('editor-ask')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }))
  }
  const goToFirst = (found) => {
    setView('edit')
    requestAnimationFrame(() => {
      const element = root.current.querySelector(`[id="field-${Object.keys(found)[0]}"]`)
      element?.scrollIntoView({ block: 'center', behavior: 'smooth' })
      element?.focus({ preventScroll: true })
    })
  }
  const update = (key, text) => setDoc((previous) => write(previous, key, text))
  const blocks = (s, change) => setDoc((previous) => ({ ...previous, sections: previous.sections.map((section, i) => (i === s ? { ...section, blocks: change(section.blocks) } : section)) }))
  const line = (key) => {
    const [id, date] = key.split('.')
    const block = doc.sections.flatMap((section) => section.blocks).find((item) => item.id === id)
    return block ? block.key && `${block.key}${date ? '.date' : ''}` : key
  }
  const generated = (key) => {
    const at = line(key)
    if (!source || !at) return undefined
    if (!at.includes('.')) return source.generated[at]
    const date = at.endsWith('.date')
    const block = source.generated.sections.flatMap((section) => section.blocks).find((item) => item.key === (date ? at.slice(0, -5) : at))
    return block && (date ? block.date : block.text)
  }
  const left = unsure.filter((key) => read(doc, key) !== undefined)
  const conflictAt = (key) => conflicts.find((conflict) => conflict.key === line(key))
  function settle(conflict, take) {
    const id = doc.sections.flatMap((section) => section.blocks).find((block) => block.key === conflict.key)?.id
    if (take && conflict.master === null) blocks(doc.sections.findIndex((section) => section.blocks.some((block) => block.id === id)), (list) => list.filter((block) => block.id !== id))
    else if (take) {
      const [text, date] = [conflict.master].flat()
      setDoc((previous) => (id ? write(write(previous, id, text), `${id}.date`, date) : write(previous, conflict.key, text)))
    }
    setSettled([...settled, settling(conflict)])
  }
  const field = (key, label, options = {}) => {
    const original = generated(key)
    const conflict = conflictAt(key)
    return (
      <>
        <Field
          name={key}
          label={label}
          value={read(doc, key)}
          onChange={(text) => update(key, text)}
          issues={issues[key]}
          hints={hints[key]}
          changed={base.number > 0 && read(base.doc, key) !== read(doc, key)}
          marked={studio.targets.includes(key)}
          unsure={left.includes(key)}
          onSeen={() => setUnsure((previous) => previous.filter((other) => other !== key))}
          {...options}
        />
        <Issues id={`issues-${key}`} issues={issues[key]} />
        <Hints id={`hints-${key}`} hints={hints[key]} onDismiss={dismiss} />
        {conflict ? (
          <Conflict conflict={conflict} onKeep={() => settle(conflict, false)} onTake={() => settle(conflict, true)} />
        ) : (
          original !== undefined &&
          original !== read(doc, key) && (
            <p className="mt-0.5 flex items-center gap-1.5 text-[11.5px] text-muted">
              <i className="size-1.5 rounded-full bg-[#006962]/60" />
              Edited for this {copy.posting ? 'role' : 'target'}
              <button
                type="button"
                onClick={() => update(key, original)}
                aria-label={`Reset ${label} to the generated text`}
                className="font-semibold text-ink underline decoration-pill underline-offset-2 hover:decoration-ink"
              >
                Reset
              </button>
            </p>
          )
        )}
      </>
    )
  }
  const blocker = conflicts.length
    ? `Choose a version for ${conflicts.length} ${conflicts.length === 1 ? 'line' : 'lines'} the master changed`
    : !dirty
    ? 'No changes yet'
    : unchecked
      ? 'The draft could not be checked'
      : !current
      ? 'Checking the draft…'
      : issueCount
        ? `Fix ${issueCount} ${issueCount === 1 ? 'problem' : 'problems'} to save`
        : check.problem
          ? check.problem
          : check.over > 0
            ? `Fit it on ${length} to save`
            : null

  const partOf = (id) => root.current.querySelector(`[data-id="${id}"]`)
  const again = (id) => requestAnimationFrame(() => partOf(id)?.querySelector('button')?.focus())
  const named = (id) => {
    const block = doc.sections.flatMap((section) => section.blocks).find((item) => item.id === id)
    return (block.kind !== 'paragraph' && plain(block.text)) || describe(id, doc)
  }

  function move(s, id, to, where) {
    const { blocks: old } = doc.sections[s]
    const next = shifted(old, id, to)
    if (next === old) return
    blocks(s, () => next)
    setSaid(`${named(id)} moved to position ${to + 1} of ${siblings(old, id).length}.`)
    if (where === 'field') focus.current = `field-${id}`
    else again(id)
  }
  function moveSection(s, to) {
    if (to < 0 || to >= doc.sections.length) return
    setDoc({ ...doc, sections: moved(doc.sections, s, to) })
    setSaid(`${called(doc.sections[s])} moved to position ${to + 1} of ${doc.sections.length}.`)
    again(doc.sections[s].id)
  }

  function dragBlock(s, event, id) {
    const { blocks: all } = doc.sections[s]
    const row = siblings(all, id)
    const parts = row.map((block) => (block.kind === 'paragraph' ? [block] : unit(all, block.id).filter((item) => item.kind !== 'paragraph')).map((item) => partOf(item.id)))
    drag(event, parts, row.findIndex((block) => block.id === id), (to) => latest.current.move(s, id, to))
  }
  const dragSection = (s, event) =>
    drag(event, doc.sections.map((section) => [partOf(section.id)]), s, (to) => latest.current.moveSection(s, to))
  // a drop comes after renders the drag began before
  Object.assign(latest.current, { move, moveSection })

  function add(s, after, bullet) {
    const block = paragraph(bullet)
    blocks(s, (list) => {
      const index = list.findIndex((item) => item.id === after)
      return [...list.slice(0, index + 1), block, ...list.slice(index + 1)]
    })
    focus.current = `field-${block.id}`
  }

  function addRole(s, bullet) {
    const head = role()
    blocks(s, (list) => topped(list, [head, ...(bullet ? [paragraph(true)] : [])]))
    focus.current = `field-${head.id}`
  }

  function addSection(kind) {
    const added = made(kind, doc)
    setDoc({ ...doc, sections: [...doc.sections, added] })
    focus.current = `field-${kind.title ? added.blocks[0].id : added.id}`
  }

  function addContact() {
    setDoc({ ...doc, contact: [...doc.contact, ['', '']] })
    focus.current = `field-contact.${doc.contact.length}`
  }

  // back: how what was deleted returns to a document that was edited since
  function erase(next, label, back, line) {
    const run = () => {
      setDoc((now) => (now === next ? doc : back(now)))
      if (line) focus.current = `field-${line}`
    }
    setUndo({ verb: 'Deleted', label, after: next, lasting: true, under: undo?.lasting ? undo : null, run })
    setDoc(next)
    setSaid(`${label} deleted. Undo or ⌘Z brings it back.`)
  }

  function removeBlocks(s, gone, label) {
    const { id, blocks: was } = doc.sections[s]
    const within = (from, change) => ({ ...from, sections: from.sections.map((section) => (section.id === id ? { ...section, blocks: change(section.blocks) } : section)) })
    erase(within(doc, (list) => list.filter((block) => !gone.includes(block))), label, (now) => within(now, (list) => restored(list, was, gone)), gone[0].id)
  }

  function removeGroup(s, group) {
    removeBlocks(s, [group.head, ...group.items], `${plain(group.head.text) || 'Entry'}${group.items.length ? ` and ${lines(group.items.length)}` : ''}`)
  }

  function remove(s, id, next) {
    removeBlocks(s, doc.sections[s].blocks.filter((block) => block.id === id), named(id))
    focus.current = next ? `field-${next}` : null
  }

  function removeSection(section) {
    erase({ ...doc, sections: doc.sections.filter((other) => other !== section) }, called(section) || 'Section', (now) => ({ ...now, sections: restored(now.sections, doc.sections, [section]) }))
  }

  function removeContact(index) {
    const item = doc.contact[index]
    const next = { ...doc, contact: doc.contact.toSpliced(index, 1) }
    if (item[0]) erase(next, plain(item[0]), (now) => ({ ...now, contact: now.contact.toSpliced(index, 0, item) }))
    else setDoc(next)
    focus.current = `field-contact.${Math.max(index - 1, 0)}`
  }

  function discard() {
    if (!confirming) {
      setConfirming(true)
      setTimeout(() => setConfirming(false), 4000)
      return
    }
    setConfirming(false)
    setSettled([])
    setUndo(null)
    setNotice(null)
    if (reworked) {
      setDoc(imported.doc)
      return setUnsure(imported.unsure)
    }
    setDoc(base.doc)
    if (!imported) return
    setImported(null)
    setUnsure([])
    if (!base.number) setFailed('empty')
  }

  // the same document sent again has the same id, so a lost answer never makes a second version
  function save(label) {
    if (request.current.doc !== doc) request.current = { doc, id: Date.now().toString(36) + Math.random().toString(36).slice(2) }
    return post(copy ? '/document/copy' : '/document', { ...copy, base: base.number, label, document: doc, requestId: request.current.id }).then(published, (error) =>
      error.status === 409 ? stale() : Promise.reject(error.body?.violations?.join(' ') ?? 'Couldn’t save. Fix what is flagged and try again.'),
    )
  }
  function saveFirst() {
    setFirst({ busy: true })
    save('First version').then(() => setFirst(null), (error) => setFirst({ error, doc }))
  }

  function published(saved) {
    keepDraft(saving, null)
    setPublishing(false)
    setImported(null)
    setBase({ number: saved.number, doc, conflicts: [] })
    setSettled([])
    setNotice({
      text: copy
        ? `Saved v${saved.number}, “${saved.label}”. ${copy.posting ? 'This role’s résumé' : `Previews and downloads of ${source.name}`} use${copy.posting ? 's' : ''} it now.`
        : `Saved v${saved.number}, “${saved.label}”. It is the master now.`,
      coverage: saved.coverage,
    })
    onPublished(saved)
  }

  function stale() {
    setPublishing(false)
    setRound(round + 1)
  }

  return (
    <div
      ref={root}
      onFocus={(event) => setEditing(event.target.id.startsWith('field-') ? event.target.id.slice(6).replace(/\.url$/, '') : null)}
      onBlur={() => setEditing(null)}
      className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(340px,480px)]"
    >
      <p id="reorder-help" className="sr-only">
        Press Up or Down to move this line. While typing, Alt with Up or Down moves it too.
      </p>
      <p id="unsure-help" className="sr-only">
        Check this against your file
      </p>
      <p role="status" className="sr-only">
        {said}
      </p>
      <div className="flex min-w-0 flex-col gap-4">
        <div className="sticky top-2 z-20 flex flex-wrap items-center gap-x-2 gap-y-2 rounded-[18px] bg-white/90 px-2.5 py-2 shadow-[0_1px_2px_#0000000a,0_0_0_1px_#0000000a,0_12px_28px_-18px_#0a0f1e40] backdrop-blur sm:gap-x-3 sm:px-4 sm:py-2.5">
          <span className="inline-flex items-center gap-2 rounded-full bg-page px-2.5 py-1 text-[12px] font-semibold whitespace-nowrap tabular-nums">
            {(copy || base.number > 0) && <span className="max-w-[24ch] truncate max-sm:sr-only">{copy ? source.name : 'Master'}</span>}
            {base.number ? `v${base.number}` : copy ? 'Generated' : 'New résumé'}
            {dirty && <i aria-label="unsaved changes" className="size-1.5 rounded-full bg-warm" />}
          </span>
          <span className={`flex min-w-0 flex-1 flex-wrap items-center gap-1.5 ${dirty ? 'order-last basis-full' : ''}`} role="status">
            {conflicts.length > 0 && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2 py-0.5 text-[11.5px] font-semibold whitespace-nowrap text-amber-900 ring-1 ring-amber-200">
                <i className="size-1.5 rounded-full bg-amber-500" />
                {conflicts.length} {conflicts.length === 1 ? 'line' : 'lines'} to review
              </span>
            )}
            {left.length > 0 && (
              <button
                onClick={() => {
                  setView('edit')
                  requestAnimationFrame(() => {
                    const element = root.current.querySelector(`[id="field-${left[0]}"]`)
                    element?.scrollIntoView({ block: 'center' })
                    element?.focus({ preventScroll: true })
                  })
                }}
                title="Go to the next one"
                className="inline-flex items-center gap-1.5 rounded-full bg-urgent/20 px-2 py-0.5 text-[11.5px] font-semibold whitespace-nowrap ring-1 ring-urgent hover:bg-urgent/30"
              >
                <i className="size-1.5 rounded-full bg-urgent" />
                {left.length} to check
              </button>
            )}
            {!dirty ? (
              <span className="text-[12px] whitespace-nowrap text-muted max-sm:sr-only">No changes</span>
            ) : unchecked ? (
              <span role="alert" className="inline-flex items-center gap-2 text-[12px] font-medium whitespace-nowrap text-amber-900">
                Couldn’t check this draft
                <button onClick={() => setRound(round + 1)} className="rounded-full bg-amber-50 px-2 py-0.5 font-semibold ring-1 ring-amber-200 hover:bg-amber-100">
                  Retry
                </button>
              </span>
            ) : !current ? (
              <span className="text-[12px] whitespace-nowrap text-muted">Checking…</span>
            ) : issueCount ? (
              <button
                onClick={() => goToFirst(issues)}
                title="Go to the first issue"
                className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2 py-0.5 text-[11.5px] font-semibold whitespace-nowrap text-amber-900 ring-1 ring-amber-200 hover:bg-amber-100"
              >
                <i className="size-1.5 rounded-full bg-amber-500" />
                {issueCount}
                <span>{issueCount === 1 ? 'problem' : 'problems'}</span>
              </button>
            ) : hintCount ? (
              <button
                onClick={() => goToFirst(hints)}
                title="Go to the first suggestion"
                className="inline-flex items-center gap-1.5 rounded-full bg-page px-2 py-0.5 text-[11.5px] font-medium whitespace-nowrap hover:bg-pill"
              >
                <i className="size-1.5 rounded-full bg-muted/50" />
                {hintCount}
                <span>{hintCount === 1 ? 'suggestion' : 'suggestions'}</span>
              </button>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-page px-2 py-0.5 text-[11.5px] font-medium whitespace-nowrap">
                <i className="size-1.5 rounded-full bg-lime" />
                <span>Checks passed</span>
              </span>
            )}
            <span className={over ? 'contents' : 'lg:hidden'}>
              <Fit check={check} current={current} compact />
            </span>
            {over && (
              <button onClick={startFit} className="rounded-full bg-ink px-2.5 py-0.5 text-[11.5px] font-semibold whitespace-nowrap text-white hover:bg-ink/85">
                Fit to {length}
              </button>
            )}
          </span>
          <span className="ml-auto flex items-center gap-1.5">
            {bold.able && (
              <button
                type="button"
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => document.execCommand('bold')}
                aria-pressed={bold.on}
                aria-keyshortcuts="Meta+B Control+B"
                title="Bold (⌘B)"
                className={`flex size-8 items-center justify-center rounded-full text-[14px] font-bold transition-colors ${bold.on ? 'bg-ink text-white' : 'hover:bg-page'}`}
              >
                B<span className="sr-only">old</span>
              </button>
            )}
            <button
              onClick={() => {
                setView(view === 'edit' ? 'preview' : 'edit')
                root.current.scrollIntoView({ behavior: 'smooth' })
              }}
              aria-pressed={view === 'preview'}
              className={`${button('quiet')} lg:hidden`}
            >
              {view === 'edit' ? 'Preview' : 'Edit'}
            </button>
            {dirty && (reworked || !imported || !start) && (
              <button onClick={discard} className={button(confirming ? 'urgent' : 'quiet')}>
                {!confirming ? 'Discard' : reworked ? 'Discard edits?' : imported && base.number ? `Back to v${base.number}?` : 'Discard all?'}
              </button>
            )}
            <button
              // the line keeps the focus, so the page does not move under the tap
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => (copy || base.number ? setPublishing(true) : saveFirst())}
              disabled={Boolean(blocker) || first?.busy}
              title={blocker ?? undefined}
              aria-describedby="publish-blocker"
              className={`${button('primary')} disabled:opacity-40`}
            >
              {first?.busy ? 'Saving…' : 'Save'}
            </button>
            <span id="publish-blocker" className="sr-only">
              {blocker}
            </span>
          </span>
        </div>

        {first?.error && first.doc === doc && <Notice>{first.error}</Notice>}
        {newer && dirty && (
          <div role="alert" className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-[16px] bg-amber-50 px-4 py-3 text-[12.5px] text-amber-900 ring-1 ring-amber-200">
            <p className="min-w-0 flex-1 basis-60">
              <b className="font-semibold">v{newer} was saved after you started editing{base.number > 0 && ` v${base.number}`}.</b> Saving your edits would replace what
              changed in v{newer}.
            </p>
            <span className="flex gap-1.5">
              <button onClick={() => load(false)} className="rounded-full bg-white px-3 py-1.5 font-semibold ring-1 ring-amber-200 hover:bg-amber-100">
                Load v{newer}
              </button>
              <button onClick={keepEdits} className="rounded-full bg-amber-900 px-3 py-1.5 font-semibold text-white hover:bg-amber-800">
                Keep my edits
              </button>
            </span>
          </div>
        )}
        {notice && (
          <p role="status" className="flex items-center gap-2 rounded-tile bg-neutral ring-1 ring-tile-line ring-inset px-4 py-3">
            <i className={`size-1.5 flex-none rounded-full ${notice.failed ? 'bg-amber-500' : 'bg-lime'}`} />
            <span className="flex-1">
              {notice.text}
              {notice.coverage && <Covered coverage={notice.coverage} />}
            </span>
            <button onClick={() => setNotice(null)} className="text-[12px] font-semibold text-muted hover:text-ink">
              Dismiss
            </button>
          </p>
        )}

        <div id="editor-ask" className={`scroll-mt-20 ${view === 'preview' ? 'max-lg:hidden' : ''}`}>
          <Ask
            doc={doc}
            onApply={apply}
            off={ai === false}
            task={task}
            actions={hintCount > 0 ? [[`Fix ${hintCount === 1 ? 'the suggestion' : `${hintCount} suggestions`}`, 'Fix the suggestions shown for these lines.']] : []}
          />
        </div>

        <section
          aria-label={copy ? source.name : 'Master résumé'}
          dir={check?.right ? 'rtl' : undefined}
          className={`${check?.right ? 'text-right' : 'text-left'} rounded-tile bg-neutral ring-1 ring-tile-line ring-inset px-5 pt-6 pb-7 sm:px-10 sm:pt-9 sm:pb-10 ${view === 'preview' ? 'max-lg:hidden' : ''}`}
        >
          <header>
            {copy ? (
              <p title="Name and contact come from the master" className="text-[26px] leading-tight font-semibold tracking-[-0.02em]">
                {plain(doc.name)}
              </p>
            ) : (
              field('name', 'Name', { placeholder: 'Your name', className: 'text-[26px] leading-tight font-semibold tracking-[-0.02em]' })
            )}
            {field('headline', 'Headline', { placeholder: 'Headline: the role you do and your focus', className: 'mt-1 text-[14px] font-semibold text-[#006962]' })}
            {copy ? (
              <p className="mt-2 text-[12.5px] text-muted">
                {doc.contact.map((item) => plain(item[0])).join('  ·  ')}
                <span className="ml-2 rounded-full bg-page px-2 py-0.5 text-[11px] font-medium whitespace-nowrap">From the master</span>
              </p>
            ) : (
              <Contact doc={doc} base={base.number > 0 && base.doc} issues={issues} problem={current ? check.problem : null} update={update} onAdd={addContact} onRemove={removeContact} />
            )}
            <div className="mt-4">{field('summary', 'Summary', { bold: true, placeholder: 'Two or three sentences on what you build and for whom', className: 'text-[13.5px] leading-[1.55]' })}</div>
          </header>

          {doc.sections.map((section, s) => {
            const { entry, bullet = section.blocks.some((block) => block.bullet) || !section.blocks.some((block) => block.kind === 'paragraph'), rows, hint } = form(section)
            const found = groups(section.blocks)
            const headed = section.blocks.some((block) => block.kind !== 'paragraph')
            const kind = entry ?? (headed ? 'entry' : null)
            const count = section.blocks.length
            return (
              <section key={section.id} data-id={section.id} aria-label={called(section)} className={`mt-8 rounded-lg ${lifted}`}>
                <div className="group flex items-end gap-1 sm:-ms-[26px]">
                  {!copy && <Handle label={`the ${called(section).toLowerCase()} section`} onMove={(delta) => moveSection(s, s + delta)} onDrag={(event) => dragSection(s, event)} />}
                  <div className={`flex min-w-0 flex-1 items-end gap-1 border-b border-[#AAC7C6] pb-1 ${copy ? 'sm:ms-[26px]' : 'sm:ms-0.5'}`}>
                    <h3 className={`${heading} min-w-0 flex-1 text-[#006962]!`}>
                      {copy ? called(section) : field(section.id, 'Section name', { upper: true, placeholder: 'Section name' })}
                    </h3>
                    {!copy && kind && (
                      <Add onClick={() => addRole(s, bullet)}>
                        Add {kind}
                        <span className="sr-only"> to {called(section).toLowerCase()}</span>
                      </Add>
                    )}
                    {!copy && (
                      <Remove
                        label={`the ${called(section).toLowerCase()} section`}
                        confirm={count > 0 && `Delete section and ${lines(count)}?`}
                        onClick={() => removeSection(section)}
                      />
                    )}
                  </div>
                </div>
                {found.map((group, g) => {
                  const { head } = group
                  const place = head && siblings(section.blocks, head.id).indexOf(head)
                  const handle = head && (
                    <Handle label={plain(head.text) || `this ${kind}`} onMove={(delta) => move(s, head.id, place + delta, 'handle')} onDrag={(event) => dragBlock(s, event, head.id)} />
                  )
                  return (
                    <div key={head?.id ?? g} data-id={head?.id} className={`mt-3.5 rounded-lg ${lifted}`}>
                      {head?.kind === 'line' && (
                        <div className="group flex items-start gap-1 sm:-ms-[26px]">
                          {handle}
                          <div className="min-w-0 flex-1 ps-1">{field(head.id, describe(head.id, doc), { className: 'text-[15px] font-semibold' })}</div>
                        </div>
                      )}
                      {head?.kind === 'role' && (
                        <div className="group flex items-start gap-1 sm:-ms-[26px]">
                          {handle}
                          <div className="grid min-w-0 flex-1 gap-x-4 ps-1 sm:grid-cols-[minmax(0,1fr)_auto]">
                            <div className="min-w-0">{field(head.id, describe(head.id, doc), { className: 'text-[13.5px] font-semibold', placeholder: hint })}</div>
                            <div className="min-w-0 sm:max-w-[190px]">
                              {field(`${head.id}.date`, describe(`${head.id}.date`, doc), { className: 'text-[12.5px] text-muted tabular-nums sm:text-right', placeholder: 'Dates' })}
                            </div>
                          </div>
                          {!copy && (
                            <Remove
                              label={plain(head.text) || `the ${kind} without a name`}
                              confirm={group.items.length > 0 && `Delete ${kind} and ${lines(group.items.length)}?`}
                              onClick={() => removeGroup(s, group)}
                            />
                          )}
                        </div>
                      )}
                      {group.items.length > 0 && (
                        <Rows
                          doc={doc}
                          group={group}
                          hint={head ? 'Details' : hint}
                          field={field}
                          onMove={(id, to, where) => move(s, id, to, where)}
                          onDrag={(event, id) => dragBlock(s, event, id)}
                          onRemove={(id, next) => remove(s, id, next)}
                          onAdd={(after) => add(s, after, group.items.find((block) => block.id === after).bullet)}
                        />
                      )}
                      {head?.kind === 'role' && (
                        <Add onClick={() => add(s, group.items.at(-1)?.id ?? head.id, bullet)} className="mt-1.5">
                          {bullet ? 'Add bullet' : 'Add line'}
                          <span className="sr-only"> under {plain(head.text)}</span>
                        </Add>
                      )}
                    </div>
                  )
                })}
                {!headed && (count > 0 || rows || !entry || entry === 'entry') && (
                  <Add onClick={() => add(s, section.blocks.at(-1)?.id, section.blocks.at(-1)?.bullet ?? false)} className="mt-1.5">
                    Add row
                  </Add>
                )}
              </section>
            )
          })}
          {!copy && doc.sections.length < most && <AddSection kinds={addable(doc)} onAdd={addSection} />}
        </section>
      </div>
      <Preview
        check={check}
        pages={pages}
        current={current}
        doc={doc}
        number={base.number}
        studio={studio}
        ai={ai}
        className={view === 'edit' ? 'max-lg:hidden' : ''}
        onApply={apply}
        onLayout={layout}
        onFit={startFit}
        editing={editing}
        unused={{
          left: current ? check.left.flatMap((change) => change.blocks).length : 0,
          onFill: fill,
          projects: copy && !copy.posting && same(set(base.doc, {}), set(doc, {})) && projects && `/resume-target/${copy.target}.pdf?length=with-projects`,
          onRole: !copy && experience >= 0 && (() => (setView('edit'), addRole(experience, true))),
        }}
      />
      {undo && !undo.hidden && (
        <div className="pointer-events-none fixed inset-x-0 bottom-5 z-30 flex justify-center px-4">
          <div role="status" className="pointer-events-auto flex max-w-full animate-rise items-center gap-3 rounded-2xl bg-ink py-2 pr-2 pl-5 text-[13.5px] text-white shadow-[0_16px_40px_-12px_#000a]">
            <span className="min-w-0 truncate">
              {undo.verb} <b className="font-semibold">{undo.label}</b>
            </span>
            <button
              onClick={() => takeBack(undo)}
              aria-keyshortcuts="Meta+Z Control+Z"
              className="rounded-lg px-2.5 py-1.5 font-semibold whitespace-nowrap text-[#f6cf85] transition-colors hover:bg-white/10 focus-visible:outline-[#f6cf85]"
            >
              Undo
              <kbd className="ml-2 hidden rounded border border-current px-[5px] py-px font-mono text-[10.5px] opacity-80 sm:pointer-fine:inline">⌘Z</kbd>
            </button>
            <button
              onClick={() => setUndo({ ...undo, hidden: true })}
              aria-label="Dismiss"
              className="flex size-7 flex-none items-center justify-center rounded-lg text-white/70 transition-colors hover:bg-white/10 hover:text-white"
            >
              <svg width="12" height="12" viewBox="0 0 12 12" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
                <path d="m2 2 8 8m0-8-8 8" />
              </svg>
            </button>
          </div>
        </div>
      )}
      {publishing && (
        <Publish number={base.number} base={base.doc} doc={doc} kept={settled.length} copy={copy} name={source?.name} onClose={() => setPublishing(false)} onSave={save} />
      )}
    </div>
  )
}

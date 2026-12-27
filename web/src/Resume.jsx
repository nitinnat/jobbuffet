import { useEffect, useState } from 'react'
import Info from './Info'
import { get, useProfile, useResource } from './api'
import LeftOut from './LeftOut'
import Modal, { Close } from './Modal'
import { short } from './stages'
import Tailor from './Tailor'
import { verbs } from './actions'
import { Failure, Gate, Pages, Segmented } from './ui'
import { BigNumber, Button, Chip, Label, Tile, button } from './ui/bento'
import Versions from './Versions'
import Editor from './editor/Editor'
import { Resume as Import } from './Setup'

const projects = (item) => item?.longPages > item?.pages
const lengths = (item) => [['one-page', item.pages > 1 ? 'Two pages' : 'One page'], ...(projects(item) ? [['with-projects', 'With projects']] : [])]
const query = () => new URLSearchParams(location.hash.split('?')[1] ?? '')
const source = (item, length) => (item.key === 'master' ? '/resume' : `/resume-target/${item.key}.pdf?length=${length}`)
const lineLink = (item, violation) => {
  const found = item.gate.lines?.find((line) => line.text === violation)
  return found && `#resume?edit=${item.key}&line=${encodeURIComponent(found.line)}`
}
const images = (item, length) =>
  item.key === 'master' ? get('/document').then((master) => master.images) : get(`${source(item, length)}&preview=1`)
const pages = (count) => `${count} ${count === 1 ? 'page' : 'pages'}`
const issues = (gate) => `${gate.violations.length} ${gate.violations.length === 1 ? 'problem' : 'problems'} to fix`
// the targets' tiles take the bento colours in turn, as on the phone mockup
const tones = ['progress', 'neutral', 'people', 'interview']
const jump = (id) => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })

function usePages(item, length) {
  const [state, setState] = useState({})
  const blocked = item.key !== 'master' && !item.gate.passed
  useEffect(() => {
    if (blocked) return setState({ failed: true })
    let current = true
    setState((previous) => ({ images: previous.images, loading: true }))
    images(item, length).then(
      (found) => current && setState({ images: found }),
      () => current && setState({ failed: true }),
    )
    return () => (current = false)
  }, [item.key, item.version, item.edits?.number, blocked, length])
  return state
}

function Preview({ item, onClose }) {
  const [length, setLength] = useState('one-page')
  const { images: found, loading, failed } = usePages(item, length)
  return (
    <Modal label={`${item.name} preview`} onClose={onClose} size="m-auto w-[calc(100%-1.5rem)] max-w-[820px] max-h-none overflow-visible">
      <div className="flex max-h-[calc(100dvh-1.5rem)] flex-col overflow-hidden rounded-[24px] bg-white shadow-deck">
        <header className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line px-5 py-3.5">
          <h2 className="min-w-0 flex-1 truncate text-[15px] font-semibold">{item.name}</h2>
          <div className="order-last flex w-full items-center justify-between gap-3 sm:order-none sm:w-auto">
            {lengths(item).length > 1 && <Segmented label="Length" value={length} options={lengths(item)} onChange={setLength} />}
            {item.gate.passed && (
              <a href={source(item, length)} download className={button('primary')}>
                Download
              </a>
            )}
          </div>
          <Close onClick={onClose} />
        </header>
        <div className="flex flex-col gap-4 overflow-y-auto bg-page p-4 sm:p-6">
          {failed ? <p className="py-16 text-center text-muted">No preview until this version’s problems are fixed.</p> : <Pages images={found} label={item.name} stale={loading} />}
        </div>
      </div>
    </Modal>
  )
}


export function Violations({ item, onOpen }) {
  return (
    <ul className="mt-2 list-disc space-y-1 rounded-xl bg-amber-50 py-2.5 pr-3 pl-7 text-[12px] text-amber-900 ring-1 ring-amber-200">
      {item.gate.violations.map((violation) => {
        const link = lineLink(item, violation)
        return (
          <li key={violation}>
            {violation}
            {link && (
              <>
                {' '}
                <a href={link} onClick={onOpen} className="font-semibold whitespace-nowrap underline underline-offset-2">
                  Go to the line
                </a>
              </>
            )}
          </li>
        )
      })}
    </ul>
  )
}

function Item({ item, marked, onPreview, onEdit, onPut }) {
  const { images: found, failed } = usePages(item, 'one-page')
  return (
    <Tile id={`resume-${item.key}`} className={`flex flex-col ${marked ? 'outline-2 outline-offset-2 outline-ink' : ''}`}>
      <button
        onClick={onPreview}
        aria-label={`Preview ${item.name}`}
        className="group relative block h-[230px] overflow-hidden rounded-[12px] bg-page px-7 pt-6 max-sm:hidden"
      >
        {failed ? (
          <span className="flex h-full items-center justify-center pb-6 text-muted">No preview until its problems are fixed</span>
        ) : found ? (
          <img
            src={`data:image/png;base64,${found[0]}`}
            alt=""
            className="w-full rounded-t-[5px] bg-white shadow-[0_0_0_1px_#0000000d,0_14px_30px_-18px_#0a0f1e80] transition-transform duration-300 ease-out group-hover:-translate-y-1.5"
          />
        ) : (
          <span className="block h-full rounded-t-[5px] bg-white p-5 shadow-card">
            <span className="skeleton block h-4 w-2/5" />
            {[90, 100, 80, 95, 70, 100].map((width, row) => (
              <span key={row} className="skeleton mt-3 block h-2" style={{ width: width + '%' }} />
            ))}
          </span>
        )}
        <span className="pointer-events-none absolute inset-x-0 bottom-0 h-14 bg-gradient-to-t from-page to-transparent" />
        <span className="absolute bottom-3 left-1/2 -translate-x-1/2 translate-y-1 rounded-full bg-ink px-3 py-1 text-[11.5px] font-semibold text-white opacity-0 shadow-[0_8px_20px_-8px_#000a] transition group-hover:translate-y-0 group-hover:opacity-100 group-focus-visible:translate-y-0 group-focus-visible:opacity-100">
          Preview
        </span>
      </button>

      <div className="mt-4 flex items-start justify-between gap-3 max-sm:mt-0">
        <h3 className="text-title leading-tight font-black tracking-[-0.02em]">{item.name}</h3>
        <Gate gate={item.gate} />
      </div>
      <p className="mt-1 line-clamp-2 text-[12.5px] text-muted sm:min-h-[36px]">{item.detail}</p>
      {item.edits?.number > 0 && (
        <p className="mt-1 flex items-center gap-1.5 text-[12px] font-medium text-muted">
          <i className="size-1.5 rounded-full bg-[#006962]/60" />
          Edited v{item.edits.number}
          {item.edits.conflicts > 0 && (
            <button onClick={onEdit} className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-900 ring-1 ring-amber-200 hover:bg-amber-100">
              {item.edits.conflicts} to review
            </button>
          )}
        </p>
      )}
      {!item.gate.passed && <Violations item={item} />}
      <LeftOut className="mt-3" lines={item.left} copy={{ target: item.key }} base={item.edits?.number} onSaved={onPut} />
      <div className="mt-auto pt-4 max-sm:pt-3">
        <div className="flex flex-wrap items-center gap-2 border-t border-tile-line pt-3.5 max-sm:pt-3">
          <span className="mr-auto text-[12px] text-muted tabular-nums">
            {[item.pages ? `${pages(item.pages)}${projects(item) ? ` · ${item.longPages} with projects` : ''}` : 'Not rendered', { text: 'same text as the master', lines: 'the master’s lines, reordered' }[item.same]].filter(Boolean).join(' · ')}
          </span>
          <Button variant="quiet" onClick={onPreview} className="sm:hidden">
            Preview
          </Button>
          <Button variant="quiet" onClick={onEdit} aria-label={`Edit ${item.name}`}>
            Edit
          </Button>
        </div>
        {item.gate.passed && (
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <Label as="span" className="mr-auto">
              Download
            </Label>
            {(item.longPages ? lengths(item) : [['one-page', 'PDF']]).map(([length, label]) => (
              <a key={length} href={source(item, length)} download aria-label={`Download ${item.name}, ${label.toLowerCase()}`} className={button('quiet')}>
                {label}
              </a>
            ))}
            <a href={`/resume-target/${item.key}.json`} download aria-label={`Download ${item.name}, JSON Resume`} className={button('quiet')}>
              JSON
            </a>
          </div>
        )}
      </div>
    </Tile>
  )
}

function Heading({ id, title }) {
  return (
    <h2 id={id} className="mb-3 text-heading font-black tracking-[-0.03em]">
      {title}
    </h2>
  )
}

function Overview({ library, editing, onEdit }) {
  const [master, ...targets] = library
  return (
    <div className="mb-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:flex lg:gap-3">
      <Tile tone="decide" className="col-span-2 flex flex-col sm:col-span-3 lg:w-[34%] lg:flex-none">
        <Label as="h2">Master · v{master.version}</Label>
        <p className="mt-2 text-heading leading-tight font-black tracking-[-0.03em]">{!master.gate.passed ? issues(master.gate) : master.gate.suggestions.length ? `${master.gate.suggestions.length} ${master.gate.suggestions.length === 1 ? 'suggestion' : 'suggestions'}` : 'Passes every check ✓'}</p>
        <p className="mt-1 text-[#c8c8c2]">
          Saved {short(master.created)} · {pages(master.pages)}
        </p>
        <div className="mt-auto flex flex-wrap gap-2 pt-4">
          <Button onClick={() => onEdit('master')} aria-pressed={editing === 'master'}>
            Edit
          </Button>
          <Button variant="quiet" onClick={() => jump('versions')}>
            Versions
          </Button>
          {master.gate.passed && (
            <a href="/resume" download={master.fileName} className={button('quiet')}>
              Download
            </a>
          )}
          <a href="/resume.json" download aria-label="Download the master résumé, JSON Resume" className={button('quiet')}>
            JSON
          </a>
        </div>
      </Tile>
      {targets.map((item, index) => {
        const tone = tones[index % tones.length]
        return (
          <Tile
            key={item.key}
            as="button"
            tone={tone}
            onClick={() => onEdit(item.key)}
            aria-pressed={item.key === editing}
            className="flex min-h-[132px] min-w-0 flex-col items-start text-left transition-transform hover:-translate-y-0.5 aria-pressed:outline-3 aria-pressed:outline-offset-2 aria-pressed:outline-ink lg:flex-1"
          >
            <span className="line-clamp-2 w-full leading-tight font-black tracking-[-0.02em]">
              <span className="sr-only">Edit </span>
              {item.name.replace(/ Engineering$/, '')}
            </span>
            <BigNumber value={item.roles.toLocaleString('en-US')} unit="roles" size="sm" className="mt-auto pt-3" />
            <span className="mt-2 flex flex-wrap gap-1">
              {!item.gate.passed && <Chip tone="decide">{issues(item.gate)}</Chip>}
              {item.edits?.number > 0 && <Chip tone={tone === 'people' ? 'inverse' : 'neutral'}>Edited v{item.edits.number}</Chip>}
              {item.edits?.conflicts > 0 && <Chip tone="decide">{item.edits.conflicts} to review</Chip>}
              {item.left?.length > 0 && <Chip tone="decide">{item.left.length} left out</Chip>}
            </span>
          </Tile>
        )
      })}
    </div>
  )
}

function Copies({ library }) {
  const copies = useResource('/document/copies')
  const names = Object.fromEntries((library ?? []).map((item) => [item.key, item.name]))
  if (!copies.data?.length) return null
  return (
    <section aria-labelledby="copies-title" className="mt-8">
      <Heading id="copies-title" title="Copies for roles" />
      <Tile className="py-2 sm:py-2">
        <ul className="divide-y divide-tile-line">
          {copies.data.map((entry) => (
            <li key={entry.posting} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-3">
              <div className="min-w-0 flex-1 basis-56">
                <p className="truncate font-semibold">{entry.company ? `${entry.company} · ${entry.title}` : 'A role no longer in your feed'}</p>
                <p className="text-[12px] text-muted">
                  From the {names[entry.target] ?? entry.target} target · v{entry.number}, {entry.label} · {short(entry.created)}
                </p>
              </div>
              {entry.company && (
                <a href={`#resume?job=${encodeURIComponent(entry.posting)}`} className={button('quiet')}>
                  Open
                </a>
              )}
            </li>
          ))}
        </ul>
      </Tile>
    </section>
  )
}

export default function Resume() {
  const library = useResource('/resume/library')
  const [preview, setPreview] = useState(null)
  const [params, setParams] = useState(query)
  const [notice, setNotice] = useState(null)
  const [stamp, setStamp] = useState(0)
  const changed = () => {
    library.reload()
    setStamp((count) => count + 1)
  }
  const restored = (result) => {
    changed()
    if (!result) return
    setNotice(result)
    scrollTo({ top: 0, behavior: 'smooth' })
  }
  useEffect(() => {
    const sync = () => setParams(query())
    addEventListener('hashchange', sync)
    return () => removeEventListener('hashchange', sync)
  }, [])
  const person = useProfile()?.profile.name ?? ''
  const [added, setAdded] = useState({})
  const adding = params.get('start') === 'add' && library.data?.length === 0
  const job = params.get('job')
  const marked = params.get('target')
  const master = library.data?.[0]
  const targets = library.data?.slice(1)
  const editing = params.get('edit') ?? 'master'
  const copy = editing === 'master' ? undefined : { target: editing }
  const name = library.data?.find((item) => item.key === editing)?.name
  const edit = (key) => {
    location.hash = key === 'master' ? '#resume' : `#resume?edit=${key}`
    jump('editor')
  }
  useEffect(() => {
    if (marked && library.data) document.getElementById(`resume-${marked}`)?.scrollIntoView({ block: 'center' })
  }, [marked, library.data])

  return (
    <>
      <div className="pt-4 pb-4">
        <h1 className="text-[26px] leading-tight font-black tracking-[-0.03em]">
          Résumé
          <Info label="the master and targets">
            Every target is built from the master résumé. Saving the master rebuilds them; lines you edited on a target stay, and one you changed in both is flagged for
            you to choose.
          </Info>
        </h1>
      </div>
      {library.data?.length > 0 && <Overview library={library.data} editing={editing} onEdit={edit} />}
      {notice && (
        <div
          role="status"
          className={`mb-4 flex items-start gap-3 rounded-tile px-4 py-3 ${notice.warn ? 'bg-amber-50 text-amber-900 ring-1 ring-amber-200' : 'bg-neutral ring-1 ring-tile-line'}`}
        >
          <i className={`mt-[7px] size-2 flex-none rounded-full ${notice.warn ? 'bg-amber-500' : 'bg-lime'}`} />
          <div className="min-w-0 flex-1">
            <p className="font-semibold">{notice.text}</p>
            {notice.detail && <p className="mt-0.5 text-[12.5px]">{notice.detail}</p>}
          </div>
          <button onClick={() => setNotice(null)} className="text-[12px] font-semibold opacity-70 hover:opacity-100">
            Dismiss
          </button>
        </div>
      )}
      <div id="editor" className="scroll-mt-4">
        {adding ? (
          <Import
            first
            values={{ name: person, ...added }}
            set={(patch) => setAdded((previous) => ({ ...previous, ...patch }))}
            next={() => {
              location.hash = '#resume'
              changed()
            }}
          />
        ) : (
          <Editor
            key={editing}
            copy={copy}
            stamp={stamp}
            onPublished={changed}
            goTo={params.get('line')}
            projects={projects(library.data?.find((item) => item.key === editing))}
          />
        )}
      </div>
      <Versions key={`versions-${editing}`} copy={copy} stamp={stamp} onRestored={restored} />
      {library.data?.length !== 0 && (
        <div className="mt-8">
          <Heading title="Targets" />
        </div>
      )}
      {library.error ? (
        <Tile>
          <Failure what="the résumé library" reason={library.error.body?.reason} retry={library.retry} />
        </Tile>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3" aria-busy={library.loading}>
          {library.loading
            ? [...Array(5).keys()].map((card) => (
                <Tile key={card}>
                  <div className="skeleton h-[230px] rounded-[12px]" />
                  <div className="skeleton mt-4 h-5 w-3/5" />
                  <div className="skeleton mt-2 h-9" />
                  <div className="skeleton mt-4 h-8" />
                </Tile>
              ))
            : targets.map((item) => (
                <Item key={item.key} item={item} marked={item.key === marked} onPreview={() => setPreview(item)} onEdit={() => edit(item.key)} onPut={changed} />
              ))}
        </div>
      )}
      <Copies key={stamp} library={library.data} />
      {preview && <Preview item={preview} onClose={() => setPreview(null)} />}
      {job && (
        <Tailor
          key={job}
          id={job}
          onClose={() => (location.hash = '#resume')}
          onRecord={(kind, { job: posting, ...options }) =>
            verbs[kind].save(posting, options).then(() => setNotice({ text: `${verbs[kind].text} ${posting.company}. It is in Applications.` }))
          }
        />
      )}
    </>
  )
}

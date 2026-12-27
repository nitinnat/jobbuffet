import { useEffect, useRef, useState } from 'react'
import { get, post } from '../api'
import { short } from '../stages'
import { Pages, Segmented } from '../ui'
import Ask from './Ask'
import { describe, keyAt, summarize } from './doc'
import { button } from '../ui/bento'

const width = 612
const height = 792
const modes = [
  ['text', 'Select text'],
  ['box', 'Draw box'],
]

function address(key, doc) {
  if (!key.startsWith('b')) return key
  const [id, date] = key.split('.')
  for (const [s, section] of doc.sections.entries()) {
    const b = section.blocks.findIndex((block) => block.id === id)
    if (b >= 0) return `${s}.${b}${date ? '.date' : ''}`
  }
}

export function useStudio(shown) {
  const [tool, setTool] = useState('box')
  const [layout, setLayout] = useState(null)
  const [targets, setTargets] = useState([])
  const [drawn, setDrawn] = useState(null)
  const [history, setHistory] = useState([])
  const loadHistory = () => get('/studio/history').then(setHistory, () => {})
  useEffect(() => void loadHistory(), [])
  useEffect(() => {
    if (!shown) return
    let current = true
    post('/studio/layout', { document: shown }).then((found) => current && setLayout({ ...found, doc: shown }), () => current && setLayout(null))
    return () => (current = false)
  }, [shown])

  function clear() {
    setTargets([])
    setDrawn(null)
    getSelection().removeAllRanges()
  }
  function aim(rects) {
    const doc = layout.doc
    post('/studio/target', { document: doc, boxes: rects }).then(
      (found) => {
        setTargets(found.lines.map((at) => keyAt(at, doc)).filter(Boolean))
        setDrawn(null)
      },
      clear,
    )
  }
  return {
    tool,
    layout: layout?.doc === shown ? layout : null,
    // the page as last measured, until the next one is
    last: layout,
    targets,
    drawn,
    history,
    loadHistory,
    setDrawn,
    aim,
    clear,
    choose: (next) => {
      clear()
      setTool(next)
    },
  }
}

// editing: the line being typed in, marked and kept in sight on the page
export function Marked({ studio, images, stale, tools, editing, pane }) {
  const surface = useRef(null)
  const start = useRef(null)
  const { tool, layout, targets, drawn } = studio
  const all = height * (images?.length ?? 1)
  const typed = studio.last?.lines.find((line) => keyAt(line.line, studio.last.doc) === editing)?.box
  useEffect(() => {
    if (!typed || !surface.current) return
    const [page, view] = [surface.current.getBoundingClientRect(), pane.current.getBoundingClientRect()]
    const [top, bottom] = [typed[1], typed[3]].map((y) => page.top + (y * page.height) / all - view.top)
    if (top < 24 || bottom > view.height - 24) pane.current.scrollBy({ top: top - view.height / 3, behavior: 'smooth' })
  }, [editing, typed?.[1], all])
  if (!images) return <Pages label="Draft résumé" />

  function point(x, y) {
    const box = surface.current.getBoundingClientRect()
    const clamp = (value, top) => Math.min(top, Math.max(0, value))
    return [clamp(((x - box.left) * width) / box.width, width), clamp(((y - box.top) * all) / box.height, all)]
  }
  const rect = ([a, b], [c, d]) => [Math.min(a, c), Math.min(b, d), Math.max(a, c), Math.max(b, d)].map(Math.round)

  function down(event) {
    if (tool !== 'box' || !layout) return
    studio.clear()
    start.current = point(event.clientX, event.clientY)
    event.currentTarget.setPointerCapture(event.pointerId)
  }
  function move(event) {
    if (start.current) studio.setDrawn(rect(start.current, point(event.clientX, event.clientY)))
  }
  function up(event) {
    if (start.current) {
      const box = rect(start.current, point(event.clientX, event.clientY))
      start.current = null
      if (box[2] - box[0] < 3 || box[3] - box[1] < 3) return studio.clear()
      studio.setDrawn(box)
      return studio.aim([box])
    }
    const selection = getSelection()
    if (tool !== 'text' || !layout || selection.isCollapsed || !surface.current.contains(selection.anchorNode)) return
    const rects = [...selection.getRangeAt(0).getClientRects()]
      .filter((found) => found.width > 0 && found.height > 0)
      .map((found) => rect(point(found.left, found.top), point(found.right, found.bottom)))
    if (rects.length) studio.aim(rects.slice(0, 200))
  }

  const marked = layout?.lines.filter((line) => targets.includes(keyAt(line.line, layout.doc))) ?? []
  const bottom = Math.max(...marked.map((line) => line.box[3]))
  const left = Math.min(...marked.map((line) => line.box[0]))
  return (
    <>
      {tools && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 max-sm:hidden">
          <Segmented label="Mark the page by" value={tool} options={modes} onChange={studio.choose} />
          {!layout ? (
            <span className="text-[12px] text-muted">Loading the page layout…</span>
          ) : (
            (targets.length > 0 || drawn) && (
              <button onClick={studio.clear} className={button('quiet')}>
                Clear selection
              </button>
            )
          )}
        </div>
      )}
      <div className="relative">
        <Pages images={images} label="Draft résumé" stale={stale} />
        {images.length > 1 && <i aria-hidden="true" className="absolute inset-x-0 top-1/2 h-2.5 -translate-y-1/2 bg-page" />}
        <svg
          ref={surface}
          viewBox={`0 0 ${width} ${all}`}
          aria-hidden="true"
          onPointerDown={down}
          onPointerMove={move}
          onPointerUp={up}
          onPointerCancel={() => {
            start.current = null
            studio.setDrawn(null)
          }}
          className={`absolute inset-0 size-full max-sm:pointer-events-none sm:touch-pan-y ${tool === 'box' ? 'cursor-crosshair select-none' : 'cursor-text'} ${layout && tools ? '' : 'pointer-events-none'}`}
        >
          {typed && (
            <rect
              x={typed[0] - 5}
              y={typed[1] - 1}
              width={typed[2] - typed[0] + 10}
              height={typed[3] - typed[1] + 2}
              rx="3"
              className="fill-[#006962]/10 stroke-[#006962]/50"
              strokeWidth="0.8"
            />
          )}
          {marked.map((line) => (
            <rect
              key={line.line}
              x={line.box[0] - 3}
              y={line.box[1] - 1}
              width={line.box[2] - line.box[0] + 6}
              height={line.box[3] - line.box[1] + 2}
              rx="3"
              className="fill-lime/25 stroke-[#006962]/60"
              strokeWidth="0.8"
            />
          ))}
          {drawn && (
            <rect x={drawn[0]} y={drawn[1]} width={drawn[2] - drawn[0]} height={drawn[3] - drawn[1]} className="fill-ink/5 stroke-ink" strokeWidth="1" strokeDasharray="4 3" />
          )}
          {tool === 'text' &&
            layout?.spans.map((span, index) => (
              <text
                key={index}
                x={span.box[0]}
                y={span.box[3] - span.size * 0.22}
                fontSize={span.size}
                fontWeight={span.bold ? 700 : 400}
                textLength={span.box[2] - span.box[0]}
                lengthAdjust="spacingAndGlyphs"
                className="fill-transparent font-[Helvetica,Arial,sans-serif] selection:fill-transparent selection:bg-[#006962]/25"
              >
                {span.text}
              </text>
            ))}
        </svg>
        {marked.length > 0 && (
          <div
            className="absolute z-10 flex max-w-[90%] items-center gap-2 rounded-full bg-ink py-1 pr-1 pl-3 text-[11.5px] text-white shadow-[0_8px_20px_-8px_#000a]"
            style={{ left: `${(100 * left) / width}%`, top: `calc(${(100 * bottom) / all}% + 6px)` }}
          >
            <span className="min-w-0 truncate">{summarize(targets, layout.doc)}</span>
            <button
              onClick={() => {
                const input = document.getElementById('studio-input')
                input.scrollIntoView({ block: 'center', behavior: 'smooth' })
                input.focus({ preventScroll: true })
              }}
              className="flex-none rounded-full bg-white px-2.5 py-0.5 font-semibold text-ink hover:bg-pill"
            >
              Ask for a change
            </button>
          </div>
        )}
      </div>
    </>
  )
}

function History({ rows }) {
  if (!rows.length) return null
  return (
    <details className="mt-4 border-t border-line pt-3">
      <summary className="cursor-pointer text-[11px] font-medium tracking-[0.1em] text-muted uppercase">Edit history · {rows.length}</summary>
      <ol className="mt-2 divide-y divide-line">
        {rows.map((row) => (
          <li key={row.created} className="py-2.5 text-[12.5px]">
            <p className="flex justify-between gap-3 text-[11.5px] text-muted">
              <span className="truncate">{row.target}</span>
              <span className="flex-none tabular-nums">
                v{row.base} · {short(row.created)}
              </span>
            </p>
            <p className="mt-0.5 font-medium">{row.instruction}</p>
            <p className="mt-0.5 text-muted">
              {row.status === 200 ? `${row.changes.length} proposed ${row.changes.length === 1 ? 'change' : 'changes'}. ` : ''}
              {row.note}
            </p>
          </li>
        ))}
      </ol>
    </details>
  )
}

export function Request({ studio, doc, number, onApply }) {
  const { targets } = studio
  const names = targets.map((key) => describe(key, doc))
  const shown = targets.length ? summarize(targets, doc) : ''
  const send = (instruction) =>
    post('/studio/edit', {
      document: doc,
      instruction,
      lines: targets.map((key) => address(key, doc)).filter(Boolean),
      target: names.join(', ').slice(0, 400),
      base: number,
    }).finally(studio.loadHistory)
  return (
    <>
      <Ask
        name="studio"
        doc={doc}
        onApply={onApply}
        send={send}
        title="Edit on the page"
        placeholder="What should change here?"
        className="mt-4 border-t border-line pt-4"
      >
        <p className="mt-1.5 text-[12.5px] text-muted" role="status">
          {targets.length ? (
            <>
              <span className="font-semibold text-ink">{targets.length === 1 ? 'Changing 1 line' : `Changing ${targets.length} lines`}</span>: {shown}
            </>
          ) : (
            'Whole résumé. Draw a box or select text on the page to aim at lines.'
          )}
        </p>
      </Ask>
      <History rows={studio.history} />
    </>
  )
}

import { fresh, keyAt, read, same, set, write } from './doc.js'

// proposed changes made to the editor's own copy of the document. backend/changes.py makes the same ones to say what the
// result will hold, and tests/fakes/changes.json holds both to the same results
const placing = (change) => change.op === 'move' || change.op === 'add'
const stops = { paragraph: [], role: ['line', 'role'], line: ['line'] }
const heads = { paragraph: ['line', 'role'], role: ['line'], line: [] }

function end(blocks, from, kind) {
  let index = from
  while (stops[kind].length && index < blocks.length && !stops[kind].includes(blocks[index].kind)) index++
  return index
}
const first = (change) => change.blocks?.[0].id ?? change.key
// where what a block heads ends: a role runs to the next role or employer line, an employer line to the next one
export const extent = (blocks, index) => end(blocks, index + 1, blocks[index].kind)

// line addresses become the ids of the document they were proposed for, which survive later edits
export function local(changes, doc) {
  const added = {}
  for (const change of changes) for (const block of change.blocks ?? []) added[block.at] = fresh()
  const key = (at) => added[at] ?? keyAt(at, doc)
  return changes.map((change) => ({
    ...change,
    id: change.op === 'move' ? `move ${key(change.line)}` : key(change.line),
    key: key(change.line),
    lines: change.lines?.map(key),
    blocks: change.blocks?.map(({ at, ...block }) => ({ ...block, id: added[at] })),
    to: change.to && { ...change.to, after: change.to.after.map(key) },
    was: change.op === 'layout' ? doc.layout : (change.lines ?? [change.line]).map((at) => read(doc, key(at))),
    state: 'open',
  }))
}

function located(doc, change) {
  const target = doc.sections.findIndex((section) => section.title === change.to?.section)
  const anchored = target >= 0 && (change.to.top || change.to.after.some((id) => doc.sections[target].blocks.some((block) => block.id === id)))
  return anchored ? target : -1
}

// whether the lines a change is about are still as they were when it was proposed
export function applies(doc, change) {
  if (change.op === 'layout') return same(doc.layout, change.was)
  if (placing(change) && located(doc, change) < 0) return false
  if (change.op === 'add') return change.blocks.every((block) => read(doc, block.id) === undefined)
  if (change.op === 'move') return read(doc, change.key) !== undefined
  return (change.lines ?? [change.key]).every((key, index) => read(doc, key) === change.was[index])
}

function place(doc, change) {
  const target = located(doc, change)
  const from = doc.sections.findIndex((section) => section.blocks.some((block) => block.id === first(change)))
  if (target < 0 || (change.op === 'move' && from < 0)) return doc
  const sections = doc.sections.map((section) => [...section.blocks])
  let moving = change.blocks
  if (from >= 0) {
    const index = sections[from].findIndex((block) => block.id === first(change))
    moving = sections[from].splice(index, extent(sections[from], index) - index)
  }
  if (from !== target && 'bullet' in change) moving = [{ ...moving[0], bullet: change.bullet }, ...moving.slice(1)]
  const blocks = sections[target]
  const anchor = change.to.after.map((id) => blocks.findIndex((block) => block.id === id)).find((index) => index >= 0)
  blocks.splice(anchor === undefined ? 0 : end(blocks, anchor + 1, moving[0].kind), 0, ...moving)
  return { ...doc, sections: doc.sections.map((section, index) => ({ ...section, blocks: sections[index] })) }
}

// chosen: the changes being accepted; done: the ones accepted before, whose moves are made again so that the order comes out
// the same whichever way they were accepted. all: every change, in the order of the proposal
export function accept(doc, chosen, all = chosen, done = []) {
  let next = doc
  const gone = new Set()
  const contacts = []
  for (const change of chosen) {
    if (change.op === 'layout') next = set(next, change.after)
    if (change.op === 'rewrite' || change.op === 'merge') next = write(next, change.key, change.after)
    if (change.op === 'merge') change.lines.filter((key) => key !== change.key).forEach((key) => gone.add(key))
    if (change.op === 'remove') change.key.startsWith('contact.') ? contacts.push(change.key.split('.')[1]) : change.lines.forEach((key) => gone.add(key))
  }
  next = { ...next, sections: next.sections.map((section) => ({ ...section, blocks: section.blocks.filter((block) => !gone.has(block.id)) })) }
  const again = (change) => done.includes(change) && read(next, first(change)) !== undefined
  if (chosen.some(placing)) for (const change of all) if (placing(change) && (chosen.includes(change) || again(change))) next = place(next, change)
  const held = new Set(doc.sections.filter((section) => section.blocks.length).map((section) => section.title))
  return {
    ...next,
    contact: contacts.length ? next.contact.filter((_, index) => !contacts.includes(String(index))) : next.contact,
    sections: next.sections.filter((section) => section.blocks.length || !held.has(section.title)),
  }
}

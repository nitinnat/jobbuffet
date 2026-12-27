const session = Math.random().toString(36).slice(2, 7)
let next = 0
export const fresh = () => `b${session}${++next}`

export const withIds = (doc) => ({
  ...doc,
  sections: doc.sections.map((section) => ({ ...section, blocks: section.blocks.map((block) => ({ ...block, id: fresh() })) })),
})
// a document read from a file, where a line that another document has too keeps its id
export function adopt(doc, other) {
  const free = other.sections.flatMap((section) => section.blocks)
  const id = (block) => {
    const at = free.findIndex((item) => item.kind === block.kind && item.text === block.text && item.date === block.date)
    return at < 0 ? fresh() : free.splice(at, 1)[0].id
  }
  return { ...doc, sections: doc.sections.map((section) => ({ ...section, blocks: section.blocks.map((block) => ({ ...block, id: id(block) })) })) }
}
export const paragraph = (bullet) => ({ kind: 'paragraph', text: '', date: '', bullet, id: fresh() })
export const role = () => ({ kind: 'role', text: '', date: '', bullet: false, id: fresh() })
export const blank = (name = '') => ({
  name,
  headline: '',
  contact: [['', ''], ['', ''], ['', '']],
  summary: '',
  sections: [
    { title: 'EXPERIENCE', blocks: [role(), paragraph(true)] },
    { title: 'TECHNICAL SKILLS', blocks: [paragraph(false)] },
    { title: 'EDUCATION', blocks: [role()] },
  ],
})
// the default layout is no layout at all, as in the documents made before there were any
export function set(doc, { pages = 1, tight = 0 }) {
  const { layout, ...rest } = doc
  return pages === 1 && tight === 0 ? rest : { ...rest, layout: { pages, tight } }
}
export const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)

export const toHtml = (markup) =>
  markup
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/&lt;(\/?b)&gt;/g, '<$1>')

export function toMarkup(node) {
  let out = ''
  for (const child of node.childNodes) {
    if (child.nodeType === Node.TEXT_NODE) out += child.textContent
    else if (child.nodeName === 'BR') out += ' '
    else if (child.nodeName === 'B' || child.nodeName === 'STRONG' || Number(child.style?.fontWeight) >= 600) out += `<b>${toMarkup(child)}</b>`
    else out += toMarkup(child)
  }
  return out
    .replace(/ /g, ' ')
    .replace(/<b>(\s*)<\/b>/g, '$1')
    .replace(/<\/b><b>/g, '')
}

export const lines = (count) => `${count} ${count === 1 ? 'line' : 'lines'}`
export const plain = (markup) => markup.replace(/<\/?b>/g, '')

// a server line address ("0.3", "0.3.date", "contact.1", "summary") as a key on the client's copy that survives reordering
export function keyAt(at, doc) {
  const [s, b, date] = at.split('.')
  if (!/^\d+$/.test(s)) return at
  const id = doc.sections[s]?.blocks[b]?.id
  return id && (date ? `${id}.date` : id)
}

export function read(doc, key) {
  if (key.startsWith('contact.')) return doc.contact[key.split('.')[1]]?.[key.endsWith('.url') ? 1 : 0]
  if (!key.startsWith('b')) return doc[key]
  const [id, date] = key.split('.')
  const block = doc.sections.flatMap((section) => section.blocks).find((item) => item.id === id)
  return block && (date ? block.date : block.text)
}

export function write(doc, key, text) {
  if (key.startsWith('contact.')) {
    const index = Number(key.split('.')[1])
    const url = key.endsWith('.url')
    return { ...doc, contact: doc.contact.map((item, i) => (i === index ? (url ? [item[0], text] : [text, item[1]]) : item)) }
  }
  if (!key.startsWith('b')) return { ...doc, [key]: text }
  const [id, date] = key.split('.')
  return {
    ...doc,
    sections: doc.sections.map((section) => ({
      ...section,
      blocks: section.blocks.map((block) => (block.id === id ? { ...block, [date ? 'date' : 'text']: text } : block)),
    })),
  }
}

export function describe(key, doc) {
  if (key.startsWith('contact.')) return key.endsWith('.url') ? 'Contact link' : 'Contact'
  if (!key.startsWith('b')) return key[0].toUpperCase() + key.slice(1)
  const [id, date] = key.split('.')
  for (const section of doc.sections) {
    const index = section.blocks.findIndex((block) => block.id === id)
    if (index < 0) continue
    const block = section.blocks[index]
    const title = section.title[0] + section.title.slice(1).toLowerCase()
    if (block.kind === 'role') return date ? `Dates · ${plain(block.text)}` : `${title} · title`
    if (block.kind === 'line') return `${title} · employer`
    let start = index
    while (start > 0 && section.blocks[start - 1].kind === 'paragraph') start--
    const head = section.blocks[start - 1]
    const number = index - start + 1
    return block.bullet ? `Bullet ${number}${head ? ` · ${plain(head.text)}` : ''}` : `${title} · row ${number}`
  }
  return 'Line'
}

// word-level diff: [kind, text] runs, kind '=' kept, '-' removed, '+' added
export function diff(before, after) {
  const a = before.split(/(\s+)/)
  const b = after.split(/(\s+)/)
  const table = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0))
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--) table[i][j] = a[i] === b[j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1])
  const runs = []
  const push = (kind, text) => (runs.at(-1)?.[0] === kind ? (runs.at(-1)[1] += text) : runs.push([kind, text]))
  let i = 0
  let j = 0
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) {
      push('=', a[i])
      i++
      j++
    } else if (j < b.length && (i === a.length || table[i][j + 1] >= table[i + 1][j])) push('+', b[j++])
    else push('-', a[i++])
  }
  return runs
}

// lines aimed at on the page, in the words they show: "Senior Engineer, Acme: title, dates, 3 bullets; Summary"
export function summarize(keys, doc) {
  const found = new Map()
  for (const key of keys) {
    let [name, part] = [describe(key, doc), null]
    const [id, date] = key.split('.')
    for (const section of doc.sections) {
      const index = section.blocks.findIndex((block) => block.id === id)
      if (index < 0) continue
      let head = index
      while (head >= 0 && section.blocks[head].kind === 'paragraph') head--
      name = head >= 0 ? plain(section.blocks[head].text) : section.title[0] + section.title.slice(1).toLowerCase()
      part = date ? 'dates' : head < index ? (section.blocks[index].bullet ? 'bullet' : 'row') : section.blocks[index].kind === 'role' ? 'title' : null
    }
    found.set(name, [...(found.get(name) ?? []), part])
  }
  return [...found]
    .map(([name, parts]) => {
      const tally = {}
      for (const part of parts) if (part) tally[part] = (tally[part] ?? 0) + 1
      const counts = Object.entries(tally).map(([part, count]) => (['bullet', 'row'].includes(part) ? `${count} ${part}${count === 1 ? '' : 's'}` : part))
      return counts.length ? `${name}: ${counts.join(', ')}` : name
    })
    .join('; ')
}

// a first label for a save: "Edited summary and 2 lines, removed 1 line"
export function changes(before, after) {
  const old = new Map(before.sections.flatMap((section) => section.blocks).map((block) => [block.id, block]))
  const now = after.sections.flatMap((section) => section.blocks)
  const fields = ['name', 'headline', 'summary'].filter((key) => before[key] !== after[key])
  if (!same(before.contact, after.contact)) fields.push('contact')
  if (!same(before.layout, after.layout)) fields.push('layout')
  const edited = now.filter((block) => old.has(block.id) && (old.get(block.id).text !== block.text || old.get(block.id).date !== block.date)).length
  const added = now.filter((block) => !old.has(block.id)).length
  const removed = old.size - (now.length - added)
  if (edited) fields.push(lines(edited))
  const parts = [fields.length && `edited ${fields.join(', ').replace(/, ([^,]*)$/, ' and $1')}`, added && `added ${lines(added)}`, removed && `removed ${lines(removed)}`].filter(Boolean)
  const label = parts.join(', ') || 'reordered lines'
  return (label[0].toUpperCase() + label.slice(1)).slice(0, 80)
}

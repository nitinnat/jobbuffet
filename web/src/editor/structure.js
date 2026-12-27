import { extent } from './changes.js'
import { fresh, heading, paragraph, role } from './doc.js'

// what the usual sections are made of: `entry` is a line with dates, `bullet` whether the lines under it are bullets, `rows` a list of lines alone
const forms = [
  { title: 'EXPERIENCE', is: /\b(?:EXPERIENCE|EMPLOYMENT|WORK|CAREER)\b/, entry: 'role', bullet: true, hint: 'Title, Company' },
  { title: 'EDUCATION', is: /EDUCATION/, entry: 'school', bullet: false, hint: 'Degree, School' },
  { title: 'TECHNICAL SKILLS', is: /SKILL|TOOLS|TECHNOLOG/, rows: true, hint: 'Label: items' },
  { title: 'PROJECTS', name: 'Projects', is: /PROJECT/, entry: 'project', bullet: true, hint: 'Project name' },
  { title: 'CERTIFICATIONS', name: 'Certifications', is: /CERTIF|LICEN[CS]E/, entry: 'certification', bullet: false, hint: 'Certification, Issuer' },
  { title: 'LANGUAGES', name: 'Languages', is: /LANGUAGE/, rows: true, hint: 'Spanish (fluent), French (basic)' },
  { title: 'PUBLICATIONS', name: 'Publications', is: /PUBLICATION|PAPERS/, entry: 'publication', bullet: false, hint: 'Title, Publisher' },
  { title: 'AWARDS', name: 'Awards', is: /AWARD|HONOR/, entry: 'award', bullet: false, hint: 'Award, Organization' },
  { title: 'VOLUNTEERING', name: 'Volunteering', is: /VOLUNTEER/, entry: 'role', bullet: true, hint: 'Role, Organization' },
]
const custom = { entry: 'entry', hint: 'Name' }
export const most = 12

export const form = (section) => forms.find(({ is }) => is.test(section.title) || is.test(heading(section))) ?? custom
export const addable = (doc) => [...forms.filter(({ name, title }) => name && !doc.sections.some((section) => heading(section) === title)), { name: 'Other' }]

export function section({ title, name, entry, bullet }, doc) {
  const base = title ?? 'CUSTOM'
  let own = base
  for (let n = 2; doc.sections.some((other) => other.title === own); n++) own = `${base} ${n}`
  const blocks = !entry ? [paragraph(false)] : bullet ? [role(), paragraph(true)] : [role()]
  return { title: own, ...(own !== title && { name: title ?? '' }), blocks, id: fresh('t') }
}

// the blocks this one can change places with, in order: those of its kind under the same head
export function siblings(blocks, id) {
  const at = blocks.findIndex((block) => block.id === id)
  const { kind } = blocks[at]
  const above = { paragraph: ['line', 'role'], role: ['line'], line: [] }[kind]
  const start = blocks.findLastIndex((block, index) => index < at && above.includes(block.kind)) + 1
  const stop = blocks.findIndex((block, index) => index > at && above.includes(block.kind))
  return blocks.slice(start, stop < 0 ? undefined : stop).filter((block) => block.kind === kind)
}
export const unit = (blocks, id) => {
  const at = blocks.findIndex((block) => block.id === id)
  return blocks.slice(at, extent(blocks, at))
}

export function moved(list, from, to) {
  const next = [...list]
  next.splice(to, 0, ...next.splice(from, 1))
  return next
}

// a block and what it heads, put at another place among its siblings
export function shifted(blocks, id, to) {
  const row = siblings(blocks, id)
  const from = row.findIndex((block) => block.id === id)
  if (to < 0 || to >= row.length || to === from) return blocks
  const moving = unit(blocks, id)
  const rest = blocks.filter((block) => !moving.includes(block))
  const other = row[to].id
  const at = rest.findIndex((block) => block.id === other)
  return rest.toSpliced(to < from ? at : extent(rest, at), 0, ...moving)
}

// a new entry goes on top, as the newest does, but under any lines that head the section
export function topped(blocks, added) {
  const at = blocks.findIndex((block) => block.kind !== 'paragraph')
  return blocks.toSpliced(at < 0 ? blocks.length : at, 0, ...added)
}

// deleted things put back where they were: after the one that was before them
export function restored(now, was, gone) {
  const at = was.findIndex((item) => item.id === gone[0].id)
  const before = was[at - 1] && now.findIndex((item) => item.id === was[at - 1].id)
  return now.toSpliced(before === undefined ? 0 : before < 0 ? Math.min(at, now.length) : before + 1, 0, ...gone)
}

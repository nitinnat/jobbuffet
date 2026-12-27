import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { accept, applies, local } from './changes.js'
import { read, same, withIds, write } from './doc.js'
import { follow, linked, wanted } from './links.js'
import { addable, restored, section, shifted, siblings, topped } from './structure.js'

const { document, cases } = JSON.parse(readFileSync(new URL('../../../tests/fakes/changes.json', import.meta.url)))
const outline = (doc) => [doc.summary, doc.contact.map(([label]) => label), doc.sections.map((section) => [section.title, section.blocks.map((block) => block.text)])]
const orders = (items) => (items.length < 2 ? [items] : items.flatMap((item, index) => orders(items.toSpliced(index, 1)).map((rest) => [item, ...rest])))

for (const { name, changes, all, alone } of cases) {
  test(`${name}: the browser makes the changes the server drew`, () => {
    const doc = withIds(document)
    const found = local(changes, doc)
    assert.deepEqual(outline(accept(doc, found)), all)
    found.forEach((change, index) => {
      assert.ok(applies(doc, change))
      assert.deepEqual(outline(accept(doc, [change], found)), alone[index])
    })
  })

  test(`${name}: accepted one by one in any order, they end the same`, () => {
    const doc = withIds(document)
    const found = local(changes, doc)
    if (name.startsWith('contact')) return
    for (const order of orders(found)) {
      let next = doc
      order.forEach((change, index) => (next = accept(next, [change], found, order.slice(0, index))))
      assert.deepEqual(outline(next), all, order.map((change) => change.id).join(', '))
    }
  })
}

test('a change to a line edited or deleted since no longer applies', () => {
  const doc = withIds(document)
  const [merge, remove] = local(cases[1].changes, doc)
  assert.equal(applies(write(doc, remove.key, 'Something else'), remove), false)
  assert.equal(applies(write(doc, merge.lines[1], 'Something else'), merge), false)
  const [move] = local(cases[0].changes, doc)
  const without = { ...doc, sections: doc.sections.map((section) => ({ ...section, blocks: section.blocks.filter((block) => block.id !== move.key) })) }
  assert.equal(read(without, move.key), undefined)
  assert.equal(applies(without, move), false)
})

test('a move finds its place when the line it follows is gone', () => {
  const doc = withIds(document)
  const found = local(cases[0].changes, doc)
  const last = found.at(-1)
  const gone = last.to.after[0]
  const less = { ...doc, sections: doc.sections.map((section) => ({ ...section, blocks: section.blocks.filter((block) => block.id !== gone) })) }
  assert.ok(applies(less, last))
  assert.equal(accept(less, [last], found).sections[0].blocks.length, less.sections[0].blocks.length)
})

test('a layout is set on the document, and the default one is none at all', () => {
  const doc = withIds(document)
  const change = { op: 'layout', line: 'layout', after: { pages: 1, tight: 4 }, issues: [] }
  const [set] = local([change], doc)
  const tight = accept(doc, [set])
  assert.deepEqual(tight.layout, { pages: 1, tight: 4 })
  assert.equal(applies(tight, set), false)
  assert.equal('layout' in accept(tight, local([{ ...change, after: { pages: 1, tight: 0 } }], tight)), false)
})

test('a contact is linked as it is typed, and its link follows its text', () => {
  const links = {
    'jane@example.com': 'mailto:jane@example.com', 'Email: o\'brien@example.co.uk': 'mailto:o\'brien@example.co.uk', '(555) 010-0199': 'tel:5550100199',
    '+44 (0)20 7946 0958': 'tel:+442079460958', 'Phone: +48 600 555 012 ext. 4': 'tel:+48600555012', 'github.com/jane': 'https://github.com/jane',
    'www.example.museum': 'https://www.example.museum', 'http://example.org/a': 'https://example.org/a', 'jane.pl': 'https://jane.pl', 'LinkedIn: linkedin.com/in/żółw': 'https://linkedin.com/in/%C5%BC%C3%B3%C5%82w',
    'Oslo, Norway': '', 'St. Louis, MO 63101': '', LinkedIn: '', '': '', '王小明': '', 'jane.doe': '',
  }
  for (const [text, url] of Object.entries(links)) assert.equal(linked(text), url, text)
  assert.equal(follow(['jane@example.com', 'mailto:jane@example.com'], 'jane@new.example'), 'mailto:jane@new.example')
  assert.equal(follow(['jane@example.com', 'mailto:jane@example.com'], 'jane'), '')
  assert.equal(follow(['LinkedIn', 'https://www.linkedin.com/in/jane'], 'My LinkedIn'), 'https://www.linkedin.com/in/jane')
  assert.equal(follow(['linkedin.com/in/jan', 'https://www.linkedin.com/in/jane'], 'linkedin.com/in/jane'), 'https://www.linkedin.com/in/jane')
  assert.deepEqual(wanted([['', ''], ['a@b.co', 'mailto:a@b.co'], ['', ''], ['', '']]), ['City, State', '', 'Phone', 'LinkedIn'])
})

const row = (id, kind = 'paragraph') => ({ id, kind })
const ids = (blocks) => blocks.map((block) => block.id).join(' ')

test('a line moves within its job, and a job with its lines', () => {
  const blocks = [row('p'), row('A', 'role'), row('a1'), row('a2'), row('a3'), row('B', 'role'), row('b1'), row('C', 'role')]
  assert.equal(ids(shifted(blocks, 'a1', 2)), 'p A a2 a3 a1 B b1 C')
  assert.equal(ids(shifted(blocks, 'a3', 0)), 'p A a3 a1 a2 B b1 C')
  assert.equal(ids(shifted(blocks, 'A', 2)), 'p B b1 C A a1 a2 a3')
  assert.equal(ids(shifted(blocks, 'C', 0)), 'p C A a1 a2 a3 B b1')
  assert.equal(shifted(blocks, 'a1', 3), blocks)
  const employers = [row('X', 'line'), row('A', 'role'), row('a1'), row('B', 'role'), row('Y', 'line'), row('C', 'role')]
  assert.equal(ids(siblings(employers, 'A')), 'A B')
  assert.equal(ids(shifted(employers, 'Y', 0)), 'Y C X A a1 B')
})

test('a new job goes on top, and what was deleted returns to its place after other edits', () => {
  const blocks = [row('p'), row('A', 'role'), row('a1')]
  assert.equal(ids(topped(blocks, [row('N', 'role')])), 'p N A a1')
  assert.equal(ids(topped([row('p')], [row('N', 'role')])), 'p N')
  assert.equal(ids(restored([row('p'), row('x'), row('a1')], blocks, [blocks[1]])), 'p A x a1')
  assert.equal(ids(restored([row('a1')], blocks, [blocks[0]])), 'p a1')
})

test('a renamed section keeps what tailoring knows it by, and a new one never takes a title in use', () => {
  const doc = withIds({ ...document, sections: [{ title: 'PROJECTS', blocks: [] }] })
  const renamed = write(doc, doc.sections[0].id, 'THINGS I MADE')
  assert.deepEqual([renamed.sections[0].title, renamed.sections[0].name], ['PROJECTS', 'THINGS I MADE'])
  assert.ok(same(write(renamed, doc.sections[0].id, 'PROJECTS'), doc))
  const kind = addable(renamed).find(({ name }) => name === 'Projects')
  assert.deepEqual([section(kind, renamed).title, section(kind, renamed).name], ['PROJECTS 2', 'PROJECTS'])
  assert.equal(section({ name: 'Other' }, renamed).name, '')
})

test('a newer version keeps the ids of the lines it shares with the one being edited', () => {
  const doc = withIds(document)
  assert.ok(same(withIds(document, doc), doc))
})

test('a résumé read from a file keeps the ids of the lines the saved one has, and no two sections share one', () => {
  const doc = withIds(document)
  const [first] = document.sections
  const read = withIds({ ...document, sections: [first, { ...first, blocks: [{ ...first.blocks[0], text: 'New' }] }, ...document.sections.slice(1)] }, doc)
  assert.deepEqual(read.sections[0], doc.sections[0])
  assert.equal(new Set(read.sections.map((section) => section.id)).size, read.sections.length)
  assert.ok(!doc.sections[0].blocks.some((block) => block.id === read.sections[1].blocks[0].id))
})

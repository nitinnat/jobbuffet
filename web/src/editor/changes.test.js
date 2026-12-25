import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { accept, applies, local } from './changes.js'
import { read, withIds, write } from './doc.js'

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

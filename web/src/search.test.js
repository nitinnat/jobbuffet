import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { amountOf } from './amount.js'
import { githubName, limit, money } from './typed.js'
import { addressOf, arrange, count as rowsOf, countNew, defaults, find, newSince, pack, same, unpack } from './search.js'

const day = (n) => `2026-12-${String(n).padStart(2, '0')}T09:00:00+00:00`
const markets = ['Remote', 'Austin']
const role = (id, more) => ({ id, company: 'Contoso', title: 'Data Engineer', location: 'Remote - US', cities: ['Remote'], families: ['Data'], firstSeen: day(12), payTop: 200000, status: null, similarTo: null, ...more })
const feedOf = (jobs, more) => ({ checked: day(14), first: day(2), jobs, ...more })
const search = (filters, seen = day(10)) => ({ filters, seen })
const count = (jobs, filters = { q: 'data' }, seen, more) => countNew(feedOf(jobs, more), search(filters, seen), markets)

test('a role is new when it was first seen after the last look', () => {
  assert.equal(count([role('a'), role('b', { firstSeen: day(9) }), role('c', { firstSeen: day(10) })]), 1)
  assert.equal(count([role('a')], undefined, day(14)), 0)
})

test('the new roles Today counts are the ones its link lists', () => {
  const jobs = [role('a'), role('b', { firstSeen: day(9) }), role('c', { status: 'Passed' }), role('d', { similarTo: 'a' }), role('e', { similarTo: 'b' })]
  const filters = unpack(new URLSearchParams({ since: day(10) }))
  assert.deepEqual(arrange(find(jobs, filters, markets), () => false).rows.map((job) => job.id), ['a', 'e'])
  assert.equal(addressOf(filters), `#find?since=${encodeURIComponent(day(10))}`)
})

test('nothing is new to a search saved or edited on this scan, nor to one saved before the first scan ended', () => {
  assert.equal(count([role('a')], undefined, day(14)), 0)
  assert.equal(count([role('a')], undefined, null, { first: day(14) }), 0)
  assert.equal(count([role('a')], undefined, null, { checked: null, first: day(5) }), 0)
  assert.equal(count([role('a', { firstSeen: day(15) })], undefined, null, { checked: day(15), first: day(14) }), 1)
})

test('nothing found by the first scan under other targets is new', () => {
  assert.equal(count([role('a')], undefined, day(10), { first: day(13) }), 0)
  assert.equal(count([role('a', { firstSeen: day(14) })], undefined, day(10), { first: day(13) }), 1)
})

test('a role that came back keeps the day it was first seen, so it is not new; one without a day never is', () => {
  assert.equal(count([role('a', { firstSeen: day(3), lastSeen: day(14) }), role('b', { firstSeen: '' }), role('c', { firstSeen: null })]), 0)
})

test('passed, saved, applied and closed roles do not count, and an undone pass counts again', () => {
  const jobs = [...['Passed', 'Saved', 'Applied', 'Closed'].map((status) => role(status, { status })), role('gone', { closed: true }), role('a')]
  assert.equal(count(jobs), 1)
  const of = (status) => countNew(feedOf([role('a')]), search({ q: 'data' }), markets, () => status)
  assert.deepEqual([of('Passed'), of(null)], [0, 1])
})

test('two searches share a role, and looking at one leaves it new to the other', () => {
  const jobs = [role('a')]
  assert.deepEqual([count(jobs, { market: 'Remote' }), count(jobs, { family: 'Data' })], [1, 1])
  assert.deepEqual([count(jobs, { market: 'Remote' }, day(14)), count(jobs, { family: 'Data' })], [0, 1])
})

test('each filter keeps what it names', () => {
  const jobs = [
    role('a', { title: 'Founding Data Engineer', sponsor: { tier: 'strong' }, judge: { fit: 'good' }, research: true }),
    role('b', { cities: ['Austin'], payTop: 180000 }),
    role('c', { cities: ['Paris'], payTop: null, families: ['Search'] }),
  ]
  const ids = (filters) => find(jobs, { ...defaults, ...filters }, markets).map((job) => job.id).join('')
  assert.deepEqual(
    [{ q: 'contoso FOUNDING' }, { market: 'Austin' }, { market: 'Elsewhere' }, { family: 'Search' }, { tier: 'strong' }, { tier: 'unknown' }, { fit: 'good' }, { fit: 'unread' }, { pay: 180 }, { pay: 181 }, { research: 1 }, { view: 'lead' }].map(ids),
    ['a', 'b', 'c', 'c', 'a', 'bc', 'a', 'bc', 'ab', 'a', 'a', 'a'],
  )
})

test('similar new roles are one, and a new role like an old one is a row of its own', () => {
  const old = role('old', { firstSeen: day(5) })
  const jobs = [old, role('x', { similarTo: 'old' }), role('lead'), role('y', { similarTo: 'lead' }), role('z', { similarTo: 'lead', firstSeen: day(5) })]
  const { rows, fresh } = arrange(find(jobs, defaults, markets), newSince(feedOf(jobs), day(10)))
  assert.deepEqual([rows.map((job) => job.id), fresh], [['x', 'lead', 'old'], 2])
})

test('filters survive the address and are the same in any order', () => {
  const filters = { ...defaults, q: 'data', market: 'Bay Area', pay: 180, research: 1, view: 'lead', sort: 'age' }
  const params = new URLSearchParams(addressOf(filters, 'f').split('?')[1])
  assert.deepEqual([unpack(params), params.get('saved')], [filters, 'f'])
  assert.ok(same({ pay: 180, q: 'data ' }, { q: 'data', pay: 180, sort: 'score' }))
  assert.ok(!same({ q: 'data' }, { q: 'data', pay: 180 }))
  assert.deepEqual([pack(defaults), addressOf(defaults)], [{}, '#find'])
  for (const pay of ['-5', 'x', '0']) assert.equal(unpack(new URLSearchParams({ pay })).pay, null)
})

test('money is read as it is typed', () => {
  for (const [text, amount] of [['200k', 200000], ['$200,000', 200000], ['1.2m', 1200000], ['187.5K', 187500], ['200', 200], ['', null], ['k', null], ['.', null]]) assert.equal(amountOf(text), amount, text)
})

const feeds = process.env.FEEDS && JSON.parse(readFileSync(process.env.FEEDS))
test('the count agrees with the list over the demo and fixture feeds', { skip: !feeds && 'FEEDS names the output of tests/feeds.py' }, () => {
  let some = 0
  for (const [name, { feed, searches, markets }] of Object.entries(feeds)) {
    assert.ok(feed.jobs.length, name)
    const each = (key, values) => [...new Set(values)].map((value) => ({ [key]: value }))
    const sets = [
      ...searches.map(({ filters }) => filters), {}, { view: 'lead' }, { research: 1 }, { q: 'senior engineer' }, { market: 'Remote', pay: 180 },
      ...each('market', [...markets, 'Elsewhere']), ...each('family', feed.jobs.flatMap((job) => job.families)), ...each('tier', ['strong', 'some', 'thin', 'none', 'unknown']),
      ...each('pay', [150, 200, 250]), ...each('fit', ['unread', 'good']),
    ]
    for (const filters of sets)
      for (const seen of [null, feed.checked, ...feed.jobs.map((job) => job.firstSeen)]) {
        const isNew = newSince(feed, seen)
        const listed = find(feed.jobs, { ...defaults, ...filters }, markets)
        const { rows, fresh } = arrange(listed, isNew)
        const shown = new Set(rows.map((job) => job.id))
        assert.equal(countNew(feed, { filters, seen }, markets), rows.filter(isNew).length)
        assert.ok(rows.slice(0, fresh).every(isNew) && !rows.slice(fresh).some(isNew))
        assert.ok(listed.every((job) => shown.has(job.id) || shown.has(job.similarTo)))
        assert.equal(shown.size, rows.length)
        some += fresh
      }
  }
  assert.ok(some)
  assert.deepEqual(feeds.demo.searches.map((search) => countNew(feeds.demo.feed, search, feeds.demo.markets) > 0), [true, true])
})

test('a pay amount is read the same way however it is typed', () => {
  for (const text of ['185k', '185K', '$185,000', '185000', '185', '185 000 USD', '185.000']) assert.equal(money(text), 185000, text)
  assert.equal(money(' '), null)
  assert.throws(() => money('a lot'), /yearly amount/)
})

test('a GitHub address and a user name are the same answer', () => {
  for (const text of ['sample-dev', '@sample-dev', 'github.com/sample-dev', 'https://github.com/sample-dev/', 'http://www.github.com/sample-dev/tool?tab=readme']) assert.equal(githubName(text), 'sample-dev', text)
  assert.equal(githubName(''), '')
  for (const text of ['not a user', 'https://gitlab.com/sample-dev']) assert.throws(() => githubName(text), /GitHub user name/, text)
})

test('a limit that is not a number is refused', () => {
  assert.equal(limit('0.25'), 0.25)
  assert.equal(limit('$2'), 2)
  assert.equal(limit('200', true), 200)
  for (const [text, whole] of [['abc'], ['-5'], [''], ['101'], ['1.5', true], ['-5', true]]) assert.throws(() => limit(text, whole), undefined, text)
})

test('every number in Market is the length of the list it opens', { skip: !feeds && 'FEEDS names the output of tests/feeds.py' }, () => {
  for (const [name, { feed, insights, markets }] of Object.entries(feeds)) {
    const count = (filters) => rowsOf(feed.jobs, filters, markets)
    assert.equal(insights.roles, count({}), name)
    for (const market of insights.markets) {
      assert.equal(market.roles, count({ market: market.name }), `${name} ${market.name}`)
      for (const row of market.top) assert.equal(row.roles, count({ market: market.name, company: row.name }), `${name} ${market.name} ${row.name}`)
    }
    for (const family of insights.families.filter((row) => row.name !== 'Other')) assert.equal(family.roles, count({ family: family.name }), `${name} ${family.name}`)
  }
})

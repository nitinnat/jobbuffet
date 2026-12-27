// The one place that decides which roles a set of filters finds, and which of them are new to a saved search. Find's list and
// Today's count both come from here
export const elsewhere = 'Elsewhere'
export const plain = (text) => (text ?? '').toLowerCase()
export const fitOf = (job) => job.judge?.fit ?? 'unread'
const tiers = ['strong', 'some', 'thin', 'none']
export const tierOf = (record) => (tiers.includes(record?.tier) ? record.tier : 'unknown')
const leading = /\bfounding\b|\blead\b|\bhead of\b/i
export const views = {
  open: (job, status) => status !== 'Passed',
  lead: (job, status) => status !== 'Passed' && leading.test(job.title),
  passed: (job, status) => status === 'Passed',
}

export const defaults = { q: '', market: null, family: null, company: null, tier: null, fit: null, pay: null, research: null, since: null, sort: 'score', view: 'open' }
const at = (time) => Date.parse(time) || 0
const words = (text) => plain(text).split(/\s+/).filter(Boolean)
export const says = (job, query) => {
  const text = plain(`${job.company} ${job.title} ${job.location}`)
  return words(query).every((word) => text.includes(word))
}
const tests = {
  q: says,
  market: (job, market, markets) => {
    const named = (job.cities ?? []).filter((city) => markets.includes(city))
    return named.length ? named.includes(market) : market === elsewhere
  },
  family: (job, family) => job.families?.includes(family),
  company: (job, company) => job.company === company,
  tier: (job, tier) => tierOf(job.sponsor) === tier,
  fit: (job, fit) => fitOf(job) === fit,
  // the most a posting says it pays, in thousands; one that says nothing is not found
  pay: (job, pay) => job.payTop >= pay * 1000,
  research: (job) => Boolean(job.research),
  since: (job, since) => at(job.firstSeen) > at(since),
}
export const passes = (job, filters, markets, ...skipped) =>
  Object.keys(tests).every((name) => !filters[name] || skipped.includes(name) || tests[name](job, filters[name], markets))
const own = (job) => job.status
export const find = (jobs, filters, markets, statusOf = own) =>
  jobs.filter((job) => passes(job, filters, markets) && views[filters.view](job, statusOf(job)))

// a closed role stays in the list once saved or applied to, below every open one
export const closed = (job) => job.status === 'Closed' || Boolean(job.closed)
// one row per group of similar requisitions: a role whose best requisition is in the list folds under it
export const fold = (jobs) => {
  const leaders = new Set(jobs.filter((job) => !job.similarTo).map((job) => job.id))
  return jobs.filter((job) => !leaders.has(job.similarTo))
}
// how many rows a set of filters lists: Find's counts and every number in Market that opens a list
export const count = (jobs, filters, markets, statusOf) => fold(find(jobs, { ...defaults, ...filters }, markets, statusOf)).length
// new: first seen after the scan the search was last looked at from and after the first scan under the current targets, and not
// passed on, saved or applied to
export const newSince = (feed, seen, statusOf = own) => {
  const from = Math.max(at(seen), at(feed.first))
  return (job) => Boolean(feed.checked && from) && at(job.firstSeen) > from && !statusOf(job) && !closed(job)
}
// the rows of a list with the new ones first; a new role is a row of its own when the one it resembles is not new
export const arrange = (jobs, isNew) => {
  const fresh = fold(jobs.filter(isNew))
  return { rows: [...fresh, ...fold(jobs).filter((job) => !isNew(job))], fresh: fresh.length }
}
export const countNew = (feed, search, markets, statusOf) =>
  arrange(find(feed.jobs, { ...defaults, ...search.filters }, markets, statusOf), newSince(feed, search.seen, statusOf)).fresh

// filters as the address and a saved search hold them: only the ones that are set
export const pack = (filters) =>
  Object.fromEntries(Object.keys(defaults).map((name) => [name, name === 'q' ? filters.q.trim() : filters[name]]).filter(([name, value]) => value && value !== defaults[name]))
export const unpack = (params) => ({
  ...defaults,
  ...Object.fromEntries([...params].filter(([name, value]) => name in defaults && value)),
  pay: Math.round(Math.min(2000, params.get('pay'))) > 0 ? Math.round(Math.min(2000, params.get('pay'))) : null,
  research: params.has('research') ? 1 : null,
})
export const same = (one, other) => JSON.stringify(pack({ ...defaults, ...one })) === JSON.stringify(pack({ ...defaults, ...other }))
export const addressOf = (filters, saved) => {
  const params = new URLSearchParams({ ...pack({ ...defaults, ...filters }), ...(saved && { saved }) }).toString()
  return '#find' + (params && '?' + params)
}

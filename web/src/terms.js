export const number = (value) => (value ?? 0).toLocaleString('en-US')
export const plural = (count, word, words = word + 's') => `${number(count)} ${count === 1 ? word : words}`

// said by setup, and wherever a profile for other work has nothing to show
export const coverage = 'Only software, data and ML roles are covered today.'

// what each role count on Today, Roles and Insights counts; a label or tooltip quotes these rather than its own wording
export const terms = {
  feed: [(count) => `${plural(count, 'role')} in the feed`, 'Every role the last scan found still posted and every role the web research lists, including the ones you passed on.'],
  open: [(count) => plural(count, 'open role'), 'Roles in the feed you have not passed on, with similar requisitions folded into one row.'],
  eligible: [
    (count) => plural(count, 'eligible role'),
    'Open roles the ranking can pick from: not saved, applied or passed, not a manager role, posted in the last 90 days, one per group of similar requisitions.',
  ],
  queue: [(count) => `${plural(count, 'role')} in today’s queue`, 'The best eligible roles today, at most a few per company.'],
}
export const counted = (count, term) => terms[term][0](count)

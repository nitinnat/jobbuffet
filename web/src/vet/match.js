const plain = (text) => text.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{M}\p{N}]/gu, '')

const matches = (row, name) => plain(row.name) === plain(name) || (row.domain && plain(row.domain.split('.')[0]) === plain(name))

// the latest finished dossier for a company, matched on its name or its domain's first label; building takes one still running.
// A check of a message is the message's, never the company's
export const vetOf = (history, name, building) => history?.find((row) => !row.message && (building || row.status === 'done') && matches(row, name))

export const trust = { green: 'Looks genuine', amber: 'Check before replying', red: 'Red flags' }

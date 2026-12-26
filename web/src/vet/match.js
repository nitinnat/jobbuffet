const plain = (text) => text.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{M}\p{N}]/gu, '')

const matches = (row, name) => plain(row.name) === plain(name) || (row.domain && plain(row.domain.split('.')[0]) === plain(name))

// the latest finished dossier for a company, matched on its name or its domain's first label; building takes one still running
export const vetOf = (history, name, building) => history?.find((row) => (building || row.status === 'done') && matches(row, name))

// where a dossier is read: its company's page when the company is in the app, otherwise the Vet page
export const home = (row, companies) => {
  const company = row && companies.find((item) => matches(row, item.name))
  return company ? `#companies/${encodeURIComponent(company.key)}?tab=background` : `#vet/${row?.key ?? ''}`
}

export const trust = { green: 'Looks genuine', amber: 'Check before replying', red: 'Red flags' }

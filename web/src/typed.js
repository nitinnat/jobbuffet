// what a person types, read as what they mean, or an Error whose message shows under the field

export function money(text) {
  if (!text.trim()) return null
  const found = text.toLowerCase().replace(/[$,\s]|usd/g, '').match(/^(\d+(?:\.\d+)?)(k|m)?$/)
  if (!found) throw Error('Write a yearly amount, such as 180000, 180k or $180,000.')
  const amount = Math.round(Number(found[1]) * ({ k: 1e3, m: 1e6 }[found[2]] ?? 1))
  return amount < 1000 ? amount * 1000 : amount
}

export const dollars = (amount) => (amount == null ? '' : `$${amount.toLocaleString('en-US')}`)

// the user name in a GitHub address, a @name or a bare name
export function githubName(text) {
  const name = text.trim().replace(/^(?:https?:\/\/)?(?:www\.)?github\.com\/+/i, '').replace(/^@/, '').split(/[/?#]/)[0]
  if (!/^[A-Za-z0-9-]{0,39}$/.test(name)) throw Error('Write a GitHub user name or address, such as github.com/your-name.')
  return name
}

// a daily limit: dollars, or a whole number of calls
export function limit(text, whole) {
  const typed = text.trim().replace(/^\$/, '')
  if (whole ? /^\d+$/.test(typed) : /^(?:\d+\.?\d*|\.\d+)$/.test(typed) && Number(typed) <= 100) return Number(typed)
  throw Error(whole ? 'Use a whole number, 0 or more.' : 'Use an amount from $0 to $100.')
}

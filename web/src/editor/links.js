const email = /[\p{L}\p{N}_.+'-]+@[\p{L}\p{N}_-]+(?:\.[\p{L}\p{N}_-]+)+/u
const phone = /^(?:[^\d:@/]+:\s*)?([+(\s]*\d[\d\s().\/\u2010-\u2015-]*)(?:(?:x|ext\.?)\s*\d+)?$/i
const web = /^(?:[^:/]+:\s+)?((?:https?:\/\/)?(?:[\p{L}\p{N}_-]+\.)+\p{L}{2,}(?::\d+)?(?:[/?#]\S*)?)$/iu
// without a path, "www." or "https://", a word with a dot in it is an address only when it ends like one
const site = /^https?:|^www\.|\/|\.(?:\p{L}{2}|com|org|net|dev|app|edu|gov|info|tech|design|page|blog|site|online|cloud|xyz|name|pro|studio|software|engineer)$/iu

export const bare = (url) => url.replace(/^(?:https?:\/\/|mailto:|tel:)/i, '').replace(/^www\./i, '').replace(/\/$/, '').toLowerCase()

// the link of an email, a phone number or a web address as a person writes it, or nothing for any other text
export function linked(text) {
  const value = text.trim()
  const mail = value.match(email)
  if (mail && !/^https?:/i.test(value)) return `mailto:${mail[0]}`
  const number = value.match(phone)?.[1]
  if (number) {
    // the (0) of "+44 (0)20" is dialled only inside the country
    const digits = (number.includes('+') ? number.replace('(0)', '') : number).replace(/\D/g, '')
    if (digits.length >= 7 && digits.length <= 15) return `tel:${number.includes('+') ? '+' : ''}${digits}`
  }
  const address = value.match(web)?.[1]
  if (!address || !site.test(address)) return ''
  const url = `https://${address.replace(/^https?:\/\//i, '')}`
  return /[^\x00-\x7f]/.test(url) && URL.canParse(url) ? new URL(url).href : url
}

// a contact's link once its text is changed: the new text's own, or one that was set by hand
export function follow([label, url], text) {
  const found = linked(text)
  if (found) return bare(found) === bare(url) ? url : found
  return bare(url) === bare(linked(label)) ? '' : url
}

const sorts = [
  ['City, State', (label, url) => label && !url],
  ['Email', (label, url) => url.startsWith('mailto:')],
  ['Phone', (label, url) => url.startsWith('tel:')],
  ['LinkedIn', (label, url) => /linkedin/i.test(label + url)],
  ['GitHub', (label, url) => /github/i.test(label + url)],
  ['Website', (label, url) => url.startsWith('https:') && !/linkedin|github/i.test(label + url)],
]
// what each empty contact could hold: the usual ones the row does not have yet
export function wanted(contact) {
  const left = sorts.filter(([, has]) => !contact.some(([label, url]) => has(label.trim(), url))).map(([name]) => name)
  return contact.map(([label]) => (label ? '' : (left.shift() ?? 'Contact')))
}

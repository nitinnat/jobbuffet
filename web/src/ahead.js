import { afterSaving, instant, prepare } from './api'
import { destinationOf, viewOf } from './routes'

// what each view shows first
const needs = {
  Today: ['/today', '/leads', '/followups', '/metrics', '/preferences', '/gmail/mail'],
  Roles: ['/feed'],
  Companies: ['/companies', '/today'],
  Vet: ['/vet'],
  Pipeline: ['/leads', '/followups', '/pipeline/summary', '/metrics', '/preferences'],
  Offers: ['/offers'],
  Résumé: ['/resume/library', '/document', '/health'],
  Stories: ['/prep', '/leads'],
  Insights: ['/insights', '/feed', '/community'],
}
instant([...Object.values(needs).flat(), '/visa'])
const fetch = (views) => prepare([...new Set(views.flatMap((view) => needs[view] ?? []))])

// The views likely to be opened next, loaded while nothing else happens: Today, Find and Applications, and the ones beside the
// view that is open. The résumé, slow to draw, is loaded once with the page. Any other is asked for as soon as someone reaches
// for a link to it
let next
export function expect(view) {
  const first = !next
  next = ['Today', 'Roles', 'Pipeline', view, ...(destinationOf(view)?.views.map(([name]) => name) ?? [])]
  fetch(first ? [...next, 'Résumé'] : next)
}
afterSaving(() => next && fetch(next))

let resting
function reach(event) {
  clearTimeout(resting)
  const href = event.target.closest?.('a[href^="#"]')?.getAttribute('href')
  if (!href) return
  const role = href.match(/^#role\/([^?]+)/)?.[1]
  const ask = () => (role ? prepare([`/role/${role}`]) : fetch([viewOf(href)]))
  // a pointer on its way across a list asks for nothing
  if (event.type === 'pointerdown') ask()
  else resting = setTimeout(ask, 60)
}
for (const name of ['pointerover', 'pointerdown', 'focusin']) addEventListener(name, reach, { passive: true })

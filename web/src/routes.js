import { slug } from './voice/commands'

// five destinations host the old tabs as their views; a renamed tab's address moves and keeps its query
export const destinations = [
  { name: 'Today', href: '#today', views: [['Today', '#today']] },
  { name: 'Find', href: '#find', views: [['Roles', '#find'], ['Companies', '#companies'], ['People', '#people', true], ['Vet', '#vet', false, 'Vet a company']] },
  { name: 'Applications', short: 'Apps', href: '#applications', views: [['Pipeline', '#applications'], ['Offers', '#offers', true]] },
  { name: 'Résumé', href: '#resume', views: [['Résumé', '#resume'], ['Stories', '#prep']] },
  { name: 'Market', href: '#market', views: [['Insights', '#market']] },
]
const moved = { roles: 'find', pipeline: 'applications', insights: 'market' }
const heads = {
  ...Object.fromEntries(destinations.flatMap(({ views }) => views.map(([view, href]) => [href.slice(1), view]))),
  capture: 'Pipeline',
  setup: 'Setup',
}

const section = (id, tab) => `#role/${encodeURIComponent(id)}?tab=${tab}`
// a role's people and prep are sections of its workspace; without a role they go to the nearest list
const absorbed = {
  people: (params) => (params.get('job') ? section(params.get('job'), 'who') : !params.has('capture') && !params.has('people') && '#find'),
  prep: (params) => (params.get('job') ? section(params.get('job'), 'prep') : params.get('view') === 'companies' && '#applications'),
}

// Settings opens over the current view, so it lives in the history entry's state and the address stays the view's own. An
// address naming it (#settings/ai) gives way to the view it was followed from, or to Today on a fresh load
export const settingsOf = () => history.state?.settings
const sectionIn = (hash) => hash.match(/^#settings(?:\/([^?]*))?/)?.[1] ?? ''
export function openSettings(section = '') {
  history[settingsOf() === undefined ? 'pushState' : 'replaceState']({ ...history.state, settings: section }, '')
  dispatchEvent(new Event('settings'))
}
// whether leaving Settings was already agreed to, so the Back it causes does not ask again
let agreed = false
export const agreedToClose = () => agreed && !(agreed = false)
export function closeSettings() {
  agreed = true
  if (!history.state.landed) return history.back()
  history.replaceState(null, '')
  dispatchEvent(new Event('settings'))
}
addEventListener('click', (event) => {
  const link = event.target.closest?.('a[href^="#settings"]')
  if (!link || event.metaKey || event.ctrlKey || event.shiftKey) return
  event.preventDefault()
  openSettings(sectionIn(link.hash))
})

export function redirect(event) {
  if (location.hash.startsWith('#settings'))
    history.replaceState({ settings: sectionIn(location.hash), landed: !event }, '', event ? event.oldURL : '#today')
  const old = location.hash.match(/^#(roles|pipeline|insights)(?=$|[?/])/)
  if (old) history.replaceState(history.state, '', '#' + moved[old[1]] + location.hash.slice(old[0].length))
  const [, name, query] = location.hash.match(/^#(people|prep)(?:\?(.*))?$/) ?? []
  const target = name && absorbed[name](new URLSearchParams(query))
  if (target) history.replaceState(history.state, '', target)
}
redirect()
addEventListener('hashchange', redirect)

export const viewOf = (hash = location.hash) => heads[hash.slice(1).split(/[?/]/)[0]] ?? 'Today'
export const destinationOf = (view) => destinations.find(({ views }) => views.some(([name]) => name === view))
export const hrefOf = (view) => destinationOf(view)?.views.find(([name]) => name === view)[1] ?? '#' + slug(view)

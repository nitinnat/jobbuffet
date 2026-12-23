import { slug } from './voice/commands'

// five destinations host the old tabs as their views; a renamed tab's address moves and keeps its query
export const destinations = [
  { name: 'Today', href: '#today', views: [['Today', '#today']] },
  { name: 'Find', href: '#find', views: [['Roles', '#find'], ['Companies', '#companies'], ['People', '#people', true], ['Vet', '#vet', false, 'Vet history']] },
  { name: 'Applications', short: 'Apps', href: '#applications', views: [['Pipeline', '#applications']] },
  { name: 'Résumé', href: '#resume', views: [['Résumé', '#resume'], ['Stories', '#prep']] },
  { name: 'Market', href: '#market', views: [['Insights', '#market']] },
]
const moved = { roles: 'find', pipeline: 'applications', insights: 'market' }
const heads = {
  ...Object.fromEntries(destinations.flatMap(({ views }) => views.map(([view, href]) => [href.slice(1), view]))),
  capture: 'Pipeline',
  settings: 'Settings',
  setup: 'Setup',
}

const section = (id, tab) => `#role/${encodeURIComponent(id)}?tab=${tab}`
// a role's people and prep are sections of its workspace; without a role they go to the nearest list
const absorbed = {
  people: (params) => (params.get('job') ? section(params.get('job'), 'who') : !params.has('capture') && !params.has('people') && '#find'),
  prep: (params) => (params.get('job') ? section(params.get('job'), 'prep') : params.get('view') === 'companies' && '#applications'),
}

export function redirect() {
  const old = location.hash.match(/^#(roles|pipeline|insights)(?=$|[?/])/)
  if (old) history.replaceState(history.state, '', '#' + moved[old[1]] + location.hash.slice(old[0].length))
  const [, name, query] = location.hash.match(/^#(people|prep)(?:\?(.*))?$/) ?? []
  const target = name && absorbed[name](new URLSearchParams(query))
  if (target) history.replaceState(history.state, '', target)
}
redirect()
addEventListener('hashchange', redirect)

export const viewOf = () => heads[location.hash.slice(1).split(/[?/]/)[0]] ?? 'Today'
export const destinationOf = (view) => destinations.find(({ views }) => views.some(([name]) => name === view))
export const hrefOf = (view) => destinationOf(view)?.views.find(([name]) => name === view)[1] ?? '#' + slug(view)

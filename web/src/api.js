import { useCallback, useEffect, useMemo, useState } from 'react'

export async function get(path) {
  const response = await fetch(path)
  if (!response.ok) throw await failure(path, response)
  return response.json()
}

// how many writes this page has made; Settings compares it to tell whether the view underneath is out of date
let writes = 0
export const written = () => writes

// The last answers, so a view opened again shows its data at once and a fresh copy replaces it. `epoch` moves when a write starts
// and when it ends: an answer asked for before then is never shown
const atOnce = new Set()
const answers = new Map()
const asking = new Map()
const saving = new Set()
const epoch = { any: 0, own: 0 }
let pause, refill

// a decision, an application or a company says nothing about the person or their master résumé, so these outlive it
const own = /^\/(document|preferences|visa|health)$/
const work = /^\/(decision|leads|searches|offers|companies|people|prep|vet)\b/
const now = (path) => (own.test(path) ? epoch.own : epoch.any)

export const kept = (path) => (answers.get(path)?.epoch === now(path) ? answers.get(path).data : undefined)

// a role's answers hold its PDF and pages, so only the last few of what is not a view's own are held
function hold(path, answer) {
  answers.delete(path)
  answers.set(path, answer)
  const others = [...answers.keys()].filter((key) => !atOnce.has(key))
  if (others.length > 24) answers.delete(others[0])
}

async function ask(path, from) {
  const response = await fetch(path)
  if (!response.ok) throw await failure(path, response)
  const last = answers.get(path)
  const tag = response.headers.get('ETag')
  // an unchanged answer stays the same object, so nothing renders again
  const same = tag && tag === last?.tag
  if (same) response.body.cancel()
  const data = same ? last.data : await response.json()
  const newer = answers.get(path)
  if (newer?.epoch > from) return newer.data
  hold(path, { data, tag, epoch: from, at: Date.now() })
  return data
}

// keeps an answer that was not a plain GET
export const keep = (key, data) => hold(key, { data, epoch: now(key) })

// a fresh copy, or one at most `age` ms old; views that ask for the same one together share the request
export function renew(path, age = 0) {
  const at = now(path)
  if (kept(path) !== undefined && Date.now() - answers.get(path).at < age) return Promise.resolve(kept(path))
  const running = asking.get(path)
  if (running?.epoch === at) return running.request
  const request = ask(path, at).finally(() => asking.get(path)?.request === request && asking.delete(path))
  asking.set(path, { request, epoch: at })
  return request
}

// one at a time, so a view opened meanwhile does not wait behind them
export async function prepare(paths) {
  for (const path of paths) if (kept(path) === undefined) await renew(path).catch(() => {})
}

// the addresses a view shows from their last answer unless it says otherwise, and what to do once writing pauses
export const instant = (paths) => paths.forEach((path) => atOnce.add(path))
export const afterSaving = (run) => (refill = run)

function change(path, request) {
  const move = () => {
    epoch.any++
    if (!work.test(path)) epoch.own++
  }
  const done = () => {
    saving.delete(request)
    move()
    clearTimeout(pause)
    pause = setTimeout(() => saving.size || refill?.(), 300)
  }
  move()
  saving.add(request)
  request.then(done, done)
  return request
}

const failure = async (path, response) => Object.assign(Error(`${path} ${response.status}`), { status: response.status, body: await response.json().catch(() => null) })

// these draw or check a document and change nothing a view shows; the editor sends some at each pause in typing
export const post = (path, body) => (/^\/(answers|kit|studio\/(layout|target)|document\/(copy\/)?draft)$/.test(path) ? send(path, body) : change(path, send(path, body)))

async function send(path, body) {
  const response = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!response.ok) {
    const error = await failure(path, response)
    // the demo refuses every write; one notice says so, wherever the write came from
    if (error.body?.error === 'demo') dispatchEvent(new Event('demo-write'))
    throw error
  }
  writes += 1
  return response.status === 204 ? null : response.json()
}

// a view opened by a link uses the copy asked for when the pointer came to it
export const recent = 1000

// `again` shows the kept answer while the fresh one loads. A form that starts from the answer must not: it would keep the old one
export function useResource(path, again = atOnce.has(path)) {
  const [state, setState] = useState(() => (again && kept(path) !== undefined ? { data: kept(path) } : { loading: true }))
  const fill = useCallback(
    (age) =>
      renew(path, age).then(
        (data) => setState((previous) => (previous.data === data ? previous : { data })),
        (error) => setState((previous) => (previous.data ? previous : { error })),
      ),
    [path],
  )
  const reload = useCallback(() => fill(), [fill])
  const retry = useCallback(() => {
    setState({ loading: true })
    reload()
  }, [reload])
  const show = useCallback((data) => setState({ data }), [])
  useEffect(() => {
    // a view opened while a change is being saved asks again once it is
    const changing = [...saving]
    fill(recent)
    if (changing.length) Promise.allSettled(changing).then(reload)
    addEventListener('refresh', reload)
    return () => removeEventListener('refresh', reload)
  }, [reload])
  return { ...state, reload, retry, show }
}

// one resource every view shares, fetched once; Settings reloads it on save
function shared(path) {
  const state = { data: null, request: null, views: new Set() }
  const reload = () =>
    (state.request = get(path).then((data) => {
      state.data = data
      state.views.forEach((show) => show(data))
      return data
    }))
  function use() {
    const [data, setData] = useState(state.data)
    useEffect(() => {
      state.views.add(setData)
      ;(state.request ?? reload()).then(setData, () => {})
      return () => void state.views.delete(setData)
    }, [])
    return data
  }
  return [reload, use, () => state.data]
}

// what the server says is wrong, for a problem the user can act on
export const reasonOf = (error) => error.body?.reason ?? (error.status === 422 ? error.body?.error : undefined)

// the work-authorization status decides which views show visa details
export const [reloadImmigration, useImmigration] = shared('/immigration')
// the user's profile: markets, role families, pay, timezone
export const [reloadProfile, useProfile, currentProfile] = shared('/profile')

export function useMarkets() {
  const profile = useProfile()?.profile
  return useMemo(() => (profile ? [...(profile.remote ? ['Remote'] : []), ...profile.markets.map((market) => market.name)] : []), [profile])
}

// parts of the app that are off until switched on in Settings: the daily goal with its sprint, and Market
export const [reloadExtras, usePreferred] = shared('/preferences')
export const useExtra = (name) => usePreferred()?.extras?.includes(name) ?? false

// whether a provider is set up and allowed to receive your data; Settings changes it, so each view asks on mount
export const useAi = () => useResource('/health').data?.llm.ready

export const useSponsored = () => useImmigration()?.sponsored ?? false

// whether this data directory still needs the setup wizard, the demo state and the choices the wizard offers
export const [reloadSetup, useSetup] = shared('/setup')

// the searches saved in Find
export const [reloadSearches, useSearches] = shared('/searches')

// local speech-to-text: whether it is on and the state of its model; Settings reloads it while the model downloads
export const [reloadVoice, useVoice] = shared('/voice/status')

// the LinkedIn export (the zip, or its Connections.csv and messages.csv), parsed on this computer; the last file's summary
export async function importNetwork(files) {
  let summary
  for (const file of files)
    summary = await change('/people/import', fetch(`/people/import?name=${encodeURIComponent(file.name)}`, {
      method: 'POST',
      headers: { 'Content-Type': file.name.toLowerCase().endsWith('.zip') ? 'application/zip' : 'text/csv' },
      body: file,
    }).then((response) => (response.ok ? (writes++, response.json()) : response.json().then((body) => Promise.reject(body?.error ?? 'Couldn’t import that file.'))))).catch((error) =>
      Promise.reject(`${file.name}: ${typeof error === 'string' ? error : 'couldn’t be imported.'}${summary ? ' The files before it were imported.' : ''}`),
    )
  return summary
}

// switches the server between the demo and the user's own data, which restarts it, then reloads the page once it is back
export async function switchDemo(on) {
  const { started } = await get('/health')
  await post('/setup/demo', { on })
  for (;;) {
    await new Promise((resolve) => setTimeout(resolve, 700))
    const health = await get('/health').catch(() => null)
    if (health && health.started !== started) return location.reload()
  }
}

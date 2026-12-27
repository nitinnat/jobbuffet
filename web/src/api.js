import { startTransition, useCallback, useEffect, useMemo, useState } from 'react'

export async function get(path) {
  const response = await fetch(path)
  if (!response.ok) throw await failure(path, response)
  return response.json()
}

// how many writes this page has made; Settings compares it to tell whether the view underneath is out of date
let writes = 0
export const written = () => writes

// The last answers, so a view opened again shows its data at once and a fresh copy replaces it. `epoch` moves when a write starts
// and when it ends: an answer asked for before then is never shown, and the ones in `ahead` are fetched again once writing pauses
const ahead = new Set()
const answers = new Map()
const asking = new Map()
const saving = new Set()
let epoch = 0
let pause

export const kept = (path) => (answers.get(path)?.epoch === epoch ? answers.get(path).data : undefined)

async function ask(path, from) {
  const response = await fetch(path)
  if (!response.ok) throw await failure(path, response)
  const last = answers.get(path)
  const tag = response.headers.get('ETag')
  // an unchanged answer stays the same object, so nothing renders again
  const same = tag && tag === last?.tag
  if (same) response.body.cancel()
  const data = same ? last.data : await response.json()
  if (!(answers.get(path)?.epoch > from)) answers.set(path, { data, tag, epoch: from })
  return data
}

// keeps an answer that was not a plain GET
export const keep = (key, data) => void answers.set(key, { data, epoch })

// a fresh copy; views that ask for the same one together share the request
export function renew(path) {
  const running = asking.get(path)
  if (running?.epoch === epoch) return running.request
  const request = ask(path, epoch).finally(() => asking.get(path)?.request === request && asking.delete(path))
  asking.set(path, { request, epoch })
  return request
}

// one at a time, so a view opened meanwhile does not wait behind them
export async function prepare(paths) {
  for (const path of paths) ahead.add(path)
  for (const path of paths) if (kept(path) === undefined) await renew(path).catch(() => {})
}

function change(request) {
  const done = () => {
    saving.delete(request)
    epoch++
    clearTimeout(pause)
    pause = setTimeout(() => saving.size || prepare([...ahead]), 300)
  }
  epoch++
  saving.add(request)
  request.then(done, done)
  return request
}

const failure = async (path, response) => Object.assign(Error(`${path} ${response.status}`), { status: response.status, body: await response.json().catch(() => null) })

// these draw or check a document and change nothing a view shows; the editor sends some at each pause in typing
export const post = (path, body) => (/^\/(answers|kit|studio\/(layout|target)|document\/(copy\/)?draft)$/.test(path) ? send(path, body) : change(send(path, body)))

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

// `again` shows the kept answer while the fresh one loads. A form that starts from the answer must not: it would keep the old one
export function useResource(path, again = ahead.has(path)) {
  const [state, setState] = useState(() => (again && kept(path) !== undefined ? { data: kept(path) } : { loading: true }))
  const reload = useCallback(
    () =>
      renew(path).then(
        (data) => setState((previous) => (previous.data === data ? previous : { data })),
        (error) => setState((previous) => (previous.data ? previous : { error })),
      ),
    [path],
  )
  const retry = useCallback(() => {
    setState({ loading: true })
    reload()
  }, [reload])
  const show = useCallback((data) => setState({ data }), [])
  useEffect(() => {
    // a view opened while a change is being saved asks again once it is
    const changing = [...saving]
    reload()
    if (changing.length) Promise.allSettled(changing).then(reload)
    addEventListener('refresh', reload)
    return () => removeEventListener('refresh', reload)
  }, [reload])
  return { ...state, reload, retry, show }
}

// how many rows of a long list to draw: a screenful with the view, then more at a time, so nothing waits for all of them
export function useParts(total, part) {
  const [count, setCount] = useState(part)
  useEffect(() => void (count < total && startTransition(() => setCount(count + part))), [count, total])
  return count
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
    summary = await change(fetch(`/people/import?name=${encodeURIComponent(file.name)}`, {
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

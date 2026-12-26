import { useCallback, useEffect, useMemo, useState } from 'react'

export async function get(path) {
  const response = await fetch(path)
  if (!response.ok) throw Object.assign(Error(`${path} ${response.status}`), { status: response.status, body: await response.json().catch(() => null) })
  return response.json()
}

// how many writes this page has made; Settings compares it to tell whether the view underneath is out of date
let writes = 0
export const written = () => writes

export async function post(path, body) {
  const response = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    // the demo refuses every write; one notice says so, wherever the write came from
    if (body?.error === 'demo') dispatchEvent(new Event('demo-write'))
    throw Object.assign(Error(`${path} ${response.status}`), { status: response.status, body })
  }
  writes += 1
  return response.status === 204 ? null : response.json()
}

export function useResource(path) {
  const [state, setState] = useState({ loading: true })
  const reload = useCallback(
    () =>
      get(path).then(
        (data) => setState({ data }),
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
    reload()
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
export const saveStatus = (status) =>
  get('/preferences')
    .then((stored) => post('/preferences', { version: stored.version ?? 0, immigration: status ? { status } : null }))
    .then(reloadImmigration)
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
    summary = await fetch(`/people/import?name=${encodeURIComponent(file.name)}`, {
      method: 'POST',
      headers: { 'Content-Type': file.name.toLowerCase().endsWith('.zip') ? 'application/zip' : 'text/csv' },
      body: file,
    }).then((response) => (response.ok ? (writes++, response.json()) : response.json().then((body) => Promise.reject(body?.error ?? 'Couldn’t import that file.')))).catch((error) =>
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

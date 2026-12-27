import icon from './brand/icon.svg'
import { createPortal } from 'react-dom'
import { Component, lazy, Suspense, useEffect, useRef, useState } from 'react'
import { post, prepare, reloadProfile, switchDemo, useExtra, useProfile, useSetup, written } from './api'
import Setup from './Setup'
import Role from './Role'
import Apply from './Apply'
import { mayLeave } from './Saved'
import { zone } from './stages'
import Talk from './voice/Talk'
import Today from './Today'
import { Card } from './ui'
import Dictation from './voice/Dictation'
import useWide from './useWide'
import { agreedToClose, destinationOf, destinations, hrefOf, settingsOf, viewOf } from './routes'
import { Segmented } from './ui/bento'

const pages = {
  Roles: () => import('./Roles'),
  Pipeline: () => import('./Pipeline'),
  Offers: () => import('./Offers'),
  Résumé: () => import('./Resume'),
  Companies: () => import('./Companies'),
  People: () => import('./People'),
  Stories: () => import('./prep/Prep'),
  Insights: () => import('./insights/Insights'),
  Vet: () => import('./vet/Vet'),
  Settings: () => import('./Settings'),
}
const idle = window.requestIdleCallback ?? setTimeout
const views = { Today }
// a tab whose code has loaded renders directly: a lazy one suspends on its first render, and React throttles the reveal
// that follows by 300 ms
const load = (name) => pages[name]().then((module) => (views[name] = module.default))
for (const name in pages) views[name] = lazy(() => load(name).then((view) => ({ default: view })))
// what the views show first, in the order they are likely to be opened
const data = ['/today', '/leads', '/feed', '/followups', '/metrics', '/pipeline/summary', '/preferences', '/health', '/gmail/mail', '/visa', '/companies', '/resume/library', '/document', '/prep', '/vet', '/offers']
const roleOf = () => location.hash.match(/^#role\/([^?]+)/)?.[1]

class Boundary extends Component {
  state = { error: null }
  static getDerivedStateFromError(error) {
    return { error }
  }
  render() {
    if (!this.state.error) return this.props.children
    return (
      <Card role="alert" className="mt-2 flex flex-col items-start gap-3">
        <h1 className="text-[18px] font-semibold">{this.props.tab} hit an error</h1>
        <p className="text-muted">The other tabs still work. Try again, and if it keeps happening, reload the page.</p>
        <code className="max-w-full rounded-[10px] bg-page px-3 py-2 text-[12px] break-words">{String(this.state.error.message ?? this.state.error)}</code>
        <button onClick={() => this.setState({ error: null })} className="rounded-full bg-page px-4 py-1.5 font-semibold transition-colors hover:bg-pill">
          Try again
        </button>
      </Card>
    )
  }
}

function Demo({ leave }) {
  const [leaving, setLeaving] = useState(false)
  const [refused, setRefused] = useState(0)
  useEffect(() => {
    const show = () => setRefused(Date.now())
    addEventListener('demo-write', show)
    return () => removeEventListener('demo-write', show)
  }, [])
  useEffect(() => {
    const timer = refused && setTimeout(() => setRefused(0), 6000)
    return () => clearTimeout(timer)
  }, [refused])
  const exit = (label) => (
    <button
      disabled={leaving}
      onClick={() => {
        setLeaving(true)
        history.replaceState(null, '', '#setup')
        switchDemo(false)
      }}
      className="rounded-full bg-white px-3 py-1 text-[12px] font-semibold text-[#1f4a63] disabled:opacity-50"
    >
      {leaving ? 'Leaving…' : label}
    </button>
  )
  return (
    <>
      <div role="status" className="-mx-4 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 bg-[#dcebf3] px-4 py-2 text-center text-[#1f4a63] sm:-mx-10 print:hidden">
        <b className="font-semibold">Jobbuffet demo</b>
        <span>A fictional person’s search. Read-only: nothing you change is saved.</span>
        {leave && exit('Leave the demo')}
      </div>
      {createPortal(
        <div role="status" className="pointer-events-none fixed inset-x-0 top-3 z-30 flex justify-center px-4 print:hidden">
          {refused > 0 && (
            <p className="pointer-events-auto flex animate-rise flex-wrap items-center gap-x-3 gap-y-2 rounded-2xl bg-ink px-5 py-2.5 text-white shadow-[0_16px_40px_-12px_#000a]">
              Demo is read-only, so this wasn’t saved.
              {leave && exit('Set up your own search')}
            </p>
          )}
        </div>,
        [...document.querySelectorAll('dialog[open]')].at(-1) ?? document.body,
      )}
    </>
  )
}

const settingsPlace = { name: 'Settings', href: '#settings', views: [['Settings']] }

function Unfinished() {
  const [opening, setOpening] = useState(false)
  const action = 'rounded-full bg-white px-3 py-1 text-[12px] font-semibold disabled:opacity-50 pointer-coarse:min-h-11 flex items-center'
  return (
    <div className="-mx-4 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 bg-progress px-4 py-2 sm:-mx-10 print:hidden">
      <b className="font-semibold">Setup isn’t finished</b>
      <a href="#setup" className={action}>
        Finish setup
      </a>
      <button
        disabled={opening}
        onClick={() => {
          setOpening(true)
          switchDemo(true).catch(() => setOpening(false))
        }}
        className={action}
      >
        {opening ? 'Opening the demo…' : 'Try with demo data'}
      </button>
    </div>
  )
}

function Gear() {
  return (
    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.9 2.9l-.1-.1a1.7 1.7 0 0 0-2.8 1.2V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-2.8-1.2l-.1.1a2 2 0 1 1-2.9-2.9l.1-.1a1.7 1.7 0 0 0-1.2-2.8H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.2-2.8l-.1-.1a2 2 0 1 1 2.9-2.9l.1.1a1.7 1.7 0 0 0 2.8-1.2V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 2.8 1.2l.1-.1a2 2 0 1 1 2.9 2.9l-.1.1a1.7 1.7 0 0 0 1.2 2.8h.1a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z" />
    </svg>
  )
}

function Dock({ view, places }) {
  const docked = places.slice(0, 4)
  const more = [...places.slice(4), settingsPlace]
  const item = (on) => `flex min-h-11 flex-1 items-center justify-center rounded-[10px] px-1 text-[12px] font-semibold ${on ? 'bg-decide text-progress' : 'text-muted'}`
  const close = () => document.getElementById('more-sections').hidePopover()
  const here = (place) => place.views.some(([name]) => name === view)
  const moreHere = more.find(here)
  return (
    <nav aria-label="Sections" className="fixed inset-x-0 bottom-0 z-20 border-t border-tile-line bg-white/95 px-2 pt-1.5 pb-[max(0.375rem,env(safe-area-inset-bottom))] backdrop-blur sm:hidden print:hidden">
      <div className="flex gap-1">
        {docked.map((place) => (
          <a key={place.name} href={place.href} aria-current={here(place) ? 'page' : undefined} className={item(here(place))}>
            {place.short ?? place.name}
          </a>
        ))}
        {more.length === 1 ? (
          <a href="#settings" className={item(false)}>
            Settings
          </a>
        ) : (
          <button popoverTarget="more-sections" aria-current={moreHere ? 'page' : undefined} className={item(moreHere)}>
            {moreHere?.name ?? 'More'}
          </button>
        )}
      </div>
      <div
        id="more-sections"
        popover="auto"
        className="inset-auto right-2 bottom-[calc(var(--dock)+0.5rem)] left-2 m-0 w-auto rounded-tile bg-white p-2 shadow-[0_16px_40px_-12px_#0006]"
      >
        <div className="grid grid-cols-2 gap-1">
          {more.map((place) => (
            <a key={place.name} href={place.href} onClick={close} aria-current={here(place) ? 'page' : undefined} className={item(here(place))}>
              {place.name}
            </a>
          ))}
        </div>
      </div>
    </nav>
  )
}

export default function App() {
  // a role opens over the view it was opened from; a link straight to one opens it over Find
  const [view, setView] = useState(() => (roleOf() ? 'Roles' : viewOf()))
  const [role, setRole] = useState(roleOf)
  const [opened, setOpened] = useState(false)
  // the role whose application form is open, and the one to record as applied after it. Not in Role, which starts over when the
  // window crosses the width between its two layouts
  const [form, setForm] = useState(null)
  const [recorded, setRecorded] = useState(null)
  const wide = useWide()
  const setup = useSetup()
  const profile = useProfile()
  // until a profile is saved, dates follow this browser's time zone
  useEffect(() => {
    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone
    if (!profile || profile.saved || profile.profile.timezone === timezone) return
    post('/setup/timezone', { timezone })
      .then(reloadProfile)
      .then(() => dispatchEvent(new Event('refresh')), () => {})
  }, [profile])
  const [skipped, setSkipped] = useState(() => Boolean(sessionStorage.getItem('setup-skipped')))
  const wizard = view === 'Setup' || (view === 'Today' && setup?.needed && !skipped)
  const { [view]: View, Settings } = views
  const place = destinationOf(view)
  const switched = place?.views.filter(([, , hidden]) => !hidden) ?? []
  const market = useExtra('market')
  // Market is a destination while it is switched on or open
  const places = destinations.filter((item) => item.name !== 'Market' || market || item === place)
  const [settings, setSettings] = useState(settingsOf)
  const main = useRef(null)
  // a role opens over the view it came from: a page from 640px and a sheet on a phone
  const closeRole = () => (opened ? history.back() : (location.hash = hrefOf(view)))
  const close = () => {
    sessionStorage.setItem('setup-skipped', '1')
    setSkipped(true)
    location.hash = '#today'
  }
  useEffect(() => void document.querySelector('nav [aria-current=page]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' }), [view])
  // the other views' code and data load once the first screen is idle, so switching to one does not wait on the network
  useEffect(() => void idle(() => Object.keys(pages).forEach(load)), [])
  useEffect(() => void (setup && !wizard && idle(() => prepare(market ? [...data, '/insights', '/community'] : data))), [setup && !wizard, market])
  useEffect(() => {
    const title = wizard ? 'Set up' : place && place.name !== view && (switched.length > 1 || !switched.some(([name]) => name === view)) ? `${view} · ${place.name}` : (place?.name ?? view)
    document.title = `${title} · Jobbuffet`
  }, [view, wizard])
  // after a change of page, keyboard and screen reader users start at the new page rather than on the link they left
  useEffect(() => {
    if (document.activeElement.closest('nav, [role=group]')) main.current.focus({ preventScroll: true })
  }, [view])
  useEffect(() => {
    const sync = () => {
      const id = roleOf()
      setRole(id)
      setOpened(Boolean(id))
      if (!id) setView(viewOf())
    }
    addEventListener('hashchange', sync)
    return () => removeEventListener('hashchange', sync)
  }, [])

  useEffect(() => {
    const opened = () => ({ writes: written(), hash: location.hash })
    let before = settingsOf() === undefined ? null : opened()
    const sync = () => {
      const section = settingsOf()
      if (section !== undefined) before ??= opened()
      else if (before !== null) {
        // a link asked before it left; the browser's Back did not
        if (!agreedToClose() && location.hash === before.hash && !mayLeave()) return history.forward()
        if (written() > before.writes) dispatchEvent(new Event('refresh'))
        before = null
      }
      setSettings(section)
    }
    for (const name of ['settings', 'popstate', 'hashchange']) addEventListener(name, sync)
    return () => ['settings', 'popstate', 'hashchange'].forEach((name) => removeEventListener(name, sync))
  }, [])

  // Role has read it by now; opening the role again later starts fresh
  useEffect(() => void (form || setRecorded(null)), [form])
  const id = role && decodeURIComponent(role)
  const roleProps = {
    id,
    onClose: closeRole,
    onApply: (job) => {
      setRecorded(null)
      setForm(job)
    },
    recording: recorded === id,
  }

  return (
    <div className={`mx-auto min-h-screen max-w-[1440px] overflow-x-clip px-4 sm:px-10 sm:pb-12 print:min-h-0 print:p-0 ${wizard ? 'pb-12' : 'pb-[calc(var(--dock)+3rem)]'}`}>
      <a href="#content" onClick={(event) => (event.preventDefault(), main.current.focus())} className="sr-only rounded-full bg-ink px-4 py-2 font-semibold text-white focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50">
        Skip to content
      </a>
      {setup?.demo.on && <Demo leave={setup.demo.leave} />}
      {setup?.needed && !wizard && <Unfinished />}
      <header className="flex items-center gap-3 py-3 sm:py-4 lg:h-[72px] lg:py-0 print:hidden">
        <a href="#today" className="mr-auto flex items-center gap-2 rounded-md text-[20px] font-black tracking-[-0.04em] lg:mr-4">
          <img src={icon} alt="" className="size-8" />
          Jobbuffet
        </a>
        {!wizard && (
          <nav aria-label="Sections" className="mr-auto hidden gap-1 overflow-x-auto sm:flex">
            {places.map((item) => (
              <a
                key={item.name}
                href={item.href}
                aria-current={item === place ? 'page' : undefined}
                className={`flex min-h-10 items-center rounded-[10px] px-3.5 font-semibold whitespace-nowrap transition-colors ${
                  item === place ? 'bg-decide text-progress' : 'text-muted hover:bg-ink/[0.06] hover:text-ink'
                }`}
              >
                {item.name}
              </a>
            ))}
          </nav>
        )}
        <div className="flex items-center gap-2 text-muted">
          {!wizard && <Talk tab={view} />}
          <time className="hidden xl:inline">{new Date().toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', timeZone: zone() })}</time>
          <a
            href="#settings"
            aria-label="Settings"
            aria-haspopup="dialog"
            className={`flex size-10 items-center justify-center rounded-[10px] transition-colors hover:bg-ink/[0.06] hover:text-ink ${settings === undefined ? '' : 'bg-decide text-progress'}`}
          >
            <Gear />
          </a>
        </div>
      </header>
      <main id="content" ref={main} tabIndex={-1} className="outline-none">
        {wizard ? (
          setup && <Setup setup={setup} close={close} />
        ) : role && wide ? (
          <Boundary key={role} tab="This role">
            {!form && <Role {...roleProps} />}
          </Boundary>
        ) : (
          <>
            {switched.length > 1 && (
              <Segmented
                label={place.name}
                value={view}
                options={switched.map(([name, href, , label = name]) => ({ value: name, label, href }))}
                className="mb-4 w-fit max-w-full print:hidden"
              />
            )}
            <Boundary key={view} tab={view}>
              <Suspense>
                <View />
              </Suspense>
            </Boundary>
          </>
        )}
      </main>
      {role && !wizard && !wide && !form && <Role key={role} {...roleProps} />}
      {form && (
        <Apply
          job={form}
          onClose={() => {
            setForm(null)
            dispatchEvent(new Event('refresh'))
          }}
          onApplied={() => {
            setRecorded(form.id)
            setForm(null)
            dispatchEvent(new Event('refresh'))
          }}
        />
      )}
      {settings !== undefined && (
        <Suspense>
          <Settings section={settings} />
        </Suspense>
      )}
      {!wizard && <Dock view={view} places={places} />}
      <Dictation />
    </div>
  )
}

import { useEffect, useState } from 'react'

// Each entry of the browser's history keeps how far its page was scrolled and what its view was showing, so Back returns to the
// same place
const write = (change) => history.replaceState({ ...history.state, ...change }, '')
const scrolls = new Map(JSON.parse(sessionStorage.getItem('scrolls') ?? '[]'))
const page = () => location.hash.split('?')[0]
let entry, shown, returning

// a view fills in after its data arrives, so the place is asked for until the page is long enough, or until the person moves it
function comeBack(y) {
  returning?.()
  const started = Date.now()
  let live = true
  const stop = () => {
    live = false
    returning = null
    moves.forEach((name) => removeEventListener(name, stop))
  }
  const moves = ['wheel', 'touchstart', 'pointerdown', 'keydown']
  moves.forEach((name) => addEventListener(name, stop, { passive: true }))
  returning = stop
  const step = () => {
    if (!live) return
    scrollTo(0, y)
    const spent = Date.now() - started
    if (spent < 500 || (Math.abs(scrollY - y) > 1 && spent < 10000)) requestAnimationFrame(step)
    else stop()
  }
  step()
}

// whether Back is on its way to a place further down the page, so a view draws all of a list at once
export const comingBack = () => Boolean(returning) && scrolls.get(entry) > 0

function arrive() {
  const from = shown
  shown = page()
  if (history.state?.place) {
    entry = history.state.place
    return comeBack(scrolls.get(entry) ?? 0)
  }
  entry = `${Date.now()}-${Math.random()}`
  write({ place: entry })
  // a phone shows a role over the page it came from, which stays where it is
  if (from !== undefined && from !== shown && !(shown.startsWith('#role/') && innerWidth < 640)) returning?.(), scrollTo(0, 0)
}

history.scrollRestoration = 'manual'
arrive()
addEventListener('popstate', arrive)
addEventListener('scroll', () => returning || scrolls.set(entry, scrollY), { passive: true })
addEventListener('pagehide', () => sessionStorage.setItem('scrolls', JSON.stringify([...scrolls].slice(-50))))

// state a view gets back when Back opens it again
export function useKept(name, initial) {
  const [value, setValue] = useState(() => history.state?.[name] ?? initial)
  useEffect(() => {
    const sync = () => history.state && name in history.state && setValue(history.state[name])
    addEventListener('popstate', sync)
    return () => removeEventListener('popstate', sync)
  }, [name])
  return [
    value,
    (next) => {
      write({ [name]: next })
      setValue(next)
    },
  ]
}

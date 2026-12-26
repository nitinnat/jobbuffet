import { useEffect, useState } from 'react'
import { get } from './api'
import { number } from './terms'

// whether the person has acted on a role, in Today or Find, since the page loaded
let acted = false

// Follows the first scan, which adds roles as it runs. The list fills by itself until the person acts on a role; from then on the
// roles left on the screen stay where they are, and later ones wait behind a button. Afterwards the line stays, so nothing under
// it moves
export function useFirstScan(path, { data, show }, { acting, left }) {
  acted ||= acting
  const held = acted && left
  const [scan, setScan] = useState(null)
  const [next, setNext] = useState(null)
  const running = Boolean(data) && !data.checked
  useEffect(() => {
    if (!running) return
    let live = true
    const look = () =>
      get('/health').then(
        (health) => {
          setScan(health.scan)
          if (health.first !== data.first || health.checked)
            get(path).then((found) => {
              if (!live) return
              show(held ? { ...found, jobs: data.jobs } : found)
              setNext(held ? found : null)
            }, () => {})
        },
        () => {},
      )
    look()
    const timer = setInterval(look, 1500)
    return () => {
      live = false
      clearInterval(timer)
    }
  }, [running, data, held, path, show])
  const known = new Set(data?.jobs.map((job) => job.id))
  const added = next?.jobs.filter((job) => !known.has(job.id)).length ?? 0
  const update = () => {
    show(next)
    setNext(null)
  }
  // roles held back show once nothing is left on the screen
  useEffect(() => {
    if (next && !held) update()
  }, [next, held])
  return { scan, running, added, update }
}

export const boardsRead = (scan) => (scan?.total ? `${scan.done} of ${scan.total} boards` : '')
export const stillLooking = (scan) => ['Still looking', boardsRead(scan)].filter(Boolean).join(' · ')

export function ShowNew({ added, update }) {
  return (
    added > 0 && (
      <button onClick={update} className="tap font-semibold text-ink underline decoration-pill underline-offset-2 hover:decoration-ink">
        Show {number(added)} new
      </button>
    )
  )
}

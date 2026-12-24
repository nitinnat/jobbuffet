import { useEffect, useRef, useState } from 'react'
import { get, post, reasonOf, reloadSearches, useProfile, useMarkets, useResource, useSearches } from './api'
import { input, Notice } from './Modal'
import { addressOf, countNew } from './search'
import { dayOf, short } from './stages'
import { number } from './terms'
import { Button, Label, Sheet, Tile } from './ui/bento'

const clock = (at) => new Date(at).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })

export function Name({ title, start, onSave, onClose }) {
  const [name, setName] = useState(start)
  const [error, setError] = useState(null)
  const [saving, setSaving] = useState(false)
  const field = useRef(null)
  // the dialog opens on its Close button
  useEffect(() => field.current.select(), [])
  return (
    <Sheet label={title} onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          setError(null)
          setSaving(true)
          onSave(name.trim()).then(onClose, (failure) => {
            setSaving(false)
            // the demo says so itself
            if (failure.body?.error === 'demo') onClose()
            else setError(reasonOf(failure) ?? 'Couldn’t save it. Try again.')
          })
        }}
        className="flex flex-col gap-3"
      >
        <label className="flex flex-col gap-1.5 font-semibold">
          Name
          <input ref={field} required maxLength={60} value={name} onChange={(event) => setName(event.target.value)} className={input} />
        </label>
        <Notice>{error}</Notice>
        <Button type="submit" disabled={saving || !name.trim()} className="self-end">
          Save
        </Button>
      </form>
    </Sheet>
  )
}

function Matches({ searches, done }) {
  const feed = useResource('/feed')
  const { reload } = feed
  const markets = useMarkets()
  const profile = useProfile()
  const checked = feed.data?.checked
  // the hourly scan ends while Today is open
  useEffect(() => {
    if (!checked) return
    const timer = setInterval(() => get('/health').then((health) => health.checked !== checked && reload(), () => {}), 60000)
    return () => clearInterval(timer)
  }, [checked, reload])
  if (!feed.data || !profile) return null
  const statusOf = (job) => done[job.id] ?? job.status
  const found = searches.map((search) => ({ search, count: countNew(feed.data, search, markets, statusOf) })).filter(({ count }) => count)
  if (!found.length) return null
  return (
    <section aria-labelledby="new-matches">
      <div className="mb-2 flex items-baseline justify-between gap-3 px-1">
        <Label as="h2" id="new-matches">
          Saved searches
        </Label>
        <span className="text-meta text-muted tabular-nums">Checked {dayOf(checked) === dayOf(new Date().toISOString()) ? '' : `${short(checked)}, `}{clock(checked)}</span>
      </div>
      <div className="grid grid-cols-2 gap-3">
        {found.map(({ search, count }) => (
          <Tile key={search.id} as="a" href={addressOf(search.filters, search.id)} className="flex min-w-0 flex-col justify-between gap-2 transition-colors hover:bg-page">
            <span className="line-clamp-2 font-semibold break-words">{search.name}</span>
            <span className="text-heading font-black tracking-[-0.03em] tabular-nums">{number(count)} new</span>
          </Tile>
        ))}
      </div>
    </section>
  )
}

// the saved searches with new matches, on Today; nothing at all without one
export default function Searches({ done }) {
  const searches = useSearches()
  useEffect(() => void reloadSearches().catch(() => {}), [])
  return searches?.length ? <Matches searches={searches} done={done} /> : null
}

export const saveSearch = (item, id) => post(id ? `/searches/${id}` : '/searches', item).then((all) => reloadSearches().then(() => all))

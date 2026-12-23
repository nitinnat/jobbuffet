import { useEffect, useRef, useState } from 'react'

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)
const stored = (key) => JSON.parse(localStorage.getItem('draft:' + key) ?? 'null')
export const hasDraft = (key) => localStorage.getItem('draft:' + key) !== null

// warns before the page unloads while there are unsaved changes; `leave()` asks before an in-app action that drops them
export function useUnsaved(dirty, message = 'Discard your unsaved changes?') {
  useEffect(() => {
    if (!dirty) return
    const warn = (event) => event.preventDefault()
    addEventListener('beforeunload', warn)
    return () => removeEventListener('beforeunload', warn)
  }, [dirty])
  return { leave: () => !dirty || confirm(message) }
}

// an edit of `saved` kept in this browser under `key` until it is saved or discarded, so closing a drawer or switching
// to another item keeps it; mount one per key
export function useDraft(key, saved) {
  const [draft, setDraft] = useState(() => stored(key))
  const restored = useRef(draft !== null && !same(draft, saved))
  const dirty = draft !== null && !same(draft, saved)
  useEffect(() => {
    if (dirty) {
      localStorage.setItem('draft:' + key, JSON.stringify(draft))
      return
    }
    localStorage.removeItem('draft:' + key)
    restored.current = false
    if (draft !== null) setDraft(null)
  }, [key, draft, dirty])
  return {
    value: dirty ? draft : saved,
    set: (change) => setDraft((current) => (typeof change === 'function' ? change(current ?? saved) : change)),
    dirty,
    restored: dirty && restored.current,
    discard: () => setDraft(null),
  }
}

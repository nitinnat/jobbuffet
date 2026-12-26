import { useSyncExternalStore } from 'react'

export const stored = 'resume-editor-draft'

// edits are kept in this browser until they are published, so only it knows of them
export function keepDraft(key, draft) {
  draft ? localStorage.setItem(key, JSON.stringify(draft)) : localStorage.removeItem(key)
  dispatchEvent(new Event('drafts'))
}
const subscribe = (changed) => {
  addEventListener('drafts', changed)
  addEventListener('storage', changed)
  return () => {
    removeEventListener('drafts', changed)
    removeEventListener('storage', changed)
  }
}

// the target whose copy for this role has unpublished edits, or null
export const useUnpublished = (posting) =>
  useSyncExternalStore(subscribe, () => {
    for (const key of Object.keys(localStorage)) {
      const copy = key.startsWith(`${stored}:`) && new URLSearchParams(key.slice(stored.length + 1))
      if (copy && copy.get('posting') === posting) return copy.get('target')
    }
    return null
  })

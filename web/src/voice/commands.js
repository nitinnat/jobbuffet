import { useEffect, useRef } from 'react'

export const slug = (tab) => tab.normalize('NFD').replace(/[^a-z]/gi, '').toLowerCase()
export const verdictOf = { save_role: 'save', pass_role: 'pass', mark_applied: 'apply' }

// what the open view shows, sent with each command so "this role" names something
export const context = {}
const views = new Set()
let pending = null

// a command waits, for a few seconds, for a view that handles it, so it can switch tabs and act in the new one
export function send(command) {
  pending = { ...command, sent: Date.now() }
  views.forEach((check) => check())
}

// handlers get the slots and the whole command; one returns false while its data is still loading, to be asked again
export function useCommands(handlers, shown) {
  const latest = useRef(handlers)
  latest.current = handlers
  const check = useRef(() => {
    if (pending && Date.now() - pending.sent > 10000) pending = null
    const run = pending && latest.current[pending.handler]
    if (run && run(pending.slots, pending) !== false) pending = null
  }).current
  useEffect(() => {
    views.add(check)
    return () => void views.delete(check)
  }, [])
  useEffect(() => {
    check()
    Object.assign(context, shown)
    return () => Object.keys(shown).forEach((key) => delete context[key])
  })
}

import { useRef, useState } from 'react'
import { get, post, reasonOf } from './api'

// long enough to read the reasons for a pass and pick one
export const undoWindow = 10000
const reinstate = (job) => post('/decision', { key: job.key, action: 'restore' })
const remove = (job, version) => post('/leads', { id: job.id, version, deleted: true })
const fields = ({ score, factors, sponsor, reasons, caveat, key, version, lead, judge, ruleScore, rank, status, research, ...job }) => job
const save = (job) => post('/leads', { ...fields(job), stage: 'Saved' }).then(() => 1)
const address = (job, route) => `/leads/${encodeURIComponent(job.id)}/${route}`
// one request creates the lead if needed and records the application; resending the same requestId after a lost
// response changes nothing, and undo withdraws only what that request recorded, including the résumé kept with it. Recorded today without choosing a
// résumé, it keeps the one tailored for the role when that can be built; a past date keeps none
const apply = (job, { at, lead, resume = at ? null : 'auto' } = {}) => {
  const requestId = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
  const send = () => post(address(job, 'apply'), { requestId, at, version: lead?.version, job: fields(job), resume })
  return send()
    .catch((error) => (error.status ? Promise.reject(error) : send()))
    .then(({ version }) => ({ requestId, version }))
}
export const verbs = {
  pass: {
    done: 'Passed',
    text: 'Passed on',
    save: (job, { reason } = {}) => post('/decision', { key: job.key, action: 'pass', reason }),
    undo: reinstate,
  },
  save: { done: 'Saved', text: 'Saved', save, undo: remove },
  apply: { done: 'Applied', text: 'Applied to', save: apply, undo: (job, receipt) => post(address(job, 'undo'), receipt) },
}

// Pass, save and apply with an undo toast, shared by Today and All roles. onAct runs as a verdict is recorded, onReturn when
// a failed save or an undo hands the role back, and onChange once a save or undo has landed. A restored role is recorded as
// null, so undoing a later verdict puts back exactly what was there.
export function useVerdicts({ where, onAct, onReturn, onChange }) {
  const [done, setDone] = useState({})
  const [toasts, setToasts] = useState([])
  const ids = useRef(0)
  const locked = useRef(false)
  // refs, not state: a key handler bound by an earlier render must still see the newest toast and its reason chain
  const latest = useRef(toasts)
  const chains = useRef({})
  latest.current = toasts

  const dismiss = (id) => setToasts((all) => all.filter((toast) => toast.id !== id))
  // anything else that can be taken back, with the same undo
  const offer = (text, revert) => setToasts((all) => [...all, { id: ++ids.current, text, saved: true, revert }])
  const say = (text) => setToasts((all) => [...all, { id: ++ids.current, text }])
  const notify = (error) => setToasts((all) => [...all, { id: ++ids.current, error }])
  const restore = (job, previous) => {
    setDone(({ [job.id]: _, ...rest }) => (previous === undefined ? rest : { ...rest, [job.id]: previous }))
    if (!previous) onReturn?.(job)
  }

  function act(kind, job, options) {
    if (!job || locked.current) return
    const id = ++ids.current
    const previous = done[job.id]
    locked.current = true
    const saved = verbs[kind].save(job, options)
    onAct?.(job, kind, previous)
    setDone((all) => ({ ...all, [job.id]: verbs[kind].done }))
    setToasts((all) => [...all, { id, kind, job, saved, options, previous }])
    setTimeout(() => (locked.current = false), 550)
    saved.then(onChange, (error) => {
      restore(job, previous)
      setToasts((all) => [
        ...all.filter((toast) => toast.id !== id),
        ...(error.body?.error === 'demo' ? [] : [{ id, error: kind === 'apply' && reasonOf(error) ? `${job.company} was not recorded: ${reasonOf(error)}` : `Couldn’t save ${job.company}. It is back in ${where}.` }]),
      ])
    })
  }

  function undo(toast = latest.current.findLast((item) => item.saved)) {
    if (!toast) return
    if (toast.revert) return (dismiss(toast.id), void toast.revert().catch(() => notify('Couldn’t undo that.')))
    const { job, kind, options, previous } = toast
    const saved = chains.current[toast.id] ?? toast.saved
    dismiss(toast.id)
    saved
      .then((receipt) => verbs[kind].undo(job, receipt, options))
      .then(
        () => {
          restore(job, previous)
          onChange?.()
        },
        () => notify(`Couldn’t undo ${job.company}.`),
      )
  }

  // the reason is re-posted after the pass lands, and undo waits for the chain so the restore always lands last
  function reason(toast, text) {
    const saved = chains.current[toast.id] ?? toast.saved
    const noted = saved.then(() => verbs.pass.save(toast.job, { reason: text }))
    chains.current[toast.id] = noted.then(() => saved, () => saved)
    return noted
  }

  const reopen = (job) =>
    reinstate(job).then(
      () => {
        setDone((all) => ({ ...all, [job.id]: null }))
        onChange?.()
      },
      () => notify(`Couldn’t restore ${job.company}.`),
    )

  // a saved role goes back to the list. One with more history than being saved is removed in Applications, which asks first
  async function unsave(job) {
    const lead = (await get('/leads').catch(() => [])).find((row) => row.id === job.id || row.link?.id === job.id)
    if (!lead) return notify(`Couldn’t unsave ${job.company}.`)
    if (lead.events?.length > 1 || lead.interviews?.length) return void (location.hash = `#applications?lead=${encodeURIComponent(lead.id)}`)
    const { version, events, interviews, ...kept } = lead
    const mark = (status) => {
      setDone((all) => ({ ...all, [job.id]: status }))
      onChange?.()
    }
    return remove(lead, version ?? 0).then(
      () => {
        mark(null)
        offer(`Unsaved ${job.company}`, () => post('/leads', kept).then(() => mark(verbs.save.done)))
      },
      (error) => error.body?.error === 'demo' || notify(`Couldn’t unsave ${job.company}.`),
    )
  }

  return { done, toasts, act, undo, unsave, offer, say, dismiss, notify, reason, reopen, locked }
}

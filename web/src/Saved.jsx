import { useEffect, useRef, useState } from 'react'
import { input } from './Modal'

// one save at a time, in order, so each one starts from what the last one wrote
export function useQueue() {
  const tail = useRef(Promise.resolve())
  return (run) => (tail.current = tail.current.catch(() => {}).then(run))
}

// the same for picks of which only the last counts: one overtaken while it waited is not sent, and answers undefined
export function useLatest() {
  const queue = useQueue()
  const latest = useRef(0)
  return (run) => {
    const mine = ++latest.current
    const last = () => mine === latest.current
    return queue(() => (last() ? run() : undefined)).then(
      (found) => (last() ? found : undefined),
      (error) => (last() ? Promise.reject(error) : undefined),
    )
  }
}

// whether a window may close: false when something in it is not saved and the user chose to stay
export const mayLeave = () => dispatchEvent(new Event('leaving', { cancelable: true }))

// asks before leaving with changes that are not saved, by an in-app link, by closing Settings or by closing the tab
export function useLeaveGuard(dirty, message = 'You have changes that are not saved. Leave anyway?') {
  useEffect(() => {
    if (!dirty) return
    const unload = (event) => event.preventDefault()
    const click = (event) => {
      const link = event.target.closest?.('a[href^="#"]')
      if (link && !confirm(message)) {
        event.preventDefault()
        event.stopPropagation()
      }
    }
    const leaving = (event) => !confirm(message) && event.preventDefault()
    addEventListener('beforeunload', unload)
    addEventListener('leaving', leaving)
    document.addEventListener('click', click, true)
    return () => {
      removeEventListener('beforeunload', unload)
      removeEventListener('leaving', leaving)
      document.removeEventListener('click', click, true)
    }
  }, [dirty, message])
}

export function Status({ state, className = '' }) {
  if (!state) return null
  return (
    <span role="status" className={`inline-flex items-center gap-1.5 text-[12px] font-medium whitespace-nowrap ${state === 'error' ? 'text-[#b45309]' : 'text-muted'} ${className}`}>
      {state === 'saved' && <i className="size-1.5 rounded-full bg-lime" />}
      {state === 'saving' ? 'Saving…' : state === 'saved' ? 'Saved' : 'Not saved'}
    </span>
  )
}

export function FieldError({ id, children }) {
  return (
    children && (
      <p id={id} role="alert" className="mt-1.5 text-[12px] font-medium text-[#b45309]">
        {children}
      </p>
    )
  )
}

// a text field that saves itself when it loses focus or on Enter, and on unmount if it still holds an edit;
// parse turns the text into the value to save, or throws an Error whose message shows under the field
export function AutoInput({ value, save, parse = (text) => text.trim(), format = (stored) => stored ?? '', label, className = '', ...props }) {
  const [text, setText] = useState(() => format(value))
  const [state, setState] = useState(null)
  const [error, setError] = useState(null)
  const pending = useRef(null)
  const id = useRef(`field-${Math.random().toString(36).slice(2)}`).current
  useEffect(() => {
    if (pending.current === null) setText(format(value))
  }, [value])
  const commit = () => {
    if (pending.current === null) return
    const typed = pending.current
    let parsed
    try {
      parsed = parse(typed)
    } catch (problem) {
      setState('error')
      return setError(problem.message)
    }
    pending.current = null
    setState('saving')
    setError(null)
    return save(parsed).then(
      () => setState('saved'),
      (problem) => {
        pending.current = typed
        setState('error')
        setError(problem.message)
      },
    )
  }
  const flush = useRef(commit)
  flush.current = commit
  useEffect(() => () => flush.current(), [])
  useLeaveGuard(state === 'error')
  return (
    <span className="block">
      <span className="flex items-center gap-2">
        <input
          value={text}
          onChange={(event) => {
            pending.current = event.target.value
            setText(event.target.value)
            setState(null)
          }}
          onBlur={commit}
          onKeyDown={(event) => event.key === 'Enter' && (event.preventDefault(), commit())}
          aria-label={label}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? id : undefined}
          className={`${input} ${error ? 'shadow-[inset_0_0_0_1.5px_#b45309]' : ''} ${className}`}
          {...props}
        />
        <Status state={state} />
      </span>
      <FieldError id={id}>{error}</FieldError>
    </span>
  )
}

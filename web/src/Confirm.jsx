import { useState } from 'react'

const link = 'font-semibold underline decoration-pill underline-offset-2 hover:decoration-ink'

// a destructive action asks inline before it runs: the trigger turns into the question with Keep and the action
export default function Confirm({ question, action, onConfirm, className = 'font-medium text-muted hover:text-ink', children }) {
  const [asking, setAsking] = useState(false)
  if (!asking)
    return (
      <button type="button" onClick={() => setAsking(true)} className={className}>
        {children}
      </button>
    )
  return (
    <span role="group" aria-label={question} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px]">
      <span className="text-muted">{question}</span>
      <button type="button" autoFocus onClick={() => setAsking(false)} className={link}>
        Keep
      </button>
      <button type="button" onClick={() => (setAsking(false), onConfirm())} className={`${link} text-red-700`}>
        {action}
      </button>
    </span>
  )
}

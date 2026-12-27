import { useState } from 'react'
import { post } from './api'

const back = 'flex-none rounded-full bg-white px-3 py-1.5 text-[12px] font-semibold text-ink shadow-card transition-colors hover:bg-page disabled:opacity-60'

// the bullets a target's or a role's résumé had no room for, or that an older version left out, each with a way back
export default function LeftOut({ id, lines, copy, base, onSaved, className = '' }) {
  // the version a line is being put back into: it is busy until the next one is here
  const [sent, setSent] = useState(null)
  const putting = sent !== null && sent === base
  const [problem, setProblem] = useState(null)
  if (!lines?.length) return null
  const put = (keys) => {
    setSent(base)
    setProblem(null)
    post('/document/copy', { ...copy, base, put: keys }).then(onSaved, (error) => {
      setSent(null)
      setProblem(error.status === 409 ? 'This résumé changed elsewhere. Reload the page.' : error.body?.violations?.join(' ') ?? 'Couldn’t save. Try again.')
    })
  }
  return (
    <details id={id} className={`rounded-xl bg-amber-50 text-[12.5px] text-amber-900 ring-1 ring-amber-200 ${className}`}>
      <summary className="cursor-pointer px-3.5 py-2.5 font-semibold">
        {lines.length} {lines.length === 1 ? 'line' : 'lines'} left out
      </summary>
      <div className="border-t border-amber-200 px-3.5 pb-2">
        {problem && (
          <p role="alert" className="pt-2.5 font-semibold">
            {problem}
          </p>
        )}
        {Object.entries(Object.groupBy(lines, (line) => line.under)).map(([job, group]) => (
          <section key={job} className="pt-2.5">
            {job && <h4 className="font-semibold">{job}</h4>}
            <ul>
              {group.map((line) => (
                <li key={line.key} className="flex items-start gap-3 py-1.5">
                  <p className="min-w-0 flex-1 leading-[1.45] break-words text-ink">{line.text}</p>
                  <button type="button" onClick={() => put([line.key])} disabled={putting} aria-label={`Put back: ${line.text}`} className={back}>
                    Put back
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))}
        {lines.length > 1 && (
          <button type="button" onClick={() => put(lines.map((line) => line.key))} disabled={putting} className={`${back} my-2`}>
            Put all back
          </button>
        )}
      </div>
    </details>
  )
}

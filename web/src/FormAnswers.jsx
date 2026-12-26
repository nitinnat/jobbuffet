import { useState } from 'react'
import { Copy } from './Answers'
import { saveStatus, useImmigration, useResource } from './api'
import { input, Notice } from './Modal'
import { heading } from './ui'

// the questions a work authorization answers, with the choice that answers them here and everywhere else
const legal = ['authorization', 'sponsorship']

function Unanswered({ questions, statuses, onSaved }) {
  const [state, setState] = useState(null)
  return (
    <li className="py-3">
      {questions.map((item) => (
        <p key={item.key} className="text-[12px] text-muted">
          {item.label}
        </p>
      ))}
      <select
        value=""
        disabled={state === 'saving'}
        onChange={(event) => {
          setState('saving')
          saveStatus(event.target.value).then(onSaved, () => setState('failed'))
        }}
        aria-label="Work authorization"
        className={`${input} mt-1.5 max-w-80 bg-white`}
      >
        <option value="">Choose a status</option>
        {statuses.map((item) => (
          <option key={item.key} value={item.key}>
            {item.label}
          </option>
        ))}
      </select>
      <div className="mt-2 empty:hidden">
        <Notice>{state === 'failed' && 'Couldn’t save that. Try again.'}</Notice>
      </div>
    </li>
  )
}

export default function FormAnswers() {
  const { data, error, retry, reload } = useResource('/form-answers')
  const immigration = useImmigration()
  const empty = data?.filter((item) => !item.text) ?? []
  const unanswered = immigration?.set === false ? empty.filter((item) => legal.includes(item.key)) : []
  const missing = empty.filter((item) => !unanswered.includes(item))

  return (
    <section aria-labelledby="form-answers-title" className="mt-3">
      <h3 id="form-answers-title" className={heading}>
        Form answers
      </h3>
      {error ? (
        <p role="alert" className="mt-3 text-[12.5px] text-muted">
          Couldn’t load the form answers.{' '}
          <button onClick={retry} className="font-medium text-ink underline underline-offset-2">
            Try again
          </button>
        </p>
      ) : !data ? (
        <div aria-busy="true" aria-label="Loading form answers" className="skeleton mt-3 h-40 rounded-[16px]" />
      ) : (
        <ul className="mt-3 divide-y divide-line rounded-[16px] bg-white px-4 shadow-card">
          {unanswered.length > 0 && <Unanswered questions={unanswered} statuses={immigration.statuses} onSaved={reload} />}
          {data
            .filter((item) => item.text)
            .map((item) => (
              <li key={item.key} className="flex items-center gap-3 py-3">
                <div className="min-w-0 flex-1">
                  <p className="text-[12px] text-muted">{item.label}</p>
                  <p className="mt-0.5 text-[13.5px] leading-[1.45] break-words">{item.text}</p>
                </div>
                <Copy text={item.text} label={item.label} />
              </li>
            ))}
          {missing.length > 0 && (
            <li className="py-3 text-[12px] text-muted">
              Not set: {missing.map((item) => item.label.toLowerCase()).join(', ')}.{' '}
              <a href="#settings" className="font-semibold text-ink underline decoration-pill underline-offset-2">
                Add them in Settings
              </a>
            </li>
          )}
        </ul>
      )}
    </section>
  )
}

import { useState } from 'react'
import { Copy } from './Answers'
import { useResource } from './api'
import { useForm } from './Apply'
import { quiet } from './Modal'
import { usePreferences } from './Preferences'
import { heading } from './ui'

function Row({ label, text, suggested, children }) {
  return (
    <li className="flex items-center gap-3 py-3">
      <div className="min-w-0 flex-1">
        <p className="text-[12px] text-muted">
          {label}
          {suggested && <span className="ml-1.5 inline-block rounded-full bg-page px-2 py-0.5 text-[11px] font-medium">Suggested</span>}
        </p>
        <p className="mt-0.5 text-[13.5px] leading-[1.45] break-words">{text}</p>
      </div>
      {children}
      <Copy text={text} label={label} />
    </li>
  )
}

function Suggested({ item, onSaved }) {
  const { save } = usePreferences()
  const [state, setState] = useState(null)
  return (
    <>
      {state === 'failed' && (
        <span role="alert" className="text-[12px] font-medium text-amber-800">
          Not saved
        </span>
      )}
      <button
        disabled={state === 'saving'}
        aria-label={`Save ${item.label}`}
        onClick={() => {
          setState('saving')
          save((latest) => ({ answers: { ...latest.answers, [item.key]: item.text } })).then(onSaved, () => setState('failed'))
        }}
        className={`${quiet} flex-none py-1.5 text-[12.5px] disabled:opacity-50`}
      >
        Save
      </button>
    </>
  )
}

export default function FormAnswers({ id }) {
  const { data, error, retry, reload } = useResource('/form-answers')
  const person = useResource('/form-answers/person')
  // Fill enters these where it can
  const form = useForm(id)
  const missing = data?.filter((item) => !item.text) ?? []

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
          {!form && person.data?.map((item) => <Row key={item.text} {...item} />)}
          {data
            .filter((item) => item.text)
            .map((item) => (
              <Row key={item.key} label={item.label} text={item.text} suggested={!item.saved}>
                {!item.saved && <Suggested item={item} onSaved={reload} />}
              </Row>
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

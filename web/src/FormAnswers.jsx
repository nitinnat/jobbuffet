import { Copy } from './Answers'
import { useResource } from './api'

const heading = 'text-[11px] font-medium tracking-[0.1em] text-muted uppercase'

export default function FormAnswers() {
  const { data, error, retry } = useResource('/form-answers')
  const missing = data?.filter((item) => !item.text) ?? []

  return (
    <section aria-labelledby="form-answers-title" className="mt-3">
      <h3 id="form-answers-title" className={heading}>
        Form answers
      </h3>
      <p className="mt-1 text-[12px] text-muted">The questions every application form asks. Copy each into the form.</p>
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

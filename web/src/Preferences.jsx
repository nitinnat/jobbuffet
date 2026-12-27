import { useState } from 'react'
import { get, post, reloadExtras, reloadImmigration, useImmigration, useResource } from './api'
import { input } from './Modal'
import { AutoInput, FieldError, Status, useQueue } from './Saved'
import { Row } from './Targets'
import { today } from './stages'
import { Failure, Segmented } from './ui'
import { Tile } from './ui/bento'

const messages = {
  goal: 'Use a whole number from 1 to 30.',
  followUpDays: 'Use a whole number of days from 1 to 30.',
  schools: 'Name up to 5 schools, separated by commas.',
  answers: 'Keep each answer under 500 characters.',
  secContact: 'Write a name and an email address, such as Jane Doe jane@example.com.',
  immigration: 'Choose a status from the list.',
  priorityDate: 'Use a real date.',
  i140ApprovedOn: 'Use a date up to today.',
  lastDayEmployed: 'Use a real date.',
  optEndDate: 'Use a real date.',
}
const examples = { start: 'e.g. Two weeks after an offer', notice: 'e.g. Two weeks', location: 'e.g. City, State', relocation: 'e.g. Yes, anywhere in the US', salary: 'e.g. $X base' }
const whole = (text) => {
  if (!/^\d+$/.test(text.trim())) throw Error('Use a whole number.')
  return Number(text)
}

// each change is saved on its own, over the latest file, so two sections saving at once never collide; one that adds to a
// field is a function of that file
export function usePreferences() {
  const stored = useResource('/preferences')
  const queue = useQueue()
  const save = (patch) =>
    queue(() =>
      get('/preferences')
        .then((latest) => post('/preferences', { version: latest.version ?? 0, ...(typeof patch === 'function' ? patch(latest) : patch) }))
        .then(stored.reload, (error) => {
          throw Error(messages[error.body?.error?.split(' ')[0]] ?? 'Couldn’t save that. Try again.')
        }),
    )
  return { ...stored, save }
}

function Loading({ what, retry, error }) {
  return error ? (
    <Tile>
      <Failure what={what} retry={retry} />
    </Tile>
  ) : (
    <div aria-busy="true" aria-label={`Loading ${what}`} className="skeleton h-56 rounded-[20px]" />
  )
}

function Heading({ id, title }) {
  return (
    <h2 id={id} className="text-heading font-black tracking-[-0.03em]">
      {title}
    </h2>
  )
}

export function WorkAuthorization() {
  const preferences = usePreferences()
  const immigration = useImmigration()
  const [state, setState] = useState(null)
  if (!preferences.data || !immigration) return <Loading what="work authorization" retry={preferences.retry} error={preferences.error} />

  const value = { status: '', i140Approved: false, priorityDate: '', optEndDate: '', ...preferences.data.immigration }
  const status = immigration.statuses.find((item) => item.key === value.status)
  const set = (patch) => {
    setState({ state: 'saving' })
    return preferences.save(patch).then(
      () => {
        setState({ state: 'saved' })
        reloadImmigration()
      },
      (error) => setState({ state: 'error', message: error.message }),
    )
  }
  const detail = (patch) => set({ immigration: { status: value.status, ...patch } })
  const date = (name, label, stored, save, max) => (
    <label className="block">
      <span className="block text-[12px] text-muted">{label}</span>
      <input
        type="date"
        max={max}
        defaultValue={stored ?? ''}
        // a year being typed reads as one long ago; an emptied or half-typed date waits until the field is left
        onChange={(event) => event.target.value >= '2000' && save({ [name]: event.target.value })}
        onBlur={(event) => event.target.value !== (stored ?? '') && save({ [name]: event.target.value })}
        className={`${input} mt-1 max-w-48`}
      />
    </label>
  )

  return (
    <Tile aria-labelledby="work-title">
      <Heading id="work-title" title="Work authorization" />
      <div className="mt-3">
        <Row label={<>Status <Status state={state?.state} className="ml-2" /></>} name="status" hint={status && `What an employer must do: ${status.employer}`}>
          <select
            value={value.status}
            onChange={(event) => detail({ status: event.target.value })}
            aria-label="Work authorization"
            className={`${input} max-w-80 bg-white`}
          >
            {!value.status && <option value="">Not set: no sponsorship assumed</option>}
            {immigration.statuses.map((item) => (
              <option key={item.key} value={item.key}>
                {item.label}
              </option>
            ))}
          </select>
          {value.status === 'h1b_transfer' && (
            <div className="mt-3 flex flex-wrap items-end gap-x-5 gap-y-3">
              <label className="flex min-h-9 items-center gap-2">
                <input type="checkbox" className="size-4 accent-ink" checked={value.i140Approved} onChange={(event) => detail({ i140Approved: event.target.checked })} />
                I-140 approved
              </label>
              {value.i140Approved && date('i140ApprovedOn', 'I-140 approval date', preferences.data.i140ApprovedOn, set, today())}
              {date('priorityDate', 'Priority date', value.priorityDate, detail)}
            </div>
          )}
          {value.status === 'opt' && <div className="mt-3">{date('optEndDate', 'OPT end date', value.optEndDate, detail)}</div>}
          {immigration.bound && <div className="mt-3">{date('lastDayEmployed', 'Last day employed', preferences.data.lastDayEmployed, set)}</div>}
          <FieldError>{state?.message}</FieldError>
        </Row>
      </div>
    </Tile>
  )
}

function Switch({ name, preferences }) {
  const extras = preferences.data.extras ?? []
  return (
    <Segmented
      label={name}
      value={extras.includes(name)}
      options={[
        [true, 'On'],
        [false, 'Off'],
      ]}
      onChange={(on) => preferences.save(({ extras = [] }) => ({ extras: on ? [...extras, name] : extras.filter((other) => other !== name) })).then(reloadExtras, () => {})}
    />
  )
}

export function Routine() {
  const preferences = usePreferences()
  if (!preferences.data) return <Loading what="your routine" retry={preferences.retry} error={preferences.error} />
  const stored = preferences.data
  return (
    <Tile aria-labelledby="routine-title">
      <Heading id="routine-title" title="Routine" />
      <div className="mt-3">
        <Row label="Daily goal and apply sprint">
          <Switch name="goal" preferences={preferences} />
        </Row>
        {stored.extras?.includes('goal') && <Row label="Applications a day">
          <AutoInput label="Daily application goal" value={stored.goal ?? 5} format={String} parse={whole} save={(goal) => preferences.save({ goal })} inputMode="numeric" className="max-w-24 tabular-nums" />
        </Row>}
        <Row label="Days before a follow-up" hint="With no reply after this many days you get a reminder, and a second one at twice that.">
          <AutoInput label="Days before a follow-up" value={stored.followUpDays ?? 7} format={String} parse={whole} save={(followUpDays) => preferences.save({ followUpDays })} inputMode="numeric" className="max-w-24 tabular-nums" />
        </Row>
        <Row label="Schools" hint="Adds an alumni search for each to Who to ask, up to 5.">
          <AutoInput
            label="Schools, separated by commas"
            value={stored.schools ?? []}
            format={(schools) => schools.join(', ')}
            parse={(text) => text.split(',').map((school) => school.trim()).filter(Boolean)}
            save={(schools) => preferences.save({ schools })}
            placeholder="e.g. State University, Tech Institute"
            maxLength={500}
          />
        </Row>
        <Row label="Market tab">
          <Switch name="market" preferences={preferences} />
        </Row>
      </div>
    </Tile>
  )
}

export function Answers() {
  const preferences = usePreferences()
  const questions = useResource('/form-answers')
  if (!preferences.data || !questions.data) return <Loading what="form answers" retry={preferences.retry} error={preferences.error} />
  const answers = preferences.data.answers ?? {}
  return (
    <Tile aria-labelledby="answers-title">
      <Heading id="answers-title" title="Form answers" />
      <div className="mt-4 grid gap-3">
        {questions.data.map((item) => (
          <label key={item.key} className="block">
            <span className="text-[12px] text-muted">{item.label}</span>
            <span className="mt-1 block">
              <AutoInput
                label={item.label}
                value={answers[item.key]}
                save={(text) => preferences.save((latest) => ({ answers: { ...latest.answers, [item.key]: text } })).then(questions.reload)}
                placeholder={item.suggested ? `Suggested: ${item.suggested}` : examples[item.key]}
                title={item.suggested || undefined}
                maxLength={500}
              />
            </span>
          </label>
        ))}
      </div>
    </Tile>
  )
}

export function SecContact() {
  const preferences = usePreferences()
  if (!preferences.data) return <Loading what="the SEC contact" retry={preferences.retry} error={preferences.error} />
  return (
    <Row label="SEC contact" note="Sent only to sec.gov, which asks for a name and email. Leave it empty to turn SEC lookups off.">
      <AutoInput
        label="SEC contact"
        value={preferences.data.secContact}
        save={(secContact) => preferences.save({ secContact })}
        placeholder="e.g. Jane Doe jane@example.com"
        maxLength={200}
        className="max-w-80"
      />
    </Row>
  )
}

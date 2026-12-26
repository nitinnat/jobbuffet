// Copies of the three systems' forms for invented employers, with the markup and the behaviour that matter to filling:
// real React and react-select, uploads and look-ups as soon as something is chosen, and Ashby's saving as you go.
import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import Select from 'react-select'

const post = (path, body) => fetch(path, { method: 'POST', body: typeof body === 'string' ? body : JSON.stringify(body) }).catch(() => {})
const state = (window.form = {})
const uploads = (window.uploads = [])
const given = (file) => file.arrayBuffer().then((bytes) => uploads.push(btoa(String.fromCharCode(...new Uint8Array(bytes)))))

const Text = ({ id, label, required, value: given = '', long, ...props }) => {
  const [value, setValue] = useState(given)
  state[id] = value
  const Tag = long ? 'textarea' : 'input'
  return (
    <div className="field-wrapper">
      <label id={`${id}-label`} htmlFor={id} className="label">
        {label}
        {required && <span aria-hidden="true">*</span>}
      </label>
      <Tag id={id} aria-label={label} aria-required={Boolean(required)} maxLength={long ? undefined : 255} value={value} onChange={(event) => setValue(event.target.value)} {...(!long && { type: 'text' })} {...props} />
    </div>
  )
}
const Choice = ({ id, label, options, required, ...props }) => (
  <div className="field-wrapper">
    <div className="select__container">
      <label id={`${id}-label`} htmlFor={id} className="label select__label">
        {label}
        {required && <span aria-hidden="true">*</span>}
      </label>
      <Select inputId={id} aria-labelledby={`${id}-label`} classNamePrefix="select" className="select-shell" options={options.map((label) => ({ label, value: label }))} required={required} onChange={(chosen) => (state[id] = chosen?.value)} {...props} />
    </div>
  </div>
)
function Upload({ id, label }) {
  const [file, setFile] = useState('')
  state[id] = file
  return (
    <div className="field-wrapper">
      <div role="group" aria-labelledby={`upload-label-${id}`} className="file-upload">
        <div id={`upload-label-${id}`} className="label upload-label">{label}</div>
        {file || (
          <div>
            <button type="button">Attach</button>
            <label className="visually-hidden" htmlFor={id}>Attach</label>
            <input id={id} className="visually-hidden" type="file" accept=".pdf" onChange={(event) => (setFile(event.target.files[0].name), given(event.target.files[0]), post('/upload', event.target.files[0].name))} />
          </div>
        )}
      </div>
    </div>
  )
}
function Place() {
  const [options, setOptions] = useState([])
  const search = (text, { action }) => void (action === 'input-change' && text && fetch(`/places?q=${encodeURIComponent(text)}`).then((response) => response.json()).then(setOptions))
  return <Choice id="candidate-location" label="Location (City)" required options={options} filterOption={null} isClearable onInputChange={search} />
}
const yesNo = ['Yes', 'No']

function Greenhouse({ typed }) {
  return (
    <form id="application-form" className="application--form">
      <div className="application--questions">
        <Text id="first_name" label="First Name" required autoComplete="given-name" value={typed ? 'Samuel' : ''} />
        <Text id="last_name" label="Last Name" required autoComplete="family-name" />
        <Text id="email" label="Email" required autoComplete="email" value={typed ? 'typed@example.org' : ''} />
        <fieldset className="phone-input">
          <legend className="visually-hidden">Phone</legend>
          <Choice id="country" label="Country" required options={['Canada +1', 'United States +1']} />
          <Text id="phone" label="Phone" required type="tel" />
        </fieldset>
        <Place />
        <Upload id="resume" label="Resume/CV*" />
        <Upload id="cover_letter" label="Cover Letter" />
      </div>
      <div className="application--questions">
        <Text id="question_1" label="LinkedIn Profile" />
        <Text id="question_2" label="Website" />
        <Choice id="question_3" label="Are you legally authorized to work in the United States?" required options={yesNo} isClearable />
        <Choice id="question_4" label="Will you now or in the future require visa sponsorship to work in the United States?" required options={yesNo} isClearable defaultValue={typed ? { label: 'Yes', value: 'Yes' } : undefined} />
        <Choice id="question_5" label="Will you now or in the future require sponsorship to work in Canada?" required options={yesNo} />
        <Text id="question_6" label="What are your salary expectations?" />
        <Text id="question_7" label="What is your current salary?" />
        <Text id="question_8" label="Why do you want to work at Fabrikam?" long />
        <Text id="question_9" label="Why are you leaving your current role?" long />
        <Choice id="question_10" label="How did you hear about this job?" options={['LinkedIn', 'A friend']} />
        <Choice id="question_11" label="I agree to the processing of my data under the privacy policy" required options={yesNo} />
      </div>
      <div className="eeoc__container" id="eeoc">
        <h3>Voluntary Self-Identification</h3>
        <Choice id="gender" label="Gender" options={['Male', 'Female', 'Decline To Self Identify']} />
        <Choice id="race" label="Please identify your race" options={['Decline To Self Identify']} />
        <Choice id="veteran_status" label="Veteran Status" options={['I don’t wish to answer']} />
        <Choice id="disability_status" label="Disability Status" options={yesNo} />
      </div>
      <button type="submit">Submit application</button>
    </form>
  )
}

function useSaved(path) {
  const [value, setValue] = useState(undefined)
  state[path] = value
  const first = useRef(true)
  useEffect(() => {
    if (first.current) return void (first.current = false)
    const timer = setTimeout(() => post('/api/non-user-graphql?op=ApiSetFormValue', { path, value }), 500)
    return () => clearTimeout(timer)
  }, [value])
  return [value, setValue]
}
const Entry = ({ path, title, children }) => (
  <div className="ashby-application-form-field-entry" data-field-path={path}>
    <label className="ashby-application-form-question-title" htmlFor={path}>{title}</label>
    {children}
  </div>
)
function Saved({ path, title, type = 'text' }) {
  const [value, setValue] = useSaved(path)
  const Tag = type === 'long' ? 'textarea' : 'input'
  return (
    <Entry path={path} title={title}>
      <Tag id={path} name={path} placeholder="Type here..." value={value || ''} onChange={(event) => setValue(event.target.value)} {...(type !== 'long' && { type })} />
    </Entry>
  )
}
function YesNo({ path, title }) {
  const [value, setValue] = useSaved(path)
  return (
    <Entry path={path} title={title}>
      <div role="group" className="ashby-application-form-input-yesno">
        <button type="button" data-option="yes" aria-pressed={value === true} onClick={() => setValue(value !== true || undefined)}>Yes</button>
        <button type="button" data-option="no" aria-pressed={value === false} onClick={() => setValue(value === false && undefined)}>No</button>
        <input type="checkbox" className="visually-hidden" tabIndex={-1} name={path} checked={value ?? false} onChange={(event) => setValue(event.target.checked)} />
      </div>
    </Entry>
  )
}
function Radios({ path, title, options }) {
  const [value, setValue] = useSaved(path)
  return (
    <Entry path={path} title={title}>
      <fieldset>
        {options.map((option, at) => (
          <div key={option} className="ashby-application-form-input-radio-group-option">
            <input type="radio" id={`${path}-labeled-radio-${at}`} name={path} checked={value === option} onChange={(event) => setValue(event.target.checked ? option : undefined)} />
            <label htmlFor={`${path}-labeled-radio-${at}`}>{option}</label>
          </div>
        ))}
      </fieldset>
    </Entry>
  )
}
function Suggest({ path, title }) {
  const [value, setValue] = useSaved(path)
  const [text, setText] = useState('')
  const [found, setFound] = useState([])
  const search = (text) => (setText(text), fetch(`/places?q=${encodeURIComponent(text)}`).then((response) => response.json()).then(setFound))
  return (
    <Entry path={path} title={title}>
      <input role="combobox" aria-autocomplete="list" value={text} onChange={(event) => search(event.target.value)} onBlur={() => setText(value ?? '')} />
      {found.length > 0 && <div role="listbox">{found.map((name) => <div role="option" key={name} onClick={() => (setValue(name), setText(name), setFound([]))}>{name}</div>)}</div>}
    </Entry>
  )
}
function File({ path, title }) {
  const [name, setName] = useState('')
  state[path] = name
  return (
    <Entry path={path} title={title}>
      <input id={path} type="file" className="visually-hidden" onChange={(event) => (setName(event.target.files[0].name), post('/api/upload', event.target.files[0].name))} />
      <button type="button">Upload File</button> {name}
    </Entry>
  )
}
// rendered late, and in two steps
function Ashby() {
  const [step, setStep] = useState(0)
  useEffect(() => void setTimeout(() => setStep(1), 1500), [])
  if (!step) return <p>Loading…</p>
  return (
    <div className="ashby-application-form-container">
      <div className="ashby-application-form-autofill-pane"><input type="file" className="ashby-application-form-autofill-uploader" /></div>
      <Saved path="_systemfield_name" title="Name" />
      <Saved path="_systemfield_email" title="Email" type="email" />
      <File path="_systemfield_resume" title="Resume" />
      <Saved path="phone" title="Phone Number" type="tel" />
      <Suggest path="_systemfield_location" title="Location" />
      <Saved path="github" title="GitHub URL" />
      {step === 1 && <button type="button" onClick={() => setStep(2)}>Continue</button>}
      {step === 2 && (
        <>
          <YesNo path="authorized" title="Are you authorized to work in the US?" />
          <Radios path="sponsor" title="Will you now or in the future require sponsorship for an employment visa (e.g. H-1B)?" options={yesNo} />
          <Saved path="salary" title="Desired salary (USD)" type="number" />
          <Saved path="project" title="Tell us about a project you're proud of" type="long" />
          <Radios path="gender" title="Which gender do you identify with?" options={['Woman', 'Man', 'Prefer not to say']} />
          <YesNo path="_systemfield_texting_consent" title="Do you consent to receiving text messages?" />
          <button type="button" className="ashby-application-form-submit-button" onClick={() => post('/api/non-user-graphql?op=ApiSubmitSingleApplicationFormAction', state)}>Submit Application</button>
        </>
      )}
    </div>
  )
}

const forms = { greenhouse: <Greenhouse />, typed: <Greenhouse typed />, ashby: <Ashby /> }
createRoot(document.getElementById('root')).render(forms[document.body.dataset.form])

import { useEffect, useRef, useState } from 'react'
import { get, post, reloadImmigration, reloadProfile, reloadSetup, switchDemo, useResource } from './api'
import Editor from './editor/Editor'
import Info from './Info'
import { input, Notice, primary, quiet } from './Modal'
import { FieldError } from './Saved'
import { keepDraft, stored } from './editor/unpublished'
import { short } from './stages'
import { dollars, githubName, money } from './typed'
import { Card, chip, Segmented } from './ui'

const steps = ['Welcome', 'You', 'Work authorization', 'Roles', 'AI', 'Résumé', 'Done']
const heading = 'outline-none text-[22px] font-semibold tracking-[-0.015em]'
const largest = 1_500_000
const kept = () => JSON.parse(localStorage.getItem(stored) ?? 'null')
const tile = 'rounded-[14px] bg-page px-4 py-3 text-left transition-colors hover:bg-pill'

const attempt = (read) => {
  try {
    return [read()]
  } catch ({ message }) {
    return [undefined, message]
  }
}

function Field({ label, hint, error, children }) {
  return (
    <label className="mt-5 block font-medium">
      {label}
      {hint && <span className="ml-1.5 font-normal text-muted">{hint}</span>}
      <span className="mt-1.5 block">{children}</span>
      <FieldError>{error}</FieldError>
    </label>
  )
}

function Footer({ back, next, label = 'Continue', busy, disabled, skip }) {
  return (
    <div className="mt-7 flex flex-wrap items-center gap-3 border-t border-line pt-5">
      {back && (
        <button type="button" onClick={back} className={quiet}>
          Back
        </button>
      )}
      <span className="flex-1" />
      {skip && (
        <button type="button" onClick={skip} className="px-2 font-semibold text-muted hover:text-ink">
          Skip
        </button>
      )}
      {next && (
        <button type="button" data-next onClick={next} disabled={busy || disabled} className={`${primary} disabled:opacity-40`}>
          {busy ? 'Saving…' : label}
        </button>
      )}
    </div>
  )
}

function Welcome({ setup, next, close }) {
  const [opening, setOpening] = useState(false)
  return (
    <>
      <h1 className={heading}>{setup.profile.saved ? 'Run setup again' : 'Set up Jobbuffet'}</h1>
      <p className="mt-2 text-muted">Your answers stay on this computer.</p>
      {setup.profile.saved && (
        <p className="mt-3 max-w-[58ch] text-[12px] text-muted">
          Each step starts from your current answers. Only what you change is replaced.
        </p>
      )}
      <div className="mt-6 flex flex-wrap gap-3">
        <button data-next onClick={next} className={primary}>
          Start
        </button>
        {setup.needed && (
          <button
            onClick={() => {
              setOpening(true)
              switchDemo(true)
            }}
            disabled={opening}
            className={`${quiet} disabled:opacity-50`}
          >
            {opening ? 'Opening the demo…' : 'Try with demo data'}
          </button>
        )}
        <button onClick={close} className="px-2 font-semibold text-muted hover:text-ink">
          {setup.profile.saved ? 'Close' : 'Skip for now'}
        </button>
      </div>
    </>
  )
}

function You({ values, set, back, next }) {
  const [error, setError] = useState(null)
  function save() {
    const [github, problem] = attempt(() => githubName(values.github))
    if (problem) return setError(problem)
    set({ github })
    next()
  }
  return (
    <form onSubmit={(event) => event.preventDefault()}>
      <h1 className={heading}>About you</h1>
      <Field label="Full name">
        <input value={values.name} onChange={(event) => set({ name: event.target.value })} autoComplete="name" className={input} />
      </Field>
      <Field label="GitHub" hint="optional" error={error}>
        <input
          value={values.github}
          onChange={(event) => {
            setError(null)
            set({ github: event.target.value })
          }}
          aria-invalid={Boolean(error)}
          autoCapitalize="none"
          spellCheck="false"
          placeholder="your-name or github.com/your-name"
          className={input}
        />
      </Field>
      <Footer back={back} next={save} disabled={!values.name.trim()} />
    </form>
  )
}

function Authorization({ values, set, back, next }) {
  const immigration = useResource('/immigration')
  const [state, setState] = useState(null)
  const chosen = values.status ?? (immigration.data?.set ? immigration.data.key : '')
  const found = immigration.data?.statuses.find((item) => item.key === chosen)
  function save(event) {
    event.preventDefault()
    if (!chosen || chosen === immigration.data?.key) return next()
    setState({ busy: true })
    get('/preferences')
      .then((stored) => post('/preferences', { version: stored.version ?? 0, immigration: { status: chosen } }))
      .then(() => {
        reloadImmigration()
        next()
      })
      .catch(() => setState({ error: 'Couldn’t save that. Try again.' }))
  }
  return (
    <form onSubmit={save}>
      <h1 className={heading}>Work authorization</h1>
      <Field label="Status">
        <select value={chosen} onChange={(event) => set({ status: event.target.value })} className={`${input} max-w-80 bg-white`}>
          <option value="">Not set: no sponsorship assumed</option>
          {immigration.data?.statuses.map((item) => (
            <option key={item.key} value={item.key}>
              {item.label}
            </option>
          ))}
        </select>
      </Field>
      {found && <p className="mt-1.5 text-[12px] text-muted">What an employer must do: {found.employer}</p>}
      <div className="mt-3 empty:hidden">
        <Notice>{state?.error}</Notice>
      </div>
      <Footer back={back} next={save} busy={state?.busy} />
    </form>
  )
}

function Roles({ setup, values, set, back, next }) {
  const [state, setState] = useState(null)
  const [city, setCity] = useState('')
  const [wrong, setWrong] = useState({})
  const { own, ...current } = setup.profile
  const names = (rows) => rows.map((target) => target.key)
  const tracks = current.track === null ? [{ key: null, label: 'Your own targets', detail: own.map((target) => target.name).join(', '), targets: [] }, ...setup.tracks] : setup.tracks
  // none until a new person picks one
  const track = tracks.find((item) => item.key === values.track)
  const listed = track ? [...own.filter((target) => !names(track.targets).includes(target.key)), ...track.targets] : []
  const levels = [...new Set([...setup.levels, ...(current.level ? [current.level] : [])])]
  // the current kind of work comes back with the targets it has; the person's own targets stay under any other
  const pick = ({ key, targets }) =>
    key !== values.track &&
    set({ track: key, targets: key === current.track ? current.targets : [...new Set([...values.targets.filter((target) => names(own).includes(target)), ...names(targets)])] })
  const uncovered = values.track === 'other'
  const [opening, setOpening] = useState(false)
  const toggle = (list, item) => (list.includes(item) ? list.filter((other) => other !== item) : [...list, item])
  const addCity = () => {
    const same = (name) => name.toLowerCase() === city.trim().toLowerCase()
    if (city.trim() && !values.markets.some(same)) set({ markets: [...values.markets, setup.markets.find(same) ?? city.trim()] })
    setCity('')
  }
  function save(event) {
    event.preventDefault()
    const [target, targetError] = attempt(() => money(values.target))
    const [floor, floorError] = attempt(() => money(values.floor))
    const problems = { target: targetError, floor: floorError ?? (target && floor >= target ? 'The floor must be below the target.' : undefined) }
    setWrong(problems)
    if (problems.target || problems.floor) return
    setState({ busy: true })
    post('/setup/profile', {
      ...values,
      pay: { target, floor },
      // a profile already saved keeps the time zone it has
      timezone: setup.profile.saved ? undefined : Intl.DateTimeFormat().resolvedOptions().timeZone,
    }).then(
      () => {
        reloadProfile()
        next()
      },
      (error) => setState({ error: error.body?.error ? `Couldn’t save: ${error.body.error}.` : 'Couldn’t save. Try again.' }),
    )
  }
  return (
    <form onSubmit={save}>
      <h1 className={heading}>The roles you want</h1>
      <p className="mt-5 font-medium">Kind of work</p>
      <div role="radiogroup" aria-label="Kind of work" className="mt-1.5 grid gap-2 sm:grid-cols-2">
        {tracks.map((item) => (
          <button
            key={item.key}
            type="button"
            role="radio"
            aria-checked={item.key === values.track}
            onClick={() => pick(item)}
            className={`rounded-[14px] px-4 py-3 text-left transition-colors ${
              item.key === values.track ? 'bg-ink text-white' : 'bg-page hover:bg-pill'
            }`}
          >
            <b className="block font-semibold">{item.label}</b>
            <span className={`text-[12px] ${item.key === values.track ? 'text-white/70' : 'text-muted'}`}>{item.detail}</span>
          </button>
        ))}
      </div>
      {uncovered ? (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <Notice>Only software, data and ML roles are covered today.</Notice>
          {setup.needed && (
            <button
              type="button"
              disabled={opening}
              onClick={() => {
                setOpening(true)
                switchDemo(true)
              }}
              className={`${quiet} disabled:opacity-50`}
            >
              {opening ? 'Opening the demo…' : 'Look at the demo'}
            </button>
          )}
        </div>
      ) : track && (
        <>
          <p className="mt-5 font-medium">
            Role families <span className="font-normal text-muted">one résumé each</span>
          </p>
          <div className="mt-1.5 flex flex-col gap-1.5">
            {listed.map((target) => (
              <label key={target.key} className="flex items-baseline gap-2.5 rounded-xl bg-page px-3 py-2">
                <input
                  type="checkbox"
                  checked={values.targets.includes(target.key)}
                  onChange={() => set({ targets: toggle(values.targets, target.key) })}
                />
                <span>
                  <b className="font-semibold">{target.name}</b> <span className="text-muted">{target.detail}</span>
                </span>
              </label>
            ))}
          </div>
        </>
      )}
      <p className="mt-5 font-medium">
        Level {!values.level && <span className="font-normal text-muted">pick one</span>}
      </p>
      <div className="mt-1.5">
        <Segmented
          label="Level"
          value={values.level}
          options={levels.map((level) => [level, level[0].toUpperCase() + level.slice(1)])}
          onChange={(level) => set({ level })}
        />
      </div>
      <p className="mt-5 font-medium">Where</p>
      <div role="group" aria-label="Markets" className="mt-1.5 flex flex-wrap gap-1.5">
        <button type="button" aria-pressed={values.remote} onClick={() => set({ remote: !values.remote })} className={chip(values.remote)}>
          Remote (US)
        </button>
        {[...new Set([...setup.markets, ...values.markets])].map((name) => (
          <button
            key={name}
            type="button"
            aria-pressed={values.markets.includes(name)}
            onClick={() => set({ markets: toggle(values.markets, name) })}
            className={chip(values.markets.includes(name))}
          >
            {name}
          </button>
        ))}
      </div>
      <div className="mt-2 flex max-w-80 gap-2">
        <input
          value={city}
          onChange={(event) => setCity(event.target.value)}
          onKeyDown={(event) => event.key === 'Enter' && city.trim() && (event.preventDefault(), addCity())}
          placeholder="Another city"
          aria-label="Another city"
          className={input}
        />
        <button type="button" onClick={addCity} disabled={!city.trim()} className={`${quiet} disabled:opacity-40`}>
          Add
        </button>
      </div>
      <div className="grid gap-x-4 sm:grid-cols-2">
        {[
          ['target', 'Pay target', 'optional, base USD a year'],
          ['floor', 'Pay floor', 'optional, below this ranks lower'],
        ].map(([name, label, hint]) => (
          <Field key={name} label={label} hint={hint} error={wrong[name]}>
            <input
              inputMode="decimal"
              value={values[name]}
              onChange={(event) => {
                setWrong({ ...wrong, [name]: undefined })
                set({ [name]: event.target.value })
              }}
              onBlur={() => {
                const [amount, problem] = attempt(() => money(values[name]))
                problem ? setWrong({ ...wrong, [name]: problem }) : set({ [name]: dollars(amount) })
              }}
              aria-invalid={Boolean(wrong[name])}
              placeholder={name === 'target' ? '185k' : '160k'}
              className={`${input} tabular-nums`}
            />
          </Field>
        ))}
      </div>
      <div className="mt-3 empty:hidden">
        <Notice>{state?.error}</Notice>
      </div>
      {values.targets.length > 0 && values.level && !values.remote && !values.markets.length && (
        <p className="mt-3 text-meta text-muted">Choose Remote or a place to continue.</p>
      )}
      <Footer
        back={back}
        next={save}
        label={uncovered ? 'Continue anyway' : undefined}
        busy={state?.busy}
        disabled={!values.targets.length || !values.level || (!values.remote && !values.markets.length)}
      />
    </form>
  )
}

const providers = [
  ['none', 'No AI', 'Everything except the AI reads and drafts works without one. Nothing about you is sent to an AI.'],
  ['anthropic', 'Claude API key', 'Reads your résumé into the editor, and later the fit read, answers and prep drafts. Billed to your Anthropic account.'],
  ['codex', 'Codex sign-in', 'Uses your ChatGPT plan through the Codex CLI. No key is stored here.'],
  ['jev', 'TypeSafe Jev key', 'A cheap yes-or-no pre-screen of every role. It writes no text, so it cannot read your résumé.'],
]

function Ai({ values, set, back, next }) {
  const settings = useResource('/settings')
  const inUse = (name) => settings.data.providers.find((provider) => provider.name === name && provider.allowed && (provider.set || provider.status === 'signed-in'))
  const current = settings.data ? ([...settings.data.order, 'codex', 'jev'].find(inUse) ?? 'none') : settings.error && 'none'
  const choice = values.provider ?? current
  const [key, setKey] = useState('')
  const [state, setState] = useState(null)
  const codex = settings.data?.providers.find((provider) => provider.name === 'codex')
  function save(event) {
    event.preventDefault()
    if (choice === current && !key) return next()
    setState({ busy: true })
    post('/settings', {
      allowed: choice === 'none' ? Object.fromEntries(providers.slice(1).map(([name]) => [name, false])) : { [choice]: true },
      ...(['anthropic', 'codex'].includes(choice) && { order: choice === 'codex' ? ['codex', 'anthropic'] : ['anthropic', 'codex'] }),
      ...(key && { keys: { [choice]: key } }),
    }).then(next, () => setState({ error: 'Couldn’t save that. Check the key and try again.' }))
  }
  const keyed = choice === 'anthropic' || choice === 'jev'
  return (
    <form onSubmit={save}>
      <h1 className={heading}>AI provider</h1>
      <p className="mt-2 max-w-[60ch] text-muted">
        Optional. Finding and ranking jobs works without AI: the app reads public company job boards and scores each role with set rules.
        A provider you allow receives your résumé facts and postings when a feature asks it to. The AI fit read of new postings
        stays off until you turn it on in Settings.
      </p>
      <div role="radiogroup" aria-label="AI provider" className="mt-5 flex flex-col gap-2">
        {providers.map(([name, label, detail]) => (
          <button
            key={name}
            type="button"
            role="radio"
            aria-checked={choice === name}
            onClick={() => set({ provider: name })}
            className={`rounded-[14px] px-4 py-3 text-left transition-colors ${choice === name ? 'bg-ink text-white' : 'bg-page hover:bg-pill'}`}
          >
            <b className="block font-semibold">{label}</b>
            <span className={`text-[12px] ${choice === name ? 'text-white/70' : 'text-muted'}`}>{detail}</span>
          </button>
        ))}
      </div>
      {keyed && (
        <Field label="API key" hint={!settings.data?.desktop && `or set ${choice === 'jev' ? 'TYPESAFE_API_KEY' : 'ANTHROPIC_API_KEY'} in .env`}>
          <input
            type="password"
            value={key}
            onChange={(event) => setKey(event.target.value.trim())}
            autoComplete="off"
            spellCheck="false"
            placeholder={choice === 'anthropic' ? 'sk-ant-…' : ''}
            className={input}
          />
        </Field>
      )}
      {choice === 'codex' && (
        <div className="mt-5 rounded-[14px] bg-page px-4 py-3">
          {codex?.status === 'signed-in' ? (
            <p>
              <b className="font-semibold">Signed in.</b> <span className="text-muted">Codex is ready.</span>
            </p>
          ) : codex?.status === 'missing' ? (
            <p className="text-muted">
              {settings.data.desktop
                ? 'Codex isn’t installed on this computer. Install the Codex CLI, then reopen Jobbuffet, or continue without it.'
                : 'This container was built without the Codex CLI. Rebuild without --build-arg CODEX=0 to use it.'}
            </p>
          ) : (
            <>
              <p className="text-muted">Sign in once from {settings.data?.desktop ? 'a terminal' : 'the project folder'}, then check again:</p>
              <code className="mt-2 block font-mono text-[12px] break-words">{settings.data?.signIn}</code>
              <button type="button" onClick={settings.reload} className={`${quiet} mt-3 bg-white`}>
                Check again
              </button>
            </>
          )}
        </div>
      )}
      <div className="mt-3 empty:hidden">
        <Notice>{state?.error}</Notice>
      </div>
      <Footer back={back} next={save} busy={state?.busy} disabled={!choice || (keyed && !key && !settings.data?.providers.find((item) => item.name === choice)?.set)} />
    </form>
  )
}

// also on the Résumé tab, where there is no step to go back to
export function Resume({ values, set, back, next }) {
  const { name, pasted = '' } = values
  const saved = useResource('/document')
  const number = saved.data?.latest
  const ai = useResource('/health').data?.llm
  const [mode, setMode] = useState(null)
  const [state, setState] = useState(null)
  // a reload goes on with the form or the file the editor kept as its unsaved draft
  const [start, setStart] = useState(() => (kept()?.imported || kept()?.base === 0 ? true : null))
  const [text, setText] = useState(() => kept()?.imported?.text ?? '')
  const field = useRef(null)
  const ready = ai?.ready || false
  const edit = (document, text = '', check = []) => {
    keepDraft(stored, null)
    setText(text)
    setStart(document ? { document: { ...document, name: document.name || name }, check, text } : true)
  }
  function leaveFile() {
    if (kept()?.imported) keepDraft(stored, null)
  }
  function editSaved() {
    leaveFile()
    setText('')
    setState(null)
    setStart(true)
  }
  const mayReplace = () => !kept()?.base || kept().imported || confirm(`Replace your unsaved edits to v${kept().base}?`)
  function again() {
    setStart(null)
    setMode(null)
    setState(null)
  }
  function review({ document, check, cut }, text, reason = '', sure = 'Check it against your text') {
    const long = cut ? ' Your file is long, so its end was left out.' : ''
    setState({ notice: `${reason}${check.length ? 'Check the pink fields' : sure}, then save${number ? ` to replace v${number}` : ''}.${long}` })
    edit(document, text, check)
  }
  // ruled: what the rules read from the file, for when there is no AI or it fails
  async function read(found, ruled) {
    setState({ busy: 'Reading your résumé…' })
    // asked now: the page may have loaded before the provider was ready
    const able = await get('/health').then(({ llm }) => llm.ready, () => false)
    if (!able && ruled) return review(ruled, found, 'Read without AI. ')
    post('/setup/parse', { text: found }).then(
      ({ document }) => {
        setState({ notice: 'Read by AI. Check every line against your résumé before you save.' })
        edit(document, found)
      },
      ({ body }) => {
        const reason = able ? `The AI couldn’t read it${body?.reason ? ` (${body.reason.replace(/\.$/, '')})` : ''}, so fixed rules did. ` : 'Read without AI. '
        if (ruled ?? body?.document) return review(ruled ?? body, found, reason)
        setState({ notice: 'Fill in the form from your text.' })
        edit(null, found)
      },
    )
  }
  async function upload(file) {
    field.current.value = ''
    if (file.size > largest) return setState({ error: `That file is ${(Math.ceil(file.size / 1e5) / 10).toFixed(1)} MB. The limit is 1.5 MB.`, paste: true })
    if (!mayReplace()) return
    setState({ busy: 'Reading the file…' })
    const data = await new Promise((resolve) => {
      const reader = new FileReader()
      reader.onload = () => resolve(reader.result.split(',')[1])
      reader.onerror = () => resolve(null)
      reader.readAsDataURL(file)
    })
    if (data === null) return setState({ error: 'Your browser couldn’t open that file. Choose it again.' })
    post('/setup/extract', { name: file.name, data }).then(
      // a JSON file already says which field is which, so no AI reads it
      (found) => (/\.json$/i.test(file.name) ? review(found, found.text, '', 'Check it') : read(found.text, found)),
      (error) => setState({ error: error.body?.error ?? 'Couldn’t read that file. Try again.', paste: error.body?.paste }),
    )
  }

  if (start)
    return (
      <>
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h1 className={heading}>Review and save your résumé</h1>
          <span className="flex gap-4 font-semibold text-muted">
            <button onClick={again} className="hover:text-ink">
              Choose another way
            </button>
            {back && (
              <button onClick={next} className="hover:text-ink">
                Skip
              </button>
            )}
          </span>
        </div>
        <p className="mt-2 mb-4 max-w-[70ch] text-muted">
          {state?.notice ??
            (!number &&
              'Fill in your roles, bullets, skills and education. The preview shows the page; saving makes version 1, which every tailored résumé starts from.')}
        </p>
        <div className={text ? 'grid items-start gap-4 xl:grid-cols-[minmax(260px,340px)_minmax(0,1fr)]' : ''}>
          {text && (
            <aside aria-label="Your résumé’s text" className="rounded-[14px] bg-white px-4 py-3 shadow-card max-xl:order-last xl:sticky xl:top-4">
              <h2 className="font-semibold">Your résumé’s text</h2>
              <pre tabIndex={0} className="mt-2 max-h-72 overflow-auto font-sans text-[12px] whitespace-pre-wrap text-muted xl:max-h-[calc(100vh-7rem)]">
                {text}
              </pre>
            </aside>
          )}
          <Editor start={start} name={name} onPublished={next} />
        </div>
      </>
    )
  return (
    <Card className="mx-auto max-w-[640px]">
      <h1 className={heading}>Your résumé</h1>
      <p className="mt-2 max-w-[60ch] text-muted">
        Tailoring, form answers and the fit read all start from it.{' '}
        {ready ? 'Your AI provider reads a file or pasted text into the editor, where you check it.' : 'Your file is read on this computer.'}
      </p>
      {mode === 'paste' ? (
        <form
          onSubmit={(event) => {
            event.preventDefault()
            if (mayReplace()) read(pasted)
          }}
        >
          <Field label="Résumé text">
            <textarea value={pasted} onChange={(event) => set({ pasted: event.target.value })} rows={12} className={`${input} font-mono text-[12px]`} />
          </Field>
          <div className="mt-3 flex gap-3">
            <button type="button" onClick={() => setMode(null)} className={quiet}>
              Cancel
            </button>
            <button disabled={!pasted.trim() || state?.busy} className={`${primary} disabled:opacity-40`}>
              {state?.busy ?? 'Continue'}
            </button>
          </div>
        </form>
      ) : (
        <div className="mt-5 grid gap-2 sm:grid-cols-2" aria-busy={saved.loading}>
          {number && (
            <button onClick={() => (leaveFile(), next())} className={tile}>
              <b className="block font-semibold">Keep v{number}</b>
              <span className="text-[12px] text-muted">Saved {short(saved.data.history[0].created)}</span>
            </button>
          )}
          <label className="flex cursor-pointer flex-col rounded-[14px] bg-page px-4 py-3 transition-colors hover:bg-pill has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-ink">
            <b className="font-semibold">{state?.busy ?? 'Upload a file'}</b>
            <span className="text-[12px] text-muted">PDF, .docx or JSON, up to 1.5 MB</span>
            <input
              ref={field}
              type="file"
              accept=".pdf,.docx,.json,application/json,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
              disabled={Boolean(state?.busy)}
              onChange={(event) => event.target.files.length && upload(event.target.files[0])}
              className="sr-only"
            />
          </label>
          <button onClick={() => setMode('paste')} className={tile}>
            <b className="block font-semibold">Paste the text</b>
            <span className="text-[12px] text-muted">From any document</span>
          </button>
          <button onClick={number ? editSaved : () => edit(null)} className={tile}>
            <b className="block font-semibold">{number ? `Edit v${number}` : 'Fill in a form'}</b>
            <span className="text-[12px] text-muted">Roles, bullets, skills and education</span>
          </button>
          {back && !number && (
            <button onClick={next} className={tile}>
              <b className="block font-semibold">Skip for now</b>
              <span className="text-[12px] text-muted">Add it from the Résumé tab</span>
            </button>
          )}
        </div>
      )}
      <div className="mt-3 empty:hidden">
        <Notice>{state?.error}</Notice>
        {state?.paste && mode !== 'paste' && (
          <button
            type="button"
            onClick={() => {
              setMode('paste')
              setState(null)
            }}
            className={`${primary} mt-3`}
          >
            Paste the text
          </button>
        )}
      </div>
      {back && <Footer back={back} />}
    </Card>
  )
}

// what is saved may have changed since the app was opened, so each run asks again
export default function Setup({ setup, close }) {
  const [current, setCurrent] = useState(null)
  useEffect(() => void reloadSetup().then(setCurrent, () => setCurrent(setup)), [])
  return current && <Wizard setup={current} close={close} />
}

function Wizard({ setup, close }) {
  const [step, setStep] = useState(Math.min(setup.progress?.step ?? 0, steps.length - 1))
  const [failed, setFailed] = useState(false)
  const [values, setValues] = useState(() => {
    const { own, saved, ...current } = setup.profile
    const pay = Object.fromEntries(['target', 'floor'].map((name) => [name, dollars(money(current[name]))]))
    return { targets: [], level: '', markets: [], ...current, ...pay, ...setup.progress?.values }
  })
  const set = (patch) => setValues((previous) => ({ ...previous, ...patch }))
  const go = (to) => () => {
    setStep(to)
    scrollTo(0, 0)
  }
  // each step starts at its heading, and Enter goes on from anywhere in it that has no Enter of its own
  const card = useRef(null)
  useEffect(() => {
    const title = card.current?.querySelector('h1')
    if (!title) return
    title.tabIndex = -1
    title.focus({ preventScroll: true })
  }, [step])
  function onward(event) {
    if (event.key !== 'Enter' || event.defaultPrevented || event.nativeEvent.isComposing || event.target.closest('button, a, summary, textarea')) return
    event.preventDefault()
    card.current.querySelector('[data-next]').click()
  }
  const props = { values, set, back: go(step - 1), next: go(step + 1) }
  // one write at a time, so finishing always lands after the last progress saved
  const tail = useRef(Promise.resolve())
  const over = useRef(false)
  const queue = (path, body) => (tail.current = tail.current.catch(() => {}).then(() => post(path, body)))
  const keep = () => queue('/setup/progress', { step, values })
  useEffect(() => {
    if (!step || setup.demo.on) return
    const timer = setTimeout(() => over.current || keep().catch(() => {}), 300)
    return () => clearTimeout(timer)
  }, [step, values])
  function leave(write) {
    if (setup.demo.on) return close()
    over.current = true
    write().then(reloadSetup).then(close, () => {
      over.current = false
      setFailed(true)
    })
  }
  const finish = () => leave(() => queue('/setup/finish', {}))
  const later = () => leave(setup.needed ? keep : () => queue('/setup/finish', {}))

  return (
    <div className="animate-rise pt-2">
      <ol aria-label="Setup steps" className="mx-auto mb-4 flex max-w-[640px] gap-1">
        {steps.map((name, index) => (
          <li key={name} aria-current={index === step ? 'step' : undefined} className={`h-1 flex-1 rounded-full ${index <= step ? 'bg-ink' : 'bg-pill'}`}>
            <span className="sr-only">{name}</span>
          </li>
        ))}
      </ol>
      <p className="mx-auto mb-2 flex max-w-[640px] justify-between gap-3 text-[12px] font-medium text-muted">
        <span>
          Step {step + 1} of {steps.length}: {steps[step]}
        </span>
        {step > 0 && step < steps.length - 1 && (
          <button type="button" onClick={later} className="tap font-semibold hover:text-ink">
            {setup.needed ? 'Finish later' : 'Close'}
          </button>
        )}
      </p>
      {failed && (
        <div className="mx-auto mb-3 max-w-[640px]">
          <Notice>Couldn’t save that. Try again.</Notice>
        </div>
      )}
      {step === 5 ? (
        <Resume {...props} />
      ) : (
        <Card ref={card} onKeyDown={onward} className="mx-auto max-w-[640px]">
          {step === 0 && <Welcome setup={setup} next={props.next} close={close} />}
          {step === 1 && <You {...props} />}
          {step === 2 && <Authorization {...props} />}
          {step === 3 && <Roles setup={setup} {...props} />}
          {step === 4 && <Ai {...props} />}
          {step === 6 && (
            <>
              <h1 className={heading}>You’re set</h1>
              <div className="mt-6 flex gap-3">
                <button data-next onClick={finish} className={primary}>
                  Go to Today
                </button>
              </div>
            </>
          )}
        </Card>
      )}
    </div>
  )
}

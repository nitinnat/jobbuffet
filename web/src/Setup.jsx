import { useEffect, useRef, useState } from 'react'
import { get, post, reloadImmigration, reloadProfile, reloadSetup, switchDemo, useResource } from './api'
import Editor from './editor/Editor'
import LinkedInImport from './LinkedInImport'
import { input, Notice, primary, quiet } from './Modal'
import { Card, chip, Segmented } from './ui'

const steps = ['Welcome', 'You', 'Work authorization', 'Roles', 'AI', 'Résumé', 'LinkedIn', 'Done']
const heading = 'text-[22px] font-semibold tracking-[-0.015em]'
const draft = 'resume-editor-draft'

function Field({ label, hint, children }) {
  return (
    <label className="mt-5 block font-medium">
      {label}
      {hint && <span className="ml-1.5 font-normal text-muted">{hint}</span>}
      <span className="mt-1.5 block">{children}</span>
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
        <button type="button" onClick={next} disabled={busy || disabled} className={`${primary} disabled:opacity-40`}>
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
      <p className="mt-2 max-w-[58ch] text-muted">
        A few questions decide which software, data and ML roles reach your queue and how your résumé is tailored: the roles and places you
        want, your pay target, your work authorization and your résumé. Everything stays on this computer, and you can change any of it later
        in Settings.
      </p>
      {setup.profile.saved && (
        <p className="mt-3 max-w-[58ch] text-[12px] text-muted">
          Saving the roles step replaces your profile and résumé targets. The current files are backed up in the data directory first.
        </p>
      )}
      <div className="mt-6 flex flex-wrap gap-3">
        <button onClick={next} className={primary}>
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
      {setup.needed && (
        <p className="mt-4 text-[12px] text-muted">The demo shows a fictional person’s search, read-only. Leave it any time from its banner.</p>
      )}
    </>
  )
}

function You({ values, set, back, next }) {
  return (
    <form onSubmit={(event) => event.preventDefault()}>
      <h1 className={heading}>About you</h1>
      <p className="mt-2 text-muted">Your name goes on the résumé files Jobbuffet makes. Your GitHub user name links your projects.</p>
      <Field label="Full name">
        <input value={values.name} onChange={(event) => set({ name: event.target.value })} autoComplete="name" className={input} />
      </Field>
      <Field label="GitHub user name" hint="optional">
        <input
          value={values.github}
          onChange={(event) => set({ github: event.target.value.trim() })}
          spellCheck="false"
          placeholder="your-user-name"
          className={input}
        />
      </Field>
      <Footer back={back} next={next} disabled={!values.name.trim()} />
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
      <p className="mt-2 max-w-[60ch] text-muted">
        Decides whether sponsorship matters: which roles a no-sponsorship line rules out, whether sponsor evidence counts, and the wording in
        answers. Leave it not set and the app assumes you need no sponsorship.
      </p>
      <Field label="Status">
        <select value={chosen} onChange={(event) => set({ status: event.target.value })} className={`${input} max-w-80 bg-white`}>
          <option value="">Not set</option>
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
  const track = setup.tracks.find((item) => item.key === values.track)
  const uncovered = values.track === 'other'
  const [opening, setOpening] = useState(false)
  const toggle = (list, item) => (list.includes(item) ? list.filter((other) => other !== item) : [...list, item])
  const addCity = () => {
    if (city.trim() && !values.markets.includes(city.trim())) set({ markets: [...values.markets, city.trim()] })
    setCity('')
  }
  function save(event) {
    event.preventDefault()
    setState({ busy: true })
    post('/setup/profile', {
      ...values,
      pay: { target: values.target ? Number(values.target) : null, floor: values.floor ? Number(values.floor) : null },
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
      <p className="mt-2 max-w-[60ch] text-muted">These decide which postings a scan keeps, how they rank and which résumé each one gets.</p>
      <p className="mt-5 font-medium">Kind of work</p>
      <div role="radiogroup" aria-label="Kind of work" className="mt-1.5 grid gap-2 sm:grid-cols-2">
        {setup.tracks.map((item) => (
          <button
            key={item.key}
            type="button"
            role="radio"
            aria-checked={item.key === values.track}
            onClick={() => set({ track: item.key, targets: item.targets.map((target) => target.key) })}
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
      ) : (
        <>
          <p className="mt-5 font-medium">
            Role families <span className="font-normal text-muted">each one you pick gets its own tailored résumé</span>
          </p>
          <div className="mt-1.5 flex flex-col gap-1.5">
            {track.targets.map((target) => (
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
          options={setup.levels.map((level) => [level, level[0].toUpperCase() + level.slice(1)])}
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
          onKeyDown={(event) => event.key === 'Enter' && (event.preventDefault(), addCity())}
          placeholder="Another city"
          aria-label="Another city"
          className={input}
        />
        <button type="button" onClick={addCity} disabled={!city.trim()} className={`${quiet} disabled:opacity-40`}>
          Add
        </button>
      </div>
      <div className="grid gap-x-4 sm:grid-cols-2">
        <Field label="Pay target" hint="optional, base USD a year">
          <input inputMode="numeric" value={values.target} onChange={(event) => set({ target: event.target.value.replace(/\D/g, '') })} className={input} />
        </Field>
        <Field label="Pay floor" hint="optional, below this ranks lower">
          <input inputMode="numeric" value={values.floor} onChange={(event) => set({ floor: event.target.value.replace(/\D/g, '') })} className={input} />
        </Field>
      </div>
      <div className="mt-3 empty:hidden">
        <Notice>{state?.error}</Notice>
      </div>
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
  ['none', 'No AI', 'Everything except the AI reads and drafts works without one. Nothing about you is sent anywhere.'],
  ['anthropic', 'Claude API key', 'Reads your résumé into the editor, and later the fit read, answers and prep drafts. Billed to your Anthropic account.'],
  ['codex', 'Codex sign-in', 'Uses your ChatGPT plan through the Codex CLI. No key is stored here.'],
  ['jev', 'TypeSafe Jev key', 'A cheap yes-or-no pre-screen of every role. It writes no text, so it cannot read your résumé.'],
]

function Ai({ values, set, back, next }) {
  const settings = useResource('/settings')
  const choice = values.provider ?? 'none'
  const [key, setKey] = useState('')
  const [state, setState] = useState(null)
  const codex = settings.data?.providers.find((provider) => provider.name === 'codex')
  function save(event) {
    event.preventDefault()
    if (choice === 'none') return next()
    setState({ busy: true })
    post('/settings', {
      allowed: { [choice]: true },
      ...(choice !== 'jev' && { order: choice === 'codex' ? ['codex', 'anthropic'] : ['anthropic', 'codex'] }),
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
      <Footer back={back} next={save} busy={state?.busy} disabled={keyed && !key && !settings.data?.providers.find((item) => item.name === choice)?.set} />
    </form>
  )
}

// also on the Résumé tab, where there is no step to go back to
export function Resume({ values, set, first, back, next }) {
  const { name, resumeText: text = '' } = values
  const setText = (resumeText) => set({ resumeText })
  const ai = useResource('/health').data?.llm
  const [mode, setMode] = useState(null)
  const [state, setState] = useState(null)
  // a reload goes on with the form the editor kept as its unpublished draft
  const [start, setStart] = useState(() => (first && localStorage.getItem(draft) ? true : null))
  const field = useRef(null)
  const ready = ai?.ready || false
  const edit = (document, check = []) => {
    localStorage.removeItem(draft)
    setStart(document ? { document: { ...document, name: document.name || name }, check } : true)
  }
  function review({ document, check, cut }, reason = '', sure = 'Check it against your text') {
    const long = cut ? ' Your file is long, so its end was left out.' : ''
    setState({ notice: `${reason}${check.length ? 'Check the pink fields' : sure}, then publish.${long}` })
    edit(document, check)
  }
  // ruled: what the rules read from the file, for when there is no AI or it fails
  async function read(found, ruled) {
    setText(found)
    setState({ busy: 'Reading your résumé…' })
    // asked now: the page may have loaded before the provider was ready
    const able = await get('/health').then(({ llm }) => llm.ready, () => false)
    if (!able && ruled) return review(ruled, 'Read without AI. ')
    post('/setup/parse', { text: found }).then(
      ({ document }) => {
        setState({ notice: 'Read by AI. Check every line against your résumé before you publish.' })
        edit(document)
      },
      ({ body }) => {
        const reason = able ? `The AI couldn’t read it${body?.reason ? ` (${body.reason.replace(/\.$/, '')})` : ''}, so fixed rules did. ` : 'Read without AI. '
        if (ruled ?? body?.document) return review(ruled ?? body, reason)
        setState({ notice: 'Fill in the form from your text.' })
        edit(null)
      },
    )
  }
  async function upload(file) {
    setState({ busy: 'Reading the file…' })
    const data = await new Promise((resolve) => {
      const reader = new FileReader()
      reader.onload = () => resolve(reader.result.split(',')[1])
      reader.readAsDataURL(file)
    })
    post('/setup/extract', { name: file.name, data }).then(
      // a JSON file already says which field is which, so no AI reads it
      (found) => (/\.json$/i.test(file.name) ? review(found, '', 'Check it') : read(found.text, found)),
      (error) => setState({ error: error.body?.error ?? 'Couldn’t read that file.', paste: error.body?.paste }),
    )
    field.current.value = ''
  }

  if (start)
    return (
      <>
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h1 className={heading}>Review and publish your résumé</h1>
          <span className="flex gap-4 font-semibold text-muted">
            <button onClick={() => setStart(null)} className="hover:text-ink">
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
            'Fill in your roles, bullets, skills and education. The preview shows the page; publishing makes version 1, which every tailored résumé starts from.'}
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
            read(text)
          }}
        >
          <Field label="Résumé text">
            <textarea value={text} onChange={(event) => setText(event.target.value)} rows={12} className={`${input} font-mono text-[12px]`} />
          </Field>
          <div className="mt-3 flex gap-3">
            <button type="button" onClick={() => setMode(null)} className={quiet}>
              Cancel
            </button>
            <button disabled={!text.trim() || state?.busy} className={`${primary} disabled:opacity-40`}>
              {state?.busy ?? 'Continue'}
            </button>
          </div>
        </form>
      ) : (
        <div className="mt-5 grid gap-2 sm:grid-cols-2">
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
          <button onClick={() => setMode('paste')} className="rounded-[14px] bg-page px-4 py-3 text-left transition-colors hover:bg-pill">
            <b className="block font-semibold">Paste the text</b>
            <span className="text-[12px] text-muted">From any document</span>
          </button>
          <button onClick={() => edit(null)} className="rounded-[14px] bg-page px-4 py-3 text-left transition-colors hover:bg-pill">
            <b className="block font-semibold">Fill in a form</b>
            <span className="text-[12px] text-muted">Roles, bullets, skills and education</span>
          </button>
          {back && (
            <button onClick={next} className="rounded-[14px] bg-page px-4 py-3 text-left transition-colors hover:bg-pill">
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

function LinkedIn({ back, next }) {
  const [imported, setImported] = useState(false)
  return (
    <>
      <h1 className={heading}>Your LinkedIn network</h1>
      <p className="mt-2 max-w-[60ch] text-muted">
        Optional. LinkedIn can send you a file of your connections, and the app uses it to mark people you already know. The file stays on this
        computer.
      </p>
      <LinkedInImport onImported={() => setImported(true)} />
      <Footer back={back} next={next} label={imported ? 'Continue' : 'Skip'} />
    </>
  )
}

export default function Setup({ setup, close }) {
  const [step, setStep] = useState(setup.progress?.step ?? 0)
  const [failed, setFailed] = useState(false)
  const profile = setup.profile
  const [values, setValues] = useState(() => ({
    name: profile.name,
    github: profile.github,
    track: setup.tracks[0].key,
    targets: setup.tracks[0].targets.map((target) => target.key),
    level: profile.saved && setup.levels.includes(profile.level) ? profile.level : '',
    markets: profile.saved ? profile.markets : [],
    remote: profile.remote,
    target: String(profile.pay.target ?? ''),
    floor: String(profile.pay.floor ?? ''),
    ...setup.progress?.values,
  }))
  const set = (patch) => setValues((previous) => ({ ...previous, ...patch }))
  const go = (to) => () => {
    setStep(to)
    scrollTo(0, 0)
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
        <Resume first={setup.needed} {...props} />
      ) : (
        <Card className="mx-auto max-w-[640px]">
          {step === 0 && <Welcome setup={setup} next={props.next} close={close} />}
          {step === 1 && <You {...props} />}
          {step === 2 && <Authorization {...props} />}
          {step === 3 && <Roles setup={setup} {...props} />}
          {step === 4 && <Ai {...props} />}
          {step === 6 && <LinkedIn {...props} />}
          {step === 7 && (
            <>
              <h1 className={heading}>You’re set</h1>
              <p className="mt-2 max-w-[58ch] text-muted">
                Today fills in while the job boards are read. Everything here is in Settings, and this wizard opens again from there.
              </p>
              <div className="mt-6 flex gap-3">
                <button onClick={finish} className={primary}>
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

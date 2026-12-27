import { useEffect, useRef, useState } from 'react'
import { post, useResource } from './api'
import Gmail from './Gmail'
import Info from './Info'
import LinkedInImport from './LinkedInImport'
import Modal, { Close, input, Notice } from './Modal'
import { Answers, Routine, SecContact, WorkAuthorization } from './Preferences'
import Profile from './Profile'
import { closeSettings } from './routes'
import { FieldError, mayLeave } from './Saved'
import Sources from './Sources'
import Targets from './Targets'
import { short } from './stages'
import { limit } from './typed'
import { Failure, Segmented } from './ui'
import VoiceSettings from './voice/VoiceSettings'
import { Tile, button } from './ui/bento'

const sections = [
  ['profile', 'Profile & targets', 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4 20.5a8 8 0 0 1 16 0'],
  ['sources', 'Job boards', 'M4 8h16v11H4ZM9 8V5h6v3M4 13h6m4 0h6M10 11.5h4v3h-4Z'],
  ['work', 'Work authorization', 'M4 8h16v12H4ZM9 8V5h6v3M4 13h16'],
  ['ai', 'AI', 'm12 3 2 6.5L20.5 12 14 14.5 12 21l-2-6.5L3.5 12 10 9.5Z'],
  ['email', 'Email', 'M4 6h16v12H4ZM4 7.5l8 6 8-6'],
  ['voice', 'Voice', 'M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3ZM5 11a7 7 0 0 0 14 0M12 18v3'],
  ['data', 'Data & privacy', 'M12 3 5 6v5.5c0 4.5 3 7.7 7 9.5 4-1.8 7-5 7-9.5V6Z'],
  ['advanced', 'Advanced', 'M4 7h9M19 7h1M4 17h1M11 17h9M16 4.5v5M8 14.5v5'],
]
const aliases = { preferences: 'profile' }
const sectionOf = (name) => aliases[name] ?? (sections.some(([key]) => key === name) ? name : 'profile')
const about = {
  anthropic: ['The fit read, web search, résumé import and edits, form-answer drafts, prep and Vet summaries.', 'Pay per use, usually cents a day'],
  codex: ['The same features as the Claude API.', 'Uses your ChatGPT plan'],
  jev: ['A quick yes-or-no check of every role, so the fit read skips clear mismatches. It writes no text.', 'A fraction of a cent per role'],
}
const keyLinks = { anthropic: 'https://console.anthropic.com/settings/keys', jev: 'https://docs.typesafe.ai' }
const ready = (provider) => ('set' in provider ? provider.set : provider.status === 'signed-in')

// everything that stops the fit read from running, not just the first thing
function blockers(data) {
  const chain = data.order.map((name) => data.providers.find((provider) => provider.name === name))
  if (chain.some((provider) => provider.allowed && ready(provider) && !provider.limited && !provider.waiting)) return []
  return [
    !chain.some((provider) => provider.allowed) && `Allow ${chain.map((provider) => provider.label).join(' or ')} to receive your data.`,
    ...chain.flatMap((provider) => [
      !ready(provider) &&
        (provider.status === 'missing' ? 'The Codex CLI is not installed in this app.' : provider.name === 'codex' ? 'Sign in to Codex.' : `Add a ${provider.label} key.`),
      provider.waiting && `${provider.label}: ${provider.waiting}`,
      provider.limited && `${provider.label} reached its daily cap. It resumes tomorrow, or raise the cap.`,
    ]),
  ].filter(Boolean)
}

const codexStatus = {
  'signed-in': ['Signed in', 'bg-lime'],
  'signed-out': ['Not signed in', 'bg-amber-500'],
  missing: ['CLI not installed', 'bg-muted/50'],
}
const ago = (at) => new Date(at).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })

function Pill({ dot, children }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-page px-2 py-0.5 text-[11px] font-medium whitespace-nowrap">
      <i className={`size-1.5 rounded-full ${dot}`} />
      {children}
    </span>
  )
}

function Field({ label, hint, children }) {
  return (
    <label className="mt-4 block font-medium">
      {label}
      {hint && <span className="ml-1.5 font-normal text-muted">{hint}</span>}
      <span className="mt-1.5 flex gap-2">{children}</span>
    </label>
  )
}

function CodexSignIn({ provider, signIn, desktop, save }) {
  const login = provider.login
  const [copied, setCopied] = useState(null)
  const act = (action) => post('/settings/codex-login', { action }).then(save.reload, save.failed)
  if (provider.status === 'signed-in') return null
  if (provider.status === 'missing')
    return (
      <p className="mt-3 text-[12px] text-muted">
        {desktop ? 'Codex isn’t installed on this computer. Install the Codex CLI, then reopen Jobbuffet.' : 'This app was built without the Codex CLI, so Codex can’t be used here.'}
      </p>
    )
  const waiting = login.state === 'starting' || login.state === 'waiting'
  return (
    <div className="mt-4 rounded-[14px] bg-page px-4 py-3">
      {login.state === 'waiting' ? (
        <>
          <ol className="grid gap-2">
            <li>
              1. Open{' '}
              <a href={login.url} target="_blank" rel="noopener noreferrer" className="font-semibold underline underline-offset-2">
                {login.url.replace('https://', '')}
              </a>{' '}
              and sign in to ChatGPT.
            </li>
            <li className="flex flex-wrap items-center gap-2">
              2. Enter this code:
              <b className="rounded-lg bg-white px-2 py-1 font-mono text-[15px] tracking-wider">{login.code}</b>
              <button type="button" onClick={() => navigator.clipboard.writeText(login.code).then(() => setCopied('Copied'))} className="text-[12px] font-semibold text-muted underline underline-offset-2 hover:text-ink">
                {copied ?? 'Copy'}
              </button>
            </li>
          </ol>
          <p className="mt-2 text-[12px] text-muted">The code expires in 15 minutes. This page notices when you’re done.</p>
        </>
      ) : (
        <p className="text-[12px] text-muted">
          {login.state === 'failed'
            ? login.error
            : `Signs in with your ChatGPT account. The sign-in ${desktop ? 'is shared with Codex on this computer.' : 'stays in this app, apart from any Codex you use elsewhere.'}`}
        </p>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-3">
        {waiting ? (
          <>
            {login.state === 'starting' && <span className="text-[12px] text-muted">Getting a code…</span>}
            <button type="button" onClick={() => act('cancel')} className={`${button('quiet')} bg-white`}>
              Cancel
            </button>
          </>
        ) : (
          <button type="button" onClick={() => act('start')} className={button('primary')}>
            {login.state === 'failed' ? 'Try again' : 'Sign in to Codex'}
          </button>
        )}
      </div>
      <details className="mt-3 text-[12px] text-muted">
        <summary className="cursor-pointer">Sign in from a terminal instead</summary>
        <code className="mt-1 block font-mono text-[11.5px] break-words text-ink">{signIn}</code>
      </details>
    </div>
  )
}

function Provider({ provider, role, signIn, desktop, test, save }) {
  const [model, setModel] = useState(provider.model)
  const [key, setKey] = useState('')
  const [saving, setSaving] = useState(null)
  const [clicked, setClicked] = useState(false)
  const testing = clicked || test?.running
  useEffect(() => setClicked(false), [test])
  const store = (what, patch) => {
    setSaving(what)
    return save(patch).finally(() => setSaving(null))
  }
  const keyed = 'set' in provider
  const [status, dot] = keyed
    ? provider.source === 'environment'
      ? ['From environment', 'bg-lime']
      : provider.set
        ? ['Key set', 'bg-lime']
        : ['No key', 'bg-amber-500']
    : codexStatus[provider.status]
  const modelChanged = model !== provider.model
  const [enables, costs] = about[provider.name]

  return (
    <Tile className="flex flex-col">
      <h2 className="flex flex-wrap items-center gap-2 text-[14px] font-semibold">
        <span>
          {provider.label}
          <Info label={provider.label}>{enables}</Info>
        </span>
        <span className="rounded-full bg-page px-2 py-0.5 text-[11px] font-medium text-muted">{role}</span>
        <span className="ml-auto">
          <Pill dot={dot}>{status}</Pill>
        </span>
      </h2>
      <p className="mt-1 text-muted">{costs}</p>
      {provider.source === 'environment' && <p className="mt-1 text-muted">Key ending in {provider.last4}, from the app’s environment</p>}
      {!keyed && <CodexSignIn provider={provider} signIn={signIn} desktop={desktop} save={save} />}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <span className="font-medium">
          Send your data
          <Info label={`what ${provider.label} receives`}>
            {provider.decides
              ? 'Your role titles and dates, skills and work authorization line, with each posting. Also messages you paste, job emails the app can’t sort, and commands you type or say.'
              : 'The fit-read profile and postings, your résumé when you ask for an edit, messages you paste to check, which it may look up on the web, job emails the app can’t sort, and commands you type or say. Data & privacy shows the exact profile.'}
          </Info>
        </span>
        <Segmented
          label={`Send data to ${provider.label}`}
          value={provider.allowed}
          options={[
            [true, 'Allowed'],
            [false, 'Off'],
          ]}
          onChange={(allowed) => save({ allowed: { [provider.name]: allowed } })}
        />
      </div>
      {keyed && (
        <form
          onSubmit={(event) => {
            event.preventDefault()
            const entered = key
            setKey('')
            store('key', { keys: { [provider.name]: entered } })
          }}
        >
          <Field
            label="API key"
            hint={
              <a href={keyLinks[provider.name]} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 hover:text-ink">
                Get a key
              </a>
            }
          >
            <input
              type="password"
              value={key}
              onChange={(event) => setKey(event.target.value.trim())}
              placeholder={saving === 'key' ? 'Saving…' : provider.set ? `•••• ${provider.last4}` : provider.name === 'anthropic' ? 'sk-ant-…' : ''}
              disabled={saving === 'key'}
              autoComplete="off"
              spellCheck="false"
              className={input}
            />
            {key && <button className={button('primary')}>Save</button>}
            {!key && provider.source === 'file' && (
              <button
                type="button"
                disabled={saving === 'key'}
                onClick={() => store('key', { keys: { [provider.name]: null } })}
                className={`${button('quiet')} disabled:opacity-50`}
              >
                {saving === 'key' ? 'Removing…' : 'Remove'}
              </button>
            )}
          </Field>
        </form>
      )}
      <details className="mt-4 text-[12px]">
        <summary className="cursor-pointer font-medium text-muted hover:text-ink">Model and environment</summary>
        <form
          onSubmit={(event) => {
            event.preventDefault()
            store('model', { models: { [provider.name]: model } })
          }}
        >
          <Field label="Model" hint={provider.defaultModel ? `default ${provider.defaultModel}` : 'blank uses the CLI’s default'}>
            <input
              value={model}
              onChange={(event) => setModel(event.target.value.trim())}
              placeholder={provider.defaultModel || 'CLI default'}
              spellCheck="false"
              className={input}
            />
            {modelChanged && (
              <button disabled={saving === 'model'} className={`${button('primary')} disabled:opacity-50`}>
                {saving === 'model' ? 'Saving…' : 'Save'}
              </button>
            )}
          </Field>
        </form>
        <p className="mt-2 text-muted">
          {keyed
            ? `Instead of pasting a key, you can set ${provider.env} in the .env file next to compose.yaml.${provider.envSet && provider.source === 'file' ? ' Removing the saved key falls back to it.' : ''}`
            : 'The CLI adds its own instructions, a temporary working directory, the date and the timezone to each call.'}
        </p>
      </details>
      <div className="mt-auto flex min-h-9 flex-wrap items-center gap-3 pt-5">
        <button
          type="button"
          disabled={testing}
          onClick={() => {
            setClicked(true)
            post('/settings/test', { provider: provider.name }).then(save.reload, () => {
              setClicked(false)
              save.failed()
            })
          }}
          className={`${button('quiet')} disabled:opacity-50`}
        >
          {testing ? 'Testing…' : 'Test'}
        </button>
        <p aria-live="polite" className="min-w-0 flex-1 text-[12px]">
          {!testing && test?.ok && (
            <span>
              <b className="font-semibold">Works.</b> <span className="text-muted">{test.model} answered in {(test.ms / 1000).toFixed(1)} s</span>
            </span>
          )}
          {!testing && test?.ok === false && <span className="text-[#b45309]">Failed: {test.error}</span>}
          {!testing && !test && provider.waiting && <span className="text-[#b45309]">{provider.waiting}</span>}
        </p>
      </div>
    </Tile>
  )
}

function Limit({ label, used, value, step, limited, onSave }) {
  const [text, setText] = useState(String(value))
  const [problem, setProblem] = useState(null)
  useEffect(() => setText(String(value)), [value])
  return (
    <form
      className="rounded-[14px] bg-page px-4 py-3"
      onSubmit={(event) => {
        event.preventDefault()
        try {
          onSave(limit(text, step === '1'))
        } catch ({ message }) {
          setProblem(message)
        }
      }}
    >
      <label className="block text-[11.5px] text-muted">
        {label}
        <span className="mt-1 flex flex-wrap items-baseline gap-2 text-ink">
          <b className="text-[18px] font-semibold tabular-nums">{used}</b>
          <span className="text-muted">of</span>
          <input
            inputMode="decimal"
            value={text}
            onChange={(event) => {
              setProblem(null)
              setText(event.target.value)
            }}
            aria-invalid={Boolean(problem)}
            className="w-20 rounded-lg bg-white px-2 py-1 text-[13px] font-semibold tabular-nums shadow-[inset_0_0_0_1px_#0000000f] focus:shadow-[inset_0_0_0_1.5px_#111318] focus:outline-none"
          />
          {text !== String(value) && <button className="rounded-full bg-ink px-3 py-1 text-[12px] font-semibold text-white">Save</button>}
        </span>
      </label>
      <FieldError>{problem}</FieldError>
      {limited && (
        <p role="status" className="mt-1.5 text-[12px] font-medium text-[#b45309]">
          Daily limit reached. Reads resume tomorrow, or raise the limit.
        </p>
      )}
    </form>
  )
}

const featureLabels = {
  'judge-new': 'Fit read, new roles',
  'web-search': 'Web search',
  'triage-kind': 'Messages',
  'judge-refresh': 'Fit read, refreshes',
  prescreen: 'Jev pre-screen',
  'prep-outline': 'Drafts',
  'prep-likely': 'Drafts',
  answers: 'Drafts',
  vet: 'Vet',
  'resume-edit': 'Editor',
  'people-team': 'People',
  test: 'Tests',
}

function Features({ counts }) {
  const totals = {}
  for (const [feature, count] of Object.entries(counts)) {
    const label = featureLabels[feature] ?? feature
    totals[label] = (totals[label] ?? 0) + count
  }
  const rows = Object.entries(totals).sort((a, b) => b[1] - a[1])
  return (
    <p className="mt-3 text-[12.5px] text-muted">
      <span className="font-medium text-ink">Calls today by feature:</span>{' '}
      {rows.length ? rows.map(([label, count]) => `${label} ${count}`).join(' · ') : 'none yet'}
    </p>
  )
}

function useAiSettings() {
  const settings = useResource('/settings')
  const [error, setError] = useState(null)
  const data = settings.data
  const signingIn = data?.providers.some((provider) => ['starting', 'waiting'].includes(provider.login?.state))
  const busy = data && (data.judge.running || data.judge.pool === null || data.web.running || signingIn || Object.values(data.tests).some((test) => test.running))
  useEffect(() => {
    if (!busy) return
    const timer = setInterval(settings.reload, signingIn ? 3000 : 1500)
    return () => clearInterval(timer)
  }, [busy, signingIn, settings.reload])

  const failed = () => setError('Couldn’t save that. Check the value and try again.')
  const save = Object.assign(
    (patch) =>
      post('/settings', patch).then(() => {
        setError(null)
        return settings.reload()
      }, failed),
    { reload: settings.reload, failed },
  )
  return { settings, data, error, save }
}

function Loading({ settings, height = 'h-56' }) {
  return settings.error ? (
    <Tile>
      <Failure what="AI settings" retry={settings.retry} />
    </Tile>
  ) : (
    <div aria-busy="true" aria-label="Loading AI settings" className={`skeleton ${height} rounded-[20px]`} />
  )
}

function WebSearch({ web, save }) {
  return (
    <Tile aria-labelledby="web-title">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="web-title" className="text-heading font-black tracking-[-0.03em]">
            Search the web for jobs
            <Info label="the web search">
              Looks once a day for postings the job boards don’t have, and lists the ones whose page is open. It sends the kind of work, level and places you want.
            </Info>
          </h2>
          <p className="mt-1 text-muted">About ${(web.searches * 0.01).toFixed(2)} a day on the Claude API. Your name and résumé aren’t sent.</p>
        </div>
        <Segmented
          label="Search the web for jobs"
          value={web.on}
          options={[
            [true, 'On'],
            [false, 'Off'],
          ]}
          onChange={(webSearch) => save({ webSearch })}
        />
      </div>
      {web.on && !web.ready && <p className="mt-4 text-amber-900">Set up and allow Claude or Codex below to start.</p>}
      {web.on && web.ready && (
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button type="button" disabled={web.running} onClick={() => post('/settings/web-search', {}).then(save.reload, save.failed)} className={`${button('quiet')} disabled:opacity-50`}>
            {web.running ? 'Searching…' : 'Search now'}
          </button>
          <p role="status" className="text-muted">
            {web.running ? 'This takes a few minutes.' : web.at && `${[`${web.new ?? 0} new`, web.known > 0 && `${web.known} already on a job board`, web.leftOut > 0 && `${web.leftOut} left out by your rules`].filter(Boolean).join(', ')} · ${short(web.at)}, ${ago(web.at)}`}
          </p>
          {web.listed > 0 && !web.running && (
            <a href="#find?research=1" className="font-semibold underline underline-offset-2">
              See them
            </a>
          )}
        </div>
      )}
      <div className="mt-3 empty:hidden">
        <Notice>{web.on && !web.running && web.error && `The last search stopped early. ${web.error}`}</Notice>
      </div>
    </Tile>
  )
}

function Ai() {
  const { settings, data, error, save } = useAiSettings()
  if (!data) return <Loading settings={settings} height="h-96" />

  const [first, second] = data.order
  const generative = data.providers.filter((provider) => !provider.decides)
  const other = generative.find((provider) => provider.name !== first)
  const judge = data.judge
  const limited = (name) => data.providers.find((provider) => provider.name === name).limited
  const missing = blockers(data)
  const stopped = data.enabled && judge.lastError && `The last run stopped early. ${judge.lastError}`
  const screening = data.enabled && judge.screen.error && `The Jev pre-screen stopped early. ${judge.screen.error}`

  return (
    <>
      <Tile>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1 basis-64">
            <h2 id="ai-title" className="text-heading font-black tracking-[-0.03em]">
              AI fit read
            </h2>
            <p className="mt-1 max-w-[62ch] text-muted">
              Re-ranks your top 100 matches against your résumé after each scan.
            </p>
          </div>
          <Segmented
            label="AI fit read"
            value={data.enabled}
            options={[
              [true, 'On'],
              [false, 'Off'],
            ]}
            onChange={(enabled) => save({ enabled })}
          />
        </div>
        {missing.length > 0 && (
          <div className="mt-4 rounded-[14px] bg-amber-50 px-4 py-3 text-amber-900 ring-1 ring-amber-200">
            <p className="font-semibold">{data.enabled ? 'On, but nothing can run yet. To start:' : 'Before it can run:'}</p>
            <ol className="mt-1.5 list-decimal pl-5 text-[12.5px]">
              {missing.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ol>
          </div>
        )}
        {data.enabled && (
          <>
            <div className="mt-5 grid gap-3 sm:grid-cols-3">
              <div className="rounded-[14px] bg-page px-4 py-3">
                <p className="text-[11.5px] text-muted">Postings read</p>
                <p className="mt-1 flex items-baseline gap-2">
                  <b className="text-[18px] font-semibold tabular-nums">{judge.pool === null ? '–' : judge.pool - judge.pending}</b>
                  <span className="text-muted">
                    {judge.pool === null ? 'counting' : `of ${judge.pool}`}
                    {judge.stale > 0 && ` · ${judge.stale} to refresh`}
                    {judge.running && !missing.length ? ' · reading now' : judge.lastRun ? ` · last run ${ago(judge.lastRun)}` : ''}
                  </span>
                </p>
              </div>
              <Limit label="Claude API spend today, daily cap in USD" used={`$${(data.costsToday.anthropic ?? 0).toFixed(2)}`} value={data.budget} step="0.01" limited={limited('anthropic')} onSave={(budget) => save({ budget })} />
              <Limit label="Codex calls today, daily cap" used={data.callsToday.codex ?? 0} value={data.calls} step="1" limited={limited('codex')} onSave={(calls) => save({ calls })} />
              <div className="rounded-[14px] bg-page px-4 py-3">
                <p className="text-[11.5px] text-muted">Pre-screened by Jev</p>
                <p className="mt-1 flex items-baseline gap-2">
                  <b className="text-[18px] font-semibold tabular-nums">{judge.screen.screened ?? '–'}</b>
                  <span className="text-muted">
                    {judge.screen.feed === null ? 'not run yet' : `of ${judge.screen.feed} · ${judge.screen.skipped} skip the read`}
                  </span>
                </p>
              </div>
              <Limit label="Jev spend today, daily cap in USD" used={`$${(data.costsToday.jev ?? 0).toFixed(3)}`} value={data.jevBudget} step="0.01" limited={limited('jev')} onSave={(jevBudget) => save({ jevBudget })} />
              <Limit label="Jev calls today, daily cap" used={data.callsToday.jev ?? 0} value={data.jevCalls} step="1" limited={limited('jev')} onSave={(jevCalls) => save({ jevCalls })} />
            </div>
            <Features counts={data.featuresToday} />
          </>
        )}
        <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-3">
          <span className="flex flex-wrap items-center gap-2.5 font-medium">
            Use
            <Segmented
              label="Primary provider"
              value={first}
              options={generative.map((provider) => [provider.name, provider.label])}
              onChange={(name) => save({ order: second ? [name, ...data.order.filter((item) => item !== name)] : [name] })}
            />
          </span>
          <span className="flex flex-wrap items-center gap-2.5 font-medium">
            Backup
            <Segmented
              label="Backup provider"
              value={second ?? ''}
              options={[
                [other.name, other.label],
                ['', 'None'],
              ]}
              onChange={(name) => save({ order: name ? [first, name] : [first] })}
            />
          </span>
        </div>
        <details className="mt-4 text-[12.5px] text-muted">
          <summary className="cursor-pointer font-medium hover:text-ink">How it works</summary>
          <p className="mt-2 max-w-[70ch]">
            A read is kept until the posting changes, or your role titles and dates, skills, work authorization or the model do; rewording a bullet
            keeps it. Changed reads still rank, marked older, and up to {judge.refresh} a day are read again. With TypeSafe Jev allowed, every
            open role is first pre-screened: roles it is sure are poor skip the read, and the rest not read yet rank on its fit. Switching the
            read off stops a run in progress; drafts and edits you ask for still work, and unclear messages and voice commands go by set rules. The backup answers only when the first provider is unreachable.
          </p>
        </details>
        {(error || stopped || screening) && (
          <div className="mt-4 grid gap-2">
            <Notice>{error}</Notice>
            <Notice>{stopped}</Notice>
            <Notice>{screening}</Notice>
          </div>
        )}
      </Tile>
      <WebSearch web={data.web} save={save} />
      <div className="grid gap-4 lg:grid-cols-2">
        {data.providers.map((provider) => (
          <Provider
            key={provider.name + provider.model}
            provider={provider}
            role={provider.decides ? 'Pre-screen' : provider.name === first ? 'Used first' : provider.name === second ? 'Backup' : 'Not used'}
            signIn={data.signIn}
            desktop={data.desktop}
            test={data.tests[provider.name]}
            save={save}
          />
        ))}
      </div>
    </>
  )
}

function Outbound() {
  const { settings, data, error, save } = useAiSettings()
  if (!data) return <Loading settings={settings} />
  return (
    <Tile>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="data-title" className="text-heading font-black tracking-[-0.03em]">
            What an AI provider receives
          </h2>
          <p className="mt-1 max-w-[62ch] text-muted">
            The profile below, postings, messages you paste to check, job emails the app can’t sort, and commands you type or say, only if you allowed that provider. A story draft also sends that line and its notes.
          </p>
        </div>
        <Segmented
          label="Profile sent"
          value={data.profile}
          options={[
            ['short', 'Titles and skills'],
            ['full', 'Full résumé'],
          ]}
          onChange={(profile) => save({ profile })}
        />
      </div>
      <details className="mt-4">
        <summary className="cursor-pointer font-medium">Show the exact text</summary>
        <pre tabIndex={0} aria-label="The profile sent to a provider" className="mt-2 max-h-80 overflow-auto rounded-[14px] bg-page px-4 py-3 font-mono text-[12px] leading-relaxed whitespace-pre-wrap">
          {data.outbound.replace(/<\/?[a-z]+>/gi, '')}
        </pre>
      </details>
      <details className="mt-3">
        <summary className="cursor-pointer font-medium">When you ask for a résumé edit</summary>
        <p className="mt-2 max-w-[72ch] text-muted">
          Your instruction and the résumé lines in the editor are sent: headline, contact labels without their links, summary, roles, dates, bullets, skills and education.
          Your name is not.
        </p>
      </details>
      <div className="mt-3 empty:hidden">
        <Notice>{error}</Notice>
      </div>
    </Tile>
  )
}

function Privacy() {
  return (
    <>
      <Outbound />
      <Tile>
        <h2 className="text-heading font-black tracking-[-0.03em]">
          People you know on LinkedIn
          <Info label="your LinkedIn file">
            Marks the people you already know at each company. A newer file replaces the list and keeps the companies already known. Files made since December 20, 2026
            don’t say where people work; an older one does.
          </Info>
        </h2>
        <p className="mt-1 text-muted">The file stays on this computer.</p>
        <LinkedInImport />
      </Tile>
      <Tile>
        <h2 className="text-heading font-black tracking-[-0.03em]">Where your data lives</h2>
        <p className="mt-1 max-w-[62ch] text-muted">
          In your data folder on this computer. What leaves it: what is filled in or uploaded on an application form, the AI calls above, Gmail if you
          connect it, the kind of work you want when Workday and Amazon are searched, the names of companies you check, and the contact below.
        </p>
        <div className="mt-3">
          <SecContact />
        </div>
      </Tile>
    </>
  )
}

const views = {
  profile: () => (
    <>
      <Targets />
      <Routine />
      <Answers />
    </>
  ),
  sources: Sources,
  work: WorkAuthorization,
  ai: Ai,
  email: Gmail,
  voice: VoiceSettings,
  data: Privacy,
  advanced: Profile,
}

export default function Settings({ section }) {
  const current = sectionOf(section)
  const body = useRef(null)
  const tabs = useRef(null)
  useEffect(() => {
    body.current.scrollTo({ top: 0 })
    tabs.current.querySelector('[aria-current]').scrollIntoView({ block: 'nearest', inline: 'center' })
  }, [current])
  const View = views[current]
  return (
    <Modal
      label="Settings"
      onClose={closeSettings}
      mayClose={mayLeave}
      size="m-auto h-dvh max-h-none w-full max-w-none sm:h-[min(860px,calc(100dvh-4rem))] sm:w-[calc(100%-4rem)] sm:max-w-[1080px]"
    >
      <div className="flex h-full flex-col overflow-hidden bg-page sm:rounded-[20px]">
        <header className="flex flex-none items-center justify-between border-b border-tile-line py-3 pr-3 pl-5">
          <h1 className="text-title font-black tracking-[-0.02em]">Settings</h1>
          <Close onClick={(event) => event.target.closest('dialog').requestClose()} />
        </header>
        <div className="flex min-h-0 flex-1 max-md:flex-col">
          <nav
            ref={tabs}
            aria-label="Settings sections"
            className="flex flex-none gap-1 overflow-x-auto border-tile-line p-2 max-md:border-b md:w-[220px] md:flex-col md:overflow-y-auto md:border-r md:p-3"
          >
            {sections.map(([key, name, icon]) => (
              <a
                key={key}
                href={`#settings/${key}`}
                aria-current={key === current ? 'page' : undefined}
                className={`flex min-h-10 flex-none items-center gap-2.5 rounded-[10px] px-3 font-semibold whitespace-nowrap transition-colors pointer-coarse:min-h-11 ${
                  key === current ? 'bg-decide text-progress' : 'text-muted hover:bg-ink/[0.06] hover:text-ink'
                }`}
              >
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="flex-none">
                  <path d={icon} />
                </svg>
                {name}
              </a>
            ))}
          </nav>
          <div ref={body} className="min-h-0 min-w-0 flex-1 overflow-y-auto overscroll-contain p-3 sm:p-5">
            <div className="grid min-w-0 gap-3">
              <View />
            </div>
          </div>
        </div>
      </div>
    </Modal>
  )
}

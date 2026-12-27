import { useState } from 'react'
import Info from './Info'
import { currentProfile, post, reloadProfile, reloadSetup, useProfile, useSetup } from './api'
import { input } from './Modal'
import { AutoInput, FieldError, Status, useQueue } from './Saved'
import { chip, Segmented } from './ui'
import { dollars, money } from './typed'
import { Tile, button } from './ui/bento'

const most = 10
const alike = (name, other) => name.toLowerCase() === other.toLowerCase()
const weighed = (profile) => profile.markets.map(({ name, weight }) => ({ name, weight }))

export function Row({ label, name, hint, note, children }) {
  return (
    <div className="border-t border-line py-4 first:border-t-0 sm:grid sm:grid-cols-[190px_1fr] sm:gap-6">
      <div>
        <p className="font-medium">
          {label}
          {hint && <Info label={name ?? label}>{hint}</Info>}
        </p>
        {note && <p className="mt-0.5 text-[12px] text-muted">{note}</p>}
      </div>
      <div className="mt-2.5 min-w-0 sm:mt-0">{children}</div>
    </div>
  )
}

function Weight({ name, value, onSave, onRemove }) {
  const [weight, setWeight] = useState(value)
  const commit = () => weight !== value && onSave(weight).catch(() => setWeight(value))
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_2rem_auto] items-center gap-x-3 gap-y-1 rounded-xl bg-page px-3 py-2 sm:grid-cols-[9rem_minmax(0,1fr)_2rem_auto]">
      <span className="truncate font-medium">{name}</span>
      <input
        type="range"
        min={0}
        max={most}
        value={weight}
        onChange={(event) => setWeight(Number(event.target.value))}
        onPointerUp={commit}
        onKeyUp={commit}
        aria-label={`${name} weight`}
        aria-valuetext={`${weight} of ${most}`}
        className="order-last col-span-3 h-6 w-full accent-ink sm:order-none sm:col-span-1"
      />
      <span className="text-right text-[12px] text-muted tabular-nums">{weight}</span>
      <button type="button" onClick={onRemove} aria-label={`Remove ${name}`} className="rounded-full px-2 py-1 text-[12px] font-semibold text-muted hover:bg-pill hover:text-ink">
        Remove
      </button>
    </li>
  )
}

function Adder({ label, options = [], onAdd }) {
  const [text, setText] = useState('')
  const add = () => {
    if (text.trim()) onAdd(text.trim())
    setText('')
  }
  return (
    <div className="mt-2 flex max-w-80 gap-2">
      <input
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => event.key === 'Enter' && (event.preventDefault(), add())}
        placeholder={label}
        aria-label={label}
        list={options.length ? `${label}-options` : undefined}
        className={input}
      />
      {options.length > 0 && (
        <datalist id={`${label}-options`}>
          {options.map((name) => (
            <option key={name} value={name} />
          ))}
        </datalist>
      )}
      <button type="button" onClick={add} disabled={!text.trim()} className={`${button('quiet')} disabled:opacity-40`}>
        Add
      </button>
    </div>
  )
}

export default function Targets() {
  const found = useProfile()
  const setup = useSetup()
  const queue = useQueue()
  const [state, setState] = useState({})
  if (!found || !setup) return <div aria-busy="true" aria-label="Loading your targets" className="skeleton h-96 rounded-[20px]" />
  if (!found.saved)
    return (
      <Tile className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-heading font-black tracking-[-0.03em]">What you’re looking for</h2>
        <a href="#setup" className={button('primary')}>
          Set it up
        </a>
      </Tile>
    )

  const profile = found.profile
  const save = (field, patch) =>
    queue(() => {
      setState({ [field]: { state: 'saving' } })
      return post('/setup/targets', typeof patch === 'function' ? patch(currentProfile().profile) : patch).then(
        () => {
          setState({ [field]: { state: 'saved' } })
          reloadSetup()
          return reloadProfile()
        },
        (error) => {
          const message = error.body?.error ?? 'Couldn’t save that. Try again.'
          setState({ [error.body?.field ?? field]: { state: 'error', message } })
          throw Error(message)
        },
      )
    })
  const status = (field) => <Status state={state[field]?.state} className="ml-2" />
  const problem = (field) => state[field]?.message && <FieldError>{state[field].message}</FieldError>
  const markets = weighed(profile)
  // over the latest places, so a change made while another is being saved keeps both
  const saveMarkets = (change) => save('markets', (latest) => ({ markets: change(weighed(latest)) }))
  const core = profile.roles.families.filter((family) => family.tier === 'core').map((family) => family.name)
  const level = setup.levels.find((key) => key === profile.level.label)
  const missing = setup.markets.filter((name) => !markets.some((market) => market.name === name))

  return (
    <Tile aria-labelledby="targets-title">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 id="targets-title" className="text-heading font-black tracking-[-0.03em]">
          What you’re looking for
        </h2>
        <a href="#setup" className="text-[12px] font-semibold text-muted underline underline-offset-2 hover:text-ink">
          Run setup again
        </a>
      </div>
      <div className="mt-3">
        <Row label={<>Where {status('markets')}</>} name="where" hint="A higher number ranks that place’s roles higher. 0 keeps them, ranked lowest.">
          <ul className="flex flex-col gap-1.5">
            {profile.remote && <Weight name="Remote (US)" value={profile.remote.weight} onSave={(weight) => save('markets', { remote: weight })} onRemove={() => save('markets', { remote: null }).catch(() => {})} />}
            {markets.map((market) => (
              <Weight
                key={market.name}
                name={market.name}
                value={market.weight}
                onSave={(weight) => saveMarkets((rows) => rows.map((row) => (row.name === market.name ? { ...row, weight } : row)))}
                onRemove={() => saveMarkets((rows) => rows.filter((row) => row.name !== market.name)).catch(() => {})}
              />
            ))}
          </ul>
          <div className="flex flex-wrap items-end gap-x-3">
            <Adder label="Add a city" options={missing} onAdd={(name) => markets.some((market) => alike(market.name, name)) || saveMarkets((rows) => [...rows, { name, weight: 7 }]).catch(() => {})} />
            {!profile.remote && (
              <button type="button" onClick={() => save('markets', { remote: most }).catch(() => {})} className={`${button('quiet')} mt-2`}>
                Add Remote (US)
              </button>
            )}
          </div>
          {problem('markets')}
          {problem('remote')}
        </Row>
        <Row label={<>Role families {status('families')}</>} name="role families" hint="The ones you pick rank highest. The others still show, lower down.">
          <div role="group" aria-label="Role families" className="flex flex-wrap gap-1.5">
            {profile.roles.families.map(({ name }) => {
              const on = core.includes(name)
              return (
                <button
                  key={name}
                  type="button"
                  aria-pressed={on}
                  onClick={() => save('families', { core: on ? core.filter((other) => other !== name) : [...core, name] }).catch(() => {})}
                  className={chip(on)}
                >
                  {name}
                </button>
              )
            })}
          </div>
          {problem('families')}
        </Row>
        <Row label={<>Level {status('level')}</>} name="level" hint="Titles at your level rank highest.">
          <Segmented
            label="Level"
            value={level}
            options={setup.levels.map((key) => [key, key[0].toUpperCase() + key.slice(1)])}
            onChange={(key) => save('level', { level: key }).catch(() => {})}
          />
          {!level && <p className="mt-1.5 text-[12px] text-muted">Now: {profile.level.label}, from the settings file.</p>}
          {problem('level')}
        </Row>
        <Row label="Base pay, USD a year" name="pay" hint="Roles that pay below the floor rank lower, and recruiter messages under it are flagged.">
          <div className="grid max-w-md gap-3 sm:grid-cols-2">
            {[
              ['target', 'Target'],
              ['floor', 'Floor'],
            ].map(([name, text]) => (
              <label key={name} className="block">
                <span className="text-[12px] text-muted">{text}</span>
                <span className="mt-1 block">
                  <AutoInput
                    label={`Pay ${name}`}
                    value={profile.pay[name]}
                    format={dollars}
                    placeholder="Not set"
                    parse={money}
                    save={(amount) => save(name, { pay: { [name]: amount } })}
                    inputMode="numeric"
                    className="tabular-nums"
                  />
                </span>
              </label>
            ))}
          </div>
        </Row>
        <Row label={<>Never show {status('blockedCompanies')}</>}>
          <div className="flex flex-wrap gap-1.5">
            {profile.blockedCompanies.map((name) => (
              <span key={name} className="inline-flex items-center gap-1 rounded-full bg-page py-1 pr-1 pl-3 text-[12px] font-medium">
                {name}
                <button
                  type="button"
                  onClick={() => save('blockedCompanies', { blockedCompanies: profile.blockedCompanies.filter((other) => other !== name) }).catch(() => {})}
                  aria-label={`Show ${name} again`}
                  className="flex size-5 items-center justify-center rounded-full text-muted hover:bg-pill hover:text-ink"
                >
                  ×
                </button>
              </span>
            ))}
            {!profile.blockedCompanies.length && <span className="text-[12px] text-muted">None</span>}
          </div>
          <Adder label="Add a company" onAdd={(name) => save('blockedCompanies', { blockedCompanies: [...profile.blockedCompanies, name] }).catch(() => {})} />
          {problem('blockedCompanies')}
        </Row>
      </div>
    </Tile>
  )
}

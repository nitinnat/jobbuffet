import { useEffect, useRef, useState } from 'react'
import { post, reloadVoice, useResource, useVoice } from '../api'
import { input, Notice } from '../Modal'
import { settingsOf } from '../routes'
import { Segmented } from '../ui'
import { combo, defaultKeys, keyName, saveVoiceKeys, voiceKeys } from './recorder'
import { Tile, button } from '../ui/bento'

const states = {
  missing: ['Not downloaded', 'bg-amber-500'],
  downloading: ['Downloading', 'bg-sky-500'],
  ready: ['Downloaded', 'bg-lime'],
  loaded: ['Loaded in memory', 'bg-lime'],
  error: ['Failed', 'bg-red-500'],
}

function Shortcut({ label, hint, value, hold, onChange }) {
  const [listening, setListening] = useState(false)
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
      <span className="font-medium">
        {label}
        <span className="block text-[12px] font-normal text-muted">{hint}</span>
      </span>
      <button
        type="button"
        data-no-dictation
        aria-label={`${label}: ${keyName(value)}. Press to change`}
        onClick={() => setListening(true)}
        onBlur={() => setListening(false)}
        onKeyDown={(event) => {
          if (!listening || event.repeat || (!hold && ['Control', 'Alt', 'Shift', 'Meta'].includes(event.key))) return
          event.preventDefault()
          event.stopPropagation()
          setListening(false)
          if (event.key === 'Escape') return
          if (hold) onChange(event.code)
          else if (event.ctrlKey || event.altKey || event.metaKey || /^F\d/.test(event.code)) onChange(combo(event))
        }}
        className={`${button('quiet')} min-w-36 font-mono ${listening ? 'ring-2 ring-ink' : ''}`}
      >
        {listening ? (hold ? 'Press a key…' : 'Press a shortcut…') : keyName(value)}
      </button>
    </div>
  )
}

export default function VoiceSettings() {
  const voice = useVoice()
  const settings = useResource('/voice/settings')
  const [keys, setKeys] = useState(voiceKeys)
  const [idle, setIdle] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(null)
  const card = useRef(null)
  const data = settings.data

  useEffect(() => void (data && setIdle(String(data.idleMinutes))), [data])
  const loaded = Boolean(voice && data)
  // the cards above load at their own pace, so the link from a field keeps the card in view until they settle
  useEffect(() => {
    if (!loaded || settingsOf() !== 'voice') return
    const observer = new ResizeObserver(() => card.current.scrollIntoView({ block: 'start' }))
    observer.observe(document.body)
    const timer = setTimeout(() => observer.disconnect(), 3000)
    return () => {
      observer.disconnect()
      clearTimeout(timer)
    }
  }, [loaded])
  useEffect(() => {
    if (voice?.state !== 'downloading') return
    const timer = setInterval(reloadVoice, 1000)
    return () => clearInterval(timer)
  }, [voice?.state])

  const act = (what, path, body) => {
    setBusy(what)
    return post(path, body)
      .then(() => {
        setError(null)
        return Promise.all([settings.reload(), reloadVoice()])
      }, () => setError('Couldn’t save that. Try again.'))
      .finally(() => setBusy(null))
  }
  const remember = (patch) => {
    const next = { ...keys, ...patch }
    saveVoiceKeys(next)
    setKeys(next)
  }

  if (!voice || !data)
    return settings.error ? null : <div ref={card} aria-busy="true" aria-label="Loading voice settings" className="skeleton h-56 rounded-[20px]" />

  const [status, dot] = states[voice.state]
  const installed = voice.state === 'ready' || voice.state === 'loaded'
  return (
    <Tile className="scroll-mt-4" aria-labelledby="voice-title" ref={card}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="voice-title" className="text-heading font-black tracking-[-0.03em]">
            Voice
          </h2>
          <p className="mt-1 max-w-[62ch] text-muted">
            Dictate into any text field with the mic that appears on it, or by holding a key. Speech is transcribed by a model on this computer;
            audio never leaves it. Off by default.
          </p>
        </div>
        <Segmented
          label="Voice"
          value={data.enabled}
          options={[
            [true, 'On'],
            [false, 'Off'],
          ]}
          onChange={(enabled) => act('enabled', '/voice/settings', { enabled })}
        />
      </div>

      <div className="mt-5 rounded-[14px] bg-page px-4 py-3">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <p className="min-w-44 flex-1">
            <span className="text-[11.5px] text-muted">Speech model</span>
            <b className="block font-mono text-[13px] font-semibold break-words">{voice.model}</b>
          </p>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white px-2 py-0.5 text-[11px] font-medium whitespace-nowrap">
            <i className={`size-1.5 rounded-full ${dot}`} />
            {status}
            {voice.state === 'downloading' && ` ${Math.round(voice.progress * 100)}%`}
          </span>
          {(voice.state === 'missing' || voice.state === 'error') && (
            <button disabled={busy === 'model'} onClick={() => act('model', '/voice/download', {})} className={`${button('primary')} disabled:opacity-50`}>
              {voice.state === 'error' ? 'Try again' : 'Download'}
            </button>
          )}
          {installed && (
            <button disabled={busy === 'model'} onClick={() => act('model', '/voice/remove', {})} className={`${button('quiet')} bg-white disabled:opacity-50`}>
              {busy === 'model' ? 'Removing…' : 'Remove'}
            </button>
          )}
        </div>
        {voice.state === 'downloading' && (
          <div role="progressbar" aria-label="Model download" aria-valuemin="0" aria-valuemax="100" aria-valuenow={Math.round(voice.progress * 100)} className="mt-3 h-1.5 overflow-hidden rounded-full bg-white">
            <div className="h-full rounded-full bg-ink transition-[width] duration-500" style={{ width: `${voice.progress * 100}%` }} />
          </div>
        )}
        {voice.state === 'error' && <p className="mt-2 text-[12px] text-[#b45309]">{voice.error}</p>}
        {data.enabled && voice.state === 'missing' && <p className="mt-2 text-[12px] text-muted">Download the model to start dictating.</p>}
      </div>

      <form
        className="mt-4 flex flex-wrap items-center justify-between gap-x-4 gap-y-2"
        onSubmit={(event) => {
          event.preventDefault()
          act('idle', '/voice/settings', { idleMinutes: Number(idle) })
        }}
      >
        <label htmlFor="voice-idle" className="font-medium">
          Unload when idle
          <span className="block text-[12px] font-normal text-muted">Frees its memory after this many minutes unused; the next dictation loads it again.</span>
        </label>
        <span className="flex items-center gap-2">
          <span className="w-20">
            <input id="voice-idle" type="number" min="1" value={idle} onChange={(event) => setIdle(event.target.value)} className={`${input} tabular-nums`} />
          </span>
          <span className="text-muted">min</span>
          {Number(idle) !== data.idleMinutes && idle !== '' && <button className={button('primary')}>Save</button>}
        </span>
      </form>

      <div className="mt-4 grid gap-3">
        <Shortcut label="Hold to talk" hint="Hold it while a field has focus, speak, release to insert." value={keys.hold} hold onChange={(hold) => remember({ hold })} />
        <Shortcut label="Start or stop" hint="Press once to listen and again to insert. Esc cancels." value={keys.toggle} onChange={(toggle) => remember({ toggle })} />
        {(keys.hold !== defaultKeys.hold || keys.toggle !== defaultKeys.toggle) && (
          <button type="button" onClick={() => remember(defaultKeys)} className="justify-self-end text-[12px] font-semibold text-muted underline underline-offset-2 hover:text-ink">
            Reset shortcuts
          </button>
        )}
      </div>

      {data.enabled && installed && (
        <label className="mt-4 block font-medium">
          Try it
          <textarea rows="2" placeholder="Click the mic or hold the key, then speak" className={`${input} mt-1.5 block resize-none`} />
        </label>
      )}
      {error && (
        <div className="mt-4">
          <Notice>{error}</Notice>
        </div>
      )}
    </Tile>
  )
}

import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useVoice } from '../api'
import { combo, keyName, useRecorder, voiceKeys } from './recorder'

const dictatable = (element) =>
  element instanceof HTMLElement &&
  !element.closest('[data-no-dictation]') &&
  (element.isContentEditable || (element.matches('textarea, input[type=text], input[type=search], input:not([type])') && !element.readOnly && !element.disabled))

function insert({ element, start, end, range }, text) {
  if (!element.isConnected) return
  element.focus()
  if (range) {
    getSelection().removeAllRanges()
    getSelection().addRange(range)
  } else element.setSelectionRange(start, end)
  const spaced = range ? text : `${/\S/.test(element.value[start - 1] ?? '') ? ' ' : ''}${text}${/\S/.test(element.value[end] ?? '') ? ' ' : ''}`
  // insertText keeps the browser's undo history and fires the input event React listens for
  if (document.execCommand('insertText', false, spaced) || range) return
  element.setRangeText(spaced, start, end, 'end')
  element.dispatchEvent(new Event('input', { bubbles: true }))
}

function Mic() {
  return (
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <rect x="9" y="2.5" width="6" height="12" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3.5" />
    </svg>
  )
}

// a mic on whichever text field has focus, plus hold-to-talk and a toggle shortcut; [data-no-dictation] opts a field out
export default function Dictation() {
  const voice = useVoice()
  const ready = voice?.enabled && ['ready', 'loaded'].includes(voice.state)
  const recorder = useRecorder()
  const [field, setField] = useState(null)
  const [box, setBox] = useState(null)
  const [setup, setSetup] = useState(false)
  const target = useRef(null)
  const actions = useRef(null)
  const busy = recorder.status === 'recording' || recorder.status === 'transcribing'
  const shown = busy ? target.current?.element : field

  const begin = () => {
    const element = document.activeElement
    if (!dictatable(element) || recorder.status === 'transcribing') return
    if (!ready) return setSetup(true)
    target.current = {
      element,
      start: element.selectionStart,
      end: element.selectionEnd,
      range: element.isContentEditable && getSelection().rangeCount ? getSelection().getRangeAt(0).cloneRange() : null,
    }
    recorder.start()
  }
  const finish = async () => {
    const text = await recorder.stop()
    if (text) insert(target.current, text)
  }
  actions.current = { begin, finish, recorder, setup }

  useEffect(() => {
    if (!voice?.enabled) return
    let held = null
    const focus = (event) => {
      setSetup(false)
      setField(dictatable(event.target) ? event.target : null)
    }
    const down = (event) => {
      const { begin, finish, recorder, setup } = actions.current
      const keys = voiceKeys()
      if (held && event.code !== keys.hold) {
        held = null
        recorder.cancel()
      }
      if (event.key === 'Escape' && (recorder.status !== 'idle' || setup)) {
        event.preventDefault()
        event.stopPropagation()
        setSetup(false)
        return recorder.cancel()
      }
      if (event.repeat || !dictatable(document.activeElement)) return
      if (event.code === keys.hold && !held) {
        event.preventDefault()
        held = performance.now()
        begin()
      } else if (combo(event) === keys.toggle) {
        event.preventDefault()
        recorder.status === 'recording' ? finish() : begin()
      }
    }
    const up = (event) => {
      if (!held || event.code !== voiceKeys().hold) return
      event.preventDefault()
      const { finish, recorder } = actions.current
      // a tap is a modifier on its way to another key, not speech
      performance.now() - held < 300 ? recorder.cancel() : finish()
      held = null
    }
    const blur = () => held && ((held = null), actions.current.recorder.cancel())
    setField(dictatable(document.activeElement) ? document.activeElement : null)
    document.addEventListener('focusin', focus)
    document.addEventListener('keydown', down, true)
    document.addEventListener('keyup', up, true)
    addEventListener('blur', blur)
    return () => {
      document.removeEventListener('focusin', focus)
      document.removeEventListener('keydown', down, true)
      document.removeEventListener('keyup', up, true)
      removeEventListener('blur', blur)
    }
  }, [voice?.enabled])

  useEffect(() => {
    if (!shown) return setBox(null)
    const place = () => setBox((shown.isConnected && document.activeElement === shown) || busy ? shown.getBoundingClientRect() : null)
    place()
    const observer = new ResizeObserver(place)
    observer.observe(shown)
    addEventListener('scroll', place, true)
    addEventListener('resize', place)
    document.addEventListener('focusout', place)
    document.addEventListener('focusin', place)
    return () => {
      observer.disconnect()
      removeEventListener('scroll', place, true)
      removeEventListener('resize', place)
      document.removeEventListener('focusout', place)
      document.removeEventListener('focusin', place)
    }
  }, [shown, busy])

  useEffect(() => {
    if (recorder.status !== 'error') return
    const timer = setTimeout(recorder.cancel, 8000)
    return () => clearTimeout(timer)
  }, [recorder.status, recorder.cancel])

  if (!voice?.enabled) return null
  const keys = voiceKeys()
  const shortcuts = `${keyName(keys.hold)} (hold), or ${keyName(keys.toggle)}`
  const message = setup
    ? 'setup'
    : { recording: 'Listening… Esc cancels', transcribing: 'Transcribing…', error: recorder.error }[recorder.status]
  const status = (
    <p role="status" className="sr-only">
      {setup ? 'Set up voice in Settings to dictate.' : message}
    </p>
  )
  if (!box) return createPortal(status, document.body)

  const inside = box.height >= 28 && box.width >= 120
  const size = 26
  const top = inside ? (box.height > 48 ? box.bottom - size - 6 : box.top + (box.height - size) / 2) : box.top + (box.height - size) / 2
  const left = inside ? box.right - size - 6 : box.right + 6
  const below = top < 44
  const label = !ready
    ? 'Set up voice in Settings'
    : recorder.status === 'recording'
      ? 'Stop and insert dictation'
      : recorder.status === 'transcribing'
        ? 'Transcribing'
        : `Dictate into this field: ${shortcuts}`

  return createPortal(
    <div data-no-dictation className="print:hidden">
      {status}
      <button
        type="button"
        tabIndex={-1}
        aria-label={label}
        title={label}
        aria-keyshortcuts={[keys.hold, keys.toggle].join(' ')}
        aria-pressed={recorder.status === 'recording'}
        disabled={recorder.status === 'transcribing'}
        onPointerDown={(event) => event.preventDefault()}
        onMouseDown={(event) => event.preventDefault()}
        onClick={() => (!ready ? setSetup((open) => !open) : recorder.status === 'recording' ? finish() : begin())}
        style={{
          top,
          left,
          width: size,
          height: size,
          boxShadow: recorder.status === 'recording' ? `0 0 0 ${2 + recorder.level * 9}px #ef444433` : undefined,
        }}
        className={`fixed z-[60] flex items-center justify-center rounded-full transition-[background-color,color,box-shadow] duration-75 ${
          recorder.status === 'recording'
            ? 'bg-red-500 text-white'
            : recorder.status === 'transcribing'
              ? 'bg-pill text-ink'
              : ready
                ? 'bg-white/90 text-muted shadow-[0_0_0_1px_#0000001a] hover:bg-white hover:text-ink'
                : 'bg-white/90 text-muted/60 shadow-[0_0_0_1px_#0000001a] hover:text-muted'
        }`}
      >
        {recorder.status === 'transcribing' ? <i className="size-3 animate-spin rounded-full border-2 border-ink/25 border-t-ink" /> : <Mic />}
      </button>
      {message && (
        <div
          style={{ top: below ? top + size + 8 : undefined, bottom: below ? undefined : innerHeight - top + 8, right: Math.max(8, innerWidth - left - size) }}
          className={`fixed z-[60] max-w-[min(320px,calc(100vw-16px))] rounded-xl px-3 py-1.5 text-[12px] font-medium shadow-[0_8px_24px_-8px_#0a0f1e40] ${
            recorder.status === 'error' && !setup ? 'bg-amber-50 text-amber-900 ring-1 ring-amber-200' : 'bg-ink text-white'
          }`}
        >
          {setup ? (
            <a href="#settings/voice" onMouseDown={(event) => event.preventDefault()} onClick={() => setSetup(false)} className="underline underline-offset-2">
              Set up voice in Settings
            </a>
          ) : (
            message
          )}
        </div>
      )}
    </div>,
    shown.closest('dialog[open]') ?? document.body,
  )
}

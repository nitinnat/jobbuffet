import { useEffect, useRef, useState } from 'react'
import { get, post, useVoice } from '../api'
import Modal, { Close, Notice } from '../Modal'
import { Button, Chip } from '../ui/bento'
import { kinds } from '../MessageStep'
import { openSettings } from '../routes'
import { addressOf } from '../search'
import { context, send, slug } from './commands'
import { useRecorder } from './recorder'

const yes = /^\s*(?:yes|yeah|yep|sure|ok(?:ay)?|confirm|do it|go ahead)\b/i
const no = /^\s*(?:no|nope|cancel|stop|never ?mind)\b/i
// a pause this long after speech ends the recording, and no command runs longer than the cap
const pause = { level: 0.15, ms: 1200, cap: 15000 }
const stay = (tab) => (tab === 'Today' ? 'Today' : 'Roles')
// the tab whose view carries out a command; the view does it with the same actions its own buttons use
const where = {
  'roles.filter': () => 'Roles',
  'role.open': ({ role }) => (role.lead ? 'Pipeline' : 'Roles'),
  verdict: (slots, tab) => stay(tab),
  'role.tailor': (slots, tab) => stay(tab),
  'company.vet': () => 'Vet',
  'lead.note': () => 'Pipeline',
  'sprint.start': () => 'Today',
}
const keys = ['↵', '⌘↵', '⌥↵']
const link = (text) => /^https?:\/\/\S+$/i.test(text) && URL.canParse(text)
// a message pasted whole: a recruiter's email or LinkedIn note, as opposed to a command or a company's name
const message = (text) => text.length > 160 || text.includes('\n') || /^(?:hi|hey|hello|dear)\b/i.test(text) || /\S+@\S+\.[a-z]{2,}/i.test(text)
// a bare address such as cresta.ai, which no command is
const site = (text) => /^[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}$/i.test(text)
const plain = (text) => text.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{M}\p{N}]/gu, '')

// opens the box from anywhere, optionally with text in it
export const openPalette = (text = '') => dispatchEvent(new CustomEvent('palette', { detail: text }))

// only a voice on this device: a browser's network voices would send the text away
function speak(text) {
  const voice = globalThis.speechSynthesis?.getVoices().find((item) => item.localService && item.lang.startsWith('en'))
  if (voice) speechSynthesis.speak(Object.assign(new SpeechSynthesisUtterance(text), { voice }))
}

function Mic({ live }) {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true" className={live ? 'animate-pulse' : ''}>
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
    </svg>
  )
}

export default function Talk({ tab }) {
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const [said, setSaid] = useState('')
  const [phase, setPhase] = useState(null)
  const [read, setRead] = useState(null)
  const [picked, setPicked] = useState(0)
  const [lines, setLines] = useState(null)
  const [error, setError] = useState(null)
  const voice = useVoice()
  const speech = voice?.enabled && ['ready', 'loaded'].includes(voice.state)
  const recorder = useRecorder()
  const listening = recorder.status === 'recording'
  // a reply to a command the user has moved past is ignored
  const asked = useRef(0)
  const waiting = useRef(null)
  const heard = useRef({ spoke: false, quiet: null, started: 0 })
  const command = read?.command
  const ready = command?.confirm && !command.missing.length
  const offers = read?.offers ?? []

  useEffect(() => {
    const onKey = (event) => {
      if (!(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== 'k' || event.repeat) return
      event.preventDefault()
      open ? close() : show()
    }
    const onOpen = (event) => show(event.detail)
    addEventListener('keydown', onKey)
    addEventListener('palette', onOpen)
    return () => {
      removeEventListener('keydown', onKey)
      removeEventListener('palette', onOpen)
    }
  })

  useEffect(() => {
    if (!listening) {
      if (recorder.status === 'error') waiting.current?.('')
      return
    }
    const now = performance.now()
    const state = heard.current
    if (recorder.level > pause.level) Object.assign(state, { spoke: true, quiet: null })
    else if (state.spoke) state.quiet ??= now
    if ((state.quiet && now - state.quiet > pause.ms) || now - state.started > pause.cap) finish()
  }, [recorder.level, recorder.status])

  function reset() {
    asked.current++
    setSaid('')
    setPhase(null)
    setRead(null)
    setPicked(0)
    setLines(null)
    setError(null)
  }

  function show(start = '') {
    reset()
    setText(start)
    setOpen(true)
  }

  function close() {
    reset()
    setText('')
    recorder.cancel()
    waiting.current?.('')
    setOpen(false)
  }

  // records until a pause after speech, Enter, or the mic button; resolves to the text, or '' without speech set up
  async function hear() {
    if (!speech) return ''
    const ask = asked.current
    heard.current = { spoke: false, quiet: null, started: performance.now() }
    recorder.start()
    const text = await new Promise((resolve) => (waiting.current = resolve))
    return ask === asked.current ? text : null
  }

  async function finish() {
    const resolve = waiting.current
    waiting.current = null
    if (resolve) resolve(((await recorder.stop()) ?? '').trim())
  }

  async function listen() {
    reset()
    const spoken = await hear()
    if (spoken) interpret(spoken, true)
  }

  function go(view, command) {
    close()
    if (view !== tab) location.hash = '#' + slug(view)
    send(command)
  }

  const vet = (name) => ({ label: `Check ${name}`, detail: 'Company page background: trust check on the sender and domain, filings, press', run: () => go('Vet', { handler: 'company.vet', slots: { company: { name } } }) })

  function offersFor(spoken, kind, found) {
    if (kind === 'link') {
      const host = new URL(spoken).hostname.replace(/^www\./, '')
      return {
        summary: `A link to ${host}`,
        offers: [
          { label: 'Add to Applications', detail: 'Opens the add-role form with this link, to review before it is saved', run: () => go('Pipeline', { handler: 'lead.add', slots: { url: spoken } }) },
          ...(window.applying ? [] : [{ label: 'Capture the posting', detail: 'Opens the posting in a new tab: click the Capture bookmark there to bring it in', run: () => (close(), window.open(spoken, '_blank', 'noopener')) }]),
          vet(host),
        ],
      }
    }
    if (kind === 'message') {
      const { company, recruiterType, employment } = found.extracted
      const who = company.value || 'an unnamed company'
      const facts = [recruiterType.value, employment.value].filter(Boolean).join(', ').toLowerCase()
      const triage = (reply) => go('Pipeline', { handler: 'lead.triage', slots: { text: spoken, result: found, reply } })
      if (found.message.kind !== 'pitch')
        return {
          summary: found.message.kind ? `${kinds[found.message.kind]}${found.message.company ? ` from ${found.message.company}` : ''}` : 'Not sure what this message is',
          offers: [{ label: 'Review it', run: () => triage(false) }],
        }
      return {
        summary: `Looks like a recruiter message from ${who}${facts ? ` (${facts})` : ''}`,
        verdict: found.verdict,
        offers: [
          { ...vet(spoken), label: `Check ${company.value || 'the company'}` },
          { label: 'Add to Applications', detail: found.match ? 'Matches a lead you have: review the facts, then attach' : 'Review the facts it read, then add the lead', run: () => triage(false) },
          { label: 'Draft a reply', detail: 'A reply to edit and copy', run: () => triage(true) },
        ],
      }
    }
    return {
      summary: site(spoken) ? `“${spoken}” reads as a company’s site` : `No command matched, so “${spoken}” reads as a company`,
      offers: [
        ...(site(spoken) ? [vet(spoken)] : []),
        {
          label: `Open ${spoken}`,
          detail: 'Its company page, if it is in your feed or applications',
          run: async () => {
            const rows = await get('/companies').catch(() => null)
            const row = rows?.find((item) => plain(item.name) === plain(spoken))
            if (!row) return setError(rows ? `${spoken} isn’t in your feed or applications yet. Check it instead.` : 'Couldn’t load your companies. Try again.')
            close()
            location.hash = `#companies/${encodeURIComponent(row.key)}`
          },
        },
        ...(site(spoken) ? [] : [vet(spoken)]),
      ],
    }
  }

  async function interpret(spoken, voiced) {
    const ask = ++asked.current
    setText(spoken)
    setSaid(spoken)
    setRead(null)
    setPicked(0)
    setLines(null)
    setError(null)
    setPhase('thinking')
    const failed = (failure) => ask === asked.current && setError(failure.body?.error ?? 'Couldn’t read that. Try again.')
    if (link(spoken)) return (setPhase(null), setRead(offersFor(spoken, 'link')))
    if (site(spoken)) return (setPhase(null), setRead(offersFor(spoken, 'company')))
    const known = (found) => found.recognised || (!found.message.kind && found.message.guesses.length > 0)
    if (message(spoken)) {
      const found = await post('/triage', { text: spoken, fields: {} }).catch(failed)
      if (ask !== asked.current) return
      setPhase(null)
      if (!found) return
      if (known(found)) return setRead(offersFor(spoken, 'message', found))
    }
    const found = await post('/voice/command', { text: spoken, context: { ...context, tab } }).catch(failed)
    if (ask !== asked.current) return
    setPhase(null)
    if (!found) return
    if (found.action === 'none') {
      if (spoken.split(/\s+/).length <= 5) return setRead(offersFor(spoken, 'company'))
      // no command says this, so it can be a short message
      const note = message(spoken) ? null : await post('/triage', { text: spoken, fields: {} }).catch(() => null)
      if (ask !== asked.current) return
      return setRead(note && known(note) ? offersFor(spoken, 'message', note) : { command: found })
    }
    setRead({ command: found })
    if (found.missing.length) return
    if (found.confirm) setText('')
    if (!found.confirm) return run(found)
    if (!voiced) return
    const answer = await hear()
    if (yes.test(answer ?? '')) run(found)
    else if (no.test(answer ?? '')) close()
  }

  async function today() {
    const ask = asked.current
    const jobs = (await get('/today').catch(() => null))?.jobs
    if (ask !== asked.current) return
    if (!jobs) return setError('Couldn’t load Today’s roles.')
    const top = jobs.slice(0, 3).map((job) => `${job.title} at ${job.company}`)
    setLines(top)
    speak(top.length ? `Your top roles today: ${top.join('. ')}.` : 'Nothing is in Today’s queue yet.')
  }

  function run(found) {
    const { handler, slots } = found
    if (handler === 'today.read') return today()
    if (handler === 'nav') return (close(), (location.hash = '#' + slug(slots.tab)))
    if (handler === 'settings.open') return (close(), openSettings(slots.section))
    if (handler === 'search.open') return (close(), (location.hash = addressOf(slots.search.filters, slots.search.id)))
    if (handler === 'company.open') return (close(), (location.hash = `#companies/${encodeURIComponent(slots.company.key)}`))
    go(where[handler](slots, tab), found)
  }

  function submit(index = picked) {
    if (listening) return finish()
    const typed = text.trim()
    if (ready && (!typed || yes.test(typed))) return run(command)
    if (ready && no.test(typed)) return close()
    if (typed && typed !== said) return interpret(typed, false)
    offers[index]?.run()
  }

  function onKey(event) {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      if (!offers.length) return
      event.preventDefault()
      setPicked((index) => (index + (event.key === 'ArrowDown' ? 1 : offers.length - 1)) % offers.length)
    }
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    submit(event.metaKey || event.ctrlKey ? 1 : event.altKey ? 2 : picked)
  }

  const placeholder = listening
    ? 'Listening…'
    : recorder.status === 'transcribing'
      ? 'Transcribing…'
      : ready
        ? 'Say or type yes or no'
        : 'Paste a link, a recruiter message or a company, or type a command like “find remote roles”'

  return (
    <>
      <button
        onClick={() => show()}
        aria-label="Paste or say anything"
        aria-keyshortcuts="Meta+K Control+K"
        title="Paste or say anything (⌘K or Ctrl+K)"
        className="flex h-10 items-center gap-2 rounded-[10px] bg-neutral px-3 text-muted ring-1 ring-tile-line ring-inset transition-colors hover:text-ink lg:w-[230px]"
      >
        <Mic />
        <span className="hidden flex-1 text-left lg:inline">Paste or say anything</span>
        <kbd aria-hidden="true" className="hidden rounded-[6px] bg-page px-1.5 py-0.5 font-sans text-meta font-bold text-ink sm:pointer-fine:inline">⌘K</kbd>
      </button>
      {open && (
        <Modal label="Paste or say anything" onClose={close} size="mx-auto mt-[10vh] w-[calc(100%-1.5rem)] max-w-[620px]">
          <div data-no-dictation className="rounded-tile bg-neutral p-3 shadow-deck sm:p-4">
            <div className="flex items-start gap-2">
              <button
                type="button"
                onClick={() => (listening ? finish() : listen())}
                disabled={!speech || recorder.status === 'transcribing'}
                aria-label={listening ? 'Stop listening' : 'Speak'}
                aria-pressed={listening}
                className={`flex size-11 flex-none items-center justify-center rounded-[10px] transition-colors disabled:opacity-40 ${listening ? 'bg-urgent text-ink' : 'bg-page hover:bg-pill'}`}
              >
                <Mic live={listening} />
              </button>
              <textarea
                autoFocus
                rows={1}
                value={text}
                onChange={(event) => setText(event.target.value)}
                onKeyDown={onKey}
                maxLength={8000}
                aria-label="Link, message, company or command"
                aria-describedby="palette-keys"
                placeholder={placeholder}
                className="max-h-[40vh] min-h-11 w-full resize-none rounded-[10px] bg-page px-3 py-2.5 text-[16px] leading-[1.45] font-semibold text-ink [field-sizing:content] placeholder:font-normal placeholder:text-muted focus:outline-2 focus:outline-ink sm:text-[14px]"
              />
              <Close onClick={close} />
            </div>
            {!speech && voice && (
              <p className="mt-2 px-1 text-meta text-muted">
                Speech is off or its model isn’t downloaded, so type or paste, or set it up in{' '}
                <a href="#settings/voice" onClick={close} className="font-semibold text-ink underline underline-offset-2">
                  Settings, Voice
                </a>
                .
              </p>
            )}
            <div role="status" aria-live="polite">
              {phase === 'thinking' && <div className="skeleton mt-3 h-24 rounded-[12px]" aria-label="Reading it" />}
              {read?.summary && (
                <div className="mt-3 flex flex-wrap items-center gap-2 px-1">
                  <p className="font-bold">{read.summary}</p>
                  {read.verdict && <Chip tone={read.verdict === 'decline' ? 'urgent' : read.verdict === 'reply' ? 'progress' : 'neutral'}>{{ reply: 'Worth a reply', ask_first: 'Ask first', decline: 'Decline' }[read.verdict]}</Chip>}
                </div>
              )}
              {command && (
                <div className={`mt-3 rounded-[12px] px-3.5 py-3 ${command.action === 'none' || command.missing.length ? 'bg-amber-50 text-amber-900' : 'bg-page'}`}>
                  <p className="font-semibold">{command.summary}</p>
                  {lines && (
                    <ol className="mt-2 list-decimal pl-5">
                      {lines.length ? lines.map((line) => <li key={line}>{line}</li>) : <li className="list-none">Nothing is in Today’s queue yet.</li>}
                    </ol>
                  )}
                  {ready && command.changes && <p className="mt-1 text-meta text-muted">This changes your data, so it waits for you. It sends nothing to anyone.</p>}
                </div>
              )}
            </div>
            {offers.length > 0 && (
              <ul aria-label="What it can do" className="mt-2 flex flex-col gap-1">
                {offers.map((offer, index) => (
                  <li key={offer.label}>
                    <button
                      type="button"
                      onClick={() => offer.run()}
                      onMouseEnter={() => setPicked(index)}
                      aria-current={index === picked || undefined}
                      className={`flex min-h-11 w-full items-center gap-3 rounded-[10px] px-3 py-2 text-left transition-colors ${index === picked ? 'bg-decide text-page' : 'hover:bg-page'}`}
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block font-bold">{offer.label}</span>
                        <span className={`block text-meta ${index === picked ? 'text-[#c8c8c2]' : 'text-muted'}`}>{offer.detail}</span>
                      </span>
                      <kbd className={`hidden rounded-[6px] px-1.5 py-0.5 font-sans text-meta font-bold sm:pointer-fine:inline ${index === picked ? 'bg-progress text-ink' : 'bg-page text-ink'}`}>{keys[index]}</kbd>
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {(error || recorder.error) && (
              <div className="mt-3">
                <Notice>{error ?? recorder.error}</Notice>
              </div>
            )}
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 px-1">
              <p id="palette-keys" className="text-meta text-muted pointer-coarse:hidden">
                {ready ? 'Enter or “yes” confirms, Esc or “no” cancels.' : offers.length ? '↑↓ to choose, Enter runs it. Nothing is sent anywhere.' : 'Enter reads it, Shift+Enter for a new line, Esc closes.'}
              </p>
              {ready && (
                <div className="flex gap-2">
                  <Button variant="quiet" onClick={close}>
                    Cancel
                  </Button>
                  <Button onClick={() => run(command)}>Confirm</Button>
                </div>
              )}
            </div>
          </div>
        </Modal>
      )}
    </>
  )
}

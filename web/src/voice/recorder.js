import { useCallback, useEffect, useRef, useState } from 'react'
import { useVoice } from '../api'

const encoded = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/webm']
const reasons = {
  NotAllowedError: 'Microphone access is blocked. Allow it for this site from the icon beside the address bar, or for Jobbasaur in your computer’s privacy settings, then try again.',
  SecurityError: 'Microphone access is blocked. Allow it for this site from the icon beside the address bar, or for Jobbasaur in your computer’s privacy settings, then try again.',
  NotFoundError: 'No microphone found. Connect one and try again.',
  NotReadableError: 'Another app is using the microphone.',
}
export const reason = (error) => reasons[error.name] ?? error.message

function mediaRecorder(stream, mimeType) {
  const recorder = new MediaRecorder(stream, { mimeType })
  const chunks = []
  recorder.ondataavailable = (event) => chunks.push(event.data)
  recorder.start()
  return () =>
    new Promise((resolve) => {
      recorder.onstop = () => resolve(new Blob(chunks, { type: mimeType.split(';')[0] }))
      recorder.stop()
    })
}

// 16 kHz mono 16-bit PCM, for browsers whose MediaRecorder makes neither WebM nor Ogg and servers without ffmpeg
function wavRecorder(context, source) {
  const processor = context.createScriptProcessor(4096, 1, 1)
  const chunks = []
  processor.onaudioprocess = (event) => chunks.push(event.inputBuffer.getChannelData(0).slice())
  source.connect(processor)
  processor.connect(context.destination)
  return async () => {
    processor.disconnect()
    const input = new Float32Array(chunks.reduce((sum, chunk) => sum + chunk.length, 0))
    chunks.reduce((offset, chunk) => (input.set(chunk, offset), offset + chunk.length), 0)
    const rate = 16000
    const step = context.sampleRate / rate
    const count = Math.floor(input.length / step)
    const view = new DataView(new ArrayBuffer(44 + count * 2))
    const text = (offset, value) => [...value].forEach((char, index) => view.setUint8(offset + index, char.charCodeAt(0)))
    text(0, 'RIFF')
    view.setUint32(4, 36 + count * 2, true)
    text(8, 'WAVEfmt ')
    view.setUint32(16, 16, true)
    view.setUint16(20, 1, true)
    view.setUint16(22, 1, true)
    view.setUint32(24, rate, true)
    view.setUint32(28, rate * 2, true)
    view.setUint16(32, 2, true)
    view.setUint16(34, 16, true)
    text(36, 'data')
    view.setUint32(40, count * 2, true)
    for (let index = 0; index < count; index++) view.setInt16(44 + index * 2, Math.max(-1, Math.min(1, input[Math.floor(index * step)])) * 0x7fff, true)
    return new Blob([view], { type: 'audio/wav' })
  }
}

// opens the microphone and records until stop() (resolves to the audio Blob) or cancel(); onLevel gets 0-1 every frame
export async function startRecording(onLevel = () => {}, wav = false) {
  if (!navigator.mediaDevices?.getUserMedia) throw Error('The microphone needs a secure page: open the app at localhost or over HTTPS.')
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } })
  const context = new AudioContext()
  await context.resume()
  const source = context.createMediaStreamSource(stream)
  const analyser = context.createAnalyser()
  analyser.fftSize = 512
  source.connect(analyser)
  const samples = new Float32Array(analyser.fftSize)
  let frame = requestAnimationFrame(function meter() {
    analyser.getFloatTimeDomainData(samples)
    onLevel(Math.min(1, Math.sqrt(samples.reduce((sum, sample) => sum + sample * sample, 0) / samples.length) * 5))
    frame = requestAnimationFrame(meter)
  })
  const type = !wav && window.MediaRecorder && encoded.find((candidate) => MediaRecorder.isTypeSupported(candidate))
  const capture = type ? mediaRecorder(stream, type) : wavRecorder(context, source)
  const close = () => {
    cancelAnimationFrame(frame)
    stream.getTracks().forEach((track) => track.stop())
    context.close()
  }
  return { stop: () => capture().finally(close), cancel: close }
}

export async function transcribe(audio) {
  const response = await fetch('/voice/transcribe', { method: 'POST', headers: { 'Content-Type': audio.type }, body: audio })
  const body = await response.json().catch(() => null)
  if (!response.ok) throw Error(body?.error ?? `Transcription failed (${response.status}).`)
  return body.text.trim()
}

// start() opens the mic; stop() sends the audio through send (transcribe by default) and resolves to its result, or null
// when recording or sending failed, with the reason in error
export function useRecorder(send = transcribe) {
  const wav = useVoice()?.wav
  const [state, setState] = useState({ status: 'idle', error: null })
  const [level, setLevel] = useState(0)
  const session = useRef(null)
  const take = async () => {
    const pending = session.current
    session.current = null
    setLevel(0)
    return pending
  }
  const start = useCallback(() => {
    if (session.current) return
    setState({ status: 'recording', error: null })
    session.current = startRecording(setLevel, wav).catch((error) => {
      session.current = null
      setState({ status: 'error', error: reason(error) })
    })
  }, [wav])
  const stop = useCallback(async () => {
    const recording = await take()
    if (!recording) return null
    setState({ status: 'transcribing', error: null })
    try {
      const result = await send(await recording.stop())
      setState({ status: 'idle', error: null })
      return result
    } catch (error) {
      setState({ status: 'error', error: error.message })
      return null
    }
  }, [send])
  const cancel = useCallback(async () => {
    ;(await take())?.cancel()
    setState({ status: 'idle', error: null })
  }, [])
  useEffect(() => () => void take().then((recording) => recording?.cancel()), [])
  return { ...state, level, start, stop, cancel }
}

const keysItem = 'voice-keys'
export const defaultKeys = { hold: 'AltRight', toggle: 'Ctrl+Shift+Space' }
export const voiceKeys = () => ({ ...defaultKeys, ...JSON.parse(localStorage.getItem(keysItem) ?? '{}') })
export const saveVoiceKeys = (keys) => localStorage.setItem(keysItem, JSON.stringify(keys))
export const combo = (event) =>
  [event.ctrlKey && 'Ctrl', event.altKey && 'Alt', event.shiftKey && 'Shift', event.metaKey && 'Meta', event.code].filter(Boolean).join('+')
const mac = /Mac|iPhone|iPad/.test(navigator.platform)
const names = { AltRight: mac ? 'Right Option' : 'Right Alt', AltLeft: mac ? 'Left Option' : 'Left Alt', Alt: mac ? 'Option' : 'Alt', Meta: mac ? 'Cmd' : 'Meta' }
export const keyName = (keys) =>
  keys
    .split('+')
    .map((key) => names[key] ?? key.replace(/^(Key|Digit)/, '').replace(/(Left|Right)$/, ' $1'))
    .join(' + ')

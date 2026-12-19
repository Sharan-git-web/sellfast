import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { E, ERR, INSECURE } from '../lib/speechErrors'
import { createBrowserProvider, createServerProvider, speakWithFallback, activeProviderId } from '../lib/voice'

const SR = typeof window !== 'undefined' ? window.SpeechRecognition || window.webkitSpeechRecognition : null
const LISTEN_TIMEOUT_MS = 12000

export function useSpeech() {
  const [listening, setListening] = useState(false)
  const [interim, setInterim] = useState('')
  const [error, setError] = useState(null) // {te,en,retryable}
  const [permission, setPermission] = useState('unknown') // granted | denied | prompt | unknown
  const [speaking, setSpeaking] = useState(false)
  const [ttsError, setTtsError] = useState(null)
  const [voiceState, setVoiceState] = useState('idle') // idle | generating | playing | completed | failed
  const [lastProvider, setLastProvider] = useState(null)
  const seq = useRef(0)
  const lastText = useRef('')
  const [tick, setTick] = useState(0) // re-evaluate provider availability (voices / server status)
  const rec = useRef(null)
  const timer = useRef(null)
  const supported = !!SR

  // Priority (Phase 6): 1) Sarvam Telugu TTS via backend, 2) browser voice only if it is genuinely Telugu, 3) text only.
  const providers = useMemo(() => [createServerProvider(), createBrowserProvider()], [])
  const server = providers[0]

  useEffect(() => {
    server.refresh().then(() => setTick((t) => t + 1))
    if (!('speechSynthesis' in window)) return
    const bump = () => setTick((t) => t + 1)
    window.speechSynthesis.getVoices()
    window.speechSynthesis.addEventListener?.('voiceschanged', bump)
    return () => window.speechSynthesis.removeEventListener?.('voiceschanged', bump)
  }, [providers, server])

  useEffect(() => {
    let status
    navigator.permissions?.query({ name: 'microphone' }).then((s) => {
      status = s; setPermission(s.state); s.onchange = () => setPermission(s.state)
    }).catch(() => {})
    return () => { if (status) status.onchange = null }
  }, [])

  const ttsMode = useMemo(() => activeProviderId(providers), [providers, tick]) // 'browser' | 'server' | 'none'
  const canSpeak = ttsMode !== 'none'

  const clearTimer = () => { clearTimeout(timer.current); timer.current = null }
  const stop = useCallback(() => { clearTimer(); rec.current?.stop() }, [])

  const listen = useCallback((onFinal) => {
    setError(null)
    if (typeof window !== 'undefined' && window.isSecureContext === false) { setError(INSECURE); return }
    if (!SR) { setError(E('ఈ బ్రౌజర్‌లో వాయిస్ ఇన్‌పుట్ లేదు (Chrome వాడండి). టైప్ చేయండి.', 'Voice input is not supported in this browser (use Chrome). Please type.', false)); return }
    if (permission === 'denied') { setError(ERR['not-allowed']); return }
    seq.current++; providers.forEach((p) => p.cancel()); setSpeaking(false) // never listen while the assistant is still talking
    const r = new SR()
    r.lang = 'te-IN'; r.continuous = false; r.interimResults = true; r.maxAlternatives = 1
    let finalText = '', errored = false
    r.onstart = () => {
      setListening(true)
      timer.current = setTimeout(() => r.stop(), LISTEN_TIMEOUT_MS) // never leave the mic open indefinitely
    }
    r.onresult = (e) => {
      let interimT = ''
      for (let i = e.resultIndex; i < e.results.length; i++) {
        if (e.results[i].isFinal) finalText += e.results[i][0].transcript
        else interimT += e.results[i][0].transcript
      }
      setInterim(interimT || finalText)
    }
    r.onerror = (e) => {
      errored = true
      const m = ERR[e.error]
      if (m === null) return
      setError(m || E(`వాయిస్ లోపం: ${e.error}. మళ్లీ ప్రయత్నించండి లేదా టైప్ చేయండి.`, `Voice error: ${e.error}. Retry or type.`))
    }
    r.onend = () => {
      clearTimer(); setListening(false); setInterim('')
      if (finalText.trim()) onFinal(finalText.trim())
      else if (!errored) setError(ERR['no-speech']) // ended with nothing: say so, never pretend
    }
    rec.current = r
    try { r.start() } catch { setError(E('మైక్రోఫోన్ ప్రారంభం కాలేదు. మళ్లీ ప్రయత్నించండి.', 'Could not start the microphone. Try again.')) }
  }, [permission, providers])

  useEffect(() => { server.setOnState((st) => setVoiceState(st === 'loading' ? 'generating' : 'playing')) }, [server])

  // Speaks via the first provider that really works. Returns true only when audio actually played to the end.
  // `onDone` runs when THIS utterance finished or failed, but never if a newer utterance / Stop superseded it.
  const speak = useCallback(async (text, onDone) => {
    if (!text) return false
    const mine = ++seq.current
    lastText.current = text
    setTtsError(null)
    setSpeaking(true)
    setVoiceState(ttsMode === 'browser' ? 'playing' : 'generating')
    const res = await speakWithFallback(providers, text)
    if (mine !== seq.current) return false // superseded: do not touch state or report success
    setSpeaking(false)
    setLastProvider(res.provider)
    setVoiceState(res.ok ? 'completed' : 'failed')
    if (!res.ok) setTtsError(res.errors.join(' · '))
    onDone?.(res.ok)
    return res.ok
  }, [providers, ttsMode])

  const silence = useCallback(() => { seq.current++; providers.forEach((p) => p.cancel()); setSpeaking(false); setVoiceState('idle') }, [providers])
  const replay = useCallback(() => (lastText.current ? speak(lastText.current) : Promise.resolve(false)), [speak])
  /** Call from inside a tap/click so later programmatic playback is allowed by the browser. */
  const unlock = useCallback(() => server.unlock(), [server])
  useEffect(() => () => { rec.current?.abort?.(); providers.forEach((p) => p.cancel()) }, [providers])

  return { supported, permission, canSpeak, ttsMode, ttsError, voiceState, lastProvider, hasLast: !!lastText.current, listening, interim, error, speaking, listen, stop, speak, silence, replay, unlock }
}

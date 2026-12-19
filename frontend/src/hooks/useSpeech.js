import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createBrowserProvider, createServerProvider, speakWithFallback, activeProviderId } from '../lib/voice'

const SR = typeof window !== 'undefined' ? window.SpeechRecognition || window.webkitSpeechRecognition : null
const LISTEN_TIMEOUT_MS = 12000

const E = (te, en, retryable = true) => ({ te, en, retryable })
const ERR = {
  'not-allowed': E('మైక్రోఫోన్ అనుమతి లేదు. బ్రౌజర్ అడ్రస్ బార్‌లోని 🔒 గుర్తు నొక్కి మైక్రోఫోన్ అనుమతించండి, లేదా టైప్ చేయండి.', 'Microphone is blocked. Click the 🔒 icon in the address bar, allow the microphone, then try again — or type your answer.'),
  'service-not-allowed': E('ఈ బ్రౌజర్ వాయిస్ సేవను అనుమతించడం లేదు. టైప్ చేయండి.', 'The browser does not allow its speech service. Please type.', false),
  'no-speech': E('ఏమీ వినిపించలేదు. మళ్లీ ప్రయత్నించండి లేదా టైప్ చేయండి.', 'I did not hear anything. Try again, or type your answer.'),
  'audio-capture': E('మైక్రోఫోన్ దొరకలేదు. మైక్ కనెక్ట్ చేసి మళ్లీ ప్రయత్నించండి లేదా టైప్ చేయండి.', 'No microphone found. Connect one and retry, or type.'),
  network: E('వాయిస్ గుర్తింపుకు ఇంటర్నెట్ అవసరం. కనెక్షన్ చూసి మళ్లీ ప్రయత్నించండి లేదా టైప్ చేయండి.', 'Speech recognition needs an internet connection. Check it and retry, or type.'),
  'language-not-supported': E('ఈ పరికరంలో తెలుగు వాయిస్ ఇన్‌పుట్ లేదు. టైప్ చేయండి.', 'Telugu voice input is not supported here. Please type.', false),
  aborted: null,
}

export function useSpeech() {
  const [listening, setListening] = useState(false)
  const [interim, setInterim] = useState('')
  const [error, setError] = useState(null) // {te,en,retryable}
  const [permission, setPermission] = useState('unknown') // granted | denied | prompt | unknown
  const [speaking, setSpeaking] = useState(false)
  const [ttsError, setTtsError] = useState(null)
  const [tick, setTick] = useState(0) // re-evaluate provider availability (voices / server status)
  const rec = useRef(null)
  const timer = useRef(null)
  const supported = !!SR

  const providers = useMemo(() => [createBrowserProvider(), createServerProvider()], [])

  useEffect(() => {
    providers[1].refresh().then(() => setTick((t) => t + 1))
    if (!('speechSynthesis' in window)) return
    const bump = () => setTick((t) => t + 1)
    window.speechSynthesis.getVoices()
    window.speechSynthesis.addEventListener?.('voiceschanged', bump)
    return () => window.speechSynthesis.removeEventListener?.('voiceschanged', bump)
  }, [providers])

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
    if (!SR) { setError(E('ఈ బ్రౌజర్‌లో వాయిస్ ఇన్‌పుట్ లేదు (Chrome వాడండి). టైప్ చేయండి.', 'Voice input is not supported in this browser (use Chrome). Please type.', false)); return }
    if (permission === 'denied') { setError(ERR['not-allowed']); return }
    providers.forEach((p) => p.cancel())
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

  // Speaks via the first provider that really works. Returns true only when audio actually played.
  const speak = useCallback(async (text) => {
    if (!text) return false
    setTtsError(null)
    setSpeaking(true)
    const res = await speakWithFallback(providers, text)
    setSpeaking(false)
    if (!res.ok) setTtsError(res.errors.join(' · '))
    return res.ok
  }, [providers])

  const silence = useCallback(() => { providers.forEach((p) => p.cancel()); setSpeaking(false) }, [providers])
  useEffect(() => () => { rec.current?.abort?.(); providers.forEach((p) => p.cancel()) }, [providers])

  return { supported, permission, canSpeak, ttsMode, ttsError, listening, interim, error, speaking, listen, stop, speak, silence }
}

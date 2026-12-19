import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createBrowserProvider, createServerProvider, speakWithFallback, activeProviderId } from '../lib/voice'
import { LOCALE } from '../lib/i18n'
import { E, ERR, INSECURE } from '../lib/speechErrors'

// VITE_API_BASE="" means same-origin (Vite dev proxy, used for phone/tunnel testing); unset => local default.
const BASE = import.meta.env?.VITE_API_BASE ?? 'http://localhost:8000'
const SR = typeof window !== 'undefined' ? window.SpeechRecognition || window.webkitSpeechRecognition : null
const CAN_RECORD = typeof navigator !== 'undefined' && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== 'undefined'
const LISTEN_TIMEOUT_MS = 12000
const SILENCE_AFTER_SPEECH_MS = 1800
const MIN_SPEECH_DURATION_MS = 1100
const SPEECH_RMS_THRESHOLD = 0.025

function pickMimeType() {
  if (typeof MediaRecorder === 'undefined') return ''
  const types = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4']
  for (const t of types) {
    if (MediaRecorder.isTypeSupported?.(t)) return t
  }
  return ''
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onloadend = () => {
      const s = String(reader.result || '')
      const idx = s.indexOf(',')
      resolve(idx >= 0 ? s.slice(idx + 1) : s)
    }
    reader.onerror = () => reject(new Error('failed to read audio'))
    reader.readAsDataURL(blob)
  })
}

export function useSpeech(lang = 'te') {
  const [listening, setListening] = useState(false)
  const [transcribing, setTranscribing] = useState(false)
  const [audioLevel, setAudioLevel] = useState(0)
  const [interim, setInterim] = useState('')
  const [error, setError] = useState(null) // {te,hi,en,retryable}
  const [permission, setPermission] = useState('unknown') // granted | denied | prompt | unknown
  const [speaking, setSpeaking] = useState(false)
  const [ttsError, setTtsError] = useState(null)
  const [serverStt, setServerStt] = useState(false)
  const [tick, setTick] = useState(0)
  const [voiceState, setVoiceState] = useState('idle') // idle | generating | playing | completed | failed
  const [lastProvider, setLastProvider] = useState(null)
  const seq = useRef(0)
  const lastText = useRef({ text: '', lang: null })

  const rec = useRef(null)
  const mediaRec = useRef(null)
  const mediaStream = useRef(null)
  const audioCtx = useRef(null)
  const meterTimer = useRef(null)
  const timer = useRef(null)
  const stopRequested = useRef(false)
  const langRef = useRef(lang)
  langRef.current = lang

  const sttMode = serverStt && CAN_RECORD ? 'server' : SR ? 'browser' : 'none'
  const supported = sttMode !== 'none'

  // Priority: 1) Sarvam TTS via backend, 2) browser voice only if it genuinely matches the language, 3) text only.
  const providers = useMemo(() => [createServerProvider(), createBrowserProvider(() => langRef.current)], [])
  const server = providers[0]

  useEffect(() => {
    server.refresh().then(() => setTick((t) => t + 1))
    fetch(`${BASE}/api/stt/status`)
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => setServerStt(!!j?.available))
      .catch(() => setServerStt(false))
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

  const ttsMode = useMemo(() => activeProviderId(providers), [providers, tick, lang])
  const canSpeak = ttsMode !== 'none'

  const clearTimers = () => {
    clearTimeout(timer.current); timer.current = null
    clearInterval(meterTimer.current); meterTimer.current = null
  }

  const cleanupMedia = useCallback(() => {
    clearTimers()
    if (mediaStream.current) {
      mediaStream.current.getTracks().forEach((t) => t.stop())
      mediaStream.current = null
    }
    if (audioCtx.current) {
      audioCtx.current.close().catch(() => {})
      audioCtx.current = null
    }
    setAudioLevel(0)
  }, [])

  const stop = useCallback(() => {
    stopRequested.current = true
    clearTimers()
    if (mediaRec.current && mediaRec.current.state !== 'inactive') {
      mediaRec.current.stop()
    }
    rec.current?.stop()
  }, [])

  const listenBrowser = useCallback((onFinal, activeLang) => {
    if (!SR) {
      setError(E(
        'ఈ బ్రౌజర్‌లో వాయిస్ ఇన్‌పుట్ లేదు (Chrome వాడండి). టైప్ చేయండి.',
        'इस ब्राउज़र में वॉइस इनपुट नहीं है (Chrome उपयोग करें)। कृपया टाइप करें।',
        'Voice input is not supported in this browser (use Chrome). Please type.',
        false,
      ))
      return
    }
    const r = new SR()
    r.lang = LOCALE[activeLang] || 'te-IN'
    r.continuous = false
    r.interimResults = true
    r.maxAlternatives = 1
    let finalText = ''
    let latestInterim = ''
    let errored = false

    r.onstart = () => {
      setListening(true)
      timer.current = setTimeout(() => r.stop(), LISTEN_TIMEOUT_MS)
    }
    r.onresult = (e) => {
      let interimT = ''
      let builtFinal = ''
      for (let i = 0; i < e.results.length; i++) {
        if (e.results[i].isFinal) builtFinal += e.results[i][0].transcript + ' '
        else interimT += e.results[i][0].transcript
      }
      finalText = builtFinal.trim()
      if (interimT.trim()) latestInterim = interimT.trim()
      setInterim(interimT || finalText)
    }
    r.onerror = (e) => {
      errored = true
      const m = ERR[e.error]
      if (m === null) return
      setError(m || E(
        `వాయిస్ లోపం: ${e.error}. మళ్లీ ప్రయత్నించండి లేదా టైప్ చేయండి.`,
        `वॉइस त्रुटि: ${e.error}। दोबारा कोशिश करें या टाइप करें।`,
        `Voice error: ${e.error}. Retry or type.`,
      ))
    }
    r.onend = () => {
      clearTimers()
      setListening(false)
      setInterim('')
      const picked = finalText.trim() || latestInterim.trim()
      if (picked) {
        setError(null)
        onFinal(picked)
      } else if (!errored) {
        setError(ERR['no-speech'])
      }
    }
    rec.current = r
    try { r.start() } catch {
      setError(E(
        'మైక్రోఫోన్ ప్రారంభం కాలేదు. మళ్లీ ప్రయత్నించండి.',
        'माइक्रोफ़ोन शुरू नहीं हो सका। दोबारा कोशिश करें।',
        'Could not start the microphone. Try again.',
      ))
    }
  }, [])

  const listenServer = useCallback(async (onFinal, activeLang) => {
    let stream
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
    } catch (e) {
      const name = e?.name || ''
      if (name === 'NotAllowedError' || name === 'PermissionDeniedError') setError(ERR['not-allowed'])
      else if (name === 'NotFoundError' || name === 'DevicesNotFoundError') setError(ERR['audio-capture'])
      else setError(ERR['audio-capture'])
      return
    }

    stopRequested.current = false
    mediaStream.current = stream
    const mimeType = pickMimeType()
    const chunks = []
    let sawSound = false
    const startedAt = Date.now()
    let lastSoundAt = startedAt

    // Live audio level meter + silence auto-stop
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext
      if (Ctx) {
        const ctx = new Ctx()
        audioCtx.current = ctx
        const src = ctx.createMediaStreamSource(stream)
        const analyser = ctx.createAnalyser()
        analyser.fftSize = 512
        src.connect(analyser)
        const buf = new Uint8Array(analyser.fftSize)
        meterTimer.current = setInterval(() => {
          analyser.getByteTimeDomainData(buf)
          let sum = 0
          for (let i = 0; i < buf.length; i++) {
            const v = (buf[i] - 128) / 128
            sum += v * v
          }
          const rms = Math.sqrt(sum / buf.length)
          setAudioLevel(Math.min(1, rms * 6))
          const now = Date.now()
          if (rms > SPEECH_RMS_THRESHOLD) {
            sawSound = true
            lastSoundAt = now
          } else if (
            sawSound &&
            now - startedAt > MIN_SPEECH_DURATION_MS &&
            now - lastSoundAt > SILENCE_AFTER_SPEECH_MS &&
            mediaRec.current?.state === 'recording'
          ) {
            mediaRec.current.stop()
          }
        }, 65)
      }
    } catch {
      // Meter is optional; recording still proceeds.
      sawSound = true
    }

    let recorder
    try {
      recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream)
    } catch {
      cleanupMedia()
      listenBrowser(onFinal, activeLang)
      return
    }

    mediaRec.current = recorder
    recorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) chunks.push(ev.data)
    }
    recorder.onstop = async () => {
      cleanupMedia()
      setListening(false)
      const finalMime = (recorder.mimeType || mimeType || 'audio/webm').split(';')[0]
      const blob = new Blob(chunks, { type: finalMime })
      if (!sawSound && blob.size < 4000) {
        setError(ERR['no-speech'])
        return
      }
      if (blob.size < 300) {
        setError(ERR['no-speech'])
        return
      }
      setTranscribing(true)
      try {
        const audio_base64 = await blobToBase64(blob)
        const r = await fetch(`${BASE}/api/stt`, {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ audio_base64, mime: finalMime, language: LOCALE[activeLang] || 'te-IN' }),
        })
        if (!r.ok) {
          let detail = ''
          try { detail = (await r.json()).detail || '' } catch {}
          throw new Error(detail || `HTTP ${r.status}`)
        }
        const data = await r.json()
        const text = (data?.transcript || '').trim()
        if (text) {
          setError(null)
          onFinal(text)
        } else {
          setError(ERR['no-speech'])
        }
      } catch (err) {
        if (SR) setServerStt(false) // server STT failed: next attempt uses the browser's own recognition instead of leaving the farmer stuck
        setError(E(
          `వాయిస్ గుర్తింపు విఫలమైంది (${err.message}). మళ్లీ ప్రయత్నించండి లేదా టైప్ చేయండి.`,
          `आवाज़ पहचानने में समस्या हुई (${err.message})। दोबारा कोशिश करें या टाइप करें।`,
          `Voice transcription failed (${err.message}). Try again or type.`,
        ))
      } finally {
        setTranscribing(false)
      }
    }

    setListening(true)
    recorder.start(250)
    timer.current = setTimeout(() => {
      if (recorder.state === 'recording') recorder.stop()
    }, LISTEN_TIMEOUT_MS)
  }, [cleanupMedia, listenBrowser])

  const listen = useCallback((onFinal, overrideLang) => {
    setError(null)
    const activeLang = overrideLang || langRef.current
    if (typeof window !== 'undefined' && window.isSecureContext === false) { setError(INSECURE); return }
    if (permission === 'denied') { setError(ERR['not-allowed']); return }
    seq.current++; providers.forEach((p) => p.cancel()); setSpeaking(false) // never listen while the assistant is still talking
    if (serverStt && CAN_RECORD) {
      listenServer(onFinal, activeLang)
    } else {
      listenBrowser(onFinal, activeLang)
    }
  }, [permission, providers, serverStt, listenServer, listenBrowser])

  useEffect(() => { server.setOnState((st) => setVoiceState(st === 'loading' ? 'generating' : 'playing')) }, [server])

  // Speaks via the first provider that really works. Returns true only when audio actually played to the end.
  // `onDone(ok)` runs when THIS utterance finished or failed, but never if a newer utterance / Stop superseded it.
  const speak = useCallback(async (text, overrideLang, onDone) => {
    if (!text) return false
    const mine = ++seq.current
    const langCode = overrideLang || langRef.current
    lastText.current = { text, lang: langCode }
    const locale = LOCALE[langCode] || 'te-IN'
    setTtsError(null)
    setSpeaking(true)
    setVoiceState('generating')
    const res = await speakWithFallback(providers, text, locale)
    if (mine !== seq.current) return false // superseded: do not touch state or report success
    setSpeaking(false)
    setLastProvider(res.provider)
    setVoiceState(res.ok ? 'completed' : 'failed')
    if (!res.ok) setTtsError(res.errors.join(' · '))
    onDone?.(res.ok)
    return res.ok
  }, [providers])

  const silence = useCallback(() => { seq.current++; providers.forEach((p) => p.cancel()); setSpeaking(false); setVoiceState('idle') }, [providers])
  const replay = useCallback(() => (lastText.current.text ? speak(lastText.current.text, lastText.current.lang) : Promise.resolve(false)), [speak])
  /** Call from inside a tap/click so later programmatic playback is allowed by the browser. */
  const unlock = useCallback(() => server.unlock(), [server])

  useEffect(() => () => {
    rec.current?.abort?.()
    if (mediaRec.current && mediaRec.current.state !== 'inactive') mediaRec.current.stop()
    cleanupMedia()
    providers.forEach((p) => p.cancel())
  }, [cleanupMedia, providers])

  return {
    supported,
    sttMode,
    permission,
    canSpeak,
    ttsMode,
    ttsError,
    listening,
    transcribing,
    audioLevel,
    interim,
    error,
    speaking,
    voiceState,
    lastProvider,
    hasLast: !!lastText.current.text,
    listen,
    stop,
    speak,
    silence,
    replay,
    unlock,
  }
}

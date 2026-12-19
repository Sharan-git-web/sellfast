// Voice output providers. Order (set in useSpeech): server-side Sarvam TTS first, then browser speech ONLY if a genuine voice for that language exists.
// Provider contract: { id, isAvailable(): boolean, speak(text, locale?): Promise<void> (rejects on failure), cancel(): void }
// Nothing here ever reports success unless the provider's promise actually resolved.
// VITE_API_BASE="" means same-origin (Vite dev proxy, used for phone/tunnel testing); unset => local default.
const BASE = import.meta.env?.VITE_API_BASE ?? 'http://localhost:8000'

export function findVoice(langCode = 'te') {
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) return null
  const prefix = langCode.toLowerCase().split('-')[0]
  const voices = window.speechSynthesis.getVoices()
  if (prefix === 'en') {
    return (
      voices.find((v) => v.lang.toLowerCase().replace('_', '-') === 'en-in') ||
      voices.find((v) => v.lang.toLowerCase().startsWith('en')) ||
      null
    )
  }
  return voices.find((v) => v.lang.toLowerCase().replace('_', '-').startsWith(prefix)) || null
}

// Backwards-compatible alias used by older callers/tests.
export const findTeluguVoice = () => findVoice('te')

export function createBrowserProvider(getLang = () => 'te') {
  return {
    id: 'browser',
    isAvailable: () => !!findVoice(getLang()), // never substitute a mismatched voice
    speak(text, locale) {
      return new Promise((resolve, reject) => {
        const langCode = locale || getLang()
        const voice = findVoice(langCode)
        if (!voice) return reject(new Error(`no ${langCode} voice installed`))
        window.speechSynthesis.cancel()
        const u = new SpeechSynthesisUtterance(text)
        u.lang = voice.lang || langCode
        u.voice = voice
        u.rate = 0.92
        u.onend = () => resolve()
        u.onerror = (e) => reject(new Error(e.error || 'speech synthesis error'))
        window.speechSynthesis.speak(u)
      })
    },
    cancel() { window.speechSynthesis?.cancel() },
  }
}

// 1 sample of silence: played inside a user tap to satisfy the browser autoplay policy for later programmatic playback.
const SILENT_WAV = 'data:audio/wav;base64,UklGRmQBAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YUABAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=='

export class VoiceError extends Error {
  constructor(code, message) { super(message); this.code = code }
}

/** Server (Sarvam) provider: POST /api/tts -> raw audio bytes -> Blob -> <audio>. Resolves only when playback ENDS;
 *  rejects (never silently) on HTTP error, wrong content-type, empty audio, blocked autoplay or decode failure.
 *  `onState('loading'|'playing')` lets the UI show real progress. */
export function createServerProvider(fetchImpl = fetch, base = BASE, env = {}) {
  const AudioCtor = env.Audio || (typeof Audio !== 'undefined' ? Audio : null)
  const urlApi = env.URL || (typeof URL !== 'undefined' ? URL : null)
  let available = false
  let audio = null
  let objectUrl = null
  let settle = null // resolves the in-flight speak() when cancelled
  let onState = () => {}

  const release = () => { if (objectUrl) { urlApi.revokeObjectURL(objectUrl); objectUrl = null } }
  const getAudio = () => { if (!audio) audio = new AudioCtor(); return audio }

  const p = {
    id: 'server',
    isAvailable: () => available,
    setOnState(fn) { onState = fn || (() => {}) },
    async refresh() {
      try {
        const r = await fetchImpl(`${base}/api/tts/status`)
        available = r.ok && (await r.json()).available === true
      } catch { available = false }
      return available
    },
    /** Call inside a click/tap handler. Returns true if the browser let us play (audio is unlocked). */
    async unlock() {
      if (!AudioCtor) return false
      try { const a = getAudio(); a.src = SILENT_WAV; await a.play(); a.pause(); return true } catch { return false }
    },
    async speak(text, language = 'te-IN') {
      p.cancel()
      onState('loading')
      let r
      try {
        r = await fetchImpl(`${base}/api/tts`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ text, language }) })
      } catch (e) { throw new VoiceError('network', `network error: ${e.message}`) }
      if (!r.ok) {
        let d = ''
        try { d = (await r.json()).detail || '' } catch { /* body not JSON */ }
        throw new VoiceError('http', `server TTS failed (${r.status})${d ? ': ' + d : ''}`)
      }
      const type = (r.headers?.get?.('content-type') || '').toLowerCase()
      if (!type.startsWith('audio/')) throw new VoiceError('content-type', `server returned "${type || 'no content-type'}", not audio`)
      const blob = await r.blob()
      if (!blob || blob.size === 0) throw new VoiceError('empty', 'server returned empty audio')
      release()
      objectUrl = urlApi.createObjectURL(blob)
      const a = getAudio()
      a.src = objectUrl
      await new Promise((resolve, reject) => {
        let done = false
        const finish = (fn, v) => { if (done) return; done = true; settle = null; a.onended = a.onerror = null; release(); fn(v) }
        settle = () => finish(resolve)               // cancelled by a newer utterance / Stop
        a.onended = () => finish(resolve)
        a.onerror = () => finish(reject, new VoiceError('decode', 'audio could not be decoded/played (unsupported format)'))
        a.play().then(() => onState('playing')).catch((e) => finish(reject, e?.name === 'NotAllowedError'
          ? new VoiceError('autoplay', 'browser blocked audio until you tap the screen — tap Start Voice or 🔊')
          : new VoiceError('play', `playback failed: ${e?.message || e}`)))
      })
    },
    cancel() {
      if (audio) { try { audio.pause() } catch { /* ignore */ } }
      if (settle) settle()
      release()
    },
  }
  return p
}

/** Try providers in order. Returns { ok, provider, errors[] }. ok is true ONLY if a provider finished speaking. */
export async function speakWithFallback(providers, text, language = 'te-IN') {
  const errors = []
  for (const p of providers) {
    if (!p.isAvailable()) { errors.push(`${p.id}: unavailable`); continue }
    try { await p.speak(text, language); return { ok: true, provider: p.id, errors } } catch (e) { errors.push(`${p.id}: ${e.message}`) }
  }
  return { ok: false, provider: null, errors }
}

export const activeProviderId = (providers) => providers.find((p) => p.isAvailable())?.id || 'none'

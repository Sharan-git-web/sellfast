// Voice output providers. Order matters: browser first, then optional server-side (Sarvam/BHASHINI via backend).
// Provider contract: { id, isAvailable(): boolean, speak(text, locale?): Promise<void> (rejects on failure), cancel(): void }
// Nothing here ever reports success unless the provider's promise actually resolved.
const BASE = import.meta.env?.VITE_API_BASE || 'http://localhost:8000'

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

export function createServerProvider(fetchImpl = fetch, base = BASE) {
  let available = false
  let audio = null
  const p = {
    id: 'server',
    isAvailable: () => available,
    async refresh() {
      try {
        const r = await fetchImpl(`${base}/api/tts/status`)
        available = r.ok && (await r.json()).available === true
      } catch { available = false }
      return available
    },
    async speak(text, language = 'te-IN') {
      const r = await fetchImpl(`${base}/api/tts`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ text, language }),
      })
      if (!r.ok) throw new Error(`server TTS failed (${r.status})`)
      const j = await r.json()
      audio?.pause()
      audio = new Audio(`data:${j.mime};base64,${j.audio_base64}`)
      await audio.play() // may reject (autoplay policy) -> surfaced as failure, never hidden
      await new Promise((res) => { audio.onended = res; audio.onerror = res })
    },
    cancel() { audio?.pause() },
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

import { useCallback, useEffect, useRef, useState } from 'react'
import { useSpeech } from './hooks/useSpeech'
import { start, step, geocodeDone, chooseCandidate, gpsDone, edit, applyExtracted, aiLead, reaskCurrent, STEP_FIELD } from './lib/conversation'
import { HOME_COPY, LANGS, LOCALE, makeL } from './lib/i18n'
import * as api from './lib/api'
import { LeafIcon, PinIcon } from './components/Icons'
import Home from './components/Home'
import Chat from './components/Chat'
import Compare from './components/Compare'
import Result from './components/Result'
import LocationSheet from './components/LocationSheet'

const DEFAULT_COSTS = {
  max_distance_km: null,
  transport_rate_per_km: null,
  round_trip: true,
  handling_cost_per_quintal: 0,
  storage_cost_per_quintal_day: 0,
  spoilage_rate_percent: 0,
  other_known_costs: 0,
}

const LOC_STORAGE_KEY = 'sellmarket_location_v1'

function loadSavedLocation() {
  try {
    const raw = localStorage.getItem(LOC_STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (parsed && typeof parsed.lat === 'number' && typeof parsed.lng === 'number' && parsed.village) {
      return { ...parsed, isCustom: true }
    }
  } catch {}
  return null
}

export default function App() {
  const [lang, setLang] = useState('te')
  const [screen, setScreen] = useState('home')
  const [conv, setConv] = useState(null)
  const [messages, setMessages] = useState([])
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [costs, setCosts] = useState(DEFAULT_COSTS)
  const [err, setErr] = useState(null)
  const [locOpen, setLocOpen] = useState(false)
  const [customLocation, setCustomLocation] = useState(loadSavedLocation)

  const [gpsPos, setGpsPos] = useState(null)     // device coordinates, not persisted
  const [gpsPlace, setGpsPlace] = useState(null) // reverse-geocoded name in the current language

  const sid = useRef(null)
  const speech = useSpeech(lang)
  const L = useCallback(makeL(lang), [lang])
  const lastSaid = useRef('')
  const voiceMode = useRef(false)   // true after the farmer taps the mic on Home: assistant speaks, then listens, repeatedly
  const aiOn = useRef(false)        // Gemini interpreter available (backend key configured); false => deterministic parser only
  const aiNoticed = useRef(false)
  const screenRef = useRef('home')
  screenRef.current = screen
  const copy = HOME_COPY[lang] || HOME_COPY.te

  useEffect(() => { api.aiStatus().then((ok) => { aiOn.current = ok }) }, [])

  useEffect(() => {
    document.documentElement.lang = lang
    document.title = copy.brand
  }, [lang, copy.brand])

  useEffect(() => {
    navigator.geolocation?.getCurrentPosition(
      (p) => setGpsPos({ lat: p.coords.latitude, lng: p.coords.longitude }),
      () => {},   // denied or unavailable: the pill asks the farmer to set a location
      { timeout: 10000 },
    )
  }, [])

  useEffect(() => {
    if (!gpsPos) return
    let alive = true
    api.reverseLocation(gpsPos.lat, gpsPos.lng, lang)
      .then((res) => { if (alive) setGpsPlace(res.status === 'ok' ? res : null) })
      .catch(() => { if (alive) setGpsPlace(null) })
    return () => { alive = false }
  }, [gpsPos, lang])

  // A location the farmer picked wins; otherwise the device's current location.
  const location = customLocation || (gpsPos && {
    ...gpsPos,
    village: gpsPlace?.name || copy.currentLocation,
    label: gpsPlace?.label || copy.currentLocation,
    full: gpsPlace?.display_name || `GPS ${gpsPos.lat.toFixed(4)}, ${gpsPos.lng.toFixed(4)}`,
  })

  const selectLang = (nextLang) => {
    if (nextLang === lang) return
    voiceMode.current = false
    speech.silence()
    speech.stop()
    setLang(nextLang)
  }

  const pickSavedLocation = (loc) => {
    setCustomLocation(loc)
    try { localStorage.setItem(LOC_STORAGE_KEY, JSON.stringify(loc)) } catch {}
    if (conv) {
      setConv((prev) => prev ? {
        ...prev,
        data: { ...prev.data, village: loc.village, villageFull: loc.full || loc.village, lat: loc.lat, lng: loc.lng },
      } : prev)
    }
  }

  const clearSavedLocation = () => {
    setCustomLocation(null)
    try { localStorage.removeItem(LOC_STORAGE_KEY) } catch {}
  }

  const textForLang = useCallback((m, targetLang = lang) => {
    if (!m) return ''
    if (targetLang === 'hi') return m.hi || m.en || m.te
    if (targetLang === 'en') return m.en || m.te
    return m.te
  }, [lang])

  // Speak; when audio finishes (or fails -> the text is on screen) and voice mode is on, open the mic for the farmer's reply.
  const speakThenListen = (text) => speech.speak(text, lang, () => {
    if (voiceMode.current && screenRef.current === 'chat') speech.listen((t) => submitRef.current(t), lang)
  })

  const say = useCallback((msgs) => {
    setMessages((m) => [...m, ...msgs.map((x) => ({ from: 'ai', ...x }))])
    const spoken = msgs.map((x) => textForLang(x)).join(' ')
    lastSaid.current = spoken
    speakThenListen(spoken)
  }, [speech, textForLang, lang])

  const runEffect = async (state, effect) => {
    if (!effect) return
    setBusy(true)
    try {
      if (effect.type === 'geocode') {
        let res
        try { res = await api.resolveLocation(effect.query) } catch { res = { status: 'unavailable', candidates: [] } }
        const r = geocodeDone(state, res)
        setConv(r.state); say(r.say)
      } else if (effect.type === 'fetch') {
        setErr(null)
        try {
          if (!sid.current) sid.current = (await api.startSession(LOCALE[lang])).session_id
          await api.saveDetails(sid.current, state.data)
          const merged = state.data.transportRate ? { ...costs, transport_rate_per_km: state.data.transportRate } : costs
          setCosts(merged)
          const res = await api.recommend(sid.current, state.data, merged)
          setResult(res); setConv({ ...state, step: 'CALCULATE' })
          setScreen('compare')
          if (res.no_suitable_market) {
            speech.speak(L(res.no_suitable_market_te, res.no_suitable_market_hi || res.no_suitable_market_en, res.no_suitable_market_en), lang)
          }
        } catch (e) {
          setConv({ ...state, step: 'REVIEW_DETAILS' })
          say([{
            te: `క్షమించండి, మార్కెట్ సమాచారం తీసుకురాలేకపోయాను. ${e.message}. మళ్లీ ప్రయత్నించండి.`,
            hi: `क्षमा करें, मंडी की जानकारी नहीं मिल सकी। ${e.message}। कृपया दोबारा कोशिश करें।`,
            en: `Sorry, I could not fetch market data. ${e.message}. Please try again.`,
            review: true,
          }])
        }
      }
    } finally { setBusy(false) }
  }

  // Free-text steps are interpreted by Gemini (validated by the backend); yes/no, review and pickers stay deterministic.
  // Any AI failure => the existing deterministic parser handles the answer, so the farmer is never blocked.
  const interpret = async (state, text, history) => {
    const field = STEP_FIELD[state.step]
    if (!aiOn.current || !field || !text) return step(state, text)
    const d = state.data
    const known = { crop: d.crop || undefined, quantity: d.quantity ?? undefined, unit: d.unit || undefined, variety: d.variety || undefined,
      quality: d.quality || undefined, village: d.lat != null ? d.village || undefined : undefined,
      waiting_days: d.waitingDays ?? undefined, transport_rate_per_km: d.transportRate || undefined }
    setBusy(true)
    try {
      const res = await api.aiUnderstand({ language: LOCALE[lang], step: field, text: text.slice(0, 500), data: known,
        skipped: (state.skipped || []).filter((x) => x === 'variety' || x === 'transport'), history })
      if (res.ok) {
        const applied = applyExtracted(state, res)
        if (applied) return applied
        // nothing extractable: let the deterministic parser judge; keep Gemini's friendly reply for questions
        const fb = step(state, text)
        return res.intent === 'question' ? { ...fb, say: [...aiLead(res), ...reaskCurrent(state)] } : fb
      }
      const code = res.error?.code
      if (code !== 'timeout' && code !== 'unavailable') aiOn.current = false   // key/quota/config problem: stop retrying this session
      if (!aiNoticed.current && res.error?.message_en) {
        aiNoticed.current = true
        const e = res.error
        say([{ te: e.message_te || e.message_en, hi: e.message_hi || e.message_en, en: e.message_en }])
      }
    } catch { /* fall through to the deterministic parser */ } finally { setBusy(false) }
    return step(state, text)
  }
  const chatHistory = (msgs) => msgs.slice(-6).map((m) => ({ role: m.from === 'ai' ? 'assistant' : 'farmer', text: String(textForLang(m) || '').slice(0, 300) }))

  const submit = async (text) => {
    if (!conv) return
    const history = chatHistory(messages)
    if (text) setMessages((m) => [...m, { from: 'farmer', te: text, hi: text, en: text }])
    const r = await interpret(conv, text, history)
    setConv(r.state)
    if (r.say.length) say(r.say)
    runEffect(r.state, r.effect)
  }

  const begin = async (first, opts = {}) => {
    voiceMode.current = !!opts.voice
    const r = start({ location })
    setConv(r.state); setMessages([]); setResult(null); setScreen('chat'); sid.current = null
    if (typeof first === 'string' && first.trim()) {
      const s2 = await interpret(r.state, first, [])
      setMessages([
        ...r.say.map((x) => ({ from: 'ai', ...x })),
        { from: 'farmer', te: first, hi: first, en: first },
        ...s2.say.map((x) => ({ from: 'ai', ...x })),
      ])
      setConv(s2.state)
      runEffect(s2.state, s2.effect)
      const spoken = s2.say.map((x) => textForLang(x)).join(' ')
      lastSaid.current = spoken
      if (!opts.skipSpeak) speakThenListen(spoken)
    } else {
      setMessages(r.say.map((x) => ({ from: 'ai', ...x })))
      const spoken = r.say.map((x) => textForLang(x)).join(' ')
      lastSaid.current = spoken
      if (!opts.skipSpeak) speakThenListen(spoken)
    }
  }

  // Start Voice (a real tap): unlock audio playback, greet aloud, then listen automatically after the greeting ends.
  const stopVoice = () => { voiceMode.current = false; speech.silence(); speech.stop() }
  const homeMic = () => {
    if (speech.listening) { stopVoice(); return }
    speech.unlock()
    begin(undefined, { voice: true })
  }
  const submitRef = useRef(submit); submitRef.current = submit

  const gps = () => {
    if (!navigator.geolocation) {
      say([{
        te: 'ఈ పరికరంలో లొకేషన్ లేదు. గ్రామం పేరు టైప్ చేయండి.',
        hi: 'इस डिवाइस पर लोकेशन उपलब्ध नहीं है। गाँव का नाम टाइप करें।',
        en: 'Location is not available. Type the village name.',
      }])
      return
    }
    navigator.geolocation.getCurrentPosition(
      (p) => {
        const label = L('మీ ప్రస్తుత స్థానం', 'मेरा वर्तमान स्थान', 'My current location')
        const r = gpsDone(conv, p.coords.latitude, p.coords.longitude, label)
        setConv(r.state); say(r.say)
      },
      () => say([{
        te: 'లొకేషన్ అనుమతి రాలేదు. గ్రామం పేరు టైప్ చేయండి.',
        hi: 'लोकेशन की अनुमति नहीं मिली। गाँव का नाम टाइप करें।',
        en: 'Location permission denied. Type the village name.',
        quick: 'location',
      }]),
      { timeout: 10000 },
    )
  }

  const recalc = async (c) => {
    setBusy(true); setErr(null)
    try {
      const res = await api.recommend(sid.current, conv.data, c)
      setResult(res)
      if (res.no_suitable_market) {
        speech.speak(L(res.no_suitable_market_te, res.no_suitable_market_hi || res.no_suitable_market_en, res.no_suitable_market_en), lang)
      }
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  const restart = () => {
    voiceMode.current = false
    speech.silence()
    speech.stop()
    setScreen('home')
    setConv(null)
    setMessages([])
    setResult(null)
    setCosts(DEFAULT_COSTS)
    setErr(null)
  }

  const locLabel = location?.label || location?.village || copy.setLocation

  return (
    <div className="viewport-bg">
      <main className={`shell ${screen === 'home' ? 'shell-home' : ''}`}>
        <header className="stage-header">
          <button type="button" className="stage-brand" onClick={restart}>
            <span className="stage-brand-badge"><LeafIcon size={19} color="#ffffff" /></span>
            <span className="stage-brand-text">{copy.brand}</span>
          </button>
          <button
            type="button"
            className="stage-loc-pill"
            onClick={() => setLocOpen(true)}
            aria-label={copy.locationTitle}
          >
            <PinIcon size={13} color="#1c8a56" />
            <span>{locLabel}</span>
          </button>
        </header>

        <nav className="stage-lang-bar" role="tablist" aria-label="Language">
          {LANGS.map((item) => (
            <button
              key={item.code}
              type="button"
              role="tab"
              aria-selected={lang === item.code}
              className={`stage-lang-tab ${lang === item.code ? 'active' : ''}`}
              onClick={() => selectLang(item.code)}
            >
              {item.label}
            </button>
          ))}
        </nav>

        {screen === 'home' && <Home lang={lang} onStart={(t) => { speech.unlock(); begin(t) }} onMic={homeMic} speech={speech} />}

        {screen === 'chat' && conv && (
          <Chat
            L={L}
            lang={lang}
            messages={messages}
            conv={conv}
            busy={busy}
            speech={speech}
            onSubmit={submit}
            onEdit={(f) => { const r = edit(conv, f); setConv(r.state); say(r.say) }}
            onGps={gps}
            onPick={(i) => { const r = chooseCandidate(conv, i); setConv(r.state); say(r.say) }}
            onReplay={() => speech.replay()}
            onStopVoice={stopVoice}
          />
        )}

        {screen === 'compare' && result && (
          <Compare
            L={L}
            lang={lang}
            result={result}
            costs={costs}
            setCosts={setCosts}
            busy={busy}
            error={err}
            onCalc={recalc}
            onNext={() => setScreen('result')}
            onBack={() => { setScreen('chat'); setConv({ ...conv, step: 'REVIEW_DETAILS' }) }}
          />
        )}

        {screen === 'result' && result?.best_market_id && (
          <Result
            L={L}
            lang={lang}
            result={result}
            speech={speech}
            onBack={() => setScreen('compare')}
            onRestart={restart}
          />
        )}

        {locOpen && (
          <LocationSheet
            copy={copy}
            currentLocation={location}
            onSelect={pickSavedLocation}
            onClear={clearSavedLocation}
            onClose={() => setLocOpen(false)}
          />
        )}
      </main>
    </div>
  )
}

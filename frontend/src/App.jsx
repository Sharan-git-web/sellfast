import { useCallback, useRef, useState } from 'react'
import { useSpeech } from './hooks/useSpeech'
import { start, step, geocodeDone, chooseCandidate, gpsDone, edit } from './lib/conversation'
import * as api from './lib/api'
import Home from './components/Home'
import Chat from './components/Chat'
import Compare from './components/Compare'
import Result from './components/Result'

const DEFAULT_COSTS = { max_distance_km: null, transport_rate_per_km: null, round_trip: true, handling_cost_per_quintal: 0, storage_cost_per_quintal_day: 0, spoilage_rate_percent: 0, other_known_costs: 0 }

export default function App() {
  const [lang, setLang] = useState('te')
  const [screen, setScreen] = useState('home')
  const [conv, setConv] = useState(null)
  const [messages, setMessages] = useState([])
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [costs, setCosts] = useState(DEFAULT_COSTS)
  const [err, setErr] = useState(null)
  const sid = useRef(null)
  const speech = useSpeech()
  const L = (te, en) => (lang === 'te' ? te : en)
  const lastSaid = useRef('')
  const voiceMode = useRef(false)   // true after the farmer taps Start Voice: assistant speaks, then listens, repeatedly
  const screenRef = useRef('home'); screenRef.current = screen

  // Speak; when audio finishes (or fails -> text is on screen) and voice mode is on, open the mic for the farmer's reply.
  const speakThenListen = (te) => speech.speak(te, () => {
    if (voiceMode.current && screenRef.current === 'chat') speech.listen((t) => submitRef.current(t))
  })

  const say = useCallback((msgs) => {
    setMessages((m) => [...m, ...msgs.map((x) => ({ from: 'ai', ...x }))])
    const te = msgs.map((x) => x.te).join(' ')
    lastSaid.current = te
    speakThenListen(te)
  }, [speech])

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
          if (!sid.current) sid.current = (await api.startSession()).session_id
          await api.saveDetails(sid.current, state.data)
          const merged = state.data.transportRate ? { ...costs, transport_rate_per_km: state.data.transportRate } : costs
          setCosts(merged)
          const res = await api.recommend(sid.current, state.data, merged)
          setResult(res); setConv({ ...state, step: 'CALCULATE' })
          setScreen('compare')
          if (res.no_suitable_market) speech.speak(res.no_suitable_market_te)
        } catch (e) {
          setConv({ ...state, step: 'REVIEW_DETAILS' })
          say([{ te: `క్షమించండి, మార్కెట్ సమాచారం తీసుకురాలేకపోయాను. ${e.message}. మళ్లీ ప్రయత్నించండి.`, en: `Sorry, I could not fetch market data. ${e.message}. Please try again.`, review: true }])
        }
      }
    } finally { setBusy(false) }
  }

  const submit = (text) => {
    if (!conv) return
    if (text) setMessages((m) => [...m, { from: 'farmer', te: text }])
    const r = step(conv, text)
    setConv(r.state)
    if (r.say.length) say(r.say)
    runEffect(r.state, r.effect)
  }

  const begin = (first, voice = false) => {
    voiceMode.current = voice
    const r = start()
    setConv(r.state); setMessages([]); setResult(null); setScreen('chat'); sid.current = null
    setMessages(r.say.map((x) => ({ from: 'ai', ...x })))
    lastSaid.current = r.say.map((x) => x.te).join(' ')
    speakThenListen(lastSaid.current)
    if (typeof first === 'string' && first.trim()) {
      const s2 = step(r.state, first)
      setMessages((m) => [...m, { from: 'farmer', te: first }, ...s2.say.map((x) => ({ from: 'ai', ...x }))])
      setConv(s2.state)
    }
  }

  // Start Voice (a real tap): unlock audio playback, greet in Telugu, then listen automatically after the greeting ends.
  const homeMic = () => { speech.unlock(); begin(undefined, true) }
  const stopVoice = () => { voiceMode.current = false; speech.silence(); speech.stop() }
  const submitRef = useRef(submit); submitRef.current = submit

  const gps = () => {
    if (!navigator.geolocation) { say([{ te: 'ఈ పరికరంలో లొకేషన్ లేదు. గ్రామం పేరు టైప్ చేయండి.', en: 'Location is not available. Type the village name.' }]); return }
    navigator.geolocation.getCurrentPosition(
      (p) => { const r = gpsDone(conv, p.coords.latitude, p.coords.longitude); setConv(r.state); say(r.say) },
      () => say([{ te: 'లొకేషన్ అనుమతి రాలేదు. గ్రామం పేరు టైప్ చేయండి.', en: 'Location permission denied. Type the village name.', quick: 'location' }]),
      { timeout: 10000 })
  }

  const recalc = async (c) => {
    setBusy(true); setErr(null)
    try { const res = await api.recommend(sid.current, conv.data, c); setResult(res); if (res.no_suitable_market) speech.speak(res.no_suitable_market_te) } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  const restart = () => { voiceMode.current = false; speech.silence(); setScreen('home'); setConv(null); setMessages([]); setResult(null); setCosts(DEFAULT_COSTS) }

  return (
    <main className="shell">
      <header>
        <button className="brand" onClick={restart}>🍅 Sell Smart AI</button>
        <button className="lang" onClick={() => setLang(lang === 'te' ? 'en' : 'te')}>{lang === 'te' ? 'EN' : 'తె'}</button>
      </header>
      {screen === 'home' && <Home L={L} onStart={(t) => { speech.unlock(); begin(t) }} onMic={homeMic} speech={speech} />}
      {screen === 'chat' && conv && <Chat L={L} lang={lang} messages={messages} conv={conv} busy={busy} speech={speech}
        onSubmit={submit} onEdit={(f) => { const r = edit(conv, f); setConv(r.state); say(r.say) }} onGps={gps}
        onPick={(i) => { const r = chooseCandidate(conv, i); setConv(r.state); say(r.say) }} onReplay={() => speech.speak(lastSaid.current)} onStopVoice={stopVoice} voiceOn={voiceMode.current} />}
      {screen === 'compare' && result && <Compare L={L} result={result} costs={costs} setCosts={setCosts} busy={busy} error={err}
        onCalc={recalc} onNext={() => setScreen('result')} onBack={() => { setScreen('chat'); setConv({ ...conv, step: 'REVIEW_DETAILS' }) }} />}
      {screen === 'result' && result?.best_market_id && <Result L={L} result={result} speech={speech} onBack={() => setScreen('compare')} onRestart={restart} />}
    </main>
  )
}

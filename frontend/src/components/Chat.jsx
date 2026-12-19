import { useEffect, useRef, useState } from 'react'
import { Progress } from './Bits'
import { PROGRESS, QUALITY } from '../lib/conversation'

export default function Chat({ L, lang, messages, conv, busy, speech, onSubmit, onEdit, onGps, onPick, onReplay }) {
  const [txt, setTxt] = useState('')
  const end = useRef(null)
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, busy])
  const done = PROGRESS.findIndex((g) => g.includes(conv.step))
  const progress = conv.step === 'REVIEW_DETAILS' ? 5 : Math.max(done, 0)
  const last = messages[messages.length - 1]
  const quick = last?.from === 'ai' ? last.quick : null
  const send = (v) => { const t = (v ?? txt).trim(); setTxt(''); onSubmit(t) }
  const show = (m) => (lang === 'te' ? m.te : m.en)
  return (
    <section className="chat">
      <Progress done={progress} total={6} />
      <div className="msgs" aria-live="polite">
        {messages.map((m, i) => (
          <div key={i} className={`bubble ${m.from}`}>
            <div>{m.from === 'ai' ? show(m) : m.te}</div>
            {m.from === 'ai' && <div className="sub">{lang === 'te' ? m.en : m.te}</div>}
          </div>
        ))}
        {speech.listening && <div className="bubble farmer live">🎙️ {speech.interim || L('వింటున్నాను…', 'Listening…')}</div>}
        {busy && <div className="bubble ai">…</div>}
        <div ref={end} />
      </div>
      {speech.error && (
        <div className="note bad">
          {lang === 'te' ? speech.error.te : speech.error.en}
          {speech.error.retryable && <div><button type="button" className="chip" onClick={() => speech.listen((t) => send(t))}>🔄 {L('మళ్లీ ప్రయత్నించండి', 'Try again')}</button></div>}
        </div>)}
      {speech.permission === 'denied' && !speech.error && <div className="note warn">🎙️ {L('మైక్రోఫోన్ బ్లాక్ చేయబడింది. టైప్ చేయండి, లేదా బ్రౌజర్‌లో అనుమతించండి.', 'Microphone is blocked in this browser. Type your answer, or allow it in browser settings.')}</div>}
      {!speech.canSpeak
        ? <div className="note">🔇 {L('ఈ పరికరంలో తెలుగు వాయిస్ లేదు — సందేశాలు టెక్స్ట్‌గా మాత్రమే చూపిస్తాము.', 'No Telugu voice available (device or server) — replies are shown as text only.')}</div>
        : speech.ttsError && <div className="note warn">🔇 {L('వాయిస్ ప్లే కాలేదు — 🔊 నొక్కి మళ్లీ వినండి.', 'Audio could not play — tap 🔊 to hear it again.')} <small>{speech.ttsError}</small></div>}
      {conv.step === 'REVIEW_DETAILS' && !busy && (
        <div className="chips">
          {[['quantity', 'పరిమాణం', 'Quantity'], ['quality', 'నాణ్యత', 'Quality'], ['location', 'గ్రామం', 'Village'], ['days', 'రోజులు', 'Days']].map(([f, te, en]) => (
            <button key={f} className="chip" onClick={() => onEdit(f)}>✏️ {L(te, en)}</button>))}
        </div>)}
      {conv.step === 'CONFIRM_LOCATION' && conv.candidates.length > 1 && (
        <div className="chips col">{conv.candidates.map((c, i) => <button key={i} className="chip" onClick={() => onPick(i)}>{c.display_name}</button>)}</div>)}
      {!busy && quick && (
        <div className="chips">
          {quick === 'yesno' && <><button className="chip yes" onClick={() => send('అవును')}>✅ {L('అవును', 'Yes')}</button><button className="chip no" onClick={() => send('కాదు')}>❌ {L('కాదు', 'No')}</button></>}
          {quick === 'unit' && <><button className="chip" onClick={() => send('కిలోలు')}>{L('కిలోలు', 'kg')}</button><button className="chip" onClick={() => send('క్వింటాళ్లు')}>{L('క్వింటాళ్లు', 'quintals')}</button></>}
          {quick === 'quality' && Object.entries(QUALITY).map(([k, v]) => <button key={k} className="chip" onClick={() => send(v.te)}>{L(v.te, v.en)}</button>)}
          {quick === 'days' && [0, 1, 2, 3].map((d) => <button key={d} className="chip" onClick={() => send(String(d))}>{d}</button>)}
          {quick === 'location' && <button className="chip" onClick={onGps}>📍 {L('నా లొకేషన్ వాడండి', 'Use my location')}</button>}
        </div>)}
      {conv.step === 'REVIEW_DETAILS' && !busy && <button className="primary wide" onClick={() => send('అవును')}>✅ {L('సరైనవే — మార్కెట్లు చూపించండి', 'Correct — show markets')}</button>}
      <form className="composer" onSubmit={(e) => { e.preventDefault(); send() }}>
        <button type="button" className={`mic ${speech.listening ? 'active' : ''}`} disabled={busy}
          onClick={() => (speech.listening ? speech.stop() : speech.listen((t) => send(t)))} aria-label={speech.listening ? 'Stop' : 'Speak'}>
          {speech.listening ? '⏹' : '🎤'}
        </button>
        <input value={txt} onChange={(e) => setTxt(e.target.value)} placeholder={L('ఇక్కడ టైప్ చేయండి…', 'Type here…')} disabled={busy} />
        <button className="primary" type="submit" disabled={busy}>➤</button>
        <button type="button" className="secondary" onClick={onReplay} aria-label="Replay">🔊</button>
      </form>
    </section>
  )
}

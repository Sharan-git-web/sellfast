import { useEffect, useRef, useState } from 'react'
import { Progress } from './Bits'
import { PROGRESS, QUALITY } from '../lib/conversation'
import { MicIcon, SendIcon, StopIcon } from './Icons'

export default function Chat({ L, lang, messages, conv, busy, speech, onSubmit, onEdit, onGps, onPick, onReplay }) {
  const [txt, setTxt] = useState('')
  const end = useRef(null)
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, busy])
  const done = PROGRESS.findIndex((g) => g.includes(conv.step))
  const progress = conv.step === 'REVIEW_DETAILS' ? 5 : Math.max(done, 0)
  const last = messages[messages.length - 1]
  const quick = last?.from === 'ai' ? last.quick : null
  const send = (v) => { const t = (v ?? txt).trim(); setTxt(''); onSubmit(t) }
  const show = (m) => (lang === 'hi' ? (m.hi || m.en || m.te) : lang === 'en' ? (m.en || m.te) : m.te)
  const sub = (m) => (lang === 'en' ? m.te : m.en)
  const yesVal = lang === 'hi' ? 'हाँ' : lang === 'en' ? 'yes' : 'అవును'
  const noVal = lang === 'hi' ? 'नहीं' : lang === 'en' ? 'no' : 'కాదు'
  const kgVal = lang === 'hi' ? 'किलो' : lang === 'en' ? 'kg' : 'కిలోలు'
  const qtlVal = lang === 'hi' ? 'क्विंटल' : lang === 'en' ? 'quintals' : 'క్వింటాళ్లు'

  return (
    <section className="chat">
      <Progress done={progress} total={6} />
      <div className="msgs" aria-live="polite">
        {messages.map((m, i) => (
          <div key={i} className={`bubble ${m.from}`}>
            <div>{m.from === 'ai' ? show(m) : m.te}</div>
            {m.from === 'ai' && <div className="sub">{sub(m)}</div>}
          </div>
        ))}
        {speech.listening && (
          <div className="bubble farmer live listening-bubble">
            <span>🎙️ {speech.interim || L('వింటున్నాను… మాట్లాడండి', 'सुन रहे हैं… बोलिए', 'Listening… speak now')}</span>
            <span className="mic-meter" aria-hidden="true">
              <i style={{ width: `${Math.max(12, Math.round((speech.audioLevel || 0) * 100))}%` }} />
            </span>
          </div>
        )}
        {speech.transcribing && (
          <div className="bubble farmer live">
            ⏳ {L('మీ మాటలను గుర్తిస్తున్నాను…', 'आपकी आवाज़ समझ रहे हैं…', 'Transcribing your voice…')}
          </div>
        )}
        {busy && <div className="bubble ai">…</div>}
        <div ref={end} />
      </div>

      {speech.error && (
        <div className="note bad">
          {L(speech.error.te, speech.error.hi || speech.error.en, speech.error.en)}
          {speech.error.retryable && (
            <div>
              <button type="button" className="chip" onClick={() => speech.listen((t) => send(t), lang)}>
                🔄 {L('మళ్లీ ప్రయత్నించండి', 'दोबारा कोशिश करें', 'Try again')}
              </button>
            </div>
          )}
        </div>
      )}

      {speech.permission === 'denied' && !speech.error && (
        <div className="note warn">
          🎙️ {L(
            'మైక్రోఫోన్ బ్లాక్ చేయబడింది. టైప్ చేయండి, లేదా బ్రౌజర్‌లో అనుమతించండి.',
            'माइक्रोफ़ोन ब्लॉक है। टाइप करें, या ब्राउज़र सेटिंग्स में अनुमति दें।',
            'Microphone is blocked in this browser. Type your answer, or allow it in browser settings.',
          )}
        </div>
      )}

      {!speech.canSpeak
        ? (
          <div className="note">
            🔇 {L(
              'ఈ పరికరంలో తెలుగు వాయిస్ లేదు — సందేశాలు టెక్స్ట్‌గా మాత్రమే చూపిస్తాము.',
              'इस डिवाइस पर हिन्दी वॉइस उपलब्ध नहीं है — उत्तर केवल टेक्स्ट में दिखेंगे।',
              'No voice available for this language (device or server) — replies are shown as text only.',
            )}
          </div>
        )
        : speech.ttsError && (
          <div className="note warn">
            🔇 {L('వాయిస్ ప్లే కాలేదు — 🔊 నొక్కి మళ్లీ వినండి.', 'ऑडियो नहीं चल सका — 🔊 दबाकर दोबारा सुनें।', 'Audio could not play — tap 🔊 to hear it again.')} <small>{speech.ttsError}</small>
          </div>
        )}

      {conv.step === 'REVIEW_DETAILS' && !busy && (
        <div className="chips">
          {[
            ['quantity', 'పరిమాణం', 'मात्रा', 'Quantity'],
            ['quality', 'నాణ్యత', 'गुणवत्ता', 'Quality'],
            ['location', 'గ్రామం', 'गाँव', 'Village'],
            ['days', 'రోజులు', 'दिन', 'Days'],
          ].map(([f, te, hi, en]) => (
            <button key={f} className="chip" onClick={() => onEdit(f)}>✏️ {L(te, hi, en)}</button>
          ))}
        </div>
      )}

      {conv.step === 'CONFIRM_LOCATION' && conv.candidates.length > 1 && (
        <div className="chips col">
          {conv.candidates.map((c, i) => <button key={i} className="chip" onClick={() => onPick(i)}>{c.display_name}</button>)}
        </div>
      )}

      {!busy && quick && (
        <div className="chips">
          {quick === 'yesno' && (
            <>
              <button className="chip yes" onClick={() => send(yesVal)}>✅ {L('అవును', 'हाँ', 'Yes')}</button>
              <button className="chip no" onClick={() => send(noVal)}>❌ {L('కాదు', 'नहीं', 'No')}</button>
            </>
          )}
          {quick === 'unit' && (
            <>
              <button className="chip" onClick={() => send(kgVal)}>{L('కిలోలు', 'किलो', 'kg')}</button>
              <button className="chip" onClick={() => send(qtlVal)}>{L('క్వింటాళ్లు', 'क्विंटल', 'quintals')}</button>
            </>
          )}
          {quick === 'quality' && Object.entries(QUALITY).map(([k, v]) => (
            <button key={k} className="chip" onClick={() => send(L(v.te, v.hi, v.en))}>{L(v.te, v.hi, v.en)}</button>
          ))}
          {quick === 'days' && [0, 1, 2, 3].map((d) => <button key={d} className="chip" onClick={() => send(String(d))}>{d}</button>)}
          {quick === 'location' && (
            <button className="chip" onClick={onGps}>📍 {L('నా లొకేషన్ వాడండి', 'मेरा स्थान उपयोग करें', 'Use my location')}</button>
          )}
        </div>
      )}

      {conv.step === 'REVIEW_DETAILS' && !busy && (
        <button className="primary wide" onClick={() => send(yesVal)}>
          ✅ {L('సరైనవే — మార్కెట్లు చూపించండి', 'सही है — मंडियाँ दिखाएं', 'Correct — show markets')}
        </button>
      )}

      <form className="composer" onSubmit={(e) => { e.preventDefault(); send() }}>
        <button
          type="button"
          className={`mic ${speech.listening ? 'active' : ''}`}
          disabled={busy || speech.transcribing}
          onClick={() => (speech.listening ? speech.stop() : speech.listen((t) => send(t), lang))}
          aria-label={speech.listening ? 'Stop' : 'Speak'}
        >
          {speech.listening ? <StopIcon size={18} color="#ffffff" /> : <MicIcon size={21} color="#ffffff" />}
        </button>
        <input value={txt} onChange={(e) => setTxt(e.target.value)} placeholder={L('ఇక్కడ టైప్ చేయండి…', 'यहाँ टाइप करें…', 'Type here…')} disabled={busy || speech.transcribing} />
        <button className="primary send-icon-btn" type="submit" disabled={busy || speech.transcribing || !txt.trim()} aria-label={L('పంపండి', 'भेजें', 'Send')}>
          <SendIcon size={17} color="#ffffff" />
        </button>
        <button type="button" className="secondary" onClick={onReplay} aria-label="Replay">🔊</button>
      </form>
    </section>
  )
}

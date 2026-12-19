import { useState } from 'react'
import { HOME_COPY } from '../lib/i18n'
import { CloseIcon, KeyboardIcon, MicIcon, SendIcon } from './Icons'

export default function Home({ lang, onStart, onMic, speech }) {
  const c = HOME_COPY[lang] || HOME_COPY.te
  const [typing, setTyping] = useState(false)
  const [txt, setTxt] = useState('')

  const submitTyped = (e) => {
    e.preventDefault()
    const value = txt.trim()
    if (!value) return
    setTxt('')
    onStart(value)
  }

  return (
    <section className="stage-home">
      <div className="stage-hero">
        <h1 className="stage-title">
          {c.heroLine1}
          <br />
          {c.heroLine2}
        </h1>
        <p className="stage-sub">
          {c.subLine1}
          <br />
          {c.subLine2}
        </p>
      </div>

      <div className="stage-mic-wrap">
        <button
          type="button"
          className={`stage-mic ${speech.listening ? 'active' : ''}`}
          onClick={onMic}
          aria-label={speech.listening ? c.stopAria : c.speakAria}
        >
          <span className="stage-mic-icon"><MicIcon size={40} color="#ffffff" /></span>
          <span className="stage-mic-label">{speech.listening ? c.listening : c.speak}</span>
        </button>
        <p className="stage-inline-note">
          🎙️ {lang === 'hi'
            ? 'दबाने पर ब्राउज़र माइक्रोफ़ोन की अनुमति माँगेगा — "Allow" दबाएं। मना करने पर भी आप टाइप कर सकते हैं।'
            : lang === 'en'
              ? 'Your browser will ask for microphone permission — tap Allow. If you refuse you can still type.'
              : 'నొక్కినప్పుడు బ్రౌజర్ మైక్రోఫోన్ అనుమతి అడుగుతుంది — "Allow" నొక్కండి. వద్దంటే టైప్ చేయవచ్చు.'}
        </p>
        {!speech.canSpeak && (
          <p className="stage-inline-note">
            {lang === 'hi' ? 'इस भाषा का ऑडियो अभी उपलब्ध नहीं — उत्तर टेक्स्ट में दिखेंगे।'
              : lang === 'en' ? 'Audio is not available for this language right now — replies will be shown as text.'
                : 'ఈ భాషకు ఆడియో ఇప్పుడు అందుబాటులో లేదు — సమాధానాలు టెక్స్ట్‌గా చూపిస్తాము.'}
          </p>
        )}
        {!speech.supported && <p className="stage-inline-note">{c.voiceUnsupported}</p>}
      </div>

      <button
        type="button"
        className="stage-example"
        onClick={() => onStart(c.exampleUtterance)}
      >
        <span className="stage-example-label">{c.exampleLabel}</span>
        <span className="stage-example-quote">
          {c.exampleLine1}
          <br />
          {c.exampleLine2}
        </span>
      </button>

      <div className="stage-bottom">
        {!typing ? (
          <button type="button" className="stage-type-trigger" onClick={() => setTyping(true)}>
            <KeyboardIcon size={19} color="#1a5a38" />
            <span>{c.orType}</span>
          </button>
        ) : (
          <form className="stage-type-form" onSubmit={submitTyped}>
            <input
              value={txt}
              onChange={(e) => setTxt(e.target.value)}
              placeholder={c.typePlaceholder}
              autoFocus
            />
            <button type="submit" className="stage-send-btn" aria-label={c.send} disabled={!txt.trim()}>
              <SendIcon size={17} color="#ffffff" />
            </button>
            <button type="button" className="stage-cancel-btn" aria-label={c.close} onClick={() => { setTyping(false); setTxt('') }}>
              <CloseIcon size={17} color="#4f6156" />
            </button>
          </form>
        )}
      </div>
    </section>
  )
}

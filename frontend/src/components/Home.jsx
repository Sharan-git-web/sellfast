import { useState } from 'react'
export default function Home({ L, onStart, onMic, speech }) {
  const [txt, setTxt] = useState('')
  return (
    <section className="home">
      <div className="logo">🍅</div>
      <h1>Sell Smart AI</h1>
      <p className="hello">{L('నమస్కారం! మీ పంటకు ఏ మార్కెట్‌లో ఎక్కువ డబ్బు మిగులుతుందో కలిసి చూద్దాం.', 'Hello! Let us find which market leaves you the most money.')}</p>
      <button className="mic big" onClick={onMic} aria-label="Speak in Telugu">
        <span>🎤</span>{L('మాట్లాడండి', 'Tap and speak')}
      </button>
      {!speech.supported && <p className="note">{L('ఈ బ్రౌజర్‌లో వాయిస్ ఇన్‌పుట్ లేదు — కింద టైప్ చేయండి.', 'Voice input is not supported in this browser — please type below.')}</p>}
      <button className="primary wide" onClick={onStart}>{L('ప్రారంభించండి', 'Start')}</button>
      <form className="row" onSubmit={(e) => { e.preventDefault(); onStart(txt); }}>
        <input value={txt} onChange={(e) => setTxt(e.target.value)} placeholder={L('లేదా ఇక్కడ టైప్ చేయండి (ఉదా: టమాటా)', 'Or type here (e.g. tomato)')} />
        <button className="secondary" type="submit">{L('పంపండి', 'Send')}</button>
      </form>
      <p className="foot">{L('ధరలు సూచనా ధరలు మాత్రమే, హామీ కాదు.', 'Prices are indicative, not guaranteed.')}</p>
    </section>
  )
}

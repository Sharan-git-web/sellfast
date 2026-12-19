// Honest voice status: never says "completed" unless audio actually finished playing.
export default function VoiceBar({ L, lang, speech, onReplay, onStop }) {
  const { canSpeak, voiceState: st, ttsError, listening, lastProvider } = speech
  if (!canSpeak) {
    return <div className="note" role="status">🔇 {L('తెలుగు ఆడియో అందుబాటులో లేదు — సందేశాలు టెక్స్ట్‌గా మాత్రమే. టైప్ చేయవచ్చు.', 'Telugu audio is unavailable (no Telugu voice on this device and the server voice is not configured) — replies are text only. You can type.')}</div>
  }
  const label = listening ? ['వింటున్నాను…', 'Listening…', 'listen']
    : st === 'generating' ? ['వాయిస్ సిద్ధమవుతోంది…', 'Preparing voice…', 'busy']
    : st === 'playing' ? ['మాట్లాడుతోంది…', 'Speaking…', 'play']
    : st === 'completed' ? ['పూర్తయింది', `Completed${lastProvider ? ` (${lastProvider})` : ''}`, 'ok']
    : st === 'failed' ? ['ఆడియో ప్లే కాలేదు', 'Audio failed — read the text above', 'bad'] : null
  return (
    <div className={`voicebar ${label ? label[2] : ''}`} role="status" aria-live="polite">
      {label && <span className="vstate">{(st === 'playing' || listening) && <i className="eq"><b /><b /><b /></i>} {lang === 'te' ? label[0] : label[1]}</span>}
      <span className="vbtns">
        {(st === 'playing' || st === 'generating') && <button type="button" className="chip" onClick={onStop}>⏹ {L('ఆపండి', 'Stop Speaking')}</button>}
        {st !== 'generating' && speech.hasLast && <button type="button" className="chip" onClick={onReplay}>🔁 {L('మళ్లీ వినండి', 'Replay Audio')}</button>}
      </span>
      {st === 'failed' && ttsError && <small className="verr">{ttsError}</small>}
    </div>
  )
}

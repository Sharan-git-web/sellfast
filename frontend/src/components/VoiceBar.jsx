// Honest voice status: never says "completed" unless audio actually finished playing. 3 languages: te / hi / en.
export default function VoiceBar({ L, speech, onReplay, onStop }) {
  const { canSpeak, voiceState: st, ttsError, listening, lastProvider } = speech
  if (!canSpeak) {
    return (
      <div className="note" role="status">
        🔇 {L(
          'ఆడియో అందుబాటులో లేదు (ఈ పరికరంలో ఈ భాష వాయిస్ లేదు, సర్వర్ వాయిస్ సెట్ కాలేదు) — సందేశాలు టెక్స్ట్‌గా మాత్రమే. టైప్ చేయవచ్చు.',
          'ऑडियो उपलब्ध नहीं है (इस डिवाइस पर इस भाषा की आवाज़ नहीं और सर्वर आवाज़ सेट नहीं) — उत्तर केवल टेक्स्ट में। आप टाइप कर सकते हैं।',
          'Audio is unavailable (no voice for this language on the device and the server voice is not configured) — replies are text only. You can type.',
        )}
      </div>
    )
  }
  const label = listening ? [L('వింటున్నాను…', 'सुन रहे हैं…', 'Listening…'), 'listen']
    : st === 'generating' ? [L('వాయిస్ సిద్ధమవుతోంది…', 'आवाज़ तैयार हो रही है…', 'Preparing voice…'), 'busy']
    : st === 'playing' ? [L('మాట్లాడుతోంది…', 'बोल रहा है…', 'Speaking…'), 'play']
    : st === 'completed' ? [`${L('పూర్తయింది', 'पूरा हुआ', 'Completed')}${lastProvider ? ` (${lastProvider})` : ''}`, 'ok']
    : st === 'failed' ? [L('ఆడియో ప్లే కాలేదు — పై టెక్స్ట్ చదవండి', 'ऑडियो नहीं चल सका — ऊपर का टेक्स्ट पढ़ें', 'Audio failed — read the text above'), 'bad'] : null
  return (
    <div className={`voicebar ${label ? label[1] : ''}`} role="status" aria-live="polite">
      {label && <span className="vstate">{(st === 'playing' || listening) && <i className="eq"><b /><b /><b /></i>} {label[0]}</span>}
      <span className="vbtns">
        {(st === 'playing' || st === 'generating') && <button type="button" className="chip" onClick={onStop}>⏹ {L('ఆపండి', 'रोकें', 'Stop Speaking')}</button>}
        {st !== 'generating' && speech.hasLast && <button type="button" className="chip" onClick={onReplay}>🔁 {L('మళ్లీ వినండి', 'दोबारा सुनें', 'Replay Audio')}</button>}
      </span>
      {st === 'failed' && ttsError && <small className="verr">{ttsError}</small>}
    </div>
  )
}

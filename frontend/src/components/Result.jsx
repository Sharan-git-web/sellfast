import { Badge } from './Bits'
import { inr } from '../lib/format'

export default function Result({ L, lang, result, speech, onBack, onRestart }) {
  const by = Object.fromEntries(result.markets.map((m) => [m.market_id, m]))
  const best = by[result.best_market_id]
  const run = by[result.runner_up_market_id]
  const sim = result.data_mode === 'simulated'
  const explanation = L(
    result.explanation_te,
    result.explanation_hi || result.explanation_en || result.explanation_te,
    result.explanation_en || result.explanation_te,
  )

  const Breakdown = ({ m }) => (
    <table className="breakdown"><tbody>
      <tr><td>{L('అమ్మదగిన పరిమాణం', 'बिकने योग्य मात्रा', 'Saleable qty')}</td><td>{m.net.saleable_quantity_kg} kg</td></tr>
      <tr><td>{L('మొత్తం ఆదాయం', 'कुल आय', 'Gross revenue')}</td><td>{inr(m.net.gross_revenue)}</td></tr>
      <tr><td>− {L('రవాణా', 'परिवहन', 'Transport')}</td><td>{inr(m.net.transport_cost)}</td></tr>
      <tr><td>− {L('హ్యాండ్లింగ్', 'हैंडलिंग', 'Handling')}</td><td>{inr(m.net.handling_cost)}</td></tr>
      <tr><td>− {L('నిల్వ', 'भंडारण', 'Storage')}</td><td>{inr(m.net.storage_cost)}</td></tr>
      <tr><td>− {L('ఇతర', 'अन्य', 'Other')}</td><td>{inr(m.net.other_known_costs)}</td></tr>
      <tr className="strong"><td>{L('నికర మొత్తం', 'शुद्ध आय', 'Net proceeds')}</td><td>{inr(m.net.net_proceeds)}</td></tr>
    </tbody></table>
  )

  return (
    <section className="result">
      {sim && (
        <div className="note warn">
          ⚠️ {L(
            'డెమో (నమూనా) ధరలతో చేసిన ఉదాహరణ — నిజమైన ధరలు కావు.',
            'डेमो (नकली) कीमतों पर आधारित उदाहरण — वास्तविक कीमतें नहीं।',
            'Example using DEMO (simulated) prices — not real.',
          )}
        </div>
      )}

      <article className="card best">
        <Badge cls="ok">★ {L('ఉత్తమ మార్కెట్', 'सर्वश्रेष्ठ मंडी', 'Best market')}</Badge>
        <h2>{best.market_name}</h2>
        <p className="big">{inr(best.net.net_proceeds)}</p>
        <p className="sub">{best.route.distance_km} km · {best.price.reported_date}</p>
        <Breakdown m={best} />
        <a className="primary wide link-btn" href={best.directions_url} target="_blank" rel="noreferrer">
          🧭 {L('దారి చూపించు', 'रास्ता देखें', 'Open directions')}
        </a>
      </article>

      {run && (
        <article className="card">
          <Badge>{L('రెండవ ఎంపిక', 'दूसरा विकल्प', 'Runner-up')}</Badge>
          <h3>{run.market_name}</h3>
          <p className="big sm">{inr(run.net.net_proceeds)}</p>
          <Breakdown m={run} />
          <a className="secondary link-btn" href={run.directions_url} target="_blank" rel="noreferrer">
            🧭 {L('దారి', 'रास्ता', 'Directions')}
          </a>
        </article>
      )}

      {run && (
        <div className={`note ${result.is_close ? 'warn' : ''}`}>
          {L('రెండింటి మధ్య తేడా', 'दोनों के बीच अंतर', 'Difference')}: <b>{inr(result.difference)}</b>
          {result.is_close && (
            <> — {L(
              'తేడా తక్కువ, ఫలితం దాదాపు సమానం. ధరను నిర్ధారించుకోండి.',
              'अंतर कम है, परिणाम लगभग समान। कीमत की पुष्टि करें।',
              'very close — treat as a tie and verify prices.',
            )}</>
          )}
        </div>
      )}

      <div className="card">
        <p className="te-expl">{explanation}</p>
        <div className="row">
          <button
            className="primary"
            onClick={() => (speech.speaking ? speech.silence() : speech.speak(explanation, lang))}
            disabled={!speech.canSpeak}
          >
            {speech.speaking ? '⏹' : '🔊'} {L('వినండి', 'सुनें', 'Listen')}
          </button>
        </div>
        {!speech.canSpeak && (
          <p className="note">
            {L(
              'తెలుగు వాయిస్ అందుబాటులో లేదు — పై టెక్స్ట్ చదవండి.',
              'इस भाषा की वॉइस उपलब्ध नहीं है — ऊपर लिखा संदेश पढ़ें।',
              'No voice available for this language — please read the text above.',
            )}
          </p>
        )}
        {speech.canSpeak && speech.ttsError && (
          <p className="note warn">
            {L('వాయిస్ ప్లే కాలేదు.', 'ऑडियो नहीं चल सका।', 'Audio could not play.')} <small>{speech.ttsError}</small>
          </p>
        )}
      </div>

      {result.verification_warning && (
        <div className="note warn">
          📍 {L(
            'ఈ మార్కెట్ల స్థానాలు ఇంకా ధృవీకరించలేదు (OpenStreetMap పేరు ఆధారంగా మాత్రమే). బయలుదేరే ముందు నిర్ధారించుకోండి.',
            'इन मंडियों के स्थान अभी सत्यापित नहीं हैं (केवल OpenStreetMap नाम पर आधारित)। निकलने से पहले पुष्टि करें।',
            'Market locations are not yet verified (OpenStreetMap name match only). Confirm before travelling.',
          )}
        </div>
      )}

      <div className="note">
        ⚠️ {L(
          'మార్కెట్ ధరలు సూచనా ధరలు మాత్రమే, హామీ కాదు. వెళ్లే ముందు మార్కెట్‌లో ధరను నిర్ధారించుకోండి. తెలియని ఖర్చులు లెక్కలో చేర్చలేదు.',
          'मंडी की कीमतें केवल सांकेतिक हैं, गारंटी नहीं। जाने से पहले मंडी में कीमत की पुष्टि करें। अज्ञात खर्च शामिल नहीं हैं।',
          'Market prices are indicative, not guaranteed. Verify at the market before you travel. Unknown costs are not included.',
        )}
      </div>

      {result.quality_note && <p className="note">{result.quality_note}</p>}

      <div className="row">
        <button className="secondary" onClick={onBack}>← {L('పోలిక', 'तुलना', 'Comparison')}</button>
        <button className="secondary" onClick={onRestart}>↺ {L('మళ్లీ మొదలు', 'फिर से शुरू करें', 'Start over')}</button>
      </div>
    </section>
  )
}

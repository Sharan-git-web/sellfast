import { inr, mins } from '../lib/format'

// ESTIMATED ranking by net proceeds. The one-line caveat is required: locations are unverified and prices are Rythu Bazar.
export default function Ranking({ L, estimate }) {
  return (
    <div className="ranking">
      <p className="note warn">
        ⚠️ {L(
          'ఇది అంచనా ర్యాంకింగ్: మార్కెట్ స్థానాలు ధృవీకరించలేదు; రైతు బజార్ ధరలు హోల్‌సేల్ ధరలు కావు; రకాలు వేరు. వెళ్లే ముందు ధర నిర్ధారించుకోండి.',
          'यह अनुमानित रैंकिंग है: मंडी के स्थान सत्यापित नहीं हैं; रयथू बाज़ार के भाव थोक भाव नहीं हैं; किस्में अलग हैं। जाने से पहले भाव पक्का करें।',
          'Estimated ranking: market locations are unverified, Rythu Bazar prices are not wholesale, and varieties differ. Confirm the price before you go.',
        )}
      </p>
      {estimate.ranked.map((m) => (
        <article key={m.market_id} className={`card market ${m.rank === 1 ? 'best' : ''}`}>
          <header><h3>#{m.rank} {m.name}</h3></header>
          <dl>
            <dt>{L('మోడల్ ధర', 'मॉडल कीमत', 'Modal price')}</dt>
            <dd>{inr(m.modal_price)}/{L('క్వింటాల్', 'क्विंटल', 'quintal')} <small>({m.variety}, {m.grade} · {m.reported_date})</small></dd>
            <dt>{L('రోడ్డు దూరం', 'सड़क दूरी', 'Road distance')}</dt>
            <dd>{m.distance_km} km · {mins(m.duration_minutes)}</dd>
            <dt>{L('రవాణా ఖర్చు', 'परिवहन खर्च', 'Transport cost')}</dt>
            <dd>{inr(m.transport_cost)}</dd>
            <dt className="strong">{L('అంచనా నికర మొత్తం', 'अनुमानित शुद्ध आय', 'Est. net proceeds')}</dt>
            <dd className="strong">{inr(m.net_proceeds)}</dd>
          </dl>
        </article>
      ))}
    </div>
  )
}

import { useEffect, useState } from 'react'
import { livePrices } from '../lib/api'
import { inr } from '../lib/format'

// Official data.gov.in tomato records, shown as INFORMATION ONLY when no market can be recommended.
// Deliberately no ranking, no "best": these markets are unverified and Rythu Bazar prices are committee-set consumer prices.
export default function LivePrices({ L }) {
  const [state, setState] = useState({ status: 'loading', records: [] })
  useEffect(() => {
    let alive = true
    livePrices().then((r) => alive && setState(r))
    return () => { alive = false }
  }, [])

  if (state.status === 'loading') return <div className="card">{L('అధికారిక ధరలు తెస్తున్నాను…', 'आधिकारिक कीमतें ला रहे हैं…', 'Loading official prices…')}</div>
  if (!state.records.length) return <div className="card">{L('ఈరోజు అధికారిక టమాటా ధరలు దొరకలేదు.', 'आज टमाटर की आधिकारिक कीमतें नहीं मिलीं।', 'No official tomato prices were returned today.')}</div>
  return (
    <div className="card live-prices">
      <h3>{L('అధికారిక టమాటా ధరలు (ర్యాంక్ చేయలేదు)', 'आधिकारिक टमाटर कीमतें (रैंक नहीं की गई)', 'Official tomato prices (not ranked)')}</h3>
      <p><small>{L(
        'ఇవి సిఫార్సు కాదు. ఈ మార్కెట్లు ఇంకా ధృవీకరించబడలేదు; రైతు బజార్ ధరలు హోల్‌సేల్ ధరలు కావు.',
        'यह सिफ़ारिश नहीं है। ये मंडियाँ अभी सत्यापित नहीं हैं; रयथू बाज़ार के भाव थोक भाव नहीं हैं।',
        'This is not a recommendation. These markets are not verified yet, and Rythu Bazar prices are not wholesale prices.',
      )}</small></p>
      <ul>
        {state.records.map((r, i) => (
          <li key={i}>
            <b>{r.display_name || r.market_name}</b> ({r.district}): {inr(r.modal_price)} / {L('క్వింటాల్', 'क्विंटल', 'quintal')}
            <br /><small>{r.variety}, {r.grade} · {r.reported_date}</small>
          </li>
        ))}
      </ul>
      <small>{L('మూలం', 'स्रोत', 'Source')}: AGMARKNET · data.gov.in</small>
    </div>
  )
}

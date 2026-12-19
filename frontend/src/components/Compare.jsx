import { useState } from 'react'
import { Badge } from './Bits'
import LivePrices from './LivePrices'
import Ranking from './Ranking'
import { FRESH, inr, mins } from '../lib/format'

const EX = {
  handling: ['హ్యాండ్లింగ్', 'हैंडलिंग', 'handling'],
  storage: ['నిల్వ', 'भंडारण', 'storage'],
  spoilage: ['పాడవడం', 'खराबी', 'spoilage'],
  other: ['ఇతర', 'अन्य', 'other'],
}

export default function Compare({ L, result, costs, setCosts, busy, onCalc, onNext, onBack, error }) {
  const [draft, setDraft] = useState(costs)
  const f = (k) => (e) => setDraft({ ...draft, [k]: e.target.value })
  const num = (v) => (v === '' || v == null ? null : Number(v))
  const apply = () => {
    const c = {
      transport_rate_per_km: num(draft.transport_rate_per_km),
      round_trip: draft.round_trip,
      handling_cost_per_quintal: num(draft.handling_cost_per_quintal) || 0,
      storage_cost_per_quintal_day: num(draft.storage_cost_per_quintal_day) || 0,
      spoilage_rate_percent: num(draft.spoilage_rate_percent) || 0,
      other_known_costs: num(draft.other_known_costs) || 0,
      max_distance_km: num(draft.max_distance_km) || null,
    }
    setCosts(c); onCalc(c)
  }
  const sim = result.data_mode === 'simulated'
  const est = result.estimate?.ranked?.length ? result.estimate : null   // estimated ranking replaces the 'no data' banners
  const rateMissing = result.needs_transport_rate
  // Markets with no price record have nothing to compare or explain, so they are not listed.
  const excluded = result.excluded.filter((e) => e.reason_code !== 'no_price_record')
  return (
    <section className="compare">
      <h2>{L('మార్కెట్ల పోలిక', 'मंडियों की तुलना', 'Market comparison')}</h2>
      {sim && (
        <div className="note warn">
          ⚠️ {L(
            'ఇవి డెమో (నమూనా) ధరలు — నిజమైనవి కావు. అధికారిక డేటా కోసం API కీ అవసరం.',
            'ये डेमो (नकली) कीमतें हैं — वास्तविक नहीं। आधिकारिक डेटा के लिए API कुंजी आवश्यक है।',
            'DEMO (simulated) prices — not real. An official data API key is needed for real prices.',
          )}
        </div>
      )}
      {!est && result.data_notice_text && result.data_notice !== 'no_api_key' && (
        <div className="note bad">
          ⚠️ {L(result.data_notice_text.te, result.data_notice_text.hi || result.data_notice_text.en, result.data_notice_text.en)} <small>({result.data_notice})</small>
        </div>
      )}
      {sim && !result.policy.verified_markets_required && (
        <div className="note warn">
          🧪 {L(
            'డెమో మోడ్: ధృవీకరించని మార్కెట్లు చూపిస్తున్నాము. నిజమైన వినియోగానికి కాదు.',
            'डेमो मोड: असत्यापित मंडियाँ दिखाई जा रही हैं। वास्तविक उपयोग के लिए नहीं।',
            'DEMO MODE: unverified markets are shown. Not for real use.',
          )}
        </div>
      )}
      {!est && result.policy.verified_markets_required && (
        <div className="note">
          🔒 {L('ధృవీకరించిన మార్కెట్లు మాత్రమే సిఫార్సు చేయబడతాయి.', 'केवल सत्यापित मंडियों की ही अनुशंसा की जाती है।', 'Only verified markets can be recommended.')}
        </div>
      )}
      {!est && result.data_unavailable && (
        <div className="note bad nomarket" role="alert">
          <b>{L(result.data_unavailable_te, result.data_unavailable_hi || result.data_unavailable_en, result.data_unavailable_en)}</b>
        </div>
      )}

      {est && <Ranking L={L} estimate={est} />}

      <div className="costs card">
        <h3>{L('మీ ఖర్చుల వివరాలు', 'आपका खर्च विवरण', 'Your cost inputs')}</h3>
        <label>
          {L('రవాణా ఖర్చు (₹ ప్రతి కి.మీ) — తప్పనిసరి', 'परिवहन दर (₹ प्रति किमी) — आवश्यक', 'Transport rate (₹ per km) — required')}
          <input inputMode="decimal" value={draft.transport_rate_per_km ?? ''} onChange={f('transport_rate_per_km')} placeholder={L('వాహనం రేటు నమోదు చేయండి', 'वाहन दर दर्ज करें', 'Enter your vehicle rate')} />
        </label>
        <button type="button" className="link" onClick={() => setDraft({ ...draft, transport_rate_per_km: 20 })}>
          {L('డెమో కోసం నమూనా ₹20/కి.మీ ఉపయోగించండి (అంచనా మాత్రమే)', 'डेमो के लिए ₹20/किमी नमूना दर उपयोग करें (केवल अनुमान)', 'Use sample ₹20/km for demo (assumption only)')}
        </button>
        <label>
          {L('గరిష్ట ప్రయాణ దూరం (కి.మీ, ఒక వైపు)', 'अधिकतम दूरी (किमी, एक तरफ)', 'Max travel distance (km, one way)')}
          <input inputMode="decimal" value={draft.max_distance_km ?? ''} onChange={f('max_distance_km')} placeholder={String(result.max_distance_km)} />
        </label>
        <label className="check">
          <input type="checkbox" checked={draft.round_trip} onChange={(e) => setDraft({ ...draft, round_trip: e.target.checked })} />
          {L('రానూపోనూ (రెండు వైపులా)', 'आना-जाना (दोनों तरफ)', 'Round trip (both ways)')}
        </label>
        <details>
          <summary>{L('ఇతర ఖర్చులు (తెలిస్తే)', 'अन्य खर्च (यदि पता हो)', 'Other costs (if known)')}</summary>
          <label>{L('హ్యాండ్లింగ్ ₹/క్వింటాల్', 'हैंडलिंग ₹/क्विंटल', 'Handling ₹/quintal')}<input inputMode="decimal" value={draft.handling_cost_per_quintal ?? ''} onChange={f('handling_cost_per_quintal')} /></label>
          <label>{L('నిల్వ ₹/క్వింటాల్/రోజు', 'भंडारण ₹/क्विंटल/दिन', 'Storage ₹/quintal/day')}<input inputMode="decimal" value={draft.storage_cost_per_quintal_day ?? ''} onChange={f('storage_cost_per_quintal_day')} /></label>
          <label>{L('పాడయ్యే శాతం %', 'अपेक्षित खराबी %', 'Expected spoilage %')}<input inputMode="decimal" value={draft.spoilage_rate_percent ?? ''} onChange={f('spoilage_rate_percent')} /></label>
          <label>{L('ఇతర ఖర్చులు ₹ (మొత్తం)', 'अन्य ज्ञात खर्च ₹ (कुल)', 'Other known costs ₹ (total)')}<input inputMode="decimal" value={draft.other_known_costs ?? ''} onChange={f('other_known_costs')} /></label>
          <p className="note">{L('ఖాళీగా ఉంటే ఆ ఖర్చు లెక్కలో చేర్చబడదు.', 'खाली रखने पर वह खर्च गणना में नहीं जोड़ा जाएगा।', 'Blank = not included in the calculation.')}</p>
        </details>
        <button className="primary wide" onClick={apply} disabled={busy || draft.transport_rate_per_km === '' || draft.transport_rate_per_km == null}>
          {busy ? '…' : L('లెక్కించండి', 'गणना करें', 'Calculate')}
        </button>
        {error && <p className="note bad">{error}</p>}
      </div>

      {!est && result.no_suitable_market && (
        <div className="note bad nomarket" role="alert">
          <b>{L(result.no_suitable_market_te, result.no_suitable_market_hi || result.no_suitable_market_en, result.no_suitable_market_en)}</b>
          <div>
            {L(
              `గరిష్ట దూరం ${result.max_distance_km} కి.మీ. దాటిన లేదా లాభం లేని మార్కెట్లను సిఫార్సు చేయము.`,
              `${result.max_distance_km} किमी से दूर, बिना रूट या बिना लाभ वाली मंडियों की अनुशंसा नहीं की जाती।`,
              `Markets beyond ${result.max_distance_km} km, without a route, or without positive proceeds are never recommended.`,
            )}
          </div>
        </div>
      )}

      {rateMissing && (
        <div className="note">
          {L(
            'రవాణా రేటు ఇస్తే నికర మొత్తం లెక్కిస్తాము. కింద ధరలు, దూరం చూడండి.',
            'शुद्ध आय देखने के लिए परिवहन दर दर्ज करें। नीचे कीमतें और दूरी देखें।',
            'Enter a transport rate to see net proceeds. Prices and distances are below.',
          )}
        </div>
      )}

      {result.markets.map((m) => {
        const fr = FRESH[m.freshness.label]
        const isBest = m.market_id === result.best_market_id
        return (
          <article key={m.market_id} className={`card market ${isBest ? 'best' : ''} ${m.eligible ? '' : 'inelig'}`}>
            <header>
              <h3>{m.market_name}</h3>
              {isBest && <Badge cls="ok">★ {L('ఉత్తమం', 'सर्वश्रेष्ठ', 'Best')}</Badge>}
              {m.market_id === result.runner_up_market_id && <Badge>{L('రెండవ', 'दूसरा', 'Runner-up')}</Badge>}
            </header>
            <div className="badges">
              {m.price.is_simulated ? <Badge cls="warn">{L('డెమో డేటా', 'डेमो डेटा', 'DEMO DATA')}</Badge> : <Badge cls="ok">{m.price.source}</Badge>}
              {!m.price.is_simulated && <Badge cls={fr.cls}>{L(fr.te, fr.hi, fr.en)}</Badge>}
              {m.verified ? <Badge cls="ok">✔ {L('ధృవీకరించబడింది', 'सत्यापित', 'Verified')}</Badge> : <Badge cls="warn">{L('ధృవీకరించలేదు', 'असत्यापित', 'Unverified')}</Badge>}
              {!m.verification.location_verified && <Badge cls="warn">{L('స్థానం ధృవీకరించలేదు', 'स्थान असत्यापित', 'Location unverified')}</Badge>}
              {!m.verification.price_link_verified && <Badge cls="warn">{L('ధర రికార్డ్ లింక్ ధృవీకరించలేదు', 'मूल्य लिंक असत्यापित', 'Price-record link unverified')}</Badge>}
              {!m.eligible && <Badge cls="bad">{L(m.ineligible_te, m.ineligible_hi || m.ineligible_en, m.ineligible_en)}</Badge>}
            </div>
            <dl>
              <dt>{L('మోడల్ ధర', 'मॉडल कीमत', 'Modal price')}</dt>
              <dd>{inr(m.price.modal_price)}/{L('క్వింటాల్', 'क्विंटल', 'quintal')} <small>({inr(m.price.min_price)}–{inr(m.price.max_price)})</small></dd>
              <dt>{L('ధర తేదీ', 'कीमत की तारीख', 'Price date')}</dt>
              <dd>{m.price.reported_date} <small>· {m.price.is_simulated ? L('నమూనా', 'डेमो', 'simulated') : `${m.freshness.age_hours}h`}</small></dd>
              <dt>{L('రోడ్డు దూరం', 'सड़क दूरी', 'Road distance')}</dt>
              <dd>{m.route.distance_km != null ? `${m.route.distance_km} km` : L('అందుబాటులో లేదు', 'उपलब्ध नहीं', 'Unavailable')}</dd>
              <dt>{L('ప్రయాణ సమయం', 'यात्रा समय', 'Travel time')}</dt>
              <dd>{mins(m.route.duration_minutes)}</dd>
              <dt>{L('రవాణా ఖర్చు', 'परिवहन खर्च', 'Transport cost')}</dt>
              <dd>{m.net.transport_cost != null ? inr(m.net.transport_cost) : L('రేటు ఇవ్వలేదు', 'दर आवश्यक', 'Rate needed')}</dd>
              <dt>{L('ఇతర ఖర్చులు', 'अन्य खर्च', 'Other costs')}</dt>
              <dd>
                {inr(m.net.handling_cost + m.net.storage_cost + m.net.other_known_costs)}
                {m.net.costs_excluded_as_zero.length > 0 && (
                  <small> · {L('చేర్చనివి', 'शामिल नहीं', 'excluded')}: {m.net.costs_excluded_as_zero.map((k) => L(EX[k][0], EX[k][1], EX[k][2])).join(', ')}</small>
                )}
              </dd>
              <dt className="strong">{L('అంచనా నికర మొత్తం', 'अनुमानित शुद्ध आय', 'Est. net proceeds')}</dt>
              <dd className="strong">{inr(m.net.net_proceeds)}</dd>
            </dl>
            {m.price.arrival_note && <p className="note">{m.price.arrival_note}</p>}
            {!m.verified && m.verification.note && <p className="note warn">{m.verification.note}</p>}
            {m.route.status !== 'ok' && (
              <p className="note bad">
                {L('రూట్ సేవ అందుబాటులో లేదు — ఈ మార్కెట్‌ను ర్యాంక్ చేయలేము.', 'रूट सेवा उपलब्ध नहीं — इस मंडी को रैंक नहीं किया जा सकता।', 'Routing unavailable — this market cannot be ranked.')}
              </p>
            )}
          </article>
        )
      })}

      {!est && (result.data_unavailable || result.no_suitable_market) && !sim && <LivePrices L={L} />}

      {!est && excluded.length > 0 && (
        <div className="card excluded">
          <h3>{L('పోల్చని మార్కెట్లు మరియు కారణాలు', 'तुलना में शामिल नहीं मंडियाँ और कारण', 'Markets not compared, and why')}</h3>
          <ul>
            {excluded.map((e, i) => (
              <li key={e.market_id + i}><b>{e.market_name}</b>: {L(e.reason_te, e.reason_hi || e.reason_en, e.reason_en)}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="row">
        <button className="secondary" onClick={onBack}>← {L('వెనుకకు', 'पीछे', 'Back')}</button>
        <button className="primary" hidden={!!est} onClick={onNext} disabled={!result.best_market_id}>{L('సిఫార్సు చూడండి', 'सुझाव देखें', 'See recommendation')} →</button>
      </div>
    </section>
  )
}

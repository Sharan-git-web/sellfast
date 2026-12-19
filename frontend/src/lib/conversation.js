// Conversation state machine. Pure functions: (state, input) -> { state, say[], effect? }.
// Required fields can never be skipped: every ask-state only advances when its parser succeeds.
import { parseCrop, parseNumber, parseUnit, parseYesNo, parseQuality, parseDays, parseField, isUnknown } from './parse'

export const STEPS = ['GREETING', 'ASK_CROP', 'CONFIRM_CROP', 'ASK_QUANTITY', 'CONFIRM_QUANTITY', 'ASK_VARIETY', 'ASK_QUALITY',
  'ASK_LOCATION', 'CONFIRM_LOCATION', 'ASK_WAITING_DAYS', 'ASK_TRANSPORT', 'REVIEW_DETAILS', 'FETCH_MARKETS', 'CALCULATE',
  'PRESENT_RECOMMENDATION', 'FOLLOW_UP']

// progress bar groups
export const PROGRESS = [['ASK_CROP', 'CONFIRM_CROP'], ['ASK_QUANTITY', 'CONFIRM_QUANTITY'], ['ASK_VARIETY'], ['ASK_QUALITY'],
  ['ASK_LOCATION', 'CONFIRM_LOCATION'], ['ASK_WAITING_DAYS'], ['ASK_TRANSPORT'], ['REVIEW_DETAILS']]

export const UNIT_TE = { kg: 'కిలోలు', quintal: 'క్వింటాళ్లు' }
export const UNIT_HI = { kg: 'किलो', quintal: 'क्विंटल' }
export const UNIT_EN = { kg: 'kg', quintal: 'quintals' }
export const QUALITY = {
  good: { te: 'మంచి నాణ్యత', hi: 'अच्छी गुणवत्ता', en: 'Good' },
  average: { te: 'సాధారణ నాణ్యత', hi: 'सामान्य गुणवत्ता', en: 'Average' },
  poor: { te: 'తక్కువ నాణ్యత', hi: 'कम गुणवत्ता', en: 'Poor' },
}

const M = (te, hi, en, extra = {}) => ({ te, hi, en, ...extra })
const UNCLEAR = M(
  'క్షమించండి, అర్థం కాలేదు. మళ్లీ చెప్పండి లేదా టైప్ చేయండి.',
  'माफ़ कीजिए, समझ नहीं आया। कृपया दोबारा बोलें या टाइप करें।',
  'Sorry, I did not understand. Please say it again or type it.',
)
const EMPTY = M(
  'మీరు ఏమీ చెప్పలేదు. దయచేసి మళ్లీ చెప్పండి లేదా టైప్ చేయండి.',
  'कुछ सुनाई नहीं दिया। कृपया दोबारा बोलें या टाइप करें।',
  'I did not hear an answer. Please say or type it.',
)

const ASK = {
  ASK_CROP: M(
    'మీ దగ్గర ఏ పంట ఉంది?',
    'आपके पास कौन-सी फसल है?',
    'Which crop do you have?',
  ),
  ASK_QUANTITY: M(
    'ఎంత పంట అమ్మాలి? కిలోలు లేదా క్వింటాళ్లలో చెప్పండి. ఉదాహరణ: 1000 కిలోలు.',
    'कितनी फसल बेचनी है? किलो या क्विंटल में बताएं। उदाहरण: 1000 किलो।',
    'How much do you want to sell? Say kg or quintals, e.g. 1000 kg.',
  ),
  ASK_VARIETY: M(
    'మీ పంట రకం లేదా వెరైటీ ఏమిటి? తెలియకపోతే "తెలియదు" అనండి.',
    'आपकी फसल की किस्म क्या है? पता न हो तो "पता नहीं" कहें।',
    'What is the variety of your crop? Say "don\'t know" if you are not sure.',
  ),
  ASK_TRANSPORT: M(
    'రవాణా ఖర్చు కిలోమీటరుకు ఎంత అవుతుంది? సంఖ్య చెప్పండి. తెలియకపోతే "తెలియదు" అనండి.',
    'ढुलाई का खर्च प्रति किलोमीटर कितना लगता है? संख्या बताएं। पता न हो तो "पता नहीं" कहें।',
    'What does transport cost per kilometre (₹)? Say a number, or "don\'t know".',
  ),
  ASK_QUALITY: M(
    'మీ పంట నాణ్యత ఎలా ఉంది? మంచిదా, సాధారణమా, లేదా తక్కువా?',
    'आपकी फसल की गुणवत्ता कैसी है? अच्छी, सामान्य या कम?',
    'How is the crop quality? Good, average or poor?',
    { quick: 'quality' },
  ),
  ASK_LOCATION: M(
    'మీ గ్రామం లేదా మండలం పేరు చెప్పండి.',
    'अपने गाँव या शहर का नाम बताएं।',
    'Tell me your village or mandal name.',
    { quick: 'location' },
  ),
  ASK_WAITING_DAYS: M(
    'అమ్మే ముందు ఈ పంటను ఎన్ని రోజులు ఆపగలరు? ఈరోజే అమ్మాలంటే 0 అని చెప్పండి.',
    'बेचने से पहले फसल कितने दिन रोक सकते हैं? आज ही बेचनी हो तो 0 कहें।',
    'How many days can the crop wait before selling? Say 0 to sell today.',
    { quick: 'days' },
  ),
}

export const initialData = { crop: null, quantity: null, unit: null, variety: null, quality: null, village: null, lat: null, lng: null, waitingDays: null, transportRate: null }

export function start(opts = {}) {
  const loc = opts?.location
  const data = {
    ...initialData,
    ...(loc && loc.lat != null && loc.lng != null
      ? { village: loc.village, villageFull: loc.full || loc.village, lat: loc.lat, lng: loc.lng }
      : {}),
  }
  return {
    state: { step: 'ASK_CROP', data, pending: {}, candidates: [], returnToReview: false, skipped: [] },
    say: [
      M(
        'నమస్కారం రైతు గారు! SellMarket కి స్వాగతం. మీ పంటకు సరైన మార్కెట్‌ను కనుగొందాం.',
        'नमस्ते किसान भाई! SellMarket में आपका स्वागत है। आइए आपकी फसल के लिए सही मंडी खोजें।',
        'Hello farmer! Welcome to SellMarket. Let us find the right market for your crop.',
      ),
      ASK.ASK_CROP,
    ],
  }
}

export function reviewMessage(d) {
  const q = QUALITY[d.quality]
  return M(
    `మీ వివరాలు: పంట టమాటా, రకం ${d.variety || 'తెలియదు'}, ${d.quantity} ${UNIT_TE[d.unit]}, ${q.te}, గ్రామం ${d.village}, ${d.waitingDays} రోజులు ఆగగలరు, రవాణా ${d.transportRate ? `కిలోమీటరుకు ₹${d.transportRate}` : 'ఖర్చు తెలియదు'}. ఇవి సరైనవేనా?`,
    `आपका विवरण: फसल टमाटर, किस्म ${d.variety || 'पता नहीं'}, ${d.quantity} ${UNIT_HI[d.unit]}, ${q.hi}, स्थान ${d.village}, ${d.waitingDays} दिन रुक सकते हैं, ढुलाई ${d.transportRate ? `₹${d.transportRate} प्रति किमी` : 'खर्च पता नहीं'}। क्या यह सही है?`,
    `Your details: tomato, variety ${d.variety || 'unknown'}, ${d.quantity} ${UNIT_EN[d.unit]}, ${q.en} quality, village ${d.village}, can wait ${d.waitingDays} day(s), transport ${d.transportRate ? `₹${d.transportRate}/km` : 'cost unknown'}. Correct?`,
    { review: true },
  )
}

// ---- which questions are still open (so nothing the farmer already told us is asked again) ----
const FIELD_OF = { ASK_CROP: 'crop', ASK_QUANTITY: 'quantity', ASK_VARIETY: 'variety', ASK_QUALITY: 'quality', ASK_LOCATION: 'location',
  ASK_WAITING_DAYS: 'waiting_days', ASK_TRANSPORT: 'transport' }
const ORDER = Object.keys(FIELD_OF)
export const STEP_FIELD = FIELD_OF
const FILLED = {
  ASK_CROP: (d) => !!d.crop,
  ASK_QUANTITY: (d) => d.quantity != null && !!d.unit,
  ASK_VARIETY: (d, sk) => !!d.variety || sk.includes('variety'),
  ASK_QUALITY: (d) => !!d.quality,
  ASK_LOCATION: (d) => d.lat != null && d.lng != null,
  ASK_WAITING_DAYS: (d) => d.waitingDays != null,
  ASK_TRANSPORT: (d, sk) => !!d.transportRate || sk.includes('transport'),
}
export function nextOpen(s, from) {
  for (let i = Math.max(0, ORDER.indexOf(from)); i < ORDER.length; i++) {
    if (!FILLED[ORDER[i]](s.data, s.skipped || [])) return ORDER[i]
  }
  return 'REVIEW_DETAILS'
}
const addSkipped = (s, f) => { s.skipped = [...new Set([...(s.skipped || []), f])] }

const toReviewOr = (s, next) => (s.returnToReview ? { ...s, step: 'REVIEW_DETAILS', returnToReview: false } : { ...s, step: next })
const afterField = (s, next) => {
  // Skip asking location only if a valid geocoded/GPS location was already pre-selected from the header pill.
  const target = nextOpen(s, 'ASK_CROP')   // first genuinely open question (also covers answers the AI filled out of order)
  const ns = toReviewOr(s, target)
  return { state: ns, say: [ns.step === 'REVIEW_DETAILS' ? reviewMessage(ns.data) : ASK[ns.step]] }
}

export function edit(state, field) {
  const map = { crop: 'ASK_CROP', quantity: 'ASK_QUANTITY', variety: 'ASK_VARIETY', transport: 'ASK_TRANSPORT', quality: 'ASK_QUALITY', location: 'ASK_LOCATION', days: 'ASK_WAITING_DAYS' }
  const stepName = map[field]
  return { state: { ...state, step: stepName, returnToReview: true, pending: {}, candidates: [] }, say: [ASK[stepName]] }
}

export function step(state, raw) {
  const text = (raw || '').trim()
  if (!text) return { state, say: [EMPTY] }
  const s = { ...state, data: { ...state.data } }
  const same = (m) => ({ state, say: [m] })

  switch (s.step) {
    case 'ASK_CROP': {
      if (parseCrop(text)) {
        const n = parseNumber(text)
        const unit = parseUnit(text)
        if (n !== null && n > 0 && n <= 100000 && unit) {
          return {
            state: { ...s, step: 'CONFIRM_CROP', pending: { prefillQty: n, prefillUnit: unit } },
            say: [M(
              `టమాటా, ${n} ${UNIT_TE[unit]} — సరైనదేనా?`,
              `टमाटर, ${n} ${UNIT_HI[unit]} — क्या यह सही है?`,
              `Tomato, ${n} ${UNIT_EN[unit]} — is that right?`,
              { quick: 'yesno' },
            )],
          }
        }
        if (n !== null && n > 0 && n <= 100000) {
          return {
            state: { ...s, step: 'CONFIRM_CROP', pending: { prefillQty: n } },
            say: [M('టమాటా — సరైనదేనా?', 'टमाटर — क्या यह सही है?', 'Tomato — is that right?', { quick: 'yesno' })],
          }
        }
        return {
          state: { ...s, step: 'CONFIRM_CROP', pending: {} },
          say: [M('టమాటా — సరైనదేనా?', 'टमाटर — क्या यह सही है?', 'Tomato — is that right?', { quick: 'yesno' })],
        }
      }
      return same(M(
        'ప్రస్తుతం ఈ పైలట్ టమాటాకు మాత్రమే పని చేస్తుంది. దయచేసి "టమాటా" అని చెప్పండి.',
        'यह पायलट अभी केवल टमाटर के लिए उपलब्ध है। कृपया "टमाटर" बोलें।',
        'This pilot currently supports tomatoes only. Please say "tomato".',
      ))
    }
    case 'CONFIRM_CROP': {
      const yn = parseYesNo(text)
      if (yn === 'yes') {
        s.data.crop = 'tomato'
        const { prefillQty, prefillUnit } = s.pending || {}
        s.pending = {}
        if (prefillQty && prefillUnit) {
          s.data.quantity = prefillQty
          s.data.unit = prefillUnit
          return afterField(s, 'ASK_VARIETY')
        }
        if (prefillQty) {
          s.pending = { quantity: prefillQty }
          return {
            state: { ...s, step: 'ASK_QUANTITY' },
            say: [M(
              `${prefillQty} — కిలోలా లేదా క్వింటాళ్లా?`,
              `${prefillQty} — किलो या क्विंटल?`,
              `${prefillQty} — kilograms or quintals?`,
              { quick: 'unit' },
            )],
          }
        }
        return afterField(s, 'ASK_QUANTITY')
      }
      if (yn === 'no') return { state: { ...s, step: 'ASK_CROP', pending: {} }, say: [ASK.ASK_CROP] }
      return same(UNCLEAR)
    }
    case 'ASK_QUANTITY': {
      const n = parseNumber(text) ?? s.pending.quantity ?? null
      const unit = parseUnit(text) || s.pending.unit
      if (n === null || n <= 0) return same(UNCLEAR)
      if (!unit) {
        return {
          state: { ...s, pending: { quantity: n } },
          say: [M(`${n} — కిలోలా లేదా క్వింటాళ్లా?`, `${n} — किलो या क्विंटल?`, `${n} — kilograms or quintals?`, { quick: 'unit' })],
        }
      }
      if (n > 100000) {
        return same(M(
          'ఈ సంఖ్య చాలా పెద్దది. మళ్లీ చెప్పండి.',
          'यह संख्या बहुत बड़ी लग रही है। कृपया दोबारा बताएं।',
          'That number looks too large. Please repeat.',
        ))
      }
      return {
        state: { ...s, step: 'CONFIRM_QUANTITY', pending: { quantity: n, unit } },
        say: [M(
          `${n} ${UNIT_TE[unit]} — సరైనదేనా?`,
          `${n} ${UNIT_HI[unit]} — क्या यह सही है?`,
          `${n} ${UNIT_EN[unit]} — is that right?`,
          { quick: 'yesno' },
        )],
      }
    }
    case 'CONFIRM_QUANTITY': {
      const yn = parseYesNo(text)
      if (yn === 'yes') { s.data.quantity = s.pending.quantity; s.data.unit = s.pending.unit; s.pending = {}; return afterField(s, 'ASK_VARIETY') }
      if (yn === 'no') return { state: { ...s, step: 'ASK_QUANTITY', pending: {} }, say: [ASK.ASK_QUANTITY] }
      return same(UNCLEAR)
    }
    case 'ASK_VARIETY': {
      // Free text. Never invented: "don't know" is stored as null and shown as unknown.
      if (isUnknown(text)) { s.data.variety = null; addSkipped(s, 'variety') }
      else if (text.length < 2 || text.replace(/[\d\s.,]/g, '') === '') return same(UNCLEAR)
      else s.data.variety = text
      return afterField(s, 'ASK_QUALITY')
    }
    case 'ASK_QUALITY': {
      const q = parseQuality(text)
      if (!q) return same(UNCLEAR)
      s.data.quality = q
      return afterField(s, 'ASK_LOCATION')
    }
    case 'ASK_LOCATION': {
      if (text.length < 2) return same(UNCLEAR)
      return {
        state: { ...s, pending: { query: text } },
        say: [M('వెతుకుతున్నాను…', 'खोज रहे हैं…', 'Searching…')],
        effect: { type: 'geocode', query: text },
      }
    }
    case 'CONFIRM_LOCATION': {
      const yn = parseYesNo(text)
      if (yn === 'yes') {
        const c = s.candidates[0]
        return pickLocation(s, c, s.pending.query)
      }
      if (yn === 'no') {
        return {
          state: { ...s, step: 'ASK_LOCATION', candidates: [] },
          say: [M(
            'సరే. గ్రామం పేరు మళ్లీ చెప్పండి (మండలం పేరు కూడా చెప్పవచ్చు).',
            'ठीक है। गाँव का नाम दोबारा बताएं (आप तहसील/ज़िला जोड़ सकते हैं)।',
            'OK. Say the village name again (you can add the mandal).',
            { quick: 'location' },
          )],
        }
      }
      return same(UNCLEAR)
    }
    case 'ASK_WAITING_DAYS': {
      const d = parseDays(text)
      if (d === null) return same(UNCLEAR)
      s.data.waitingDays = d
      return afterField(s, 'ASK_TRANSPORT')
    }
    case 'ASK_TRANSPORT': {
      if (isUnknown(text)) { s.data.transportRate = null; addSkipped(s, 'transport'); return afterField(s, 'REVIEW_DETAILS') }
      const n = parseNumber(text)
      if (n === null || n <= 0 || n > 1000) return same(UNCLEAR)
      s.data.transportRate = n
      return afterField(s, 'REVIEW_DETAILS')
    }
    case 'REVIEW_DETAILS': {
      const yn = parseYesNo(text)
      if (yn === 'yes' && !/మార్చ|बदल|change/.test(text)) {
        return {
          state: { ...s, step: 'FETCH_MARKETS' },
          say: [M('మార్కెట్ ధరలు చూస్తున్నాను…', 'मंडी की कीमतें देख रहे हैं…', 'Fetching market prices…')],
          effect: { type: 'fetch' },
        }
      }
      const f = parseField(text)
      if (f) return edit(s, f)
      if (yn === 'no' || /మార్చ|बदल|change/.test(text)) {
        return same(M(
          'ఏది మార్చాలి? పరిమాణం, రకం, నాణ్యత, గ్రామం, రోజులు, లేదా రవాణా ఖర్చు — కింద బటన్ నొక్కండి.',
          'क्या बदलना है? मात्रा, किस्म, गुणवत्ता, गाँव, दिन या ढुलाई खर्च — नीचे बटन दबाएं।',
          'What should change? Quantity, variety, quality, village, days or transport cost — tap a button below.',
          { review: true },
        ))
      }
      return same(UNCLEAR)
    }
    default:
      return same(M('ఫలితం కింద చూపిస్తున్నాను.', 'परिणाम नीचे दिखाए जा रहे हैं।', 'Results are shown below.'))
  }
}

function pickLocation(s, c, query) {
  const village = (c.display_name || query).split(',')[0].trim() || query
  const data = { ...s.data, village, lat: c.latitude, lng: c.longitude, villageFull: c.display_name }
  const s2 = { ...s, data, pending: {}, candidates: [] }
  const ns = toReviewOr(s2, nextOpen(s2, 'ASK_CROP'))
  return { state: ns, say: [ns.step === 'REVIEW_DETAILS' ? reviewMessage(data) : ASK[ns.step]] }
}

export function geocodeDone(state, result) {
  if (result.status === 'unavailable') {
    return {
      state: { ...state, step: 'ASK_LOCATION' },
      say: [M(
        'ప్రదేశం వెతకడం ఇప్పుడు కుదరలేదు. మళ్లీ ప్రయత్నించండి, లేదా "నా లొకేషన్ వాడండి" నొక్కండి.',
        'स्थान खोजना अभी उपलब्ध नहीं है। दोबारा प्रयास करें या "मेरा स्थान उपयोग करें" दबाएं।',
        'Place search is unavailable right now. Try again or use "Use my location".',
        { quick: 'location' },
      )],
    }
  }
  if (result.status === 'not_found' || !result.candidates.length) {
    return {
      state: { ...state, step: 'ASK_LOCATION' },
      say: [M(
        'ఆ ప్రదేశం దొరకలేదు. మండలం పేరు కూడా కలిపి మళ్లీ చెప్పండి.',
        'यह स्थान नहीं मिला। तहसील/ज़िले का नाम जोड़कर दोबारा बताएं।',
        'I could not find that place. Try again with the mandal name.',
        { quick: 'location' },
      )],
    }
  }
  const c = result.candidates[0]
  return {
    state: { ...state, step: 'CONFIRM_LOCATION', candidates: result.candidates },
    say: [M(
      `మీరు "${c.display_name}" అనేనా? (అవును / కాదు)`,
      `क्या आपका मतलब "${c.display_name}" है? (हाँ / नहीं)`,
      `Do you mean "${c.display_name}"?`,
      { quick: 'yesno' },
    )],
  }
}

export function chooseCandidate(state, idx) {
  return pickLocation(state, state.candidates[idx], state.pending.query || '')
}

export function gpsDone(state, lat, lng, label) {
  const c = { display_name: label || `GPS ${lat.toFixed(3)}, ${lng.toFixed(3)}`, latitude: lat, longitude: lng }
  const r = pickLocation({ ...state, step: 'ASK_LOCATION' }, c, 'GPS')
  r.state.data.village = label || 'మీ ప్రస్తుత స్థానం'
  if (r.state.step === 'REVIEW_DETAILS') r.say = [reviewMessage(r.state.data)]
  return r
}

// ---- Gemini (backend /api/ai/understand) result -> conversation state --------------------------------------------------
// `res` is the backend's VALIDATED extraction. Returns null when nothing usable was extracted, so the caller falls back to the
// deterministic parser (step). Gemini only fills farmer-stated fields; prices/markets/distances never pass through here.
const SEARCHING = M('వెతుకుతున్నాను…', 'खोज रहे हैं…', 'Searching…')
const UNSUPPORTED_CROP = M(
  'ప్రస్తుతం ఈ పైలట్ టమాటాకు మాత్రమే పని చేస్తుంది. దయచేసి "టమాటా" అని చెప్పండి.',
  'यह पायलट अभी केवल टमाटर के लिए उपलब्ध है। कृपया "टमाटर" बोलें।',
  'This pilot currently supports tomatoes only. Please say "tomato".',
)

export function aiLead(res) {
  return res && res.reply ? [{ te: res.reply, hi: res.reply, en: res.reply, ai: true }] : []
}

export function applyExtracted(state, res) {
  const ex = res.extracted || {}
  const lead = aiLead(res)
  if (res.unsupported_crop) return { state: { ...state, step: 'ASK_CROP', pending: {} }, say: [...lead, UNSUPPORTED_CROP] }
  const s = { ...state, data: { ...state.data }, pending: {}, candidates: [], skipped: [...(state.skipped || [])] }
  let got = false
  for (const f of res.unknown_fields || []) { if (!s.skipped.includes(f)) { s.skipped.push(f); got = true } }
  if (ex.crop) { s.data.crop = 'tomato'; got = true }
  let askUnit = null
  if (ex.quantity != null) {
    got = true
    if (ex.unit) { s.data.quantity = ex.quantity; s.data.unit = ex.unit } else askUnit = ex.quantity
  } else if (ex.unit && s.data.quantity != null) { s.data.unit = ex.unit; got = true }
  if (ex.variety) { s.data.variety = ex.variety; s.skipped = s.skipped.filter((x) => x !== 'variety'); got = true }
  if (ex.quality) { s.data.quality = ex.quality; got = true }
  if (ex.waiting_days != null) { s.data.waitingDays = ex.waiting_days; got = true }
  if (ex.transport_rate_per_km) { s.data.transportRate = ex.transport_rate_per_km; s.skipped = s.skipped.filter((x) => x !== 'transport'); got = true }
  let query = null
  if (ex.village) {
    got = true
    const same = s.data.lat != null && (s.data.village || '').toLowerCase() === ex.village.toLowerCase()
    if (!same) query = ex.village
  }
  if (!got) return null
  if (askUnit != null) {
    const n = askUnit
    return { state: { ...s, step: 'ASK_QUANTITY', pending: { quantity: n } },
      say: [...lead, M(`${n} — కిలోలా లేదా క్వింటాళ్లా?`, `${n} — किलो या क्विंटल?`, `${n} — kilograms or quintals?`, { quick: 'unit' })] }
  }
  if (query) {
    return { state: { ...s, step: 'ASK_LOCATION', pending: { query } }, say: [...lead, SEARCHING], effect: { type: 'geocode', query } }
  }
  const target = s.returnToReview ? 'REVIEW_DETAILS' : nextOpen(s, 'ASK_CROP')
  const ns = { ...s, step: target, returnToReview: false }
  return { state: ns, say: [...lead, target === 'REVIEW_DETAILS' ? reviewMessage(ns.data) : ASK[target]] }
}

export const reaskCurrent = (state) => (ASK[state.step] ? [ASK[state.step]] : [])

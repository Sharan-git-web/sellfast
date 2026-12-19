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
export const UNIT_EN = { kg: 'kg', quintal: 'quintals' }
export const QUALITY = {
  good: { te: 'మంచి నాణ్యత', en: 'Good' }, average: { te: 'సాధారణ నాణ్యత', en: 'Average' }, poor: { te: 'తక్కువ నాణ్యత', en: 'Poor' },
}

const M = (te, en, extra = {}) => ({ te, en, ...extra })
const UNCLEAR = M('క్షమించండి, అర్థం కాలేదు. మళ్లీ చెప్పండి లేదా టైప్ చేయండి.', 'Sorry, I did not understand. Please say it again or type it.')
const EMPTY = M('మీరు ఏమీ చెప్పలేదు. దయచేసి మళ్లీ చెప్పండి లేదా టైప్ చేయండి.', 'I did not hear an answer. Please say or type it.')

const ASK = {
  ASK_CROP: M('మీ దగ్గర ఏ పంట ఉంది?', 'Which crop do you have?'),
  ASK_QUANTITY: M('ఎంత పంట అమ్మాలి? కిలోలు లేదా క్వింటాళ్లలో చెప్పండి. ఉదాహరణ: 1000 కిలోలు.', 'How much do you want to sell? Say kg or quintals, e.g. 1000 kg.'),
  ASK_VARIETY: M('మీ పంట రకం లేదా వెరైటీ ఏమిటి? తెలియకపోతే "తెలియదు" అనండి.', 'What is the variety of your crop? Say "don\'t know" if you are not sure.'),
  ASK_QUALITY: M('మీ పంట నాణ్యత ఎలా ఉంది? మంచిదా, సాధారణమా, లేదా తక్కువా?', 'How is the crop quality? Good, average or poor?', { quick: 'quality' }),
  ASK_LOCATION: M('మీ గ్రామం లేదా మండలం పేరు చెప్పండి.', 'Tell me your village or mandal name.', { quick: 'location' }),
  ASK_TRANSPORT: M('రవాణా ఖర్చు కిలోమీటరుకు ఎంత అవుతుంది? సంఖ్య చెప్పండి. తెలియకపోతే "తెలియదు" అనండి.', 'What does transport cost per kilometre (₹)? Say a number, or "don\'t know".'),
  ASK_WAITING_DAYS: M('అమ్మే ముందు ఈ పంటను ఎన్ని రోజులు ఆపగలరు? ఈరోజే అమ్మాలంటే 0 అని చెప్పండి.', 'How many days can the crop wait before selling? Say 0 to sell today.', { quick: 'days' }),
}

export const initialData = { crop: null, quantity: null, unit: null, variety: null, quality: null, village: null, lat: null, lng: null, waitingDays: null, transportRate: null }

export function start() {
  return {
    state: { step: 'ASK_CROP', data: { ...initialData }, pending: {}, candidates: [], returnToReview: false },
    say: [
      M('నమస్కారం రైతు గారు! Sell Smart AI కి స్వాగతం. మీ పంటకు ఏ మార్కెట్‌లో ఎక్కువ డబ్బు మిగులుతుందో చూద్దాం.',
        'Hello farmer! Welcome to Sell Smart AI. Let us find where you can keep the most money.'),
      ASK.ASK_CROP,
    ],
  }
}

export function reviewMessage(d) {
  const q = QUALITY[d.quality]
  return M(
    `మీ వివరాలు: పంట టమాటా, రకం ${d.variety || 'తెలియదు'}, ${d.quantity} ${UNIT_TE[d.unit]}, ${q.te}, గ్రామం ${d.village}, ${d.waitingDays} రోజులు ఆగగలరు, రవాణా ${d.transportRate ? `కిలోమీటరుకు ₹${d.transportRate}` : 'ఖర్చు తెలియదు'}. ఇవి సరైనవేనా?`,
    `Your details: tomato, variety ${d.variety || 'unknown'}, ${d.quantity} ${UNIT_EN[d.unit]}, ${q.en} quality, village ${d.village}, can wait ${d.waitingDays} day(s), transport ${d.transportRate ? `₹${d.transportRate}/km` : 'cost unknown'}. Correct?`,
    { review: true })
}

const toReviewOr = (s, next) => (s.returnToReview ? { ...s, step: 'REVIEW_DETAILS', returnToReview: false } : { ...s, step: next })
const afterField = (s, next) => {
  const ns = toReviewOr(s, next)
  return { state: ns, say: [ns.step === 'REVIEW_DETAILS' ? reviewMessage(ns.data) : ASK[next]] }
}

export function edit(state, field) {
  const map = { crop: 'ASK_CROP', quantity: 'ASK_QUANTITY', variety: 'ASK_VARIETY', transport: 'ASK_TRANSPORT', quality: 'ASK_QUALITY', location: 'ASK_LOCATION', days: 'ASK_WAITING_DAYS' }
  const step = map[field]
  return { state: { ...state, step, returnToReview: true, pending: {}, candidates: [] }, say: [ASK[step]] }
}

export function step(state, raw) {
  const text = (raw || '').trim()
  if (!text) return { state, say: [EMPTY] }
  const s = { ...state, data: { ...state.data } }
  const same = (m) => ({ state, say: [m] })

  switch (s.step) {
    case 'ASK_CROP': {
      if (parseCrop(text)) return { state: { ...s, step: 'CONFIRM_CROP' }, say: [M('టమాటా — సరైనదేనా?', 'Tomato — is that right?', { quick: 'yesno' })] }
      return same(M('ప్రస్తుతం ఈ పైలట్ టమాటాకు మాత్రమే పని చేస్తుంది. దయచేసి "టమాటా" అని చెప్పండి.', 'This pilot currently supports tomatoes only. Please say "tomato".'))
    }
    case 'CONFIRM_CROP': {
      const yn = parseYesNo(text)
      if (yn === 'yes') { s.data.crop = 'tomato'; return afterField(s, 'ASK_QUANTITY') }
      if (yn === 'no') return { state: { ...s, step: 'ASK_CROP' }, say: [ASK.ASK_CROP] }
      return same(UNCLEAR)
    }
    case 'ASK_QUANTITY': {
      const n = parseNumber(text) ?? s.pending.quantity ?? null
      const unit = parseUnit(text) || s.pending.unit
      if (n === null || n <= 0) return same(UNCLEAR)
      if (!unit) {
        return { state: { ...s, pending: { quantity: n } }, say: [M(`${n} — కిలోలా లేదా క్వింటాళ్లా?`, `${n} — kilograms or quintals?`, { quick: 'unit' })] }
      }
      if (n > 100000) return same(M('ఈ సంఖ్య చాలా పెద్దది. మళ్లీ చెప్పండి.', 'That number looks too large. Please repeat.'))
      return { state: { ...s, step: 'CONFIRM_QUANTITY', pending: { quantity: n, unit } },
        say: [M(`${n} ${UNIT_TE[unit]} — సరైనదేనా?`, `${n} ${UNIT_EN[unit]} — is that right?`, { quick: 'yesno' })] }
    }
    case 'CONFIRM_QUANTITY': {
      const yn = parseYesNo(text)
      if (yn === 'yes') { s.data.quantity = s.pending.quantity; s.data.unit = s.pending.unit; s.pending = {}; return afterField(s, 'ASK_VARIETY') }
      if (yn === 'no') return { state: { ...s, step: 'ASK_QUANTITY', pending: {} }, say: [ASK.ASK_QUANTITY] }
      return same(UNCLEAR)
    }
    case 'ASK_VARIETY': {
      // Free text. Never invented: "don't know" is stored as null and shown as unknown.
      if (isUnknown(text)) s.data.variety = null
      else if (text.length < 2 || parseNumber(text) !== null && text.replace(/[\d\s.,]/g, '') === '') return same(UNCLEAR)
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
      return { state: { ...s, pending: { query: text } }, say: [M('వెతుకుతున్నాను…', 'Searching…')], effect: { type: 'geocode', query: text } }
    }
    case 'CONFIRM_LOCATION': {
      const yn = parseYesNo(text)
      if (yn === 'yes') {
        const c = s.candidates[0]
        return pickLocation(s, c, s.pending.query)
      }
      if (yn === 'no') return { state: { ...s, step: 'ASK_LOCATION', candidates: [] }, say: [M('సరే. గ్రామం పేరు మళ్లీ చెప్పండి (మండలం పేరు కూడా చెప్పవచ్చు).', 'OK. Say the village name again (you can add the mandal).', { quick: 'location' })] }
      return same(UNCLEAR)
    }
    case 'ASK_WAITING_DAYS': {
      const d = parseDays(text)
      if (d === null) return same(UNCLEAR)
      s.data.waitingDays = d
      return afterField(s, 'ASK_TRANSPORT')
    }
    case 'ASK_TRANSPORT': {
      if (isUnknown(text)) { s.data.transportRate = null; return afterField(s, 'REVIEW_DETAILS') }
      const n = parseNumber(text)
      if (n === null || n <= 0 || n > 1000) return same(UNCLEAR)
      s.data.transportRate = n
      return afterField(s, 'REVIEW_DETAILS')
    }
    case 'REVIEW_DETAILS': {
      const yn = parseYesNo(text)
      if (yn === 'yes' && !/మార్చ|change/.test(text)) {
        return { state: { ...s, step: 'FETCH_MARKETS' }, say: [M('మార్కెట్ ధరలు చూస్తున్నాను…', 'Fetching market prices…')], effect: { type: 'fetch' } }
      }
      const f = parseField(text)
      if (f) return edit(s, f)
      if (yn === 'no' || /మార్చ|change/.test(text)) {
        return same(M('ఏది మార్చాలి? పరిమాణం, రకం, నాణ్యత, గ్రామం, రోజులు, లేదా రవాణా ఖర్చు — కింద బటన్ నొక్కండి.', 'What should change? Quantity, variety, quality, village, days or transport cost — tap a button below.', { review: true }))
      }
      return same(UNCLEAR)
    }
    default:
      return same(M('ఫలితం కింద చూపిస్తున్నాను.', 'Results are shown below.'))
  }
}

function pickLocation(s, c, query) {
  const village = (c.display_name || query).split(',')[0].trim() || query
  const data = { ...s.data, village, lat: c.latitude, lng: c.longitude, villageFull: c.display_name }
  const ns = toReviewOr({ ...s, data, pending: {}, candidates: [] }, 'ASK_WAITING_DAYS')
  return { state: ns, say: [ns.step === 'REVIEW_DETAILS' ? reviewMessage(data) : ASK.ASK_WAITING_DAYS] }
}

export function geocodeDone(state, result) {
  if (result.status === 'unavailable') {
    return { state: { ...state, step: 'ASK_LOCATION' }, say: [M('ప్రదేశం వెతకడం ఇప్పుడు కుదరలేదు. మళ్లీ ప్రయత్నించండి, లేదా "నా లొకేషన్ వాడండి" నొక్కండి.', 'Place search is unavailable right now. Try again or use "Use my location".', { quick: 'location' })] }
  }
  if (result.status === 'not_found' || !result.candidates.length) {
    return { state: { ...state, step: 'ASK_LOCATION' }, say: [M('ఆ ప్రదేశం దొరకలేదు. మండలం పేరు కూడా కలిపి మళ్లీ చెప్పండి.', 'I could not find that place. Try again with the mandal name.', { quick: 'location' })] }
  }
  const c = result.candidates[0]
  return {
    state: { ...state, step: 'CONFIRM_LOCATION', candidates: result.candidates },
    say: [M(`మీరు "${c.display_name}" అనేనా? (అవును / కాదు)`, `Do you mean "${c.display_name}"?`, { quick: 'yesno' })],
  }
}

export function chooseCandidate(state, idx) {
  return pickLocation(state, state.candidates[idx], state.pending.query || '')
}

export function gpsDone(state, lat, lng) {
  const c = { display_name: `GPS ${lat.toFixed(3)}, ${lng.toFixed(3)}`, latitude: lat, longitude: lng }
  const r = pickLocation({ ...state, step: 'ASK_LOCATION' }, c, 'GPS')
  r.state.data.village = 'మీ ప్రస్తుత స్థానం'
  if (r.state.step === 'REVIEW_DETAILS') r.say = [reviewMessage(r.state.data)]
  return r
}

// Pure parsers for farmer utterances (Telugu / Hindi / English / romanised). No guessing: return null when unclear.
const TE_DIGITS = '౦౧౨౩౪౫౬౭౮౯'
const HI_DIGITS = '०१२३४५६७८९'
export const normalizeDigits = (s) =>
  s
    .replace(/[౦-౯]/g, (d) => String(TE_DIGITS.indexOf(d)))
    .replace(/[०-९]/g, (d) => String(HI_DIGITS.indexOf(d)))

const WORDS = [
  ['ఒకటి', 1], ['ఒక', 1], ['రెండు', 2], ['మూడు', 3], ['నాలుగు', 4], ['ఐదు', 5], ['ఆరు', 6], ['ఏడు', 7],
  ['ఎనిమిది', 8], ['తొమ్మిది', 9], ['పది', 10], ['ఇరవై', 20], ['ముప్పై', 30], ['యాభై', 50], ['వంద', 100],
  ['एक', 1], ['दो', 2], ['तीन', 3], ['चार', 4], ['पांच', 5], ['पाँच', 5], ['छह', 6], ['सात', 7],
  ['आठ', 8], ['नौ', 9], ['दस', 10], ['बीस', 20], ['तीस', 30], ['पचास', 50], ['सौ', 100],
  ['one', 1], ['two', 2], ['three', 3], ['four', 4], ['five', 5], ['six', 6], ['seven', 7], ['eight', 8],
  ['nine', 9], ['ten', 10],
]

export function parseNumber(text) {
  const t = normalizeDigits(text.toLowerCase()).replace(/,/g, '')
  const m = t.match(/\d+(\.\d+)?/)
  if (m) return parseFloat(m[0])
  for (const [w, n] of WORDS) if (t.includes(w)) return n
  return null
}

export function parseUnit(text) {
  const t = text.toLowerCase()
  if (/క్వింటా|क्विंटल|quintal|qtl/.test(t)) return 'quintal'
  if (/కిలో|కేజీ|కె\.జి|किलो|किग्रा|(\b|\d)kgs?\b|kilo/.test(t)) return 'kg'
  return null
}

export function parseCrop(text) {
  return /టమాట|టమోట|టొమాట|टमाटर|tomato|tamata|tamota/i.test(text) ? 'tomato' : null
}

export function parseYesNo(text) {
  const t = text.toLowerCase().trim()
  if (/కాదు|లేదు|తప్పు|వద్దు|మార్చ|नहीं|नही|गलत|बदल|\bno\b|wrong|change|nope/.test(t)) return 'no'
  if (/అవును|ఔను|సరే|సరైన|అవునండి|ఒప్పు|हाँ|हां|सही|ठीक|जी\s*हाँ|\byes\b|\bok\b|correct|right|yeah/.test(t)) return 'yes'
  return null
}

export function parseQuality(text) {
  const t = text.toLowerCase()
  if (/తక్కువ|బాగాలేదు|చెడ|खराब|कम|निम्न|poor|low|bad/.test(t)) return 'poor'
  if (/సాధారణ|మధ్య|మామూలు|सामान्य|मध्यम|औसत|average|normal|medium|ok/.test(t)) return 'average'
  if (/మంచి|బాగుంది|ఉత్తమ|अच्छ|बढ़िया|उत्तम|good|grade ?a|best|fresh/.test(t)) return 'good'
  return null
}

export function parseDays(text) {
  const t = text.toLowerCase()
  if (/ఈరోజే|ఈ రోజే|ఇవాళ|వెంటనే|आज|अभी|तुरंत|today|now|immediately/.test(t)) return 0
  if (/రేపు|कल|tomorrow/.test(t)) return 1
  const n = parseNumber(t)
  if (n === null || !Number.isInteger(n) || n < 0 || n > 60) return null
  return n
}

/** "I don't know" (Telugu/Hindi/English): lets the farmer skip optional answers (variety, transport rate) honestly. */
export function isUnknown(text) {
  return /తెలియ|తెలీ|पता नहीं|मालूम नहीं|नहीं पता|don'?t know|do not know|not sure|unknown|no idea/i.test(text)
}

export function parseField(text) {
  const t = text.toLowerCase()
  if (/రవాణా|ढुलाई|भाड़ा|भाड़े|परिवहन|transport|కిలోమీటర్|per km|\brate\b|ఖర్చు|वाहन|खर्च/.test(t)) return 'transport'
  if (/రకం|వెరైటీ|किस्म|प्रकार|variety|type/.test(t)) return 'variety'
  if (/పరిమాణ|ఎంత|मात्रा|कितन|quantity|amount|kg|కిలో|క్వింటా|किलो|क्विंटल/.test(t)) return 'quantity'
  if (/నాణ్యత|गुणवत्ता|quality|grade/.test(t)) return 'quality'
  if (/గ్రామ|ఊరు|गाँव|गांव|स्थान|village|location|ప్రదేశ/.test(t)) return 'location'
  if (/రోజు|दिन|days|wait/.test(t)) return 'days'
  if (/పంట|फसल|crop/.test(t)) return 'crop'
  return null
}

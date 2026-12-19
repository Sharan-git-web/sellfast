// Pure parsers for farmer utterances (Telugu / English / romanised). No guessing: return null when unclear.
const TE_DIGITS = '౦౧౨౩౪౫౬౭౮౯'
export const normalizeDigits = (s) => s.replace(/[౦-౯]/g, (d) => String(TE_DIGITS.indexOf(d)))

const WORDS = [
  ['ఒకటి', 1], ['ఒక', 1], ['రెండు', 2], ['మూడు', 3], ['నాలుగు', 4], ['ఐదు', 5], ['ఆరు', 6], ['ఏడు', 7],
  ['ఎనిమిది', 8], ['తొమ్మిది', 9], ['పది', 10], ['ఇరవై', 20], ['ముప్పై', 30], ['యాభై', 50], ['వంద', 100],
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
  if (/క్వింటా|quintal|qtl/.test(t)) return 'quintal'
  if (/కిలో|కేజీ|కె\.జి|\bkgs?\b|kilo/.test(t)) return 'kg'
  return null
}

export function parseCrop(text) {
  return /టమాట|టమోట|టొమాట|tomato|tamata|tamota/i.test(text) ? 'tomato' : null
}

export function parseYesNo(text) {
  const t = text.toLowerCase().trim()
  if (/కాదు|లేదు|తప్పు|వద్దు|మార్చ|\bno\b|wrong|change|nope/.test(t)) return 'no'
  if (/అవును|ఔను|సరే|సరైన|అవునండి|ఒప్పు|\byes\b|\bok\b|correct|right|yeah/.test(t)) return 'yes'
  return null
}

export function parseQuality(text) {
  const t = text.toLowerCase()
  if (/తక్కువ|బాగాలేదు|చెడ|poor|low|bad/.test(t)) return 'poor'
  if (/సాధారణ|మధ్య|మామూలు|average|normal|medium|ok/.test(t)) return 'average'
  if (/మంచి|బాగుంది|ఉత్తమ|good|grade ?a|best|fresh/.test(t)) return 'good'
  return null
}

export function parseDays(text) {
  const t = text.toLowerCase()
  if (/ఈరోజే|ఈ రోజే|ఇవాళ|వెంటనే|today|now|immediately/.test(t)) return 0
  if (/రేపు|tomorrow/.test(t)) return 1
  const n = parseNumber(t)
  if (n === null || !Number.isInteger(n) || n < 0 || n > 60) return null
  return n
}

/** "I don't know" in Telugu/English: lets the farmer skip optional answers (variety, transport rate) honestly. */
export function isUnknown(text) {
  return /తెలియ|తెలీ|don'?t know|do not know|not sure|unknown|no idea/i.test(text)
}

export function parseField(text) {
  const t = text.toLowerCase()
  if (/రవాణా|transport|కిలోమీటర్|per km|\brate\b|ఖర్చు|వాహన/.test(t)) return 'transport'
  if (/రకం|వెరైటీ|variety|type/.test(t)) return 'variety'
  if (/పరిమాణ|ఎంత|quantity|amount|kg|కిలో|క్వింటా/.test(t)) return 'quantity'
  if (/నాణ్యత|quality|grade/.test(t)) return 'quality'
  if (/గ్రామ|ఊరు|village|location|ప్రదేశ/.test(t)) return 'location'
  if (/రోజు|days|wait/.test(t)) return 'days'
  if (/పంట|crop/.test(t)) return 'crop'
  return null
}

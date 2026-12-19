import { describe, it, expect } from 'vitest'
import { parseNumber, parseUnit, parseCrop, parseYesNo, parseQuality, parseDays } from './parse'
import { start, step, geocodeDone, edit } from './conversation'

describe('parsers', () => {
  it('numbers incl. Telugu digits/words', () => {
    expect(parseNumber('౧౦౦౦ కిలోలు')).toBe(1000)
    expect(parseNumber('1,500 kg')).toBe(1500)
    expect(parseNumber('రెండు క్వింటాళ్లు')).toBe(2)
    expect(parseNumber('hello')).toBeNull()
  })
  it('units', () => {
    expect(parseUnit('5 క్వింటాళ్లు')).toBe('quintal')
    expect(parseUnit('500 కిలోలు')).toBe('kg')
    expect(parseUnit('500')).toBeNull()
  })
  it('crop, yes/no, quality, days', () => {
    expect(parseCrop('టమాటా')).toBe('tomato')
    expect(parseCrop('వరి')).toBeNull()
    expect(parseYesNo('అవును')).toBe('yes')
    expect(parseYesNo('కాదు')).toBe('no')
    expect(parseYesNo('మార్చండి')).toBe('no')
    expect(parseQuality('మంచి')).toBe('good')
    expect(parseQuality('సాధారణం')).toBe('average')
    expect(parseDays('ఈరోజే')).toBe(0)
    expect(parseDays('3')).toBe(3)
    expect(parseDays('500')).toBeNull()
  })
})

const run = (s, ...inputs) => inputs.reduce((st, i) => step(st, i).state, s)

describe('state machine', () => {
  it('walks the full journey and never skips fields', () => {
    let s = start().state
    expect(step(s, '').state.step).toBe('ASK_CROP')
    expect(step(s, 'వరి').state.step).toBe('ASK_CROP') // unsupported crop
    s = run(s, 'టమాటా', 'అవును')
    expect(s.step).toBe('ASK_QUANTITY')
    let r = step(s, '1000') // missing unit
    expect(r.state.step).toBe('ASK_QUANTITY')
    s = run(r.state, 'కిలోలు')
    expect(s.step).toBe('CONFIRM_QUANTITY')
    s = run(s, 'అవును')
    expect(s.step).toBe('ASK_VARIETY')            // Phase 6: variety is now asked
    s = run(s, 'దేశీ', 'మంచి')
    expect(s.step).toBe('ASK_LOCATION')
    r = step(s, 'ఘట్కేసర్')
    expect(r.effect.type).toBe('geocode')
    r = geocodeDone(r.state, { status: 'ok', candidates: [{ display_name: 'Ghatkesar, Telangana', latitude: 17.45, longitude: 78.68 }] })
    expect(r.state.step).toBe('CONFIRM_LOCATION')
    s = run(r.state, 'అవును')
    expect(s.step).toBe('ASK_WAITING_DAYS')
    expect(s.data.lat).toBe(17.45)
    s = run(s, '2')
    expect(s.step).toBe('ASK_TRANSPORT')          // Phase 6: transport cost per km is now asked
    s = run(s, '25')
    expect(s.step).toBe('REVIEW_DETAILS')
    expect(step(s, 'అవును').effect.type).toBe('fetch')
  })
  it('geocode failures stay in ask state', () => {
    let s = run(start().state, 'టమాటా', 'అవును', '10 క్వింటాళ్లు', 'అవును', 'దేశీ', 'మంచి')
    const r = step(s, 'xyz')
    expect(geocodeDone(r.state, { status: 'not_found', candidates: [] }).state.step).toBe('ASK_LOCATION')
    expect(geocodeDone(r.state, { status: 'unavailable', candidates: [] }).state.step).toBe('ASK_LOCATION')
  })
  it('edit returns to review', () => {
    let s = run(start().state, 'టమాటా', 'అవును', '10 క్వింటాళ్లు', 'అవును', 'దేశీ', 'మంచి')
    s.data.village = 'X'; s.data.lat = 1; s.data.lng = 1
    s = run({ ...s, step: 'ASK_WAITING_DAYS' }, '1', '25')
    expect(s.step).toBe('REVIEW_DETAILS')
    s = edit(s, 'quantity').state
    s = run(s, '20 క్వింటాళ్లు', 'అవును')
    expect(s.step).toBe('REVIEW_DETAILS')
    expect(s.data.quantity).toBe(20)
  })
  it('supports Hindi utterances and digits', () => {
    expect(parseNumber('१०० किलो')).toBe(100)
    expect(parseUnit('१०० किलो')).toBe('kg')
    expect(parseUnit('5 क्विंटल')).toBe('quintal')
    expect(parseCrop('मेरे पास 100 किलो टमाटर हैं।')).toBe('tomato')
    expect(parseYesNo('हाँ')).toBe('yes')
    expect(parseYesNo('नहीं')).toBe('no')
    expect(parseQuality('अच्छी गुणवत्ता')).toBe('good')
    expect(parseDays('आज')).toBe(0)
  })
  it('extracts crop + quantity + unit from the Image 2 example utterance in all 3 languages', () => {
    for (const [utter, yes, qual] of [
      ['నా దగ్గర 100 కిలోల టమాటాలు ఉన్నాయి.', 'అవును', 'మంచి'],
      ['मेरे पास 100 किलो टमाटर हैं।', 'हाँ', 'अच्छा'],
      ['I have 100 kg of tomatoes.', 'yes', 'good'],
    ]) {
      let s = start().state
      s = step(s, utter).state
      expect(s.step).toBe('CONFIRM_CROP')
      expect(s.pending.prefillQty).toBe(100)
      expect(s.pending.prefillUnit).toBe('kg')
      s = step(s, yes).state
      expect(s.data.crop).toBe('tomato')
      expect(s.data.quantity).toBe(100)
      expect(s.data.unit).toBe('kg')
      expect(s.step).toBe('ASK_VARIETY')            // Phase 6: variety question follows quantity
      s = step(s, 'Deshi').state
      expect(s.step).toBe('ASK_QUALITY')
      s = step(s, qual).state
      expect(s.step).toBe('ASK_LOCATION')
    }
  })
  it('uses preselected header location and skips ASK_LOCATION', () => {
    let s = start({ location: { village: 'Ghatkesar', full: 'Ghatkesar, Telangana', lat: 17.45, lng: 78.68 } }).state
    s = run(s, 'I have 100 kg of tomatoes.', 'yes', 'Deshi', 'good')
    expect(s.step).toBe('ASK_WAITING_DAYS')
    expect(s.data.village).toBe('Ghatkesar')
    expect(s.data.lat).toBe(17.45)
  })
})

describe('unit written against the number', () => {
  it('reads 150kg as kilograms', () => {
    expect(parseUnit('150kg')).toBe('kg')
    expect(parseUnit('20kgs')).toBe('kg')
  })
})

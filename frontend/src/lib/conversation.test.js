import { describe, it, expect } from 'vitest'
import { start, step, geocodeDone, edit } from './conversation'
import { ERR, INSECURE } from './speechErrors'
import { isUnknown, parseField } from './parse'

// drive the machine with farmer answers
function run(answers, geo = { status: 'ok', candidates: [{ display_name: 'Ghatkesar, Medchal', latitude: 17.45, longitude: 78.68 }] }) {
  let r = start(), s = r.state
  const said = []
  for (const a of answers) {
    r = step(s, a); s = r.state; said.push(...r.say.map((x) => x.te))
    if (r.effect?.type === 'geocode') { r = geocodeDone(s, geo); s = r.state; said.push(...r.say.map((x) => x.te)) }
  }
  return { s, said }
}

describe('conversation includes variety and transport cost (Phase 6 Android)', () => {
  const happy = ['టమాటా', 'అవును', '20 క్వింటాళ్లు', 'అవును', 'దేశీ', 'మంచి', 'ఘట్‌కేసర్', 'అవును', '1', '25']

  it('asks every required question in order and ends at review with all fields', () => {
    const { s, said } = run(happy)
    expect(s.step).toBe('REVIEW_DETAILS')
    expect(s.data).toMatchObject({ crop: 'tomato', quantity: 20, unit: 'quintal', variety: 'దేశీ', quality: 'good', waitingDays: 1, transportRate: 25 })
    const text = said.join(' | ')
    expect(text).toContain('రకం లేదా వెరైటీ')
    expect(text).toContain('రవాణా ఖర్చు కిలోమీటరుకు ఎంత')
    expect(text.indexOf('వెరైటీ')).toBeLessThan(text.indexOf('నాణ్యత'))
  })
  it('does not skip variety: empty / numeric-only answers are re-asked', () => {
    const upTo = happy.slice(0, 4)
    let { s } = run(upTo); expect(s.step).toBe('ASK_VARIETY')
    expect(step(s, '').state.step).toBe('ASK_VARIETY')
    expect(step(s, '123').state.step).toBe('ASK_VARIETY')
  })
  it('"don\'t know" is stored as null, never invented', () => {
    const { s } = run(['టమాటా', 'అవును', '500 కిలోలు', 'అవును', 'తెలియదు', 'మంచి', 'ఘట్‌కేసర్', 'అవును', '0', 'తెలియదు'])
    expect(s.step).toBe('REVIEW_DETAILS')
    expect(s.data.variety).toBeNull(); expect(s.data.transportRate).toBeNull()
  })
  it('transport cost must be a sensible positive number', () => {
    const { s } = run(happy.slice(0, 9))
    expect(s.step).toBe('ASK_TRANSPORT')
    for (const bad of ['', 'abc', '0', '99999']) expect(step(s, bad).state.step).toBe('ASK_TRANSPORT')
    expect(step(s, '30').state.data.transportRate).toBe(30)
  })
  it('review can edit variety and transport and returns to review', () => {
    const { s } = run(happy)
    const e = edit(s, 'transport'); expect(e.state.step).toBe('ASK_TRANSPORT')
    expect(step(e.state, '40').state.step).toBe('REVIEW_DETAILS')
    expect(parseField('రవాణా ఖర్చు మార్చండి')).toBe('transport')
    expect(parseField('రకం మార్చు')).toBe('variety')
    expect(parseField('పరిమాణం')).toBe('quantity')
  })
  it('isUnknown', () => { expect(isUnknown('తెలియదు')).toBe(true); expect(isUnknown("I don't know")).toBe(true); expect(isUnknown('దేశీ')).toBe(false) })
})

describe('microphone error messages', () => {
  it('permission denied is actionable in Telugu and English', () => {
    expect(ERR['not-allowed'].te).toMatch(/మైక్రోఫోన్/); expect(ERR['not-allowed'].en).toMatch(/blocked/i); expect(ERR['not-allowed'].retryable).toBe(true)
  })
  it('no microphone / unsupported / network all have messages', () => {
    for (const k of ['audio-capture', 'language-not-supported', 'service-not-allowed', 'network', 'no-speech']) expect(ERR[k].en.length).toBeGreaterThan(10)
  })
  it('insecure context explains HTTPS and is not retryable', () => {
    expect(INSECURE.en).toMatch(/HTTPS or localhost/); expect(INSECURE.retryable).toBe(false)
  })
})

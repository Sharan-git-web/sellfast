// VITE_API_BASE="" means same-origin (used with the Vite dev proxy for phone/tunnel testing); unset => local default.
const BASE = import.meta.env.VITE_API_BASE ?? 'http://localhost:8000'

async function call(path, opts) {
  let res
  try {
    res = await fetch(BASE + path, { headers: { 'content-type': 'application/json' }, ...opts })
  } catch {
    throw new Error('సర్వర్‌ను చేరుకోలేకపోయాము (backend not reachable)')
  }
  if (!res.ok) throw new Error(`Server error ${res.status}`)
  return res.json()
}

export const startSession = (language = 'te-IN') => call('/api/session/start', { method: 'POST', body: JSON.stringify({ language }) })
export const getMarkets = () => call('/api/markets')
export const resolveLocation = (query) => call('/api/location/resolve', { method: 'POST', body: JSON.stringify({ query }) })
export const reverseLocation = (latitude, longitude, language) => call('/api/location/reverse', { method: 'POST', body: JSON.stringify({ latitude, longitude, language }) })
export const saveDetails = (sid, d) => call(`/api/session/${sid}/details`, {
  method: 'PUT',
  body: JSON.stringify({ crop: d.crop, quantity: d.quantity, unit: d.unit, quality: d.quality, village: d.village,
    origin_lat: d.lat, origin_lng: d.lng, waiting_days: d.waitingDays }),
})
export const recommend = (sid, d, costs) => call('/api/recommendations', {
  method: 'POST',
  body: JSON.stringify({ session_id: sid, quantity: d.quantity, unit: d.unit, quality: d.quality, origin_lat: d.lat,
    origin_lng: d.lng, waiting_days: d.waitingDays, ...costs }),
})

// Gemini conversation interpreter (backend only; the key never reaches the browser). Never throws: failures return { ok:false }.
export const aiStatus = async () => {
  try { const r = await fetch(BASE + '/api/ai/status'); return r.ok ? (await r.json()).available === true : false } catch { return false }
}
export const aiUnderstand = async (payload) => {
  try {
    const res = await fetch(BASE + '/api/ai/understand', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(payload) })
    const body = await res.json().catch(() => null)
    if (body && typeof body === 'object') return res.ok ? body : { ok: false, error: body.error || { code: 'unavailable' } }
    return { ok: false, error: { code: 'unavailable' } }
  } catch { return { ok: false, error: { code: 'unavailable' } } }
}

// Official (never simulated) tomato records for display. Never throws.
export const livePrices = async () => {
  try {
    const res = await fetch(BASE + '/api/markets/prices?commodity=Tomato')
    const body = res.ok ? await res.json() : null
    const records = body?.mode === 'official' ? (body.records || []).filter((r) => r.is_simulated === false) : []
    return { status: 'done', records }
  } catch { return { status: 'done', records: [] } }
}

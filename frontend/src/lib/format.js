export const inr = (n) => (n === null || n === undefined ? '—' : '₹' + Math.round(n).toLocaleString('en-IN'))
export const FRESH = {
  recent: { te: 'తాజా', en: 'Recent', cls: 'ok' },
  delayed: { te: 'ఆలస్యం', en: 'Delayed', cls: 'warn' },
  stale: { te: 'పాత సమాచారం', en: 'Stale', cls: 'bad' },
}
export const mins = (m) => (m == null ? '—' : m >= 60 ? `${Math.floor(m / 60)}h ${Math.round(m % 60)}m` : `${Math.round(m)} min`)

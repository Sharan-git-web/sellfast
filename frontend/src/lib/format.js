export const inr = (n) => (n === null || n === undefined ? '—' : '₹' + Math.round(n).toLocaleString('en-IN'))
export const FRESH = {
  recent: { te: 'తాజా', hi: 'ताज़ा', en: 'Recent', cls: 'ok' },
  delayed: { te: 'ఆలస్యం', hi: 'विलंबित', en: 'Delayed', cls: 'warn' },
  stale: { te: 'పాత సమాచారం', hi: 'पुराना', en: 'Stale', cls: 'bad' },
}
export const mins = (m) => (m == null ? '—' : m >= 60 ? `${Math.floor(m / 60)}h ${Math.round(m % 60)}m` : `${Math.round(m)} min`)

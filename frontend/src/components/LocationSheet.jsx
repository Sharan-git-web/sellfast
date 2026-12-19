import { useEffect, useState } from 'react'
import * as api from '../lib/api'
import { CloseIcon, PinIcon } from './Icons'

export default function LocationSheet({ copy, currentLocation, onSelect, onClear, onClose }) {
  const [query, setQuery] = useState('')
  const [searching, setSearching] = useState(false)
  const [gpsLoading, setGpsLoading] = useState(false)
  const [candidates, setCandidates] = useState([])
  const [error, setError] = useState(null)
  const [markets, setMarkets] = useState([])

  useEffect(() => {
    let alive = true
    api.getMarkets()
      .then((list) => { if (alive && Array.isArray(list)) setMarkets(list) })
      .catch(() => {})
    return () => { alive = false }
  }, [])

  const search = async (e) => {
    e.preventDefault()
    const q = query.trim()
    if (q.length < 2) return
    setSearching(true)
    setError(null)
    setCandidates([])
    try {
      const res = await api.resolveLocation(q)
      if (res.status === 'ok' && res.candidates?.length) {
        setCandidates(res.candidates)
      } else if (res.status === 'not_found') {
        setError(copy.notFound)
      } else {
        setError(copy.searchFailed)
      }
    } catch {
      setError(copy.searchFailed)
    } finally {
      setSearching(false)
    }
  }

  const useGps = () => {
    if (!navigator.geolocation) {
      setError(copy.gpsUnavailable)
      return
    }
    setGpsLoading(true)
    setError(null)
    navigator.geolocation.getCurrentPosition(
      (p) => {
        setGpsLoading(false)
        const lat = p.coords.latitude
        const lng = p.coords.longitude
        onSelect({
          village: `${lat.toFixed(2)}, ${lng.toFixed(2)}`,
          full: `GPS ${lat.toFixed(4)}, ${lng.toFixed(4)}`,
          lat,
          lng,
          isCustom: true,
        })
        onClose()
      },
      () => {
        setGpsLoading(false)
        setError(copy.gpsDenied)
      },
      { timeout: 10000 },
    )
  }

  const pick = (c) => {
    const parts = (c.display_name || '').split(',').map((s) => s.trim()).filter(Boolean)
    const shortName = parts.length >= 2 ? `${parts[0]}, ${parts[parts.length - 2] === 'Telangana' ? 'TS' : parts[parts.length - 2] === 'Andhra Pradesh' ? 'AP' : parts[1]}` : (parts[0] || query.trim())
    onSelect({
      village: parts[0] || query.trim(),
      label: shortName,
      full: c.display_name,
      lat: c.latitude,
      lng: c.longitude,
      isCustom: true,
    })
    onClose()
  }

  return (
    <div className="sheet-backdrop" role="dialog" aria-modal="true" aria-label={copy.locationTitle} onClick={onClose}>
      <div className="sheet" onClick={(e) => e.stopPropagation()}>
        <div className="sheet-head">
          <h3>{copy.locationTitle}</h3>
          <button type="button" className="icon-btn" onClick={onClose} aria-label={copy.close}>
            <CloseIcon size={18} />
          </button>
        </div>
        <p className="sheet-hint">{copy.locationHint}</p>
        {!currentLocation?.isCustom && <p className="sheet-note">{copy.demoLabelNote}</p>}

        <form className="sheet-search" onSubmit={search}>
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={copy.locationPlaceholder}
            autoFocus
          />
          <button type="submit" className="sheet-btn-primary" disabled={searching || query.trim().length < 2}>
            {searching ? copy.searching : copy.search}
          </button>
        </form>

        <button type="button" className="sheet-gps" onClick={useGps} disabled={gpsLoading}>
          <PinIcon size={15} color="#174d31" />
          <span>{gpsLoading ? copy.searching : copy.useGps}</span>
        </button>

        {error && <p className="note bad">{error}</p>}

        {candidates.length > 0 && (
          <ul className="sheet-results">
            {candidates.map((c, i) => (
              <li key={`${c.latitude}-${c.longitude}-${i}`}>
                <button type="button" onClick={() => pick(c)}>
                  <PinIcon size={14} color="#1c8a56" />
                  <span>{c.display_name}</span>
                </button>
              </li>
            ))}
          </ul>
        )}

        {currentLocation?.isCustom && (
          <button type="button" className="sheet-reset" onClick={() => { onClear(); onClose() }}>
            {copy.clearLocation}
          </button>
        )}

        {markets.length > 0 && (
          <div className="sheet-markets">
            <div className="sheet-markets-title">{copy.trackedMarkets}</div>
            <ul>
              {markets.map((m) => (
                <li key={m.market_id}>{m.market_name} · {m.district}, {m.state}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  )
}

import { useCallback, useEffect, useMemo, useState } from 'react'
import MapView from './MapView'
import Timeline from './Timeline'
import EventSheet from './EventSheet'
import type { Ev, EventsResponse } from './types'
import { nowHour, timeState, todayIso } from './time'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export default function App() {
  const [dayOffset, setDayOffset] = useState(0)
  const [data, setData] = useState<EventsResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [now, setNow] = useState(nowHour())
  const [hour, setHourRaw] = useState(() => Math.max(6, Math.min(23.75, nowHour())))
  const [picked, setPicked] = useState<Ev[] | null>(null)
  const [onlyNow, setOnlyNow] = useState(true)
  const [onlyFree, setOnlyFree] = useState(false)

  const date = todayIso(dayOffset)

  useEffect(() => {
    setData(null)
    setError(null)
    fetch(`${API}/events?date=${date}`)
      .then(r => { if (!r.ok) throw new Error(String(r.status)); return r.json() })
      .then(setData)
      .catch(() => setError('Nie udało się pobrać wydarzeń. Czy backend działa?'))
  }, [date])

  useEffect(() => {
    const t = window.setInterval(() => setNow(nowHour()), 60000)
    return () => window.clearInterval(t)
  }, [])

  // -1 = krok odtwarzania (+15 min)
  const setHour = useCallback((h: number) => {
    setHourRaw(prev => (h === -1 ? Math.min(prev + 0.25, 23.75) : h))
  }, [])

  const pick = useCallback((evs: Ev[]) => setPicked(evs), [])

  const all = data?.events ?? []
  const visible = useMemo(() => all.filter(e => {
    if (onlyFree && e.is_free !== true) return false
    if (!onlyNow) return true
    const s = timeState(e, hour)
    return s === 'now' || s === 'soon' || s === 'unknown'
  }), [all, hour, onlyNow, onlyFree])

  const noCoords = all.filter(e => e.lat == null).length
  const fetchedAt = data?.generated_at?.slice(11, 16)

  return (
    <div className="app">
      <MapView events={visible} hour={hour} onPick={pick} />

      <header className="top">
        <div className="brand" aria-label="Mewa">
          <span className="brand__logo" aria-hidden>🕊</span>
          <span className="brand__name">Mewa</span>
          <span className="brand__city">Gdańsk</span>
        </div>
        <div className="chips" role="group" aria-label="Dzień i filtry">
          <button className={dayOffset === 0 ? 'chip chip--on' : 'chip'} onClick={() => { setDayOffset(0); setHourRaw(Math.max(6, nowHour())) }}>Dziś</button>
          <button className={dayOffset === 1 ? 'chip chip--on' : 'chip'} onClick={() => { setDayOffset(1); setHourRaw(10) }}>Jutro</button>
          <button className={onlyNow ? 'chip chip--on' : 'chip'} onClick={() => setOnlyNow(v => !v)}>O tej godzinie</button>
          <button className={onlyFree ? 'chip chip--on' : 'chip'} onClick={() => setOnlyFree(v => !v)}>Bezpłatne</button>
        </div>
        <div className="status" aria-live="polite">
          {error ? <span className="status__err">{error}</span>
            : !data ? 'Ładuję wydarzenia…'
            : <>{visible.filter(e => e.lat != null).length} na mapie · dane z {fetchedAt}{noCoords ? ` · ${noCoords} bez lokalizacji` : ''}</>}
        </div>
      </header>


      <button className="mascot" aria-label="Zapytaj Mewę" title="Zapytaj Mewę (wkrótce: rozmowa głosowa)">
        <span aria-hidden>🕊</span>
      </button>

      <Timeline events={all} hour={hour} setHour={setHour} isToday={dayOffset === 0} now={now} />

      {picked && <EventSheet events={picked} onClose={() => setPicked(null)} />}
    </div>
  )
}

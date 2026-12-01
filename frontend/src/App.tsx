import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import MapView from './MapView'
import Timeline from './Timeline'
import EventSheet from './EventSheet'
import PlanPanel, { type StartSel } from './PlanPanel'
import AccountModal from './AccountModal'
import OrganizerModal from './OrganizerModal'
import SimpleMode from './SimpleMode'
import ServerSettings from './ServerSettings'
import Mascot from './Mascot'
import Gull from './Gull'
import { api, auth, API } from './api'
import type { Ev, EventList, Plan, Viewer, Weather } from './types'
import { nowHour, timeState, todayIso } from './time'

type PickTarget = 'start' | 'organizer' | null

function haversine(a: { lat: number; lng: number }, b: { lat: number; lng: number }) {
  const R = 6371, r = Math.PI / 180
  const dLat = (b.lat - a.lat) * r, dLng = (b.lng - a.lng) * r
  const x = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dLng / 2) ** 2
  return 2 * R * Math.asin(Math.sqrt(x))
}

export default function App() {
  const [dayOffset, setDayOffset] = useState(0)
  const [data, setData] = useState<EventList | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [now, setNow] = useState(nowHour())
  const [hour, setHourRaw] = useState(() => Math.max(6, Math.min(23.75, nowHour())))
  const [picked, setPicked] = useState<Ev[] | null>(null)
  const [onlyNow, setOnlyNow] = useState(true)
  const [onlyFree, setOnlyFree] = useState(false)
  const [onlyAccessible, setOnlyAccessible] = useState(false)
  const [onlyIndoor, setOnlyIndoor] = useState(false)
  const [big, setBig] = useState(() => localStorage.getItem('mewa.big') === '1')
  useEffect(() => { localStorage.setItem('mewa.big', big ? '1' : '0') }, [big])
  const [weather, setWeather] = useState<Weather | null>(null)
  const [simulateRain, setSimulateRain] = useState<number | null>(null)
  const [planOpen, setPlanOpen] = useState(false)
  const [plan, setPlan] = useState<Plan | null>(null)
  const [start, setStart] = useState<StartSel>(null)
  const [pick, setPick] = useState<PickTarget>(null)
  const [orgOpen, setOrgOpen] = useState(false)
  const [orgLoc, setOrgLoc] = useState<{ lat: number; lng: number } | null>(null)
  const [accountOpen, setAccountOpen] = useState(false)
  const [serverOpen, setServerOpen] = useState(false)
  const [viewer, setViewer] = useState<Viewer | null>(null)
  const [simple, setSimple] = useState(false)
  const [focus, setFocus] = useState<{ lat: number; lng: number; t: number } | null>(null)
  const [reload, setReload] = useState(0)
  const [sources, setSources] = useState('')
  useEffect(() => { fetch(`${API}/sources`).then(r => r.json()).then((s: { display_name: string; records: number; kind: string }[]) => setSources(s.filter(x => x.kind === 'events' && x.records > 0).map(x => x.display_name.split(' – ')[0]).join(', '))).catch(() => {}) }, [reload])
  const planRef = useRef<Plan | null>(null)
  useEffect(() => { planRef.current = plan; if (plan) setPick(null) }, [plan])

  const date = todayIso(dayOffset)
  const isToday = dayOffset === 0

  useEffect(() => { if (auth.token) api.me().then(setViewer).catch(() => auth.set(null)) }, [])

  useEffect(() => {
    setError(null)
    api.events(date).then(setData).catch(() => { setError('Brak połączenia z serwerem Mewy.'); if (!data) setServerOpen(true) })
  }, [date, viewer, reload])

  useEffect(() => { api.weather(date, simulateRain).then(setWeather).catch(() => setWeather(null)) }, [date, simulateRain])

  useEffect(() => {
    const t = window.setInterval(() => setNow(nowHour()), 60000)
    return () => window.clearInterval(t)
  }, [])

  // -1 = krok odtwarzania (+15 min)
  const setHour = useCallback((h: number) => setHourRaw(prev => (h === -1 ? Math.min(prev + 0.25, 23.75) : h)), [])
  const pickEvents = useCallback((evs: Ev[]) => setPicked(evs), [])
  const focusOn = useCallback((lat: number, lng: number) => setFocus({ lat, lng, t: Date.now() }), [])

  const all = data?.items ?? []
  const visible = useMemo(() => all.filter(e => {
    if (onlyFree && e.price.kind !== 'free') return false
    if (onlyIndoor && e.indoor.value !== true) return false
    if (onlyAccessible && !(e.accessibility && (e.accessibility.step_free || e.accessibility.declared_accessible || e.accessibility.elevator))) return false
    if (!onlyNow) return true
    const s = timeState(e, hour, date)
    return s === 'now' || s === 'soon'
  }), [all, hour, onlyNow, onlyFree, onlyAccessible, onlyIndoor, date])

  const noCoords = all.filter(e => !e.geo).length
  const distanceOf = useCallback((e: Ev) => (start && e.geo ? haversine(start, e.geo) : null), [start])

  function onMapClick(lat: number, lng: number) {
    if (pick === 'start') { setStart({ lat, lng, label: 'Punkt na mapie' }); setPlanOpen(true) }
    if (pick === 'organizer') { setOrgLoc({ lat, lng }); setOrgOpen(true) }
    setPick(null)
  }

  function toggleRain() {
    setSimulateRain(v => (v != null ? null : Math.max(8, Math.min(21, Math.floor(hour)))))
  }

  // sterowanie widokiem przez maskotkę (narzędzia klienckie ElevenLabs)
  const mascotTools = useMemo(() => ({
    setTime: (h: number) => setHour(Math.max(6, Math.min(23.75, h))),
    showPlace: (lat: number, lng: number) => focusOn(lat, lng),
    showPlan: (p: Plan) => { setPlan(p); setPlanOpen(true) },
    showEvents: (ids: string[]) => {
      const evs = all.filter(e => ids.includes(e.id))
      if (evs.length) { setPicked(evs); if (evs[0].geo) focusOn(evs[0].geo.lat, evs[0].geo.lng) }
    },
    setSimpleMode: (on: boolean) => setSimple(on),
    simulateRain: (h: number | null) => setSimulateRain(h),
    getPlan: () => planRef.current,
  }), [all, focusOn, setHour])

  if (simple) {
    return (
      <>
        <SimpleMode events={all} hour={isToday ? now : 6} onExit={() => setSimple(false)} onTalk={() => document.getElementById('mascot-btn')?.click()} />
        <Mascot tools={mascotTools} date={date} />
      </>
    )
  }

  const h = new Date().getHours()
  const hello = h < 12 ? 'Dzień dobry' : h < 18 ? 'Miłego popołudnia' : 'Dobry wieczór'
  const mascot = <Mascot tools={mascotTools} date={date} />

  return (
    <div className={`app${planOpen ? ' app--panel' : ''}${big ? ' app--big' : ''}`}>
      <MapView events={visible} hour={hour} day={date} plan={planOpen ? plan : null} onPick={pickEvents}
        pickMode={pick !== null} onMapClick={onMapClick} focus={focus} startPoint={planOpen ? start : null} />

      <header className="top">
        <div className="greet">
          <Gull size={44} />
          <div className="greet__txt">
            <small>{hello} · Mewa, Gdańsk</small>
            <h1>Co dziś robimy?</h1>
          </div>
          <button className="switch" role="switch" aria-checked={big} onClick={() => setBig(v => !v)}>
            <span className="tr" aria-hidden />Duży tekst
          </button>
          <button className="iconbtn" onClick={() => setAccountOpen(true)} aria-label="Konto i ustawienia">
            {viewer?.student_verified ? '🎓' : viewer?.student ? '🎓' : '👤'}
          </button>
        </div>
        <div className="chips" role="group" aria-label="Dzień i filtry">
          <button className="chip" aria-pressed={isToday} onClick={() => { setDayOffset(0); setHourRaw(Math.max(6, nowHour())); setPlan(null) }}>Dziś</button>
          <button className="chip" aria-pressed={dayOffset === 1} onClick={() => { setDayOffset(1); setHourRaw(12); setPlan(null) }}>Jutro</button>
          <button className="chip" aria-pressed={onlyNow} onClick={() => setOnlyNow(v => !v)}>O tej godzinie</button>
          <button className="chip" aria-pressed={onlyFree} onClick={() => setOnlyFree(v => !v)}>Bezpłatne</button>
          <button className="chip" aria-pressed={onlyIndoor} onClick={() => setOnlyIndoor(v => !v)}>Pod dachem</button>
          <button className="chip" aria-pressed={onlyAccessible} onClick={() => setOnlyAccessible(v => !v)}>♿ Dostępne</button>
          <button className="chip" onClick={() => setSimple(true)}>☰ Lista</button>
        </div>
        <div className="status" aria-live="polite">
          {error ? <><span className="status__err">{error}</span> <button className="linkbtn" onClick={() => setServerOpen(true)}>Ustaw serwer</button></>
            : !data ? 'Ładuję wydarzenia…'
            : <>{visible.filter(e => e.geo).length} na mapie z {all.length} · źródła: {sources || '…'}{noCoords ? ` · ${noCoords} bez lokalizacji` : ''}</>}
        </div>
      </header>

      {pick && <div className="pickbar" role="status">Dotknij mapy: {pick === 'start' ? 'punkt, z którego ruszasz' : 'miejsce wydarzenia'} <button className="chip" onClick={() => setPick(null)}>Anuluj</button></div>}

      <Timeline events={all} day={date} hour={hour} setHour={setHour} isToday={isToday} now={now}
        weather={weather} plan={planOpen ? plan : null} onSimulateRain={toggleRain}
        indoorOn={onlyIndoor} onIndoor={setOnlyIndoor} mascot={mascot}>
        {!planOpen && (
          <div className="dock__cta">
            <button className="pill blue wide" onClick={() => setPlanOpen(true)}>Ułóż mi dzień</button>
            <button className="linkbtn" onClick={() => setOrgOpen(true)}>＋ Dodaj wydarzenie (dla organizatorów)</button>
          </div>
        )}
      </Timeline>

      {planOpen && (
        <PlanPanel day={date} isToday={isToday} start={start} setStart={s => { setStart(s); setPick(null) }} onPickOnMap={() => { setPick('start'); setPlanOpen(false) }}
          plan={plan} setPlan={setPlan} simulateRain={simulateRain} onFocus={focusOn}
          onClose={() => { setPlanOpen(false) }} />
      )}

      {picked && !planOpen && <EventSheet events={picked} onClose={() => setPicked(null)} distanceOf={distanceOf} />}
      {accountOpen && <AccountModal viewer={viewer} setViewer={setViewer} onClose={() => setAccountOpen(false)} onServer={() => { setAccountOpen(false); setServerOpen(true) }} />}
      {serverOpen && <ServerSettings onClose={() => setServerOpen(false)} />}
      {orgOpen && <OrganizerModal day={date} location={orgLoc} onPickOnMap={() => { setOrgOpen(false); setPick('organizer') }}
        onClose={() => setOrgOpen(false)} onAdded={() => setReload(r => r + 1)} />}
    </div>
  )
}

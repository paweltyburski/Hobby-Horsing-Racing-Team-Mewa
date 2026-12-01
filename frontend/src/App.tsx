import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import MapView from './MapView'
import Timeline from './Timeline'
import EventSheet from './EventSheet'
import PlanPanel, { type StartSel } from './PlanPanel'
import AccountModal from './AccountModal'
import OrganizerModal from './OrganizerModal'
import ServerSettings from './ServerSettings'
import Mascot from './Mascot'
import Gull from './Gull'
import Icon from './Icon'
import DiscoverList from './DiscoverList'
import { EventCard } from './EventSheet'
import { api, auth, API } from './api'
import type { Ev, EventList, Plan, Viewer, Weather } from './types'
import { fmtHour, hourOf, nowHour, timeState, todayIso, weekday } from './time'

type PickTarget = 'start' | 'organizer' | null

function useMedia(q: string) {
  const [m, setM] = useState(() => window.matchMedia(q).matches)
  useEffect(() => {
    const mq = window.matchMedia(q)
    const on = () => setM(mq.matches)
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [q])
  return m
}

const RAIL_W = 72
const SIDE_W = 408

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
  // Prosty widok (C3): duży tekst + lista zamiast mapy na telefonie; na komputerze bez osi czasu i filtrów
  const [simpleView, setSimpleView] = useState(() => localStorage.getItem('mewa.simple') === '1')
  useEffect(() => { localStorage.setItem('mewa.simple', simpleView ? '1' : '0') }, [simpleView])
  const big = simpleView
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
  const [focus, setFocus] = useState<{ lat: number; lng: number; t: number } | null>(null)
  const [reload, setReload] = useState(0)
  const [sources, setSources] = useState('')
  useEffect(() => { fetch(`${API}/sources`).then(r => r.json()).then((s: { display_name: string; records: number; kind: string }[]) => setSources(s.filter(x => x.kind === 'events' && x.records > 0).map(x => x.display_name.split(' – ')[0]).join(', '))).catch(() => {}) }, [reload])
  const planRef = useRef<Plan | null>(null)
  const isDesktop = useMedia('(min-width: 1024px)')
  const [query, setQuery] = useState('')
  const [hoverId, setHoverId] = useState<string | null>(null)
  const [sideOpen, setSideOpen] = useState(true)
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
    if (query.trim()) {
      const q = query.trim().toLowerCase()
      if (![e.title, e.venue_name, e.address, e.organizer, e.district, e.description_short, e.category_raw].some(x => x?.toLowerCase().includes(q))) return false
    }
    if (onlyAccessible && !(e.accessibility && (e.accessibility.step_free || e.accessibility.declared_accessible || e.accessibility.elevator))) return false
    if (!onlyNow) return true
    const s = timeState(e, hour, date)
    return s === 'now' || s === 'soon'
  }), [all, hour, onlyNow, onlyFree, onlyAccessible, onlyIndoor, query, date])

  // prosty widok: wszystko, co jeszcze przed nami dziś (albo cały jutrzejszy dzień), z filtrami bez „o tej godzinie”
  const upcoming = useMemo(() => all.filter(e => {
    if (onlyFree && e.price.kind !== 'free') return false
    if (query.trim()) {
      const q = query.trim().toLowerCase()
      if (![e.title, e.venue_name, e.address, e.organizer, e.district, e.description_short].some(x => x?.toLowerCase().includes(q))) return false
    }
    if (!isToday) return true
    const s = timeState(e, now, date)
    return s !== 'off' || (e.start != null && hourOf(e.start) >= now - 0.25)
  }), [all, onlyFree, query, isToday, now, date])
  const dayLine = `${isToday ? 'Dziś' : 'Jutro'}, ${weekday(date)}${isToday ? ` · od ${fmtHour(now)}` : ''}`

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
    setSimpleMode: (on: boolean) => setSimpleView(on),
    simulateRain: (h: number | null) => setSimulateRain(h),
    getPlan: () => planRef.current,
  }), [all, focusOn, setHour])

  const filterChips = (
    <>
      <button className="chip" aria-pressed={isToday} onClick={() => { setDayOffset(0); setHourRaw(Math.max(6, nowHour())); setPlan(null) }}>Dziś</button>
      <button className="chip" aria-pressed={dayOffset === 1} onClick={() => { setDayOffset(1); setHourRaw(12); setPlan(null) }}>Jutro</button>
      <button className="chip" aria-pressed={onlyNow} onClick={() => setOnlyNow(v => !v)}>O tej godzinie</button>
      <button className="chip" aria-pressed={onlyFree} onClick={() => setOnlyFree(v => !v)}>Bezpłatne</button>
      <button className="chip" aria-pressed={onlyIndoor} onClick={() => setOnlyIndoor(v => !v)}>Pod dachem</button>
      <button className="chip" aria-pressed={onlyAccessible} onClick={() => setOnlyAccessible(v => !v)}>♿ Dostępne</button>
    </>
  )
  const statusLine = error
    ? <><span className="status__err">{error}</span> <button className="linkbtn" onClick={() => setServerOpen(true)}>Ustaw serwer</button></>
    : !data ? 'Ładuję wydarzenia…'
    : <>{visible.filter(e => e.geo).length} na mapie z {all.length} · źródła: {sources || '…'}{noCoords ? ` · ${noCoords} bez lokalizacji` : ''}</>

  const h = new Date().getHours()
  const hello = h < 12 ? 'Dzień dobry' : h < 18 ? 'Miłego popołudnia' : 'Dobry wieczór'
  const mascot = <Mascot tools={mascotTools} date={date} />
  const talk = () => document.getElementById('mascot-btn')?.click()
  const simpleSwitch = (
    <button className="switch" role="switch" aria-checked={simpleView} onClick={() => setSimpleView(v => !v)}>
      <span className="tr" aria-hidden />Prosty widok
    </button>
  )


  if (isDesktop) {
    const sideW = sideOpen ? SIDE_W : 0
    const view = planOpen ? 'plan' : picked ? 'event' : 'list'
    const goList = () => { setPlanOpen(false); setPicked(null) }
    return (
      <div className={`app desk${big ? ' app--big app--simple' : ''}${sideOpen ? '' : ' desk--collapsed'}`}
        style={{ ['--rail' as string]: `${RAIL_W}px`, ['--side' as string]: `${sideW}px` }}>
        <MapView events={simpleView ? upcoming : visible} hour={simpleView ? now : hour} day={date} plan={planOpen ? plan : null}
          onPick={evs => { setPicked(evs); setPlanOpen(false); setSideOpen(true) }}
          pickMode={pick !== null} onMapClick={onMapClick} focus={focus} startPoint={planOpen ? start : null}
          padding={{ left: RAIL_W + sideW, top: simpleView ? 20 : 70, bottom: simpleView ? 20 : 250, right: 64 }} controls highlight={hoverId} />

        <nav className="rail" aria-label="Nawigacja">
          <button className="rail__logo" onClick={goList} aria-label="Mewa: odkrywaj"><Gull size={40} /></button>
          <button className="rail__btn" aria-current={view === 'list'} onClick={() => { goList(); setSideOpen(true) }}><Icon name="compass" /><span>Odkrywaj</span></button>
          <button className="rail__btn" aria-current={view === 'plan'} onClick={() => { setPicked(null); setPlanOpen(true); setSideOpen(true) }}><Icon name="route" /><span>Plan dnia</span></button>
          <button className="rail__btn" aria-pressed={simpleView} onClick={() => { setSimpleView(v => !v); setSideOpen(true) }}><Icon name="text" /><span>Prosty widok</span></button>
          <button className="rail__btn" onClick={() => setOrgOpen(true)}><Icon name="plus" /><span>Dodaj</span></button>
          <span className="rail__fill" />
          <button className="rail__btn" onClick={() => setAccountOpen(true)}><Icon name="user" /><span>{viewer?.student_verified ? 'Student ✓' : viewer?.student ? 'Student' : 'Konto'}</span></button>
        </nav>

        {sideOpen && (
          <aside className="side" aria-label={view === 'plan' ? 'Plan dnia' : view === 'event' ? 'Wydarzenie' : 'Odkrywaj'}>
            <div className="side__search">
              <Icon name="search" size={20} />
              <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Szukaj w Gdańsku: koncert, joga, wystawa…" aria-label="Szukaj wydarzeń" />
              {query && <button className="iconbtn iconbtn--flat" onClick={() => setQuery('')} aria-label="Wyczyść"><Icon name="close" size={18} /></button>}
            </div>

            {view === 'list' && (
              <div className="side__scroll">
                <div className="side__hello">
                  <small>{simpleView ? dayLine : `${hello} · Gdańsk`}</small>
                  <h1>Co dziś robimy?</h1>
                  {simpleView && <button className="pill blue wide talkbtn" onClick={talk}>Porozmawiaj z Mewą</button>}
                  <button className={simpleView ? 'pill wide pill--line' : 'pill blue wide'} onClick={() => setPlanOpen(true)}>Ułóż mi dzień</button>
                </div>
                {!simpleView && <div className="side__status">{statusLine}</div>}
                {simpleView && <div className="chips chips--wrap simple__chips">
                  <button className="chip" aria-pressed={isToday} onClick={() => setDayOffset(0)}>Dziś</button>
                  <button className="chip" aria-pressed={!isToday} onClick={() => setDayOffset(1)}>Jutro</button>
                  <button className="chip" aria-pressed={onlyFree} onClick={() => setOnlyFree(v => !v)}>Tylko bezpłatne</button>
                </div>}
                <DiscoverList events={simpleView ? upcoming : visible} hour={simpleView ? now : hour} day={date} distanceOf={distanceOf}
                  onOpen={ev => { setPicked([ev]); if (ev.geo) focusOn(ev.geo.lat, ev.geo.lng) }} onHover={setHoverId} />
              </div>
            )}

            {view === 'event' && picked && (
              <div className="side__scroll">
                <button className="side__back" onClick={goList}><Icon name="back" size={18} /> Wróć do wyników</button>
                {picked.map(ev => <EventCard key={ev.id} ev={ev} distanceKm={distanceOf(ev)} onFocus={() => ev.geo && focusOn(ev.geo.lat, ev.geo.lng)} />)}
              </div>
            )}

            {view === 'plan' && (
              <PlanPanel day={date} isToday={isToday} start={start} setStart={s => { setStart(s); setPick(null) }}
                onPickOnMap={() => setPick('start')}
                plan={plan} setPlan={setPlan} simulateRain={simulateRain} onFocus={focusOn} onClose={goList} />
            )}
          </aside>
        )}
        <button className="side__toggle" onClick={() => setSideOpen(v => !v)} aria-label={sideOpen ? 'Zwiń panel' : 'Rozwiń panel'}>
          <Icon name={sideOpen ? 'left' : 'right'} size={18} />
        </button>

        {!simpleView && <div className="mapchips" role="group" aria-label="Filtry">
          {!sideOpen && (
            <div className="mapsearch">
              <Icon name="search" size={18} />
              <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Szukaj w Gdańsku" aria-label="Szukaj wydarzeń" />
            </div>
          )}
          {filterChips}
        </div>}

        {pick && <div className="pickbar" role="status">Kliknij na mapie: {pick === 'start' ? 'punkt, z którego ruszasz' : 'miejsce wydarzenia'} <button className="chip" onClick={() => setPick(null)}>Anuluj</button></div>}

        {simpleView
          ? <div className="mascot-float">{mascot}</div>
          : <Timeline events={all} day={date} hour={hour} setHour={setHour} isToday={isToday} now={now}
              weather={weather} plan={planOpen ? plan : null} onSimulateRain={toggleRain}
              indoorOn={onlyIndoor} onIndoor={setOnlyIndoor} mascot={mascot} />}

        {accountOpen && <AccountModal viewer={viewer} setViewer={setViewer} onClose={() => setAccountOpen(false)} onServer={() => { setAccountOpen(false); setServerOpen(true) }} />}
        {serverOpen && <ServerSettings onClose={() => setServerOpen(false)} />}
        {orgOpen && <OrganizerModal day={date} location={orgLoc} onPickOnMap={() => { setOrgOpen(false); setPick('organizer') }}
          onClose={() => setOrgOpen(false)} onAdded={() => setReload(r => r + 1)} />}
      </div>
    )
  }
  return (
    <div className={`app${planOpen ? ' app--panel' : ''}${big ? ' app--big app--simple' : ''}`}>
      {!simpleView && <MapView events={visible} hour={hour} day={date} plan={planOpen ? plan : null} onPick={pickEvents}
        pickMode={pick !== null} onMapClick={onMapClick} focus={focus} startPoint={planOpen ? start : null} />}

      <header className="top">
        <div className="greet">
          <Gull size={44} />
          <div className="greet__txt">
            <small>{hello} · Mewa, Gdańsk</small>
            <h1>Co dziś robimy?</h1>
          </div>
          {simpleSwitch}
          <button className="iconbtn" onClick={() => setAccountOpen(true)} aria-label="Konto i ustawienia">
            {viewer?.student_verified ? '🎓' : viewer?.student ? '🎓' : '👤'}
          </button>
        </div>
        {!simpleView && <div className="chips" role="group" aria-label="Dzień i filtry">{filterChips}</div>}
        {!simpleView && <div className="status" aria-live="polite">{statusLine}</div>}
      </header>

      {simpleView && (
        <main className="simplelist" aria-label="Prosty widok">
          <p className="simplelist__day">{dayLine}</p>
          <button className="pill blue wide talkbtn" onClick={talk}>Porozmawiaj z Mewą</button>
          <button className="pill wide pill--line" onClick={() => setPlanOpen(true)}>Ułóż mi dzień</button>
          <div className="chips chips--wrap simple__chips">
            <button className="chip" aria-pressed={isToday} onClick={() => setDayOffset(0)}>Dziś</button>
            <button className="chip" aria-pressed={!isToday} onClick={() => setDayOffset(1)}>Jutro</button>
            <button className="chip" aria-pressed={onlyFree} onClick={() => setOnlyFree(v => !v)}>Tylko bezpłatne</button>
          </div>
          {error && <p className="err">{error} <button className="linkbtn" onClick={() => setServerOpen(true)}>Ustaw serwer</button></p>}
          <DiscoverList events={upcoming} hour={now} day={date} distanceOf={distanceOf}
            onOpen={ev => setPicked([ev])} onHover={() => {}} />
        </main>
      )}

      {pick && <div className="pickbar" role="status">Dotknij mapy: {pick === 'start' ? 'punkt, z którego ruszasz' : 'miejsce wydarzenia'} <button className="chip" onClick={() => setPick(null)}>Anuluj</button></div>}

      {simpleView && <div className="mascot-float">{mascot}</div>}
      {!simpleView && <Timeline events={all} day={date} hour={hour} setHour={setHour} isToday={isToday} now={now}
        weather={weather} plan={planOpen ? plan : null} onSimulateRain={toggleRain}
        indoorOn={onlyIndoor} onIndoor={setOnlyIndoor} mascot={mascot}>
        {!planOpen && (
          <div className="dock__cta">
            <button className="pill blue wide" onClick={() => setPlanOpen(true)}>Ułóż mi dzień</button>
            <button className="linkbtn" onClick={() => setOrgOpen(true)}>＋ Dodaj wydarzenie (dla organizatorów)</button>
          </div>
        )}
      </Timeline>}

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

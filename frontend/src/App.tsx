import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import MapView from './MapView'
import PlanPanel, { type StartSel } from './PlanPanel'
import AccountModal from './AccountModal'
import ProfileModal from './ProfileModal'
import WelcomeModal from './WelcomeModal'
import OrganizerModal from './OrganizerModal'
import ServerSettings from './ServerSettings'
import Mascot from './Mascot'
import Gull from './Gull'
import Icon from './Icon'
import DiscoverList from './DiscoverList'
import SearchPanel from './SearchPanel'
import { buildIndex, recent, runSearch, type Hit, type Place } from './search'
import WindyBar, { HOUR_DAYS, WEEK_DAYS, type BarMode } from './WindyBar'
import BottomSheet, { type Snap } from './BottomSheet'
import MenuDrawer, { type MenuItem } from './MenuDrawer'
import { EventCard, EventHero } from './EventSheet'
import { api, auth, API } from './api'
import type { Ev, EventList, Plan, PlanParams, Session, Viewer, Weather } from './types'
import { fmtHour, hourOf, nowHour, timeState, todayIso, weekday } from './time'
import { getPosition } from './geo'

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
const BAR_H = 56 // pasek Windy (bez marginesu bezpiecznego)
const PEEK_H = 118 // uchylona karta: tytuł i pory dnia
const MOMENTS: [string, number | null][] = [['Teraz', null], ['Rano', 9], ['Południe', 12], ['Popołudnie', 15], ['Wieczór', 19], ['Noc', 21.5]]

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
  // skala paska czasu: godziny (dziś i jutro) albo dni (tydzień, wydarzenia z całego dnia)
  const [barMode, setBarMode] = useState<BarMode>('hours')
  const [weekData, setWeekData] = useState<(EventList | null)[]>(() => Array(WEEK_DAYS).fill(null))
  const [onlyFree, setOnlyFree] = useState(false)
  const [onlyAccessible, setOnlyAccessible] = useState(false)
  const [onlyIndoor, setOnlyIndoor] = useState(false)
  // Prosty widok (C3): duży tekst + lista zamiast mapy na telefonie; na komputerze bez paska czasu i filtrów
  const [simpleView, setSimpleView] = useState(() => localStorage.getItem('mewa.simple') === '1')
  useEffect(() => { localStorage.setItem('mewa.simple', simpleView ? '1' : '0') }, [simpleView])
  const big = simpleView
  const [weathers, setWeathers] = useState<(Weather | null)[]>(() => Array(WEEK_DAYS).fill(null))
  const [simulateRain, setSimulateRain] = useState<number | null>(null)
  const [planOpen, setPlanOpen] = useState(false)
  const [plan, setPlan] = useState<Plan | null>(null)
  const [include, setInclude] = useState<Ev[]>([]) // „Do planu”: wydarzenia, które mają trafić do planu
  const [start, setStart] = useState<StartSel>(null)
  const [pick, setPick] = useState<PickTarget>(null)
  const [orgOpen, setOrgOpen] = useState(false)
  const [orgLoc, setOrgLoc] = useState<{ lat: number; lng: number } | null>(null)
  const [accountOpen, setAccountOpen] = useState(false)
  const [serverOpen, setServerOpen] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [viewer, setViewer] = useState<Viewer | null>(null)
  const [profileOpen, setProfileOpen] = useState(false)
  // powitanie po rejestracji (imię nowego konta)
  const [welcome, setWelcome] = useState<string | null>(null)
  const [appToast, setAppToast] = useState<string | null>(null)
  useEffect(() => { if (!appToast) return; const t = window.setTimeout(() => setAppToast(null), 2600); return () => window.clearTimeout(t) }, [appToast])
  // domyślne pola „Ułóż mi dzień” z profilu konta (GET /me/filters)
  const [planDefaults, setPlanDefaults] = useState<Partial<PlanParams> | undefined>(undefined)
  const [focus, setFocus] = useState<{ lat: number; lng: number; t: number } | null>(null)
  const [reload, setReload] = useState(0)
  const [sources, setSources] = useState<{ name: string; records: number; last: string | null }[]>([])
  useEffect(() => {
    fetch(`${API}/sources`).then(r => r.json())
      .then((s: { display_name: string; records: number; kind: string; last_ok_at: string | null }[]) =>
        setSources(s.filter(x => x.kind === 'events' && x.records > 0).map(x => ({ name: x.display_name.split(' – ')[0], records: x.records, last: x.last_ok_at }))))
      .catch(() => {})
  }, [reload])
  const planRef = useRef<Plan | null>(null)
  const isDesktop = useMedia('(min-width: 1024px)')
  const [query, setQuery] = useState('')
  const [searchFocus, setSearchFocus] = useState(false)
  const [recentQ, setRecentQ] = useState<string[]>(() => recent.get())
  const [tomorrowData, setTomorrowData] = useState<EventList | null>(null)
  const [places, setPlaces] = useState<Place[]>([])
  const [hoverId, setHoverId] = useState<string | null>(null)
  const [sideOpen, setSideOpen] = useState(true)
  const [snap, setSnap] = useState<Snap>('peek')
  useEffect(() => { planRef.current = plan; if (plan) setPick(null) }, [plan])

  const date = todayIso(dayOffset)
  const isToday = dayOffset === 0
  const weather = weathers[dayOffset]

  // stałe preferencje z profilu: „bez barier” na mapie + domyślne pola planu (docs/ACCOUNTS.md).
  // „Tylko darmowe” i „Pod dachem” zależą od dnia, więc zostają takie, jak ustawił użytkownik.
  const applyProfile = useCallback(() => {
    api.filters().then(f => {
      setOnlyAccessible(f.app.only_accessible)
      const p = f.plan
      setPlanDefaults({
        district: p.district, interests: p.interests, reduced_ticket: p.reduced_ticket,
        accessible_first: p.accessible_first, no_transfers: p.no_transfers,
      })
    }).catch(() => {})
  }, [])
  const logout = useCallback(() => {
    auth.set(null); setViewer(null); setPlanDefaults(undefined)
    setOnlyFree(false); setOnlyIndoor(false); setOnlyAccessible(false)
  }, [])
  const onSession = useCallback((s: Session, isNew = false) => {
    auth.set(s.token); setViewer(s.viewer); applyProfile(); setAccountOpen(false)
    if (isNew) setWelcome(s.user.name)
    else setAppToast(`Witaj, ${s.user.name}!`)
  }, [applyProfile])
  // ikonka konta: zalogowany od razu do profilu, niezalogowany do logowania/rejestracji
  const openAccount = () => (viewer?.user_id ? setProfileOpen(true) : setAccountOpen(true))
  const refreshAccount = useCallback(() => { api.me().then(setViewer).catch(() => {}); applyProfile() }, [applyProfile])

  useEffect(() => {
    if (!auth.token) return
    api.me().then(v => {
      // token konta, którego backend już nie uznaje (zmiana hasła na innym urządzeniu, usunięte konto)
      if (auth.isAccount && !v.user_id) { logout(); setAccountOpen(true); return }
      setViewer(v)
      if (v.user_id) applyProfile()
    }).catch(() => auth.set(null))
  }, [applyProfile, logout])

  useEffect(() => {
    setError(null)
    api.events(date).then(setData).catch(() => { setError('Brak połączenia z serwerem Mewy.'); if (!data) setServerOpen(true) })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [date, viewer, reload])

  // do wyszukiwania: zawsze dziś i jutro, niezależnie od dnia na pasku
  useEffect(() => {
    api.events(todayIso(1)).then(setTomorrowData).catch(() => {})
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewer, reload])
  useEffect(() => {
    Promise.all([
      api.districts().then(ds => ds.map(d => ({ name: d.name, lat: d.lat, lng: d.lng, kind: 'district' as const }))).catch(() => [] as Place[]),
      fetch(`${API}/landmarks`).then(r => r.json()).then((g: { features: { properties: { name: string }; geometry: { coordinates: [number, number] } }[] }) =>
        g.features.map(f => ({ name: f.properties.name, lat: f.geometry.coordinates[1], lng: f.geometry.coordinates[0], kind: 'landmark' as const }))).catch(() => [] as Place[]),
    ]).then(([a, b]) => setPlaces([...a, ...b]))
  }, [reload])

  useEffect(() => {
    Promise.all(Array.from({ length: WEEK_DAYS }, (_, d) => api.weather(todayIso(d), d === dayOffset ? simulateRain : null).catch(() => null))).then(setWeathers)
  }, [dayOffset, simulateRain])

  // tydzień wydarzeń: słupki gęstości na pasku i liczba wydarzeń w dymku
  useEffect(() => {
    Promise.all(Array.from({ length: WEEK_DAYS }, (_, d) => api.events(todayIso(d)).catch(() => null))).then(setWeekData)
  }, [viewer, reload])

  useEffect(() => {
    const t = window.setInterval(() => setNow(nowHour()), 60000)
    return () => window.clearInterval(t)
  }, [])

  const setHour = useCallback((h: number) => setHourRaw(h), [])
  const focusOn = useCallback((lat: number, lng: number) => setFocus({ lat, lng, t: Date.now() }), [])
  const setDayHour = useCallback((d: number, h: number) => {
    setDayOffset(prev => { if (prev !== d) setPlan(null); return d })
    setHourRaw(h)
  }, [])
  const changeBarMode = useCallback((m: BarMode) => {
    setBarMode(m)
    if (m === 'hours' && dayOffset >= HOUR_DAYS) setDayHour(0, Math.max(6, Math.min(23.75, now)))
  }, [dayOffset, now, setDayHour])
  // moment dnia (Teraz, Rano…) zawsze przełącza pasek na godziny
  const pickMoment = (mh: number | null) => {
    setBarMode('hours'); setOnlyNow(true)
    if (mh == null || dayOffset >= HOUR_DAYS) setDayOffset(0)
    setHour(mh ?? now)
  }
  const momentOn = (mh: number | null) => barMode === 'hours' && (mh == null ? Math.abs(hour - now) < 0.3 && isToday : Math.abs(hour - mh) < 0.3)

  const all = useMemo(() => data?.items ?? [], [data])
  // wyszukiwanie na żywo: indeks z dziś i jutra, przeliczany tylko przy nowych danych
  const pool = useMemo(() => {
    const today = dayOffset === 0 ? data?.items ?? [] : weekData[0]?.items ?? []
    const tmr = dayOffset === 1 ? data?.items ?? [] : tomorrowData?.items ?? []
    const m = new Map<string, Ev>()
    for (const e of [...today, ...tmr]) m.set(e.id, e)
    return m
  }, [data, tomorrowData, dayOffset, weekData])
  const index = useMemo(() => buildIndex([...pool.values()]), [pool])
  const searching = query.trim().length > 0
  const search = useMemo(() => (searching ? runSearch(query, index, pool, places, { nowH: now, me: start }) : null), [searching, query, index, pool, places, now, start])
  const hits = useMemo(() => search?.hits ?? [], [search])
  const hitsOnMap = useMemo(() => hits.filter(h => h.day === dayOffset).map(h => h.ev), [hits, dayOffset])
  const needsLocation = !!search?.parsed.near && !start
  useEffect(() => { if (needsLocation) locateMe() }, [needsLocation]) // eslint-disable-line react-hooks/exhaustive-deps
  const openHit = (h: Hit) => {
    recent.add(query); setRecentQ(recent.get()); setSearchFocus(false)
    if (h.day !== dayOffset) setDayOffset(h.day)
    openEvents([h.ev])
  }
  const pickQuery = (q: string) => { setQuery(q); setSearchFocus(true) }
  const clearSearch = () => { setQuery(''); setSearchFocus(false); (document.activeElement as HTMLElement | null)?.blur() }
  const hitDistance = (h: Hit) => (start && h.ev.geo ? haversine(start, h.ev.geo) : null)
  const searchKeys = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Escape') clearSearch()
    if (e.key === 'Enter') { (e.target as HTMLInputElement).blur(); if (query.trim()) { recent.add(query); setRecentQ(recent.get()) } }
  }
  const searchPanel = <SearchPanel query={query} parsed={search?.parsed ?? null} hits={hits} relaxed={search?.relaxed ?? null} recent={recentQ} onOpen={openHit}
    onQuery={pickQuery} distanceOf={hitDistance} needsLocation={needsLocation} />

  const visible = useMemo(() => all.filter(e => {
    if (onlyFree && e.price.kind !== 'free') return false
    if (onlyIndoor && e.indoor.value !== true) return false
    if (onlyAccessible && !(e.accessibility && (e.accessibility.step_free || e.accessibility.declared_accessible || e.accessibility.elevator))) return false
    if (!onlyNow || barMode === 'days') return true
    const s = timeState(e, hour, date)
    return s === 'now' || s === 'soon'
  }), [all, hour, onlyNow, barMode, onlyFree, onlyAccessible, onlyIndoor, date])

  // słupki gęstości: te same filtry co mapa (bez godziny), liczone z tygodniowych danych
  const passes = useCallback((e: Ev) => !(onlyFree && e.price.kind !== 'free') && !(onlyIndoor && e.indoor.value !== true)
    && !(onlyAccessible && !(e.accessibility && (e.accessibility.step_free || e.accessibility.declared_accessible || e.accessibility.elevator))), [onlyFree, onlyIndoor, onlyAccessible])
  const dayCounts = useMemo(() => weekData.map(l => (l ? l.items.filter(passes).length : null)), [weekData, passes])
  const hourCounts = useMemo(() => {
    const out: number[] = []
    for (let d = 0; d < HOUR_DAYS; d++) {
      const day = todayIso(d), evs = (weekData[d]?.items ?? []).filter(passes)
      for (let h = 6; h < 24; h++) out.push(evs.filter(e => timeState(e, h + 0.5, day) === 'now').length)
    }
    return out
  }, [weekData, passes])

  // prosty widok: wszystko, co jeszcze przed nami dziś (albo cały jutrzejszy dzień)
  const upcoming = useMemo(() => all.filter(e => {
    if (onlyFree && e.price.kind !== 'free') return false
    if (!isToday) return true
    const s = timeState(e, now, date)
    return s !== 'off' || (e.start != null && hourOf(e.start) >= now - 0.25)
  }), [all, onlyFree, isToday, now, date])
  // tytuł karty mówi, o który dzień chodzi (po przewinięciu paska w trybie dni)
  const dayTitle = isToday ? 'Co dziś robimy?' : dayOffset === 1 ? 'Co jutro robimy?' : `Co robimy: ${weekday(date).split(',')[0]}?`
  const dayLine = `${isToday ? 'Dziś' : dayOffset === 1 ? 'Jutro' : ''}${dayOffset > 1 ? '' : ', '}${weekday(date)}${isToday ? ` · od ${fmtHour(now)}` : ''}`

  const distanceOf = useCallback((e: Ev) => (start && e.geo ? haversine(start, e.geo) : null), [start])

  function onMapClick(lat: number, lng: number) {
    if (pick === 'start') { setStart({ lat, lng, label: 'Punkt na mapie' }); setPlanOpen(true); setSnap('full') }
    if (pick === 'organizer') { setOrgLoc({ lat, lng }); setOrgOpen(true) }
    setPick(null)
  }

  function locateMe() {
    getPosition().then(p => {
      if (!p) { setError('Nie udało się pobrać lokalizacji. Sprawdź, czy Mewa ma zgodę na lokalizację.'); return }
      const s = { ...p, label: 'Moja lokalizacja' }; setStart(s); focusOn(s.lat, s.lng)
    })
  }

  const openEvents = useCallback((evs: Ev[]) => {
    setPicked(evs); setPlanOpen(false); setSnap('half'); setSideOpen(true)
    if (evs[0]?.geo) focusOn(evs[0].geo.lat, evs[0].geo.lng)
  }, [focusOn])
  const openPlan = () => { setPicked(null); setPlanOpen(true); setSnap('full'); setSideOpen(true) }
  const backToBrowse = () => { setPlanOpen(false); setPicked(null); setSnap(query.trim() ? 'half' : 'peek') }
  const addToPlan = (ev: Ev) => {
    setInclude(xs => (xs.some(x => x.id === ev.id) ? xs : [...xs, ev]))
    if (ev.start_date === todayIso(1) && (ev.end_date ?? ev.start_date) === ev.start_date) setDayOffset(1)
    openPlan()
  }

  // po ułożeniu planu: karta nisko (jak trasa w Google Maps), żeby cała trasa zmieściła się na mapie; szczegóły po podciągnięciu
  useEffect(() => { if (plan && planOpen && !isDesktop) setSnap('peek') }, [plan, planOpen, isDesktop])

  // sterowanie widokiem przez maskotkę (narzędzia klienckie ElevenLabs)
  const mascotTools = useMemo(() => ({
    setTime: (h: number) => setHour(Math.max(6, Math.min(23.75, h))),
    showPlace: (lat: number, lng: number) => focusOn(lat, lng),
    showPlan: (p: Plan) => { setPlan(p); setPicked(null); setPlanOpen(true) },
    showEvents: (ids: string[]) => { const evs = all.filter(e => ids.includes(e.id)); if (evs.length) openEvents(evs) },
    setSimpleMode: (on: boolean) => setSimpleView(on),
    simulateRain: (h: number | null) => setSimulateRain(h),
    getPlan: () => planRef.current,
  }), [all, focusOn, setHour, openEvents])

  const h = new Date().getHours()
  const hello = h < 12 ? 'Dzień dobry' : h < 18 ? 'Miłego popołudnia' : 'Dobry wieczór'
  const mascot = <Mascot tools={mascotTools} date={date} />
  const talk = () => document.getElementById('mascot-btn')?.click()
  const curW = weather?.hours.find(x => x.hour === Math.floor(hour))
  const rainNow = !!curW?.rain

  const filterChips = (
    <>
      {barMode === 'hours' && <button className="chip" aria-pressed={onlyNow} onClick={() => setOnlyNow(v => !v)}>O tej godzinie</button>}
      <button className="chip" aria-pressed={onlyFree} onClick={() => setOnlyFree(v => !v)}>Bezpłatne</button>
      <button className="chip" aria-pressed={onlyIndoor} onClick={() => setOnlyIndoor(v => !v)}>Pod dachem</button>
      <button className="chip" aria-pressed={onlyAccessible} onClick={() => setOnlyAccessible(v => !v)}>♿ Dostępne</button>
    </>
  )

  const menuItems: MenuItem[] = [
    { kind: 'toggle', label: 'Prosty widok', hint: 'duży tekst, lista zamiast mapy', on: simpleView, onToggle: () => setSimpleView(v => !v) },
    { kind: 'toggle', label: 'Symuluj deszcz (demo)', hint: weather?.simulated_rain_from != null ? `od ${weather.simulated_rain_from}:00` : 'pokazuje plan B pod dachem', on: weather?.simulated_rain_from != null, onToggle: () => setSimulateRain(v => (v != null ? null : Math.max(8, Math.min(21, Math.floor(hour))))) },
    { kind: 'link', label: 'Dodaj wydarzenie', hint: 'dla organizatorów', icon: 'plus', onClick: () => setOrgOpen(true) },
    { kind: 'link', label: viewer?.name ? `Konto: ${viewer.name}` : viewer?.student_verified ? 'Konto: student zweryfikowany' : viewer?.student ? 'Konto: student' : 'Konto', hint: viewer?.user_id ? 'profil i preferencje' : 'zaloguj się, preferencje, status studenta', icon: 'user', onClick: openAccount },
    ...(viewer?.user_id ? [{ kind: 'link' as const, label: 'Wyloguj', hint: viewer.name ?? '', icon: 'logout' as const, onClick: logout }] : []),
    { kind: 'link', label: 'Serwer Mewy', hint: 'adres w sieci Wi-Fi', onClick: () => setServerOpen(true) },
    {
      kind: 'info', label: 'O danych', body: (
        <>
          <p>{error ?? (data ? `${all.length} wydarzeń na ${isToday ? 'dziś' : 'jutro'}; na mapie widać ${visible.filter(e => e.geo).length} pasujących do filtrów i godziny. ${all.filter(e => !e.geo).length} bez lokalizacji (nie trafiają na mapę).` : 'Ładuję wydarzenia…')}</p>
          <ul>{sources.map(s => <li key={s.name}>{s.name}: {s.records}{s.last ? ` · pobrano ${new Date(s.last).toLocaleTimeString('pl-PL', { hour: '2-digit', minute: '2-digit' })}` : ''}</li>)}</ul>
          <p className="hint">Każde wydarzenie ma link do źródła. Czego źródło nie podaje, pokazujemy jako „brak danych”.</p>
        </>
      ),
    },
  ]

  const rainToast = rainNow && !simpleView && (
    <div className="raintoast" role="status">
      <span>🌧 O {Math.floor(hour)}:00 {curW?.simulated ? 'może padać (symulacja)' : 'pada'}</span>
      <button className="chip" aria-pressed={onlyIndoor} onClick={() => setOnlyIndoor(v => !v)}>{onlyIndoor ? '✓ Pod dachem' : 'Pod dachem'}</button>
    </div>
  )

  const modals = (
    <>
      <MenuDrawer open={menuOpen} onClose={() => setMenuOpen(false)} items={menuItems} />
      {accountOpen && <AccountModal viewer={viewer} setViewer={setViewer} onSession={onSession}
        onClose={() => setAccountOpen(false)} onServer={() => { setAccountOpen(false); setServerOpen(true) }} />}
      {profileOpen && <ProfileModal onClose={() => setProfileOpen(false)} onSaved={refreshAccount}
        onSession={s => { auth.set(s.token); setViewer(s.viewer) }} onLogout={() => { logout(); setProfileOpen(false); setAppToast('Wylogowano') }}
        onDeleted={() => { logout(); setProfileOpen(false); setAppToast('Konto usunięte') }} />}
      {welcome && <WelcomeModal name={welcome} onDone={saved => { setWelcome(null); if (saved) applyProfile(); setAppToast(saved ? 'Gotowe! Podpowiedzi ustawione pod Ciebie.' : 'Konto gotowe. Preferencje ustawisz w profilu.') }} />}
      {appToast && <div className="apptoast" role="status">{appToast}</div>}
      {serverOpen && <ServerSettings onClose={() => setServerOpen(false)} />}
      {orgOpen && <OrganizerModal day={date} location={orgLoc} onPickOnMap={() => { setOrgOpen(false); setPick('organizer'); setSnap('peek') }}
        onClose={() => setOrgOpen(false)} onAdded={() => setReload(r => r + 1)} />}
    </>
  )

  const planPanel = (
    <PlanPanel day={date} isToday={isToday} start={start} setStart={s => { setStart(s); setPick(null) }}
      onPickOnMap={() => { setPick('start'); if (!isDesktop) setSnap('peek') }}
      plan={plan} setPlan={setPlan} simulateRain={simulateRain} onFocus={focusOn} onClose={backToBrowse}
      defaults={planDefaults} include={include} onRemoveInclude={id => setInclude(xs => xs.filter(x => x.id !== id))} />
  )

  // ======================================== DESKTOP ========================================
  if (isDesktop) {
    const sideW = sideOpen ? SIDE_W : 0
    const view = planOpen ? 'plan' : picked ? 'event' : (searching || searchFocus) && !simpleView ? 'search' : 'list'
    return (
      <div className={`app desk${big ? ' app--big app--simple' : ''}${sideOpen ? '' : ' desk--collapsed'}`}
        style={{ ['--rail' as string]: `${RAIL_W}px`, ['--side' as string]: `${sideW}px` }}>
        <MapView events={simpleView ? upcoming : searching ? hitsOnMap : visible} hour={simpleView ? now : hour} day={date} plan={planOpen ? plan : null}
          onPick={openEvents} pickMode={pick !== null} onMapClick={onMapClick} focus={focus} startPoint={planOpen ? start : null}
          padding={{ left: RAIL_W + sideW, top: simpleView ? 20 : 70, bottom: simpleView ? 20 : BAR_H + 40, right: 64 }} controls highlight={hoverId} />

        <nav className="rail" aria-label="Nawigacja">
          <button className="rail__logo" onClick={backToBrowse} aria-label="Mewa: odkrywaj"><Gull size={40} /></button>
          <button className="rail__btn" aria-current={view === 'list'} onClick={() => { backToBrowse(); setSideOpen(true) }}><Icon name="compass" /><span>Odkrywaj</span></button>
          <button className="rail__btn" aria-current={view === 'plan'} onClick={openPlan}><Icon name="route" /><span>Plan dnia</span></button>
          <button className="rail__btn" aria-pressed={simpleView} onClick={() => { setSimpleView(v => !v); setSideOpen(true) }}><Icon name="text" /><span>Prosty widok</span></button>
          <button className="rail__btn" onClick={() => setMenuOpen(true)}><Icon name="menu" /><span>Menu</span></button>
          <span className="rail__fill" />
          {viewer?.user_id && <button className="rail__btn" onClick={logout} aria-label="Wyloguj"><Icon name="logout" /><span>Wyloguj</span></button>}
          <button className="rail__btn" onClick={openAccount}><Icon name="user" /><span>{viewer?.name ?? (viewer?.student_verified ? 'Student ✓' : viewer?.student ? 'Student' : 'Konto')}</span></button>
        </nav>

        {sideOpen && (
          <aside className="side" aria-label={view === 'plan' ? 'Plan dnia' : view === 'event' ? 'Wydarzenie' : 'Odkrywaj'}>
            <div className="side__search">
              <Icon name="search" size={20} />
              <input value={query} onChange={e => { setQuery(e.target.value); setPicked(null); setPlanOpen(false) }} placeholder="Szukaj w Gdańsku: koncert jutro, za darmo dla dzieci…" aria-label="Szukaj wydarzeń"
                onFocus={() => setSearchFocus(true)} onBlur={() => window.setTimeout(() => setSearchFocus(false), 150)} onKeyDown={searchKeys} />
              {query && <button className="iconbtn iconbtn--flat" onClick={clearSearch} aria-label="Wyczyść"><Icon name="close" size={18} /></button>}
              <button className="iconbtn iconbtn--flat" onClick={talk} aria-label="Zapytaj Mewę głosem"><Icon name="mic" size={20} /></button>
            </div>

            {view === 'search' && <div className="side__scroll">{searchPanel}</div>}

            {view === 'list' && (
              <div className="side__scroll">
                <div className="side__hello">
                  <small>{simpleView ? dayLine : `${hello} · Gdańsk`}</small>
                  <h1>{dayTitle}</h1>
                  {simpleView && <button className="pill blue wide talkbtn" onClick={talk}>Porozmawiaj z Mewą</button>}
                  <button className={simpleView ? 'pill wide pill--line' : 'pill blue wide'} onClick={openPlan}>Ułóż mi dzień</button>
                </div>
                {simpleView
                  ? <div className="chips chips--wrap simple__chips">
                      <button className="chip" aria-pressed={isToday} onClick={() => setDayOffset(0)}>Dziś</button>
                      <button className="chip" aria-pressed={!isToday} onClick={() => setDayOffset(1)}>Jutro</button>
                      <button className="chip" aria-pressed={onlyFree} onClick={() => setOnlyFree(v => !v)}>Tylko bezpłatne</button>
                    </div>
                  : <div className="moments" role="group" aria-label="Pora dnia">
                      {MOMENTS.map(([l, mh]) => <button key={l} className="chip" aria-pressed={momentOn(mh)}
                        onClick={() => pickMoment(mh)}>{l}</button>)}
                    </div>}
                {error && <p className="err">{error} <button className="linkbtn" onClick={() => setServerOpen(true)}>Ustaw serwer</button></p>}
                <DiscoverList events={simpleView ? upcoming : visible} hour={simpleView ? now : hour} day={date} distanceOf={distanceOf}
                  onOpen={ev => openEvents([ev])} onHover={setHoverId} />
              </div>
            )}

            {view === 'event' && picked && (
              <div className="side__scroll">
                <button className="side__back" onClick={backToBrowse}><Icon name="back" size={18} /> {searching ? `Wróć do wyników: „${query}”` : 'Wróć do listy'}</button>
                {picked.map(ev => <EventCard key={ev.id} ev={ev} distanceKm={distanceOf(ev)} onAddToPlan={() => addToPlan(ev)} onFocus={() => ev.geo && focusOn(ev.geo.lat, ev.geo.lng)} />)}
              </div>
            )}

            {view === 'plan' && planPanel}
          </aside>
        )}
        <button className="side__toggle" onClick={() => setSideOpen(v => !v)} aria-label={sideOpen ? 'Zwiń panel' : 'Rozwiń panel'}>
          <Icon name={sideOpen ? 'left' : 'right'} size={18} />
        </button>

        {!simpleView && (
          <div className="mapchips" role="group" aria-label="Filtry">
            {!sideOpen && (
              <div className="mapsearch">
                <Icon name="search" size={18} />
                <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Szukaj w Gdańsku" aria-label="Szukaj wydarzeń" />
              </div>
            )}
            {filterChips}
          </div>
        )}

        {pick && <div className="pickbar" role="status">Kliknij na mapie: {pick === 'start' ? 'punkt, z którego ruszasz' : 'miejsce wydarzenia'} <button className="chip" onClick={() => setPick(null)}>Anuluj</button></div>}

        <div className={`fabs fabs--desk${simpleView ? ' fabs--low' : ''}`}>
          {mascot}
          <button className="fab fab--menu" onClick={() => setMenuOpen(true)} aria-label="Menu"><Icon name="menu" size={26} /></button>
        </div>
        {!simpleView && <div className="deskbar">{rainToast}<WindyBar mode={barMode} onMode={changeBarMode} dayOffset={dayOffset} hour={hour} now={now} onChange={setDayHour} weathers={weathers} hourCounts={hourCounts} dayCounts={dayCounts} /></div>}
        {modals}
      </div>
    )
  }

  // ======================================== TELEFON: PROSTY WIDOK ========================================
  if (simpleView) {
    return (
      <div className="app app--big app--simple">
        <header className="top">
          <div className="greet">
            <Gull size={44} />
            <div className="greet__txt"><small>{hello} · Mewa, Gdańsk</small><h1>Co dziś robimy?</h1></div>
            <button className="switch" role="switch" aria-checked={simpleView} onClick={() => setSimpleView(false)}>
              <span className="tr" aria-hidden />Prosty widok
            </button>
          </div>
        </header>
        <main className="simplelist" aria-label="Prosty widok">
          <p className="simplelist__day">{dayLine}</p>
          <button className="pill blue wide talkbtn" onClick={talk}>Porozmawiaj z Mewą</button>
          <button className="pill wide pill--line" onClick={() => { setSimpleView(false); openPlan() }}>Ułóż mi dzień</button>
          <div className="chips chips--wrap simple__chips">
            <button className="chip" aria-pressed={isToday} onClick={() => setDayOffset(0)}>Dziś</button>
            <button className="chip" aria-pressed={!isToday} onClick={() => setDayOffset(1)}>Jutro</button>
            <button className="chip" aria-pressed={onlyFree} onClick={() => setOnlyFree(v => !v)}>Tylko bezpłatne</button>
          </div>
          {error && <p className="err">{error} <button className="linkbtn" onClick={() => setServerOpen(true)}>Ustaw serwer</button></p>}
          {picked
            ? <>{picked.map(ev => <EventCard key={ev.id} ev={ev} distanceKm={distanceOf(ev)} onAddToPlan={() => { setSimpleView(false); addToPlan(ev) }} />)}<button className="pill wide pill--line" onClick={() => setPicked(null)}>Wróć do listy</button></>
            : <DiscoverList events={upcoming} hour={now} day={date} distanceOf={distanceOf} onOpen={ev => setPicked([ev])} onHover={() => {}} />}
        </main>
        <div className="mascot-float">{mascot}</div>
        {modals}
      </div>
    )
  }

  // ======================================== TELEFON ========================================
  const mode = planOpen ? 'plan' : picked ? 'event' : searching || searchFocus ? 'search' : 'browse'
  const sheetPad = snap === 'peek' ? PEEK_H : Math.round(window.innerHeight * 0.5) - BAR_H
  const single = mode === 'event' && picked?.length === 1 ? picked[0] : null
  const sheetHeader = single?.image_url ? (
    <EventHero ev={single} onClose={backToBrowse} />
  ) : mode === 'event' && picked ? (
    <div className="gs-head">
      <div className="gs-head__txt"><h2>{single ? single.title : `${picked.length} wydarzenia w tym miejscu`}</h2>
        {!single && <small>{picked[0].venue_name ?? picked[0].address ?? ''}</small>}</div>
      <button className="iconbtn" onClick={backToBrowse} aria-label="Zamknij"><Icon name="close" size={20} /></button>
    </div>
  ) : mode === 'search' ? (
    <div className="gs-head">
      <div className="gs-head__txt"><h2>{searching ? 'Wyniki' : 'Czego szukasz?'}</h2><small>{searching ? 'od najlepiej dopasowanych' : 'wydarzenia, miejsca, pory dnia'}</small></div>
      <button className="iconbtn" onClick={clearSearch} aria-label="Zamknij wyszukiwanie"><Icon name="close" size={20} /></button>
    </div>
  ) : mode === 'plan' ? (
    <div className="gs-head">
      <div className="gs-head__txt"><h2>{plan ? 'Twój plan dnia' : 'Ułóż mi dzień'}</h2><small>{plan ? `start: ${plan.start_label}` : 'skąd ruszasz, ile masz czasu i pieniędzy'}</small></div>
      <button className="iconbtn" onClick={backToBrowse} aria-label="Zamknij"><Icon name="close" size={20} /></button>
    </div>
  ) : (
    <>
      <div className="gs-head gs-head--browse">
        <div className="gs-head__txt"><h2>{dayTitle}</h2></div>
        <span className="wxchip" title={hello}>{curW?.temperature_c != null ? `${Math.round(curW.temperature_c)}°` : '–'} <small>{rainNow ? 'deszcz' : 'bez deszczu'}</small></span>
      </div>
      <div className="moments" role="group" aria-label="Pora dnia">
        {MOMENTS.map(([l, mh]) => <button key={l} className="chip" aria-pressed={momentOn(mh)}
          onClick={() => pickMoment(mh)}>{l}</button>)}
      </div>
    </>
  )
  const fabBottom = `calc(${BAR_H}px + var(--safe-bar) + ${snap === 'peek' ? PEEK_H : sheetPad}px + 12px)`

  return (
    <div className={`app mob mob--${snap}`}>
      <MapView events={searching ? hitsOnMap : visible} hour={hour} day={date} plan={planOpen ? plan : null} onPick={openEvents}
        pickMode={pick !== null} onMapClick={onMapClick} focus={focus} startPoint={planOpen ? start : null}
        padding={{ top: 120, bottom: BAR_H + sheetPad + 10, left: 0, right: 0 }} highlight={hoverId} />

      <header className="gtop">
        <div className="gsearch">
          <Gull size={30} />
          <input value={query} onChange={e => { setQuery(e.target.value); setPicked(null); setPlanOpen(false) }} placeholder="Szukaj w Gdańsku" aria-label="Szukaj wydarzeń"
            enterKeyHint="search" onFocus={() => { setSearchFocus(true); setPicked(null); setPlanOpen(false); setSnap('full') }}
            onKeyDown={e => { searchKeys(e); if (e.key === 'Enter') setSnap('half') }} />
          {(query || searchFocus) && <button className="iconbtn iconbtn--flat" onClick={clearSearch} aria-label="Wyczyść"><Icon name="close" size={18} /></button>}
          <button className="iconbtn iconbtn--flat" onClick={talk} aria-label="Zapytaj Mewę głosem"><Icon name="mic" size={22} /></button>
          <button className="gsearch__me" onClick={openAccount} aria-label="Konto">{viewer?.name ? <b>{viewer.name[0].toUpperCase()}</b> : viewer?.student ? '🎓' : <Icon name="user" size={20} />}</button>
        </div>
        <div className="gchips" role="group" aria-label="Plan i filtry">
          <button className="chip chip--plan" onClick={openPlan}><Icon name="spark" size={16} /> Ułóż mi dzień</button>
          {filterChips}
        </div>
      </header>

      {pick && <div className="pickbar" role="status">Dotknij mapy: {pick === 'start' ? 'punkt, z którego ruszasz' : 'miejsce wydarzenia'} <button className="chip" onClick={() => setPick(null)}>Anuluj</button></div>}

      <div className="fabs" style={{ bottom: fabBottom }}>
        {mascot}
        <button className="fab" onClick={locateMe} aria-label="Blisko mnie"><Icon name="locate" size={22} /></button>
        <button className="fab fab--menu" onClick={() => setMenuOpen(true)} aria-label="Menu"><Icon name="menu" size={24} /></button>
      </div>
      <div className="mobtoast" style={{ bottom: fabBottom }}>{rainToast}</div>

      <BottomSheet className={single?.image_url ? 'gsheet--cover' : ''} snap={snap} setSnap={setSnap} bottom={BAR_H} peek={PEEK_H} topReserve={110} header={sheetHeader}
        label={mode === 'event' ? 'Wydarzenie' : mode === 'plan' ? 'Plan dnia' : mode === 'search' ? 'Wyniki wyszukiwania' : 'Odkrywaj'}>
        {mode === 'search' && searchPanel}
        {mode === 'browse' && (
          <>
            {error && <p className="err">{error} <button className="linkbtn" onClick={() => setServerOpen(true)}>Ustaw serwer</button></p>}
            <DiscoverList events={visible} hour={hour} day={date} distanceOf={distanceOf} onOpen={ev => openEvents([ev])} onHover={setHoverId} />
          </>
        )}
        {mode === 'event' && picked && <div className="evlist">
          {picked.map(ev => <EventCard key={ev.id} ev={ev} distanceKm={distanceOf(ev)} onAddToPlan={() => addToPlan(ev)}
            hero={!single} title={!single || !!single.image_url} />)}
        </div>}
        {mode === 'plan' && planPanel}
      </BottomSheet>

      <div className="mobbar"><WindyBar mode={barMode} onMode={changeBarMode} dayOffset={dayOffset} hour={hour} now={now} onChange={setDayHour} weathers={weathers} hourCounts={hourCounts} dayCounts={dayCounts} /></div>
      {modals}
    </div>
  )
}

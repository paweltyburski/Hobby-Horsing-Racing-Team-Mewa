import { useEffect, useRef, useState } from 'react'
import { eventScore, placeholderImages } from './rank'
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import type { Ev, Plan } from './types'
import { hhmm, timeState, type TimeState } from './time'
import { API } from './api'
import workerAsset from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'

// Worker MapLibre podajemy jawnie: domyślnie MapLibre szuka go obok swojego modułu, czego nie ma
// w paczce produkcyjnej ani w aplikacji Capacitora (adres capacitor:// zamiast https://).
let workerReady: Promise<void> | null = null
function ensureWorker(): Promise<void> {
  workerReady ??= Promise.resolve().then(() => {
    maplibregl.setWorkerUrl(new URL(workerAsset, window.location.href).href)
  })
  return workerReady
}

// Gdańsk: start i granice przesuwania mapy (zakres projektu: wyłącznie Gdańsk)
const CENTER: [number, number] = [18.625, 54.372]
const BOUNDS: [[number, number], [number, number]] = [[18.38, 54.24], [18.99, 54.48]]

// Paleta Headspace: ciepły krem, łagodna woda i zieleń, białe drogi; punkty miejsc ukryte
const PAL = { bg: '#f4ede7', land: '#f1e9e2', water: '#cfe5f6', park: '#e4ead3', building: '#ebe3db', road: '#ffffff', casing: '#e2ded9', rail: '#d0d0d0', label: '#63605d', halo: '#f9f4f2' }

function recolor(m: maplibregl.Map) {
  const set = (id: string, prop: string, v: unknown) => { try { (m.setPaintProperty as (l: string, p: string, v: unknown) => void).call(m, id, prop, v) } catch { /* */ } }
  const hide = (id: string) => { try { m.setLayoutProperty(id, 'visibility', 'none') } catch { /* */ } }
  for (const l of m.getStyle().layers) {
    const id = l.id
    if (l.type === 'background') set(id, 'background-color', PAL.bg)
    else if (l.type === 'fill') {
      if (/water/.test(id)) set(id, 'fill-color', PAL.water)
      else if (/park|wood|grass|forest|landcover|green|cemetery/.test(id)) set(id, 'fill-color', PAL.park)
      else if (/building/.test(id)) set(id, 'fill-color', PAL.building)
      else set(id, 'fill-color', PAL.land)
    } else if (l.type === 'fill-extrusion') set(id, 'fill-extrusion-color', PAL.building)
    else if (l.type === 'line') {
      if (/water|river/.test(id)) set(id, 'line-color', PAL.water)
      else if (/boundary|admin/.test(id)) hide(id)
      else if (/rail|transit/.test(id)) set(id, 'line-color', PAL.rail)
      else if (/casing/.test(id)) set(id, 'line-color', PAL.casing)
      else set(id, 'line-color', PAL.road)
    } else if (l.type === 'symbol') {
      if (/poi|housenumber|aeroway|airport|transport|station|shield/.test(id)) hide(id)
      else { set(id, 'text-color', PAL.label); set(id, 'text-halo-color', PAL.halo) }
    }
  }
  simplify(m)
}

/**
 * Mapa prosta jak w Uberze (wariant 1 z makiety 13): tylko główne arterie z nazwami najważniejszych, woda, zieleń
 * i nazwy dzielnic. Bez uliczek osiedlowych, torów, budynków, ścieżek, granic, lotniska i nazw drobnych kwartałów.
 */
function simplify(m: maplibregl.Map) {
  const has = (id: string) => !!m.getLayer(id)
  const hide = (id: string) => { if (has(id)) m.setLayoutProperty(id, 'visibility', 'none') }
  const set = (id: string, prop: string, v: unknown) => { try { if (has(id)) (m.setPaintProperty as (l: string, p: string, v: unknown) => void).call(m, id, prop, v) } catch { /* */ } }
  const only = (id: string, classes: string[]) => {
    if (!has(id)) return
    m.setFilter(id, ['all', m.getFilter(id) ?? true, ['match', ['get', 'class'], classes, true, false]] as maplibregl.FilterSpecification)
  }
  for (const l of m.getStyle().layers) {
    if (/rail|aeroway|boundary|shield|airport|label_country|label_state|road_pier|road_area_pier|highway_path|highway-name-path|landuse_residential|^building$/.test(l.id)) hide(l.id)
  }
  hide('highway_minor'); hide('highway-name-minor')
  for (const id of ['highway_major_casing', 'highway_major_inner', 'highway_major_subtle']) only(id, ['primary', 'trunk', 'secondary'])
  only('highway-name-major', ['primary', 'trunk'])
  if (has('highway-name-major')) m.setLayerZoomRange('highway-name-major', 13.5, 24)
  // arterie wyraźne na każdym przybliżeniu
  set('highway_major_inner', 'line-width', ['interpolate', ['exponential', 1.4], ['zoom'], 10, 1.2, 13, 3, 16, 9, 18, 16])
  set('highway_major_casing', 'line-width', ['interpolate', ['exponential', 1.4], ['zoom'], 10, 2.2, 13, 4.6, 16, 11.5, 18, 19])
  set('highway_major_casing', 'line-color', '#e0d6cc')
  if (has('highway_major_inner')) m.setLayerZoomRange('highway_major_inner', 9, 24)
  if (has('highway_major_casing')) m.setLayerZoomRange('highway_major_casing', 9, 24)
  // nazwy: tylko dzielnice
  if (has('label_other')) { m.setFilter('label_other', ['==', ['get', 'class'], 'suburb']); set('label_other', 'text-color', '#7a756f') }
}

type Group = { key: string; lat: number; lng: number; events: Ev[]; score?: number }

function groupByPlace(events: Ev[]): Group[] {
  const m = new Map<string, Group>()
  for (const ev of events) {
    if (!ev.geo) continue
    const key = `${ev.geo.lat.toFixed(4)},${ev.geo.lng.toFixed(4)}`
    const g = m.get(key) ?? { key, lat: ev.geo.lat, lng: ev.geo.lng, events: [] }
    g.events.push(ev)
    m.set(key, g)
  }
  return [...m.values()]
}

const RANK: Record<TimeState, number> = { now: 0, soon: 1, unknown: 2, off: 3 }

function esc(s: string) {
  return s.replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!))
}

/** Pinezka powstaje raz na miejsce; przy zmianie godziny tylko ją aktualizujemy (nowe elementy i obrazki migały). */
function createPin(onClick: (el: HTMLElement) => void): HTMLElement {
  const el = document.createElement('button')
  el.className = 'pin'
  el.innerHTML = `<span class="pin__thumb"></span><span class="pin__time"></span><span class="pin__badge" hidden></span><span class="pin__more" hidden></span>`
  el.addEventListener('click', e => { e.stopPropagation(); onClick(el) })
  return el
}

function updatePin(el: HTMLElement, g: Group, hour: number, day: string, planNo: number | null): Ev[] {
  const sorted = [...g.events].sort((a, b) => RANK[timeState(a, hour, day)] - RANK[timeState(b, hour, day)])
  const best = planNo ? 'now' : timeState(sorted[0], hour, day)
  for (const st of ['now', 'soon', 'off', 'unknown'] as TimeState[]) el.classList.toggle(`pin--${st}`, st === best)
  el.classList.toggle('pin--plan', !!planNo)
  el.classList.toggle('pin--org', sorted.some(e => e.added_by === 'organizator'))
  const label = `${sorted[0].title}${g.events.length > 1 ? ` i ${g.events.length - 1} więcej` : ''}`
  if (el.getAttribute('aria-label') !== label) el.setAttribute('aria-label', label)
  // obrazek podmieniamy tylko, gdy zmienia się jego adres
  const img = sorted.find(e => e.image_url)?.image_url ?? ''
  const thumb = el.querySelector<HTMLElement>('.pin__thumb')!
  if (thumb.dataset.img !== img || !thumb.firstChild) {
    thumb.dataset.img = img
    thumb.innerHTML = img ? `<img src="${esc(img)}" alt="" referrerpolicy="no-referrer"/>` : '<span class="pin__noimg">🎫</span>'
  }
  const time = el.querySelector<HTMLElement>('.pin__time')!
  const t = hhmm(sorted[0].start) ?? 'cały dzień'
  if (time.textContent !== t) time.textContent = t
  const badge = el.querySelector<HTMLElement>('.pin__badge')!
  const n = planNo ? String(planNo) : g.events.length > 1 ? String(g.events.length) : ''
  badge.hidden = !n
  badge.className = `pin__badge ${planNo ? 'pin__no' : 'pin__count'}`
  if (badge.textContent !== n) badge.textContent = n
  return sorted
}

type Props = {
  events: Ev[]
  hour: number
  day: string
  plan: Plan | null
  onPick: (evs: Ev[]) => void
  pickMode: boolean
  onMapClick: (lat: number, lng: number) => void
  focus: { lat: number; lng: number; t: number } | null
  startPoint: { lat: number; lng: number } | null
  /** Desktop: miejsce zajęte przez kolumnę i oś czasu (środek mapy przesuwa się jak w Google Maps). */
  padding?: { top: number; bottom: number; left: number; right: number }
  /** Desktop: przyciski powiększania. */
  controls?: boolean
  /** Id wydarzenia podświetlonego z listy. */
  highlight?: string | null
}

export default function MapView({ events, hour, day, plan, onPick, pickMode, onMapClick, focus, startPoint, padding, controls, highlight }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const map = useRef<maplibregl.Map | null>(null)
  // pinezki według miejsca: przy zmianie godziny te same elementy, tylko zaktualizowane
  const pins = useRef<Map<string, { marker: maplibregl.Marker; el: HTMLElement; g: Group; sorted: Ev[] }>>(new Map())
  const onPickRef = useRef(onPick)
  onPickRef.current = onPick
  const startMarker = useRef<maplibregl.Marker | null>(null)
  const [ready, setReady] = useState(false)
  const markerEls = useRef<Map<string, HTMLElement>>(new Map())
  // pinezki z wynikiem rankingu: przy każdym ruchu mapy pokazujemy tylko te, które się mieszczą
  const placed = useRef<{ g: Group; marker: maplibregl.Marker; el: HTMLElement; score: number }[]>([])
  const declutterOn = useRef(true)
  const hlRef = useRef<string | null>(null)
  const navCtl = useRef<maplibregl.NavigationControl | null>(null)
  const padRef = useRef(padding)
  useEffect(() => { padRef.current = padding; layout.current() })
  const clickRef = useRef(onMapClick)
  const pickRef = useRef(pickMode)
  useEffect(() => { clickRef.current = onMapClick; pickRef.current = pickMode })

  /**
   * Czytelność przy każdym przybliżeniu (jak punkty w Google Maps): od najwyżej ocenionych, pinezka trafia na ekran tylko,
   * gdy nie nachodzi na już pokazane. Pozostałe dopisujemy do najbliższej pokazanej jako „+N” (dotknięcie przybliża).
   */
  const layout = useRef(() => {})
  layout.current = () => {
    const m = map.current
    if (!m) return
    const W = m.getContainer().clientWidth, H = m.getContainer().clientHeight
    const BW = 74, BH = 84, GAP = 6
    const shown: { x: number; y: number; el: HTMLElement; hidden: number; g: Group }[] = []
    const order = [...placed.current].sort((a, b) =>
      (b.g.events.some(e => e.id === hlRef.current) ? 1e6 : b.score) - (a.g.events.some(e => e.id === hlRef.current) ? 1e6 : a.score))
    const hiddenOnes: { x: number; y: number; n: number }[] = []
    for (const p of order) {
      const pt = m.project([p.g.lng, p.g.lat])
      const onScreen = pt.x > -BW && pt.x < W + BW && pt.y > -20 && pt.y < H + BH
      // widoczna część mapy: bez miejsca pod wyszukiwarką, kartą i paskiem czasu (padding z App)
      const pd = padRef.current ?? { top: 0, bottom: 0, left: 0, right: 0 }
      const inView = pt.x > pd.left - 20 && pt.x < W - pd.right + 20 && pt.y > pd.top + BH * 0.75 && pt.y < H - pd.bottom + BH * 0.6
      if (declutterOn.current && onScreen && !inView) { p.el.classList.add('pin--hidden'); continue }
      const clash = declutterOn.current && shown.some(s => Math.abs(s.x - pt.x) < BW + GAP && Math.abs(s.y - pt.y) < BH + GAP)
      if (!inView || !clash) {
        p.el.classList.remove('pin--hidden')
        if (inView) shown.push({ x: pt.x, y: pt.y, el: p.el, hidden: 0, g: p.g })
      } else {
        p.el.classList.add('pin--hidden')
        hiddenOnes.push({ x: pt.x, y: pt.y, n: p.g.events.length })
      }
    }
    for (const h of hiddenOnes) {
      let best: (typeof shown)[number] | null = null, bd = Infinity
      for (const s of shown) { const d = (s.x - h.x) ** 2 + (s.y - h.y) ** 2; if (d < bd) { bd = d; best = s } }
      if (best) best.hidden += h.n
    }
    for (const s of shown) {
      const more = s.el.querySelector<HTMLElement>('.pin__more')
      if (!more) continue
      more.hidden = s.hidden === 0
      more.textContent = s.hidden ? `+${s.hidden}` : ''
      more.title = s.hidden ? `${s.hidden} więcej w pobliżu: przybliż` : ''
    }
  }

  useEffect(() => {
    let cancelled = false
    ensureWorker().then(() => {
    if (cancelled || !box.current || map.current) return
    const m = new maplibregl.Map({
      container: box.current,
      style: 'https://tiles.openfreemap.org/styles/positron',
      center: CENTER,
      zoom: 11.6,
      minZoom: 10.5,
      maxBounds: BOUNDS,
      attributionControl: { compact: true },
    })
    // atrybucja zwinięta do ikony „i” (pełna treść po kliknięciu)
    m.once('load', () => document.querySelector('.maplibregl-ctrl-attrib')?.classList.remove('maplibregl-compact-show'))
    m.on('click', e => { if (pickRef.current) clickRef.current(e.lngLat.lat, e.lngLat.lng) })
    m.on('load', async () => {
      recolor(m)
      m.addSource('route', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'route', type: 'line', source: 'route', layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#f47d31', 'line-width': 4, 'line-dasharray': [1.5, 1.5], 'line-opacity': 0.95 } })
      try {
        const lm = await fetch(`${API}/landmarks`).then(r => r.json())
        m.addSource('landmarks', { type: 'geojson', data: lm })
        m.addLayer({
          id: 'landmarks', type: 'symbol', source: 'landmarks', minzoom: 11.5,
          layout: { 'text-field': ['concat', ['get', 'icon'], ' ', ['get', 'name']], 'text-size': 12, 'text-font': ['Noto Sans Regular'] },
          paint: { 'text-color': '#44423f', 'text-halo-color': '#f9f4f2', 'text-halo-width': 1.6 },
        })
      } catch { /* bez punktów orientacyjnych mapa i tak działa */ }
    })
    let raf = 0
    m.on('move', () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(() => layout.current()) })
    m.on('resize', () => layout.current())
    map.current = m
    setReady(true)
    })
    return () => { cancelled = true; map.current?.remove(); map.current = null }
  }, [])

  // pinezki wydarzeń (w trybie planu: tylko punkty planu, ponumerowane)
  useEffect(() => {
    const m = map.current
    if (!m) return
    const planEvents = plan ? plan.items.filter(i => i.kind === 'event' && i.event).map(i => i.event!) : null
    const shown = planEvents ?? events
    markerEls.current = new Map()
    placed.current = []
    declutterOn.current = !planEvents // w planie widać wszystkie punkty
    const placeholders = placeholderImages(shown)
    const groups = groupByPlace(shown)
    const keep = new Set(groups.map(g => g.key))
    for (const [key, p] of pins.current) if (!keep.has(key)) { p.marker.remove(); pins.current.delete(key) }
    for (const g of groups) {
      const no = planEvents ? Math.min(...g.events.map(e => planEvents.findIndex(p => p.id === e.id) + 1).filter(n => n > 0)) : null
      let p = pins.current.get(g.key)
      if (!p) {
        const el = createPin(target => { const cur = [...pins.current.values()].find(x => x.el === target); if (cur) onPickRef.current(cur.sorted) })
        const marker = new maplibregl.Marker({ element: el, anchor: 'bottom' }).setLngLat([g.lng, g.lat]).addTo(m)
        el.querySelector('.pin__more')?.addEventListener('click', e => {
          e.stopPropagation()
          m.easeTo({ center: [g.lng, g.lat], zoom: Math.min(17, m.getZoom() + 1.5), duration: 450 })
        })
        p = { marker, el, g, sorted: [] }
        pins.current.set(g.key, p)
      }
      p.g = g
      p.sorted = updatePin(p.el, g, hour, day, no)
      g.events.forEach(e => markerEls.current.set(e.id, p.el))
      // grupa w jednym miejscu: wynik najlepszego wydarzenia + trochę za każde kolejne
      const score = Math.max(...g.events.map(e => eventScore(e, hour, day, placeholders))) + 3 * (g.events.length - 1)
      p.el.style.zIndex = String(Math.round(score))
      placed.current.push({ g, marker: p.marker, el: p.el, score })
    }
    layout.current()
  }, [events, hour, day, plan, ready])

  /**
   * Cała trasa planu w widocznej części mapy (nad kartą, pod wyszukiwarką). Odstęp od krawędzi przycinamy, gdy karta
   * zasłania prawie cały ekran: inaczej MapLibre uznaje, że trasa się nie mieści, i nie rusza widoku.
   */
  const routePts = useRef<[number, number][]>([])
  const fitRoute = useRef((_duration: number) => {})
  fitRoute.current = (duration: number) => {
    const m = map.current, pts = routePts.current
    if (!m || !pts.length) return
    const b = pts.reduce((acc, p) => acc.extend(p), new maplibregl.LngLatBounds(pts[0], pts[0]))
    const pd = padRef.current ?? { top: 0, bottom: 0, left: 0, right: 0 }
    const W = m.getContainer().clientWidth, H = m.getContainer().clientHeight
    const room = (size: number, a: number, b2: number) => { const free = size - a - b2; return free >= 160 ? 40 : Math.max(0, (free - 80) / 2) }
    const ex = room(W, pd.left, pd.right), ey = room(H, pd.top, pd.bottom)
    // u góry więcej miejsca: pinezka stoi nad swoim punktem
    const fit = { top: pd.top + ey + 44, bottom: pd.bottom + ey, left: pd.left + ex, right: pd.right + ex }
    if (W < 768) fit.right += 56 // telefon: po prawej kolumna przycisków (maskotka, lokalizacja, menu)
    // widoczny pas za niski nawet bez odstępu: zmniejszamy kartę w rachunku proporcjonalnie, żeby trasa była nad nią
    const over = fit.top + fit.bottom - (H - 80)
    if (over > 0) { const k = (H - 80) / (fit.top + fit.bottom); fit.top *= k; fit.bottom *= k }
    m.setPadding({ top: 0, bottom: 0, left: 0, right: 0 })
    m.fitBounds(b, { padding: fit, maxZoom: 14, duration })
  }

  // trasa planu
  useEffect(() => {
    const m = map.current
    if (!m) return
    const apply = () => {
      const src = m.getSource('route') as maplibregl.GeoJSONSource | undefined
      if (!src) return
      const pts: [number, number][] = []
      if (plan && startPoint) pts.push([startPoint.lng, startPoint.lat])
      plan?.items.forEach(i => { if (i.kind === 'event' && i.lat != null && i.lng != null) pts.push([i.lng, i.lat]) })
      src.setData({ type: 'FeatureCollection', features: pts.length > 1 ? [{ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: pts } }] : [] })
      routePts.current = plan ? pts : []
      const H = m.getContainer().clientHeight, pd = padRef.current ?? { top: 0, bottom: 0, left: 0, right: 0 }
      if (H - pd.top - pd.bottom >= 300) fitRoute.current(800) // inaczej dopasuje efekt paddingu, gdy karta zjedzie
    }
    if (m.getSource('route')) apply()
    else m.once('idle', apply)
  }, [plan, startPoint, ready])

  // punkt startu
  useEffect(() => {
    const m = map.current
    if (!m) return
    startMarker.current?.remove()
    startMarker.current = null
    if (startPoint) {
      const el = document.createElement('div')
      el.className = 'startpin'
      el.textContent = '⌂'
      el.setAttribute('aria-label', 'Punkt startu')
      startMarker.current = new maplibregl.Marker({ element: el }).setLngLat([startPoint.lng, startPoint.lat]).addTo(m)
    }
  }, [startPoint, ready])

  useEffect(() => {
    if (focus && map.current) map.current.flyTo({ center: [focus.lng, focus.lat], zoom: 14.5, duration: 900 })
  }, [focus])

  // desktop: przesunięcie środka mapy pod kolumnę i oś czasu
  useEffect(() => {
    const m = map.current
    if (!m) return
    // z planem: karta zmieniła wysokość, więc dopasowujemy całą trasę na nowo (zwykłe przesunięcie przerwałoby dopasowanie)
    // przy wysoko podciągniętej karcie pas mapy jest za niski na całą trasę: wtedy zostawiamy widok, jak był
    if (routePts.current.length) {
      const H = m.getContainer().clientHeight, pd = padding ?? { top: 0, bottom: 0, left: 0, right: 0 }
      if (H - pd.top - pd.bottom >= 300) fitRoute.current(500)
      return
    }
    m.easeTo({ padding: padding ?? { top: 0, bottom: 0, left: 0, right: 0 }, duration: 300 })
  }, [padding?.left, padding?.top, padding?.bottom, padding?.right, ready])

  // desktop: przyciski powiększania
  useEffect(() => {
    const m = map.current
    if (!m) return
    if (controls && !navCtl.current) {
      navCtl.current = new maplibregl.NavigationControl({ showCompass: false })
      m.addControl(navCtl.current, 'top-right')
    } else if (!controls && navCtl.current) {
      m.removeControl(navCtl.current)
      navCtl.current = null
    }
  }, [controls, ready])

  // podświetlenie pinezki wydarzenia wskazanego w liście
  useEffect(() => {
    markerEls.current.forEach(el => el.classList.remove('pin--hl'))
    if (highlight) markerEls.current.get(highlight)?.classList.add('pin--hl')
    hlRef.current = highlight ?? null
    layout.current()
  }, [highlight, events, plan])

  return <div ref={box} className={pickMode ? 'map map--pick' : 'map'} />
}

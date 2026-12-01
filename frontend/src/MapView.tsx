import { useEffect, useRef, useState } from 'react'
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import type { Ev, Plan } from './types'
import { timeState, type TimeState } from './time'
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

// Paleta w duchu map z Instagrama i Snapchata: ciemny morski ląd, granatowa woda
const PAINT: Record<string, Record<string, string | number>> = {
  background: { 'background-color': '#1c3d40' },
  water: { 'fill-color': '#1a2d63' },
  waterway: { 'line-color': '#25407e' },
  landuse_residential: { 'fill-color': '#21474a', 'fill-opacity': 0.6 },
  landcover_wood: { 'fill-color': '#1f5245', 'fill-opacity': 0.7 },
  landuse_park: { 'fill-color': '#1f5245', 'fill-opacity': 0.8 },
  building: { 'fill-color': '#26514f', 'fill-opacity': 0.55 },
  highway_minor: { 'line-color': '#2f5a5f' },
  highway_major_inner: { 'line-color': '#3c6a70' },
  highway_major_casing: { 'line-color': '#2a4f53' },
  highway_major_subtle: { 'line-color': '#3c6a70' },
  highway_motorway_inner: { 'line-color': '#4a7a80' },
  highway_motorway_casing: { 'line-color': '#2a4f53' },
  highway_motorway_subtle: { 'line-color': '#4a7a80' },
  highway_path: { 'line-color': '#2a5055' },
}

type Group = { key: string; lat: number; lng: number; events: Ev[] }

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

function markerEl(g: Group, hour: number, day: string, onPick: (evs: Ev[]) => void, planNo: number | null): HTMLElement {
  const sorted = [...g.events].sort((a, b) => RANK[timeState(a, hour, day)] - RANK[timeState(b, hour, day)])
  const best = planNo ? 'now' : timeState(sorted[0], hour, day)
  const el = document.createElement('button')
  const org = sorted.some(e => e.added_by === 'organizator')
  el.className = `pin pin--${best}${planNo ? ' pin--plan' : ''}${org ? ' pin--org' : ''}`
  el.setAttribute('aria-label', `${sorted[0].title}${g.events.length > 1 ? ` i ${g.events.length - 1} więcej` : ''}`)
  const img = sorted.find(e => e.image_url)?.image_url
  el.innerHTML = `
    <span class="pin__thumb">${img ? `<img src="${esc(img)}" alt="" loading="lazy" referrerpolicy="no-referrer"/>` : '<span class="pin__noimg">🎫</span>'}</span>
    ${planNo ? `<span class="pin__no">${planNo}</span>` : g.events.length > 1 ? `<span class="pin__count">${g.events.length}</span>` : ''}
    ${best === 'soon' ? '<span class="pin__soon">wkrótce</span>' : ''}
  `
  el.addEventListener('click', e => { e.stopPropagation(); onPick(sorted) })
  return el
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
}

export default function MapView({ events, hour, day, plan, onPick, pickMode, onMapClick, focus, startPoint }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const map = useRef<maplibregl.Map | null>(null)
  const markers = useRef<maplibregl.Marker[]>([])
  const startMarker = useRef<maplibregl.Marker | null>(null)
  const [ready, setReady] = useState(false)
  const clickRef = useRef(onMapClick)
  const pickRef = useRef(pickMode)
  useEffect(() => { clickRef.current = onMapClick; pickRef.current = pickMode })

  useEffect(() => {
    let cancelled = false
    ensureWorker().then(() => {
    if (cancelled || !box.current || map.current) return
    const m = new maplibregl.Map({
      container: box.current,
      style: 'https://tiles.openfreemap.org/styles/dark',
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
      for (const [layer, props] of Object.entries(PAINT)) {
        if (!m.getLayer(layer)) continue
        for (const [k, v] of Object.entries(props)) {
          try { (m.setPaintProperty as (l: string, p: string, v: unknown) => void).call(m, layer, k, v) } catch { /* inny typ warstwy */ }
        }
      }
      m.addSource('route', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'route', type: 'line', source: 'route', layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#ffd23f', 'line-width': 4, 'line-dasharray': [1.5, 1.5], 'line-opacity': 0.9 } })
      try {
        const lm = await fetch(`${API}/landmarks`).then(r => r.json())
        m.addSource('landmarks', { type: 'geojson', data: lm })
        m.addLayer({
          id: 'landmarks', type: 'symbol', source: 'landmarks', minzoom: 11.5,
          layout: { 'text-field': ['concat', ['get', 'icon'], ' ', ['get', 'name']], 'text-size': 12, 'text-font': ['Noto Sans Regular'] },
          paint: { 'text-color': '#c9d6d6', 'text-halo-color': '#10282a', 'text-halo-width': 1.4 },
        })
      } catch { /* bez punktów orientacyjnych mapa i tak działa */ }
    })
    map.current = m
    setReady(true)
    })
    return () => { cancelled = true; map.current?.remove(); map.current = null }
  }, [])

  // pinezki wydarzeń (w trybie planu: tylko punkty planu, ponumerowane)
  useEffect(() => {
    const m = map.current
    if (!m) return
    markers.current.forEach(x => x.remove())
    const planEvents = plan ? plan.items.filter(i => i.kind === 'event' && i.event).map(i => i.event!) : null
    const shown = planEvents ?? events
    markers.current = groupByPlace(shown).map(g => {
      const no = planEvents ? Math.min(...g.events.map(e => planEvents.findIndex(p => p.id === e.id) + 1).filter(n => n > 0)) : null
      return new maplibregl.Marker({ element: markerEl(g, hour, day, onPick, no), anchor: 'bottom' })
        .setLngLat([g.lng, g.lat]).addTo(m)
    })
  }, [events, hour, day, onPick, plan, ready])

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
      if (plan && pts.length) {
        const b = pts.reduce((acc, p) => acc.extend(p), new maplibregl.LngLatBounds(pts[0], pts[0]))
        m.fitBounds(b, { padding: { top: 140, bottom: 380, left: 50, right: 50 }, maxZoom: 14, duration: 800 })
      }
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
      el.textContent = '🏠'
      el.setAttribute('aria-label', 'Punkt startu')
      startMarker.current = new maplibregl.Marker({ element: el }).setLngLat([startPoint.lng, startPoint.lat]).addTo(m)
    }
  }, [startPoint, ready])

  useEffect(() => {
    if (focus && map.current) map.current.flyTo({ center: [focus.lng, focus.lat], zoom: 14.5, duration: 900 })
  }, [focus])

  return <div ref={box} className={pickMode ? 'map map--pick' : 'map'} />
}

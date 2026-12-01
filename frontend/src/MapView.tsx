import { useEffect, useRef } from 'react'
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import type { Ev } from './types'
import { timeState, type TimeState } from './time'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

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

type Group = { key: string; lat: number; lon: number; events: Ev[] }

function groupByPlace(events: Ev[]): Group[] {
  const m = new Map<string, Group>()
  for (const ev of events) {
    if (ev.lat == null || ev.lon == null) continue
    const key = `${ev.lat.toFixed(4)},${ev.lon.toFixed(4)}`
    const g = m.get(key) ?? { key, lat: ev.lat, lon: ev.lon, events: [] }
    g.events.push(ev)
    m.set(key, g)
  }
  return [...m.values()]
}

const RANK: Record<TimeState, number> = { now: 0, soon: 1, unknown: 2, off: 3 }

function markerEl(g: Group, hour: number, onPick: (evs: Ev[]) => void): HTMLElement {
  const sorted = [...g.events].sort((a, b) => RANK[timeState(a, hour)] - RANK[timeState(b, hour)])
  const best = timeState(sorted[0], hour)
  const el = document.createElement('button')
  el.className = `pin pin--${best}`
  el.setAttribute('aria-label', `${sorted[0].title}${g.events.length > 1 ? ` i ${g.events.length - 1} więcej` : ''}`)
  const img = sorted.find(e => e.image)?.image
  el.innerHTML = `
    <span class="pin__thumb">${img ? `<img src="${img}" alt="" loading="lazy" referrerpolicy="no-referrer"/>` : '<span class="pin__noimg">🎫</span>'}</span>
    ${g.events.length > 1 ? `<span class="pin__count">${g.events.length}</span>` : ''}
    ${best === 'soon' ? '<span class="pin__soon">wkrótce</span>' : ''}
  `
  el.addEventListener('click', e => { e.stopPropagation(); onPick(sorted) })
  return el
}

export default function MapView({ events, hour, onPick }: { events: Ev[]; hour: number; onPick: (evs: Ev[]) => void }) {
  const box = useRef<HTMLDivElement>(null)
  const map = useRef<maplibregl.Map | null>(null)
  const markers = useRef<maplibregl.Marker[]>([])

  useEffect(() => {
    if (!box.current || map.current) return
    const m = new maplibregl.Map({
      container: box.current,
      style: 'https://tiles.openfreemap.org/styles/dark',
      center: CENTER,
      zoom: 11.6,
      minZoom: 10.5,
      maxBounds: BOUNDS,
      attributionControl: { compact: true },
    })
    m.on('load', async () => {
      for (const [layer, props] of Object.entries(PAINT)) {
        if (!m.getLayer(layer)) continue
        for (const [k, v] of Object.entries(props)) {
          try { (m.setPaintProperty as (l: string, p: string, v: unknown) => void).call(m, layer, k, v) } catch { /* inny typ warstwy */ }
        }
      }
      // Rozpoznawalne miejsca: jedyne punkty miejsc na mapie
      try {
        const lm = await fetch(`${API}/landmarks`).then(r => r.json())
        m.addSource('landmarks', { type: 'geojson', data: lm })
        m.addLayer({
          id: 'landmarks',
          type: 'symbol',
          source: 'landmarks',
          minzoom: 11.5,
          layout: {
            'text-field': ['concat', ['get', 'icon'], ' ', ['get', 'name']],
            'text-size': 12,
            'text-offset': [0, 0],
            'text-font': ['Noto Sans Regular'],
            'text-allow-overlap': false,
          },
          paint: { 'text-color': '#c9d6d6', 'text-halo-color': '#10282a', 'text-halo-width': 1.4 },
        })
      } catch { /* bez punktów orientacyjnych mapa i tak działa */ }
    })
    map.current = m
    return () => { m.remove(); map.current = null }
  }, [])

  useEffect(() => {
    const m = map.current
    if (!m) return
    markers.current.forEach(x => x.remove())
    markers.current = groupByPlace(events).map(g =>
      new maplibregl.Marker({ element: markerEl(g, hour, onPick), anchor: 'bottom' })
        .setLngLat([g.lon, g.lat])
        .addTo(m),
    )
  }, [events, hour, onPick])

  return <div ref={box} className="map" />
}

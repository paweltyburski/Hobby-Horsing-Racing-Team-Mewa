import { useEffect, useRef, useState } from 'react'
import type { Weather } from './types'
import { fmtHour, todayIso } from './time'
import Icon from './Icon'

const H0 = 6
const SPAN = 18 // 6:00 do 24:00
export const HOUR_DAYS = 2 // tryb godzin: dziś i jutro
export const WEEK_DAYS = 7 // tryb dni: tydzień

export type BarMode = 'hours' | 'days'

function dayName(offset: number, short = false) {
  const d = new Date(todayIso(offset) + 'T12:00:00')
  const name = d.toLocaleDateString('pl-PL', { weekday: short ? 'short' : 'long' }).replace('.', '')
  return `${name.charAt(0).toUpperCase()}${name.slice(1)} ${d.getDate()}`
}

/** Pogoda dnia w skrócie: najwyższa temperatura i czy pada w ciągu dnia (8 do 22). */
function daySummary(w: Weather | null | undefined) {
  if (!w) return { max: null as number | null, rain: false, sim: false }
  const hs = w.hours.filter(h => h.hour >= 8 && h.hour <= 22)
  const temps = hs.map(h => h.temperature_c).filter((t): t is number => t != null)
  return { max: temps.length ? Math.round(Math.max(...temps)) : null, rain: hs.some(h => h.rain), sim: hs.some(h => h.simulated) }
}

/**
 * Pasek czasu jak w Windy, w dwóch trybach:
 * zegar = godziny dziś i jutro, kalendarz = 7 dni. Nad torem słupki: ile wydarzeń w danej godzinie albo dniu.
 */
export default function WindyBar({ mode, onMode, dayOffset, hour, now, onChange, weathers, hourCounts, dayCounts }: {
  mode: BarMode; onMode: (m: BarMode) => void
  dayOffset: number; hour: number; now: number
  onChange: (dayOffset: number, hour: number) => void
  weathers: (Weather | null)[]
  hourCounts: number[] // HOUR_DAYS * SPAN wartości, od 6:00 dziś
  dayCounts: (number | null)[] // WEEK_DAYS wartości
}) {
  const [playing, setPlaying] = useState(false)
  const days = mode === 'hours' ? HOUR_DAYS : WEEK_DAYS
  const max = mode === 'hours' ? HOUR_DAYS * SPAN - 0.25 : WEEK_DAYS - 1
  const v = mode === 'hours' ? Math.min(dayOffset, HOUR_DAYS - 1) * SPAN + Math.min(Math.max(hour, H0), H0 + SPAN - 0.25) - H0 : dayOffset
  const vRef = useRef(v)
  vRef.current = v

  const set = (val: number) => {
    const c = Math.min(Math.max(val, 0), max)
    if (mode === 'days') { onChange(Math.round(c), hour); return }
    const d = Math.min(HOUR_DAYS - 1, Math.floor(c / SPAN))
    onChange(d, H0 + (c - d * SPAN))
  }

  useEffect(() => { setPlaying(false) }, [mode])
  useEffect(() => {
    if (!playing) return
    const step = mode === 'hours' ? 0.25 : 1
    const t = window.setInterval(() => {
      if (vRef.current >= max) { setPlaying(false); return }
      set(vRef.current + step)
    }, mode === 'hours' ? 350 : 900)
    return () => window.clearInterval(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, mode])

  // pozycja dymka zgodna z (niewidocznym) uchwytem suwaka szerokości 84 px
  const frac = v / max
  const cells = mode === 'hours'
    ? Array.from({ length: HOUR_DAYS * SPAN }, (_, i) => {
      const d = Math.floor(i / SPAN), h = H0 + (i % SPAN)
      const w = weathers[d]?.hours.find(x => x.hour === h)
      return { i, rain: !!w?.rain, sim: !!w?.simulated, n: hourCounts[i] ?? 0, on: d === dayOffset }
    })
    : Array.from({ length: WEEK_DAYS }, (_, d) => {
      const s = daySummary(weathers[d])
      return { i: d, rain: s.rain, sim: s.sim, n: dayCounts[d] ?? 0, on: d === dayOffset }
    })
  const top = Math.max(1, ...cells.map(c => c.n))

  let bubble: string
  if (mode === 'hours') {
    const w = weathers[dayOffset]?.hours.find(h => h.hour === Math.floor(hour))
    bubble = `${fmtHour(hour)}${w?.temperature_c != null ? ` · ${Math.round(w.temperature_c)}°` : ''}${w?.rain ? ' 🌧' : ''}`
  } else {
    const s = daySummary(weathers[dayOffset])
    const n = dayCounts[dayOffset]
    bubble = `${dayOffset === 0 ? 'Dziś' : dayOffset === 1 ? 'Jutro' : dayName(dayOffset, true)}${n != null ? ` · ${n}` : ''}${s.max != null ? ` · ${s.max}°` : ''}${s.rain ? ' 🌧' : ''}`
  }

  return (
    <div className={`windy windy--${mode}`} role="group" aria-label="Oś czasu">
      <button className="windy__play" onClick={() => setPlaying(p => !p)} aria-label={playing ? 'Zatrzymaj' : mode === 'hours' ? 'Odtwórz dzień' : 'Odtwórz tydzień'}>
        {playing ? '❚❚' : '▶'}
      </button>
      <div className="windy__track">
        <div className="windy__days">
          {mode === 'hours'
            ? Array.from({ length: days }, (_, d) => (
              <button key={d} className={d === dayOffset ? 'is-on' : ''} onClick={() => onChange(d, d === 0 ? Math.max(H0, now) : 12)}>
                {d === 0 ? 'Dziś' : 'Jutro'} <span>{dayName(d)}</span>
              </button>
            ))
            : Array.from({ length: days }, (_, d) => (
              <button key={d} className={`windy__day${d === dayOffset ? ' is-on' : ''}`} onClick={() => onChange(d, hour)}>
                {d === 0 ? 'Dziś' : dayName(d, true).split(' ')[0]}
              </button>
            ))}
        </div>
        <div className="windy__dens" aria-hidden>
          {cells.map(c => <i key={c.i} className={c.on ? 'on' : ''} style={{ height: `${c.n ? 2 + Math.round((c.n / top) * 9) : 0}px` }} />)}
        </div>
        <div className="windy__rail" aria-hidden>
          {cells.map(c => <i key={c.i} className={`${c.rain ? 'rain' : ''}${c.sim ? ' sim' : ''}`} />)}
          {mode === 'hours' && now >= H0 && now < H0 + SPAN && <b className="windy__now" style={{ left: `${((now - H0) / (HOUR_DAYS * SPAN)) * 100}%` }} />}
          {mode === 'hours' && <b className="windy__split" style={{ left: '50%' }} />}
        </div>
        <input className="windy__range" type="range" min={0} max={max} step={mode === 'hours' ? 0.25 : 1} value={v}
          onChange={e => { setPlaying(false); set(Number(e.target.value)) }}
          aria-label={mode === 'hours' ? 'Dzień i godzina' : 'Dzień tygodnia'}
          aria-valuetext={mode === 'hours' ? `${dayOffset === 0 ? 'dziś' : 'jutro'} ${fmtHour(hour)}` : dayName(dayOffset)} />
        <div className="windy__bubble" style={{ left: mode === 'hours' ? `calc(42px + (100% - 84px) * ${frac})` : `clamp(46px, ${((dayOffset + 0.5) / WEEK_DAYS) * 100}%, calc(100% - 46px))` }}>{bubble}</div>
      </div>
      <div className="windy__mode" role="radiogroup" aria-label="Skala osi czasu">
        <button role="radio" aria-checked={mode === 'hours'} className={mode === 'hours' ? 'is-on' : ''} onClick={() => onMode('hours')} aria-label="Godziny: dziś i jutro" title="Godziny (dziś i jutro)">
          <Icon name="clock" size={18} />
        </button>
        <button role="radio" aria-checked={mode === 'days'} className={mode === 'days' ? 'is-on' : ''} onClick={() => onMode('days')} aria-label="Dni: cały dzień, 7 dni" title="Dni (cały dzień, 7 dni)">
          <Icon name="calendar" size={18} />
        </button>
      </div>
    </div>
  )
}

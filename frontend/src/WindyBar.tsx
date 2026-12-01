import { useEffect, useRef, useState } from 'react'
import type { Weather } from './types'
import { fmtHour, todayIso } from './time'

const H0 = 6
const SPAN = 18 // 6:00 do 24:00
const DAYS = 2 // dziś i jutro (tyle dni ma sens przy danych z portali)

function dayLabel(offset: number) {
  const d = new Date(todayIso(offset) + 'T12:00:00')
  const name = d.toLocaleDateString('pl-PL', { weekday: 'long' })
  return `${name.charAt(0).toUpperCase()}${name.slice(1)} ${d.getDate()}`
}

/**
 * Pasek czasu jak w Windy: przycisk odtwarzania, dni obok siebie, jeden suwak przez oba dni,
 * dymek z godziną nad suwakiem i deszcz zaznaczony na torze.
 */
export default function WindyBar({ dayOffset, hour, now, onChange, weathers }: {
  dayOffset: number; hour: number; now: number
  onChange: (dayOffset: number, hour: number) => void
  weathers: (Weather | null)[]
}) {
  const [playing, setPlaying] = useState(false)
  const v = dayOffset * SPAN + Math.min(Math.max(hour, H0), H0 + SPAN - 0.25) - H0
  const vRef = useRef(v)
  vRef.current = v

  const set = (val: number) => {
    const c = Math.min(Math.max(val, 0), DAYS * SPAN - 0.25)
    const d = Math.min(DAYS - 1, Math.floor(c / SPAN))
    onChange(d, H0 + (c - d * SPAN))
  }

  useEffect(() => {
    if (!playing) return
    const t = window.setInterval(() => {
      if (vRef.current >= DAYS * SPAN - 0.25) { setPlaying(false); return }
      set(vRef.current + 0.25)
    }, 350)
    return () => window.clearInterval(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing])

  const pct = (x: number) => (x / (DAYS * SPAN)) * 100
  const curW = weathers[dayOffset]?.hours.find(h => h.hour === Math.floor(hour))
  const cells = Array.from({ length: DAYS * SPAN }, (_, i) => {
    const d = Math.floor(i / SPAN), h = H0 + (i % SPAN)
    const w = weathers[d]?.hours.find(x => x.hour === h)
    return { i, rain: !!w?.rain, sim: !!w?.simulated }
  })

  return (
    <div className="windy" role="group" aria-label="Oś czasu">
      <button className="windy__play" onClick={() => setPlaying(p => !p)} aria-label={playing ? 'Zatrzymaj' : 'Odtwórz dzień'}>
        {playing ? '❚❚' : '▶'}
      </button>
      <div className="windy__track">
        <div className="windy__days">
          {Array.from({ length: DAYS }, (_, d) => (
            <button key={d} className={d === dayOffset ? 'is-on' : ''} onClick={() => onChange(d, d === 0 ? Math.max(H0, now) : 12)}>
              {d === 0 ? 'Dziś' : 'Jutro'} <span>{dayLabel(d)}</span>
            </button>
          ))}
        </div>
        <div className="windy__rail" aria-hidden>
          {cells.map(c => <i key={c.i} className={`${c.rain ? 'rain' : ''}${c.sim ? ' sim' : ''}`} />)}
          {now >= H0 && now < H0 + SPAN && <b className="windy__now" style={{ left: `${pct(now - H0)}%` }} />}
          <b className="windy__split" style={{ left: '50%' }} />
        </div>
        <input className="windy__range" type="range" min={0} max={DAYS * SPAN - 0.25} step={0.25} value={v}
          onChange={e => { setPlaying(false); set(Number(e.target.value)) }}
          aria-label="Dzień i godzina" aria-valuetext={`${dayOffset === 0 ? 'dziś' : 'jutro'} ${fmtHour(hour)}`} />
        <div className="windy__bubble" style={{ left: `calc(42px + (100% - 84px) * ${pct(v) / 100})` }}>
          {fmtHour(hour)}{curW?.temperature_c != null ? ` · ${Math.round(curW.temperature_c)}°` : ''}{curW?.rain ? ' 🌧' : ''}
        </div>
      </div>
    </div>
  )
}

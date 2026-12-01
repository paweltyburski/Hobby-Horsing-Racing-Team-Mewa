import { useEffect, useState, type ReactNode } from 'react'
import type { Ev, Plan, Weather } from './types'
import { fmtHour, timeState } from './time'

const H_MIN = 6
const H_MAX = 24

function toH(hhmm: string) { const [h, m] = hhmm.split(':').map(Number); return h + m / 60 }

/**
 * Dolna szuflada (styl Headspace): duża godzina, pogoda, pas deszczu, gęstość wydarzeń,
 * suwak godzin jak w Windy, odtwarzanie dnia, karta „Pod dachem” przy deszczu i miejsce na główną akcję.
 */
export default function Timeline({ events, day, hour, setHour, isToday, now, weather, plan, onSimulateRain, indoorOn, onIndoor, mascot, children }: {
  events: Ev[]; day: string; hour: number; setHour: (h: number) => void; isToday: boolean; now: number
  weather: Weather | null; plan: Plan | null; onSimulateRain: () => void
  indoorOn: boolean; onIndoor: (on: boolean) => void; mascot?: ReactNode; children?: ReactNode
}) {
  const [playing, setPlaying] = useState(false)

  useEffect(() => {
    if (!playing) return
    const t = window.setInterval(() => setHour(-1), 450)
    return () => window.clearInterval(t)
  }, [playing, setHour])

  useEffect(() => { if (hour >= H_MAX - 0.25) setPlaying(false) }, [hour])

  const hours = Array.from({ length: H_MAX - H_MIN }, (_, i) => H_MIN + i)
  const counts = hours.map(h => events.filter(e => timeState(e, h + 0.5, day) === 'now').length)
  const maxC = Math.max(1, ...counts)
  const pct = (h: number) => ((h - H_MIN) / (H_MAX - H_MIN)) * 100
  const wxAt = (h: number) => weather?.hours.find(x => x.hour === h)
  const clamped = Math.min(Math.max(hour, H_MIN), H_MAX - 0.25)
  const cur = wxAt(Math.floor(clamped))
  const nowCount = events.filter(e => timeState(e, clamped, day) === 'now').length
  const temp = cur?.temperature_c != null ? `${Math.round(cur.temperature_c)}°C` : null

  return (
    <section className="dock" aria-label="Oś czasu i plan dnia">
      {mascot}
      <div className="grab" aria-hidden />
      <div className="hourrow">
        <div>
          <small>{isToday ? 'Dziś' : 'Jutro'} o godzinie · {nowCount} {nowCount === 1 ? 'wydarzenie trwa' : 'wydarzeń trwa'}</small>
          <div className="bighour">{fmtHour(clamped)}</div>
        </div>
        <div className="wx" aria-live="polite">
          {temp ?? 'pogoda: brak danych'}<br />
          <span>{cur?.rain ? (cur.simulated ? 'deszcz (symulacja)' : 'pada') : 'bez deszczu'}</span>
        </div>
      </div>

      <div className="cells" aria-hidden>
        {hours.map(h => {
          const w = wxAt(h)
          return <span key={h} className={`${w?.rain ? 'rain' : ''}${w?.simulated ? ' sim' : ''}${Math.floor(clamped) === h ? ' cur' : ''}`}>
            <i style={{ height: `${counts[h - H_MIN] ? 20 + (counts[h - H_MIN] / maxC) * 80 : 0}%` }} />
          </span>
        })}
      </div>

      {plan && (
        <div className="planstrip" aria-hidden>
          {plan.items.filter(i => i.kind === 'event').map((i, n) => {
            const s = toH(i.start)
            const e = i.end ? toH(i.end) : s + 1.5
            return <b key={n} style={{ left: `${pct(s)}%`, width: `${Math.max(2, pct(e) - pct(s))}%` }}>{n + 1}</b>
          })}
        </div>
      )}

      <div className="slider">
        {isToday && now >= H_MIN && now <= H_MAX && <span className="nowmark" style={{ left: `${pct(now)}%` }} aria-hidden />}
        <input className="range" type="range" min={H_MIN} max={H_MAX - 0.25} step={0.25} value={clamped}
          style={{ ['--p' as string]: `${pct(clamped)}%` }}
          onChange={e => { setPlaying(false); setHour(Number(e.target.value)) }}
          aria-label="Godzina" aria-valuetext={fmtHour(hour)} />
      </div>
      <div className="axis" aria-hidden>{hours.filter(h => h % 3 === 0).map(h => <span key={h} style={{ left: `${pct(h)}%` }}>{h}</span>)}</div>

      <div className="tlctl">
        <button className="iconbtn" onClick={() => setPlaying(p => !p)} aria-label={playing ? 'Zatrzymaj' : 'Odtwórz dzień'}>{playing ? '❚❚' : '▶'}</button>
        {isToday && <button className="chip" onClick={() => { setPlaying(false); setHour(now) }}>Teraz</button>}
        <button className="chip" aria-pressed={weather?.simulated_rain_from != null} onClick={onSimulateRain}
          title="Demo: symuluj deszcz od wybranej godziny">🌧 {weather?.simulated_rain_from != null ? 'Symulacja deszczu' : 'Co, jeśli pada?'}</button>
      </div>

      {cur?.rain && (
        <div className="rainbox" role="status">
          <span>O {Math.floor(clamped)}:00 {cur.simulated ? 'może padać (symulacja)' : 'pada'}. Pokazać miejsca pod dachem?</span>
          <button className="chip" aria-pressed={indoorOn} onClick={() => onIndoor(!indoorOn)}>{indoorOn ? '✓ Pod dachem' : 'Pod dachem'}</button>
        </div>
      )}

      {children}
    </section>
  )
}

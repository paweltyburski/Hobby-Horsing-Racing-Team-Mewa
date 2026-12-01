import { useEffect, useState } from 'react'
import type { Ev, Plan, Weather } from './types'
import { fmtHour, timeState } from './time'

const H_MIN = 6
const H_MAX = 24

function toH(hhmm: string) { const [h, m] = hhmm.split(':').map(Number); return h + m / 60 }

/** Oś czasu jak w Windy: suwak godzin, słupki gęstości wydarzeń, warstwa deszczu, plan dnia, odtwarzanie. */
export default function Timeline({ events, day, hour, setHour, isToday, now, weather, plan, onSimulateRain }: {
  events: Ev[]; day: string; hour: number; setHour: (h: number) => void; isToday: boolean; now: number
  weather: Weather | null; plan: Plan | null; onSimulateRain: () => void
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
  const rainAt = (h: number) => weather?.hours.find(x => x.hour === h)
  const clamped = Math.min(Math.max(hour, H_MIN), H_MAX - 0.25)
  const curW = rainAt(Math.floor(clamped))

  return (
    <div className="timeline" role="group" aria-label="Oś czasu">
      <button className="timeline__play" onClick={() => setPlaying(p => !p)} aria-label={playing ? 'Zatrzymaj' : 'Odtwórz dzień'}>
        {playing ? '❚❚' : '▶'}
      </button>
      <div className="timeline__track">
        <div className="timeline__rain" aria-hidden>
          {hours.map(h => {
            const w = rainAt(h)
            return <div key={h} className={`timeline__raincell${w?.rain ? ' is-rain' : ''}${w?.simulated ? ' is-sim' : ''}`} />
          })}
        </div>
        <div className="timeline__bars" aria-hidden>
          {hours.map((h, i) => (
            <div key={h} className="timeline__bar" style={{ height: `${6 + (counts[i] / maxC) * 28}px`, opacity: counts[i] ? 1 : 0.25 }} />
          ))}
        </div>
        {plan && (
          <div className="timeline__plan" aria-hidden>
            {plan.items.filter(i => i.kind === 'event').map((i, n) => {
              const s = toH(i.start)
              const e = i.end ? toH(i.end) : s + 1.5
              return <div key={n} className="timeline__planitem" style={{ left: `${pct(s)}%`, width: `${pct(e) - pct(s)}%` }}>{n + 1}</div>
            })}
          </div>
        )}
        {isToday && now >= H_MIN && now <= H_MAX && <div className="timeline__now" style={{ left: `${pct(now)}%` }} aria-hidden />}
        <input
          type="range" min={H_MIN} max={H_MAX - 0.25} step={0.25} value={clamped}
          onChange={e => { setPlaying(false); setHour(Number(e.target.value)) }}
          aria-label="Godzina" aria-valuetext={fmtHour(hour)}
        />
        <div className="timeline__labels" aria-hidden>
          {hours.filter(h => h % 3 === 0).map(h => <span key={h} style={{ left: `${pct(h)}%` }}>{h}</span>)}
        </div>
        <div className="timeline__bubble" style={{ left: `${pct(clamped)}%` }}>
          {fmtHour(hour)}{curW?.temperature_c != null && <span className="timeline__temp"> {Math.round(curW.temperature_c)}°</span>}{curW?.rain && ' 🌧'}
        </div>
      </div>
      <div className="timeline__side">
        {isToday && <button className="timeline__nowbtn" onClick={() => { setPlaying(false); setHour(now) }}>Teraz</button>}
        <button className={`timeline__rainbtn${weather?.simulated_rain_from != null ? ' is-on' : ''}`} onClick={onSimulateRain}
          title="Demo: symuluj deszcz od wybranej godziny" aria-pressed={weather?.simulated_rain_from != null}>
          🌧 {weather?.simulated_rain_from != null ? 'symulacja' : 'deszcz?'}
        </button>
      </div>
    </div>
  )
}

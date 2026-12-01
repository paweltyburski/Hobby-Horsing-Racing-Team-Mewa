import { useEffect, useRef, useState } from 'react'
import type { Ev } from './types'
import { fmtHour, timeState } from './time'

const H_MIN = 6
const H_MAX = 24

/** Oś czasu jak w Windy: suwak godzin, słupki gęstości wydarzeń, odtwarzanie dnia. */
export default function Timeline({ events, hour, setHour, isToday, now }: {
  events: Ev[]; hour: number; setHour: (h: number) => void; isToday: boolean; now: number
}) {
  const [playing, setPlaying] = useState(false)
  const timer = useRef<number | null>(null)

  useEffect(() => {
    if (!playing) return
    timer.current = window.setInterval(() => {
      setHour(-1) // sygnał: następny krok (obsługa w App)
    }, 450)
    return () => { if (timer.current) window.clearInterval(timer.current) }
  }, [playing, setHour])

  useEffect(() => { if (hour >= H_MAX - 0.25) setPlaying(false) }, [hour])

  const hours = Array.from({ length: H_MAX - H_MIN }, (_, i) => H_MIN + i)
  const counts = hours.map(h => events.filter(e => timeState(e, h + 0.5) === 'now').length)
  const maxC = Math.max(1, ...counts)
  const pct = (h: number) => ((h - H_MIN) / (H_MAX - H_MIN)) * 100

  return (
    <div className="timeline" role="group" aria-label="Oś czasu">
      <button className="timeline__play" onClick={() => setPlaying(p => !p)} aria-label={playing ? 'Zatrzymaj' : 'Odtwórz dzień'}>
        {playing ? '❚❚' : '▶'}
      </button>
      <div className="timeline__track">
        <div className="timeline__bars" aria-hidden>
          {hours.map((h, i) => (
            <div key={h} className="timeline__bar" style={{ height: `${8 + (counts[i] / maxC) * 30}px`, opacity: counts[i] ? 1 : 0.25 }} />
          ))}
        </div>
        {isToday && now >= H_MIN && now <= H_MAX && (
          <div className="timeline__now" style={{ left: `${pct(now)}%` }} aria-hidden />
        )}
        <input
          type="range" min={H_MIN} max={H_MAX - 0.25} step={0.25} value={Math.min(Math.max(hour, H_MIN), H_MAX - 0.25)}
          onChange={e => { setPlaying(false); setHour(Number(e.target.value)) }}
          aria-label="Godzina" aria-valuetext={fmtHour(hour)}
        />
        <div className="timeline__labels" aria-hidden>
          {hours.filter(h => h % 3 === 0).map(h => <span key={h} style={{ left: `${pct(h)}%` }}>{h}</span>)}
        </div>
        <div className="timeline__bubble" style={{ left: `${pct(Math.min(Math.max(hour, H_MIN), H_MAX - 0.25))}%` }}>{fmtHour(hour)}</div>
      </div>
      {isToday && (
        <button className="timeline__nowbtn" onClick={() => { setPlaying(false); setHour(now) }}>Teraz</button>
      )}
    </div>
  )
}

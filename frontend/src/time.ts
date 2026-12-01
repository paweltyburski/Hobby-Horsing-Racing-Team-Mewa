import type { Ev } from './types'

const TZ = 'Europe/Warsaw'

/** Dzisiejsza data w Gdańsku jako YYYY-MM-DD. */
export function todayIso(offsetDays = 0): string {
  const d = new Date(Date.now() + offsetDays * 86400000)
  return new Intl.DateTimeFormat('sv-SE', { timeZone: TZ }).format(d)
}

/** Bieżąca godzina w Gdańsku jako liczba (np. 15.5). */
export function nowHour(): number {
  const p = new Intl.DateTimeFormat('pl-PL', { timeZone: TZ, hour: '2-digit', minute: '2-digit', hour12: false })
    .formatToParts(new Date())
  const h = Number(p.find(x => x.type === 'hour')?.value ?? 0)
  const m = Number(p.find(x => x.type === 'minute')?.value ?? 0)
  return h + m / 60
}

/** Godzina z ISO (czas lokalny Gdańska zapisany w ISO z przesunięciem). */
export function hourOf(iso: string): number {
  const m = iso.match(/T(\d{2}):(\d{2})/)
  return m ? Number(m[1]) + Number(m[2]) / 60 : 0
}

export function hhmm(iso: string | null): string | null {
  const m = iso?.match(/T(\d{2}:\d{2})/)
  return m ? m[1] : null
}

export function fmtHour(h: number): string {
  const hh = Math.floor(h)
  const mm = Math.round((h - hh) * 60)
  return `${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`
}

/** Domyślny czas trwania, gdy źródło nie podaje końca: używany tylko do osi, nigdy nie pokazywany jako fakt. */
const DEFAULT_SPAN_H = 2

export type TimeState = 'now' | 'soon' | 'off' | 'unknown'

/** Czy wydarzenie trwa o godzinie h (albo zaczyna się w ciągu godziny). */
export function timeState(ev: Ev, h: number): TimeState {
  if (!ev.start) return 'unknown'
  const s = hourOf(ev.start)
  const e = ev.end ? hourOf(ev.end) : s + DEFAULT_SPAN_H
  if (h >= s && h < Math.max(e, s + 0.25)) return 'now'
  if (s > h && s - h <= 1) return 'soon'
  return 'off'
}

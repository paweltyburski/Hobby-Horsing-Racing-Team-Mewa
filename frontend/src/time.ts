import type { Ev } from './types'

const TZ = 'Europe/Warsaw'

/** Data w Gdańsku jako YYYY-MM-DD. */
export function todayIso(offsetDays = 0): string {
  const d = new Date(Date.now() + offsetDays * 86400000)
  return new Intl.DateTimeFormat('sv-SE', { timeZone: TZ }).format(d)
}

export function nowHour(): number {
  const p = new Intl.DateTimeFormat('pl-PL', { timeZone: TZ, hour: '2-digit', minute: '2-digit', hour12: false })
    .formatToParts(new Date())
  const h = Number(p.find(x => x.type === 'hour')?.value ?? 0)
  const m = Number(p.find(x => x.type === 'minute')?.value ?? 0)
  return h + m / 60
}

/** Godzina z ISO zapisanego w czasie Gdańska (data-service zwraca czas z przesunięciem +01:00). */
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

const DEFAULT_SPAN_H = 1.5 // tylko do osi, gdy źródło nie podaje końca

export type TimeState = 'now' | 'soon' | 'off' | 'unknown'

/** Czy wydarzenie trwa o godzinie h dnia `day`. Wielodniowe: godziny dnia jak w źródle. */
export function timeState(ev: Ev, h: number, day: string): TimeState {
  if (!ev.start) return 'unknown'
  const s = hourOf(ev.start)
  let e: number
  if (ev.end && ev.end.slice(0, 10) === ev.start.slice(0, 10)) e = hourOf(ev.end)
  else if (ev.end && ev.start_date !== day && hourOf(ev.end) > s) e = hourOf(ev.end)
  else if (ev.end && ev.start.slice(0, 10) === day && ev.end.slice(0, 10) > day) e = 24
  else e = s + DEFAULT_SPAN_H
  if (h >= s && h < Math.max(e, s + 0.25)) return 'now'
  if (s > h && s - h <= 1) return 'soon'
  return 'off'
}

export function weekday(day: string): string {
  return new Date(day + 'T12:00:00').toLocaleDateString('pl-PL', { weekday: 'long', day: 'numeric', month: 'long' })
}

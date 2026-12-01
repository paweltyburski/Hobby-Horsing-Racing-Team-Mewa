import type { District, EventList, Plan, PlanParams, Viewer, Weather } from './types'

const TOKEN_KEY = 'mewa.token'
const SERVER_KEY = 'mewa.server'

/** Adres backendu: zapisany w aplikacji (telefon w sieci Wi-Fi) albo z builda (VITE_API_URL). */
export const API: string = (localStorage.getItem(SERVER_KEY) || (import.meta.env.VITE_API_URL as string | undefined) || 'http://localhost:8000').replace(/\/$/, '')

export const server = {
  get url() { return API },
  /** Zapisuje nowy adres i przeładowuje aplikację. */
  set(url: string | null) {
    if (url) localStorage.setItem(SERVER_KEY, url.trim().replace(/\/$/, ''))
    else localStorage.removeItem(SERVER_KEY)
    window.location.reload()
  },
  async test(url: string): Promise<boolean> {
    try {
      const r = await fetch(`${url.trim().replace(/\/$/, '')}/health`, { signal: AbortSignal.timeout(4000) })
      return r.ok
    } catch { return false }
  },
}

export const auth = {
  get token() { return localStorage.getItem(TOKEN_KEY) },
  set(token: string | null) { token ? localStorage.setItem(TOKEN_KEY, token) : localStorage.removeItem(TOKEN_KEY) },
}

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json', ...(init.headers as Record<string, string>) }
  if (auth.token) headers.Authorization = `Bearer ${auth.token}`
  const r = await fetch(`${API}${path}`, { ...init, headers })
  if (!r.ok) {
    let msg = `${r.status}`
    try { const j = await r.json(); msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail) } catch { /* */ }
    throw new Error(msg)
  }
  return r.json() as Promise<T>
}

export const api = {
  events: (date: string) => req<EventList>(`/events?date=${date}&limit=500`),
  weather: (date: string, simulateRain: number | null) =>
    req<Weather>(`/weather?date=${date}${simulateRain != null ? `&simulate_rain=${simulateRain}` : ''}`),
  districts: () => req<District[]>('/districts'),
  plan: (p: PlanParams) => req<Plan>('/plan', { method: 'POST', body: JSON.stringify(p) }),
  change: (id: string, command: string) => req<Plan>(`/plan/${id}/change`, { method: 'POST', body: JSON.stringify({ command }) }),
  me: () => req<Viewer>('/auth/me'),
  declare: () => req<{ token: string; viewer: Viewer }>('/auth/declare', { method: 'POST', body: JSON.stringify({ student: true }) }),
  studentStart: (email: string) => req<{ sent: boolean; domain: string; demo_code: string | null }>('/auth/student/start', { method: 'POST', body: JSON.stringify({ email }) }),
  studentVerify: (email: string, code: string) => req<{ token: string; viewer: Viewer }>('/auth/student/verify', { method: 'POST', body: JSON.stringify({ email, code }) }),
  addOrganizerEvent: (body: unknown, key: string) =>
    req('/organizer/events', { method: 'POST', body: JSON.stringify(body), headers: { 'X-Organizer-Key': key } }),
}

import type { District, EventList, Filters, Plan, PlanParams, Preferences, ProfileOptions, ScheduleItem, Session, StudentInfo, User, Viewer, Weather } from './types'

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
  /** Token konta (e-mail i hasło) niesie `uid`; token studenta bez konta – nie. */
  get isAccount(): boolean {
    try {
      const body = (this.token ?? '').split('.')[0].replace(/-/g, '+').replace(/_/g, '/')
      return 'uid' in JSON.parse(atob(body + '='.repeat((4 - body.length % 4) % 4)))
    } catch { return false }
  },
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
  if (r.status === 204) return undefined as T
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
  // --- konto (docs/ACCOUNTS.md) ---
  register: (email: string, password: string, name: string) => req<Session>('/auth/register', { method: 'POST', body: JSON.stringify({ email, password, name }) }),
  login: (email: string, password: string) => req<Session>('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  forgotPassword: (email: string) => req<{ sent: boolean; message: string; demo_reset_token: string | null }>('/auth/password/forgot', { method: 'POST', body: JSON.stringify({ email }) }),
  resetPassword: (token: string, new_password: string) => req<Session>('/auth/password/reset', { method: 'POST', body: JSON.stringify({ token, new_password }) }),
  profileOptions: () => req<ProfileOptions>('/profile/options'),
  getMe: () => req<User>('/me'),
  patchMe: (body: { name?: string; phone_number?: string; preferences?: Preferences }) => req<User>('/me', { method: 'PATCH', body: JSON.stringify(body) }),
  putPreferences: (p: Preferences) => req<User>('/me/preferences', { method: 'PUT', body: JSON.stringify(p) }),
  filters: () => req<Filters>('/me/filters'),
  changePassword: (current_password: string, new_password: string) => req<Session>('/me/password', { method: 'PUT', body: JSON.stringify({ current_password, new_password }) }),
  setPin: (pin: string | null) => req<User>('/me/pin', { method: 'PUT', body: JSON.stringify({ pin }) }),
  deleteAccount: (password: string) => req<void>('/me', { method: 'DELETE', body: JSON.stringify({ password }) }),
  schedule: (date?: string) => req<ScheduleItem[]>(date ? `/me/schedule?date=${date}` : '/me/schedule'),
  myStudent: () => req<StudentInfo>('/me/student'),
  myStudentDeclare: () => req<StudentInfo>('/me/student/declare', { method: 'POST' }),
  myStudentStart: (email: string) => req<{ sent: boolean; domain: string; demo_code: string | null }>('/me/student/start', { method: 'POST', body: JSON.stringify({ email }) }),
  myStudentVerify: (email: string, code: string) => req<StudentInfo>('/me/student/verify', { method: 'POST', body: JSON.stringify({ email, code }) }),
  myStudentClear: () => req<StudentInfo>('/me/student', { method: 'DELETE' }),
  addOrganizerEvent: (body: unknown, key: string) =>
    req('/organizer/events', { method: 'POST', body: JSON.stringify(body), headers: { 'X-Organizer-Key': key } }),
}

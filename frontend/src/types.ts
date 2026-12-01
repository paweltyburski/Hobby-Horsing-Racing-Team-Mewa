// Kontrakt data-service (services/data-service/data_service/models/event.py). null = brak danych w źródle.

export type Geo = { lat: number; lng: number; origin: 'source' | 'derived' | 'venue' }
export type Price = { kind: 'free' | 'paid' | 'unknown'; min: number | null; max: number | null; raw: string | null }
export type Accessibility = {
  step_free: boolean | null
  elevator: boolean | null
  toilet_accessible: boolean | null
  induction_loop: boolean | null
  sign_language: boolean | null
  audio_description: boolean | null
  declared_accessible: boolean | null
  origin: 'source' | 'venue'
  raw: string | null
  source_url: string | null
}
export type SourceRef = { name: string; display_name: string; url: string; fetched_at: string }

export type Ev = {
  id: string
  title: string
  start_date: string
  end_date: string | null
  start: string | null
  end: string | null
  all_day: boolean
  venue_name: string | null
  address: string | null
  organizer: string | null
  geo: Geo | null
  district: string | null
  price: Price
  category: string
  category_origin: 'source' | 'derived'
  category_raw: string | null
  audience_raw: string | null
  indoor: { value: boolean | null; origin: string | null }
  accessibility: Accessibility | null
  description_short: string | null
  image_url: string | null
  added_by: 'portal' | 'organizator'
  visibility: 'public' | 'students' | 'students_verified'
  sources: SourceRef[]
  distance_km: number | null
}

export type EventList = { count: number; items: Ev[] }

export type WeatherHour = { hour: number; temperature_c: number | null; precipitation_mm: number | null; precipitation_probability: number | null; rain: boolean; simulated: boolean }
export type Weather = { date: string; source: string; source_url: string; sunset: string | null; hours: WeatherHour[]; simulated_rain_from: number | null }

export type PlanItem = {
  kind: 'travel' | 'event' | 'break'
  start: string
  end: string | null
  title: string
  detail: string | null
  event: Ev | null
  cost_pln: number | null
  cost_known: boolean
  assumed_end: boolean
  estimated: boolean
  rain_risk: boolean
  lat: number | null
  lng: number | null
  steps: { mode: string; line: string | null; from_name: string; to_name: string; depart: string; arrive: string }[]
}
export type PlanBItem = { instead_of: string; instead_of_title: string; alternative: Ev; reason: string }
export type PlanParams = {
  start?: { lat: number; lng: number; label?: string } | null
  district?: string | null
  date?: string | null
  from_time: string
  to_time: string
  budget_pln: number | null
  interests: string[]
  reduced_ticket: boolean
  max_distance_km?: number | null
  prefer_indoor?: boolean
  accessible_first?: boolean
  no_transfers?: boolean
  simulate_rain?: number | null
  include_ids?: string[]
}
export type Plan = {
  id: string
  params: PlanParams
  start_label: string
  items: PlanItem[]
  total_cost_pln: number
  unknown_cost_titles: string[]
  tickets: number
  ticket_price_pln: number
  ticket_source: string
  plan_b: PlanBItem[]
  rain_hours: number[]
  rain_simulated: boolean
  summary: string
  change_summary: string | null
  warnings: string[]
}
export type District = { name: string; lat: number; lng: number }
export type Viewer = { student: boolean; student_verified: boolean; email_domain: string | null; user_id?: string | null; name?: string | null }

// --- konto (docs/ACCOUNTS.md) ---
export type Preferences = {
  home_district?: string | null
  interests?: string[]
  free_only?: boolean
  max_price_pln?: number | null
  day_budget_pln?: number | null
  indoor_preferred?: boolean
  step_free?: boolean
  no_transfers?: boolean
  reduced_ticket?: boolean
  max_distance_km?: number | null
  time_from?: string | null
  time_to?: string | null
  language?: string
}
export type StudentStatus = 'none' | 'declared' | 'verified'
export type User = {
  user_id: string
  name: string
  email: string | null
  phone_number: string | null
  has_pin: boolean
  student_status: StudentStatus
  student_email_domain: string | null
  preferences: Preferences
  created_at: string | null
}
export type Session = { token: string; user: User; viewer: Viewer }
export type Option = { id: string; label: string }
export type ProfileOptions = { interests: Option[]; districts: string[]; languages: Option[]; student_statuses: Option[] }
export type Filters = {
  app: { only_free: boolean; only_indoor: boolean; only_accessible: boolean }
  events_query: Record<string, unknown>
  plan: {
    district: string | null; from_time: string | null; to_time: string | null; budget_pln: number | null
    interests: string[]; reduced_ticket: boolean; max_distance_km: number | null
    prefer_indoor: boolean; accessible_first: boolean; no_transfers: boolean
  }
  notes: string[]
}
export type StudentInfo = { status: StudentStatus; email_domain: string | null; can_verify: boolean; demo_mode: boolean }
export type ScheduleItem = {
  slot_id: string; event_id: string; title: string; start_time: string; end_time: string
  end_assumed: boolean; lat: number | null; lng: number | null; where: string | null; source_url: string
}

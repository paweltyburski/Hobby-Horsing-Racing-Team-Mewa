export type Ev = {
  id: string
  source: string
  source_name: string
  source_url: string
  added_by: 'portal' | 'organizator'
  title: string
  description: string | null
  image: string | null
  date: string
  start: string | null
  end: string | null
  venue: string | null
  address: string | null
  organizer: string | null
  lat: number | null
  lon: number | null
  price_pln: number | null
  price_text: string | null
  is_free: boolean | null
  category: string | null
  tags: string[]
  covered: boolean | null
  accessible_declared: boolean | null
  family: boolean | null
  visibility: string
  fetched_at: string
}

export type EventsResponse = { generated_at: string | null; count: number; events: Ev[] }

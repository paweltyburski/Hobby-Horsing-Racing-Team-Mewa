import type { Ev } from './types'
import { timeState } from './time'
import { fold } from './search'

/**
 * Ranking wydarzeń na mapę. Portale nie podają popularności, więc składamy ją z sygnałów, które mamy:
 * 1. czas: trwa teraz albo zaraz (na wybraną godzinę) jest ważniejsze niż później;
 * 2. w ilu portalach jest to samo wydarzenie (więcej = głośniejsze);
 * 3. znane miejsce (Filharmonia, Teatr Szekspirowski, Polsat Plus Arena, ECS...);
 * 4. jednorazowy koncert albo spektakl o konkretnej godzinie przed wystawą trwającą miesiącami;
 * 5. zdjęcie (pinezka z plakatem mówi więcej niż pusta); grafika powtarzana przez portal przy wielu wydarzeniach to zastępnik, nie plakat.
 */
const BIG_VENUES = ['filharmon', 'szekspir', 'polsat', 'arena', 'amber', 'stadion', 'europejskie centrum solidarnosci', 'ecs',
  'muzeum ii wojny', 'opera baltycka', 'teatr wybrzeze', 'teatr miniatura', 'b90', 'stocznia', 'dwor artusa', 'ratusz',
  'centrum sw. jana', 'nadbaltyckie centrum kultury', 'klub zak', 'zaulek', 'gdanski teatr', 'muzeum narodowe', 'hala olivia', 'olivia']

const CAT: Record<string, number> = { muzyka: 12, teatr: 12, taniec: 10, film: 8, spotkanie: 5, wyklad: 5, warsztaty: 4, literatura: 4, sport: 4, spacer: 4, wystawa: 0, inne: 0 }

export function eventScore(ev: Ev, hour: number, day: string, placeholderImgs?: Set<string>): number {
  let s = 0
  const st = timeState(ev, hour, day)
  s += st === 'now' ? 40 : st === 'soon' ? 32 : st === 'unknown' ? 8 : 0
  s += Math.min(2, ev.sources.length - 1) * 15
  const place = fold(`${ev.venue_name ?? ''} ${ev.address ?? ''} ${ev.organizer ?? ''}`)
  if (BIG_VENUES.some(v => place.includes(v))) s += 15
  s += CAT[ev.category] ?? 0
  if (ev.start && !ev.all_day) s += 6
  const days = ev.end_date ? (Date.parse(ev.end_date) - Date.parse(ev.start_date)) / 86400000 : 0
  if (days > 7) s -= 12
  else if (days > 1) s -= 4
  if (ev.image_url && !placeholderImgs?.has(ev.image_url)) s += 10
  if (ev.added_by === 'organizator') s += 4
  return s
}

/** Ten sam obrazek przy 3 i więcej wydarzeniach to grafika zastępcza portalu. */
export function placeholderImages(events: Ev[]): Set<string> {
  const n = new Map<string, number>()
  for (const e of events) if (e.image_url) n.set(e.image_url, (n.get(e.image_url) ?? 0) + 1)
  return new Set([...n].filter(([, c]) => c >= 3).map(([u]) => u))
}

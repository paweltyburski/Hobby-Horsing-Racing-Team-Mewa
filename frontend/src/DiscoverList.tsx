import type { Ev } from './types'
import { hhmm, timeState } from './time'
import { placeText, priceText } from './EventSheet'

/** Godziny na liście. Koniec przed początkiem (np. wystawa od 18:00 do 15:00 innego dnia) zamieniamy na datę końca. */
export function hoursText(ev: Ev): string {
  const s = hhmm(ev.start), e = hhmm(ev.end)
  if (!s) return ev.all_day ? 'cały dzień' : 'godzina: brak danych'
  if (e && e > s) return `${s}–${e}`
  if (ev.end_date && ev.end_date !== ev.start_date)
    return `${s} · do ${new Date(ev.end_date + 'T12:00:00').toLocaleDateString('pl-PL', { day: 'numeric', month: 'long' })}`
  return s
}


/** Lista wyników w kolumnie (desktop), w stylu wyników Google Maps: tekst po lewej, miniatura po prawej. */
export default function DiscoverList({ events, hour, day, distanceOf, onOpen, onHover }: {
  events: Ev[]; hour: number; day: string
  distanceOf: (e: Ev) => number | null
  onOpen: (e: Ev) => void
  onHover: (id: string | null) => void
}) {
  const order = { now: 0, soon: 1, unknown: 2, off: 3 } as const
  const sorted = [...events].sort((a, b) =>
    order[timeState(a, hour, day)] - order[timeState(b, hour, day)] || (a.start ?? '9').localeCompare(b.start ?? '9'))

  if (sorted.length === 0) {
    return <p className="results__empty">O tej porze nic nie pasuje do filtrów. Przesuń oś czasu albo wyłącz „O tej godzinie”.</p>
  }

  return (
    <ul className="results" aria-label="Wydarzenia">
      {sorted.map(ev => {
        const st = timeState(ev, hour, day)
        const d = distanceOf(ev)
        return (
          <li key={ev.id}>
            <button className="result" onClick={() => onOpen(ev)} onMouseEnter={() => onHover(ev.id)} onMouseLeave={() => onHover(null)}
              onFocus={() => onHover(ev.id)} onBlur={() => onHover(null)}>
              <div className="result__txt">
                <b className="result__title">{ev.title}</b>
                <span className="result__meta">
                  {st === 'now' && <em className="result__now">trwa teraz</em>}
                  {st === 'soon' && <em className="result__soon">wkrótce</em>}
                  {hoursText(ev)}
                  {d != null && <> · {d.toFixed(1)} km</>}
                </span>
                <span className="result__meta">{placeText(ev) ?? 'miejsce: brak danych'}{ev.district && !(placeText(ev) ?? '').includes(ev.district) ? ` · ${ev.district}` : ''}</span>
                <span className="result__tags">
                  <span className="result__price">Wstęp: {priceText(ev)}</span>
                  {ev.indoor.value === true && <span className="badge">pod dachem</span>}
                  {ev.accessibility && (ev.accessibility.step_free || ev.accessibility.induction_loop || ev.accessibility.declared_accessible) && <span className="badge">♿ info o dostępności</span>}
                  {ev.added_by === 'organizator' && <span className="badge badge--org">od organizatora</span>}
                </span>
              </div>
              <span className="result__img">
                {ev.image_url ? <img src={ev.image_url} alt="" loading="lazy" referrerPolicy="no-referrer" /> : <span aria-hidden>🎫</span>}
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}

import type { Accessibility, Ev } from './types'
import { hhmm, weekday } from './time'

export const NO_DATA = <span className="nodata">brak danych</span>

function when(ev: Ev) {
  const s = hhmm(ev.start)
  const e = hhmm(ev.end)
  const multi = ev.end_date && ev.end_date !== ev.start_date
  const day = multi ? `${weekday(ev.start_date)} – ${weekday(ev.end_date!)}` : weekday(ev.start_date)
  if (!s) return <>{day}, godzina: {NO_DATA}</>
  return <>{day}, {s}{e ? `–${e}` : ''}{!e && <> (koniec: {NO_DATA})</>}</>
}

export function priceText(ev: Ev) {
  const p = ev.price
  if (p.kind === 'free') return 'bezpłatny'
  if (p.min != null) return p.max && p.max !== p.min ? `${p.min}–${p.max} zł` : `${p.min} zł`
  if (p.kind === 'paid') return <>płatny, kwota: {NO_DATA}</>
  return NO_DATA
}

const ACC_LABELS: [keyof Accessibility, string][] = [
  ['step_free', 'bez barier / podjazd'],
  ['elevator', 'winda'],
  ['toilet_accessible', 'toaleta dostępna'],
  ['induction_loop', 'pętla indukcyjna'],
  ['sign_language', 'tłumaczenie PJM'],
  ['audio_description', 'audiodeskrypcja'],
  ['declared_accessible', 'dostępne dla osób z niepełnosprawnością (deklaracja)'],
]

function AccessBlock({ a }: { a: Accessibility | null }) {
  if (!a) return <>{NO_DATA}</>
  const yes = ACC_LABELS.filter(([k]) => a[k] === true).map(([, l]) => l)
  return (
    <>
      {yes.length ? yes.join(', ') : NO_DATA}
      {a.raw && <q className="quote">{a.raw}</q>}
      {a.source_url && <> <a href={a.source_url} target="_blank" rel="noreferrer">źródło ↗</a></>}
      {a.origin === 'venue' && <span className="hint"> (z deklaracji dostępności miejsca)</span>}
    </>
  )
}

/** Karta wydarzenia: wszystkie pola B3 + link do źródła. Pole bez danych w źródle = „brak danych”. */
export function EventCard({ ev, distanceKm, onFocus }: { ev: Ev; distanceKm?: number | null; onFocus?: () => void }) {
  const indoor = ev.indoor.value === true ? 'tak' : ev.indoor.value === false ? 'nie (plener)' : null
  return (
    <article className="card">
      {ev.image_url && <img className="card__img" src={ev.image_url} alt="" referrerPolicy="no-referrer" />}
      <div className="card__body">
        <div className="card__badges">
          {ev.added_by === 'organizator' && <span className="badge badge--org">dodane przez organizatora</span>}
          {ev.visibility !== 'public' && <span className="badge badge--vis">{ev.visibility === 'students' ? 'tylko dla studentów' : 'tylko dla zweryfikowanych studentów'}</span>}
        </div>
        <h2>{ev.title}</h2>
        <dl>
          <dt>Kiedy</dt><dd>{when(ev)}</dd>
          <dt>Gdzie</dt><dd>{[ev.venue_name, ev.address].filter(Boolean).join(', ') || NO_DATA}{ev.district && <span className="hint"> · {ev.district}</span>}</dd>
          <dt>Wstęp</dt><dd>{priceText(ev)}{ev.price.raw && <span className="hint"> („{ev.price.raw}”)</span>}</dd>
          <dt>Jak daleko</dt><dd>{distanceKm != null ? `${distanceKm.toFixed(1)} km od startu` : <span className="hint">ustaw start w „Ułóż mi dzień”</span>}</dd>
          <dt>Pod dachem</dt><dd>{indoor ?? NO_DATA}</dd>
          <dt>Dostępność</dt><dd><AccessBlock a={ev.accessibility} /></dd>
          {ev.organizer && <><dt>Organizator</dt><dd>{ev.organizer}</dd></>}
        </dl>
        {ev.description_short && <p className="card__desc">{ev.description_short}</p>}
        <div className="card__links">
          {ev.sources.map(s => (
            <a key={s.url} className="card__src" href={s.url} target="_blank" rel="noreferrer">Źródło: {s.display_name} ↗</a>
          ))}
          {onFocus && <button className="linkbtn" onClick={onFocus}>Pokaż na mapie</button>}
        </div>
      </div>
    </article>
  )
}

export default function EventSheet({ events, onClose, distanceOf }: { events: Ev[]; onClose: () => void; distanceOf: (e: Ev) => number | null }) {
  return (
    <div className="sheet" role="dialog" aria-label="Wydarzenia w tym miejscu">
      <button className="sheet__close" onClick={onClose} aria-label="Zamknij">✕</button>
      <div className="sheet__scroll">
        {events.map(ev => <EventCard key={ev.id} ev={ev} distanceKm={distanceOf(ev)} />)}
      </div>
    </div>
  )
}

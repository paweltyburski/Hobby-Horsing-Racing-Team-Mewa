import type { Ev } from './types'
import { hhmm } from './time'

const NO_DATA = <span className="nodata">brak danych</span>

function when(ev: Ev) {
  const s = hhmm(ev.start)
  const e = hhmm(ev.end)
  const day = new Date(ev.date + 'T12:00:00').toLocaleDateString('pl-PL', { weekday: 'long', day: 'numeric', month: 'long' })
  if (!s) return <>{day}, godzina: {NO_DATA}</>
  return <>{day}, {s}{e ? `–${e}` : ''}</>
}

function price(ev: Ev) {
  if (ev.is_free === true) return 'bezpłatny'
  if (ev.price_pln != null) return `${ev.price_pln} zł`
  if (ev.is_free === false) return <>płatny, kwota: {NO_DATA}</>
  return NO_DATA
}

/** Karta wydarzenia: wszystkie pola B3 + link do źródła. Pole bez danych w źródle = „brak danych”. */
export default function EventSheet({ events, onClose }: { events: Ev[]; onClose: () => void }) {
  return (
    <div className="sheet" role="dialog" aria-label="Wydarzenia w tym miejscu">
      <button className="sheet__close" onClick={onClose} aria-label="Zamknij">✕</button>
      <div className="sheet__scroll">
        {events.map(ev => (
          <article key={ev.id} className="card">
            {ev.image && <img className="card__img" src={ev.image} alt="" referrerPolicy="no-referrer" />}
            <div className="card__body">
              {ev.added_by === 'organizator' && <span className="badge badge--org">dodane przez organizatora</span>}
              <h2>{ev.title}</h2>
              <dl>
                <dt>Kiedy</dt><dd>{when(ev)}</dd>
                <dt>Gdzie</dt><dd>{ev.address ?? NO_DATA}</dd>
                <dt>Wstęp</dt><dd>{price(ev)}</dd>
                <dt>Organizator</dt><dd>{ev.organizer ?? NO_DATA}</dd>
                <dt>Jak daleko</dt><dd><span className="nodata">podaj, skąd ruszasz</span></dd>
              </dl>
              <div className="card__flags">
                {ev.covered && <span className="badge">zadaszenie (wg organizatora)</span>}
                {ev.accessible_declared && <span className="badge">dla osób z niepełnosprawnością (deklaracja organizatora)</span>}
                {ev.family && <span className="badge">rodzinne</span>}
              </div>
              <a className="card__src" href={ev.source_url} target="_blank" rel="noreferrer">
                Źródło: {ev.source_name} ↗
              </a>
            </div>
          </article>
        ))}
      </div>
    </div>
  )
}

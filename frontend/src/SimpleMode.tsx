import { useState } from 'react'
import type { Ev } from './types'
import { hhmm, hourOf } from './time'
import { priceText } from './EventSheet'

/** Tryb prosty: duży tekst, bez mapy, po trzy propozycje. Dla osób, którym mapa przeszkadza. */
export default function SimpleMode({ events, hour, onExit, onTalk }: { events: Ev[]; hour: number; onExit: () => void; onTalk: () => void }) {
  const [freeOnly, setFreeOnly] = useState(false)
  const [size, setSize] = useState(1)
  const [page, setPage] = useState(0)
  const list = events
    .filter(e => e.start && hourOf(e.start) >= hour - 0.25 && (!freeOnly || e.price.kind === 'free'))
    .sort((a, b) => hourOf(a.start!) - hourOf(b.start!))
  const shown = list.slice(page * 3, page * 3 + 3)

  return (
    <div className="simple" role="main" style={{ fontSize: `${[20, 24, 30][size]}px` }}>
      <header className="simple__head">
        <h1>Co dziś w Gdańsku?</h1>
        <div className="simple__sizes" role="group" aria-label="Wielkość tekstu">
          {['A', 'A+', 'A++'].map((l, i) => <button key={l} className={`simple__btn${size === i ? ' is-on' : ''}`} aria-pressed={size === i} onClick={() => setSize(i)}>{l}</button>)}
        </div>
        <button className="simple__btn" onClick={onExit}>Pokaż mapę</button>
      </header>
      <div className="simple__row">
        <button className={`simple__btn${freeOnly ? ' is-on' : ''}`} aria-pressed={freeOnly} onClick={() => { setFreeOnly(v => !v); setPage(0) }}>Tylko bezpłatne</button>
        <button className="simple__btn simple__btn--talk" onClick={onTalk}>Porozmawiaj z Mewą</button>
      </div>
      {shown.length === 0 && <p className="simple__empty">Na razie nic więcej dziś nie znalazłam.</p>}
      <ol className="simple__list">
        {shown.map(e => (
          <li key={e.id} className="simple__item">
            <p className="simple__time">{hhmm(e.start)}</p>
            <p className="simple__title">{e.title}</p>
            <p>📍 {[e.venue_name, e.address].filter(Boolean).join(', ') || 'miejsce: brak danych'}</p>
            <p>🎟 {priceText(e)}</p>
            {e.accessibility?.step_free && <p>♿ bez barier (wg źródła)</p>}
            <a className="simple__src" href={e.sources[0]?.url} target="_blank" rel="noreferrer">Szczegóły u źródła ↗</a>
          </li>
        ))}
      </ol>
      {list.length > 3 && (
        <div className="simple__row">
          <button className="simple__btn" disabled={page === 0} onClick={() => setPage(p => p - 1)}>← Wcześniejsze</button>
          <button className="simple__btn" disabled={(page + 1) * 3 >= list.length} onClick={() => setPage(p => p + 1)}>Kolejne →</button>
        </div>
      )}
    </div>
  )
}

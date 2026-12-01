import type { ReactNode } from 'react'
import type { Accessibility, Ev } from './types'
import { hhmm, weekday } from './time'

export const NO_DATA = <span className="nodata">brak danych</span>

/** Miejsce bez powtórzeń: gdy adres zawiera już nazwę miejsca, pokazujemy sam adres. */
export function placeText(ev: Ev): string | null {
  const v = ev.venue_name?.trim(), a = ev.address?.trim()
  if (v && a) {
    const fv = v.toLowerCase(), fa = a.toLowerCase()
    if (fa.includes(fv)) return a
    if (fv.includes(fa)) return v
    return `${v}, ${a}`
  }
  return v || a || null
}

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
      {a.raw && <q>{a.raw}</q>}
      {a.source_url && <> <a href={a.source_url} target="_blank" rel="noreferrer">źródło ↗</a></>}
      {a.origin === 'venue' && <span className="hint"> (z deklaracji dostępności miejsca)</span>}
    </>
  )
}

function Row({ icon, color, label, children }: { icon: string; color: string; label: string; children: ReactNode }) {
  return (
    <li className="rowc">
      <span className="dot" style={{ background: color }} aria-hidden>{icon}</span>
      <div><small>{label}</small><p>{children}</p></div>
    </li>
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
        <ul className="rows">
          <Row icon="🕒" color="#0061ef" label="Kiedy">{when(ev)}</Row>
          <Row icon="📍" color="#f47d31" label="Gdzie">{placeText(ev) ?? NO_DATA}{ev.district && <span className="hint"> · {ev.district}</span>}</Row>
          <Row icon="🎟" color="#3b197f" label="Wstęp">{priceText(ev)}{ev.price.raw && !(ev.price.kind === 'free' && /^\s*(wstęp\s*)?bezpłatn\w*\s*$/i.test(ev.price.raw)) && <q>{ev.price.raw}</q>}</Row>
          <Row icon="🚋" color="#00a4ff" label="Jak daleko">{distanceKm != null ? `${distanceKm.toFixed(1)} km od startu` : <span className="hint">ustaw start w „Ułóż mi dzień”</span>}</Row>
          <Row icon="☂" color="#8144a8" label="Pod dachem">{indoor ?? NO_DATA}</Row>
          <Row icon="♿" color="#2d2c2b" label="Dostępność"><AccessBlock a={ev.accessibility} /></Row>
          {ev.organizer && <Row icon="👥" color="#63605d" label="Organizator">{ev.organizer}</Row>}
        </ul>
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

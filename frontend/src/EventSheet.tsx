import type { Accessibility, Ev } from './types'
import { hhmm, nowHour, timeState, todayIso, weekday } from './time'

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

const MONTH = (d: string) => new Date(d + 'T12:00:00').toLocaleDateString('pl-PL', { day: 'numeric', month: 'long' })

/** Kiedy, po ludzku: „Dziś, 18:00–20:00”, „1–3 grudnia, cały dzień”. */
export function whenLine(ev: Ev): string {
  const today = todayIso(), tomorrow = todayIso(1)
  const multi = !!ev.end_date && ev.end_date !== ev.start_date
  let day: string
  if (multi) {
    const a = MONTH(ev.start_date), b = MONTH(ev.end_date!)
    const [da, ma] = a.split(' '), [db, mb] = b.split(' ')
    day = ma === mb ? `${da}–${db} ${mb}` : `${a} – ${b}`
  } else day = ev.start_date === today ? 'Dziś' : ev.start_date === tomorrow ? 'Jutro' : weekday(ev.start_date)
  const s = hhmm(ev.start), e = hhmm(ev.end)
  const hours = s ? (e && e > s ? `${s}–${e}` : s) : ev.all_day ? 'cały dzień' : ''
  return hours ? `${day}, ${hours}` : day
}

/** „trwa teraz” albo „za chwilę”, tylko gdy wydarzenie obejmuje dzisiejszy dzień. */
function liveState(ev: Ev): string | null {
  const today = todayIso()
  if (ev.start_date > today || (ev.end_date ?? ev.start_date) < today) return null
  if (!ev.start && ev.all_day) return 'trwa dziś'
  const st = timeState(ev, nowHour(), today)
  return st === 'now' ? 'trwa teraz' : st === 'soon' ? 'za chwilę' : null
}

/** Grupy odbiorców bez powtórzeń („dla dzieci, Dedykowane dla dzieci” → „dla dzieci”). */
function audience(ev: Ev): string[] {
  const parts = (ev.audience_raw ?? '').split(/[,;]/).map(s => s.trim()).filter(Boolean)
  const low = parts.map(p => p.toLowerCase())
  return parts.filter((_, i) => !low.some((o, j) => j !== i && low[i].includes(o) && (low[i] !== o || j < i))).slice(0, 3)
}

const accYes = (a: Accessibility | null) => (a ? ACC_LABELS.filter(([k]) => a[k] === true).map(([, l]) => l) : [])

export function routeUrl(ev: Ev): string | null {
  return ev.geo ? `https://www.google.com/maps/dir/?api=1&destination=${ev.geo.lat},${ev.geo.lng}&travelmode=transit` : null
}

/** Okładka wydarzenia na całą szerokość, z przyciskiem zamknięcia. */
export function EventHero({ ev, onClose }: { ev: Ev; onClose?: () => void }) {
  if (!ev.image_url) return null
  return (
    <div className="evhero">
      <img src={ev.image_url} alt="" referrerPolicy="no-referrer" />
      {onClose && <button className="evhero__x" onClick={onClose} aria-label="Zamknij">✕</button>}
    </div>
  )
}

/**
 * Karta wydarzenia w układzie „duże zdjęcie” (jak Facebook Wydarzenia, Luma): okładka, tytuł,
 * kiedy i gdzie w dwóch linijkach, etykiety, dwie akcje, potem opis. Pola bez danych w jednej szarej linijce.
 */
export function EventCard({ ev, distanceKm, onFocus, onAddToPlan, onClose, hero = true, title = true }: {
  ev: Ev; distanceKm?: number | null; onFocus?: () => void; onAddToPlan?: () => void; onClose?: () => void
  hero?: boolean; title?: boolean
}) {
  const live = liveState(ev)
  const place = placeText(ev)
  const district = ev.district && !(place ?? '').toLowerCase().includes(ev.district.toLowerCase()) ? ev.district : null
  const acc = accYes(ev.accessibility)
  const url = routeUrl(ev)
  const missing = [
    !ev.start && !ev.all_day && 'godzina',
    !place && 'miejsce',
    ev.price.kind === 'unknown' && ev.price.min == null && 'cena',
    ev.indoor.value == null && 'pod dachem',
    !acc.length && !ev.accessibility?.raw && 'dostępność',
  ].filter(Boolean) as string[]
  const price = ev.price.kind === 'free' ? 'Bezpłatne' : ev.price.min != null ? priceText(ev) : ev.price.kind === 'paid' ? 'Płatne' : null
  return (
    <article className="evc">
      {hero && <EventHero ev={ev} onClose={onClose} />}
      <div className="evc__body">
        {title && (
          <div className="evc__title">
            <h2>{ev.title}</h2>
            {onClose && !(hero && ev.image_url) && <button className="iconbtn" onClick={onClose} aria-label="Zamknij">✕</button>}
          </div>
        )}
        <ul className="evc__lines">
          <li><span aria-hidden>🕒</span><div><b>{whenLine(ev)}</b>{live && <> · <span className="evc__live">{live}</span></>}</div></li>
          <li><span aria-hidden>📍</span><div>{place ?? 'miejsce: brak danych'}{district && ` · ${district}`}{distanceKm != null && ` · ${distanceKm.toFixed(1).replace('.', ',')} km`}</div></li>
        </ul>
        <div className="evc__chips">
          {price && <span className={`tag${ev.price.kind === 'free' ? ' tag--free' : ''}`}>{price}</span>}
          {audience(ev).map(a => <span key={a} className="tag">{a}</span>)}
          {ev.category !== 'inne' && <span className="tag">{ev.category}</span>}
          {ev.indoor.value === true && <span className="tag">Pod dachem</span>}
          {ev.indoor.value === false && <span className="tag">Plener</span>}
          {acc.length > 0 && <span className="tag">♿ Dostępne</span>}
          {ev.visibility !== 'public' && <span className="tag tag--vis">{ev.visibility === 'students' ? 'Tylko dla studentów' : 'Tylko zweryfikowani studenci'}</span>}
          {ev.added_by === 'organizator' && <span className="tag tag--org">Od organizatora</span>}
        </div>
        <div className="evc__acts">
          {onAddToPlan && <button className="act act--p" onClick={onAddToPlan}>＋ Do planu</button>}
          {url && <a className="act" href={url} target="_blank" rel="noreferrer">➜ Trasa</a>}
          {onFocus && <button className="act" onClick={onFocus}>Na mapie</button>}
        </div>
        {ev.description_short && <p className="evc__desc">{ev.description_short}</p>}
        {ev.price.kind === 'paid' && ev.price.raw && /\d/.test(ev.price.raw) && <p className="evc__note">Cena w źródle: <q>{ev.price.raw}</q></p>}
        {(acc.length > 0 || ev.accessibility?.raw) && <p className="evc__note">Dostępność: <AccessBlock a={ev.accessibility} /></p>}
        {ev.organizer && <p className="evc__note">Organizuje: {ev.organizer}</p>}
        <div className="evc__src">
          {ev.sources.map(s => <a key={s.url} href={s.url} target="_blank" rel="noreferrer">Źródło: {s.display_name} ↗</a>)}
        </div>
        {missing.length > 0 && <p className="evc__missing">Brak danych w źródle: {missing.join(', ')}</p>}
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

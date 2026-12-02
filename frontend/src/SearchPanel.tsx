import type { Hit, Parsed } from './search'
import { highlight } from './search'
import { hoursText } from './DiscoverList'
import { placeText, priceText } from './EventSheet'

const plural = (n: number) => (n === 1 ? 'wynik' : [2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100) ? 'wyniki' : 'wyników')

const QUICK = ['Teraz', 'Dziś wieczorem', 'Jutro rano', 'Za darmo', 'Dla dzieci', 'Blisko mnie', 'W centrum', 'Koncert', 'Wystawa']

/**
 * Wyniki wyszukiwania na żywo (jak podpowiedzi Google Maps): przed wpisaniem szybkie hasła i ostatnie wyszukiwania,
 * w trakcie pisania lista od najlepiej dopasowanych, z zaznaczonym fragmentem tytułu i etykietami tego, co zrozumiałyśmy.
 */
export default function SearchPanel({ query, parsed, hits, relaxed, recent, onOpen, onQuery, distanceOf, needsLocation }: {
  query: string; parsed: Parsed | null; hits: Hit[]; relaxed: string | null; recent: string[]
  onOpen: (h: Hit) => void; onQuery: (q: string) => void
  distanceOf: (h: Hit) => number | null; needsLocation: boolean
}) {
  if (!query.trim()) {
    return (
      <div className="srch">
        <p className="srch__label">Szybko</p>
        <div className="srch__quick">{QUICK.map(q => <button key={q} className="chip" onClick={() => onQuery(q)}>{q}</button>)}</div>
        {recent.length > 0 && <>
          <p className="srch__label">Ostatnio</p>
          <ul className="srch__recent">{recent.map(r => <li key={r}><button onClick={() => onQuery(r)}><span aria-hidden>🕘</span>{r}</button></li>)}</ul>
        </>}
        <p className="srch__hint">Możesz pisać po ludzku: „koncert jutro wieczorem”, „za darmo dla dzieci we Wrzeszczu”, „joga o 18”, „blisko Neptuna”.</p>
      </div>
    )
  }
  return (
    <div className="srch">
      {parsed && parsed.chips.length > 0 && (
        <div className="srch__understood" aria-label="Rozumiem jako">
          {parsed.chips.map(c => <span key={c} className="tag">{c}</span>)}
          {parsed.text && <span className="tag tag--text">„{parsed.text}”</span>}
        </div>
      )}
      {relaxed && <p className="srch__relaxed">{relaxed}</p>}
      {needsLocation && <p className="srch__hint">Włącz lokalizację, żeby ułożyć wyniki od najbliższych.</p>}
      <p className="srch__count" aria-live="polite">{hits.length ? `${hits.length} ${plural(hits.length)} na dziś i jutro` : 'Nic nie pasuje'}</p>
      {!hits.length && <p className="srch__hint">Spróbuj krócej (np. samo „koncert”), bez godziny albo z „jutro”.</p>}
      <ul className="srch__list">
        {hits.slice(0, 40).map(h => {
          const ev = h.ev, d = distanceOf(h), place = placeText(ev)
          return (
            <li key={`${ev.id}-${h.day}`}>
              <button className="srch__hit" onClick={() => onOpen(h)}>
                <span className="srch__img">{ev.image_url ? <img src={ev.image_url} alt="" loading="lazy" referrerPolicy="no-referrer" /> : <span aria-hidden>🎫</span>}</span>
                <span className="srch__txt">
                  <b>{highlight(ev.title, h.terms).map(([t, m], i) => (m ? <mark key={i}>{t}</mark> : <span key={i}>{t}</span>))}</b>
                  <small><em className={h.day === 0 ? 'srch__day' : 'srch__day srch__day--tmr'}>{h.day === 0 ? 'Dziś' : 'Jutro'}</em> {hoursText(ev)}{d != null && ` · ${d.toFixed(1).replace('.', ',')} km`}</small>
                  <small>{[place, ev.district && !(place ?? '').includes(ev.district) ? ev.district : null].filter(Boolean).join(' · ') || 'miejsce: brak danych'}{ev.price.kind === 'free' ? ' · bezpłatne' : ev.price.min != null ? <> · {priceText(ev)}</> : ''}</small>
                </span>
              </button>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

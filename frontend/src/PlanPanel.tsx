import { useEffect, useRef, useState } from 'react'
import { api } from './api'
import type { District, Ev, Plan, PlanParams } from './types'
import { EventCard, NO_DATA } from './EventSheet'

export const INTERESTS: [string, string][] = [
  ['muzyka', '🎵 muzyka'], ['ruch', '🏃 ruch'], ['sztuka', '🖼 sztuka'], ['teatr', '🎭 teatr'],
  ['film', '🎬 film'], ['warsztaty', '✂️ warsztaty'], ['nauka', '📚 nauka'], ['rodzina', '👨‍👩‍👧 z dziećmi'],
  ['seniorzy', '🧓 seniorzy'], ['jedzenie', '🍲 jarmarki'],
]

const CHANGES: [string, string][] = [
  ['closer', 'Coś bliżej'], ['no_evening', 'Bez wieczoru'], ['cheaper', 'Taniej'],
  ['indoor', 'Pod dachem'], ['more_active', 'Więcej ruchu'],
]

export type StartSel = { lat: number; lng: number; label: string } | null

type Props = {
  day: string
  isToday: boolean
  start: StartSel
  setStart: (s: StartSel) => void
  onPickOnMap: () => void
  plan: Plan | null
  setPlan: (p: Plan | null) => void
  simulateRain: number | null
  onClose: () => void
  onFocus: (lat: number, lng: number) => void
  defaults?: Partial<PlanParams>
  include?: Ev[]
  onRemoveInclude?: (id: string) => void
}

function hhmmNow(): string {
  const d = new Date(Date.now() + 15 * 60000)
  const m = Math.ceil(d.getMinutes() / 15) * 15
  d.setMinutes(m)
  return d.toLocaleTimeString('pl-PL', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Warsaw' })
}

// ustawienia wyjścia (godziny, budżet) nie są w profilu: pamiętamy ostatnio użyte na tym urządzeniu
const LAST_KEY = 'mewa.planLast'
type Last = { to_time?: string; budget?: string }
function readLast(): Last {
  try { return JSON.parse(localStorage.getItem(LAST_KEY) ?? '{}') as Last } catch { return {} }
}
function saveLast(l: Last) {
  try { localStorage.setItem(LAST_KEY, JSON.stringify(l)) } catch { /* tryb prywatny */ }
}

// gotowe kwoty budżetu; '' = bez limitu
const BUDGETS: [string, string][] = [['0', 'Za darmo'], ['30', '30 zł'], ['50', '50 zł'], ['100', '100 zł'], ['', 'Bez limitu']]
const mins = (t: string) => { const [h, m] = t.split(':').map(Number); return h * 60 + m }
function spanText(a: string, b: string) {
  const d = mins(b) - mins(a), h = Math.floor(d / 60), m = d % 60
  return `${h ? `${h} h` : ''}${h && m ? ' ' : ''}${m ? `${m} min` : ''}`
}

export default function PlanPanel(props: Props) {
  const { day, isToday, start, setStart, onPickOnMap, plan, setPlan, simulateRain, onClose, onFocus, defaults, include = [], onRemoveInclude } = props
  const includeIds = include.map(e => e.id)
  const [districts, setDistricts] = useState<District[]>([])
  const [fromTime, setFromTime] = useState(isToday ? (hhmmNow() < '22:00' ? hhmmNow() : '12:00') : '12:00')
  const [toTime, setToTime] = useState(() => readLast().to_time ?? '20:00')
  const [budget, setBudget] = useState<string>(() => readLast().budget ?? '50')
  const [interests, setInterests] = useState<string[]>([])
  const [reduced, setReduced] = useState(false)
  const [busy, setBusy] = useState(false)
  const [ownBudget, setOwnBudget] = useState(false) // pole „inna” w użyciu
  const prevBudget = useRef('50')
  const timeOk = !!fromTime && !!toTime && mins(toTime) > mins(fromTime)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => { api.districts().then(setDistricts).catch(() => setDistricts([])) }, [])

  // stałe preferencje z profilu konta (GET /me/filters) jako wartości startowe formularza
  useEffect(() => {
    if (!defaults || plan) return
    if (defaults.interests) setInterests(defaults.interests)
    if (defaults.reduced_ticket !== undefined) setReduced(defaults.reduced_ticket)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [defaults])
  useEffect(() => {
    if (start || !defaults?.district) return
    const d = districts.find(x => x.name === defaults.district)
    if (d) setStart({ lat: d.lat, lng: d.lng, label: d.name })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [defaults, districts])

  const params = (): PlanParams => ({
    start: start ? { lat: start.lat, lng: start.lng, label: start.label } : null,
    date: day, from_time: fromTime, to_time: toTime,
    budget_pln: budget === '' ? null : Number(budget), interests, reduced_ticket: reduced,
    accessible_first: defaults?.accessible_first ?? false, no_transfers: defaults?.no_transfers ?? false,
    simulate_rain: simulateRain, include_ids: includeIds,
  })

  async function run(fn: () => Promise<Plan>) {
    setBusy(true); setErr(null)
    try { setPlan(await fn()) } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  // „Do planu” przy gotowym planie: przelicz z nowym wydarzeniem
  useEffect(() => {
    if (plan && (plan.params.include_ids ?? []).join() !== includeIds.join()) run(() => api.plan({ ...plan.params, include_ids: includeIds }))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [includeIds.join()])

  // deszcz włączony/wyłączony przy gotowym planie: przelicz
  useEffect(() => {
    if (plan && (plan.params.simulate_rain ?? null) !== simulateRain) run(() => api.plan({ ...plan.params, simulate_rain: simulateRain }))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [simulateRain])

  function useMyLocation() {
    navigator.geolocation?.getCurrentPosition(
      pos => setStart({ lat: pos.coords.latitude, lng: pos.coords.longitude, label: 'Moja lokalizacja' }),
      () => setErr('Nie udało się pobrać lokalizacji. Wybierz dzielnicę albo punkt na mapie.'),
    )
  }

  const events = plan?.items.filter(i => i.kind === 'event') ?? []

  return (
    <section className="panel" aria-label="Ułóż mi dzień">
      <header className="panel__head">
        <h2>{plan ? 'Twój plan dnia' : 'Ułóż mi dzień'}</h2>
        <button className="sheet__close" onClick={onClose} aria-label="Zamknij">✕</button>
      </header>
      <div className="panel__scroll">
        {include.length > 0 && (
          <div className="plan__include">
            <small>W planie na pewno:</small>
            {include.map(e => <span key={e.id} className="tag">{e.title}{onRemoveInclude && <button onClick={() => onRemoveInclude(e.id)} aria-label={`Usuń ${e.title}`}>✕</button>}</span>)}
          </div>
        )}
        {!plan && (
          <form className="form" onSubmit={e => { e.preventDefault(); if (!start) { setErr('Wybierz, skąd ruszasz.'); return } if (!timeOk) return; saveLast({ to_time: toTime, budget }); run(() => api.plan(params())) }}>
            <label className="field">
              <span>Skąd ruszasz?</span>
              <select value={start && districts.some(d => d.name === start.label) ? start.label : ''}
                onChange={e => { const d = districts.find(x => x.name === e.target.value); if (d) setStart({ lat: d.lat, lng: d.lng, label: d.name }) }}>
                <option value="">{start && !districts.some(d => d.name === start.label) ? start.label : 'wybierz dzielnicę…'}</option>
                {districts.map(d => <option key={d.name} value={d.name}>{d.name}</option>)}
              </select>
            </label>
            <div className="row">
              <button type="button" className="chip" onClick={useMyLocation}>📍 Moja lokalizacja</button>
              <button type="button" className="chip" onClick={onPickOnMap}>👆 Wskaż na mapie</button>
            </div>
            <div className="timepair">
              <label className="field"><span>Od</span><input type="time" value={fromTime} onChange={e => setFromTime(e.target.value)} /></label>
              <span className="timepair__dash" aria-hidden>→</span>
              <label className="field"><span>Do</span><input type="time" value={toTime} onChange={e => setToTime(e.target.value)} aria-invalid={!timeOk} /></label>
            </div>
            <p className={timeOk ? 'hint' : 'err'} role={timeOk ? undefined : 'alert'}>
              {timeOk ? `Masz ${spanText(fromTime, toTime)}.` : 'Godzina „Do” musi być późniejsza niż „Od”.'}
            </p>
            <fieldset className="field">
              <legend>Budżet</legend>
              <div className="chips chips--wrap budget">
                {BUDGETS.map(([v, l]) => (
                  <button type="button" key={l} className={!ownBudget && budget === v ? 'chip chip--on' : 'chip'} aria-pressed={!ownBudget && budget === v} onClick={() => { setOwnBudget(false); setBudget(v) }}>{l}</button>
                ))}
                <label className="budget__own">
                  <input type="text" inputMode="numeric" pattern="[0-9]*" maxLength={4} aria-label="Własny budżet w złotych" placeholder="inna"
                    value={ownBudget || !BUDGETS.some(([v]) => v === budget) ? budget : ''} onFocus={() => { if (!ownBudget) { prevBudget.current = budget; setOwnBudget(true); setBudget('') } }}
                    onBlur={() => { if (budget === '') { setOwnBudget(false); setBudget(prevBudget.current) } }} onChange={e => setBudget(e.target.value.replace(/\D/g, ''))} />
                  <span>zł</span>
                </label>
              </div>
            </fieldset>
            <fieldset className="field">
              <legend>Co lubisz?</legend>
              <div className="chips chips--wrap">
                {INTERESTS.map(([k, l]) => (
                  <button type="button" key={k} className={interests.includes(k) ? 'chip chip--on' : 'chip'} aria-pressed={interests.includes(k)}
                    onClick={() => setInterests(v => v.includes(k) ? v.filter(x => x !== k) : [...v, k])}>{l}</button>
                ))}
              </div>
            </fieldset>
            <label className="check"><input type="checkbox" checked={reduced} onChange={e => setReduced(e.target.checked)} /> Bilet ulgowy (student, senior)</label>
            {defaults && <p className="hint">Wypełnione według Twojego profilu{defaults.no_transfers ? ' · bez przesiadek' : ''}{defaults.accessible_first ? ' · ♿ bez barier' : ''}{defaults.max_distance_km ? ` · do ${defaults.max_distance_km} km` : ''}.</p>}
            <button className="cta" disabled={busy || !timeOk}>{busy ? 'Układam…' : 'Ułóż mi dzień'}</button>
          </form>
        )}

        {err && <p className="err" role="alert">{err}</p>}

        {plan && (
          <div className="plan">
            {plan.change_summary && <p className="plan__change" role="status">↻ {plan.change_summary}</p>}
            {(() => {
              const nxt = plan.items.find(i => i.kind !== 'break')
              if (!nxt) return null
              return (
                <div className="next">
                  <small>Następny krok · {nxt.start}</small>
                  <h3>{nxt.kind === 'travel' ? nxt.detail : nxt.title}</h3>
                  {nxt.kind === 'travel' && nxt.steps.length > 0 && (
                    <div className="legs">{nxt.steps.map((s, k) => <span key={k} className={s.mode === 'WALK' ? 'leg leg--walk' : 'leg'}>{s.mode === 'WALK' ? 'pieszo' : s.line ?? s.mode.toLowerCase()}</span>)}</div>
                  )}
                </div>
              )
            })()}
            <p className="plan__summary">Start: <b>{plan.start_label}</b> · koszt <b>{plan.total_cost_pln.toFixed(0)} zł</b>
              {plan.unknown_cost_titles.length > 0 && <> + ceny do sprawdzenia</>}
              {plan.tickets > 0 && <span className="hint"> (w tym {plan.tickets} × bilet ZTM 75 min po {plan.ticket_price_pln.toFixed(0)} zł, <a href={plan.ticket_source} target="_blank" rel="noreferrer">cennik</a>)</span>}
            </p>
            {plan.rain_simulated && <p className="plan__rain">🌧 Symulacja deszczu: od {plan.params.simulate_rain}:00. Plan woli miejsca pod dachem.</p>}
            <ol className="plan__list">
              {plan.items.map((i, n) => (
                <li key={n} className={`pi pi--${i.kind}${i.rain_risk ? ' pi--rain' : ''}`}>
                  <span className="pi__time">{i.start}{i.end ? `–${i.end}` : ''}</span>
                  <div className="pi__body">
                    {i.kind === 'event' && i.event ? (
                      <>
                        <button className="pi__title linkbtn" onClick={() => i.lat != null && i.lng != null && onFocus(i.lat, i.lng)}>
                          <span className="pi__no">{events.indexOf(i) + 1}</span> {i.title}
                        </button>
                        <div className="pi__meta">
                          {i.detail} · {i.cost_known ? (i.cost_pln ? `${i.cost_pln} zł` : 'bezpłatne') : <>cena: {NO_DATA}</>}
                          {i.assumed_end && <> · koniec: {NO_DATA}</>}
                          {i.rain_risk && <span className="warn"> · może padać, a nie wiemy, czy pod dachem</span>}
                        </div>
                        <div className="pi__actions">
                          <a href={i.event.sources[0]?.url} target="_blank" rel="noreferrer">Źródło ↗</a>
                          <button className="linkbtn" disabled={busy} onClick={() => run(() => api.change(plan.id, `replace:${i.event!.id}`))}>Wymień</button>
                        </div>
                      </>
                    ) : (
                      <>
                        <span className="pi__title">{i.kind === 'travel' ? (i.title === 'Pieszo' ? '🚶 ' : '🚋 ') : '☕ '}{i.title}</span>
                        <div className="pi__meta">{i.detail}{i.cost_pln ? ` · ${i.cost_pln} zł` : ''}{i.estimated && i.kind === 'travel' && i.title !== 'Pieszo' ? ' · szacunek' : ''}</div>
                      </>
                    )}
                  </div>
                </li>
              ))}
            </ol>
            {plan.warnings.map(w => <p key={w} className="hint">ⓘ {w}</p>)}
            <div className="chips chips--wrap plan__changes" role="group" aria-label="Zmień plan">
              {CHANGES.map(([c, l]) => <button key={c} className="chip" disabled={busy} onClick={() => run(() => api.change(plan.id, c))}>{l}</button>)}
              <button className="chip" onClick={() => setPlan(null)}>✎ Nowe warunki</button>
            </div>
            {plan.plan_b.length > 0 && (
              <details className="planb" open={plan.rain_simulated}>
                <summary>☂ Plan B na deszcz ({plan.plan_b.length})</summary>
                {plan.plan_b.map(b => (
                  <div key={b.instead_of} className="planb__item">
                    <p className="hint">Zamiast „{b.instead_of_title}”: {b.reason}</p>
                    <EventCard ev={b.alternative} hero={false} onFocus={() => b.alternative.geo && onFocus(b.alternative.geo.lat, b.alternative.geo.lng)} />
                  </div>
                ))}
              </details>
            )}
          </div>
        )}
      </div>
    </section>
  )
}

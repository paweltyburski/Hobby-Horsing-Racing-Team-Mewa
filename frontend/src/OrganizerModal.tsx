import { useState } from 'react'
import { api } from './api'

/** Osobna funkcja (uzgodniona z jury): organizator dodaje wydarzenie i wybiera, kto je widzi. */
export default function OrganizerModal({ day, location, onPickOnMap, onClose, onAdded }: {
  day: string
  location: { lat: number; lng: number } | null
  onPickOnMap: () => void
  onClose: () => void
  onAdded: () => void
}) {
  const [f, setF] = useState({
    organizer: '', title: '', date: day, start_time: '20:00', end_time: '', venue_name: '', address: '',
    price_pln: '', indoor: 'true', description: '', image_url: '', url: '', visibility: 'students', key: 'demo',
  })
  const [err, setErr] = useState<string | null>(null)
  const [ok, setOk] = useState(false)
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF(v => ({ ...v, [k]: e.target.value }))

  async function submit() {
    setErr(null)
    if (!location) { setErr('Wskaż miejsce na mapie.'); return }
    try {
      await api.addOrganizerEvent({
        organizer: f.organizer, title: f.title, date: f.date,
        start_time: f.start_time || null, end_time: f.end_time || null,
        venue_name: f.venue_name || null, address: f.address || null,
        lat: location.lat, lng: location.lng,
        price_pln: f.price_pln === '' ? null : Number(f.price_pln),
        indoor: f.indoor === '' ? null : f.indoor === 'true',
        description: f.description || null, image_url: f.image_url || null, url: f.url, visibility: f.visibility,
      }, f.key)
      setOk(true)
      onAdded()
    } catch (e) { setErr((e as Error).message) }
  }

  return (
    <div className="modal" role="dialog" aria-label="Dodaj wydarzenie (organizator)">
      <div className="modal__box">
        <button className="sheet__close" onClick={onClose} aria-label="Zamknij">✕</button>
        <h2>Dodaj wydarzenie</h2>
        <p className="hint">Dla organizatorów (np. pub, klub, dom sąsiedzki). Wydarzenie dostaje znaczek „dodane przez organizatora” i link do Twojej strony.</p>
        {ok ? (
          <><p className="ok">✓ Dodane. Jest już na mapie dla wybranych odbiorców.</p><button className="cta" onClick={onClose}>Zamknij</button></>
        ) : (
          <form className="form" onSubmit={e => { e.preventDefault(); submit() }}>
            <label className="field"><span>Organizator</span><input required value={f.organizer} onChange={set('organizer')} placeholder="Pub Pod Politechniką" /></label>
            <label className="field"><span>Tytuł</span><input required value={f.title} onChange={set('title')} placeholder="Sobotnia impreza studencka" /></label>
            <div className="row">
              <label className="field"><span>Data</span><input type="date" required value={f.date} onChange={set('date')} /></label>
              <label className="field"><span>Od</span><input type="time" value={f.start_time} onChange={set('start_time')} /></label>
              <label className="field"><span>Do</span><input type="time" value={f.end_time} onChange={set('end_time')} /></label>
            </div>
            <label className="field"><span>Miejsce (nazwa)</span><input value={f.venue_name} onChange={set('venue_name')} /></label>
            <label className="field"><span>Adres</span><input value={f.address} onChange={set('address')} placeholder="ul. …, Gdańsk" /></label>
            <div className="row">
              <button type="button" className="chip" onClick={onPickOnMap}>👆 {location ? `Miejsce: ${location.lat.toFixed(4)}, ${location.lng.toFixed(4)}` : 'Wskaż miejsce na mapie'}</button>
            </div>
            <div className="row">
              <label className="field"><span>Cena (zł, 0 = wstęp wolny)</span><input type="number" min={0} value={f.price_pln} onChange={set('price_pln')} /></label>
              <label className="field"><span>Pod dachem</span>
                <select value={f.indoor} onChange={set('indoor')}><option value="true">tak</option><option value="false">nie (plener)</option><option value="">nie podaję</option></select>
              </label>
            </div>
            <label className="field"><span>Kto widzi?</span>
              <select value={f.visibility} onChange={set('visibility')}>
                <option value="public">wszyscy</option>
                <option value="students">tylko studenci (deklaracja)</option>
                <option value="students_verified">tylko zweryfikowani studenci</option>
              </select>
            </label>
            <label className="field"><span>Link do strony lub wydarzenia (wymagany)</span><input type="url" required value={f.url} onChange={set('url')} placeholder="https://facebook.com/events/…" /></label>
            <label className="field"><span>Obrazek (URL, opcjonalnie)</span><input type="url" value={f.image_url} onChange={set('image_url')} /></label>
            <label className="field"><span>Opis</span><textarea rows={2} value={f.description} onChange={set('description')} /></label>
            <label className="field"><span>Klucz organizatora</span><input value={f.key} onChange={set('key')} /></label>
            <button className="cta">Dodaj wydarzenie</button>
          </form>
        )}
        {err && <p className="err" role="alert">{err}</p>}
      </div>
    </div>
  )
}

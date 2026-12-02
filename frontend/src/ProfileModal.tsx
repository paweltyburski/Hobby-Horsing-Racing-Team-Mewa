import { useEffect, useState } from 'react'
import { api } from './api'
import { todayIso } from './time'
import type { Preferences, ProfileOptions, ScheduleItem, Session, StudentInfo, User } from './types'

type Props = {
  onClose: () => void
  /** Profil albo preferencje zapisane: App odświeża widza i filtry. */
  onSaved: () => void
  /** Zmiana hasła zwraca nowy token. */
  onSession: (s: Session) => void
  onDeleted: () => void
}

const hhmm = (t: string | null | undefined) => (t ? t.slice(0, 5) : '')
const num = (s: string) => (s.trim() === '' ? null : Number(s))
const str = (n: number | null | undefined) => (n == null ? '' : String(n))

/** Profil konta: dane, preferencje (filtry), status studenta, terminarz z telefonu, PIN, hasło. */
export default function ProfileModal({ onClose, onSaved, onSession, onDeleted }: Props) {
  const [user, setUser] = useState<User | null>(null)
  const [opts, setOpts] = useState<ProfileOptions | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const save = useAction()

  useEffect(() => {
    api.getMe().then(setUser).catch(e => setErr((e as Error).message))
    api.profileOptions().then(setOpts).catch(() => {})
  }, [])

  return (
    <div className="modal" role="dialog" aria-label="Profil">
      <div className="modal__box">
        <button className="sheet__close" onClick={onClose} aria-label="Zamknij">✕</button>
        <h2>Profil i preferencje</h2>
        {err && <p className="err" role="alert">{err}</p>}
        {!user ? <p className="hint">Ładuję…</p> : (
          <>
            <ProfileForm user={user} opts={opts} go={save.go} setUser={u => { setUser(u); onSaved() }} />
            <hr className="sep" />
            <StudentSection onChanged={onSaved} />
            <hr className="sep" />
            <PhoneSchedule />
            <hr className="sep" />
            <details>
              <summary className="linkbtn">PIN do rozmowy przez telefon {user.has_pin ? '(ustawiony)' : '(brak)'}</summary>
              <PinForm user={user} setUser={setUser} />
            </details>
            <details>
              <summary className="linkbtn">Zmiana hasła</summary>
              <PasswordForm onSession={onSession} />
            </details>
            <details>
              <summary className="linkbtn">Usuń konto</summary>
              <DeleteForm onDeleted={onDeleted} />
            </details>
            {/* jeden przycisk dla danych i preferencji, zawsze widoczny na dole okna */}
            <div className="modal__footer">
              {save.status}
              <button className="cta" form={PROFILE_FORM} disabled={save.busy}>{save.busy ? 'Zapisuję…' : 'Zapisz'}</button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

function useAction() {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)
  async function go(fn: () => Promise<string | void>) {
    setBusy(true); setErr(null); setOk(null)
    try { const m = await fn(); if (m) setOk(m) } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  const status = <>{ok && <p className="ok" role="status">{ok}</p>}{err && <p className="err" role="alert">{err}</p>}</>
  return { busy, go, status }
}

const PROFILE_FORM = 'profile-form'

/** Dane i preferencje: zapisywane razem (PATCH /me) przyciskiem „Zapisz” na dole okna. */
function ProfileForm({ user, opts, go, setUser }: { user: User; opts: ProfileOptions | null; go: (fn: () => Promise<string | void>) => Promise<void>; setUser: (u: User) => void }) {
  const p = user.preferences
  const [name, setName] = useState(user.name)
  const [phone, setPhone] = useState(user.phone_number ?? '')
  const [district, setDistrict] = useState(p.home_district ?? '')
  const [interests, setInterests] = useState<string[]>(p.interests ?? [])
  const [flags, setFlags] = useState({
    free_only: !!p.free_only, indoor_preferred: !!p.indoor_preferred, step_free: !!p.step_free,
    no_transfers: !!p.no_transfers, reduced_ticket: !!p.reduced_ticket,
  })
  const [maxPrice, setMaxPrice] = useState(str(p.max_price_pln))
  const [budget, setBudget] = useState(str(p.day_budget_pln))
  const [distance, setDistance] = useState(str(p.max_distance_km))
  const [from, setFrom] = useState(hhmm(p.time_from))
  const [to, setTo] = useState(hhmm(p.time_to))
  const [language, setLanguage] = useState(p.language ?? 'pl')

  const FLAGS: [keyof typeof flags, string][] = [
    ['free_only', 'Tylko bezpłatne'], ['indoor_preferred', 'Wolę pod dachem'], ['step_free', '♿ Bez barier'],
    ['no_transfers', 'Dojazd bez przesiadek'], ['reduced_ticket', 'Bilet ulgowy (student, senior)'],
  ]

  function save() {
    const prefs: Preferences = {
      home_district: district || null, interests, ...flags,
      max_price_pln: num(maxPrice), day_budget_pln: num(budget), max_distance_km: num(distance),
      time_from: from || null, time_to: to || null, language,
    }
    return go(async () => {
      setUser(await api.patchMe({ name: name.trim(), phone_number: phone.trim(), preferences: prefs }))
      return 'Zapisano. Filtry i „Ułóż mi dzień” ustawione według profilu.'
    })
  }

  return (
    <form id={PROFILE_FORM} className="form" onSubmit={e => { e.preventDefault(); save() }}>
      <h3>Dane</h3>
      <div className="row">
        <label className="field"><span>Imię</span><input required minLength={2} value={name} onChange={e => setName(e.target.value)} /></label>
        <label className="field"><span>Telefon (rozpozna Cię Mewa przez telefon)</span><input type="tel" placeholder="+48…" value={phone} onChange={e => setPhone(e.target.value)} /></label>
      </div>
      {/* e-mail to login: tylko do odczytu */}
      <label className="field"><span>E-mail</span><input type="email" value={user.email ?? ''} readOnly disabled /></label>
      <h3>Preferencje</h3>
      <label className="field"><span>Skąd zwykle ruszasz?</span>
        <select value={district} onChange={e => setDistrict(e.target.value)}>
          <option value="">— bez dzielnicy —</option>
          {/* zapisana nazwa spoza listy (np. „Orunia” u person demo) zostaje do wyboru, żeby zapis jej nie skasował */}
          {[...(district && !opts?.districts.includes(district) ? [district] : []), ...(opts?.districts ?? [])].map(d => <option key={d} value={d}>{d}</option>)}
        </select>
      </label>
      <fieldset className="field">
        <legend>Co lubisz?</legend>
        <div className="chips chips--wrap">
          {(opts?.interests ?? []).map(o => (
            <button type="button" key={o.id} className={interests.includes(o.id) ? 'chip chip--on' : 'chip'} aria-pressed={interests.includes(o.id)}
              onClick={() => setInterests(v => v.includes(o.id) ? v.filter(x => x !== o.id) : [...v, o.id])}>{o.label}</button>
          ))}
        </div>
      </fieldset>
      {FLAGS.map(([k, l]) => (
        <label key={k} className="check"><input type="checkbox" checked={flags[k]} onChange={e => setFlags(f => ({ ...f, [k]: e.target.checked }))} /> {l}</label>
      ))}
      <div className="row">
        <label className="field"><span>Maks. cena biletu (zł)</span><input type="number" min={0} inputMode="numeric" placeholder="bez limitu" value={maxPrice} onChange={e => setMaxPrice(e.target.value)} /></label>
        <label className="field"><span>Budżet dnia (zł)</span><input type="number" min={0} inputMode="numeric" placeholder="bez limitu" value={budget} onChange={e => setBudget(e.target.value)} /></label>
        <label className="field"><span>Jak daleko (km)</span><input type="number" min={0.5} step={0.5} inputMode="decimal" placeholder="bez limitu" value={distance} onChange={e => setDistance(e.target.value)} /></label>
      </div>
      <div className="row">
        <label className="field"><span>Zwykle wolny od</span><input type="time" value={from} onChange={e => setFrom(e.target.value)} /></label>
        <label className="field"><span>do</span><input type="time" value={to} onChange={e => setTo(e.target.value)} /></label>
        <label className="field"><span>Język rozmowy z Mewą</span>
          <select value={language} onChange={e => setLanguage(e.target.value)}>
            {(opts?.languages ?? [{ id: 'pl', label: 'polski' }]).map(o => <option key={o.id} value={o.id}>{o.label}</option>)}
          </select>
        </label>
      </div>
    </form>
  )
}

function StudentSection({ onChanged }: { onChanged: () => void }) {
  const [info, setInfo] = useState<StudentInfo | null>(null)
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [demoCode, setDemoCode] = useState<string | null>(null)
  const [step, setStep] = useState<'idle' | 'email' | 'code'>('idle')
  const { busy, go, status } = useAction()
  useEffect(() => { api.myStudent().then(setInfo).catch(() => {}) }, [])
  const update = (i: StudentInfo) => { setInfo(i); onChanged() }

  return (
    <div className="form">
      <h3>Status studenta</h3>
      <p className={info?.status === 'none' ? 'hint' : 'ok'}>
        {info?.status === 'verified' ? `✓ Zweryfikowany (${info.email_domain})` : info?.status === 'declared' ? 'Zadeklarowany (bez weryfikacji)' : 'Nie jestem studentem'}
      </p>
      <div className="row">
        {info?.status === 'none' && <button className="chip" disabled={busy} onClick={() => go(async () => update(await api.myStudentDeclare()))}>Jestem studentem</button>}
        {info?.status !== 'verified' && step === 'idle' && <button className="chip" onClick={() => setStep('email')}>Zweryfikuj status studenta</button>}
        {info && info.status !== 'none' && <button className="chip" disabled={busy} onClick={() => go(async () => update(await api.myStudentClear()))}>Usuń status</button>}
      </div>
      {step !== 'idle' && (
        <form className="form" onSubmit={e => { e.preventDefault(); go(async () => {
          if (step === 'email') { const r = await api.myStudentStart(email); setDemoCode(r.demo_code); setStep('code') }
          else { update(await api.myStudentVerify(email, code)); setStep('idle'); return 'Status zweryfikowany' }
        }) }}>
          <label className="field"><span>Mail uczelniany</span>
            <input type="email" required value={email} placeholder="s123456@student.pg.edu.pl" onChange={e => setEmail(e.target.value)} disabled={step === 'code'} />
          </label>
          {step === 'code' && (
            <>
              {demoCode && <p className="demo">Tryb demo: kod, który przyszedłby mailem, to <b>{demoCode}</b></p>}
              <label className="field"><span>Kod z maila</span><input inputMode="numeric" required value={code} onChange={e => setCode(e.target.value)} /></label>
            </>
          )}
          <button className="chip" disabled={busy}>{step === 'email' ? 'Wyślij kod' : 'Potwierdź'}</button>
        </form>
      )}
      {status}
    </div>
  )
}

function PhoneSchedule() {
  const [items, setItems] = useState<ScheduleItem[] | null>(null)
  useEffect(() => { api.schedule(todayIso(0)).then(setItems).catch(() => setItems([])) }, [])
  const t = (iso: string) => new Date(iso).toLocaleTimeString('pl-PL', { hour: '2-digit', minute: '2-digit' })
  return (
    <div className="form">
      <h3>Terminarz na dziś</h3>
      <p className="hint">To, co zapisałeś w rozmowie z Mewą przez telefon.</p>
      {items == null ? <p className="hint">Ładuję…</p> : items.length === 0 ? <p className="hint">Nic na dziś.</p> : (
        <ul className="rows">
          {items.map(i => (
            <li key={i.slot_id} className="rowc">
              <div>
                <small>{t(i.start_time)}–{t(i.end_time)}{i.end_assumed ? ' (koniec przyjęty)' : ''}{i.where ? ` · ${i.where}` : ''}</small>
                <p><a href={i.source_url} target="_blank" rel="noreferrer">{i.title}</a></p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function PinForm({ user, setUser }: { user: User; setUser: (u: User) => void }) {
  const [pin, setPin] = useState('')
  const { busy, go, status } = useAction()
  return (
    <form className="form" onSubmit={e => { e.preventDefault(); go(async () => { setUser(await api.setPin(pin)); setPin(''); return 'PIN zapisany' }) }}>
      <p className="hint">4 cyfry. Podajesz go Mewie, gdy dzwonisz z innego numeru.</p>
      <div className="row">
        <label className="field"><span>Nowy PIN</span><input inputMode="numeric" pattern="\d{4}" maxLength={4} required value={pin} onChange={e => setPin(e.target.value.replace(/\D/g, ''))} /></label>
        <button className="chip" disabled={busy}>Zapisz PIN</button>
        {user.has_pin && <button type="button" className="chip" disabled={busy} onClick={() => go(async () => { setUser(await api.setPin(null)); return 'PIN usunięty' })}>Usuń PIN</button>}
      </div>
      {status}
    </form>
  )
}

function PasswordForm({ onSession }: { onSession: (s: Session) => void }) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const { busy, go, status } = useAction()
  return (
    <form className="form" onSubmit={e => { e.preventDefault(); go(async () => { onSession(await api.changePassword(current, next)); setCurrent(''); setNext(''); return 'Hasło zmienione. Inne urządzenia zostały wylogowane.' }) }}>
      <label className="field"><span>Obecne hasło</span><input type="password" autoComplete="current-password" required value={current} onChange={e => setCurrent(e.target.value)} /></label>
      <label className="field"><span>Nowe hasło (min. 8 znaków)</span><input type="password" autoComplete="new-password" required minLength={8} value={next} onChange={e => setNext(e.target.value)} /></label>
      <button className="chip" disabled={busy}>Zmień hasło</button>
      {status}
    </form>
  )
}

function DeleteForm({ onDeleted }: { onDeleted: () => void }) {
  const [password, setPassword] = useState('')
  const { busy, go, status } = useAction()
  return (
    <form className="form" onSubmit={e => { e.preventDefault(); if (!confirm('Na pewno usunąć konto i terminarz? Tego nie da się cofnąć.')) return; go(async () => { await api.deleteAccount(password); onDeleted() }) }}>
      <p className="hint">Usuwa konto, preferencje i terminarz.</p>
      <label className="field"><span>Hasło</span><input type="password" autoComplete="current-password" required value={password} onChange={e => setPassword(e.target.value)} /></label>
      <button className="chip" disabled={busy}>Usuń konto</button>
      {status}
    </form>
  )
}

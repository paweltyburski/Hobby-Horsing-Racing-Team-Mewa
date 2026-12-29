import { useEffect, useRef, useState } from 'react'
import { api } from './api'
import { todayIso } from './time'
import type { Preferences, ProfileOptions, ScheduleItem, Session, StudentInfo, StudentStatus, User } from './types'

type Props = {
  onClose: () => void
  /** Profil albo preferencje zapisane: App odświeża widza i filtry. */
  onSaved: () => void
  /** Zmiana hasła zwraca nowy token. */
  onSession: (s: Session) => void
  onLogout: () => void
  onDeleted: () => void
}

type Tab = 'prefs' | 'phone' | 'account'
const TABS: [Tab, string][] = [['prefs', 'Upodobania'], ['phone', 'Telefon'], ['account', 'Konto']]
const STUDENT_LABEL: Record<StudentStatus, string | null> = { none: null, declared: 'Student (zadeklarowany)', verified: 'Student zweryfikowany' }

/** Krótki komunikat na dole okna: „Zapisano ✓” po każdej zmianie albo błąd z serwera. */
function useToast() {
  const [msg, setMsg] = useState<{ text: string; err: boolean } | null>(null)
  const timer = useRef<number | undefined>(undefined)
  function show(text: string, err = false) {
    setMsg({ text, err }); window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setMsg(null), err ? 4000 : 1600)
  }
  useEffect(() => () => window.clearTimeout(timer.current), [])
  const node = msg && <div className={msg.err ? 'ptoast ptoast--err' : 'ptoast'} role={msg.err ? 'alert' : 'status'}>{msg.text}</div>
  return { show, node }
}

/** Profil konta w trzech zakładkach. Zmiany zapisują się od razu, osobne przyciski tylko przy haśle, PIN-ie i usuwaniu konta. */
export default function ProfileModal({ onClose, onSaved, onSession, onLogout, onDeleted }: Props) {
  const [user, setUser] = useState<User | null>(null)
  const [opts, setOpts] = useState<ProfileOptions | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>('prefs')
  const toast = useToast()
  const prefsRef = useRef<Preferences>({})

  useEffect(() => {
    api.getMe().then(u => { prefsRef.current = u.preferences; setUser(u) }).catch(e => setErr((e as Error).message))
    api.profileOptions().then(setOpts).catch(() => {})
  }, [])

  function applied(u: User) { prefsRef.current = u.preferences; setUser(u); onSaved(); toast.show('Zapisano ✓') }

  /** Zapis jednej preferencji: od razu w widoku, potem na serwerze (cofnięcie przy błędzie). */
  async function setPref(patch: Preferences) {
    if (!user) return
    const before = prefsRef.current
    const next = { ...before, ...patch }
    prefsRef.current = next
    setUser(u => (u ? { ...u, preferences: next } : u))
    try { applied(await api.putPreferences(next)) } catch (e) {
      prefsRef.current = before; setUser(u => (u ? { ...u, preferences: before } : u)); toast.show((e as Error).message, true)
    }
  }
  async function patch(body: { name?: string; phone_number?: string }) {
    try { applied(await api.patchMe(body)); return true } catch (e) { toast.show((e as Error).message, true); return false }
  }

  return (
    <div className="modal" role="dialog" aria-label="Profil">
      <div className="modal__box profile">
        <button className="sheet__close" onClick={onClose} aria-label="Zamknij">✕</button>
        {err && <p className="err" role="alert">{err}</p>}
        {!user ? (!err && <p className="hint">Ładuję…</p>) : (
          <>
            <header className="profile__head">
              <span className="avatar" aria-hidden="true">{user.name.trim().charAt(0).toUpperCase()}</span>
              <div>
                <h2>{user.name}</h2>
                <small>{STUDENT_LABEL[user.student_status] ?? user.email}</small>
              </div>
            </header>
            <div className="seg" role="tablist" aria-label="Sekcje profilu">
              {TABS.map(([id, label]) => (
                <button key={id} role="tab" aria-selected={tab === id} className={tab === id ? 'seg__on' : ''} onClick={() => setTab(id)}>{label}</button>
              ))}
            </div>
            {tab === 'prefs' && <PrefsTab user={user} opts={opts} setPref={setPref} />}
            {tab === 'phone' && <PhoneTab user={user} opts={opts} setPref={setPref} patch={patch} setUser={applied} toast={toast.show} />}
            {tab === 'account' && <AccountTab user={user} patch={patch} onSession={onSession}
              onSaved={() => { onSaved(); api.getMe().then(u => { prefsRef.current = u.preferences; setUser(u) }).catch(() => {}) }}
              onLogout={onLogout} onDeleted={onDeleted} toast={toast.show} />}
            {toast.node}
          </>
        )}
      </div>
    </div>
  )
}

type SetPref = (p: Preferences) => void
type ToastFn = (text: string, err?: boolean) => void

function Toggle({ on, label, hint, onChange }: { on: boolean; label: string; hint?: string; onChange: (v: boolean) => void }) {
  return (
    <button type="button" className="tgl" role="switch" aria-checked={on} onClick={() => onChange(!on)}>
      <span><b>{label}</b>{hint && <small>{hint}</small>}</span>
      <span className="tgl__sw" aria-hidden="true" />
    </button>
  )
}

function PrefsTab({ user, opts, setPref }: { user: User; opts: ProfileOptions | null; setPref: SetPref }) {
  const p = user.preferences
  const interests = p.interests ?? []
  const district = p.home_district ?? ''
  const districts = opts?.districts ?? []
  return (
    <>
      <section className="pcard">
        <h3>Skąd zwykle ruszasz?</h3>
        <select className="pselect" value={district} aria-label="Dzielnica" onChange={e => setPref({ home_district: e.target.value || null })}>
          <option value="">— bez dzielnicy —</option>
          {district && !districts.includes(district) && <option value={district}>{district}</option>}
          {districts.map(d => <option key={d} value={d}>{d}</option>)}
        </select>
        <p className="hint">Plan dnia zacznie się stąd, a lista pokaże najpierw to, co blisko.</p>
      </section>
      <section className="pcard">
        <h3>Co lubisz?</h3>
        <div className="chips chips--wrap">
          {(opts?.interests ?? []).map(o => {
            const on = interests.includes(o.id)
            return <button type="button" key={o.id} className={on ? 'chip chip--on' : 'chip'} aria-pressed={on}
              onClick={() => setPref({ interests: on ? interests.filter(x => x !== o.id) : [...interests, o.id] })}>{o.label}</button>
          })}
        </div>
      </section>
      <section className="pcard">
        <h3>Potrzeby</h3>
        <Toggle on={!!p.step_free} label="♿ Bez barier" hint="windy, podjazdy, bez schodów" onChange={v => setPref({ step_free: v })} />
        <Toggle on={!!p.no_transfers} label="Unikam przesiadek" onChange={v => setPref({ no_transfers: v })} />
        <Toggle on={!!p.reduced_ticket} label="Bilet ulgowy" hint={user.student_status !== 'none' ? 'jako student masz ulgę i tak' : 'senior albo inna ulga'} onChange={v => setPref({ reduced_ticket: v })} />
      </section>
      <p className="hint profile__note">Godziny, budżet i odległość ustawiasz przy „Ułóż mi dzień”, bo zależą od dnia.</p>
    </>
  )
}

function PhoneTab({ user, opts, setPref, patch, setUser, toast }: {
  user: User; opts: ProfileOptions | null; setPref: SetPref; patch: (b: { phone_number?: string }) => Promise<boolean>
  setUser: (u: User) => void; toast: ToastFn
}) {
  const [phone, setPhone] = useState(user.phone_number ?? '')
  const [pin, setPin] = useState('')
  const [pinOpen, setPinOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  async function savePhone() {
    if (phone.trim() === (user.phone_number ?? '')) return
    if (!(await patch({ phone_number: phone.trim() }))) setPhone(user.phone_number ?? '')
  }
  async function pinAction(value: string | null) {
    setBusy(true)
    try { setUser(await api.setPin(value)); setPin(''); setPinOpen(false) } catch (e) { toast((e as Error).message, true) } finally { setBusy(false) }
  }
  return (
    <>
      <section className="pcard">
        <h3>Mewa przez telefon</h3>
        <label className="field"><span>Twój numer (Mewa Cię rozpozna, gdy zadzwonisz)</span>
          <input type="tel" placeholder="+48…" value={phone} onChange={e => setPhone(e.target.value)}
            onBlur={savePhone} onKeyDown={e => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur() }} />
        </label>
        <div className="prow">
          <span><b>PIN</b><small>{user.has_pin ? 'ustawiony' : 'brak'}, do rozmowy z innego numeru</small></span>
          <button type="button" className="linkbtn" onClick={() => setPinOpen(v => !v)}>{pinOpen ? 'Anuluj' : user.has_pin ? 'Zmień' : 'Ustaw'}</button>
        </div>
        {pinOpen && (
          <form className="row" onSubmit={e => { e.preventDefault(); pinAction(pin) }}>
            <label className="field"><span>Nowy PIN (4 cyfry)</span>
              <input inputMode="numeric" pattern="\d{4}" maxLength={4} required autoFocus value={pin} onChange={e => setPin(e.target.value.replace(/\D/g, ''))} />
            </label>
            <button className="chip" disabled={busy}>Zapisz PIN</button>
            {user.has_pin && <button type="button" className="chip" disabled={busy} onClick={() => pinAction(null)}>Usuń PIN</button>}
          </form>
        )}
        <label className="field"><span>Język rozmowy</span>
          <select value={user.preferences.language ?? 'pl'} onChange={e => setPref({ language: e.target.value })}>
            {(opts?.languages ?? [{ id: 'pl', label: 'polski' }]).map(o => <option key={o.id} value={o.id}>{o.label}</option>)}
          </select>
        </label>
      </section>
      <PhoneSchedule />
    </>
  )
}

/** Terminarz zapisany w rozmowie telefonicznej: domyślnie wszystko, co przed nami, albo wybrany dzień. */
function PhoneSchedule() {
  const [offset, setOffset] = useState<number | null>(null)
  const [items, setItems] = useState<ScheduleItem[] | null>(null)
  useEffect(() => {
    setItems(null)
    api.schedule(offset == null ? undefined : todayIso(offset))
      .then(r => setItems(offset == null ? r.filter(i => new Date(i.end_time) >= new Date()) : r))
      .catch(() => setItems([]))
  }, [offset])
  const t = (iso: string) => new Date(iso).toLocaleTimeString('pl-PL', { hour: '2-digit', minute: '2-digit' })
  const d = (iso: string) => new Date(iso).toLocaleDateString('pl-PL', { weekday: 'long', day: 'numeric', month: 'long' })
  const days: [number | null, string][] = [[null, 'Nadchodzące'], [0, 'Dziś'], [1, 'Jutro'], [2, 'Pojutrze']]
  return (
    <section className="pcard">
      <h3>Mój plan z telefonu</h3>
      <div className="chips">
        {days.map(([o, l]) => <button type="button" key={l} className={offset === o ? 'chip chip--on' : 'chip'} aria-pressed={offset === o} onClick={() => setOffset(o)}>{l}</button>)}
      </div>
      {items == null ? <p className="hint">Ładuję…</p> : items.length === 0 ? <p className="hint">Nic zapisanego. Zadzwoń do Mewy i poproś: „zapisz mi to”.</p> : (
        <ul className="rows">
          {items.map(i => (
            <li key={i.slot_id} className="rowc">
              <div>
                <small>{offset == null ? `${d(i.start_time)}, ` : ''}{t(i.start_time)}–{t(i.end_time)}{i.end_assumed ? ' (koniec przyjęty)' : ''}{i.where ? ` · ${i.where}` : ''}</small>
                <p><a href={i.source_url} target="_blank" rel="noreferrer">{i.title}</a></p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function AccountTab({ user, patch, onSaved, onSession, onLogout, onDeleted, toast }: {
  user: User; patch: (b: { name?: string }) => Promise<boolean>; onSaved: () => void; onSession: (s: Session) => void
  onLogout: () => void; onDeleted: () => void; toast: ToastFn
}) {
  const [name, setName] = useState(user.name)
  const [open, setOpen] = useState<'password' | 'delete' | null>(null)
  async function saveName() {
    const n = name.trim()
    if (n === user.name) return
    if (n.length < 2) { toast('Imię musi mieć co najmniej 2 znaki', true); setName(user.name); return }
    if (!(await patch({ name: n }))) setName(user.name)
  }
  return (
    <>
      <section className="pcard">
        <h3>Dane</h3>
        <label className="field"><span>Imię</span>
          <input value={name} onChange={e => setName(e.target.value)} onBlur={saveName} onKeyDown={e => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur() }} />
        </label>
        <label className="field"><span>E-mail (login)</span><input type="email" value={user.email ?? ''} readOnly disabled /></label>
      </section>
      <StudentSection onChanged={onSaved} toast={toast} />
      <section className="pcard">
        <button type="button" className="prow prow--btn" onClick={() => setOpen(o => (o === 'password' ? null : 'password'))}><b>Zmień hasło</b><span aria-hidden="true">{open === 'password' ? '–' : '›'}</span></button>
        {open === 'password' && <PasswordForm onSession={s => { onSession(s); setOpen(null) }} toast={toast} />}
        <button type="button" className="prow prow--btn" onClick={onLogout}><b>Wyloguj</b><span aria-hidden="true">›</span></button>
        <button type="button" className="prow prow--btn" onClick={() => setOpen(o => (o === 'delete' ? null : 'delete'))}><b className="danger">Usuń konto</b><span aria-hidden="true">{open === 'delete' ? '–' : '›'}</span></button>
        {open === 'delete' && <DeleteForm onDeleted={onDeleted} toast={toast} />}
      </section>
    </>
  )
}

function StudentSection({ onChanged, toast }: { onChanged: () => void; toast: ToastFn }) {
  const [info, setInfo] = useState<StudentInfo | null>(null)
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [demoCode, setDemoCode] = useState<string | null>(null)
  const [step, setStep] = useState<'idle' | 'email' | 'code'>('idle')
  const [busy, setBusy] = useState(false)
  useEffect(() => { api.myStudent().then(setInfo).catch(() => {}) }, [])
  async function go(fn: () => Promise<StudentInfo | void>, ok?: string) {
    setBusy(true)
    try { const i = await fn(); if (i) { setInfo(i); onChanged() } if (ok) toast(ok) } catch (e) { toast((e as Error).message, true) } finally { setBusy(false) }
  }
  const status = info?.status ?? 'none'
  return (
    <section className="pcard">
      <h3>Student {status !== 'none' && <span className={status === 'verified' ? 'badge badge--okk' : 'badge badge--vis'}>{status === 'verified' ? `✓ ${info?.email_domain ?? ''}` : 'zadeklarowany'}</span>}</h3>
      {status === 'none' && <p className="hint">Studenci widzą też wydarzenia tylko dla studentów i mają ulgowe ceny w planie.</p>}
      {step === 'idle' && (
        <div className="row">
          {status === 'none' && <button className="chip" disabled={busy} onClick={() => go(() => api.myStudentDeclare(), 'Zapisano ✓')}>Jestem studentem</button>}
          {status !== 'verified' && <button className="chip" onClick={() => setStep('email')}>Zweryfikuj mailem uczelnianym</button>}
          {status !== 'none' && <button className="chip" disabled={busy} onClick={() => go(() => api.myStudentClear(), 'Status usunięty')}>Usuń status</button>}
        </div>
      )}
      {step !== 'idle' && (
        <form className="form" onSubmit={e => { e.preventDefault(); go(async () => {
          if (step === 'email') { const r = await api.myStudentStart(email); setDemoCode(r.demo_code); setStep('code'); return }
          const i = await api.myStudentVerify(email, code); setStep('idle'); return i
        }, step === 'code' ? 'Status zweryfikowany ✓' : undefined) }}>
          <label className="field"><span>Mail uczelniany</span>
            <input type="email" required value={email} placeholder="s123456@student.pg.edu.pl" onChange={e => setEmail(e.target.value)} disabled={step === 'code'} />
          </label>
          {step === 'code' && (
            <>
              {demoCode && <p className="demo">Tryb demo: kod, który przyszedłby mailem, to <b>{demoCode}</b></p>}
              <label className="field"><span>Kod z maila</span><input inputMode="numeric" required value={code} onChange={e => setCode(e.target.value)} /></label>
            </>
          )}
          <div className="row">
            <button className="chip chip--on" disabled={busy}>{step === 'email' ? 'Wyślij kod' : 'Potwierdź'}</button>
            <button type="button" className="chip" onClick={() => { setStep('idle'); setCode('') }}>Anuluj</button>
          </div>
        </form>
      )}
    </section>
  )
}

function PasswordForm({ onSession, toast }: { onSession: (s: Session) => void; toast: ToastFn }) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [busy, setBusy] = useState(false)
  return (
    <form className="form pform" onSubmit={async e => {
      e.preventDefault(); setBusy(true)
      try { onSession(await api.changePassword(current, next)); toast('Hasło zmienione. Inne urządzenia wylogowane.') } catch (er) { toast((er as Error).message, true) } finally { setBusy(false) }
    }}>
      <label className="field"><span>Obecne hasło</span><input type="password" autoComplete="current-password" required value={current} onChange={e => setCurrent(e.target.value)} /></label>
      <label className="field"><span>Nowe hasło (min. 8 znaków)</span><input type="password" autoComplete="new-password" required minLength={8} value={next} onChange={e => setNext(e.target.value)} /></label>
      <button className="cta" disabled={busy}>{busy ? 'Zmieniam…' : 'Zmień hasło'}</button>
    </form>
  )
}

function DeleteForm({ onDeleted, toast }: { onDeleted: () => void; toast: ToastFn }) {
  const [password, setPassword] = useState('')
  const [sure, setSure] = useState(false)
  const [busy, setBusy] = useState(false)
  return (
    <form className="form pform" onSubmit={async e => {
      e.preventDefault(); setBusy(true)
      try { await api.deleteAccount(password); onDeleted() } catch (er) { toast((er as Error).message, true) } finally { setBusy(false) }
    }}>
      <p className="hint">Usuwa konto, preferencje i terminarz. Tego nie da się cofnąć.</p>
      <label className="field"><span>Hasło</span><input type="password" autoComplete="current-password" required value={password} onChange={e => setPassword(e.target.value)} /></label>
      <label className="check"><input type="checkbox" checked={sure} onChange={e => setSure(e.target.checked)} /> Rozumiem, usuń moje konto</label>
      <button className="cta cta--danger" disabled={busy || !sure}>{busy ? 'Usuwam…' : 'Usuń konto'}</button>
    </form>
  )
}

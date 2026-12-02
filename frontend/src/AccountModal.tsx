import { useState } from 'react'
import { api, auth } from './api'
import type { Session, Viewer } from './types'

type Mode = 'login' | 'register' | 'forgot' | 'reset' | 'student'

type Props = {
  viewer: Viewer | null
  setViewer: (v: Viewer | null) => void
  /** Zalogowanie / rejestracja / reset hasła: App zapisuje token i ustawia filtry z profilu. */
  onSession: (s: Session, isNew?: boolean) => void
  onClose: () => void
  onServer: () => void
}

/** Konto opcjonalne: e-mail i hasło (profil, preferencje, filtry) albo sam status studenta bez konta. */
export default function AccountModal({ viewer, setViewer, onSession, onClose, onServer }: Props) {
  const [mode, setMode] = useState<Mode>('register')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [password2, setPassword2] = useState('')
  const [resetToken, setResetToken] = useState('')
  const [info, setInfo] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function go(fn: () => Promise<void>) {
    setErr(null); setBusy(true)
    try { await fn() } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  function switchTo(m: Mode) { setMode(m); setErr(null); setInfo(null); setPassword(''); setPassword2('') }

  const loggedIn = !!viewer?.user_id

  return (
    <div className="modal" role="dialog" aria-label="Konto">
      <div className="modal__box">
        <button className="sheet__close" onClick={onClose} aria-label="Zamknij">✕</button>

        {!loggedIn && (
          <>
            {mode === 'login' && (
              <form className="form" onSubmit={e => { e.preventDefault(); go(async () => onSession(await api.login(email, password))) }}>
                <label className="field"><span>E-mail</span><input type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)} /></label>
                <label className="field"><span>Hasło</span><input type="password" autoComplete="current-password" required value={password} onChange={e => setPassword(e.target.value)} /></label>
                <button className="cta" disabled={busy}>{busy ? 'Loguję…' : 'Zaloguj się'}</button>
                <button type="button" className="linkbtn" onClick={() => switchTo('forgot')}>Nie pamiętam hasła</button>
                <button type="button" className="linkbtn" onClick={() => switchTo('register')}>Nie masz konta? Załóż konto</button>
                <p className="hint">Demo: <code>kuba@mewa.demo</code>, <code>krystyna@mewa.demo</code>, <code>nowakowie@mewa.demo</code>, <code>olena@mewa.demo</code>; hasło <code>mewa-demo</code>.</p>
              </form>
            )}

            {mode === 'register' && (
              <form className="form" onSubmit={e => { e.preventDefault()
                if (password !== password2) { setErr('Hasła się różnią'); return }
                go(async () => onSession(await api.register(email, password, name.trim()), true))
              }}>
                <label className="field"><span>Imię</span><input autoComplete="given-name" required minLength={2} value={name} onChange={e => setName(e.target.value)} /></label>
                <label className="field"><span>E-mail</span><input type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)} /></label>
                <label className="field"><span>Hasło (min. 8 znaków)</span><input type="password" autoComplete="new-password" required minLength={8} value={password} onChange={e => setPassword(e.target.value)} /></label>
                <label className="field"><span>Powtórz hasło</span><input type="password" autoComplete="new-password" required minLength={8} value={password2} onChange={e => setPassword2(e.target.value)} /></label>
                <button className="cta" disabled={busy}>{busy ? 'Zakładam…' : 'Załóż konto'}</button>
                <button type="button" className="cta cta--black" onClick={() => switchTo('login')}>Mam konto</button>
                <button type="button" className="cta cta--white" onClick={() => switchTo('student')}>Jestem studentem</button>
              </form>
            )}

            {mode === 'forgot' && (
              <form className="form" onSubmit={e => { e.preventDefault(); go(async () => {
                const r = await api.forgotPassword(email)
                setInfo(r.message)
                if (r.demo_reset_token) { setResetToken(r.demo_reset_token); setMode('reset') }
              }) }}>
                <h3>Reset hasła</h3>
                <label className="field"><span>E-mail</span><input type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)} /></label>
                <button className="cta" disabled={busy}>Wyślij link</button>
                <button type="button" className="linkbtn" onClick={() => switchTo('login')}>← Wróć do logowania</button>
              </form>
            )}

            {mode === 'reset' && (
              <form className="form" onSubmit={e => { e.preventDefault(); go(async () => onSession(await api.resetPassword(resetToken, password))) }}>
                <h3>Ustaw nowe hasło</h3>
                <p className="demo">Tryb demo: maila nie wysyłamy, link z maila otworzyliśmy od razu.</p>
                <label className="field"><span>Nowe hasło (min. 8 znaków)</span><input type="password" autoComplete="new-password" required minLength={8} value={password} onChange={e => setPassword(e.target.value)} /></label>
                <button className="cta" disabled={busy}>Zapisz i zaloguj</button>
                <button type="button" className="linkbtn" onClick={() => switchTo('login')}>← Wróć do logowania</button>
              </form>
            )}

            {mode === 'student' && (
              <>
                <h3>Jestem studentem</h3>
                <StudentNoAccount viewer={viewer} setViewer={setViewer} />
                <button type="button" className="linkbtn" onClick={() => switchTo('register')}>← Wróć</button>
              </>
            )}

            {info && mode === 'forgot' && <p className="ok" role="status">{info}</p>}
          </>
        )}

        {err && <p className="err" role="alert">{err}</p>}
        <hr className="sep" />
        <button className="linkbtn" onClick={onServer}>⚙︎ Serwer Mewy (sieć Wi-Fi)</button>
      </div>
    </div>
  )
}

/** Dotychczasowy tryb: token studenta bez konta (deklaracja albo kod z maila uczelni). */
function StudentNoAccount({ viewer, setViewer }: { viewer: Viewer | null; setViewer: (v: Viewer | null) => void }) {
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [demoCode, setDemoCode] = useState<string | null>(null)
  const [step, setStep] = useState<'start' | 'code'>('start')
  const [err, setErr] = useState<string | null>(null)

  async function go(fn: () => Promise<void>) {
    setErr(null)
    try { await fn() } catch (e) { setErr((e as Error).message) }
  }

  return (
    <div className="form">
      <p className="hint">Wystarczy do wydarzeń, które organizator pokazuje tylko studentom.</p>
      {viewer && (viewer.student || viewer.student_verified) ? (
        <>
          <p className="ok">{viewer.student_verified ? `✓ Status studenta zweryfikowany (${viewer.email_domain})` : 'Status studenta: zadeklarowany (bez weryfikacji)'}</p>
          <button className="chip" onClick={() => { auth.set(null); setViewer(null) }}>Usuń status</button>
        </>
      ) : (
        <button className="chip" onClick={() => go(async () => { const r = await api.declare(); auth.set(r.token); setViewer(r.viewer) })}>
          Jestem studentem (deklaracja)
        </button>
      )}
      {!viewer?.student_verified && (
        <form className="form" onSubmit={e => { e.preventDefault(); go(async () => {
          if (step === 'start') { const r = await api.studentStart(email); setDemoCode(r.demo_code); setStep('code') }
          else { const r = await api.studentVerify(email, code); auth.set(r.token); setViewer(r.viewer); setStep('start') }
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
          <button className="chip">{step === 'start' ? 'Wyślij kod' : 'Potwierdź'}</button>
        </form>
      )}
      {err && <p className="err" role="alert">{err}</p>}
    </div>
  )
}

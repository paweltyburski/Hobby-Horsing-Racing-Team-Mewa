import { useState } from 'react'
import { api, auth } from './api'
import type { Viewer } from './types'

/** Konto opcjonalne: tylko do wydarzeń z ograniczoną widocznością. */
export default function AccountModal({ viewer, setViewer, onClose, onServer }: { viewer: Viewer | null; setViewer: (v: Viewer | null) => void; onClose: () => void; onServer: () => void }) {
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
    <div className="modal" role="dialog" aria-label="Konto">
      <div className="modal__box">
        <button className="sheet__close" onClick={onClose} aria-label="Zamknij">✕</button>
        <h2>Konto (opcjonalne)</h2>
        <p className="hint">Bez konta widzisz wszystkie wydarzenia publiczne. Konto jest potrzebne tylko do wydarzeń, które organizator pokazuje wyłącznie studentom.</p>
        {viewer && (viewer.student || viewer.student_verified) ? (
          <>
            <p className="ok">{viewer.student_verified ? `✓ Status studenta zweryfikowany (${viewer.email_domain})` : 'Status studenta: zadeklarowany (bez weryfikacji)'}</p>
            {!viewer.student_verified && <p className="hint">Zweryfikuj mail uczelniany, żeby zobaczyć też wydarzenia „tylko dla zweryfikowanych”.</p>}
            <button className="chip" onClick={() => { auth.set(null); setViewer(null) }}>Wyloguj</button>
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
            <h3>Weryfikacja statusu studenta</h3>
            <label className="field"><span>Mail uczelniany</span>
              <input type="email" required value={email} placeholder="s123456@student.pg.edu.pl" onChange={e => setEmail(e.target.value)} disabled={step === 'code'} />
            </label>
            {step === 'code' && (
              <>
                {demoCode && <p className="demo">Tryb demo: kod, który przyszedłby mailem, to <b>{demoCode}</b></p>}
                <label className="field"><span>Kod z maila</span><input inputMode="numeric" required value={code} onChange={e => setCode(e.target.value)} /></label>
              </>
            )}
            <button className="cta">{step === 'start' ? 'Wyślij kod' : 'Potwierdź'}</button>
          </form>
        )}
        {err && <p className="err" role="alert">{err}</p>}
        <hr className="sep" />
        <button className="linkbtn" onClick={onServer}>⚙︎ Serwer Mewy (sieć Wi-Fi)</button>
      </div>
    </div>
  )
}

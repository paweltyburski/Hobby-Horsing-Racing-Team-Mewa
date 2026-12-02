import { useEffect, useState } from 'react'
import { api } from './api'
import Gull from './Gull'
import type { ProfileOptions } from './types'

type Props = {
  name: string
  /** Koniec powitania; saved = zapisano preferencje (App odświeża filtry). */
  onDone: (saved: boolean) => void
}

/** Po rejestracji: powitanie i dwa pytania (dzielnica, zainteresowania). Każdy krok można pominąć. */
export default function WelcomeModal({ name, onDone }: Props) {
  const [step, setStep] = useState(0)
  const [opts, setOpts] = useState<ProfileOptions | null>(null)
  const [district, setDistrict] = useState('')
  const [interests, setInterests] = useState<string[]>([])
  const [stepFree, setStepFree] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => { api.profileOptions().then(setOpts).catch(() => {}) }, [])

  async function finish() {
    setBusy(true); setErr(null)
    try {
      await api.putPreferences({ home_district: district || null, interests, step_free: stepFree })
      onDone(true)
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  return (
    <div className="modal" role="dialog" aria-label="Witaj w Mewie">
      <div className="modal__box welcome">
        {step > 0 && <div className="welcome__prog" aria-label={`Krok ${step} z 2`}><i className="on" /><i className={step === 2 ? 'on' : ''} /></div>}

        {step === 0 && (
          <>
            <div className="welcome__hero"><Gull size={150} variant="mono" /></div>
            <h2>Cześć, {name}!</h2>
            <p className="welcome__sub">Konto założone. Dwa krótkie pytania i Mewa ustawi podpowiedzi pod Ciebie.</p>
            <button className="cta" onClick={() => setStep(1)}>Zaczynamy</button>
            <button className="linkbtn welcome__skip" onClick={() => onDone(false)}>Pomiń, rozejrzę się sam(a)</button>
          </>
        )}

        {step === 1 && (
          <>
            <h2>Skąd zwykle ruszasz?</h2>
            <p className="welcome__sub">Pokażemy najpierw to, co blisko, a plan dnia zacznie się stąd.</p>
            <select className="pselect" value={district} aria-label="Dzielnica" onChange={e => setDistrict(e.target.value)}>
              <option value="">wybierz dzielnicę…</option>
              {(opts?.districts ?? []).map(d => <option key={d} value={d}>{d}</option>)}
            </select>
            <button className="cta" onClick={() => setStep(2)}>{district ? 'Dalej' : 'Pomiń'}</button>
          </>
        )}

        {step === 2 && (
          <>
            <h2>Co lubisz?</h2>
            <p className="welcome__sub">Wybierz kilka. Zmienisz to potem w profilu.</p>
            <div className="chips chips--wrap">
              {(opts?.interests ?? []).map(o => {
                const on = interests.includes(o.id)
                return <button type="button" key={o.id} className={on ? 'chip chip--on' : 'chip'} aria-pressed={on}
                  onClick={() => setInterests(v => (on ? v.filter(x => x !== o.id) : [...v, o.id]))}>{o.label}</button>
              })}
            </div>
            <button type="button" className="tgl" role="switch" aria-checked={stepFree} onClick={() => setStepFree(v => !v)}>
              <span><b>♿ Potrzebuję miejsc bez barier</b></span><span className="tgl__sw" aria-hidden="true" />
            </button>
            {err && <p className="err" role="alert">{err}</p>}
            <button className="cta" disabled={busy} onClick={finish}>{busy ? 'Zapisuję…' : 'Gotowe, pokaż Gdańsk'}</button>
            <button className="linkbtn welcome__skip" onClick={() => setStep(1)}>Wróć</button>
          </>
        )}
      </div>
    </div>
  )
}

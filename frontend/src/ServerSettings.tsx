import { useState } from 'react'
import { server } from './api'

/** Adres serwera Mewy w sieci Wi-Fi (Mac z backendem), np. http://192.168.1.20:8000. */
export default function ServerSettings({ onClose }: { onClose?: () => void }) {
  const [url, setUrl] = useState(server.url)
  const [state, setState] = useState<'idle' | 'testing' | 'ok' | 'fail'>('idle')

  async function check() {
    setState('testing')
    setState((await server.test(url)) ? 'ok' : 'fail')
  }

  return (
    <div className="modal" role="dialog" aria-label="Serwer Mewy">
      <div className="modal__box">
        {onClose && <button className="sheet__close" onClick={onClose} aria-label="Zamknij">✕</button>}
        <h2>Połącz z serwerem Mewy</h2>
        <p className="hint">Telefon i komputer z serwerem muszą być w tej samej sieci Wi-Fi. Adres pokazuje skrypt startowy na komputerze (np. http://192.168.1.20:8000).</p>
        <form className="form" onSubmit={e => { e.preventDefault(); check() }}>
          <label className="field"><span>Adres serwera</span>
            <input value={url} onChange={e => { setUrl(e.target.value); setState('idle') }} inputMode="url" autoCapitalize="off" autoCorrect="off" spellCheck={false} placeholder="http://192.168.1.20:8000" />
          </label>
          <div className="row">
            <button type="submit" className="chip" disabled={state === 'testing'}>{state === 'testing' ? 'Sprawdzam…' : 'Sprawdź połączenie'}</button>
            <button type="button" className="cta" disabled={state !== 'ok'} onClick={() => server.set(url)}>Zapisz i połącz</button>
          </div>
          {state === 'ok' && <p className="ok">✓ Serwer odpowiada.</p>}
          {state === 'fail' && <p className="err">Brak odpowiedzi. Sprawdź adres, czy telefon jest w tej samej sieci Wi-Fi i czy serwer działa.</p>}
        </form>
      </div>
    </div>
  )
}

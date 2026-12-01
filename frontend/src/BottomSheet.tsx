import { useEffect, useRef, useState, type ReactNode } from 'react'

export type Snap = 'peek' | 'half' | 'full'

/**
 * Karta wysuwana od dołu jak w Google Maps: uchylona, do połowy, na cały ekran.
 * Przeciąganie za uchwyt i nagłówek, dociąganie do najbliższego położenia (z uwzględnieniem szybkości).
 */
export default function BottomSheet({ className = '', snap, setSnap, bottom, peek, topReserve, header, children, onHeight, label }: {
  snap: Snap; setSnap: (s: Snap) => void
  bottom: number; peek: number; topReserve: number
  header: ReactNode; children?: ReactNode
  onHeight?: (h: number) => void
  label: string
  className?: string
}) {
  const [vh, setVh] = useState(window.innerHeight)
  useEffect(() => {
    const on = () => setVh(window.innerHeight)
    window.addEventListener('resize', on)
    return () => window.removeEventListener('resize', on)
  }, [])
  const H: Record<Snap, number> = {
    peek,
    half: Math.round(Math.max(peek + 120, vh * 0.5 - bottom)),
    full: Math.max(peek + 200, vh - topReserve - bottom),
  }
  const [drag, setDrag] = useState<number | null>(null)
  const st = useRef<{ y: number; h: number; t: number; lastY: number; lastT: number; moved: boolean } | null>(null)
  const h = drag ?? H[snap]

  useEffect(() => { onHeight?.(h) }, [h, onHeight])

  const down = (e: React.PointerEvent) => {
    if ((e.target as HTMLElement).closest('button, a, input, select, textarea')) return
    st.current = { y: e.clientY, h, t: e.timeStamp, lastY: e.clientY, lastT: e.timeStamp, moved: false }
    ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  }
  const move = (e: React.PointerEvent) => {
    const s = st.current
    if (!s) return
    const dy = s.y - e.clientY
    if (Math.abs(dy) > 4) s.moved = true
    s.lastY = e.clientY; s.lastT = e.timeStamp
    setDrag(Math.min(H.full, Math.max(peek * 0.8, s.h + dy)))
  }
  const up = (e: React.PointerEvent) => {
    const s = st.current
    st.current = null
    if (!s) return
    if (!s.moved) { setDrag(null); setSnap(snap === 'peek' ? 'half' : snap === 'half' ? 'full' : 'half'); return }
    const cur = Math.min(H.full, Math.max(peek, s.h + (s.y - e.clientY)))
    const vel = (s.y - e.clientY) / Math.max(1, e.timeStamp - s.t) // px/ms, dodatnia = w górę
    let target: Snap
    if (vel > 0.6) target = cur < H.half ? 'half' : 'full'
    else if (vel < -0.6) target = cur > H.half ? 'half' : 'peek'
    else target = (Object.keys(H) as Snap[]).reduce((a, b) => (Math.abs(H[b] - cur) < Math.abs(H[a] - cur) ? b : a))
    setDrag(null)
    setSnap(target)
  }

  return (
    <section className={`gsheet${drag != null ? ' is-drag' : ''} gsheet--${snap} ${className}`} style={{ height: h, bottom: `calc(${bottom}px + var(--safe-bar))` }} aria-label={label}>
      <div className="gsheet__drag" onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}>
        <span className="gsheet__grab" aria-hidden />
        {header}
      </div>
      <div className="gsheet__body" style={{ overflowY: snap === 'peek' && drag == null ? 'hidden' : 'auto' }}>{children}</div>
    </section>
  )
}

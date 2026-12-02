import { useId } from 'react'

// Geometria z brand/build.py (siatka 512). Zmieniasz znak? Zmień tam i przebuduj, potem skopiuj ścieżki tutaj.
const M = 'M83 317C99.7 290.5 135.3 254.6 175 254.6C213.7 254.6 233.1 279.6 256 314.8C278.9 279.6 298.3 254.6 337 254.6C376.7 254.6 412.3 290.5 429 317'
const M_SIMPLE = 'M74 295.63C91.57 264.36 129.02 222 170.79 222C211.5 222 231.91 251.5 256 293.04C280.09 251.5 300.5 222 341.21 222C382.98 222 420.43 264.36 438 295.63'
const line = { fill: 'none', strokeLinecap: 'round', strokeLinejoin: 'round' } as const

/**
 * Mewa: znak marki (brand/svg).
 * avatar: „M” w kole w kolorze `ring` (żółty; błękitny, gdy asystentka słucha). Czytelny od 16 px.
 * mono: wersja jednobarwna w kolorze `currentColor` (koło z wycięciem wokół „M”), np. na żółtym tle.
 */
export default function Gull({ size = 64, ring = '#ffce00', variant = 'avatar' }: { size?: number; ring?: string; variant?: 'avatar' | 'mono' }) {
  const mask = 'mewa-gap-' + useId().replace(/[^\w-]/g, '')
  if (variant === 'mono') {
    return (
      <svg viewBox="64 126 384 260" width={size} height={Math.round(size * 260 / 384)} aria-hidden="true" className="gull gull--mono">
        <mask id={mask} maskUnits="userSpaceOnUse" x="0" y="0" width="512" height="512">
          <rect width="512" height="512" fill="#fff" />
          <path d={M} stroke="#000" strokeWidth={78} {...line} />
        </mask>
        <circle cx="256" cy="256" r="128" fill="currentColor" mask={`url(#${mask})`} />
        <path d={M} stroke="currentColor" strokeWidth={34} {...line} />
      </svg>
    )
  }
  return (
    <svg viewBox="0 0 512 512" width={size} height={size} aria-hidden="true" className="gull">
      <circle cx="256" cy="256" r="256" fill={ring} />
      <path d={M_SIMPLE} stroke="#2d2c2b" strokeWidth={62} {...line} />
    </svg>
  )
}

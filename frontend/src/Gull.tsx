import { useId } from 'react'
import { GULL, GULL_FILL } from './gullPath'

// Znak: biała mewa w locie z ciemnym obrysem (brand/gull.path + gull-fill.path, siatka 512).
// Zmieniasz znak? Przebuduj brand/build.py, wygeneruje gullPath.ts.

/**
 * Mewa: znak marki.
 * avatar: mewa w kole; tło to gradient z logo albo kolor `ring` (np. błękitny, gdy asystentka słucha).
 * mono: sama sylwetka mewy w kolorze `currentColor`, np. na ekranie powitalnym.
 */
export default function Gull({ size = 64, ring, variant = 'avatar' }: { size?: number; ring?: string; variant?: 'avatar' | 'mono' }) {
  const gid = 'mewa-bg-' + useId().replace(/[^\w-]/g, '')
  if (variant === 'mono') {
    return (
      <svg viewBox="48 88 410 316" width={size} height={Math.round(size * 316 / 410)} aria-hidden="true" className="gull gull--mono">
        <path d={GULL} fill="currentColor" fillRule="evenodd" />
      </svg>
    )
  }
  return (
    <svg viewBox="0 0 512 512" width={size} height={size} aria-hidden="true" className="gull">
      {!ring && (
        <defs>
          <linearGradient id={gid} x1="0.2" y1="0" x2="0.8" y2="1">
            <stop offset="0" stopColor="#ffd000" /><stop offset="1" stopColor="#ff5a00" />
          </linearGradient>
        </defs>
      )}
      <circle cx="256" cy="256" r="256" fill={ring ?? `url(#${gid})`} />
      <g transform="translate(256 256) scale(0.92) translate(-250 -245)">
        <path d={GULL} fill="#2d2c2b" fillRule="evenodd" />
        <path d={GULL_FILL} fill="#fff" fillRule="evenodd" />
      </g>
    </svg>
  )
}

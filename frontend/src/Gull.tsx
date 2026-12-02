import { GULL } from './gullPath'

// Znak: mewa w locie (brand/gull.path, siatka 512). Zmieniasz znak? Przebuduj brand/build.py, wygeneruje gullPath.ts.

/**
 * Mewa: znak marki.
 * avatar: mewa w kole w kolorze `ring` (żółty; błękitny, gdy asystentka słucha). Linie pogrubione, żeby były czytelne w małych rozmiarach.
 * mono: sama mewa w kolorze `currentColor`, np. na ekranie powitalnym.
 */
export default function Gull({ size = 64, ring = '#ffce00', variant = 'avatar' }: { size?: number; ring?: string; variant?: 'avatar' | 'mono' }) {
  if (variant === 'mono') {
    return (
      <svg viewBox="60 100 380 290" width={size} height={Math.round(size * 290 / 380)} aria-hidden="true" className="gull gull--mono">
        <path d={GULL} fill="currentColor" fillRule="evenodd" />
      </svg>
    )
  }
  // im mniejszy awatar, tym grubsza linia (w jednostkach siatki 512)
  const thick = size <= 32 ? 22 : size <= 48 ? 16 : 10
  return (
    <svg viewBox="0 0 512 512" width={size} height={size} aria-hidden="true" className="gull">
      <circle cx="256" cy="256" r="256" fill={ring} />
      <g transform="translate(256 256) scale(0.9) translate(-248 -245)">
        <path d={GULL} fill="#2d2c2b" fillRule="evenodd" stroke="#2d2c2b" strokeWidth={thick} strokeLinejoin="round" />
      </g>
    </svg>
  )
}

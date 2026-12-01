/** Mewa: maskotka aplikacji (oryginalny rysunek SVG, styl Headspace: okrągła, łagodna). */
export default function Gull({ size = 64, ring = '#ffce00', wing = '#c6c1b9' }: { size?: number; ring?: string; wing?: string }) {
  return (
    <svg viewBox="0 0 80 80" width={size} height={size} aria-hidden="true" className="gull">
      <circle cx="40" cy="40" r="38" fill={ring} />
      <ellipse cx="38" cy="50" rx="21" ry="18" fill="#fff" />
      <circle cx="42" cy="32" r="15" fill="#fff" />
      <path d="M19 48c8-7 19-7 25 2-8 6-19 6-25-2z" fill={wing} />
      <circle cx="47" cy="29" r="2.8" fill="#2d2c2b" />
      <circle cx="48" cy="28" r=".9" fill="#fff" />
      <circle cx="41" cy="36" r="3" fill="#ffa1cc" opacity=".8" />
      <path d="M55 32l12 3.5-12 4z" fill="#f47d31" />
      <path d="M34 67v5M44 67v5" stroke="#f47d31" strokeWidth="3" strokeLinecap="round" />
    </svg>
  )
}

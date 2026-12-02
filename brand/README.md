# Mewa: marka

Znak (od 2.12, decyzja Pawła): biała mewa w locie z ciemnym obrysem na zaokrąglonym kwadracie z gradientem od żółtego do pomarańczowego (`#FFD000` → `#FF5A00`). Źródło: `reference/mewa-gull-source.webp`, obrys do wektora: `trace_gull.py` → `gull.path` (sylwetka) i `gull-fill.path` (białe wnętrze). Poprzedni znak („M” w kole) został w `reference/mewa-logo-sheet.png` tylko jako historia.

## Do prezentacji i filmu (gotowe pliki)

| Potrzebujesz | Plik |
|---|---|
| Logo z napisem, jasne tło | `svg/mewa-logo.svg`, `png/mewa-logo-1024.png`, `png/mewa-logo-2048.png` |
| Logo z napisem, ciemne tło | `svg/mewa-logo-white.svg`, `png/mewa-logo-white-*.png` |
| Logo jednobarwne ciemne | `svg/mewa-logo-ink.svg`, `png/mewa-logo-ink-*.png` |
| Sam znak | `svg/mewa-mark.svg`, `png/mewa-mark-1024.png` |
| Znak jednobarwny (np. na żółtym) | `svg/mewa-mark-mono-ink.svg`, `svg/mewa-mark-mono-white.svg` (+ PNG) |
| Ikona aplikacji | `svg/mewa-icon.svg`, `png/mewa-icon-1024.png` |
| Mały rozmiar (16–48 px) | `svg/mewa-mark-simple.svg` |

PNG mają przezroczyste tło. W Keynote/PowerPoint/Figma najlepiej wstawiać SVG.

## Kolory i font

| Nazwa | Hex | Użycie |
|---|---|---|
| Yellow | `#FFCE00` | awatar asystentki w aplikacji |
| Ink | `#2D2C2B` | mewa, napis, tekst |
| Cream | `#F9F4F2` | tło aplikacji i slajdów |
| Orange | `#F47D31` | akcent: „teraz”, oś czasu |
| Blue | `#0061EF` | przyciski, linki, plan dnia |
| Celeste | `#00A4FF` | asystentka słucha |

Font: **DM Sans** (Google Fonts), nagłówki Bold 700 z odstępem liter −0,02 em. Napis „mewa” zawsze małymi literami.

## Zasady

- Nie rozciągaj, nie obracaj, nie dodawaj cienia, gradientu ani obrysu.
- Na żółtym tle: wersja mono w kolorze Ink. Na ciemnym: wersja biała.
- Wokół logo zostaw margines co najmniej połowy wysokości koła.
- Poniżej 48 px używaj `mewa-mark-simple` (mewa powiększona na płaskim pomarańczowym tle).

## Przebudowa

```
python brand/build.py            # SVG, PNG, favicon, ikony PWA, Android, iOS, splash
python brand/build.py --svg-only # same SVG
```

Wymaga Pillow, fontTools oraz Edge lub Chrome (zmienna `BROWSER`). Znak to `gull.path` (obrys z `trace_gull.py`, wymaga `potracer` i `numpy`); `build.py` sam zapisuje go też do `frontend/src/gullPath.ts`, którego używa `Gull.tsx`.

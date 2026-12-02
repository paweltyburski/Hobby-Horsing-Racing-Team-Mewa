# Mewa: marka

Znak: żółte koło (słońce nad zatoką) i ciemne „M” jak mewa w locie. Wzorzec z Claude Design: `reference/mewa-logo-sheet.png`.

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
| Yellow | `#FFCE00` | koło znaku, tło ikony |
| Ink | `#2D2C2B` | „M”, napis, tekst |
| Cream | `#F9F4F2` | tło aplikacji i slajdów |
| Orange | `#F47D31` | akcent: „teraz”, oś czasu |
| Blue | `#0061EF` | przyciski, linki, plan dnia |
| Celeste | `#00A4FF` | asystentka słucha |

Font: **DM Sans** (Google Fonts), nagłówki Bold 700 z odstępem liter −0,02 em. Napis „mewa” zawsze małymi literami.

## Zasady

- Nie rozciągaj, nie obracaj, nie dodawaj cienia, gradientu ani obrysu.
- Na żółtym tle: wersja mono w kolorze Ink. Na ciemnym: wersja biała.
- Wokół logo zostaw margines co najmniej połowy wysokości koła.
- Poniżej 48 px używaj `mewa-mark-simple` („M” w całości w kole).

## Przebudowa

```
python brand/build.py            # SVG, PNG, favicon, ikony PWA, Android, iOS, splash
python brand/build.py --svg-only # same SVG
```

Wymaga Pillow, fontTools oraz Edge lub Chrome (zmienna `BROWSER`). Geometria znaku jest w stałych na początku `build.py`; po zmianie skopiuj ścieżki „M” do `frontend/src/Gull.tsx`.

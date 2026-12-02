"""Mewa: buduje wszystkie pliki marki z jednej geometrii.

    python brand/build.py            # SVG + PNG/ICO + ikony Android/iOS + splash
    python brand/build.py --svg-only # tylko SVG (bez przeglądarki)

Wzorzec: brand/reference/mewa-logo-sheet.png (Claude Design). Geometria znaku
została zmierzona z tego arkusza (siatka 512, IoU obrysu 0,96) i zapisana
poniżej jako stałe; nie ma tu żadnej bitmapy.

Wymagania: Python 3.11+, Pillow, fontTools; do rastrów Microsoft Edge albo
Google Chrome (ścieżkę można podać w zmiennej BROWSER). Font DM Sans (OFL)
pobiera się raz do brand/.cache/ (albo wskaż go zmienną MEWA_FONT).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
FRONT = REPO / 'frontend'

# --- kolory (z frontend/src/index.css) ---
YELLOW = '#FFCE00'
INK = '#2D2C2B'
CREAM = '#F9F4F2'
WHITE = '#FFFFFF'
CELESTE = '#00A4FF'

# --- geometria znaku, siatka 512 × 512 ---
DISC = (256, 256, 128)          # białe/żółte koło: cx, cy, r
STROKE = 34                     # grubość linii „M”
GAP = 22                        # szczelina wokół „M” w wersji mono
ICON_RADIUS = 115               # zaokrąglenie rogu ikony (~22,5%)
# „M”: dwa łuki skrzydeł; połówki są lustrzane względem x = 256
M_POINTS = [(83, 317), (99.7, 290.5), (135.3, 254.6), (175, 254.6),
            (213.7, 254.6), (233.1, 279.6), (256, 314.8),
            (278.9, 279.6), (298.3, 254.6), (337, 254.6),
            (376.7, 254.6), (412.3, 290.5), (429, 317)]
# Wersja uproszczona (16–32 px): „M” w całości wewnątrz koła r = 256
SIMPLE_STROKE = 62
SIMPLE_SCALE = (1.052, 1.18)     # rozciągnięcie „M” względem wierzchołków łuków
SIMPLE_PEAK_Y = 222
# Obszar znaku (koło + wystające końce „M”)
MARK_BOX = (64, 126, 384, 260)  # x, y, w, h

# --- logotyp (DM Sans Bold, opsz 14; pozycje liter zmierzone z arkusza) ---
FONT_URL = 'https://github.com/google/fonts/raw/main/ofl/dmsans/DMSans%5Bopsz,wght%5D.ttf'
WORD = 'mewa'
WORD_X = 576                     # lewa krawędź „m”
WORD_BASELINE = 366
WORD_XHEIGHT = 161.7
WORD_LETTER_X = [0, 289.7, 458.1, 716.4]  # lewa krawędź każdej litery od WORD_X


def fmt(v: float) -> str:
    return f'{v:.2f}'.rstrip('0').rstrip('.')


def m_path(points=M_POINTS) -> str:
    p = [f'{fmt(x)} {fmt(y)}' for x, y in points]
    return f'M{p[0]}C{p[1]} {p[2]} {p[3]}C{p[4]} {p[5]} {p[6]}C{p[7]} {p[8]} {p[9]}C{p[10]} {p[11]} {p[12]}'


def simple_points():
    sx, sy = SIMPLE_SCALE
    peak = M_POINTS[3][1]
    return [(256 + (x - 256) * sx, SIMPLE_PEAK_Y + (y - peak) * sy) for x, y in M_POINTS]


def stroke(d: str, color: str, width: float) -> str:
    return (f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{fmt(width)}" '
            'stroke-linecap="round" stroke-linejoin="round"/>')


def svg(view: tuple, body: str, title: str = 'Mewa') -> str:
    x, y, w, h = view
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{fmt(x)} {fmt(y)} {fmt(w)} {fmt(h)}" '
            f'role="img" aria-label="{title}">{body}</svg>\n')


def disc(fill: str) -> str:
    cx, cy, r = DISC
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}"/>'


def mark_color(disc_fill=YELLOW, ink=INK) -> str:
    return disc(disc_fill) + stroke(m_path(), ink, STROKE)


def mark_mono(color: str, mask_id: str = 'mewa-gap') -> str:
    cx, cy, r = DISC
    return (f'<mask id="{mask_id}" maskUnits="userSpaceOnUse" x="0" y="0" width="512" height="512">'
            f'<rect width="512" height="512" fill="#fff"/>{stroke(m_path(), "#000", STROKE + 2 * GAP)}</mask>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}" mask="url(#{mask_id})"/>'
            + stroke(m_path(), color, STROKE))


def mark_simple(disc_fill=YELLOW, ink=INK) -> str:
    return f'<circle cx="256" cy="256" r="256" fill="{disc_fill}"/>' + stroke(m_path(simple_points()), ink, SIMPLE_STROKE)


def icon(shape: str = 'rounded', bg: str = YELLOW, scale: float = 1.0) -> str:
    if shape == 'rounded':
        back = f'<rect width="512" height="512" rx="{ICON_RADIUS}" fill="{bg}"/>'
    elif shape == 'circle':
        back = f'<circle cx="256" cy="256" r="256" fill="{bg}"/>'
    elif shape == 'square':
        back = f'<rect width="512" height="512" fill="{bg}"/>'
    else:
        back = ''
    art = mark_color(WHITE)
    if scale != 1:
        art = f'<g transform="translate(256 256) scale({scale}) translate(-256 -256)">{art}</g>'
    return back + art


# --- logotyp ---
def font_path() -> Path:
    env = os.environ.get('MEWA_FONT')
    if env:
        return Path(env)
    cached = ROOT / '.cache' / 'DMSans-var.ttf'
    if not cached.exists():
        cached.parent.mkdir(parents=True, exist_ok=True)
        print('pobieram DM Sans (OFL) z github.com/google/fonts')
        urllib.request.urlretrieve(FONT_URL, cached)
    return cached


def word_path() -> tuple[str, float]:
    """Ścieżka napisu „mewa” w krzywych i jego prawa krawędź."""
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont

    font = instantiateVariableFont(TTFont(font_path()), {'opsz': 14, 'wght': 700})
    glyphs, cmap = font.getGlyphSet(), font.getBestCmap()
    bounds = {}
    for ch in WORD:
        bp = BoundsPen(glyphs)
        glyphs[cmap[ord(ch)]].draw(bp)
        bounds[ch] = bp.bounds
    k = WORD_XHEIGHT / bounds['w'][3]
    parts, right = [], 0.0
    for ch, dx in zip(WORD, WORD_LETTER_X):
        b = bounds[ch]
        ox = WORD_X + dx - b[0] * k
        pen = SVGPathPen(glyphs, ntos=lambda v: fmt(round(v, 2)))
        glyphs[cmap[ord(ch)]].draw(TransformPen(pen, (k, 0, 0, -k, ox, WORD_BASELINE)))
        parts.append(pen.getCommands())
        right = ox + b[2] * k
    return ''.join(parts), right


def logo(word_d: str, right: float, mark: str, text_color: str) -> str:
    # „mewa” nie ma wydłużeń górnych ani dolnych: wysokość wyznacza koło znaku
    view = (MARK_BOX[0], MARK_BOX[1], right + 6 - MARK_BOX[0], MARK_BOX[3])
    return svg(view, mark + f'<path d="{word_d}" fill="{text_color}"/>')


def build_svgs() -> dict[str, str]:
    word_d, right = word_path()
    out = {
        'mewa-mark': svg(MARK_BOX, mark_color()),
        'mewa-mark-simple': svg((0, 0, 512, 512), mark_simple()),
        'mewa-mark-mono-ink': svg(MARK_BOX, mark_mono(INK)),
        'mewa-mark-mono-white': svg(MARK_BOX, mark_mono(WHITE)),
        'mewa-icon': svg((0, 0, 512, 512), icon('rounded')),
        'mewa-icon-circle': svg((0, 0, 512, 512), icon('circle')),
        'mewa-icon-square': svg((0, 0, 512, 512), icon('square')),
        'mewa-icon-maskable': svg((0, 0, 512, 512), icon('square')),
        'mewa-logo': logo(word_d, right, mark_color(), INK),
        'mewa-logo-ink': logo(word_d, right, mark_mono(INK), INK),
        'mewa-logo-white': logo(word_d, right, mark_mono(WHITE), WHITE),
    }
    (ROOT / 'svg').mkdir(exist_ok=True)
    for name, content in out.items():
        (ROOT / 'svg' / f'{name}.svg').write_text(content, encoding='utf-8')
    # frontend: favicon w wersji uproszczonej, ikona aplikacji
    (FRONT / 'public' / 'favicon.svg').write_text(out['mewa-mark-simple'], encoding='utf-8')
    (FRONT / 'public' / 'icon.svg').write_text(out['mewa-icon'], encoding='utf-8')
    (FRONT / 'public' / 'logo.svg').write_text(out['mewa-logo'], encoding='utf-8')
    return out


# --- rastry ---
def browser() -> str:
    candidates = [os.environ.get('BROWSER', ''),
                  r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
                  r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
                  r'C:\Program Files\Google\Chrome\Application\chrome.exe',
                  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
                  shutil.which('google-chrome') or '', shutil.which('chromium') or '']
    for c in candidates:
        if c and Path(c).exists():
            return c
    sys.exit('Nie znaleziono Edge ani Chrome: ustaw zmienną BROWSER.')


class Renderer:
    def __init__(self):
        self.exe = browser()
        self.tmp = Path(tempfile.mkdtemp(prefix='mewa-brand-'))
        self.n = 0

    def png(self, svg_text: str, w: int, h: int, bg: str | None = None, box: tuple | None = None):
        """SVG → obraz Pillow w rozmiarze w×h. box = (x, y, bw, bh) w pikselach, gdzie wstawić grafikę."""
        from PIL import Image
        self.n += 1
        bx, by, bw, bh = box or (0, 0, w, h)
        sized = svg_text.replace('<svg ', '<svg width="100%" height="100%" ', 1)
        page = (f'<!doctype html><html><body style="margin:0;background:{bg or "transparent"};overflow:hidden">'
                f'<div style="position:absolute;left:{bx}px;top:{by}px;width:{bw}px;height:{bh}px">'
                f'{sized}</div></body></html>')
        html = self.tmp / f'{self.n}.html'
        out = self.tmp / f'{self.n}.png'
        html.write_text(page, encoding='utf-8')
        subprocess.run([self.exe, '--headless=new', '--disable-gpu', '--hide-scrollbars',
                        '--force-device-scale-factor=1', '--default-background-color=00000000',
                        f'--window-size={w},{h}', f'--screenshot={out}', html.as_uri()],
                       check=True, capture_output=True, timeout=60)
        with Image.open(out) as im:
            im.load()
            img = im.convert('RGBA')
        if img.size != (w, h):
            raise RuntimeError(f'zrzut ma {img.size}, oczekiwano {(w, h)}')
        return img

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


def build_rasters(s: dict[str, str]) -> None:
    from PIL import Image
    r = Renderer()
    try:
        big = lambda name, size: r.png(s[name], size, size)

        # brand/png: do slajdów i filmu
        png = ROOT / 'png'
        png.mkdir(exist_ok=True)
        for name in ('mewa-logo', 'mewa-logo-ink', 'mewa-logo-white'):
            x, y, w, h = map(float, s[name].split('viewBox="')[1].split('"')[0].split())
            for width in (1024, 2048):
                r.png(s[name], width, round(width * h / w)).save(png / f'{name}-{width}.png', optimize=True)
        for name in ('mewa-mark', 'mewa-mark-mono-ink', 'mewa-mark-mono-white'):
            r.png(s[name], 1024, round(1024 * MARK_BOX[3] / MARK_BOX[2])).save(png / f'{name}-1024.png', optimize=True)
        big('mewa-icon', 1024).save(png / 'mewa-icon-1024.png', optimize=True)

        # web / PWA
        pub = FRONT / 'public'
        simple = big('mewa-mark-simple', 256)
        simple.save(pub / 'favicon.ico', format='ICO', sizes=[(16, 16), (32, 32), (48, 48)])
        square = big('mewa-icon-square', 1024)
        square.convert('RGB').resize((180, 180), Image.LANCZOS).save(pub / 'apple-touch-icon.png', optimize=True)
        rounded = big('mewa-icon', 1024)
        for size in (192, 512):
            rounded.resize((size, size), Image.LANCZOS).save(pub / f'icon-{size}.png', optimize=True)
        square.convert('RGB').resize((512, 512), Image.LANCZOS).save(pub / 'icon-maskable-512.png', optimize=True)

        # Android
        res = FRONT / 'android/app/src/main/res'
        circle = big('mewa-icon-circle', 1024)
        # warstwa pierwszoplanowa ikony adaptacyjnej: 108 dp, widoczne ~72 dp w środku
        fg = r.png(svg((-128, -128, 768, 768), mark_color(WHITE)), 1296, 1296)
        for dpi, scale in (('mdpi', 1), ('hdpi', 1.5), ('xhdpi', 2), ('xxhdpi', 3), ('xxxhdpi', 4)):
            n = round(48 * scale)
            rounded.resize((n, n), Image.LANCZOS).save(res / f'mipmap-{dpi}/ic_launcher.png', optimize=True)
            circle.resize((n, n), Image.LANCZOS).save(res / f'mipmap-{dpi}/ic_launcher_round.png', optimize=True)
            f = round(108 * scale)
            fg.resize((f, f), Image.LANCZOS).save(res / f'mipmap-{dpi}/ic_launcher_foreground.png', optimize=True)

        # splash: znak na kremowym tle (Android: wszystkie rozmiary, iOS: 2732²)
        def splash(path: Path, w: int, h: int):
            mw = round(min(w, h) * 0.42)
            mh = round(mw * MARK_BOX[3] / MARK_BOX[2])
            img = r.png(s['mewa-mark'], w, h, bg=CREAM, box=((w - mw) // 2, (h - mh) // 2, mw, mh))
            img.convert('RGB').save(path, optimize=True)

        for p in sorted(res.glob('drawable*/splash.png')):
            with Image.open(p) as old:
                size = old.size
            splash(p, *size)
        ios = FRONT / 'ios/App/App/Assets.xcassets'
        for p in sorted((ios / 'Splash.imageset').glob('splash-2732x2732*.png')):
            splash(p, 2732, 2732)
        # iOS: ikona bez przezroczystości, system sam zaokrągla rogi
        square.convert('RGB').save(ios / 'AppIcon.appiconset/AppIcon-512@2x.png', optimize=True)
    finally:
        r.close()


def main() -> None:
    s = build_svgs()
    print(f'SVG: {len(s)} plików w brand/svg')
    if '--svg-only' not in sys.argv:
        build_rasters(s)
        print('PNG/ICO: brand/png, frontend/public, Android mipmap/splash, iOS AppIcon/Splash')


if __name__ == '__main__':
    main()

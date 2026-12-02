"""Obrys mewy z brand/reference/mewa-gull-source.webp do ścieżek SVG w siatce 512.

gull.path: cała sylwetka (biała mewa z czarnym obrysem razem), rysowana kolorem Ink;
gull-fill.path: białe wnętrze, rysowane na sylwetce. Grubość obrysu wynika z różnicy obu ścieżek.

pip install potracer numpy pillow; python brand/trace_gull.py
"""
from pathlib import Path
import numpy as np, potrace
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'reference/mewa-gull-source.webp'
X0, Y0, X1, Y1 = 201, 206, 823, 819   # pomarańczowy kwadrat na obrazie 1024 × 1024
K = 4                                  # nadpróbkowanie dla gładszego obrysu
INSET = 60                             # pomija zaokrąglone rogi kwadratu


def trace(mask: np.ndarray) -> str:
    plist = potrace.Bitmap(~mask).trace(turdsize=60, alphamax=1.1, opticurve=True, opttolerance=0.3)
    s = 512 / ((X1 - X0) * K)
    f = lambda p: f'{p.x * s:.1f} {p.y * s:.1f}'
    d = []
    for c in plist:
        d.append('M' + f(c.start_point))
        for seg in c.segments:
            d.append('L' + f(seg.c) + 'L' + f(seg.end_point) if seg.is_corner
                     else 'C' + f(seg.c1) + ' ' + f(seg.c2) + ' ' + f(seg.end_point))
        d.append('Z')
    return ''.join(d)


def main() -> None:
    im = Image.open(SRC).convert('RGB').crop((X0, Y0, X1, Y1))
    im = im.resize((im.width * K, im.height * K), Image.LANCZOS)
    a = np.asarray(im).astype(int)
    inner = np.zeros(a.shape[:2], bool)
    m = INSET * K
    inner[m:-m, m:-m] = True
    dark = (a.max(axis=2) < 110) & inner          # czarny obrys (cień jest pomarańczowy, nie wchodzi)
    white = (a.min(axis=2) > 200) & inner
    sil = np.asarray(Image.fromarray(((dark | white) * 255).astype('uint8')).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))) > 127
    for name, mask in (('gull.path', sil), ('gull-fill.path', white)):
        d = trace(mask)
        (ROOT / name).write_text(d)
        print(name, len(d), 'znaków')


if __name__ == '__main__':
    main()

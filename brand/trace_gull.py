"""Obrys mewy z brand/reference/mewa-gull-source.webp do brand/gull.path (ścieżka SVG w siatce 512).

pip install potracer numpy pillow; python brand/trace_gull.py
"""
from pathlib import Path
import numpy as np, potrace
from PIL import Image
ROOT = Path(__file__).resolve().parent
src, out = ROOT / 'reference/mewa-gull-source.webp', ROOT / 'gull.path'
im = Image.open(src).convert('L')
x0, y0, x1, y1 = 201, 205, 822, 819  # żółty kwadrat na obrazie 1024 × 1024
crop = im.crop((x0, y0, x1, y1))
K = 4  # nadpróbkowanie dla gładszego obrysu
crop = crop.resize((crop.width * K, crop.height * K), Image.LANCZOS)
a = np.array(crop) < 110
m = 60 * K
inner = np.zeros_like(a); inner[m:-m, m:-m] = True
a = a & inner
bm = potrace.Bitmap(~a)
plist = bm.trace(turdsize=40, alphamax=1.1, opticurve=True, opttolerance=0.3)
s = 512 / ((x1 - x0) * K)
f = lambda p: f'{p.x*s:.1f} {p.y*s:.1f}'
d = []
for c in plist:
    d.append('M' + f(c.start_point))
    for seg in c.segments:
        if seg.is_corner:
            d.append('L' + f(seg.c) + 'L' + f(seg.end_point))
        else:
            d.append('C' + f(seg.c1) + ' ' + f(seg.c2) + ' ' + f(seg.end_point))
    d.append('Z')
open(out, 'w').write(''.join(d))
print(len(plist), 'konturów,', len(''.join(d)), 'znaków')

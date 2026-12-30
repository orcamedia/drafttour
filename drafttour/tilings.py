"""Tiles in two colours: a checkerboard, and cement tiles with petals, stars and other shapes. viewer/tilings.json has them, which tools/tilings.py makes.

A plan gives a finish of such a kind two colours, color and second. For the tour, the pictures and the 3D file it becomes one from a photo, whose
picture is made here: laid() gives that finish, with the average as its colour, so that it throws the right light on what is around it.
editor/tilings.js does the same in the editor: keep the two alike.
"""
import base64
import functools
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw

KINDS = json.loads((Path(__file__).parent / 'viewer/tilings.json').read_text(encoding='utf-8'))
JOINT, SIDE, FINE = '#9b968c', 512, 4                      # the colour of the joints, pixels of a repeat, and how much larger it is drawn

light = lambda v: v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
seen = lambda v: v * 12.92 if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055
rgb = lambda c: [light(int(c[k:k + 2], 16) / 255) for k in (1, 3, 5)]
byte = lambda v: int(255 * seen(min(1, max(0, v))) + .5)


SURFACE = 'roughness', 'metalness', 'relief', 'normal', 'roughness_map'      # how rough or shiny it is stays with it


def laid(s):
    """The finish of a surface as the tour shows it. Any other kind stays as it is."""
    q = KINDS.get(s.get('kind')) if s else None
    if not q: return s
    a, b = str(s.get('color', q['color'])).lower(), str(s.get('second', q['second'])).lower()
    mean = [sum(v * w for v, w in zip(three, q['share'])) for three in zip(rgb(a), rgb(b), rgb(JOINT))]
    return dict({k: s[k] for k in SURFACE if k in s}, kind=f'{s["kind"]} {a} {b}', color='#' + ''.join(f'{byte(v):02x}' for v in mean), scale=s.get('scale', q['size']), rotation=s.get('rotation', 0))


def family(kind):
    """The kind in tilings.json of a finish that laid() gave, or None."""
    name = kind.split(' ')[0] if isinstance(kind, str) else None
    return name if name in KINDS and name != kind else None


@functools.lru_cache(64)
def picture(kind):
    """Such a finish as photofinish.pictures gives the others: the picture says how each spot differs from the average colour."""
    name, a, b = kind.split(' ')
    q, first, second, joint = KINDS[name], rgb(a), rgb(b), rgb(JOINT)
    color = laid(dict(kind=name, color=a, second=b))['color']; mean = [max(v, 1e-4) for v in rgb(color)]
    tones = {t: [v / m for v, m in zip(joint if t < 0 else [x + (y - x) * t for x, y in zip(first, second)], mean)] for t in {0, *(t for t, _, _ in q['shapes'])}}
    gain = max(v for tone in tones.values() for v in tone)
    paint = {t: tuple(byte(v / gain) for v in tone) for t, tone in tones.items()}
    big = SIDE * FINE; image = Image.new('RGB', (big, big), paint[0]); pen = ImageDraw.Draw(image)
    for t, ring, at in q['shapes']:
        for x, y in at: pen.polygon([((u + x) * big, (v + y) * big) for u, v in ring], fill=paint[t])
    out = io.BytesIO(); image.resize((SIDE, SIDE), Image.BOX).save(out, 'WEBP', lossless=True, method=4)
    return dict(name=q['name'], like=q['like'], color=color, size=q['size'], gain=round(gain, 4), rough=q['rough'], map='data:image/webp;base64,' + base64.b64encode(out.getvalue()).decode())

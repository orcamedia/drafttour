"""Finishes from photos: herringbone, terrazzo, linen and others, and zellige and coral stone, which tools/zellige.py and tools/coral.py draw. viewer/photos has their pictures, which
tools/photofinish.py made, and photos.json says of each

    name    what people call it
    like    which of the drawn finishes it is a kind of. What knows only those, such as the sales plan, treats it as one
    color   its colour when the plan gives none. Any other colour goes too: a picture only says how each spot differs from the average
    size    metres of one repeat
    gain    what the colour is multiplied by, so that the average of the picture comes out as the colour
    rough   how rough it is, and sheen, how much it shines at a flat angle, as cloth does
"""
import base64
import functools
import json
from pathlib import Path

from . import tilings

FOLDER = Path(__file__).parent / 'viewer/photos'
KINDS = json.loads((FOLDER / 'photos.json').read_text(encoding='utf-8'))


def family(kind):
    """The drawn finish that this one is a kind of: wood for herringbone."""
    return (KINDS | tilings.KINDS)[kind]['like'] if isinstance(kind, str) and kind in KINDS | tilings.KINDS else kind


def called(kind):
    """What people call it, or None for a drawn finish."""
    return (KINDS | tilings.KINDS).get(kind, {}).get('name')


@functools.lru_cache(None)
def _picture(file):
    return 'data:image/webp;base64,' + base64.b64encode((FOLDER / file).read_bytes()).decode() if (FOLDER / file).exists() else None


def pictures(kinds=None):
    """What finishes.js, glb.js and the renderers need, of these kinds or of all."""
    out = {}
    for kind, q in KINDS.items():
        if kinds is not None and kind not in kinds: continue
        out[kind] = {k: q[k] for k in ('name', 'like', 'color', 'size', 'gain', 'rough')} | dict(map=_picture(f'{kind}.webp')) | ({'deep': q['deep'], 'height': _picture(f'{kind}-height.webp')} if 'deep' in q else {})
        if bumps := _picture(f'{kind}-bumps.webp'): out[kind]['bumps'] = bumps
    return out | {kind: tilings.picture(kind) for kind in sorted(kinds or (), key=str) if tilings.family(kind)}


# What a part of a piece of furniture can be made of. Not herringbone, which is laid on floors, and not limewash
FABRICS = [kind for kind, q in KINDS.items() if q['like'] == 'carpet']
WOODS, STONES = ['oak_planks', 'walnut_veneer'], [kind for kind, q in KINDS.items() if q['like'] == 'marble']
COVERS = [*FABRICS, *WOODS, *STONES]
CABINETS = [*WOODS, *STONES]                            # and the fronts, worktop, splashback and plinth of a run of cabinets
TILED = ('worktop', 'splashback')                       # the parts of a run that can have tiles as well
TOPS = [*CABINETS, *(kind for kind, q in KINDS.items() if q['like'] == 'tile')]


def cloth(opts):
    """What each part of a piece of furniture is made of, as the finish of a floor is written: {'fabric': {kind, color, scale, rotation}}, with grain when
    it runs along the boards. A piece with a colour of its own for that part keeps it, and otherwise it has the colour of the photo."""
    p = opts.get('parametric') or {}
    colors = dict(body=p['color'], top=p['top_color']) if 'fronts' in p else opts.get('colors') or opts.get('fronts') or {}
    return {part: dict(kind=kind, color=colors.get(part, KINDS[kind]['color']), scale=KINDS[kind]['size'], rotation=0, **({'grain': 1} if kind in WOODS else {})) for part, kind in opts['finishes'].items()}


def door(d):
    """What a door is made of, with its frame, for the tour and the pictures: cloth when it is wood or stone, paint when it only has a colour."""
    if d.finish: return dict(cloth=cloth(dict(finishes=dict(door=d.finish), colors=dict(door=d.color) if d.color else {}))['door'])
    if 'frame' in getattr(d, 'took', ()) and d.trim.get('c'): return dict(paint=d.trim['c'])      # a glass door in the style of the plan: the frame around it too
    return dict(paint=d.color) if d.color else {}


def used(floors, outside=None):
    """The kinds that these floors and the outer walls show, as web.data has them: only their pictures go into a tour."""
    specs = [(outside or {}).get('walls'), *[s for f in floors for s in (*(f.get('finishes') or {}).values(), *(r.get('finish') for r in f['rooms']), *(w.get('finish') for w in f.get('wallFinishes') or []), *(s for i in f.get('items') or [] for s in (i.get('cloth') or {}).values()), *(d.get('cloth') for d in f.get('doors') or []))]]
    return {s['kind'] for s in specs if s and (s.get('kind') in KINDS or tilings.family(s.get('kind')))}

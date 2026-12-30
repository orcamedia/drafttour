"""What hangs on the front of a shop or a cafe: canopies, awnings and fold-up shutters, and signs in letters of their own.

Both hang on the outside of a wall. They are in the tour, in the calculated light and on the plan, and nobody walks into them. editor/shopfront.js
has the same rules, and viewer/scene.js draws them. The letters come from viewer/letters.json, which tools/letters.py makes.
"""
import functools
import json
import re
from pathlib import Path
from types import SimpleNamespace as NS

KINDS = {                                                  # what Studio calls it, how thick it is, how much lower its front is, its colour
    'slab': ('Flat canopy', 150, 0, '#f1efe9'),
    'slats': ('Timber slats', 90, 0, '#a67c52'),
    'awning': ('Awning', 200, 450, '#2f4a3c'),
    'shutter': ('Fold-up shutter', 40, 0, '#a67c52'),
}
FACES = ('down', 'right', 'up', 'left')                    # where the front looks on the plan
LIT = dict(front='Its face glows', behind='It glows on the wall behind it')
WEIGHTS = dict(bold='Bold', regular='Regular')
SIGN = dict(depth=40, weight='bold', color='#1d1d1e')
LIMITS = dict(height=(0, 20000), thickness=(20, 1000), drop=(-3000, 3000), size=(40, 3000), depth=(2, 500), long=(300, 60000), reach=(100, 6000))
LONGEST, HEAD = 40, 2000                                   # letters in one sign, and the height under which people hit their head


@functools.cache
def letters():
    return json.loads((Path(__file__).parent / 'viewer/letters.json').read_text(encoding='utf-8'))


def width(text, size, weight='bold'):
    """How long the sign is, in mm."""
    return sum(letters()[weight][c][0] for c in text) * size / 1000


def outline(s):
    """The sign on the plan, as [left, top, right, bottom]."""
    (x, d), half, far = s.at, s.w / 2 + (s.size * .35 if s.board else 0), s.depth + (40 if s.lit == 'behind' else 20)
    return {'down': [x - half, d, x + half, d + far], 'up': [x - half, d - far, x + half, d], 'right': [x, d - half, x + far, d + half], 'left': [x - far, d - half, x, d + half]}[s.face]


def read(raw, m, keys, nums, bad):
    """Put the canopies and the signs of a floor into m. What is wrong goes into bad."""
    m.canopies, m.signs = [], []
    colour = lambda v: isinstance(v, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', v)

    def fits(o, w, names):
        for k in names:
            low, high = LIMITS[k]
            if type(o[k]) not in (int, float) or not low <= o[k] <= high: bad.append(f'{w}: {k} must be from {low} to {high} mm'); return False
        return True

    for i, o in enumerate(raw.get('canopies') or []):
        w = f'canopy {i + 1}'
        if not keys(o, 'canopy', w, ('at', 'face', 'height')) or not nums(o['at'], 4, f'{w}.at'): continue
        kind = o.get('kind', 'slab')
        if kind not in tuple(KINDS): bad.append(f'{w}: kind must be one of {", ".join(KINDS)}'); continue
        if o['face'] not in FACES: bad.append(f'{w}: face must be one of {", ".join(FACES)}. It is where its front looks'); continue
        a, b, c, d = o['at']; _, thick, drop, color = KINDS[kind]
        long, reach = (c - a, d - b) if o['face'] in ('up', 'down') else (d - b, c - a)
        q = dict(height=o['height'], thickness=o.get('thickness', thick), drop=o.get('drop', drop), long=long, reach=reach)
        if not LIMITS['long'][0] <= long <= LIMITS['long'][1]: bad.append(f'{w}: it must be {LIMITS["long"][0]} to {LIMITS["long"][1]} mm long, and at is [left, top, right, bottom]'); continue
        if not LIMITS['reach'][0] <= reach <= LIMITS['reach'][1]: bad.append(f'{w}: it must stand out {LIMITS["reach"][0]} to {LIMITS["reach"][1]} mm from the wall, and at is [left, top, right, bottom]'); continue
        if not fits(q, w, ('height', 'thickness', 'drop')): continue
        front = q['height'] - q['drop'] - (q['thickness'] if kind == 'awning' else 0)
        if front < 0: bad.append(f'{w}: its front would be below the floor. Make height larger or drop smaller'); continue
        if wrong := next((k for k in ('color', 'stripe') if k in o and not colour(o[k])), None): bad.append(f'{w}: {wrong} needs to be written like "#2f4a3c"'); continue
        if 'stripe' in o and kind != 'awning': bad.append(f'{w}: only an awning has a stripe'); continue
        if min(q['height'], front) < HEAD: m.warnings.append(f'{w}: its lowest part is {min(q["height"], front):g} mm above the floor, so people can hit their head on it')
        m.canopies.append(NS(at=o['at'], face=o['face'], kind=kind, height=q['height'], thick=q['thickness'], drop=q['drop'], color=o.get('color', color).lower(), stripe=o['stripe'].lower() if 'stripe' in o else None))
    for i, o in enumerate(raw.get('signs') or []):
        w = f'sign {i + 1}'
        if not keys(o, 'sign', w, ('text', 'at', 'face', 'height', 'size')) or not nums(o['at'], 2, f'{w}.at'): continue
        text, weight = o['text'], o.get('weight', SIGN['weight'])
        if isinstance(text, (int, float)) and not isinstance(text, bool): text = str(text)      # a house number
        if not isinstance(text, str) or not text.strip() or len(text) > LONGEST: bad.append(f'{w}: text must be 1 to {LONGEST} letters'); continue
        if weight not in tuple(WEIGHTS): bad.append(f'{w}: weight must be one of {", ".join(WEIGHTS)}'); continue
        if lost := sorted({c for c in text if c not in letters()[weight]}): bad.append(f'{w}: there is no letter for {" ".join(lost)}. Signs can use the letters of European languages in Latin script, numbers and common signs'); continue
        if o['face'] not in FACES: bad.append(f'{w}: face must be one of {", ".join(FACES)}. It is where the letters look'); continue
        if o.get('lit') not in (None, *LIT): bad.append(f'{w}: lit must be one of {", ".join(LIT)}. Leave it out for a sign without light'); continue
        if wrong := next((k for k in ('color', 'board') if k in o and not colour(o[k])), None): bad.append(f'{w}: {wrong} needs to be written like "#1d1d1e"'); continue
        q = dict(height=o['height'], size=o['size'], depth=o.get('depth', SIGN['depth']))
        if not fits(q, w, q): continue
        m.signs.append(NS(text=text, at=o['at'], face=o['face'], weight=weight, lit=o.get('lit'), color=o.get('color', SIGN['color']).lower(), board=o['board'].lower() if 'board' in o else None, w=round(width(text, q['size'], weight), 1), **q))


def data(m):
    """What the tour draws. Only the letters in use go along."""
    out, used = {}, {}
    if m.canopies: out['canopies'] = [{k: v for k, v in vars(c).items() if v is not None} for c in m.canopies]
    if m.signs:
        out['signs'] = [{k: v for k, v in vars(s).items() if v is not None} for s in m.signs]
        for s in m.signs: used.setdefault(s.weight, set()).update(s.text)
        out['letters'] = {k: {c: letters()[k][c] for c in sorted(v)} for k, v in sorted(used.items())}
    return out

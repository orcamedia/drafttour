"""An indoor shower: a level floor with a drain, a rain head, a hand shower and glass. Its sides are as you see it from the front."""
import re

SIDES = 'front', 'left', 'right'
METALS = 'chrome', 'black', 'brass'
OPEN = 1200                                               # from this width it is a walk-in: fixed glass, and a way in beside it


def parts(w, o):
    """Where its pieces are, in mm from the middle. panel, door: from and to along the front. head: where you stand. As showerParts in viewer/scene.js."""
    glass, k = o.get('glass', ['front']), -1 if o.get('opening') == 'left' else 1
    out = dict(glass=glass, head=0, panel=None, door=None, hinge=k * w / 2)
    if w >= OPEN:
        out['head'] = -k * (w / 2 - min(500, w * .32))
        if 'front' in glass: out['panel'] = sorted((-k * w / 2, k * (w / 2 - min(700, max(500, w * .45)))))
    elif 'front' in glass:                                 # a door, with a fixed strip beside it when there is room for one
        edge = k * (w / 2 - (700 if w > 800 else w))
        out['door'] = sorted((edge, k * w / 2))
        if w > 800: out['panel'] = sorted((-k * w / 2, edge))
    return out


def mark(o):
    """Its settings in the name of a block: _GFL, then O for a way in at the left, and TBL or TBR for black or brass taps."""
    return '_G' + (''.join(s[0] for s in o.get('glass', ['front'])).upper() or 'N') + ('_O' if o.get('opening') else '') + (f'_T{o["metal"][:2].upper()}' if o.get('metal') else '')


def written(name):
    """The settings of such a name, as the plan writes them."""
    q = re.search(r'_G([FLRN]+)(_O)?(?:_T(BL|BR))?(?:$|\$)', name)
    if not q: return ''
    sides = [s for s in SIDES if s[0].upper() in q[1]]
    return ('' if sides == ['front'] else f', glass: [{", ".join(sides)}]' if sides else ', glass: none') + (', opening: left' if q[2] else '') + (f', metal: {dict(BL="black", BR="brass")[q[3]]}' if q[3] else '')

"""Openings with a curved top: doors, windows, and passages without a door.

arch is the shape of the top, and rise how high the curve is, in mm. The top of the opening stays the highest point of the arch.
The tour draws the curve from arch() in viewer/scene.js. height() here has the same sums, for the area of a finish beside it.
"""
import math

SHAPES = dict(round='half a circle, or half an oval with another rise', shallow='a flat curve', pointed='two curves that meet in a point', corners='a flat top with round corners')
LEAST, STANDING = 20, 1000                                # the smallest rise, and how high the straight sides of a door have to be


def usual(shape, wide):
    return round({'round': wide / 2, 'shallow': wide / 6, 'pointed': wide * .75, 'corners': min(200, wide / 2)}[shape], 1)


def limits(shape, wide):
    return (wide / 2 if shape == 'pointed' else LEAST), (wide / 2 if shape in ('shallow', 'corners') else wide)


def read(o, wide, high, door, where, bad):
    """The arch of an opening that is wide by high mm, or None."""
    if 'arch' not in o:
        if 'rise' in o: bad.append(f'{where}: rise belongs to an arch. Add arch: ' + ' or '.join(SHAPES))
        return None
    shape, before = o['arch'], len(bad)
    if not isinstance(shape, str) or shape not in SHAPES: bad.append(f'{where}: arch must be ' + ' or '.join(f'{k} ({t})' for k, t in SHAPES.items())); return None
    rise = o.get('rise', usual(shape, wide)); low, most = limits(shape, wide)
    if isinstance(rise, bool) or not isinstance(rise, (int, float)) or not low - .1 <= rise <= most + .1: bad.append(f'{where}: the rise of this arch must be from {low:g} to {most:g}')
    elif high - rise < (STANDING if door else 0): bad.append(f'{where}: an arch that rises {rise:g} leaves {high - rise:g} for its straight sides' + (f', and a door needs {STANDING}' if door else '') + '. Give it less rise, or make the opening higher')
    return dict(shape=shape, rise=rise) if len(bad) == before else None


def height(arch, wide, u):
    """How far the curve is above the straight sides, u mm from one side."""
    r, a = arch['rise'], wide / 2
    x = min(abs(u - a), a)
    if arch['shape'] == 'round': return r * math.sqrt(max(0, 1 - (x / a) ** 2))
    if arch['shape'] == 'shallow': R = (a * a + r * r) / (2 * r); return math.sqrt(max(0, R * R - x * x)) - R + r
    if arch['shape'] == 'pointed': R = (a * a + r * r) / (2 * a); return math.sqrt(max(0, R * R - (x + R - a) ** 2))
    d = a - x
    return r if d >= r else math.sqrt(max(0, r * r - (r - d) ** 2))

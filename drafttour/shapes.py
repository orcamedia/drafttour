"""Windows and openings that are not a rectangle: a circle, a triangle, an L, or an outline of your own.

shape is one of SHAPES, or a list of points [across, up], as you see it from inside the room. They are stretched to fill the opening, so in mm from
its lower left corner they stay as they are. at, sill and head are the rectangle around it. The wall in that rectangle, outside the outline, is there as usual.
editor/windowshapes.js has the same sums: keep the two alike. cells() of the tour is in viewer/scene.js.
"""
import math
from shapely.geometry import Polygon, box

SHAPES = dict(oval='a circle, or an oval when it is not as wide as it is high', triangle='a triangle', slope_left='a sloped top, higher on the left', slope_right='a sloped top, higher on the right',
              diamond='a diamond', hexagon='six sides', octagon='eight sides', quarter_left='a quarter of a circle, high on the left', quarter_right='a quarter of a circle, high on the right',
              l_left='an L: low, and high on the left', l_right='an L: low, and high on the right', l_top_left='an L upside down: along the top, and down on the left', l_top_right='an L upside down: along the top, and down on the right')
MOST, ROUND, WIDE = 40, 48, 45                             # points of an own outline, steps around an oval, and the usual frame in mm
FLIP = dict(slope_right='slope_left', quarter_right='quarter_left', l_right='l_left', l_top_right='l_top_left')
CORNERS = dict(triangle=[(0, 0), (1, 0), (.5, 1)], slope_left=[(0, 0), (1, 0), (1, .5), (0, 1)], diamond=[(.5, 0), (1, .5), (.5, 1), (0, .5)], hexagon=[(.25, 0), (.75, 0), (1, .5), (.75, 1), (.25, 1), (0, .5)],
               octagon=[(.3, 0), (.7, 0), (1, .3), (1, .7), (.7, 1), (.3, 1), (0, .7), (0, .3)],
               l_left=[(0, 0), (1, 0), (1, .5), (.5, .5), (.5, 1), (0, 1)], l_top_left=[(0, 0), (.5, 0), (.5, .5), (1, .5), (1, 1), (0, 1)])
number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def points(shape, wide, high):
    """The outline in mm from the lower left corner, from inside, counter-clockwise."""
    if isinstance(shape, list):
        (x0, x1), (y0, y1) = ((min(p[k] for p in shape), max(p[k] for p in shape)) for k in (0, 1))
        out = [((x - x0) / (x1 - x0) * wide, (y - y0) / (y1 - y0) * high) for x, y in shape]
    elif shape == 'oval': out = [(wide / 2 * (1 + math.cos(t)), high / 2 * (1 + math.sin(t))) for i in range(ROUND) for t in [math.tau * i / ROUND]]
    elif shape in FLIP: return [(round(wide - x, 1), y) for x, y in points(FLIP[shape], wide, high)[::-1]]
    elif shape == 'quarter_left': out = [(0, 0), *((wide * math.cos(t), high * math.sin(t)) for i in range(ROUND // 4 + 1) for t in [math.pi / 2 * i / (ROUND // 4)])]
    else: out = [(wide * x, high * y) for x, y in CORNERS[shape]]
    out = [(round(x, 1), round(y, 1)) for x, y in out]
    return out if turning(out) > 0 else out[::-1]


def turning(q):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, q[1:] + q[:1]))


def inset(q, by):
    """The outline moved in by the width of the frame, corner by corner."""
    out = []
    for i, (x, y) in enumerate(q):
        (a, b), (c, d) = q[i - 1], q[(i + 1) % len(q)]
        l, m = math.hypot(x - a, y - b), math.hypot(c - x, d - y)
        n, o = (-(y - b) / l, (x - a) / l), (-(d - y) / m, (c - x) / m)
        k = by / max(.05, 1 + n[0] * o[0] + n[1] * o[1])
        out.append((x + (n[0] + o[0]) * k, y + (n[1] + o[1]) * k))
    return out


def read(o, wide, high, where, bad):
    """The shape of a window that is wide by high mm, or None for a rectangle."""
    if 'shape' not in o: return None
    v, before = o['shape'], len(bad)
    if 'arch' in o: bad.append(f'{where}: it has a shape and an arch. Leave one out'); return None
    if o.get('joints'): bad.append(f'{where}: joints are for a window without a shape. Use columns'); return None
    if isinstance(v, str):
        if v not in SHAPES: bad.append(f'{where}: shape must be ' + ', '.join(SHAPES) + ', or a list of points such as [[0, 0], [1200, 0], [1200, 800]]'); return None
    elif not isinstance(v, list) or not 3 <= len(v) <= MOST or not all(isinstance(p, list) and len(p) == 2 and all(number(n) for n in p) for p in v):
        bad.append(f'{where}: shape needs 3 to {MOST} points [across, up], or a word such as oval'); return None
    elif any(max(p[k] for p in v) - min(p[k] for p in v) < 1e-6 for k in (0, 1)): bad.append(f'{where}: the points of its shape are on one line'); return None
    q = points(v, wide, high)
    if any(math.dist(a, b) < 10 for a, b in zip(q, q[1:] + q[:1])): bad.append(f'{where}: two points of its shape are less than 10 mm apart')
    elif not Polygon(q).is_valid: bad.append(f'{where}: its shape crosses itself')
    elif not fits(q, o.get('frame_width', WIDE) if number(o.get('frame_width', WIDE)) else WIDE): bad.append(f'{where}: its shape is too narrow for its frame somewhere. Make it larger, or the frame thinner')
    return q if len(bad) == before else None


def fits(q, wide):
    """Is there glass left within the frame: every side still goes the same way."""
    r = inset(q, wide)
    return all((c[0] - a[0]) * (d[0] - b[0]) + (c[1] - a[1]) * (d[1] - b[1]) > 0 for a, c, b, d in zip(q, q[1:] + q[:1], r, r[1:] + r[:1])) and Polygon(r).is_valid


def placed(q, long, same):
    """The outline along the wall, as the tour takes it. same: is the left from inside the start of the wall."""
    return [list(p) for p in q] if same else [[round(long - x, 1), y] for x, y in q[::-1]]


def panes(form, design, sill_up=None):
    """What every pane of a design does that is seen in the outline, and whether one that opens is cut by it. form and design: both along the wall."""
    whole, half, seen, cut = Polygon(form), design['wide'] / 2, [], False
    for j, does in enumerate(design['opens']):
        for i, word in enumerate(does):
            pane = box(design['us'][i] + half, design['zs'][j + 1] + half, design['us'][i + 1] - half, design['zs'][j] - half)
            share = whole.intersection(pane).area / pane.area
            if share > .02: seen.append(word)
            if word != 'fixed' and share < .999: cut = True
    return seen, cut


def words(shape):
    return 'own shape' if isinstance(shape, list) else SHAPES[shape].split(',')[0].split(':')[0].removeprefix('a ').removeprefix('an ')

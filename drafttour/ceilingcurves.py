"""Curved ceilings: a round vault, waves, and a flat ceiling that rounds down to the walls. As in editor/ceilingcurves.js.

A curve is made of narrow strips, each a slope of its own. Each knows how steep the curve is at its two sides, so that it is shaded as round.
"""
import math
from shapely.geometry import Polygon

FORMS = ('vault', 'waves', 'coved')
WAVES, EDGE, BEYOND, STEEP = (1, 12), 100, 1000, 40        # how many waves, the least width of a rounded edge, how far strips go on past the room, the steepest that is shaded
STRIPS = dict(vault=24, waves=16, coved=10)                # of a vault, of each wave, of each rounded edge


class Slope(tuple):
    """A plane (a, b, c), high a + b x + c d, with the curve it is a strip of: [way x, way d, from, to, slope there, slope here,
    and from and to again as they would lie flat, for its picture]."""
    bend = None


def usual(over, high=None, low=None):
    """What a curve has unless the plan says so: the way it runs, and the width of a rounded edge."""
    wide, deep = over[2] - over[0], over[3] - over[1]
    return dict(runs='across' if wide >= deep else 'down', waves=3, edge=None if high is None else min(high - low, math.floor(min(wide, deep) * .45)))


def problem(o, over):
    """What is wrong with the curve of a ceiling whose low and high are right, or None."""
    whole = lambda v: type(v) is int or type(v) is float and math.isfinite(v)
    form = o['curve']
    if form not in FORMS: return f'curve must be {", ".join(FORMS[:-1])} or {FORMS[-1]}'
    for key, forms in (('runs', ('vault', 'waves')), ('waves', ('waves',)), ('edge', ('coved',))):
        if key in o and form not in forms: return f'{key} is for {" and ".join(forms)}'
    if o.get('runs', 'across') not in ('across', 'down'): return 'runs must be across or down'
    n = o.get('waves', 3)
    if not whole(n) or n != int(n) or not WAVES[0] <= n <= WAVES[1]: return f'waves must be a whole number from {WAVES[0]} to {WAVES[1]}'
    if form == 'coved':
        most = min(over[2] - over[0], over[3] - over[1]) / 2
        edge = o.get('edge', usual(over, o['high'], o['low'])['edge'])
        if not whole(edge) or not EDGE <= edge <= most: return f'edge must be from {EDGE} to {most:g}, half the width of the room'


def profile(o, wide, edge):
    """The curve from side to side as points (distance, height, slope)."""
    low, rise, form = o['low'], o['high'] - o['low'], o['curve']
    n, out = STRIPS[form], []
    if form == 'waves':
        n *= int(o.get('waves', 3)); turn = 2 * math.pi / STRIPS['waves']
        return [(wide * i / n, low + rise * (1 - math.cos(turn * i)) / 2, rise * math.pi * int(o.get('waves', 3)) / wide * math.sin(turn * i)) for i in range(n + 1)]
    if form == 'vault' and rise < wide / 2:                # part of a circle
        r = (wide ** 2 / 4 + rise ** 2) / (2 * rise); a = math.asin(wide / 2 / r)
        for i in range(n + 1):
            t = a * (2 * i / n - 1)
            out.append((wide / 2 + r * math.sin(t), low + rise - r * (1 - math.cos(t)), -math.tan(t)))
        return out
    across, turn = (wide / 2, math.pi) if form == 'vault' else (edge, math.pi / 2)      # half an oval, or a quarter
    for i in range(n + 1):
        t = turn * i / n; s = math.sin(t)
        g = rise * math.cos(t) / (across * s) if s > 1e-6 else math.copysign(STEEP, math.cos(t))
        out.append((across * (1 - math.cos(t)), low + rise * s, max(-STEEP, min(STEEP, g))))
    return out


def strips(o, over):
    """The ceiling as [(ring, Slope)]. They reach past the room, where they stay as low as its sides."""
    x0, d0, x1, d1 = over; out = []

    def strip(ring, k, s, start, p, q, *laid):                    # along k (0 x, 1 d), the way s, from its side at start
        (t, h, g), (u, j, f) = p, q; m = (j - h) / (u - t); at = lambda v: start + s * v
        a = h - s * m * at(t); way = (0, s) if k else (s, 0)
        plane = Slope((a, 0, s * m) if k else (a, s * m, 0))
        plane.bend = [*way, round(s * at(t), 1), round(s * at(u), 1), round(g, 4), round(f, 4), *(round(s * start + v, 1) for v in laid)]
        out.append((ring, plane))
    def flat(pts):                                         # how far along the curve each point is
        out = [0]
        for p, q in zip(pts, pts[1:]): out.append(out[-1] + math.dist(p[:2], q[:2]))
        return out
    level = lambda ring, h: out.append((ring, Slope((h, 0, 0))))
    box = lambda a, b, c, e: [(a, b), (c, b), (c, e), (a, e)]
    if o['curve'] == 'coved':
        edge = o.get('edge', usual(over, o['high'], o['low'])['edge'])
        pts = profile(o, None, edge); far = BEYOND; long = flat(pts)
        for p, q, *laid in zip(pts, pts[1:], *([v + edge - long[-1] for v in l] for l in (long, long[1:]))):      # it goes on into the flat middle
            t, u = p[0], q[0]
            strip([(x0 + t, d0 + t), (x0 + u, d0 + u), (x0 + u, d1 - u), (x0 + t, d1 - t)], 0, 1, x0, p, q, *laid)
            strip([(x1 - t, d0 + t), (x1 - t, d1 - t), (x1 - u, d1 - u), (x1 - u, d0 + u)], 0, -1, x1, p, q, *laid)
            strip([(x0 + t, d0 + t), (x1 - t, d0 + t), (x1 - u, d0 + u), (x0 + u, d0 + u)], 1, 1, d0, p, q, *laid)
            strip([(x0 + t, d1 - t), (x0 + u, d1 - u), (x1 - u, d1 - u), (x1 - t, d1 - t)], 1, -1, d1, p, q, *laid)
        if x1 - x0 > 2 * edge and d1 - d0 > 2 * edge: level(box(x0 + edge, d0 + edge, x1 - edge, d1 - edge), o['high']); out[-1][1].bend = [1, 0, x0 + edge, x1 - edge, 0, 0, x0 + edge, x1 - edge]      # drawn as one with its edges
        for r in ((x0 - far, d0 - far, x1 + far, d0), (x0 - far, d1, x1 + far, d1 + far), (x0 - far, d0, x0, d1), (x1, d0, x1 + far, d1)): level(box(*r), o['low'])
        return out
    k = 1 if o.get('runs', usual(over)['runs']) == 'across' else 0
    a, b, c, e = (d0, d1, x0 - BEYOND, x1 + BEYOND) if k else (x0, x1, d0 - BEYOND, d1 + BEYOND)
    put = lambda s, t: box(c, s, e, t) if k else box(s, c, t, e)
    pts = profile(o, b - a, None); long = flat(pts)
    for p, q, *laid in zip(pts, pts[1:], long, long[1:]): strip(put(a + p[0], a + q[0]), k, 1, a, p, q, *laid)
    level(put(a - BEYOND, a), o['low']); level(put(b, b + BEYOND), o['low'])
    return out


def pieces(o, over):
    return [(Polygon(ring), plane) for ring, plane in strips(o, over)]

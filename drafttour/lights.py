"""The ceiling lights of a floor whose plan lists no fittings of its own. editor/lights.js does the same in the editor."""
from math import floor, hypot
from shapely.geometry import Point
from . import models

STYLES = dict(downlights='Downlights', tracks='Tracks', cove='Glow along the walls', none='None')      # lighting: {ceiling: ...}
BEAMS = 'even', 'narrow', 'medium', 'wide'                 # how far the light of a lamp spreads: evenly to all sides, or a cone. viewer/scene.js has the angles
AIMED = 'downlight', 'track'                               # the ceiling lights that can have a cone. Wall lights can too
NEAR = 500                                                 # mm between a downlight and a lamp that hangs beside it
INSET = 40                                                 # mm from a wall to the strip of light along it


def whole(v):
    return floor(v + .5)                                   # as Math.round


def grid(a, b, c, e, wide, deep=None):
    """The middles of equal parts of a rectangle, each about wide x deep."""
    nx, ny = max(1, whole((c - a) / wide)), max(1, whole((e - b) / (deep or wide)))
    return [[whole(a + (c - a) * (i + .5) / nx), whole(b + (e - b) * (j + .5) / ny)] for i in range(nx) for j in range(ny)]


def apart(area):
    """How far apart downlights are in a room, or a part of one, of this many mm²: closer in small rooms."""
    return 1800 if area <= 9e6 else 2100 if area <= 60e6 else 2700


def strips(room):
    """A line along every wall of a room that runs straight across or down, not along the line between two of its parts."""
    sides = []                                             # vertical, where, from, to, the way into the room
    if room.free_form:
        ring = list(room.free_form.exterior.coords)
        for (a, b), (c, e) in zip(ring, ring[1:]):
            v = abs(a - c) < 25                            # next to a curved wall a side may lean a little
            if not v and abs(b - e) >= 25: continue
            mid = ((a + 5, (b + e) / 2) if v else ((a + c) / 2, b + 5))
            sides.append((v, a if v else b, *sorted((b, e) if v else (a, c)), 1 if room.free_form.contains(Point(mid)) else -1))
    else:
        for n, r in enumerate(room.rects):
            for v in (False, True):
                k, o = (0, 1) if v else (1, 0)             # k: across the side, o: along it
                for at, way in ((r[k], 1), (r[k + 2], -1)):
                    left = [(r[o], r[o + 2])]
                    for i, q in enumerate(room.rects):
                        if i == n or not (q[k] < at - 1 and q[k + 2] >= at - 50 if way > 0 else q[k + 2] > at + 1 and q[k] <= at + 50): continue
                        left = [p for s, t in left for p in ((s, min(t, q[o])), (max(s, q[o + 2]), t)) if p[1] > p[0]]
                    sides += [(v, at, s, t, way) for s, t in left]
    out = []
    for v, at, s, t, way in sides:
        if t - s < 600: continue
        at, s, t = whole(at + way * INSET), whole(s + INSET), whole(t - INSET)
        out.append([at, s, at, t] if v else [s, at, t, at])
    return out


def automatic(m, style='downlights'):
    lamps = [i for i in m.items if i.model and models.entry(i.model).get('lampWatts') and models.entry(i.model).get('hangs') == 'ceiling']
    out = []
    for r in m.rooms if style != 'none' else ():
        if r.sky: continue                                 # no ceiling to hold a light
        planes = r.over.planes if r.over else []
        level = not any(q[1] or q[2] for q in planes)
        mine = [i.at for i in lamps if r.U.buffer(1).contains(Point(i.x, i.d))]
        # A lamp that the plan hangs here gives this light already.
        clear = lambda p: all(hypot(max(a - p[0], 0, p[0] - c), max(b - p[1], 0, p[1] - e)) >= NEAR for a, b, c, e in mine)
        spots = lambda places: [dict(type='downlight', at=p) for p in places if clear(p)]
        if style == 'cove' and level and not (r.over and r.over.open):
            found = strips(r)
            if found:
                out += [dict(type='cove', line=q) for q in found]
                continue
        if r.free_form:                                    # those of a grid that are inside the shape
            inside = r.free_form.buffer(-350)
            out += spots([p for p in grid(*r.free_form.bounds, 2000) if inside.contains(Point(p))] or [r.pin])
            continue
        for a, b, c, e in r.rects:
            area, v = (c - a) * (e - b), e - b > c - a
            if area < 1.5e6: continue
            if r.over and r.over.open:                     # lamps on long cords
                out += [dict(type='pendant', at=p, length=1200, height=2600, **({'v': 1} if v else {})) for p in grid(a, b, c, e, *((2800, 2400) if v else (2400, 2800)))]
            elif style == 'tracks' and area > 9e6:
                if not level: v = any(q[1] for q in planes)     # level, along the slope
                short = c - a if v else e - b
                for j in range(n := max(1, whole(short / 2800))):
                    u = whole((a if v else b) + short * (j + .5) / n)
                    out.append(dict(type='track', line=[u, b + 400, u, e - 400] if v else [a + 400, u, c - 400, u]))
            else:
                out += spots(grid(a, b, c, e, apart(area)))
    return out

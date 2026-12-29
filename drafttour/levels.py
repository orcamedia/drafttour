"""The levels of a garden: ground that is raised or sunken, the steps between them, and low walls.

All heights here are in mm over the ground of the garden, which itself lies `drop` under the ground floor. editor/outsideshape.js
works out the same in the editor.
"""
import math

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from .ceilings import flat

STEP, CLIMB, RISE, TREAD = 200, 600, 170, 250                          # how high one can step in the house, and get up or down in the garden without steps, how high a garden step is at most, and how deep at least
STONE, LOW_WALL = '#b5aa9a', 450                            # the usual colour of the wall that holds raised ground, and of a low wall, and how high one is
LOW_FINISHES = {'stone': 'Stone', 'boards': 'Boards'}   # what a low wall is clad with
WAYS = {'right': (1, 0), 'left': (-1, 0), 'down': (0, 1), 'up': (0, -1)}
clean = lambda g: unary_union(flat(g))


def tops(areas):
    """The raised and the sunken ground as (height, colour of its wall, shape), none of them over another. Sunken ground has a height under 0. An area without a level of its own lies on what is under it."""
    out = []
    for q in areas:
        if q.level is None: continue
        out = [(h, c, clean(s.difference(q.shape))) for h, c, s in out]
        if q.level: out.append((q.level, q.wall_color or STONE, q.shape))
    return [q for q in out if q[2].area > 1e4]


def over(raised, x, y):
    return next((h for h, _, s in raised if s.contains(Point(x, y))), 0)


def pits(raised):
    """The walls around sunken ground: [(height of the foot, of the top, colour, shape)], where the wall stands around the shape and faces into it. Ground
    that is sunk further than what is beside it gets a wall of its own, from its floor to the floor there."""
    low = sorted({h for h, _, _ in raised if h < 0}); out = []
    for h, top in zip(low, low[1:] + [0]):
        out.append((h, top, next(c for k, c, _ in raised if k == h), clean(unary_union([s for k, _, s in raised if k <= h]))))
    return out


def split(shape, raised):
    """A piece of ground by the height it lies at: [(height, shape)]."""
    if not raised: return [(0, shape)]
    parts = [(0, clean(shape.difference(unary_union([s for *_, s in raised])))), *((h, clean(shape.intersection(s))) for h, _, s in raised)]
    return [q for q in parts if q[1].area > 1e3] or parts[:1]


def half_round(at, up, back):
    """Half an oval against the high side of a box, set back that far from its edge all around: its points from one end to the other."""
    a, b, c, d = at; x, y = WAYS[up]; half, long = ((d - b) / 2, c - a) if x else ((c - a) / 2, d - b)
    top = ((c if x > 0 else a), (b + d) / 2) if x else ((a + c) / 2, (d if y > 0 else b))
    turn = [math.pi * k / 32 for k in range(33)]
    return [(round(top[0] - x * s * (long - back) - y * t * (half - back), 1), round(top[1] - y * s * (long - back) + x * t * (half - back), 1)) for s, t in ((math.sin(q), math.cos(q)) for q in turn)]


def flight(at, up, land, curved=False):
    """The steps in a box, straight across it or half round, from the ground at their low end to the ground at their high end. land(x, d): its height. Raises ValueError with what is wrong."""
    a, b, c, d = at; x, y = WAYS[up]; long, wide = (c - a, d - b) if x else (d - b, c - a)
    if wide < 600: raise ValueError('it must be 600 mm wide or more')
    middle = (a + c) / 2, (b + d) / 2; end = lambda s: land(middle[0] + s * x * (long / 2 + 200), middle[1] + s * y * (long / 2 + 200))
    low, high = end(-1), end(1); rise = high - low
    if rise < 1: raise ValueError(f'the ground at its high end lies {f"{-rise:g} mm lower than" if rise < -1 else "as high as"} at its low end. Turn the steps, or give the ground there a level')
    n = max(2, math.ceil(rise / RISE - 1e-9)); each = long / (n - 1)
    if each < TREAD: raise ValueError(f'{n} steps up {rise:g} mm need a length of {(n - 1) * TREAD} mm or more, and it has {long:g}')
    if curved:                                              # each one lies as far inside the one below on every side, so that one can climb from all around
        if (need := 2 * each * (n - 2) + 600) > wide + 1e-6: raise ValueError(f'{n} curved steps of {each:g} mm need a width of {need:g} mm or more, and it has {wide:g}')
        arcs = [half_round(at, up, each * i) for i in range(n - 1)]
        return dict(at=at, up=up, low=low, rise=rise, count=n, long=long, wide=wide, curved=True, foot=Polygon(arcs[0]),
                    treads=[(round(low + rise * (i + 1) / n, 1), Polygon(p + arcs[i + 1][::-1] if i + 2 < n else p)) for i, p in enumerate(arcs)])
    foot = {'right': a, 'left': c, 'down': b, 'up': d}[up]; treads = []
    for i in range(1, n):                                   # the last step up is the ground itself
        s, t = (foot + (x or y) * k * each for k in (i - 1, i))
        treads.append((round(low + rise * i / n, 1), box(min(s, t), b, max(s, t), d) if x else box(a, min(s, t), c, max(s, t))))
    return dict(at=at, up=up, low=low, rise=rise, count=n, long=long, wide=wide, foot=box(*at), treads=treads)


def edges(shapes, height, most=CLIMB):
    """The edges that nobody can step over: lines along the rings of these shapes where the ground on one side lies too high above the other."""
    out = []
    for shape in shapes:
        for ring in (r for g in flat(shape) for r in (g.exterior, *g.interiors)):
            for p, q in zip(ring.coords, ring.coords[1:]):
                (a, b), (c, d) = sorted((p, q)); l = math.hypot(c - a, d - b)
                if l < 1: continue
                n, u, v, start = math.ceil(l / 100), (c - a) / l, (d - b) / l, None
                for k in range(n + 1):
                    x, y = a + u * l * (k + .5) / n, b + v * l * (k + .5) / n
                    high = k < n and abs(height(x - v * 20, y + u * 20) - height(x + v * 20, y - u * 20)) > most
                    if high and start is None: start = k
                    if not high and start is not None:
                        out.append(LineString([(a + u * l * t / n, b + v * l * t / n) for t in (start, k)])); start = None
    return out


def along(line, raised):
    """A line on the ground, cut where the ground changes its height: [(height, points)]."""
    out = []
    for a, b in zip(line, line[1:]):
        l = math.dist(a, b); cuts = {0., 1.}
        if l < 1: continue
        near = [(h, s.buffer(5)) for h, _, s in raised]; seg = LineString([a, b])
        for _, s in near:
            for g in getattr(seg.intersection(s), 'geoms', [seg.intersection(s)]):
                if g.length > 1: cuts |= {math.dist(a, p) / l for p in (g.coords[0], g.coords[-1])}
        cuts = sorted(cuts); at = lambda t: [round(a[k] + (b[k] - a[k]) * t, 1) for k in (0, 1)]
        for s, t in zip(cuts, cuts[1:]):
            if (t - s) * l < 1: continue
            high = max((h for h, g in near if g.contains(Point(at((s + t) / 2)))), default=0)
            if out and out[-1][0] == high and math.dist(out[-1][1][-1], at(s)) < 1: out[-1][1].append(at(t))
            else: out.append((high, [at(s), at(t)]))
    return out


def held(raised, building, flights):
    """The walls that hold the raised ground, and those around sunken ground: {(height, colour): length}, all in mm. Steps and the building need none."""
    out = {}
    free = unary_union([building, *(q['foot'] for q in flights)]).buffer(1)
    for h, top, colour, s in pits(raised): out[top - h, colour] = out.get((top - h, colour), 0) + s.boundary.difference(building.buffer(1)).length
    raised = [q for q in raised if q[0] > 0]
    for h, colour, s in raised:
        left = s.boundary.difference(free)
        for k, _, g in sorted((q for q in raised if q[2] is not s), key=lambda q: -q[0]):
            part = left.intersection(g.buffer(1)); left = left.difference(g.buffer(1))
            if k < h and part.length > 1: out[h - k, colour] = out.get((h - k, colour), 0) + part.length
        if left.length > 1: out[h, colour] = out.get((h, colour), 0) + left.length
    return out

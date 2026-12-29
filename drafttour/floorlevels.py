"""A floor that is not level everywhere: rooms, and parts of rooms, that lie higher or lower than the rest, and the steps between them.

A room takes a `level`. For a part of a room there is `levels`, and `level_steps` lead from one height to the next. All heights
are in mm over the floor of the storey. The rules for steps and edges are those of the garden, in levels.py.
"""
from types import SimpleNamespace as NS

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from . import levels
from .ceilings import flat

DEEP, HIGH, LEAST = -1500, 1500, 10                         # how far a floor can lie under and over its storey, and the least that counts
FALL = 600                                                 # a higher edge than this needs a railing
HEADROOM, UNDER = 2000, 50                                  # what is left over a raised floor, and of the slab under a sunken one
KINDS = 'levels', 'level_steps'


def height(v):
    """What is wrong with a level, or ''."""
    if type(v) not in (int, float) or v != v or not DEEP <= v <= HIGH or 0 < abs(v) < LEAST: return f'level must be from {DEEP} to {HIGH} mm over the floor of the storey, and {LEAST} or more from it'
    return ''


def shape(o, w):
    """The part of the floor that an entry covers. Raises ValueError with what is wrong."""
    number = lambda v: type(v) in (int, float) and abs(v) < 1e6
    if ('at' in o) == ('shape' in o): raise ValueError(f'{w}: give either at: [left, top, right, bottom] or shape: [[x, d], ...]')
    if 'at' in o:
        at = o['at']
        if not isinstance(at, (list, tuple)) or len(at) != 4 or not all(map(number, at)) or at[0] >= at[2] or at[1] >= at[3]: raise ValueError(f'{w}: at must be [left, top, right, bottom]')
        return box(*at)
    ring = o['shape']
    if not isinstance(ring, list) or len(ring) < 3 or not all(isinstance(p, (list, tuple)) and len(p) == 2 and all(map(number, p)) for p in ring): raise ValueError(f'{w}: shape must be a list of three or more [x, d] points')
    g = Polygon(ring)
    if not g.is_valid or g.area < 1e4: raise ValueError(f'{w}: the lines of its shape cross, or it is too small')
    return g


def read(m, raw, shell, walls, slab, keys, bad, warn):
    """Set what the rest needs: m.uneven, the parts of the floor as (height, shape), m.flights, the steps, and the base of each door. walls: with their openings closed.
    slab: how thick the floor is where another storey lies under it, or None."""
    m.uneven, m.flights, m.brinks = [], [], []
    for d in m.doors: d.base = 0
    areas = [NS(level=r.level, wall_color=None, shape=r.U, name=f'room "{r.name}"') for r in m.rooms if r.level]
    for i, o in enumerate(raw.get('levels') or []):
        w = f'level {i + 1}'
        if not keys(o, 'level', w, ('level',)): continue
        if wrong := height(o['level']): bad.append(f'{w}: {wrong}'); continue
        try: g = shape(o, w)
        except ValueError as e: bad.append(str(e)); continue
        if g.difference(shell.buffer(1)).area > 1e4: bad.append(f'{w}: part of it lies outside the outline'); continue
        areas.append(NS(level=o['level'], wall_color=None, shape=g, name=w))
    for q in areas:
        if slab is not None and q.level < 0 and -q.level > slab - UNDER: bad.append(f'{q.name}: it is sunk {-q.level:g} mm, and the slab over the floor below is {slab:g} thick. Leave {UNDER} of it, or make the height of the floor below larger')
        if q.level > 0 and m.ceiling - q.level < HEADROOM: warn.append(f'{q.name}: its ceiling is only {m.ceiling - q.level:g} high over the raised floor')
    parts = levels.tops(areas)
    if not parts and not raw.get('level_steps'): return
    for i, d in enumerate(m.doors):                         # a door stands on the higher of the floors on its two sides
        a, b, c, e = d.hole; put = d.pose.out if d.pose else lambda x, y: (x, y)
        ends = [put((a + c) / 2 + s * ((c - a) / 2 + 80) * d.v, (b + e) / 2 + s * ((e - b) / 2 + 80) * (not d.v)) for s in (-1, 1)]
        inside = [levels.over(parts, *p) for p in ends if shell.contains(Point(p))]
        d.base = max(inside, default=0)
        if d.base + d.high > m.ceiling: bad.append(f'door {i + 1} near {d.cut.centroid.x:.0f}, {d.cut.centroid.y:.0f}: it stands on a floor {d.base:g} higher and is {d.high:g} high, so it reaches over the ceiling at {m.ceiling:g}. Give it a height that fits')
    for h, _, g in parts:                                   # the floor in a doorway belongs to the side the door stands on
        g = levels.clean(unary_union([g.difference(walls), *(d.cut for d in m.doors if d.base == h and not d.screen and g.distance(d.cut) < 1)]))
        if g.area > 1e4: m.uneven.append((h, g))
    raised = [(h, None, g) for h, g in m.uneven]
    land = lambda x, d: levels.over(raised, x, d)
    for i, o in enumerate(raw.get('level_steps') or []):
        w = f'steps {i + 1}'
        if not keys(o, 'level_step', w, ('at', 'up')): continue
        if o['up'] not in tuple(levels.WAYS): bad.append(f'{w}: up is the way you walk up: right, left, up or down'); continue
        try: g = shape(o, w)
        except ValueError as e: bad.append(str(e)); continue
        if g.difference(shell.buffer(1)).area > 1e3 or g.intersection(walls).area > 1e4: bad.append(f'{w}: they reach into a wall or out of the building'); continue
        try: m.flights.append(levels.flight(list(o['at']), o['up'], land))
        except ValueError as e: bad.append(f'{w}: {str(e).replace("ground", "floor")}')
        else:
            q = m.flights[-1]; same = unary_union([g for h, g in m.uneven if h == q['low']]) if q['low'] else shell.difference(unary_union([Polygon(), *(g for _, g in m.uneven)]))
            if q['foot'].difference(same).area > 2e4: bad.append(f'{w}: they must stand on the lower floor, with their high end against the higher one')
    for st, where, p in [(q, 'top', q.head) for q in m.below] + [(q, 'foot', q.foot) for q in m.stairs]:
        if land(*p): bad.append(f'the {where} of the stairs near {p[0]:.0f}, {p[1]:.0f} lies on a floor with a level of its own. Stairs and lifts start on the floor of the storey')
    for front in [s.front for l in m.lifts for s in l.used]:
        if land(*front): bad.append(f'the front of the lift near {front[0]:.0f}, {front[1]:.0f} lies on a floor with a level of its own. Stairs and lifts start on the floor of the storey')
    around = unary_union([walls.difference(unary_union([d.cut for d in m.doors])), *(q.hole for q in m.below)]).buffer(1)
    m.brinks = [g for line in levels.edges([g for _, g in m.uneven] + [q['foot'] for q in m.flights], lambda x, d: at(m, x, d), levels.STEP) for g in getattr(line.difference(around), 'geoms', [line.difference(around)]) if g.length > 1]


def at(m, x, d):
    """How high the floor lies there, over the floor of the storey."""
    p = Point(x, d); on = [h for q in m.flights for h, g in q['treads'] if g.covers(p)]
    return max([*on, next((h for h, g in m.uneven if g.contains(p)), 0)]) if on else next((h for h, g in m.uneven if g.contains(p)), 0)


def split(m, g):
    """A piece of the floor by the height it lies at: [(height, shape)]."""
    return levels.split(g, [(h, None, s) for h, s in m.uneven])


def wells(m):
    """The walls around sunken floors: [(foot, top, shape)]. They face into it."""
    return [(lo, hi, g) for lo, hi, _, g in levels.pits([(h, None, g) for h, g in m.uneven])]


def under(m, points):
    """The higher of the floors beside a line, for what stands on it."""
    out = 0
    for (a, b), (c, d) in zip(points, points[1:]):
        l = max(1, ((c - a) ** 2 + (d - b) ** 2) ** .5); u, v = (c - a) / l * 90, (d - b) / l * 90
        sides = [at(m, a + (c - a) * t + s * -v, b + (d - b) * t + s * u) for t in (.25, .5, .75) for s in (-1, 1)]
        out = max(sides) if out == 0 else max(out, *sides)
    return out


def data(m):
    """What the tour draws: the parts of the floor at their heights, the walls around the sunken ones, and the steps."""
    from .model import polys
    return dict(floorLevels=[dict(h=h, polys=polys(g)) for h, g in m.uneven], wells=[dict(lo=lo, hi=hi, polys=polys(g)) for lo, hi, g in wells(m)],
                treads=[dict(h=h, lo=q['low'], polys=polys(g)) for q in m.flights for h, g in q['treads']])


def bare(d):
    """[(height, polys)] of the floor one sees, for the light on it: without what lies under the steps, which would share its place in the picture."""
    from .model import polys as rings
    shape = lambda polys: unary_union([Polygon(r[0], r[1:]) for r in polys]); steps = unary_union([shape(q['polys']) for q in d['treads']])
    return [(h, rings(shape(polys).difference(steps))) for h, polys in [(0, d['floor']), *((q['h'], q['polys']) for q in d['floorLevels'])]] + [(q['h'], q['polys']) for q in d['treads']]


def symbol(m):
    """The lines of the plan: where the floor changes its height, and the steps. [(x, d, x, d)]"""
    walls = m.solid_walls.difference(unary_union([d.cut for d in m.doors])).buffer(1)
    lines = unary_union([Polygon(), *(g.boundary for _, g in m.uneven), *(g.boundary for q in m.flights for _, g in q['treads'])]).difference(walls)
    return [(*a, *b) for g in getattr(lines, 'geoms', [lines]) for a, b in zip(g.coords, g.coords[1:])]


def marks(m, gap=350):
    """How high each part lies, written where little stands: [(x, d, text)], such as +150 or -450."""
    busy = unary_union([Polygon(), *(i.area for i in m.items if i.type != 'rug'), *(q['foot'] for q in m.flights), *(Point(*r.pin).buffer(500) for r in m.rooms if r.label), *(d.cut.buffer(300) for d in m.doors)])
    out = []
    for h, g in m.uneven:
        for part in flat(g):
            if part.area < 2e5: continue
            a, b, c, d = part.bounds; near = lambda p: min(gap, p.distance(part.boundary), p.distance(busy))
            spots = [Point(a + (c - a) * (i + .5) / 24, b + (d - b) * (k + .5) / 24) for k in range(24) for i in range(24)]
            best = max((p for p in spots if part.contains(p)), key=lambda p: (round(near(p)), -p.x - p.y), default=part.representative_point())
            out.append((best.x, best.y, f'{h:+g}'))
    return out


def lift(m, i):
    """How high the floor lies under a piece of furniture, and whether it stands on two heights."""
    parts = [(h, g.intersection(i.area).area) for h, g in split(m, i.area)]
    h = max(parts, key=lambda q: q[1])[0] if parts else 0
    return h, sum(a for k, a in parts if k != h) > .05 * i.area.area


def falls(m):
    """Where the floor drops by so much that a railing belongs there, and none stands: [(height, x, d)], one for each part."""
    guards = unary_union([Polygon(), *(LineString(r.path).buffer(200) for r in m.railings), *(LineString([p.line[:2], p.line[2:]]).buffer(200) for p in m.partitions if not p.pose)])
    out = []
    for line in m.brinks:
        for g in getattr(line.difference(guards), 'geoms', [line.difference(guards)]):
            if g.length < 300: continue
            (a, b), (c, d) = g.coords[0], g.coords[-1]; l = g.length; x, y = (a + c) / 2, (b + d) / 2; u, v = (c - a) / l * 20, (d - b) / l * 20
            drop = abs(at(m, x - v, y + u) - at(m, x + v, y - u))
            if drop > FALL and not any(abs(drop - o[0]) < 1 for o in out): out.append((round(drop), round(x), round(y)))
    return out

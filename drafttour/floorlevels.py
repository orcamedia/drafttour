"""A floor that is not level everywhere: rooms, and parts of rooms, that lie higher or lower than the rest, and the steps between them.

A room takes a `level`. For a part of a room there is `levels`, and `level_steps` lead from one height to the next. All heights
are in mm over the floor of the storey. The rules for steps and edges are those of the garden, in levels.py.
"""
from types import SimpleNamespace as NS

from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from . import levels
from .ceilings import flat

DEEP, HIGH, LEAST = -1500, 1500, 10                         # how far a floor can lie under and over its storey, and the least that counts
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
    for st, where, p in [(q, 'top', q.head) for q in m.below] + [(q, 'foot', q.foot) for q in m.stairs]:
        if land(*p): bad.append(f'the {where} of the stairs near {p[0]:.0f}, {p[1]:.0f} lies on a floor with a level of its own. Stairs and lifts start on the floor of the storey')
    for l in m.lifts:
        if land(*l.front): bad.append(f'the front of the lift near {l.front[0]:.0f}, {l.front[1]:.0f} lies on a floor with a level of its own. Stairs and lifts start on the floor of the storey')
    around = unary_union([walls.difference(unary_union([d.cut for d in m.doors])), *(q.hole for q in m.below)]).buffer(1)
    m.brinks = [g for line in levels.edges([g for _, g in m.uneven] + [q['foot'] for q in m.flights], lambda x, d: at(m, x, d)) for g in getattr(line.difference(around), 'geoms', [line.difference(around)]) if g.length > 1]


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


def lift(m, i):
    """How high the floor lies under a piece of furniture, and whether it stands on two heights."""
    parts = [(h, g.intersection(i.area).area) for h, g in split(m, i.area)]
    h = max(parts, key=lambda q: q[1])[0] if parts else 0
    return h, sum(a for k, a in parts if k != h) > .05 * i.area.area

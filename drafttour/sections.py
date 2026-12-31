"""Sections: the building cut from the ground to the roof along a line on the plan, and what one sees behind the cut. A 1:1 mm DXF, and A3 sheets.

A plan lists them under `sections`: a name, `at` with the two ends of the line, and `look`, the way one looks at the cut.

Everything here is a Block: a shape on the plan with a lower and an upper side, each level or sloping. Where the line goes through
a block it is cut, and its sides beyond the line are what one sees. So walls, floors, stairs and roofs all follow the same sums.
In a section, u runs along the line from left to right as one looks at it, t is how far something lies behind it, and z is the height over
the ground floor. What the plan does not say is not made up: no foundations, and no layers in walls and roofs.
"""
import math
from types import SimpleNamespace as NS

import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import linemerge, unary_union

from . import arches, cad, ceilingholes, ceilings, elevations, floorlevels, niches, outside, railings
from .ceilings import flat
from .model import KEYS
from .sheetwords import own, say
from .stairs import AHEAD

MOST, SHORT = 12, 500                                      # how many a plan can have, and the shortest line in mm
WAYS = {'up': (0, -1), 'down': (0, 1), 'left': (-1, 0), 'right': (1, 0)}
GROUND, WAIST, BOARD, STEP = 150, 140, 20, 45              # in mm: the slab on the ground where nothing gives it, stairs under their steps, a ceiling, and a step of timber
FRAME, DEEP, PANE, LEAF = 50, 70, 24, 40                   # of a window and a door
PARTS = 24                                                 # how many straight pieces stand for a curve
FAR = 1e6

LAYERS = [('A-SECT-FILL', 254, 0), ('A-SECT', 7, 50), ('A-SECT-ROOF', 7, 50), ('A-SECT-THIN', 7, 25), ('A-SECT-GLASS', 150, 18), ('A-SECT-GROUND', 7, 70), ('A-SECT-WATER', 150, 35),
          ('A-BEYOND', 8, 18), ('A-BEYOND-GLASS', 150, 13), ('A-BEYOND-ROOF', 8, 18), ('A-LEVEL', 7, 18), ('A-DIM', 8, 13), ('A-TEXT', 7, 18), ('S-TITLE', 7, 35), ('S-VIEWPORT', 9, 0)]
# What each kind of block is drawn on: where it is cut, whether that is filled, and where it is seen
KINDS = {'wall': ('A-SECT', True, 'A-BEYOND'), 'roof': ('A-SECT-ROOF', True, 'A-BEYOND-ROOF'), 'board': ('A-SECT-THIN', False, 'A-BEYOND'), 'frame': ('A-SECT-THIN', False, 'A-BEYOND'),
         'leaf': ('A-SECT-THIN', False, 'A-BEYOND'), 'glass': ('A-SECT-GLASS', False, 'A-BEYOND-GLASS'), 'rail': ('A-SECT-THIN', False, 'A-BEYOND')}
SCALES = [20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500]
LEFT, RIGHT, BELOW, ABOVE = 30, 34, 34, 12                 # around a section, in mm on the sheet: heights, levels, sizes and its name


# ---------- the plan

def read(raw, floors, bad, warn):
    """The sections that a plan asks for, checked."""
    out, given = [], raw.get('sections')
    if given is None: return out
    if not isinstance(given, list): bad.append('sections: expected a list'); return out
    if len(given) > MOST: bad.append(f'sections: a plan can have up to {MOST}'); return out
    whole = unary_union([f.shell for f in floors])
    for i, o in enumerate(given):
        w = f'section {i + 1}'
        if not isinstance(o, dict): bad.append(f'{w}: expected "key: value" settings, got {o!r}'); continue
        if odd := sorted(set(map(str, o)) - {*KEYS['section'].split()}): bad.append(f'{w}: unknown setting "{odd[0]}". Allowed: {KEYS["section"]}'); continue
        if gone := [k for k in ('name', 'at', 'look') if o.get(k) is None]: bad.append(f'{w}: "{gone[0]}" is missing'); continue
        name, at, look = o['name'], o['at'], o['look']
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 3: bad.append(f'{w}: name must be one to three letters or digits, such as A'); continue
        name = name.strip()
        if any(q.name == name for q in out): bad.append(f'{w}: there is another section called {name}'); continue
        if not isinstance(at, list) or len(at) != 4 or not all(type(v) in (int, float) and abs(v) < FAR for v in at): bad.append(f'{w}: at must be the two ends of the line, [x, d, x, d]'); continue
        if (at[0] == at[2]) == (at[1] == at[3]): bad.append(f'{w}: its line must run straight across or straight down the plan'); continue
        if math.dist(at[:2], at[2:]) < SHORT: bad.append(f'{w}: its line must be {SHORT} mm long or more'); continue
        ways = ('left', 'right') if at[0] == at[2] else ('up', 'down')
        if look not in ways: bad.append(f'{w}: look must be {" or ".join(ways)}, across its line'); continue
        if LineString([at[:2], at[2:]]).intersection(whole).length < SHORT: bad.append(f'{w}: its line does not go through the building'); continue
        if any(whole.buffer(-1).contains(Point(p)) for p in (at[:2], at[2:])): warn.append(f'section {name}: its line ends inside the building, so the drawing stops there. Draw it past the walls to show all of it')
        inside = [f.solid_walls.intersection(LineString([at[:2], at[2:]])) for f in floors]
        if any(q.length > 700 for g in inside for q in getattr(g, 'geoms', [g])): warn.append(f'section {name}: its line runs along inside a wall. Move it into the rooms beside it')
        out.append(NS(name=name, at=[float(v) for v in at], look=look))
    return out


class View:
    """The line of a section. Its left end is where u is 0."""
    def __init__(self, s):
        self.n = WAYS[s.look]; self.r = (-self.n[1], self.n[0])
        self.start = min((s.at[:2], s.at[2:]), key=lambda p: p[0] * self.r[0] + p[1] * self.r[1]); self.long = math.dist(s.at[:2], s.at[2:])
        self.line = LineString([self.start, self.out(self.long)])

    def out(self, u, t=0): return self.start[0] + u * self.r[0] + t * self.n[0], self.start[1] + u * self.r[1] + t * self.n[1]

    def into(self, x, d):
        x, d = x - self.start[0], d - self.start[1]
        return x * self.r[0] + d * self.r[1], x * self.n[0] + d * self.n[1]

    def plane(self, p):
        """A plane z = a + b x + c d of the plan, as z = a + b u + c t."""
        a, b, c = p
        return a + b * self.start[0] + c * self.start[1], b * self.r[0] + c * self.r[1], b * self.n[0] + c * self.n[1]


# ---------- the building as blocks

def level(v): return v if isinstance(v, tuple) else (v, 0, 0)


def lifted(p, by): return (p[0] + by, *p[1:])


def block(out, kind, shape, low, high):
    for g in flat(shape.buffer(0)): out.append(NS(kind=kind, shape=g, low=level(low), high=level(high)))


def beneath(out, kind, shape, low, high, roof, up):
    """A block that ends under a roof where that comes lower. roof: its underside as pieces (shape, plane), up: the height of their floor."""
    rest = shape
    for s, p in roof or ():
        p = lifted(p, up); under = unary_union(flat(ceilings.under(shape.intersection(s), p, high)))
        if under.area < 100: continue
        rest = rest.difference(under); block(out, kind, under.difference(unary_union(flat(ceilings.under(under, p, low)))), low, p)
    block(out, kind, rest, low, high)


def outline_at(o, wide, high):
    """The lower and the upper edge of an opening at a place along it, for one with an arch or a shape of its own. Otherwise None."""
    if getattr(o, 'arch', None):
        rise = o.arch['rise']
        return lambda s: (0, high - rise + arches.height(o.arch, wide, s))
    if getattr(o, 'form', None):
        g = Polygon(o.form)
        def edge(s):
            q = g.intersection(LineString([(min(max(s, .5), wide - .5), -1), (min(max(s, .5), wide - .5), high + 1)]))
            return (q.bounds[1], q.bounds[3]) if not q.is_empty else (high / 2, high / 2)
        return edge


def opening(out, o, at, v, low, high, up, kinds, wall=True):
    """What stands in an opening: its panes and frame, or the leaves of a door. at: its place in the wall, v: whether that runs down the plan."""
    a, b, c, e = at; put = o.pose.out if getattr(o, 'pose', None) else lambda x, d: (x, d)
    s0, s1, m0, m1 = (b, e, a, c) if v else (a, c, b, e); wide, mid = s1 - s0, (m0 + m1) / 2
    piece = lambda p, q, m, n: Polygon([put(*((k, s) if v else (s, k))) for s, k in ((s0 + p, m), (s0 + q, m), (s0 + q, n), (s0 + p, n))])
    x0, d0 = put(*((mid, s0) if v else (s0, mid))); x1, d1 = put(*((mid, s1) if v else (s1, mid))); along = (x1 - x0) / wide, (d1 - d0) / wide

    def slope(p, q, h, k):                                 # the plane that is h high at p along the opening, and k at q
        g = (k - h) / (q - p); return h - g * p - g * (x0 * along[0] + d0 * along[1]), g * along[0], g * along[1]
    edge = outline_at(o, wide, high - low); base = up + low
    stops = [wide * i / PARTS for i in range(PARTS + 1)] if edge else [0, wide]
    parts = [(p, q, *((edge(p), edge(q)) if edge else ((0, high - low),) * 2)) for p, q in zip(stops, stops[1:])]
    if edge and wall:                                      # the wall goes on around the curve
        for p, q, (l0, h0), (l1, h1) in parts:
            if max(l0, l1) > 1: block(out, 'wall', piece(p, q, m0, m1), base, slope(p, q, base + l0, base + l1))
            if min(h0, h1) < high - low - 1: block(out, 'wall', piece(p, q, m0, m1), slope(p, q, base + h0, base + h1), up + high)
    for kind, deep in kinds:
        if kind == 'frame':
            if edge: continue
            f = min(FRAME, wide / 4, (high - low) / 4); bars = sorted({0, wide - f, *(min(max(0, u - s0 - f / 2), wide - f) for u in splits(o) if s0 < u < s1)})
            for u in bars: block(out, 'frame', piece(u, u + f, mid - deep / 2, mid + deep / 2), base, up + high)
            for z in (0, high - low - f): block(out, 'frame', piece(0, wide, mid - deep / 2, mid + deep / 2), base + z, base + z + f)
        elif kind == 'leaf' or kind == 'pane':             # a door, with a joint between its leaves
            n = max(1, len(getattr(o, 'leaves', ())))
            if edge: n = 1
            for i in range(n):
                for p, q, (l0, h0), (l1, h1) in parts if edge else [(wide * i / n, wide * (i + 1) / n, (0, high - low), (0, high - low))]:
                    block(out, 'leaf' if kind == 'leaf' else 'glass', piece(p, q, mid - deep / 2, mid + deep / 2), base, slope(p, q, base + h0, base + h1) if edge else up + high)
        else:
            for p, q, (l0, h0), (l1, h1) in parts: block(out, 'glass', piece(p, q, mid - deep / 2, mid + deep / 2), slope(p, q, base + l0, base + l1) if edge else base, slope(p, q, base + h0, base + h1) if edge else up + high)


def splits(o):
    """Where the upright bars of a window stand, as places along its wall."""
    if o.design and o.design.get('us'):
        start = o.at[1] if o.v else o.at[0]
        return [start + u for u in o.design['us'][1:-1]] if all(isinstance(u, (int, float)) for u in o.design['us']) else []
    return list(o.joints)


def flight(out, rect, way, h0, h1, n, up, timber):
    """The steps of a flight. Of concrete, with a sloping underside, or of timber between two boards."""
    a, b, c, e = rect; (x, d), rise = AHEAD[way], (h1 - h0) / n
    long = (c - a) if x else (e - b); going = long / n; first = (a if x > 0 else c) if x else (b if d > 0 else e); sign = x or d
    strip = lambda p, q, inset=0: box(*((min(first + sign * p, first + sign * q), b + inset, max(first + sign * p, first + sign * q), e - inset) if x else (a + inset, min(first + sign * p, first + sign * q), c - inset, max(first + sign * p, first + sign * q))))
    tilt = (h1 - h0) / long; under = lambda by: (up + h0 - tilt * sign * first + by, tilt * abs(x) * sign, tilt * abs(d) * sign)
    for i in range(n):
        top = up + h0 + (i + 1) * rise
        if timber: block(out, 'leaf', strip(i * going, (i + 1) * going, 50), top - STEP, top); continue
        block(out, 'wall', strip(i * going, (i + 1) * going), under(-WAIST) if h0 + i * rise > WAIST else up, top)
    if timber:
        whole = strip(0, long); inner = strip(0, long, 50)
        for g in flat(whole.difference(inner)): beneath_floor = lifted(under(-WAIST), 0); block(out, 'leaf', g.difference(unary_union(flat(ceilings.under(g, beneath_floor, up)))), beneath_floor, under(WAIST))


def steps(out, st, up):
    timber = bool(st.color) if hasattr(st, 'color') else False
    if st.spiral:
        q = st.spiral; rise = st.rise / q['n']; at = lambda deg, r: (q['c'][0] + r * math.cos(math.radians(q['start'] + q['way'] * deg)), q['c'][1] + r * math.sin(math.radians(q['start'] + q['way'] * deg)))
        for i in range(q['n']):
            p, r = q['step'] * (i - .5), q['sweep'] + q['last'] / 2 if i == q['n'] - 1 else q['step'] * (i + .5); m = max(2, math.ceil((r - p) / 8)); turn = [p + (r - p) * k / m for k in range(m + 1)]
            block(out, 'leaf', Polygon([at(g, q['post'] * .9) for g in turn] + [at(g, q['r']) for g in turn[::-1]]).buffer(0), up + (i + 1) * rise - STEP, up + (i + 1) * rise)
        block(out, 'frame', Point(q['c']).buffer(q['post']), up, up + st.rise + railings.HEIGHT)
        return
    each = st.rise / st.steps
    for f in st.flights: flight(out, f.rect, f.dir, f.h0, f.h1, f.n, up, timber)
    for g in st.landings: block(out, 'leaf' if timber else 'wall', box(*g.rect), up + max(0, g.h - (STEP if timber else WAIST + each)), up + g.h)
    for g in st.winders: block(out, 'leaf' if timber else 'wall', Polygon(g.ring).buffer(0), up + (g.h - STEP if timber else max(0, g.h - each - WAIST)), up + g.h)


def guard(out, x0, d0, z0, x1, d1, z1, high):
    """A railing that may climb, from its foot to its hand rail. One sees through it."""
    l = math.dist((x0, d0), (x1, d1))
    if l < 20: return
    k = (z1 - z0) / l; ux, ud = (x1 - x0) / l, (d1 - d0) / l; foot = (z0 - k * (x0 * ux + d0 * ud), k * ux, k * ud); band = LineString([(x0, d0), (x1, d1)]).buffer(20, cap_style='flat')
    block(out, 'rail', band, lifted(foot, high - 50), lifted(foot, high))
    n = max(1, math.ceil(l / 1200))
    for i in range(n + 1):
        s = min(max(l * i / n, 20), l - 20); x, d = x0 + ux * s, d0 + ud * s; h = z0 + k * s
        block(out, 'rail', LineString([(x - ux * 20, d - ud * 20), (x + ux * 20, d + ud * 20)]).buffer(20, cap_style='flat'), h, h + high - 50)


def outer_walls(f, covered):
    """The walls around a storey, which go on up to the roof, as thick as they are."""
    rooms = unary_union([r.U for r in f.rooms]); far = sorted(LineString([a, b]).interpolate(.5, normalized=True).distance(rooms) for q in flat(covered) for a, b in zip(q.exterior.coords, q.exterior.coords[1:]) if math.dist(a, b) > 300)
    thick = min(500, max(60, far[len(far) // 2])) if far else 200
    return covered.difference(covered.buffer(-thick, join_style='mitre')).intersection(f.solid_walls.buffer(1))


def storey(out, m, f):
    """The walls, the floor and what stands on it, of one storey."""
    up, top = f.elevation, up_to(f); last = f is m.floors[-1]
    lid = (m.outside.data['roof'] if m.outside else None) if f.level == outside.roofed(m.garden, len(m.floors)) else None
    low_roof = f.under if lid else None
    for z0, z1, polys in f.bands: beneath(out, 'wall', unary_union([Polygon(p[0], p[1:]).buffer(0) for p in polys]), up + z0, up + z1, low_roof, up)
    for x, d, w, l in f.columns: beneath(out, 'wall', box(x - w / 2, d - l / 2, x + w / 2, d + l / 2), up, top, low_roof, up)
    if low := min([0, *(h for h, _ in f.uneven)]): block(out, 'wall', f.solid_walls.difference(unary_union([d.cut for d in f.doors if d.base == 0])), up + low, up)      # walls go down beside a sunken floor

    # the floor itself, over the ground or over the storey below
    under = m.floors[f.level - 1] if f.level else None
    holes = unary_union([Polygon(), *(st.hole for st in f.below), *(r.hole for r in f.over), *(box(*l.at) for l in f.lifts if l.lo < f.level)]); shape, thick = f.shell, base_of(m)
    if under:
        tall = [r.region for r in under.tall if r.room.heights[1] > under.ceiling and r.region.intersection(f.shell).area < 1e4]
        roofed = m.outside and m.outside.data['roof'] and outside.roofed(m.garden, len(m.floors)) < f.level     # a roof lies over the storey below, beside this one
        shape, thick = f.shell if roofed else f.shell.union(under.shell.difference(unary_union([Polygon(), *tall, *under.skies]))), under.slab
        shape = shape.difference(unary_union([Polygon(), *(q.hole for q in under.ceiling_holes)]))
    shape = shape.difference(holes)
    for h, g in floorlevels.split(f, shape) if f.uneven else [(0, shape)]: block(out, 'wall', g, up + (min(-thick, h - floorlevels.UNDER) if under else h - thick), up + h)
    for q in f.flights:
        for h, g in q['treads']: block(out, 'wall', g, up + q['low'], up + h)

    # ceilings that are not the underside of the floor above
    gaps = unary_union([Polygon(), *(q.hole for q in f.ceiling_holes)])
    for s, p in f.tops:
        for r in f.tall:
            here = unary_union(flat(s.intersection(r.region))).difference(gaps)
            if here.area < 100: continue
            if r.room.heights[1] > f.ceiling and not r.cover.roofed and not r.cover.curved and not lid: block(out, 'wall', here, lifted(p, up), lifted(p, up + ceilings.ROOF))
            else: block(out, 'board', here, lifted(p, up), lifted(p, up + (ceilings.LINING if r.cover.roofed else BOARD)))
    for r in f.tall:                                       # the walls of a room that is higher than its storey
        if r.room.heights[1] <= f.ceiling or r.cover.roofed: continue
        if r.cover.curved and not lid: high = up + r.room.heights[1]; block(out, 'wall', r.region.difference(gaps), high, high + ceilings.ROOF)      # flat over the curve
        beside = r.region.buffer(ceilings.ROOF, join_style='mitre').difference(unary_union([q.region for q in f.tall]))
        for s, p in r.lid.split(beside): block(out, 'wall', s.difference(unary_union(flat(ceilings.under(s, p, f.ceiling)))), top, lifted(p, up))
    if last or lid:
        above = m.floors[f.level + 1].shell if not last else Polygon()
        own_ceiling = f.shell.difference(unary_union([above, f.solid_walls, gaps, *(r.region for r in f.tall), *(r.hole for r in f.opens), *(st.hole for st in f.stairs), *f.skies, *(r.U for r in f.rooms if r.outdoor and not lid)]))
        beneath(out, 'board', own_ceiling, top, top + BOARD, low_roof, up)
    if lid: roof(out, m, f, lid, gaps)

    for q in f.sky_data:                                   # glass on the roof over an opening in the ceiling, and the frame it lies in
        p = lifted(tuple(q['plane']), up); block(out, 'frame', unary_union([Polygon(g[0], g[1:]).buffer(0) for g in q['rim']]), lifted(p, -ceilingholes.UP), p)
        if 'hatch' not in q: block(out, 'glass', Polygon(q['ring']), lifted(p, -PANE), p)

    # what stands in the openings and on the floor
    for w in f.windows:
        if w.hatch: opening(out, w, w.at, w.v, w.sill, w.head, up, ()); continue
        opening(out, w, w.at, w.v, w.sill, w.head, up, (('frame', DEEP), ('glass', PANE)))
    for d in f.doors:
        opening(out, d, d.hole, d.v, d.base, d.base + d.high, up, () if d.passage else ((('pane', PANE) if d.leaves and all(l.get('glass') for l in d.leaves) else ('leaf', LEAF)),))
    for q in f.niches:                                     # the wall is cut out already: this is the curve of its top, and its shelves
        opening(out, q, q.at, q.v, q.sill, q.head, up, ())
        for z in q.shelves: block(out, 'glass' if q.shelf == 'glass' else 'frame', box(*q.at), up + z - niches.THICK[q.shelf] / 2, up + z + niches.THICK[q.shelf] / 2)
    for p in f.partitions:
        a, b, c, e = p.line; put = p.pose.out if p.pose else lambda x, d: (x, d); t = max(PANE, p.thickness) / 2
        for u, v in p.shown:
            ring = [(a - t, u), (a + t, u), (a + t, v), (a - t, v)] if p.v else [(u, b - t), (v, b - t), (v, b + t), (u, b + t)]
            beneath(out, 'wall' if p.thickness >= 40 else 'glass', Polygon([put(*q) for q in ring]).buffer(0), up, top, low_roof, up)
    for r in f.railings:
        base = up + (floorlevels.under(f, r.path) if f.uneven else 0)
        if r.type.startswith('parapet'): block(out, 'wall', railings.footprint(r.path, r.type), base, base + r.height)
        elif r.type == 'glass': block(out, 'glass', railings.footprint(r.path, r.type), base, base + r.height)
        else:
            for p, q in zip(r.path, r.path[1:]): guard(out, *p, base, *q, base, r.height)
    for st in f.stairs:
        steps(out, st, up)
        for x0, d0, z0, x1, d1, z1 in st.rails: guard(out, x0, d0, up + z0, x1, d1, up + z1, 900)
    for v in f.voids:
        for q in v['rails']: guard(out, *q[:2], up, *q[2:], up, 1000)
    for h in f.hoods:
        g = box(*h.at); block(out, 'frame', g.difference(g.buffer(-60, join_style='mitre')), up + h.sill, up + h.head)
        for z in (h.sill, h.head - 60): block(out, 'frame', g, up + z, up + z + 60)
    for q in f.cladding: block(out, 'frame', Polygon(q).buffer(0), up, top)


def roof(out, m, f, lid, gaps):
    """The roof with its edge, its dormers and the walls that go on up to it."""
    up, thick = lid['base'], lid['thick']; opened = [q for q in f.lets if q.open]
    away = unary_union([gaps, *(getattr(q, 'tiles', q.hole) for q in opened if q.hole is not None)])
    faces = [(unary_union([Polygon(p[0], p[1:]).buffer(0) for p in q.get('tiles', q['polys'])]).union(unary_union([Polygon(p[0], p[1:]).buffer(0) for p in q['polys']])), tuple(q['plane'])) for q in lid['faces']]
    for g, p in faces: block(out, 'roof', g.difference(away), lifted(p, up), lifted(p, up + thick))
    if lid.get('parapet'): block(out, 'roof', unary_union([Polygon(p[0], p[1:]).buffer(0) for p in lid['parapet']['polys']]), up + thick, up + thick + lid['parapet']['height'])
    if lid['type'] == 'flat': return
    covered = unary_union(flat(f.shell.difference(unary_union([Polygon(), *f.skies])))); top = up_to(f)
    walls = outer_walls(f, covered).union(f.solid_walls.intersection(unary_union([Polygon(), *(r.region.buffer(150, join_style='mitre') for r in f.tall if r.cover.roofed)])))
    for g, p in faces:
        p = lifted(p, up); s = unary_union(flat(walls.intersection(g))); block(out, 'wall', s.difference(unary_union(flat(ceilings.under(s, p, top + 1)))), top, p)
    for q in f.lets:                                       # a dormer: its front with the window, its two cheeks and its own roof
        if q.kind != 'dormer' and not q.open: continue
        if q.kind != 'dormer':
            for g, p in faces: block(out, 'glass', q.hole.intersection(g), lifted(p, up + thick - PANE), lifted(p, up + thick))
            continue
        (x, d), (a, b) = lid['dormers'][q.i]['at'], lid['dormers'][q.i]['down']; put = lambda s, u: (x - b * s - a * u, d + a * s - b * u)
        block(out, 'glass', Polygon([put(s * q.half, u) for s, u in ((-1, -2), (1, -2), (1, 20), (-1, 20))]), f.elevation + q.sill, f.elevation + q.head)
        hole = q.hole if q.open else unary_union([g for g, _ in q.pieces]); around = hole.buffer(outside.CHEEK, join_style='mitre')
        for g, p in q.pieces:
            lidded = unary_union(flat(around.intersection(g.buffer(outside.CHEEK, join_style='mitre')))); own_lid = lifted(p, f.elevation + ceilings.LINING)
            for _, other in q.pieces:                      # each slope up to the ridge
                if other != p: lidded = unary_union(flat(ceilings.under(lidded, p, other)))
            for s, k in faces:
                k = lifted(k, up + thick); over = unary_union(flat(lidded.intersection(s))); over = over.difference(unary_union(flat(ceilings.under(over, own_lid, k))))
                block(out, 'roof', over, own_lid, lifted(own_lid, outside.LID)); block(out, 'wall', over.difference(hole), lifted(k, -thick), own_lid)


def up_to(f): return f.elevation + f.ceiling


def base_of(m): return (m.outside.data['drop'] if m.outside else 0) or GROUND


def building(m):
    out = []
    for f in m.floors: storey(out, m, f)
    return out


# ---------- the cut, and what lies behind it

def cut(blocks, view):
    """Where the line goes through the blocks: [(kind, shape in u and z)]."""
    out = []
    for q in blocks:
        g = q.shape.intersection(view.line)
        if g.is_empty: continue
        (a, b, _), (e, f, _) = view.plane(q.low), view.plane(q.high)
        for s in getattr(g, 'geoms', [g]):
            if s.geom_type != 'LineString' or s.length < 1: continue
            u, v = sorted(view.into(*s.coords[k])[0] for k in (0, -1)); p = Polygon([(u, a + b * u), (v, a + b * v), (v, e + f * v), (u, e + f * u)])
            if p.is_valid and p.area > 1: out.append((q.kind, p))
    return out


def faces(blocks, view):
    """The sides of the blocks behind the line that one can see, as NS(kind, shape, t). t(u, z) is how far a point of it lies behind the line."""
    space, found = box(0, .5, view.long, FAR), {}

    def add(kind, key, ring, t):
        p = Polygon(ring)
        if p.area > 1: found.setdefault((kind, *key), ([], t))[0].append(p if p.is_valid else p.buffer(0))
    for q in blocks:
        g = Polygon([view.into(*p) for p in q.shape.exterior.coords], [[view.into(*p) for p in r.coords] for r in q.shape.interiors]).buffer(0).intersection(space)
        low, high = view.plane(q.low), view.plane(q.high)
        for s in flat(g):
            s = orient(s)
            for ring in (s.exterior, *s.interiors):
                for (u0, t0), (u1, t1) in zip(ring.coords, ring.coords[1:]):
                    if u1 - u0 < .5 or max(t0, t1) < 1: continue             # seen from the side or from behind, or cut
                    k = (t1 - t0) / (u1 - u0); z = lambda p, u, t: p[0] + p[1] * u + p[2] * t
                    add(q.kind, ('side', round(k, 3), round(t0 - k * u0)), [(u0, z(low, u0, t0)), (u1, z(low, u1, t1)), (u1, z(high, u1, t1)), (u0, z(high, u0, t0))], lambda u, z, k=k, u0=u0, t0=t0: t0 + k * (u - u0))
            for name, p in (('low', low), ('high', high)):                 # a slope that one looks at
                if abs(p[2]) < 1e-3: continue
                pts = [(u, p[0] + p[1] * u + p[2] * t) for u, t in s.exterior.coords]
                add(q.kind, (name, round(p[0]), round(p[1], 4), round(p[2], 4)), pts, lambda u, z, p=p: (z - p[0] - p[1] * u) / p[2])
    return [NS(kind=key[0], shape=unary_union(them).buffer(0), t=t) for key, (them, t) in found.items()]


def lines_of(g):
    return [q for q in getattr(g, 'geoms', [g]) if q.geom_type in ('LineString', 'LinearRing') and q.length > 3]


def seen(them, hidden):
    """The edges that one sees: {layer: lines}. hidden: the cut and what lies under the ground, which nothing shows through."""
    shapes = [f.shape for f in them]; tree, solid = shapely.STRtree(shapes), hidden.buffer(-.3); out, drawn = {}, Polygon()
    edge = hidden.boundary.buffer(1) if hidden.is_empty else hidden.simplify(.1).boundary.buffer(1); order = {'wall': 0, 'roof': 1, 'board': 2, 'frame': 3, 'leaf': 4, 'glass': 5, 'rail': 6}
    for f in sorted(them, key=lambda f: order[f.kind]):
        near = []
        for i in tree.query(f.shape, predicate='intersects'):
            g = them[i]
            if g is f or g.kind == 'rail': continue
            both = f.shape.intersection(g.shape)
            if both.area < 1: continue
            p = both.representative_point()
            if g.t(p.x, p.y) < f.t(p.x, p.y) - 1: near.append(g.shape)
        left = f.shape.boundary.difference(unary_union([solid, *near]).buffer(-.3) if near else solid).difference(edge).difference(drawn)
        them_ = lines_of(left)
        if not them_: continue
        out.setdefault(KINDS[f.kind][2], []).extend(them_); drawn = drawn.union(unary_union(them_).buffer(.6, cap_style='flat'))
    merged = {}
    for layer, ls in out.items():
        g = unary_union(ls); g = linemerge(g) if g.geom_type != 'LineString' else g
        merged[layer] = [q.simplify(.2) for q in lines_of(g)]
    return merged


def ground_of(m):
    """How high the ground lies, or the water, over the ground floor: (kind, z). None: the plan does not say."""
    if not m.outside: return None
    o = m.outside.data; return ('water', -o['drop'] - m.garden.get('water_below', 1500)) if m.garden.get('ground') == 'water' else ('ground', -o['drop'])


def make(m, s, blocks=None):
    """Everything on the drawing of one section, in u and z."""
    blocks = blocks if blocks is not None else building(m); view = View(s); parts = cut(blocks, view)
    lie = ground_of(m); whole = unary_union([p for _, p in parts]).buffer(0); earth = box(-FAR, -FAR, FAR, lie[1]) if lie else Polygon()
    behind = seen(faces(blocks, view), whole.union(earth))
    solid = {}
    for kind, p in parts: solid.setdefault('roof' if kind == 'roof' else kind, []).append(p)
    walls = unary_union(solid.get('wall', [])).buffer(0); cuts = {k: unary_union(v).buffer(0) if k != 'leaf' else unary_union(v) for k, v in solid.items()}; cuts['wall'] = walls
    if 'roof' in cuts: cuts['roof'] = cuts['roof'].difference(walls)
    edges = [whole.bounds, *(q.bounds for ls in behind.values() for q in ls)]
    names = []
    for f in m.floors:
        for r in f.rooms:
            g = r.U.intersection(view.line)
            spans = [sorted(view.into(*q.coords[k])[0] for k in (0, -1)) for q in getattr(g, 'geoms', [g]) if q.geom_type == 'LineString' and q.length > 400]
            if spans and r.name:
                a, b = max(spans, key=lambda q: q[1] - q[0]); mid = view.out((a + b) / 2)
                names.append(NS(name=r.name, a=a, b=b, z=f.elevation + (floorlevels.at(f, *mid) if f.uneven else 0), high=ceilings.high(f, *mid)))
    return NS(name=s.name, view=view, cuts=cuts, behind=behind, ground=lie, names=names, bounds=(min(q[0] for q in edges), min(q[1] for q in edges), max(q[2] for q in edges), max(q[3] for q in edges)),
              spans=wall_spans(m, view), top=top_of(m))


def wall_spans(m, view):
    """Where the line enters and leaves the walls of the lowest storey that it goes through."""
    for f in m.floors:
        g = f.solid_walls.union(unary_union([Polygon(), *(box(x - w / 2, d - l / 2, x + w / 2, d + l / 2) for x, d, w, l in f.columns)])).intersection(view.line)
        found = sorted(u for q in getattr(g, 'geoms', [g]) if q.geom_type == 'LineString' and q.length > 1 for u in (view.into(*q.coords[k])[0] for k in (0, -1)))
        if found: return found
    return []


def top_of(m):
    """The highest point of the roof over the ground floor, or None without one."""
    if not m.outside or not m.outside.data['roof']: return None
    return m.outside.data['roof']['top']


def levels_of(m):
    """The heights that the drawing names: [(what, z, main)]."""
    out = []
    for f in m.floors: out += [(f.title or 'Floor', f.elevation, True), ('Ceiling', up_to(f), False)]
    if m.outside and (q := m.outside.data['roof']) and q['type'] != 'flat' and all(abs(q['base'] - z) > 1 for _, z, _ in out): out.append(('Eaves', q['base'], False))
    if (top := top_of(m)) is not None: out.append(('Highest point of the roof', top, True))
    if lie := ground_of(m): out.insert(0, ('Water' if lie[0] == 'water' else 'Ground level', lie[1], True))
    return out


def metres(z): return '±0.000' if abs(z) < .5 else f'{z / 1000:+.3f}'


# ---------- the sheets

class Sheet(elevations.Wall):
    """One section in the model space. Its left end stands at x, and the ground floor at y."""
    def __init__(self, doc, m, s, x, y, scale):
        super().__init__(doc, None, None, x, y, scale); self.m, self.s = m, s

    def path(self, points, layer, close=False): self.msp.add_lwpolyline([(self.x + u, self.y + z) for u, z in points], close=close, dxfattribs={'layer': layer})

    def draw(self):
        s, k = self.s, self.k
        for kind in ('wall', 'roof', 'board', 'frame', 'leaf', 'glass'):
            line, fill, _ = KINDS[kind]
            for g in flat(s.cuts.get(kind, Polygon())):
                rings = [r.simplify(.2).coords[:-1] for r in (g.exterior, *g.interiors)]
                if fill:
                    h = self.msp.add_hatch(color=256, dxfattribs={'layer': 'A-SECT-FILL'})
                    for i, r in enumerate(rings): h.paths.add_polyline_path([(self.x + u, self.y + z) for u, z in r], is_closed=True, flags=1 if not i else 16)
                for r in rings: self.path(r, line, True)
        for layer, lines in s.behind.items():
            for q in lines: self.path(q.coords, layer)
        a, low, b, high = s.bounds
        if s.ground: self.lie(max(0, a - 8 * k), min(s.view.long, b + 8 * k), s.ground)
        self.rooms(); self.heights(a - 10 * k); self.levels(b + 10 * k)
        foot = min(low, s.ground[1] if s.ground else low)
        if len(s.spans) > 1:
            self.chain(s.spans, foot - 12 * k)
            if len(s.spans) > 2: self.chain((s.spans[0], s.spans[-1]), foot - 19 * k)
        self.text(own(f'{say("Section")} {s.name}–{s.name}'), (a + b) / 2, foot - 27 * k, 4); self.text(f'1:{k:g} at A3', (a + b) / 2, foot - 32 * k, 2.2)

    def lie(self, a, b, ground):
        """The line of the ground or the water, beside the building and not through it."""
        kind, z = ground; layer = 'A-SECT-WATER' if kind == 'water' else 'A-SECT-GROUND'
        inside = unary_union([box(q.bounds[0], z - 2, q.bounds[2], z + 2) for q in lines_of(self.s.cuts['wall'].intersection(LineString([(a, z + 1), (b, z + 1)])))]) if kind == 'ground' else Polygon()
        for q in lines_of(LineString([(a, z), (b, z)]).difference(inside)):
            self.path(q.coords, layer); u, v = q.coords[0][0], q.coords[-1][0]
            if kind == 'ground':                           # short strokes under it, as earth is drawn
                n = max(1, int((v - u) / (2.4 * self.k)))
                for i in range(n): x = u + (i + 1) * (v - u) / (n + 1); self.line(x, z, x - 1.4 * self.k, z - 1.8 * self.k, 'A-BEYOND')

    def rooms(self):
        taken = Polygon()
        for r in self.s.names:
            wide = max(1, elevations.sheetwords.width(elevations.say(r.name))); size = min(2.5, .85 * (r.b - r.a) / self.k / wide)
            if size < 1.1: continue
            half = min(wide * size * self.k / 2 + .8 * self.k, (r.b - r.a) / 2 - .3 * self.k); mid = (r.a + r.b) / 2; tall = size * self.k * .9
            room = lambda z: box(mid - half, z - tall, mid + half, z + tall); busy = lambda z: 1e5 * room(z).intersects(taken) + sum(q.intersection(room(z)).length for ls in self.s.behind.values() for q in ls)
            z = min((r.z + r.high * p for p in (.5, .45, .4, .35, .3, .25, .2, .6, .7, .8)), key=lambda z: (busy(z) > 0, round(busy(z)))); taken = taken.union(room(z))
            h = self.msp.add_hatch(color=7, dxfattribs={'layer': 'A-TEXT'}); h.rgb = (255, 255, 255)      # nothing behind runs through the name
            h.paths.add_polyline_path([(self.x + u, self.y + v) for u, v in ((mid - half, z - tall), (mid + half, z - tall), (mid + half, z + tall), (mid - half, z + tall))], is_closed=True)
            self.text(r.name, mid, z, size)

    def heights(self, at):
        """From the ground over every floor and ceiling to the roof, then from floor to floor, then all of it."""
        floors = self.m.floors; ground = [self.s.ground[1]] if self.s.ground and self.s.ground[0] == 'ground' else []; top = [self.s.top] if self.s.top is not None else []
        fine = sorted({*ground, *(v for f in floors for v in (f.elevation, up_to(f))), *top}); self.chain(fine, at, upright=True)
        storeys = sorted({*ground, *(f.elevation for f in floors), *(top or [up_to(floors[-1])])})
        if len(floors) > 1: self.chain(storeys, at - 7 * self.k, upright=True)
        if len(fine) > 2: self.chain((fine[0], fine[-1]), at - (14 if len(floors) > 1 else 7) * self.k, upright=True)

    def levels(self, at):
        k, last = self.k, -math.inf
        them = sorted(levels_of(self.m), key=lambda q: q[1]); main = [z for _, z, big in them if big]
        for _, z, big in them:
            if not big and any(abs(z - q) < 4.2 * k for q in main) or z - last < .5: continue
            under = any(0 < q - z < 4.2 * k for q in main); s = -1 if under else 1       # close under another one, its number stands below its line
            if not under and z - last < 3.4 * k and not big: continue
            last = z; self.line(at - 6 * k, z, at + 17 * k, z, 'A-LEVEL')
            self.path([(at, z), (at - 1.4 * k, z + s * 2 * k), (at + 1.4 * k, z + s * 2 * k)], 'A-LEVEL', True)
            self.text(metres(z), at + 17 * k, z + s * 1.7 * k, 2.4 if big else 2, align=elevations.TA.MIDDLE_RIGHT)


def fit(them):
    """The scale at which each of the sections fits on a sheet of its own. They share it, so that one can compare them."""
    wide, high = max(s.bounds[2] - s.bounds[0] for s in them), max(s.bounds[3] - min(s.bounds[1], s.ground[1] if s.ground else s.bounds[1]) for s in them)
    need = max(wide / (elevations.WIDE - LEFT - RIGHT), high / (elevations.HIGH - BELOW - ABOVE))
    return next((q for q in SCALES if q >= need), math.ceil(need / 100) * 100)


def notes(m):
    out = ['Sizes in mm.', 'Levels in metres over the ground floor.', 'Cut parts are grey. Thin lines lie behind the cut.', 'Foundations and the layers of walls and roofs', 'are not shown.']
    if not m.outside or not m.outside.data['drop']: out.append(f'The slab on the ground is drawn {GROUND} mm thick.')
    return out


def write(m, out, stem):
    """Make the DXF, the PDF and a picture of each sheet. Returns the scale."""
    blocks = building(m); them = [make(m, s, blocks) for s in m.sections]; scale = fit(them); doc = elevations.begin(LAYERS, scale); far, names = (cad.VW + 40) * scale, []

    def rows(text):
        text('LEVELS', elevations.SIDE, 219, 2.5, 8); y = 212; step = min(6, 150 / max(1, len(levels_of(m))))
        for what, z, big in reversed(levels_of(m)):
            text(what if what in ('Ceiling', 'Eaves', 'Ground level', 'Water', 'Highest point of the roof', 'Floor') else own(what), elevations.SIDE + (0 if big else 4), y, 3 if big else 2.5, most=54); text(metres(z), elevations.SIDE + 62, y, 3 if big else 2.5); y -= step
    for i, s in enumerate(them):
        a, low, b, high = s.bounds; low = min(low, s.ground[1] if s.ground else low); Sheet(doc, m, s, i * far - a, -low, scale).draw()
        middle = i * far + (b - a) / 2 + (RIGHT - LEFT) / 2 * scale, (high - low) / 2 + (ABOVE - BELOW) / 2 * scale
        names.append(elevations.sheet(doc, m, i, len(them), scale, middle, 'Sections', rows, notes(m)))
    elevations.save(doc, m, out, stem, names, scale)
    return scale

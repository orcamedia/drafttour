"""Rooms whose ceiling is not the floor's own flat one: higher, lower, sloped, or open to the floor above.

Walls are drawn up to the floor's ceiling. What lies above that belongs to the room: its ceiling, and the faces
between that and the walls. A ceiling is one plane, or the lower one of two planes when it has a ridge. Under a sloped
roof it can follow the roof, however many slopes that has.
"""
import math
from types import SimpleNamespace as NS
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from . import ceilingcurves

TOWARD = {'right': (0, 1), 'left': (0, -1), 'down': (1, 1), 'up': (1, -1)}
HEAD, ROOF, LONG = 1850, 150, 6000                         # room to walk upright, thickness of the roof, longest face
LINING = 30                                                # the boards under a roof, which a ceiling that follows it has
FORMS = 'a height, open, sky, roof, {low: 2200, high: 3600, rise: right}, {low: 2200, high: 3600, ridge: across} or {low: 2200, high: 3000, curve: vault}'


def read(o, bounds):
    """The ceiling of a room as NS(open, planes). Raises ValueError with what is wrong."""
    number = lambda v: type(v) in (int, float) and math.isfinite(v)
    if o == 'open': return NS(open=True, planes=[])
    if o == 'roof': return NS(open=False, planes=[], roof=True)      # build() puts the slopes in
    if number(o):
        if not HEAD <= o <= 30000: raise ValueError(f'ceiling {o} must be from {HEAD} to 30000')
        return NS(open=False, planes=[(o, 0, 0)])
    if not isinstance(o, dict): raise ValueError(f'ceiling must be {FORMS}')
    lost = set(o) - {'low', 'high', 'rise', 'ridge', 'over', 'curve', 'runs', 'waves', 'edge'}
    if lost: raise ValueError(f'ceiling: unknown setting {", ".join(map(str, lost))}. Allowed: low high rise ridge curve runs waves edge over')
    low, high, over = o.get('low'), o.get('high'), o.get('over', list(bounds))
    if not number(low) or not number(high) or not 200 <= low < high <= 30000 or high < HEAD: raise ValueError(f'ceiling needs low and high, from 200 to 30000, with high at least {HEAD}')
    if sum(k in o for k in ('rise', 'ridge', 'curve')) != 1: raise ValueError('ceiling: give rise (one slope), ridge (two slopes) or curve')
    if 'curve' not in o and (lost := [k for k in ('runs', 'waves', 'edge') if k in o]): raise ValueError(f'ceiling: {lost[0]} is for a ceiling with a curve')
    if not isinstance(over, (list, tuple)) or len(over) != 4 or not all(map(number, over)) or over[0] >= over[2] or over[1] >= over[3]: raise ValueError('ceiling: over must be [left, top, right, bottom]')
    if over[0] > bounds[0] + 1 or over[1] > bounds[1] + 1 or over[2] < bounds[2] - 1 or over[3] < bounds[3] - 1: raise ValueError('ceiling: over must reach over the whole room')
    if 'curve' in o:
        if wrong := ceilingcurves.problem(o, over): raise ValueError(f'ceiling: {wrong}')
        curved = ceilingcurves.pieces(o, over)
        return NS(open=False, planes=[p for _, p in curved], curved=curved)
    if 'rise' in o:
        if o['rise'] not in tuple(TOWARD): raise ValueError('ceiling: rise must be up, down, left or right')
        ways = [(TOWARD[o['rise']], 1)]
    else:
        if o['ridge'] not in ('across', 'down'): raise ValueError('ceiling: ridge must be across or down')
        k = 1 if o['ridge'] == 'across' else 0
        ways = [((k, 1), 2), ((k, -1), 2)]
    planes = []
    for (k, s), times in ways:                             # from low at the edge behind you, up along k
        g = s * times * (high - low) / (over[k + 2] - over[k])
        a = low - g * (over[k] if s > 0 else over[k + 2])
        planes.append((a, 0, g) if k else (a, g, 0))
    return NS(open=False, planes=planes)


def at(planes, x, d):
    return min(a + b * x + c * d for a, b, c in planes)


def under(g, p, q):
    """The part of g where plane p is not above plane q (or the height q)."""
    q = q if isinstance(q, tuple) else (q, 0, 0)
    a, b, c = (v - w for v, w in zip(p, q))
    n = math.hypot(b, c)
    if n < 1e-9: return g if a <= 0 else Polygon()
    x, d, b, c = -a * b / n ** 2, -a * c / n ** 2, b / n, c / n      # a point on the line where they meet, and the way up
    k = 1e6
    return g.intersection(Polygon([(x - c * k, d + b * k), (x + c * k, d - b * k), (x + (c - b) * k, d - (b + c) * k), (x - (c + b) * k, d + (b - c) * k)]))


def parts(g, planes):
    """(shape, plane) for each slope of a ceiling."""
    out = [(g if len(planes) == 1 else under(g, p, q), p) for p, q in zip(planes, planes[::-1])]
    return [(s, p) for s, p in out if s.area > 100]


class Cover:
    """A ceiling: the lowest of its planes, or the pieces [(shape, plane)] of the roof over it or of its own curve."""

    def __init__(self, planes, pieces=None, curved=False):
        self.planes, self.pieces, self.curved = planes, pieces, curved
        self.roofed = bool(pieces) and not curved

    def split(self, g):
        if self.pieces is None: return parts(g, self.planes)
        return [(s, p) for q, p in self.pieces for s in [unary_union(flat(q.intersection(g)))] if s.area > 100]

    def plane(self, x, d):
        if self.pieces is None: return min(self.planes, key=lambda p: at([p], x, d))
        return min(self.pieces, key=lambda q: q[0].distance(Point(x, d)))[1]

    def at(self, x, d):
        return at([self.plane(x, d)], x, d)

    def beside(self, line):
        return self.planes if self.pieces is None else [p for q, p in self.pieces if q.distance(line) < 1]

    def raised(self, by):
        up = lambda p: (p[0] + by, *p[1:])
        return Cover([up(p) for p in self.planes], self.pieces and [(q, up(p)) for q, p in self.pieces])


def flat(g):
    return [q for q in getattr(g, 'geoms', [g]) if q.geom_type == 'Polygon' and q.area > 100]


def high(f, x, d):
    """Height of the ceiling over a point of floor f. A room open to the floor above has none of its own."""
    for r in f.tall:
        if r.region.distance(Point(x, d)) < 1: return r.cover.at(x, d)
    return f.ceiling


def tallest(f, shape):
    """The highest point of the ceiling of floor f over a shape."""
    own = shape.difference(unary_union([r.region.buffer(1) for r in f.tall]))
    h = [f.ceiling] if own.area > 1e4 or not f.tall else []
    for r in f.tall:
        h += [at([k], *p) for g in flat(r.region.intersection(shape)) for s, k in r.cover.split(g) for q in flat(s) for p in q.exterior.coords]
    return max(h, default=f.ceiling)


def build(m, solid, cuts, roof=None, lets=()):
    """Give each room its region, from wall to wall, and the floor its ceilings and the faces around them. roof: the pieces of the roof over this floor, lets: its dormers and windows (outside.through)."""
    lined = [(q, (a - LINING, b, c)) for q, (a, b, c) in roof or []]
    for q in lets:
        if q.pieces:                                       # a dormer reaches back to where its ceiling meets the slope
            f, p = min(lined, key=lambda f: f[0].distance(q.spot))      # the slope it stands on. Beyond the ridge the roof comes down again
            q.pieces = [(s, k) for g, (a, b, c) in q.pieces for k in [(a - LINING, b, c)] for s in [unary_union(flat(under(g.intersection(f), p, k)))] if s.area > 100]
            q.hole = shapely.union_all([g for g, _ in q.pieces], grid_size=.01).simplify(.05)
            q.tiles = shapely.union_all([under(s, (p[0] + q.thick, *p[1:]), (k[0] + q.lid, *k[1:])) for s, k in q.pieces], grid_size=.01)     # its own roof covers this much of the slope
    taken = unary_union([solid, *cuts])
    m.tall, m.opens, m.tops, m.caps, m.rises = [], [], [], [], []
    for r in m.rooms:
        if not r.over: continue
        g = unary_union(flat(r.U.difference(taken)))
        if g.is_empty: continue
        taken = unary_union([taken, g])
        pieces = [q for q in lined if q[0].intersection(g).area > 100] if getattr(r.over, 'roof', False) else None
        if pieces is not None: r.over.planes = [p for _, p in pieces]
        cover = Cover(r.over.planes, r.over.curved, True) if getattr(r.over, 'curved', None) else Cover(r.over.planes, pieces and lined)
        if pieces:
            for q in lets: q.open = q.open or q.hole.area > 1e4 and g.buffer(-20).contains(q.hole)
            here = [q for q in lets if q.open and g.contains(q.hole)]
            if here: cover = opened(m, g, cover, here)
        (m.opens if r.over.open else m.tall).append(NS(room=r, region=g, hole=g, planes=r.over.planes, cover=cover))
    for r in m.tall:
        r.room.heights = span(r)
        others = [q for q in m.tall if q is not r]
        for s, p in r.cover.split(r.region): m.tops.append((s, p))
        for a, b in edges(r.region, 1):
            m.rises += faces(m, a, b, r.cover, others, solid)
        if r.room.heights[1] <= m.ceiling: continue
        out = r.region.buffer(ROOF, join_style='mitre').difference(unary_union([q.region for q in others]))
        lid = r.lid = Cover([(r.room.heights[1] + ROOF, 0, 0)]) if r.cover.curved else r.cover.raised(LINING / 2 if r.cover.pieces else ROOF)     # flat over a curve. Under a roof that is drawn, it stays inside it
        for s, p in lid.split(out): m.caps.append((s, p))
        for a, b in edges(out, -1):
            mid = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            if all(q.region.distance(mid) > 1 for q in others): m.rises += faces(m, a, b, lid, [], None)


def opened(m, g, cover, lets):
    """The ceiling of a room under a roof with dormers and windows in it. The faces up into them join those of the floor."""
    holes = unary_union([q.hole for q in lets])
    slopes = NS(region=g.difference(holes), cover=cover)
    for q in lets:
        if q.kind != 'dormer':                             # straight up through the roof, to its glass
            for a, b in edges(q.hole, 1):
                p = cover.plane((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); h = [at([p], *k) for k in (a, b)]; top = LINING + q.thick + q.up
                m.rises.append([round(v, 1) for v in (*a, *b, h[0], h[1], h[1] + top, h[0] + top)])
            continue
        for a, b in edges(q.hole, 1):
            for x0, d0, x1, d1, *h in faces(m, a, b, Cover([], q.pieces), [slopes], None):
                if max(q.into(x0, d0), q.into(x1, d1)) > q.front + 1: m.rises.append([x0, d0, x1, d1, *h]); continue
                s, e = q.across(x0, d0), q.across(x1, d1)  # the front, with its window
                mix = lambda t: [x0 + (x1 - x0) * t, d0 + (d1 - d0) * t, h[0] + (h[1] - h[0]) * t, h[3] + (h[2] - h[3]) * t]
                stops = sorted({0, 1, *(t for v in (-q.half, q.half) for t in [(v - s) / (e - s)] if 0 < t < 1)})
                for t, u in zip(stops, stops[1:]):
                    (xa, da, la, ta), (xb, db, lb, tb) = mix(t), mix(u); glass = abs(q.across((xa + xb) / 2, (da + db) / 2)) < q.half
                    for f in [[la, lb, q.sill, q.sill], [q.head, q.head, tb, ta]] if glass else [[la, lb, tb, ta]]:
                        if max(f[2] - f[1], f[3] - f[0]) > 2: m.rises.append([round(v, 1) for v in (xa, da, xb, db, *f)])
    return Cover(cover.planes, [(s, p) for f, p in cover.pieces for s in [f.difference(holes)] if s.area > 100] + [k for q in lets for k in q.pieces])


def span(r):
    h = [at([k], *p) for g in flat(r.region) for s, k in r.cover.split(g) for q in flat(s) for p in q.exterior.coords]
    return round(min(h)), round(max(h))


def edges(g, way):
    """The straight edges of a shape with its inside on the side that faces come from: 1 inside, -1 outside."""
    for q in flat(g):
        q = orient(q, way)
        for ring in (q.exterior, *q.interiors):
            for a, b in zip(ring.coords, ring.coords[1:]):
                if math.dist(a, b) > 1: yield a, b


def faces(m, a, b, cover, others, solid):
    """Upright faces on one edge, between this ceiling and what is beside it, as [x, d, x, d, four heights]."""
    L, out = math.dist(a, b), []
    put = lambda t: (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    line, cut = LineString([a, b]), {0, 1, *(i / math.ceil(L / LONG) for i in range(1, math.ceil(L / LONG)))}
    beside = [q for q in others if q.region.distance(line) < 1]

    def meet(ps):                                          # where two planes are equally high along the edge
        for i, p in enumerate(ps):
            for q in ps[i + 1:]:
                u, v = (p[0] - q[0] + (p[1] - q[1]) * x + (p[2] - q[2]) * d for x, d in (a, b))
                if u * v < 0: cut.add(u / (u - v))
    covers = [cover, *(q.cover for q in beside)]
    curved = any(c.curved for c in covers)
    if curved:                                             # at the sides of each strip
        for c in covers:
            if not c.curved: meet(c.beside(line)); continue
            for s, _ in c.pieces:
                near = line.intersection(s)
                cut |= {min(1, max(0, math.dist(a, p) / L)) for q in getattr(near, 'geoms', [near]) for p in q.coords}
    else: meet([*cover.beside(line), (m.ceiling, 0, 0), *(p for q in beside for p in q.cover.beside(line))])
    for q in beside:
        near = line.intersection(q.region.buffer(1))
        for s in getattr(near, 'geoms', [near]):
            for p in s.coords: cut.add(min(1, max(0, math.dist(a, p) / L)))
    if solid is not None and not all(cover.at(*p) >= m.ceiling for p in (a, b)):
        near = line.intersection(solid.buffer(.5))
        for s in getattr(near, 'geoms', [near]):
            if s.geom_type == 'LineString':
                for p in s.coords: cut.add(min(1, max(0, math.dist(a, p) / L)))

    def pair(t, u):                                        # the two ceilings that meet on this part of the edge
        mid = Point(put((t + u) / 2))
        next_to = next((o for o in beside if o.region.distance(mid) < 1), None)
        return mid, next_to, cover.plane(mid.x, mid.y), next_to.cover.plane(mid.x, mid.y) if next_to else (m.ceiling, 0, 0)
    if curved:                                             # and where a strip passes the height of what is beside it
        now = sorted(cut)
        for t, u in zip(now, now[1:]):
            if (u - t) * L < 1: continue
            _, _, mine, other = pair(t, u); v, w = (at([mine], *put(k)) - at([other], *put(k)) for k in (t, u))
            if v * w < 0: cut.add(t + (u - t) * v / (v - w))
    cut = sorted(cut)
    for t, u in zip(cut, cut[1:]):
        if (u - t) * L < 1: continue
        p, q = put(t), put(u)
        mid, next_to, mine, other = pair(t, u)
        h, n = [at([mine], *k) for k in (p, q)], [at([other], *k) for k in (p, q)]
        if sum(h) > sum(n) + 2: out.append([*p, *q, n[0], n[1], h[1], h[0]])
        elif sum(h) < sum(n) - 2 and not next_to and solid is not None and solid.distance(mid) > 1: out.append([*q, *p, h[1], h[0], n[0], n[1]])     # seen from the higher side
    return [[round(v, 1) for v in f] for f in out]


def low_places(m):
    """Where the ceiling is too low to walk."""
    return [g for r in m.tall for s, p in (r.cover.split(r.region) if r.cover.pieces else [(r.region, p) for p in r.planes]) for g in [under(s, p, HEAD)] if not g.is_empty]


def dips(m, shape):
    """The lowest point of the roof over a shape, where the roof comes lower than the walls of floor m. Otherwise None."""
    h = [at([p], *k) for s, p in m.under or () for q in flat(s.intersection(shape)) for k in q.exterior.coords]
    return min(h) if h and min(h) < m.ceiling - 1 else None


def lower(m):
    """Where the roof comes lower than the walls of floor m. Nothing at the height of their top is there."""
    return [s for q, p in m.under for s in flat(under(q, p, m.ceiling))]


def wall_tops(m):
    """What the walls and columns of a floor end in under a roof that starts lower than they do: [(shape, plane)]."""
    level, g = (m.ceiling, 0, 0), unary_union([Polygon(p[0], p[1:]) for p in m.bands[-1][2]] + [box(x - w / 2, d - l / 2, x + w / 2, d + l / 2) for x, d, w, l in m.columns])
    low = [(s, p) for q, p in m.under for s in [unary_union(flat(under(q.intersection(g), p, level)))] if s.area > 100]
    rest = unary_union(flat(g.difference(unary_union([s for s, _ in low]))))
    return low + ([(rest, level)] if rest.area > 100 else [])


def lowest(r, shape):
    """The lowest point of a ceiling over a shape, or None."""
    g = r.region.intersection(shape)
    h = [at([k], *p) for s, k in r.cover.split(g) for q in flat(s) for p in q.exterior.coords] if r.cover.pieces else [at(r.planes, *p) for q in flat(g) for p in q.exterior.coords]
    return min(h) if h else None


def join(below, m, solid):
    """Open rooms of the floor below: cut the hole in this floor and say what is wrong."""
    bad, voids = [], []
    for r in below.tall:
        top = span(r)[1] if r.region.intersection(m.shell).area > 1e4 else 0
        if top > below.height - 50: bad.append(f'room "{r.room.name}": its ceiling reaches {top:.0f}, into the floor above, which starts at {below.height:g}. Make it lower, or write ceiling: open')
    for r in below.opens:
        if r.region.difference(m.shell).area > 1e4:
            bad.append(f'room "{r.room.name}": ceiling: open needs the floor above to reach over the whole room. Without a floor above, give the height'); continue
        r.hole = unary_union(flat(r.region.difference(unary_union([solid, *(box(x - w / 2, d - l / 2, x + w / 2, d + l / 2) for x, d, w, l in m.columns)])))).simplify(1)
        voids.append(r)
    return bad, voids


def guard(hole, others, solid):
    """Railings around a hole, where there is floor beside it and no wall."""
    out, thick = [], solid.buffer(80)
    for g in flat(hole):
        for ring in (g.exterior, *g.interiors):
            for p, q in zip(ring.coords, ring.coords[1:]):
                t = LineString([p, q])
                left = t.difference(unary_union([thick, *(o.buffer(20) for o in others)]))
                out += [[round(v) for v in (*s.coords[0], *s.coords[-1])] for s in getattr(left, 'geoms', [left]) if s.length > 150]
    return out

"""Work out the steps, landings and walking line of a staircase from its outline."""
import math
from types import SimpleNamespace as NS
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

AHEAD = {'down': (0, 1), 'right': (1, 0), 'up': (0, -1), 'left': (-1, 0)}
STEP, GAP = 175, 100                                       # usual step height, and the gap between the two flights of a U


POST, LAST = 60, 50                                        # of a spiral: radius of its post, and how many degrees the landing at the top takes


def spiral(at, up, turn, leave, rise):
    """Steps around a post. up is the way you walk onto the first step, towards the post. turn: right keeps the post on
    your right hand, so you climb clockwise. leave is the way you walk off at the top. Angles run clockwise on the page."""
    (f, g), s = AHEAD[up], -1 if turn == 'left' else 1
    out = AHEAD[leave] if leave else (-f, -g)
    c = [(at[0] + at[2]) / 2, (at[1] + at[3]) / 2]
    r = min(at[2] - at[0], at[3] - at[1]) / 2
    n = max(3, round(rise / 200))
    way = POST + (r - POST) * .6                            # where people walk
    start = math.degrees(math.atan2(-g, -f))
    base = s * (math.degrees(math.atan2(out[1], out[0])) - start) % 360
    best = None
    for sweep in (base, base + 360):                       # the shortest way round with steps that are deep enough and room for your head
        if sweep < 180 or sweep > 360 and rise * 360 / sweep < 1990: continue
        deep = math.radians((sweep - LAST / 2) / (n - 1.5)) * way
        if best is None or best[1] < 190: best = (sweep, deep)
    if not best: raise ValueError('people would hit their head on the turn above. Let them walk off on another side: set leave, or try the other turn')
    sweep, going = best
    a = (sweep - LAST / 2) / (n - 1.5)
    P = lambda deg, q: (c[0] + q * math.cos(math.radians(start + s * deg)), c[1] + q * math.sin(math.radians(start + s * deg)))
    k, up_to, m = rise / n, sweep - LAST / 2, math.ceil(sweep / 15)
    line = [(*P(0, r), 0)] + [(*P(t, way), min(rise, k + (rise - k) * t / up_to)) for t in (sweep * i / m for i in range(m + 1))] + [(*P(sweep, r), rise)]
    hole = Polygon([(c[0] + r * math.cos(math.radians(i * 10)), c[1] + r * math.sin(math.radians(i * 10))) for i in range(36)])
    foot, head = P(0, r + 350), P(sweep, r + 350)
    return NS(flights=[], landings=[], winders=[], outside=[], line=line, hole=hole, foot=list(foot), head=list(head), rise=rise, steps=n, width=r - POST, going=going, at=list(at),
              spiral=dict(c=c, r=r, post=POST, start=start, way=s, step=a, n=n, sweep=sweep, last=LAST))


def around(st, deg, r=None):
    """A point of a spiral: degrees from the middle of its first step, at its edge or at radius r."""
    q = st.spiral
    t = math.radians(q['start'] + q['way'] * deg)
    return q['c'][0] + (r or q['r']) * math.cos(t), q['c'][1] + (r or q['r']) * math.sin(t)


TURNS = 3                                                  # winders in a corner: steps that turn around its inner end


def share(n, runs):
    """Divide n steps over two or three flights by their length. The first and the last flight of three are as long."""
    if len(runs) == 2:
        first = min(n - 1, max(1, round(n * runs[0] / sum(runs))))
        return [first, n - first]
    first = min((n - 1) // 2, max(1, round(n * runs[0] / sum(runs))))
    return [first, n - 2 * first, first]


def turning(P, corner, exit, start, k, more):
    """The winders of one corner. P: from sums along and across to the plan. corner: its square, where the inner end is at the lower left when people
    come in from the left. exit: 0 for the first corner, 1 for the second. more: how much further its last (or first) step reaches, in a U."""
    a, s, w = corner
    def outer(t):                                          # where the line at this many degrees meets the outside of the corner
        u = math.tan(math.radians(t)) if t < 45 else 1 / math.tan(math.radians(t)) if t < 90 else 0
        return ((a + w * u, s - w) if t < 45 else (a + w, s - w * u)) if not exit else ((a + w, s + w * u) if t < 45 else (a + w * u, s + w))
    each, steps, rails = 90 / TURNS, [], []
    for i in range(TURNS):
        ring = [(a, s), outer(i * each), *([outer(45)] if i * each < 45 < (i + 1) * each else []), outer((i + 1) * each)]
        if more and i == (0 if exit else TURNS - 1): ring = [(a, s - more), (a + w, s - more), *ring[1:]] + [(a, s)] if exit else [*ring, (a + w, s + more), (a, s + more)]
        steps.append(NS(ring=[P(*q) for q in ring], h=start + (i + 1) * k))
    stops = sorted({0, 45, 90, *(i * each for i in range(1, TURNS))})
    for t, u in zip(stops, stops[1:]): rails.append([*P(*outer(t)), start + TURNS * k * t / 90, *P(*outer(u)), start + TURNS * k * u / 90])
    if more: q, end = start + TURNS * k * (not exit), -more if exit else more; rails.append([*P(a + w, s), q, *P(a + w, s + end), q])
    way = lambda t: (a + w / 2 * math.sin(math.radians(t)), s - w / 2 * math.cos(math.radians(t))) if not exit else (a + w / 2 * math.cos(math.radians(t)), s + w / 2 * math.sin(math.radians(t)))
    return steps, rails, [(*P(*way(t)), start + TURNS * k * t / 90) for t in range(0, 91, 15)]


def wound(P, rect, dirs, shape, L, W, w, n, rise):
    """Stairs that turn on winders in place of landings, and stairs in three flights around a well, with either."""
    turns = 1 if shape == 'l' else 2
    m, k, g = n - TURNS * turns, rise / n, L - w
    if m < (3 if shape == 'three' else 2): raise ValueError('there are too few steps for winders. Leave winders out')
    runs = [g, W - w] if shape == 'l' else [g, g] if shape == 'u' else [g, W - 2 * w, g]
    counts = [m // 2, m - m // 2] if shape == 'u' else share(m, runs)
    gap = (W - 2 * w) / 2 if shape == 'u' else 0
    places = [(0, g, 0, w), (g, L, w, W)] if shape == 'l' else [(0, g, 0, w), (0, g, W - w, W)] if shape == 'u' else [(0, g, 0, w), (g, L, w, W - w), (0, g, W - w, W)]
    ways = [dirs[0], dirs[1]] if shape == 'l' else [dirs[0], dirs[2]] if shape == 'u' else dirs
    starts = [(0, w / 2), (L - w / 2, w), (g, W - w / 2)] if shape != 'u' else [(0, w / 2), (g, W - w / 2)]
    ends = [(g, w / 2), (L - w / 2, W if shape == 'l' else W - w), (0, W - w / 2)] if shape != 'u' else [(g, w / 2), (0, W - w / 2)]
    corners = [(g, w, w), (g, W - w, w)][:turns]
    flights, winders, outside, line, h = [], [], [], [], 0
    def corner(i):
        nonlocal h
        steps, rail, way = turning(P, corners[i], i, h, k, gap)
        winders.extend(steps); outside.extend(rail); line.extend(way)
        h += TURNS * k
    for i, (place, way, count) in enumerate(zip(places, ways, counts)):
        up_to = h + count * k
        flights.append(NS(rect=rect(*place), dir=way, h0=h, h1=up_to, n=count))
        if i == 0 or line[-1][:2] != P(*starts[i]): line.append((*P(*starts[i]), h))
        line.append((*P(*ends[i]), up_to)); h = up_to
        for c in (0, 1) if shape == 'u' and i == 0 else (i,) if shape != 'u' and i < turns else (): corner(c)
    flights[-1].h1 = rise; line[-1] = (*line[-1][:2], rise)
    clean = [line[0]] + [q for p, q in zip(line, line[1:]) if math.dist(p[:2], q[:2]) > .5]
    return flights, winders, outside, clean, [r / c for r, c in zip(runs, counts)], [rect(a, a + v, min(s, s + e * v), max(s, s + e * v)) for (a, s, v), e in zip(corners, (-1, 1))]


def build(at, up, shape, turn, width, rise, leave=None, winders=False):
    """The stairs fill the rectangle at. The first flight starts at the edge behind you when you look towards up.

    Returns flights (rect, direction, height at the start and end, number of steps), landings (rect, height), the walking
    line [(x, d, height), ...] and the outline of the opening in the floor above. winders: steps that turn in place of a landing.
    """
    if shape == 'spiral': return spiral(at, up, turn, leave, rise)
    f = AHEAD[up]
    r = (-f[1], f[0])                                      # to the right when walking up the first flight (d runs down)
    corners = [(at[0], at[1]), (at[2], at[1]), (at[2], at[3]), (at[0], at[3])]
    along = [x * f[0] + d * f[1] for x, d in corners]
    side = [x * r[0] + d * r[1] for x, d in corners]
    L, W = max(along) - min(along), max(side) - min(side)
    a0, s0 = min(along), min(side) if turn != 'left' else max(side)
    k = 1 if turn != 'left' else -1
    P = lambda a, s: ((a0 + a) * f[0] + (s0 + k * s) * r[0], (a0 + a) * f[1] + (s0 + k * s) * r[1])

    def rect(a, b, s, t):
        (x0, y0), (x1, y1) = P(a, s), P(b, t)
        return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]
    n = max(2, round(rise / STEP))
    name = {v: u for u, v in AHEAD.items()}
    cross = name[(k * r[0], k * r[1])]
    back = name[(-f[0], -f[1])]
    steps, outside, corners = [], [], []
    if winders or shape == 'three':
        w = (W - GAP) / 2 if shape == 'u' else width or (min(1000, W / 2, L / 2) if shape == 'l' else min(1000, W / 3, L / 2))
        if L - w <= 0 or W - (w if shape == 'l' else 2 * w) <= 0: raise ValueError('it is too small for its flights')
    if winders:
        flights, steps, outside, line, runs, corners = wound(P, rect, [up, cross, back], shape, L, W, w, n, rise)
        landings = []
    elif shape == 'three':
        g, m = L - w, W - 2 * w
        counts, heights = share(n, [g, m, g]), [0]
        for c in counts: heights.append(rise * sum(counts[:len(heights)]) / n)
        flights = [NS(rect=rect(*q), dir=way, h0=heights[i], h1=heights[i + 1], n=counts[i]) for i, (q, way) in enumerate((((0, g, 0, w), up), ((g, L, w, W - w), cross), ((0, g, W - w, W), back)))]
        landings = [NS(rect=rect(g, L, 0, w), h=heights[1]), NS(rect=rect(g, L, W - w, W), h=heights[2])]
        line = [(*P(a, s), heights[i]) for a, s, i in ((0, w / 2, 0), (g, w / 2, 1), (L - w / 2, w / 2, 1), (L - w / 2, w, 1), (L - w / 2, W - w, 2), (L - w / 2, W - w / 2, 2), (g, W - w / 2, 2), (0, W - w / 2, 3))]
        runs = [g / counts[0], m / counts[1], g / counts[2]]
    elif shape == 'u':
        w = (W - GAP) / 2
        go = L - w
        n1 = n // 2
        h = rise * n1 / n
        flights = [NS(rect=rect(0, go, 0, w), dir=up, h0=0, h1=h, n=n1), NS(rect=rect(0, go, W - w, W), dir=back, h0=h, h1=rise, n=n - n1)]
        landings = [NS(rect=rect(go, L, 0, W), h=h)]
        line = [(*P(0, w / 2), 0), (*P(go, w / 2), h), (*P(L - w / 2, w / 2), h), (*P(L - w / 2, W - w / 2), h), (*P(go, W - w / 2), h), (*P(0, W - w / 2), rise)]
        runs = [go / max(1, n1), go / max(1, n - n1)]
    elif shape == 'l':
        w = width or min(1000, W / 2, L / 2)
        g1, g2 = L - w, W - w
        n1 = min(n - 1, max(1, round(n * g1 / (g1 + g2))))
        h = rise * n1 / n
        flights = [NS(rect=rect(0, g1, 0, w), dir=up, h0=0, h1=h, n=n1), NS(rect=rect(g1, L, w, W), dir=cross, h0=h, h1=rise, n=n - n1)]
        landings = [NS(rect=rect(g1, L, 0, w), h=h)]
        line = [(*P(0, w / 2), 0), (*P(g1, w / 2), h), (*P(L - w / 2, w / 2), h), (*P(L - w / 2, w), h), (*P(L - w / 2, W), rise)]
        runs = [g1 / n1, g2 / (n - n1)]
    else:
        w = W
        flights = [NS(rect=rect(0, L, 0, W), dir=up, h0=0, h1=rise, n=n)]
        landings = []
        line = [(*P(0, W / 2), 0), (*P(L, W / 2), rise)]
        runs = [L / n]
    hole = unary_union([box(*q) for q in [f.rect for f in flights + landings] + corners])
    if shape in ('u', 'three'):
        hole = box(*at)
    ends = []                                              # places to stand just before and just after the stairs
    for (x, d, _), (x1, d1, _) in ((line[0], line[1]), (line[-1], line[-2])):
        q = math.hypot(x - x1, d - d1)
        ends.append([x + (x - x1) / q * 350, d + (d - d1) / q * 350])
    return NS(flights=flights, landings=landings, line=line, hole=hole, foot=ends[0], head=ends[1], rise=rise, steps=n, width=w, going=min(runs), at=list(at), spiral=None, winders=steps, outside=outside)


def rails(st, solid):
    """Open sides: of each flight below, and of the opening above. Sides along a wall need no railing."""
    shut = lambda p, q: solid.intersects(box(min(p[0], q[0]) - 60, min(p[1], q[1]) - 60, max(p[0], q[0]) + 60, max(p[1], q[1]) + 60)) and \
        solid.buffer(80).intersection(_line(p, q)).length > .6 * math.dist(p, q)
    st.rails = []
    if st.spiral:                                          # along the edge, one piece for each step, and across the far side of the landing
        q, k = st.spiral, st.rise / st.steps
        for i in range(1, q['n'] - 1):
            a, b = (q['step'] * (i + t) for t in (-.5, .5))
            st.rails.append([*around(st, a), k * (i + .5), *around(st, b), min(st.rise, k * (i + 1.5))])
        a = q['sweep'] + q['last'] / 2
        st.rails.append([*around(st, a, q['post']), st.rise, *around(st, a), st.rise])
        return
    for f in st.flights:
        a, b, c, e = f.rect
        dx, dy = AHEAD[f.dir]
        for p, q in (((a, b), (c, b)), ((a, e), (c, e))) if dx else (((a, b), (a, e)), ((c, b), (c, e))):
            if (q[0] - p[0]) * dx + (q[1] - p[1]) * dy < 0:
                p, q = q, p
            if not shut(p, q):
                st.rails.append([*p, f.h0, *q, f.h1])
    st.rails += [r for r in st.outside if not shut(r[:2], r[3:5])]
    for g in st.landings:
        a, b, c, e = g.rect
        for p, q in (((a, b), (c, b)), ((c, b), (c, e)), ((c, e), (a, e)), ((a, e), (a, b))):
            m = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
            joins = any(_line(p, q).distance(box(*f.rect)) < 5 and _line(p, q).intersection(box(*f.rect).buffer(5)).length > 300 for f in st.flights)
            if not shut(p, q) and not joins:
                st.rails.append([*p, g.h, *q, g.h])


def edge(st, solid, gone=None):
    """Railings around the opening in the floor above, leaving out walls and the way off the stairs."""
    out = []
    if st.spiral:                                          # all around, except where you walk off
        q = st.spiral
        free, ring = 360 - q['last'], []
        m = round(free / 15)
        for i in range(m):
            a, b = (around(st, q['sweep'] + q['last'] / 2 + free * (i + t) / m) for t in (0, 1))
            t = _line(a, b)
            if solid.buffer(80).intersection(t).length > .6 * t.length or gone and gone.buffer(20).intersection(t).length > .6 * t.length: continue
            out.append([round(v) for v in (*a, *b)])
        return out
    x, d, _ = st.line[-1]
    ring = list(st.hole.exterior.coords)
    for p, q in zip(ring, ring[1:]):
        t = _line(p, q)
        if t.length < 50 or solid.buffer(80).intersection(t).length > .6 * t.length:
            continue
        way = box(x - 10, d - 10, x + 10, d + 10).buffer(st.width / 2, cap_style='square', join_style='mitre')
        gap = way if t.distance(box(x - 1, d - 1, x + 1, d + 1)) < 5 else None
        left = t.difference(gap) if gap else t
        if gone: left = left.difference(gone.buffer(20))
        out += [[*g.coords[0], *g.coords[-1]] for g in getattr(left, 'geoms', [left]) if g.length > 150]
    return [[round(v) for v in r] for r in out]


def _line(p, q):
    from shapely.geometry import LineString
    return LineString([p, q])


def symbol(st):
    """Lines for the 2D drawing: every step, the edges, and an arrow pointing up."""
    out = []
    if st.spiral:
        q = st.spiral
        ring = [around(st, i * 10) for i in range(36)]
        out += [[*a, *b] for a, b in zip(ring, ring[1:] + ring[:1])]
        post = [around(st, i * 45, q['post']) for i in range(8)]
        out += [[*a, *b] for a, b in zip(post, post[1:] + post[:1])]
        for t in [q['step'] * (i - .5) for i in range(q['n'])] + [q['sweep'] + q['last'] / 2]: out.append([*around(st, t, q['post']), *around(st, t)])
    for f in st.flights:
        a, b, c, e = f.rect
        dx, dy = AHEAD[f.dir]
        out += [[a, b, c, b], [a, e, c, e], [a, b, a, e], [c, b, c, e]]
        for i in range(1, f.n):
            t = i / f.n
            out.append([a + (c - a) * t, b, a + (c - a) * t, e] if dx else [a, b + (e - b) * t, c, b + (e - b) * t])
    for g in st.winders: out += [[*p, *q] for p, q in zip(g.ring, g.ring[1:] + g.ring[:1])]
    for g in st.landings:
        a, b, c, e = g.rect
        out += [[a, b, c, b], [a, e, c, e], [a, b, a, e], [c, b, c, e]]
    pts = [p[:2] for p in st.line]
    out += [[*p, *q] for p, q in zip(pts, pts[1:]) if math.dist(p, q) > 1]
    (x0, d0), (x1, d1) = pts[-2:]
    k = math.dist((x0, d0), (x1, d1))
    ux, ud = (x1 - x0) / k, (d1 - d0) / k
    out += [[x1, d1, x1 - 160 * ux + s * 90 * ud, d1 - 160 * ud - s * 90 * ux] for s in (-1, 1)]
    return [[round(v, 1) for v in q] for q in out]

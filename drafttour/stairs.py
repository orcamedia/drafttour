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
    return NS(flights=[], landings=[], line=line, hole=hole, foot=list(foot), head=list(head), rise=rise, steps=n, width=r - POST, going=going, at=list(at),
              spiral=dict(c=c, r=r, post=POST, start=start, way=s, step=a, n=n, sweep=sweep, last=LAST))


def around(st, deg, r=None):
    """A point of a spiral: degrees from the middle of its first step, at its edge or at radius r."""
    q = st.spiral
    t = math.radians(q['start'] + q['way'] * deg)
    return q['c'][0] + (r or q['r']) * math.cos(t), q['c'][1] + (r or q['r']) * math.sin(t)


def build(at, up, shape, turn, width, rise, leave=None):
    """The stairs fill the rectangle at. The first flight starts at the edge behind you when you look towards up.

    Returns flights (rect, direction, height at the start and end, number of steps), landings (rect, height), the walking
    line [(x, d, height), ...] and the outline of the opening in the floor above.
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
    if shape == 'u':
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
    hole = unary_union([box(*q.rect) for q in flights + landings])
    if shape == 'u':
        hole = box(*at)
    ends = []                                              # places to stand just before and just after the stairs
    for (x, d, _), (x1, d1, _) in ((line[0], line[1]), (line[-1], line[-2])):
        q = math.hypot(x - x1, d - d1)
        ends.append([x + (x - x1) / q * 350, d + (d - d1) / q * 350])
    return NS(flights=flights, landings=landings, line=line, hole=hole, foot=ends[0], head=ends[1], rise=rise, steps=n, width=w, going=min(runs), at=list(at), spiral=None)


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

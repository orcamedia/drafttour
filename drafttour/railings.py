"""Railings: on the open sides of a balcony or terrace, and wherever a plan draws one.

A room marked as a balcony gets a railing along each of its sides that lies on the edge of the building with no wall,
column, door or window on it. The editor finds the same pieces with drafttour/editor/railings.js: keep the two alike.
"""
import math

# what each kind is called in the editor and on the room schedule
TYPES = {'glass': 'Glass', 'bars': 'Upright bars', 'rails': 'Level rails', 'timber': 'Timber', 'parapet': 'Low wall', 'parapet_glass': 'Low wall with glass'}
WORDS = {'glass': 'glass railing', 'bars': 'railing of upright bars', 'rails': 'railing of level rails', 'timber': 'timber railing', 'parapet': 'low wall', 'parapet_glass': 'low wall with glass'}   # in a sentence
WIDTH = dict(glass=40, bars=50, rails=50, timber=70, parapet=100, parapet_glass=100)       # as drawn on the plan, in mm
HEIGHT, LOWEST, HIGHEST = 1100, 300, 1500
INSET, NEAR, SHORT = 60, 250, 300                          # its middle from the edge of the floor, how far a room may stop short of that edge, the shortest piece


def merge(spans):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + 1: out[-1][1] = max(out[-1][1], b)
        else: out.append([a, b])
    return out


def minus(spans, a, b):
    out = []
    for s, e in spans:
        if b <= s or a >= e: out.append([s, e]); continue
        if a > s: out.append([s, a])
        if b < e: out.append([b, e])
    return out


def clip(c, u, ring):
    """The stretch of the line c + u * t that lies in a convex ring, as (t0, t1), or None."""
    turn = 1 if sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(ring, ring[1:] + ring[:1])) > 0 else -1
    lo, hi = -math.inf, math.inf
    for p, q in zip(ring, ring[1:] + ring[:1]):
        n = (-(q[1] - p[1]) * turn, (q[0] - p[0]) * turn)  # points into the ring
        num, den = (c[0] - p[0]) * n[0] + (c[1] - p[1]) * n[1], u[0] * n[0] + u[1] * n[1]
        if abs(den) < 1e-9:
            if num < 0: return None
            continue
        t = -num / den
        if den > 0: lo = max(lo, t)
        else: hi = min(hi, t)
    return (lo, hi) if lo < hi - 1e-6 else None


def band(p, q, t):
    """The ring of a wall from p to q that is t thick, a little longer at both ends so that corners are covered."""
    l = math.dist(p, q) or 1
    u, n = ((q[0] - p[0]) / l * t / 2, (q[1] - p[1]) / l * t / 2), (-(q[1] - p[1]) / l * t / 2, (q[0] - p[0]) / l * t / 2)
    return [[p[0] - u[0] + n[0], p[1] - u[1] + n[1]], [q[0] + u[0] + n[0], q[1] + u[1] + n[1]], [q[0] + u[0] - n[0], q[1] + u[1] - n[1]], [p[0] - u[0] - n[0], p[1] - u[1] - n[1]]]


def open_sides(outline, edges, blockers):
    """The middle lines of the railings of a balcony, each a list of [x, d] points.

    outline: the ring of the building. edges: the sides of the balcony's rooms as (p, q). blockers: convex rings where a wall or a column stands."""
    n = len(outline)
    turn = 1 if sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(outline, outline[1:] + outline[:1])) > 0 else -1
    sides, runs = [], []
    for i in range(n):
        a, b = outline[i], outline[(i + 1) % n]
        L = math.dist(a, b)
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L) if L >= 1 else (1, 0)
        inn = (-u[1] * turn, u[0] * turn)                  # points into the building
        sides.append((a, u, inn, L))
        spans = []
        for p, q in edges if L >= 1 else []:
            l = math.dist(p, q)
            if l < 1 or abs((q[0] - p[0]) * u[1] - (q[1] - p[1]) * u[0]) / l > .02: continue     # not along this side
            off = [(v[0] - a[0]) * inn[0] + (v[1] - a[1]) * inn[1] for v in (p, q)]
            if min(off) < -NEAR or max(off) > NEAR: continue
            t = sorted((v[0] - a[0]) * u[0] + (v[1] - a[1]) * u[1] for v in (p, q))
            lo, hi = (0 if t[0] <= NEAR else t[0]), (L if t[1] >= L - NEAR else t[1])     # a room that stops just short of a corner of the building has its railing reach it
            if hi - lo > 1: spans.append([lo, hi])
        spans = merge(spans)
        c = (a[0] + inn[0] * INSET, a[1] + inn[1] * INSET)
        for ring in blockers if spans else []:
            cut = clip(c, u, ring)
            if cut: spans = minus(spans, *cut)
        runs.append([s for s in spans if s[1] - s[0] >= SHORT or s[0] < 1 and s[1] > L - 1])      # a curved edge has many short sides

    def point(i, t):
        a, u, inn, _ = sides[i]
        return [a[0] + inn[0] * INSET + u[0] * t, a[1] + inn[1] * INSET + u[1] * t]

    def corner(i, j):                                      # where the lines of two sides meet
        (a, u, _, _), (_, v, _, _) = sides[i], sides[j]
        p, q = point(i, 0), point(j, 0)
        den = u[0] * v[1] - u[1] * v[0]
        if abs(den) < 1e-6: return q
        t = ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / den
        return [p[0] + u[0] * t, p[1] + u[1] * t]
    pieces = [(i, k) for i in range(n) for k in range(len(runs[i]))]
    joins = lambda p, q: q[0] == (p[0] + 1) % n and n > 1 and p[1] == len(runs[p[0]]) - 1 and q[1] == 0 and runs[p[0]][-1][1] >= sides[p[0]][3] - 1 and runs[q[0]][0][0] <= 1
    paths = []
    for k, piece in enumerate(pieces):
        i, r = piece
        t0, t1 = runs[i][r]
        before, after = pieces[k - 1], pieces[(k + 1) % len(pieces)]
        start = corner(before[0], i) if len(pieces) > 1 and joins(before, piece) else point(i, t0)
        end = corner(i, after[0]) if len(pieces) > 1 and joins(piece, after) else point(i, t1)
        if paths and len(pieces) > 1 and k and joins(before, piece): paths[-1].append(end)
        else: paths.append([start, end])
    if len(paths) > 1 and joins(pieces[-1], pieces[0]): paths[0] = paths.pop() + paths[0][1:]     # it goes on around the first corner
    return [[[round(x, 1), round(d, 1)] for x, d in p] for p in paths if sum(map(math.dist, p, p[1:])) >= SHORT]


def footprint(path, kind):
    """What a railing covers on the floor, as a shapely shape."""
    from shapely.geometry import LineString
    return LineString(path).buffer(WIDTH[kind] / 2, cap_style='flat', join_style='mitre')

"""Find lifts in a drawing: a small closed space with the word lift in it, or a cross on a layer or in a block for lifts.

Coordinates are plan coordinates in mm (x right, d down), as in the second half of dxf.py.
"""
import math
import re
from types import SimpleNamespace as NS
from shapely.geometry import Point, box
from shapely.ops import unary_union
from .lifts import LEAST, OUT, WALL

MOST = 3500                                                # inside, either way. A larger space is a room
KIND = r'lifts?\b|elevators?\b|evtr|aufzug|aufz[uü]ge|fahrstuhl|ascens|elevador|\bhiss\b'
NAMED = re.compile(rf'\b(?:{KIND})', re.I)                 # of a layer or a block
WORD = re.compile(rf'^\W*(?:(?:passenger|service|goods|fire|fireman\S*)\s+)?(?:{KIND}\w*)(?!.*\b(?:lobby|hall|room|machine|motor|pit|over)\b)', re.I)
SHORT = re.compile(r'^\W*elev\W*\d{0,2}\W*$', re.I)          # also a height, so it counts only in a shaft


def crosses(segs):
    """Pairs of lines from corner to corner of one upright box."""
    lines, out = [s for s in segs if min(abs(s.a[0] - s.b[0]), abs(s.a[1] - s.b[1])) > 600 and math.dist(s.a, s.b) < 1.5 * MOST], []
    size = [(*sorted((s.a[0], s.b[0])), *sorted((s.a[1], s.b[1])), (s.b[0] - s.a[0]) * (s.b[1] - s.a[1]) > 0) for s in lines]
    for i, p in enumerate(size):
        for q in size[i + 1:]:
            if p[4] != q[4] and all(abs(u - v) < 40 for u, v in zip(p[:4], q[:4])):
                out.append((p[0], p[2], p[1], p[3]))
    return out


def find(raw, walls, gaps, doors):
    """Returns the lifts and what to tell the person. The doors of the lifts are taken out of doors: a lift brings its own."""
    called, short = [n.at for n in raw.names if WORD.search(n.text)], [n.at for n in raw.names if SHORT.search(n.text)]
    drawn = [((x0 + x1) / 2, (d0 + d1) / 2) for x0, d0, x1, d1 in crosses([s for s in raw.drawn if NAMED.search(re.sub(r'[-_.$|*]+', ' ', s.layer))])]
    for b in raw.blocks + raw.marked:
        if NAMED.search(re.sub(r'[-_.$|*]+', ' ', b.name)) and b.pts:
            drawn.append(tuple((min(p[i] for p in b.pts) + max(p[i] for p in b.pts)) / 2 for i in (0, 1)))
    if not called and not drawn and not short: return [], []
    every = crosses(raw.drawn)
    firm = unary_union([box(*w[:4]) if isinstance(w, tuple) else w for w in walls] + [box(*g[:4]) for g in gaps])
    free = box(*firm.bounds).buffer(1000).difference(firm)
    rooms = [g for g in getattr(free, 'geoms', [free]) if max(g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1]) <= MOST and g.area > .85 * box(*g.bounds).area]
    out, notes = [], []
    for p in drawn + called + short:
        if any(box(*l.inner).buffer(WALL).contains(Point(p)) for l in out): continue
        at = next((g.bounds for g in rooms if g.contains(Point(p))), None)
        inner = next((q for q in every if box(*q).buffer(100).contains(Point(p)) and max(q[2] - q[0], q[3] - q[1]) <= MOST), None)
        if at and inner and sum(box(*at).contains(box(*q).centroid) for q in every) > 1: at = None       # several lifts side by side in one shaft
        if p in short and not at: continue
        if not (at or inner):
            if not firm.convex_hull.contains(Point(p)): continue      # in a list of signs, or in another drawing
            notes.append(f'The lift near {p[0]:.0f}, {p[1]:.0f} (drawing position in mm) has no closed shaft around it, so it was left out.')
            continue
        if at:                                             # names side by side share a shaft without a wall between them
            same = [q for q in called + short if box(*at).contains(Point(q))]
            k = 0 if at[2] - at[0] > at[3] - at[1] else 1
            wide = (at[k + 2] - at[k]) / max(1, len(same))
            if len(same) > 1 and wide >= LEAST[0] - 2 * WALL and len({int((q[k] - at[k]) / wide) for q in same}) == len(same):
                n = int((p[k] - at[k]) / wide)
                at = [at[k] + n * wide if i == k else at[k] + (n + 1) * wide if i == k + 2 else v for i, v in enumerate(at)]
        inner = [round(v) for v in at or inner]
        l = NS(inner=inner, at=[inner[0] - WALL, inner[1] - WALL, inner[2] + WALL, inner[3] + WALL], sure=True)
        door(l, gaps, doors)
        v = l.door in ('left', 'right')
        size = l.at[2] - l.at[0], l.at[3] - l.at[1]
        if size[v] < LEAST[0] or size[1 - v] < LEAST[1]:
            notes.append(f'The lift near {p[0]:.0f}, {p[1]:.0f} (drawing position in mm) was left out: inside, its shaft must be at least {LEAST[0] - 2 * WALL} mm along the door and {LEAST[1] - 2 * WALL} mm deep.')
            continue
        out.append(l)
    for i, l in enumerate(out):                            # side by side in one shaft: the wall between them is shared
        for q in out[:i]:
            for k in (0, 1):
                a, b = (l, q) if l.at[k] < q.at[k] else (q, l)
                if 0 < a.at[k + 2] - b.at[k] <= 2 * WALL + 40 and min(l.at[3 - k], q.at[3 - k]) - max(l.at[1 - k], q.at[1 - k]) > 200:
                    a.at[k + 2] = b.at[k] = round((a.at[k + 2] + b.at[k]) / 2)
    for l in out:
        doors[:] = [d for d in doors if not any(d is q for q in l.own)]
    return out, notes


def door(l, gaps, doors):
    """The side with an opening. A drawn door counts before an opening without one."""
    x0, d0, x1, d1 = l.inner
    beside = dict(up=(x0, d0 - 450, x1, d0 + 60), down=(x0, d1 - 60, x1, d1 + 450), left=(x0 - 450, d0, x0 + 60, d1), right=(x1 - 60, d0, x1 + 450, d1))

    def on(name, at, v):
        b = beside[name]
        k = 1 if v else 0                                  # along the wall
        touch = max(at[1 - k], b[1 - k]) <= min(at[3 - k], b[3 - k])
        close = abs({'up': at[3] - d0, 'down': at[1] - d1, 'left': at[2] - x0, 'right': at[0] - x1}[name]) < 80
        return v == (name in ('left', 'right')) and touch and close and min(at[2 + k], b[2 + k]) - max(at[k], b[k]) > .7 * (at[2 + k] - at[k])
    l.own = [d for name in OUT for d in doors if on(name, d.at, d.v)]
    sides = {name for name in OUT for d in l.own if on(name, d.at, d.v)} or {name for name in OUT for g in gaps if on(name, g[:4], g[4])}
    l.sure = len(sides) == 1
    l.door = min(sides or OUT, key=list(OUT).index)

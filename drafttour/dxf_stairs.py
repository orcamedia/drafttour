"""Find staircases in the linework of a DXF stair layer: evenly spaced lines are steps, and steps side by side are a flight.

Coordinates are plan coordinates in mm (x right, d down), as in the second half of dxf.py.
"""
import math
import re
from collections import Counter
from types import SimpleNamespace as NS
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union
from . import dxf_spirals
from .stairs import AHEAD

DEEP = 170, 420                                            # a step is this deep
WIDE = 600, 4500                                           # and a flight this wide
UP, DOWN = re.compile(r'^\W*up\b', re.I), re.compile(r'^\W*(dn|dwn|down)\b', re.I)
WAY = {v: k for k, v in AHEAD.items()}


def arrows(segs):
    """Arrows drawn with loose lines: two short strokes that meet at the end of a longer line. (a point behind, the tip)."""
    size = [math.dist(s.a, s.b) for s in segs]
    ends = [(p, q, n) for s, n in zip(segs, size) for p, q in ((s.a, s.b), (s.b, s.a))]
    short, out = [e for e in ends if 60 <= e[2] <= 600], []
    for i, (p, q, n) in enumerate(short):
        for p2, q2, n2 in short[i + 1:]:
            if math.dist(p, p2) > 5 or abs(n - n2) > .1 * n:
                continue
            back = ((q[0] + q2[0]) / 2, (q[1] + q2[1]) / 2)
            reach = math.dist(p, back)
            if not .6 * n < reach < .99 * n:                # too blunt, or the same line twice
                continue
            ux, ud = (p[0] - back[0]) / reach, (p[1] - back[1]) / reach
            if any(m > max(500, 1.5 * n) and math.dist(a, p) < 40 and ((a[0] - b[0]) * ux + (a[1] - b[1]) * ud) / m > .98 for a, b, m in ends):
                out.append(NS(a=back, b=p))
    return out


def ladder(at):
    """The longest row of evenly spaced positions."""
    best = []
    for i, a in enumerate(at):
        for b in at[i + 1:]:
            step = b - a
            if step < DEEP[0]: continue
            if step > DEEP[1]: break
            run = [a, b]
            while True:
                nxt = min((p for p in at if abs(p - run[-1] - step) <= max(8, .05 * step)), key=lambda p: abs(p - run[-1] - step), default=None)
                if nxt is None: break
                run.append(nxt)
            if len(run) > len(best): best = run
    return best


def flights(lines):
    """Flights in one group of linework, the longest first. v: the steps run down the page, so people walk across it."""
    every = []
    for v in (0, 1):
        for a, b in {(round(s[0], -1), round(s[1], -1)) for spans in lines[v].values() for s in spans if WIDE[0] <= s[1] - s[0] <= WIDE[1]}:
            slack = .08 * (b - a)
            run = ladder(sorted(p for p, spans in lines[v].items() if any(s[0] <= a + slack and s[1] >= b - slack for s in spans)))
            if len(run) >= 3:
                every.append(NS(v=v, n=len(run), side=(a, b), lo=run[0], hi=run[-1], rect=(a, run[0], b, run[-1]) if not v else (run[0], a, run[-1], b)))
    out = []
    for f in sorted(every, key=lambda f: (-f.n, f.side[1] - f.side[0], f.rect)):
        if (f.n >= 4 or out) and not any(box(*f.rect).intersection(box(*g.rect)).area > .1 * min(box(*f.rect).area, box(*g.rect).area) for g in out):
            out.append(f)
    return out


def find(segs, tips, names, solid, axis_lines):
    """Returns the staircases and a list of things to tell the person."""
    found, notes = [], []
    if not segs:
        return found, notes
    tips = tips + arrows(segs)
    lines_of = [LineString([s.a, s.b]) for s in segs]
    whole = unary_union([q.buffer(DEEP[1] / 2 + 5) for q in lines_of])      # steps are often drawn without the sides that join them
    groups = [(g, [(s, q) for s, q in zip(segs, lines_of) if g.contains(q)]) for g in getattr(whole, 'geoms', [whole])]
    words = [NS(down=bool(DOWN.search(n.text)), at=n.at) for n in names if UP.search(n.text) or DOWN.search(n.text)]
    for g, own in groups:
        by = sorted((w for w in words if g.distance(Point(w.at)) < 1500 and min(groups, key=lambda q: q[0].distance(Point(w.at)))[0] is g), key=lambda w: g.distance(Point(w.at)))
        st = dxf_spirals.find([s for s, _ in own], tips, by)
        if st and st.up:
            found.append(st)
            continue
        if st:
            notes.append(f'The spiral stairs near {(st.at[0] + st.at[2]) / 2:.0f}, {(st.at[1] + st.at[3]) / 2:.0f} (drawing position in mm) were left out: they must be at least {2 * dxf_spirals.LEAST} mm across.')
            continue
        lines, _ = axis_lines([s for s, _ in own])
        fs = flights(lines)
        part = unary_union([box(*f.rect) for f in fs])
        rest, new = [q for _, q in own], bool(fs)
        while new:                                         # what touches the steps belongs to the stairs, a lift beside them does not
            new = [q for q in rest if q.distance(part) < 30]
            rest = [q for q in rest if q.distance(part) >= 30]
            part = unary_union([part] + new)
        x0, d0, x1, d1 = (round(u) for u in (part.bounds if fs else unary_union([q for _, q in own]).bounds))
        near = [w for w in words if box(x0, d0, x1, d1).distance(Point(w.at)) < 1500 and min(groups, key=lambda q: q[0].distance(Point(w.at)))[0] is g]
        word = min(near, key=lambda w: g.distance(Point(w.at)), default=None)
        mine = [t for t in tips if box(x0 - 200, d0 - 200, x1 + 200, d1 + 200).contains(Point(t.b))]
        where = f'{(x0 + x1) / 2:.0f}, {(d0 + d1) / 2:.0f}'
        if not fs:
            if len(own) >= 5 and max(x1 - x0, d1 - d0) > 1000:
                notes.append(f'Something on the stair layer near {where} (drawing position in mm) was not understood. Stairs at an angle and stairs narrower than 600 mm cannot be made.')
            continue
        for st in build(fs, lines, (x0, d0, x1, d1), where, notes):
            orient(st, word, mine, solid)
            st.winders = st.shape != 'straight' and winding([s for s, _ in own], st)
            if st.winders: st.n += 3 if st.shape == 'l' else 6
            found.append(st)
    return found, notes


def build(fs, lines, whole, where, notes):
    """Put flights together: straight, L, U or three around a well. Which end is the foot is decided later."""
    over = lambda p, q: min(p[1], q[1]) - max(p[0], q[0])
    cover = lambda *rs: [min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs)]
    straight = lambda f, **more: NS(shape='straight', v=f.v, at=list(f.rect), n=f.n, note='', **more)
    if len(fs) == 1:
        f = fs[0]
        (a, b), long = f.side, f.hi - f.lo
        split = b - a >= 1800 and any(abs(p - (a + b) / 2) < .1 * (b - a) and any(over(s, (f.lo, f.hi)) > .8 * long for s in spans) for p, spans in lines[1 - f.v].items())
        if not split:
            return [straight(f)]
        m = (a + b) / 2                                    # a line down the middle: up on one side, back on the other
        halves = [NS(v=f.v, side=s, lo=f.lo, hi=f.hi, n=f.n, rect=(s[0], f.lo, s[1], f.hi) if not f.v else (f.lo, s[0], f.hi, s[1])) for s in ((a, m), (m, b))]
        return [NS(shape='u', v=f.v, at=list(f.rect), n=2 * f.n, flights=halves, far=None, note='the landing is not drawn')]
    if len(fs) == 2:
        f, g = fs
        if f.v == g.v:
            if over(f.side, g.side) > .8 * min(f.side[1] - f.side[0], g.side[1] - g.side[0]):
                if max(f.lo, g.lo) - min(f.hi, g.hi) <= 2500:
                    st = straight(f); st.at, st.n, st.note = cover(f.rect, g.rect), f.n + g.n, 'the landing halfway is left out'
                    return [st]
            elif over((f.lo, f.hi), (g.lo, g.hi)) > .5 * min(f.hi - f.lo, g.hi - g.lo):
                lo, hi = min(f.lo, g.lo), max(f.hi, g.hi)
                before, after = lo - whole[1 - f.v], whole[3 - f.v] - hi
                if max(before, after) > .4 * min(f.side[1] - f.side[0], g.side[1] - g.side[0]):
                    at = cover(f.rect, g.rect)
                    at[(3 if after > before else 1) - f.v] = whole[(3 if after > before else 1) - f.v]
                    return [NS(shape='u', v=f.v, at=at, n=f.n + g.n, flights=[f, g], far=after > before, note='')]
                return [straight(f), straight(g)]          # no landing between them: two separate stairs
        else:
            f, g = (f, g) if not f.v else (g, f)           # f runs down the page, g across it
            corner = box(f.side[0], g.side[0], f.side[1], g.side[1])
            if all(corner.distance(box(*q.rect)) < 100 and corner.intersection(box(*q.rect)).area < .2 * corner.area for q in (f, g)):
                return [NS(shape='l', v=0, at=cover(f.rect, g.rect, corner.bounds), n=f.n + g.n, flights=[f, g], corner=corner.centroid.coords[0], note='')]
    if len(fs) == 3 and sum(q.v for q in fs) in (1, 2):    # two side by side, and a third across one end of them
        mid = next(q for q in fs if sum(o.v == q.v for o in fs) == 1)
        f, g = sorted((q for q in fs if q is not mid), key=lambda q: q.side)
        far, wide = mid.side[0] > (f.lo + f.hi) / 2, [q.side[1] - q.side[0] for q in (f, g, mid)]
        if over(f.side, g.side) < -100 and max(wide) < 1.25 * min(wide) and all(abs(mid.side[0] - q.hi if far else q.lo - mid.side[1]) < 200 for q in (f, g)) and mid.lo > f.side[1] - 200 and mid.hi < g.side[0] + 200:
            return [NS(shape='three', v=f.v, at=cover(f.rect, g.rect, mid.rect), n=f.n + g.n + mid.n, flights=[f, g], mid=mid, far=far, note='')]
    notes.append(f'The stairs near {where} (drawing position in mm) have {len(fs)} flights in a shape that cannot be made. They can be straight, L, U or three flights around a well.')
    return []


def winding(segs, st):
    """Whether the stairs turn on winders: two slanted lines or more that start at one inner corner, beside the flights."""
    flights, ends = [box(*f.rect) for f in [*st.flights, *([st.mid] if st.shape == 'three' else [])]], []
    for s in segs:
        (x, d), (u, v) = s.a, s.b
        long, turn = math.dist(s.a, s.b), math.degrees(math.atan2(v - d, u - x)) % 180
        if long < 500 or not 8 < turn % 90 < 82 or any(f.contains(Point((x + u) / 2, (d + v) / 2)) for f in flights) or not box(*st.at).buffer(50).contains(LineString([s.a, s.b])): continue
        ends += [(s.a, turn), (s.b, turn)]
    return any(math.dist(p, q) < 160 and 8 < abs(a - b) < 172 for i, (p, a) in enumerate(ends) for q, b in ends[:i])


def orient(st, word, tips, solid):
    """Which way is up. The word UP stands at the foot and DOWN at the top, else an arrow tells, else it is a guess."""
    st.down, st.sure = bool(word and word.down), True
    i = 1 - st.v                                           # the direction people walk in: 0 across, 1 down the page
    lo, hi = st.at[i], st.at[i + 2]
    unit = lambda way, k: (way, 0) if k == 0 else (0, way)
    if st.shape == 'straight':
        up = None                                          # 1: the top is at the right or lower end
        t = (word.at[i] - lo) / (hi - lo) if word else .5
        if not .35 < t < .65:
            up = (1 if t < .5 else -1) * (-1 if word.down else 1)
        for a in tips:
            if up is None and abs(a.b[i] - a.a[i]) > 3 * abs(a.b[1 - i] - a.a[1 - i]) and box(*st.at).buffer(200).contains(Point(a.b)):
                up = (1 if a.b[i] > a.a[i] else -1) * (-1 if st.down else 1)
        if up is None:
            st.sure, m = False, (st.at[1 - i] + st.at[3 - i]) / 2
            free = [not solid.intersects(Point((u, m) if i == 0 else (m, u)).buffer(250)) for u in (lo - 400, hi + 400)]
            up = -1 if free[1] and not free[0] else 1      # a wall at one end: people start at the other
        st.up, st.turn, st.width = WAY[unit(up, i)], None, None
        return
    f, g = st.flights
    if st.shape == 'u' and st.far is None:
        a = next((a for a in tips if abs(a.b[i] - a.a[i]) > 3 * abs(a.b[1 - i] - a.a[1 - i])), None)
        t = (word.at[i] - lo) / (hi - lo) if word else .5
        st.far = t < .5 if word and not .35 < t < .65 else a.b[i] > a.a[i] if a else True
    middle = lambda q: ((q.rect[0] + q.rect[2]) / 2, (q.rect[1] + q.rect[3]) / 2)
    goal = {id(q): unit(1 if st.far else -1, i) if st.shape != 'l' else unit(1 if st.corner[1 - q.v] > middle(q)[1 - q.v] else -1, 1 - q.v) for q in (f, g)}  # towards the landing

    def mouth(q):                                          # where people step on or off this flight
        (x, d), (ux, ud) = middle(q), goal[id(q)]
        half = (q.hi - q.lo) / 2
        return x - ux * half, d - ud * half
    first = None
    if word:
        far = [math.dist(word.at, mouth(q)) for q in (f, g)]
        if min(far) < 1600 and abs(far[0] - far[1]) > 250:
            first = (f, g)[(far[0] > far[1]) != word.down]
    for a in tips:
        q = next((q for q in (f, g) if box(*q.rect).buffer(60).contains(Point(a.b))), None)
        if first is None and q:
            on = (a.b[0] - a.a[0]) * goal[id(q)][0] + (a.b[1] - a.a[1]) * goal[id(q)][1] > 0
            first = q if on != st.down else (g if q is f else f)
        if first is None and st.shape == 'three' and box(*st.mid.rect).buffer(60).contains(Point(a.b)): first = f if (a.b[1 - i] > a.a[1 - i]) != st.down else g     # on the flight between them
    if first is None:
        st.sure, first = False, f
    second = g if first is f else f
    ahead = goal[id(first)]
    side = (middle(second)[0] - middle(first)[0]) * -ahead[1] + (middle(second)[1] - middle(first)[1]) * ahead[0]
    st.up, st.turn = WAY[ahead], 'right' if side > 0 else 'left'
    st.width = round(first.side[1] - first.side[0]) if st.shape != 'u' else None

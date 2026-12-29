"""Find a spiral staircase in linework: its steps are lines that all point at one post, and end on one circle.

Coordinates are plan coordinates in mm (x right, d down). Angles run clockwise on the page, as in stairs.spiral.
"""
import math
from statistics import median
from types import SimpleNamespace as NS
from .stairs import AHEAD, spiral

LEAST, MOST = 600, 1800                                    # radius. The plan needs 1200 across, and a wider one is no longer round a post


def steps_of(segs):
    """The post and the steps: (middle, radius, angles of the lines), or None."""
    lines = [s for s in segs if 350 <= math.dist(s.a, s.b) <= MOST][:90]
    way = [math.atan2(s.b[1] - s.a[1], s.b[0] - s.a[0]) for s in lines]

    def spokes(c):
        out = []
        for s, t in zip(lines, way):
            if abs((s.a[0] - c[0]) * math.sin(t) - (s.a[1] - c[1]) * math.cos(t)) > 25: continue
            near, far = sorted((s.a, s.b), key=lambda p: math.dist(p, c))
            if math.dist(near, c) < .45 * math.dist(far, c) and math.dist(near, far) > .5 * math.dist(far, c):
                out.append((math.degrees(math.atan2(far[1] - c[1], far[0] - c[0])) % 360, math.dist(far, c)))
        return out
    best, c = [], None
    for i, s in enumerate(lines):
        for j in range(i + 1, len(lines)):
            k = math.sin(way[j] - way[i])
            if abs(k) < .17: continue
            t = ((lines[j].a[0] - s.a[0]) * math.sin(way[j]) - (lines[j].a[1] - s.a[1]) * math.cos(way[j])) / k
            q = (s.a[0] + t * math.cos(way[i]), s.a[1] + t * math.sin(way[i]))
            if min(math.dist(q, s.a), math.dist(q, s.b)) > MOST / 2: continue
            got = spokes(q)
            if len(got) > len(best): best, c = got, q
        if len(best) > .7 * len(lines): break
    if len(best) < 7: return None
    r = median(q for _, q in best)
    turns = []
    for t in sorted(t for t, q in best if abs(q - r) < .06 * r):
        if not turns or t - turns[-1] > 3: turns.append(t)
    if len(turns) > 1 and turns[0] + 360 - turns[-1] <= 3: turns.pop()
    if len(turns) < 7: return None
    apart = [(b - a) % 360 for a, b in zip(turns, turns[1:] + turns[:1])]
    step = median(apart)
    even = sum(abs(q - step) < .15 * step + 1 for q in apart) >= .6 * len(apart)
    if not (12 <= step <= 45 and even or len(turns) >= 10): return None      # steps that lie over each other are not even
    return c, r, turns, step


def walk(segs, c, r):
    """The line people walk along, from its tail to the arrow: two short strokes that meet at its end. A list of points."""
    segs = [s for s in segs if math.dist(s.a, s.b) > 1 and not all(abs(math.dist(p, c) - r) < .03 * r for p in (s.a, s.b))]      # not the circle around it
    ends = [(p, q, i) for i, s in enumerate(segs) for p, q in ((s.a, s.b), (s.b, s.a))]
    best = []
    for i, (p, q, one) in enumerate(ends):
        n = math.dist(p, q)
        if not 40 <= n <= 600 or math.dist(p, c) > r + 700: continue
        for p2, q2, two in ends[i + 1:]:
            if math.dist(p, p2) > 5 or abs(math.dist(p2, q2) - n) > .3 * n: continue      # beside a curve one is longer
            turn = ((q[0] - p[0]) * (q2[0] - p[0]) + (q[1] - p[1]) * (q2[1] - p[1])) / n / math.dist(p2, q2)
            if not 0 < turn < .97: continue                # the two strokes of an arrow are 15 to 90 degrees apart
            for first in ends:
                if math.dist(first[0], p) > 5 or first[2] in (one, two): continue
                path, used = [p, first[1]], {one, two, first[2]}
                while True:                                # straight on where lines meet
                    (x0, d0), (x, d) = path[-2:]
                    on = sorted((abs((math.atan2(b[1] - d, b[0] - x) - math.atan2(d - d0, x - x0) + math.pi) % math.tau - math.pi), b, n) for a, b, n in ends if n not in used and math.dist(a, (x, d)) < 5)
                    if not on or any(q[0] - on[0][0] < .2 and math.dist(on[0][1], q[1]) > 5 for q in on[1:]): break      # both ways look the same
                    path.append(on[0][1]); used.add(on[0][2])
                if not best or abs(swept(path, c)) > abs(swept(best, c)): best = path
    return best[::-1]


def swept(path, c):
    """How far a path goes round, in degrees. Less than nothing is anticlockwise."""
    at = [math.degrees(math.atan2(d - c[1], x - c[0])) for x, d in path]
    return sum((b - a + 180) % 360 - 180 for a, b in zip(at, at[1:]))


def side(deg):
    """The nearest side of the page, and how far off it is."""
    word = max(AHEAD, key=lambda w: AHEAD[w][0] * math.cos(math.radians(deg)) + AHEAD[w][1] * math.sin(math.radians(deg)))
    at = math.degrees(math.atan2(AHEAD[word][1], AHEAD[word][0]))
    return word, abs((deg - at + 180) % 360 - 180)


def find(segs, tips, words):
    """One spiral, or None. words: UP and DOWN near it, the nearest first."""
    got = steps_of(segs)
    if not got: return None
    c, r, turns, step = got
    at = [round(c[0] - r), round(c[1] - r), round(c[0] + r), round(c[1] + r)]
    st = NS(shape='spiral', at=at, n=len(turns), note='', width=None, up=None, turn=None, leave=None, down=bool(words and words[0].down), sure=True)
    if r < LEAST: return st
    angle = lambda p: math.degrees(math.atan2(p[1] - c[1], p[0] - c[0])) % 360
    apart = [(b - a) % 360 for a, b in zip(turns, turns[1:] + turns[:1])]
    i = max(range(len(apart)), key=lambda i: apart[i])
    open_ = apart[i] > 1.4 * step                          # where no steps are drawn, people come and go
    lo, hi = turns[(i + 1) % len(turns)] + step / 2, turns[i] - step / 2      # the first and the last step, clockwise
    foot = head = None
    path = walk(segs, c, r)
    if abs(swept(path, c)) > 60:
        foot, head, way = angle(path[0]), angle(path[-1]), 1 if swept(path, c) > 0 else -1
        if st.down: foot, head, way = head, foot, -way     # an arrow that leads down starts at the top
    else:
        way = None
        for a in tips:                                     # an arrow without its line: which way round it points
            if .3 * r < math.dist(a.b, c) < 1.1 * r and way is None:
                x, d = a.b[0] - c[0], a.b[1] - c[1]
                round_ = (x * (a.b[1] - a.a[1]) - d * (a.b[0] - a.a[0])) / math.hypot(x, d) / (math.dist(a.a, a.b) or 1)
                if abs(round_) > .7: way = (1 if round_ > 0 else -1) * (-1 if st.down else 1)
        if way is None and words and open_:                # the word stands at one end of the steps
            t = angle(words[0].at)
            far = [abs((t - q + 180) % 360 - 180) for q in (lo, hi)]
            if abs(far[0] - far[1]) > step: way = (1 if far[0] < far[1] else -1) * (-1 if st.down else 1)
        st.sure = way is not None and open_
        way = way or 1
        foot, head = (lo, hi) if way > 0 else (hi, lo)
        if path:                                           # all the way round: the arrow shows only where people walk off
            head = angle(path[-1])
            foot = max((lo, hi), key=lambda t: abs((t - head + 180) % 360 - 180)) if open_ else head
            st.sure = False
    (start, off), (st.leave, off2) = side(foot), side(head)
    st.up, st.turn = {'up': 'down', 'down': 'up', 'left': 'right', 'right': 'left'}[start], 'right' if way > 0 else 'left'
    if max(off, off2) > 20: st.note = 'spiral stairs start and end at a side of their square, so the steps lie a little differently from the drawing'
    try: spiral(at, st.up, st.turn, st.leave, 3000)
    except ValueError: st.sure = False                     # no room for a head: the drawing was not understood
    return st

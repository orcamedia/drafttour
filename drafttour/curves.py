"""Curved walls. A wall with a path of two points and a bow is part of a circle: bow is how far its middle stands out from the
straight line, in mm, to the right as you go from the first point to the second. Less than 0 is to the left.

Rooms are drawn as if the wall were straight. bend() moves the edge of a room that lies on the wall onto the curve.
"""
import math
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

LEAST, STEP = 10, math.radians(5)                         # the smallest bow, and how much of the circle one straight piece takes
FIT = 2                                                    # ends of two walls this close are one corner


def problem(o):
    """What is wrong with the bow of a wall, or ''."""
    bow, path = o['bow'], o['path']
    if isinstance(bow, bool) or not isinstance(bow, (int, float)): return 'bow must be a number of mm'
    if len(path) != 2: return 'bow is for a path with two points'
    half = math.dist(*path) / 2
    if half < 100: return 'its two points are too close together for a curve'
    if not LEAST <= abs(bow) <= half: return f'bow must be from {LEAST} to {half:.0f}, half of its length, or less than 0 to curve to the other side'
    if (half * half + bow * bow) / (2 * abs(bow)) <= o.get('thickness', 100): return 'it is too thick for this curve'
    return ''


class Curve:
    """A curved wall, in its own directions: u along the straight line between its ends, v to the right of it."""
    def __init__(self, o):
        self.path, self.t = [list(map(float, p)) for p in o['path']], o.get('thickness', 100)
        self.long, self.s, h = math.dist(*self.path), 1 if o['bow'] > 0 else -1, abs(o['bow'])
        (ax, ad), (bx, bd) = self.path
        self.way = ((bx - ax) / self.long, (bd - ad) / self.long)
        self.r = (self.long ** 2 / 4 + h * h) / (2 * h)    # of its middle line
        self.half = math.asin(min(1, self.long / 2 / self.r))
        self.c = self.put(self.long / 2, self.s * (h - self.r))
        n = max(4, 2 * math.ceil(self.half / STEP))
        inner = [self.put(self.long / 2 + self.r * math.sin(a), self.s * (self.r * math.cos(a) - self.r + h)) for a in (self.half * (2 * i / n - 1) for i in range(1, n))]
        self.points = [self.path[0], *([round(v, 1) for v in p] for p in inner), self.path[1]]
        self.solid = LineString(self.points).buffer(self.t / 2, cap_style='flat', join_style='mitre')

    def put(self, u, v):
        (ax, ad), way = self.path[0], self.way
        return [ax + way[0] * u - way[1] * v, ad + way[1] * u + way[0] * v]

    def get(self, p):
        x, d = p[0] - self.path[0][0], p[1] - self.path[0][1]
        return x * self.way[0] + d * self.way[1], d * self.way[0] - x * self.way[1]

    def beside(self, p, q):
        """+1 or -1 when the line from p to q is a piece of the outer or the inner face of the wall, else 0."""
        near = [math.dist(e, self.c) - self.r for e in (p, q)]
        if any(abs(abs(v) - self.t / 2) > 8 + self.r * .004 for v in near) or near[0] * near[1] < 0: return 0
        mid = [(p[k] + q[k]) / 2 - self.c[k] for k in (0, 1)]; size, far = math.dist(p, q), math.hypot(*mid)
        if not .5 < size <= (self.r + self.t) * STEP * 1.2 or abs(mid[0] * (q[0] - p[0]) + mid[1] * (q[1] - p[1])) > .06 * size * far: return 0
        out = (-self.way[1] * self.s, self.way[0] * self.s)    # from the centre to the middle of the wall
        if (mid[0] * out[0] + mid[1] * out[1]) / far < math.cos(self.half + STEP): return 0
        return 1 if near[0] > 0 else -1

    def under(self, line):
        """Whether a line runs between the ends of this wall, along its middle or where its faces would be if it were straight."""
        (u0, v0), (u1, v1) = self.get(line[:2]), self.get(line[2:])
        return max(abs(v0), abs(v1)) <= self.t / 2 + 60 and min(max(u0, u1), self.long) - max(min(u0, u1), 0) > 50

    def within(self, p, q, line):
        """The part of a piece of its face that lies between the two ends of a line, or None."""
        lo, hi = sorted((self.get(line[:2])[0], self.get(line[2:])[0])); u0, u1 = self.get(p)[0], self.get(q)[0]
        if lo < self.t: lo = -1e9                          # to the end of the wall, also where that leans outwards
        if hi > self.long - self.t: hi = 1e9
        if abs(u1 - u0) < .1: return (p, q) if lo <= u0 <= hi else None
        a, b = sorted((min(1, max(0, (v - u0) / (u1 - u0))) for v in (lo, hi)))
        return tuple([p[k] + (q[k] - p[k]) * s for k in (0, 1)] for s in (a, b)) if b - a > 1e-6 else None

    def data(self):
        """What the tour needs to shade it as round."""
        return dict(c=[round(v, 1) for v in self.c], r=round(self.r, 1), t=self.t, out=[round(-self.way[1] * self.s, 5), round(self.way[0] * self.s, 5)], half=round(self.half, 5))


def joints(curve, ends):
    """What closes the corner where the wall meets the end of another one: a point with its neighbour, and the thickness."""
    out = []
    for at, before in (curve.points[0], curve.points[1]), (curve.points[-1], curve.points[-2]):
        for end, after, t in ends:
            if math.dist(at, end) > FIT or math.dist(before, after) < 1: continue
            a, b = ([(w[k] - at[k]) / math.dist(w, at) for k in (0, 1)] for w in (before, after)); reach = max(curve.t, t)
            if a[0] * b[0] + a[1] * b[1] > .5: continue    # a sharp corner is left as it is
            out.append(LineString([[at[k] + a[k] * reach for k in (0, 1)], at, [at[k] + b[k] * reach for k in (0, 1)]]).buffer(min(curve.t, t) / 2, cap_style='flat', join_style='mitre'))
    return out


def bend(room, rings, walls):
    """The shape of a room with each edge that lies on the face of a curved wall moved onto the curve. walls: (curve, its shape)."""
    for w, solid in walls:
        on = False
        for side in (1, -1):
            spans = []
            for ring in rings:
                for p, q in zip(ring, ring[1:] + ring[:1]):
                    (u0, v0), (u1, v1) = w.get(p), w.get(q)
                    if all(abs(v - side * w.t / 2) < 6 for v in (v0, v1)) and min(max(u0, u1), w.long) - max(min(u0, u1), 0) > 50: spans.append((max(min(u0, u1), 0), min(max(u0, u1), w.long)))
            for lo, hi in spans:
                on = True
                lens = Polygon(w.points)
                if side != w.s:                            # the wall goes away from the room
                    strip, band = (Polygon([w.put(u, v) for u, v in ((lo, side * (w.t / 2 + 1)), (hi, side * (w.t / 2 + 1)), (hi, far), (lo, far))]) for far in (w.s * w.long, 0))
                    room = unary_union([room, band, lens.intersection(strip)])
                else: room = room.difference(lens)
        if on or room.intersection(solid).area > 100: room = room.difference(solid)
    parts = [g for g in getattr(room, 'geoms', [room]) if g.geom_type == 'Polygon' and g.area > 2e4]
    return parts[0].simplify(.2) if len(parts) == 1 else unary_union(parts)

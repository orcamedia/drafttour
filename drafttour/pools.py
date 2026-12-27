"""What a pool looks like: its form, and the steps, the ladder, the bench and the shelf in it. drafttour/editor/gardenpools.js does the same sums."""
import math

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

FORMS = {'rectangle': 'Rectangle', 'rounded': 'Rounded corners', 'capsule': 'Round ends', 'roman': 'Roman', 'l_shape': 'L-shape', 'octagon': 'Cut corners', 'oval': 'Oval', 'kidney': 'Kidney', 'freeform': 'Freeform'}
SIDED = 'rectangle', 'rounded'                               # the water can run over single sides of these
SHARP = 'rectangle', 'l_shape', 'octagon'                   # the stone around these has corners. Around the others it is round
CORNERS = {'down_right': 'Bottom right', 'down_left': 'Bottom left', 'up_right': 'Top right', 'up_left': 'Top left'}      # the one that an L leaves out, and to which a freeform pool is turned
ENTRIES = {'straight': 'Straight', 'curved': 'Half round', 'square': 'Square', 'ladder': 'Ladder'}
RISE, TREAD, SWIM = 250, 300, 600                           # the highest step, how deep each one is, and how much water has to be left in front of them
SHELF, BENCH = (1800, 250), (450, 450)                      # how wide, and how far under the edge. A shelf can have other sizes, up to a shallow part of the pool
STAND = 400                                                 # onto a shelf that lies deeper than this lead the steps on its side. From a higher one they lead on
EDGE, SPILL, FALL = 300, 600, 20                            # how wide the stone around the water is, also where the water runs over it, and how far under it the water stands then
WAYS = {'right': (1, 0), 'left': (-1, 0), 'down': (0, 1), 'up': (0, -1)}


def bend(at):
    """The radius of the corners of a pool with rounded corners."""
    return min(min(at[2] - at[0], at[3] - at[1]) * .2, 800)


def ring(form, at, waist='up', corner='down_right'):
    """The edge of the water, as points."""
    a, b, c, d = at; w, h = c - a, d - b; short = min(w, h)
    arc = lambda x, y, r, start, n=8: [(x + r * math.cos(start + k / n * math.pi / 2), y + r * math.sin(start + k / n * math.pi / 2)) for k in range(n + 1)]
    q = math.pi / 2
    if form == 'rectangle': out = [(0, 0), (w, 0), (w, h), (0, h)]
    elif form in ('rounded', 'capsule'):
        r = bend(at) if form == 'rounded' else short / 2
        out = arc(w - r, r, r, -q) + arc(w - r, h - r, r, 0) + arc(r, h - r, r, q) + arc(r, r, r, 2 * q)
    elif form == 'octagon':
        r = min(short * .25, 1200)
        out = [(r, 0), (w - r, 0), (w, r), (w, h - r), (w - r, h), (r, h), (0, h - r), (0, r)]
    elif form == 'roman':                                   # a rectangle with a half round bay at both ends
        l, r = max(w, h), short * .3
        out = [(r, 0), (l - r, 0)] + arc(l - r, short / 2, r, -q, 8) + arc(l - r, short / 2, r, 0, 8)[1:] + [(l - r, short), (r, short)] + arc(r, short / 2, r, q, 8) + arc(r, short / 2, r, 2 * q, 8)[1:]
        if h > w: out = [(y, x) for x, y in out]
    elif form == 'l_shape': out = [(0, 0), (w, 0), (w, h / 2), (w / 2, h / 2), (w / 2, h), (0, h)]
    else:
        out = []
        for k in range(64):
            t = k / 32 * math.pi
            r = {'oval': lambda: 1, 'kidney': lambda: 1 - .34 * math.exp(-((t - math.pi * 1.5) / .55) ** 2),              # an oval, with a soft waist on one side
                 'freeform': lambda: 1 + .14 * math.sin(2 * t + .5) + .12 * math.sin(3 * t + 1.2)}[form]()
            x, y = r * math.cos(t), r * math.sin(t)
            out.append(dict(up=(x, y), down=(x, -y), left=(y, x), right=(-y, x))[waist] if form == 'kidney' else (x, y))
        x0, x1, y0, y1 = (f(p[k] for p in out) for k in (0, 1) for f in (min, max))
        out = [((x - x0) / (x1 - x0) * w, (y - y0) / (y1 - y0) * h) for x, y in out]
    if form in ('l_shape', 'freeform'):
        up, side = corner.split('_')
        out = [(w - x if side == 'left' else x, h - y if up == 'up' else y) for x, y in out]
    out = [(a + x, b + y) for x, y in out]
    return [p for i, p in enumerate(out) if math.dist(p, out[i - 1]) > .01]


def edge(o):
    return o.get('edge', SPILL if o.get('overflow') else EDGE)


def spill(o, g, grow):
    """Where the water runs over the edge: (the tiled rim it runs over, the channel with pebbles behind it). grow: the pool with so much around it."""
    e, over = edge(o), o['overflow']; a, b, c, d = g.bounds; near, far = grow(.4 * e), grow(.8 * e)
    rim, channel = near.difference(g), far.difference(near)
    if over == 'all': return rim, channel
    if o.get('form') == 'rounded':                          # around the corners at both ends of that side too
        r = bend(g.bounds); there = unary_union([box(*dict(left=(a - e, b - e, a + r, d + e), right=(c - r, b - e, c + e, d + e), up=(a - e, b - e, c + e, b + r), down=(a - e, d - r, c + e, d + e))[side]) for side in over])
        return rim.intersection(there), channel.intersection(there)
    x0, y0, x1, y1 = (v + s * e if side in over else v for v, s, side in ((a, -1, 'left'), (b, -1, 'up'), (c, 1, 'right'), (d, 1, 'down')))
    there = box(x0, y0, x1, y1)
    return rim.intersection(there), channel.intersection(there)


def under(p, x, y):
    """How far under the edge one stands at a point in a pool, from its data."""
    at = [t['z'] for t in p.get('treads', ()) if any(Polygon(r[0], r[1:]).contains(Point(x, y)) for r in t['polys'])]
    return min([*at, -(p['plane'][0] + p['plane'][1] * x + p['plane'][2] * y)])


def inside(o, g, plane):
    """What one stands and sits on in the water, from the top: (how far under the edge, shape). And the ladder, and the round platform, also the part of it on the ground. ValueError says what does not fit."""
    a, b, c, d = g.bounds; out, ladder, disc = [], None, None
    deep = lambda p: -(plane[0] + plane[1] * p[0] + plane[2] * p[1])
    across = lambda side: (a, c) if side in ('up', 'down') else (b, d)                      # from where to where that side goes
    spot = lambda side, s, t: {'up': (s, b + t), 'down': (s, d - t), 'left': (a + t, s), 'right': (c - t, s)}[side]     # t: how far into the pool
    long = lambda side: d - b if side in ('up', 'down') else c - a

    def strip(side, low, high, far, near=-10):
        (x0, y0), (x1, y1) = spot(side, low, near), spot(side, high, far)
        return box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)).intersection(g)

    part = o.get('shelf_width', SHELF[0]), o.get('shelf_depth', SHELF[1])
    for name, (wide, under) in (('shelf', part), ('bench', BENCH)):
        side = o.get(name)
        if not side: continue
        if side == 'all':
            if (middle := g.buffer(-wide, join_style='mitre')).area < 1e5: raise ValueError(f'the pool is too small for a {name} all around')
            if min(deep(p) for p in g.exterior.coords) < under + 100: raise ValueError(f'the water is too shallow for a {name}')
            out.append((under, g.difference(middle))); continue
        low, high = across(side)
        if long(side) < wide + SWIM: raise ValueError(f'the pool is too small for a {name} on that side')
        if deep(spot(side, (low + high) / 2, 0)) < under + 100: raise ValueError(f'the water is too shallow for a {name} on that side')
        out.append((under, strip(side, low - 10, high + 10, wide)))

    if s := o.get('steps'):
        side, form = s['side'], s.get('form', 'straight'); low, high = across(side); middle = low + (high - low) * s.get('along', 50) / 100
        shelf, onto = (o.get('shelf') == side and part[1] <= STAND), (o.get('shelf') == side and part[1] > STAND)      # from a high shelf, or down onto a low one
        square = form in ('curved', 'square')

        def water(off):                                     # how far from that side it begins and ends, this far from the ends of the side at least
            x = min(max(middle, low + off), high - off); hit = LineString([spot(side, x, -10), spot(side, x, long(side) + 10)]).intersection(g); from_ = spot(side, x, 0)
            return [f(math.dist(p, from_) for q in getattr(hit, 'geoms', [hit]) for p in q.coords) for f in (min, max)]

        start, end = water(1)[0], water((high - low) / 4)[1]       # at the end of a round side there is hardly any water to measure
        if form == 'ladder':
            if o.get('shelf') == side or o.get('bench') in (side, 'all'): raise ValueError('a ladder needs a side without a bench or a shelf')
            half = 300 if high - low > 700 else 0
            at = spot(side, min(max(middle, low + half), high - half), start)
            ladder = dict(at=[round(v, 1) for v in at], way=list(WAYS[side]), depth=round(deep(at)))
        else:
            from_, top = (max(start, part[0]), part[1]) if shelf else (start, 0)
            wide = s.get('width', 1200 if square else None if start <= 50 or shelf else 2000)
            if wide and form == 'straight':
                if wide >= high - low: wide = None
                else: middle = min(max(middle, low + wide / 2), high - wide / 2)
            flat = bool(s.get('platform'))                  # the highest step is level with the edge, a whole round, and the others lie around it
            if flat and (shelf or onto): raise ValueError('a platform needs a side without a shelf')
            reach = lambda k: from_ + (wide / 2 + (k - 1 + flat) * TREAD if square else k * TREAD)
            rounded = lambda r: Polygon([spot(side, middle + r * math.cos(t / 32 * math.pi), from_ + r * math.sin(t / 32 * math.pi)) for t in range(64)])
            if flat: disc = rounded(wide / 2); out.append((0, disc.intersection(g)))
            if onto: end = part[0] + SWIM
            n = 1
            while (drop := (part[1] if onto else deep(spot(side, middle, reach(n)))) - top) / (n + 1) > RISE and n < 60: n += 1
            if drop < 350: raise ValueError('the water is shallow there, so it needs no steps')
            if reach(n) > end - SWIM: raise ValueError(f'the steps need {math.ceil((reach(n) - start + SWIM - 1) / 100) * 100:.0f} mm of {"shelf" if onto else "water"} from that side. Make the {"shelf" if onto else "pool"} longer or less deep, or choose {"other steps" if onto else "a ladder"}')
            for k in range(1, n + 1):
                if form == 'curved': r = reach(k) - from_; shape = rounded(r).intersection(strip(side, low - 10, high + 10, reach(k) + 10, from_) if shelf else g)
                elif form == 'square': r = reach(k) - from_; shape = strip(side, middle - r, middle + r, from_ + r, from_ if shelf else -10)
                else: shape = strip(side, low - 10 if wide is None else middle - wide / 2, high + 10 if wide is None else middle + wide / 2, reach(k), from_ if shelf else -10)
                out.append((top + drop * k / (n + 1), shape))
    return sorted(out, key=lambda q: q[0]), ladder, disc

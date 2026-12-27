"""Where the name of a room stands on the floor plan: at its pin when the plan gives one, or else in the middle of the room, moved to
the nearest place that is clear of the furniture and of the doors that swing. nameSpot() in drafttour/editor/roomview.js does the same in the editor."""
import math

from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep

from . import sheetwords

GRID = 125                                                 # how far apart the places are that are tried, in mm
EDGE = 60                                                  # what stays free around the words
CHAIRS = 450                                               # and around a table, a desk or a bar, where the chairs are drawn. Not in a room too small for it


def swings(m):
    """What each leaf passes over as it opens."""
    out = []
    for o in m.doors:
        put = o.pose.out if o.pose else lambda x, d: (x, d)
        for k in () if o.slide else o.leaves:
            (x, d), (ox, od), (sx, sd), w = k['h'], k['open'], k['shut'], k['w']
            arc = [(x + w * (ox * math.sin(t) + sx * math.cos(t)), d + w * (od * math.sin(t) + sd * math.cos(t))) for t in (math.pi / 8 * i for i in range(5))]
            out.append(Polygon([put(x, d), *(put(*p) for p in arc)]).convex_hull)
    return out


def places(m, K=1):
    """The middle of each room's name, in the order of m.rooms. K: the scale of what is written on the sheet, see draw() in cad.py."""
    hard = [s.hole if hasattr(s.hole, 'exterior') else box(*s.hole) for s in m.stairs + m.below if s.hole is not None] + swings(m)
    item = lambda i, more: i.area.buffer(more, join_style='mitre') if more and i.type in ('table', 'desk', 'bar') else i.area
    blocked = [(prep(unary_union(hard + [item(i, more) for i in m.items if i.type != 'rug']).buffer(edge)), tight) for more, edge, tight in ((CHAIRS, EDGE, 1), (0, EDGE, 1), (0, 0, .7))]     # in a tight room, close to the letters
    out = []
    for r in m.rooms:
        r.name_height = r.label_height; at = None
        if r.label and not (r.pinned and (not sheetwords.foreign() or r.U.contains(around(r, K)(*r.pin)))):       # a longer name can be too wide for its pin
            for smaller in (1, .85, .72, .6) if sheetwords.foreign() else (1,):      # another language can need a longer name
                r.name_height = r.label_height * smaller
                if at := spot(r, blocked, K): break
        out.append(at or r.pin)                             # no such place: in the middle, as before
    return out


def around(r, K):
    """What the name covers when its middle is at a point."""
    wide, high = half(r, K); return lambda x, d, k=1: box(x - wide, d - high * k, x + wide, d + high * k)


def half(r, K):
    tall = r.name_height * K; said = sheetwords.say(r.label); wide = max(tall, (sheetwords.width(said) * tall * 1.04 if sheetwords.foreign() else len(said) * tall * .8)) / 2
    return wide, tall * .8


def spot(r, blocked, K):
    (wide, high), words = half(r, K), around(r, K); room, (px, pd) = prep(r.U), r.pin
    a, b, c, e = r.U.bounds; steps = lambda p, lo, hi: [p + GRID * n for n in range(math.ceil((lo - p) / GRID), math.floor((hi - p) / GRID) + 1)]
    tries = sorted([(0, pd, px)] + [(math.hypot(x - px, d - pd), d, x) for x in steps(px, a + wide, c - wide) for d in steps(pd, b + high, e - high)])
    tries = [(x, d) for _, d, x in tries if room.contains(words(x, d))]
    return next(([round(x, 1), round(d, 1)] for stuff, k in blocked for x, d in tries if not stuff.intersects(words(x, d, k))), None)

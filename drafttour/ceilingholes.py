"""Openings in a ceiling and the roof over it, with or without glass: a shaft goes straight up from the ceiling, and a frame stands on the roof around it.

at is the rectangle around one on the plan, and shape its outline in there, as for a window (shapes.py), seen on the plan with its top up. A window
whose glass goes on over the ceiling (over) has one of these too, from the middle of its wall into the room, with glass above the window.
editor/ceilingholes.js has the same sums: keep the two alike. The tour draws the frame and the glass in viewer/scene.js.
"""
import math
import re
from types import SimpleNamespace as NS
from shapely.geometry import LineString, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from . import openings, shapes
from .ceilings import ROOF, at as height, flat

KEYS = 'at shape glass columns rows frame frame_width up id'
UP, MOST_UP, SMALL, LARGE, RIM, WIDE = 80, 1500, 200, 12000, 50, 45      # how far the glass is above the roof, how small and large one can be, and how wide its rim and its frame are, in mm
OVER = (300, 6000)                                         # how far the glass of a window can go on into the room
number = shapes.number


def read(raw, keys, bad):
    """The openings of one floor as the plan gives them, checked."""
    out = []
    if raw is not None and not isinstance(raw, list): bad.append('ceiling_openings must be a list'); return out
    for i, o in enumerate(raw or []):
        w, before = f'ceiling opening {i + 1}', len(bad)
        if not keys(o, 'ceiling_opening', w, ('at',)): continue
        a = o['at']
        if not isinstance(a, list) or len(a) != 4 or not all(map(number, a)) or not all(SMALL <= v <= LARGE for v in (a[2] - a[0], a[3] - a[1])): bad.append(f'{w}: at must be [left, top, right, bottom], from {SMALL} to {LARGE} mm wide and deep'); continue
        wide, deep = a[2] - a[0], a[3] - a[1]
        q = shapes.read(o, wide, deep, w, bad) or [(0, 0), (wide, 0), (wide, deep), (0, deep)]
        look = looks(o, w, bad)
        up = o.get('up', UP)
        if not number(up) or not 0 <= up <= MOST_UP: bad.append(f'{w}: up must be from 0 to {MOST_UP} mm')
        if len(bad) > before: continue
        cols, rows = look.pop('parts')
        if min(wide - look['wide'] * (len(cols) + 1) - 100 * len(cols), deep - look['wide'] * (len(rows) + 1) - 100 * len(rows)) < 0: bad.append(f'{w}: its panes are less than 100 mm. Take fewer, or a thinner frame'); continue
        half, bars = look['wide'] / 2, []
        for u in openings.split(wide, cols, look['wide'])[1:-1]: bars.append(box(a[0] + u - half, a[1], a[0] + u + half, a[3]))
        for u in openings.split(deep, rows, look['wide'])[1:-1]: bars.append(box(a[0], a[1] + u - half, a[2], a[1] + u + half))
        out.append(NS(name=w, hole=Polygon([(a[0] + x, a[3] - y) for x, y in q]), bars=bars, up=up, front=None, at=a, v=False, pose=None, hatch='hatch' in look, shape=o.get('shape'), wide=wide, deep=deep, count=len(cols) * len(rows), **{'look': look}))
    return out


def looks(o, w, bad):
    """The glass, the frame and the panes: dict(wide, parts, frame, glass, hatch)."""
    none = o.get('glass') == openings.NONE
    if none and (odd := [k for k in ('columns', 'rows') if k in o]): bad.append(f'{w}: with glass: none it is only an opening. Leave out {" and ".join(odd)}')
    if 'glass' in o and not none and (not isinstance(o['glass'], str) or o['glass'] not in openings.GLASS): bad.append(f'{w}: glass must be ' + ', '.join(openings.GLASS) + ' or none')
    if 'frame' in o and not re.fullmatch(r'#[0-9a-fA-F]{6}', str(o['frame'])): bad.append(f'{w}: frame must be a colour like "#ffffff"')
    wide = o.get('frame_width', WIDE)
    if not number(wide) or not 20 <= wide <= 150: bad.append(f'{w}: frame_width must be from 20 to 150 mm'); wide = WIDE
    return dict(wide=wide, parts=(openings.shares(o.get('columns', 1), w, 'columns', bad) or [1], openings.shares(o.get('rows', 1), w, 'rows', bad) or [1]), **({'frame': o['frame']} if 'frame' in o else {}),
                **({'glass': o['glass']} if o.get('glass', 'clear') not in ('clear', openings.NONE) else {}), **({'hatch': 1} if none else {}))


def of_window(w, over, name):
    """The opening over a window whose glass goes on into the ceiling: from the middle of its wall, over mm into the room."""
    a, b, c, e = w.at
    k, q = w.facing, w.design
    put = w.pose.out if w.pose else lambda x, d: (x, d)
    (s0, s1), (u0, u1) = ((a, c), (b, e)) if w.v else ((b, e), (a, c))
    mid, face = (s0 + s1) / 2, s1 if k > 0 else s0
    P = lambda u, s: put(s, u) if w.v else put(u, s)
    wide = q['wide'] if q else WIDE
    area = lambda p, r, s, t: Polygon([P(p, s), P(r, s), P(r, t), P(p, t)])
    bars = [area(u0 + u - wide / 2, u0 + u + wide / 2, mid, face + k * over) for u in (q['us'][1:-1] if q else ())]
    look = dict(wide=wide, **({x: q[x] for x in ('frame', 'glass') if x in q} if q else {}))
    return NS(name=name, hole=area(u0, u1, mid, face + k * over), bars=bars, up=UP, front=(P(u0, mid), P(u1, mid)), wall=area(u0, u1, mid, face), shape=None, wide=u1 - u0, deep=over, count=len(bars) + 1, look=look)


def lid(m):
    """The ceiling of floor m at its own height, as one shape."""
    from . import ceilings
    low = ceilings.lower(m) if ceilings.dips(m, m.shell) is not None else []
    return m.shell.difference(unary_union([q.hole for q in m.stairs] + [r.region for r in m.tall] + [r.hole for r in m.opens] + m.skies + low))


def rings(g):
    return [[[[round(x, 1), round(d, 1)] for x, d in r.coords[:-1]] for r in (q.exterior, *q.interiors)] for q in flat(g)]


def build(m, roof, above, bad):
    """Cut them out of the ceilings of floor m and the roof over it (roof of the outside, or None), with the shafts. above: the floor above it."""
    m.sky_data = []
    if not m.ceiling_holes: return
    ceiling, base = lid(m), roof and roof['base'] + roof['thick']
    whole = [(unary_union([Polygon(p[0], p[1:]) for p in f['polys']]), (base + f['plane'][0], *f['plane'][1:])) for f in roof['faces']] if roof else []
    for i, o in enumerate(m.ceiling_holes):
        room = o.hole if not o.front else o.hole.difference(o.wall)
        part = lambda g: room.difference(g.buffer(1)).area < 100
        under = next((p for s, p in m.tops if part(s)), None) or ((m.ceiling, 0, 0) if part(ceiling) else None)
        if not under: bad.append(f'{o.name}: it has to lie in one room, away from its walls, and under one slope of the ceiling' + ('' if not o.front else '. Let the glass reach less far')); continue
        if above and o.hole.intersection(above.shell.difference(unary_union(above.skies))).area > 100: bad.append(f'{o.name}: there is a floor above it. It can only open where the roof is right over this floor'); continue
        if any(o.hole.distance(q.hole) < 2 * RIM for q in m.ceiling_holes[:i]): bad.append(f'{o.name}: it is less than {2 * RIM} mm from another one'); continue
        top = next((p for s, p in whole if o.hole.difference(s.buffer(1)).area < 100), None)
        if whole and not top and any(o.hole.intersection(s).area > 100 for s, _ in whole): bad.append(f'{o.name}: the roof over it has a ridge or an edge there. Keep it under one slope'); continue
        if not top: top = (under[0] + ROOF, *under[1:]) if max(height([under], *p) for p in o.hole.exterior.coords) > m.ceiling else (m.ceiling + ROOF, 0, 0)      # no roof is drawn
        top = (top[0] + o.up, *top[1:])
        if any(height([top], *p) < height([under], *p) + 20 for p in o.hole.exterior.coords): bad.append(f'{o.name}: the roof over it is lower than its ceiling'); continue
        for k, (s, p) in enumerate(m.tops): m.tops[k] = (s.difference(room), p)
        for k, (s, p) in enumerate(m.caps): m.caps[k] = (s.difference(o.hole), p)
        m.pierced.append(room)
        if o.front: m.rises = [k for r in m.rises for k in outside_of(r, o.hole)]      # the strip of wall between the window and a higher ceiling
        ring = orient(o.hole, 1).exterior.coords
        for a, b in zip(ring, ring[1:]):
            line = LineString([a, b])
            if o.front and max(LineString(o.front).distance(q) for q in map(point, (a, b))) < 1: continue      # glass
            for s, p in ([(line.difference(o.wall.buffer(.01)), under), (line.intersection(o.wall), (m.ceiling, 0, 0))] if o.front else [(line, under)]):
                if s.length < 1: continue
                (c, e) = s.coords[0], s.coords[-1]
                m.rises.append([round(v, 1) for v in (*c, *e, height([p], *c), height([p], *e), height([top], *e), height([top], *c))])
        glass = 'hatch' not in o.look
        frame = unary_union([o.hole.difference(o.hole.buffer(-o.look['wide'], join_style='mitre', mitre_limit=2)), *(b.intersection(o.hole) for b in o.bars)]) if glass else None
        if roof:
            for f in roof['faces']:
                for k in ('polys', 'tiles'):
                    if k in f: f[k] = rings(unary_union([Polygon(p[0], p[1:]) for p in f[k]]).difference(o.hole))
        m.sky_data.append(dict(ring=[[round(v, 1) for v in p] for p in ring[:-1]], plane=[round(top[0], 2), round(top[1], 7), round(top[2], 7)], rim=rings(o.hole.buffer(RIM, join_style='mitre', mitre_limit=2).difference(o.hole)), high=o.up,
                               **({'frame': rings(frame)} if glass else {'hatch': 1}), **({'color': o.look['frame']} if 'frame' in o.look else {}), **({'glass': o.look['glass']} if 'glass' in o.look else {}),
                               **({'front': [[round(v, 1) for v in p] for p in o.front] + [m.ceiling]} if o.front else {})))


def outside_of(r, hole):
    """What is left of an upright face [x, d, x, d, four heights] beside an opening."""
    line = LineString([r[:2], r[2:4]])
    if line.intersection(hole).length < 1: return [r]
    left, long, out = line.difference(hole), line.length, []
    for s in getattr(left, 'geoms', [left]):
        if s.length < 1: continue
        t, u = sorted(math.dist(r[:2], p) / long for p in (s.coords[0], s.coords[-1])); at = lambda a, b, k: round(a + (b - a) * k, 1)
        out.append([at(r[0], r[2], t), at(r[1], r[3], t), at(r[0], r[2], u), at(r[1], r[3], u), at(r[4], r[5], t), at(r[4], r[5], u), at(r[7], r[6], u), at(r[7], r[6], t)])
    return out


def point(p):
    from shapely.geometry import Point
    return Point(p)

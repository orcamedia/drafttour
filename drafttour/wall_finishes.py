"""Finishes on walls: paint, wallpaper, tiles, wood, stone, slats and panelling, for a room, one wall or a part of one.

A finish names its room. With a line it covers the wall that the line runs along, between the two ends of the line. Without
one it covers every wall of the room. It reaches from `from` to `to` above the floor: all of the wall unless the plan says so.
It is a thin layer on the face of the wall. Doors and windows stay free, and where two finishes meet the later one shows.

A finish is worked out as runs: [x, d, x, d, low, high], each a rectangle on a wall that is seen from the right of its direction.
"""
import math
import re
from types import SimpleNamespace as NS
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from . import arches, photofinish, tilings

# What a finish is called, its colour when the plan gives none, how rough it is, how wide one repeat of its pattern is in metres, and how thick it is
FLAT = dict(paint=('Paint', '#e9e2d6', .9, 1, 3), wallpaper=('Wallpaper', '#e4dccb', .85, None, 3), tile=('Tiles', '#ece9e2', .3, .3, 10), wood=('Wood', '#b9966b', .55, 2, 14),
            marble=('Marble', '#eeeae3', .25, 1.5, 18), concrete=('Concrete', '#b8b5ae', .92, 2, 12))
# From photos: as thick as what they are a kind of
PHOTOS = {kind: (q['name'], q['color'], q['rough'], q['size'], FLAT.get(q['like'], FLAT['wallpaper'])[4]) for kind, q in photofinish.KINDS.items()}
TWO = {kind: (q['name'], q['color'], q['rough'], q['size'], FLAT[q['like']][4]) for kind, q in tilings.KINDS.items()}         # tiles in two colours
# These stand out from their backing: battens with a gap between them, a reeded panel, and frames of moulding
FORMED = dict(slats=('Slats', '#b9966b', .6, 1, 6), fluted=('Fluted panel', '#ddd0bb', .7, 1, 4), panels=('Panelling', '#e7e0d3', .6, 1, 10))
OUT = dict(slats=23, fluted=12, panels=14)                 # mm that these stand in front of their backing, as viewer/scene.js draws them
GLOW = 45                                                  # a finish with a glow stands this far off the wall, and the light is behind its ends
BOARD = 30                                                 # one with round corners or an edge is a board this thick, so that a finish below it stays behind it
CORNERS = ('top_left', 'top_right', 'bottom_left', 'bottom_right')          # as you look at the wall from the room
ROUND = 200                                                # their radius when the plan gives none
EDGES = dict(brass='brass', black='black', steel='silver')                  # a thin strip of metal along the free sides, and what the tour calls it
KINDS = FLAT | FORMED | PHOTOS | TWO
FLAT |= PHOTOS | TWO
PATTERNS = dict(stripes=.24, lattice=.3, grasscloth=.6, leaves=.9)          # of wallpaper: the width of one repeat in metres
TILES = dict(handmade=1.)                                  # of tiles: tall glazed ones that all differ a little, 16 across and 4 up in one repeat
FACES = dict(up=(0, -1), down=(0, 1), left=(-1, 0), right=(1, 0))
NEAR = 60                                                  # a line this close to the face of a wall is on it
TALL = 300                                                 # what hangs on a wall is at least this tall
INSIDE = 5                                                 # where the wall behind a face is looked for


def read(raw, rooms, ceiling, keys, nums, number, bad, warn):
    """The finishes of one floor as the plan gives them, checked."""
    out = []
    for i, o in enumerate(raw or []):
        w = f'wall finish {i + 1}'
        if not keys(o, 'wall_finish', w, ('room',)): continue
        room = next((r for r in rooms if r.name == str(o['room'])), None)
        if not room:                                       # the room may have gone since: the rest of the plan still builds
            warn.append(f'{w}: there is no room called "{o["room"]}", so it is left out. The rooms are: {", ".join(r.name for r in rooms)}'); continue
        kind = o.get('kind', 'paint')
        if kind not in tuple(KINDS): bad.append(f'{w}: kind must be one of {", ".join(KINDS)}'); continue
        line = o.get('line')
        if line is not None and (not nums(line, 4, f'{w}.line') or math.hypot(line[2] - line[0], line[3] - line[1]) < 10):
            if nums(line, 4, f'{w}.line'): bad.append(f'{w}: its line needs two ends that are apart')
            continue
        low, high = o.get('from', 0), o.get('to', ceiling)
        if not (number(low) and number(high) and 0 <= low < high <= ceiling):
            bad.append(f'{w}: from and to are heights above the floor, from 0 to the ceiling at {ceiling}, with from below to'); continue
        up = getattr(room, 'level', 0)                     # they are measured from the floor of the room, which can lie higher or lower
        low, high = low + up, min(ceiling, high + up) if 'to' in o else ceiling
        color = o.get('color', KINDS[kind][1])
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', str(color)): bad.append(f'{w}: color needs to be written like "#c2a37d"'); continue
        second = o.get('second', tilings.KINDS[kind]['second'] if kind in TWO else None)
        if 'second' in o and kind not in TWO: bad.append(f'{w}: only tiles in two colours have a second one: {", ".join(TWO)}'); continue
        if second and not re.fullmatch(r'#[0-9a-fA-F]{6}', str(second)): bad.append(f'{w}: second needs to be written like "#2b2a28"'); continue
        image = o.get('image')                             # a wallpaper of the plan's own: a picture kept in the plan, as for the finish of a whole level
        if image is not None and (kind != 'wallpaper' or 'pattern' in o or not isinstance(image, str) or len(image) > 2_000_000 or not re.fullmatch(r'data:image/jpeg;base64,[A-Za-z0-9+/]+={0,2}', image)):
            bad.append(f'{w}: ' + ('image is an embedded JPEG picture, in place of a pattern' if kind == 'wallpaper' else 'only wallpaper has an image')); continue
        pattern = o.get('pattern', 'stripes' if kind == 'wallpaper' and not image else None)
        patterns = dict(wallpaper=PATTERNS, tile=TILES).get(kind, {})
        if pattern is not None and pattern not in tuple(patterns):
            bad.append(f'{w}: ' + (f'pattern must be one of {", ".join(patterns)}' if patterns else 'only wallpaper and tiles have a pattern')); continue
        scale = o.get('scale', patterns[pattern] if pattern else 1 if image else KINDS[kind][3])
        if not number(scale) or not .05 <= scale <= 10: bad.append(f'{w}: scale is the width of one repeat in metres, from 0.05 to 10'); continue
        turn = o.get('rotation', 90 if photofinish.family(kind) == 'wood' else 0)                 # the grain of wood runs up a wall
        if not number(turn) or not 0 <= turn <= 360: bad.append(f'{w}: rotation must be between 0 and 360'); continue
        if o.get('face') is not None and o['face'] not in tuple(FACES): bad.append(f'{w}: face must be one of {", ".join(FACES)}'); continue
        if not isinstance(o.get('glow', False), bool): bad.append(f'{w}: glow is true or false'); continue
        if o.get('glow') and line is None: bad.append(f'{w}: glow needs a line, because the light runs up both ends of it'); continue
        corners, edge = o.get('corners', []), o.get('edge')
        corners = [corners] if isinstance(corners, str) else corners
        if not isinstance(corners, list) or any(c not in CORNERS for c in corners): bad.append(f'{w}: corners are the round ones: {", ".join(CORNERS)}'); continue
        radius = o.get('radius', ROUND)
        if not number(radius) or not 20 <= radius <= 3000: bad.append(f'{w}: radius must be from 20 to 3000'); continue
        if 'radius' in o and not corners: bad.append(f'{w}: radius goes with corners'); continue
        if edge is not None and edge not in tuple(EDGES): bad.append(f'{w}: edge must be one of {", ".join(EDGES)}'); continue
        if (corners or edge) and line is None: bad.append(f'{w}: {"corners need" if corners else "edge needs"} a line, because a board covers a part of one wall'); continue
        if corners and kind == 'panels': bad.append(f'{w}: panels have frames of their own. Choose another kind for round corners'); continue
        out.append(NS(n=i + 1, room=room, corners=[c in corners for c in CORNERS], radius=radius, edge=edge, boards=[], line=line, kind=kind, color=str(color).lower(), second=second and str(second).lower(), low=low, high=high, pattern=pattern, image=image, scale=scale, rotation=turn,
                      face=o.get('face'), glow=bool(o.get('glow')), runs=[], glows=[], area=0))
    return out


def faces(solid, a, b, n):
    """The faces of walls along the line from a to b that look towards n: (from, to, how far towards n), measured along the line from a."""
    long = math.hypot(b[0] - a[0], b[1] - a[1])
    t, found = ((b[0] - a[0]) / long, (b[1] - a[1]) / long), {}
    for g in getattr(solid, 'geoms', [solid]):
        if g.geom_type != 'Polygon': continue
        for ring in (g.exterior, *g.interiors):
            q = list(ring.coords)
            for p, r in zip(q, q[1:]):
                e = (r[0] - p[0], r[1] - p[1]); size = math.hypot(*e)
                if size < 1 or abs(t[0] * e[1] - t[1] * e[0]) > .02 * size: continue          # not along the line
                off = (p[0] - a[0]) * n[0] + (p[1] - a[1]) * n[1]
                if abs(off) > NEAR: continue
                u = sorted(((p[0] - a[0]) * t[0] + (p[1] - a[1]) * t[1], (r[0] - a[0]) * t[0] + (r[1] - a[1]) * t[1]))
                u = max(u[0], 0), min(u[1], long)
                if u[1] - u[0] < 1: continue
                mid = (a[0] + t[0] * sum(u) / 2 + n[0] * off, a[1] + t[1] * sum(u) / 2 + n[1] * off)
                if not g.contains(Point(mid[0] - n[0] * INSIDE, mid[1] - n[1] * INSIDE)): continue   # the wall is not behind this face
                found.setdefault(round(off), []).append(u)
    return [(u0, u1, off) for off, spans in found.items() for u0, u1 in merge(spans)]


def merge(spans):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + 1: out[-1][1] = max(out[-1][1], b)
        else: out.append([a, b])
    return out


def boxes(cells):
    """Fewer, larger rectangles for the same cells: each cell is (u0, u1, z0, z1)."""
    tall = {}
    for u0, u1, z0, z1 in sorted(cells, key=lambda c: (c[0], c[1], c[2])):                  # first up each column
        col = tall.setdefault((u0, u1), [])
        if col and abs(col[-1][1] - z0) < .01: col[-1][1] = z1
        else: col.append([z0, z1])
    wide = {}
    for (u0, u1), spans in sorted(tall.items()):                                           # then along the wall
        for z0, z1 in spans:
            row = wide.setdefault((z0, z1), [])
            if row and abs(row[-1][1] - u0) < .01: row[-1][1] = u1
            else: row.append([u0, u1])
    return [(u0, u1, z0, z1) for (z0, z1), spans in wide.items() for u0, u1 in spans]


def less(rects, cuts):
    """The rectangles without what the cuts cover."""
    if not cuts: return rects
    us = sorted({v for r in rects + cuts for v in r[:2]}); zs = sorted({v for r in rects + cuts for v in r[2:]})
    hit = lambda rs, u, z: any(r[0] <= u <= r[1] and r[2] <= z <= r[3] for r in rs)
    cells = [(u0, u1, z0, z1) for u0, u1 in zip(us, us[1:]) for z0, z1 in zip(zs, zs[1:])
             if hit(rects, (u0 + u1) / 2, (z0 + z1) / 2) and not hit(cuts, (u0 + u1) / 2, (z0 + z1) / 2)]
    return boxes(cells)


def board(f, a, b, high, left, right):
    """One board of a finish with round corners or an edge: its two ends, its heights, the radius that fits, and which ends are free."""
    (tl, tr, bl, br), wide, tall = f.corners, math.dist(a, b), high - f.low
    r = min(f.radius, wide / max(1, tl + tr, bl + br), tall / max(1, tl + bl, tr + br)) if any(f.corners) else 0
    return [*(round(v, 1) for v in (*a, *b)), f.low, high, round(r, 1), left, right]


def rounds(f, u0, u1, b):
    """The squares at the round corners: (from, to, low, high, whether it is on the right, whether it is at the top)."""
    low, high, r = b[4:7]
    return [(u1 - r if right else u0, u1 if right else u0 + r, high - r if top else low, high if top else low + r, right, top)
            for on, right, top in zip(f.corners, (False, True, False, True), (True, True, False, False)) if on]


def resolve(m, finishes, bands, curved=(), bows=(), formed=()):
    """Give every finish its runs on the walls of this floor, and return what could not be placed. bands: the solid walls between each pair of heights.
    curved: openings with an arch, as (shape on the plan, arch, top). A finish runs on beside the curve, and the tour cuts it there.
    formed: windows with a shape of their own, as (shape on the plan, window). A finish covers them here, and the tour cuts their outline out of it.
    bows: curved walls. A line between the two ends of one covers its curve, as far as the line goes."""
    notes = []
    for g, arch, top in curved:                            # solid from where its curve starts
        spring = top - arch['rise']
        bands = [q for z0, z1, s in bands for q in ([(z0, z1, s)] if z1 <= spring or z0 >= top else [(z0, spring, s)] * (z0 < spring) + [(max(z0, spring), z1, s.union(g.intersection(m.solid_walls)))])]
    around = [(z0, z1, unary_union([s, *(g.intersection(m.solid_walls) for g, w in formed if w.sill <= z0 and w.head >= z1)])) for z0, z1, s in bands]
    placed = []                                            # (finish, face, rectangles), face = (n, how far the face is from the corner of the plan along n)
    for f in finishes:
        region = unary_union([Polygon(p).buffer(0) for p in f.room.polys])     # a shape drawn by hand may cross itself
        lines = []
        bow = next((w for w in bows if f.line and w.under(f.line)), None)
        if bow and f.glow: notes.append(f'wall finish {f.n}: a glow goes on a straight wall'); continue
        if bow and (f.edge or any(f.corners)): notes.append(f'wall finish {f.n}: round corners and an edge go on a straight wall'); continue
        if f.line and not bow:
            a, b = f.line[:2], f.line[2:]
            if f.face: n = FACES[f.face]
            else:                                          # the faces beside the line that look into the room: the nearer side, if both do
                long = math.hypot(b[0] - a[0], b[1] - a[1]); way = ((b[0] - a[0]) / long, (b[1] - a[1]) / long); near = region.buffer(INSIDE)
                sides = []
                for s in (1, -1):
                    n = (s * way[1], -s * way[0])
                    seen = [off for u0, u1, off in faces(m.solid_walls, a, b, n)
                            if near.contains(Point(a[0] + way[0] * (u0 + u1) / 2 + n[0] * (off + 20), a[1] + way[1] * (u0 + u1) / 2 + n[1] * (off + 20)))]
                    if seen: sides.append((min(abs(off) for off in seen), n))
                if not sides or len(sides) == 2 and sides[0][0] == sides[1][0]:
                    notes.append(f'wall finish {f.n}: ' + (f'its line has to run along a wall of {f.room.name}, on the face that the room sees' if not sides else
                                                         'its line is between two faces of a thin wall. Add face: up, down, left or right')); continue
                n = min(sides)[1]
            lines.append((a, b, n))
        else:
            for ring in [r for g in getattr(region, 'geoms', [region]) for r in (g.exterior, *g.interiors)]:
                q = list(ring.coords)
                for a, b in zip(q, q[1:]):
                    if bow and not (bow.beside(a, b) and (cut := bow.within(a, b, f.line))): continue
                    if bow: a, b = cut
                    long = math.hypot(b[0] - a[0], b[1] - a[1])
                    if long < 10: continue
                    across = ((b[1] - a[1]) / long, -(b[0] - a[0]) / long); mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                    s = 1 if region.contains(Point(mid[0] + across[0] * 20, mid[1] + across[1] * 20)) else -1
                    lines.append((a, b, (s * across[0], s * across[1])))
        got = 0
        for a, b, n in lines:
            t = (n[1], -n[0])                              # along the wall with the room on the right: the way the tour draws a run
            long = math.hypot(b[0] - a[0], b[1] - a[1]); way = ((b[0] - a[0]) / long, (b[1] - a[1]) / long)
            for u0, u1, off in faces(m.solid_walls, a, b, n):
                ends = [(a[0] + way[0] * u + n[0] * off, a[1] + way[1] * u + n[1] * off) for u in (u0, u1)]
                c = ends[0][0] * n[0] + ends[0][1] * n[1]
                U = sorted(p[0] * t[0] + p[1] * t[1] for p in ends)
                probe = LineString([(t[0] * u + n[0] * (c - INSIDE), t[1] * u + n[1] * (c - INSIDE)) for u in U])
                cells = []
                for z0, z1, shape in around:
                    z0, z1 = max(z0, f.low), min(z1, f.high)
                    if z1 - z0 < 1: continue
                    cut = probe.intersection(shape)
                    for part in getattr(cut, 'geoms', [cut]):
                        if part.geom_type != 'LineString' or part.length < 10: continue
                        span = sorted(p[0] * t[0] + p[1] * t[1] for p in part.coords)
                        cells.append((round(span[0], 1), round(span[-1], 1), z0, z1))
                if not cells: continue
                us = sorted({v for r in cells for v in r[:2]})                              # the same columns in every band, so that they join
                cells = [(p, q, z0, z1) for u0, u1, z0, z1 in cells for p, q in zip(us, us[1:]) if u0 <= p and q <= u1]
                rects, cut, r = boxes(cells), [], 0
                if f.edge or any(f.corners):
                    free = [region.contains(Point(t[0] * u + n[0] * (c + 20), t[1] * u + n[1] * (c + 20))) for u in (U[0] - 20, U[1] + 20)]
                    f.boards.append(b0 := board(f, *((t[0] * u + n[0] * c, t[1] * u + n[1] * c) for u in U), max(q[3] for q in rects), *free))
                    cut, r = rounds(f, *U, b0), b0[6]
                placed.append((f, ((round(n[0], 3), round(n[1], 3)), round(c)), n, c, rects, cut))
                got += 1
                if f.glow: f.glows += [[round(t[0] * u + n[0] * c, 1), round(t[1] * u + n[1] * c, 1), f.low + r * f.corners[2 + (k > 0)], f.high - r * f.corners[k > 0], k * round(t[0], 4), k * round(t[1], 4), round(n[0], 4), round(n[1], 4)] for u, k in zip(U, (-1, 1))]
        if not got:
            notes.append(f'wall finish {f.n}: ' + ('no wall is along its line. Put the two ends of the line on the face of a wall' if f.line else f'{f.room.name} has no walls along its edges'))
    for k, (f, face, n, c, rects, cut) in enumerate(placed):                                    # a later finish on the same face covers this one, but not at its round corners
        rects = less(rects, [r for g, other, _, _, rs, gone in placed[k + 1:] if other == face and g is not f for r in less(rs, [q[:4] for q in gone])])
        t = (n[1], -n[0])
        for u0, u1, z0, z1 in rects:
            if u1 - u0 < 5 or z1 - z0 < 5: continue
            f.runs.append([round(t[0] * u0 + n[0] * c, 1), round(t[1] * u0 + n[1] * c, 1), round(t[0] * u1 + n[0] * c, 1), round(t[1] * u1 + n[1] * c, 1), z0, z1])
            f.area += (u1 - u0) * (z1 - z0) / 1e6
            for a, b, low, high, right, top in cut:        # less what is outside a round corner
                r = b - a; p, q = max(a, u0), min(b, u1); step = (q - p) / 64
                if step <= 0: continue
                for j in range(64):
                    v = p + step * (j + .5) - a; in_ = r - math.sqrt(max(0, r * r - (v if right else r - v) ** 2))      # how far the curve is from the end of the board here
                    f.area -= max(0, min(z1, high) - max(z0, high - in_) if top else min(z1, low + in_) - max(z0, low)) * step / 1e6
            for g, w in formed:                            # less what is open in a window with a shape
                x0, y0, x1, y1 = w.at; across, along, thick = ((x0 + x1) / 2, (y0, y1), x1 - x0) if w.v else ((y0 + y1) / 2, (x0, x1), y1 - y0)
                ends = [w.pose.out(*q) if w.pose else q for q in [(across, v) if w.v else (v, across) for v in along]]
                if any(abs(x * n[0] + y * n[1] - c) > thick / 2 + 30 for x, y in ends): continue      # on another wall
                p, q = (x * t[0] + y * t[1] for x, y in ends)
                f.area -= Polygon([(p + (q - p) * u / abs(q - p), w.sill + z) for u, z in w.form]).intersection(box(u0, z0, u1, z1)).area / 1e6
            for g, arch, top in curved:                    # less what is open below the curve
                hit = LineString([(t[0] * u + n[0] * (c - INSIDE), t[1] * u + n[1] * (c - INSIDE)) for u in (u0, u1)]).intersection(g)
                if z1 <= top - arch['rise'] or hit.is_empty or hit.length < 1: continue
                whole = LineString([(t[0] * u + n[0] * (c - INSIDE), t[1] * u + n[1] * (c - INSIDE)) for u in (u0 - 1e5, u1 + 1e5)]).intersection(g)
                along = lambda q: sorted(x * t[0] + y * t[1] for x, y in q.coords)
                (a0, a1), (b0, b1) = along(hit), along(whole); step = (a1 - a0) / 64
                f.area -= sum(max(0, min(z1, top - arch['rise'] + arches.height(arch, b1 - b0, a0 + step * (k + .5) - b0)) - z0) for k in range(64)) * step / 1e6
    return notes


def data(finishes):
    """What the tour draws: each finish with its runs."""
    out = []
    for f in finishes:
        if not f.runs: continue
        d = dict(kind=f.kind, color=f.color, rough=KINDS[f.kind][2], deep=max(KINDS[f.kind][4], GLOW if f.glow else 0, BOARD if f.boards else 0), runs=f.runs)
        if f.kind in FLAT and f.kind != 'paint': d['finish'] = dict(kind='custom' if f.image else f.pattern or f.kind, color=f.color, scale=f.scale, rotation=f.rotation, **({'image': f.image} if f.image else {}))
        if f.second: d['finish'] = tilings.laid(d['finish'] | dict(second=f.second)); d['color'] = d['finish']['color']
        if f.glows: d['glow'] = f.glows
        if f.boards: d['board'] = dict(corners=f.corners, spans=f.boards, **({'edge': EDGES[f.edge]} if f.edge else {}))
        out.append(d)
    return out



def in_front(item, finishes):
    """How far a tour moves a piece that hangs on a wall into the room, so that it is in front of the finish there, and which way.
    It stays where it is in the plan. What goes in by a fifth of its depth or less stays, and by no more than 15 mm for
    what is thin: tiles are fitted around a hood."""
    a = math.radians(item['angle'] or 0); x, y = ((0, 1), (1, 0), (0, -1), (-1, 0))[item['turn']]
    hx, hy = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
    foot, most = item['above_floor'] + item.get('lift', 0), 0
    for f in finishes:
        out = f['deep'] + OUT.get(f['kind'], 0)
        for x0, y0, x1, y1, low, high in (r[:6] for r in f['runs']):
            long = math.hypot(x1 - x0, y1 - y0); tx, ty = (x1 - x0) / long, (y1 - y0) / long; px, py = item['x'] - x0, item['d'] - y0
            if hy * tx - hx * ty < .99: continue           # it hangs on another wall
            u, gap = px * tx + py * ty, py * tx - px * ty - item['l'] / 2
            if -NEAR < gap < out and u + item['w'] / 2 > 10 and u - item['w'] / 2 < long - 10 and low < foot + TALL and foot < high: most = max(most, out - gap)
    return (most, hx, hy) if most > (item['l'] / 5 if item['l'] > 200 else min(15, item['l'] / 5)) else (0, hx, hy)


def on_plan(f, door_height, inset=40):
    """The lines that show a finish on the sheet: just inside the room, and not across a door that it only passes over."""
    out = []
    for x0, d0, x1, d1, low, high in f.runs:
        if low > f.low and low >= door_height: continue
        long = math.hypot(x1 - x0, d1 - d0); nx, nd = (d0 - d1) / long * inset, (x1 - x0) / long * inset
        q = (round(x0 + nx, 1), round(d0 + nd, 1), round(x1 + nx, 1), round(d1 + nd, 1))
        if q not in out: out.append(q)
    return out


def words(f):
    """A finish in a few words, for the schedule."""
    name = KINDS[f.kind][0] + (f', {f.pattern}' if f.pattern else '')
    return name + (', round corners' if any(f.corners) else '') + (f', {f.edge} edge' if f.edge else '') + (', with a glow' if f.glow else '')

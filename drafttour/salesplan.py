"""A sales plan beside the drawings: each floor in colour and furnished, with the name, size and area of every room,
the areas in a table, a key plan, a north arrow and a scale bar. A3 and to scale, as a PDF and a PNG."""
import math
import re
import zlib
from types import SimpleNamespace

import matplotlib
import shapely
from matplotlib import patheffects
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.patches import Circle, PathPatch, Polygon as Flat, Rectangle
from matplotlib.path import Path as Outline
from shapely import affinity
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely.prepared import prep

from . import brand, curtains, floorlevels, lifts, openings, photofinish, railings, schedule, sheetwords, siteplan, stairs, symbols
from .sheetwords import own, say

SQFT = 10.7639
SCALES = [20, 25, 40, 50, 60, 75, 100, 125, 150, 200, 250, 300, 400, 500]
VIEW = (14, 14, 292, 283)                                 # where the floor is drawn on the A3 sheet: left, bottom, right, top in mm
SIDE = (304, 406)                                         # the column of words beside it
NAME, WORDS, STEP = 7.6, 6.1, 3.2                         # a room's name and the lines under it, in points, and from line to line in mm
INK, MUTED, RULE = '#1f1f1d', '#6a6862', '#d3d0c8'
WALL, LOW, POST, SLAB = '#4b4945', '#c2beb5', '#32312e', '#ebe9e3'
GLASS, GLASS_LINE = '#d6e4e9', '#6c8a96'
WOOD, TILE = '#c5a984', '#bdbab4'                         # the tour's own floor and tile, when the plan names no other
SOFT, TIMBER, STONE, WHITE, METAL, GREEN, RUG, PLAIN = '#f4f1ea', '#e7d9c2', '#f0efeb', '#ffffff', '#e2e4e4', '#a9c199', '#ded6c7', '#e8e4dc'
FILL = dict(sofa=SOFT, chair=SOFT, bench=SOFT, bed=SOFT, table=TIMBER, desk=TIMBER, coffee_table=TIMBER, shelf=TIMBER, cabinet=TIMBER, cupboard=TIMBER, locker=TIMBER,
            counter=STONE, bar=STONE, kitchen=STONE, wc=WHITE, basin=WHITE, shower=WHITE, tub=WHITE, fridge=METAL, wall_light=METAL, plant=GREEN, rug=RUG)


def tint(color, t, to='#ffffff'):
    """A colour moved towards another: t = 0 leaves it, 1 gives the other."""
    a, b = ([int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (color, to))
    return '#%02x%02x%02x' % tuple(round(p + (q - p) * t) for p, q in zip(a, b))


def feet(mm):
    inches = round(mm / 25.4)
    return f"{inches // 12}'{inches % 12}\""


def size(row, units):
    """The written size of a room: 3.99 × 4.27 m, or 13'1" × 14'0". A size that was measured off the plan starts with ~."""
    one = (lambda mm: feet(mm)) if units == 'imperial' else (lambda mm: f'{mm / 1000:.2f}')
    both = row['across_approx'] and row['down_approx']      # then one mark in front says it for the two
    return ('~' if both else '') + ' × '.join(('~' if approx and not both else '') + one(mm) for mm, approx in ((row['across'], row['across_approx']), (row['down'], row['down_approx']))) + ('' if units == 'imperial' else ' m')


def areas(sqm, units):
    """An area in the units of the sheet, as one or two pieces of text."""
    return ([f'{sqm:.1f} m²'] if units != 'imperial' else []) + ([f'{sqm * SQFT:,.0f} sq ft'] if units != 'metric' else [])


def fit(floors):
    """The scale that shows every floor whole, and the middle of the building."""
    a, b, c, e = unary_union([f.shell for f in floors]).bounds
    need = max((c - a + 600) / (VIEW[2] - VIEW[0]), (e - b + 600) / (VIEW[3] - VIEW[1]))
    return next((s for s in SCALES if s >= need), math.ceil(need / 100) * 100), ((a + c) / 2, (b + e) / 2)


def endings(m):
    """What the file names of each floor's sheets end with. Names that differ only in accents or signs would give one file, so a later floor has its number too."""
    out = []
    for f in m.floors:
        end = '-' + (re.sub(r'[^a-z0-9]+', '-', f.title.lower()).strip('-') or str(f.level + 1)) if f.title else ''
        while end in out: end += f'-{f.level + 1}'
        out.append(end)
    return out


def names(m, stem):
    """The file name of each floor's sales plan, without its ending."""
    return [f'{stem}-sales-plan{end}' for end in endings(m)]


def write(m, out, stem):
    """A PDF and a PNG for each floor, all at one scale so that the floors lie over each other. With a garden, a sheet of the ground floor on its plot as well."""
    scale, middle = fit(m.floors)
    lines = schedule.rows(m)
    made = names(m, stem)
    with matplotlib.rc_context({'text.parse_math': False, 'pdf.fonttype': 42, **sheetwords.fonts()}):
        for f, name in zip(m.floors, made):
            fig = sheet(m, f, [r for r in lines if len(m.floors) == 1 or r['floor'] == f.title], scale, middle)
            sheetwords.settle(fig); fig.savefig(out / f'{name}.pdf', metadata={'Creator': 'DraftTour'})
            fig.savefig(out / f'{name}.png')
        if getattr(m, 'outside', None):
            name = f'{stem}-sales-plan-garden'
            while name in made: name += '-plan'            # a floor can be called Garden too
            f = m.floors[0]; plot = Polygon(m.outside.data['plot'])
            fig = sheet(m, f, [r for r in lines if len(m.floors) == 1 or r['floor'] == f.title], *fit([SimpleNamespace(shell=plot)]), site=siteplan.plan(m))
            sheetwords.settle(fig); fig.savefig(out / f'{name}.pdf', metadata={'Creator': 'DraftTour'}); fig.savefig(out / f'{name}.png')
            made = made + [name]
    return made


def garden(ax, m, p):
    """What lies around the building, in colour: the ground, the pools and the fence, and the plants over them."""
    o, x0, d0 = p['o'], *p['plot'].bounds[:2]

    def add(g, z, **look):
        q = patch(g, zorder=z, **look)
        if q is not None: ax.add_patch(q)

    def strokes(segs, z, color, lw):
        if segs: ax.add_collection(LineCollection(segs, colors=color, linewidths=lw, zorder=z, capstyle='butt'))
    base = tint(o['ground']['color'], .45)
    add(p['plot'], .1, fc=base, ec='none')
    for q, g in p['areas']:
        color = tint(q['color'], .42); add(g, .3, fc=color, ec=tint(color, .2, '#55585a'), lw=.35)
        if q['type'] == 'decking': strokes(planks(g, x0, d0, 145, 1e6), .31, tint(color, .2, '#6b5a43'), .25)
        elif q['type'] in ('paving', 'concrete'): strokes(squares(g, x0, d0, 600 if q['type'] == 'paving' else 1500), .31, tint(color, .14, '#55585a'), .25)
    for x, d, h, tone, *_ in o['flowers']: ax.add_patch(Circle((x, -d), h * .4, fc=('#d9688a', '#f0c04c', '#f4f0e6', '#8b6fc0', '#d8573f')[tone], ec='#6f8f52', lw=.5, zorder=.4))
    stone = tint(WALL, .45)
    for q in o.get('levels', []): add(siteplan.shape(q['polys']), .42, fc='none', ec=stone, lw=.9)      # the walls that hold raised ground
    for q in p['steps']:
        for _, g in q['treads']: add(g, .43, fc='#e9e3d7', ec=stone, lw=.4)
    for q in o.get('low_walls', []): add(siteplan.shape(q['polys']), .72, fc=tint(q['color'], .2), ec=stone, lw=.4)
    for q, water, edge in p['pools']:
        if not edge.is_empty: add(edge, .5, fc='#f1ece2', ec=tint(WALL, .5), lw=.3)
        add(water, .6, fc=tint(q['color'], .35), ec=tint(q['color'], .25, '#205060'), lw=.5)
    if o['fence']:
        f = o['fence']
        for path in o['fence']['paths']: add(LineString(path).buffer(max(f['thick'], 60) / 2, cap_style='flat', join_style='mitre'), .7, fc=tint(f['color'], .15), ec='none')
        for g in f.get('gates', []):
            for r in g['posts'] + g['leaves']: add(Polygon(r), .71, fc=tint('#8a6746', .1), ec='none')
    for i in m.floors[0].items:                            # pieces of the library have no symbol: out here they show as large as they are
        if i.type == 'decor' and not i.hang and not p['building'].contains(Point(i.x, i.d)):
            add(affinity.translate(i.area, 40, 40), 3, fc='#000000', ec='none', alpha=.1); add(i.area, 4, fc=SOFT, ec=tint(WALL, .32), lw=.4)
    for q in o['plants']:                                  # over the roof's edge too, as they are higher than the ground floor
        r = q['h'] * siteplan.SPREAD[q['type']]; green = {'pine': '#5f8262', 'palm': '#8fb06c'}.get(q['type'], '#86a56a')
        ax.add_patch(Circle((q['x'] + r * .12, -q['d'] - r * .12), r, fc='#000000', ec='none', alpha=.09, zorder=8))
        ax.add_patch(Circle((q['x'], -q['d']), r, fc=green, ec=tint(green, .25, '#26401f'), lw=.4, alpha=.82, zorder=8.1))
        for k in range(9 if q['type'] == 'palm' else 5):
            t = k * 2.4 + q['x'] % 7; far = r * (.96 if q['type'] == 'palm' else .5)
            if q['type'] == 'palm': strokes([[(q['x'], -q['d']), (q['x'] + math.cos(t) * far, -q['d'] + math.sin(t) * far)]], 8.2, tint(green, .3, '#26401f'), .5)
            else: ax.add_patch(Circle((q['x'] + math.cos(t) * r * .42, -q['d'] + math.sin(t) * r * .42), r * .42, fc=tint(green, .14), ec='none', alpha=.7, zorder=8.2))
    for q in o['lights']:
        ax.add_patch(Circle((q['x'], -q['d']), 420, fc='#ffd98a', ec='none', alpha=.45, zorder=8.3)); ax.add_patch(Circle((q['x'], -q['d']), 110, fc='#fff3d6', ec='#7a6a45', lw=.4, zorder=8.4))
    halo = lambda c: [patheffects.withStroke(linewidth=1.7, foreground=c)]
    scale = (ax.get_xlim()[1] - ax.get_xlim()[0]) / (VIEW[2] - VIEW[0])
    for name, g, color, z in [(q['name'], w, tint(q['color'], .35), 10) for q, w, _ in p['pools']] + [(q['name'], g, tint(q['color'], .42), 10) for q, g in p['areas'] if q.get('name')]:
        a, b, c, e = g.bounds
        if (c - a) > 12 * scale: ax.text(*(lambda s: (s.x, -s.y))(g.representative_point() if not g.contains(g.centroid) else g.centroid), say(name), fontsize=6.4, fontweight='bold', color=INK, ha='center', va='center', zorder=z, path_effects=halo(color))


def patch(g, **look):
    """A shape of the plan, holes and all, as something to draw. The drawing has y up, so depths turn negative."""
    verts, codes = [], []
    for q in getattr(g, 'geoms', [g]):
        if q.geom_type != 'Polygon' or q.is_empty: continue
        q = orient(q)
        for r in (q.exterior, *q.interiors):
            verts += [(x, -d) for x, d in r.coords]
            codes += [Outline.MOVETO] + [Outline.LINETO] * (len(r.coords) - 2) + [Outline.CLOSEPOLY]
    return PathPatch(Outline(verts, codes), **look) if verts else None


def inside(g, segs):
    """The parts of straight lines that lie in a shape."""
    if not segs: return []
    cut = shapely.get_parts(shapely.intersection(shapely.linestrings(segs), g))      # each line by itself, so that they stay whole where they cross
    return [[(x, -d) for x, d in q.coords] for q in cut if q.geom_type == 'LineString' and not q.is_empty]


def planks(g, x0, d0, wide=150, long=1350):
    """Floorboards: a line between each two rows, and the ends of the boards at a different place in each row."""
    a, b, c, e = g.bounds
    segs, row = [], math.floor((b - d0) / wide)
    while d0 + row * wide <= e:
        d = d0 + row * wide
        segs.append([(a, d), (c, d)])
        x = x0 + zlib.crc32(str(row).encode()) % 1000 / 1000 * long
        x += math.ceil((a - x) / long) * long
        while x <= c:
            segs.append([(x, d), (x, d + wide)])
            x += long
        row += 1
    return inside(g, segs)


def squares(g, x0, d0, step):
    """Tiles: the joints of a square grid."""
    a, b, c, e = g.bounds
    return inside(g, [[(x0 + i * step, b), (x0 + i * step, e)] for i in range(math.ceil((a - x0) / step), math.floor((c - x0) / step) + 1)] +
                  [[(a, d0 + j * step), (c, d0 + j * step)] for j in range(math.ceil((b - d0) / step), math.floor((e - d0) / step) + 1)])


def trace(shape, steps=10):
    """A furniture symbol's shape as points, its arcs in short pieces: (points, closed)."""
    if shape[0] == 'c':
        _, x, y, r = shape
        return [(x + r * math.cos(math.tau * k / 36), y + r * math.sin(math.tau * k / 36)) for k in range(36)], True
    _, pts, closed = shape
    out = []
    for k, (x, y, bulge) in enumerate(pts):
        out.append((x, y))
        if not bulge or (k == len(pts) - 1 and not closed): continue
        u, v = pts[(k + 1) % len(pts)][:2]
        chord, turn = math.hypot(u - x, v - y), 4 * math.atan(bulge)
        if chord < 1e-6: continue
        r = chord / (2 * math.sin(turn / 2))               # below 0 for an arc that turns clockwise
        back = r * math.cos(turn / 2)
        cx, cy = (x + u) / 2 - (v - y) / chord * back, (y + v) / 2 + (u - x) / chord * back
        start = math.atan2(y - cy, x - cx)
        out += [(cx + abs(r) * math.cos(start + turn * j / steps), cy + abs(r) * math.sin(start + turn * j / steps)) for j in range(1, steps)]
    return out, closed


def spot(r, wide, high, room, blocked):
    """Where the words of a room go: at its pin when they are clear of the furniture there, or else at the nearest place that is."""
    def free(x, d):
        q = box(x - wide / 2, d - high / 2, x + wide / 2, d + high / 2)
        return room.contains(q) and not blocked.intersects(q)
    if free(*r.pin): return r.pin
    a, b, c, e = r.U.bounds
    found = [(math.hypot(x - r.pin[0], d - r.pin[1]), x, d) for x in (a + wide / 2 + 125 * i for i in range(int(max(0, c - a - wide) // 125) + 1))
             for d in (b + high / 2 + 125 * j for j in range(int(max(0, e - b - high) // 125) + 1)) if free(x, d)]
    return min(found)[1:] if found else None


def floors_of(f):
    """What each room's floor is made of: (shape, kind, colour). Kinds: wood, tile, deck, plain."""
    wood, tile = f.palette.get('floor', WOOD), f.palette.get('tile', TILE)
    out = []
    for r in f.rooms:
        given = r.finish or f.finishes.get('floor') or {}  # a room's own finish goes first
        if r.outdoor and not r.finish: out.append((r.U, 'deck', tint(tile, .28)))
        elif given: out.append((r.U, {'wood': 'wood', 'tile': 'tile', 'marble': 'tile'}.get(photofinish.family(given.get('kind')), 'plain'), tint(given['color'], .5)))      # as in the tour, a finish for the whole floor covers its tiled rooms too
        elif r.tile: out.append((r.U, 'tile', tint(tile, .68)))
        else: out.append((r.U, 'wood', tint(wood, .55)))
    return out


def draw(ax, f, units, rows):
    """One floor on ax, in the plan's millimetres with y up."""
    edge = dict(lw=.45, ec=tint(WALL, .15), joinstyle='miter')

    def add(g, z, **look):
        p = patch(g, zorder=z, **look)
        if p is not None: ax.add_patch(p)

    def strokes(segs, z, color, lw, **more):
        if segs: ax.add_collection(LineCollection(segs, colors=color, linewidths=lw, zorder=z, capstyle='butt', **more))

    def turned(pose):                                      # points of something on a wall at an angle
        return (lambda x, d: (lambda q: (q[0], -q[1]))(pose.out(x, d))) if pose else (lambda x, d: (x, -d))

    x0, d0 = f.shell.bounds[:2]
    add(f.shell, 1, fc=SLAB, ec='none')
    made = floors_of(f)
    for o in f.doors:                                      # the floor of the room goes on under a door
        hole = o.pose.poly(o.hole) if o.pose else box(*o.hole)
        near = [(r.outdoor, -hole.buffer(80).intersection(r.U).area, color) for r, (_, _, color) in zip(f.rooms, made) if hole.buffer(80).intersects(r.U)]
        if near: add(hole, 1.5, fc=min(near)[2], ec='none')
    for g, kind, color in made:
        add(g, 2, fc=color, ec='none')
        if kind == 'wood': strokes(planks(g, x0, d0), 2.1, tint(color, .16, '#6b5a43'), .3)
        elif kind == 'tile': strokes(squares(g, x0, d0, 300), 2.1, tint(color, .12, '#55585a'), .3)
        elif kind == 'deck': strokes(squares(g, x0, d0, 600), 2.1, tint(color, .16, '#55585a'), .35)
    for v in f.voids:                                      # where the floor is open to the one below
        if v.get('open'):
            hole = Polygon(v['ring'])
            add(hole, 2.2, fc='#ffffff', ec=MUTED, lw=.35)
            if len(v['ring']) == 4: strokes([[(x, -d) for x, d in (v['ring'][0], v['ring'][2])], [(x, -d) for x, d in (v['ring'][1], v['ring'][3])]], 2.3, RULE, .35)

    for q in getattr(f, 'pools', []):                      # that stand on this floor
        add(q.rim, 2.6, fc='#f1ece2', ec=tint(WALL, .4), lw=.4); add(q.shape, 2.7, fc=tint(q.color, .35), ec=tint(q.color, .25, '#205060'), lw=.5)

    # furniture: rugs first, then each piece on a soft shadow
    drawn = []                                             # where furniture is, for the words to keep clear of
    for i in sorted((i for i in f.items if not i.hang), key=lambda i: i.type != 'rug'):      # also what is marked added: true, which stays off the CAD drawing
        _, outline, detail = symbols.drawn(i)
        t = math.radians(i.turn * 90 - i.angle)
        c, s = math.cos(t), math.sin(t)
        at = lambda x, y, i=i, c=c, s=s: (i.x + x * c - y * s, -i.d + x * s + y * c)
        fill, line = FILL.get(i.type, PLAIN), tint(WALL, .32)
        for shape in outline:
            pts, closed = trace(shape)
            pts = [at(*p) for p in pts]
            if i.type != 'rug': drawn.append(MultiPoint([(x, -y) for x, y in pts]).convex_hull)
            if not closed or len(pts) < 3:
                strokes([pts], 4.1, line, .4); continue
            if i.type != 'rug':
                for off, alpha in ((28, .07), (58, .05)):
                    ax.add_patch(Flat([(x + off, y - off) for x, y in pts], closed=True, fc='#000000', ec='none', alpha=alpha, zorder=3))
            ax.add_patch(Flat(pts, closed=True, fc=fill, ec=line, lw=.4, joinstyle='round', zorder=2.5 if i.type == 'rug' else 4))
        for shape in detail:                                # cushions, pillows, bowls and rings: a shade lighter
            pts, closed = trace(shape)
            pts = [at(*p) for p in pts]
            if i.type != 'rug': drawn.append(MultiPoint([(x, -y) for x, y in pts]).convex_hull)
            if closed and len(pts) > 2 and i.type != 'rug': ax.add_patch(Flat(pts, closed=True, fc=tint(fill, .5), ec=tint(line, .25), lw=.3, joinstyle='round', zorder=4.2))
            else: strokes([pts + pts[:1] if closed else pts], 4.2, tint(line, .25), .3)
        if i.type == 'plant':                              # leaves, from above
            for k, shade in ((.68, tint(GREEN, .18, '#3f6b3a')), (.36, tint(GREEN, .3))):
                ax.add_patch(Circle(at(0, 0), min(i.w, i.l) / 2 * k, fc=shade, ec='none', zorder=4.3))

    # what stands: walls, low walls, columns
    add(f.wall_shape, 6, fc=WALL, ec=WALL, lw=.2)
    for g, _ in f.low_walls: add(g, 6.1, fc=LOW, ec=tint(WALL, .3), lw=.3)
    for x, d, w, l in f.columns: add(Polygon([(x - w / 2, d - l / 2), (x + w / 2, d - l / 2), (x + w / 2, d + l / 2), (x - w / 2, d + l / 2)]), 6.2, fc=POST, ec=POST, lw=.2)

    for w in f.windows:
        P, (a, b, c, e) = turned(w.pose), w.at
        ax.add_patch(Flat([P(a, b), P(c, b), P(c, e), P(a, e)], closed=True, fc='white' if w.hatch else GLASS, zorder=7, **edge))
        if w.hatch: continue
        if w.design:
            glass, moves = openings.lines(w)
            strokes([[P(*p) for p in l] for l in glass], 7.1, GLASS_LINE, .5); strokes([[P(*p) for p in l] for l in moves], 7.1, tint(WALL, .4), .35)
        else: strokes([[P((a + c) / 2, b), P((a + c) / 2, e)] if w.v else [P(a, (b + e) / 2), P(c, (b + e) / 2)]], 7.1, GLASS_LINE, .5)
    for q in f.ceiling_holes: ax.add_patch(Flat([turned(None)(*p) for p in q.hole.exterior.coords], closed=True, fc='none', ec=GLASS_LINE, lw=.5, ls=(0, (4, 3)), zorder=5.9))      # above the plan
    for q, turn in f.curtains: strokes(curtains.lines(q, turn), 7.2, MUTED, .4)
    for p in f.partitions:                                 # glass walls and cabins
        P, (a, b, c, e), half = turned(p.pose), p.line, max(p.thickness / 2, 12)
        for u, v in p.shown:
            q = [(a - half, u), (a + half, u), (a + half, v), (a - half, v)] if p.v else [(u, b - half), (v, b - half), (v, b + half), (u, b + half)]
            ax.add_patch(Flat([P(*k) for k in q], closed=True, fc=GLASS, ec=GLASS_LINE, lw=.35, zorder=7))
    for o in f.doors:
        P, (a, b, c, e), fr = turned(o.pose), o.at, o.frame
        for q in ([(a, b - fr, c, b), (a, e, c, e + fr)] if o.v else [(a - fr, b, a, e), (c, b, c + fr, e)]):
            ax.add_patch(Flat([P(q[0], q[1]), P(q[2], q[1]), P(q[2], q[3]), P(q[0], q[3])], closed=True, fc=POST, ec='none', zorder=7))
        for k in o.leaves:
            (x, d), (ox, od), (sx, sd), w = k['h'], k['open'], k['shut'], k['w']
            if o.fold:                                     # half open, as on the drawing
                if k['pair']: continue
                turn = (x + sx * w * .5 + ox * w * .866, d + sd * w * .5 + od * w * .866)
                for (px, pd), (qx, qd) in (((x, d), turn), (turn, (x + sx * w, d + sd * w))):
                    u, t = (qx - px) / w * 18, (qd - pd) / w * 18
                    ax.add_patch(Flat([P(px - t, pd + u), P(qx - t, qd + u), P(qx + t, qd - u), P(px + t, pd - u)], closed=True, fc=GLASS if k.get('glass') else WHITE, zorder=7.2, **edge))
                continue
            far = (x + ox * w + sx * 40, d + od * w + sd * 40)
            lo, hi = (min(x, far[0]), min(d, far[1])), (max(x, far[0]), max(d, far[1]))
            ax.add_patch(Flat([P(lo[0], lo[1]), P(hi[0], lo[1]), P(hi[0], hi[1]), P(lo[0], hi[1])], closed=True, fc=GLASS if o.slide or k.get('glass') else WHITE, zorder=7.2, **edge))
            if not o.slide:
                strokes([[P(x + w * (math.cos(q) * ox + math.sin(q) * sx), d + w * (math.cos(q) * od + math.sin(q) * sd)) for q in (math.pi / 2 * j / 18 for j in range(19))]], 7.1, tint(WALL, .4), .35)
    for r in f.railings:
        body = railings.footprint(r.path, r.type)
        if r.type.startswith('parapet'):
            add(body, 6.1, fc=LOW, ec=tint(WALL, .3), lw=.3)
            if r.type == 'parapet_glass': strokes([[(x, -d) for x, d in r.path]], 7.3, GLASS_LINE, .7)
        elif r.type == 'glass': add(body, 7.3, fc=GLASS, ec=GLASS_LINE, lw=.45)
        else: add(body, 7.3, fc=tint(WALL, .25), ec=WALL, lw=.3)
    steps = [q for st in f.stairs + f.below for q in stairs.symbol(st)] + [q for l in f.lifts for q in lifts.symbol(l)] + [q for v in f.voids for q in v['rails']] + (floorlevels.symbol(f) if f.uneven else [])
    strokes([[(a, -b), (c, -e)] for a, b, c, e in steps], 5, tint(WALL, .35), .35)

    # the name of each room, its area and its size, where the furniture leaves room for them
    lines = {r['room']: r for r in rows}
    fig = ax.figure
    renderer = fig.canvas.get_renderer()
    scale = (ax.get_xlim()[1] - ax.get_xlim()[0]) / (VIEW[2] - VIEW[0])       # millimetres of the building in one of the sheet

    def wide(s, bold):                                     # of a line of words at 1 pt, in mm of the building
        t = fig.text(0, 0, s, fontsize=20, fontweight='bold' if bold else 'normal')
        w = t.get_window_extent(renderer).width / fig.bbox.width * 420 / 20 * scale
        t.remove()
        return w
    swings = [(o.pose.poly if o.pose else lambda q: box(*q))([min(k['h'][0], k['h'][0] + (k['open'][0] + k['shut'][0]) * k['w']), min(k['h'][1], k['h'][1] + (k['open'][1] + k['shut'][1]) * k['w']),
                                                            max(k['h'][0], k['h'][0] + (k['open'][0] + k['shut'][0]) * k['w']), max(k['h'][1], k['h'][1] + (k['open'][1] + k['shut'][1]) * k['w'])])
              for o in f.doors if not o.slide and not o.fold for k in o.leaves]
    screens = [(p.pose.poly if p.pose else lambda q: box(*q))([p.line[0] - 40, u, p.line[0] + 40, v] if p.v else [u, p.line[1] - 40, v, p.line[1] + 40]) for p in f.partitions for u, v in p.shown]
    stuff = [q.rim for q in getattr(f, 'pools', [])] + drawn + swings + screens + [q.hole for q in f.stairs] + [q['foot'] for q in f.flights]
    rugs = [i.area for i in f.items if i.type == 'rug']
    blocked, clear = prep(unary_union(stuff).buffer(30)), prep(unary_union(stuff + [g.boundary.buffer(60) for g in rugs]).buffer(30))      # words lie on a rug or off it, not across its edge
    for r, (_, _, color) in zip(f.rooms, made):
        if not r.label: continue
        words = [say(s) for s in (r.label, ' · '.join(areas(r.area, units)), size(lines[r.name], units))]
        widths = [wide(s, n == 0) for n, s in enumerate(words)]
        room = prep(r.U.buffer(-40))
        for k, n, shut in ((1, 3, clear), (.86, 3, clear), (1, 3, blocked), (.86, 3, blocked), (.86, 2, blocked), (.72, 2, blocked), (.72, 1, blocked), (.6, 1, blocked)):      # smaller, then fewer, until they fit
            at = spot(r, max(w * (NAME if j == 0 else WORDS) for j, w in enumerate(widths[:n])) * k + 60, n * STEP * k * scale + 40, room, shut)
            if at: break
        else:
            at = r.pin
        if any(g.contains(Point(at)) for g in rugs): color = RUG
        halo = [patheffects.withStroke(linewidth=1.7, foreground=color)]
        step = STEP * k * scale
        for j, s in enumerate(words[:n]):
            ax.text(at[0], -at[1] + step * ((n - 1) / 2 - j), s, fontsize=(NAME if j == 0 else WORDS) * k, fontweight='bold' if j == 0 else 'normal',
                    color=INK if j == 0 else tint(INK, .2), ha='center', va='center', zorder=10, path_effects=halo, clip_on=False)
    for l in f.lifts:
        ax.text(l.inside[0], -(l.inner[1] + l.inside[1]) / 2, say('LIFT'), fontsize=5, color=MUTED, ha='center', va='center', zorder=10)


def sheet(m, f, lines, scale, middle, site=None):
    """The sheet of one floor as a figure. site: with what lies around the building, and the areas of the plot in place of those of the rooms."""
    fig = Figure(figsize=(420 / 25.4, 297 / 25.4), dpi=200, facecolor='white')
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 420), ylim=(0, 297), aspect='auto')
    ax.axis('off')
    sale, mark = f.sales, getattr(m, 'brand', None) or {}
    units = sale.units

    a, b, c, e = VIEW
    view = fig.add_axes((a / 420, b / 297, (c - a) / 420, (e - b) / 297))
    view.set(xlim=(middle[0] - (c - a) * scale / 2, middle[0] + (c - a) * scale / 2), ylim=(-middle[1] - (e - b) * scale / 2, -middle[1] + (e - b) * scale / 2), aspect='auto')
    view.axis('off')
    if site: garden(view, m, site)
    draw(view, f, units, lines)

    x0, x1 = SIDE
    renderer = fig.canvas.get_renderer()

    def text(s, x, y, size=8, color=INK, ha='left', va='baseline', weight='normal', most=None):
        t = ax.text(x, y, say(s), fontsize=size, color=color, ha=ha, va=va, fontweight=weight, clip_on=False)
        if most:                                           # smaller when it would not fit
            wide = t.get_window_extent(renderer).width / fig.bbox.width * 420
            if wide > most: t.set_fontsize(size * most / wide)
        return t

    def line(xa, ya, xb, yb, color=RULE, lw=.6):
        ax.plot([xa, xb], [ya, yb], color=color, lw=lw, solid_capstyle='butt')

    y = 283
    if mark.get('path') or mark.get('firm'):
        left = x0 + (brand.stamp(ax, m, x0, y - 11, 11, most=34) + 3 if mark.get('path') else 0)
        if mark.get('firm'): text(own(mark['firm']), left, y - 7.4, 8, MUTED, most=x1 - left)
        y -= 21
    text(own(m.name), x0, y - 8, 21, weight='bold', most=x1 - x0)
    y -= 15
    under = ' · '.join(s for s in (f'{f.title} and garden' if site and f.title else 'Garden' if site else f.title, sale.subtitle) if s)
    if under:
        text(under, x0, y - 3, 9.5, MUTED, most=x1 - x0)
        y -= 9
    line(x0, y - 2, x0 + 14, y - 2, m.accent, 1.6)
    y -= 11
    given = f.area_given if not f.title else ''             # what the plan says the area is; without it, the area with the walls
    if site: given = ' · '.join(areas(site['plot'].area / 1e6, units))
    text('PLOT' if site else 'TOTAL AREA' if given else 'GROSS AREA OF THIS FLOOR' if f.title else 'GROSS AREA', x0, y, 5.6, MUTED)
    whole = given or ' · '.join(areas(f.gross, units))
    text(whole, x0, y - 7.5, 13, weight='bold', most=x1 - x0)
    y -= 15
    line(x0, y, x1, y)

    # at the foot: the notes, then the scale and north, then the key plan. The table takes what is left
    foot = 14
    notes = ['Furniture and finishes are shown for illustration.'] + brand.site_note(mark) + (list(map(own, brand.wrap(mark['disclaimer'], 74))) if mark.get('disclaimer') else [])
    for n, s in enumerate(reversed(notes)):
        text(s, x0, foot + n * 3.1, 5.2, MUTED, most=x1 - x0)
    foot += len(notes) * 3.1 + 6
    long = next(v for v in (50, 20, 10, 5, 2, 1, .5) if v * 1000 / scale <= 56)      # metres that the bar shows
    wide, parts = long * 1000 / scale, 5 if long in (50, 10, 5, .5) else 4
    for n in range(parts):
        ax.add_patch(Rectangle((x0 + wide * n / parts, foot + 4), wide / parts, 1.5, fc=INK if n % 2 == 0 else 'white', ec=INK, lw=.5))
    for n in (0, parts):
        text(f'{long * n / parts:g}' + (' m' if n else ''), x0 + wide * n / parts, foot + 7.2, 5.6, MUTED, ha='center' if not n else 'center')
    text(f'1:{scale} at A3', x0, foot, 5.6, MUTED)
    if f.north is not None:                                # the arrow points to north
        cx, cy, r, t = x1 - 9, foot + 6.5, 6, math.radians(f.north)
        u, v = math.sin(t), math.cos(t)
        ax.add_patch(Circle((cx, cy), r, fc='none', ec=INK, lw=.5))
        tip, tail = (cx + u * r * .78, cy + v * r * .78), (cx - u * r * .62, cy - v * r * .62)
        left, right, notch = (tail[0] - v * r * .42, tail[1] + u * r * .42), (tail[0] + v * r * .42, tail[1] - u * r * .42), (cx - u * r * .3, cy - v * r * .3)
        ax.add_patch(Flat([tip, left, notch], closed=True, fc=INK, ec=INK, lw=.4))
        ax.add_patch(Flat([tip, right, notch], closed=True, fc='white', ec=INK, lw=.4))
        text('N', cx + u * (r + 2.6), cy + v * (r + 2.6), 6.2, INK, ha='center', va='center', weight='bold')
    foot += 19
    if sale.key and not site:
        line(x0, foot, x1, foot)
        key(ax, sale.key, (x0, foot + 5, x1, foot + 47), m.accent)
        text('KEY PLAN', x0, foot + 50.5, 5.6, MUTED)
        foot += 57
    line(x0, foot, x1, foot)
    if site:
        y -= 6; text('ON THE PLOT', x0, y, 5.6, MUTED); y -= 2.4; line(x0, y, x1, y); all_ = siteplan.figures(m)
        for what, sqm in all_[1:] + all_[:1]:
            y -= 6.2; last = what == 'Plot'; text(what, x0, y + 1.7, 7, weight='bold' if last else 'normal'); text(' · '.join(areas(sqm, units)), x1, y + 1.7, 7, ha='right', weight='bold' if last else 'normal')
        line(x0, y - 1.6, x1, y - 1.6)
        for q, water, _ in site['pools']:
            a, b, c, e = water.bounds; deep = sorted({*q['depth']}); long = feet if units == 'imperial' else lambda mm: f'{mm / 1000:.2f}'
            y -= 7.5; text(q['name'], x0, y, 7, weight='bold'); text(f'{long(c - a)} × {long(e - b)}, {" to ".join(map(long, deep))}{"" if units == "imperial" else " m"} deep', x1, y, 6.4, MUTED, ha='right')
        return fig

    # the areas, room by room
    cols = [('m²', x1 - 22), ('sq ft', x1)] if units == 'both' else [('m²' if units == 'metric' else 'sq ft', x1)]
    sized = cols[0][1] - 17
    extra = schedule.parts(lines)
    rows = len(lines) + (len(extra) + 1 if extra else 1)
    high = max(3.5, min(6.2, (y - foot - 13) / rows))
    shown = lines if 3.5 * rows <= y - foot - 13 else lines[:max(0, int((y - foot - 13) / 3.5) - (len(extra) + 2 if extra else 2))]
    font = min(7, high * 1.22)
    y -= 6
    text('ROOM', x0, y, 5.6, MUTED)
    text('SIZE', sized, y, 5.6, MUTED, ha='right')
    for label, x in cols: text(label.upper(), x, y, 5.6, MUTED, ha='right')
    y -= 2.4
    line(x0, y, x1, y)
    for r in shown:
        y -= high
        text(r['room'], x0, y + high * .28, font, most=sized - x0 - 30)
        text(size(r, 'imperial' if units == 'imperial' else 'metric'), sized, y + high * .28, font * .92, MUTED, ha='right')
        for (label, x), s in zip(cols, areas(r['area'], units)):
            text(s.rsplit(' ', 2 if s.endswith('sq ft') else 1)[0], x, y + high * .28, font, ha='right')
    if len(shown) < len(lines):
        y -= high
        text(f'and {len(lines) - len(shown)} more, in the room schedule', x0, y + high * .28, font * .92, MUTED)
    y -= 1.6
    line(x0, y, x1, y)
    for label, sqm in extra + [('Rooms total', sum(r['area'] for r in lines))]:
        y -= high
        last = label == 'Rooms total'
        text(label, x0, y + high * .28, font, INK if last else MUTED, weight='bold' if last else 'normal')
        for (_, x), s in zip(cols, areas(sqm, units)):
            text(s.rsplit(' ', 2 if s.endswith('sq ft') else 1)[0], x, y + high * .28, font, INK if last else MUTED, ha='right', weight='bold' if last else 'normal')
    return fig


def key(ax, k, where, accent):
    """The key plan: the whole floor of the building, small, with this home marked on it."""
    a, b, c, e = where
    xs, ds = [p[0] for p in k.floor], [p[1] for p in k.floor]
    s = min((c - a) / (max(xs) - min(xs)), (e - b) / (max(ds) - min(ds)))
    at = lambda p: (a + (p[0] - min(xs)) * s, e - (p[1] - min(ds)) * s)       # at the left, so that it lines up with the words
    ax.add_patch(Flat([at(p) for p in k.floor], closed=True, fc='#efede8', ec='#8f8c85', lw=.6, joinstyle='miter'))
    for ring in k.parts:
        ax.add_patch(Flat([at(p) for p in ring], closed=True, fc='none', ec='#b3b0a8', lw=.4, joinstyle='miter'))
    ax.add_patch(Flat([at(p) for p in k.unit], closed=True, fc=accent, ec=accent, lw=.6, joinstyle='miter'))

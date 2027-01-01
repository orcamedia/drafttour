"""The site plan: the building from above on its plot, with its roof, the garden, the pools and the fence. A 1:1 mm DXF with native dimensions, and an A3 PDF and PNG."""
import math

import ezdxf
from ezdxf.enums import TextEntityAlignment as TA
from shapely.affinity import rotate
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polylabel, unary_union

from . import cad, elevations, gardenlist, outside, schedule, sheetwords
from .model import ft_in
from .sheetwords import own, say

LAYERS = [('L-PLOT', 7, 50), ('L-GROUND', 8, 13), ('L-GROUND-FILL', 254, 0), ('L-LEVEL', 7, 35), ('L-WALL', 8, 25), ('L-WALL-FILL', 253, 0), ('L-STEPS', 8, 18), ('L-POOL', 150, 30), ('L-POOL-FILL', 151, 0), ('L-FENCE', 32, 25), ('L-PLANT', 94, 18), ('L-LIGHT', 40, 25), ('L-FURNITURE', 8, 13),
          ('A-ROOF', 7, 35), ('A-ROOF-FILL', 255, 0), ('A-ROOF-LINE', 8, 18), ('A-WALL', 8, 13), ('A-DIM', 8, 13), ('A-TEXT', 7, 18), ('S-TITLE', 7, 35), ('S-VIEWPORT', 9, 0)]
SCALES = [50, 75, 100, 125, 150, 200, 250, 300, 400, 500, 750, 1000]
FILLED = {'paving', 'decking', 'concrete'}                 # hard ground is grey, what grows or lies loose is white
SPREAD = dict(tree=.23, pine=.2, palm=.35, shrub=.5, climber=.16)       # how wide a plant is for its height, half of it


def shape(polys):
    return unary_union([Polygon(q[0], q[1:]).buffer(0) for q in polys])


def plan(m):
    """What the sheets show, as shapes in the plan's millimetres."""
    o = m.outside.data
    ground = [q for q in o['pools'] if q.get('level') is None]
    return dict(o=o, plot=Polygon(o['plot']), building=Polygon(m.floors[0].shell.exterior), pools=[(q, shape(q['water']), shape(q['edge'])) for q in ground], areas=[(q, shape(q['polys'])) for q in o['areas']],
                steps=m.outside.lists['steps'], low_walls=m.outside.lists['low_walls'],
                roof=shape([p for f in o['roof']['faces'] for p in f['polys']]) if o['roof'] else None)


def fit(plot):
    a, b, c, d = plot.bounds
    need = max((c - a) / (cad.VW - 44), (d - b) / (cad.VH - 44))      # the sizes go around the plot
    return next((s for s in SCALES if s >= need), math.ceil(need / 500) * 500)


def slope_box(q, wide, front, back):
    """A dormer or a window on a slope, as seen from above."""
    (x, d), (a, b) = q['at'], q['down']
    return [(x - b * s * wide / 2 - a * u, d + a * s * wide / 2 - b * u) for s, u in ((-1, front), (1, front), (1, back), (-1, back))]


def figures(m):
    """The numbers of the site: (what, sq m)."""
    p = plan(m); sqm = lambda g: g.area / 1e6
    hard = unary_union([g for q, g in p['areas'] if q['type'] in FILLED] + [g for q in p['steps'] for _, g in q['treads']])
    water = unary_union([g for _, g, _ in p['pools']])
    out = [('Plot', sqm(p['plot'])), ('Building over the water' if (sea := p['o'].get('sea')) else 'Building on the ground', sqm(p['building']))]
    if not hard.is_empty: out.append(('Paving and decking', sqm(hard)))
    if not water.is_empty: out.append(('Pools' if sea else 'Water', sqm(water)))
    return out + [('Open water' if sea else 'Garden', sqm(p['plot']) - sum(v for _, v in out[1:]))]


def write(m, out, stem):
    p = plan(m); o = p['o']; scale = fit(p['plot']); up = lambda q: (q[0], -q[1])
    doc = ezdxf.new('R2013', setup=['linetypes']); doc.units = ezdxf.units.MM
    doc.styles.add('PLAN', font=sheetwords.CAD.get(sheetwords.NOW.get(), 'arial.ttf'))
    for n, c, lw in LAYERS: doc.layers.add(n, color=c, lineweight=lw)
    doc.layers.get('S-VIEWPORT').dxf.plot = 0
    msp = doc.modelspace()
    ring = lambda pts, layer, close=True: msp.add_lwpolyline([up(q) for q in pts], close=close, dxfattribs={'layer': layer})
    line = lambda a, b, layer: msp.add_line(up(a), up(b), dxfattribs={'layer': layer})

    def fill(polys, layer):
        for poly in polys:
            h = msp.add_hatch(color=256, dxfattribs={'layer': layer})
            for i, r in enumerate(poly): h.paths.add_polyline_path([up(q) for q in r], is_closed=True, flags=1 if not i else 16)

    def dashes(a, b, layer, long=3, gap=1.5):              # as lines of their own, so that they look the same everywhere
        l, step = math.dist(a, b), (long + gap) * scale
        if l < 1: return
        n = max(1, round((l + gap * scale) / step)); each = (l - (n - 1) * gap * scale) / n
        if each <= 0: line(a, b, layer); return
        at = lambda t: (a[0] + (b[0] - a[0]) * t / l, a[1] + (b[1] - a[1]) * t / l)
        for i in range(n): line(at(i * (each + gap * scale)), at(i * (each + gap * scale) + each), layer)
    taken = []

    def text(s, x, d, h, clear=True):                      # h in mm on the sheet
        s = say(s); wide = sheetwords.width(s) * h * scale
        for k in (0, 1.6, -1.6, 3.2, -3.2) if clear else (0,):      # beside a word that is there already
            y = d + k * h * scale; spot = (x - wide / 2, y - h * scale * .7, x + wide / 2, y + h * scale * .7)
            if not clear or not any(spot[0] < t[2] and spot[2] > t[0] and spot[1] < t[3] and spot[3] > t[1] for t in taken): break
        taken.append(spot)
        msp.add_text(s, height=h * scale, dxfattribs={'layer': 'A-TEXT', 'style': 'PLAN'}).set_placement((x, -y), align=TA.MIDDLE_CENTER)

    def middle(g):
        g = max(getattr(g, 'geoms', [g]), key=lambda q: q.area)
        c = g.centroid if g.contains(g.centroid) else polylabel(g, 200)
        return c.x, c.y

    # the ground, from below
    for q, g in p['areas']:
        if q['type'] in FILLED: fill(q['polys'], 'L-GROUND-FILL')
        for poly in q['polys']:
            for r in poly: ring(r, 'L-GROUND')
    for q in o.get('levels', []):                          # the walls that hold raised ground
        for poly in q['polys']:
            for r in poly: ring(r, 'L-LEVEL')
    for q in p['steps']:                                   # an arrow points up the steps
        for _, g in q['treads']: ring(g.exterior.coords[:-1], 'L-STEPS')
        a, b, c, d = q['at']; x, y = outside.SIDES[q['up']]; mid = (a + c) / 2, (b + d) / 2; half = q['long'] / 2; tip = mid[0] + x * half, mid[1] + y * half
        line((mid[0] - x * half, mid[1] - y * half), tip, 'L-STEPS'); back = min(q['long'] * .35, 1.5 * scale)
        for s in (-1, 1): line(tip, (tip[0] - x * back + y * s * back * .5, tip[1] - y * back + x * s * back * .5), 'L-STEPS')
    if q := o.get('shore'):                                # where the beach begins to fall to the sea
        for r in q['polys'][0]: ring(r, 'L-LEVEL')
        (x, d), (a, b, c, e) = outside.SIDES[q['side']], shape(q['polys']).bounds; text('BEACH', (a + c) / 2, (b + e) / 2 - 1.5 * scale, 1.9); text('falls to the sea', (a + c) / 2, (b + e) / 2 + 1.5 * scale, 1.6)
        off = (-3 if q['side'] in ('left', 'down') else 7) * scale      # the sizes of the plot stand to the left and below: there it stays inside
        text('SEA', (a + c) / 2 + x * ((c - a) / 2 + off), (b + e) / 2 + d * ((e - b) / 2 + off), 1.9)
    for q in o.get('low_walls', []):
        fill(q['polys'], 'L-WALL-FILL')
        for poly in q['polys']:
            for r in poly: ring(r, 'L-WALL')
    if o['fence']:
        half = o['fence']['thick'] / 2
        for path in o['fence']['paths']:
            band = LineString(path).buffer(half, cap_style='flat', join_style='mitre')
            for g in getattr(band, 'geoms', [band]):
                for r in (g.exterior, *g.interiors): ring(r.coords[:-1], 'L-FENCE')
    for g in (o['fence'] or {}).get('gates', []):
        for r in g['posts'] + g['leaves']: ring(r, 'L-FENCE')
    for q, water, edge in p['pools']:
        fill(q['water'], 'L-POOL-FILL')
        for poly in q['water'] + q['edge'] + [k for part in q.get('over', ()) for k in part]: ring(poly[0], 'L-POOL')
        for t in q.get('treads', ()):                       # the edges of the steps, without the side of the pool
            for poly in t['polys']:
                for r in poly:
                    rest = LineString(r + r[:1]).difference(water.boundary.buffer(3))
                    for g in getattr(rest, 'geoms', [rest]):
                        for a, b in zip(g.coords, g.coords[1:]): line(a, b, 'L-STEPS')
        if k := q.get('ladder'):
            (x, d), (u, v) = k['at'], k['way']
            for s in (-250, 250): line((x + v * s - u * 250, d + u * s - v * 250), (x + v * s + u * 350, d + u * s + v * 350), 'L-STEPS')
            for t in (0, 120): line((x + v * 250 - u * t, d + u * 250 - v * t), (x - v * 250 - u * t, d - u * 250 - v * t), 'L-STEPS')
    for i in m.floors[0].items:                            # furniture that stands in the garden
        if p['building'].contains(Point(i.x, i.d)) or i.type == 'wall_light': continue
        if i.type == 'plant' and max(i.w, i.l) < 2 * min(i.w, i.l):      # a tree or a bush is round, a hedge is not
            ring([rotate(Point(i.x + (i.at[2] - i.at[0]) / 2 * math.cos(k * math.pi / 24), i.d + (i.at[3] - i.at[1]) / 2 * math.sin(k * math.pi / 24)), i.angle, (i.x, i.d)).coords[0] for k in range(48)], 'L-PLANT'); continue
        ring(i.area.exterior.coords[:-1], 'L-FURNITURE')
    ring(o['plot'], 'L-PLOT')

    # the building: its roof from above, and under it the outline of the ground floor
    roof = o['roof']
    if p['roof'] is not None:
        fill([k for f in roof['faces'] for k in f['polys']], 'A-ROOF-FILL')
        for f in roof['faces']:
            for poly in f['polys']:
                for r in poly: ring(r, 'A-ROOF-LINE')
        for g in getattr(p['roof'].buffer(1, join_style='mitre'), 'geoms', [p['roof'].buffer(1, join_style='mitre')]):
            for r in (g.exterior, *g.interiors): ring(r.coords[:-1], 'A-ROOF')
        for q in roof.get('dormers', []):
            back = q['height'] / q['tan']; ring(slope_box(q, q['width'], 0, back), 'A-ROOF-LINE')
            if q['rise']:
                (x, d), (a, b), far = q['at'], q['down'], (q['height'] + q['rise']) / q['tan']; line((x, d), (x - a * far, d - b * far), 'A-ROOF-LINE')
                for s in (-1, 1): line((x - b * s * q['width'] / 2 - a * back, d + a * s * q['width'] / 2 - b * back), (x - a * far, d - b * far), 'A-ROOF-LINE')
        for q in roof.get('windows', []):
            l = q['length'] / 2 / math.hypot(1, q['tan']); r = slope_box(q, q['width'], -l, l); ring(r, 'A-ROOF'); line(r[0], r[2], 'A-ROOF-LINE')
        lying = unary_union([Polygon(slope_box(q, q['width'], -500, 500 + (q['height'] + q['rise']) / q['tan'] if 'height' in q else 700)) for q in roof.get('dormers', []) + roof.get('windows', [])])
        for f in roof['faces']:                            # which way the water runs
            x, d = f['plane'][1:]; tan = math.hypot(x, d); g = shape(f['polys'])
            if tan < .02 or g.area < 4e6: continue
            a, b = -x / tan, -d / tan; c = middle(g); l = 3.5 * scale; tip = None
            for k in (0, 5, -5, 10, -10, 16, -16):         # beside a dormer or a window
                at = c[0] - b * k * scale, c[1] + a * k * scale; way = LineString([(at[0] - a * l, at[1] - b * l), (at[0] + a * l, at[1] + b * l)])
                if g.contains(way) and not way.buffer(scale).intersects(lying): c = at; tip = 1; break
            if not tip: continue
            tip = c[0] + a * l, c[1] + b * l
            line((c[0] - a * l, c[1] - b * l), tip, 'A-ROOF-LINE')
            for s in (-1, 1): line(tip, (tip[0] - a * 1.4 * scale - b * s * .8 * scale, tip[1] - b * 1.4 * scale + a * s * .8 * scale), 'A-ROOF-LINE')
    edge = list(p['building'].exterior.coords)
    for a, b in zip(edge, edge[1:]): dashes(a, b, 'A-ROOF-LINE') if p['roof'] is not None else line(a, b, 'A-ROOF')
    for q in o['plants']:
        r = q['h'] * SPREAD[q['type']]; msp.add_circle((q['x'], -q['d']), r, dxfattribs={'layer': 'L-PLANT'})
        for k in range(3 if q['type'] != 'palm' else 6):
            t = math.pi * k / (3 if q['type'] != 'palm' else 6); reach = r if q['type'] in ('palm', 'pine') else r * .18
            line((q['x'] - math.cos(t) * reach, q['d'] - math.sin(t) * reach), (q['x'] + math.cos(t) * reach, q['d'] + math.sin(t) * reach), 'L-PLANT')
    for q in o.get('posts', []): msp.add_circle((q['x'], -q['d']), q['w'] / 2, dxfattribs={'layer': 'L-WALL'})
    for q in o['lights']:                                  # a lamp: a circle with a cross, and rays where it shines up
        r = 1.1 * scale; msp.add_circle((q['x'], -q['d']), r, dxfattribs={'layer': 'L-LIGHT'})
        for t in (math.pi / 4, -math.pi / 4):
            far = r * (1.6 if q['type'] == 'spot' else 1)
            line((q['x'] - math.cos(t) * far, q['d'] - math.sin(t) * far), (q['x'] + math.cos(t) * far, q['d'] + math.sin(t) * far), 'L-LIGHT')

    # the words
    for q, water, _ in p['pools']:
        x, d = middle(water); a, b, c, e = water.bounds; deep = sorted({*q['depth']})
        text(q['name'].upper(), x, d - 1.6 * scale, 2.2); text(f'{(c - a) / 1000:.1f} × {(e - b) / 1000:.1f} m, {" to ".join(f"{v / 1000:.2f}" for v in deep)} m deep', x, d + 1.6 * scale, 1.6)
    for q, g in p['areas']:
        if g.area > (14 * scale) * (5 * scale):
            x, d = middle(g); text((q.get('name') or outside.GROUNDS[q['type']][0]).upper(), x, d, 1.9)
            if q.get('level'): text(f'{q["level"]:+g}', x, d + 2.8 * scale, 1.6)      # over the lowest ground
    if o.get('sea') and o['ground']['polys']: text('WATER', *middle(shape(o['ground']['polys'])), 1.9)
    text(own(m.name.upper()), *middle(p['building']), 2.8, False)
    for (what, i), mark in gardenlist.marks(m).items():    # beside each plant and light, as in the garden schedule
        q = o[what][i]; r = q['h'] * SPREAD[q['type']] if what == 'plants' else 1.5 * scale
        text(mark, q['x'] + r + (.8 + .75 * len(mark)) * scale, q['d'], 1.6)

    # the size of the plot, and how far the building stands from its edges
    ds = doc.dimstyles.new('SITE')
    for key, v in dict(dimtxsty='PLAN', dimtxt=2.2 * scale, dimlfac=1, dimscale=1, dimdec=0, dimzin=8, dimtad=1, dimgap=.6 * scale, dimtsz=.9 * scale, dimasz=.9 * scale, dimexo=1.2 * scale, dimexe=1.2 * scale, dimdle=0,
                       dimclrd=8, dimclre=8, dimclrt=7, dimtih=0, dimtoh=0, dimtix=1, dimtofl=1).items(): ds.dxf.set(key, v)
    (a, b, c, d), (e, f, g, h) = p['plot'].bounds, p['building'].bounds

    def size(p1, p2, base, turn):
        if math.dist(p1, p2) < 50: return
        q = msp.add_linear_dim(base=up(base), p1=up(p1), p2=up(p2), angle=turn, dimstyle='SITE', dxfattribs={'layer': 'A-DIM'}); q.render()
    for v, w in ((a, e), (e, g), (g, c)): size((v, d), (w, d), (v, d + 8 * scale), 0)
    size((a, d), (c, d), (a, d + 15 * scale), 0)
    for v, w in ((b, f), (f, h), (h, d)): size((a, v), (a, w), (a - 8 * scale, v), 90)
    size((a, b), (a, d), (a - 15 * scale, b), 90)

    north = m.floors[0].north
    if north is not None:                                  # points to north, in the corner of the sheet
        x, y, r, t = c - 2 * scale, b - 9 * scale, 5 * scale, math.radians(north); u, v = math.sin(t), -math.cos(t)
        msp.add_circle(up((x, y)), r, dxfattribs={'layer': 'A-TEXT'}); tip, tail = (x + u * r, y + v * r), (x - u * r * .7, y - v * r * .7)
        ring([tip, (tail[0] - v * r * .4, tail[1] + u * r * .4), (x - u * r * .3, y - v * r * .3), (tail[0] + v * r * .4, tail[1] - u * r * .4)], 'A-TEXT'); text('N', x + u * r * 1.5, y + v * r * 1.5, 2.6, False)

    def rows(say):
        X = elevations.SIDE; say('AREAS', X, 218, 2.5, 8); y = 210
        for what, sqm in figures(m):
            say(what, X, y, 2.7, most=44); say(f'{sqm:,.1f} m²', X + 46, y, 2.7, most=17); say(f'{sqm * 10.7639:,.0f} sq ft', X + 65, y, 2.2, 150, most=18); y -= 5.4
        say('HEIGHTS, FROM THE DECK' if o.get('sea') else 'HEIGHTS, FROM THE GROUND', X, y - 5, 2.5, 8); y -= 13; high = [('Floor of the ground floor', o['drop'])]; sea = o.get('sea')
        if sea: high.append(('Water', -sea['below'])); high.append(('Bottom of the water', -sea['below'] - sea['depth']))
        if q := o.get('shore'): high.append(('Sea', -q['below']))
        if roof: high.append(('Highest point of the roof', roof['top'] + o['drop']))
        for h in sorted({q['level'] for q in o.get('levels', [])}): high.append((f'Deck, {h:+g} on the plan' if sea else f'Raised ground, +{h:g} on the plan' if h > 0 else f'Sunken ground, {h:g} on the plan', h))
        if o['fence']:
            for h in sorted({o['fence']['height'], *o['fence'].get('highs', [])}, reverse=True): high.append(('Fence', h))
        for what, mm in high: say(what, X, y, 2.7, most=44); say(f'{mm:.0f}', X + 46, y, 2.7, most=17); say(ft_in(mm), X + 65, y, 2.2, 150, most=18); y -= 5.4
    a, b, c, d = a - 16 * scale, b - (15 if north is not None else 0) * scale, c, d + 16 * scale
    at = (a + c) / 2, -(b + d) / 2
    said = ['Sizes in mm, taken square to the sheet.', 'Dashed: the outline of the ground floor.', 'Arrows point down the slope of the roof.', *(['P and L: see the garden schedule.'] if o['plants'] or o['lights'] else []), *(['Arrows on steps point up.'] if p['steps'] else []), 'Not a survey: check the edge of the plot.']
    name = elevations.sheet(doc, m, 0, 1, scale, at, 'Site plan', rows, said)
    doc.layouts.delete('Layout1')
    doc.set_modelspace_vport(height=cad.VH * scale, center=at)
    dxf = out / f'{stem}.dxf'; doc.saveas(dxf)
    done = ezdxf.readfile(dxf)                             # draw what was saved, not what is in memory
    if errors := done.audit().errors: raise RuntimeError(f'The DXF has errors: {errors[:3]}')
    schedule.book((cad.picture(done, n, m) for n in [name]), out, stem)
    return scale

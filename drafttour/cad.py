"""Draw the plan as a 1:1 mm DXF with native dimensions, plus an A3 PDF and PNG."""
import hashlib
import math
import ezdxf
import matplotlib
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from ezdxf.addons.drawing import Frontend, RenderContext
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
from ezdxf.addons.drawing.config import BackgroundPolicy, Configuration
from ezdxf.enums import TextEntityAlignment as TA
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union
from . import brand, cabinets, curtains, floorlevels, levels, lifts, openinglist, openings, railings, roomnames, sheetwords, shopfront, showers, stairs, switches, symbols, tubs, wall_finishes
from .model import EXPOSED, LED, SERVICES, ft_in, polys
from .models import LIBRARY
from .sheetwords import own, say

SCALES = [10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500]
LAYERS = [('A-WALL', 7, 35), ('A-WALL-FILL', 8, 0), ('A-COLUMN', 134, 30), ('A-COLUMN-GRID', 1, 9), ('A-DOOR', 32, 25),
          ('A-DOOR-SWING', 1, 13), ('A-WINDOW', 150, 18), ('A-SASH', 150, 9), ('A-OVERHEAD', 8, 13), ('A-SKYLIGHT', 150, 13), ('A-CURTAIN', 9, 13), ('A-EXT-FEATURE', 42, 18), ('A-PARTITION', 7, 18), ('A-RAILING', 7, 18), ('A-FIXTURE', 1, 18),
          ('A-JOINERY', 8, 18), ('A-WALL-FINISH', 30, 30), ('A-WALL-NICHE', 7, 13), ('A-OPENING-MARK', 7, 13), ('A-STAIR', 8, 18), ('A-FURNITURE', 8, 18), ('A-WORKSTATION', 94, 20), ('A-CONTEXT', 9, 13), ('A-TEXT', 7, 18),
          ('A-DIM', 8, 13), ('S-TITLE', 7, 35), ('S-VIEWPORT', 9, 0)]
VW, VH = 302, 277                                        # drawing area on the A3 sheet, mm


def named(opts, key):
    """The units of a kitchen as a part of the block's name, such as _units-sink_unit-600. A number is a gap."""
    return f'_{key}-' + '-'.join(map(cabinets.label, opts[key])) if key in opts and all(u[0] in LIBRARY or u[0] in cabinets.BOARDS for u in opts[key] if u[0]) else ''


def fit(m):
    x0, d0, x1, d1 = m.extent
    marks = 22 if getattr(m, 'sections', None) else 0      # beside the sizes, in mm on the sheet
    need = max((x1 - x0 + 500) / (VW - marks), (d1 - d0 + 500) / (VH - marks))
    return next((s for s in SCALES if s >= need), math.ceil(need))


def beyond(m, scale):
    """The furniture in the garden that is left to the site plan: what does not fit on the sheet of the floor plan, with all that stands around it."""
    if not getattr(m, 'outside', None): return []
    x0, d0, x1, d1 = m.extent
    x, d, w, h = (x0 + x1) / 2, (d0 + d1) / 2, VW * scale / 2, VH * scale / 2
    page = box(x - w, d - h, x + w, d + h)
    out = [i for i in m.items if not m.shell.intersects(i.area)]
    groups = unary_union([i.area.buffer(400) for i in out])
    gone = [g for g in getattr(groups, 'geoms', [groups]) if not page.contains(g.buffer(-390))]
    return [i for i in out if any(g.intersects(i.area) for g in gone)]


def draw(m, out, stem, scale=None):
    H, pose = m.depth, None                                # pose: set while drawing something on an angled wall

    def P(x, d):
        if pose: x, d = pose.out(x, d)
        return x, H - d
    x0, d0, x1, d1 = m.extent
    scale = scale or m.scale or fit(m)
    K = scale / 75                                        # annotation sizes follow the sheet scale
    doc = ezdxf.new('R2013', setup=['linetypes'])
    doc.units = ezdxf.units.MM
    doc.styles.add('PLAN', font=sheetwords.CAD.get(sheetwords.NOW.get(), 'arial.ttf'))
    for n, c, lw in LAYERS:
        doc.layers.add(n, color=c, lineweight=lw)
    doc.layers.get('S-VIEWPORT').dxf.plot = 0
    msp = doc.modelspace()

    def line(a, b, c, e, layer):
        msp.add_line(P(a, b), P(c, e), dxfattribs={'layer': layer})

    def dashes(a, b, c, e, layer):
        n = max(1, round((math.hypot(c - a, e - b) + 60) / 160)); at = lambda t: (a + (c - a) * t, b + (e - b) * t)
        for i in range(n): line(*at(i / (n - .375)), *at(min(1, (i + .625) / (n - .375))), layer)

    def ring(pts, layer, close=True):
        msp.add_lwpolyline([P(*p) for p in pts], close=close, dxfattribs={'layer': layer})

    def rect(a, b, c, e, layer):
        ring([(a, b), (c, b), (c, e), (a, e)], layer)

    def solid(rings, layer):
        h = msp.add_hatch(color=256, dxfattribs={'layer': layer})
        for i, r in enumerate(rings):
            h.paths.add_polyline_path([P(*p) for p in r], is_closed=True, flags=1 if i == 0 else 16)

    for q in getattr(m, 'pools', []):                      # that stand on this floor. Those in the garden are on the site plan
        for g in (q.rim, q.shape): ring(g.exterior.coords[:-1], 'A-FIXTURE')
    for rings in polys(m.wall_shape):
        solid(rings, 'A-WALL-FILL')
        for r in rings:
            ring(r, 'A-WALL')
    for w in m.windows:
        pose = w.pose
        a, b, c, e = w.at
        rect(a, b, c, e, 'A-WINDOW')
        if w.hatch: continue                               # only an opening: the wall below it, without glass
        u0, u1, s0, s1 = (b, e, a, c) if w.v else (a, c, b, e)
        along = lambda s, p, q: line(s, p, s, q, 'A-WINDOW') if w.v else line(p, s, q, s, 'A-WINDOW')
        cross = lambda u: line(s0, u, s1, u, 'A-WINDOW') if w.v else line(u, s0, u, s1, 'A-WINDOW')
        if w.design:
            glass, moves = openings.lines(w)
            for l in glass: ring(l, 'A-WINDOW', False)
            for l in moves: ring(l, 'A-SASH', False)
        elif w.glazed:
            for f in (1 / 3, 2 / 3):
                along(s0 + (s1 - s0) * f, u0, u1)
            for u in w.joints:
                cross(u)
        else:
            along((s0 + s1) / 2, u0 + 50, u1 - 50)
            for u in (u0 + 50, u1 - 50, *(j + k for j in w.joints for k in (-25, 25))):
                cross(u)
    pose = None
    for q, turned in m.curtains:
        for l in curtains.lines(q, turned): ring(l, 'A-CURTAIN', False)
    for q in m.ceiling_holes:                              # above the plan, so dashed
        for g in [q.hole, *(b.intersection(q.hole) for b in q.bars)]:
            for r in polys(g):
                for p in r:
                    for i, (a, b) in enumerate(zip(p, p[1:] + p[:1])):
                        if math.dist(a, b) > 240: dashes(*a, *b, 'A-SKYLIGHT')
                        elif i % 2 == 0: line(*a, *b, 'A-SKYLIGHT')      # a curve: every other piece of it
    for h in m.hoods:
        a, b, c, e = h.at
        rect(a, b, c, e, 'A-EXT-FEATURE')
        rect(a + 50, b + 50, c - 50, e - 50, 'A-EXT-FEATURE')
    for c in m.canopies:                                   # above the plan, so dashed
        l, t, r, b = c.at
        for q in ((l, t, r, t), (r, t, r, b), (r, b, l, b), (l, b, l, t)): dashes(*q, 'A-EXT-FEATURE')
    for q in m.niches:                                     # dashed in the wall, which stays whole
        l, t, r, b = q.at
        for k in ((l, t, r, t), (r, t, r, b), (r, b, l, b), (l, b, l, t)): dashes(*k, 'A-WALL-NICHE')
    for s in m.signs: rect(*shopfront.outline(s), 'A-EXT-FEATURE')
    for pts in m.cladding:
        solid([pts], 'A-EXT-FEATURE')
        ring(pts, 'A-EXT-FEATURE')
    for x, d, w, l in m.columns:
        q = (x - w / 2, d - l / 2, x + w / 2, d + l / 2)
        solid([[(q[0], q[1]), (q[2], q[1]), (q[2], q[3]), (q[0], q[3])]], 'A-COLUMN')
        rect(*q, 'A-COLUMN')
        line(x - w * .325, d, x + w * .325, d, 'A-COLUMN-GRID')
        line(x, d - l * .325, x, d + l * .325, 'A-COLUMN-GRID')
    for o in m.doors:
        pose = o.pose
        a, b, c, e = o.at
        f = o.frame
        if o.passage:                                      # the wall goes on above it: its two faces, dashed
            for q in ([(a, b, a, e), (c, b, c, e)] if o.v else [(a, b, c, b), (a, e, c, e)]): dashes(*q, 'A-OVERHEAD')
            continue
        for q in ([(a, b - f, c, b), (a, e, c, e + f)] if o.v else [(a - f, b, a, e), (c, b, c + f, e)]):
            rect(*q, 'A-DOOR')
        if o.double:
            for q in ([(a, b, a, e), (c, b, c, e)] if o.v else [(a, b, c, b), (a, e, c, e)]):
                line(*q, 'A-DOOR')
        for q in o.arrow:
            line(*q, 'A-DOOR-SWING')
        if o.fold:                                         # half open, so that the stacking end and the side show
            for k in o.leaves:
                if k['pair']: continue
                (x, d), (ox, od), (sx, sd), w = k['h'], k['open'], k['shut'], k['w']
                turn = (x + sx * w * .5 + ox * w * .866, d + sd * w * .5 + od * w * .866)
                for (px, pd), (qx, qd) in (((x, d), turn), (turn, (x + sx * w, d + sd * w))):
                    u, t = (qx - px) / w * 18, (qd - pd) / w * 18                  # a leaf 36 mm thick
                    q = [(px - t, pd + u), (qx - t, qd + u), (qx + t, qd - u), (px + t, pd - u)]
                    for a, b in zip(q, q[1:] + q[:1]):
                        line(*a, *b, 'A-DOOR')
            continue
        for k in o.leaves:
            (x, d), (ox, od), (sx, sd), w = k['h'], k['open'], k['shut'], k['w']
            p, q = (x + ox * w + sx * 40, d + od * w + sd * 40), (x, d)
            rect(min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1]), 'A-DOOR')
            if o.slide: continue
            lean = pose.angle if pose else 0
            s, t = (math.degrees(math.atan2(-od, ox)) - lean) % 360, (math.degrees(math.atan2(-sd, sx)) - lean) % 360
            msp.add_arc(P(x, d), w, *((s, t) if (t - s) % 360 < 180 else (t, s)), dxfattribs={'layer': 'A-DOOR-SWING'})
    for p in m.partitions:
        pose = p.pose
        a, b, c, e = p.line
        for u, v in p.shown:
            for s in ((-p.thickness / 2, p.thickness / 2) if p.thickness else (0,)):
                line(*((a + s, u, a + s, v) if p.v else (u, b + s, v, b + s)), 'A-PARTITION')
    pose = None
    for r in m.railings:                                   # two lines, as wide as it is. Glass on a low wall is the line down the middle
        for rings in polys(railings.footprint(r.path, r.type)):
            for q in rings: ring(q, 'A-RAILING')
        if r.type == 'parapet_glass': ring(r.path, 'A-RAILING', close=False)
    for st in m.stairs + m.below:
        for q in stairs.symbol(st):
            line(*q, 'A-STAIR')
    for q in floorlevels.symbol(m) if m.uneven else (): line(*q, 'A-STAIR')
    for l in m.lifts:
        for q in lifts.symbol(l): line(*q, 'A-STAIR')
    for v in m.voids:
        for q in v['rails']:
            line(*q, 'A-PARTITION')
        if v.get('open'):                                  # the room below reaches up through here
            r = v['ring']
            for p, q in zip(r, r[1:] + r[:1]): line(*p, *q, 'A-STAIR')
            if len(r) == 4: line(*r[0], *r[2], 'A-STAIR'); line(*r[1], *r[3], 'A-STAIR')
    looks = {}                                             # the symbol of each block
    away = {id(i) for i in beyond(m, scale)}
    for i in m.items:
        if i.added or id(i) in away:
            continue
        name = f'{i.type}_{i.w:g}x{i.l:g}' + (f'_{i.opts["seats"]}' if 'seats' in i.opts else '') + ('_ends' if i.opts.get('ends') else '') + (f'_m_{i.model}' + ('_flipped' if i.opts.get('flipped') else '') if i.model in LIBRARY else named(i.opts, 'units')) + named(i.opts, 'above')     # dxf.py reads these names back
        if i.type == 'shower' and not i.model: name += showers.mark(i.opts)
        if i.type in ('tub', 'basin') and not i.model: name += tubs.mark(i.opts)
        note = cabinets.note(i.opts) if cabinets.joined(i.opts) else ''
        if note: name = f'{i.type}_{i.w:g}x{i.l:g}_J{hashlib.sha256(note.encode()).hexdigest()[:8]}'
        name = name.upper().replace('.', '_')
        layer, outline, detail = symbols.drawn(i)
        if not outline: continue
        look, plain, n = repr((layer, outline, detail, note)), name, 1
        while looks.get(name, look) != look:               # the same size, but another symbol, such as drawers on the other side. dxf.py reads a name up to the $
            n += 1
            name = f'{plain}${n}'
        looks[name] = look
        if name not in doc.blocks:
            blk = doc.blocks.new(name)
            if note: blk.block.dxf.description = note        # dxf.py reads it back
            for s in outline + detail:
                if s[0] == 'c':
                    blk.add_circle(s[1:3], s[3], dxfattribs={'layer': layer})
                else:
                    blk.add_lwpolyline(s[1], format='xyb', close=s[2], dxfattribs={'layer': layer})
        msp.add_blockref(name, P(i.x, i.d), dxfattribs={'layer': layer, 'rotation': i.turn * 90 - i.angle})
    # Separate overlays keep the architectural sheet unchanged. Turn them on in CAD.
    for obj in m.services + (m.fittings if m.explicit_lights else []):
        kind = obj['type']
        _, group, _, code = SERVICES.get(kind) or ((*EXPOSED[kind][:2], '', EXPOSED[kind][2]) if kind in EXPOSED else ('', 'Mechanical' if kind == 'aircon' else 'Lighting', '', LED['name'].upper() if kind == 'led_ceiling' else kind.upper()))
        layer = {'Electrical': 'E-POWER', 'Lighting': 'E-LIGHT', 'Plumbing': 'P-PIPE', 'Mechanical': 'M-HVAC', 'Structure': 'S-BEAM'}[group]
        if layer not in doc.layers:
            doc.layers.add(layer, color={'E-POWER': 30, 'E-LIGHT': 6, 'P-PIPE': 5, 'M-HVAC': 3, 'S-BEAM': 8}[layer], lineweight=25).off()
        coords = obj.get('line') or obj['at']
        if kind in EXPOSED:                                # at its real width
            half, down = obj['width'] / 2, coords[0] == coords[2]
            rect(coords[0] - half * down, coords[1] - half * (not down), coords[2] + half * down, coords[3] + half * (not down), layer)
            x, y = [(a + b) / 2 for a, b in zip(coords, coords[2:])]
        elif len(coords) == 4:
            (rect if obj['type'] in ('panel', 'led_ceiling') else line)(*coords, layer)
            if obj.get('form') == 'border': k = obj['width']; rect(coords[0] + k, coords[1] + k, coords[2] - k, coords[3] - k, layer)      # its edge with the strip
            x, y = [(a + b) / 2 for a, b in zip(coords, coords[2:])]
        else:
            x, y = coords
            msp.add_circle(P(x, y), 70, dxfattribs={'layer': layer})
        caption = (code + ' ' + obj.get('label', '')).strip()
        msp.add_text(caption, height=85, dxfattribs={'layer': layer, 'style': 'PLAN'}).set_placement(P(x + 90, y - 80))
    links = switches.routes(m)                             # from each switch to the lights it works
    if links or any(q['name'] for q in m.lamps) or switches.names_of(m):
        doc.layers.add('E-SWITCH', color=30, lineweight=18).off()
        for _, legs in links:
            for a, b in legs:
                p = switches.curve(a, b)
                for i in range(0, len(p) - 1, 2): line(*p[i], *p[i + 1], 'E-SWITCH')
        for (x, y), words in [((q['at'][0] + 80, q['at'][1] + 170), q['name']) for q in m.lamps if q['name']] + [((o['at'][0] + 190, o['at'][1] - 80), ' '.join(o['lights'])) for o in m.services if 'lights' in o]:
            msp.add_text(words, height=110, dxfattribs={'layer': 'E-SWITCH', 'style': 'PLAN'}).set_placement(P(x, y))     # a switch: after its S
    for q in m.context.lines:
        line(*q, 'A-CONTEXT')
    for q in m.context.rects:
        rect(*q, 'A-CONTEXT')
    for x, d, r, s, t in m.context.arcs:
        msp.add_arc(P(x, d), r, s, t, dxfattribs={'layer': 'A-CONTEXT'})

    def text(s, x, d, h):
        msp.add_text(say(s), height=h, dxfattribs={'layer': 'A-TEXT', 'style': 'PLAN'}).set_placement(P(x, d), align=TA.MIDDLE_CENTER)
    marks = []
    for mark, kind, x, d, r in openinglist.spots(m, K):    # as in the door and window schedule
        ring(openinglist.shape(kind, x, d, r), 'A-OPENING-MARK')
        msp.add_text(mark, height=130 * K, dxfattribs={'layer': 'A-OPENING-MARK', 'style': 'PLAN'}).set_placement(P(x, d), align=TA.MIDDLE_CENTER)
        marks.append((x, d))
    for q in m.niches:                                     # its number in front of it, for the schedule of wall finishes
        l, t, r, b = q.at; u, v = wall_finishes.FACES[q.face]; x, d = (l + r) / 2 + u * ((r - l) / 2 + 150 * K), (t + b) / 2 + v * ((b - t) / 2 + 150 * K)
        msp.add_text(f'N{q.n}', height=70 * K, dxfattribs={'layer': 'A-WALL-NICHE', 'style': 'PLAN', 'rotation': 90 if q.v else 0}).set_placement(P(x, d), align=TA.MIDDLE_CENTER)
        marks.append((x, d))
    for f in m.wall_finishes:                              # a line just inside the face of the wall, and the mark that the schedule of wall finishes lists
        drawn = wall_finishes.on_plan(f, m.door_height)
        for a, b, c, e in drawn:
            line(a, b, c, e, 'A-WALL-FINISH')
        if drawn:
            a, b, c, e = max(drawn, key=lambda q: math.hypot(q[2] - q[0], q[3] - q[1]))
            long = math.hypot(c - a, e - b); tx, td = (c - a) / long, (e - b) / long
            x, d = (a + c) / 2 - td * 110 * K, (b + e) / 2 + tx * 110 * K     # into the room: a run has it on its right
            while any(math.hypot(x - p, d - q) < 300 * K for p, q in marks):  # beside the mark of another finish on the same wall
                x, d = x + tx * 330 * K, d + td * 330 * K
            marks.append((x, d))
            turn = math.degrees(math.atan2(-td, tx)); turn += 180 if turn <= -90 else -180 if turn > 90 else 0     # the mark reads along the wall
            msp.add_text(f'WF{f.n}', height=70 * K, dxfattribs={'layer': 'A-WALL-FINISH', 'style': 'PLAN', 'rotation': turn}).set_placement(P(x, d), align=TA.MIDDLE_CENTER)
    for r, at in zip(m.rooms, roomnames.places(m, K)):
        if r.label:
            text(r.label, *at, r.name_height * K)
    for t in m.labels:
        h = t.height * K
        text(own(t.text), *t.at, h)
        if not t.to: continue
        # an arrow from the edge of the text to what the note is about; none while that point lies under the text
        (x, d), (u, v) = t.at, t.to
        dx, dd, wide, tall = u - x, v - d, max(h, len(t.text) * h * .8) / 2 + h * .3, h * 1.1
        if abs(dx) <= wide and abs(dd) <= tall: continue
        k = min(wide / abs(dx) if dx else math.inf, tall / abs(dd) if dd else math.inf)
        a, b = x + dx * k, d + dd * k
        reach = math.hypot(u - a, v - b) or 1
        ax, ad, head = (u - a) / reach, (v - b) / reach, min(h * .8, reach)
        bx, bd, sx, sd = u - ax * head, v - ad * head, -ad * head * .33, ax * head * .33
        line(a, b, bx, bd, 'A-TEXT')
        solid([[(u, v), (bx + sx, bd + sd), (bx - sx, bd - sd)]], 'A-TEXT')
    for q in getattr(m, 'pools', []): text('POOL', q.shape.centroid.x, q.shape.centroid.y, 150 * K)
    for x, d, s in floorlevels.marks(m): text(s, x, d, 130 * K)
    for q in m.flights:                                    # the way up, at the first step
        a, b, c, d = q['at']; x, y = levels.WAYS[q['up']]; n = q['long'] / len(q['treads']) / 2; text('UP', (a + c) / 2 - x * ((c - a) / 2 - n), (b + d) / 2 - y * ((d - b) / 2 - n), 90 * K)
    for l in m.lifts: text('LIFT', l.inside[0], (l.inner[1] + l.inside[1]) / 2, min(130 * K, (l.inner[2] - l.inner[0]) / 8))
    for r in m.over:
        p = r.hole.representative_point() if not r.hole.contains(r.hole.centroid) else r.hole.centroid
        text('OPEN TO BELOW', p.x, p.y - 350 * K, 150 * K)
    for group, word, i in ((m.stairs, 'UP', 0), (m.below, 'DOWN', -1)):
        for st in group:
            (x, d, _), (p, q, _) = (st.line[0], st.line[1]) if i == 0 else (st.line[-1], st.line[-2])
            k = 180 * K / max(1, math.hypot(p - x, q - d))
            text(word, x - (p - x) * k, d - (q - d) * k + (200 * K if st.spiral and i else 0), 130 * K)

    th = 200 * K
    ds = doc.dimstyles.new('MM_FTIN')
    for key, v in dict(dimtxsty='PLAN', dimtxt=th, dimlfac=1, dimscale=1, dimdec=0, dimrnd=0, dimzin=8, dimtad=1, dimgap=60 * K,
                       dimtsz=90 * K, dimasz=90 * K, dimexo=120 * K, dimexe=120 * K, dimdle=0, dimclrd=8, dimclre=8, dimclrt=7,
                       dimtih=0, dimtoh=0, dimtix=1, dimtofl=1).items():
        ds.dxf.set(key, v)
    for q in (q for q in m.dims if not q.tour_only):
        if q.free:                                         # between two points at any angle
            p1, p2 = P(*q.ends[0]), P(*q.ends[1])
            o = msp.add_aligned_dim(p1=p1, p2=p2, distance=-q.offset, dimstyle='MM_FTIN', dxfattribs={'layer': 'A-DIM'})
            lean = math.degrees(math.atan2(p2[1] - p1[1], p2[0] - p1[0]))
            lean = lean - 180 if lean > 90.01 else lean + 180 if lean <= -90.01 else lean
            (ax0, ay0), (bx0, by0) = P(*q.free[0]), P(*q.free[1])
            u, c = (-math.sin(math.radians(lean)), math.cos(math.radians(lean))), ((ax0 + bx0) / 2, (ay0 + by0) / 2)
            spots = lambda off: [(c[0] + s * off * u[0], c[1] + s * off * u[1]) for s in (1, -1)]
        else:
            o = None
        if not o: p1, p2 = ((q.ext[0], q.a), (q.ext[1], q.b)) if q.v else ((q.a, q.ext[0]), (q.b, q.ext[1]))
        o = o or msp.add_linear_dim(base=P(q.line, q.a) if q.v else P(q.a, q.line), p1=P(*p1), p2=P(*p2), angle=90 if q.v else 0,
                               dimstyle='MM_FTIN', dxfattribs={'layer': 'A-DIM'})
        o.render()
        e = o.dimension
        mm = e.get_measurement()
        assert abs(mm - q.mm) < (1.01 if q.free else .02), (mm, q.mm)
        if q.free: mm = q.mm
        star = q.suffix.replace('\\', '')
        e.dxf.text = f'<>{star}\\X{ft_in(mm)}'                  # mm above the line, feet and inches below
        blk = e.get_geometry_block()
        for t in [t for t in blk if t.dxftype() in ('TEXT', 'MTEXT')]:
            blk.delete_entity(t)
        off = th / 2 + 70 * K
        mid = 0 if q.free else (q.a + q.b) / 2
        up, dn = spots(off) if q.free else ((P(q.line - off, mid), P(q.line + off, mid)) if q.v else (P(mid, q.line - off), P(mid, q.line + off)))
        for s, pos, col in ((f'{mm:.0f}{star}', up, 7), (ft_in(mm), dn, 150)):
            blk.add_mtext(s, dxfattribs={'style': 'PLAN', 'char_height': th, 'insert': pos, 'attachment_point': 5,
                                         'rotation': lean if q.free else 90 if q.v else 0, 'color': col, 'layer': 'A-DIM'})

    if getattr(m, 'sections', None):                       # where each section is cut, and which way it looks
        from . import sections                             # it needs this module
        doc.layers.add('A-SECTION-MARK', color=7, lineweight=50); mm = scale
        for q in m.sections:
            around = [min(9.5 * mm, max(0, (w * scale - (b - a)) / 2 - mm)) for w, a, b in ((VW, x0, x1), (VH, d0, d1))]      # past the sizes, where the sheet has room
            seen = LineString([q.at[:2], q.at[2:]]); u = [(b - a) / seen.length for a, b in zip(q.at[:2], q.at[2:])]; far = 2 * (x1 - x0 + d1 - d0)
            ends = [p if m.shell.covers(Point(p)) else (p[0] + s * u[0] * far, p[1] + s * u[1] * far) for p, s in ((q.at[:2], -1), (q.at[2:], 1))]
            seen = LineString(ends).intersection(box(x0 - around[0], d0 - around[1], x1 + around[0], d1 + around[1])); n = sections.WAYS[q.look]
            if seen.is_empty or seen.length < 1: continue
            ends = seen.coords[0], seen.coords[-1]; u = [(b - a) / seen.length for a, b in zip(*ends)]
            for (x, d), s in zip(ends, (1, -1)):
                put = lambda along, out: (x + s * u[0] * along * mm + n[0] * out * mm, d + s * u[1] * along * mm + n[1] * out * mm)
                line(*put(0, 0), *put(7, 0), 'A-SECTION-MARK'); line(*put(1.5, 0), *put(1.5, 3), 'A-SECTION-MARK')
                solid([[put(.4, 2.6), put(2.6, 2.6), put(1.5, 5)]], 'A-SECTION-MARK')
                msp.add_text(own(q.name), height=3.2 * mm, dxfattribs={'layer': 'A-SECTION-MARK', 'style': 'PLAN'}).set_placement(P(*put(1.5, -2.8)), align=TA.MIDDLE_CENTER)

    sheet(doc, m, scale, (x0 + x1) / 2, H - (d0 + d1) / 2)
    doc.set_modelspace_vport(height=VH * scale, center=((x0 + x1) / 2, H - (d0 + d1) / 2))
    dxf, pdf = out / f'{stem}.dxf', out / f'{stem}.pdf'
    doc.saveas(dxf)
    d2 = ezdxf.readfile(dxf)                              # render what was saved, not what is in memory
    errors = d2.audit().errors
    if errors:
        raise RuntimeError(f'The DXF has errors: {errors[:3]}')
    fig = picture(d2, 'A3 Sheet', m)
    with matplotlib.rc_context({'pdf.fonttype': 42}):
        fig.savefig(pdf, metadata={'Creator': 'DraftTour'})
    fig.savefig(out / f'{stem}.png')
    return scale


def picture(doc, name, m):
    """A sheet of a drawing as a figure, with the firm's logo."""
    fig = Figure(figsize=(420 / 25.4, 297 / 25.4), dpi=200, facecolor='white')      # A3, so 1 drawing unit prints as 1 mm
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    config = Configuration(background_policy=BackgroundPolicy.WHITE, lineweight_scaling=72 / 25.4, min_lineweight=.14, min_dash_length=.001)
    sheetwords.letters(Frontend(RenderContext(doc), MatplotlibBackend(ax, adjust_figure=False), config=config)).draw_layout(doc.paperspace(name))
    ax.set(xlim=(0, 420), ylim=(0, 297), aspect='auto')
    mark = getattr(m, 'brand', None) or {}
    if mark.get('path'):
        brand.stamp(ax, m, 324, 273, 11, most=30 if mark.get('firm') else 80)
    return fig


def sheet(doc, m, scale, cx, cy):
    ps = doc.paperspace('Layout1')
    doc.layouts.rename('Layout1', 'A3 Sheet')
    ps.page_setup(size=(420, 297), margins=(0, 0, 0, 0), units='mm')
    vp = ps.add_viewport(center=(10 + VW / 2, 148.5), size=(VW, VH), view_center_point=(cx, cy), view_height=VH * scale, status=2)
    vp.dxf.layer = 'S-VIEWPORT'
    X = 324

    def line(*p, lw=25):
        ps.add_line(p[:2], p[2:], dxfattribs={'layer': 'S-TITLE', 'lineweight': lw})

    def text(s, x, y, h, color=7):
        s = say(s)
        if sheetwords.foreign(): h = min(h, (X + 82 - x) / max(1, sheetwords.width(s)))
        ps.add_text(s, height=h, dxfattribs={'layer': 'S-TITLE', 'style': 'PLAN', 'color': color}).set_placement((x, y), align=TA.LEFT)

    ps.add_lwpolyline([(10, 10), (410, 10), (410, 287), (10, 287)], close=True, dxfattribs={'layer': 'S-TITLE', 'lineweight': 50})
    line(318, 10, 318, 287, lw=50)
    mark = getattr(m, 'brand', None) or {}
    title = own(m.name.upper())
    if mark.get('firm') or mark.get('path'):
        left = X + (brand.fit(m, 11, 30)[0] + 3 if mark.get('path') else 0)     # beside the logo, which only the PDF and PNG show
        if mark.get('firm'):
            firm = own(mark['firm'])
            text(firm, left, 277, min(3.4, (X + 82 - left) / max(1, sheetwords.width(firm))))
        text(title, X, 264, min(7, 80 / max(1, sheetwords.width(title))))
        text(m.title or 'Floor Plan', X, 255, 4.5)
        line(318, 249, 410, 249)
        rows = (('AREA', m.area if not m.title else f'{m.gross:.0f} Sqm / {m.gross * 10.7639:.0f} Sqft', 240), ('SCALE', f'1:{scale} at A3', 224), ('DATE', own(m.date), 208))
        rule = 194
    else:
        text(title, X, 268, min(8, 80 / max(1, sheetwords.width(title))))
        text(m.title or 'Floor Plan', X, 257, 5)
        line(318, 250, 410, 250)
        rows = (('AREA', m.area if not m.title else f'{m.gross:.0f} Sqm / {m.gross * 10.7639:.0f} Sqft', 241), ('SCALE', f'1:{scale} at A3', 224), ('DATE', own(m.date), 207))
        rule = 193
    for label, v, y in rows:
        if v:
            text(label, X, y, 2.5, 8)
            text(v, X, y - 7, 4)
    line(318, rule, 410, rule)
    text('HOW TO READ THE DIMENSIONS', X, 184, 2.5, 8)
    text('1750', X + 14, 175.2, 2.7)
    line(X, 173.5, X + 36, 173.5, lw=13)
    for x in (X, X + 36):
        line(x - 1.2, 172.3, x + 1.2, 174.7, lw=13)
        line(x, 171.5, x, 175.5, lw=13)
    text(ft_in(1750), X + 13, 169.2, 2.7, 150)
    text('millimetres', X + 44, 175.2, 2.7)
    text('feet and decimal inches', X + 44, 169.2, 2.7, 150)
    line(318, 162, 410, 162)
    text('DIMENSION CONVERSION', X, 153, 2.5, 8)
    vals = sorted({round(q.mm) for q in m.dims if not q.tour_only}, reverse=True)
    for c in range(0, min(len(vals), 32), 16):
        x = X + c / 16 * 43
        text('mm', x, 146, 2.7, 8)
        text('ft  in', x + (22 if len(vals) <= 16 else 14), 146, 2.7, 150)
        for i, v in enumerate(vals[c:c + 16]):
            text(str(v), x, 140 - 5.2 * i, 2.7)
            text(ft_in(v), x + (22 if len(vals) <= 16 else 14), 140 - 5.2 * i, 2.7, 150)
    line(318, 56, 410, 56)
    text('NOTES', X, 48, 2.5, 8)
    notes = sheetwords.lines(['Dimensions reflect the current plan.'], 44) + sheetwords.lines(['Where a source image was used, sizes scaled', 'from that image are approximate.'], 44) + sheetwords.lines(brand.site_note(mark), 44)
    if mark.get('disclaimer'):
        # the whole disclaimer has to fit, so the notes sit closer together and wide text gets smaller
        lines = list(map(own, brand.wrap(mark['disclaimer'], 58)))
        size = min(2, *(80 / max(1, sheetwords.width(s)) for s in lines))
        step = min(3.5, 29 / (len(notes + lines) - 1))
        for i, s in enumerate(notes + lines):
            text(s, X, 42 - step * i, 2.5 if i < len(notes) else size)
    else:
        for i, s in enumerate(notes):
            text(s, X, 42 - min(5, 29 / (len(notes) - 1 or 1)) * i, 2.5)

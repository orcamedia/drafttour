"""Read a client's DXF and write a first draft of plan.yaml from it.

Works on drawings with named layers: walls as pairs of lines (or filled shapes), doors as swing arcs, windows as any
linework on a window layer. Everything found is a draft: the build draws it over the client's drawing for checking.

Inside this file coordinates are first taken as drawn, then turned and scaled to plan coordinates: mm, x to the right,
d down, with 0,0 at the outer top-left corner.
"""
import base64
import bisect
import copy
import io
import math
import re
import unicodedata
from collections import Counter, defaultdict
from statistics import median
from types import SimpleNamespace as NS
import ezdxf
from ezdxf import recover
from PIL import Image, ImageDraw
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree
from . import cabinets, dwg, dxf_lifts, dxf_stairs, showers, tubs
from .model import ft_in
from .models import LIBRARY
from .symbols import SYMBOLS

UNITS = dict(mm=1, cm=10, dm=100, m=1000, ft=304.8)
UNITS['in'] = 25.4
INSUNITS = {1: 'in', 2: 'ft', 4: 'mm', 5: 'cm', 6: 'm', 14: 'dm'}
KINDS = 'wall door window column partition stair furniture ignore'.split()
WORDS = [('ignore', r'\bclad|insul|dim|anno|text|title|ttlb|note|grid|ax[ie]s|symb|sect|elev(?!a[dt]o)|iden|north|label|area|room|roof|ceil|elec|light|power|hvac|ovhd|shad|scale|legend|defpoints|viewport|context|\bprop\b|\bquot[ea]\b|\bcotas?\b|maatv|\btesti\b|tekst|cartigl|carimbo|\bkader\b|stramien|\bassi\b|\beixos?\b|\bejes\b|retino|arcering|hachur'),
         ('stair', r'stair|strs|trepp|escal|lift|escada|elevator|elevador|evtr|aufzug|ascens|fahrstuhl|\btrap(?:pen)?\b'), ('window', r'\bwin|glaz|fenst|fen[eê]t|ventan|finestr|janela|\braam|\bramen\b|kozijn|vindue|f[oö]nster|(?:binnen|buiten)ramen|\bglas\b|\bvidros?\b|\bvetr[io]\b'), ('door', r'door|\bdr\b|\bt(?:u|ü|ue)r|porte|puerta|\bportas?\b|\bdeur|infiss|serrament|esquadri|caixilh'),
         ('partition', r'partition|glass'), ('wall', r'wall|w(?:a|ä|ae)nd|\bmurs?\b|muros?|pared|\bmur[io]\b|muratur|tramezz|\bparet[ei]\b|\balvenaria|muur|muren\b'), ('column', r'\bcols?\b|column|pillar|st[uü]tz|pilar'),
         ('furniture', r'furn|fixt|joinery|sanit|plumb|interior|applian|casew|millw|workst|equip|kitchen|m[oö]bel|mobili|arred|meubil')]
THIN, THICK = 40, 500                                      # a wall is between these, in mm
STONE = 1000                                               # and in an old house of stone up to this, see deep()
# block names: first match wins. None: known, but left out on purpose
THINGS = [(None, r'door|window|chair|stool|light|lamp|socket|switch|north|axis|level|tag|shaft|stair|car\b'), ('coffee_table', r'coffee|side.?table'), ('wc', r'\bwc|toilet|water.?closet'), ('sofa', r'sofa|couch|settee|armchair|loveseat'),
          ('bed', r'\bbed'), ('desk', r'desk|workstation'), ('shower', r'shower'), ('tub', r'bath|tub'), ('basin', r'sink|basin|lav|vanity'), ('fridge', r'fridge|refrig'),
          ('kitchen', r'kitchen|stove|cooker|hob|range'), ('cupboard', r'wardrobe|cupboard|closet|armoire'), ('shelf', r'shel[fv]|bookcase'),
          ('cabinet', r'cabinet|drawer|dresser|sideboard|tv'), ('table', r'table|dining'), ('plant', r'plant|tree|shrub')]
ROOMY = re.compile(r"[^\W\d_]{2,}")


MOST = 400000                                              # objects, and the points of its lines, each counted as often as its block is used. A small file can use one a million times


class ImportProblem(Exception):
    pass


def kind_of(layer, override):
    if layer.lower() in override:
        return override[layer.lower()]
    words = re.sub(r'[-_.$|]+', ' ', unicodedata.normalize('NFC', layer).lower())
    return next((k for k, w in WORDS if re.search(w, words)), 'other')


# ---------- reading: everything becomes lines, arcs and names
def collect(doc, override, hidden=False):
    out = NS(segs=[], arcs=[], bends=[], tips=[], names=[], blocks=[], dims=[], wide=[], marked=[], layers=defaultdict(Counter), failed=Counter())
    state = {la.dxf.name.lower(): la for la in doc.layers}
    count, spent = [0], [0, 0]

    def spend(what, n=1):
        spent[what] += n
        if spent[what] > MOST * (1, 5)[what]:
            raise ImportProblem('This drawing has too many objects. Save only the floor plan as a drawing of its own, without blocks inside blocks, and retry.')

    def counted(points):
        for p in points:
            spend(1)
            yield p

    def shown(layer):
        la = state.get(layer.lower())
        return hidden or not la or not (la.is_off() or la.is_frozen())

    def path(points, kind, group, layer, close=False):
        pts = [(p[0], p[1]) for p in counted(points)]
        for a, b in zip(pts, pts[1:] + (pts[:1] if close and len(pts) > 2 else [])):
            if a != b:
                out.segs.append(NS(a=a, b=b, kind=kind, group=group, layer=layer))

    def arc(c, r, s, e, kind, group, layer, wide=0):
        sweep = (e - s) % 360 or 360
        at = lambda t: (c[0] + r * math.cos(math.radians(t)), c[1] + r * math.sin(math.radians(t)))
        if 15 <= sweep <= 185:
            out.arcs.append(NS(c=c, p=at(s), q=at(s + sweep), kind=kind, group=group, part=not 60 <= sweep <= 100, made=False))
        if kind == 'wall':
            out.bends += [NS(c=c, p=at(s), m=at(s + sweep / 2), q=at(s + sweep), r=r + w, full=sweep > 359.9) for w in ((-wide / 2, wide / 2) if wide else (0,))]
        n = max(3, round(sweep / (4 if kind == 'wall' else 10)))
        path([at(s + sweep * i / n) for i in range(n + 1)], kind if kind != 'wall' else 'curve', group, layer)

    def turned(e, kind, group, layer, wide=0):
        n, c, s, f = side(e), e.dxf.center, e.dxf.start_angle, e.dxf.end_angle
        arc((c[0] * n, c[1]), e.dxf.radius, *((s, f) if n > 0 else (180 - f, 180 - s)), kind, group, layer, wide)

    def side(e):
        return -1 if e.dxf.get('extrusion', (0, 0, 1))[2] < 0 else 1     # -1: mirrored, so its x runs the other way

    def text(s, e, height, left):
        if re.search(r'elec|light|power|tray|cable|board|hvac|^e[- _]|titl|ttl', e.dxf.get('layer', '0'), re.I):
            return
        s = re.sub(r'\\~|\s+', ' ', s).strip()
        p = e.dxf.get('align_point') or e.dxf.insert if e.dxftype() != 'MTEXT' else e.dxf.insert
        n = side(e) if e.dxftype() != 'MTEXT' else 1
        p = (p[0] * n, p[1])
        if s and not left:
            out.names.append(NS(text=s, at=p, high=height))
        elif s:
            t = math.radians(e.dxf.get('rotation', 0))
            w = height * .4 * len(s) * n
            t *= n
            out.names.append(NS(text=s, at=(p[0] + w * math.cos(t) - height / 2 * math.sin(t), p[1] + w * math.sin(t) + height / 2 * math.cos(t)), high=height))

    def visit(e, parent, kind, group, depth):
        spend(0)
        t = e.dxftype()
        layer = parent if e.dxf.get('layer', '0') == '0' and parent else e.dxf.get('layer', '0')
        if not shown(layer) or e.dxf.get('invisible', 0):
            return
        if depth == 0:
            out.layers[layer][t] += 1
        own = kind_of(layer, override)
        k = kind if kind and own in ('other', 'ignore', kind) else own
        if group is None:
            count[0] += 1
            group = count[0]
        if t == 'INSERT':
            if depth > 6:
                return
            name = e.dxf.name
            words = re.sub(r'[-_.$|*]+', ' ', name.lower())
            inside = 'door' if re.search(r'\bdoors?\b|^dr ?\d|bi ?fold|folding|concertina|accordion|\bportas?\b|\bportes?\b|puerta|\bdeur|\bt(?:u|ü|ue)r', words) else 'window' if re.search(r'\bwin(dow)?s?\b|fenster|fen[eê]tre|ventana|finestra|janela|\braam|\bramen\b', words) else 'stair' if re.search(r'\bstairs?\b|staircase|treppe|escalier|escalera|escada', words) else None
            inside = override.get(name.lower(), inside or (k if k not in ('other', 'ignore', 'wall') else None))
            for a in e.attribs:
                text(a.dxf.text, a, a.dxf.height, True)
            before = len(out.segs)
            for v in e.virtual_entities():
                visit(v, layer, inside, None if inside is None and k in ('other', 'wall', 'ignore') else group, depth + 1)
            pts = [p for s in out.segs[before:] for p in (s.a, s.b)]
            if pts and inside == 'stair' and dxf_lifts.NAMED.search(words): out.marked.append(NS(name=name, first=before, last=len(out.segs)))
            if pts and inside not in ('door', 'window', 'column', 'stair'):
                out.blocks.append(NS(name=name, note=doc.blocks[name].block.dxf.get('description', '') if name in doc.blocks else '', at=(e.dxf.insert[0] * side(e), e.dxf.insert[1]), turn=e.dxf.get('rotation', 0) * side(e), pts=pts, group=group, first=before, last=len(out.segs)))
        elif t == 'LINE':
            path([e.dxf.start, e.dxf.end], k, group, layer)
        elif t == 'MLINE':                                 # several lines side by side, drawn as one
            for v in e.virtual_entities():
                if v.dxftype() == 'LINE': path([v.dxf.start, v.dxf.end], k, group, layer)
        elif t in ('LWPOLYLINE', 'POLYLINE'):
            if t == 'POLYLINE' and not e.is_2d_polyline:
                return
            if k == 'stair' and t == 'LWPOLYLINE':         # an arrowhead can be a piece that gets thinner
                q = [(x * side(e), *rest) for x, *rest in e.get_points('xyse')]
                for a, b in zip(q, q[1:]):
                    if max(a[2], a[3]) > 0 and min(a[2], a[3]) == 0:
                        out.tips.append(NS(a=a[:2], b=b[:2]) if a[2] else NS(a=b[:2], b=a[:2]))
            wide = (e.dxf.get('const_width', 0) if t == 'LWPOLYLINE' else e.dxf.get('default_start_width', 0)) or 0
            for v in e.virtual_entities():
                if v.dxftype() == 'ARC':
                    turned(v, k, group, layer, wide)
                elif v.dxftype() == 'LINE':
                    a, b = v.dxf.start, v.dxf.end
                    if wide and k == 'wall':
                        out.wide.append(NS(a=(a[0], a[1]), b=(b[0], b[1]), w=wide))
                    path([a, b], k if not wide else 'other', group, layer)
        elif t == 'LEADER' and k == 'stair' and len(e.vertices) > 1:
            a = [(v[0], v[1]) for v in e.vertices]
            rest = a[1:] if len(a) == 3 and abs(math.dist(a[0], a[1]) - math.dist(a[0], a[2])) < .1 * math.dist(a[0], a[1]) else a[1:2]    # its tip comes first
            out.tips.append(NS(a=(sum(p[0] for p in rest) / len(rest), sum(p[1] for p in rest) / len(rest)), b=a[0]))
        elif t == 'ARC':
            turned(e, k, group, layer)
        elif t == 'ELLIPSE' and abs(e.dxf.ratio - 1) < .02:
            p, q, c = e.start_point, e.end_point, e.dxf.center
            s, f = (math.degrees(math.atan2(v[1] - c[1], v[0] - c[0])) for v in (p, q))
            s, f = (s, f) if e.dxf.extrusion[2] > 0 else (f, s)
            arc((c[0], c[1]), e.dxf.major_axis.magnitude, s, f, k, group, layer)
        elif t in ('CIRCLE', 'ELLIPSE', 'SPLINE'):
            path(e.flattening(e.dxf.radius / 20 if t == 'CIRCLE' else .5), 'curve' if k == 'wall' else k, group, layer)
        elif t == 'HATCH' and k in ('wall', 'column'):
            for b in e.paths.rendering_paths(e.dxf.hatch_style):
                if hasattr(b, 'vertices'):
                    path([(v[0] * side(e), v[1]) for v in b.vertices], k, group, layer, True)
                else:
                    for g in b.edges:
                        if hasattr(g, 'start') and hasattr(g, 'end'):
                            path([(g.start[0] * side(e), g.start[1]), (g.end[0] * side(e), g.end[1])], k, group, layer)
        elif t in ('SOLID', 'TRACE') and k in ('wall', 'column'):
            path(list(e.wcs_vertices()), k, group, layer, True)
        elif t == 'TEXT':
            text(e.plain_text(), e, e.dxf.height, e.dxf.get('halign', 0) == 0)
        elif t == 'MTEXT':
            text(name_of(e.plain_text().split('\n')), e, e.dxf.char_height, e.dxf.attachment_point in (1, 4, 7))
        elif t == 'DIMENSION' and e.dimtype in (0, 1):
            d = e.dxf
            angle = d.get('angle', 0) if e.dimtype == 0 else math.degrees(math.atan2(d.defpoint3[1] - d.defpoint2[1], d.defpoint3[0] - d.defpoint2[0]))
            out.dims.append(NS(p=tuple(d.defpoint2)[:2], q=tuple(d.defpoint3)[:2], line=tuple(d.defpoint)[:2], angle=angle, text=d.get('text', '') or ''))

    for e in doc.modelspace():
        try:
            visit(e, None, None, None, 0)
        except (ezdxf.DXFError, ArithmeticError, ValueError, AttributeError, TypeError, IndexError):
            out.failed[e.dxftype()] += 1                   # one damaged object should not stop the rest
    return out


def pick_units(doc, raw, given):
    pts = [p for s in raw.segs if s.kind in ('wall', 'window') for p in (s.a, s.b)] + [p for s in raw.wide for p in (s.a, s.b)]
    if not pts:
        raise ImportProblem('')
    long = max(max(p[i] for p in pts) - min(p[i] for p in pts) for i in (0, 1))
    if given:
        return UNITS[given], given, None
    leaf = [math.dist(a.c, a.p) for a in raw.arcs if a.kind == 'door' and not a.part]
    fits = lambda u: 3000 <= long * UNITS[u] <= 250000 and (not leaf or 450 <= median(leaf) * UNITS[u] <= 1600)
    said = INSUNITS.get(doc.units)
    if said and fits(said):
        return UNITS[said], said, None
    u = next((u for u in ('mm', 'm', 'cm', 'in', 'ft') if fits(u)), None)
    if not u:
        raise ImportProblem(f'The size of the building makes no sense in any unit ({long:g} drawing units long). Give the unit yourself: --units mm, cm, m, in or ft')
    why = f'the file says {said}, which would make the building {long * UNITS[said] / 1000:.1f} m long' if said else 'the file does not say'
    return UNITS[u], u, f'The drawing unit was taken as {u}, because {why}. Check one known size; --units changes it.'


def straighten(raw, k):
    """Turn the plan so most walls run across or down, scale to mm and flip to x right, d down."""
    turn = Counter()
    for s in raw.segs + raw.wide:
        if getattr(s, 'kind', 'wall') == 'wall':
            turn[round(math.degrees(math.atan2(s.b[1] - s.a[1], s.b[0] - s.a[0])) % 90, 1) % 90] += math.dist(s.a, s.b)
    t = turn.most_common(1)[0][0] if turn else 0
    near = [((math.degrees(math.atan2(s.b[1] - s.a[1], s.b[0] - s.a[0])) - t + 45) % 90 - 45, math.dist(s.a, s.b)) for s in raw.segs + raw.wide if getattr(s, 'kind', 'wall') == 'wall']
    near = [(u, n) for u, n in near if abs(u) < .15]
    more = sum(u * n for u, n in near) / sum(n for _, n in near) if near else 0
    if abs(more) > .002: t += more             # a tenth of a degree is 17 mm over 10 m
    t = t - 90 if t > 45 else t
    c, s = math.cos(math.radians(-t)), math.sin(math.radians(-t))
    f = lambda p: (k * (p[0] * c - p[1] * s), -k * (p[0] * s + p[1] * c))
    for g in raw.segs:
        g.a, g.b = f(g.a), f(g.b)
    for g in raw.wide:
        g.a, g.b, g.w = f(g.a), f(g.b), g.w * k
    for g in raw.arcs:
        g.c, g.p, g.q = f(g.c), f(g.p), f(g.q)
        g.r = math.dist(g.c, g.p)
    for g in raw.bends:
        g.c, g.p, g.m, g.q, g.r = f(g.c), f(g.p), f(g.m), f(g.q), g.r * k
    for g in raw.tips:
        g.a, g.b = f(g.a), f(g.b)
    for g in raw.names:
        g.at, g.high = f(g.at), g.high * k
    for g in raw.blocks:
        g.pts = [f(p) for p in g.pts]
        g.turn -= t
    for g in raw.dims:
        g.p, g.q, g.line = f(g.p), f(g.q), f(g.line)
        g.angle -= t
    return t


# ---------- walls
def snap(values, tol=3):
    """Map nearly equal numbers to one whole number."""
    out, run = {}, []
    for v in sorted(set(values)):
        if run and v - run[0] > tol:
            out.update({u: round(median(run)) for u in run}); run = []
        run.append(v)
    out.update({u: round(median(run)) for u in run})
    return out


def join(spans, gap=2):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def level(s):
    """Does this line run straight across or down? One end may be a few mm off, as in a drawing made without snapping."""
    dx, dy = abs(s.a[0] - s.b[0]), abs(s.a[1] - s.b[1])
    return min(dx, dy) <= max(1 + .003 * max(dx, dy), min(6, .06 * max(dx, dy)))


def axis_lines(segs):
    """Lines that run across (v=0) and down (v=1), as {position: [[from, to], ...]}. Also the total length of the rest."""
    flat = ([], [])
    skew = 0
    for s in segs:
        dx, dy = abs(s.a[0] - s.b[0]), abs(s.a[1] - s.b[1])
        if not level(s):
            skew += math.hypot(dx, dy)
        elif dx >= dy:
            flat[0].append(((s.a[1] + s.b[1]) / 2, *sorted((s.a[0], s.b[0]))))
        else:
            flat[1].append(((s.a[0] + s.b[0]) / 2, *sorted((s.a[1], s.b[1]))))
    sx = snap([p for p, _, _ in flat[1]] + [u for _, a, b in flat[0] for u in (a, b)])
    sy = snap([p for p, _, _ in flat[0]] + [u for _, a, b in flat[1] for u in (a, b)])
    res = []
    for lines, across, along in ((flat[0], sy, sx), (flat[1], sx, sy)):
        g = defaultdict(list)
        for p, a, b in lines:
            g[across[p]].append((along[a], along[b]))
        res.append({p: join(v) for p, v in g.items()})
    return res, skew


def paired(lines):
    """Strips between parallel lines that are a wall's thickness apart: (from, to, side, side). Lines between the two sides are
    its layers, such as brick, insulation and plaster."""
    cuts = sorted({u for spans in lines.values() for s in spans for u in s})
    strips = defaultdict(list)
    for a, b in zip(cuts, cuts[1:]):
        if b - a < 2:
            continue
        on = sorted(p for p, spans in lines.items() if any(s[0] <= a + 1 and s[1] >= b - 1 for s in spans))
        while len(on) > 1:
            n = max((i for i, q in enumerate(on) if q - on[0] <= THICK))
            if THIN <= on[n] - on[0]:
                strips[on[0], on[n]].append((a, b))
            on = on[max(1, n):]
    return [(a, b, p, q) for (p, q), spans in strips.items() for a, b in join(spans)]


def find_slanted(raw, among=None):
    """Walls at an angle, with their doors and windows. For each direction the drawing is turned until those walls run straight,
    read like any other plan, and the result is turned back. What is found is taken out of raw."""
    lean = lambda s: math.degrees(math.atan2(s.b[1] - s.a[1], s.b[0] - s.a[0])) % 90
    off = lambda a, b: abs((a - b + 45) % 90 - 45)
    long = Counter()
    for s in raw.segs + raw.wide:
        if getattr(s, 'kind', 'wall') == 'wall' and off(lean(s), 0) > .5 and not level(s):
            long[round(lean(s) * 2) / 2] += math.dist(s.a, s.b)
    out = NS(walls=[], doors=[], windows=[], read=0)
    used = []
    for t, _ in long.most_common():
        if len(used) == 8 or any(off(t, u) < 1.5 for u in used):
            continue
        own = [s for s in raw.segs + raw.wide if getattr(s, 'kind', 'wall') == 'wall' and off(lean(s), t) < 1 and not level(s)]
        total = sum(math.dist(s.a, s.b) for s in own)
        if total < 1500:                                   # short pieces are curves or details
            continue
        t = sum(((lean(s) - t + 45) % 90 - 45) * math.dist(s.a, s.b) for s in own) / total + t
        used.append(t)
        c, n = math.cos(math.radians(t)), math.sin(math.radians(t))
        turn, back = (lambda p: (p[0] * c + p[1] * n, -p[0] * n + p[1] * c)), (lambda x, d: (x * c - d * n, x * n + d * c))
        along, every = defaultdict(float), defaultdict(float)
        for s in raw.segs:
            every[s.group] += math.dist(s.a, s.b)
            along[s.group] += math.dist(s.a, s.b) if off(lean(s), t) < 1 else 0
        mine = {g for g in every if along[g] > .6 * every[g]}
        r = NS(segs=[copy.copy(s) for s in raw.segs if s.kind == 'wall' and off(lean(s), t) < 1 and not level(s) or s.kind == 'window' and s.group in mine or s.kind == 'door'],
               wide=[copy.copy(s) for s in raw.wide if off(lean(s), t) < 1], arcs=[copy.copy(a) for a in raw.arcs])
        for s in r.segs + r.wide: s.a, s.b = turn(s.a), turn(s.b)
        for a in r.arcs: a.c, a.p, a.q = turn(a.c), turn(a.p), turn(a.q)
        if among is not None: among.append(glass_among_walls(r))
        try:
            walls = [w for w in find_walls(r, []) if max(w[2] - w[0], w[3] - w[1]) >= 150 and (w[2] - w[0] >= w[3] - w[1]) != bool(w[4])]
        except ImportProblem:
            continue
        if not walls:
            continue
        gaps = find_gaps(walls)
        if among is not None: among.append(glass_among_doors(r, gaps))
        windows = find_windows(r, walls, gaps, [])
        doors = find_doors(r, walls, gaps, windows, [])
        out.read += total
        for o in windows + doors:                          # the wall runs on above doors and windows
            walls.append((*o.at, int(o.v)))

        def line(q, v, more=0):
            x0, d0, x1, d1 = ((q[0] + q[2]) / 2, q[1] - more, (q[0] + q[2]) / 2, q[3] + more) if v else (q[0] - more, (q[1] + q[3]) / 2, q[2] + more, (q[1] + q[3]) / 2)
            return [round(u, 1) for u in (*back(x0, d0), *back(x1, d1))]
        ways = dict(right=(1, 0), left=(-1, 0), down=(0, 1), up=(0, -1))
        near = lambda p, names: max(names, key=lambda w: ways[w][0] * p[0] + ways[w][1] * p[1])
        for w in merge(walls):
            thick = (w[2] - w[0]) if w[4] else (w[3] - w[1])
            out.walls.append(NS(line=line(w, w[4], thick / 2), thick=thick))      # reaching into the walls at its ends
        out.windows += [NS(line=line(w.at, w.v), thick=(w.at[2] - w.at[0]) if w.v else (w.at[3] - w.at[1])) for w in windows]
        for d in doors:
            o = NS(line=line(d.at, d.v), double=d.double, slide=d.slide, fold=d.fold, thick=(d.at[2] - d.at[0]) if d.v else (d.at[3] - d.at[1]), normal=back(*ways[d.swing]), hinge=None)
            o.swing = near(o.normal, ways)
            if d.hinge:
                o.hinge = {'up': 'top', 'down': 'bottom'}.get(*[near(back(*ways[{'top': 'up', 'bottom': 'down'}.get(d.hinge, d.hinge)]), ways)] * 2)
            out.doors.append(o)
        raw.segs = [s for s in raw.segs if not (s.kind == 'window' and s.group in mine)]
        reach = [LineString([o.line[:2], o.line[2:]]).buffer(o.thick / 2 + 60) for o in out.doors]
        raw.segs = [s for s in raw.segs if s.kind != 'door' or off(lean(s), t) >= 1 or not any(q.intersects(LineString([s.a, s.b])) for q in reach)]
        raw.arcs = [a for a in raw.arcs if not any(q.contains(Point(a.c)) for q in reach)]
    return out


def find_curved(raw):
    """Curved walls, with their doors and windows. Each curve is unrolled until it is a straight wall, read like any other, and
    bent back. What is found is taken out of raw, and find_slanted reports doors and windows in the same form."""
    out, left, WAYS = NS(walls=[], doors=[], windows=[], lost=0), list(raw.bends), dict(right=(1, 0), left=(-1, 0), down=(0, 1), up=(0, -1))
    near = lambda p, names: max(names, key=lambda w: WAYS[w][0] * p[0] + WAYS[w][1] * p[1])
    while left:
        a = max(left, key=lambda b: b.r)
        ring = [b for b in left if math.dist(a.c, b.c) < max(15, .01 * a.r) and a.r - b.r < 3 * THICK]       # curves around one middle
        left = [b for b in left if b not in ring]
        (cx, cd), R = a.c, median(b.r for b in ring)
        angle = lambda p: math.degrees(math.atan2(p[1] - cd, p[0] - cx)) % 360
        spans = []
        for b in ring:
            s, e = angle(b.p), angle(b.q)
            if (angle(b.m) - s) % 360 > (e - s) % 360: s, e = e, s                                           # it passes through its middle
            spans.append((b.r, s, 360 if b.full else (e - s) % 360))
        busy = join(sorted((s % 360, s % 360 + w) for _, s, w in spans))
        ends = [(busy[(i + 1) % len(busy)][0] + (360 if i + 1 == len(busy) else 0) - q[1], q[1]) for i, q in enumerate(busy)]
        free, zero = max(ends)
        K = math.radians(1) * R
        if free * K > 3000:                                # unroll from the middle of the widest free part
            zero = (zero + free / 2) % 360
        else:                                              # (almost) a whole circle: that part may be its door, so cut through the longest wall
            zero = (lambda q: (q[0] + q[1]) / 2 % 360)(max(busy, key=lambda q: q[1] - q[0])) if free > 0 else spans[0][1]
        turn = lambda p: (((angle(p) - zero) % 360) * K, math.dist(p, (cx, cd)))
        back = lambda x, r: (cx + r * math.cos(math.radians(x / K + zero)), cd + r * math.sin(math.radians(x / K + zero)))
        lo, hi = min(b.r for b in ring), max(b.r for b in ring)
        in_ring = lambda p, more=0: lo - more <= math.dist(p, (cx, cd)) <= hi + more
        segs = []
        for r, s, w in spans:
            x = ((s - zero) % 360) * K
            for x0, x1 in ((x, min(x + w * K, 360 * K)), (0, x + w * K - 360 * K)):                          # in two where the cut goes through it
                if x1 - x0 > 1: segs.append(NS(a=(x0, r), b=(x1, r), kind='wall', group=0))
        glass = {s.group for s in raw.segs if s.kind == 'window'} - {s.group for s in raw.segs if s.kind == 'window' and not (in_ring(s.a, 60) and in_ring(s.b, 60))}
        for s in raw.segs:
            if s.kind == 'window' and s.group in glass and abs(turn(s.a)[0] - turn(s.b)[0]) < 90 * K:
                segs.append(NS(a=turn(s.a), b=turn(s.b), kind='window', group=s.group))
        arcs = []
        for s in raw.arcs:                                 # a door swing: one end in the wall, the other in the room
            if s.kind not in ('door', 'other') or not in_ring(s.c, 150): continue
            shut, free = sorted((s.p, s.q), key=lambda p: abs(math.dist(p, (cx, cd)) - math.dist(s.c, (cx, cd))))
            (x, y), u, v = turn(s.c), turn(shut), turn(free)
            arcs.append(NS(c=(x, y), p=(x + math.copysign(s.r, u[0] - x), y), q=(x, y + math.copysign(s.r, v[1] - y)), r=s.r, kind=s.kind, group=s.group, part=s.part, made=s.made))
        r = NS(segs=segs, wide=[], arcs=arcs)
        try:
            walls = find_walls(r, [], single=False)
        except ImportProblem:
            out.lost += sum(math.radians(w) * q for q, _, w in spans) if sum(math.radians(w) * q for q, _, w in spans) > 1000 and not any(math.dist(a.c, d.c) < 5 for d in raw.arcs) else 0
            continue
        walls = [w for w in walls if w[2] - w[0] >= 150]
        if not walls:
            continue
        gaps = find_gaps(walls)
        windows = find_windows(r, walls, gaps, [])
        doors = [d for d in find_doors(r, walls, gaps, windows, []) if not d.v]
        for o in windows + doors:                          # a swing is measured straight, the opening along the curve
            g = next((g for g in gaps if abs(g[0] - o.at[0]) < 120 and abs(g[2] - o.at[2]) < 120), None)
            if g: o.at = g[:4]
            walls.append((*o.at, 0))

        def bow(q):                                        # a straight door or window in the curve: deep enough for the bend behind it
            p, e, m = back(q[0], (q[1] + q[3]) / 2), back(q[2], (q[1] + q[3]) / 2), back((q[0] + q[2]) / 2, (q[1] + q[3]) / 2)
            x, d = m[0] - (p[0] + e[0]) / 2, m[1] - (p[1] + e[1]) / 2
            return dict(line=[round(v, 1) for v in (p[0] + x / 2, p[1] + d / 2, e[0] + x / 2, e[1] + d / 2)], thick=q[3] - q[1] + math.hypot(x, d))
        made = len(out.walls)
        for x0, r0, x1, r1, _ in merge(walls):
            mid = (r0 + r1) / 2
            n = max(2, math.ceil(math.radians((x1 - x0) / K) / (2 * math.acos(max(.9, 1 - 4 / mid)))))       # never more than 4 mm beside the curve
            full = x1 - x0 > 359.9 * K
            path = [tuple(round(v, 1) for v in back(x0 + (x1 - x0) * i / n, mid)) for i in range(n + 1)]
            out.walls.append(NS(path=path[:-1] + path[:1] if full else path, thick=r1 - r0, c=(cx, cd)))
        for a0 in out.walls[made:]:                        # the two sides of the cut are one wall
            for b0 in out.walls[made:]:
                if a0 is not b0 and a0.path and b0.path and abs(a0.thick - b0.thick) < 1 and math.dist(a0.path[-1], b0.path[0]) < 1:
                    a0.path, b0.path = a0.path + b0.path[1:], []
        out.walls = [w for w in out.walls if w.path]
        out.windows += [NS(**bow(w.at)) for w in windows if not w.v]
        for d in doors:
            t = math.radians((d.at[0] + d.at[2]) / 2 / K + zero)
            k = 1 if d.swing == 'down' else -1             # down: away from the middle of the curve
            o = NS(**bow(d.at), double=d.double, slide=None, fold=d.fold, normal=(k * math.cos(t), k * math.sin(t)), hinge=None)
            o.swing = near(o.normal, WAYS)
            if d.hinge:
                k = 1 if d.hinge == 'right' else -1
                o.hinge = {'up': 'top', 'down': 'bottom'}.get(*[near((-k * math.sin(t), k * math.cos(t)), WAYS)] * 2)
            out.doors.append(o)
        used = unary_union([strip(w, 60) for w in out.walls])
        raw.segs = [s for s in raw.segs if not (s.kind == 'window' and s.group in glass and used.contains(LineString([s.a, s.b]).centroid))
                    and not (s.kind == 'wall' and math.dist(s.a, s.b) < THICK * 1.5 and used.contains(LineString([s.a, s.b])) and abs(math.dist(s.a, a.c) - math.dist(s.b, a.c)) > .9 * math.dist(s.a, s.b))]
        raw.arcs = [s for s in raw.arcs if math.dist(s.c, a.c) > 15 and not any(strip(o).distance(Point(s.c)) < 100 for o in out.doors)]
    return out


def deep(across, down, rects):
    """Walls of more than THICK, as in old houses of stone. A closet, a worktop or a table has two such lines too, so this looks at faces that
    no other line is near enough to, and only in a drawing where such walls stand on its outside or are a good part of all."""
    found = []
    ends = [{f(g) for f in (min, max)} if g else set() for g in (across, down)]           # the outermost lines
    for v, lines in enumerate((across, down)):
        cuts, strips = sorted({u for spans in lines.values() for s in spans for u in s}), defaultdict(list)
        for a, b in zip(cuts, cuts[1:]):
            if b - a < 2: continue
            on = sorted(p for p, spans in lines.items() if any(s[0] <= a + 1 and s[1] >= b - 1 for s in spans))
            free = [q for i, q in enumerate(on) if (not i or q - on[i - 1] > THICK) and (i == len(on) - 1 or on[i + 1] - q > THICK)]
            for p, q in zip(on, on[1:]):
                if p in free and q in free and q - p <= STONE: strips[p, q].append((a, b))
        for (p, q), spans in strips.items():
            spans = join(spans)
            longest = max(b - a for a, b in spans)         # a desk is twice as long as it is deep
            if longest > (1.5 if {p, q} & ends[v] else 3) * (q - p): found += [(p, a, q, b, 1) if v else (a, p, b, q, 0) for a, b in spans]      # not the two sides of a doorway
    size = lambda rs: sum(max(r[2] - r[0], r[3] - r[1]) for r in rs)
    if not found: return []
    total = sum(b - a for g in (across, down) for spans in g.values() for a, b in spans)
    outside = sum(any(r[4] == v and u in (r[1 - v], r[3 - v]) for r in found) for v in (0, 1) for u in ends[v])
    return found if size(found + rects) > .3 * total and (outside > 1 or size(found) > .2 * size(found + rects)) else []


def strip(w, more=0):
    """The shape on the plan of something found by find_slanted or find_curved."""
    return LineString(w.path if hasattr(w, 'path') else [w.line[:2], w.line[2:]]).buffer(w.thick / 2 + more, cap_style='flat', join_style='mitre')


def sharp(pts, small):
    """Where an angled wall meets a straight one the drawn lines leave a few short steps. Let the long sides meet in one corner."""
    edges = [(p, pts[(i + 1) % len(pts)]) for i, p in enumerate(pts)]
    size = [math.dist(*e) for e in edges]
    slant = [min(abs(a[0] - b[0]), abs(a[1] - b[1])) > 60 and n > small for (a, b), n in zip(edges, size)]
    n, drop = len(edges), set()
    for i in range(n):
        if slant[i]:
            for way in (1, -1):
                j, run = (i + way) % n, []
                while size[j] <= small and len(run) < 4:
                    run.append(j); j = (j + way) % n
                if len(run) < 4: drop |= set(run)
    keep, out = [e for i, e in enumerate(edges) if i not in drop], []
    for (a, b), (c, d) in zip(keep, keep[1:] + keep[:1]):
        if b == c:
            out.append(b); continue
        x, y, u, v = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
        z = x * v - y * u
        if abs(z) < 1e-6:
            return pts
        t = ((c[0] - a[0]) * v - (c[1] - a[1]) * u) / z
        out.append((round(a[0] + t * x), round(a[1] + t * y)))
    return out if len(out) > 2 and Polygon(out).is_valid and abs(Polygon(out).area / Polygon(pts).area - 1) < .03 else pts


def find_walls(raw, warn, read=0, single=True):
    segs = [s for s in raw.segs if s.kind == 'wall']
    (across, down), skew = axis_lines(segs)
    rects = [(a, p, b, q, 0) for a, b, p, q in paired(across)] + [(p, a, q, b, 1) for a, b, p, q in paired(down)]
    rects += deep(across, down, rects)
    for s in raw.wide:                                     # walls drawn as one thick line
        (x0, x1), (y0, y1), v = sorted((s.a[0], s.b[0])), sorted((s.a[1], s.b[1])), int(abs(s.a[1] - s.b[1]) > abs(s.a[0] - s.b[0]))
        if level(s) and THIN <= s.w <= THICK:              # it ends where its line ends. Corners are filled below
            m, h = ((x0 + x1) / 2 if v else (y0 + y1) / 2), s.w / 2
            rects.append(tuple(map(round, (m - h, y0, m + h, y1) if v else (x0, m - h, x1, m + h))) + (v,))
    total = sum(b - a for g in (across, down) for v in g.values() for a, b in v)
    solid = sum(max(r[2] - r[0], r[3] - r[1]) for r in rects)
    if single and solid < total * .15:                                # single lines: give them a thickness
        warn.append('The walls are drawn as single lines, so every wall was made 100 mm thick. Set the real thickness.')
        rects += [(a - 50, p - 50, b + 50, p + 50, 0) for p, v in across.items() for a, b in v if b - a > 300]
        rects += [(p - 50, a - 50, p + 50, b + 50, 1) for p, v in down.items() for a, b in v if b - a > 300]
    if not rects:
        raise ImportProblem('No walls were found: the wall layers have no pairs of parallel lines.')
    # corners and T-joints, where one of the two lines stops at the other wall
    near = lambda a0, a1, b0, b1: a0 <= b1 + 3 and b0 <= a1 + 3
    H, V = [r for r in rects if not r[4]], [r for r in rects if r[4]]
    for h in H:
        for v in V:
            if near(h[0], h[2], v[0], v[2]) and near(h[1], h[3], v[1], v[3]):
                rects.append((v[0], h[1], v[2], h[3], 0))
    if skew - read > 1000:
        warn.append(f'About {(skew - read) / 1000:.1f} m of wall lines are curved or short pieces at an angle. They were left out. Draw a curved wall as a path with several points.')
    return merge(rects)


def merge(rects):
    """Join strips that continue each other and drop those inside another."""
    bands = defaultdict(list)
    for a, b, c, e, v in rects:
        bands[(a, c, 1) if v else (b, e, 0)].append((b, e) if v else (a, c))
    out = [(p, a, q, b, 1) if v else (a, p, b, q, 0) for (p, q, v), spans in bands.items() for a, b in join(spans)]
    out = sorted(set(out), key=lambda r: -(r[2] - r[0]) * (r[3] - r[1]))
    keep = []
    for r in out:
        if not any(k[0] <= r[0] + 1 and k[1] <= r[1] + 1 and k[2] >= r[2] - 1 and k[3] >= r[3] - 1 for k in keep):
            keep.append(r)
    return keep


def longer(w, *more):
    """A wall at an angle, that much longer at its start and at its end."""
    (x0, d0, x1, d1), n = w.line, math.dist(w.line[:2], w.line[2:])
    (a, b), ux, ud = (more * 2)[:2], (w.line[2] - w.line[0]) / n, (w.line[3] - w.line[1]) / n
    return NS(line=[x0 - ux * a, d0 - ud * a, x1 + ux * b, d1 + ud * b], thick=w.thick)


def fitted(w, walls):
    """The shape of a wall at an angle. Where it ends at a straight wall it fills the corner, up to the far side of that wall."""
    ends, cuts, own = [0, 0], [], w.line
    for i, (end, body) in enumerate(((own[:2], own[2:]), (own[2:], own[:2]))):
        for r in walls:
            k = 1 - r[4]                                   # across this wall: down the page, or to the right
            if box(*r[:4]).distance(Point(end)) < w.thick * .75 and not r[k] <= body[k] <= r[k + 2]:
                ends[i] = w.thick
                far = [end[0] - 1e5, end[1] - 1e5, end[0] + 1e5, end[1] + 1e5]
                far[k + 2 if body[k] > r[k + 2] else k] = r[k] if body[k] > r[k + 2] else r[k + 2]
                cuts.append(box(*far))
    return strip(longer(w, *ends)).difference(unary_union(cuts)) if cuts else strip(w)


def meet(walls, lean):
    """Where a wall at an angle meets a straight one, the line of the straight one stops for it. That wall runs on."""
    more, shapes = [], [strip(longer(w, 2 * w.thick), 10) for w in lean]
    for v in (0, 1) if shapes else ():
        bands = defaultdict(list)
        for w in walls:
            if w[4] == v: bands[(w[0], w[2]) if v else (w[1], w[3])].append((w[1], w[3]) if v else (w[0], w[2]))
        for (p, q), spans in bands.items():
            for (_, a), (b, _) in zip(join(spans), join(spans)[1:]):
                sides = [LineString([(u, a), (u, b)] if v else [(a, u), (b, u)]) for u in (p, q)]
                if b - a < 4 * (q - p) + 500 and any(g.intersection(side).length > .8 * (b - a) for g in shapes for side in sides):
                    more.append((p, a, q, b, 1) if v else (a, p, b, q, 0))
    return merge(walls + more) if more else walls


def find_gaps(walls):
    """Openings: the free space past the end of a wall, up to the next wall in its way."""
    gaps = set()
    for r, v in [(r, v) for r in walls for v in (r[4], 1 - r[4])]:        # a short piece beside a corner can belong to either wall
        p, q, a, b = (r[0], r[2], r[1], r[3]) if v else (r[1], r[3], r[0], r[2])
        half = (q - p) * .5
        if b - a < 1 or v != r[4] and (b - a < half or q - p > THICK):
            continue
        on = join([((w[1], w[3]) if v else (w[0], w[2])) for w in walls if min(q, w[2] if v else w[3]) - max(p, w[0] if v else w[1]) > (q - p) * .5], 1)
        for (s, x), (y, e) in zip(on, on[1:]):
            if 350 <= y - x <= 7000 and (abs(x - b) < 2 and x - s >= half or abs(y - a) < 2 and e - y >= half):
                gaps.add((p, x, q, y, 1) if v else (x, p, y, q, 0))
    return sorted(gaps)


# ---------- openings
def clusters(segs, tol):
    """Group linework that touches. Returns bounding boxes."""
    by = defaultdict(list)
    for s in segs:
        by[s.group].append(s)
    boxes = [box(min(min(s.a[0], s.b[0]) for s in g), min(min(s.a[1], s.b[1]) for s in g), max(max(s.a[0], s.b[0]) for s in g), max(max(s.a[1], s.b[1]) for s in g)) for g in by.values()]
    if not boxes:
        return []
    u = unary_union([b.buffer(tol + .1, join_style='mitre', cap_style='square') for b in boxes])
    tree = STRtree(boxes)
    return [tuple(MultiPolygon([p for p in (boxes[i].buffer(.1) for i in tree.query(g, 'intersects'))]).bounds) for g in getattr(u, 'geoms', [u])]


def place(b, walls, gaps):
    """The opening or wall that a piece of linework sits in: (rect, direction, is it an opening)."""
    best = None
    for group, weight in ((gaps, 1.0), (walls, .6)):
        for r in group:
            v = r[4]
            p, q, a, c = (r[0], r[2], r[1], r[3]) if v else (r[1], r[3], r[0], r[2])
            s, t, x, y = (b[0], b[2], b[1], b[3]) if v else (b[1], b[3], b[0], b[2])
            if s > q + 30 or t < p - 30 or y - x < 300 or t - s > max(700, (q - p) * 3):
                continue
            over = min(c, y) - max(a, x)
            score = over / (max(c - a, y - x) if group is gaps else y - x) * weight
            if over > 250 and (not best or score > best[0]):
                best = (score, r, group is gaps, max(a, x), min(c, y))
    return best if best and best[0] > .3 else None


def find_windows(raw, walls, gaps, warn):
    out, lost = [], 0
    size = defaultdict(list)                               # windows that meet at a corner stay apart
    for g in raw.segs:
        if g.kind == 'window':
            size[g.group] += [g.a, g.b]
    down = {k for k, p in size.items() if max(y for _, y in p) - min(y for _, y in p) > max(x for x, _ in p) - min(x for x, _ in p)}
    found = [b for v in (False, True) for b in clusters([g for g in raw.segs if g.kind == 'window' and (g.group in down) == v], 60)]
    found = [b for b in found if not any(c != b and max(b[2] - b[0], b[3] - b[1]) < max(c[2] - c[0], c[3] - c[1]) and box(*c).buffer(60).contains(box(*b)) for c in found)]
    for b in found:
        hit = place(b, walls, gaps)
        if not hit:
            w, l = b[2] - b[0], b[3] - b[1]                # glass that runs from corner to corner has no wall beside it
            if THIN <= min(w, l) <= max(THICK, *(min(r[2] - r[0], r[3] - r[1]) for r in walls)) and max(w, l) > 500 and any(box(*b).buffer(80).intersects(box(*w[:4])) for w in walls):
                out.append(NS(at=[round(u) for u in b], v=int(l > w)))
            else:
                lost += 1
            continue
        _, r, is_gap, a, c = hit
        if is_gap and c - a > .6 * ((r[3] - r[1]) if r[4] else (r[2] - r[0])):
            a, c = (r[1], r[3]) if r[4] else (r[0], r[2])
        a, c = round(a), round(c)
        out.append(NS(at=[r[0], a, r[2], c] if r[4] else [a, r[1], c, r[3]], v=r[4]))
    keep = []
    for w in sorted(out, key=lambda w: -(w.at[2] - w.at[0]) * (w.at[3] - w.at[1])):
        if not any(box(*w.at).intersection(box(*k.at)).area > .2 * box(*w.at).area for k in keep):
            keep.append(w)
    if lost:
        warn.append(f'{lost} piece(s) of window linework do not sit in a wall and were left out.')
    return keep


def find_sliding(raw, gaps, taken):
    """Sliding doors: thin panels drawn along an opening, without a swing. Returns the openings they belong to as well."""
    found, used = [], []
    lines = [s for s in raw.segs if s.kind == 'door']
    runs = {i: sorted({(round((s.a[1 - i] + s.b[1 - i]) / 2), *sorted((round(s.a[i]), round(s.b[i])))) for s in lines if abs(s.a[1 - i] - s.b[1 - i]) < 2 and abs(s.a[i] - s.b[i]) > 200}) for i in (0, 1)}
    thin = {i: [(x, y, s, t) for s, x, y in g for t, x2, y2 in g if 12 <= t - s <= 90 and abs(x - x2) < 20 and abs(y - y2) < 20] for i, g in runs.items()}    # the two long sides of a panel
    for r in sorted(gaps, key=lambda r: (r[2] - r[0]) * (r[3] - r[1])):
        v, i = r[4], 1 if r[4] else 0
        area = box(*r[:4])
        if any(area.intersection(box(*t)).area > 1000 for t in taken + used):
            continue
        p, q, a, b = (r[0], r[2], r[1], r[3]) if v else (r[1], r[3], r[0], r[2])
        jambs = [s.a[i] for s in lines if abs(s.a[i] - s.b[i]) < 2 and min(s.a[1 - i], s.b[1 - i]) < p + .1 * (q - p) and max(s.a[1 - i], s.b[1 - i]) > q - .1 * (q - p)]
        a, b = round(max([a] + [u for u in jambs if a < u < a + 130])), round(min([b] + [u for u in jambs if b - 130 < u < b]))
        long, mid, leaves = b - a, (a + b) / 2, []
        for x, y, s, t in thin[i]:
            if .22 * long < y - x < 1.3 * long and y - x > 4 * (t - s) and y > a - 60 and x < b + 60 and t > p - 110 and s < q + 110:
                leaves.append(NS(x=x, y=y, m=(s + t) / 2))
        face = [k for k in leaves if not p <= k.m <= q and (k.x < a - .2 * long or k.y > b + .2 * long)]
        hidden = [k for k in leaves if p <= k.m <= q and (k.x < a - .2 * long or k.y > b + .2 * long)]
        inside = [k for k in leaves if p <= k.m <= q and k.x > a - 40 and k.y < b + 40 and k.y - k.x < .8 * long]
        kind, use = next(((n, g) for n, g in (('wall', face), ('pocket', hidden), ('panel', inside)) if g), (None, []))
        if not kind or long < 450 or kind == 'panel' and (len(use) < 2 or long < 900) or kind != 'wall' and q - p < 90:
            continue
        ends = {(k.x + k.y) / 2 < mid for k in use}
        double = len(ends) == 2 and (kind != 'panel' or len(use) >= 4)
        first = sum((k.x + k.y) / 2 - mid for k in use) <= 1
        front = use[0] if kind != 'panel' else max(use, key=lambda k: k.y - a if (k.x + k.y) / 2 < mid else b - k.x)
        more = front.m > (p + q) / 2 + 1
        found.append(NS(v=v, band=(p, q), a=a, b=b, swing=('right' if more else 'left') if v else ('down' if more else 'up'), first=first, gap=r, double=double, slide=kind, fold=False))
        used.append(r[:4])
    return found


def find_folding(raw, gaps, taken):
    """Folding doors: leaves drawn in a zigzag along an opening, as single lines or thin rectangles."""
    found = []
    lines = [s for s in raw.segs if s.kind == 'door']
    for r in gaps:
        v, i = r[4], 1 if r[4] else 0
        p, q, a, b = (r[0], r[2], r[1], r[3]) if v else (r[1], r[3], r[0], r[2])
        if b - a < 450 or any(box(*r[:4]).intersection(box(*t)).area > 1000 for t in taken):
            continue
        jambs = [s.a[i] for s in lines if abs(s.a[i] - s.b[i]) < 2 and min(s.a[1 - i], s.b[1 - i]) < p + .1 * (q - p) and max(s.a[1 - i], s.b[1 - i]) > q - .1 * (q - p)]
        a, b = round(max([a] + [u for u in jambs if a < u < a + 130])), round(min([b] + [u for u in jambs if b - 130 < u < b]))
        long, leaves = b - a, []
        for s in lines:                                    # u along the wall, t across it
            (u0, t0), (u1, t1) = sorted(((s.a[i], s.a[1 - i]), (s.b[i], s.b[1 - i])))
            n = math.hypot(u1 - u0, t1 - t0)
            if n < 150 or n > .8 * long or not .17 < abs(t1 - t0) / n < .9995 or u0 < a - 90 or u1 > b + 90 or min(t0, t1) < p - .8 * long or max(t0, t1) > q + .8 * long:
                continue
            k = next((k for k in leaves if k.up == (t1 > t0) and abs(k.n - n) < 45 and math.hypot(k.u0 - u0, k.t0 - t0) < 75 and math.hypot(k.u1 - u1, k.t1 - t1) < 75), None)
            if k: k.u0, k.t0, k.u1, k.t1 = [(x + y) / 2 for x, y in zip((k.u0, k.t0, k.u1, k.t1), (u0, t0, u1, t1))]    # the other side of the leaf
            else: leaves.append(NS(u0=u0, t0=t0, u1=u1, t1=t1, n=n, up=t1 > t0))
        leaves.sort(key=lambda k: k.u0 + k.u1)
        stacks = []
        for k in leaves:
            o = stacks[-1][-1] if stacks else None
            if o and o.up != k.up and abs(o.n - k.n) < .15 * o.n + 20 and math.hypot(k.u0 - o.u1, k.t0 - o.t1) < 110: stacks[-1].append(k)
            else: stacks.append([k])
        stacks = [g for g in stacks if len(g) > 1]
        ends = [(g[0].u0 - a, b - g[-1].u1) for g in stacks]
        if not stacks or len(stacks) > 2 or min(min(e) for e in ends) > 150:
            continue
        mid = (p + q) / 2
        deep = [sum((k.t0 + k.t1) / 2 - mid for k in g) / len(g) for g in stacks]
        if abs(sum(deep)) < 25 * len(deep):                # drawn evenly about the wall: the first corner decides
            deep = [(g[0].t1 - g[0].t0) for g in stacks]
        more = sum(deep) > 0
        whole = len(stacks) == 1 and max(ends[0]) < 150    # shut, or nearly: it does not show where the leaves stack
        double = len(stacks) == 2 and ends[0][0] < 150 and ends[1][1] < 150
        found.append(NS(v=v, band=(p, q), a=a, b=b, swing=('right' if more else 'left') if v else ('down' if more else 'up'), first=ends[0][0] <= ends[0][1], gap=r, double=double, slide=None,
                        fold=True, sure=not whole, leaves=sum(map(len, stacks))))
    return found


def leaves(raw):
    """A function that gives the lines drawn from the hinge of a swing to one of its ends."""
    spots = defaultdict(list)
    for s in raw.segs:
        if 400 < math.dist(s.a, s.b) < 1700:
            for a, b in ((s.a, s.b), (s.b, s.a)):
                spots[round(a[0] / 100), round(a[1] / 100)].append((a, b, s))

    def leaf(k, end):
        x, y = round(k.c[0] / 100), round(k.c[1] / 100)
        return [s for i in (-1, 0, 1) for j in (-1, 0, 1) for a, b, s in spots.get((x + i, y + j), ()) if s.kind == k.kind and math.dist(a, k.c) < 45 and math.dist(b, end) < 45]
    return leaf


def chains(raw):
    """Swings drawn as many short lines: every run of lines that bends evenly becomes an arc as well."""
    lines = [s for s in raw.segs if s.kind in ('door', 'other', 'wall') and 20 < math.dist(s.a, s.b) < 450]
    ends = defaultdict(list)
    for i, s in enumerate(lines):
        for p in (s.a, s.b): ends[round(p[0] / 4), round(p[1] / 4)].append((i, p))

    def after(i, p):                                       # the only other line that starts where this one ends
        x, y = round(p[0] / 4), round(p[1] / 4)
        got = {j for u in (-1, 0, 1) for v in (-1, 0, 1) for j, q in ends.get((x + u, y + v), ()) if j != i and math.dist(p, q) < 3 and lines[j].kind == lines[i].kind}
        return min(got) if len(got) == 1 else None

    def bend(a, b, c):
        return (math.degrees(math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0])) + 180) % 360 - 180
    seen, leaf = set(), leaves(raw)
    for i, s in enumerate(lines):
        if i in seen: continue
        seen.add(i)
        pts, side = [s.a, s.b], None
        for _ in (0, 1):                                   # on from its end, then from its start
            at = i
            while len(pts) < 80 and (j := after(at, pts[-1])) is not None and j not in seen:
                far = max((lines[j].a, lines[j].b), key=lambda q: math.dist(q, pts[-1]))
                t = bend(pts[-2], pts[-1], far)
                if not 1 < abs(t) < 32 or side and side * t < 0 or not .6 < math.dist(pts[-1], far) / math.dist(pts[-2], pts[-1]) < 1.7: break
                side = 1 if t > 0 else -1
                pts.append(far); seen.add(j); at = j
            pts.reverse(); side = side and -side
        if len(pts) < 5: continue
        a, b, d = pts[0], pts[len(pts) // 2], pts[-1]
        n = 2 * (a[0] * (b[1] - d[1]) + b[0] * (d[1] - a[1]) + d[0] * (a[1] - b[1]))
        if abs(n) < 1: continue
        u, v, w = (p[0] ** 2 + p[1] ** 2 for p in (a, b, d))
        c = (u * (b[1] - d[1]) + v * (d[1] - a[1]) + w * (a[1] - b[1])) / n, (u * (d[0] - b[0]) + v * (a[0] - d[0]) + w * (b[0] - a[0])) / n
        r = math.dist(c, a)
        if not 450 <= r <= 1600 or any(abs(math.dist(c, p) - r) > max(4, .01 * r) for p in pts) or any(math.dist(k.c, c) < 40 and abs(k.r - r) < 40 for k in raw.arcs): continue
        k = NS(c=c, p=a, q=d, r=r, kind=s.kind, group=s.group, made=True, part=not 60 <= sum(abs(bend(*q)) for q in zip(pts, pts[1:], pts[2:])) * (len(pts) - 1) / (len(pts) - 2) <= 100)
        if bool(leaf(k, a)) != bool(leaf(k, d)): raw.arcs.append(k)      # without a leaf it is something else that is round


def without_round_things(raw):
    """A door can be drawn half open or wide open. Then its curve is a swing only when a leaf stands at one end of it: a rug or a basin has none."""
    leaf = leaves(raw)
    raw.arcs = [k for k in raw.arcs if not k.part or bool(leaf(k, k.p)) != bool(leaf(k, k.q))]


def leaves_alone(raw, gaps, taken):
    """Doors drawn as a leaf only, without a swing: a line as long as the opening is wide, from one of its corners into a room."""
    found, lines = [], [s for s in raw.segs if s.kind == 'door' and math.dist(s.a, s.b) > 400]
    for r in gaps:
        v, i = r[4], 1 if r[4] else 0
        p, q, a, b = (r[0], r[2], r[1], r[3]) if v else (r[1], r[3], r[0], r[2])
        if any(box(*r[:4]).intersection(box(*t)).area > 1000 for t in taken): continue
        hits = {}
        for s in lines:
            n = math.dist(s.a, s.b)
            for h, e in ((s.a, s.b), (s.b, s.a)):
                if not p - 60 <= h[1 - i] <= q + 60: continue
                deep = e[1 - i] - (q if e[1 - i] > (p + q) / 2 else p)
                if abs(deep) < .35 * n: continue           # it lies in the wall
                for first, near in ((True, h[i] - a), (False, b - h[i])):
                    if -80 <= near <= 110 and 450 <= n <= 1600: hits.setdefault((first, deep > 0), []).append((n, near))
        for more in (True, False):
            one, two = hits.get((True, more)), hits.get((False, more))
            pick = None
            if one and two and all(any(.8 * (b - a) < 2 * (n + near) < 1.12 * (b - a) for n, near in g) for g in (one, two)): pick = True, True
            else: pick = next(((g is one, False) for g in (one, two) if g and any(.85 * (b - a) < n + near < 1.08 * (b - a) for n, near in g)), None)
            if pick:
                found.append(NS(v=v, band=(p, q), a=a, b=b, swing=('right' if more else 'left') if v else ('down' if more else 'up'), first=pick[0], gap=r, double=pick[1], slide=None, fold=False))
                break
    return found


def glass_among_walls(raw):
    """Windows on the layer of the walls: lines along the middle of a wall, between two ends of it. Beside them the wall has no such lines,
    or the lines of its layers, such as brick and insulation, which are the same at both ends of the wall and stop at the window."""
    segs = [s for s in raw.segs if s.kind == 'wall']
    both, _ = axis_lines(segs)
    marks = ([], [])
    pairs = [paired(lines) for lines in both]
    thick = deep(*both, [(a, p, b, q, 0) for a, b, p, q in pairs[0]] + [(p, a, q, b, 1) for a, b, p, q in pairs[1]])
    for v, (lines, cross) in enumerate((both, both[::-1])):
        spots = sorted(lines)
        on = lambda p, x, y: any(a <= x + 3 and b >= y - 3 for a, b in lines.get(p, ()))
        whole = defaultdict(list)                          # the parts of each wall with only its two faces
        for a, b, p, q in pairs[v] + [(r[v], r[v + 2], r[1 - v], r[3 - v]) for r in thick if r[4] == v]: whole[p, q].append((a, b))
        for (p, q), spans in whole.items():
            if q - p < 60: continue
            inner = [(t, a, b) for t in spots[bisect.bisect(spots, p + .1 * (q - p)):bisect.bisect(spots, q - .1 * (q - p))] for a, b in lines[t]]
            layers = lambda a, b: {t for t, c, d in inner if c <= a + 3 and d >= b - 3}
            first, last, deepest = min(a for a, _ in spans), max(b for _, b in spans), 1.2 * (q - p)
            built = [k for k in (layers(first + deepest, first + deepest + 1), layers(last - deepest - 1, last - deepest)) if k]
            for x, y in {(a, b) for _, a, b in inner if 350 <= b - a <= 7000}:
                beside = lambda a, b: on(p, a, b) and on(q, a, b) and not any(c < b - 3 and d > a + 3 for _, c, d in inner)
                capped = all(any(abs(u - w) < 4 and any(a <= p + .1 * (q - p) and b >= q - .1 * (q - p) for a, b in cross[w]) for w in cross) for u in (x, y))
                faced = on(p, x, y) and on(q, x, y)
                bare = not any(a < y - 3 and b > x + 3 for f in (p, q) for a, b in lines.get(f, ()))
                stops = lambda: layers(x - 100, x) in built and layers(x - 100, x) == layers(y, y + 100) != layers(x, y) and not any(c < u - 3 and d > u + 3 for _, c, d in inner for u in (x, y))
                layered = built and all(on(f, *e) for f in (p, q) for e in ((x - 100, x), (y, y + 100))) and stops()
                if (beside(x - 100, x) and beside(y, y + 100) or layered) and capped and (faced or bare):    # not closed off: a thinner wall between two thick ends
                    marks[v].append((x, y, p + .05 * (q - p), q - .05 * (q - p)))
    n = 0
    for s in segs:
        if not level(s): continue
        v = int(abs(s.a[1] - s.b[1]) > abs(s.a[0] - s.b[0]))
        (a, b), t = sorted((s.a[v], s.b[v])), (s.a[1 - v] + s.b[1 - v]) / 2
        if any(x - 5 <= a and b <= y + 5 and p < t < q or x - 150 <= a <= x + 5 and y - 5 <= b <= y + 150 and (a < x - 5 or b > y + 5) and (p - 170 < t < p - 20 or q + 20 < t < q + 170)
               for x, y, p, q in marks[v]): s.kind = 'window'                                                 # the glass, or a sill that reaches past it
    return sum(map(len, marks)) and len({(v, x, y, p) for v in (0, 1) for x, y, p, _ in marks[v]})


def glass_among_doors(raw, gaps):
    """Windows on the layer of the doors: a line along the middle of an opening, from end to end, where no leaf and no swing stands."""
    lines = [s for s in raw.segs if s.kind == 'door']
    n = 0
    for g in gaps:
        area, i = box(*g[:4]).buffer(5), 1 if g[4] else 0
        p, q, a, b = g[1 - i], g[3 - i], g[i], g[i + 2]
        near = [s for s in lines if area.intersects(LineString([s.a, s.b]))]
        own = [s for s in near if area.contains(LineString([s.a, s.b]))]
        if any(area.buffer(60).contains(Point(k.c)) for k in raw.arcs) or any(math.dist(s.a, s.b) > 400 for s in near if s not in own): continue
        if any(p + .1 * (q - p) < min(s.a[1 - i], s.b[1 - i]) and max(s.a[1 - i], s.b[1 - i]) < q - .1 * (q - p) and abs(s.a[i] - s.b[i]) > .95 * (b - a) for s in own):
            n += 1
            for s in own: s.kind = 'window'
    return n


def doors_among_walls(raw):
    """Doors on the layer of the walls: their leaves are no walls."""
    leaf = leaves(raw)
    for k in raw.arcs:
        if k.kind == 'wall' and 450 <= k.r <= 1600:
            one, two = leaf(k, k.p), leaf(k, k.q)
            if bool(one) != bool(two):                     # with a line across the opening too, it is not clear which is which
                k.kind = 'door'
                for s in one + two: s.kind = 'door'


def find_doors(raw, walls, gaps, windows, warn):
    found = []
    leaf = leaves(raw)
    for k in raw.arcs:
        if not 450 <= k.r <= 1600 or k.kind not in ('door', 'other', 'wall'):
            continue
        best = None
        for shut, open_ in ((k.p, k.q), (k.q, k.p)):
            v = abs(shut[1] - k.c[1]) > abs(shut[0] - k.c[0])
            i = 1 if v else 0
            if abs(shut[1 - i] - k.c[1 - i]) > .12 * k.r:
                continue                                   # this side is not straight across or down
            a, b = sorted((k.c[i], shut[i]))
            seen = bool(leaf(k, open_)) - bool(leaf(k, shut))          # an open door is drawn with its leaf in the room, not in the wall
            open_only = k.kind != 'door' and (k.part or k.made)              # less like a door, so only where the wall is open: next door has doors too
            for group, weight in ((gaps, 1.0), (() if open_only else walls, .5)):
                for r in group:
                    if r[4] != v:
                        continue
                    p, q, x, y = (r[0], r[2], r[1], r[3]) if v else (r[1], r[3], r[0], r[2])
                    off = max(p - k.c[1 - i], k.c[1 - i] - q, 0)
                    over = min(b, y) - max(a, x)
                    score = over / (b - a) * (weight if group is walls or y - x < 2.4 * (b - a) else .4) - off / 400 + seen - (q - p) / 1e5      # of two walls that fit, the thinner
                    if off <= 150 and over > .6 * (b - a) and (not best or score > best[0]):
                        best = (score, r, v, a, b, shut, open_)
        if best is None and k.kind == 'door':              # no wall on either side to measure: assume a 100 mm wall
            for shut, open_ in ((k.p, k.q), (k.q, k.p)):
                v = abs(shut[1] - k.c[1]) > abs(shut[0] - k.c[0])
                i = 1 if v else 0
                a, b = sorted((k.c[i], shut[i]))
                ends = [any(box(*w[:4]).buffer(60).contains(Point((k.c[0], u) if v else (u, k.c[1]))) for w in walls) for u in (a, b)]
                if all(ends) and abs(shut[1 - i] - k.c[1 - i]) <= .12 * k.r:
                    m = round(k.c[1 - i])
                    best = (0, (m - 50, round(a), m + 50, round(b), 1) if v else (round(a), m - 50, round(b), m + 50, 0), v, a, b, shut, open_)
                    break
        if best:
            _, r, v, a, b, shut, open_ = best
            i = 1 if v else 0
            side = open_[1 - i] - k.c[1 - i]
            found.append(NS(v=v, band=(r[0], r[2]) if v else (r[1], r[3]), a=round(a), b=round(b), swing=('right' if side > 0 else 'left') if v else ('down' if side > 0 else 'up'),
                            first=k.c[i] < shut[i], gap=r, double=False, slide=None, fold=False))
        elif k.kind == 'door':
            warn.append(f'A door swing near {round(k.c[0])}, {round(k.c[1])} (drawing position in mm) does not meet a wall and was left out.')
    out = []
    for d in sorted(found, key=lambda d: (d.v, d.band, d.a)):
        o = out[-1] if out else None
        if o and (o.v, o.band) == (d.v, d.band):
            if d.a < o.b - 100:
                continue                                   # the same door drawn twice
            if d.a - o.b < 150 and o.first and not d.first and o.swing == d.swing and not o.double:
                o.b, o.double = d.b, True
                continue
        out.append(d)
    def spot(d):
        return [d.band[0], d.a, d.band[1], d.b] if d.v else [d.a, d.band[0], d.b, d.band[1]]
    folding = find_folding(raw, gaps, [spot(d) for d in out] + [w.at for w in windows])
    out += folding
    place_of = lambda ds: '; '.join(f'{(d.gap[0] + d.gap[2]) / 2:.0f}, {(d.gap[1] + d.gap[3]) / 2:.0f}' for d in ds) + ' (drawing position in mm)'
    if any(not d.sure for d in folding):
        warn.append('Folding door(s) are drawn shut, near ' + place_of([d for d in folding if not d.sure]) + '. Check the end they stack to (hinge) and the side (swing).')
    if any(d.leaves > (4 if d.double else 2) for d in folding):
        warn.append('Folding door(s) with more leaves than the tour can show, near ' + place_of([d for d in folding if d.leaves > (4 if d.double else 2)]) + '. They get two leaves on each side that folds.')
    sliding = find_sliding(raw, gaps, [spot(d) for d in out] + [w.at for w in windows])
    out += sliding
    if sliding:
        warn.append(f'{len(sliding)} door(s) without a swing were read as sliding doors, near ' + place_of(sliding) + '. Check slide, and the end (hinge) and side (swing).')
    bare_leaf = leaves_alone(raw, gaps, [spot(d) for d in out] + [w.at for w in windows])
    out += bare_leaf
    if bare_leaf:
        warn.append(f'{len(bare_leaf)} door(s) are drawn as a leaf without a swing, near ' + place_of(bare_leaf) + '. Check that they are swinging doors.')
    for d in out:
        d.at = spot(d)
        d.hinge = None if d.double else (('top', 'bottom') if d.v else ('left', 'right'))[0 if d.first else 1]
    doors = [d for d in out if not any(box(*d.at).intersection(box(*w.at)).area > .5 * box(*d.at).area for w in windows)]
    if len(doors) < len(out):
        warn.append(f'{len(out) - len(doors)} door(s) are drawn on top of a window. The window was kept.')
    bare = []
    for b in clusters([s for s in raw.segs if s.kind == 'door'], 30):
        hit = place(b, [], gaps)
        if hit and not any(box(*hit[1][:4]).buffer(150).intersects(box(*d.at)) for d in doors):
            bare.append(hit[1])
    if bare:
        warn.append(f'{len(bare)} opening(s) have door linework without a swing and were left as open gaps, near ' + '; '.join(f'{(r[0] + r[2]) / 2:.0f}, {(r[1] + r[3]) / 2:.0f}' for r in bare) + ' (drawing position in mm). If they are sliding or folding doors, add them with slide: wall, pocket or panel, or fold: true.')
    return doors


# ---------- rooms

# Rooms that get a tiled floor from their name. editor/rooms.js has the same words
WET = re.compile(r'bath|toilet|\bwc\b|shower|en-?suite|laundry|wash|restroom|powder', re.I)


def parts(g):
    return [p for p in getattr(g, 'geoms', [g]) if p.geom_type == 'Polygon' and p.area > 1]


def filled(g):
    return unary_union([Polygon(p.exterior) for p in getattr(g, 'geoms', [g]) if p.geom_type == 'Polygon'])


def square(poly):
    """Corner points without the ones in the middle of a straight side."""
    pts = [(round(x), round(y)) for x, y in poly.exterior.coords[:-1]]
    pts = [p for i, p in enumerate(pts) if p != pts[i - 1]]
    return [p for i, p in enumerate(pts) if (p[0] - pts[i - 1][0]) * (pts[(i + 1) % len(pts)][1] - p[1]) != (p[1] - pts[i - 1][1]) * (pts[(i + 1) % len(pts)][0] - p[0])]


def rectangles(poly, most=6):
    """Cover a room with few large rectangles, the largest first."""
    out, left = [], poly
    while len(out) < most and left.area > 2e5:
        points = [p for g in parts(left) for ring in (g.exterior, *(h if len(h.coords) < 14 else box(*h.bounds).exterior for h in g.interiors)) for p in ring.coords]   # a booth or a core leaves a hole
        xs, ys = sorted({round(x) for x, _ in points}), sorted({round(y) for _, y in points})
        if len(xs) * len(ys) > 2500:
            break
        ok = [[left.contains(Point((a + b) / 2, (c + d) / 2)) for a, b in zip(xs, xs[1:])] for c, d in zip(ys, ys[1:])]
        best, high = None, [0] * len(xs)
        for j, row in enumerate(ok):                       # largest rectangle of free cells
            high = [h + 1 if f else 0 for h, f in zip(high, row)]
            for i in range(len(row)):
                low = high[i]
                for n in range(i, len(row)):
                    low = min(low, high[n])
                    if not low:
                        break
                    r = (xs[i], ys[j - low + 1], xs[n + 1], ys[j + 1])
                    s = (r[2] - r[0]) * (r[3] - r[1])
                    if not best or s > best[0]:
                        best = (s, r)
        if not best or best[0] < 2e5 or min(best[1][2] - best[1][0], best[1][3] - best[1][1]) < 150:
            break
        out.append(list(best[1]))
        left = left.difference(box(*best[1])).buffer(0)
        left = unary_union(parts(left))
    return out


def divide(poly, names):
    """Cut an open-plan space between its room names, at a corner of the space where there is one."""
    if len(names) < 2:
        return [(poly, names[0] if names else None)]
    best = None
    for i in (0, 1):
        s = sorted(names, key=lambda n: n.at[i])
        for a, b in zip(s, s[1:]):
            if not best or b.at[i] - a.at[i] > best[0]:
                best = (b.at[i] - a.at[i], i, a.at[i], b.at[i])
    _, i, a, b = best
    mid = (a + b) / 2
    corners = [p[i] for g in parts(poly) for p in g.exterior.coords if a + 300 < p[i] < b - 300]
    cut = round(min(corners, key=lambda u: abs(u - mid)) if corners else mid)
    x0, y0, x1, y1 = poly.bounds
    halves = (box(x0, y0, cut, y1), box(cut, y0, x1, y1)) if i == 0 else (box(x0, y0, x1, cut), box(x0, cut, x1, y1))
    return [r for h, part in zip(halves, ([n for n in names if n.at[i] <= cut], [n for n in names if n.at[i] > cut])) for r in divide(poly.intersection(h), part)]


def room_name(s):
    loud = s.isupper()
    s = re.sub(r'(?<=[^\W\d])\s*/\s*(?=[^\W\d])', ' and ', s)
    number = re.match(r'\D*[^\W\d]\s+\d{1,3}[a-z]?(?=\s*$|\s+[-–]\s|\s*\()', s, re.I)   # Office 5 and Office 101, but not Office 5 x 4 m or Office 2700
    s = (number[0] if number else re.split(r'\s[-–]\s|\(|\s\d', s)[0]).strip(' .:-')
    if not ROOMY.search(s) or len(s) > 32 or re.search(r'[/|_@#=]|[a-z]\d' + ('' if number else r'|\d{3}'), s, re.I) and not re.search(r'#\s?\d$', s) or re.search(r'\d\s*(m|mm|cm|ft|sq)|m²|[\'"]|scale|floor plan|^(up|dn|down|ref|typ|sqm|sf|north)$', s, re.I):
        return None
    return s.capitalize() if loud and len(s) > 3 else s


# The second line of a name, such as Room under Living. A finish or a size under a name is none
SECOND = re.compile(r'(and|&|room|area|space|hall|kitchen|bedroom|bathroom|bath|suite|office|closet|wardrobe|toilet|lobby|terrace|balcony|store|dining)\b', re.I)
NUMBER = re.compile(r'\d{1,3}[a-z]?', re.I)
PLAIN = re.compile(r'room|area|space', re.I)                 # no name by itself, so also under Dining or Kitchen


def continues(a, b):
    """Are these two lines, one under the other, one name?"""
    a, b = a.strip(), b.strip()
    if not ROOMY.search(a) or re.search(r'\d', a): return False
    if NUMBER.fullmatch(b): return bool(room_name(a))
    if not room_name(b): return False
    return bool(re.search(r'(\band|&|/|-)$', a, re.I)) or bool(PLAIN.fullmatch(b)) and not PLAIN.fullmatch(a.split()[-1]) or bool(SECOND.match(b)) and not SECOND.fullmatch(a.split()[-1])


def name_of(lines):
    """The name in a text of several lines: not the number above it, nor the area below it."""
    lines = [q.strip() for q in lines if q.strip()] or ['']
    i = next((i for i, q in enumerate(lines) if ROOMY.search(q)), 0)
    if any(not re.fullmatch(r'[a-z]{0,2}[-. ]?[\d.\-]+[a-z]?', q, re.I) for q in lines[:i]): i = 0
    s = lines[i]
    for q in lines[i + 1:]:
        if not continues(s, q): break
        s += ' ' + q
    return s


def stacked(names):
    """Names written on two lines as two texts, one just under the other."""
    out = list(names)
    for n in sorted(names, key=lambda n: n.at[1]):
        if not any(n is q for q in out) or not ROOMY.search(n.text): continue
        while True:
            under = [q for q in out if q is not n and abs(q.high - n.high) < .1 * n.high and .8 * n.high < q.at[1] - (last := getattr(n, 'last', n.at))[1] < 2.3 * n.high and abs(q.at[0] - last[0]) < .4 * n.high * max(len(q.text), len(n.text))]
            if len(under) != 1 or not continues(n.text, under[0].text): break
            q = under[0]
            out = [k for k in out if k is not q]
            n.text, n.last, n.at = n.text + ' ' + q.text, q.at, ((n.at[0] + q.at[0]) / 2, (n.at[1] + q.at[1]) / 2)
    return out


def screened(g, glass):
    """Cut an open space along partitions that run from side to side. A gap as wide as a door does not join two rooms."""
    door = 1100
    screens = []
    for v in (0, 1):
        rows = defaultdict(list)
        for q in glass:
            if (q[0] == q[2]) == bool(v):
                rows[q[0] if v else q[1]].append((q[1], q[3]) if v else (q[0], q[2]))
        for p, spans in rows.items():
            screens += [(v, p, a, b) for a, b in join(spans, door)]
    line = lambda v, p, a, b: LineString([(p, a), (p, b)] if v else [(a, p), (b, p)])
    lines = []
    for v, p, a, b in screens:                             # each end reaches the wall or partition ahead of it, across a doorway
        stops = unary_union([g.boundary] + [line(*s) for s in screens if s[0] != v])
        for side in (-1, 1):
            end = a if side < 0 else b
            hit = line(v, p, *sorted((end - 60 * side, end + door * side))).intersection(stops)
            reach = min((max(0, side * (q - end)) for h in getattr(hit, 'geoms', [hit]) if not h.is_empty for q in h.bounds[v::2]), default=0)
            a, b = (a - reach - 60, b) if side < 0 else (a, b + reach + 60)
        lines.append(line(v, p, a, b).buffer(.4, cap_style='flat'))
    cut = [p.buffer(1, join_style='mitre').buffer(-1, join_style='mitre') for p in parts(g.difference(unary_union(lines)))] if lines else []
    cut = [p for p in cut if p.area > 8e5]
    return cut if len(cut) > 1 else [g]


def find_rooms(raw, outline, solid, warn, glass=()):
    floor = outline.difference(solid).buffer(-25, join_style='mitre').buffer(25, join_style='mitre')
    spaces = sorted((g for g in getattr(floor, 'geoms', [floor]) if g.area > 8e5), key=lambda g: (round(g.bounds[1] / 2000), g.bounds[0]))
    names = []
    for n in raw.names:
        t = room_name(n.text)
        if t and outline.contains(Point(n.at)):
            names.append(NS(text=t, at=n.at))
    out, used = [], Counter()
    spaces = [p for g in spaces for p in (screened(g, glass) if sum(g.contains(Point(n.at)) for n in names) > 1 else [g])]
    for n in names:                                        # a name written across a partition goes to the room beside it that has none
        at = Point(n.at)
        beside = [] if any(g.contains(at) for g in spaces) else [g for g in spaces if g.distance(at) < 60 and not any(g.contains(Point(q.at)) for q in names)]
        if beside:
            spot = max(beside, key=lambda g: g.area).representative_point()
            n.at = (spot.x, spot.y)
    for g in spaces:
        here = []
        for n in names:
            if g.contains(Point(n.at)) and not any(math.dist(n.at, h.at) < 700 for h in here):
                here.append(n)
        if len(here) > 1:
            warn.append('One open space holds ' + ', '.join(n.text for n in here) + '. It was cut between the names in a straight line. Check where each one ends.')
        for part, n in divide(g, here[:8]):
            body = max(parts(part) or [part], key=lambda g: g.area).simplify(15)
            ring = square(body) if body.geom_type == 'Polygon' else []
            slant = any(min(abs(p[0] - ring[i - 1][0]), abs(p[1] - ring[i - 1][1])) > 60 for i, p in enumerate(ring))
            rects = rectangles(part) if not slant else [list(map(round, body.bounds))]
            if not rects:
                continue
            name = n.text if n else 'Room'
            used[name] += 1
            out.append(NS(name=name, rects=rects, shape=ring if slant else None, named=bool(n)))
    taken, again = set(), []                               # every room needs its own name. Numbers in the drawing come first
    for r in out:
        if r.name not in taken and (used[r.name] == 1 or re.search(r'\s\d{1,3}[a-z]?$', r.name, re.I)):
            taken.add(r.name)
        else:
            again.append(r)
    for r in again:
        base = re.sub(r'\s+\d{1,3}[a-z]?$', '', r.name, flags=re.I)
        r.name = next(q for q in (f'{base} {n}' for n in range(1, 1000)) if q not in taken)
        taken.add(r.name)
    blank = sum(not r.named for r in out)
    if blank:
        warn.append(f'{blank} room(s) have no name in the drawing. They are called Room in the file.')
    return out


# ---------- furniture
def find_items(raw, outline, solid):
    items, unknown, taken = [], [], set()
    inside = outline.buffer(50)

    def side(b, sides):
        """The way an item faces: away from the side nearest to a wall."""
        x0, y0, x1, y1 = b
        edge = dict(up=[(x0, y1), (x1, y1)], down=[(x0, y0), (x1, y0)], left=[(x1, y0), (x1, y1)], right=[(x0, y0), (x0, y1)])
        return min(sides, key=lambda s: round(LineString(edge[s]).distance(solid), -1))

    for k in raw.blocks:
        odd = k.turn - 90 * round(k.turn / 90)                # furniture at an angle is read as if it stood straight, then turned
        if abs(odd) > 2:
            c, s, o = math.cos(math.radians(odd)), math.sin(math.radians(odd)), k.at_mm
            lay = lambda p: (o[0] + (p[0] - o[0]) * c - (p[1] - o[1]) * s, o[1] + (p[0] - o[0]) * s + (p[1] - o[1]) * c)
            k.pts = [lay(p) for p in k.pts]
            xs, ys = [p[0] for p in k.pts], [p[1] for p in k.pts]
            x, d = (min(xs) + max(xs)) / 2 - o[0], (min(ys) + max(ys)) / 2 - o[1]
            x, d = x * c + d * s - x, -x * s + d * c - d   # its middle stays where it is
            k.pts = [(p[0] + x, p[1] + d) for p in k.pts]
            k.angle = round(-odd, 1)
        before = len(items)
        xs, ys = [p[0] for p in k.pts], [p[1] for p in k.pts]
        b = [round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys))]
        w, l = b[2] - b[0], b[3] - b[1]
        if not inside.contains(box(*b).centroid) or max(w, l) > 6000:
            continue
        if any(s.kind in ('wall', 'ignore') for s in raw.segs[k.first:k.last]):
            continue
        own = re.match(r'([A-Z_]+?)_(\d+)X(\d+)', k.name)
        if own and own[1].lower() in SYMBOLS:              # drawn by this kit: the name has the exact size
            kind, t = own[1].lower(), round(k.turn / 90) % 4
            w, l = (int(own[3]), int(own[2])) if t % 2 else (int(own[2]), int(own[3]))
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            at = k.at_mm
            b = [round(at[0] - w / 2), round(at[1] - l / 2), round(at[0] + w / 2), round(at[1] + l / 2)]
            items.append(NS(type=kind, at=b, face=('down', 'right', 'up', 'left')[t]))
            if hasattr(k, 'angle'): items[-1].angle = k.angle
            look = re.search(r'_M_([A-Z0-9_]+?)(?:\$|$)', k.name)      # the model it is shown with
            other = look and look[1].endswith('_FLIPPED')      # as its mirror image
            look = look and (look[1][:-8] if other else look[1])
            look = look.lower() if look and look.lower() in LIBRARY else 'dining_chair' if kind == 'chair' else None
            items[-1].extra = (', seats: 0' if re.search(r'X\d+_0(_|\$|$)', k.name) and kind in ('table', 'bar') else '') + (f', model: {look}' if look else '') + (', flipped: true' if look and other else '')
            if kind == 'shower': items[-1].extra += showers.written(k.name.upper())
            if kind in ('tub', 'basin'): items[-1].extra += tubs.written(k.name.upper())
            if re.search(r'_J[0-9A-F]{8}', k.name): items[-1].extra += cabinets.noted(k.note, {*LIBRARY, *cabinets.BOARDS})      # runs joined around a corner
            for key, word in (('UNITS', 'model'), ('ABOVE', 'above')):
                row = re.search(rf'_{key}-([A-Z0-9_-]+?)(?=_ABOVE-|\$|$)', k.name)
                row = [u.lower() for u in row[1].split('-')] if row else []
                row = [cabinets.written(u) for u in row]
                if row and all(n in LIBRARY or n in cabinets.BOARDS or n.isdigit() for n, _ in row): items[-1].extra += f', {word}: [{", ".join(u for _, u in row)}]'
            taken.add(k.group)
            continue
        if min(w, l) < 100:
            continue
        words = re.sub(r'[-_.$|*\d]+', ' ', k.name.lower())
        kind = next((t for t, r in THINGS if re.search(r, words)), 'unknown')
        if kind is None:
            taken.add(k.group)
            continue
        if kind == 'unknown':
            unknown.append((k.name, b)); taken.add(k.group)
            continue
        taken.add(k.group)
        along = ('left', 'right') if w > l else ('up', 'down')      # facing along the long side (beds, toilets)
        wide = ('up', 'down') if w > l else ('left', 'right')       # facing across it (sofas, cupboards)
        if kind == 'tub':
            items.append(NS(type='box', at=b, face=None, extra=', height: 560, material: white'))
        elif kind == 'plant':
            items.append(NS(type='plant', at=b, face=None))
        elif kind in ('table', 'coffee_table'):
            items.append(NS(type=kind, at=b, face='down' if w >= l else 'right'))
        else:
            items.append(NS(type=kind, at=b, face=side(b, along if kind in ('bed', 'wc') else ('up', 'down', 'left', 'right') if .8 < w / l < 1.25 else wide)))
        if hasattr(k, 'angle') and len(items) > before: items[-1].angle = k.angle
    loose = [s for s in raw.segs if s.kind == 'furniture' and s.group not in taken]
    for b in clusters(loose, 20):
        if min(b[2] - b[0], b[3] - b[1]) >= 300 and max(b[2] - b[0], b[3] - b[1]) < 6000 and inside.contains(box(*b).centroid):
            unknown.append(('linework', [round(v) for v in b]))
    seen, out = [], []
    for i in items:
        if not any(box(*i.at).intersection(box(*s)).area > .7 * box(*i.at).union(box(*s)).area for s in seen):
            seen.append(i.at); out.append(i)
    return out, [(n, b) for n, b in unknown if not any(box(*s).intersects(box(*b).centroid) for s in seen)]


def find_dims(raw, outline, warn):
    x0, y0, x1, y1 = outline.bounds
    out, odd, seen = [], 0, set()
    for k in raw.dims:
        t = k.angle % 180
        v = abs(t - 90) < .5
        if not v and min(t, 180 - t) > .5:                 # at an angle: kept when it measures from point to point
            p, q = (tuple(map(round, u)) for u in (k.p, k.q))
            mm = math.dist(p, q)
            if mm > 50 and abs((math.degrees(math.atan2(p[1] - q[1], q[0] - p[0])) - t + 90) % 180 - 90) < 1 and outline.buffer(100).contains(LineString([p, q])) and (p, q) not in seen:
                seen.add((p, q))
                c, s = (q[0] - p[0]) / mm, (q[1] - p[1]) / mm
                out.append(NS(between=(*p, *q), offset=round((k.line[1] - p[1]) * c - (k.line[0] - p[0]) * s), mm=round(mm), v=2, line=0, a=0))
            continue
        i = 1 if v else 0
        a, b = sorted((round(k.p[i]), round(k.q[i])))
        line = round(k.line[1 - i])
        lo, hi = ((y0, y1), (x0, x1))[1 - i]
        across = ((y0, y1), (x0, x1))[i]
        if b - a < 50 or b < lo - 100 or a > hi + 100 or not across[0] - 6000 < line < across[1] + 6000:
            continue
        key = (v, a, b, line)
        if key in seen:
            continue
        seen.add(key)
        said = re.fullmatch(r'\s*(\d{3,6})\s*(mm)?\s*', k.text)
        if said and abs(int(said[1]) - (b - a)) > 5:
            odd += 1
        out.append(NS(v=v, a=a, b=b, line=line, ext=round(across[0] if line < across[0] else across[1] if line > across[1] else line)))
    if odd:
        warn.append(f'{odd} dimension(s) have a number typed over them that does not match what was drawn. The drawn size was used.')
    return sorted(out, key=lambda d: (d.v, d.line, d.a))


# ---------- the outside of the building
def close(whole, d):
    """The largest closed shape, with openings up to twice d bridged."""
    g = filled(whole.buffer(d, join_style='mitre').buffer(-d, join_style='mitre') if d else whole)
    return max(getattr(g, 'geoms', [g]), key=lambda p: p.area)


def closed_shapes(whole, least=2.5):
    tries = [(d, close(whole, d)) for d in (0, 400, 1000, 2000)]
    return [(d, big) for d, big in tries if big.area > least * whole.intersection(big).area]


def without_site(whole, windows, names):
    """The building without a wall that runs around it at a distance and has no windows, or None when there is no such wall."""
    pieces = [g for g in getattr(whole, 'geoms', [whole])]
    lit = [g for g in pieces if any(g.intersects(w) for w in windows)]
    if not lit or len(lit) == len(pieces): return None
    tries = closed_shapes(unary_union(lit))
    if not tries: return None
    house = pick_shape(tries)[1]
    around = [g for g in pieces if not house.buffer(5).contains(g) and not any(g is k for k in lit)]
    if not around or min(house.distance(g) for g in around) < 600: return None
    if not any(big.contains(house.buffer(300)) for _, big in closed_shapes(unary_union(around))): return None
    ring = unary_union([big for _, big in closed_shapes(unary_union(around))])
    if sum(ring.contains(p) and not house.contains(p) for p in names) > sum(house.contains(p) for p in names): return None      # a hall with a glass room in it
    return unary_union([g for g in pieces if not any(g is k for k in around)])


def pick_shape(tries):
    most = max(g.area for _, g in tries)                   # one closed room is not the whole building
    return next(t for t in tries if t[1].area > .85 * most)


def without_samples(whole, d, big):
    """Leave out short pieces that stand apart, such as a wall in the key. Bridging openings ties them to the building with a strip as wide as they are."""
    for piece in list(getattr(whole, 'geoms', [whole])) if d else []:
        x0, y0, x1, y1 = piece.bounds
        w, h = x1 - x0, y1 - y0
        if max(w, h) > 1500 or not big.intersects(piece):
            continue
        rest = whole.difference(piece)
        if rest.is_empty:
            continue
        less = close(rest, d)
        far = less.distance(piece)
        if far > 400 and big.area - less.area <= 1.1 * max(w * (far + h), h * (far + w)):   # a pier that holds up an open side takes more with it
            whole, big = rest, less
    return whole


# ---------- the whole import
def load(path):
    data = path.read_bytes()
    if path.suffix.lower() == '.dwg' or dwg.is_dwg(data):
        data = dwg.to_dxf(data)
    return recover.read(io.BytesIO(data))[0]


def read(path, units=None, override=None, doc=None):
    """doc: a drawing that is already open. Then path is only its name."""
    override = {k.lower(): v for k, v in (override or {}).items()}
    if not doc and not path.is_file():
        raise ImportProblem(f'{path} was not found')
    try:
        doc = doc or load(path)
    except dwg.DwgError as e:
        raise ImportProblem(str(e))
    except (OSError, ezdxf.DXFError, ArithmeticError, ValueError, AttributeError) as e:
        raise ImportProblem(f'{path.name} is damaged or not a DXF: {e}. Opening it in a CAD program and saving it again as DXF often repairs it.')
    warn = []
    raw = collect(doc, override)
    if not any(s.kind == 'wall' for s in raw.segs) and not raw.wide:
        seen, raw = len(raw.segs), collect(doc, override, hidden=True)
        if any(s.kind == 'wall' for s in raw.segs) or raw.wide or len(raw.segs) > seen: warn.append('The walls are on a layer that is switched off in the drawing. Hidden layers were read too.')
    if raw.failed:
        warn.append('Damaged objects were skipped: ' + ', '.join(f'{n} {t}' for t, n in raw.failed.items()) + '.')
    drawn = {q.layer for q in raw.segs}
    if len(drawn) == 1 and len(raw.segs) >= 8 and not raw.wide and not any(s.kind == 'wall' for s in raw.segs) and not {q.lower() for q in drawn} & set(override):
        override[min(drawn).lower()] = 'wall'               # nothing else can hold the walls
        raw = collect(doc, override)
        warn.append(f'Everything is drawn on one layer, "{min(drawn)}". Walls, doors and windows were told apart by their shape, so check them.')
    table = '\n'.join(f'  {n:32} {kind_of(n, override):10} {", ".join(f"{c} {t}" for t, c in ts.most_common(3))}' for n, ts in sorted(raw.layers.items()))
    if not any(s.kind == 'wall' for s in raw.segs) and not raw.wide:
        raise ImportProblem(f'No wall layer was recognised. Say which layer holds the walls with --layer "NAME=wall".\nLayers in this file, and what they were taken for:\n{table}')
    k, unit, note = pick_units(doc, raw, units)
    if note:
        warn.append(note)
    inserts = [b.at for b in raw.blocks]
    marks = [NS(text='', at=p, high=0) for p in inserts]
    raw.names += marks                                     # carried through the same turn and scale
    turned = straighten(raw, k)
    for b, m in zip(raw.blocks, marks):
        b.at_mm = m.at
    raw.names = stacked([n for n in raw.names if n.text])
    if abs(turned) > .05:
        warn.append(f'The plan was turned by {turned:.1f} degrees so its walls run straight across and down.')

    raw.drawn = list(raw.segs)                             # the picture shows also what find_curved and find_slanted take out
    chains(raw)
    without_round_things(raw)
    doors_among_walls(raw)
    among = None if any(s.kind == 'window' for s in raw.segs) else []      # windows without a layer of their own
    if among is not None: among.append(glass_among_walls(raw))
    bent = find_curved(raw)
    lean = find_slanted(raw, among)
    walls = meet(find_walls(raw, warn, lean.read), lean.walls)
    gaps = find_gaps(walls)
    if among is not None:
        among.append(glass_among_doors(raw, gaps))
        if sum(among): warn.append(f'{sum(among)} window(s) are drawn on the layer of the walls or the doors. They were told apart by the lines along the middle of the wall, so check them.')
    windows = find_windows(raw, walls, gaps, warn)
    doors = find_doors(raw, walls, gaps, windows, warn)
    for b in raw.marked: b.pts = [p for q in raw.drawn[b.first:b.last] for p in (q.a, q.b)]
    shafts, lost = dxf_lifts.find(raw, walls + [strip(w) for w in lean.walls + bent.walls], gaps, doors)
    for o in windows + doors:                              # the wall runs on above doors and windows
        size = lambda g: (g[3] - g[1]) if o.v else (g[2] - g[0])
        r = next((g for g in gaps if g[4] == o.v and size(g) < 2.4 * size(o.at) and box(*g[:4]).buffer(1).contains(box(*o.at))), None)
        walls.append(tuple(r[:4] if r else o.at) + (int(o.v),))
    walls = merge(walls)

    lean.doors += bent.doors
    lean.windows += bent.windows
    firm = unary_union([box(*w[:4]) for w in walls] + [fitted(w, walls) for w in lean.walls])
    for w in bent.walls:                                   # a curve that ends at a wall reaches into it
        for i, j in ((0, 1), (-1, -2)):
            (x, d), (x1, d1) = w.path[i], w.path[j]
            if w.path[0] != w.path[-1] and firm.distance(Point(x, d)) < w.thick / 2 + 60:
                u, v = d - w.c[1], w.c[0] - x              # straight on from the curve
                n = w.thick / 2 / math.hypot(u, v) * (1 if u * (x - x1) + v * (d - d1) > 0 else -1)
                w.path.insert(0 if i == 0 else len(w.path), (round(x + u * n, 1), round(d + v * n, 1)))
    if bent.lost > 1000:
        warn.append(f'About {bent.lost / 1000:.1f} m of curved wall lines have no second line beside them. They were left out.')
    whole = unary_union([firm] + [strip(w) for w in bent.walls])
    house = without_site(whole, [box(*w.at) for w in windows] + [strip(w) for w in lean.windows + bent.windows], [Point(n.at) for n in raw.names])
    if house:
        warn.append('A wall without windows runs around the building, such as a garden wall. It was left out.')
        near = house.buffer(5)
        whole, walls = house, [w for w in walls if near.contains(box(*w[:4]))]
    tries = closed_shapes(whole) or any(min(w[2] - w[0], w[3] - w[1]) > THICK for w in walls) and closed_shapes(whole, 1.5)      # thick walls fill much of a small house
    if tries:
        tries = closed_shapes(without_samples(whole, *pick_shape(tries))) or tries
    if not tries:
        raise ImportProblem('The outside walls do not form a closed shape. Check that all walls are on layers taken for walls:\n' + table)
    d, big = pick_shape(tries)
    if d:
        warn.append('The outside wall has an opening without a door or window. The outline was closed across it.')
    pts = square(big.simplify(15 if lean.walls else 5) if lean.walls or bent.walls else big)
    if lean.walls:
        pts = sharp(pts, max(w.thick for w in lean.walls) * .8)
        for w in lean.walls:                               # fill those corners
            (x0, d0, x1, d1), n = w.line, math.dist(w.line[:2], w.line[2:])
            ux, ud = (x1 - x0) / n * w.thick / 2, (d1 - d0) / n * w.thick / 2
            near = lambda x, d: min(math.dist((x, d), q) for q in pts) < w.thick * 1.5
            w.line = [round(v, 1) for v in ((x0 - ux, d0 - ud) if near(x0, d0) else (x0, d0)) + ((x1 + ux, d1 + ud) if near(x1, d1) else (x1, d1))]
    outline = Polygon(pts)
    kept = [w for w in walls if outline.buffer(5).contains(box(*w[:4]))]
    if sum(box(*w[:4]).area for w in kept) < .6 * sum(box(*w[:4]).area for w in walls):
        warn.append('Most of the walls lie outside the closed shape that was found, so this draft is probably wrong. The outside walls may be on another layer: use --layer.')
    elif len(kept) < len(walls):
        warn.append(f'{len(walls) - len(kept)} wall piece(s) outside the main building were left out (a second floor, a section or a detail?).')
    inside = outline.buffer(300)
    windows = [w for w in windows if inside.contains(box(*w.at))]
    doors = [w for w in doors if inside.contains(box(*w.at))]
    bent.walls = [w for w in bent.walls if strip(w).intersection(inside).area > .5 * strip(w).area]
    for k in ('walls', 'doors', 'windows'):
        setattr(lean, k, [w for w in getattr(lean, k) if strip(w).intersection(inside).area > .5 * strip(w).area])
    if not windows and not lean.windows:
        warn.append('No windows were found. If the drawing has some, say which layer they are on.')
    solid = unary_union([box(*w[:4]) for w in kept] + [strip(w) for w in lean.walls + bent.walls])
    for o in lean.doors:                                   # does it open to the outside?
        m, n = ((o.line[0] + o.line[2]) / 2, (o.line[1] + o.line[3]) / 2), o.normal
        free = [not outline.contains(Point(m[0] + u * n[0] * (o.thick / 2 + 300), m[1] + u * n[1] * (o.thick / 2 + 300))) for u in (1, -1)]
        o.outside = any(free)
        o.start = None if free[0] == free[1] else tuple(m[i] + (-1 if free[0] else 1) * n[i] * 1000 for i in (0, 1))
    columns = [b for b in clusters([s for s in raw.segs if s.kind == 'column'], 5) if outline.contains(box(*b).centroid) and 80 < b[2] - b[0] < 1500 and 80 < b[3] - b[1] < 1500]
    glass = []
    (pa, pd), _ = axis_lines([s for s in raw.segs if s.kind == 'partition'])
    for v, g in ((0, pa), (1, pd)):
        kept_lines = []
        for p in sorted(g):
            for a, b in g[p]:
                if any(p - q < 200 and min(b, f) - max(a, e) > .5 * (b - a) for q, e, f in kept_lines):
                    continue                               # the second line of the same screen
                kept_lines.append((p, a, b))
                if b - a > 400 and outline.contains(Point((p, (a + b) / 2) if v else ((a + b) / 2, p))):
                    glass.append([p, a, p, b] if v else [a, p, b, p])
    shafts = [l for l in shafts if inside.contains(box(*l.at).centroid)]
    cabins = unary_union([box(*l.at).buffer(20) for l in shafts])
    raw.segs = [s for s in raw.segs if s.kind != 'stair' or not cabins.contains(LineString([s.a, s.b]))]
    raw.blocks = [b for b in raw.blocks if not dxf_lifts.NAMED.search(re.sub(r'[-_.$|*]+', ' ', b.name)) or not cabins.contains(Point(b.at_mm))]
    warn += lost
    if shafts:
        warn.append(f'{len(shafts)} lift(s) were read. Lifts need several floors, so they are written as comments. Join the floors under floors: and take the # away.' + (f' For {sum(not l.sure for l in shafts)} of them the drawing does not show the side of the door.' if not all(l.sure for l in shafts) else ''))
    climbs, notes = dxf_stairs.find([s for s in raw.segs if s.kind == 'stair' and inside.contains(Point(s.a))], raw.tips, raw.names, solid, axis_lines)
    warn += notes
    beside = [s for s in raw.segs if s.kind == 'stair' and not inside.contains(Point(s.a))]
    if not climbs and not notes and len(beside) > 5:
        warn.append(f'The stairs near {round(beside[0].a[0])}, {round(beside[0].a[1])} (drawing position in mm) lie outside the walls that were found and were left out.')
    if climbs:
        guess = sum(not q.sure for q in climbs)
        warn.append(f'{len(climbs)} staircase(s) were read. Stairs need a floor to lead to, so they are written as comments. Join the floors under floors: and take the # away.' + (f' For {guess} of them the drawing does not say which way is up.' if guess else ''))
    names, raw.names = raw.names, [n for n in raw.names if not cabins.contains(Point(n.at))]
    rooms = find_rooms(raw, outline, unary_union([solid] + [box(*l.at) for l in shafts]), warn, glass)      # a shaft is no room, and no part of the hall
    raw.names = names
    items, unknown = find_items(raw, outline, solid)
    dims = find_dims(raw, outline, warn)
    ends = [(d, 1 if d.swing in ('down', 'right') else -1) for d in doors]
    for d, s in ends:
        m = [(d.at[0] + d.at[2]) / 2, (d.at[1] + d.at[3]) / 2]
        reach = [((d.at[2 if u > 0 else 0] + u * 300, m[1]) if d.v else (m[0], d.at[3 if u > 0 else 1] + u * 300)) for u in (1, -1)]
        out = [not outline.contains(Point(p)) for p in reach]
        d.outside = any(out)
        d.start = None if all(out) or not any(out) else ((d.at[2 if out[1] else 0] + (900 if out[1] else -900), m[1]) if d.v else (m[0], d.at[3 if out[1] else 1] + (900 if out[1] else -900)))
    return NS(raw=raw, unit=unit, outline=pts, walls=kept, doors=doors, windows=windows, columns=columns, glass=glass, rooms=rooms, items=items, unknown=unknown, lean=lean, bent=bent, stairs=climbs, lifts=shafts,
              turned=turned, dims=dims, warn=warn, table=table, area=outline.area / 1e6, name=path.name, origin=(min(p[0] for p in pts), min(p[1] for p in pts)), bounds=outline.bounds)


def layers(raw, override):
    """What every layer was taken for, for the list in Studio."""
    return [dict(name=n, kind=kind_of(n, override), count=sum(ts.values())) for n, ts in sorted(raw.layers.items())]


def all_layers(path, override=None, doc=None):
    """The same list for a drawing that could not be imported, hidden layers too."""
    override = {k.lower(): v for k, v in (override or {}).items()}
    try:
        return layers(collect(doc or load(path), override, hidden=True), override)
    except (ImportProblem, OSError, dwg.DwgError, ezdxf.DXFError, ArithmeticError, ValueError, AttributeError):
        return []


def write(m, name, folder):
    """Save plan.yaml and a picture of the client's drawing for the overlay."""
    ox, oy = m.origin
    R = lambda b: f'[{round(b[0] - ox)}, {round(b[1] - oy)}, {round(b[2] - ox)}, {round(b[3] - oy)}]'
    quote = lambda s: '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'
    per = max(5, math.ceil(max(m.bounds[2] - ox, m.bounds[3] - oy) / 2600))
    pad = 1500
    (folder / 'source').mkdir(parents=True, exist_ok=True)
    img = Image.new('RGB', tuple(round((b - a + 2 * pad) / per) for a, b in ((ox, m.bounds[2]), (oy, m.bounds[3]))), 'white')
    pen = ImageDraw.Draw(img)
    px = lambda p: ((p[0] - ox + pad) / per, (p[1] - oy + pad) / per)
    for s in m.raw.drawn:
        wall = s.kind in ('wall', 'curve')
        pen.line([px(s.a), px(s.b)], fill='#222222' if wall else '#777777', width=2 if wall else 1)
    for s in m.raw.wide:
        pen.line([px(s.a), px(s.b)], fill='#222222', width=max(1, round(s.w / per)))
    for n in m.raw.names:
        pen.text(px(n.at), n.text[:40], fill='#777777', anchor='mm')
    picture, origin, sheet = 'drawing.png', [round(pad / per, 2)] * 2, getattr(m, 'sheet', None)
    if sheet:                                              # the page of a PDF
        kind, data = sheet.image.split(';base64,')
        picture, per, origin = 'drawing.' + kind.split('/')[1], sheet.mm_per_px, sheet.origin
        (folder / 'source' / picture).write_bytes(base64.b64decode(data))
    else:
        img.save(folder / 'source' / picture)

    L = [f'# First draft, read from {m.name}. Check it against output/check-against-original.png and correct it here.',
         '# Every setting is explained in projects/_starter/plan.yaml.', '#']
    L += ['# To check:'] + [f'#   - {w}' for w in m.warn] if m.warn else []
    L += ['', f'name: {quote(name)}', 'ceiling: 2700                    # not in the drawing: ask the client', 'door_height: 2100',
          f'reference: {{image: source/{picture}, mm_per_px: {per}, origin_px: [{origin[0]}, {origin[1]}]}}', '',
          'outline: [' + ', '.join(f'[{x - ox}, {y - oy}]' for x, y in m.outline) + ']', '', 'walls:']
    L += [f'  - {R(w)}' for w in sorted(m.walls, key=lambda w: (w[4], w[1], w[0]))]
    if m.lean.walls:
        L += ['  # walls at an angle: the middle line and the thickness'] + [f'  - {{path: [[{round(w.line[0] - ox, 1):g}, {round(w.line[1] - oy, 1):g}], [{round(w.line[2] - ox, 1):g}, {round(w.line[3] - oy, 1):g}]], thickness: {round(w.thick)}}}' for w in m.lean.walls]
    if m.bent.walls:
        L += ['  # curved walls: points along the middle line, and the thickness'] + [f'  - {{path: [{", ".join(f"[{round(x - ox, 1):g}, {round(d - oy, 1):g}]" for x, d in w.path)}], thickness: {round(w.thick)}}}' for w in m.bent.walls]
    if m.columns:
        L += ['', 'columns:'] + [f'  - [{round((b[0] + b[2]) / 2 - ox)}, {round((b[1] + b[3]) / 2 - oy)}, {round(b[2] - b[0])}, {round(b[3] - b[1])}]' for b in m.columns]
    if m.doors or m.lean.doors:
        L += ['', 'doors:']
        for d in m.lean.doors:
            L.append(f'  - {{line: {R(d.line)}, thickness: {round(d.thick)}, swing: {d.swing}' + (', double: true' if d.double else f', hinge: {d.hinge}') + (f', slide: {d.slide}' if d.slide else '') + (', fold: true' if d.fold else '') + (', outside: true' if d.outside else '') + '}')
        for d in m.doors:
            L.append(f'  - {{at: {R(d.at)}, swing: {d.swing}' + (', double: true' if d.double else f', hinge: {d.hinge}') + (f', slide: {d.slide}' if d.slide else '') + (', fold: true' if d.fold else '') + (', outside: true' if d.outside else '') + '}')
    if m.windows or m.lean.windows:
        L += ['', 'windows:                         # add sill and head heights, or glazed: true for floor-to-ceiling glass'] + [f'  - {{at: {R(w.at)}}}' for w in m.windows] + [f'  - {{line: {R(w.line)}, thickness: {round(w.thick)}}}' for w in m.lean.windows]
    if m.stairs:
        L += ['', '# Stairs need a floor to lead to. When the floors are joined under floors:, put these lines in the lower of the two floors,', '# without the #. up is the way you walk on the first steps.', '# stairs:']
        for q in m.stairs:
            note = [] if q.sure else ['CHECK up' + (' and turn' if q.turn else '') + ': the drawing does not say it']
            note += ['these lead down, so they belong to the floor below. Shift this floor until they lie on the stairs drawn there'] * q.down + [q.note] * bool(q.note) + [f'only {q.n} lines are drawn as steps, so part of the stairs may be cut off'] * (q.n < 10)
            L.append(f'#   - {{at: {R(q.at)}, up: {q.up}' + (f', shape: {q.shape}, turn: {q.turn}' if q.turn else '') + (', winders: true' if getattr(q, 'winders', False) else '') + (f', leave: {q.leave}' if q.shape == 'spiral' else '') + (f', width: {q.width}' if q.width else '') + '}' + ('    # ' + '. '.join(note) if note else ''))
    if m.lifts:
        L += ['', '# Lifts need several floors. Put these lines in the lowest floor that the lift serves, without the #. door is the side it opens on.', '# lifts:']
        L += [f'#   - {{at: {R(l.at)}, door: {l.door}}}' + ('' if l.sure else '    # CHECK door: the drawing does not show it') for l in m.lifts]
    if m.glass:
        L += ['', 'partitions:'] + [f'  - {{line: {R(g)}}}' for g in m.glass]
    if m.items or m.unknown:
        L += ['', 'items:' if m.items else '# items:']
        for i in m.items:
            L.append(f'  - {{type: {i.type}, at: {R(i.at)}' + (f', face: {i.face}' if i.face else '') + (f', angle: {i.angle}' if getattr(i, 'angle', 0) else '') + getattr(i, 'extra', '') + '}')
        if m.unknown:
            L.append('  # Also in the drawing, but not recognised. Give each one a type, or leave it out:')
            L += [f'  # - {{type: box, at: {R(b)}}}    # {re.sub(chr(10), " ", n)}, {b[2] - b[0]} x {b[3] - b[1]}' for n, b in m.unknown[:40]]
    L += ['', 'rooms:']
    for r in m.rooms:
        q = r.rects[0]
        tile = ', floor: tile' if WET.search(r.name) else ''
        if r.shape:
            L.append(f'  - {{name: {quote(r.name)}, shape: [{", ".join(f"[{x - ox}, {y - oy}]" for x, y in r.shape)}]{tile}}}')
            continue
        L.append(f'  - {{name: {quote(r.name)}, rects: [{", ".join(R(b) for b in r.rects)}], size: [{q[2] - q[0]}, {q[3] - q[1]}]{tile}}}')
    first = next((d for d in m.doors + m.lean.doors if d.start), None)
    if first:
        L += ['', f'start: {{at: [{round(first.start[0] - ox)}, {round(first.start[1] - oy)}]}}']
    if m.dims:
        L += ['', 'dimensions:']
        for d in m.dims:
            if d.v == 2:
                L.append(f'  - {{between: {R(d.between)}, mm: {d.mm}, offset: {d.offset}}}')
                continue
            o, p = (oy, ox) if d.v else (ox, oy)
            L.append(f'  - {{{"down" if d.v else "across"}: [{d.a - o}, {d.b - o}], line: {d.line - p}, mm: {d.b - d.a}, from: {d.ext - p}}}')
    L += ['', 'notes:', '  - Walls, doors and windows were read from the supplied CAD drawing.', '  - Ceiling, door and window heights are not in the drawing and are assumed.', '']
    # A name in the drawing can hold a sign that ends a line for YAML, and what follows would be a setting of the plan.
    text = '\n'.join(''.join(c if c.isprintable() else ' ' for c in line) for line in L)
    (folder / 'plan.yaml').write_text(text, encoding='utf-8')


def report(m):
    n = lambda c, s: f'{c} {s}' + ('' if c == 1 else 's')
    x, y = m.bounds[2] - m.origin[0], m.bounds[3] - m.origin[1]
    print(f'Read {m.name} (drawn in {m.unit}): {x:.0f} x {y:.0f} mm, {ft_in(x)} x {ft_in(y)}, {m.area:.1f} sq m')
    print('  found ' + ', '.join([n(len(m.walls) + len(m.lean.walls) + len(m.bent.walls), 'wall piece'), n(len(m.doors) + len(m.lean.doors), 'door'), n(len(m.windows) + len(m.lean.windows), 'window'), n(len(m.columns), 'column'), n(len(m.stairs), 'staircase'), n(len(m.lifts), 'lift'), n(len(m.rooms), 'room'), n(len(m.items), 'furniture item'), n(len(m.dims), 'dimension')]))
    if m.unknown:
        print(f'  {n(len(m.unknown), "object")} not recognised, listed as comments under items')
    for w in m.warn:
        print('  check:', w)

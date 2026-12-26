"""The lines of a PDF page as a CAD drawing, so that the DXF importer can read them.

A PDF made by a CAD program still holds its lines, but often not its layers. Then every colour and line weight
becomes a layer of its own, with a guess of what it holds. The guess can be changed, like the layers of a DXF.
"""
import colorsys
import ctypes
import math
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace as NS

import ezdxf
import pypdfium2 as pdfium
import pypdfium2.raw as c
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from . import dxf, pdf

MOST = 400000                                              # points on a page. A map or a photo made of lines has more


# ---------- from the PDF
def colour(rgb):
    h, l, s = colorsys.rgb_to_hls(*(v / 255 for v in rgb))
    if l > .97:
        return 'White'
    if s < .13 or l < .06:
        return 'Black' if l < .12 else 'Dark grey' if l < .42 else 'Grey' if l < .68 else 'Light grey'
    name = next(n for top, n in ((15, 'red'), (40, 'orange'), (70, 'yellow'), (165, 'green'), (200, 'cyan'), (258, 'blue'), (290, 'purple'), (340, 'pink'), (361, 'red')) if h * 360 < top)
    return ('Dark ' + name if l < .3 else 'Light ' + name if l > .72 else name.capitalize())


def rgba(read, thing):
    q = [ctypes.c_uint() for _ in range(4)]
    return tuple(v.value for v in q) if read(thing, *q) else (0, 0, 0, 255)


def times(a, b):
    """First a, then b: matrices as in a PDF."""
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3], a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def matrix(thing):
    m = c.FS_MATRIX()
    return (m.a, m.b, m.c, m.d, m.e, m.f) if c.FPDFPageObj_GetMatrix(thing, m) else (1, 0, 0, 1, 0, 0)


def layer_name(thing):
    """The CAD layer, if the PDF was made with layers."""
    for i in range(c.FPDFPageObj_CountMarks(thing)):
        mark, size, text = c.FPDFPageObj_GetMark(thing, i), ctypes.c_ulong(), (ctypes.c_ushort * 256)()
        if c.FPDFPageObjMark_GetParamStringValue(mark, b'Name', text, 512, size) and 2 < size.value <= 512:
            name = bytes(text)[:size.value - 2].decode('utf-16-le', 'replace').strip()
            if name:
                return name
    return None


def shapes(page):
    """Every drawn shape: (layer, filled colour, line colour, line width, pieces). A piece is a list of points, with True where a curve leads to it."""
    w, h = page.get_size()
    big, x, y = 20000, ctypes.c_int(), ctypes.c_int()

    def shown(px, py):                                     # the page can be turned
        c.FPDF_PageToDevice(page, 0, 0, round(w * big / 100), round(h * big / 100), 0, px, py, x, y)
        return x.value * 100 / big, h - y.value * 100 / big
    o, p, q = shown(0, 0), shown(1000, 0), shown(0, 1000)
    view = ((p[0] - o[0]) / 1000, (p[1] - o[1]) / 1000, (q[0] - o[0]) / 1000, (q[1] - o[1]) / 1000, *o)
    view = tuple(round(v) if abs(v - round(v)) < 1e-3 else v for v in view[:4]) + view[4:]
    out, words, count = [], [], [0]
    texts = page.get_textpage()

    def visit(thing, outer, depth, layer):
        count[0] += 1                                      # a form in a form in a form can stand for millions of them
        if count[0] > MOST:
            raise pdf.PdfError('This page has too many lines. Read it as a picture instead.')
        kind, m, layer = c.FPDFPageObj_GetType(thing), times(matrix(thing), outer), layer_name(thing) or layer
        at = lambda px, py: (m[0] * px + m[2] * py + m[4], m[1] * px + m[3] * py + m[5])
        if kind == c.FPDF_PAGEOBJ_FORM and depth < 8:
            for i in range(c.FPDFFormObj_CountObjects(thing)):
                visit(c.FPDFFormObj_GetObject(thing, i), m, depth + 1, layer)
        elif kind == c.FPDF_PAGEOBJ_TEXT:
            size = c.FPDFTextObj_GetText(thing, texts, None, 0)
            text = (ctypes.c_ushort * max(1, size // 2))()
            c.FPDFTextObj_GetText(thing, texts, text, size)
            high = ctypes.c_float()
            c.FPDFTextObj_GetFontSize(thing, high)
            words.append((bytes(text)[:max(0, size - 2)].decode('utf-16-le', 'replace').strip(), at(0, 0), high.value * math.hypot(m[2], m[3]), math.degrees(math.atan2(m[1], m[0]))))
        elif kind == c.FPDF_PAGEOBJ_PATH:
            fill, stroke, width = ctypes.c_int(), c.FPDF_BOOL(), ctypes.c_float()
            c.FPDFPath_GetDrawMode(thing, fill, stroke)
            c.FPDFPageObj_GetStrokeWidth(thing, width)
            inside, line = rgba(c.FPDFPageObj_GetFillColor, thing), rgba(c.FPDFPageObj_GetStrokeColor, thing)
            inside, line = inside[:3] if fill.value and inside[3] > 25 else None, line[:3] if stroke.value and line[3] > 25 else None
            n = c.FPDFPath_CountSegments(thing)
            count[0] += n
            if count[0] > MOST:
                raise pdf.PdfError('This page has too many lines. Read it as a picture instead.')
            pieces, px, py = [], ctypes.c_float(), ctypes.c_float()
            for i in range(n if inside or line else 0):
                s = c.FPDFPath_GetPathSegment(thing, i)
                c.FPDFPathSegment_GetPoint(s, px, py)
                type_, point = c.FPDFPathSegment_GetType(s), at(px.value, py.value)
                if type_ == c.FPDF_SEGMENT_MOVETO or not pieces:
                    pieces.append([(point, False)])
                else:
                    pieces[-1].append((point, type_ == c.FPDF_SEGMENT_BEZIERTO))
                if c.FPDFPathSegment_GetClose(s) and pieces[-1][0][0] != point:
                    pieces[-1].append((pieces[-1][0][0], False))
            out.append((layer, inside, line, width.value * math.sqrt(abs(m[0] * m[3] - m[1] * m[2])), [flat(q) for q in pieces if len(q) > 1]))
    for i in range(c.FPDFPage_CountObjects(page)):
        visit(c.FPDFPage_GetObject(page, i), view, 0, None)
    return out, words


def flat(piece):
    """Curves as short lines."""
    pts, i = [piece[0][0]], 1
    while i < len(piece):
        if piece[i][1] and i + 2 < len(piece) and piece[i + 2][1]:
            a, (b, _), (d, _), (e, _) = pts[-1], *piece[i:i + 3]
            for k in range(1, 9):
                t, u = k / 8, 1 - k / 8
                pts.append(tuple(u ** 3 * a[j] + 3 * u * u * t * b[j] + 3 * u * t * t * d[j] + t ** 3 * e[j] for j in (0, 1)))
            i += 3
        else:
            pts.append(piece[i][0])
            i += 1
    return pts


# ---------- to a drawing
def circle(pts):
    """Centre and radius of the circle through these points, or None."""
    a, b, d = pts[0], pts[len(pts) // 2 if pts[0] != pts[-1] else len(pts) // 3], pts[-1 if pts[0] != pts[-1] else 2 * len(pts) // 3]
    n = 2 * (a[0] * (b[1] - d[1]) + b[0] * (d[1] - a[1]) + d[0] * (a[1] - b[1]))
    if abs(n) < 1e-6:
        return None
    s = [p[0] ** 2 + p[1] ** 2 for p in (a, b, d)]
    x, y = (s[0] * (b[1] - d[1]) + s[1] * (d[1] - a[1]) + s[2] * (a[1] - b[1])) / n, (s[0] * (d[0] - b[0]) + s[1] * (a[0] - d[0]) + s[2] * (b[0] - a[0])) / n
    r = math.dist((x, y), a)
    return ((x, y), r) if all(abs(math.dist((x, y), p) - r) < max(2, .006 * r) for p in pts) else None


def runs(pts):
    """Cut a line at its corners: a door leaf and its swing can be one line."""
    out = [[pts[0], pts[1]]]
    for p in pts[2:]:
        a, b = out[-1][-2:]
        if math.dist(a, b) < 1e-9:
            out[-1][-1] = p
            continue
        bend = math.degrees(math.atan2(p[1] - b[1], p[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0]))
        bend, long = abs((bend + 180) % 360 - 180), math.dist(b, p) / math.dist(a, b)
        if .2 < bend < 24 and .55 < long < 1.8:
            out[-1].append(p)
        else:
            out.append([b, p])
    return out


def lettering(piece_sizes, pts_count, area):
    w, h = piece_sizes
    return max(w, h) < 300 or pts_count >= 40 and min(w, h) < 800 and area < .6 * w * h


def drawing(data, number, clip, scale):
    """The part of a page inside clip as a DXF document in mm, a guess for every layer, and where its top left corner is."""
    with pdf.LOCK:
        document, sheet = pdf.open_page(data, number)
        try:
            w, h = sheet.get_size()
            found, words = shapes(sheet)
        finally:
            document.close()
    k = pdf.MM * scale
    room = box(w * clip[0] * k, h * (1 - clip[3]) * k, w * clip[2] * k, h * (1 - clip[1]) * k)
    x0, y0, x1, y1 = room.bounds
    within = lambda p: x0 <= p[0] <= x1 and y0 <= p[1] <= y1
    doc = ezdxf.new()
    doc.units = 4
    msp, names, real, filled = doc.modelspace(), {}, set(), defaultdict(list)

    def layer(style):
        if style not in names:
            kind, rgb, wide = style
            name = colour(rgb) + (' filled' if kind == 'fill' else ' lettering' if kind == 'letters' else f' lines {wide:g}')
            names[style] = name if name not in names.values() else f'{name} #{"%02x%02x%02x" % rgb}'
        return names[style]
    for own, inside, line, wide, pieces in found:
        pieces = [[(p[0] * k, p[1] * k) for p in q] for q in pieces]
        xs, ys = [p[0] for q in pieces for p in q], [p[1] for q in pieces for p in q]
        if not xs or not within(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)) and not (line and any(map(within, zip(xs, ys)))):
            continue
        if inside and inside != (255, 255, 255):
            area = sum(abs(Polygon(q).area) for q in pieces if len(q) > 3)
            if lettering((max(xs) - min(xs), max(ys) - min(ys)), len(xs), area):
                layer(('letters', inside, 0))
                continue
            name = own or layer(('fill', inside, 0))
            for q in pieces:
                if len(q) > 3 and all(map(within, q)):
                    filled[name].append(q)
        elif not line:
            continue
        name = own or layer(('line', line, round(wide, 1)) if line and not (inside and inside != (255, 255, 255)) else ('fill', inside, 0))
        if own:
            real.add(own)
        look = dict(layer=name)
        for q in pieces:
            cut = [(run, circle(run) if len(run) > 5 else None) for run in runs(q)]
            if not any(ring for _, ring in cut) and all(map(within, q)):
                msp.add_lwpolyline(q, dxfattribs=look)     # in one piece, so that it stays one thing
                continue
            for run, ring in cut:
                middle = run[len(run) // 2] if len(run) > 2 else tuple((a + b) / 2 for a, b in zip(*run))
                if not within(middle):
                    continue
                if not ring:
                    msp.add_lwpolyline(run, dxfattribs=look)
                    continue
                (cx, cy), r = ring
                a, m, b = (math.degrees(math.atan2(p[1] - cy, p[0] - cx)) for p in (run[0], run[len(run) // 3], run[-1]))
                if math.dist(run[0], run[-1]) < .01 * r:
                    msp.add_circle((cx, cy), r, dxfattribs=look)
                else:
                    msp.add_arc((cx, cy), r, *((a, b) if (m - a) % 360 < (b - a) % 360 else (b, a)), dxfattribs=look)
    for text, p, high, turn in words:
        p = (p[0] * k, p[1] * k)
        if text and within(p):
            msp.add_text(text, height=max(1, high * k), rotation=turn, dxfattribs=dict(layer='Text')).set_placement(p)
    return doc, guess(doc, filled, real, names), (x0, -y1)


def read(data, name, number=1, clip=(0, 0, 1, 1), scale=100, kinds=None):
    """A page through the importer, like dxf.read. The page itself becomes the picture to compare with."""
    doc, guessed, corner = drawing(data, number, clip, scale)
    kinds = {**{k.lower(): v for k, v in guessed.items()}, **{k.lower(): v for k, v in (kinds or {}).items()}}
    try:
        m = dxf.read(Path(name), 'mm', kinds, doc)
    except dxf.ImportProblem as error:
        error.layers = dxf.all_layers(Path(name), kinds, doc)
        raise
    m.kinds = kinds
    if abs(m.turned) < .05:                                # the page shows more than its lines: names, sizes and furniture
        sheet = pdf.page(data, number, clip)
        step = sheet['step'] * scale
        m.sheet = NS(image=sheet['image'], mm_per_px=round(step, 5), origin=[round((m.origin[i] - corner[i]) / step, 2) for i in (0, 1)])
    return m


# ---------- what is what
def guess(doc, filled, real, names):
    """{layer: kind}. Layers of the CAD program say it by name, colours only by what is drawn with them."""
    kinds = {n: 'ignore' for style, n in names.items() if style[0] == 'letters'} | {'Text': 'ignore'}
    plain = [n for style, n in names.items() if style[0] != 'letters']
    if any(dxf.kind_of(n, {}) == 'wall' for n in real):
        return kinds
    lines = defaultdict(list)
    for e in doc.modelspace():
        if e.dxftype() == 'LWPOLYLINE':
            p = [(a[0], a[1]) for a in e.get_points('xy')]
            lines[e.dxf.layer] += list(zip(p, p[1:]))
    plain += sorted(real)
    score = {}
    for n in plain:
        solid = 0
        for q in filled.get(n, []):
            s = Polygon(q).buffer(0)
            (a, b, d, e), thick = s.bounds, 2 * s.area / max(1, s.length)
            if dxf.THIN < thick < dxf.THICK * .8 and max(d - a, e - b) > 600:
                solid += s.area / thick
        score[n] = 3 * solid or beside(lines[n])
        small = [box(*Polygon(q).bounds) for q in filled.get(n, [])]
        if small and all(150 < b.bounds[2] - b.bounds[0] < 1000 and 150 < b.bounds[3] - b.bounds[1] < 1000 for b in small):
            kinds[n] = 'column'
    if len(plain) == 1 and score[plain[0]] >= 4000:        # nothing else can hold the walls
        return kinds | {plain[0]: 'wall'}
    swings = []
    for e in doc.modelspace().query('ARC'):
        if 450 <= e.dxf.radius <= 1300 and 75 <= (e.dxf.end_angle - e.dxf.start_angle) % 360 <= 95:
            kinds.setdefault(e.dxf.layer, 'door')
            swings.append(((e.dxf.center[0], e.dxf.center[1]), e.dxf.radius, (tuple(e.start_point)[:2], tuple(e.end_point)[:2])))
    for n in plain:                                        # the leaves can have another colour than the swings, and then sliding doors have it too
        leaf = lambda a, b: any(math.dist(a, p) < 60 and any(math.dist(b, q) < 60 for q in ends) for p, _, ends in swings)
        hits = sum(leaf(a, b) or leaf(b, a) for a, b in lines[n])
        if n not in kinds and hits >= max(1, .5 * len(swings)):
            kinds[n] = 'door'
    wall = max((n for n in plain if n not in kinds), key=score.get, default=None)
    if not wall or score[wall] < 4000:
        return kinds
    kinds[wall] = 'wall'
    raw = dxf.collect(doc, {n.lower(): kinds.get(n, 'other') for n in plain})
    dxf.straighten(raw, 1)
    try:
        walls = dxf.find_walls(raw, [])
    except dxf.ImportProblem:
        return kinds
    gaps = unary_union([box(*g[:4]).buffer(8) for g in dxf.find_gaps(walls)])
    solid = unary_union([box(*w[:4]) for w in walls])
    inner = solid.envelope
    own = defaultdict(list)
    for s in raw.segs:
        own[s.layer].append(s)
    for n in plain:
        if n in kinds:
            continue
        total = sum(math.dist(s.a, s.b) for s in own[n]) or 1
        share = lambda test: sum(math.dist(s.a, s.b) for s in own[n] if test(s)) / total
        mid = lambda s: Point((s.a[0] + s.b[0]) / 2, (s.a[1] + s.b[1]) / 2)
        if share(lambda s: gaps.contains(mid(s))) > .6:
            kinds[n] = 'window'
        elif share(lambda s: solid.buffer(30).contains(mid(s))) > .9:
            kinds[n] = 'ignore'                            # the edge of the walls
        elif share(lambda s: math.dist(s.a, s.b) > 800 and inner.contains(mid(s)) and min(solid.distance(Point(s.a)), solid.distance(Point(s.b))) < 120) > .6:
            kinds[n] = 'partition'
    return kinds


def beside(lines):
    """How much of these lines runs beside another at the distance of a wall."""
    total = 0
    for i in (0, 1):
        g = sorted((a[1 - i], min(a[i], b[i]), max(a[i], b[i])) for a, b in lines if abs(a[1 - i] - b[1 - i]) < 3 and abs(a[i] - b[i]) > 400)
        for n, (p, a, b) in enumerate(g):
            for q, e, f in g[n + 1:n + 60]:
                if q - p > 400:
                    break
                if q - p > 70 and min(b, f) - max(a, e) > .5 * (b - a):
                    total += b - a
                    break
    return total

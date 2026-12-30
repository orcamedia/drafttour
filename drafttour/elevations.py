"""Draw the walls of every kitchen and fitted cabinet from the front: a 1:1 mm DXF with native dimensions, and A3 sheets."""
import math

import ezdxf
from ezdxf.enums import TextEntityAlignment as TA

from . import brand, cabinetlist, cad, joinery, schedule, sheetwords
from .model import SERVICES
from .sheetwords import own, say

LAYERS = [('E-CABINET', 7, 35), ('E-FRONT', 8, 18), ('E-HINGE', 8, 13), ('E-WORKTOP', 7, 35), ('E-CORNER', 254, 0), ('E-APPLIANCE', 150, 18), ('E-ROOM', 7, 50), ('A-DIM', 8, 13), ('A-TEXT', 7, 18), ('S-TITLE', 7, 35), ('S-VIEWPORT', 9, 0)]
PALE = 'E-CABINET', 'E-FRONT', 'E-HINGE', 'E-WORKTOP', 'E-APPLIANCE'      # what stands back on the drawing of the sockets
SCALES = [10, 20, 25, 50, 75, 100]
STEP, BOX = 5, 86                                         # between two rows of sizes on the sheet, and how wide a socket is, in mm
LEFT, RIGHT, BELOW, ABOVE = 25, 8, 36, 16                 # what the dimensions and the title take around a wall, in mm on the sheet
SIDE = 324                                               # where the words of the title block begin
WIDE, HIGH = cad.VW - 8, cad.VH - 8                       # the space for walls on a sheet


def views(runs):
    """Every wall with cabinets, as (run, view, its width, its height)."""
    out = []
    for r in runs:
        top = max([joinery.TOP, *(u.y + u.h + (r.finish['top'] if r.finish and (u.y or u.h > 1500) else 0) for u in r.units)]) + r.lift
        out += [(r, v, v.wide + sum(v.over), max(top, r.ceiling or 0)) for v in r.views]
    return out


def past(v):
    """How much of the wall is drawn past each end of the cabinets, for the points that are there."""
    ends = -v.over[0] - min(p.x for p in v.points), max(p.x for p in v.points) - v.wide - v.over[1]
    return [n + 200 if n > .5 else 0 for n in ends]


def pointed(runs):
    """The walls with sockets or water points, with the space their sizes take around them."""
    out = []
    for r, v, wide, high in views(runs):
        if not v.points: continue
        left, right = ({p.y for p in v.points if (p.x > v.wide / 2) == far and p.y} for far in (False, True))
        out.append((r, v, wide + sum(past(v)), max(high, *(p.y + 100 for p in v.points)), (12 + STEP * len(left), max(RIGHT, 10 + STEP * len(right)), 22 + STEP * len({round(p.x) for p in v.points}), 8)))
    return out


def around(wall):
    return wall[4] if len(wall) > 4 else (LEFT, RIGHT, BELOW, ABOVE)


def pack(walls, scale):
    """The sheets at this scale: [[(wall, x, y), ...], ...] in mm on the sheet, from its upper left corner. None when a wall is too large."""
    sheets, x, y, row = [[]], 0, 0, 0
    for wall in walls:
        left, right, below, above = around(wall); w, h = wall[2] / scale + left + right, wall[3] / scale + above + below
        if w > WIDE or h > HIGH: return None
        if x + w > WIDE + .01: x, y, row = 0, y + row, 0
        if y + h > HIGH + .01: sheets.append([]); x = y = row = 0
        sheets[-1].append((wall, x, y)); x += w; row = max(row, h)
    return sheets


def arrange(walls):
    """(scale, sheets): the largest scale at which every wall fits, or the next one when that saves a sheet."""
    fits = [(s, p) for s in [*SCALES, 150, 200, 300, 500] if (p := pack(walls, s))]
    if len(fits) > 1 and fits[1][0] <= 25 and len(fits[1][1]) < len(fits[0][1]): return fits[1]
    return fits[0]


class Wall:
    """One wall in the model space. Its left end stands at x, and its floor at y."""
    def __init__(self, doc, r, v, x, y, scale, more=(0, 0)):
        self.more = more                                   # how much of the wall is drawn past the cabinets
        self.doc, self.msp, self.r, self.v, self.x, self.y, self.k = doc, doc.modelspace(), r, v, x, y, scale

    def line(self, a, b, c, d, layer): self.msp.add_line((self.x + a, self.y + b), (self.x + c, self.y + d), dxfattribs={'layer': layer})

    def rect(self, a, b, c, d, layer, fill=False):
        pts = [(self.x + p, self.y + q) for p, q in ((a, c), (b, c), (b, d), (a, d))]
        if fill: self.msp.add_hatch(color=256, dxfattribs={'layer': layer}).paths.add_polyline_path(pts, is_closed=True)
        else: self.msp.add_lwpolyline(pts, close=True, dxfattribs={'layer': layer})

    def text(self, s, a, b, size=2.5, align=TA.MIDDLE_CENTER, layer='A-TEXT'):
        self.msp.add_text(say(s), height=size * self.k, dxfattribs={'layer': layer, 'style': 'PLAN'}).set_placement((self.x + a, self.y + b), align=align)

    def bubble(self, s, a, b):
        c, r = (self.x + a, self.y + b), 3.4 * self.k
        h = self.msp.add_hatch(color=7, dxfattribs={'layer': 'A-TEXT'}); h.rgb = (255, 255, 255); h.paths.add_edge_path().add_arc(c, r, 0, 360)
        self.msp.add_circle(c, r, dxfattribs={'layer': 'A-TEXT'}); self.text(s, a, b, 2.2 if len(s) < 4 else 1.8)

    def chain(self, cuts, at, upright=False):
        """Dimensions from cut to cut. Where a number is wider than its part, it stands further out."""
        cuts = sorted(cuts); cuts = [c for i, c in enumerate(cuts) if not i or c - cuts[i - 1] > .5]
        size, far = 2.2 * self.k, False
        for a, b in zip(cuts, cuts[1:]):
            p, q = ((at, a), (at, b)) if upright else ((a, at), (b, at))
            move = lambda pt: (self.x + pt[0], self.y + pt[1])
            d = self.msp.add_linear_dim(base=move(p), p1=move(p), p2=move(q), angle=90 if upright else 0, dimstyle='ELEVATION', dxfattribs={'layer': 'A-DIM'}); d.render()
            s = f'{joinery.half_up(b - a)}'; blk = d.dimension.get_geometry_block()
            for t in [t for t in blk if t.dxftype() in ('TEXT', 'MTEXT')]: blk.delete_entity(t)
            tight = len(s) * size * .62 > b - a - .4 * self.k
            far = tight and not far; off = size * (.85 if not tight or not far else 2.1)
            m = (a + b) / 2; spot = move((at - off, m)) if upright else move((m, at + off))
            blk.add_mtext(s, dxfattribs={'style': 'PLAN', 'char_height': size, 'insert': spot, 'attachment_point': 5, 'rotation': 90 if upright else 0, 'color': 7, 'layer': 'A-DIM'})

    def faces(self, faces, x, y):
        for kind, a, b, c, d, hinge in faces:
            a, b, c, d = a + x, b + x, c + y, d + y
            self.rect(a, b, c, d, 'E-APPLIANCE' if kind == 'appliance' else 'E-FRONT')
            if kind in ('door', 'glass'):                  # the dashed lines meet at the hinge
                h, o = (a, b) if hinge == 'left' else (b, a)
                self.line(o, c, h, (c + d) / 2, 'E-HINGE'); self.line(o, d, h, (c + d) / 2, 'E-HINGE')
            if kind == 'glass':
                n = min(b - a, d - c) * .18
                for s in (0, n * .5): self.line(a + n + s, d - 2 * n, a + 2 * n + s, d - n, 'E-APPLIANCE')
            if kind == 'open':
                n = max(1, round((d - c) / 340))
                for i in range(1, n): self.line(a, c + (d - c) * i / n, b, c + (d - c) * i / n, 'E-FRONT')

    def cabinets(self):
        """The wall without its marks and sizes. Returns the heights worth a size, and the marks."""
        r, v, lift = self.r, self.v, self.r.lift
        kick, cap = (r.finish['plinth'], r.finish['top']) if r.finish else (100, 0)
        left, right = -v.over[0] - self.more[0], v.wide + v.over[1] + self.more[1]
        self.line(left - 4 * self.k, 0, right + 4 * self.k, 0, 'E-ROOM')
        if r.ceiling: self.line(left - 4 * self.k, r.ceiling, right + 4 * self.k, r.ceiling, 'E-ROOM')
        for a, b, c, d in v.cuts: self.rect(a, b, c + lift, d + lift, 'E-CORNER', fill=True)
        tops, marks = {0, *([lift] if lift else []), *([r.ceiling] if r.ceiling else [])}, []
        for c in v.corners:
            y = c.y + lift; self.faces(c.faces, c.x, y); self.rect(c.x, c.x + c.w, y, y + c.h, 'E-CABINET')
            if c.y: tops |= {y, y + c.h + cap}; cap and self.rect(c.x, c.x + c.w, y + c.h, y + c.h + cap, 'E-CABINET')
            else: self.line(c.x, lift + kick, c.x + c.w, lift + kick, 'E-FRONT')
            marks.append((c.unit.mark, c.x + c.w / 2 if c.w > 9 * self.k else v.start / 2 if c.x + c.w / 2 < v.start else (v.end + v.wide) / 2, y + c.h / 2))
        for u in v.units:
            y = u.y + lift; self.faces(u.faces, u.x, y); self.rect(u.x, u.x + u.w, y, y + u.h, 'E-CABINET')
            closed = u.name in ('wall_unit', 'wall_filler', 'tall_unit', 'side_panel', 'tall_oven') or u.name == 'fridge' and u.made.get('height')
            if cap and closed: self.rect(u.x, u.x + u.w, y + u.h, y + u.h + cap, 'E-CABINET')
            if u.name in ('tall_unit', 'tall_oven', *joinery.WORK) and u.name != 'washing_machine': self.line(u.x, lift + kick, u.x + u.w, lift + kick, 'E-FRONT')
            if u.y: tops |= {y}
            if u.y or u.y + u.h > 1000: tops |= {y + u.h + (cap if closed else 0)}
            mid = u.x + u.w / 2
            if u.name == 'sink_unit': self.line(mid, lift + 900, mid, lift + 1190, 'E-APPLIANCE'); self.line(mid, lift + 1190, mid + 110, lift + 1190, 'E-APPLIANCE'); self.line(mid + 110, lift + 1190, mid + 110, lift + 1150, 'E-APPLIANCE')
            if u.made.get('with', '').endswith('_hob') or u.name == 'oven_unit': self.rect(mid - u.w * .42, mid + u.w * .42, lift + 900, lift + (946 if u.made.get('with') == 'gas_hob' else 907), 'E-APPLIANCE')
            if u.w < 7.5 * self.k: marks.append((u.mark, mid, None if not u.y else y + u.h + cap))      # a board: its mark stands below or above it
            else: marks.append((u.mark, mid, y + (u.h / 2 if u.y or u.h < 1000 else 1480 if u.name in ('tall_oven', 'fridge') else 1000)))
        for a, b, stone, high in v.boards: self.rect(a, b, lift, lift + high, 'E-WORKTOP' if stone else 'E-CABINET')
        for a, b in v.tops: self.rect(a, b, lift + joinery.CARCASE, lift + joinery.TOP, 'E-WORKTOP'); tops |= {lift + joinery.TOP}
        if v.bar:                                          # the raised bar, and the panel on the worktop that carries it
            a, b = v.tops[0]; self.rect(a, b, lift + joinery.TOP, lift + v.bar - 30, 'E-CABINET'); self.rect(-v.over[0], v.wide + v.over[1], lift + v.bar - 30, lift + v.bar, 'E-WORKTOP'); tops |= {lift + v.bar}
        if v.hood:
            y = lift + v.hood.unit.y; self.faces(v.hood.unit.faces, v.hood.x, y); tops |= {y, y + v.hood.unit.h}
            marks.append((v.hood.unit.mark, v.hood.x + v.hood.w / 2, y + 60 + (v.hood.unit.h - 60) / 2))
        for a, b in v.splash: self.rect(a, b, lift + joinery.TOP, lift + joinery.TOP + r.item.opts['splashback'], 'E-FRONT')
        return tops, marks

    def draw(self):
        v, lift = self.v, self.r.lift; left, right, (tops, marks) = -v.over[0], v.wide + v.over[1], self.cabinets()
        kick = self.r.finish['plinth'] if self.r.finish else 100
        for s, a, b in marks:
            if b is None: self.text(s, a, -2.6 * self.k, 1.8)
            elif any(u.mark == s and u.w < 7.5 * self.k for u in v.units): self.text(s, a, b + 2.4 * self.k, 1.8)
            else: self.bubble(s, a, b)
        k = self.k; base, wall = {left, right, 0, v.wide}, set()
        for u in v.units: (wall if u.y else base).update((u.x, u.x + u.w))
        for c in v.corners: (wall if c.y else base).update((0, v.start) if c.x + c.w / 2 < v.start else (v.end, v.wide))
        if v.hood: wall |= {v.hood.x, v.hood.x + v.hood.w}
        self.chain(base, -11.5 * k); self.chain({left, right}, -18.5 * k)
        high = max(tops)
        if wall: self.chain(wall | {0, v.wide}, high + 6 * k)
        if any(u.name in ('tall_unit', 'tall_oven', *joinery.WORK) for u in v.units): tops |= {lift + kick}
        self.chain(tops, left - 9 * k, upright=True); self.chain({0, high}, left - 17 * k, upright=True)
        self.title(-26 * k)

    def title(self, y):
        r, v = self.r, self.v; mid = (v.wide + v.over[1] + self.more[1] - v.over[0] - self.more[0]) / 2
        self.text(' · '.join(filter(None, (r.floor, r.name, v.title))), mid, y, 3.5); self.text(f'1:{self.k:g} at A3', mid, y - 5 * self.k, 2.2)

    def serve(self):
        """The wall with its sockets and water points. Each is measured to its middle, from the left end of the cabinets and from the floor."""
        self.cabinets(); v, k = self.v, self.k; left, right = -v.over[0], v.wide + v.over[1]; edges = left - self.more[0], right + self.more[1]
        across = sorted({round(p.x): p for p in sorted(v.points, key=lambda p: -p.y)}.values(), key=lambda p: p.x)
        for n, p in enumerate(across):
            y = -(9 + STEP * n) * k; self.chain({left, p.x}, y); self.line(p.x, p.y, p.x, y - k, 'A-DIM')
        if across: self.line(left, 0, left, -(10 + STEP * (len(across) - 1)) * k, 'A-DIM')
        for far in (False, True):
            side = [p for p in v.points if (p.x > v.wide / 2) == far and p.y]
            for n, y in enumerate(sorted({p.y for p in side})):
                x = edges[1] + (10 + STEP * n) * k if far else edges[0] - (9 + STEP * n) * k; end = (min if far else max)(p.x for p in side if p.y == y)
                self.chain({0, y}, x, upright=True); self.line(end, y, x + (k if far else -k), y, 'A-DIM')
        for p in v.points: self.point(p)
        self.title(-(9 + STEP * len(across) + 4) * k)

    def point(self, p):
        layer = 'E-POWER' if p.type in ('outlet', 'switch', 'data', 'board') else 'P-PIPE'
        s = max(BOX, 3 * self.k); x, y = p.x, p.y; spot = lambda a, b: (self.x + a, self.y + b)
        def white(pts): h = self.msp.add_hatch(color=7, dxfattribs={'layer': layer}); h.rgb = (255, 255, 255); h.paths.add_polyline_path([spot(*q) for q in pts], is_closed=True)
        def dot(a, b, r): self.msp.add_circle(spot(a, b), r, dxfattribs={'layer': layer})
        box = lambda a, b, c, d: [(a, c), (b, c), (b, d), (a, d)]
        up = s / 2
        if p.type in ('outlet', 'switch', 'data'):
            for n in range(p.count):
                m = x + (n - (p.count - 1) / 2) * s; white(box(m - s / 2, m + s / 2, y - s / 2, y + s / 2)); self.rect(m - s / 2, m + s / 2, y - s / 2, y + s / 2, layer)
                if p.type == 'data': self.text('D', m, y, s * .5 / self.k, layer=layer)
                elif p.type == 'switch': self.line(m, y - s * .2, m + s * .12, y + s * .22, layer)
                elif (p.amps or 0) >= 15:                  # round pins for a strong one
                    for a, b, r in ((0, .2, .1), (-.22, -.18, .08), (.22, -.18, .08)): dot(m + a * s, y + b * s, r * s)
                else:
                    for a, b, c, d in ((-.05, .05, .08, .32), (-.32, -.14, -.22, -.12), (.14, .32, -.22, -.12)): self.rect(m + a * s, m + b * s, y + c * s, y + d * s, layer)
        elif p.type == 'board': up = 200; white(box(x - 150, x + 150, y - 200, y + 200)); self.rect(x - 150, x + 150, y - 200, y + 200, layer); self.text('DB', x, y, 2.5, layer=layer)
        else:
            r = s / 2; white([(x + r * math.cos(n * math.pi / 12), y + r * math.sin(n * math.pi / 12)) for n in range(24)]); dot(x, y, r)
            if p.type == 'tap': dot(x, y, r * .35)         # a pipe that comes out of the wall
            elif p.type == 'drain': q = r * .707; self.line(x - q, y - q, x + q, y + q, layer); self.line(x - q, y + q, x + q, y - q, layer)
            else: self.msp.add_lwpolyline([spot(x + a * r, y + b * r) for a, b in ((-.6, .4), (-.6, -.4), (.6, .4), (.6, -.4))], close=True, dxfattribs={'layer': layer})
        self.text(p.mark, x, y + up + 2 * self.k, 2.5, layer=layer)


def write(m, out, stem, runs, points=False):
    """The walls with their cabinets, or with points only those that have sockets or water points, the cabinets in grey."""
    layers = [(n, 9, 18) if points and n in PALE else (n, c, lw) for n, c, lw in LAYERS + ([('E-POWER', 30, 35), ('P-PIPE', 5, 35)] if points else [])]
    walls = pointed(runs) if points else views(runs); scale, sheets = arrange(walls); doc = begin(layers, scale)
    names, far = [], (cad.VW + 40) * scale                 # the sheets lie side by side in the model space
    for i, page in enumerate(sheets):
        for w, x, y in page:
            r, v, _, high, *_ = w; left, _, _, above = around(w); more = past(v) if points else (0, 0)
            one = Wall(doc, r, v, i * far + (x + left) * scale + v.over[0] + more[0], -(y + above) * scale - high, scale, more)
            one.serve() if points else one.draw()
        said = ['Sizes in mm, to the middle of each point: from the left', 'end of the cabinets, and from the finished floor.', 'Cabinets in grey. Points can be behind them.'] if points else ['Dashed lines meet at the hinge side of a door.', 'Grey: the corner, where the other wall begins.', 'Sizes in mm, as drawn in the plan.']
        names.append(sheet(doc, m, i, len(sheets), scale, middle(page, scale, i * far), 'Sockets and water' if points else 'Elevations', lambda text, page=page: (listed if points else cabinets)(page, text), said))
    save(doc, m, out, stem, names, scale)
    return scale


def begin(layers, scale):
    """An empty drawing with these layers, whose sizes are made for this scale."""
    doc = ezdxf.new('R2013'); doc.units = ezdxf.units.MM
    doc.styles.add('PLAN', font=sheetwords.CAD.get(sheetwords.NOW.get(), 'arial.ttf'))
    for n, c, lw in layers: doc.layers.add(n, color=c, lineweight=lw)
    doc.layers.get('S-VIEWPORT').dxf.plot = 0
    doc.linetypes.add('HINGE', [3, 2, -1], description='Hinge side __ __ __')       # in mm on the sheet
    if 'E-HINGE' in doc.layers: doc.layers.get('E-HINGE').dxf.linetype = 'HINGE'
    doc.header['$LTSCALE'] = 1; doc.header['$PSLTSCALE'] = 1
    ds = doc.dimstyles.new('ELEVATION')
    for key, value in dict(dimtxsty='PLAN', dimtxt=2.2 * scale, dimlfac=1, dimscale=1, dimdec=0, dimzin=8, dimtad=1, dimgap=.6 * scale, dimtsz=.9 * scale, dimasz=.9 * scale, dimexo=1.2 * scale, dimexe=1.2 * scale, dimdle=0,
                           dimclrd=8, dimclre=8, dimclrt=7, dimtih=0, dimtoh=0, dimtix=1, dimtofl=1, dimse1=1, dimse2=1).items(): ds.dxf.set(key, value)
    return doc


def middle(page, scale, x):
    """The middle of what a sheet shows, in the model space. x: where the sheet begins."""
    used = max(x + w[2] / scale + sum(around(w)[:2]) for w, x, _ in page), max(y + w[3] / scale + sum(around(w)[2:]) for w, _, y in page)
    return x + used[0] * scale / 2, -used[1] * scale / 2


def save(doc, m, out, stem, names, scale):
    """Write the DXF, and the sheets with these names as a PDF and pictures."""
    doc.layouts.delete('Layout1') if 'Layout1' in doc.layouts and len(doc.layouts) > 2 else None
    doc.set_modelspace_vport(height=cad.VH * scale, center=(WIDE * scale / 2, -HIGH * scale / 2))
    dxf = out / f'{stem}.dxf'; doc.saveas(dxf)
    done = ezdxf.readfile(dxf)                             # render what was saved, not what is in memory
    if errors := done.audit().errors: raise RuntimeError(f'The DXF has errors: {errors[:3]}')
    done.header['$LTSCALE'] = 1 / scale                    # ezdxf cuts dashes in mm on the sheet, and then multiplies them by the scale
    schedule.book((cad.picture(done, name, m) for name in names), out, stem)


def sheet(doc, m, i, many, scale, middle, title, rows, said):
    """One A3 sheet with its title block. rows(text) writes the list in it, and said are its notes."""
    name = f'A3 Sheet {i + 1}'; ps = doc.layouts.new(name)
    ps.page_setup(size=(420, 297), margins=(0, 0, 0, 0), units='mm')
    ps.add_viewport(center=(10 + cad.VW / 2, 148.5), size=(cad.VW, cad.VH), view_center_point=middle, view_height=cad.VH * scale, status=2).dxf.layer = 'S-VIEWPORT'
    X, mark = SIDE, getattr(m, 'brand', None) or {}
    width = lambda s: max(1, sheetwords.width(s))

    def line(*p, lw=25): ps.add_line(p[:2], p[2:], dxfattribs={'layer': 'S-TITLE', 'lineweight': lw})

    def text(s, x, y, h, color=7, most=80):
        s = say(s); ps.add_text(s, height=min(h, most / width(s)), dxfattribs={'layer': 'S-TITLE', 'style': 'PLAN', 'color': color}).set_placement((x, y), align=TA.LEFT)
    ps.add_lwpolyline([(10, 10), (410, 10), (410, 287), (10, 287)], close=True, dxfattribs={'layer': 'S-TITLE', 'lineweight': 50})
    line(318, 10, 318, 287, lw=50)
    if mark.get('firm'): left = X + (brand.fit(m, 11, 30)[0] + 3 if mark.get('path') else 0); text(own(mark['firm']), left, 277, 3.4, most=X + 82 - left)
    text(own(m.name.upper()), X, 264, 7); text(title + (f' · sheet {i + 1} of {many}' if many > 1 else ''), X, 255, 4.5); line(318, 249, 410, 249)
    text('SCALE', X, 240, 2.5, 8); text(f'1:{scale} at A3', X, 233, 4)
    if m.date: text('DATE', X + 42, 240, 2.5, 8); text(own(str(m.date)), X + 42, 233, 4, most=40)
    line(318, 226, 410, 226)
    rows(text)
    line(318, 54, 410, 54); text('NOTES', X, 47, 2.5, 8)
    notes = sheetwords.lines(said, 44) + sheetwords.lines(brand.site_note(mark), 44) + (list(map(own, brand.wrap(mark['disclaimer'], 58))) if mark.get('disclaimer') else [])
    gap = min(4.6, 29 / max(1, len(notes) - 1))
    for n, s in enumerate(notes): text(s, X, 41 - gap * n, min(2.4, gap * .7))
    return name


def cabinets(page, text):
    """The cabinets of a sheet in its title block: mark, kind and size."""
    X, seen = SIDE, {}
    for (r, v, *_), *_ in page:
        for u in [*v.units, *(c.unit for c in v.corners), *([v.hood.unit] if v.hood else [])]: seen[u.mark] = (u, r)
    order = sorted(seen, key=lambda s: ('BWTPA'.index(s[0]), int(s[1:])))
    step = min(4.6, 152 / max(1, len(order)))
    text('CABINETS · width × height × depth', X, 218, 2.5, 8)
    for n, s in enumerate(order):
        c = cabinetlist.cabinet(*seen[s]); y = 211 - step * n; h = min(2.4, step * .62)
        text(s, X, y, h); text(c['cabinet'], X + 10, y, h, most=38); text(f'{c["width"]} × {c["height"]} × {c["depth"]}', X + 50, y, h, most=32)


def listed(page, text):
    """The points of a sheet in its title block: number, what it is and for what, from the left, above the floor."""
    X, rows = SIDE, [(p, w[1]) for w, *_ in page for p in w[1].points]
    text('POINTS', X, 218, 2.5, 8); text('FROM LEFT', X + 50, 218, 1.9, 8); text('HEIGHT', X + 69, 218, 1.9, 8)
    step = min(4.6, 152 / max(1, len(rows)))
    for n, (p, v) in enumerate(rows):
        y, h = 211 - step * n, min(2.4, step * .62)
        what = SERVICES[p.type][0] + (f' ×{p.count}' if p.count > 1 else '') + (f', {p.amps:g} A' if p.amps else '') + (f' · {p.label}' if p.label else '')
        text(p.mark, X, y, h); text(what, X + 7, y, h, most=41); at = joinery.half_up(p.x + v.over[0]); text(f'{at}' if at >= 0 else f'{-at} before', X + 50, y, h); text(f'{p.y:g}', X + 69, y, h)

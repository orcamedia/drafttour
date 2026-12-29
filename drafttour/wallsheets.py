"""Draw chosen walls of a room from the front, as the Wall view of Studio sees them: a 1:1 mm DXF with native dimensions, and A3 sheets in a PDF."""
import base64
import math
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

from . import elevations, joinery, sheetwords
from .elevations import STEP, TA
from .model import SERVICES, PlanError

LAYERS = [('E-OUTLINE', 7, 25), ('E-DETAIL', 8, 13), ('E-HINGE', 8, 13), ('E-ROOM', 7, 50), ('E-POWER', 30, 35), ('P-PIPE', 5, 35), ('A-DIM', 8, 13), ('A-TEXT', 7, 18), ('S-TITLE', 7, 35), ('S-VIEWPORT', 9, 0)]
AROUND = 26, 26, 36, 16                                   # what the sizes and the title take around a wall, in mm on the sheet
ROWS = 33                                                 # how many things one title block lists at a size that is easy to read
SCALES = [10, 20, 25, 50, 75, 100]
MOST = dict(walls=200, lines=60000, things=400)           # more than any real wall has
POINTS = {k for k, v in SERVICES.items() if v[2] == 'at'}
CLEAR = 1.8                                               # sizes closer than this on the sheet could not be read


def read(raw):
    """The walls as the editor sends them, each number checked."""
    def number(v):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > 1e6: raise ValueError('a wall needs plain numbers')
        return float(v)

    def words(v, most=80): return ' '.join(str(v or '').split())[:most]

    def lines(rows):
        if len(rows) > MOST['lines']: raise PlanError('This wall has too many lines to draw. Hide a detailed model, then try again.')
        return [tuple(number(v) for v in (a, b, c, d)) for a, b, c, d in rows]

    if not isinstance(raw, list) or not raw: raise PlanError('Choose at least one wall.')
    if len(raw) > MOST['walls']: raise PlanError(f'Choose no more than {MOST["walls"]} walls at a time.')
    walls = []
    for w in raw:
        long, high = number(w['long']), number(w['high'])
        if long < 1 or high < 1: raise ValueError('a wall needs a length and a height')
        things = []
        for t in w['things'][:MOST['things']]:
            point = t.get('point')
            if point is not None and point not in POINTS: raise ValueError('unknown point')
            count = t.get('count') or 1
            things.append(NS(name=words(t['name']), x=(number(t['u0']), number(t['u1'])), y=(number(t['z0']), number(t['z1'])), deep=number(t.get('deep') or 0), kind=words(t.get('kind'), 20), size=t.get('size') is True,
                             hinges=[number(h) for h in (t.get('hinges') or [])[:4]], arch=t.get('arch') is True, open=t.get('open') is True, type=point, count=int(min(6, max(1, number(count)))), amps=number(t['amps']) if t.get('amps') else None, label=words(t.get('label'), 40)))
        walls.append(NS(title=words(w['title'], 160), long=long, high=high, outline=lines(w['outline']), detail=lines(w['detail']), things=things))
    return walls


def cuts(ends, things, axis, gap):
    """Where a row of sizes is cut: at the ends, and at the sides of things, the largest first, as long as every size can be read."""
    out = list(ends)
    area = lambda t: (t.x[1] - t.x[0]) * (t.y[1] - t.y[0])
    for t in sorted(things, key=area, reverse=True):
        for v in getattr(t, axis):
            if ends[0] < v < ends[1] and all(abs(v - c) >= gap for c in out): out.append(v)
    return sorted(out)


class Face(elevations.Wall):
    """One wall. Its left end stands at x, and its floor at y."""
    def __init__(self, doc, w, x, y, scale):
        super().__init__(doc, None, None, x, y, scale)
        self.w = w

    def draw(self):
        w, k = self.w, self.k
        for layer, lines in (('E-DETAIL', w.detail), ('E-OUTLINE', w.outline)):
            for line in lines: self.line(*line, layer)
        self.rect(0, w.long, 0, w.high, 'E-ROOM')
        for t in w.things: self.door(t)
        for t in w.things:
            if t.type: self.point(NS(type=t.type, x=sum(t.x) / 2, y=sum(t.y) / 2, count=t.count, amps=t.amps, mark=t.mark))
        self.marks()
        sized = [t for t in w.things if t.size and not t.type]
        low = [t for t in sized if t.y[0] < 300]; top = [t for t in sized if t not in low]
        gap = CLEAR * k; ends = 0, w.long
        row = cuts(ends, low, 'x', gap); self.chain(row, -11.5 * k)
        if row != list(ends): self.chain(ends, -18.5 * k)
        if (row := cuts(ends, top, 'x', gap)) != list(ends): self.chain(row, w.high + 6 * k)
        for far in (False, True):
            row = cuts((0, w.high), [t for t in sized if (sum(t.x) > w.long) == far], 'y', gap)
            if len(row) > 2: self.chain(row, w.long + 12 * k if far else -9 * k, upright=True)
        self.chain((0, w.high), -17 * k, upright=True)
        self.text(w.title, w.long / 2, -26 * k, min(3.5, max(1.8, (w.long / k + 40) / max(1, len(w.title)) / .62))); self.text(f'1:{k:g} at A3', w.long / 2, -31 * k, 2.2)

    def door(self, t):
        """Dashed lines that meet at the hinge of each leaf."""
        if not t.hinges: return
        a, b = t.x; wide = (b - a) / len(t.hinges)
        for n, h in enumerate(sorted(t.hinges)):
            p, q = a + n * wide, a + (n + 1) * wide
            side, free = (p, q) if abs(h - p) < abs(h - q) else (q, p)
            top = t.y[1] if not t.arch else t.y[1] - wide / 2
            self.line(free, 0, side, top / 2, 'E-HINGE'); self.line(free, top, side, top / 2, 'E-HINGE')

    def marks(self):
        """The number of each thing, on it where that is free."""
        w, k = self.w, self.k; r, taken = 3.4 * k, []
        free = lambda x, y, me: all(math.dist((x, y), q) > 2.2 * r for q in taken) and not any(o is not me and (o.x[1] - o.x[0]) * (o.y[1] - o.y[0]) < (me.x[1] - me.x[0]) * (me.y[1] - me.y[0])
                                                                                            and o.x[0] - r < x < o.x[1] + r and o.y[0] - r < y < o.y[1] + r for o in w.things)
        for t in w.things:
            if t.type: taken.append((sum(t.x) / 2, sum(t.y) / 2 + elevations.BOX / 2 + 3 * k))
        for t in sorted((t for t in w.things if not t.type), key=lambda t: (t.x[1] - t.x[0]) * (t.y[1] - t.y[0])):
            (a, b), (c, d) = (max(0, t.x[0]), min(w.long, t.x[1])), (max(0, t.y[0]), min(w.high, t.y[1]))
            inside = [(a + (b - a) * u, c + (d - c) * v) for v in (.5, .3, .7, .15, .85) for u in (.5, .3, .7, .15, .85)] if min(b - a, d - c) > 2.4 * r else []
            beside = [((a + b) / 2, d + 1.4 * r), (b + 1.4 * r, (c + d) / 2), (a - 1.4 * r, (c + d) / 2), ((a + b) / 2, c - 1.4 * r)]
            mid = (a + b) / 2, (c + d) / 2; room = lambda p: r < p[0] < w.long - r and r < p[1] < w.high - r; apart = lambda p: all(math.dist(p, q) > 2.2 * r for q in taken)
            spot = next((p for p in [*inside, *filter(room, beside)] if free(*p, t)), None)
            if not spot:                                   # the nearest free place around it, with a line to it
                ring = [(mid[0] + n * r * math.cos(q * math.pi / 8), mid[1] + n * r * math.sin(q * math.pi / 8)) for n in (2, 3, 4, 5, 6, 8, 10, 13, 16, 20) for q in range(16)]
                spot = next((p for p in ring if room(p) and apart(p)), mid)
                if spot != mid: self.line(*spot, *mid, 'A-DIM')
            taken.append(spot); self.bubble(t.mark, *spot)


def pages(walls, scale):
    """The sheets at this scale, or None when a wall is too large. No sheet lists more than fits its title block."""
    out = elevations.pack([(w, None, w.long, w.high, AROUND) for w in walls], scale)
    if not out: return None
    done, group, rows = [], [], 0
    for w in walls:
        if group and rows + len(w.things) + 1 > ROWS: done.append(group); group, rows = [], 0
        group.append(w); rows += len(w.things) + 1
    if len(done) + 1 == 1: return out
    return [page for g in [*done, group] for page in elevations.pack([(w, None, w.long, w.high, AROUND) for w in g], scale)]


def arrange(walls, scale=None):
    """(scale, sheets): the asked scale, or else the largest at which every wall fits, or the next one when that saves a sheet."""
    wanted = [s for s in [*SCALES, 150, 200, 300, 500, 1000, 5000] if not scale or s >= scale]
    fits = [(s, p) for s in wanted if (p := pages(walls, s))]
    if not fits: raise PlanError('This wall is too large for an A3 sheet.')
    if not scale and len(fits) > 1 and fits[1][0] <= 25 and len(fits[1][1]) < len(fits[0][1]): return fits[1]
    return fits[0]


def listed(page, text):
    """What stands on the walls of a sheet, in its title block: number, name, size, from the left and above the floor."""
    X = elevations.SIDE; walls = [w[0] for w, *_ in page]; rows = sum(len(w.things) + (len(walls) > 1) for w in walls)
    text('ON THE WALL', X, 218, 2.5, 8); text('W × H × D', X + 37, 218, 1.9, 8); text('LEFT', X + 63, 218, 1.9, 8); text('ABOVE', X + 73, 218, 1.9, 8)
    step = min(4.6, 152 / max(1, rows)); h = min(2.3, step * .62); y = 211; whole = joinery.half_up
    for w in walls:
        if len(walls) > 1: text(w.title, X, y, h, 8); y -= step
        for t in w.things:
            text(t.mark, X, y, h, most=6)
            if t.type:
                what = SERVICES[t.type][0] + (f' ×{t.count}' if t.count > 1 else '') + (f', {t.amps:g} A' if t.amps else '') + (f' · {t.label}' if t.label else '')
                text(what, X + 7, y, h, most=54); text(f'{whole(sum(t.x) / 2)}', X + 63, y, h, most=9); text('not set' if t.open else f'{whole(sum(t.y) / 2)}', X + 73, y, h, most=11)
            else:
                text(t.name, X + 7, y, h, most=28); text(' × '.join(f'{whole(v)}' for v in (t.x[1] - t.x[0], t.y[1] - t.y[0], t.deep) if v), X + 37, y, h, most=24)
                text(f'{whole(t.x[0])}', X + 63, y, h, most=9); text(f'{whole(t.y[0])}', X + 73, y, h, most=11)
            y -= step


def write(m, out, stem, walls, scale=None):
    """Make the DXF, the PDF and a picture of each sheet. Returns the scale."""
    n = 0
    for w in walls:
        w.things.sort(key=lambda t: (bool(t.type), t.kind == 'finish', t.x[0], t.y[0]))
        for t in w.things: n += 1; t.mark = str(n)
    scale, sheets = arrange(walls, scale); doc = elevations.begin(LAYERS, scale); names, far = [], (elevations.cad.VW + 40) * scale
    said = ['Sizes in mm, seen from the front.', 'LEFT and ABOVE: from the left end of the wall and the', 'floor to the corner of a thing, or the middle of a point.', 'Dashed lines meet at the hinge side of a door.']
    for i, page in enumerate(sheets):
        for (w, *_), x, y in page: Face(doc, w, i * far + (x + AROUND[0]) * scale, -(y + AROUND[3]) * scale - w.high, scale).draw()
        names.append(elevations.sheet(doc, m, i, len(sheets), scale, elevations.middle(page, scale, i * far), 'Walls', lambda text, page=page: listed(page, text), said))
    elevations.save(doc, m, out, stem, names, scale)
    return scale


def studio(m, job):
    """The answer to Studio: the PDF and the drawing for CAD, for a page that saves them itself."""
    walls, scale = read(job.get('walls')), job.get('scale')
    if scale not in (None, *SCALES): raise PlanError('Choose a scale from the list.')
    with tempfile.TemporaryDirectory() as folder:
        with sheetwords.use('en' if sheetwords.lacks(m.language) else m.language): done = write(m, Path(folder), 'walls', walls, scale)
        sheets = len(list(Path(folder).glob('walls*.png')))
        return dict(scale=done, sheets=sheets, **{kind: base64.b64encode((Path(folder) / f'walls.{kind}').read_bytes()).decode() for kind in ('pdf', 'dxf')})

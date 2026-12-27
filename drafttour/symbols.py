"""2D furniture symbols, drawn once and used by the CAD drawing, the web line drawing and the mini map.

Every function gets the footprint (w wide, l deep, mm) and returns (layer, outline, detail). Coordinates are
centred, y up, with the front (where a person sits or stands) facing -y. Shapes: ('p', [(x, y, bulge)...], closed)
or ('c', x, y, radius).
"""
import math

from . import cabinets, models, showers, tubs, walllights


def rect(x0, y0, x1, y1):
    return ('p', [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)], True)


def line(x0, y0, x1, y1):
    return ('p', [(x0, y0, 0), (x1, y1, 0)], False)


def poly(*pts):
    return ('p', [(x, y, 0) for x, y in pts], True)


def rounded(x1, y1, x2, y2, r):
    k = math.tan(math.pi / 8)
    return ('p', [(x1 + r, y1, 0), (x2 - r, y1, k), (x2, y1 + r, 0), (x2, y2 - r, k),
                  (x2 - r, y2, 0), (x1 + r, y2, k), (x1, y2 - r, 0), (x1, y1 + r, k)], True)


def box(w, l):
    return rect(-w / 2, -l / 2, w / 2, l / 2)


def chair(x, y, s=1):
    """Office chair: x = centre, y = edge against the desk, s = -1 when it sits above."""
    k = .35 * s
    Y = lambda v: y - s * v
    return [('p', [(x - 220, Y(0), 0), (x - 220, Y(380), k), (x + 220, Y(380), 0), (x + 220, Y(0), 0)], False),
            ('p', [(x - 235, Y(330), 0), (x - 235, Y(400), k), (x + 235, Y(400), 0), (x + 235, Y(330), 0)], False),
            *[rounded(x + a, min(Y(350), Y(60)), x + a + 60, max(Y(350), Y(60)), 25) for a in (-290, 230)]]


def desk(w, l, o):
    t = l / 2
    pc = [[(-225, -50), (-45, -50), (-45, -220), (-165, -220), (-225, -270)],
          [(15, -230), (135, -110), (385, -380), (265, -500)], [(95, -240), (150, -190), (310, -370), (255, -420)],
          [(175, -90), (235, -35), (500, -310), (440, -365)]]
    k = dict(left=-1, right=1).get(o.get('drawers'), 0)     # a unit of three drawers under one end, and the person sits further to the other
    a, b = sorted((k * w / 2, k * (w / 2 - 300)))
    unit = [rect(a, -t, b, t), *(line(a, t - 2 * t * n / 3, b, t - 2 * t * n / 3) for n in (1, 2))] if k else []
    return 'A-FURNITURE', [rounded(-w / 2, -t, w / 2, t, 70)], \
        [*(poly(*[(x, y + t) for x, y in p]) for p in pc if l >= 550 and w >= 1050 and not k), *unit, *(chair(-5 - 150 * k, -t) if o.get('chairs') != 'none' else [])]


def bench(w, l, o):
    n = o.get('seats', max(1, round(w / 1200)))
    return 'A-WORKSTATION', [box(w, l)], [line(-w / 2, 0, w / 2, 0),
                                          *(line(-w / 2 + w * i / n, -l / 2, -w / 2 + w * i / n, l / 2) for i in range(1, n))]


def sofa(w, l, o):
    a, b, n = 172, 175, o.get('seats') or max(1, round((w - 344) / 560))
    return 'A-FURNITURE', [rounded(-w / 2, -l / 2, w / 2, l / 2, 90)], [
        line(-w / 2 + a, -l / 2, -w / 2 + a, l / 2), line(w / 2 - a, -l / 2, w / 2 - a, l / 2),
        line(-w / 2 + a, l / 2 - b, w / 2 - a, l / 2 - b),
        *(line(x, -l / 2, x, l / 2 - b) for x in (-w / 2 + a + (w - 2 * a) * i / n for i in range(1, n)))]


def corner_sofa(w, l, side):
    """A sofa with a long seat at one end, seen from above: k = 1 with that seat at x > 0. cornerSofa in editor/mirror.js draws the same."""
    k, a, b = 1 if side == 'right' else -1, 172, 175
    c, y, r, t = w / 2 - .36 * w, -.1 * l, min(90, .15 * w, .15 * l), k * math.tan(math.pi / 8)      # where the long seat begins, the front of the others, round corners
    ring = [(-w / 2 + r, y, 0), (c, y, 0), (c, -l / 2 + r, t), (c + r, -l / 2, 0), (w / 2 - r, -l / 2, t), (w / 2, -l / 2 + r, 0),
            (w / 2, l / 2 - r, t), (w / 2 - r, l / 2, 0), (-w / 2 + r, l / 2, t), (-w / 2, l / 2 - r, 0), (-w / 2, y + r, t)]
    n = max(1, round((c + w / 2 - a) / 700))
    lines = [(-w / 2 + a, y, -w / 2 + a, l / 2), (w / 2 - a, y, w / 2 - a, l / 2), (w / 2 - a, y, w / 2, y), (-w / 2 + a, l / 2 - b, w / 2 - a, l / 2 - b),
             *((x, y, x, l / 2 - b) for x in (c + (-w / 2 + a - c) * i / n for i in range(n)))]
    return 'A-FURNITURE', [('p', [(k * u, v, q) for u, v, q in ring], True)], [line(k * p, q, k * u, v) for p, q, u, v in lines]


def coffee_table(w, l, o):
    return 'A-FURNITURE', [box(w, l)], [rect(-w / 2 + 50, -l / 2 + 50, w / 2 - 50, l / 2 - 50)]


def table(w, l, o):
    n = o.get('seats', max(1, round(w / 850)))
    xs = [-w / 2 + w * (i + .5) / n for i in range(n)]
    return 'A-FURNITURE', [box(w, l)], [s for x in xs for s in chair(x, -l / 2) + chair(x, l / 2, -1)] + ([turned(s) for k in (-1, 1) for s in chair(0, -w / 2, 1) for s in [(s, k)]] if o.get('ends') else [])


def seat(w, l, o):
    t = l / 2
    return 'A-FURNITURE', [rounded(-w / 2, -t, w / 2, t, min(w, l) * .2)], [line(-w / 2 + w * .12, t - l * .14, w / 2 - w * .12, t - l * .14)]


def turned(a):
    """A chair drawn below the table, moved to the right (k=1) or left (k=-1) end."""
    (kind, pts, closed), k = a
    return (kind, [(-k * y, k * x, b) for x, y, b in pts], closed)


def basin(w, l, o):
    t = l / 2
    if w >= 750 or o.get('design') == 'vanity':            # one or two bowls on a worktop, as in the tour
        n = 2 if w >= 1400 else 1
        a, b = min(240, w * .3 / n), min(185, l * .38)
        side = n == 1 and w >= 750 and o.get('design') == 'vanity'               # the tap stands beside the bowl
        shift = -50 if side and w >= 1000 and o.get('wall_lights') is not False else 0
        bowls = [-w / 4, w / 4] if n == 2 else [shift]
        return 'A-FIXTURE', [box(w, l)], [s for x in bowls for s in (rounded(x - a, -20 - b, x + a, -20 + b, b), ('c', x, -20, 22),
                                                                     ('c', x + a + 45 if side else x, 20 if side else t - 45, 20))]
    return 'A-FIXTURE', [box(w, l)], [rounded(-w / 2 + 50, -t + 50, w / 2 - 50, t - 130, 50), line(0, t - 30, 0, t - 200),
                                      ('c', 0, t - 270, 22)]


def wc(w, l, o):
    t, r = l / 2, w / 2 - 15
    bowl = lambda r, y: ('p', [(-r, y, 0), (-r, t - l + w / 2 - 15, 1), (r, t - l + w / 2 - 15, 0), (r, y, 0)], True)
    return 'A-FIXTURE', [rect(-w / 2, t - 200, w / 2, t), bowl(r, t - 200)], [bowl(r - 60, t - 270)]


def shower(w, l, o):
    """The drain, the rain head, the glass as double lines, and the swing of a door."""
    o = showers.parts(w, o); t, drain = l / 2, min(400, w / 2 - abs(o['head']) - 60)
    out = [rect(o['head'] - drain, t - 110, o['head'] + drain, t - 60), ('c', o['head'], t - min(450, l / 2), 125)]
    if q := o['panel']: out += [line(q[0], -t + y, q[1], -t + y) for y in (12, 24)]
    if q := o['door']:
        k = 1 if o['hinge'] > 0 else -1; wide = q[1] - q[0]
        out += [line(q[0], -t + 12, q[1], -t + 12), line(o['hinge'], -t, o['hinge'], -t - wide), ('p', [(o['hinge'], -t - wide, k * -.41421), (o['hinge'] - k * wide, -t, 0)], False)]
    for s in (-1, 1):
        if ('left' if s < 0 else 'right') in o['glass']: out += [line(s * (w / 2 - x), -t, s * (w / 2 - x), t) for x in (12, 24)]
    return 'A-FIXTURE', [box(w, l)], out


def tub(w, l, o):
    """The rim as two ovals, the drain, and the tap that stands behind it."""
    t = l / 2; return 'A-FIXTURE', [('p', tubs.ring(w, l), True)], [('p', tubs.ring(w, l, 45), True), ('c', 0, -tubs.BACK / 2, 28), ('c', 0, t - 45, 22), line(0, t - 67, 0, t - 260)]


def bed(w, l, o):
    t, n = l / 2, o.get('pillows', 2 if w > 1200 else 1)
    pw = (w - 100 * (n + 1)) / n if n else 0
    if 'pillows' in o: pw = min(pw, 750)
    return 'A-FURNITURE', [box(w, l)], [line(-w / 2, t - 600, w / 2, t - 600),
                                        *(rounded(x, t - 480, x + pw, t - 100, 60) for x in ((i - n / 2) * (pw + 100) + 50 for i in range(n)))]


def bar(w, l, o):
    n = o.get('seats', max(1, round(w / 480)))
    return 'A-JOINERY', [box(w, l)], [('c', -w / 2 + w * (i + .5) / n, -l / 2 - 260, 165) for i in range(n)]


def decor(w, l, o):
    """Vases, books, lamps and pictures: in the tour, but left out of the drawing."""
    return 'A-FURNITURE', [], []


def plain(layer, cross=False):
    def f(w, l, o):
        return layer, [box(w, l)], [line(-w / 2, -l / 2, w / 2, l / 2), line(-w / 2, l / 2, w / 2, -l / 2)] if cross else []
    return f


def kitchen(w, l, o):
    """A worktop. With units in it: a line between them, the sink, the hob, and a cross for what is as high as a wall unit."""
    if 'fronts' in o.get('parametric', {}):                # round at its two front corners. y is up here, so the front is below
        r = o['parametric']['radius']; k = math.tan(math.pi / 8) if r else 0; x, y = w / 2, l / 2
        return 'A-JOINERY', [('p', [(-x, y, 0), (-x, r - y, k), (r - x, -y, 0), (x - r, -y, k), (x, r - y, 0), (x, y, 0)], True)], []
    if 'parametric' in o:
        cols = o['parametric']['columns']
        return 'A-JOINERY', [box(w, l)], [line(x, -l / 2, x, l / 2) for x in
                                           (w * (i / cols - .5) for i in range(1, cols))]
    if cabinets.joined(o):                                 # each run on its own, turned to where it stands. y is up here, z is down
        put = lambda q, x, y: (lambda p: (p[0], -p[1]))(cabinets.turned(q, x, -y))
        out = []
        for q in cabinets.legs(w, l, o):
            for s in [*kitchen(q['w'], q['l'], dict(units=q['units'], tall=q['tall']))[2], line(-q['w'] / 2, -q['l'] / 2, -q['w'] / 2, q['l'] / 2), line(q['w'] / 2, -q['l'] / 2, q['w'] / 2, q['l'] / 2)]:
                out.append(('c', *put(q, s[1], s[2]), s[3]) if s[0] == 'c' else ('p', [(*put(q, x, y), bulge) for x, y, bulge in s[1]], s[2]))
        if 'island' in o:                                  # the cabinets under the worktop: their back, and their ends when those are closed
            end, over, back, deep = cabinets.island(l, o); x = w / 2 - end
            edge = cabinets.raised(l, o)[1] if o['island'].get('bar') else over      # a raised bar covers what is under it
            out += [line(-x, l / 2 - v, x, l / 2 - v) for v in dict.fromkeys((edge, over + back)) if v]
        return 'A-JOINERY', [poly(*[(x, -z) for x, z in cabinets.ring(w, l, o)])], out
    out, x, front = [], -w / 2, l / 2 - o.get('tall', l)      # front: that of the tall cabinets, which can be deeper
    for name, wide, *made in o.get('units', []):
        x0, x = x, x + wide
        if x < w / 2 - 1: out.append(line(x, -l / 2, x, l / 2))
        mid = (x0 + x) / 2
        if name == 'sink_unit': out += [rounded(mid - wide * .4, -l * .33, mid + wide * .4, l * .28, 40), ('c', mid, 0, 40)]
        if name == 'oven_unit' or made and made[0].get('with') in cabinets.HOBS: out += [('c', mid + wide * a, l * b, l * r) for a, b, r in ((-.23, -.18, .15), (.23, -.18, .125), (-.23, .2, .125), (.23, .2, .17))]
        if name in cabinets.TALL and name != 'side_panel': out += [line(x0, front, x, l / 2), line(x0, l / 2, x, front)]
    return 'A-JOINERY', [box(w, l)], out


def locker(w, l, o):
    n = max(1, round(w / 600))                              # a door about every 600 mm, as the tour shows them
    return 'A-JOINERY', [box(w, l)], [line(-w / 2 + w * i / n, -l / 2, -w / 2 + w * i / n, l / 2) for i in range(1, n)]


def plant(w, l, o):
    return 'A-FURNITURE', [('c', 0, 0, w / 2)], [line(-w / 2, 0, w / 2, 0), line(0, -w / 2, 0, w / 2)]


def wall_light(w, l, o):
    p = walllights.parts(w, l); return 'A-FURNITURE', [('c', *p['tube'])], [rect(*p["arm"])]


SYMBOLS = dict(desk=desk, bench=bench, sofa=sofa, coffee_table=coffee_table, table=table, basin=basin, wc=wc, shower=shower, tub=tub, bed=bed,
               plant=plant, counter=plain('A-JOINERY'), kitchen=kitchen, shelf=plain('A-JOINERY', True),
               cupboard=plain('A-JOINERY', True), locker=locker, cabinet=kitchen, rug=plain('A-FURNITURE'), box=plain('A-FURNITURE'), bar=bar, fridge=plain('A-JOINERY', True), divider=plain('A-WORKSTATION'),
               screen=plain('A-FURNITURE'), chair=seat, decor=decor, wall_light=wall_light)


def drawn(i):
    """The symbol of an item of a plan: (layer, outline, detail). A corner sofa shows on which hand its long seat is."""
    side = i.type == 'sofa' and models.entry(i.model).get('long')
    if side: return corner_sofa(i.w, i.l, dict(left='right', right='left')[side] if i.opts.get('flipped') else side)
    return SYMBOLS[i.type](i.w, i.l, i.opts)


def svg(shapes):
    """Shapes as one SVG path, y down."""
    f = lambda v: f'{round(v, 1):g}'
    out = []
    for s in shapes:
        if s[0] == 'c':
            _, x, y, r = s
            out.append(f'M{f(x - r)} {f(-y)}a{f(r)} {f(r)} 0 1 0 {f(2 * r)} 0a{f(r)} {f(r)} 0 1 0 {f(-2 * r)} 0')
            continue
        pts = s[1]
        d = f'M{f(pts[0][0])} {f(-pts[0][1])}'
        for a, b in zip(pts, pts[1:] + (pts[:1] if s[2] else [])):
            if a[2]:
                r = math.dist(a[:2], b[:2]) * (1 + a[2] ** 2) / (4 * abs(a[2]))
                d += f'A{f(r)} {f(r)} 0 {int(abs(a[2]) > 1)} {int(a[2] < 0)} {f(b[0])} {f(-b[1])}'
            else:
                d += f'L{f(b[0])} {f(-b[1])}'
        out.append(d)
    return ''.join(out)

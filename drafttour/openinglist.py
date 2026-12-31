"""The door and window schedule: every opening with its mark, size and how it opens, as an A3 sheet and as a spreadsheet.

Doors are D1, D2 and so on, windows W1, windows in a ceiling or the roof R1, and openings with nothing in them O1, in the order of the plan. Those of the next floor
start at 101, so that a door more downstairs does not change the marks upstairs. The floor plan has the same marks, see spots().
"""
import csv
import math

from matplotlib.patches import Polygon as Patch, Rectangle
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from . import arches, doors, photofinish, roomnames, schedule, shapes
from .model import ft_in, shape_of
from .schedule import BAND, IMP, INK, MUTED, RULE, plain

GLASS, SOLID, DASH = '#dcebf2', '#f0e9df', '#8a8a8a'
HANDS = dict(left='on its left side', right='on its right side')
MOVES = dict(left='side-hung', right='side-hung', top='top-hung', bottom='bottom-hung', slide_left='sliding', slide_right='sliding', louvre='louvred')
MOST = dict(high=11.4, wide=32)                            # the picture of an opening, in mm on the sheet
half_up = lambda v: math.floor(v + .5)


def openings(m):
    """(mark, 'door', 'window', 'roof' or 'open', the opening) for one floor. The doors of a lift come with the lift."""
    seen = dict(D=0, W=0, R=0, O=0)

    def mark(letter):
        seen[letter] += 1; n = seen[letter]
        return f'{letter}{m.level}{n:02d}' if m.level or n > 99 else f'{letter}{n}'
    return ([(mark('O' if d.passage else 'D'), 'open' if d.passage else 'door', d) for d in m.doors if not d.lift]
            + [(mark('O' if w.hatch else 'W'), 'open' if w.hatch else 'window', w) for w in m.windows]
            + [(mark('O' if q.hatch else 'R'), 'open' if q.hatch else 'roof', q) for q in m.ceiling_holes if not q.front])


def faces(o):
    """A point in front of each side of an opening: (the side to the left or top, the other side), in its own directions."""
    a, b, c, e = o.at
    put = o.pose.out if o.pose else lambda x, d: (x, d)
    x, d, off = (a + c) / 2, (b + e) / 2, 150
    return (put(a - off, d), put(c + off, d)) if o.v else (put(x, b - off), put(x, e + off))


def place(m, p):
    """The name of the room at a point. Outside the building it is Outside, and '' where the plan names no room."""
    q = Point(p)
    room = next((r.name for r in m.rooms if r.U.buffer(1).covers(q)), None)
    return room if room is not None else '' if Polygon(m.outline).covers(q) else 'Outside'


def outdoors(m, name):
    return name == 'Outside' or any(r.outdoor for r in m.rooms if r.name == name)


def made(d):
    """What a door is made of, when the plan says so."""
    said = photofinish.KINDS[d.finish]['name'] + (f', {d.color}' if d.color else '') if d.finish else f'Painted {d.color}' if d.color else ''
    carved = doors.RELIEFS[d.relief] if getattr(d, 'relief', None) else ''; more = doors.said(d); return '. '.join(q[0].upper() + q[1:] for q in (said, carved, more) if q)


def door(m, mark, d):
    a, b, c, e = d.at
    before, after = (place(m, p) for p in faces(d))
    side = sum(d.swing) > 0                                # it opens to the right or down
    start, end = (before, after) if side else (after, before)
    long, thick = (e - b, c - a) if d.v else (c - a, e - b)
    row = dict(mark=mark, room=start, to=end, width=half_up(long + 2 * d.frame), height=half_up(d.high), sill=0, head=half_up(d.high), wall=half_up(thick), arch=d.arch, shape=None, leaves='', glass='', colour='', hand='', made=made(d))
    if d.passage: return dict(row, kind='open', type='Opening', how='No door')
    count = len(d.leaves)
    clear = long / count                                   # the share of the opening that each leaf closes
    row.update(kind='door', leaves=f'{count} × {half_up(clear)}', glass=(d.look or 'clear').capitalize() if any(k['glass'] for k in d.leaves) else 'None', count=count)
    if d.trim.get('c'): row['colour'] = d.trim['c']
    if d.slide == 'panel': return dict(row, type='Sliding glass doors', how=f'{count} panels, ' + ('opens in the middle' if len({tuple(q["open"]) for q in d.leaves}) > 1 else 'slides to one side'))
    if d.slide: return dict(row, type='Double sliding door' if d.double else 'Sliding door', how='Slides into the wall' if d.slide == 'pocket' else 'Slides along the wall')
    into = f'Opens into {end}' if end and end != 'Outside' else 'Opens outwards' if end else 'Swings open'
    if d.fold: return dict(row, type='Double folding door' if count > 2 else 'Folding door', how=into)
    if d.double: return dict(row, type='Double door', how=into)
    # seen from the side it opens towards: looking against the swing, is the hinge to the right
    k, look = d.leaves[0], (-d.swing[0], -d.swing[1])
    hand = 'right' if (-look[1]) * -k['shut'][0] + look[0] * -k['shut'][1] > 0 else 'left'
    return dict(row, type='Door', how=f'{into}, hinged {HANDS[hand]}', hand=hand)


def window(m, mark, w):
    a, b, c, e = w.at
    sides = [place(m, p) for p in faces(w)]
    names = sorted(sides, key=lambda n: (outdoors(m, n), not n))      # the room first, then what is behind it
    long, thick = (e - b, c - a) if w.v else (c - a, e - b)
    row = dict(mark=mark, room=names[0], to=names[1], width=half_up(long), height=half_up(w.head - w.sill), sill=half_up(w.sill), head=half_up(w.head), wall=half_up(thick), arch=w.arch, shape=w.shape if w.form else None, leaves='', glass='', colour='', hand='', flip=(sides[0] == names[0]) == (not w.v))      # flip: does its wall run right to left from inside
    if w.hatch: return dict(row, kind='open', type='Opening', how='No glass')
    q, more = w.design, f'. Its glass goes on {half_up(w.over)} mm into the ceiling' if w.over else ''
    if w.corner: more += '. Meets the next window at the corner'
    if not q:
        n = len(w.joints) + 1
        return dict(row, kind='window', type='Glass wall' if w.glazed else 'Window', how='How it opens is not in the plan' + more, leaves=f'{n} pane' + 's' * (n > 1), glass='Clear', count=n)
    panes = shapes.panes(w.form, q)[0] if w.form else [does for r in q['opens'] for does in r]
    moves = {}
    for does in panes:
        if does != 'fixed': moves[MOVES[does]] = moves.get(MOVES[does], 0) + 1
    n, shut = len(panes), panes.count('fixed')
    how = ', '.join([f'{k} {word}' for word, k in moves.items()] + ([f'{shut} fixed'] if shut else [])) if moves else 'Does not open'
    return dict(row, kind='window', type='Window', how=how + (' · opens inwards' if q.get('inward') and any(d in ('left', 'right', 'top', 'bottom') for d in panes) else '') + more,
                leaves=f'{n} pane' + 's' * (n > 1), glass=q.get('glass', 'clear').capitalize(), colour=q.get('frame', ''), count=n)


def overhead(m, mark, q):
    """An opening in the ceiling, as it lies on the plan."""
    row = dict(mark=mark, room=place(m, q.hole.representative_point().coords[0]), to='the roof', width=half_up(q.wide), height=half_up(q.deep), sill='', head='', wall='', arch=None, shape=q.shape, leaves='', glass='', colour='', hand='')
    if q.hatch: return dict(row, kind='open', type='Opening in the ceiling', how='No glass')
    seen = q.hole.buffer(-q.look['wide'], join_style='mitre').difference(unary_union(q.bars))
    n = sum(g.area > 1000 for g in getattr(seen, 'geoms', [seen]))
    return dict(row, kind='roof', type='Window in the ceiling', how='Does not open', leaves=f'{n} pane' + 's' * (n > 1), glass=q.look.get('glass', 'clear').capitalize(), colour=q.look.get('frame', ''), count=n)


def rows(m):
    """One line per opening, lowest floor first: the doors, then the windows, those in the ceiling, and the openings with nothing in them."""
    out = []
    for f in m.floors:
        found = [dict(door(f, mark, o) if hasattr(o, 'leaves') else window(f, mark, o) if hasattr(o, 'sill') else overhead(f, mark, o), floor=f.title if len(m.floors) > 1 else '', o=o) for mark, _, o in openings(f)]
        out += sorted(found, key=lambda r: ('door', 'window', 'roof', 'open').index(r['kind']))
    return out


def write(m, out, stem):
    """PDF, PNG and CSV, for a plan that has doors or windows."""
    lines = rows(m)
    if not lines: return None
    pages = schedule.split(lines)
    biggest = min(MOST['high'] / max(r['head'] or r['height'] for r in lines), MOST['wide'] / max(r['width'] for r in lines))     # every picture at one scale
    pdf = schedule.book((sheet(m, page, lines, biggest, i, len(pages)) for i, page in enumerate(pages, 1)), out, stem)
    with (out / f'{stem}.csv').open('w', newline='', encoding='utf-8-sig') as f:    # the mark tells Excel that accents are UTF-8
        w = csv.writer(f)
        w.writerow(['floor', 'mark', 'type', 'room', 'to', 'how_it_opens', 'width_mm', 'height_mm', 'width_ft', 'height_ft', 'sill_mm', 'head_mm', 'wall_mm', 'leaves_or_panes', 'hinges', 'glass', 'frame_colour', 'top', 'finish'])
        for r in lines:
            w.writerow([plain(r['floor']), r['mark'], r['type'], plain(r['room']), plain(r['to']), plain(r['how']), r['width'], r['height'], ft_in(r['width']), ft_in(r['height']), r['sill'], r['head'], r['wall'],
                        r.get('count', ''), r['hand'], r['glass'], r['colour'], top(r), r.get('made', '')])
    return pdf


def top(r):
    if r['shape']: return 'oval' if r['shape'] == 'oval' and r['width'] != r['height'] else shapes.words(r['shape'])
    return {'round': 'round arch', 'shallow': 'shallow arch', 'pointed': 'pointed arch', 'corners': 'round corners'}[r['arch']['shape']] if r['arch'] else 'flat'


def between(r):
    return ' – '.join(filter(None, (r['room'], r['to']))) or '—'


def total(lines):
    n = lambda kind: sum(r['kind'] == kind for r in lines)
    words = [(n('door'), 'door'), (n('window'), 'window'), (n('roof'), 'window in the ceiling'), (n('open'), 'opening')]
    return '  ·  '.join(f'{k} {word}'.replace('window in', 'windows in' if k > 1 else 'window in') + 's' * (k > 1 and 'in' not in word.split()) for k, word in words if k)


def sheet(m, page, lines, k, n, pages):
    fig, ax, text, line, mark = schedule.frame(m, 'Doors and windows', n, pages, area=False)
    many = len(m.floors) > 1
    y = 244
    ax.add_patch(Rectangle((18, y - 10), 384, 16, facecolor=BAND, edgecolor='none'))
    for x, label, sub in ((20, 'MARK', ''), (76, 'ROOM', 'floor' if many else ''), (158, 'TYPE', 'how it opens'), (256, 'OPENING IN THE WALL', 'width × height'), (314, 'SILL – HEAD', 'mm above the floor'), (346, 'LEAVES', 'mm wide, or panes'), (378, 'GLASS', '')):
        text(label, x, y + 1.5, 7, MUTED, weight='bold')
        if sub: text(sub, x, y - 5.5, 6.5, MUTED)
    y = 226
    for i, r in enumerate(page):
        if i % 2: ax.add_patch(Rectangle((18, y - 7), 384, 14, facecolor='#fafafa', edgecolor='none'))
        text(r['mark'], 20, y, 9, weight='bold')
        picture(ax, r, 54, y - 5.8, k)
        text(schedule.clip(between(r), 44), 76, y + (2.6 if r['floor'] else 0), 8, weight='bold')
        if r['floor']: text(schedule.clip(r['floor'], 44), 76, y - 3.2, 7, MUTED)
        text(schedule.clip(r['type'] + (f', {top(r)}' if r['arch'] or r['shape'] else '') + (f" · {r['made']}" if r.get('made') else ''), 72), 158, y + 2.6, 8)
        text(schedule.clip(r['how'], 62), 158, y - 3.2, 7, MUTED)
        text(f"{r['width']}  ×  {r['height']}", 256, y + 2.6, 8)
        text(f"{ft_in(r['width'])}  ×  {ft_in(r['height'])}", 256, y - 3.2, 7, IMP)
        text(f"{r['sill']} – {r['head']}" if r['head'] else 'In the ceiling', 314, y, 8)
        text(r['leaves'] or '—', 346, y, 8)
        text(r['glass'] or '—', 378, y, 8)
        if r['colour']: ax.add_patch(Rectangle((395, y - 2.5), 5, 5, facecolor=r['colour'], edgecolor=RULE, lw=.4))
        line(18, y - 7, 402, y - 7, RULE, .4)
        y -= 14
    if n == pages: text(total(lines), 20, y - 2, 8, weight='bold')
    line(18, 36, 402, 36, RULE, .4)
    schedule.foot(text, mark, ['Each mark is on the floor plan. Doors are drawn from the side they open towards or slide on, windows from inside the room, and those in a ceiling as on the plan. The dashed lines meet on the side with the hinges.'
                               + (' A colour beside the glass is the frame.' if any(r['colour'] for r in page) else ''),
                               'The opening in the wall includes the frame. Add the gap for fitting that your supplier asks for.'])
    return fig


def picture(ax, r, x, y, k):
    """The opening from the front, on the floor line at y and with its middle at x. k: sheet mm for one mm."""
    o, W = r['o'], r['width']
    X, Y = (lambda u: x + (u - W / 2) * k), (lambda z: y + z * k)
    low, high = (r['sill'], r['head']) if r['head'] else (0, r['height'])
    draw = lambda pts, dashed=False, color=INK, lw=.5: ax.plot([X(p) for p, _ in pts], [Y(z) for _, z in pts], color=color, lw=lw, ls=(0, (3, 2)) if dashed else '-', solid_joinstyle='miter')
    crown = lambda u: high - (r['arch']['rise'] - arches.height(r['arch'], W, u) if r['arch'] else 0)
    us = [W * i / 40 for i in range(41)] if r['arch'] else [0, W]
    ring = [(0, low), *((u, crown(u)) for u in us), (W, low)]
    if r['shape']: ring = shapes.points(r['shape'], W, high - low); ring = [(u, low + z) for u, z in ring]
    shape = [(X(u), Y(z)) for u, z in ring]
    fill = 'white' if r['kind'] == 'open' else GLASS if r['glass'] != 'None' else SOLID
    body = Patch(shape, closed=True, facecolor=fill, edgecolor=INK, lw=.8, zorder=2); ax.add_patch(body)
    ax.plot([x - 17, x + 17], [y, y], color=RULE, lw=.5, zorder=1)
    marks = []
    if r['kind'] == 'door':
        f, n = o.frame, r['count']; each = (W - 2 * f) / n
        for i in range(n) if o.relief or o.parts else ():       # what is on each leaf, from its own hinge
            back = r['hand'] == 'right' if r['hand'] else i % 2
            for l in doors.face(o, each, high - (r['arch']['rise'] if r['arch'] else f)): marks += draw([(f + (i + 1) * each - x if back else f + i * each + x, z) for x, z in l], color=MUTED, lw=.35)
        for i in range(n + 1): marks += draw([(f + i * each, 0), (f + i * each, crown(f + i * each) if i in (0, n) else high)], lw=.4)
        hinges = [r['hand']] if r['hand'] else ['left', 'right'] if o.double and not o.slide and not o.fold else []
        for i, side in enumerate(hinges):
            u0, u1 = f + i * each, f + (i + 1) * each
            tip, far = (u0, u1) if side == 'left' else (u1, u0)
            marks += draw([(far, low), (tip, high / 2), (far, high)], True, DASH, .4)
        if o.slide:                                        # an arrow on each leaf that moves, the way it goes
            v = 1 if o.v else 0; ahead = (o.swing[1], -o.swing[0])[v] > 0           # does the wall run left to right for who looks at it
            for q in o.leaves:
                if q.get('stay'): continue
                u = q['rest'][v] + q['open'][v] * each / 2 - o.at[v]
                marks += arrow(draw, f + (u if ahead else W - 2 * f - u), high * .5, each * .5 * (-q['open'][v] if ahead else q['open'][v]))
        if o.fold:
            for i in range(n): marks += draw([(f + i * each, high if i % 2 else 0), (f + (i + 1) * each, 0 if i % 2 else high)], True, DASH, .4)
    elif r['kind'] == 'roof':
        for b in o.bars:
            x0, d0, x1, d1 = b.bounds; u, z = (x0 + x1) / 2 - o.at[0], o.at[3] - (d0 + d1) / 2
            marks += draw([(u, 0), (u, high)] if x1 - x0 < d1 - d0 else [(0, z), (W, z)], lw=.6)
    elif r['kind'] == 'window' and o.design:
        q = o.design
        mirror = (q['k'] == 1) == bool(o.v)                # the design runs along the wall, which from inside may be right to left
        side = (lambda u: W - u) if mirror else (lambda u: u)
        turn = dict(left='right', right='left', slide_left='slide_right', slide_right='slide_left') if mirror else {}
        for u in q['us'][1:-1]: marks += draw([(side(u), low), (side(u), high)], lw=.6)
        for z in q['zs'][1:-1]: marks += draw([(0, low + z), (W, low + z)], lw=.6)
        for j, does in enumerate(q['opens']):
            z1, z0 = low + q['zs'][j], low + q['zs'][j + 1]
            for i, word in enumerate(does):
                u0, u1 = sorted((side(q['us'][i]), side(q['us'][i + 1]))); word = turn.get(word, word); mid = (z0 + z1) / 2
                if word == 'left': marks += draw([(u1, z0), (u0, mid), (u1, z1)], True, DASH, .4)
                if word == 'right': marks += draw([(u0, z0), (u1, mid), (u0, z1)], True, DASH, .4)
                if word == 'top': marks += draw([(u0, z0), ((u0 + u1) / 2, z1), (u1, z0)], True, DASH, .4)
                if word == 'bottom': marks += draw([(u0, z1), ((u0 + u1) / 2, z0), (u1, z1)], True, DASH, .4)
                if word == 'louvre': marks += [l for z in range(1, 6) for l in draw([(u0, z0 + (z1 - z0) * z / 6), (u1, z0 + (z1 - z0) * z / 6)], color=DASH, lw=.35)]
                if word.startswith('slide'): marks += arrow(draw, (u0 + u1) / 2, mid, (u1 - u0) * .55 * (1 if word == 'slide_right' else -1))
    elif r['kind'] == 'window':
        for j in o.joints:
            u = j - (o.at[1] if o.v else o.at[0]); u = W - u if r['flip'] else u
            marks += draw([(u, low), (u, high)], lw=.6)
    for q in marks: q.set_clip_path(body); q.set_zorder(3)


def arrow(draw, u, z, long):
    tip = u + long / 2; b = long * .22
    return [q for l in ([(u - long / 2, z), (tip, z)], [(tip - b, z + abs(b) * .7), (tip, z), (tip - b, z - abs(b) * .7)]) for q in draw(l, color=DASH, lw=.5)]


def shape(kind, x, d, r):
    """Round for a door, six corners for a window, eight for one in the ceiling, square for an opening with nothing in it."""
    n, turn, r = {'window': (6, 0, r * 1.08), 'roof': (8, math.pi / 8, r * 1.05), 'open': (4, math.pi / 4, r * 1.2)}.get(kind, (24, 0, r))
    return [(x + r * math.cos(turn + 2 * math.pi * i / n), d + r * math.sin(turn + 2 * math.pi * i / n)) for i in range(n)]


def spots(m, K):
    """Where the marks stand on the floor plan: (mark, kind, x, d, radius). Beside the opening, and clear of walls, words, sizes and swings
    as far as there is room. K: the scale of what is written on the sheet, see draw() in cad.py."""
    words = lambda s, x, d, h: box(x - len(s) * h * .4, d - h * .7, x + len(s) * h * .4, d + h * .7)
    keep = [(8, m.wall_shape)] + [(8, LineString([p.pose.out(*q) if p.pose else q for q in (p.line[:2], p.line[2:])]).buffer(60)) for p in m.partitions] + [(8, words(r.label, *at, r.label_height * K)) for r, at in zip(m.rooms, roomnames.places(m, K)) if r.label]
    keep += [(8, words(t.text, *t.at, t.height * K)) for t in m.labels]
    keep += [(3, Polygon(s.hole.exterior) if hasattr(s.hole, 'exterior') else box(*s.hole)) for s in m.stairs + m.below if s.hole is not None]
    keep += [(1.5, i.area) for i in m.items if not i.added and i.type != 'rug']
    for q in m.dims:
        if q.tour_only: continue
        ends = q.free or (((q.line, q.a), (q.line, q.b)) if q.v else ((q.a, q.line), (q.b, q.line)))
        keep += [(8, LineString(ends).buffer(60 * K)), (8, LineString(ends).interpolate(.5, normalized=True).buffer(420 * K))]
    for _, kind, o in openings(m):
        put = o.pose.out if o.pose else lambda x, d: (x, d)
        for k in o.leaves if kind == 'door' and not o.slide else ():
            (x, d), (ox, od), (sx, sd), w = k['h'], k['open'], k['shut'], k['w']
            arc = [(x + w * (ox * math.sin(t) + sx * math.cos(t)), d + w * (od * math.sin(t) + sd * math.cos(t))) for t in (math.pi / 16 * i for i in range(9))]
            keep.append((4, Polygon([put(x, d), *(put(*p) for p in arc)])))
        if kind == 'window' and o.design: keep.append((2, shape_of(o).buffer(200)))
    x0, d0, x1, d1 = m.extent
    page, out = box(x0 - 240, d0 - 240, x1 + 240, d1 + 240), []
    for mark, kind, o in openings(m):
        r = (85 + 42 * len(mark)) * K
        a, b, c, e = o.at
        put = o.pose.out if o.pose else lambda x, d: (x, d)
        long, half = (e - b, (c - a) / 2) if o.v else (c - a, (e - b) / 2)
        mid, middle = ((a + c) / 2, (b + e) / 2)
        first = -1 if kind == 'door' and sum(o.swing) > 0 else 1              # a door: the side it does not open to
        inside = [place(m, p) for p in faces(o)]
        if kind != 'door': first = -1 if outdoors(m, inside[0]) else 1        # a window: outside
        best = None
        for s in (first, -first):
            for far in (0, 1):
                for u in (0, long * .28, -long * .28, long / 2 + r, -long / 2 - r):
                    off = s * (half + 50 * K + r + far * 1.6 * r)
                    x, d = put(mid + off, middle + u) if o.v else put(mid + u, middle + off)
                    spot = Point(x, d).buffer(r * 1.1)
                    cost = sum(w * spot.intersection(g).area for w, g in keep if spot.intersects(g)) / spot.area + 8 * spot.difference(page).area / spot.area
                    cost += .15 * (s != first) + .4 * far + .3 * abs(u) / (long / 2 + r)
                    if best is None or cost < best[0] - 1e-6: best = cost, x, d
        out.append((mark, kind, best[1], best[2], r)); keep.append((9, Point(best[1:]).buffer(r * 1.1)))
    return out

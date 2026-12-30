"""Windows with a design of their own, and what glass doors are made of.

A window says columns and rows (a number, or a list of how wide or high each is against the others), opens (what each pane does),
frame (a colour), frame_width, glass and opens_in. With glass: none it is an opening in the wall, with nothing in it. Left and right are as you see the window from inside the room.
"""
import math
import re
from types import SimpleNamespace as NS

OPENS = dict(fixed='does not open', left='turns on its left side', right='turns on its right side', top='turns on its top side', bottom='turns on its bottom side',
             slide_left='slides to the left', slide_right='slides to the right', louvre='slats that let air through')
GLASS = dict(clear='clear', frosted='lets light in, not the view', tinted='dark, against the sun', ribbed='upright ribs that blur what is behind them')
NONE = 'none'                                             # a window with no glass and no frame, such as a serving hatch
KEYS = 'columns', 'rows', 'opens', 'frame', 'frame_width', 'glass', 'opens_in', 'inside'
SIDES = dict(down=(0, 1), up=(0, -1), right=(1, 0), left=(-1, 0))
MOST, WIDE = 12, 45                                       # panes each way, and the frame in mm
number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def shares(v, where, key, bad):
    """How large each is against the others: 3 is three alike."""
    if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= MOST: return [1] * v
    if isinstance(v, list) and 1 <= len(v) <= MOST and all(number(q) and q > 0 for q in v): return list(v)
    bad.append(f'{where}: {key} must be a number from 1 to {MOST}, or a list of sizes such as [1, 2, 1]')


def read(o, where, bad):
    """The design a window of a plan has, or None for the usual one."""
    if o.get('glass') == NONE or not any(k in o for k in KEYS): return None
    before = len(bad)
    cols, rows = shares(o.get('columns', 1), where, 'columns', bad), shares(o.get('rows', 1), where, 'rows', bad)
    known = ', '.join(OPENS)
    if cols and rows:
        q = o.get('opens', 'fixed')
        if isinstance(q, str): q = [q] * len(cols)
        if isinstance(q, list) and len(q) == len(cols) and all(isinstance(k, str) for k in q):       # for the highest row. The others do not open
            main = rows.index(max(rows)); q = [q if j == main else ['fixed'] * len(cols) for j in range(len(rows))]
        if not isinstance(q, list) or len(q) != len(rows) or not all(isinstance(r, list) and len(r) == len(cols) for r in q): bad.append(f'{where}: opens must be one word, a list with one for each of the {len(cols)} columns, or such a list for each of the {len(rows)} rows')
        elif odd := [str(k) for r in q for k in r if not isinstance(k, str) or k not in OPENS]: bad.append(f'{where}: opens does not know {odd[0]}. It can be {known}')
    if 'frame' in o and not (isinstance(o['frame'], str) and re.fullmatch(r'#[0-9a-fA-F]{6}', o['frame'])): bad.append(f'{where}: frame must be a colour like "#ffffff"')
    wide = o.get('frame_width', WIDE)
    if not number(wide) or not 20 <= wide <= 150: bad.append(f'{where}: frame_width must be from 20 to 150 mm')
    if 'glass' in o and (not isinstance(o['glass'], str) or o['glass'] not in GLASS): bad.append(f'{where}: glass must be ' + ', '.join(GLASS) + ' or none')
    if 'opens_in' in o and not isinstance(o['opens_in'], bool): bad.append(f'{where}: opens_in must be true or false')
    if 'inside' in o and (not isinstance(o['inside'], str) or o['inside'] not in SIDES): bad.append(f'{where}: inside must be up, down, left or right')
    if len(bad) > before: return None
    return NS(cols=cols, rows=rows, opens=q, frame=o.get('frame'), wide=wide, glass=o.get('glass', 'clear'), inward=o.get('opens_in', False), inside=o.get('inside'))


def hatch(o, where, bad):
    """Is this window only an opening in the wall."""
    if o.get('glass') != NONE: return False
    if odd := [k for k in (*KEYS, 'glazed', 'joints', 'curtains') if k != 'glass' and k in o]: bad.append(f'{where}: with glass: none it is only an opening. Leave out {" and ".join(odd)}')
    return True


def split(size, parts, wide):
    """Where the frame stands: the middle of every bar, from one end to the other. The panes between them get their share."""
    free, at, out = size - wide * (len(parts) + 1), wide / 2, [wide / 2]
    for p in parts: at += wide + free * p / sum(parts); out.append(at)
    return [round(q, 1) for q in out]


def facing(o, inside, free):
    """The side of the wall where the room is, 1 or -1, or what is wrong with inside."""
    a, b, x1, d1 = o.at
    put = o.pose.out if o.pose else lambda x, d: (x, d)
    mid, half, start, long = ((a + x1) / 2, (x1 - a) / 2, b, d1 - b) if o.v else ((b + d1) / 2, (d1 - b) / 2, a, x1 - a)
    spot = lambda k: put(mid + k * (half + 60), start + long / 2) if o.v else put(start + long / 2, mid + k * (half + 60))
    if not inside: return 1 if free(*spot(1)) or not free(*spot(-1)) else -1
    t = (-o.pose.s, o.pose.c) if o.pose else (1, 0) if o.v else (0, 1)
    toward = SIDES[inside][0] * t[0] + SIDES[inside][1] * t[1]
    if abs(toward) < .2: return f'inside cannot be {inside}, that is along the wall'
    return 1 if toward > 0 else -1


DEEP = 30                                                  # half of how deep a frame is, as in the tour


def corners(windows):
    """Where the glass of two windows meets at a corner of the building: {index: ([left out at its start, at its end], the wall under it)}. Both have a design,
    or no glass, with the same heights and the same frame, and reach over the whole corner. As windowCorners in editor/openings.js."""
    out = {}
    plain = lambda w: (w.own or w.hatch) and not w.pose and not w.arch and not w.outline
    for i, a in enumerate(windows):
        for j, b in enumerate(windows):
            if a.v or not b.v or not plain(a) or not plain(b) or (a.sill, a.head, a.hatch, a.own and a.own.wide) != (b.sill, b.head, b.hatch, b.own and b.own.wide): continue
            (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = a.at, b.at
            left, top = abs(ax0 - bx0) < 1, abs(ay0 - by0) < 1
            if not (left or abs(ax1 - bx1) < 1) or not (top or abs(ay1 - by1) < 1) or ax1 - ax0 <= bx1 - bx0 or by1 - by0 <= ay1 - ay0: continue
            for n, end, gone in ((i, 0 if left else 1, (bx1 - bx0) / 2 - DEEP), (j, 0 if top else 1, max((ay1 - ay0) / 2 + DEEP - (b.own.wide if b.own else 0), (ay1 - ay0) / 2 - DEEP))):
                out.setdefault(n, ([0, 0], list(windows[n].at)))[0][end] = round(max(0, gone), 1)
            out[j][1][1 if top else 3] = ay1 if top else ay0
    return out


def place(o, q, free, corner=None):
    """A window's design in the opening's own directions, as window() of web.py gives it to the tour, or what is wrong with it.
    free(x, d): is that floor of a room. k: the side of the wall where the room is. As windowDesign in editor/openings.js."""
    k = facing(o, q.inside, free)
    if isinstance(k, str): return k
    a, b, x1, d1 = o.at
    g0, g1 = corner[0] if corner else (0, 0)
    whole = d1 - b if o.v else x1 - a
    long = whole - g0 - g1
    same = (k == 1) != bool(o.v)                           # from inside, does left come first along the wall
    order = (lambda r: list(r)) if same else (lambda r: list(r)[::-1])
    turn = {} if same else dict(left='right', right='left', slide_left='slide_right', slide_right='slide_left')
    high = o.head - o.sill
    if long - q.wide * (len(q.cols) + 1) < 100 * len(q.cols) or high - q.wide * (len(q.rows) + 1) < 100 * len(q.rows): return 'its panes are less than 100 mm. Take fewer, or a thinner frame'
    us, zs = [round(u + g0, 1) for u in split(long, order(q.cols), q.wide)], [round(high - z, 1) for z in split(high, q.rows, q.wide)]
    return dict(us=us, zs=zs, opens=[[turn.get(w, w) for w in order(r)] for r in q.opens], wide=q.wide, k=k, **({'ends': [g0, round(whole - g1, 1)]} if corner else {}), **({'inward': 1} if q.inward else {}), **({'frame': q.frame} if q.frame else {}), **({'glass': q.glass} if q.glass != 'clear' else {}))


def lines(w):
    """A designed window on the plan, in the opening's own directions: strokes on its glass, and where its panes turn or slide to."""
    a, b, x1, d1 = w.at
    q = w.design
    s0, s1, start = (a, x1, b) if w.v else (b, d1, a)
    mid, out = (s0 + s1) / 2, -q['k'] * (1 if not q.get('inward') else -1)
    P = lambda u, s: (s, start + u) if w.v else (start + u, s)
    glass, moves, us, half = [], [], q['us'], q['wide'] / 2
    for u in us: glass += [[P(u + e, s0), P(u + e, s1)] for e in (-half, half) if 0 < u + e < us[-1] + half]
    main = max(range(len(q['opens'])), key=lambda j: q['zs'][j] - q['zs'][j + 1])
    for i, (u0, u1) in enumerate(zip(us, us[1:])):
        does = next((r[i] for r in [q['opens'][main], *q['opens']] if r[i] != 'fixed'), 'fixed')      # what opens there, also when it is in a higher row
        p0, p1 = u0 + half, u1 - half
        shift = {'slide_left': 22, 'slide_right': 22}.get(does, 0) * q['k']
        glass.append([P(p0, mid + shift), P(p1, mid + shift)])
        face = s0 if out < 0 else s1
        if does in ('left', 'right'):
            hinge, n = (p0, 1) if does == 'left' else (p1, -1)
            L = p1 - p0
            moves.append([P(hinge, face), P(hinge, face + out * L)] + [P(hinge + n * L * math.sin(t), face + out * L * math.cos(t)) for t in (math.pi / 2 * j / 12 for j in range(1, 13))])
        elif does in ('top', 'bottom'):
            deep = 200
            moves.append([P(p0, face), P(p0, face + out * deep), P(p1, face + out * deep), P(p1, face)])
        elif does.startswith('slide'):
            e, n = ((p0 + p1) / 2, -1 if does == 'slide_left' else 1)
            tip, back, side = e + n * 150, e - n * 150, mid + 80 * q['k'] + (s1 - s0) / 2 * q['k']
            moves += [[P(back, side), P(tip, side)], [P(tip - n * 60, side - 40), P(tip, side), P(tip - n * 60, side + 40)]]
    return glass, moves

"""Curtains and blinds, on the room's side of a window or of a glass door.

curtains: drapes, or with settings: {kind: both, drawn: 0.4, color: '#8a7f70', side: down, to: sill}
"""
import math
import re
from types import SimpleNamespace as NS

KINDS = dict(drapes='heavy curtains', sheer='thin curtains that let the light in', both='thin curtains with heavy ones in front', blind='a roller blind')
KEYS = 'kind', 'drawn', 'color', 'side', 'to'
SIDES = dict(down=(0, 1), up=(0, -1), right=(1, 0), left=(-1, 0))
PAST = 150                                                # a rail runs on beside the opening, where there is wall for it
OFF, SECOND = 60, 150                                     # from the wall to the middle of the cloth, and to that of a second one in front of it
SHUT = dict(drapes=0, sheer=1, both=0, blind=.4)          # how far closed each is when the plan does not say


def read(value, where, bad):
    """What a plan says about them, or None with the reason in bad."""
    o = dict(kind=value) if isinstance(value, str) else value
    if not isinstance(o, dict): bad.append(f'{where}: curtains must be one of {", ".join(KINDS)}, or a list of settings with a kind'); return None
    before = len(bad)
    if odd := [str(k) for k in o if k not in KEYS]: bad.append(f'{where}: curtains do not know {", ".join(odd)}. They have {", ".join(KEYS)}')
    kind = o.get('kind')
    if not isinstance(kind, str) or kind not in KINDS: bad.append(f'{where}: the kind of curtains must be ' + ', '.join(f'{k} ({t})' for k, t in KINDS.items())); return None
    drawn = o.get('drawn', SHUT[kind])
    if isinstance(drawn, bool) or not isinstance(drawn, (int, float)) or not 0 <= drawn <= 1: bad.append(f'{where}: drawn is from 0, open, to 1, closed')
    if 'color' in o and not (isinstance(o['color'], str) and re.fullmatch(r'#[0-9a-fA-F]{6}', o['color'])): bad.append(f'{where}: the color of curtains must be like "#8a7f70"')
    if 'side' in o and (not isinstance(o['side'], str) or o['side'] not in SIDES): bad.append(f'{where}: the side of curtains must be up, down, left or right')
    if 'to' in o and (o['to'] not in ('floor', 'sill') or kind == 'blind'): bad.append(f'{where}: ' + ('a blind has no to: it hangs as low as drawn says' if kind == 'blind' else 'curtains hang to: floor or to: sill'))
    return None if len(bad) > before else NS(kind=kind, drawn=drawn, color=o.get('color'), side=o.get('side'), to=o.get('to', 'floor'))


def place(o, c, sill, head, free, high, floor=lambda x, d: 0):
    """Where they hang, in the opening's own directions, or the reason why they cannot. free(x, d): is that floor of a room.
    high(x, d): how high the ceiling is there, and floor(x, d): the floor. As curtainPlace in editor/curtains.js."""
    a, b, x1, d1 = o.at
    put = o.pose.out if o.pose else lambda x, d: (x, d)
    mid, half, start, long = ((a + x1) / 2, (x1 - a) / 2, b, d1 - b) if o.v else ((b + d1) / 2, (d1 - b) / 2, a, x1 - a)
    spot = lambda u, k: put(mid + k * (half + OFF), start + u) if o.v else put(start + u, mid + k * (half + OFF))
    sides = [k for k in (1, -1) if free(*spot(long / 2, k))]
    if c.side:
        q = SIDES[c.side]
        t = (1, 0) if o.v else (0, 1)
        if o.pose: t = (-o.pose.s, o.pose.c)               # across the wall, as it stands on the plan
        toward = q[0] * t[0] + q[1] * t[1]
        if abs(toward) < .2: return f'curtains cannot hang {c.side} of it, that is along the wall'
        sides = [1 if toward > 0 else -1]
        if not free(*spot(long / 2, sides[0])): return f'there is no room {c.side} of it to hang curtains in'
    if not sides: return 'there is no room beside it to hang curtains in'
    if len(sides) > 1: return 'there is a room on both sides of it. Say with side where the curtains hang'
    k, past = sides[0], 50 if c.kind == 'blind' else PAST

    def reach(u, n):
        r = 0
        while r < past and free(*spot(u + n * (r + 10), k)): r += 10
        return r
    u0, u1 = -reach(0, -1), long + reach(long, 1)
    foot = max(floor(*spot(u, k)) for u in (0, long))
    top = min(high(*spot(u, k)) for u in (0, long))
    top = head + 80 if c.kind == 'blind' and top > head + 80 else top if c.kind == 'blind' or top - head <= 600 else head + 200     # a rail on the ceiling, unless that is far above
    low = head - c.drawn * (head - sill) if c.kind == 'blind' else max(foot + 15, sill - 150) if c.to == 'sill' else foot + 15
    return dict(at=o.at, v=o.v, k=k, half=half, u0=round(u0), u1=round(u1), top=round(top, 1), low=round(low, 1), kind=c.kind, drawn=c.drawn, **({'color': c.color} if c.color else {}))


def cloths(q):
    """Its pieces of cloth: which, from and to along the wall, how far from the wall, how many folds, how deep they are. As cloths in viewer/scene.js."""
    W, out = q['u1'] - q['u0'], []
    for name, off, drawn in [('sheer', OFF, q['drawn'] if q['kind'] == 'sheer' else 1)] * (q['kind'] in ('sheer', 'both')) + [('drape', SECOND if q['kind'] == 'both' else OFF, q['drawn'])] * (q['kind'] in ('drapes', 'both')):
        folds = max(3, round(W / 2 / (90 if name == 'sheer' else 120)))
        stack = min(W / 2, max(120, W * (.08 if name == 'sheer' else .14)))
        wide = stack + drawn * (W / 2 - stack)
        for x0, x1 in ((q['u0'], q['u0'] + wide), (q['u1'] - wide, q['u1'])): out.append((name, x0, x1, off, folds, 18 if name == 'sheer' else 40 - 14 * drawn))
    return out


def lines(q, pose=None):
    """How they are drawn on a plan, as lines of points: a wave for each piece of cloth, a straight line for a blind."""
    a, b, x1, d1 = q['at']
    mid, start = ((a + x1) / 2, b) if q['v'] else ((b + d1) / 2, a)
    put = pose.out if pose else lambda x, d: (x, d)
    spot = lambda u, off: put(*((mid + q['k'] * (q['half'] + off), start + u) if q['v'] else (start + u, mid + q['k'] * (q['half'] + off))))
    if q['kind'] == 'blind': return [[spot(q['u0'], OFF / 2), spot(q['u1'], OFF / 2)]]
    out = []
    for _, u0, u1, off, folds, deep in cloths(q):
        n = folds * 6
        out.append([spot(u0 + (u1 - u0) * i / n, off + deep * math.sin(2 * math.pi * i / 6)) for i in range(n + 1)])
    return out

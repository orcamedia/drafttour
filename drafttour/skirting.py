"""Skirting: the board along the foot of the walls, for the whole home or for one room.

It runs along the walls of every room indoors. It stops at doors, at glass that comes down to the floor, at kitchens, fitted cupboards, showers
and tubs, and where a wall is tiled or panelled from the floor. editor/skirting.js has the same sums, and viewer/scene.js draws it.
"""
import copy
import math
import re
from types import SimpleNamespace as NS
from shapely.geometry import LineString, box
from shapely.affinity import rotate

from . import wall_finishes

STYLES = dict(plain='Plain', bevelled='Bevelled', rounded='Rounded', classic='Classic')
USUAL = dict(height=100, style='plain', color='#f4f2ee', depth=15)
LIMITS = dict(height=(40, 400), depth=(6, 40))
OVER = 10                                                  # a finish this thick that starts at the floor takes the place of the skirting
FITTED = 'kitchen', 'shower', 'tub'                        # and so do these. A cupboard does when it is made to measure
REACH = 60                                                 # they stand against a wall when they are this close to it


def read(o, w, home=None):
    """What a plan or a room says: true, false, or settings. Returns (settings or None, what is wrong)."""
    if o is None: return home, None
    if isinstance(o, bool): return (home or USUAL) if o else None, None
    if not isinstance(o, dict): return None, f'{w}: skirting is true, false, or settings such as {{height: 100}}'
    if lost := set(o) - set(USUAL): return None, f'{w}: skirting: unknown setting {", ".join(sorted(map(str, lost)))}. Allowed: {" ".join(USUAL)}'
    out = {**(home or USUAL), **o}
    for k, (low, high) in LIMITS.items():
        if type(out[k]) not in (int, float) or not low <= out[k] <= high: return None, f'{w}: skirting: {k} must be from {low} to {high} mm'
    if out['style'] not in tuple(STYLES): return None, f'{w}: skirting: style must be one of {", ".join(STYLES)}'
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', str(out['color'])): return None, f'{w}: skirting: color needs to be written like "#f4f2ee"'
    out['color'] = out['color'].lower()
    return out, None


def covers(f):
    """Whether a finish on a wall takes the place of the skirting behind it."""
    return wall_finishes.KINDS[f.kind][4] >= OVER or f.kind in wall_finishes.FORMED or f.glow or bool(f.edge) or any(f.corners)


def without(runs, items):
    """The runs less what stands against the wall in front of them."""
    fitted = []
    for o in items:
        at = o.get('at') if isinstance(o, dict) else None
        if isinstance(at, list) and len(at) == 4 and (o.get('type') in FITTED or o.get('type') == 'cupboard' and o.get('parametric')) and not o.get('above_floor'):
            fitted.append(rotate(box(*at), o.get('angle') or 0, 'center'))
    out = []
    for x0, d0, x1, d1, low, high in runs:
        long = math.hypot(x1 - x0, d1 - d0); t = ((x1 - x0) / long, (d1 - d0) / long); n = (-t[1], t[0])
        probe, spans = LineString([(x0 + n[0] * REACH, d0 + n[1] * REACH), (x1 + n[0] * REACH, d1 + n[1] * REACH)]), [(0, long)]
        for g in fitted:
            cut = probe.intersection(g)
            if cut.is_empty or cut.length < 1: continue
            a, b = sorted((x - x0) * t[0] + (d - d0) * t[1] for x, d in (cut.coords[0], cut.coords[-1]))
            spans = [(p, q) for u, v in spans for p, q in ((u, min(v, a)), (max(u, b), v)) if q - p >= 5]
        out += [[*(round(v, 1) for v in (x0 + t[0] * p, d0 + t[1] * p, x0 + t[0] * q, d0 + t[1] * q)), low, high] for p, q in spans]
    return out


def place(m, raw, resolve):
    """Give every room its runs. resolve: puts a list of finishes on the walls of this floor."""
    boards = []
    for r in m.rooms:
        r.skirting = None
        if r.outdoor or not r.skirt: continue
        low = getattr(r, 'level', 0)
        r.skirting = NS(n=0, room=r, kind='paint', corners=[False] * 4, radius=0, edge=None, boards=[], line=None, face=None, glow=False, low=low, high=min(m.ceiling, low + r.skirt['height']), runs=[], glows=[], area=0, **{k: r.skirt[k] for k in ('style', 'color', 'depth')})
        boards.append(r.skirting)
    if not boards: return
    instead = [copy.copy(f) for f in m.wall_finishes if covers(f) and f.low == getattr(f.room, 'level', 0)]
    for f in instead: f.runs, f.glows, f.boards = [], [], []
    resolve([*boards, *instead])
    for q in boards:
        q.runs = without([r for r in q.runs if r[4] == q.low and r[5] - r[4] >= 20], raw.get('items') or [])
        q.length = sum(math.hypot(r[2] - r[0], r[3] - r[1]) for r in q.runs) / 1000


def data(m):
    """What the tour draws: the runs, with the room on their right, of each kind of skirting on this floor."""
    out = {}
    for r in m.rooms:
        q = r.skirting
        if q and q.runs: out.setdefault((q.style, q.color, q.depth), []).extend(q.runs)
    return [dict(style=style, color=color, deep=deep, runs=runs) for (style, color, deep), runs in out.items()]

"""Sliding and folding doors: where the leaves stand when open, their rail, and what they need around them. And doors in partitions.

The result uses the same description as a swinging leaf (a start point, the direction it runs in, its width and the side its
thickness goes to), so viewer/scene.js draws both. The editor has the same sums in editor/walk.js.
"""
import math

from shapely.geometry import LineString

FLAT = 'none'                                             # nothing carved, where door_style of the plan has it
RELIEFS = dict(panels='Panelled', arch='Panelled, with an arch', shaker='Shaker frame', three='Three panels', six='Six panels', grooves='Upright grooves', louvred='Louvred', barn='Barn door with braces')      # what is carved on a leaf of wood
HANDLES = dict(lever='Lever', knob='Round knob', bar='Short bar', pull='Long pull', none='No handle')
METALS = dict(black='Black', chrome='Chrome', brass='Brass')
BARS, BELOW = (6, 10), (200, 1400)                         # most bars across and up in the glass of a door, and how high its solid part may be
KINDS = dict(wall='hangs on the face of the wall', pocket='slides into the wall', panel='glass panels inside the opening')


def slide(kind, at, v, s, firsts, double, glass, panels=2, tracks=2):
    """s: the side it hangs on. firsts: for each leaf, whether it slides to the top or left end.
    panels, tracks: of glass panels, on each side. All but tracks - 1 of them stay shut, and the others slide in front of the last of those."""
    a, b = (at[1], at[3]) if v else (at[0], at[2])
    lo, hi = (at[0], at[2]) if v else (at[1], at[3])
    mid, half, sign = (lo + hi) / 2, (hi - lo) / 2, sum(s)
    pt = lambda u, t: [mid + sign * t, u] if v else [u, mid + sign * t]        # u along the wall, t out of its middle

    def rect(u0, u1, t0, t1):
        (x0, d0), (x1, d1) = pt(u0, t0), pt(u1, t1)
        return [min(x0, x1), min(d0, d1), max(x0, x1), max(d0, d1)]
    out = dict(leaves=[], arrow=[], park=[], back=[], block=[], rail=None)
    long = (b - a) / len(firsts)
    for first in firsts:
        u, n = (a, 1) if first else (b, -1)
        leaf = lambda u0, t, w, rest, stay=False: out['leaves'].append(dict(h=pt(u0, t), open=[0, n] if v else [n, 0], shut=list(s), w=w, glass=glass, rest=pt(*rest), stay=stay))
        tail, tip = .85 * long, .25 * long
        if kind == 'wall':
            w = long + (30 if double else 60)
            leaf(u - n * w, half + 28, w, (u, half + 28))
            out['park'].append(rect(u - n * w, u, half + 12, half + 80))
            out['back'].append(rect(u - n * w, u, half - 40, half - 2))
        elif kind == 'pocket':                             # a hand's width stays in sight
            leaf(u - n * (long - 100), -22, long, (u, 0))
            out['back'].append(rect(u - n * (long - 100), u, -half, half))
        else:                                              # half of it stays shut, the other half slides in front of that
            p, still = long / panels, panels - tracks + 1
            w, back = p + 20, -22 * tracks
            gone = (still - 1) * p if still > 1 else 0      # whole numbers stay whole, so that plans of before keep their light
            for i in range(still): leaf(at_ := u + n * i * p if i else u, back, w, (at_, back), True)
            for j in range(1, tracks): leaf(u + n * (gone + 60 * j), back + 44 * j, w, (u + n * (still - 1 + j) * p, back + 44 * j))
            out['block'].append(rect(u, u + n * (gone + w + 60 * (tracks - 1)), -half, half))
            tail, tip = long * .95, min(still * p + 60 * tracks + 10, long * .9)
        x, y, c = u + n * tip, u + n * tail, n * 70
        out['arrow'] += [[*pt(y, 0), *pt(x, 0)], [*pt(x, 0), *pt(x + c, 50)], [*pt(x, 0), *pt(x + c, -50)]]
    if kind == 'wall':
        ends = [p for q in out['park'] for p in ((q[1], q[3]) if v else (q[0], q[2]))] + ([] if double else [b + 60 if firsts[0] else a - 60])
        out['rail'] = rect(min(ends), max(ends), half + 14, half + 72)
    for q in out['leaves']:
        q['stay'] = bool(q.get('stay'))
    return out


def fold(at, v, s, firsts, glass):
    """Bifold leaves. firsts: for each pair, whether it stacks to the top or left end. Open, they stand in the swing."""
    a, b = (at[1], at[3]) if v else (at[0], at[2])
    lo, hi = (at[0], at[2]) if v else (at[1], at[3])
    face = (hi if sum(s) > 0 else lo)
    along = [0, 1] if v else [1, 0]
    leaves = []
    span = (b - a) / len(firsts)
    wide = span / 2
    for first in firsts:
        u, n = (a, 1) if first else (b, -1)
        shut = [along[0] * n, along[1] * n]
        hinge = [face, u] if v else [u, face]
        leaves.append(dict(h=hinge, open=list(s), shut=shut, w=wide, glass=glass, fold=1, pair=0))
        joint = [hinge[0] + s[0] * wide, hinge[1] + s[1] * wide]
        leaves.append(dict(h=joint, open=[-s[0], -s[1]], shut=shut, w=wide, glass=glass, fold=-1, pair=1))
    return dict(leaves=leaves, arrow=[], park=[], back=[], block=[], rail=None)


def wrong(o, where, bad):
    """Says what is wrong with the handle, and with the bars and the solid part of glass. For a door and for door_style."""
    before = len(bad)
    if 'handle' in o and (not isinstance(o['handle'], str) or o['handle'] not in HANDLES): bad.append(f'{where}: handle must be ' + ', '.join(HANDLES))
    if 'metal' in o and (not isinstance(o['metal'], str) or o['metal'] not in METALS): bad.append(f'{where}: metal must be ' + ', '.join(METALS))
    q, whole = o.get('bars', [1, 1]), lambda v: isinstance(v, int) and not isinstance(v, bool)
    if not isinstance(q, list) or len(q) != 2 or not all(whole(v) and 1 <= v <= most for v, most in zip(q, BARS)): bad.append(f'{where}: bars must be how many panes across and up, such as [2, 5], at most {BARS[0]} and {BARS[1]}')
    low = o.get('solid_below', BELOW[0])
    if isinstance(low, bool) or not isinstance(low, (int, float)) or not BELOW[0] <= low <= BELOW[1]: bad.append(f'{where}: solid_below must be from {BELOW[0]} to {BELOW[1]} mm')
    return len(bad) > before


def parts(o):
    """What the tour adds to the leaves: bars and a solid part in glass, and a handle. A metal alone is for a short bar."""
    kind = o.get('handle') or ('bar' if 'metal' in o else None)
    return {**({'bars': o['bars']} if 'bars' in o else {}), **({'below': o['solid_below']} if 'solid_below' in o else {}), **({'handle': kind, 'metal': o.get('metal', 'black')} if kind else {})}


def said(o):
    """The handle and the glass of a door in words, for the schedule."""
    q = getattr(o, 'parts', None) or {}
    out = [f'glass in {q["bars"][0]} × {q["bars"][1]}'] if q.get('bars', [1, 1]) != [1, 1] else []
    if 'below' in q: out.append(f'solid up to {q["below"]:g}')
    if 'handle' in q: out.append(HANDLES[q['handle']].lower() + ('' if q['handle'] == 'none' else f' in {METALS[q["metal"]].lower()}'))
    return ', '.join(out)


def face(o, W, high):
    """Lines on the picture of a leaf in the schedule: [[x, z], [x, z]] from its hinge side and the floor. As relief, carve and doorParts in viewer/scene.js."""
    q, side, mid = getattr(o, 'parts', None) or {}, min(110, W * .16), high * .43
    frame = lambda a, b, y0, y1: [[[a, y0], [b, y0], [b, y1], [a, y1], [a, y0]]] if b - a > 1 and y1 - y0 > 1 else []
    up = lambda xs, y0, y1: [[[x, y0], [x, y1]] for x in xs]
    if all(leaf['glass'] for leaf in o.leaves):
        (cols, rows), low = q.get('bars', [1, 1]), q.get('below', 80)
        return up([45 + (W - 90) * i / cols for i in range(1, cols)], low, high - 110) + [[[45, z], [W - 45, z]] for z in ([low] if 'below' in q else []) + [low + (high - 110 - low) * i / rows for i in range(1, rows)]]
    two = [(200, mid), (mid + 100, high - side)]
    if o.relief in ('panels', 'arch'): return frame(side, W - side, 130, high * .3 - 50) + frame(side, W - side, high * .3 + 50, high - side)
    if o.relief == 'three': each = (high - side - 60) / 3; return [l for i in range(3) for l in frame(side, W - side, 130 + each * i, 60 + each * (i + 1))]
    if o.relief == 'six': room = high - side - 270; cut = [150, 150 + room * .36, 210 + room * .36, 210 + room * .82, 270 + room * .82, high - side]; return [l for i in (0, 2, 4) for a, b in ((side, W / 2 - 30), (W / 2 + 30, W - side)) for l in frame(a, b, cut[i], cut[i + 1])]
    out = [l for z0, z1 in two for l in frame(side, W - side, z0, z1)] if o.relief in ('shaker', 'louvred', 'barn') else []
    if o.relief == 'grooves': out += up([W * i / max(2, round(W / 100)) for i in range(1, max(2, round(W / 100)))], 0, high)
    if o.relief == 'louvred': out += [[[side, z0 + (z1 - z0) * i / 8], [W - side, z0 + (z1 - z0) * i / 8]] for z0, z1 in two for i in range(1, 8)]
    if o.relief == 'barn': out += [[[side, two[0][0]], [W - side, two[0][1]]], [[W - side, two[1][0]], [side, two[1][1]]]]
    return out


def pieces(a, b, gaps):
    """What is left of a line from a to b without its gaps."""
    out = []
    for p, q in [*sorted(gaps), [b, b]]:
        if p - a > 1: out.append([a, p])
        a = max(a, q)
    return out


def in_partitions(m, given, walls):
    """A door placed on a partition makes its own opening there. In a glass one it is a glass door, unless the plan says otherwise.

    given: the doors as written in the plan. walls: what is solid, where a door needs no partition. The editor has the same sums in editor/shape.js.
    """
    same = lambda x, d: (x, d)
    for p in m.partitions:
        put = p.pose.out if p.pose else same
        (ax, ad), (bx, bd) = put(*p.line[:2]), put(*p.line[2:])
        long = math.hypot(bx - ax, bd - ad)
        ux, ud = (bx - ax) / long, (bd - ad) / long
        start = p.line[1] if p.v else p.line[0]
        p.doors = []
        for o, d in zip(given, m.doors):
            out = d.pose.out if d.pose else same

            def ends(q):
                mid = (q[0] + q[2]) / 2 if d.v else (q[1] + q[3]) / 2
                return [out(*k) for k in (((mid, q[1]), (mid, q[3])) if d.v else ((q[0], mid), (q[2], mid)))]
            along = lambda k: (k[0] - ax) * ux + (k[1] - ad) * ud
            clear = ends(d.at)
            if any(abs((x - ax) * ud - (y - ad) * ux) > 60 or not -1 <= along((x, y)) <= long + 1 for x, y in clear): continue
            if LineString(clear).buffer(1).intersection(walls).area > LineString(clear).buffer(1).area / 2: continue
            u, v = sorted(along(k) for k in ends(d.hole))
            p.doors.append([start + max(0, u), start + min(long, v)])
            if p.thickness < 40:
                d.screen = True
                if 'glass' not in o and not ('finish' in o or 'color' in o):
                    for leaf in d.leaves: leaf['glass'] = True
                if all(leaf['glass'] for leaf in d.leaves): d.finish, d.color, d.relief, d.trim = [None if k in d.took else getattr(d, k) for k in ('finish', 'color', 'relief')] + [{} if d.took else d.trim]; d.parts = {k: q for k, q in d.parts.items() if dict(bars='bars', below='solid_below').get(k) not in d.took}
        gaps = []
        for a, b in sorted([*p.gaps, *p.doors]):
            if gaps and a <= gaps[-1][1]: gaps[-1] = [gaps[-1][0], max(b, gaps[-1][1])]
            else: gaps.append([a, b])
        a, b = (p.line[1], p.line[3]) if p.v else (p.line[0], p.line[2])
        p.shown = pieces(a, b, gaps if p.drawn else p.doors)     # on the drawing
        if p.doors: p.gaps = gaps
        p.segs = pieces(a, b, p.gaps)
        p.lines = [(put(p.line[0], u), put(p.line[0], v)) if p.v else (put(u, p.line[1]), put(v, p.line[1])) for u, v in p.segs]

"""Niches: recesses in a straight wall, with a flat or a curved top, shelves, light, and a finish of their own.

A niche is cut out of the wall in the tour, in the calculated light and in the 3D file. The wall behind it stays, so nobody walks through it, and the
drawings show the wall whole with the niche dashed. editor/niches.js has the same rules, and viewer/scene.js draws it. Its lining is a finish as on any wall.
"""
import re
from types import SimpleNamespace as NS
from shapely.geometry import box
from shapely.ops import unary_union

from . import arches, wall_finishes

FACES = ('down', 'right', 'up', 'left')                    # where its open side looks on the plan
LIT = dict(top='From the top', shelves='From the top and under each shelf')
SHELF = dict(solid='Solid', glass='Glass')
USUAL = dict(sill=1000, head=2000, shelf='solid', shelf_color='#f4f2ee')
LIMITS = dict(long=(100, 6000), deep=(30, 1000), high=(100, 6000), shelves=8)
LEFT = 20                                                  # what has to stay of the wall behind it and beside it, and above it below the ceiling
APART = 60                                                 # between two shelves
THICK = dict(solid=25, glass=10)


def sides(at, face, deep):
    """The strips of the wall around a niche: in front of its open side, behind it, and at both ends. deep: how thick they are."""
    a, b, c, d = at
    left, top, right, low = [a - deep, b, a, d], [a, b - deep, c, b], [c, b, c + deep, d], [a, d, c, d + deep]
    return {'down': (low, top, left, right), 'up': (top, low, left, right), 'right': (right, left, top, low), 'left': (left, right, top, low)}[face]


def fault(q, solid, taken):
    """Why a niche cannot be where it is, or ''. solid: the straight walls. taken: (shape, from, to) of each opening and each niche before it."""
    r = box(*q.at); without = lambda b: box(*b).difference(solid).area / box(*b).area
    front, back, *ends = sides(q.at, q.face, LEFT)
    if without(q.at) > .01: return 'it has to lie in a straight wall'
    if without(front) < .99: return f'its open side has to be on the face of the wall, and face says where that side looks: {", ".join(FACES)}'
    if without(back) > .01: return f'it goes through the wall. Leave {LEFT} mm of wall behind it, or make the wall thicker'
    if any(without(e) > .01 for e in ends): return f'leave {LEFT} mm of wall at both of its ends'
    around = box(q.at[0] - LEFT + 1, q.at[1] - LEFT + 1, q.at[2] + LEFT - 1, q.at[3] + LEFT - 1)
    if any(z0 < q.head + LEFT and z1 > q.sill - LEFT and around.intersection(g).area > 1 for g, z0, z1 in taken): return 'a door, a window or another niche is in the way'
    return ''


def spread(n, sill, top):
    """The heights of n shelves with the same space between them."""
    return [round(sill + (top - sill) * (k + 1) / (n + 1)) for k in range(n)]


def read(raw, m, taken, keys, nums, number, bad, warn):
    """Put the niches of a floor into m. What is wrong goes into bad. One without its wall, as after the wall has moved, is left out with a warning."""
    m.niches = []
    if not raw.get('niches'): return
    solid = unary_union(m.wall_boxes + [box(*w.at) for w in m.windows if not w.pose])
    colour = lambda v: isinstance(v, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', v)
    taken = list(taken)
    for i, o in enumerate(raw['niches']):
        w, before = f'niche {i + 1}', len(bad)
        if not keys(o, 'niche', w, ('at', 'face')) or not nums(o['at'], 4, f'{w}.at'): continue
        if o['face'] not in FACES: bad.append(f'{w}: face must be one of {", ".join(FACES)}. It is where its open side looks'); continue
        a, b, c, d = o['at']; v = o['face'] in ('left', 'right'); long, deep = (d - b, c - a) if v else (c - a, d - b)
        sill, head = o.get('sill', USUAL['sill']), o.get('head', USUAL['head'])
        for name, n, words in (('long', long, 'wide'), ('deep', deep, 'deep'), ('high', head - sill, 'high')):
            if not LIMITS[name][0] <= n <= LIMITS[name][1]: bad.append(f'{w}: it must be {LIMITS[name][0]} to {LIMITS[name][1]} mm {words}' + (', and at is [left, top, right, bottom]' if name != 'high' else ', from sill to head')); break
        if len(bad) > before: continue
        if sill < 0 or head > m.ceiling - LEFT: bad.append(f'{w}: sill and head are heights above the floor, from 0 to {LEFT} mm below the ceiling at {m.ceiling:g}'); continue
        arch = arches.read(o, long, head - sill, False, w, bad); top = head - (arch['rise'] if arch else 0)
        shelf, given = o.get('shelf', USUAL['shelf']), o.get('shelves', 0)
        if shelf not in tuple(SHELF): bad.append(f'{w}: shelf must be one of {", ".join(SHELF)}'); continue
        if not colour(o.get('shelf_color', USUAL['shelf_color'])): bad.append(f'{w}: shelf_color needs to be written like "#f4f2ee"'); continue
        if o.get('light') not in (None, *LIT): bad.append(f'{w}: light must be one of {", ".join(LIT)}. Leave it out for a niche without light'); continue
        if isinstance(given, list) and all(number(n) for n in given): heights = sorted(given)
        elif type(given) is int and given >= 0: heights = spread(given, sill, top) if given <= LIMITS['shelves'] else [0] * given
        else: bad.append(f'{w}: shelves is how many there are, or a list of their heights above the floor'); continue
        if len(heights) > LIMITS['shelves']: bad.append(f'{w}: a niche has {LIMITS["shelves"]} shelves at most'); continue
        if any(q - p < APART for p, q in zip([sill, *heights], [*heights, top])):
            bad.append(f'{w}: its shelves need {APART} mm between them, above its bottom at {sill:g} and below ' + (f'the curve of its top, which starts at {top:g}' if arch else f'its top at {top:g}')); continue
        lining = None
        if o.get('lining') is not None:
            wrong = []
            if keys(o['lining'], 'niche_lining', f'{w}: lining'):
                lining = next(iter(wall_finishes.read([{**o['lining'], 'room': 'x'}], [NS(name='x')], m.ceiling, keys, nums, number, wrong, wrong)), None)
            bad += [t.replace('wall finish 1:', f'{w}: lining:') for t in wrong]
        if len(bad) > before: continue
        q = NS(n=i + 1, at=[a, b, c, d], face=o['face'], v=v, sill=sill, head=head, arch=arch, shelves=heights, shelf=shelf, color=o.get('shelf_color', USUAL['shelf_color']).lower(), light=o.get('light'), lining=lining)
        if why := fault(q, solid, taken): warn.append(f'{w}: {why}. It is left out'); continue
        q.room = next((r for r in m.rooms if r.U.contains(box(*sides(q.at, q.face, 200)[0]).centroid)), None)
        if lining:
            lining.room, lining.runs, lining.low, lining.high = q.room, runs(q), sill, head
            lining.area = sum((abs(r[2] - r[0]) + abs(r[3] - r[1])) * (r[5] - r[4]) for r in lining.runs) / 1e6
        m.niches.append(q); taken.append((box(*q.at), sill, head))


def runs(q):
    """The back and the two ends of a niche, as the runs of a finish: each a rectangle on a wall that is seen from the right of its direction."""
    (a, b, c, d), n = q.at, wall_finishes.FACES[q.face]
    top = q.head - (q.arch['rise'] if q.arch else 0)
    out = []
    for m, high in ((n, q.head), ((-n[1], n[0]), top), ((n[1], -n[0]), top)):
        t = (m[1], -m[0]); on = a if m[0] > 0 else c if m[0] < 0 else b if m[1] > 0 else d      # the side of the rectangle that looks to m
        u0, u1 = sorted((t[0] * x + t[1] * y for x, y in ((a, b), (c, d))))
        at = lambda u: [on, t[1] * u] if m[0] else [t[0] * u, on]
        out.append([*(float(k) for k in (*at(u0), *at(u1))), q.sill, high])
    return out


def ops(m):
    """What they take out of the walls: (shape, from, to)."""
    return [(box(*q.at), q.sill, q.head) for q in m.niches]


def data(m):
    """What the tour draws."""
    out = []
    for q in m.niches:
        out.append(dict(at=q.at, face=q.face, v=q.v, sill=q.sill, head=q.head, shelves=q.shelves, thick=THICK[q.shelf], color=q.color,
                        **({'arch': q.arch} if q.arch else {}), **({'glass': 1} if q.shelf == 'glass' else {}), **({'light': q.light} if q.light else {}), **({'lined': wall_finishes.data([NS(**{**vars(q.lining), 'runs': [1]})])[0]['color']} if q.lining else {})))
    return out

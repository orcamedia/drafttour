"""What lies around the building: its roof, the finish of its outer walls, the garden with its paths and fence, and the pools.

A plan has it under `outside`. Everything there is measured from the same corner as the ground floor, so what lies to the left
of the building or above it on the plan has negative numbers. The shapes are worked out here. viewer/outside.js draws them, in
the tour and in the 3D file.
"""
import math
import re
from types import SimpleNamespace as NS
import numpy as np
import shapely
from shapely import contains_xy, prepare
from shapely.affinity import rotate
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import polylabel, unary_union
from . import ceilings, levels, photofinish, pools, railings
from .ceilings import flat, under

KEYS = dict(
    outside='name roof walls plot ground ground_color water_below water_depth shore drop areas steps low_walls pools fence plants planting beyond lights posts frame',
    roof='type cover eaves pitch overhang overhang_ends overhang_ridge floor thickness ridge rise parapet color underside dormers windows', dormer='at width height type id', skylight='at width length id',
    area='type at shape name color level wall_color plant spacing id', steps='at up form color id', low_wall='at shape height color finish id', pool='at shape form waist corner depth shallow deep steps bench shelf shelf_width shelf_depth overflow edge name color wall_color floor light id', pool_steps='side form along width platform',
    fence='type height color gates plant spacing beach', gate='at width leaf id', plant='type at height name color id', light='type at height id', post='at width height color foot foot_color id', frame='color height spacing along', walls='kind color scale rotation image', shore='side beach below depth color')
COVERS = {'tiles': 'Tiles', 'thatch': 'Thatch'}               # what lies on a sloped roof
ROOFS = {'flat': 'Flat', 'gable': 'Gable', 'hip': 'Hip', 'shed': 'One slope', 'none': 'No roof'}
# ground and areas: name, colour, how rough
GROUNDS = {'grass': ('Grass', '#7f9a55'), 'paving': ('Paving', '#c9c2b4'), 'decking': ('Decking', '#a67c52'), 'gravel': ('Gravel', '#b9ae9c'),
           'concrete': ('Concrete', '#b8b5ae'), 'sand': ('Sand', '#e3d3ae'), 'flowerbed': ('Flowerbed', '#5f4836'),
           'water': ('Water', '#2f9fae')}            # only around everything: the building and its decks stand over it on posts
FENCES = {'timber': ('Timber', 1800, '#8a6746', 60), 'wall': ('Wall', 1800, '#e4ddd0', 150), 'bars': ('Upright bars', 1200, '#2b2a28', 50),
          'hedge': ('Hedge', 1500, '#55703c', 500)}         # name, usual height, colour, thickness
LEAVES = {'boards': 'Boards', 'bars': 'Upright bars'}         # of a gate, which stands open
PLANTS = {'tree': ('Tree', 5500, 140), 'pine': ('Pine', 7000, 140), 'palm': ('Palm', 6000, 150), 'shrub': ('Shrub', 1000, 350), 'climber': ('Climber', 2600, 120)}    # name, usual height, half of what one cannot walk through
# Names to choose from in the editor. A plan can have any other. The botanical name stands in brackets, and has a column of its own in the garden schedule
SPECIES = dict(
    tree=['Breadfruit (Artocarpus altilis)', 'Flame tree (Delonix regia)', 'Frangipani (Plumeria rubra)', 'Japanese maple (Acer palmatum)', 'Magnolia (Magnolia grandiflora)', 'Mango (Mangifera indica)', 'Olive (Olea europaea)', 'Silver birch (Betula pendula)'],
    pine=['Norfolk Island pine (Araucaria heterophylla)', 'Norway spruce (Picea abies)', 'Scots pine (Pinus sylvestris)', 'Stone pine (Pinus pinea)'],
    palm=['Areca palm (Dypsis lutescens)', 'California fan palm (Washingtonia filifera)', 'Coconut palm (Cocos nucifera)', 'Date palm (Phoenix dactylifera)', 'Royal palm (Roystonea regia)'],
    shrub=['Beach naupaka (Scaevola taccada)', 'Bougainvillea (Bougainvillea glabra)', 'Box (Buxus sempervirens)', 'Hibiscus (Hibiscus rosa-sinensis)', 'Hydrangea (Hydrangea macrophylla)', 'Ixora (Ixora coccinea)', 'Lavender (Lavandula angustifolia)', 'Oleander (Nerium oleander)'],
    climber=['Bougainvillea (Bougainvillea glabra)', 'Blue trumpet vine (Thunbergia laurifolia)', 'Ivy (Hedera helix)', 'Rangoon creeper (Combretum indicum)', 'Star jasmine (Trachelospermum jasminoides)'],
    hedge=['Beech (Fagus sylvatica)', 'Box (Buxus sempervirens)', 'Cherry laurel (Prunus laurocerasus)', 'Ficus (Ficus microcarpa)', 'Hibiscus (Hibiscus rosa-sinensis)', 'Ixora (Ixora coccinea)', 'Privet (Ligustrum ovalifolium)', 'Yew (Taxus baccata)'],
    flowerbed=['Agapanthus (Agapanthus praecox)', 'Gazania (Gazania rigens)', 'Lavender (Lavandula angustifolia)', 'Madagascar periwinkle (Catharanthus roseus)', 'Marigold (Tagetes patula)', 'Rose (Rosa hybrida)', 'Spider lily (Hymenocallis littoralis)'])
SPACING = dict(hedge=400, flowerbed=300)                    # how far apart one plants, usually. Only the garden schedule asks: it does not change how a bed or a hedge looks
LIGHTS = {'path': ('Path light', 700, 90), 'spot': ('Spotlight', 250, 80)}      # name, usual height, half of what one cannot walk through. A spotlight shines up into the plant beside it
PLANTING = {'simple': 'Simple', 'realistic': 'Realistic'}  # how the tour draws the plants, the flowerbeds and a hedge
BEYOND = {'palm': 'Palms', 'tree': 'Trees', 'pine': 'Pines'}    # what grows on the land beyond the plot, in the tour and in rendered pictures
TIMBER = '#8a4a2c'                                         # posts and the frame under a floor, unless the plan gives a colour
POST = dict(width=220, height=2600, foot_color='#f1efe9')  # the height is for one with no floor above it
FRAME = dict(height=180, spacing=600, wide=70, edge=30, lip=5)     # beams under a floor that reaches over the one below: how high, how far apart, how wide, how far the edge stands out, and how far it stands into an opening for stairs
ALONG = {'right': 'Left to right', 'down': 'Front to back'}
STEPS = {'straight': 'Straight', 'curved': 'Half round'}
DORMERS = {'gable': 'Gable', 'flat': 'Flat'}
SIDES = {'right': (1, 0), 'left': (-1, 0), 'down': (0, 1), 'up': (0, -1)}
MARGIN, WATER, CELL, BODY = 6000, 100, 100, 190             # garden around a building when no plot is given, how far the water lies under the edge of a pool
WALLS = ('paint', 'tile', 'wood', 'concrete', 'marble', *(kind for kind, q in photofinish.KINDS.items() if q['like'] != 'carpet' and kind != 'herringbone'))
WALL_SIZES = {kind: photofinish.KINDS[kind]['size'] for kind in WALLS if kind in photofinish.KINDS}      # metres of one repeat
WADE = 600                                                 # how far steps into the water go down under its surface
LIMITS = dict(post_width=(60, 1000), post_height=(300, 12000), post_foot=(0, 3000), frame_height=(60, 500), frame_spacing=(200, 3000), drop=(0, 1500), water_below=(200, 6000), water_depth=(500, 20000), eaves=(200, 30000), pitch=(2, 60), overhang=(0, 2000), overhang_ends=(0, 6000), overhang_ridge=(0, 6000), thickness=(50, 1000), parapet=(0, 2000), depth=(100, 10000), shallow=(0, 10000), pool_steps=(600, 20000), shelf_width=(600, 20000), shelf_depth=(100, 3000), edge=(0, 2000), fence=(200, 5000), gate=(600, 12000), plant=(200, 25000), light=(100, 3000),
              dormer_width=(800, 8000), dormer_height=(600, 3000), window_width=(300, 3000), window_length=(300, 3000), raised=(100, 2000), level=(-2000, 3000), low_wall=(100, 3000), beach=(1000, 40000), shore_below=(100, 3000), spacing=(100, 3000))
SPREAD = dict(tree=.45, pine=.25, palm=.6, shrub=.7, climber=.2)        # how far the leaves reach from the middle, as a part of the height: as drawn in viewer/outside.js
MOST = dict(areas=60, steps=20, low_walls=60, pools=10, plants=300, lights=200, posts=100, gates=20, dormers=20, windows=40)


class Wrong(ValueError):
    pass


# On a fine grid these never fail on corners that almost meet, as those of turned walls do
area = lambda g: g if g.geom_type in ('Polygon', 'MultiPolygon') else shapely.MultiPolygon([q for q in getattr(g, 'geoms', []) if q.geom_type == 'Polygon'])
minus = lambda g, h: area(shapely.difference(area(g), area(h), grid_size=.01))
union = lambda all_: area(shapely.union_all([area(g) for g in all_], grid_size=.01))


# ---------- the roof

def cut(q, i, way):
    """The two parts of a ring when it is cut from its corner i in a direction, up to the first side or corner that lies there. None when nothing does."""
    r, n, l = q[i], len(q), math.hypot(*way)
    d, t, at = (way[0] / l, way[1] / l), math.inf, None
    for j, p in enumerate(q):
        e = q[(j + 1) % n]
        v, w = (e[0] - p[0], e[1] - p[1]), (p[0] - r[0], p[1] - r[1])
        over, far = d[0] * v[1] - d[1] * v[0], w[0] * d[0] + w[1] * d[1]
        if j != i and 1 < far < t and abs(w[0] * d[1] - w[1] * d[0]) < .05: t, at = far, j; continue      # a corner on the line, or almost
        if abs(over) < 1e-9 * math.hypot(*v): continue
        far, s = (w[0] * v[1] - w[1] * v[0]) / over, (w[0] * d[1] - w[1] * d[0]) / over
        if 1 < far < t and 0 <= s <= 1: t, at = far, j
    if at is None: return None
    hit = r[0] + d[0] * t, r[1] + d[1] * t
    walk = lambda a, b: [q[k % n] for k in range(a, (b if b >= a else b + n) + 1)]
    parts = []
    for ring in ([*walk(i, at), hit], [hit, *walk((at + 1) % n, i)]):
        ring = [p for p, k in zip(ring, ring[1:] + ring[:1]) if math.dist(p, k) > .01]
        if len(ring) > 2: parts.append(Polygon(ring))
    return parts, d, t


def convex(p, most=60):
    """The largest pieces without an inward corner that cover p. Each side of a piece lies along a side of p, so a roof over p is the highest of the roofs over them."""
    todo, out = [p], []
    while todo:
        if len(todo) + len(out) > most: raise Wrong('the outline has too many corners for a sloped roof. Use a flat roof')
        q = list(orient(todo.pop()).exterior.coords[:-1])
        for i, r in enumerate(q):
            a, b = q[i - 1], q[(i + 1) % len(q)]
            u, v = (r[0] - a[0], r[1] - a[1]), (b[0] - r[0], b[1] - r[1])
            if (u[0] * v[1] - u[1] * v[0]) / ((math.hypot(*u) * math.hypot(*v)) or 1) < -.01: break       # it turns inwards here
        else: out.append(Polygon(q)); continue
        for way, side in ((u, 1), ((-v[0], -v[1]), -1)):    # go on along the one side, and back along the other
            made = cut(q, i, way)
            if not made: raise Wrong('a sloped roof does not fit on this outline. Use a flat roof')
            parts, d, t = made; by = min(20, (t + 1) / 2)
            near = Point(r[0] + d[0] * by - d[1] * side * 5, r[1] + d[1] * by + d[0] * side * 5)     # beside the cut, on the side of the building that belongs to this wall
            best = min(parts, key=lambda g: g.distance(near))
            if best.area > 1e4: todo.append(best.simplify(1))
    keep = []
    for q in sorted(out, key=lambda g: -g.area):
        if not any(q.difference(k.buffer(2)).area < 1 for k in keep): keep.append(q)
    return keep


def slopes(p, tan, down, gable, axis):
    """The planes over a piece without inward corners, as heights a + b x + c d. down: how far they start under 0. With gable, the sides across the ridge have none."""
    out = []
    if gable:
        r = list(p.minimum_rotated_rectangle.exterior.coords)
        u, v = (tuple((b - a) / max(math.dist(p, q), 1e-9) for a, b in zip(p, q)) for p, q in zip(r[:2], r[1:3]))
        wide, deep = math.dist(*r[:2]), math.dist(*r[1:3])
        axis = axis or (max(u, v, key=lambda k: abs(k[1])) if abs(wide - deep) < 1 else u if wide > deep else v)     # of a square, the one that runs down the plan
    q = list(orient(p).exterior.coords)
    if gable and sum(math.dist(a, b) > 1 and abs((a[1] - b[1]) * axis[0] + (b[0] - a[0]) * axis[1]) / math.dist(a, b) <= .8 for a, b in zip(q, q[1:])) < 2: gable = False     # a corner piece without two long sides
    for a, b in zip(q, q[1:]):
        l = math.dist(a, b)
        if l < 1: continue
        n = -(b[1] - a[1]) / l, (b[0] - a[0]) / l            # into the piece
        if gable and abs(n[0] * axis[0] + n[1] * axis[1]) > .8: continue
        out.append((-tan * (a[0] * n[0] + a[1] * n[1]) - down, tan * n[0], tan * n[1]))
    return out


same = lambda p, q: math.hypot(p[1] - q[1], p[2] - q[2]) < 1e-6 and abs(p[0] - q[0]) < .5


def surface(p, tan, down, gable, axis):
    """[(shape, plane)] of the roof over p: the parts of the planes that are seen from above."""
    pieces = [(q, slopes(q, tan, down, gable, axis)) for q in convex(p)]
    found = []
    for i, (q, planes) in enumerate(pieces):
        for k in planes:
            g = q
            for o in planes:
                if o is not k: g = under(g, k, o)
            for j, (r, others) in enumerate(pieces):         # not where the roof over another piece is higher
                if j == i or g.is_empty: continue
                h = r
                for o in others:
                    if same(k, o): h = h if j < i else Polygon()
                    else: h = under(h, k, o)
                g = minus(g, h)
            if g.area < 100: continue
            old = next((f for f in found if same(f[1], k)), None)
            if old: old[0].append(g)
            else: found.append(([g], k))
    return [(union(g), k) for g, k in found]


def along(a, b, faces):
    """The height of the roof over a line, as pieces (t0, t1, h0, h1) with t from 0 to 1."""
    line, l, out = LineString([a, b]), math.dist(a, b), []
    for g, (h, x, d) in faces:
        cut = g.intersection(line)
        for q in getattr(cut, 'geoms', [cut]):
            if q.geom_type != 'LineString' or q.length < 1: continue
            p, r = sorted((q.coords[0], q.coords[-1]), key=lambda c: math.dist(a, c))
            out.append((math.dist(a, p) / l, math.dist(a, r) / l, h + x * p[0] + d * p[1], h + x * r[0] + d * r[1]))
    return sorted(out)


def halved(q, mark):
    """A piece of along() in two where the roof passes the height mark."""
    t0, t1, h0, h1 = q
    if (h0 - mark) * (h1 - mark) >= 0: return [q]
    t = t0 + (t1 - t0) * (mark - h0) / (h1 - h0)
    return [(t0, t, h0, mark), (t, t1, mark, h1)]


def sides(g, faces, inside, low, high, mark=0):
    """Upright faces along the edges of a shape, as [x, d, x, d, four heights]. low and high: what to make of the height of the roof there. A face is cut where the roof passes the height mark."""
    out = []
    for q in flat(g):
        for ring in (orient(q).exterior, *orient(q).interiors):
            for a, b in zip(ring.coords, ring.coords[1:]):
                l = math.dist(a, b)
                if l < 1: continue
                n = -(b[1] - a[1]) / l * inside, (b[0] - a[0]) / l * inside      # look at the roof just inside the edge, where it is one face
                lie = along((a[0] + n[0], a[1] + n[1]), (b[0] + n[0], b[1] + n[1]), faces)
                if mark: lie = [k for q in lie for k in halved(q, mark)]
                for t0, t1, h0, h1 in lie:
                    z = [low(h0), low(h1), high(h1), high(h0)]
                    if max(z[2] - z[1], z[3] - z[0]) < 5: continue
                    p = [round(a[k] + (b[k] - a[k]) * t, 1) for t in (t0, t1) for k in (0, 1)]
                    out.append([*p, *(round(v, 1) for v in z)])
    return out


def on_slope(faces, at, wide, up, what):
    """What stands or lies on a slope: its face, the way down, how steep it is and the height there. up: how far it reaches up the slope, from how steep that is."""
    k = next((q for q in faces if q[0].buffer(1).contains(Point(at))), None)
    if not k: raise Wrong(f'{what}: it is not on the roof')
    g, (h, x, d) = k
    tan = math.hypot(x, d)
    if tan < .02: raise Wrong(f'{what}: it needs a sloping roof')
    down = -x / tan, -d / tan
    back, front = up(tan)
    s = -down[1], down[0]
    foot = Polygon([(at[0] + s[0] * wide / 2 * i - down[0] * u, at[1] + s[1] * wide / 2 * i - down[1] * u) for i, u in ((-1, front), (1, front), (1, back), (-1, back))])
    if foot.difference(g.buffer(1)).area > 1e4: raise Wrong(f'{what}: it does not fit on this slope. Move it {"down the slope" if front == 0 else "to the middle of the slope"}, or make it smaller')
    return foot, dict(at=[round(v, 1) for v in at], down=[round(v, 7) for v in down], tan=round(tan, 7), z=round(h + x * at[0] + d * at[1], 1), width=wide)


def openings(o, faces, thick):
    """The dormers and the windows of a sloped roof. A dormer stands on the slope with its front at at, looking down the slope. A window lies in it, with its middle at at."""
    feet, dormers, windows = [], [], []
    for i, q in enumerate(o.get('dormers') or []):
        w, high, kind, name = q.get('width', 1800), q.get('height', 1400), q.get('type', 'gable'), f'dormer {i + 1}'
        rise = lambda tan: w / 2 * min(tan, 1) if kind == 'gable' else 0     # its own roof is as steep as the one it stands on, up to 45 degrees
        foot, d = on_slope(faces, q['at'], w, lambda tan: ((high + rise(tan)) / tan, 0), name)
        feet.append((name, foot)); dormers.append(d | dict(type=kind, height=high, rise=round(rise(d['tan']), 1)))
    for i, q in enumerate(o.get('windows') or []):
        long, name = q.get('length', 1180), f'roof window {i + 1}'
        foot, d = on_slope(faces, q['at'], q.get('width', 780), lambda tan: (long / 2 / math.hypot(1, tan), -long / 2 / math.hypot(1, tan)), name)
        feet.append((name, foot)); windows.append(d | dict(length=long))
    for i, (name, g) in enumerate(feet):
        for other, k in feet[:i]:
            if g.intersection(k).area > 1e4: raise Wrong(f'{name}: it overlaps {other}')
    return dormers, windows


def roofed(outside, n):
    """Which of n floors the roof lies over, counted from 0: the highest one, unless roof says floor. Asked before the outside is read, so what is wrong counts as not said."""
    o = outside.get('roof') if isinstance(outside, dict) else None
    k = o.get('floor') if isinstance(o, dict) else None
    return k - 1 if type(k) is int and 1 <= k <= n else n - 1


def ends_problem(o):
    """What is wrong with overhang_ends and overhang_ridge, or nothing."""
    for key in ('overhang_ends', 'overhang_ridge'):
        ends, (low, high) = o.get(key), LIMITS[key]
        if ends is None: continue
        if o.get('type') != 'gable' or o.get('ridge') not in ('across', 'down'): return f'{key} is for a gable roof with a ridge: across or down'
        if any(type(v) not in (int, float) or not low <= v <= high for v in (ends if isinstance(ends, list) and len(ends) == 2 else [ends])): return f'{key} must be from {low} to {high}, or a list of two: at the left or top end of the ridge, and at the other'
    if any(r < e for e, r in reach_of(o)): return 'overhang_ridge must be as much as the overhang at that end, or more'
    return ''


def reach_of(o):
    """How far a gable roof goes past the walls at both ends of its ridge: ((at the eaves, at the ridge), the same at the other end)."""
    pair = lambda v: v if isinstance(v, list) else [v, v]
    ends = pair(o.get('overhang_ends', o.get('overhang', 500)))
    return tuple(zip(ends, pair(o['overhang_ridge']) if o.get('overhang_ridge') is not None else ends))


def ended(o, q):
    """The ring of a roof with its gable ends as far over the walls as overhang_ends and overhang_ridge say: the sides that lie across the ridge at both ends of it move.
    And the corners to take off it where the ridge reaches further than the eaves, so that the gable comes to a point."""
    if o.get('overhang_ends') is None and o.get('overhang_ridge') is None: return q, []
    k, ends, off = 0 if o.get('ridge') == 'across' else 1, reach_of(o), []
    ring = [list(p) for p in q.exterior.coords[:-1]]; edge = min(p[k] for p in ring), max(p[k] for p in ring)
    for e, (low, by), way in zip(edge, ends, (-1, 1)):
        on = [p for p in ring if abs(p[k] - e) < 1]
        if len(on) < 2: raise Wrong('overhang_ends is for walls that stand straight across the ridge at its ends')
        for p in on: p[k] = e + way * (by - o.get('overhang', 500))
        if by == low: continue
        if len(on) != 2: raise Wrong('overhang_ridge is for a roof with one gable at each end')
        tip, back, (a, b) = on[0][k], on[0][k] - way * (by - low), sorted(p[1 - k] for p in on)
        off += [Polygon([(u, v) if k == 0 else (v, u) for u, v in ((back, c), (tip, c), (tip, (a + b) / 2))]) for c in (a, b)]
    return Polygon(ring), off


def slopes_over(outside, m):
    """The pieces [(shape, plane)] of the underside of a sloped roof over floor m, in mm above its floor, and what can open in it. Or None and nothing. Asked before the outside is read, so it checks what it needs and raises Wrong."""
    o = outside.get('roof') if isinstance(outside, dict) else None
    if isinstance(o, str): o = dict(type=o)
    if not isinstance(o, dict) or o.get('type') not in ('gable', 'hip', 'shed'): return None, []
    for k in ('pitch', 'overhang', 'thickness', 'eaves'):
        low, high = LIMITS[k]
        if k in o and (type(o[k]) not in (int, float) or not low <= o[k] <= high): raise Wrong(f'roof: {k} must be from {low} to {high}')
    for k, words in (('ridge', ('across', 'down')), ('rise', tuple(SIDES))):
        if k in o and o[k] not in words: raise Wrong(f'roof: {k} must be one of {", ".join(words)}')
    if wrong := ends_problem(o): raise Wrong(f'roof: {wrong}')
    try: made = shape_of_roof(o, m)
    except Wrong as e: raise Wrong(f'roof: {e}')
    base = o.get('eaves', m.ceiling)
    if not made: return None, []
    try: found = [through(q, k, i, base + made.thick, made.thick) for k, them in zip(('dormer', 'roof window'), openings(o, made.faces, made.thick)) for i, q in enumerate(them)]
    except (Wrong, TypeError, KeyError, ValueError, AttributeError, IndexError): found = []      # read() says what is wrong
    return [(g, (base + a, b, c)) for g, (a, b, c) in made.faces], found


def gable_walls(m):
    """The walls of floor m that go on up under its roof, past a deck of the floor above, as rings. No railing stands along them."""
    out, faces, high = [], [(g, (h, x, d)) for g, (h, x, d) in m.under], m.height + railings.HEIGHT
    for q in flat(m.shell.difference(unary_union(m.skies))):
        ring = orient(q).exterior.coords
        for a, b in zip(ring, ring[1:]):
            l = math.dist(a, b)
            if l < railings.SHORT: continue
            n = -(b[1] - a[1]) / l, (b[0] - a[0]) / l
            if max((h for k in along((a[0] + n[0], a[1] + n[1]), (b[0] + n[0], b[1] + n[1]), faces) for h in k[2:]), default=0) > high: out.append(railings.band(a, b, 2 * railings.INSET + 20))
    return out


CHEEK, LID, RIM, SIDE = 100, 90, 160, 180                  # the walls of a dormer and its roof, as thick as in viewer/outside.js. Its window: how far over the slope it starts, and how far it stays from its sides


def through(q, kind, i, top, thick):
    """What a dormer or a roof window opens in the ceiling under it: hole, the shape, with the ceiling of a dormer as pieces and where its front and its window are. top: the upper side of the roof at height 0."""
    (x, d), (a, b), w = q['at'], q['down'], q['width'] / 2
    put = lambda s, u: (x - b * s - a * u, d + a * s - b * u)      # s along the slope, u back into it
    if kind != 'dormer':
        w, l = w - 70, (q['length'] / 2 - 65) / math.hypot(1, q['tan'])
        return NS(name=f'{kind} {i + 1}', kind=kind, i=i, hole=Polygon([put(-w, -l), put(w, -l), put(w, l), put(-w, l)]), pieces=[], up=80, thick=thick, open=False)
    high, k, w = top + q['z'] + q['height'], q['rise'] / w, w - CHEEK
    pieces, back = [], (q['height'] + q['rise'] + 2000) / q['tan']
    for s in (-1, 1) if q['rise'] else (0,):               # one or two slopes, as heights a + b x + c d
        h, e, f = high + q['rise'], k * s * b, -k * s * a
        pieces.append((Polygon([put(p, u) for p, u in ((-w if s < 1 else 0, CHEEK), (w if s > -1 else 0, CHEEK), (w if s > -1 else 0, back), (-w if s < 1 else 0, back))]), (h - e * x - f * d, e, f)))
    return NS(name=f'{kind} {i + 1}', kind=kind, i=i, hole=None, pieces=pieces, open=False, thick=thick, lid=LID, front=CHEEK, spot=Point(put(0, CHEEK)), across=lambda x1, d1: -b * (x1 - x) + a * (d1 - d), into=lambda x1, d1: -a * (x1 - x) - b * (d1 - d),
              half=q['width'] / 2 - SIDE, sill=top + q['z'] + RIM, head=top + q['z'] + q['height'] - 120)


def shape_of_roof(o, m):
    """The slopes of the roof, in mm above where it meets the outer walls."""
    kind = o.get('type', 'flat')
    if kind == 'none': return None
    covered = unary_union(flat(m.shell.difference(unary_union(m.skies))))
    if covered.is_empty: return None
    parapet = o.get('parapet', 300) if kind == 'flat' else 0
    out, thick = o.get('overhang', 0 if kind == 'flat' else 500), o.get('thickness', 150 if parapet else 300 if o.get('cover') == 'thatch' else 200)
    tan = math.tan(math.radians(o.get('pitch', 10 if kind == 'shed' else 25)))
    axis = {'across': (1, 0), 'down': (0, 1)}.get(o.get('ridge'))
    whole = unary_union([Polygon(q.exterior).buffer(300, join_style='mitre', mitre_limit=2).buffer(-300, join_style='mitre', mitre_limit=2).simplify(5) for q in flat(covered)])   # small recesses lie under the roof
    wide = whole.buffer(out, join_style='mitre', mitre_limit=2).simplify(1) if out else whole
    open_ = m.shell.difference(covered)                      # terraces and courtyards that are open to the sky
    faces, off = [], []
    if kind == 'gable':
        made = [ended(o, q) for q in flat(wide)]; wide, off = shapely.MultiPolygon([q for q, _ in made]), [k for _, them in made for k in them]
    for q in flat(wide):
        q = Polygon(q.exterior)
        if kind == 'flat': faces.append((q, (0, 0, 0)))
        elif kind == 'shed':
            x, d = SIDES[o.get('rise', 'up')]
            low = min(x * p[0] + d * p[1] for p in whole.exterior.coords) if whole.geom_type == 'Polygon' else min(x * p[0] + d * p[1] for g in whole.geoms for p in g.exterior.coords)
            faces.append((q, (-tan * low, tan * x, tan * d)))
        else: faces += surface(q, tan, tan * out, kind == 'gable', axis)
    if off: open_, wide = open_.union(unary_union(off)), minus(wide, unary_union(off))
    faces = [(minus(g, open_), p) for g, p in faces]
    faces = [(g, p) for g, p in faces if g.area > 100]
    if not faces: return None
    return NS(kind=kind, faces=faces, covered=covered, wide=wide, open=open_, parapet=parapet, thick=thick)


def roof(o, m):
    """The roof over a floor, in mm above where it meets the outer walls: at their top, or lower with eaves."""
    s = shape_of_roof(o, m)
    if not s: return None
    kind, faces, covered, wide, open_, parapet, thick = s.kind, s.faces, s.covered, s.wide, s.open, s.parapet, s.thick
    total = minus(union([Polygon(q.exterior) for q in flat(wide)]), open_)
    base = o.get('eaves', m.ceiling)
    if base > m.ceiling: raise Wrong(f'eaves is where the roof meets the outer walls, at most their height of {m.ceiling:g}')
    above = m.ceiling - base                                 # the walls themselves end under the roof, or at this height over the eaves
    lift = lambda p: [round(p[0], 2), round(p[1], 7), round(p[2], 7)]
    data = dict(type=kind, base=base, thick=thick, color=o.get('color', '#b9b4aa' if kind == 'flat' else '#a88c60' if o.get('cover') == 'thatch' else '#8f4f3c'), **({'cover': 'thatch'} if o.get('cover') == 'thatch' else {}), under=o.get('underside', '#f1ece2'),
                faces=[dict(polys=rings(g), plane=lift(p)) for g, p in faces],
                edges=sides(total, faces, 1, lambda h: h, lambda h: h + thick), walls=sides(covered, faces, 1, lambda h: min(h, above) if above else 0, lambda h: h, above))
    top = max(p[0] + p[1] * x + p[2] * d for g, p in faces for q in flat(g) for x, d in q.exterior.coords) + thick
    dormers, windows = openings(o, faces, thick)
    opened = [q for q in m.lets if q.open]                   # into the room below (ceilings.py)
    for q in opened: (dormers if q.kind == 'dormer' else windows)[q.i]['open'] = 1
    if opened:                                             # polys: seen from below, tiles: from above
        under_, over_ = union([q.hole for q in opened]), union([getattr(q, 'tiles', q.hole) for q in opened])
        data['faces'] = [dict(polys=rings(minus(g, under_)), tiles=rings(minus(g, over_)), plane=lift(p)) for g, p in faces]
    if dormers: data['dormers'] = dormers
    if windows: data['windows'] = windows
    if parapet:
        edge = total.difference(total.buffer(-150, join_style='mitre', mitre_limit=2))
        data['parapet'] = dict(polys=rings(edge), height=parapet)
        top += parapet
    data['top'] = round(base + top)
    data['shape'] = total
    data['high'] = lambda x, d: next((base + thick + p[0] + p[1] * x + p[2] * d for g, p in faces if g.buffer(1).contains(Point(x, d))), base)
    return data


def rings(g):
    return [[[[round(x, 1), round(d, 1)] for x, d in r.coords[:-1]] for r in (q.exterior, *q.interiors)] for q in flat(g)]


CLIMB, BLOOM = 600, '#c9347e'                              # how near its wall a climber stands, and the usual colour of its flowers


def climbs(at, walls):
    """The wall that a climber grows on: the way from it to the plant, and how far that is. walls: rings. None: no wall is near, so it stands free. As climbsOn() in editor/outsideshape.js."""
    x, y = at; best = None
    for r in walls:
        for (a, b), (c, d) in zip(r, r[1:] + r[:1]):
            l = math.hypot(c - a, d - b)
            if l < 1: continue
            u, v = (c - a) / l, (d - b) / l; t = (x - a) * u + (y - b) * v
            if not 0 <= t <= l: continue
            off = (y - b) * u - (x - a) * v
            if abs(off) <= CLIMB and (best is None or abs(off) < abs(best[2]) - .01):
                s = 1 if off > .5 or off > -.5 and not Polygon(r).contains(Point(a + u * t - v * 2, b + v * t + u * 2)) else -1; best = (-v * s, u * s, abs(off))
    return best and dict(n=[round(best[0], 4) + 0., round(best[1], 4) + 0.], gap=round(best[2], 1))


# ---------- pools

def pool_shape(o):
    return Polygon(o['shape']) if 'shape' in o else Polygon(pools.ring(o.get('form') or 'rectangle', o['at'], o.get('waist', 'up'), o.get('corner', 'down_right')))


def stone(o, shape, wide=None):
    """The pool with the stone around it."""
    return shape.buffer(pools.edge(o) if wide is None else wide, join_style='mitre' if o.get('form', 'rectangle') in pools.SHARP else 'round', mitre_limit=2)


def pool(o, shape):
    """The basin: its floor is level, or falls from the shallow end to the deep one."""
    depth, shallow = o.get('depth', 1500), o.get('shallow', o.get('depth', 1500))
    x, d = SIDES[o.get('deep', 'right' if shape.bounds[2] - shape.bounds[0] >= shape.bounds[3] - shape.bounds[1] else 'down')]
    reach = [x * p[0] + d * p[1] for p in shape.exterior.coords]
    k = (depth - shallow) / (max(reach) - min(reach))
    plane = (-shallow + k * min(reach), -k * x, -k * d)
    edge = pools.edge(o); rim, channel = pools.spill(o, shape, lambda by: stone(o, shape, by)) if o.get('overflow') else (Polygon(), Polygon())
    treads, ladder, disc = pools.inside(o, shape, plane); disc = disc or Polygon()
    return dict(water=rings(shape), plane=[round(plane[0], 2), round(plane[1], 7), round(plane[2], 7)], depth=[shallow, depth], color=o.get('color', '#4fb6c9'), **({'lit': True} if o.get('light') else {}),
                edge=rings((stone(o, shape) if edge else shape).union(disc).difference(unary_union([shape, rim, channel]))) if edge or disc.area else [], **({'fall': pools.FALL, 'over': [rings(rim), rings(channel)]} if o.get('overflow') else {}),
                **({'treads': [dict(z=round(z, 1), polys=rings(g)) for z, g in treads]} if treads else {}), **({'ladder': ladder} if ladder else {}))


# ---------- reading and checking

def names(raw):
    """What the garden and the pools are called, in the order in which the tour lists them. Nothing here is checked."""
    o = raw.get('outside') if isinstance(raw, dict) else None
    if not isinstance(o, dict): return []
    many = lambda k: [q for q in o[k] if isinstance(q, dict)] if isinstance(o.get(k), list) else []
    out = [str(o.get('name') or ('Deck' if o.get('ground') == 'water' else 'Garden'))]
    for i, p in enumerate(many('pools')):
        if 'floor' in p: continue                           # it stands in a room or on a terrace, which is a stop already
        out.append(str(p.get('name') or ('Pool' if not i else f'Pool {i + 1}')))
    return out + [str(a['name']) for a in many('areas') if a.get('name')]


def standing(raw, level):
    """The pools that stand on a floor, as shapes that nobody can walk through. Asked before anything is checked, so what is wrong is left out here."""
    o = raw.get('outside') if isinstance(raw, dict) else None
    out = []
    for p in o['pools'] if isinstance(o, dict) and isinstance(o.get('pools'), list) else []:
        if not isinstance(p, dict) or p.get('floor') != level + 1: continue
        try:
            g = pool_shape(p)
            if g.is_valid and g.area > 1e4: out.append(g.buffer(pools.edge(p)))
        except (TypeError, ValueError, KeyError, IndexError, ZeroDivisionError): continue
    return out


def roomy(q, w, g, bad):
    """Whether the steps and whatever else is in the water have room."""
    try: pool(q, g)
    except ValueError as e: bad.append(f'{w}: {e}'); return False
    return True


def raised(q, w, g, m, bad):
    """A pool on a floor of the building: it stands on that floor, and its rim is as high as it is deep."""
    n = q['floor']
    if type(n) is not int or not 1 <= n <= len(m.floors): bad.append(f'{w}: floor must be a floor of the building, from 1 to {len(m.floors)}'); return None
    if 'name' in q: bad.append(f'{w}: a pool on a floor has no name of its own. The tour stops at its room or terrace'); return None
    low, high = LIMITS['raised']
    q = dict(dict(depth=1000), **q)
    if q['depth'] > high: bad.append(f'{w}: on a floor, depth is from {low} to {high}, because the pool stands on it'); return None
    f, rim = m.floors[n - 1], stone(q, g)
    room = next((r for r in f.rooms if rim.difference(r.U.buffer(1)).area < 1e4), None)
    if not room: bad.append(f'{w}: with its edge it has to lie in one room or on one terrace of floor {n}'); return None
    if any(rim.intersection(k).area > 1e4 for k in [f.wall_shape, *(i.area for i in f.items if i.solid), *(s.hole for s in f.stairs + f.below)]): bad.append(f'{w}: a wall, a stair or furniture stands in it'); return None
    if not roomy(q, w, g, bad): return None
    top = f.elevation + q['depth'] + 100
    f.pools.append(NS(shape=g, rim=rim, color=q.get('color', '#4fb6c9')))
    return pool(q, g) | dict(name=None, level=n - 1, y=round(top, 1), stand=round(f.elevation, 1), side=rings(rim))


def read(o, m):
    """The outside of a plan that was read, ready for the tour. Raises Wrong with everything that is wrong."""
    if o is None: return None
    bad, warn = [], []
    number = lambda v: type(v) in (int, float) and math.isfinite(v) and abs(v) < 1e7
    colour = lambda v: isinstance(v, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', v)

    def known(q, kind, where, limits={}, words={}):
        if not isinstance(q, dict): bad.append(f'{where}: expected "key: value" settings'); return False
        n = len(bad)
        for k in q:
            if k not in KEYS[kind].split(): bad.append(f'{where}: unknown setting "{k}". Allowed: {KEYS[kind]}')
        for k, (low, high) in limits.items():
            if k in q and (not number(q[k]) or not low <= q[k] <= high): bad.append(f'{where}: {k} must be from {low} to {high}')
        for k, allowed in words.items():
            if k in q and (not isinstance(q[k], str) or q[k] not in allowed): bad.append(f'{where}: {k} must be one of {", ".join(allowed)}')
        for k in ('color', 'underside', 'ground_color', 'wall_color'):
            if k in q and not colour(q[k]): bad.append(f'{where}: {k} needs a colour such as "#c2a37d"')
        if 'name' in q and (not isinstance(q['name'], str) or not q['name'].strip() or len(q['name']) > 60 or not q['name'].isprintable()): bad.append(f'{where}: name must be a line of up to 60 characters')
        if 'plant' in q and (not isinstance(q['plant'], str) or not q['plant'].strip() or len(q['plant']) > 60 or not q['plant'].isprintable()): bad.append(f'{where}: plant must be a line of up to 60 characters')
        if kind in ('area', 'fence') and {'plant', 'spacing'} & set(q) and q.get('type') != (only := {'area': 'flowerbed', 'fence': 'hedge'}[kind]): bad.append(f'{where}: plant and spacing are for a {only}')
        return len(bad) == n

    def ring(q, where):
        if not isinstance(q, list) or not 3 <= len(q) <= 200 or not all(isinstance(p, list) and len(p) == 2 and all(map(number, p)) for p in q):
            bad.append(f'{where}: a shape is a list of three or more [x, d] points'); return None
        g = Polygon(q)
        if not g.is_valid or g.area < 1e4: bad.append(f'{where}: the sides of its shape cross, or it is too small'); return None
        return g

    def place(q, where, form=None):
        if ('at' in q) == ('shape' in q): bad.append(f'{where}: give at, as [left, top, right, bottom], or shape, as a list of points'); return None
        if 'shape' in q: return ring(q['shape'], where)
        r = q['at']
        if not isinstance(r, list) or len(r) != 4 or not all(map(number, r)) or r[2] - r[0] < 100 or r[3] - r[1] < 100:
            bad.append(f'{where}: at must be [left, top, right, bottom], in mm'); return None
        return pool_shape(dict(q, form=form))

    def stop():
        if bad: raise Wrong('\n'.join('  - outside: ' + b for b in bad))

    if not known(o, 'outside', 'settings', {k: LIMITS[k] for k in ('drop', 'water_below', 'water_depth')}, dict(ground=tuple(k for k in GROUNDS if k != 'flowerbed'), planting=PLANTING, beyond=BEYOND)): stop()
    if o.get('beyond') and o.get('planting') != 'realistic': bad.append('beyond: plants beyond the plot need planting: realistic')
    if o.get('beyond') and o.get('ground') == 'water': bad.append('beyond: there is water around the plot, so nothing grows there')
    for k in ('areas', 'steps', 'low_walls', 'pools', 'plants', 'lights', 'posts'):
        if o.get(k) is not None and (not isinstance(o[k], list) or len(o[k]) > MOST[k]): bad.append(f'{k}: expected a list of up to {MOST[k]}')
    stop()
    ground, top = m.floors[0], m.floors[roofed(o, len(m.floors))]
    for f in m.floors: f.pools = []
    drop = o.get('drop', 150)
    sea = o.get('ground') == 'water'                        # heights over the ground are then heights over the decks
    below = o.get('water_below', 1500)
    for k in ('water_below', 'water_depth'):
        if k in o and not sea: bad.append(f'{k} is for ground: water')
    if sea and o.get('fence') is not None: bad.append('fence: it stands along the edge of the plot, and there is water. Take it away')
    building = Polygon(ground.shell.exterior)
    coast = None                                            # the sea along one side of the plot, with the beach that falls to it

    # the plot
    if o.get('plot') is None:
        a, b, c, d = building.bounds
        plot = box(a - MARGIN, b - MARGIN, c + MARGIN, d + MARGIN)
    elif isinstance(o['plot'], list) and len(o['plot']) == 4 and all(map(number, o['plot'])): plot = place(dict(at=o['plot']), 'plot')
    else: plot = ring(o['plot'], 'plot')
    stop()
    a, b, c, d = plot.bounds
    if (c - a) * (d - b) > 4e10: bad.append('plot: the largest is 40,000 sq m, measured as a rectangle. Sizes are in mm')
    if building.difference(plot.buffer(20)).area > 1e4: bad.append('plot: the ground floor lies partly beside it. The plot has to go around the building')
    stop()

    if (q := o.get('shore')) is not None:
        if sea: bad.append('shore: the sea is all around with ground: water. Take one of the two away')
        elif known(q, 'shore', 'shore', dict(beach=LIMITS['beach'], below=LIMITS['shore_below'], depth=LIMITS['water_depth']), dict(side=SIDES)):
            if 'side' not in q: bad.append(f'shore: "side" is missing, the side of the plot where the sea lies: {", ".join(SIDES)}')
            elif plot.symmetric_difference(box(*plot.bounds)).area > 1e4: bad.append('shore: the plot has to be a box, with the sea along one of its sides')
            else:
                coast = shore(q, plot, o)
                if coast.region.buffer(-1).intersects(building): bad.append(f'shore: the beach falls to the sea over {coast.data["beach"]:g} mm, and the building stands on that part. Make the plot longer on that side, or beach shorter')
    stop()
    fall = coast.fall if coast else lambda x, y: 0
    slides = lambda g: coast is not None and g.intersection(coast.region).area > 1e4      # nothing with an edge can lie on a slope
    lying = 'it lies on the part of the beach that falls to the sea'

    # the roof and the walls
    r = o.get('roof') if o.get('roof') is not None else {}
    if isinstance(r, str): r = dict(type=r)
    cover = None
    if known(r, 'roof', 'roof', {k: LIMITS[k] for k in ('eaves', 'pitch', 'overhang', 'thickness', 'parapet')}, dict(type=ROOFS, cover=COVERS, ridge=('across', 'down'), rise=SIDES)):
        kind = r.get('type', 'flat')
        if 'floor' in r:
            if type(r['floor']) is not int or not 1 <= r['floor'] <= len(m.floors): bad.append(f'roof: floor must be the number of a floor, from 1 to {len(m.floors)}')
            for f in m.floors[top.level + 1:] if len(m.floors) > 1 else []:
                if f.shell.difference(unary_union(f.skies)).area > 1e4: bad.append(f'roof: {f.title} is higher than the floor with the roof, so all of it has to be open to the sky. Write ceiling: sky for its rooms')
                elif f.shell.intersection(top.shell.difference(unary_union(top.skies))).area > 1e4: bad.append(f'roof: {f.title} lies over the rooms under the roof. Draw it beside them')
        if wrong := ends_problem(r): bad.append(f'roof: {wrong}')
        for key, what, form, limits, words in (('dormers', 'dormer', 'dormer', dict(width=LIMITS['dormer_width'], height=LIMITS['dormer_height']), dict(type=DORMERS)), ('windows', 'roof window', 'skylight', dict(width=LIMITS['window_width'], length=LIMITS['window_length']), {})):
            if r.get(key) is None: continue
            if not isinstance(r[key], list) or len(r[key]) > MOST[key]: bad.append(f'roof: {key} must be a list of up to {MOST[key]}'); continue
            if r[key] and kind not in ('gable', 'hip', 'shed'): bad.append(f'roof: {key} are for a gable or hip or shed roof')
            for i, q in enumerate(r[key]):
                if known(q, form, f'{what} {i + 1}', limits, words) and (not isinstance(q.get('at'), list) or len(q['at']) != 2 or not all(map(number, q['at']))): bad.append(f'{what} {i + 1}: give at, a point [x, d] on the roof')
        for k, fits in dict(cover=('gable', 'hip', 'shed'), pitch=('gable', 'hip', 'shed'), eaves=('gable', 'hip', 'shed'), ridge=('gable',), rise=('shed',), parapet=('flat',)).items():
            if k in r and kind not in fits: bad.append(f'roof: {k} is for a {" or ".join(fits)} roof')
        stop()
        try: cover = roof(r, top)
        except Wrong as e: bad.append(f'roof: {e}')
    walls = o.get('walls')
    if walls is not None and known(walls, 'walls', 'walls', dict(scale=(.1, 10), rotation=(0, 360)), dict(kind=(*WALLS, 'custom'))):
        walls = dict(dict(kind='paint', scale=WALL_SIZES.get(walls.get('kind'), 1), rotation=0), **walls)
        if 'color' not in walls: bad.append('walls: needs a colour such as "#c2a37d"')
        picture = walls.get('image')
        if walls['kind'] == 'custom' and (not isinstance(picture, str) or len(picture) > 2_000_000 or not re.fullmatch(r'data:image/jpeg;base64,[A-Za-z0-9+/]+={0,2}', picture)): bad.append('walls: needs an embedded JPEG texture')
        if walls['kind'] != 'custom' and picture is not None: bad.append('walls: images require a custom texture')
    if cover:
        high = [(p[0] + p[1] * x + p[2] * y, x, y) for s, p in top.caps for q in flat(s) for x, y in q.exterior.coords if not any(k.open and k.hole.distance(Point(x, y)) < 200 for k in top.lets)]      # a dormer stands out of it
        over = max(((z - cover['high'](x, y), x, y) for z, x, y in high), default=(0,))
        if over[0] > 50: warn.append(f'the ceiling of a room reaches {over[0]:.0f} mm above the roof near {over[1]:.0f}, {over[2]:.0f}. Make the roof steeper, or lower the ceiling')

    # pools, then what lies on the ground
    basins, areas, wet, rims, inside = [], [], [], [], []      # rims: the pools with their stone as it lies there, with its corners
    called = [str(q.get('name') or ('Pool' if not i else f'Pool {i + 1}')) if isinstance(q, dict) else '' for i, q in enumerate(o.get('pools') or [])]
    for i, q in enumerate(o.get('pools') or []):
        w = f'pool {i + 1}'
        if not known(q, 'pool', w, dict(depth=LIMITS['depth'], shallow=LIMITS['shallow'], shelf_width=LIMITS['shelf_width'], shelf_depth=LIMITS['shelf_depth'], edge=LIMITS['edge']), dict(form=pools.FORMS, deep=SIDES, waist=SIDES, corner=pools.CORNERS, shelf=SIDES, bench=(*SIDES, 'all'))): continue
        if not isinstance(q.get('light', False), bool): bad.append(f'{w}: light must be true or false'); continue
        if 'waist' in q and q.get('form') != 'kidney': bad.append(f'{w}: waist is for the form kidney'); continue
        if 'corner' in q and q.get('form') not in ('l_shape', 'freeform'): bad.append(f'{w}: corner is for the forms l_shape and freeform'); continue
        if 'wall_color' in q and (not sea or 'floor' in q): bad.append(f'{w}: wall_color is for the sides of a pool that stands over water'); continue
        if {'shelf_width', 'shelf_depth'} & set(q) and 'shelf' not in q: bad.append(f'{w}: shelf_width and shelf_depth go with shelf'); continue
        if (over := q.get('overflow')) is not None:
            if over != 'all' and not (isinstance(over, list) and over and all(isinstance(k, str) and k in SIDES for k in over)): bad.append(f'{w}: overflow must be all, or a list of {", ".join(SIDES)}'); continue
            if over != 'all' and ('shape' in q or q.get('form', 'rectangle') not in pools.SIDED): bad.append(f'{w}: the water runs over single sides of a rectangle only, also one with rounded corners. Use overflow: all'); continue
            if q.get('edge', 600) < 300: bad.append(f'{w}: overflow needs an edge of 300 mm or more'); continue
        if (s := q.get('steps')) is not None:
            if not known(s, 'pool_steps', f'{w}, steps', dict(along=(0, 100), width=LIMITS['pool_steps']), dict(side=SIDES, form=pools.ENTRIES)): continue
            if 'side' not in s: bad.append(f'{w}, steps: "side" is missing. Available: {", ".join(SIDES)}'); continue
            if 'width' in s and s.get('form') == 'ladder': bad.append(f'{w}, steps: a ladder has no width'); continue
            if 'platform' in s and (type(s['platform']) is not bool or s['platform'] and s.get('form') != 'curved'): bad.append(f'{w}, steps: platform is true or false, for form: curved'); continue
        if 'shape' in q and 'form' in q: bad.append(f'{w}: form goes with at. A shape has a form of its own'); continue
        if q.get('shallow', 0) > q.get('depth', 1500): bad.append(f'{w}: shallow is deeper than depth'); continue
        g = place(q, w, q.get('form'))
        if g is None: continue
        if 'floor' in q:
            made = raised(q, w, g, m, bad)
            if made and any(k['level'] == made['level'] and s.intersection(g).area > 1e4 for k, s in inside): bad.append(f'{w}: it overlaps another pool'); continue
            if made: inside.append((made, g))
            continue
        rim = g.buffer(pools.edge(q))
        if rim.difference(plot).area > 1e4: bad.append(f'{w}: it reaches over the edge of the plot'); continue
        if rim.intersection(building).area > 1e4: bad.append(f'{w}: it lies partly under the building'); continue
        if any(rim.intersection(k).area > 1e4 for k in wet): bad.append(f'{w}: it overlaps another pool'); continue
        if slides(rim): bad.append(f'{w}: {lying}'); continue
        if not roomy(q, w, g, bad): continue
        wet.append(rim); rims.append(stone(q, g))
        basins.append(pool(q, g) | dict(name=called[i], shape=g) | (dict(side=rings(rims[-1]), side_color=q.get('wall_color', '#8f6b48')) if sea else {}))
    for i, q in enumerate(o.get('areas') or []):
        w = f'area {i + 1}'
        if not known(q, 'area', w, dict(level=LIMITS['level'], spacing=LIMITS['spacing']), dict(type=[k for k in GROUNDS if k != 'water'])): continue
        if 'type' not in q: bad.append(f'{w}: "type" is missing. Available: {", ".join(k for k in GROUNDS if k != "water")}'); continue
        g = place(q, w)
        if g is None: continue
        if sea and q.get('level', 0) <= -below: bad.append(f'{w}: at {q["level"]:g} it lies under the water, which is {below:g} mm under the deck'); continue
        if slides(g): bad.append(f'{w}: {lying}'); continue
        g = unary_union(flat(g.intersection(plot).difference(building)))
        if g.is_empty: warn.append(f'{w} ({q["type"]}) lies beside the plot or under the building, so nothing of it shows'); continue
        areas.append(NS(type=q['type'], color=q.get('color', GROUNDS[q['type']][1]), shape=g, name=q.get('name'), level=q.get('level'), wall_color=q.get('wall_color'), plant=q.get('plant'), spacing=q.get('spacing', SPACING['flowerbed']), i=i))
    stop()

    # the levels: raised ground, the steps up to it, and low walls. Heights are over the ground of the garden
    raised_, flights, low_walls = levels.tops(areas), [], []
    decks = unary_union([Polygon(), *(q.shape for q in areas)]) if sea else plot      # where there is ground to stand on
    dry = lambda x, y: not sea or decks.contains(Point(x, y))
    land = lambda x, y: drop if building.contains(Point(x, y)) else levels.over(raised_, x, y) + fall(x, y) if dry(x, y) else -below - WADE
    for p, rim in zip(basins, wet):
        if sea:                                             # it can stick out over the water, and is as high as the deck it is at
            on = [h for h, s in [(0, decks.difference(unary_union([Polygon(), *(s for *_, s in raised_)]))), *((h, s) for h, _, s in raised_)] if s.intersection(rim).area > 1e4]
            if len(on) > 1: bad.append(f'{p["name"]}: it lies on decks of different heights. A pool with its edge needs one level')
            elif on and on[0]: p['up'] = on[0]
            continue
        k = next(((h, s.intersection(rim).area) for h, _, s in sorted(raised_, key=lambda q: -q[2].intersection(rim).area)), (0, 0))
        if 1e4 < k[1] < rim.area - 1e4: bad.append(f'{p["name"]}: it lies partly on raised or sunken ground. A pool with its edge needs one level')
        elif k[1] > 1e4: p['up'] = k[0]
    for h, _, s in raised_:                                 # the wall around it needs ground behind it
        if h < 0 and not sea and (s.distance(building) < 299 or s.distance(plot.exterior) < 299): bad.append(f'sunken ground of {-h:g} mm must stay 300 mm away from the building and from the edge of the plot')
    for i, q in enumerate(o.get('steps') or []):
        w = f'garden steps {i + 1}'
        if not known(q, 'steps', w, words=dict(up=SIDES, form=STEPS)): continue
        if 'up' not in q: bad.append(f'{w}: "up" is missing, the side they lead up to: {", ".join(SIDES)}'); continue
        g = place(dict(at=q.get('at')), w)
        if g is None: continue
        if q.get('form') == 'curved': g = Polygon(levels.half_round(q['at'], q['up'], 0))
        if g.difference(plot).area > 1e4: bad.append(f'{w}: they reach over the edge of the plot'); continue
        if g.intersection(building).area > 1e4: bad.append(f'{w}: they lie partly in the building'); continue
        if any(g.intersection(k).area > 1e4 for k in wet): bad.append(f'{w}: they lie partly in a pool, or on the stone around it'); continue
        if slides(g): bad.append(f'{w}: they lie on the part of the beach that falls to the sea'); continue
        if any(g.intersection(k['foot']).area > 1e4 for k in flights): bad.append(f'{w}: they lie over other steps'); continue
        try: made = levels.flight(q['at'], q['up'], land, q.get('form') == 'curved') | dict(color=q.get('color'))
        except ValueError as e: bad.append(f'{w}: {e}'); continue
        if made.get('curved') and g.intersection(unary_union([Polygon(), *(s for h, _, s in raised_ if h > made['low'])])).area > 1e4: bad.append(f'{w}: curved steps must stand in front of the higher ground, not in it'); continue
        if made['low'] < 0 and not sea and g.difference(unary_union([s for h, _, s in raised_ if h == made['low']])).area > 1e4: bad.append(f'{w}: the steps out of sunken ground must stand in it, with their high end against its wall'); continue
        flights.append(made)
    for i, q in enumerate(o.get('low_walls') or []):
        w = f'low wall {i + 1}'
        if not known(q, 'low_wall', w, dict(height=LIMITS['low_wall']), dict(finish=levels.LOW_FINISHES)): continue
        g = place(q, w)
        if g is None: continue
        if any(g.intersection(k).area > 1e4 for k in wet): bad.append(f'{w}: it stands in a pool, or on the stone around it'); continue
        if slides(g): bad.append(f'{w}: {lying}'); continue
        g = unary_union(flat(g.intersection(decks).difference(building)))
        if g.area < 1e4: warn.append(f'{w} lies {"in the water" if sea else "beside the plot"} or under the building, so nothing of it shows'); continue
        near = g.buffer(50); foot = max([h for h, _, s in raised_ if s.intersection(near).area > 1e3] + ([0] if near.difference(unary_union([Polygon(), *(s for *_, s in raised_)])).area > 1e3 else []), default=0)      # beside raised ground it holds that ground, and stands over it
        low_walls.append(dict(shape=g, foot=foot, height=q.get('height', levels.LOW_WALL), color=q.get('color', levels.STONE), finish=q.get('finish', 'stone')))
    for h, _, s in raised_:
        if h > drop + 20 and not sea and s.buffer(20).intersection(building).area > 1e4: warn.append(f'raised ground of {h:g} mm lies against the building, {h - drop:g} mm above its floor')
    stop()
    stairs = unary_union([Polygon(), *(q['foot'] for q in flights)])
    taken = unary_union([building, *rims, *flat(stairs)])
    laid, beds, planted = [], [], []
    for q in reversed(areas):                               # what is written later lies on top
        left = unary_union(flat(q.shape.difference(taken)))
        taken = unary_union([taken, left])
        if q.type == 'flowerbed': beds.append(left); planted.insert(0, dict(kind='flowerbed', plant=q.plant, spacing=q.spacing, color=q.color, place=q.name or '', area=left.area))
        laid += [dict(type=q.type, color=q.color, polys=rings(g)) | (dict(name=q.name) if q.name else {}) | (dict(level=h) if h else {}) for h, g in reversed(levels.split(left, raised_))]
    bed = unary_union(beds)
    base = o.get('ground', 'grass')

    standing_on = lambda at: dict(up=h) if (h := round(levels.over(raised_, *at) + fall(*at), 1)) else {}
    # the fence, along the plot where the building does not stand
    fence, stuck = None, []
    lists = dict(gates=[], plants=[], steps=flights, low_walls=low_walls, held={} if sea else levels.held(raised_, building, flights), planted=planted, pieces=[])                       # what only the garden schedule asks for. The tour stays as it is
    if o.get('fence') is not None:
        q = o['fence']
        if isinstance(q, str): q = dict(type=q)
        if known(q, 'fence', 'fence', dict(height=LIMITS['fence'], beach=LIMITS['fence'], spacing=LIMITS['spacing']), dict(type=FENCES)):
            kind = q.get('type', 'timber')
            gates = q.get('gates') or []
            if not isinstance(gates, list) or len(gates) > MOST['gates']: bad.append(f'fence: gates must be a list of up to {MOST["gates"]}'); gates = []
            way = plot.exterior.difference(building.buffer(200))
            if coast: way = way.difference(coast.region.buffer(1))      # it ends where the beach falls to the sea
            crest = None                                      # or goes on along the top of the beach, with a height of its own
            if 'beach' in q and not coast: bad.append('fence: beach is how high it is along the top of the beach, and the plan has no shore')
            elif 'beach' in q: crest = coast.top
            low, leaves = crest and crest.difference(building.buffer(200)), []
            thick = FENCES[kind][3]
            for i, k in enumerate(gates):
                w = f'gate {i + 1}'
                if not known(k, 'gate', w, dict(width=LIMITS['gate']), dict(leaf=LEAVES)): continue
                if not isinstance(k.get('at'), list) or len(k['at']) != 2 or not all(map(number, k['at'])): bad.append(f'{w}: at must be a point [x, d] on the edge of the plot'); continue
                p = Point(k['at']); line = crest if crest and crest.distance(p) <= plot.exterior.distance(p) else plot.exterior; near = line.interpolate(line.project(p))
                if near.distance(p) > 1000: bad.append(f'{w}: it is more than a metre from the edge of the plot'); continue
                wide = k.get('width', 1200); gap = near.buffer(wide / 2 + (GATE['post'] + (thick / 2 if kind == 'hedge' else 0) if 'leaf' in k else 0))      # a hedge grows a little past its end
                if 'leaf' in k and (low if line is crest else way).distance(near) > 1: bad.append(f'{w}: leaf needs a fence on both sides, and there is none here'); continue
                if 'leaf' in k: leaves.append(gate(near, line, plot.difference(coast.region) if line is crest else plot, wide, k['leaf'], q['beach'] if line is crest else q.get('height', FENCES[kind][1]), standing_on))
                way = way.difference(gap); low = low and low.difference(gap)
                lists['gates'].append(k.get('width', 1200))
            lines = [[[round(x, 1), round(y, 1)] for x, y in g.coords] for g in getattr(way, 'geoms', [way]) if g.length > 200]
            if len(lines) > 1 and lines[0][0] == lines[-1][-1]: lines[0] = lines.pop() + lines[0][1:]     # the ring starts at a corner, not at an opening
            many = len(lines)
            if low: lines += [[[round(x, 1), round(y, 1)] for x, y in g.coords] for g in getattr(low, 'geoms', [low]) if g.length > 200]
            fence = dict(type=kind, height=q.get('height', FENCES[kind][1]), color=q.get('color', FENCES[kind][2]), thick=thick, paths=lines) | (dict(gates=leaves) if leaves else {})
            highs = [q['beach'] if i >= many else fence['height'] for i in range(len(lines))]
            if raised_:                                     # it stands on the ground that is there
                parts = [(*k, high) for l, high in zip(lines, highs) for k in levels.along(l, raised_)]
                if any(h for h, *_ in parts): fence |= dict(paths=[l for _, l, _ in parts], ups=[h for h, *_ in parts]); highs = [h for *_, h in parts]
            if len(lines) > many: fence['highs'] = highs     # of each path, where they differ
            if kind == 'hedge': lists['planted'].insert(0, dict(kind='hedge', plant=q.get('plant'), spacing=q.get('spacing', SPACING['hedge']), color=fence['color'], place='', runs=[LineString(l).length for l in lines]))
            stuck += [LineString(l).buffer(thick / 2 + 10, cap_style='flat') for l in lines] + [Polygon(r) for g in leaves for r in g['posts'] + g['leaves']]

    plants = []
    for i, q in enumerate(o.get('plants') or []):
        w = f'plant {i + 1}'
        if not known(q, 'plant', w, dict(height=LIMITS['plant']), dict(type=PLANTS)): continue
        if 'type' not in q or not isinstance(q.get('at'), list) or len(q['at']) != 2 or not all(map(number, q['at'])): bad.append(f'{w}: give type and at, a point [x, d]'); continue
        p = Point(q['at'])
        if not plot.contains(p): warn.append(f'{w} ({q["type"]}) stands beside the plot')
        if building.contains(p): bad.append(f'{w}: it stands in the building'); continue
        if any(k.contains(p) for k in wet): bad.append(f'{w}: it stands in a pool'); continue
        if plot.contains(p) and not dry(*q['at']): bad.append(f'{w}: it stands in the water. Put it on a deck'); continue
        h = q.get('height', PLANTS[q['type']][1])
        if 'color' in q and q['type'] != 'climber': bad.append(f'{w}: color is for the flowers of a climber'); continue
        on = {}
        if q['type'] == 'climber':
            on = dict(color=q.get('color', BLOOM), **(climbs(q['at'], [list(r.coords[:-1]) for g in (building, *(k['shape'] for k in low_walls)) for p in flat(g) for r in (p.exterior, *p.interiors)]) or {}))
            if 'n' not in on: warn.append(f'{w} (climber) has no wall within {CLIMB} mm, so it stands free')
        plants.append(dict(type=q['type'], x=q['at'][0], d=q['at'][1], h=h) | standing_on(q['at']) | on)
        lists['plants'].append(q.get('name'))
        stuck.append(p.buffer(PLANTS[q['type']][2] * (h / PLANTS[q['type']][1] if q['type'] == 'shrub' else 1)))
    lights = []
    for i, q in enumerate(o.get('lights') or []):
        w = f'garden light {i + 1}'
        if not known(q, 'light', w, dict(height=LIMITS['light']), dict(type=LIGHTS)): continue
        if 'type' not in q or not isinstance(q.get('at'), list) or len(q['at']) != 2 or not all(map(number, q['at'])): bad.append(f'{w}: give type and at, a point [x, d]'); continue
        p = Point(q['at'])
        if not plot.contains(p): warn.append(f'{w} ({q["type"]}) stands beside the plot')
        if building.contains(p): bad.append(f'{w}: it stands in the building'); continue
        if any(k.contains(p) for k in wet): bad.append(f'{w}: it stands in a pool. Give the pool light: true to light it'); continue
        if plot.contains(p) and not dry(*q['at']): bad.append(f'{w}: it stands in the water. Put it on a deck'); continue
        lights.append(dict(type=q['type'], x=q['at'][0], d=q['at'][1], h=q.get('height', LIGHTS[q['type']][1])) | standing_on(q['at']))
        stuck.append(p.buffer(LIGHTS[q['type']][2]))
    posts = []
    for i, q in enumerate(o.get('posts') or []):
        w = f'post {i + 1}'
        if not known(q, 'post', w, dict(width=LIMITS['post_width'], height=LIMITS['post_height'], foot=LIMITS['post_foot'])): continue
        if 'foot_color' in q and not colour(q['foot_color']): bad.append(f'{w}: foot_color needs a colour such as "#f1efe9"'); continue
        if not isinstance(q.get('at'), list) or len(q['at']) != 2 or not all(map(number, q['at'])): bad.append(f'{w}: give at, a point [x, d]'); continue
        p, wide = Point(q['at']), q.get('width', POST['width'])
        if not plot.contains(p): warn.append(f'{w} stands beside the plot')
        if building.contains(p): bad.append(f'{w}: it stands in the building. Use columns there'); continue
        if any(k.contains(p) for k in wet): bad.append(f'{w}: it stands in a pool, or on the stone around it'); continue
        if plot.contains(p) and not dry(*q['at']): bad.append(f'{w}: it stands in the water. Put it on a deck'); continue
        up = standing_on(q['at']); foot = up.get('up', 0) - drop
        above = next((low.elevation + low.ceiling for low, high in zip(m.floors, m.floors[1:]) if high.shell.contains(p)), None)
        top_ = round(foot + q['height'] if 'height' in q else above if above is not None else foot + POST['height'], 1)
        if top_ - foot < 300: bad.append(f'{w}: there is no room for it under the floor above'); continue
        posts.append(dict(x=q['at'][0], d=q['at'][1], w=wide, z0=round(foot, 1), z1=top_, color=q.get('color', TIMBER), **({'foot': min(q['foot'], round(top_ - foot, 1)), 'foot_color': q.get('foot_color', POST['foot_color'])} if q.get('foot') else {})))
        stuck.append(p.buffer(wide / 2))
    frames = []
    if (q := o.get('frame')) is not None and known(q, 'frame', 'frame', dict(height=LIMITS['frame_height'], spacing=LIMITS['frame_spacing']), dict(along=ALONG)):
        frames = [f for low, high in zip(m.floors, m.floors[1:]) if (f := framed(q, low, high))]
        if not frames: warn.append('frame: no floor reaches over the one below, so there is nothing to put it under')
    stop()

    # furniture that stands in the garden stands on the ground, which can lie lower than the floor
    for k in ground.items:
        if building.contains(Point(k.x, k.d)) or k.type == 'wall_light': continue
        lists['pieces'].append(k)
        low = next((pools.under(p, k.x, k.d) for p in basins if p['shape'].contains(Point(k.x, k.d))), 0)      # it stands in the water, such as a lounger on a sun shelf
        k.opts['above_floor'] = round((k.opts.get('above_floor') or 0) - drop + (levels.over(raised_, k.x, k.d) + fall(k.x, k.d) if low or dry(k.x, k.d) else -below) - low, 1)      # a boat floats

    # a step in front of an outer door when the ground lies lower than one can step
    steps = [dict(polys=rings(g), height=h, garden=True, **({'color': q['color']} if q['color'] else {})) for q in flights for h, g in q['treads']]
    for k in ground.doors:
        sill = drop + k.base                               # a door of a room that lies higher or lower stands so too
        if sill <= 200: continue
        place_ = k.pose.poly(k.at) if k.pose else box(*k.at)
        x, y = place_.centroid.coords[0]
        if building.exterior.distance(Point(x, y)) > 400: continue
        turn = math.degrees(k.pose and math.atan2(k.pose.s, k.pose.c) or 0) + (90 if k.v else 0)
        wide = (k.at[3] - k.at[1] if k.v else k.at[2] - k.at[0]) + 200
        t = math.radians(turn); there = next((p for s in (1, -1) if not building.contains(Point(p := (x - s * math.sin(t) * 500, y + s * math.cos(t) * 500)))), (x, y))
        if stairs.contains(Point(there)) or not dry(*there): continue           # steps of its own lead up to this door
        up = min(sill, levels.over(raised_, *there)); n = math.ceil((sill - up) / 200) - 1
        for i in range(n):
            tread = rotate(box(x - wide / 2, y - 400 - 300 * (n - i), x + wide / 2, y + 400 + 300 * (n - i)), turn, (x, y)).difference(building)
            steps += [dict(polys=rings(tread), height=round(up + (sill - up) * (n - i) / (n + 1), 1))] if tread.area > 1e4 else []

    # one gets up and down a low edge, but not a high wall that holds raised ground, or the high side of a flight of steps
    stuck += [q['shape'] for q in low_walls]
    if raised_ or flights:
        treads = [(q['height'], shapely.MultiPolygon([Polygon(r[0], r[1:]) for r in q['polys']])) for q in steps]
        height = lambda x, y: land(x, y) if (h := max((h for h, g in treads if g.contains(Point(x, y))), default=None)) is None else h
        stuck += [q.buffer(.5) for q in levels.edges([*(s for *_, s in raised_), *(g for q in flights for _, g in q['treads'])], height)]

    # everywhere one can stand: the rooms of the ground floor as before, the garden, and the outer doors between them
    a, b, c, d = plot.union(building).bounds
    x0, y0 = math.floor(a / CELL) * CELL, math.floor(b / CELL) * CELL
    nx, ny = math.ceil((c - x0) / CELL), math.ceil((d - y0) / CELL)
    ways = unary_union([k.pose.poly(k.at) if k.pose else box(*k.at) for k in ground.doors if k.outside or (k.pose.poly(k.at) if k.pose else box(*k.at)).buffer(100).intersects(building.exterior)])
    parked = unary_union([k.pose.poly(q) if k.pose else box(*q) for k in ground.doors for q in k.block])      # the glass of sliding doors that stands still while they are open
    floor_ = unary_union([decks, building, *(g for q in flights for h, g in q['treads'] if h > -below)]).buffer(1) if sea else plot      # nobody walks into the sea
    free = floor_.union(ground.shell).buffer(-BODY).difference(unary_union([ground.blocks.difference(ways.buffer(1, join_style='mitre').difference(parked)), *wet, *stuck]).buffer(BODY))
    prepare(free)
    X, D = np.tile(x0 + (np.arange(nx) + .5) * CELL, ny), np.repeat(y0 + (np.arange(ny) + .5) * CELL, nx)
    cells = contains_xy(free, X, D)
    seen = reach(cells, nx, ny, int(np.argmin((X - ground.start['at'][0]) ** 2 + (D - ground.start['at'][1]) ** 2 + ~cells * 1e14)))
    for x, y in ground.feet_outside:                         # stairs that start in the garden
        gap = np.hypot(X - x, D - y); there = gap < 250
        if not (cells & there).any(): warn.append(f'the foot of the stairs near {x:.0f}, {y:.0f} is blocked. Leave about 600 mm free there')
        elif not (seen & there).any(): warn.append(f'the foot of the stairs near {x:.0f}, {y:.0f} cannot be reached on foot from the start')
    away = ~contains_xy(building.buffer(300), X, D)
    if not (seen & away).any(): warn.append('no door leads into the garden, so visitors cannot walk there. Give a door in an outer wall outside: true, and keep both sides of it free')
    for h, g in [(0, minus(decks, unary_union([building, *wet, stairs, *(s for *_, s in raised_)]))), *((h, g) for h, _, s in raised_ if (g := minus(s, bed)).area > 1e6)] if raised_ else []:
        here = cells & away & contains_xy(g, X, D)
        if here.any() and not (here & seen).any(): warn.append(f'no steps lead to the {f"raised ground of {h:g} mm" if h > 0 else f"ground sunken by {-h:g} mm" if h else "rest of the garden"}, so visitors cannot walk there. Add steps to outside, 600 mm wide or more')
    runs = np.diff(np.flatnonzero(np.concatenate(([True], cells[1:] != cells[:-1], [True])))).tolist()
    grid = dict(cell=CELL, nx=nx, ny=ny, x0=x0, y0=y0, runs=([0] if cells[0] else []) + runs)

    # the places that the tour can show
    def stand(near, room, look):
        spots = np.flatnonzero(cells & away & contains_xy(room, X, D))
        if not len(spots): return None
        far = (X[spots] - near[0]) ** 2 + (D[spots] - near[1]) ** 2 + ~seen[spots] * 1e14
        k = spots[int(np.argmin(far))]
        return dict(spot=[float(X[k]), float(D[k])], look=[round(look[0]), round(look[1])], reached=bool(seen[k]))
    places, middle = [], building.centroid
    def add(name, shape, near, room, look, around=None):
        s = stand(near, room, look)
        if not s: warn.append(f'"{name}": there is no free place to stand, so the tour does not stop there'); return
        a, b, c, d = shape.bounds
        big = max(flat(shape), key=lambda g: g.area)
        pin = big.centroid if big.contains(big.centroid) and shape is not yard else polylabel(max(flat(minus(big, union([building, *wet]))), key=lambda g: g.area), 200)
        places.append(dict(name=name, poly=rings(around or big)[0][0], size=None, box=[round(c - a), round(d - b)], area=round(shape.area / 1e6, 2), pin=[round(pin.x), round(pin.y)], **s) | standing_on(s['spot']))
    yard = decks.difference(building)
    # the garden is seen from its emptiest side, far enough away to see the building
    a, b, c, d = building.bounds
    room = {(x, y): v for x, y, v in ((0, 1, plot.bounds[3] - d), (1, 0, plot.bounds[2] - c), (-1, 0, a - plot.bounds[0]), (0, -1, b - plot.bounds[1]))}
    (x, y), v = max(room.items(), key=lambda q: q[1])
    corner = ((c if x > 0 else a if x < 0 else c) + x * v * .8, (d if y > 0 else b if y < 0 else d) + y * v * .8)
    called = names(dict(outside=o))
    if len({*called}) < len(called): raise Wrong(f'  - outside: every place needs its own name: {", ".join(called)}')
    apart = lambda s: [q.shape for q in areas if q.name and s.buffer(600).intersection(q.shape).area < 1]      # what has a name of its own keeps its ground, unless the pool lies in it
    around = {p['name']: max(flat(minus(p['shape'].buffer(2500).intersection(plot), union([building, *apart(p['shape'])]))), key=lambda q: q.area) for p in basins}    # one stands beside a pool, not in it
    if yard.area > 1e6:
        own = minus(plot, union([*around.values(), Polygon(), *(q.shape for q in areas if q.name)]))
        add(called[0], yard, corner, own if (cells & away & contains_xy(own, X, D)).any() else plot, (middle.x, middle.y))
    for p in basins:
        g = p.pop('shape')
        e = max(g.exterior.coords, key=lambda q: math.dist(q, (middle.x, middle.y)))      # from its far end, with the building behind it
        rim = around[p['name']]
        add(p['name'], g, e, rim, (g.centroid.x, g.centroid.y), rim)
    for q in areas:
        if q.name: add(q.name, q.shape, max((c for k in flat(q.shape) for c in k.exterior.coords), key=lambda c: building.distance(Point(c))), q.shape, (middle.x, middle.y))

    # the edges of the floors, which show between the storeys, and the foot of the building down to the ground
    bands = [dict(z0=-drop, z1=0, rings=rings(building))] if drop else []
    for low, high in zip(m.floors, m.floors[1:]):
        bands.append(dict(z0=low.elevation + low.ceiling, z1=high.elevation, rings=rings(high.shell if low is top and cover else unary_union([low.shell.difference(unary_union(low.skies)), high.shell]))))
    if cover:
        cover['base'] += top.elevation; cover['top'] += top.elevation
        if top is not m.floors[-1]: cover['floor'] = top.level
        for k in ('shape', 'high'): cover.pop(k)
    opened = [rings(union([Polygon(), *(r.U for r in f.rooms if r.outdoor)])) for f in m.floors]     # walls look out on a terrace as they do on the garden
    return NS(warnings=['outside: ' + w for w in warn], places=places, lists=lists, reached=bool((seen & away).any()),
              data=dict(name=called[0], drop=drop, plot=rings(plot)[0][0], bounds=[round(v) for v in plot.bounds], ground=dict(type=base, color=o.get('ground_color', GROUNDS[base][1]), polys=rings(plot.difference(unary_union([taken, coast.region]) if coast else taken))),
                        areas=laid[::-1], pools=basins + [k for k, _ in inside], roof=cover, walls=walls, bands=bands, steps=steps, fence=fence, plants=plants, planting=o.get('planting', 'simple'), lights=lights, flowers=[f + [h] if (h := levels.over(raised_, *f[:2])) else f for f in scatter(bed)], open=opened, grid=grid, places=places,
                        top=max(f.elevation + f.ceiling for f in m.floors))
              | (dict(levels=[dict(level=h, color=c, polys=rings(s.difference(stairs))) for h, c, s in raised_]) if raised_ else {})      # a garden on one level stays as it was
              | (dict(shore=coast.data) if coast else {})
              | (dict(posts=posts) if posts else {}) | (dict(frames=frames) if frames else {})
              | (dict(beyond=o['beyond']) if o.get('beyond') else {})
              | (dict(sea=dict(below=below, depth=o.get('water_depth', 1500), house=rings(building))) if sea else {})
              | (dict(pits=[dict(lo=h, hi=top, color=c, polys=rings(s)) for h, top, c, s in sunk]) if not sea and (sunk := levels.pits(raised_)) else {})
              | (dict(low_walls=[dict(polys=rings(q['shape']), foot=q['foot'], top=q['foot'] + q['height'], color=q['color'], **({'finish': q['finish']} if q['finish'] != 'stone' else {})) for q in low_walls]) if low_walls else {}))


def framed(q, low, high):
    """The timber under what a floor reaches over the one below: an edge along its free sides, and beams from side to side of it. It stays open where stairs come up, with an edge around them too. y: the underside of the floor, top: its upper side."""
    over = minus(high.shell, low.shell)
    over = union([p for p in flat(over) if p.area > 1e5])
    if over.is_empty: return None
    wide, out = FRAME['wide'], FRAME['edge']
    edge = minus(minus(high.shell.buffer(out, join_style='mitre'), high.shell.buffer(out - wide, join_style='mitre')), low.shell)
    if holes := union([st.hole for st in high.below]):          # the timber stands a hair in front of the cut floor
        edge = minus(union([edge, minus(over.intersection(holes.buffer(wide, join_style='mitre')), low.shell)]), holes.buffer(-FRAME['lip'], join_style='mitre'))
    beams = []
    for p in flat(over):
        a, b, c, d = p.bounds; k = 0 if q.get('along', 'right' if c - a <= d - b else 'down') == 'right' else 1      # they lie the short way, unless the plan says
        start, end = (b, d) if k == 0 else (a, c); n = max(1, math.ceil((end - start) / q.get('spacing', FRAME['spacing']) - 1e-6)); step = (end - start) / n
        for i in range(1, n):
            s = start + i * step; strip = box(a, s - wide / 2, c, s + wide / 2) if k == 0 else box(s - wide / 2, b, s + wide / 2, d)
            beams += [g for g in flat(minus(p.intersection(strip), union([edge, holes]))) if g.area > 1e3]
    return dict(y=low.elevation + low.ceiling, top=high.elevation, h=q.get('height', FRAME['height']), color=q.get('color', TIMBER), under=rings(minus(over, holes)), edge=rings(edge), beams=[r for g in beams for r in rings(g)])


GATE = dict(post=120, thick=40, side=10)                   # its posts, how thick a leaf is, and how far it stands from the way through


def gate(near, line, land, wide, leaf, high, standing_on):
    """The posts of a gate and its leaves, which stand open towards the garden: one, or two over a wider way. near: its middle, on line."""
    ring = list(line.coords); a, b = min(zip(ring, ring[1:]), key=lambda q: LineString(q).distance(near)); l = math.dist(a, b); u, n = ((b[0] - a[0]) / l, (b[1] - a[1]) / l), (-(b[1] - a[1]) / l, (b[0] - a[0]) / l)
    if min(u) < -1e-6 and u[0] < 1e-6 or u[0] < -1e-6: u = (-u[0], -u[1])      # the same whichever way the line runs
    if not land.contains(Point(near.x + n[0] * 50, near.y + n[1] * 50)): n = (-n[0], -n[1])
    at = lambda s, t: [round(near.x + u[0] * s + n[0] * t, 1), round(near.y + u[1] * s + n[1] * t, 1)]; post, thick, side = GATE['post'], GATE['thick'], GATE['side']; two = wide > 1300; long = (wide / 2 if two else wide) - side
    band = lambda s, s1, t, t1: [at(s, t), at(s, t1), at(s1, t1), at(s1, t)]      # the first two corners lie along a leaf
    return dict(leaf=leaf, height=high, posts=[band(k * wide / 2, k * (wide / 2 + post), -post / 2, post / 2) for k in (-1, 1)], leaves=[band(k * (wide / 2 + side), k * (wide / 2 + side + thick), post / 2 + side, post / 2 + side + long) for k in ((-1, 1) if two else (-1,))]) | standing_on((near.x + n[0] * 50, near.y + n[1] * 50))      # as high as the garden behind it


def shore(q, plot, o):
    """The beach along one side of the plot: flat up to start, then down to the water at edge, the side of the plot. fall: how far a point lies under the ground of the garden, in mm, as a height."""
    x, d = SIDES[q['side']]; k, s = (0, x) if x else (1, d); b = plot.bounds; edge = b[k + 2] if s > 0 else b[k]
    beach, below = q.get('beach', 6000), q.get('below', 600); start = edge - s * beach
    region = box(*(start if i % 2 == k and (i < 2) == (s > 0) else v for i, v in enumerate(b)))
    a, b, c, d = region.bounds; top = LineString([(a, start), (c, start)] if k else [(start, b), (start, d)])
    return NS(region=region, top=top, fall=lambda *at: -round(below * min(1, max(0, (at[k] - start) * s / beach)), 1) or 0,
              data=dict(side=q['side'], start=start, edge=edge, beach=beach, below=below, depth=q.get('depth', 2500), color=q.get('color', GROUNDS['water'][1]), sand=o.get('ground_color', GROUNDS['sand'][1]) if o.get('ground') == 'sand' else GROUNDS['sand'][1], polys=rings(region)))


def reach(cells, nx, ny, start):
    """The free cells that can be reached on foot."""
    free, seen = cells.reshape(ny, nx), np.zeros((ny, nx), bool)
    if not cells[start]: return seen.ravel()
    seen[start // nx, start % nx] = True
    while True:                                             # grow along rows and columns until nothing is added
        old = seen.sum()
        for axis in (0, 1):
            for way in (1, -1):
                s, f = (np.flip(v, axis) if way < 0 else v for v in (seen, free))
                s = np.moveaxis(s, axis, 0); f = np.moveaxis(f, axis, 0)
                for i in range(1, s.shape[0]): s[i] |= s[i - 1] & f[i]
        if seen.sum() == old: return seen.ravel()


def scatter(bed, step=420, most=500):
    """Where the flowers of the beds stand, always the same for the same bed."""
    out = []
    for g in flat(bed.buffer(-120)):
        a, b, c, d = g.bounds
        n = max(step, math.sqrt((c - a) * (d - b) / most))
        for i in range(int((c - a) / n) + 1):
            for j in range(int((d - b) / n) + 1):
                k = math.sin(i * 127.1 + j * 311.7) * 43758.5453
                x, y = a + (i + .5 + .5 * (k % 1 - .5)) * n, b + (j + .5 + .5 * (k * 7 % 1 - .5)) * n
                if len(out) < most and g.contains(Point(x, y)): out.append([round(x), round(y), round(250 + 350 * (k * 13 % 1)), int(k * 31 % 5)])
    return out

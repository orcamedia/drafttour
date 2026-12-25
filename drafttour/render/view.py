"""Where the camera stands for the picture of a room, and where it looks.

A photographer backs into a corner: from there most of the room is in the picture. So every free spot of the room is
tried with every direction, and the one that shows the most of the floor, the furniture and the windows is taken.
"""
import math

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from ..model import CELL

EYE = 1250                                                 # the camera above the floor, mm. Lower than the eye, so that table tops show
SENSOR = 36                                                # the width a lens is given for, mm
SHIFT = -.06                                               # the lens is moved down, not tilted: more floor than ceiling, and walls stay upright
LENS = 12, 50                                              # the shortest and the longest lens a plan can ask for
STEP = 150                                                 # the room is judged at points this far apart
TURNS = 48                                                 # directions tried at each spot
NEAR = 1000                                                # furniture closer than this fills the front of the picture
SPOTS = 200                                                # at most this many places are tried
BEYOND = 450                                               # the rest of the floor is judged at points this far apart
SLICES = 96                                                # the directions round a spot, to tell what stands close


def lens_for(room):
    """A wide lens in a small room: 17 mm in a bathroom, 24 mm from a room of four metres on."""
    return float(np.interp(math.sqrt(room.U.area) / 1000, [2.2, 4], [17, 24]))


def leaves(floor):
    """The door leaves as they stand open, as lines on the plan."""
    return [LineString([put(*q['h']), put(*(h + v * q['w'] for h, v in zip(q['h'], q['open'])))])
            for o in floor.doors for put in (o.pose.out if o.pose else lambda x, d: (x, d),) for q in o.leaves]


def free_spots(floor, room):
    """The middles of the walking grid's free cells inside the room, away from door leaves that stand open."""
    cells = np.repeat(np.arange(len(floor.runs)) % 2 == 1, floor.runs)
    k = np.flatnonzero(cells)
    spots = np.column_stack([(k % floor.nx + .5) * CELL, (k // floor.nx + .5) * CELL])
    spots = spots[shapely.contains_xy(room.U, spots[:, 0], spots[:, 1])]
    if leaves(floor) and len(spots):
        swing = unary_union(leaves(floor)).buffer(350)
        clear = spots[~shapely.contains_xy(swing, spots[:, 0], spots[:, 1])]
        if len(clear): spots = clear
    return spots


def subject(floor, room):
    """Points of what the picture should show, each with a weight, and which of them are furniture."""
    a, b, c, d = room.U.bounds
    step = max(STEP, math.sqrt(room.U.area / 600))         # a large room is judged at 600 points too
    xs, ds = np.meshgrid(np.arange(a + step / 2, c, step), np.arange(b + step / 2, d, step))
    points = np.column_stack([xs.ravel(), ds.ravel()])
    points = points[shapely.contains_xy(room.U, points[:, 0], points[:, 1])]
    things = [i.area for i in floor.items if i.hang is None and i.area.representative_point().within(room.U)]
    stuff = shapely.contains_xy(unary_union(things), points[:, 0], points[:, 1]) if things and len(points) else np.zeros(len(points), bool)
    weights = np.where(stuff, 3., 1.)
    # glass to the outside is worth a fifth of the room: a picture with the window in it has the light and the view
    near = room.U.buffer(400)
    glass = [LineString([o.at[:2], o.at[2:]]) for o in floor.windows if not o.pose]
    glass += [LineString([o.at[:2], o.at[2:]]) for o in floor.doors if not o.pose and any(q.get('glass') for q in o.leaves)]
    panes = [g.interpolate(t, normalized=True) for g in glass if g.intersects(near) for t in np.linspace(.1, .9, 5)]
    if panes and len(points):
        points = np.concatenate([points, [[p.x, p.y] for p in panes]])
        weights = np.concatenate([weights, np.full(len(panes), .2 * weights.sum() / len(panes))])
    # the rest of the floor counts a little. It decides in an entry or a passage, where there is next to nothing of its own to show
    a, b, c, d = floor.shell.bounds
    xs, ds = np.meshgrid(np.arange(a + BEYOND / 2, c, BEYOND), np.arange(b + BEYOND / 2, d, BEYOND))
    rest = np.column_stack([xs.ravel(), ds.ravel()])
    rest = rest[shapely.contains_xy(floor.shell, rest[:, 0], rest[:, 1]) & ~shapely.contains_xy(room.U, rest[:, 0], rest[:, 1])]
    points, weights = np.concatenate([points, rest]), np.concatenate([weights, np.full(len(rest), .1)])
    return points, weights, np.concatenate([stuff, np.zeros(len(points) - len(stuff), bool)])


def compose(floor, room, lens=None, at=None, look=None):
    """(where the camera stands, a point it looks at), both on the plan in mm. at and look are kept when given."""
    half = math.atan(SENSOR / 2 / (lens or lens_for(room))) * .94       # a little inside the edge of the picture
    spots = np.array([at], float) if at else free_spots(floor, room)
    points, weights, stuff = subject(floor, room)
    if not len(spots) or not len(points):
        spot = list(at or room.stand)
        return spot, list(look or room.look or [spot[0], spot[1] - 1000])
    if len(spots) > SPOTS: spots = spots[::len(spots) // SPOTS + 1]
    to = points[None] - spots[:, None]
    far, angle = np.hypot(to[..., 0], to[..., 1]), np.arctan2(to[..., 1], to[..., 0])
    # what a wall hides, or a column, or a door that stands open, is not in the picture. Door and window openings are seen through
    solid = [floor.wall_shape] + [box(x - w / 2, d - l / 2, x + w / 2, d + l / 2) for x, d, w, l in floor.columns] + [l.buffer(25) for l in leaves(floor)]
    reach = floor.shell.buffer(200).difference(unary_union(solid))
    shapely.prepare(reach)
    ends = np.stack([np.broadcast_to(spots[:, None], to.shape), np.broadcast_to(points[None], to.shape)], 2)
    shown = shapely.contains(reach, shapely.linestrings(ends.reshape(-1, 2, 2))).reshape(far.shape) & (far > 600)
    # What stands close to the lens fills the front of the picture: furniture, and above all a door that stands open,
    # a plank across the picture also when it hides little. Counted as the part of the picture's width it takes.
    near = min(NEAR, .35 * math.sqrt(room.U.area))         # in a small room everything is close
    doors = np.array([[p.x, p.y] for l in leaves(floor) for p in (l.interpolate(d) for d in np.arange(0, l.length + 1, 100))], float).reshape(-1, 2)
    by = doors[None] - spots[:, None]
    ways = np.concatenate([np.where((far < near) & stuff, angle, np.nan), np.where(np.hypot(by[..., 0], by[..., 1]) < 2 * near, np.arctan2(by[..., 1], by[..., 0]), np.nan)], 1)
    taken = np.zeros((len(spots), SLICES), bool)
    row, col = np.nonzero(~np.isnan(ways))
    taken[row, ((ways[row, col] + math.pi) / (2 * math.pi) * SLICES).astype(int) % SLICES] = True
    wide = max(1, round(2 * half / (2 * math.pi) * SLICES))

    def clutter(turn):                                     # of each spot: how much of the picture's width is taken
        first = np.round((turn - half + math.pi) / (2 * math.pi) * SLICES).astype(int)
        return np.take_along_axis(taken, (first[:, None] + np.arange(wide)) % SLICES, 1).mean(1)
    # only where it looks is given: each spot faces that point
    turns = [np.arctan2(look[1] - spots[:, 1], look[0] - spots[:, 0])] if look else [np.full(len(spots), k * 2 * math.pi / TURNS) for k in range(TURNS)]
    inside = lambda turn: np.abs((angle - turn[:, None] + math.pi) % (2 * math.pi) - math.pi) < half
    score = np.stack([(inside(t) & shown) @ weights / weights.sum() * (1 - .8 * clutter(t)) for t in turns], 1)     # spots, turns
    s, t = np.unravel_index(np.argmax(score), score.shape)
    spot, turn = [float(spots[s][0]), float(spots[s][1])], float(turns[t][s])
    return spot, list(look) if look else [spot[0] + 1000 * math.cos(turn), spot[1] + 1000 * math.sin(turn)]


def house(m, building, ground, high):
    """Where one stands in the garden to photograph the whole house: (the point and the height of the camera, what it looks at, how far the lens is moved up)."""
    o = m.outside.data
    plot = Polygon(o['plot']); within, street = plot.buffer(-900), plot.buffer(9000, join_style='mitre')
    over = max(1650, (o['fence']['height'] if o['fence'] else 0) + 1100)              # beyond the fence one looks over it, as from a ladder
    wet = unary_union([Polygon(r[0]) for q in o['pools'] if q.get('level') is None for r in q['water']] + [building.buffer(1500)])
    a, b, c, d = building.bounds
    middle, half, corners = building.centroid, math.atan(SENSOR / 2 / 24) * .92, list(building.convex_hull.exterior.coords[:-1])
    panes = [(k.at[0] + k.at[2], k.at[1] + k.at[3]) for f in m.floors for k in f.windows]
    lit = math.hypot(m.sun[0], m.sun[2]) or 1              # the side that the sun is on
    best = None
    for turn in range(0, 360, 5):
        t = math.radians(turn)
        for far in range(4000, 40001, 1000):
            p = Point(middle.x + math.cos(t) * far, middle.y + math.sin(t) * far)
            if not street.contains(p) or wet.contains(p): continue
            out = not within.contains(p)
            if out and plot.contains(p): continue                               # too near the fence
            eye = over if out else 1650
            off = [(math.atan2(y - p.y, x - p.x) - math.atan2(middle.y - p.y, middle.x - p.x) + math.pi) % (2 * math.pi) - math.pi for x, y in corners]
            wide, slant = max(map(abs, off)), abs(math.sin(2 * t))                # slant: a corner of the house shows more than a side does
            sight = LineString([p, middle])
            hidden = sum(max(0, 1 - sight.distance(Point(q['x'], q['d'])) / (q['h'] * .35)) for q in o['plants'] if q['h'] > 1200)
            near = sum(1 for q in o['plants'] if math.dist((q['x'], q['d']), (p.x, p.y)) < q['h'] * .4)
            pool = any(sight.intersects(Polygon(r[0])) for q in o['pools'] for r in q['water'])
            glass = sum(1 for x, y in panes if not LineString([p, (x / 2, y / 2)]).interpolate(-250).within(building)) / max(1, len(panes))
            tall = math.atan((high - ground - eye) / max(500, building.distance(p))) - math.radians(29)      # the roof has to be in the picture too
            sun = (math.cos(t) * m.sun[0] + math.sin(t) * m.sun[2]) / lit
            score = -4 * max(0, wide - half) - .5 * max(0, half * .75 - wide) + .35 * slant - .6 * hidden - .8 * near + .25 * pool + .8 * glass + .3 * sun - 4 * max(0, tall) - .8 * out
            if best is None or score > best[0]: best = score, (p.x, p.y, ground + eye), (middle.x, middle.y), round(min(.13, max(.05, (high - ground - eye) / building.distance(p) * 24 / SENSOR - .25)), 3)
    if best is None:                                       # no garden to stand in: from beside the plot
        best = 0, (c + (c - a) * .6, d + (d - b) * .8 + 6000, ground + 1650), (middle.x, middle.y), .05
    return best[1:]


def above(m, building, ground, high):
    """From the air, with the whole plot in the picture: (the point and the height, what it looks at, how far the camera tilts). It comes from the side where the pools and the terrace are."""
    a, b, c, d = Polygon(m.outside.data['plot']).bounds
    x, y = (a + c) / 2, (b + d) / 2
    stops, called = m.outside.places, {q['name'] for q in m.outside.data['pools']}
    seen = [q['pin'] for q in stops if q['name'] in called] or [q['pin'] for q in stops] or [(x, y + 1)]
    way = math.atan2(sum(p[1] for p in seen) / len(seen) - building.centroid.y, sum(p[0] for p in seen) / len(seen) - building.centroid.x)
    way = math.radians(round((math.degrees(way) - 45) / 90) * 90 + 45)             # over a corner of the plot
    far, down = math.hypot(c - a, d - b) * 1.02 + high, math.radians(38)
    return (x + math.cos(way) * far * math.cos(down), y + math.sin(way) * far * math.cos(down), ground + far * math.sin(down)), (x, y), -down

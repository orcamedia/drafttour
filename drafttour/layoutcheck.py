"""Measure how well a plan works: routes, seats, doors, space in front of things, daylight and exits.

Studio shows it under Check the layout, and the review skill prints it. Everything is measured on the plan. Nothing is a building
permit: the targets are planning guidance. Where they come from is in .agents/skills/drafttour-review/SKILL.md
"""
import base64
import heapq
import io
import math
import re

import numpy as np
from scipy.ndimage import distance_transform_edt, label
import shapely
from shapely.affinity import rotate
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from . import models, openinglist
from .model import posts

CELL = 50
SEATED = 600                                    # from the edge of a desk to the back of someone who sits at it
MOST = 700_000                                  # cells of the grid, on all floors: about 1700 sq m
# mm. Below `low` is a problem, below `good` could be better
TARGETS = dict(
    route=dict(low=900, good=1200),             # the narrowest place on the way to a room, and corridors
    aisle=dict(low=600, good=800),              # the same inside a store or a toilet
    door=dict(low=750, good=800),               # clear width of a doorway
    behind=dict(low=750, good=1050),            # from a desk to what is behind the chair
    pass_seated=dict(low=500, good=750),        # what is left to walk through when everyone sits
    turn=dict(low=1200, good=1500),             # the largest free circle on the floor of a toilet
    front=dict(kitchen=(900, 1100), fridge=(800, 1000), cabinet=(700, 900), shelf=(700, 900), locker=(700, 900), cupboard=(700, 900), wc=(500, 700), basin=(600, 700), shower=(600, 700), tub=(500, 700), sofa=(400, 600)),
    window=dict(good=6000),                     # from a seat to the nearest window it can see
    exit_one_way=dict(good=18000),              # the walk to the way out when there is only one
    area_each=dict(good=6.0),                    # sq m of the workroom for each desk
)
HOME = dict(route=dict(low=700, good=900), door=dict(low=700, good=750), turn=dict(low=900, good=1200), behind=dict(low=700, good=900))      # a plan with beds
WC, MEET, STORE, WET = ('toilet', 'wc', 'bath', 'restroom', 'washroom', 'powder'), ('meeting', 'conference', 'board'), ('stor', 'archive', 'server', 'utility'), ('wc', 'basin', 'shower', 'tub')
HOMELY = ('living', 'lounge', 'bedroom', 'kitchen', 'dining', 'family', 'bath')
# what a finding is about, for the list in Studio
GROUPS = dict(access=('exit', 'route', 'corridor', 'aisle', 'door', 'turn'), daily=('clash', 'pass', 'behind', 'front', 'gap'), more=('daylight', 'privacy', 'density'))
SIZES = re.compile(r'\d+(\.\d+)?(?= (mm|m|sq m|seats?|desks?|of \d+ seats|more)\b)')
CALLED = dict(wc='toilet', basin='washbasin', tub='bathtub', kitchen='worktop')
is_a = lambda room, words: any(w in room.name.lower() for w in words)
LOOSE = 'chair', 'coffee_table', 'plant', 'screen', 'ottoman', 'pouf', 'stool', 'side_table'      # types and models that are moved aside, or meant to stand close
COLOURS = '#e2836f', '#efc468', '#a9cfa1'       # narrow, tight and wide enough
AWAY = {0: (0, 1), 1: (1, 0), 2: (0, -1), 3: (-1, 0)}      # where the front of an item looks


class TooLarge(ValueError):
    pass


def flat(o):
    return o.pose.poly(o.at) if getattr(o, 'pose', None) else box(*o.at)


def heading(i, turn=None):
    x, y = AWAY[i.turn if turn is None else turn % 4]
    a = math.radians(i.angle or 0)
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


class Floor:
    """What stands on one floor, and how much room there is around it."""

    def __init__(self, f):
        self.f = f
        doorways = unary_union([flat(d).buffer(1) if not d.pose else flat(d) for d in f.doors])
        self.walls = unary_union([f.solid_walls.difference(doorways)] + [LineString(q).buffer(1 + p.thickness / 2) for p in f.partitions for q in p.lines]
                                 + [box(x - w / 2, y - d / 2, x + w / 2, y + d / 2) for x, y, w, d in f.columns])
        self.opaque = unary_union([f.solid_walls.difference(unary_union([doorways] + [flat(w) for w in f.windows]))]
                                  + [i.area for i in f.items if i.solid and self.tall(i) > 1500])
        # what stands on the floor. Pendants, wall units and screens on a wall are above it; plants and sofas of a tour do stand there
        self.things = [i for i in f.items if i.type not in ('rug', 'decor') and not i.hang and not i.opts.get('above_floor') and not (i.added and i.type == 'box')]
        holes = [s.hole for s in f.stairs + f.below] + [v.hole for v in f.over] + [q.buffer(1) for q in f.brinks]      # nobody steps over a high edge of the floor
        self.solid = unary_union([self.walls, *holes] + [q for i in self.things for q in posts(i) or [i.area]])      # of a tree only its trunk
        self.nx, self.ny = int(f.width // CELL) + 1, int(f.depth // CELL) + 1
        X, Y = np.meshgrid((np.arange(self.nx) + .5) * CELL, (np.arange(self.ny) + .5) * CELL)
        self.X, self.Y = X, Y
        self.inside = shapely.contains_xy(f.shell.buffer(1), X, Y)
        # The frame of a doorway is measured as a door. For the ways, the wall beside it is left out, so that only what stands there counts
        def wide_open(d):
            a, b, c, e = d.at
            at = (a - 20, b - 600, c + 20, e + 600) if d.v else (a - 600, b - 20, c + 600, e + 20)
            return d.pose.poly(at) if d.pose else box(*at)
        self.frames = unary_union([wide_open(d) for d in f.doors if d.lift is None])
        self.seats = [s for i in self.things for s in self.seats_of(i)]
        people = [s['body'] for s in self.seats]
        self.room, self.busy = self.space(self.solid), self.space(unary_union([self.solid, *people]))      # nobody there, everyone sits
        rest = unary_union([self.walls.difference(self.frames), *holes] + [i.area for i in self.things])
        self.way, self.way_busy = np.where(self.room > 0, self.space(rest), 0), np.where(self.busy > 0, self.space(unary_union([rest, *people])), 0)

    @staticmethod
    def tall(i):
        return i.opts.get('height') or dict(shelf=2000, locker=1800, cupboard=2100, fridge=1800).get(i.type, 0)

    def space(self, solid):
        """The distance from every place on the grid to the nearest thing, in mm."""
        shapely.prepare(solid)
        free = self.inside & ~shapely.contains_xy(solid, self.X, self.Y)
        d = np.zeros(self.X.shape)
        d[free] = shapely.distance(solid, shapely.points(self.X[free], self.Y[free]))
        # the edge of the building is a wall also where the plan draws none
        return np.minimum(d, np.where(free, distance_transform_edt(np.pad(self.inside, 1))[1:-1, 1:-1] * CELL, 0))

    def seats_of(self, i):
        if i.type == 'bench' and i.model: return              # a library bench is to sit on, not to work at
        if i.type == 'desk' or i.type == 'bench':
            n = 1 if i.type == 'desk' else i.opts.get('seats', max(1, round(i.w / 1200)))
            places = [(i.turn, (k + .5) / n - .5) for k in range(n)]
            if n == 1 and i.opts.get('drawers'): places = [(i.turn, dict(left=1, right=-1)[i.opts['drawers']] * 150 / i.w)]
        elif i.type == 'table':
            n = i.opts.get('seats', max(1, round(i.w / 850)))
            places = [(i.turn + t, (k + .5) / n - .5) for t in (0, 2) for k in range(n)]
        else:
            return
        for turn, part in places:
            x, y = heading(i, turn)
            mx, my = i.area.centroid.coords[0]
            cx, cy = mx + part * i.w * y + x * i.l / 2, my - part * i.w * x + y * i.l / 2      # on the edge of the desk
            strip = lambda far, half=290, cx=cx, cy=cy, x=x, y=y: shapely.Polygon([(cx + y * half, cy - x * half), (cx + y * half + x * far, cy - x * half + y * far), (cx - y * half + x * far, cy + x * half + y * far), (cx - y * half, cy + x * half)])
            yield dict(item=i, edge=(cx, cy), way=(x, y), strip=strip, body=strip(SEATED, 250), type=i.type)

    def cell(self, p):
        return min(self.ny - 1, max(0, int(p[1] // CELL))), min(self.nx - 1, max(0, int(p[0] // CELL)))

    def name(self, p):
        for r in self.f.rooms:
            if r.U.buffer(60).contains(Point(p)): return r.name
        return 'a place without a name' if self.f.shell.contains(Point(p)) else 'outside'

    def ways(self, start, space, least=250):
        """From start to every place: how far the nearest thing is at the narrowest place of the widest way there."""
        wide, frm = np.zeros(space.shape), {}
        if not (space >= least).any(): return wide, frm, None
        s = min(zip(*np.nonzero(space >= least)), key=lambda c: math.dist(self.cell(start), c))
        wide[s], heap = space[s], [(-space[s], s)]
        done = np.zeros(space.shape, bool)
        while heap:
            w, c = heapq.heappop(heap)
            if done[c]: continue
            done[c] = True
            for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                n = c[0] + a, c[1] + b
                if not (0 <= n[0] < self.ny and 0 <= n[1] < self.nx) or done[n] or space[n] < least: continue
                v = min(-w, space[n])
                if v > wide[n]: wide[n] = v; frm[n] = c; heapq.heappush(heap, (-v, n))
        return wide, frm, s

    def walk(self, starts, space, least=280):
        """The shortest walk to the nearest of the starts: its length in mm, and the next cell on it."""
        far, frm, heap = np.full(space.shape, np.inf), {}, []
        open_ = np.argwhere(space >= least)
        if not len(open_): return far, frm
        for p in starts:
            c = tuple(open_[np.argmin(((open_ - self.cell(p)) ** 2).sum(1))])
            far[c] = 0; heap.append((0, c))
        while heap:
            d, c = heapq.heappop(heap)
            if d > far[c]: continue
            for a, b, l in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)):
                n = c[0] + a, c[1] + b
                if 0 <= n[0] < self.ny and 0 <= n[1] < self.nx and space[n] >= least and d + l * CELL < far[n]:
                    far[n] = d + l * CELL; frm[n] = c; heapq.heappush(heap, (far[n], n))
        return far, frm

    def gaps(self, low):
        """Where people squeeze through beside something: [(width, place, what stands on both sides, whether it is the only way)]. Only gaps that are narrower than low, and that
        lead from one place with room to stand to another, with no better way within 2.5 m."""
        out, near = [], int(2500 // CELL)
        free = self.way >= low / 2
        whole, _ = label(free, np.ones((3, 3))); size = np.bincount(whole.ravel()) * CELL ** 2 / 1e6
        blocks = [(i, i.area) for i in self.things] + [(None, self.walls)]
        for i in self.things:
            if loose(i): continue
            c = i.area.centroid
            for turn in range(4):
                x, y = heading(i, turn)
                long, half = (i.l, i.w) if turn % 2 == i.turn % 2 else (i.w, i.l)
                sees = []                                   # what is across from this side, at five places along it
                for part in (-.4, -.2, 0, .2, .4):
                    a = c.x + x * (long / 2 + 1) + y * part * half, c.y + y * (long / 2 + 1) - x * part * half
                    ray = LineString([a, (a[0] + x * low, a[1] + y * low)])
                    hits = [(Point(a).distance(ray.intersection(g)) + 1, k) for k, (o, g) in enumerate(blocks) if o is not i and ray.intersects(g)]
                    if hits: sees.append((*min(hits), a))
                if not sees: continue
                width, k, a = min(sees)
                other = blocks[k][0]
                if not 250 <= width < low - 10 or other is not None and loose(other): continue
                at = a[0] + x * width / 2, a[1] + y * width / 2
                r, s = self.cell(at)
                top, left = max(0, r - near), max(0, s - near)
                parts, _ = label(free[top:r + near + 1, left:s + near + 1], np.ones((3, 3)))
                def beyond(way):                            # the first place with room to stand, along the gap or a step aside at its end
                    for far in range(0, int(half) + 900, CELL):
                        for side in (0, -1, 1):
                            for step in range(0, 650 if side else CELL, CELL):
                                q, t = self.cell((at[0] + y * way * far + x * side * step, at[1] - x * way * far + y * side * step))
                                if self.way[q, t] < 100:
                                    if not step: return 0, 0
                                    break
                                if 0 <= q - top < parts.shape[0] and 0 <= t - left < parts.shape[1] and parts[q - top, t - left]: return parts[q - top, t - left], whole[q, t]
                    return 0, 0
                (one, a1), (two, a2) = beyond(1), beyond(-1)
                if not one or not two or one == two or min(size[a1], size[a2]) < 1 or any(math.dist(at, o[1]) < 600 for o in out): continue
                out.append((width, at, [i] + [other] * (other is not None), a1 != a2))
        return out

    def best(self, grid, r, pick=max):
        """The best value of a grid on the floor of a room."""
        inside = shapely.contains_xy(r.U, self.X, self.Y)
        v = grid[inside]
        return pick(v) if len(v) else 0


def is_home(m):
    """A plan with a bed, or with rooms of a home and no more than a desk or two."""
    items = [i.type for f in m.floors for i in f.items]
    return 'bed' in items or sum(k in ('desk', 'bench') for k in items) < 3 and any(is_a(r, HOMELY) for f in m.floors for r in f.rooms)


def review(m, visitors=None, targets=None, home=None):
    """What is measured, and the findings: dicts with level (problem, better, note), kind, text, fix, mm, good, at, floor, level of
    the floor, and ids: what it is about, as the editor names it, such as items-3. home: whether to judge it as one, or None to tell from the plan."""
    if home is None: home = is_home(m)
    if sum((f.width // CELL + 1) * (f.depth // CELL + 1) for f in m.floors) > MOST: raise TooLarge('This plan is too large to check at once.')
    T = {k: {**v, **(HOME.get(k, {}) if home else {}), **(targets or {}).get(k, {})} for k, v in TARGETS.items()}
    out, facts = [], dict(name=m.name, home=home, targets=T, warnings=list(m.warnings), floors=[])

    def say(level, kind, text, at=None, mm=None, good=None, floor=None, fix='', ids=(), about=None):
        text = text[:1].upper() + text[1:]
        if not ids and any((o['kind'], o['text'], o['story']) == (kind, text, story) for o in out): return      # the same place, met twice
        out.append(dict(level=level, kind=kind, group=next(g for g, kinds in GROUPS.items() if kind in kinds), text=text, fix=fix, at=[round(v) for v in at] if at else None,
                        mm=None if mm is None else round(mm), good=good, floor=floor, story=story, ids=[i for i in ids if i], key=about or text))

    def rate(kind, mm, t, text, at, title, fix='', ids=(), about=None):
        """fix: what helps. {more} in it is how much is missing."""
        level = 'problem' if mm < t.get('low', 0) - 10 else 'better' if mm < t['good'] - 10 else None
        if level: say(level, kind, text, at, mm, t['good'], title, fix.replace('{more}', f'{math.ceil((t["good"] - mm) / 10) * 10:g} mm'), ids, about)

    for story, f in enumerate(m.floors):
        n = story
        q = Floor(f)
        tag = {id(i): f'items-{k}' for k, i in enumerate(f.items)}
        title = f.title if len(m.floors) > 1 else None
        fact = dict(title=f.title, rooms={}, seats=[], doors=[])
        facts['floors'].append(fact)
        def leads_out(d):
            if d.lift is not None: return False
            a, b, c, e = d.at
            sides = ((a - 300, (b + e) / 2), (c + 300, (b + e) / 2)) if d.v else (((a + c) / 2, b - 300), ((a + c) / 2, e + 300))
            return sum(f.shell.contains(Point(d.pose.out(*p) if d.pose else p)) for p in sides) == 1
        outer = [d for d in f.doors if leads_out(d)]
        exits = [flat(d).centroid.coords[0] for d in outer] if n == 0 else [s.foot for s in getattr(f, 'below', [])] or [m.start['at']]
        start = m.start['at'] if n == 0 else (f.below[0].head if f.below else f.start['at'])
        if n and f.below: exits = [s.head for s in f.below]
        exits = exits or [start]

        # ---- things that stand in a wall, a column or each other
        for n1, i in enumerate(q.things):
            if i.added: continue
            over = i.area.buffer(-5).intersection(q.walls)
            deep = min(over.bounds[2] - over.bounds[0], over.bounds[3] - over.bounds[1]) + 5 if not over.is_empty else 0
            if over.area > 5000 and deep > 30: say('problem', 'clash', f'{called(i)} in {q.name(i.area.centroid.coords[0])} stands {deep:.0f} mm deep in a wall or column', over.centroid.coords[0], floor=title, fix='Drag it free of the wall.', ids=[tag[id(i)]])
            for o in q.things[n1 + 1:]:
                pair = {i.type, o.type}
                if 'chair' in pair and (pair & {'kitchen', 'bar', 'table', 'desk', 'bench'} or any(map(to_sit_at, (i, o)))): continue      # chairs go under the table, stools under the worktop
                if 'screen' in pair and pair & {'cabinet', 'desk', 'bench', 'table', 'shelf'}: continue      # stands on it
                if not o.added and o.type != 'box' and i.type != 'box' and i.area.intersection(o.area).area > 2e4: say('problem', 'clash', f'{called(i)} and {called(o)} overlap in {q.name(i.area.centroid.coords[0])}', i.area.intersection(o.area).centroid.coords[0], floor=title, fix='Drag them apart.', ids=[tag[id(i)], tag[id(o)]])

        # ---- doorways
        marks = {id(o): mark for mark, _, o in openinglist.openings(f)}
        for i, d in enumerate(f.doors):
            if d.lift is not None: continue
            c = flat(d).centroid.coords[0]
            clear = d.at[3] - d.at[1] if d.v else d.at[2] - d.at[0]
            if not d.slide and not d.fold: clear -= 40                       # the leaf stands in the opening
            fact['doors'].append(dict(at=[round(v) for v in c], clear=round(clear)))
            a, b = (q.name(p) for p in openinglist.faces(d))
            rate('door', clear, T['door'], f'{marks[id(d)]} from {a} to {b} is narrow', c, title, f'Make its opening {{more}} wider.', [f'doors-{i}'])

        # ---- corridors: long rooms that people only pass through
        halls = []
        for r in f.rooms:
            box_ = r.U.minimum_rotated_rectangle
            a, b = sorted(math.dist(*k) for k in zip(list(box_.exterior.coords)[:2], list(box_.exterior.coords)[1:3]))
            if b > 2.5 * a and a < 2000 and not is_a(r, WC + STORE) and not any(r.U.contains(Point(s['edge'])) for s in q.seats):
                halls.append(r)
                rate('corridor', a, T['route'], f'{r.name} is narrow over {b / 1000:.1f} m', r.U.centroid.coords[0], title, 'Move one of its walls or partitions {more}.')

        # ---- the way to every room, with everyone on their seat
        for state, grid in (('empty', q.way), ('seated', q.way_busy)):
            wide, frm, s = q.ways(start, grid)
            if state == 'empty': q.wide = wide
            else: q.wide_busy = wide
            seen = {}
            for r in f.rooms:
                inside = shapely.contains_xy(r.U.buffer(-150), q.X, q.Y) & (grid >= 250)
                info = fact['rooms'].setdefault(r.name, dict(area=round(r.U.area / 1e6, 1)))
                if not (inside & (wide > 0)).any():
                    if state == 'empty': say('problem', 'route', f'{r.name} cannot be reached', r.pin, floor=title, fix='Check that a door or an opening leads there, and that nothing stands in it.')
                    elif info.get('route'): say('problem', 'route', f'{r.name} cannot be reached while people sit at their desks', r.pin, floor=title, fix='Leave a way past the chairs.')
                    continue
                c = max(map(tuple, np.argwhere(inside & (wide > 0))), key=lambda c: (min(wide[c], 1500), -math.dist(c, q.cell(r.pin))))
                trail, w = [c], 2 * wide[c]
                while trail[-1] in frm: trail.append(frm[trail[-1]])
                tight = min(trail, key=lambda p: grid[p])
                info['route' if state == 'empty' else 'route_seated'] = round(min(w, 9999))
                if state == 'seated':
                    where = ((tight[1] + .5) * CELL, (tight[0] + .5) * CELL)
                    seen.setdefault((round(where[0] / 700), round(where[1] / 700)), dict(at=where, w=2 * grid[tight], rooms=[]))['rooms'].append(r.name)
                    if is_a(r, [v.lower() for v in visitors] if visitors else MEET):
                        line = LineString([((x + .5) * CELL, (y + .5) * CELL) for y, x in trail]) if len(trail) > 1 else None
                        near = [k for k in q.seats if k['type'] in ('desk', 'bench') and line and line.distance(Point(k['edge'])) < 2500 and not r.U.contains(Point(k['edge'])) and not LineString([k['edge'], line.interpolate(line.project(Point(k['edge'])))]).intersects(q.opaque)]
                        info['desks_passed'] = len(near)
                        if len(near) > 3: say('better', 'privacy', f'Visitors to {r.name} walk past {len(near)} desks', r.pin, floor=title, fix='Put the room nearer the entrance, or a screen beside the way.')
            for v in seen.values():
                room = next((r for r in f.rooms if r.U.buffer(1).contains(Point(v['at']))), None)
                if room in halls: continue                                  # told above, for the corridor
                if room and is_a(room, WC + STORE):                         # inside these nobody has to pass another
                    rate('aisle', v['w'] + CELL / 2, T['aisle'], f'Narrowest place to walk in {room.name}', v['at'], title, 'It needs {more} more.')
                    continue
                rate('route', v['w'] + CELL / 2, T['route'], f'Narrowest place on the way to {listed(v["rooms"])}' + ('' if v['rooms'] == [q.name(v['at'])] else f', in {q.name(v["at"])}'), v['at'], title, 'It needs {more} more. Move what stands beside it, or take something smaller.', about=f'the way through {q.name(v["at"])}')

        # ---- seats
        glass = [flat(w) for w in f.windows]
        for k in q.seats:
            strip = k['strip'](3500)
            own = [i.area.buffer(1) for i in q.things if i.type == 'chair' and i.area.intersects(k['body'])]      # the chair of this seat is not in its way
            back = strip.intersection(q.solid.difference(unary_union([k['item'].area.buffer(1), *own])))
            edge = Point(k['edge'])
            line = LineString([(k['edge'][0] - 9 * k['way'][1], k['edge'][1] + 9 * k['way'][0]), (k['edge'][0] + 9 * k['way'][1], k['edge'][1] - 9 * k['way'][0])])
            depth = min(3500, line.distance(back)) if not back.is_empty else 3500
            facing = [o for o in q.seats if o is not k and o['body'].intersects(strip) and o['way'][0] * k['way'][0] + o['way'][1] * k['way'][1] < -.9]
            if facing: depth = min(depth, min(line.distance(o['item'].area) for o in facing) / 2)      # the space is shared
            around = [q.cell((k['edge'][0] + k['way'][0] * a + k['way'][1] * b, k['edge'][1] + k['way'][1] * a - k['way'][0] * b)) for a in (300, 600, 900) for b in (-900, -600, 600, 900)] + [q.cell((k['edge'][0] + k['way'][0] * (SEATED + 300), k['edge'][1] + k['way'][1] * (SEATED + 300)))]
            get = 2 * max(q.wide_busy[c] for c in around)
            head = k['body'].centroid
            sees = [head.distance(w) for w in glass if not LineString([head, w.centroid]).intersects(q.opaque.difference(k['item'].area))]
            k |= dict(behind=depth, reach=get, window=min(sees) if sees else None, room=q.name(head.coords[0]), at=k['edge'])
            fact['seats'].append(dict(room=k['room'], type=k['type'], at=[round(v) for v in k['edge']], behind=round(depth), reach=round(min(get, 9999)), window=k['window'] and round(k['window'])))
        for room in dict.fromkeys(k['room'] for k in q.seats):
            mine = [k for k in q.seats if k['room'] == room]
            for kind, key, t in (('behind', 'behind', T['behind']), ('pass', 'reach', T['pass_seated'])):
                # a narrow place on the way to the room is told once, for the room
                tight = [k for k in mine if k[key] < t['good'] - 10 and (kind == 'behind' or k[key] < fact['rooms'].get(room, {}).get('route_seated', 0) - 10 or not k[key])]
                if not tight: continue
                least = min(tight, key=lambda k: k[key])
                which, ids = f'{len(tight)} of {len(mine)} seats' if len(mine) > 1 else 'the seat', list(dict.fromkeys(tag[id(k['item'])] for k in sorted(tight, key=lambda k: k[key])))
                if kind == 'behind': rate(kind, least[key], t, f'Little room behind {which} in {room}', least['at'], title, 'Move the desk or table, or what is behind the chair, {more}.', ids)
                elif least[key] < 500:
                    shut = [k for k in tight if k[key] < 500]
                    text = f'{len(shut)} of {len(mine)} seats in {room} can only be reached when someone else moves their chair in' if len(mine) > 1 else f'The seat in {room} can only be reached by moving the chair'
                    say('better' if home or least['type'] == 'table' else 'problem', kind, text, least['at'], floor=title, fix=f'Leave {t["good"]:g} mm behind or beside the chairs, or turn the desks.', ids=ids)
                else: rate(kind, least[key], t, f'Little room to walk past the others to {which} in {room}', least['at'], title, 'Leave {more} more behind or beside the chairs.', ids)
        dark = {}
        for k in q.seats:
            if k['type'] in ('desk', 'bench') and (k['window'] is None or k['window'] > T['window']['good']): dark.setdefault(k['room'], []).append(k)
        for room, g in dark.items(): say('better', 'daylight', f'{len(g)} desk{"s" * (len(g) > 1)} in {room} without a window in sight within {T["window"]["good"] / 1000:g} m', g[0]['at'], floor=title, fix='Move them nearer a window, and tall furniture out of the view.', ids=list(dict.fromkeys(tag[id(k['item'])] for k in g)))

        # ---- room by room
        for r in f.rooms:
            info = fact['rooms'][r.name]
            mine = [s for s in q.seats if r.U.contains(Point(s['at'])) and s['type'] in ('desk', 'bench')]
            info |= dict(desks=len(mine), window_mm=round(sum(max(w.at[2] - w.at[0], w.at[3] - w.at[1]) for w in f.windows if flat(w).buffer(150).intersects(r.U))), circle=round(2 * q.best(q.room, r)))
            if len(mine) > 1 and not home:
                each = r.U.area / 1e6 / len(mine)
                info['area_each'] = round(each, 1)
                if each < T['area_each']['good'] - .05: say('problem' if each < T['area_each'].get('low', 0) else 'better', 'density', f'{r.name}: {each:.1f} sq m for each of {len(mine)} desks, aim for {T["area_each"]["good"]:g}', r.pin, floor=title, fix=f'With this target the room has space for {max(1, int(r.U.area / 1e6 / T["area_each"]["good"]))}.')
            if is_a(r, WC): rate('turn', info['circle'], T['turn'], f'Little floor to turn in {r.name}: the largest free circle', r.pin, title, 'A door that opens outwards, a sliding door or a smaller basin leaves more floor.')

        without = [v for v, i in fact['rooms'].items() if i['desks'] and not i['window_mm']]
        for r in f.rooms:
            if is_a(r, STORE) and fact['rooms'][r.name]['window_mm'] and without:
                say('better', 'daylight', f'{r.name} has {fact["rooms"][r.name]["window_mm"] / 1000:.1f} m of windows, and {", ".join(without)} with desks has none', r.pin, floor=title, fix='A store needs no daylight: the two could change places.')

        # ---- space in front of things that are opened or used
        found = {}
        # a low table belongs in front of a sofa, and of a low cabinet across from it
        low = unary_union([i.area.buffer(2) for i in q.things if home and i.type == 'coffee_table' and not any(w in str(i.model or '') for w in ('dining', 'bistro', 'desk'))])
        for i in q.things:
            t = T['front'].get(i.type)
            if not t: continue
            x, y = heading(i)
            c = i.area.centroid
            half = max(150, i.w / 2 - 60)
            a = (c.x + x * i.l / 2, c.y + y * i.l / 2)
            line = LineString([(a[0] - y * half, a[1] + x * half), (a[0] + y * half, a[1] - x * half)])
            strip = shapely.Polygon([*line.coords, (a[0] + y * half + x * 3000, a[1] - x * half + y * 3000), (a[0] - y * half + x * 3000, a[1] + x * half + y * 3000)])
            hit = strip.intersection(q.solid.difference(i.area.buffer(2)).difference(low))
            # what most of its width has: a corner of something else in front of one end is not in the way
            parts = [line.interpolate(v, normalized=True) for v in (.1, .3, .5, .7, .9)]
            free = sorted(min(3000, LineString([(p.x, p.y), (p.x + x * 3000, p.y + y * 3000)]).intersection(hit).distance(p)) if LineString([(p.x, p.y), (p.x + x * 3000, p.y + y * 3000)]).intersects(hit) else 3000 for p in parts)[2]
            if free < t[1]: found.setdefault((i.type, q.name((a[0] + x * 100, a[1] + y * 100))), []).append((free, a, t, i))
        for (kind, room), g in found.items():
            free, a, t, i = min(g, key=lambda v: v[0])
            if kind in ('shelf', 'cabinet', 'locker') and any(w in room.lower() for w in STORE): t = T['aisle']['low'], T['aisle']['good']
            rate('front', free, dict(low=t[0], good=t[1]), f'Little room in front of the {CALLED.get(kind, kind)} in {room}', a, title, 'Move it, or what stands across from it, {more}.', [tag[id(i)]])

        # ---- between things, where people squeeze through to save a walk
        t = T['aisle']
        for width, at, sides, only in q.gaps(t['low']):
            if any(o['story'] == story and o['at'] and o['kind'] in ('route', 'aisle', 'front', 'behind', 'corridor') and math.dist(o['at'], at) < 900 for o in out): continue      # told above
            what = f'the {called(sides[0])} and the {called(sides[1])}' if len(sides) > 1 else f'the {called(sides[0])} and the wall'
            if len(sides) > 1 and called(sides[0]) == called(sides[1]): what = f'two {called(sides[0])}s'.replace('shelfs', 'shelves')
            text, fix = (f'Part of {q.name(at)} can only be reached between {what}', 'Leave {more} more.') if only else (f'Narrow gap to walk through between {what} in {q.name(at)}', 'Leave {more} more, or close it so that nobody squeezes through.')
            say('problem' if only else 'better', 'gap', text, at, width, t['good'], title, fix.replace('{more}', f'{math.ceil((t["good"] - width) / 10) * 10:g} mm'), [tag[id(i)] for i in sides])

        # ---- the way out
        far, frm = q.walk(exits, q.room)
        c = max(map(tuple, np.argwhere(np.isfinite(far))), key=lambda c: far[c], default=(0, 0))
        trail = [c]
        while trail[-1] in frm: trail.append(frm[trail[-1]])
        trail = [((x + .5) * CELL, (y + .5) * CELL) for y, x in trail]
        block, at, n1, metres = q.solid.buffer(240), trail[0], 0, 0
        shapely.prepare(block)
        while n1 < len(trail) - 1:                          # the grid only knows eight directions: go straight where nothing is in the way
            n2 = next((k for k in range(len(trail) - 1, n1 + 1, -1) if not block.intersects(LineString([trail[n1], trail[k]]))), n1 + 1)
            metres += math.dist(trail[n1], trail[n2]); n1 = n2
        fact |= dict(exits=len(exits), exit_walk=round(metres), desks=sum(s['type'] in ('desk', 'bench') for s in q.seats), seats_all=len(q.seats))
        if len(exits) == 1 and not home:
            say('problem' if metres > T['exit_one_way']['good'] else 'note', 'exit', f'One way out for everyone. The longest walk to it is about {metres / 1000:.0f} m, from {q.name(at)}', at, metres, T['exit_one_way']['good'], title, 'A second way out at the far end makes it shorter. Ask the fire authority what applies to your building.' if metres > T['exit_one_way']['good'] else 'Ask the fire authority what applies to your building.')
        # what a toilet door opens to
        for r in f.rooms:
            if not is_a(r, WC): continue
            for d in f.doors:
                g = flat(d).buffer(250)
                if d.lift is None and g.intersects(r.U):
                    for o in f.rooms:
                        if o is not r and g.intersection(o.U).area > 2e4: info = fact['rooms'][r.name]; info['opens_to'] = o.name
            to = fact['rooms'][r.name].get('opens_to', '')
            if any(w in to.lower() for w in ('pantry', 'kitchen', 'dining')): say('problem', 'privacy', f'{r.name} opens straight into {to}', r.pin, floor=title, fix='A small lobby or a screen in front of its door helps.')
            elif 'lobby' in to.lower() or 'reception' in to.lower(): say('note', 'privacy', f'{r.name} opens straight into {to}, in view of visitors', r.pin, floor=title, fix='A screen in front of its door hides it.')
        fact['_q'] = q
    order = dict(problem=0, better=1, note=2)
    short = lambda o: (o['mm'] or 0) / o['good'] if o['good'] else 1
    out.sort(key=lambda o: (order[o['level']], short(o) if o['kind'] != 'exit' else 0))
    facts['fine'] = fine(facts, out)
    seen = {}
    for o in out:                                           # key: the same finding after a small change, so without its sizes and counts
        key = '|'.join((o['kind'], str(o['story']), SIZES.sub('#', o['key'])))
        seen[key] = seen.get(key, 0) + 1
        o['key'] = key if seen[key] == 1 else f'{key}|{seen[key]}'
    return facts, out


def loose(i):
    return i.type in LOOSE or any(w in str(i.model or '') for w in LOOSE)


def to_sit_at(i):
    """The dining tables of the library and of collections are coffee tables in a plan. A chair goes under one that is as tall as a table."""
    return i.type == 'coffee_table' and i.model in i.files and models.read(i.files[i.model])['size'][1] >= 600


def called(i):
    if i.type == 'box' and isinstance(i.model, str): return re.sub(r'(_\d+)+$', '', i.model).replace('_', ' ')
    return CALLED.get(i.type, i.type).replace('_', ' ')


def listed(names):
    names = list(dict.fromkeys(names))
    return ', '.join(names) if len(names) < 4 else f'{", ".join(names[:3])} and {len(names) - 3} more'


def fine(facts, found):
    """What was measured and is in order, so that a short list of findings says something."""
    T, F, told = facts['targets'], facts['floors'], {o['kind'] for o in found if o['level'] != 'note'}
    seats, doors = [s for f in F for s in f['seats']], [d for f in F for d in f['doors']]
    desks = [s for s in seats if s['type'] != 'table']
    things = [i for f in F for i in f['_q'].things]
    say = [(doors and 'door' not in told, f'Every doorway is at least {T["door"]["good"]:g} mm wide'),
           (any(f['rooms'] for f in F) and not told & {'route', 'corridor', 'aisle'}, f'There is a way of {T["route"]["good"]:g} mm to every room'),
           (things and 'clash' not in told, 'Nothing stands in a wall or in something else'),
           (seats and not told & {'behind', 'pass'}, 'There is room behind every seat, and a way to it'),
           (any(i.type in T['front'] for i in things) and 'front' not in told, 'There is room in front of everything that is opened or used'),
           (any(is_a(r, WC) for f in F for r in f['_q'].f.rooms) and 'turn' not in told, f'There is a circle of {T["turn"]["good"]:g} mm on the floor of every bathroom or toilet'),
           (desks and 'daylight' not in told, 'Every desk has a window in sight')]
    return [text for ok, text in say if ok]


def summary(facts):
    """The measures that say most, as (what, value, kind of value: mm, m or number)."""
    F = facts['floors']
    seats = [s for f in F for s in f['seats']]
    ways = [v['route_seated'] for f in F for v in f['rooms'].values() if v.get('route_seated')]
    out = [('Narrowest way to a room', min(ways), 'mm')] if ways else []
    if any(f['doors'] for f in F): out.append(('Narrowest doorway', min(d['clear'] for f in F for d in f['doors']), 'mm'))
    if seats: out.append(('Tightest behind a chair', min(s['behind'] for s in seats), 'mm'))
    desks = [s for s in seats if s['type'] != 'table']
    if desks: out.append(('Desks', len(desks), ''))
    out.append(('Longest walk to the way out', round(max(f['exit_walk'] for f in F) / 1000, 1), 'm'))
    return out


def widths(q, targets):
    """For every place on the grid, with everyone on their seat: 0 not free, 1 below the low target for a route, 2 below the good one, 3 as wide as that."""
    # the widest thing that fits over each place: the way is as wide as the largest circle that covers it
    fits = lambda width: distance_transform_edt(q.way_busy < width / 2) * CELL <= width / 2 + CELL
    good, low = fits(targets['route']['good']), fits(targets['route']['low'])
    return np.where(q.busy > 0, np.where(good, 3, np.where(low, 2, 1)), 0).astype(np.uint8)


def floor_image(q, targets):
    """widths() as a small picture that lies over the plan from its top left: (data address, width, depth in mm)."""
    from PIL import Image
    im = Image.fromarray(widths(q, targets), 'P')
    im.putpalette([v for c in ('#000000', *COLOURS) for v in bytes.fromhex(c[1:])])
    out = io.BytesIO(); im.save(out, 'PNG', transparency=0, optimize=True)
    return 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode(), q.nx * CELL, q.ny * CELL


def view(m, visitors=None, home=None):
    """What Studio shows: the findings, what is in order, the measures, and the floor of every storey coloured by how wide the ways are."""
    facts, found = review(m, visitors, home=home)
    return dict(home=facts['home'], findings=sorted(found, key=lambda o: list(GROUPS).index(o['group'])), fine=facts['fine'], measures=summary(facts), targets=dict(low=facts['targets']['route']['low'], good=facts['targets']['route']['good']),
                floors=[floor_image(f['_q'], facts['targets']) for f in facts['floors']])


def picture(facts, found, path):
    """The plan coloured by how wide the ways are, with the findings numbered."""
    from PIL import Image, ImageDraw, ImageFont
    k = .1
    for n, fact in enumerate(facts['floors']):
        q = fact['_q']; f = q.f
        w, h = int(f.width * k) + 40, int(f.depth * k) + 40
        im = Image.new('RGB', (w, h), '#f8f7f4'); d = ImageDraw.Draw(im)
        P = lambda c: [(20 + x * k, 20 + y * k) for x, y in c]
        s = CELL * k
        grid = widths(q, facts['targets'])
        for y, x in np.argwhere(grid > 0):
            d.rectangle([20 + x * s, 20 + y * s, 20 + (x + 1) * s, 20 + (y + 1) * s], fill=COLOURS[grid[y, x] - 1])
        parts = lambda g: [p for p in getattr(g, 'geoms', [g]) if p.geom_type == 'Polygon']
        for i in q.things: [d.polygon(P(p.exterior.coords), fill='#fffdf8', outline='#6c6760') for p in parts(i.area)]
        for t in q.seats: d.polygon(P(t['body'].exterior.coords), fill='#d8cfc3', outline='#6c6760')
        for g in parts(q.walls):
            d.polygon(P(g.exterior.coords), fill='#1d1b19')
        for o in f.windows: d.polygon(P(flat(o).exterior.coords), fill='#7fb2c9')
        try: font = ImageFont.truetype('Arial.ttf', 17)
        except OSError: font = ImageFont.load_default(17)
        for j, o in enumerate(found, 1):
            if o['at'] and (o['floor'] in (None, f.title)):
                (x, y), = P([o['at']]); c = dict(problem='#a3261b', better='#8a5a12', note='#4b5a66')[o['level']]
                d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=c, outline='white', width=2); d.text((x, y), str(j), fill='white', font=font, anchor='mm')
        im.save(path if len(facts['floors']) == 1 else path.with_name(f'{path.stem}-{n + 1}{path.suffix}'))

"""Measure how well a DraftTour plan works: routes, seats, doors, space in front of things, daylight and exits.

    review.py plan.yaml                       print the findings, most serious first
    review.py a.yaml b.yaml c.yaml            compare layouts side by side
    options: --home DIR  --out DIR (picture and JSON)  --visitors ROOM  --targets targets.yaml

Everything is measured on the plan. Nothing is a building permit: targets are planning guidance.
"""
import argparse
import heapq
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import distance_transform_edt
import shapely
from shapely.affinity import rotate
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from drafttour import model

CELL = 50
SEATED = 600                                    # from the edge of a desk to the back of someone who sits at it
# mm. Below `low` is a problem, below `good` could be better. Where they come from is in SKILL.md
TARGETS = dict(
    route=dict(low=900, good=1200),             # the narrowest place on the way to a room, and corridors
    aisle=dict(low=600, good=800),              # the same inside a store or a toilet
    door=dict(low=750, good=800),               # clear width of a doorway
    behind=dict(low=750, good=1050),            # from a desk to what is behind the chair
    pass_seated=dict(low=500, good=750),        # what is left to walk through when everyone sits
    turn=dict(low=1200, good=1500),             # the largest free circle on the floor of a toilet
    front=dict(kitchen=(900, 1100), fridge=(800, 1000), cabinet=(700, 900), shelf=(700, 900), locker=(700, 900), cupboard=(700, 900), wc=(500, 700), basin=(600, 700), shower=(600, 700), sofa=(400, 600)),
    window=dict(good=6000),                     # from a seat to the nearest window it can see
    exit_one_way=dict(good=18000),              # the walk to the way out when there is only one
    area_each=dict(good=6.0),                    # sq m of the workroom for each desk
)
HOME = dict(route=dict(low=700, good=900), door=dict(low=700, good=750), turn=dict(low=900, good=1200), behind=dict(low=700, good=900))      # a plan with beds
WC, MEET, STORE, WET = ('toilet', 'wc', 'bath', 'restroom', 'washroom', 'powder'), ('meeting', 'conference', 'board'), ('stor', 'archive', 'server', 'utility'), ('wc', 'basin', 'shower')
is_a = lambda room, words: any(w in room.name.lower() for w in words)
AWAY = {0: (0, 1), 1: (1, 0), 2: (0, -1), 3: (-1, 0)}      # where the front of an item looks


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
        holes = [s.hole for s in f.stairs + f.below] + [v.hole for v in f.over]
        self.solid = unary_union([self.walls, *holes] + [i.area for i in self.things])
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
        return 'outside the rooms'

    def ways(self, start, space, least=250):
        """From start to every place: how far the nearest thing is at the narrowest place of the widest way there."""
        wide, frm = np.zeros(space.shape), {}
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

    def best(self, grid, r, pick=max):
        """The best value of a grid on the floor of a room."""
        inside = shapely.contains_xy(r.U, self.X, self.Y)
        v = grid[inside]
        return pick(v) if len(v) else 0


def review(m, visitors=None, targets=None):
    """What is measured, and the findings: dicts with level (problem, better, note), what, where, mm, good, at."""
    home = any(i.type == 'bed' for f in m.floors for i in f.items)
    T = {k: {**v, **(HOME.get(k, {}) if home else {}), **(targets or {}).get(k, {})} for k, v in TARGETS.items()}
    out, facts = [], dict(name=m.name, home=home, targets=T, warnings=list(m.warnings), floors=[])

    def say(level, kind, text, at=None, mm=None, good=None, floor=None):
        out.append(dict(level=level, kind=kind, text=text, at=[round(v) for v in at] if at else None, mm=None if mm is None else round(mm), good=good, floor=floor))

    def rate(kind, mm, t, text, at, title):
        if mm < t.get('low', 0) - 10: say('problem', kind, text, at, mm, t['good'], title)
        elif mm < t['good'] - 10: say('better', kind, text, at, mm, t['good'], title)

    for n, f in enumerate(m.floors):
        q = Floor(f)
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
            if over.area > 5000: say('problem', 'clash', f'{i.type.capitalize()} in {q.name(i.area.centroid.coords[0])} stands in a wall or column, {min(over.bounds[2] - over.bounds[0], over.bounds[3] - over.bounds[1]) + 5:.0f} deep', over.centroid.coords[0], floor=title)
            for o in q.things[n1 + 1:]:
                if 'chair' in (i.type, o.type) and {i.type, o.type} & {'kitchen', 'bar'}: continue      # stools go under the worktop
                if not o.added and o.type != 'box' and i.type != 'box' and i.area.intersection(o.area).area > 2e4: say('problem', 'clash', f'{i.type.capitalize()} and {o.type} overlap in {q.name(i.area.centroid.coords[0])}', i.area.intersection(o.area).centroid.coords[0], floor=title)

        # ---- doorways
        for i, d in enumerate(f.doors):
            if d.lift is not None: continue
            c = flat(d).centroid.coords[0]
            clear = d.at[3] - d.at[1] if d.v else d.at[2] - d.at[0]
            if not d.slide and not d.fold: clear -= 40                       # the leaf stands in the opening
            fact['doors'].append(dict(at=[round(v) for v in c], clear=round(clear)))
            rate('door', clear, T['door'], f'Door {i + 1}, {q.name((c[0], c[1] - 300))} / {q.name((c[0], c[1] + 300))}' if not d.v else f'Door {i + 1}, {q.name((c[0] - 300, c[1]))} / {q.name((c[0] + 300, c[1]))}', c, title)

        # ---- corridors: long rooms that people only pass through
        halls = []
        for r in f.rooms:
            box_ = r.U.minimum_rotated_rectangle
            a, b = sorted(math.dist(*k) for k in zip(list(box_.exterior.coords)[:2], list(box_.exterior.coords)[1:3]))
            if b > 2.5 * a and a < 2000 and not is_a(r, WC + STORE) and not any(r.U.contains(Point(s['edge'])) for s in q.seats):
                halls.append(r)
                rate('corridor', a, T['route'], f'{r.name} is {a:.0f} wide over {b / 1000:.1f} m', r.U.centroid.coords[0], title)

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
                    if state == 'empty': say('problem', 'route', f'{r.name} cannot be reached', r.pin, 0, T['route']['good'], title)
                    elif info.get('route'): say('problem', 'route', f'{r.name} cannot be reached while people sit at their desks', r.pin, 0, T['route']['good'], title)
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
                        if len(near) > 3: say('better', 'privacy', f'Visitors to {r.name} walk past {len(near)} desks', r.pin, floor=title)
            for v in seen.values():
                room = next((r for r in f.rooms if r.U.buffer(1).contains(Point(v['at']))), None)
                if room in halls: continue                                  # told above, for the corridor
                if room and is_a(room, WC + STORE):                         # inside these nobody has to pass another
                    rate('aisle', v['w'] + CELL / 2, T['aisle'], f'Narrowest place to walk in {room.name}', v['at'], title)
                    continue
                rate('route', v['w'] + CELL / 2, T['route'], f'Narrowest place on the way to {", ".join(v["rooms"])}, in {q.name(v["at"])}', v['at'], title)

        # ---- seats
        glass = [flat(w) for w in f.windows]
        for k in q.seats:
            strip = k['strip'](3500)
            back = strip.intersection(q.solid.difference(k['item'].area.buffer(1)))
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
            for kind, key, t, text in (('behind', 'behind', T['behind'], '{} in {} with less than {} behind the desk or table. The tightest has {}'),
                                       ('pass', 'reach', T['pass_seated'], '{} in {} with less than {} to walk past the others to them. The tightest has {}')):
                # a narrow place on the way to the room is told once, for the room
                tight = [k for k in mine if k[key] < t['good'] - 10 and (kind == 'behind' or k[key] < fact['rooms'].get(room, {}).get('route_seated', 0) - 10 or not k[key])]
                if not tight: continue
                least = min(tight, key=lambda k: k[key])
                if kind == 'pass' and least[key] < 500:
                    shut = [k for k in tight if k[key] < 500]
                    say('better' if home or least['type'] == 'table' else 'problem', kind, f'{len(shut)} of {len(mine)} seats in {room} can only be reached when someone else moves their chair in', least['at'], floor=title)
                else: rate(kind, least[key], t, text.format(f'{len(tight)} of {len(mine)} seats' if len(mine) > 1 else 'The seat', room, t['good'], f'{least[key]:.0f}'), least['at'], title)
        dark = {}
        for k in q.seats:
            if k['type'] in ('desk', 'bench') and (k['window'] is None or k['window'] > T['window']['good']): dark.setdefault(k['room'], []).append(k)
        for room, g in dark.items(): say('better', 'daylight', f'{len(g)} desk{"s" * (len(g) > 1)} in {room} without a window in sight within {T["window"]["good"] / 1000:g} m', g[0]['at'], floor=title)

        # ---- room by room
        for r in f.rooms:
            info = fact['rooms'][r.name]
            mine = [s for s in q.seats if r.U.contains(Point(s['at'])) and s['type'] in ('desk', 'bench')]
            info |= dict(desks=len(mine), window_mm=round(sum(max(w.at[2] - w.at[0], w.at[3] - w.at[1]) for w in f.windows if flat(w).buffer(150).intersects(r.U))), circle=round(2 * q.best(q.room, r)))
            if len(mine) > 1 and not home:
                each = r.U.area / 1e6 / len(mine)
                info['area_each'] = round(each, 1)
                if each < T['area_each']['good'] - .05: say('problem' if each < T['area_each'].get('low', 0) else 'better', 'density', f'{r.name}: {each:.1f} sq m for each of {len(mine)} desks, aim for {T["area_each"]["good"]:g}', r.pin, floor=title)
            if is_a(r, WC): rate('turn', info['circle'], T['turn'], f'{r.name}: the largest free circle on its floor is {info["circle"]}', r.pin, title)

        without = [v for v, i in fact['rooms'].items() if i['desks'] and not i['window_mm']]
        for r in f.rooms:
            if is_a(r, STORE) and fact['rooms'][r.name]['window_mm'] and without:
                say('better', 'daylight', f'{r.name} has {fact["rooms"][r.name]["window_mm"] / 1000:.1f} m of windows, and {", ".join(without)} with desks has none', r.pin, floor=title)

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
            if free < t[1]: found.setdefault((i.type, q.name((a[0] + x * 100, a[1] + y * 100))), []).append((free, a, t))
        for (kind, room), g in found.items():
            free, a, t = min(g, key=lambda v: v[0])
            if kind in ('shelf', 'cabinet', 'locker') and any(w in room.lower() for w in STORE): t = T['aisle']['low'], T['aisle']['good']
            rate('front', free, dict(low=t[0], good=t[1]), f'{kind.capitalize()} in {room}: {free:.0f} free in front of it', a, title)

        # ---- the way out
        far, frm = q.walk(exits, q.room)
        c = max(map(tuple, np.argwhere(np.isfinite(far))), key=lambda c: far[c])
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
            say('problem' if metres > T['exit_one_way']['good'] else 'note', 'exit', f'One way out for everyone. The longest walk to it is about {metres / 1000:.0f} m, from {q.name(at)}', at, metres, T['exit_one_way']['good'], title)
        # what a toilet door opens to
        for r in f.rooms:
            if not is_a(r, WC): continue
            for d in f.doors:
                g = flat(d).buffer(250)
                if d.lift is None and g.intersects(r.U):
                    for o in f.rooms:
                        if o is not r and g.intersection(o.U).area > 2e4: info = fact['rooms'][r.name]; info['opens_to'] = o.name
            to = fact['rooms'][r.name].get('opens_to', '')
            if any(w in to.lower() for w in ('pantry', 'kitchen', 'dining')): say('problem', 'privacy', f'{r.name} opens straight into {to}', r.pin, floor=title)
            elif 'lobby' in to.lower() or 'reception' in to.lower(): say('note', 'privacy', f'{r.name} opens straight into {to}, in view of visitors', r.pin, floor=title)
        fact['_q'] = q
    order = dict(problem=0, better=1, note=2)
    short = lambda o: (o['mm'] or 0) / o['good'] if o['good'] else 1
    out.sort(key=lambda o: (order[o['level']], short(o) if o['kind'] != 'exit' else 0))
    return facts, out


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
        # the widest thing that fits over each place: the way is as wide as the largest circle that covers it
        fits = lambda width: distance_transform_edt(q.way_busy < width / 2) * CELL <= width / 2 + CELL
        T = facts['targets']['route']; good, low = fits(T['good']), fits(T['low'])
        for y, x in np.argwhere(q.busy > 0):
            d.rectangle([20 + x * s, 20 + y * s, 20 + (x + 1) * s, 20 + (y + 1) * s], fill='#cfe0cb' if good[y, x] else '#f3d9a6' if low[y, x] else '#eab0a6')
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


def table(results):
    """The measures that matter most, one column for each layout."""
    def row(facts, found):
        F = facts['floors']; seats = [s for f in F for s in f['seats']]; desks = [s for s in seats if s['type'] != 'table']
        rooms = {k: v for f in F for k, v in f['rooms'].items()}
        return {'Problems': sum(o['level'] == 'problem' for o in found), 'Could be better': sum(o['level'] == 'better' for o in found), 'Desks': len(desks),
                'Seats at tables': len(seats) - len(desks), 'Narrowest way to a room': min((v.get('route_seated', 0) for v in rooms.values()), default='-'),
                'Tightest behind a chair': min((s['behind'] for s in seats), default='-'), 'Desks without a window in sight': sum(s['window'] is None or s['window'] > facts['targets']['window']['good'] for s in desks),
                'Desks passed by visitors': max((v.get('desks_passed', 0) for v in rooms.values()), default=0), 'Longest walk out, m': round(max(f['exit_walk'] for f in F) / 1000, 1)}
    rows = [row(*r) for r in results]
    names = [r[0]['name'][:26] for r in results]
    print('| | ' + ' | '.join(names) + ' |\n|---|' + '---|' * len(names))
    for key in rows[0]: print(f'| {key} | ' + ' | '.join(str(r[key]) for r in rows) + ' |')


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('plans', nargs='+', type=Path)
    a.add_argument('--home', type=Path, help='the project folder, when a plan is a copy that lies elsewhere')
    a.add_argument('--out', type=Path, help='a folder for a picture and a JSON file of each plan')
    a.add_argument('--visitors', action='append', help='a room visitors go to (part of its name). Otherwise the meeting rooms')
    a.add_argument('--targets', type=Path, help='a YAML file with targets of your own, in the form of TARGETS')
    o = a.parse_args()
    results = []
    try:
        targets = model.read_yaml(o.targets.read_text(encoding='utf-8')) if o.targets else None
        for p in o.plans:
            m = model.load(p, home=o.home)
            results.append(review(m, o.visitors, targets))
            if o.out:
                o.out.mkdir(parents=True, exist_ok=True)
                stem = p.stem if p.stem != 'plan' else p.resolve().parent.name
                picture(*results[-1], o.out / f'{stem}-review.png')
                clean = {**results[-1][0], 'floors': [{k: v for k, v in f.items() if k != '_q'} for f in results[-1][0]['floors']]}
                (o.out / f'{stem}-review.json').write_text(json.dumps(dict(measured=clean, findings=results[-1][1]), indent=1), encoding='utf-8')
    except (OSError, ValueError, model.PlanError) as e:
        a.error(str(e))
    if len(results) > 1: table(results)
    for facts, found in results:
        print(f'\n{facts["name"]}')
        for w in facts['warnings']: print('  check:', w)
        for n, x in enumerate(found, 1):
            print(f'  {n:2} {x["level"]:8} {x["floor"] + ": " if x["floor"] else ""}{x["text"]}' + (f' ({x["mm"]}, aim for {"at most " if x["kind"] == "exit" else ""}{x["good"]})' if x['mm'] is not None and x['good'] else ''))


if __name__ == '__main__':
    main()

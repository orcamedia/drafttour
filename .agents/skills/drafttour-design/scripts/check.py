"""Check the design of kitchens, living, dining, bedrooms, bathrooms and their light in a DraftTour plan.

    check.py plan.yaml                 every room, what to correct first
    check.py plan.yaml --room Kitchen  only rooms with that in their name
    options: --home DIR (where the models are)  --json FILE

It measures proportions and what belongs together: worktop beside the hob, the sofa and its table, rugs, lamps over tables,
both sides of a bed, wardrobes. The review skill measures routes, doors and free floor. It never changes the plan.
"""
import argparse
import json
import math
from pathlib import Path
import sys

from shapely.geometry import Point, Polygon

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from drafttour import cabinets, model, models, wall_finishes  # noqa: E402

# mm: (below the first is a problem, below the second could be better). Where they come from is in SKILL.md
HOB, HOB_FAR, SINK, SINK_FAR = (100, 230), (230, 380), (300, 450), (400, 600)      # worktop beside them: the short side and the long side
FRIDGE, PREP, DISHES = 380, (600, 900), 900
TRIANGLE, LEG = 7900, (1200, 2700)
GAP, REACH = (300, 500), 2700                             # sofa to low table, how far apart people still talk
RUG_TABLE, SEAT, OVER_TABLE = 600, 600, (700, 950)        # rug past a dining table, table edge for each person, table to lamp
BESIDE, HANG, WC_SIDE = (450, 600), 900, (380, 450)       # beside a bed, wardrobe for each sleeper, middle of a toilet to its side
WORKTOP = 'base_unit', 'drawer_unit', 'filler', 'dishwasher', 'washing_machine'
STYLES = 'arc', 'line', 'forge', 'birch', 'reed', 'cove', 'atoll', 'lagoon'
AWAY = {0: (0, 1), 1: (1, 0), 2: (0, -1), 3: (-1, 0)}     # where the front of an item looks


def role(i):
    """What an item is for. Library tables and lamps are told apart by their names."""
    n = str(i.model or '')
    if lamp(i): return 'lamp'
    if i.opts.get('material') == 'screen': return 'screen'
    if i.type == 'sofa': return None if 'daybed' in n else 'sofa'
    if i.type == 'chair': return 'armchair' if any(w in n for w in ('lounge', 'armchair', 'rocking')) else 'stool' if 'stool' in n else 'chair'
    if i.type == 'table' or any(w in n for w in ('dining_table', 'bistro_table')) or n in ('wooden_table', 'round_table'): return 'table'
    if i.type == 'desk' or 'desk' in n: return 'desk'
    if i.type == 'coffee_table': return None if n in ('side_table', 'plant_stand') else 'low table'
    if 'nightstand' in n: return 'nightstand'
    units = [u[0] for u in i.opts.get('units') or []]
    if 'wardrobe' in n or 'wardrobe' in units or i.type == 'cupboard' and not n and not units or i.type == 'cabinet' and 'tall_unit' in units: return 'wardrobe'
    return i.type if i.type in ('rug', 'bed', 'screen', 'wc', 'kitchen', 'fridge', 'bar') else None


def known(i):
    name = str(i.model or '')
    return models.entry(name) or models.LIBRARY.get(name.split('/')[-1]) or {}


def lamp(i):
    if i.type == 'wall_light': return True
    return bool(known(i).get('lampWatts'))


def hangs(i):
    """Whether a lamp comes down from the ceiling, also when the plan says how high it is."""
    return bool(i.hang) or known(i).get('hangs') == 'ceiling'


def heading(i):
    x, y = AWAY[i.turn]; a = math.radians(i.angle or 0)
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


def middle(i):
    return (i.at[0] + i.at[2]) / 2, (i.at[1] + i.at[3]) / 2             # not the centroid: a joined kitchen is L-shaped


def side_strip(i, side, far, along=(0, 1)):
    """The floor beside an item: side -1 or 1, as wide as far, between two parts of its length counted from the back."""
    x, y = heading(i); mx, my = middle(i); px, py = -y * side, x * side
    a, b = (i.l * (p - .5) for p in along)
    at = lambda f, s: (mx + x * f + px * s, my + y * f + py * s)
    return Polygon([at(a, i.w / 2 + 1), at(b, i.w / 2 + 1), at(b, i.w / 2 + far), at(a, i.w / 2 + far)])


def runs(i):
    """Every worktop of a kitchen, from end to end around its corners: lists of dict(name, wide, hob, at)."""
    o = i.opts
    if not o.get('units'): return []
    joined = cabinets.joined(o)
    legs = {q['side']: q for q in (cabinets.legs(i.w, i.l, o) if joined else [dict(side='main', units=o['units'], w=i.w, l=i.l, tall=i.l, x=0, z=0, turn=0)])}
    a = i.turn * math.pi / 2 - math.radians(i.angle or 0); mx, my = middle(i)

    def leg(q):
        x, k = -q['w'] / 2, q['w'] / (sum(u[1] for u in q['units']) or 1)
        for u in q['units']:
            wide = u[1] * k
            X, Z = cabinets.turned(q, x + wide / 2, q['l'] / 2)
            yield dict(name=u[0] or 'gap', wide=wide, hob=cabinets.hob(u), at=(mx + X * math.cos(a) + Z * math.sin(a), my - X * math.sin(a) + Z * math.cos(a)))
            x += wide
    main = list(leg(legs['main']))
    corner = lambda side: [dict(name='corner', wide=cabinets.corner(o, side)[0], hob=False, at=None)]
    if 'left' in legs: main = list(leg(legs['left'])) + corner('left') + main
    if 'right' in legs: main = main + corner('right') + list(leg(legs['right']))
    return [main] + ([list(leg(legs['back']))] if 'back' in legs else [])


def beside(run, n):
    """The free worktop to the left and right of a unit, up to a tall cabinet, a hob, a sink or the end."""
    out = []
    for step in (-1, 1):
        k, free = n + step, 0
        while 0 <= k < len(run) and (run[k]['name'] in (*WORKTOP, 'corner')) and not run[k]['hob']: free += run[k]['wide']; k += step
        out.append(free)
    return out


class Design:
    def __init__(self, f, title=''):
        self.f, self.title, self.found, self.facts = f, title, [], {}
        self.items = [(i, role(i)) for i in f.items]

    def say(self, level, room, text):
        self.found.append(dict(level=level, room=room.name if room else None, text=text, **({'floor': self.title} if self.title else {})))

    def rate(self, room, value, low, good, text, unit='mm'):
        """Say it when value is below good, as a problem when it is below low."""
        if value < good - 5: self.say('problem' if value < low - 5 else 'better', room, f'{text}: {value:.0f} {unit}, aim for {good:g}')

    def of(self, room, *roles):
        return [i for i, r in self.items if r in roles and room.U.buffer(60).contains(Point(middle(i)))]

    def check(self, only=None):
        lit = {r.name: self.lights(r) for r in self.f.rooms}
        for r in self.f.rooms:
            if only and only.lower() not in r.name.lower(): continue
            for part in (self.kitchen, self.living, self.dining, self.sleeping, self.bathroom, self.on_walls): part(r)
            self.light(r, lit)
        if not only: self.whole()
        return self.found

    # ---- kitchens
    def kitchen(self, room):
        kitchens = self.of(room, 'kitchen')
        lines = [run for i in kitchens for run in runs(i)]
        if not lines: return
        hobs, sinks = ([(run, n) for run in lines for n, u in enumerate(run) if test(u)] for test in (lambda u: u['hob'], lambda u: u['name'] == 'sink_unit'))
        fridges = [u['at'] for run in lines for u in run if u['name'] == 'fridge'] + [middle(i) for i in self.of(room, 'fridge')]
        for what, there in (('hob', hobs), ('sink', sinks), ('fridge', fridges)):
            if not there: self.say('better', room, f'The kitchen has no {what}. When it is inside another cabinet, say so in notes')
        for run, n in hobs:
            extra = max(0, (run[n]['wide'] - 590) / 2)
            free = sorted(v + extra for v in beside(run, n))
            self.rate(room, free[0], *HOB, 'Worktop on the short side of the hob')
            self.rate(room, free[1], *HOB_FAR, 'Worktop on the long side of the hob')
        for run, n in sinks:
            free = sorted(v + run[n]['wide'] * .1 for v in beside(run, n))
            self.rate(room, free[0], *SINK, 'Worktop on the short side of the sink')
            self.rate(room, free[1], *SINK_FAR, 'Worktop on the long side of the sink')
            washers = [abs(sum(u['wide'] for u in run[min(k, n) + 1:max(k, n)])) for k, u in enumerate(run) if u['name'] == 'dishwasher']
            if washers and min(washers) > DISHES: self.say('better', room, f'The dishwasher is {min(washers):.0f} mm from the sink, aim for at most {DISHES}')
        longest = max((max(beside(run, n)) for run, n in sinks), default=0)
        islands = [sum(u['wide'] for u in run) for run in lines if not any(u['hob'] or u['name'] == 'sink_unit' for u in run) and all(u['name'] in WORKTOP for u in run)]
        longest = max([longest, *islands])
        if sinks: self.rate(room, longest, *PREP, 'Longest free worktop to prepare food, next to the sink or on an island')
        for run in lines:
            for n, u in enumerate(run):
                if u['name'] != 'fridge': continue
                near = max(beside(run, n))
                across = min((math.dist(u['at'], v['at']) for q in lines for v in q if v['name'] in WORKTOP), default=9e9)
                if near < FRIDGE and across > 1500: self.say('better', room, f'No worktop of {FRIDGE} mm beside the fridge or across from it, to put things down')
        if len(hobs) and len(sinks) and fridges:
            a, b, c = hobs[0][0][hobs[0][1]]['at'], sinks[0][0][sinks[0][1]]['at'], fridges[0]
            legs = dict(zip(('hob to sink', 'sink to fridge', 'fridge to hob'), (math.dist(a, b), math.dist(b, c), math.dist(c, a))))
            self.facts[f'{room.name}: triangle'] = {k: round(v) for k, v in legs.items()}
            if sum(legs.values()) > TRIANGLE: self.say('better', room, f'Hob, sink and fridge are {sum(legs.values()):.0f} mm around, aim for at most {TRIANGLE}')
            one_wall = any({'hob', 'sink_unit', 'fridge'} <= {'hob' if u['hob'] else u['name'] for u in run} and not any(u['name'] == 'corner' for u in run) for run in lines)
            for k, v in legs.items():
                if v > LEG[1] and not (one_wall and v == max(legs.values())): self.say('better', room, f'From {k} is {v:.0f} mm, aim for at most {LEG[1]}')
        for i in kitchens:
            o = i.opts
            rows = [(q.get('units') or [], q.get('above') or []) for q in (o, o.get('left') or {}, o.get('right') or {}) if q]
            if 'island' in o:
                if any(cabinets.hob(u) for u in o['units']) and not o['island'].get('hood'): self.say('better', room, 'The hob of the island has no hood')
                continue
            for units, above in rows:
                x = 0
                for u in units:
                    if cabinets.hob(u):
                        y, hood = 0, False
                        for v in above:
                            is_hood = v[0] == 'cooker_hood' or len(v) > 2 and v[2].get('with') == 'hood'
                            hood |= is_hood and abs(y + v[1] / 2 - x - u[1] / 2) < 150; y += v[1]
                        if not hood: self.say('better', room, 'No hood straight above the hob')
                    x += u[1]
            if any(v[0] == 'wall_unit' for _, above in rows for v in above) and not o.get('under_lights'): self.say('better', room, 'Wall cabinets without under_lights: the worktop lies in their shadow')

    # ---- living rooms
    def living(self, room):
        sofas, tables, rugs, screens = self.of(room, 'sofa'), self.of(room, 'low table'), self.of(room, 'rug'), self.of(room, 'screen')
        for s in sofas:
            near = [t for t in tables if t.area.distance(s.area) < 1200]
            if not near: self.say('better', room, 'A sofa without a low table in reach')
            for t in near[:1]:
                gap = t.area.distance(s.area)
                if not GAP[0] - 5 <= gap <= GAP[1] + 5: self.say('better', room, f'Sofa to low table: {gap:.0f} mm, aim for {GAP[0]} to {GAP[1]}')
                part = max(t.w, t.l) / max(s.w, s.l)
                if not .4 <= part <= .8: self.say('better', room, f'The low table is {part:.0%} of the length of the sofa, aim for half to two thirds')
            if rugs and not any(q.area.intersects(s.area) for q in rugs): self.say('better', room, 'The rug does not reach under the front of the sofa')
            for q in rugs:
                if q.area.intersects(s.area) and max(q.w, q.l) < max(s.w, s.l): self.say('better', room, 'The rug is shorter than the sofa')
            x, y = heading(s); mx, my = middle(s)
            for v in screens[:1] if s is sofas[0] else ():
                dx, dy = middle(v)[0] - mx, middle(v)[1] - my; far = math.hypot(dx, dy) or 1
                if (dx * x + dy * y) / far < math.cos(math.radians(40)): self.say('better', room, 'The sofa does not face the screen')
                diagonal = max(v.w, v.l) / .872; eye = far - s.l / 2
                if not 1.2 * diagonal <= eye <= 2.6 * diagonal: self.say('better', room, f'Sofa to screen: {eye:.0f} mm for a screen of {diagonal / 25.4:.0f} inch, aim for {1.2 * diagonal:.0f} to {2.6 * diagonal:.0f}')
        for c in self.of(room, 'armchair'):
            if sofas and (far := min(c.area.distance(s.area) for s in sofas)) > REACH: self.say('better', room, f'An armchair is {far:.0f} mm from the sofa: too far to talk, aim for at most {REACH}')

    # ---- eating
    def hanging(self, room):
        """(x, y, height of the underside, how far it reaches across the page and down it) of each lamp that hangs in the room."""
        out = [(*middle(i), i.opts.get('above_floor', 0), (i.at[2] - i.at[0], i.at[3] - i.at[1])) for i in self.of(room, 'lamp') if hangs(i)]
        return out + [(*q['at'], q['height'], None) for q in self.f.fittings if q['type'] == 'pendant' and q.get('height') and room.U.buffer(60).contains(Point(q['at']))]

    def dining(self, room):
        if any(w in room.name.lower() for w in ('meeting', 'board', 'conference')): return
        for t in self.of(room, 'table'):
            seats = [c for c in self.of(room, 'chair') if c.area.distance(t.area) < 450]
            n = len(seats) or t.opts.get('seats', 0) * 2
            if not n: continue
            wide, deep = sorted((t.w, t.l), reverse=True)
            round_table = 'round' in str(t.model or '') or 'bistro' in str(t.model or '')
            places = int(math.pi * wide // SEAT) if round_table else 2 * int(wide // SEAT) + (2 if deep >= 750 else 0)
            if n > places: self.say('better', room, f'{n} seats at a table with room for {places}. Allow {SEAT} mm for each person')
            for q in self.of(room, 'rug'):
                if q.area.contains(t.area.centroid) and not q.area.buffer(5).contains(t.area.buffer(RUG_TABLE, join_style=2)): self.say('better', room, f'The rug under the table should reach {RUG_TABLE} mm past it, so that chairs stay on it')
            top = t.opts.get('height') or 750
            over = [q for q in self.hanging(room) if t.area.buffer(100).contains(Point(q[:2]))]
            if not over: self.say('better', room, 'No lamp hangs over the dining table')
            for x, y, low, across in over[:1]:
                if low and not OVER_TABLE[0] - 10 <= low - top <= OVER_TABLE[1] + 10: self.say('better', room, f'The lamp hangs {low - top:.0f} mm above the table, aim for {OVER_TABLE[0]} to {OVER_TABLE[1]}')
                if len(over) == 1 and math.dist((x, y), middle(t)) > 200: self.say('better', room, 'The lamp is not over the middle of the table')
                size = t.at[2] - t.at[0], t.at[3] - t.at[1]
                for a, b in zip(across or (), size):
                    if a > b - 295: self.say('better', room, f'The lamp is {a:.0f} mm over a table of {b:.0f}. Keep it at least 300 smaller'); break

    # ---- bedrooms
    def sleeping(self, room):
        beds = self.of(room, 'bed')
        if not beds: return
        inside = room.U.buffer(1)
        others = [i for i, r in self.items if i.solid and r not in ('rug', 'nightstand') and not i.hang and not i.opts.get('above_floor')]
        for b in beds:
            def free(side):
                blocked = [i.area for i in others if i is not b]
                for far in range(100, 1001, 50):
                    s = side_strip(b, side, far, (.35, 1))
                    if s.difference(inside).area > 5000 or any(s.intersection(o).area > 5000 for o in blocked): return far - 50
                return 1000
            wide = sorted(free(k) for k in (-1, 1))
            double = b.w >= 1350
            self.rate(room, wide[0] if double else wide[1], *BESIDE, 'Free floor beside the bed, ' + ('on its narrow side' if double else 'on its open side'))
            stands = [i for i in self.of(room, 'nightstand', 'low table') + [i for i in self.f.items if i.type == 'box' and 'side_table' in str(i.model or '')] if i.area.distance(b.area) < 500]
            if len(stands) < 1 + double: self.say('better', room, f'{len(stands)} of {1 + double} bedside tables')
        sleepers = sum(2 if b.w >= 1350 else 1 for b in beds)
        stored = sum(max(i.w, i.l) for i in self.of(room, 'wardrobe'))
        if not stored: self.say('better', room, 'No wardrobe in the bedroom. When there is a dressing room, say so in notes')
        else: self.rate(room, stored / sleepers, 450, HANG, 'Wardrobe for each person who sleeps here')
        for i in self.of(room, 'wardrobe'):
            if min(i.w, i.l) < 550: self.say('better', room, f'A wardrobe is {min(i.w, i.l):.0f} mm deep. Clothes on hangers need 580 to 600')

    # ---- bathrooms
    def bathroom(self, room):
        named = lambda *words: any(w in room.name.lower() for w in words)
        bath = named('bath', 'ensuite', 'en-suite', 'shower')
        if bath or named('toilet', 'wc', 'powder'):
            here = [i for i in self.f.items if room.U.buffer(60).contains(Point(middle(i)))]
            basins = [i for i in here if i.type == 'basin' or any(u[0] == 'sink_unit' for u in i.opts.get('units') or [])]
            if not basins: self.say('better', room, 'No washbasin')
            elif not any(i.opts.get('design') == 'vanity' and i.w >= 1000 and i.opts.get('wall_lights') is not False for i in basins) and not any(b.area.distance(i.area) < 700 for b in basins for i in here if lamp(i) and not hangs(i)): self.say('better', room, 'No light at the mirror')
            if bath and not any(w in str(i.model or '') + i.type for i in here for w in ('tub', 'shower')): self.say('better', room, 'No bath or shower that this can recognise. When it is made of tiles and glass, say so in notes')
        for i in self.f.items:
            if i.type != 'shower' or i.model or not room.U.buffer(60).contains(Point(middle(i))): continue
            x, y = heading(i); mx, my = middle(i); back = Point(mx - x * (i.l / 2 + 30), my - y * (i.l / 2 + 30))
            if self.f.solid_walls.distance(back) > 30: self.say('problem', room, 'The shower has no wall behind it, so its taps hang in the air. Its back is across from face')
        for t in self.of(room, 'wc'):
            around = [i.area for i in self.f.items if i is not t and i.solid and not i.hang and i.area.distance(t.area) < 600]
            for side in (-1, 1):
                free = next((far - 5 for far in range(5, 501, 5) if (s := side_strip(t, side, far, (.1, .9))).difference(room.U.buffer(1)).area > 500 or any(s.intersection(o).area > 500 for o in around)), 500)
                self.rate(room, t.w / 2 + free, *WC_SIDE, 'Middle of the toilet to what is beside it')

    # ---- what hangs on a wall
    def on_walls(self, room):
        """Pictures, mirrors and wall lamps in front of the finish of their wall, and not inside it."""
        for i in self.f.items:
            if not (known(i).get('hangs') or i.type == 'wall_light') or hangs(i) or not room.U.buffer(60).contains(Point(middle(i))): continue
            dx, dy = heading(i); x, y = middle(i); deep = (i.area.bounds[2] - i.area.bounds[0]) * abs(dx) + (i.area.bounds[3] - i.area.bounds[1]) * abs(dy); foot = i.opts.get('above_floor') or known(i).get('hangs') or 0; most = 0
            for f in self.f.wall_finishes:
                out = max(wall_finishes.KINDS[f.kind][4], wall_finishes.GLOW if f.glow else 0, wall_finishes.BOARD if f.boards else 0) + wall_finishes.OUT.get(f.kind, 0)
                for x0, y0, x1, y1, low, high in (r[:6] for r in f.runs or ()):
                    gap = (x - x0) * dx + (y - y0) * dy - deep / 2; a, b = sorted((x0 * abs(dy) + y0 * abs(dx), x1 * abs(dy) + y1 * abs(dx))); at = x * abs(dy) + y * abs(dx)
                    if abs((x1 - x0) * dx + (y1 - y0) * dy) < 5 and -deep - 60 < gap < out - 2 and a < at < b and low <= foot < high: most = max(most, out - gap)
            if most > deep / 5: self.say('problem', room, f'{known(i).get("name") or i.model or i.type} hangs {most:.0f} mm inside the finish of its wall. Move it that far into the room')

    # ---- light and the whole home
    def lights(self, room):
        near = room.U.buffer(60)
        spots = [q for q in self.f.fittings if q['type'] in model.LIGHTS]
        at = lambda q: Point(q['at'][:2] if len(q['at']) == 2 else ((q['at'][0] + q['at'][2]) / 2, (q['at'][1] + q['at'][3]) / 2)) if q.get('at') else Point((q['line'][0] + q['line'][2]) / 2, (q['line'][1] + q['line'][3]) / 2)
        low = [i for i in self.of(room, 'lamp') if not hangs(i)]
        return dict(ceiling=sum(near.contains(at(q)) for q in spots) + sum(1 for i in self.of(room, 'lamp') if hangs(i)), low=len(low))

    def light(self, room, lit):
        q = lit[room.name]; self.facts[f'{room.name}: lights'] = q
        if not sum(q.values()):
            if any(sum(v.values()) for v in lit.values()): self.say('better', room, 'No light of its own')
        elif self.of(room, 'sofa', 'bed') and not q['low']: self.say('better', room, 'Only light from the ceiling. Add a floor, table or wall lamp where people sit or read')

    def whole(self):
        used = sorted({s for i in self.f.items for s in STYLES if str(i.model or '').startswith(s + '_')})
        self.facts['library styles'] = used
        if len(used) > 2: self.say('better', None, f'Furniture of {len(used)} library styles on one floor ({", ".join(used)}). Keep to one, with a second for accents')


def check(m, only=None):
    out, facts = [], {}
    for f in m.floors:
        d = Design(f, (f.name or '') if len(m.floors) > 1 else '')
        out += d.check(only); facts[f.level] = d.facts
    return sorted(out, key=lambda o: o['level'] != 'problem'), facts


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('plan', type=Path); p.add_argument('--room'); p.add_argument('--home', type=Path); p.add_argument('--json', type=Path)
    a = p.parse_args()
    try:
        m = model.parse(model.read_yaml(a.plan.read_text(encoding='utf-8')), (a.home / 'plan.yaml') if a.home else a.plan)
    except (OSError, model.PlanError) as e:
        p.error(f'{a.plan} {e}')
    found, facts = check(m, a.room)
    for n, o in enumerate(found, 1): print(f'{n:3} {o["level"]:8} {(o.get("floor") or "") + " " if o.get("floor") else ""}{o["room"] or "Everywhere"}: {o["text"]}')
    if not found: print('Nothing to correct among the things this can measure.')
    print('Not measured: whether something you wanted is missing, colours, lines and gaps, views, pictures and plants. Look at the tour for those.')
    if a.json: a.json.write_text(json.dumps(dict(findings=found, facts=facts), indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()

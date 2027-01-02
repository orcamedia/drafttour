"""Check the design of the garden in a DraftTour plan: ways, terraces, trees, shade, pools and light.

    check.py plan.yaml                 what to correct first, then what the garden is made of
    options: --home DIR (where the models are)  --json FILE

It measures what belongs together outside. The build itself says when something does not fit or nobody can walk to it.
It never changes the plan.
"""
import argparse
import json
import math
from pathlib import Path
import sys

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from drafttour import model, models, outside  # noqa: E402

# mm: (below the first is a problem, below the second could be better). Where they come from is in SKILL.md
WAY, TABLE, BESIDE_POOL = (900, 1200), (600, 900), 1200   # a path to the door, free around a table, dry ground beside water
TREES = (7500, 2500), (12000, 4500), (math.inf, 6000)     # up to this height, a trunk stands this far from a wall
NUTS, LIT, STEP_LIT, VIEW = 1500, 2500, 2500, 1200        # around a coconut palm, a lamp from a seat and from steps, in front of a window
HARD = 'paving', 'decking', 'concrete', 'gravel'
MOST_HARD, KINDS, HEAVY = .6, 12, 300_000                 # part of the garden, sorts of plants in a small one, triangles of all library plants
COVER = 'parasol', 'pergola', 'cabana', 'gazebo'


def shape(polys):
    return unary_union([Polygon(q[0], q[1:]).buffer(0) for q in polys])


def about(i):
    return models.entry(i.model) if isinstance(i.model, str) else {}


def front(o, far):
    """The ground in front of and behind a door or a window, as wide as it is."""
    a, b, c, d = o.at; at = (a - far, b, c + far, d) if o.v else (a, b - far, c, d + far)
    return o.pose.poly(at) if getattr(o, 'pose', None) else box(*at)


def named(i):
    return f'{i.model or ""} {about(i).get("name", "")} {i.type}'.lower()


def place(x, d):
    return f'[{x:.0f}, {d:.0f}]'


def growing(m):
    """Every plant as the same kind of thing, whether it is under plants or a model in items: name, kind, where, height, how far its leaves reach."""
    o, out = m.outside, []
    for q, name in zip(o.data['plants'], o.lists['plants']):
        kind = q['type']; nuts = kind == 'palm' and any(w in (name or '').lower() for w in ('coconut', 'cocos'))
        out.append(dict(name=name or '', title=name or outside.PLANTS[kind][0], kind=kind, at=Point(q['x'], q['d']), high=q['h'], leaves=Point(q['x'], q['d']).buffer(q['h'] * outside.SPREAD[kind]), nuts=nuts, heavy=0, leans=False))
    for i in o.lists['pieces']:
        if i.type != 'plant': continue
        e = about(i); high = i.opts.get('height') or (e.get('size') or [0, 1000])[1]; words = named(i); trunks = model.posts(i); at = unary_union(trunks).centroid if trunks else Point(i.x, i.d)
        kind = 'climber' if 'on_a_wall' in words or ' on a wall' in words or '_wall' in words else 'palm' if 'palm' in words else 'tree' if trunks and high > 2500 else 'shrub'
        out.append(dict(name=e.get('name') or i.model or '', title=e.get('name') or 'Plant', kind=kind, at=at, high=high, leaves=Point(i.x, i.d).buffer(max(i.w, i.l) / 2), nuts='coconut' in words, heavy=e.get('triangles') or 0, leans='leaning' in words))
    return out


def check(m):
    """([finding], {fact: value}). A finding has a level, where it is and a text."""
    found, facts = [], {}
    def say(level, where, text): found.append(dict(level=level, where=where, text=text))
    if not m.outside: say('problem', 'Garden', 'The plan has no outside. Start with outside: {} and the plot.'); return found, facts
    o, d = m.outside, m.outside.data; plot = Polygon(d['plot']); house = Polygon(m.shell.exterior); sea = bool(d.get('sea'))
    areas = [(q, shape(q['polys'])) for q in d['areas']]; steps = [q['foot'] for q in o.lists['steps']]
    hard = unary_union([g for q, g in areas if q['type'] in HARD] + steps); pools = [(q, shape(q['water']), shape(q['edge'])) for q in d['pools'] if q.get('level') is None]
    water = unary_union([w for _, w, _ in pools]); rims = unary_union([e for _, _, e in pools]); walls = unary_union([q['shape'] for q in o.lists['low_walls']])
    plants = growing(m); trees = [p for p in plants if p['kind'] in ('tree', 'pine', 'palm')]; pieces = [i for i in o.lists['pieces'] if i.type != 'plant']
    seats = [i for i in pieces if i.type in ('chair', 'sofa', 'bench')]; tables = [i for i in pieces if i.type == 'table' or any(w in named(i) for w in ('dining_table', 'bistro_table'))]
    lamps = unary_union([Point(q['x'], q['d']) for q in d['lights']] + [w for q, w, _ in pools if q.get('lit')]); garden = plot.difference(house)

    # ways
    doors = [(q, front(q, 0)) for q in m.doors if q.outside]
    for q, g in doors:
        step = front(q, 900).difference(house).intersection(plot)
        if not sea and step.area and step.intersection(hard.union(rims)).area < .6 * step.area: say('better', f'Door at {place(*g.centroid.coords[0])}', 'opens onto soft ground. Put paving, a deck or gravel in front of it, at least as wide as the door and 900 deep.')
    gates = [Point(q['at']) for q in ((m.garden or {}).get('fence') or {}).get('gates', [])]
    if gates and doors:
        def leads(wide):
            way = hard.buffer(1).buffer(-wide / 2 + 5)
            return any(any(p.distance(g) <= wide / 2 + 400 for p in gates) and any(k.distance(g) <= wide / 2 + 400 for _, k in doors) for g in getattr(way, 'geoms', [way]) if not g.is_empty)
        if not leads(WAY[0]): say('problem', 'Way in', f'no paved way of {WAY[0]} leads from a gate to a door.')
        elif not leads(WAY[1]): say('better', 'Way in', f'the way from the gate to the door is narrower than {WAY[1]}, so two people cannot walk beside each other.')

    # terraces
    for t in tables:
        area = t.area; blocks = [house, walls, water] + [i.area for i in pieces if i is not t and i.type != 'chair' and i.solid and not model.posts(i) and not area.intersects(i.area)]
        free = min((area.distance(b) for b in blocks if not b.is_empty), default=math.inf); where = f'Table at {place(t.x, t.d)}'
        if free < TABLE[1]: say('problem' if free < TABLE[0] else 'better', where, f'has {free:.0f} free on one side. Chairs and people need {TABLE[1]} from the edge of the table.')
        if not sea and area.buffer(TABLE[0]).difference(hard).area > .05 * area.buffer(TABLE[0]).area: say('better', where, f'stands partly on soft ground, or its chairs do. Make the terrace reach {TABLE[0]} past it on every side, better {TABLE[1]}.')

    # trees
    for p in trees:
        far = p['at'].distance(house); where = f'{p["title"]} at {place(*p["at"].coords[0])}'; least = next(v for top, v in TREES if p['high'] <= top)
        if p['kind'] == 'palm': least = TREES[0][1]
        if far < least: say('problem' if far < least / 2 else 'better', where, f'stands {far:.0f} from the building. A tree this high needs {least}.')
        if p['nuts']:
            zone = p['leaves'] if p['leans'] else p['at'].buffer(NUTS); under = [i for i in seats + tables if zone.intersects(i.area)]
            if under or zone.intersects(water): say('problem', where, f'drops coconuts and heavy leaves on {"a seat or a table" if under else "the pool"}. Move one of them {NUTS} or more away.')
        if p['leaves'].intersection(water).area > .1 * p['leaves'].area and not p['nuts']: say('better', where, 'hangs over the pool: leaves in the water every day.')
    solid = [p for p in trees if p['kind'] != 'palm']
    for k, p in enumerate(solid):
        for q in solid[k + 1:]:
            need = .6 * (math.sqrt(p['leaves'].area / math.pi) + math.sqrt(q['leaves'].area / math.pi)); gap = p['at'].distance(q['at'])
            if gap < need: say('better', f'{p["title"]} and {q["title"]}', f'stand {gap:.0f} apart at {place(*p["at"].coords[0])} and grow into each other. Give them {need:.0f}.')
    for w in m.windows:
        g = front(w, 0); view = front(w, VIEW).difference(house); sill = (w.sill or 0) + (d['drop'] or 0)
        for p in plants:
            if p['kind'] in ('shrub', 'pine') and p['high'] > sill + 400 and view.area and p['leaves'].intersection(view).area > .25 * view.area: say('better', f'Window at {place(*g.centroid.coords[0])}', f'is covered by {p["title"]}. Choose one that stays under {sill + 300:.0f}, or move it beside the window.')

    # shade, water and light
    roofs = [shape([q for f in d['roof']['faces'] for q in f['polys']])] if d['roof'] else []
    shade = unary_union([p['leaves'] for p in trees] + [i.area for i in pieces if any(w in named(i) for w in COVER)] + roofs)
    sunny = [i for i in seats if not shade.contains(Point(i.x, i.d))]
    if seats and len(sunny) == len(seats): say('better', 'Seats', 'none of them is in the shade. Add a tree, a parasol or a pergola over one group.')
    for q, w, edge in pools:
        line, n = w.exterior if w.geom_type == 'Polygon' else max(w.geoms, key=lambda g: g.area).exterior, 0; rest = hard.union(edge); spots = [line.interpolate(k / 48, normalized=True) for k in range(48)]; around = [line.interpolate((k + .1) / 48, normalized=True) for k in range(48)]
        for a, b in zip(spots, around):
            x, y = b.x - a.x, b.y - a.y; long = math.hypot(x, y) or 1
            for s in (1, -1):
                out = LineString([(a.x + s * y / long * 20, a.y - s * x / long * 20), (a.x + s * y / long * BESIDE_POOL, a.y - s * x / long * BESIDE_POOL)])
                if not out.intersects(w.buffer(-10)): n += out.intersection(rest).length > .9 * out.length; break
        if n < 12 and not sea: say('better', q['name'] or 'Pool', f'has dry, paved ground {BESIDE_POOL} wide along {round(n / .48)} percent of its edge. Give it a side to sit and dry on.')
    if d['lights']:
        dark = [i for i in tables + seats if lamps.distance(i.area) > LIT]
        if dark: say('better', 'Light', f'{len(dark)} of {len(tables + seats)} seats and tables have no garden light within {LIT}, the first at {place(dark[0].x, dark[0].d)}.')
    elif areas or seats or pools: say('better', 'Light', 'the garden has no lights, so at night the windows show black. Add path lights along the ways and a spot beside the best tree.')
    if d['lights'] or not areas:
        for g in steps:
            if lamps.is_empty or lamps.distance(g) > STEP_LIT: say('better', f'Steps at {place(*g.centroid.coords[0])}', f'have no light within {STEP_LIT}.')

    # the whole
    share = hard.intersection(garden).area / garden.area if garden.area else 0; kinds = {p['title'].casefold() for p in plants}; heavy = sum(p['heavy'] for p in plants)
    if share > MOST_HARD and not sea: say('better', 'Ground', f'{share:.0%} of the garden is paved. Rain has to go somewhere and stone gets hot: bring back planting.')
    if len(kinds) > KINDS and garden.area < 400e6: say('better', 'Plants', f'{len(kinds)} different ones in a garden of {garden.area / 1e6:.0f} sq m. Fewer kinds, each repeated, looks calmer.')
    if len(plants) >= 6 and len(kinds) == len(plants): say('better', 'Plants', 'every one is different. Repeat two or three of them in groups of three or five.')
    if nameless := sum(not p['name'] for p in plants): say('better', 'Plants', f'{nameless} have no name. Write name: Frangipani (Plumeria rubra), for the garden schedule.')
    if heavy > HEAVY: say('better', 'Plants', f'the library plants have {heavy:,} triangles together. Above {HEAVY:,} a phone can get slow: use fewer, or the plants under outside for the ones far away.')
    sqm = lambda g: round(g.area / 1e6, 1)
    facts |= {'garden, sq m': sqm(garden), 'paved': f'{share:.0%}', 'pools, sq m': sqm(water), 'flowerbeds, sq m': sqm(unary_union([g for q, g in areas if q['type'] == 'flowerbed'])),
              'under trees': f'{unary_union([p["leaves"] for p in trees]).intersection(garden).area / garden.area:.0%}' if garden.area else '0%', 'plants': len(plants), 'kinds of plants': len(kinds), 'lights': len(d['lights']), 'seats in the shade': f'{len(seats) - len(sunny)} of {len(seats)}', 'triangles of library plants': heavy}
    return sorted(found, key=lambda q: q['level'] != 'problem'), facts


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('plan', type=Path); p.add_argument('--home', type=Path); p.add_argument('--json', type=Path)
    a = p.parse_args()
    try:
        m = model.parse(model.read_yaml(a.plan.read_text(encoding='utf-8')), (a.home / 'plan.yaml') if a.home else a.plan)
    except (OSError, model.PlanError) as e:
        p.error(str(e))
    found, facts = check(m)
    for n, o in enumerate(found, 1): print(f'{n:3} {o["level"]:8} {o["where"]}: {o["text"]}')
    if not found: print('Nothing to correct among the things this can measure.')
    print('\n' + '\n'.join(f'    {k}: {v}' for k, v in facts.items()))
    print('\nNot measured: sun and wind, views, colours, soil and water, railings at high edges, and whether a plant grows there. Look at the tour and read references/planting.md for those.')
    if a.json: a.json.write_text(json.dumps(dict(findings=found, facts=facts), indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()

"""What the editor's own script makes of a garden and a roof, beside what drafttour/outside.py makes of them."""
import json
import math
import random
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from drafttour import outside, pools

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / 'drafttour/editor'
RULES = dict(roofs=outside.ROOFS, wade=outside.WADE, grounds=outside.GROUNDS, forms=pools.FORMS, corners=pools.CORNERS, entries=pools.ENTRIES, fences=outside.FENCES, leaves=outside.LEAVES, gate=outside.GATE, dormers=outside.DORMERS, plants=outside.PLANTS, climb=outside.CLIMB, bloom=outside.BLOOM, lights=outside.LIGHTS, margin=outside.MARGIN, limits=outside.LIMITS, walls=outside.WALLS, timber=outside.TIMBER, post=outside.POST, frame=outside.FRAME, along=outside.ALONG)
shapes = lambda rings: unary_union([Polygon(a, holes).buffer(0) for a, *holes in rings])     # rounded to a tenth of a millimetre, a curve can touch itself
polys = lambda g: [[[list(p) for p in r.coords[:-1]] for r in (q.exterior, *q.interiors)] for q in outside.flat(g)]


TERRACE = dict(name='Terrace house', ceiling=2700, floors=[                             # two floors, with a pool on the roof terrace of the upper one
    dict(name='Ground floor', height=3000, outline=[[0, 0], [10000, 0], [10000, 7000], [0, 7000]],
         walls=[[0, 0, 10000, 200], [0, 6800, 10000, 7000], [0, 0, 200, 7000], [9800, 0, 10000, 7000]],
         doors=[dict(at=[4000, 6800, 5000, 7000], swing='up', hinge='left', outside=True)], windows=[dict(at=[6000, 6800, 9000, 7000], glazed=True)],
         stairs=[dict(at=[300, 2000, 1300, 6000], up='up')], rooms=[dict(name='Living room', rects=[[200, 200, 9800, 6800]])]),
    dict(name='First floor', outline=[[0, 0], [10000, 0], [10000, 7000], [0, 7000]],
         walls=[[0, 0, 5400, 200], [0, 6800, 10000, 7000], [0, 0, 200, 7000], [5200, 0, 5400, 5000], [5200, 4800, 10000, 5000], [9800, 4800, 10000, 7000]],
         doors=[dict(at=[5200, 3400, 5400, 4400], swing='left', hinge='top')],
         rooms=[dict(name='Bedroom', rects=[[200, 200, 5200, 6800]]), dict(name='Bath', rects=[[5200, 5000, 9800, 6800]]), dict(name='Terrace', rects=[[5400, 0, 10000, 4800]], balcony='glass', ceiling='sky')])],
    outside=dict(drop=300, roof=dict(type='hip', pitch=28), pools=[dict(at=[2000, 9500, 8000, 12500], depth=1700, shallow=1000, light=True), dict(at=[6300, 800, 9300, 3000], floor=2, depth=700, edge=250)], fence=dict(type='hedge'),
                 lights=[dict(type='path', at=[1500, 8800]), dict(type='spot', at=[-3000, 9000], height=300)]))


LEVELS = dict(name='Levels', ceiling=2700, outline=[[0, 0], [10000, 0], [10000, 7000], [0, 7000]],      # a terrace as high as the floor, a raised lawn with a bed and a pool, steps and low walls
    walls=[[0, 0, 10000, 200], [0, 6800, 10000, 7000], [0, 0, 200, 7000], [9800, 0, 10000, 7000]],
    doors=[dict(at=[4000, 6800, 5000, 7000], swing='up', hinge='left', outside=True)], windows=[dict(at=[6000, 6800, 9000, 7000], glazed=True)],
    rooms=[dict(name='Living room', rects=[[200, 200, 9800, 6800]])], items=[dict(type='table', at=[7000, 8000, 8200, 9000])],
    outside=dict(drop=600, plot=[-5000, -5000, 16000, 22000], roof=dict(type='hip', pitch=25), fence=dict(type='timber'),
                 areas=[dict(type='paving', at=[-1000, 7000, 9000, 10500], level=600, name='Terrace'), dict(type='grass', at=[-5000, 14000, 8000, 22000], level=450, wall_color='#8f8576', name='Upper lawn'),
                        dict(type='flowerbed', at=[-4500, 20500, 3000, 21500]), dict(type='decking', at=[9000, -4000, 13000, -1000], level=150, name='Deck')],
                 steps=[dict(at=[4000, 10500, 6000, 11700], up='up'), dict(at=[1000, 14000, 2500, 14900], up='down', color='#998877')],
                 low_walls=[dict(at=[-1000, 10500, 3800, 10800]), dict(at=[9000, 7000, 9250, 10500], height=600), dict(shape=[[12000, 12000], [14000, 12500], [13900, 12800], [11900, 12300]], height=500)],
                 pools=[dict(at=[3500, 16500, 7000, 19500])], plants=[dict(type='tree', at=[-3000, 18000]), dict(type='shrub', at=[13000, 15000])],
                 lights=[dict(type='path', at=[2700, 10200]), dict(type='spot', at=[-3000, 17000])]))


def lagoon(**change):
    """A house over water: decks at two heights with steps between them and into the water, and a pool that sticks out over it."""
    own = dict(drop=150, plot=[-9000, -6000, 20000, 24000], ground='water', water_depth=1600, roof=dict(type='hip', cover='thatch', pitch=40, overhang=900),
               areas=[dict(type='decking', at=[-3000, 7000, 11000, 10000]), dict(type='decking', at=[-3000, 10000, 2000, 13000]), dict(type='decking', name='Swim deck', at=[-3000, 16000, 2000, 18500], level=-900)],
               steps=[dict(at=[-2000, 13000, 0, 16000], up='up'), dict(at=[2000, 16500, 5500, 18000], up='left')], pools=[dict(at=[2300, 10300, 10000, 14000], edge=300, overflow=['down'])], lights=[dict(type='path', at=[-2500, 12500])])
    return dict(LEVELS, name='Lagoon', items=[dict(type='table', at=[-2500, 7500, -1300, 8500]), dict(type='box', at=[14000, 12000, 16000, 13000], height=400)], outside=own | change)


def shore(side='down', **change):
    """A house with the sea along one side of its plot, a fence around the rest, a plant and a light on the beach that falls to it, and a table there."""
    x, y = outside.SIDES[side]; at = [5000 + x * 14000, 3500 + y * 13500]
    own = dict(drop=300, plot=[-11000, -12000, 21000, 19000], ground='sand', roof=dict(type='gable', pitch=30), fence=dict(type='timber'), shore=dict(side=side, beach=4000, below=700), areas=[dict(type='paving', at=[0, 7000, 9000, 9500], name='Terrace')],
               plants=[dict(type='palm', at=at)], lights=[dict(type='path', at=[at[0] + 700, at[1] + 700])])
    return dict(LEVELS, name='Shore', items=[dict(type='table', at=[at[0] - 2200, at[1] - 400, at[0] - 1200, at[1] + 400])], outside=own | change)


def timbered(posts=True, **frame):
    """A deck that reaches over the garden on two sides of its house, with a round corner, on posts with a timber frame. One post stands on a raised terrace."""
    raw = tucked(); bend = [[14000 + 2000 * math.sin(math.radians(t)), 7000 + 2000 * math.cos(math.radians(t))] for t in range(90, -1, -10)]
    shape = [[10000, 0], [16000, 0], *[[round(x, 1), round(y, 1)] for x, y in bend], [8000, 9000], [8000, 7000], [10000, 7000]]
    raw['floors'][1].update(outline=shape, rooms=[dict(name='Upper deck', shape=shape, balcony='timber', ceiling='sky')])
    raw['outside'] |= dict(plot=[-5000, -5000, 25000, 15000], areas=[dict(type='decking', at=[10000, 4000, 18000, 6500], level=300)], frame=frame)
    if posts: raw['outside']['posts'] = [dict(at=[15500, 500], foot=500), dict(at=[15500, 5000], width=300, foot=3000, foot_color='#ffffff'), dict(at=[9000, 8500], color='#554433'), dict(at=[20000, 2000]), dict(at=[20000, 8000], height=1200)]
    return raw


def climbed(**frame):
    """The same deck, with stairs that come up through it from the garden."""
    raw = timbered(False, **frame); raw['floors'][0]['stairs'] = [dict(at=[11200, 1500, 15000, 2500], up='right')]
    return raw


def tucked(**roof):
    """A house whose pitched roof lies over its ground floor, with an open deck on the floor above that stands under the gable."""
    ground = dict(LEVELS, items=[]); ground.pop('outside'); ground.pop('name')
    deck = dict(name='Upper', ceiling=2600, outline=[[10000, 0], [14000, 0], [14000, 7000], [10000, 7000]], walls=[], rooms=[dict(name='Upper deck', rects=[[10000, 0, 14000, 7000]], balcony='timber', ceiling='sky')])
    return dict(name='Tucked', floors=[ground | dict(name='Ground'), deck], outside=dict(drop=150, roof=dict(type='gable', ridge='across', pitch=45, overhang=600, overhang_ends=[400, 2500], floor=1) | roof))


def given(m):
    """What the editor hands to outsideShapes(), taken from the plan as Python read it."""
    floors = [dict(shell=polys(f.shell), covered=polys(f.shell.difference(unary_union(f.skies))), outdoor=polys(unary_union([r.U for r in f.rooms if r.outdoor])), holes=polys(unary_union([st.hole for st in f.below])), y=f.elevation, ceil=f.ceiling, lets=[dict(kind='dormer' if q.kind == 'dormer' else 'window', i=q.i, open=True, hole=polys(q.hole), **(dict(tiles=polys(q.tiles)) if q.pieces else {})) for q in f.lets if q.open]) for f in m.floors]
    g, doors = m.floors[0], []
    ring = lambda k: k.pose.poly(k.at) if k.pose else outside.box(*k.at)
    for k in g.doors:
        doors.append(dict(ring=list(ring(k).exterior.coords)[:-1], outside=bool(k.outside), v=bool(k.v), turn=k.pose and math.degrees(math.atan2(k.pose.s, k.pose.c)) or 0, wide=k.at[3] - k.at[1] if k.v else k.at[2] - k.at[0]))
    ways = unary_union([ring(k) for k in g.doors if k.outside or ring(k).buffer(100).intersects(Polygon(g.shell.exterior).exterior)])
    # a shape with a hole is cut in two here, as the editor only has walls and pieces without holes
    blocks, todo = [], outside.flat(g.blocks.difference(ways.buffer(1, join_style='mitre')))
    while todo:
        q = todo.pop()
        if not q.interiors: blocks.append([list(p) for p in q.exterior.coords[:-1]]); continue
        x = q.interiors[0].centroid.x; a, b, c, d = q.bounds
        todo += outside.flat(q.intersection(outside.box(a, b, x, d))) + outside.flat(q.intersection(outside.box(x, b, c, d)))
    return [floors, dict(doors=doors, blocks=blocks, start=m.start['at'])]


def node(code, given=''):
    """What this script prints. It goes through a file: Windows allows no command as long as these scripts."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'run.js'
        path.write_text(code, encoding='utf-8')
        run = subprocess.run(['node', path], input=given, capture_output=True, text=True, encoding='utf-8')
    if run.returncode: raise RuntimeError(run.stderr[-1500:])
    return json.loads(run.stdout)


def javascript(calls):
    """[(the settings, what given() says)] to what the editor's script makes of each, or its message."""
    code = ''.join((EDITOR / name).read_text(encoding='utf-8') + '\n' for name in ('regions.js', 'gardenlevels.js', 'outsideshape.js', 'gardenpools.js', 'garden.js'))
    angles = (EDITOR / 'angles.js').read_text(encoding='utf-8')
    part = lambda start, end: angles[angles.index(start):angles.index(end)]
    code = (f"const DATA={{outsideRules:{json.dumps(RULES)}}},bodyRadius=190,tenth=v=>Math.round(v*10)/10,boxRing=([a,b,c,d])=>[[a,b],[c,b],[c,d],[a,d]];"
            "const bounds=r=>[0,1].map(k=>Math.min(...r.map(p=>p[k]))).concat([0,1].map(k=>Math.max(...r.map(p=>p[k]))));"
            + part('function insideRing', 'const heading') + code
            + "const calls=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(calls.map(([o,f,g])=>{const t=Date.now();try{return {ms:0,...outsideShapes(o,f,g),ms:Date.now()-t};}catch(e){return {error:e.message,stack:e.stack};}})));")
    return node(code, json.dumps(calls))


def cells(g):
    out, at = np.zeros(g['nx'] * g['ny'], bool), 0
    for k, n in enumerate(g['runs']):
        out[at:at + n] = k % 2; at += n
    return out


def apart(a, b, seed=1):
    """Everything in which the data of two outsides differ, as lines of text. a: from Python, b: from JavaScript."""
    out = []
    def same(what, x, y, far=0):
        if (abs(x - y) > far) if isinstance(x, (int, float)) and isinstance(y, (int, float)) else x != y: out.append(f'{what}: {str(x)[:90]} and {str(y)[:90]}')
    def shape(what, x, y, most=3000):                      # sq mm that lie in only one of them, on top of a hair along the edges
        x, y = shapes(x), shapes(y); off = x.symmetric_difference(y)
        if off.buffer(-1).area > most: out.append(f'{what}: {off.area:.0f} sq mm apart, of {x.area:.0f}')
    for k in ('name', 'drop', 'bounds', 'walls', 'plants', 'lights'): same(k, a[k], b[k])
    same('the posts', a.get('posts'), b.get('posts')); same('number of frames', len(a.get('frames', [])), len(b.get('frames', [])))
    for p, q in zip(a.get('frames', []), b.get('frames', [])):
        for k in ('y', 'top', 'h', 'color'): same('frame ' + k, p[k], q[k])
        for k in ('under', 'edge', 'beams'): shape('frame ' + k, p[k], q[k])
        same('number of beams', len(p['beams']), len(q['beams']))
    same('top', a['top'], b['top'], .1)
    same('the sea', {k: v for k, v in a.get('sea', {}).items() if k != 'house'}, {k: v for k, v in b.get('sea', {}).items() if k != 'house'})
    same('the shore', *({k: v for k, v in q.get('shore', {}).items() if k != 'polys'} for q in (a, b)))
    if 'shore' in a and 'shore' in b: shape('the beach', a['shore']['polys'], b['shore']['polys'])
    if 'sea' in a and 'sea' in b: shape('the building over the sea', a['sea']['house'], b['sea']['house'])
    for k in ('type', 'color'): same('ground ' + k, a['ground'][k], b['ground'][k])
    shape('ground', a['ground']['polys'], b['ground']['polys'])
    for k in ('areas', 'pools', 'bands', 'steps', 'flowers', 'open'): same('number of ' + k, len(a[k]), len(b[k]))
    for i, (p, q) in enumerate(zip(a['areas'], b['areas'])):
        same(f'area {i}', (p['type'], p['color'], p.get('name'), p.get('level')), (q['type'], q['color'], q.get('name'), q.get('level'))); shape(f'area {i}', p['polys'], q['polys'])
    for k in ('levels', 'low_walls', 'pits'):
        same('number of ' + k, len(a.get(k, [])), len(b.get(k, [])))
        for i, (p, q) in enumerate(zip(a.get(k, []), b.get(k, []))): same(f'{k} {i}', {n: v for n, v in p.items() if n != 'polys'}, {n: v for n, v in q.items() if n != 'polys'}); shape(f'{k} {i}', p['polys'], q['polys'])
    for i, (p, q) in enumerate(zip(a['pools'], b['pools'])):
        for k in ('water', 'edge'): shape(f'pool {i} {k}', p[k], q[k])
        for k in ('name', 'depth', 'color', 'lit', 'level', 'y', 'stand', 'up', 'side_color'): same(f'pool {i} {k}', p.get(k), q.get(k))
        for u, v in zip(p['plane'], q['plane']): same(f'pool {i} floor', u, v, .02 if abs(u) > 1 else 1e-5)
        if 'side' in p: shape(f'pool {i} side', p['side'], q['side'])
    for i, (p, q) in enumerate(zip(a['bands'], b['bands'])): same(f'band {i}', [p['z0'], p['z1']], [q['z0'], q['z1']]); shape(f'band {i}', p['rings'], q['rings'])
    if len(a['steps']) == len(b['steps']):
        for i, (p, q) in enumerate(zip(a['steps'], b['steps'])): same(f'step {i}', p['height'], q['height'], .11); same(f'step {i}', (p.get('color'), p.get('garden')), (q.get('color'), q.get('garden'))); shape(f'step {i}', p['polys'], q['polys'])
    for p, q in zip(sorted(a['flowers']), sorted(b['flowers'])):
        if any(abs(u - v) > 1 for u, v in zip(p, q)): out.append(f'flower {p} and {q}'); break
    for i, (p, q) in enumerate(zip(a['open'], b['open'])): shape(f'open {i}', p, q)
    same('a fence', bool(a['fence']), bool(b['fence']))
    if a['fence'] and b['fence']:
        for k in ('type', 'height', 'color', 'thick'): same('fence ' + k, a['fence'][k], b['fence'][k])
        x, y = (unary_union([LineString(p) for p in o['fence']['paths']]) for o in (a, b))
        high = lambda o: {h: round(sum(LineString(p).length for p, k in zip(o['fence']['paths'], o['fence']['highs']) if k == h), -1) for h in {*o['fence'].get('highs', [])}}; same('heights of the fence', high(a), high(b))
        gates = lambda o: [(g['leaf'], g['height'], g.get('up', 0)) for g in o['fence'].get('gates', [])]; same('gates', gates(a), gates(b))
        for g, h in zip(a['fence'].get('gates', []), b['fence'].get('gates', [])):
            for k in ('posts', 'leaves'): same(f'{k} of a gate', [[[round(v) for v in p] for p in r] for r in g[k]], [[[round(v) for v in p] for p in r] for r in h[k]])
        same('parts of the fence', len(a['fence']['paths']), len(b['fence']['paths'])); same('length of the fence', x.length, y.length, 5); same('fence', x.hausdorff_distance(y), 0, 2); same('levels of the fence', *({h: round(sum(LineString(p).length for p, k in zip(o['fence']['paths'], o['fence']['ups']) if k == h), -1) for h in {*o['fence'].get('ups', [])}} for o in (a, b)))
    # the roof: as high everywhere, with the same edges and walls
    r, s = a['roof'], b['roof']
    same('a roof', bool(r), bool(s))
    if r and s:
        for k in ('type', 'cover', 'base', 'thick', 'color', 'under', 'floor'): same('roof ' + k, r.get(k), s.get(k))
        same('top of the roof', r['top'], s['top'], 2)
        one, two = ([(shapes(f['polys']), f['plane']) for f in q['faces']] for q in (r, s))
        tiles, others = (unary_union([shapes(f.get('tiles', f['polys'])) for f in q['faces']]) for q in (r, s))
        same('shape of its upper side', tiles.buffer(2).symmetric_difference(others.buffer(2)).buffer(-3).area, 0, 1)
        whole, other = (unary_union([f for f, _ in q]) for q in (one, two))
        same('shape of the roof', whole.buffer(2).symmetric_difference(other.buffer(2)).buffer(-3).area, 0, 1)
        same('area of its faces', sum(f.area for f, _ in one), sum(f.area for f, _ in two), whole.length * 2 + 2000)
        rnd, (x0, y0, x1, y1), off, n = random.Random(seed), whole.bounds, [], 0
        up = lambda faces, p: next((h + x * p.x + d * p.y for f, (h, x, d) in faces if f.contains(p)), None)
        while n < 250:
            p = Point(rnd.uniform(x0, x1), rnd.uniform(y0, y1))
            if not whole.contains(p): continue
            n += 1; u, v = up(one, p), up(two, p)
            if u is not None and v is not None and abs(u - v) > 3: off.append((round(p.x), round(p.y), round(u), round(v)))
        if off: out.append(f'height of the roof: {len(off)} of 250 places, such as {off[0]}')
        for k in ('edges', 'walls'):
            size = [sum(math.dist(e[:2], e[2:4]) * (e[7] + e[6] - e[4] - e[5]) / 2 for e in q[k]) for q in (r, s)]
            same(f'upright faces of the roof, {k}', *size, max(size) * .004 + 1000)
        same('parapet', bool(r.get('parapet')), bool(s.get('parapet')))
        if r.get('parapet') and s.get('parapet'): shape('parapet', r['parapet']['polys'], s['parapet']['polys'])
        for k in ('dormers', 'windows'): same(k, *([{n: round(v, 3) if isinstance(v, float) else v for n, v in p.items() if n not in ('at', 'down')} for p in q.get(k, [])] for q in (r, s)))
    # where one can walk, and the places
    g, h = a['grid'], b['grid']
    same('grid', [g[k] for k in ('cell', 'nx', 'ny', 'x0', 'y0')], [h[k] for k in ('cell', 'nx', 'ny', 'x0', 'y0')])
    if len(cells(g)) == len(cells(h)): same('cells that are free in one of them only', int((cells(g) != cells(h)).sum()), 0, max(3, .002 * len(cells(g))))
    same('places', [p['name'] for p in a['places']], [p['name'] for p in b['places']])
    for p, q in zip(a['places'], b['places']):
        w = p['name']; same(f'{w}: reached', p['reached'], q['reached']); same(f'{w}: level', p.get('up', 0), q.get('up', 0), .11); same(f'{w}: where one stands', math.dist(p['spot'], q['spot']), 0, 250); same(f'{w}: where one looks', math.dist(p['look'], q['look']), 0, 5)
        same(f'{w}: area', p['area'], q['area'], .02); same(f'{w}: size', max(abs(u - v) for u, v in zip(p['box'], q['box'])), 0, 2); shape(f'{w}: shape', [[p['poly']]], [[q['poly']]], 100000)
    return out

"""Rooms with their own ceiling: heights, the faces around them, the walk and the floors above."""
import copy
import json
import math
from pathlib import Path
import subprocess
import unittest
from unittest import mock

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from drafttour import bake, ceilings, model, schedule, web
from drafttour.bake import NODE, program

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / 'projects/_starter/plan.yaml'
SHELL = [[0, 0], [8000, 0], [8000, 6000], [0, 6000]]
WALLS = [[0, 0, 8000, 200], [0, 5800, 8000, 6000], [0, 0, 200, 6000], [7800, 0, 8000, 6000]]


def one(ceiling, **more):
    return dict(name='T', ceiling=2700, outline=SHELL, walls=WALLS, rooms=[dict(name='Hall', rects=[[200, 200, 4000, 5800]]), dict(name='Den', rects=[[4000, 200, 7800, 5800]], ceiling=ceiling)], **more)


def two(upper=None, **lower):
    return dict(name='T', ceiling=2700, start=dict(at=[1000, 1000]), floors=[
        dict(name='G', outline=SHELL, walls=WALLS, rooms=[dict(name='Hall', rects=[[200, 200, 4000, 5800]]), dict(name='Den', rects=[[4000, 200, 7800, 5800]], **lower)]),
        dict(name='F', outline=SHELL, walls=WALLS, rooms=[dict(name='Loft', rects=[[200, 200, 7800, 5800]], **(upper or {}))])])


def attic(kind='gable', eaves=1200, room='roof', **roof):
    """Two rooms of 9 x 8 m under a roof."""
    return dict(name='Attic', ceiling=2700, outline=[[0, 0], [9000, 0], [9000, 8000], [0, 8000]], walls=[[0, 0, 9000, 200], [0, 7800, 9000, 8000], [0, 200, 200, 7800], [8800, 200, 9000, 7800], [5000, 200, 5100, 7800]],
                doors=[dict(at=[5000, 3600, 5100, 4400], swing='right', hinge='top')], windows=[] if kind == 'hip' else [dict(at=[0, 3300, 200, 4700], sill=900, head=2400)],
                rooms=[dict(name='Studio', rects=[[200, 200, 5000, 7800]], ceiling=room), dict(name='Bedroom', rects=[[5100, 200, 8800, 7800]], ceiling=room)],
                outside=dict(plot=[[-4000, -4000], [13000, -4000], [13000, 12000], [-4000, 12000]], roof=dict(type=kind, pitch=40, **(dict(eaves=eaves) if eaves else {}), **roof)))


class Ceilings(unittest.TestCase):
    def build(self, raw):
        return model.parse(copy.deepcopy(raw), HERE)

    def test_heights(self):
        m = self.build(one(dict(low=2400, high=4000, ridge='across')))
        self.assertAlmostEqual(ceilings.high(m, 5000, 3000), 4000)
        self.assertAlmostEqual(ceilings.high(m, 5000, 200), 2400)
        self.assertAlmostEqual(ceilings.high(m, 5000, 5800), 2400)
        self.assertEqual(ceilings.high(m, 1000, 3000), 2700)
        m = self.build(one(dict(low=2400, high=3400, rise='left', over=[4000, 200, 9000, 5800])))
        self.assertAlmostEqual(ceilings.high(m, 4000, 3000), 3400)
        self.assertAlmostEqual(ceilings.high(m, 6500, 3000), 2900)
        self.assertEqual([r['ceiling'] for r in schedule.rows(m)], [2700, (2640, 3400)])

    def test_every_point_has_one_ceiling(self):
        for c in (3400, 2300, dict(low=2400, high=4000, ridge='down'), dict(low=1200, high=3600, rise='up')):
            m = self.build(one(c))
            data = web.data(m, m.floors)
            whole = lambda ps: unary_union([Polygon(p[0], p[1:]) for p in ps])
            tops, roof = unary_union([whole(t['polys']) for t in data['tops']]), whole(data['roof'])
            self.assertAlmostEqual(tops.area, 3800 * 5600, delta=10)
            self.assertLess(tops.intersection(roof).area, 10)
            self.assertAlmostEqual(tops.union(roof).area, 48e6, delta=10)

    def test_free_form_room(self):
        raw = one(2700); raw['rooms'][1] = dict(name='Den', shape=[[4000, 200], [7800, 200], [7800, 3000], [6000, 3000], [6000, 4500], [4000, 5800]], ceiling=dict(low=2400, high=4200, ridge='down'))
        m = self.build(raw)
        self.assertAlmostEqual(sum(s.area for s, _ in m.tops), m.rooms[1].U.area, delta=10)
        # the faces around it have the area between the two ceilings along its edge, whichever is higher
        total = lambda f: abs((f[7] + f[6] - f[4] - f[5]) / 2) * ((f[2] - f[0]) ** 2 + (f[3] - f[1]) ** 2) ** .5
        inner = [f for f in m.rises if max(f[4:]) <= 4200 and m.rooms[1].U.buffer(1).contains(LineString([f[:2], f[2:4]]))]
        ring, want = m.rooms[1].U.exterior, 0
        for i in range(int(ring.length)):
            p = ring.interpolate(i + .5); h = ceilings.high(m, p.x, p.y); want += h - 2700 if h > 2700 else 0 if m.solid_walls.distance(p) < 1 else 2700 - h
        self.assertAlmostEqual(sum(map(total, inner)) / want, 1, places=3)

    def test_faces_close_the_gap(self):
        m = self.build(one(3400))                              # seen from below: the drop to the hall, and what rises above three walls
        inner = [f for f in m.rises if max(f[4:]) == 3400]
        self.assertAlmostEqual(sum(abs(f[2] - f[0]) + abs(f[3] - f[1]) for f in inner), 2 * (3800 + 5600), delta=1)
        self.assertEqual({tuple(f[4:]) for f in inner}, {(2700, 2700, 3400, 3400)})
        m = self.build(one(2300))                              # lower: one face on the open side, towards the hall
        for a, b in zip(sorted(m.rises[0][:4]), [200, 4000, 4000, 5800]): self.assertAlmostEqual(a, b, delta=1)
        self.assertEqual(len(m.rises), 1)
        x0, d0, x1, d1 = m.rises[0][:4]
        self.assertLess(-(d1 - d0), 0)                         # a face looks to the right of its direction
        m = self.build(dict(one(3400), rooms=[dict(name='A', rects=[[200, 200, 4000, 5800]], ceiling=3400), dict(name='B', rects=[[4000, 200, 7800, 5800]], ceiling=3400)]))
        self.assertFalse([f for f in m.rises if f[0] == f[2] == 4000])         # nothing between two rooms of one height

    def test_low_ceiling_stops_the_walk(self):
        m = self.build(one(dict(low=1200, high=3600, rise='left')))
        cells, on = [], False
        for n in m.runs: cells += [on] * n; on = not on
        free = lambda x, d: cells[int(d // 100) * m.nx + int(x // 100)]
        self.assertTrue(free(5000, 3000))
        self.assertFalse(free(7500, 3000))

    def test_lamps_hang_from_their_ceiling(self):
        m = self.build(one(dict(low=2400, high=4000, ridge='across')))
        for f in m.fittings:
            x, d = f['line'][:2] if 'line' in f else f['at']
            self.assertAlmostEqual(f.get('top', 2700), ceilings.high(m, x, d), delta=1)
        m = self.build(dict(one(3400), items=[dict(type='decor', at=[6000, 3000], model='ceiling_fan')]))
        n = self.build(dict(one(2700), items=[dict(type='decor', at=[6000, 3000], model='ceiling_fan')]))
        self.assertAlmostEqual(m.items[0].opts['above_floor'] - n.items[0].opts['above_floor'], 700)

    def test_double_height(self):
        m = self.build(two(ceiling='open'))
        low, up = m.floors
        self.assertEqual(low.rooms[1].heights, (5700, 5700))
        self.assertEqual(up.rooms[0].area, round((7600 * 5600 - 3800 * 5600) / 1e6, 2))
        self.assertEqual(len(up.voids[0]['rails']), 1)         # only where there is floor beside it
        self.assertEqual(sorted(up.voids[0]['rails'][0]), [280, 4000, 4000, 5720])
        data = web.data(up, m.floors)
        self.assertAlmostEqual(sum(Polygon(p[0], p[1:]).area for p in data['floor']), 48e6 - 3800 * 5600, delta=10)
        self.assertTrue(all(f['type'] == 'pendant' and f['top'] == 5700 for f in low.fittings if f['at' if 'at' in f else 'line'][0] > 4000))
        m = self.build(two(upper=dict(ceiling=dict(low=1500, high=4000, ridge='across')), ceiling='open'))
        self.assertEqual(m.floors[0].rooms[1].heights[0], 3000 + 4000)

    def test_under_the_roof(self):
        tan, low = math.tan(math.radians(40)), 1200 - ceilings.LINING
        m = self.build(attic(ridge='across'))              # low side walls, and the ridge over the middle
        for x, d in ((3000, 4000), (3000, 1000), (7000, 6500)): self.assertAlmostEqual(ceilings.high(m, x, d), low + tan * min(d, 8000 - d), delta=1)
        self.assertEqual(m.rooms[0].heights, (round(low + 200 * tan), round(low + 4000 * tan)))
        m = self.build(attic('hip'))                       # four slopes, each room has three of them
        for x, d in ((1000, 4000), (4000, 1000), (3000, 4000), (8000, 4000)): self.assertAlmostEqual(ceilings.high(m, x, d), low + tan * min(x, 9000 - x, d, 8000 - d), delta=1)
        self.assertEqual([len({p for g, p in m.tops if g.intersection(r.U).area > 1e4}) for r in m.rooms], [3, 3])
        for r in m.tall: self.assertAlmostEqual(sum(g.intersection(r.region).area for g, _ in m.tops), r.region.area, delta=100)
        m = self.build(attic(eaves=None, ridge='across')); self.assertAlmostEqual(ceilings.high(m, 3000, 4000), 2700 - ceilings.LINING + 4000 * tan, delta=1)
        self.assertNotIn('under', web.data(m, m.floors))   # its walls are as high as those of other plans

    def test_walls_end_at_the_roof(self):
        script = """const V=process.argv[1],T=require(V+'/vendor/three.min.js'),build=require(V+'/viewer/scene.js');global.buildScene=build;const s=build(T,JSON.parse(require('fs').readFileSync(0,'utf8'))),FULL=[[0,0],[1,0],[1,1],[0,1]];
console.log(JSON.stringify(s.panels.filter(p=>p.mat==='wall').map(p=>({g:p.g,n:(p.cut||FULL).length,at:(p.cut||FULL).map(([a,b])=>p.o.map((v,i)=>v+p.u[i]*a+p.v[i]*b))}))));"""
        for kind, more in (('gable', dict(ridge='across')), ('hip', {}), ('shed', {})):
            with self.subTest(kind):
                m = self.build(attic(kind, **more))
                run = subprocess.run([program('node', 'NODE', *NODE), '-e', script, (ROOT / 'drafttour').as_posix()], input=json.dumps(web.data(m, m.floors)), capture_output=True, text=True, encoding='utf-8')
                self.assertEqual(run.returncode, 0, run.stderr[-800:]); walls = json.loads(run.stdout)
                roof = ceilings.Cover([], m.under)
                for ring in (r for p in web.data(m, m.floors)['roof'] for r in p): self.assertGreater(min(roof.at(*p) for p in ring), 2695)       # no flat ceiling floats over it
                self.assertLess(max(y * 1000 - roof.at(min(max(x * 1000, 1), 8999), min(max(z * 1000, 1), 7999)) for w in walls for x, y, z in w['at']), 3)
                self.assertEqual({w['n'] for w in walls}, {4})      # as the light calculation reads them
                if kind != 'gable': continue
                face = sum(Polygon([(z, y) for x, y, z in w['at']]).area for w in walls if w['g'] == 'base' and all(abs(x) < 1e-4 for x, _, _ in w['at']))
                off = 1.5 / math.tan(math.radians(40))         # two corners are cut away, and there is a window
                self.assertAlmostEqual(face, 8 * 2.7 - 1.5 * off - 1.4 * 1.5, delta=.01)

    def test_dormers_and_roof_windows_open_into_the_room(self):
        tan = math.tan(math.radians(40)); base = 1200 + 200      # the upper side of the roof at its eaves
        lets = dict(dormers=[dict(at=[2600, 7000], width=2200, height=1300, type='flat'), dict(at=[7000, 7000], width=1700, height=1300)], windows=[dict(at=[1700, 2400]), dict(at=[5050, 2400])])
        m = self.build(attic(ridge='across', **lets))
        self.assertEqual([(q.name, q.open) for q in m.lets], [('dormer 1', True), ('dormer 2', True), ('roof window 1', True), ('roof window 2', False)])      # the last one is over a wall
        self.assertEqual([w for w in m.warnings if 'roof window 2' in w][0].split(',')[0], 'roof window 2: it lies partly over a wall or another room'); self.assertFalse([w for w in m.warnings if 'above the roof' in w])
        front = base + 1000 * tan
        self.assertAlmostEqual(ceilings.high(m, 2600, 6800), front + 1300 - ceilings.LINING, delta=1)       # level
        rise = 850 * tan
        for x in (7000, 6700, 7300): self.assertAlmostEqual(ceilings.high(m, x, 6800), front + 1300 + rise - abs(x - 7000) * tan - ceilings.LINING, delta=1)
        plain = self.build(attic(ridge='across'))
        for x, d in ((2600, 7200), (4500, 6500), (7000, 2400), (7000, 3000), (1000, 1000)): self.assertAlmostEqual(ceilings.high(m, x, d), ceilings.high(plain, x, d), delta=1)
        for q in m.lets[:2]: self.assertGreater(q.hole.bounds[1], 4000)          # it stays on its own side of the ridge
        # the ceiling and the roof have holes there, and the faces around an opening close it, but for the window of a dormer
        data, roof = web.data(m, m.floors), web.whole(m)['outside']['roof']
        shape = lambda sheets: unary_union([Polygon(p[0], p[1:]) for s in sheets for p in s['polys']])
        for q in m.lets[:3]:
            self.assertLess(shape(roof['faces']).intersection(q.hole).area, 1e3)
            if q.kind != 'dormer': self.assertLess(shape(data['tops']).intersection(q.hole).area, 1e3)
        self.assertEqual([q.get('open') for q in roof['dormers'] + roof['windows']], [1, 1, 1, None])
        face = lambda q: sum(math.dist(f[:2], f[2:4]) * (f[6] + f[7] - f[4] - f[5]) / 2 for f in data['rises'] if all(abs(q.into(*p) - 100) < 2 for p in (f[:2], f[2:4])) and q.half + 200 > abs(q.across(*f[:2])))
        low = base - 200 - ceilings.LINING + 1100 * tan      # the ceiling at the inner side of the front
        self.assertAlmostEqual(face(m.lets[0]) / 1e6, (2000 * (front + 1300 - ceilings.LINING - low) - 1840 * (1300 - 120 - 160)) / 1e6, delta=.01)
        self.assertEqual(len([w for w in m.fittings if w['type'] == 'downlight' and m.lets[2].hole.buffer(80).contains(Point(w['at']))]), 0)

    def test_under_the_roof_mistakes(self):
        raw = attic(); del raw['outside']
        with self.assertRaisesRegex(model.PlanError, 'needs a sloped roof'): self.build(raw)
        for r, says in ((attic('flat', None), 'needs a sloped roof'), (attic('gable', 1200, 2400, ridge='across'), 'the roof comes down to 1368 here'), (attic('gable', 3000, ridge='across'), 'at most their height of 2700'), (attic('gable', 'low'), 'eaves must be from'),
                        (attic('gable', 1200, ridge='down'), 'is 2400 high and the roof comes down to 1200')):
            with self.subTest(says), self.assertRaisesRegex(model.PlanError, says): self.build(r)
        with self.assertRaisesRegex(model.PlanError, 'the floor under the roof'): self.build(two(ceiling='roof'))

    def test_mistakes(self):
        for c, says in ((1000, 'must be from'), ('high', 'ceiling must be'), (dict(low=2400), 'needs low and high'), (dict(low=3000, high=2500, rise='up'), 'needs low and high'),
                        (dict(low=2400, high=3000), 'give rise'), (dict(low=2400, high=3000, rise='north'), 'rise must be'), (dict(low=2400, high=3000, ridge='up'), 'ridge must be'),
                        (dict(low=2400, high=3000, rise='up', over=[5000, 0, 8000, 6000]), 'whole room'), (dict(low=2400, high=3000, rise='up', pitch=3), 'unknown setting'),
                        ('open', 'needs a floor above'), (True, 'ceiling must be'), (float('nan'), 'ceiling must be')):
            with self.subTest(c), self.assertRaisesRegex(model.PlanError, says): self.build(one(c))
        with self.assertRaisesRegex(model.PlanError, 'into the floor above'): self.build(two(ceiling=3400))
        raw = two(ceiling='open'); raw['floors'][1].update(outline=[[0, 0], [5000, 0], [5000, 6000], [0, 6000]], walls=[], rooms=[dict(name='Loft', rects=[[0, 0, 3000, 6000]])])
        with self.assertRaisesRegex(model.PlanError, 'reach over the whole room'): self.build(raw)
        m = self.build(dict(one(dict(low=1900, high=3000, rise='left')), windows=[dict(at=[7800, 2000, 8000, 3000])]))
        self.assertTrue(any('high at the window' in w for w in m.warnings))

    def test_other_plans_are_unchanged(self):                  # their baked light depends on it
        m = model.load(HERE)
        self.assertFalse({'tops', 'caps', 'rises', 'open'} & set(web.data(m, m.floors)))
        for p in ('_starter', 'reef-house', 'lagoon-apartment'):
            m = model.load(ROOT / 'projects' / p / 'plan.yaml')
            for f in m.floors: self.assertEqual(bake.floor_light(f, m.floors, ROOT / 'projects' / p, False, 1)[1], 'baked')

    def test_light_is_kept_on_another_system(self):            # the last decimal of a slope differs between a Mac and Windows
        project = ROOT / 'projects/lagoon-apartment'
        m = model.load(project / 'plan.yaml')
        plain, seen = web.data, []

        def nudged(v):
            if isinstance(v, float) and v % 1: seen.append(v); return math.nextafter(v, math.inf)
            if isinstance(v, dict): return {k: nudged(x) for k, x in v.items()}
            return [nudged(x) for x in v] if isinstance(v, (list, tuple)) else v

        def moved(by):
            def data(*a):
                d = plain(*a)
                return {**d, 'tops': by(d['tops'])}
            return mock.patch.object(web, 'data', data)

        said = lambda: [bake.floor_light(m.floors[0], m.floors, project, False, 1, night=n)[1] for n in (False, True)]
        with moved(nudged): self.assertEqual(said(), ['baked', 'baked'])
        self.assertTrue(seen)
        with moved(lambda t: [{**q, 'plane': [q['plane'][0] + 1, *q['plane'][1:]]} for q in t]): self.assertTrue(all('changed' in s for s in said()))      # a millimetre is a change


if __name__ == '__main__':
    unittest.main()

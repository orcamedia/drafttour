"""What lies around the building: the roof, the garden, the pools, and how the tour and the 3D file show them."""
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml
from shapely import contains_xy
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from drafttour import editor, glb, model, outside, web

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / 'examples/garden-house.yaml'
RAW = yaml.safe_load(SAMPLE.read_text(encoding='utf-8'))


def load(**change):
    """The sample with other settings outside. None takes one away."""
    raw = json.loads(json.dumps(RAW))
    raw['outside'] = {k: v for k, v in {**raw['outside'], **change}.items() if v is not None}
    return model.parse(raw, SAMPLE)


shapes = lambda rings: unary_union([Polygon(a, holes) for a, *holes in rings])


class Outside(unittest.TestCase):
    def wrong(self, *words, **change):
        with self.assertRaises(model.PlanError) as e: load(**change)
        for w in words: self.assertIn(w, str(e.exception))

    def test_sample(self):
        m = model.load(SAMPLE)
        self.assertEqual(m.warnings, [])
        self.assertEqual(m.tour, ['Living room', 'Kitchen', 'Main bedroom', 'Bedroom', 'Garden', 'Pool', 'Terrace', 'Drive'])
        self.assertTrue(m.outside.reached)
        self.assertEqual([p['name'] for p in m.outside.places if not p['reached']], [])

    def test_roofs(self):
        """Every sloped roof covers the building and its overhang once, without a gap, and rises from its eaves at the slope that was asked for."""
        whole = Polygon(RAW['outline']).buffer(500, join_style='mitre')
        for kind in ('hip', 'gable', 'shed'):
            with self.subTest(kind=kind):
                r = load(roof=dict(type=kind, pitch=30)).outside.data['roof']
                faces = [(shapes(f['polys']), f['plane']) for f in r['faces']]
                self.assertAlmostEqual(sum(f.area for f, _ in faces) / 1e6, whole.area / 1e6, delta=.01)
                self.assertLess(unary_union([f for f, _ in faces]).symmetric_difference(whole).area, 5000)
                for _, (_, x, d) in faces: self.assertAlmostEqual((x * x + d * d) ** .5, .57735, delta=.001)
                if kind != 'shed': continue
                self.assertEqual(len({tuple(p) for _, p in faces}), 1)
        flat = load(roof='flat').outside.data['roof']
        self.assertEqual((flat['parapet']['height'], [f['plane'] for f in flat['faces']]), (300, [[0, 0, 0]]))
        self.assertIsNone(load(roof='none').outside.data['roof'])

    def test_a_hip_on_a_rectangle(self):
        """Its ridge is as high as half the shorter side times the slope."""
        raw = json.loads(json.dumps(RAW)); raw.update(outline=[[0, 0], [10000, 0], [10000, 6000], [0, 6000]], items=[], windows=[], doors=[dict(at=[4000, 5800, 5000, 6000], outside=True, swing='up', hinge='left')],
            walls=[[0, 0, 10000, 200], [0, 5800, 10000, 6000], [0, 0, 200, 6000], [9800, 0, 10000, 6000]], rooms=[dict(name='Room', rects=[[200, 200, 9800, 5800]])], outside=dict(roof=dict(type='hip', pitch=45, overhang=0, thickness=200)))
        m = model.parse(raw, SAMPLE); r = m.outside.data['roof']
        self.assertEqual((r['base'], r['top'], len(r['faces'])), (2700, 2700 + 3000 + 200, 4))

    def test_the_garden(self):
        """Visitors reach the garden through the door, and walk around the pool, the plants and the house."""
        m = load(); o = m.outside.data; g = o['grid']
        self.assertEqual((g['x0'], g['y0']), (-5000, -7000))
        free, at = set(), 0
        for k, n in enumerate(g['runs']):
            if k % 2: free |= set(range(at, at + n))
            at += n
        self.assertEqual(at, g['nx'] * g['ny'])
        def can(x, d): return int((d - g['y0']) // g['cell']) * g['nx'] + int((x - g['x0']) // g['cell']) in free
        self.assertTrue(can(8000, 7000) and can(10000, 18000) and can(6000, 3000))
        water = shapes(o['pools'][0]['water'])
        inside = water.representative_point()
        self.assertFalse(can(inside.x, inside.y) or can(-2500, 14500) or can(100, 3000))
        self.assertTrue(box(7600, 11600, 16000, 16200).buffer(1).contains(water))
        shut = json.loads(json.dumps(RAW))
        for d in shut['doors']: d.pop('outside', None)
        m = model.parse(shut, SAMPLE)
        if not m.outside.reached:
            self.assertIn('no door leads into the garden', ' '.join(m.warnings)); self.assertNotIn('Garden', m.tour)

    def test_pool_floor(self):
        """The floor falls from the shallow end to the deep one, which lies on the side that was asked for."""
        for deep, points in dict(right=((8000, 13000), (12000, 13000)), left=((12000, 13000), (8000, 13000)), down=((10000, 12000), (10000, 15000)), up=((10000, 15000), (10000, 12000))).items():
            h, x, d = load(pools=[dict(at=[8000, 12000, 12000, 15000], depth=2000, shallow=1000, deep=deep)]).outside.data['pools'][0]['plane']
            for p, z in zip(points, (-1000, -2000)): self.assertAlmostEqual(h + x * p[0] + d * p[1], z, delta=1, msg=deep)

    def test_what_is_wrong(self):
        self.wrong('unknown setting "rof"', rof='hip')
        self.wrong('roof: type must be one of', roof=dict(type='dome'))
        self.wrong('roof: ridge is for a gable roof', roof=dict(type='hip', ridge='across'))
        self.wrong('lies partly under the building', pools=[dict(at=[5000, 9000, 9000, 13000])])
        self.wrong('over the edge of the plot', pools=[dict(at=[15000, 15000, 25000, 18000])])
        self.wrong('stands in a pool', plants=[dict(type='tree', at=[11000, 14500])])
        self.wrong('stands in the building', plants=[dict(type='tree', at=[2000, 2000])])
        self.wrong('more than a metre from the edge', fence=dict(type='wall', gates=[dict(at=[0, 0])]))
        self.wrong('go around the building', plot=[1000, 0, 20000, 20000])
        self.wrong('waist is for the form kidney', pools=[dict(at=[8000, 12000, 12000, 15000], waist='up')])
        self.wrong('a room is called Kitchen too', name='Kitchen')
        self.wrong('every place needs its own name', pools=[dict(at=[8000, 12000, 12000, 15000], name='Garden')])
        for odd in ([], 'hip', 3, dict(areas=3), dict(areas=[None]), dict(pools=[dict()]), dict(plants=[dict(type='tree', at='x')]), dict(fence=[]), dict(plot=[1, 2]), dict(roof=[]), dict(name=[]), dict(walls=3)):
            with self.subTest(odd=odd), self.assertRaises(model.PlanError): model.parse({**RAW, 'outside': odd}, SAMPLE)

    def test_only_with_the_setting(self):
        """A plan without it has the page it had, and its tour names no garden."""
        m = model.load(ROOT / 'projects/_starter/plan.yaml')
        self.assertIsNone(m.outside)
        self.assertNotIn('outside', web.whole(m))
        self.assertIn('outside', web.whole(load()))

    def test_3d_file(self):
        with tempfile.TemporaryDirectory() as folder:
            d, _ = glb.read(glb.write(load(), Path(folder) / 'x.glb').read_bytes())
        names = [n.get('name') for n in d['nodes']]
        for n in ('Outside', 'Roof', 'Outer walls', 'Ground', 'Pools', 'Fence', 'Plants'): self.assertIn(n, names)

    def test_editor_draws_the_same_pools(self):
        script = (ROOT / 'drafttour/editor/garden.js').read_text(encoding='utf-8')
        pools = [dict(at=[100, 200, 5100, 3200], form=f, **({'waist': w} if w else {})) for f, w in (('oval', None), ('kidney', None), ('kidney', 'down'), ('kidney', 'left'), ('kidney', 'right'), ('rectangle', None))]
        run = subprocess.run(['node', '-e', "const boxRing=([a,b,c,d])=>[[a,b],[c,b],[c,d],[a,d]];const bounds=r=>[0,1].map(k=>Math.min(...r.map(p=>p[k]))).concat([0,1].map(k=>Math.max(...r.map(p=>p[k]))));" + script + f';console.log(JSON.stringify({json.dumps(pools)}.map(poolRing)))'], capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(run.returncode, 0, run.stderr[:800])
        for p, ring in zip(pools, json.loads(run.stdout), strict=True):
            mine = outside.pool_shape(p['form'], p['at'], p.get('waist', 'up'))
            self.assertLess(mine.symmetric_difference(Polygon(ring)).area / mine.area, .004, p)


if __name__ == '__main__':
    unittest.main()

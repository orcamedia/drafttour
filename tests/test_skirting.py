"""Skirting along the foot of the walls: where it runs and where it stops, its shape in the tour, and its metres in the schedule."""
from pathlib import Path
import csv
import json
import shutil
import subprocess
import tempfile
import unittest

from drafttour import bake, model, schedule, skirting, web

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'
DRAW = """const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const r=build(T,JSON.parse(s)),out=[];
for(const p of r.parts)if(p.mat.startsWith('skirting'))out.push({mat:p.mat,at:[...p.geo.attributes.position.array],n:[...p.geo.attributes.normal.array]});console.log(JSON.stringify(out));});"""


class Skirting(unittest.TestCase):
    def setUp(self):
        self.raw = model.read_yaml(START.read_text(encoding='utf-8'))

    def load(self, home=True, **more):
        return model.parse({**self.raw, **({} if home is None else {'skirting': home}), **more}, START)

    def room(self, m, name='Bedroom'):
        return next(r for r in m.rooms if r.name == name)

    def draw(self, m):
        done = subprocess.run(['node', '-e', DRAW], cwd=ROOT, input=json.dumps(web.data(m, None)), capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-600:])
        return json.loads(done.stdout)

    def test_a_plan_has_none_until_it_asks(self):
        m = self.load(None)
        self.assertNotIn('skirting', web.data(m, None))
        self.assertEqual(schedule.rows(m)[0]['skirting'], 0)
        with tempfile.TemporaryDirectory() as d:
            schedule.write(m, Path(d), 'x')
            self.assertNotIn('skirting_m', (Path(d) / 'x.csv').read_text(encoding='utf-8-sig'))

    def test_around_a_room_but_not_across_its_door(self):
        m = self.load(); r = self.room(m)
        door = next(d.hole for d in m.doors if d.hole[1] < 3400 < d.hole[3] and d.hole[0] < 5000)
        self.assertAlmostEqual(r.skirting.length, (2.85 + 3.35) * 2 - (door[3] - door[1]) / 1000, places=2)      # it goes on under the window
        self.assertEqual({tuple(q[4:]) for q in r.skirting.runs}, {(0, 100)})
        self.assertEqual(m.warnings, self.load(None).warnings)

    def test_a_room_of_its_own(self):
        self.room_raw('Bathroom')['skirting'] = False; self.room_raw('Bedroom')['skirting'] = dict(color='#3B3F3E')
        m = self.load(dict(height=150, style='classic'))
        self.assertIsNone(self.room(m, 'Bathroom').skirting)
        self.assertEqual([(q['style'], q['color'], q['deep'], q['runs'][0][5]) for q in web.data(m, None)['skirting']], [('classic', '#f4f2ee', 15, 150), ('classic', '#3b3f3e', 15, 150)])
        self.room_raw('Bedroom')['skirting'] = True
        self.assertEqual([r.name for r in self.load(None).rooms if r.skirting], ['Bedroom'])

    def room_raw(self, name):
        return next(r for r in self.raw['rooms'] if r['name'] == name)

    def test_what_takes_its_place(self):
        wall, whole = [5400, 5850, 7400, 5850], self.room(self.load()).skirting.length
        for kind, less in (('paint', 0), ('wallpaper', 0), ('tile', 2), ('zellige', 2), ('wood', 2), ('panels', 2)):
            with self.subTest(kind=kind): self.assertAlmostEqual(self.room(self.load(wall_finishes=[dict(room='Bedroom', line=wall, kind=kind)])).skirting.length, whole - less, places=2)
        high = self.load(wall_finishes=[{'room': 'Bedroom', 'line': wall, 'kind': 'tile', 'from': 900}])
        self.assertAlmostEqual(self.room(high).skirting.length, whole, places=2)                                 # it starts above the skirting
        self.assertEqual(high.wall_finishes[0].runs, [[7400, 5850, 5400, 5850, 900, 2700]])                      # and is itself as before
        bare = [i for i in self.raw['items'] if i['type'] not in (*skirting.FITTED, 'cupboard')]
        whole = self.room(self.load(items=bare)).skirting.length
        for kind, less in (('tub', 1.7), ('bed', 0)):
            with self.subTest(kind=kind): self.assertAlmostEqual(self.room(self.load(items=[dict(type=kind, at=[5500, 5050, 7200, 5850], face='up')])).skirting.length, whole - less, places=2)

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_its_shape(self):
        for style in skirting.STYLES:
            m = self.load(dict(style=style, height=120, depth=20)); part, = self.draw(m)
            self.assertEqual(part['mat'], 'skirting #f4f2ee')
            points = [part['at'][i:i + 3] for i in range(0, len(part['at']), 3)]
            with self.subTest(style=style):
                self.assertTrue(all(p == p and abs(p) < 100 for p in part['at']))
                self.assertAlmostEqual(min(p[1] for p in points), 0, places=4); self.assertAlmostEqual(max(p[1] for p in points), .12, places=4)
                x0, z0, x1, z1 = 5, 2.5, 7.85, 5.85                                                            # inside the bedroom's walls
                here = [p for p in points if x0 - .001 < p[0] < x1 + .001 and z0 - .001 < p[2] < z1 + .001]
                self.assertTrue(all(min(p[0] - x0, x1 - p[0], p[2] - z0, z1 - p[2]) < .0201 for p in here))     # nothing further out than its thickness
                for a, b in ((x1 - .02, z0 + .02), (x1 - .02, z1 - .02)):                                      # mitres: the front edges meet in the corner
                    self.assertTrue(any(abs(p[0] - a) < .0005 and abs(p[2] - b) < .0005 for p in here), (style, a, b))
                ends = [q for r in m.rooms if r.name == 'Bedroom' for q in r.skirting.runs if q[0] == q[2] == 5000]      # beside the door
                self.assertEqual(len(ends), 2)
                faces = [([sum(p[k] for p in points[i:i + 3]) / 3 for k in range(3)], part['n'][i * 3:i * 3 + 3]) for i in range(0, len(points), 3)]
                low, high = sorted(z / 1000 for q in ends for z in (q[1], q[3]))[1:3]
                for z, way in ((low, 1), (high, -1)):                                                          # closed there, and seen from the doorway
                    seen = [n for c, n in faces if abs(c[2] - z) < .0005 and 5 < c[0] < 5.02 and abs(n[2]) > .9]
                    self.assertTrue(seen); self.assertTrue(all(n[2] * way > .9 for n in seen), (z, seen))
                for i in range(0, len(points), 3):                                                            # every face looks into its room or up
                    n = part['n'][i * 3:i * 3 + 3]; c = [sum(p[k] for p in points[i:i + 3]) / 3 for k in range(3)]
                    if x0 < c[0] < x1 and z0 < c[2] < z1 and abs(n[1]) < .5 and abs(c[2] - z1) < .021 and x0 + .1 < c[0] < x1 - .1: self.assertLess(n[2], 0)

    def test_the_schedule(self):
        m = self.load(dict(height=80)); total = sum(r.skirting.length for r in m.rooms)
        with tempfile.TemporaryDirectory() as d:
            schedule.write(m, Path(d), 'x'); lines = list(csv.reader((Path(d) / 'x.csv').open(encoding='utf-8-sig')))
        self.assertEqual(lines[0][-1], 'skirting_m'); self.assertEqual({len(q) for q in lines}, {len(lines[0])} | {len(lines[0]) - 1})
        self.assertEqual(next(q for q in lines if q[1] == 'Bedroom')[-1], f'{self.room(m).skirting.length:.2f}')
        self.assertEqual(next(q for q in lines if q[1] == 'Skirting')[-1], f'{total:.2f}')

    def test_the_light(self):
        """It takes part in the calculated light, and a plan without it keeps the light it has."""
        home = ROOT / 'projects/_starter'; state = lambda m: bake.floor_light(m, [m], home, False, 1)[1]
        self.assertEqual(state(self.load(None)), 'baked')
        self.assertNotEqual(state(self.load()), 'baked')

    def test_validation(self):
        for value, words in ((dict(height=20), 'height must be from 40 to 400'), (dict(depth='a'), 'depth must be from 6 to 40'), (dict(style='ogee'), 'style must be one of plain, bevelled'),
                             (dict(color='white'), 'color needs to be written like'), (dict(tall=1), 'unknown setting tall'), ('yes', 'true, false, or settings')):
            with self.subTest(value=value), self.assertRaises(model.PlanError) as e: self.load(value)
            self.assertIn(words, str(e.exception))
        self.room_raw('Bedroom')['skirting'] = dict(height=1)
        with self.assertRaises(model.PlanError) as e: self.load(None)
        self.assertIn('room', str(e.exception))


if __name__ == '__main__':
    unittest.main()

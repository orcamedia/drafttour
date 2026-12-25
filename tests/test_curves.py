"""Curved walls: what a plan may say, and that the drawings, the rooms, the finishes and the tour follow the curve."""
import copy
import json
import math
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml
from shapely.geometry import Point

from drafttour import cad, curves, model, web
from drafttour.bake import NODE, program

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'examples/curved-wall.yaml'
RAW = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
WALL = 4                                                   # the curved one


def plan(change=lambda raw: None):
    raw = copy.deepcopy(RAW); change(raw)
    return model.parse(raw, PLAN)


def segment(r, half): return r * r * (half - math.sin(half) * math.cos(half)) / 1e6     # m² between an arc and the line across it


class Curves(unittest.TestCase):
    def test_the_circle(self):
        for bow in (-900, 900, 40, -1962):
            c = curves.Curve(dict(path=[[4500, 75], [4500, 4000]], thickness=120, bow=bow))
            with self.subTest(bow=bow):
                self.assertEqual((c.points[0], c.points[-1]), ([4500, 75], [4500, 4000]))
                for p in c.points: self.assertAlmostEqual(math.dist(p, c.c), c.r, delta=.2)
                self.assertAlmostEqual(c.points[len(c.points) // 2][0], 4500 - bow, delta=.2)       # going down, the right is the left of the sheet
                self.assertAlmostEqual(c.get(c.put(300, -70))[1], -70)

    def test_what_is_wrong_is_said(self):
        wall = lambda **o: lambda raw: raw['walls'][WALL].update(o)
        for change, words in ((wall(bow=5), 'bow must be from 10 to 1962'), (wall(bow=2500), 'bow must be from'), (wall(bow='round'), 'number of mm'), (wall(bow=True), 'number of mm'),
                              (wall(path=[[4500, 75], [4500, 2000], [4500, 4000]]), 'two points'), (wall(path=[[4500, 75], [4500, 200]], bow=50), 'too close'),
                              (wall(path=[[4500, 75], [4500, 700]], thickness=400, bow=300), 'too thick'),
                              (wall(path=[[75, 75], [75, 5925]], bow=900), 'leaves the building'),
                              (lambda raw: raw['doors'].append(dict(line=[4500, 1500, 4500, 2400], swing='right', hinge='top')) or raw['walls'][WALL].update(bow=60), 'in a curved wall')):
            with self.subTest(words=words), self.assertRaisesRegex(model.PlanError, words): plan(change)

    def test_rooms_follow_it(self):
        straight, m = plan(lambda raw: raw['walls'][WALL].pop('bow')), plan()
        c = m.curved[0][0]
        for k, r, sign in ((0, c.r - 60, 1), (1, c.r + 60, -1)):                                 # it curves away from the living room
            with self.subTest(room=m.rooms[k].name):
                self.assertAlmostEqual(m.rooms[k].area - straight.rooms[k].area, sign * segment(r, c.half), delta=.12)
        self.assertGreater(Point(5200, 2000).distance(m.curved[0][1]), 0)
        with tempfile.TemporaryDirectory() as folder: cad.draw(m, Path(folder), 'c')

    def test_finishes_follow_it(self):
        m = plan(); c = m.curved[0][0]
        for f, r in zip(m.wall_finishes, (c.r - 60, c.r + 60), strict=True):
            data = f.runs; mid = [q for q in data if 200 < (q[1] + q[3]) / 2 < 3900]
            self.assertGreater(len(mid), 10)
            for x, d, u, v, *_ in mid:
                for p in ((x, d), (u, v)): self.assertAlmostEqual(math.dist(p, c.c), r, delta=6)
        glow = plan(lambda raw: raw['wall_finishes'][0].update(glow=True))
        self.assertTrue(any('glow goes on a straight wall' in w for w in glow.warnings), glow.warnings)

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_the_tour_follows_it(self):
        """The panels on the curve are shaded as round, and every reed stands on the wall."""
        m = plan(); c = m.curved[0][0]
        js = '''const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const r=build(T,JSON.parse(s));
          for(const p of r.parts)if([...p.geo.attributes.position.array].some(v=>!Number.isFinite(v)))throw Error('not a number in '+p.mat);
          console.log(JSON.stringify(r.panels.filter(p=>p.bent).map(p=>({mat:p.mat,o:p.o,u:p.u,bent:p.bent}))));});'''
        done = subprocess.run([program('node', 'NODE', *NODE), '-e', js], cwd=ROOT, input=json.dumps(web.data(m, m.floors)), capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-800:])
        bent = json.loads(done.stdout)
        self.assertGreater(len(bent), 20)
        for p in bent:
            for n, at in zip(p['bent'][:2], (p['o'], [a + b for a, b in zip(p['o'], p['u'])])):
                x, z = at[0] * 1000 - c.c[0], at[2] * 1000 - c.c[1]
                self.assertGreater(abs(n[0] * x + n[2] * z) / math.hypot(x, z), .995)

    def test_a_plan_without_curves_keeps_its_light(self):
        text = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8'); left = re.sub(r'/\*curve\*/.*?/\*endCurve\*/', '', text, flags=re.S)
        self.assertFalse(re.search(r'bowOf|bowed\(|M\.curves', left))
        m = plan(lambda raw: raw['walls'][WALL].pop('bow')); self.assertNotIn('curves', web.data(m, m.floors))


if __name__ == '__main__':
    unittest.main()

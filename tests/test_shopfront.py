"""Canopies, awnings, fold-up shutters and signs: what a plan may say, their shapes in the tour, the light, the drawing, and Studio's tools."""
import copy
import json
import re
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import ezdxf
import yaml

from drafttour import bake, cad, editor, model, shopfront, web

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'examples/corner-cafe.yaml'
RAW = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
DRAW = """const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const r=build(T,JSON.parse(s)),out={parts:[],panels:[],lights:r.lights.map(l=>({p:l.p,dir:l.dir,w:l.w,l:l.l})),halos:r.halos.length};
for(const p of r.parts)if(/^(canopy|sign) |^lamp$/.test(p.mat))out.parts.push({mat:p.mat,at:[...p.geo.attributes.position.array],n:[...p.geo.attributes.normal.array]});
for(const p of r.panels)if(/^(canopy|sign) /.test(p.mat))out.panels.push({mat:p.mat,at:[[0,0],[1,0],[1,1],[0,1]].map(([a,b])=>p.o.map((o,i)=>o+p.u[i]*a+p.v[i]*b))});console.log(JSON.stringify(out));});"""


def plan(**o): return model.parse(copy.deepcopy(RAW) | o, PLAN)


def draw(m):
    done = subprocess.run(['node', '-e', DRAW], cwd=ROOT, input=json.dumps(web.data(m, None)), capture_output=True, text=True, encoding='utf-8', timeout=60)
    if done.returncode: raise AssertionError(done.stderr[-600:])
    return json.loads(done.stdout)


def around(shapes):
    """The box around shapes, in mm: [(from, to) of x, of the height, of the depth on the plan]."""
    spots = [p for s in shapes for p in (s['at'] if isinstance(s['at'][0], list) else [s['at'][i:i + 3] for i in range(0, len(s['at']), 3)])]
    return [(round(min(p[k] for p in spots) * 1000), round(max(p[k] for p in spots) * 1000)) for k in range(3)]


class Shopfront(unittest.TestCase):
    def test_usual_values(self):
        m = plan(canopies=[dict(at=[0, 5000, 2000, 6000], face='down', height=2500)], signs=[dict(text=24, at=[1000, 5000], face='down', height=2000, size=200)])
        self.assertEqual(vars(m.canopies[0]), dict(at=[0, 5000, 2000, 6000], face='down', kind='slab', height=2500, thick=150, drop=0, color='#f1efe9', stripe=None))
        self.assertEqual((m.signs[0].text, m.signs[0].weight, m.signs[0].depth, m.signs[0].lit), ('24', 'bold', 40, None))
        self.assertEqual({*web.data(m)['letters']['bold']}, {'2', '4'})                    # only the letters in use go into the tour
        bare = web.data(plan(canopies=[], signs=[]))
        self.assertFalse({'canopies', 'signs', 'letters'} & {*bare})

    def test_what_is_wrong_is_said(self):
        roof, sign = dict(at=[0, 5000, 2000, 6000], face='down', height=2500), dict(text='A', at=[1000, 5000], face='down', height=2000, size=200)
        for key, more, words in (('canopies', dict(kind='tent'), 'kind must be one of slab, slats'), ('canopies', dict(face='north'), 'face must be one of down'), ('canopies', dict(at=[0, 5000, 100, 6000]), 'must be 300 to 60000 mm long'),
                                 ('canopies', dict(at=[0, 5000, 2000, 5010]), 'must stand out 100 to 6000'), ('canopies', dict(thickness=5), 'thickness must be from 20'), ('canopies', dict(height=900, drop=1000), 'below the floor'),
                                 ('canopies', dict(color='green'), 'color needs to be written like'), ('canopies', dict(stripe='#ffffff'), 'only an awning has a stripe'), ('canopies', dict(width=5), 'unknown setting "width"'),
                                 ('signs', dict(text=''), 'text must be 1 to 40'), ('signs', dict(text='ކެފޭ'), 'there is no letter for'), ('signs', dict(size=10), 'size must be from 40'), ('signs', dict(lit='red'), 'lit must be one of front, behind'),
                                 ('signs', dict(weight='thin'), 'weight must be one of bold'), ('signs', dict(board='x'), 'board needs to be written like'), ('signs', dict(at=[1]), 'expected 2 numbers')):
            with self.subTest(more=more), self.assertRaisesRegex(model.PlanError, words): plan(**{key: [(roof if key == 'canopies' else sign) | more]})
        low = plan(canopies=[roof | dict(height=2100, drop=300)])
        self.assertTrue(any('1800 mm above the floor' in w for w in low.warnings)); self.assertEqual(plan().warnings, [])

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_shapes(self):
        """Each kind keeps to its place on the plan and to its heights, on all four sides of a building."""
        at = dict(down=[1000, 5000, 3000, 6000], up=[1000, -1000, 3000, 0], right=[8000, 1000, 9000, 3000], left=[-1000, 1000, 0, 3000])
        for face, (a, b, c, d) in at.items():
            for kind in shopfront.KINDS:
                with self.subTest(face=face, kind=kind):
                    got = draw(plan(signs=[], canopies=[dict(at=[a, b, c, d], face=face, height=2500, kind=kind, drop=0)])); x, h, z = around(got['parts'] + got['panels'])
                    for (p, q), (lo, hi) in ((x, (a, c)), (z, (b, d))): self.assertTrue(lo - 1 <= p <= lo + 12 and hi - 12 <= q <= hi + 1, (x, z))
                    self.assertGreaterEqual(h[0], 2500 - (210 if kind == 'awning' else 1)); self.assertLessEqual(h[1], 2700)
            with self.subTest(face=face, sign=1):
                at_wall = dict(down=[2000, 5000], up=[2000, 0], right=[8000, 2000], left=[0, 2000])[face]; m = plan(canopies=[], signs=[dict(text='HE', at=at_wall, face=face, height=2000, size=200, depth=30)])
                got = draw(m); x, h, z = around(got['parts']); l, t, r, e = shopfront.outline(m.signs[0]); self.assertEqual(h, (2000, 2200))
                for (p, q), (lo, hi) in ((x, (l, r)), (z, (t, e))): self.assertTrue(lo - 1 <= p <= lo + 26 and hi - 26 <= q <= hi + 1, (x, z, l, t, r, e))
                letter = [around([p]) for p in got['parts']]; k = 0 if face in ('down', 'up') else 2                    # H first as one stands in front of it
                self.assertEqual(letter[0][k][0] < letter[1][k][0], face in ('down', 'left'))

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_slope_holes_and_light(self):
        got = draw(plan(signs=[], canopies=[dict(at=[1000, 5000, 3000, 6000], face='down', height=2500, drop=400)]))
        under = [p for q in got['panels'] for p in q['at'] if abs(p[2] - 6) < .06]; self.assertAlmostEqual(min(p[1] for p in under), 2.1, places=2)
        solid = draw(plan(canopies=[], signs=[dict(text='O', at=[2000, 5000], face='down', height=2000, size=200)]))['parts'][0]
        middle = [n for i in range(0, len(solid['at']), 9) for n in [solid['n'][i + 2]] if n > .9 and all(abs(sum(solid['at'][i + j::3][:3]) / 3 - v) < .03 for j, v in ((0, 2), (1, 2.1)))]
        self.assertEqual(middle, [])                                                       # an O is open
        dark, front, behind = (draw(plan(canopies=[], signs=[dict(text='AB', at=[2000, 5000], face='down', height=2000, size=200, **o)])) for o in ({}, dict(lit='front'), dict(lit='behind')))
        self.assertEqual([len([p for p in q['parts'] if p['mat'] == 'lamp']) for q in (dark, front, behind)], [0, 2, 0])
        self.assertEqual([len(q['lights']) - len(dark['lights']) for q in (front, behind)], [1, 2])
        self.assertEqual([[round(v) for v in next(l['dir'] for l in q['lights'] if abs(l['dir'][1]) < .5)] for q in (front, behind)], [[0, 0, 1], [0, 0, -1]])
        self.assertEqual((dark['halos'], front['halos'], behind['halos'] > 0), (0, 0, True))

    def test_the_light_of_other_plans_is_kept(self):
        """Without any of these the light is that of a scene.js which has none of the lines for them."""
        seen, real = [], bake.hashlib.sha256
        with unittest.mock.patch.object(bake.hashlib, 'sha256', lambda data: (seen.append(data.decode()), real(data))[1]):
            for o in (dict(canopies=[], signs=[]), dict(signs=[]), dict(canopies=[]), {}): m = plan(**o); bake.floor_light(m.floors[0], m.floors, ROOT / 'nowhere', False, 1)
        self.assertEqual([[word in text for word in ('/*canopy*/', '/*sign*/')] for text in seen], [[False, False], [True, False], [False, True], [True, True]])

    def test_the_drawing(self):
        with tempfile.TemporaryDirectory() as folder:
            count = []
            for name, m in (('with', plan()), ('without', plan(canopies=[], signs=[]))):
                cad.draw(m.floors[0], Path(folder), name); space = ezdxf.readfile(next(Path(folder).glob(f'{name}*.dxf'))).modelspace()
                count.append([len(space.query(f'{kind}[layer=="A-EXT-FEATURE"]')) for kind in ('LINE', 'LWPOLYLINE')])
        self.assertGreater(count[0][0], 40); self.assertEqual([count[0][1], count[1]], [3, [0, 0]])

    def test_letters(self):
        for weight in shopfront.WEIGHTS:
            have = shopfront.letters()[weight]
            self.assertFalse(set('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789&.,-!?éñüßøçğłő ') - {*have})
            self.assertEqual([len(p) for p in have['B'][1]], [3])                          # an outline and two holes
            self.assertTrue(all(len(r) % 2 == 0 and len(r) >= 6 for _, pieces in have.values() for p in pieces for r in p))
            self.assertEqual(max(have['H'][1][0][0][1::2]), 1000)                          # a capital letter is 1000 high

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_studio_agrees(self):
        m = plan()
        with tempfile.TemporaryDirectory() as folder:
            editor.write(m, Path(folder) / 'editor.html')
            got = json.loads(subprocess.check_output(['node', ROOT / 'tests/editor.cjs', Path(folder) / 'editor.html', 'shopfront'], text=True, encoding='utf-8', timeout=60))
        for k, v in shopfront.data(m).items(): self.assertEqual(got[k], json.loads(json.dumps(v)), k)
        door, wall, sign, over = got['placed']
        self.assertEqual(door, dict(at=[3350, 5000, 4650, 6000], face='down', height=2200, why='')); self.assertEqual((wall['at'], wall['face'], wall['why']), ([8000, 0, 9000, 2000], 'right', ''))
        self.assertEqual((sign['at'], sign['face'], sign['why']), ([2000, 0], 'up', '')); self.assertEqual(over['height'], 2450)      # above the window
        self.assertEqual(got['names'][0], 'Canopy 1 · 1400 × 1200 mm'); self.assertEqual(got['names'][4], 'Sign 1 · CORNER')
        self.assertEqual(got['moved'], [[3600, 5200, 5000, 6400], [4300, 6320]]); self.assertEqual(got['turned'], [dict(at=[-1000, 1300, 0, 3700], face='left'), dict(at=[0, 4300], face='left', text='OPEN')])
        self.assertEqual(got['larger'], [[6600, 10000, 9400, 12400], [8000, 12240], 300]); self.assertEqual(got['shifted'], [[4100, 6120], [3300, 5000, 4700, 6500]])
        self.assertEqual([ok for ok, _ in got['wrong']], [False] * 6)
        for (_, said), words in zip(got['wrong'], ('no letter for', '1 to 40 letters', 'letters are from 40', 'below the floor', 'thickness is from 20', '300 to 60000 mm long')): self.assertIn(words, said)
        self.assertEqual(got['tidy'], dict(at=[0, 0, 1, 1], face='up', height=2400, kind='awning')); self.assertEqual(got['gone'], [False, True, False])
        self.assertEqual(vars(model.parse(yaml.safe_load(got['saved']), PLAN).signs[0]), vars(m.signs[0]))

    def test_rules_are_told_once(self):
        """The page for Studio carries the kinds and limits of Python, so there is no second list to keep."""
        code = (ROOT / 'drafttour/editor/shopfront.js').read_text(encoding='utf-8')
        self.assertFalse(re.search(r'\b(20000|60000)\b', code))


if __name__ == '__main__': unittest.main()

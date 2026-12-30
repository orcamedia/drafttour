"""Niches in walls: what a plan may say, their shape in the tour, the light, the drawings and lists, and Studio's tool."""
import copy
import json
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import ezdxf
import yaml
from shapely.geometry import Polygon

from drafttour import bake, cad, editor, model, niches, schedule, web

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'examples/niche-cafe.yaml'
RAW = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
WIDE = RAW['niches'][3]                                    # the one behind the counter
DRAW = """const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const r=build(T,JSON.parse(s)),out={parts:[],panels:[],glass:r.glass.length,lights:r.lights.map(l=>[l.p,l.dir])};
for(const p of r.parts)out.parts.push({mat:p.mat,at:[...p.geo.attributes.position.array]});
for(const p of r.panels)out.panels.push({mat:p.mat,at:[[0,0],[1,0],[1,1],[0,1]].map(([a,b])=>p.o.map((o,i)=>o+p.u[i]*a+p.v[i]*b))});console.log(JSON.stringify(out));})"""
# What cannot be, and what both the plan and Studio say about it
WRONG = [(dict(at=[1100, 150, 1150, 400]), '100 to 6000 mm wide', '100 to 6000 mm wide'), (dict(at=[1100, 380, 4300, 400]), '30 to 1000 mm deep', '30 to 1000 mm deep'), (dict(sill=2450), '100 to 6000 mm high', '100 to 6000 mm high'),
         (dict(sill=-10), 'heights above the floor', 'below the floor'), (dict(head=2990), 'below the ceiling at 3000', 'below the ceiling at 3000'), (dict(shelves=9), '8 shelves at most', '8 shelves at most'), (dict(shelves=[1650, 1690]), '60 mm between them', '60 mm between them'),
         (dict(arch='round', head=2700, shelves=0), 'straight sides', 'higher than the niche'), (dict(arch='shallow', rise=5, shelves=0), 'from 20 to 1600', 'from 20 to 1600')]
# What a wall does not allow: the plan still builds, without that niche
LOST = [(dict(at=[1100, 150, 4300, 390]), 'on the face of the wall', 'on the face of the wall'), (dict(at=[1100, 10, 4300, 400]), 'goes through the wall', '20 mm of wall behind'), (dict(at=[1100, 1000, 4300, 1250]), 'lie in a straight wall', 'lies in a straight wall'),
        (dict(at=[4900, 150, 7000, 400]), 'on the face of the wall', 'on the face of the wall')]


def plan(**o): return model.parse(copy.deepcopy(RAW) | o, PLAN)


def one(**o): return [{k: v for k, v in (WIDE | o).items() if v is not None}]


def draw(m):
    done = subprocess.run(['node', '-e', DRAW], cwd=ROOT, input=json.dumps(web.data(m, None)), capture_output=True, text=True, encoding='utf-8', timeout=60)
    if done.returncode: raise AssertionError(done.stderr[-600:])
    return json.loads(done.stdout)


def spots(shape): return shape['at'] if isinstance(shape['at'][0], list) else [shape['at'][i:i + 3] for i in range(0, len(shape['at']), 3)]


def area(polys): return sum(Polygon(p[0], p[1:]).area for p in polys)


class Niches(unittest.TestCase):
    def test_the_example(self):
        m = plan()
        self.assertEqual((len(m.niches), m.warnings), (6, [])); self.assertEqual([q.room.name for q in m.niches], ['Cafe'] * 5 + ['Shower room'])
        self.assertEqual(m.niches[0].arch, dict(shape='round', rise=400)); self.assertEqual(m.niches[0].shelves, [1267, 1633])      # with the same space between them, below the curve
        whole = plan(niches=[])
        self.assertTrue(m.wall_shape.equals(whole.wall_shape)); self.assertAlmostEqual(whole.wall_cut.area - m.wall_cut.area, 3 * 800 * 250 + 3200 * 250 + 900 * 120 + 700 * 120, places=1)
        self.assertEqual(m.runs, whole.runs)                                               # people walk where they did

    def test_wrong(self):
        for more, said, _ in WRONG:
            with self.subTest(more=more), self.assertRaisesRegex(model.PlanError, f'niche 1: .*{said}'): plan(niches=one(**more))
        for more, said in ((dict(face='north'), 'face must be'), (dict(face=None), '"face" is missing'), (dict(shelf='steel'), 'shelf must be'), (dict(shelves='two'), 'how many there are'), (dict(shelves=True), 'how many there are'), (dict(light='on'), 'light must be'),
                           (dict(shelf_color='brown'), 'shelf_color'), (dict(rise=100), 'rise belongs to an arch'), (dict(lining=dict(kind='gold')), 'lining: kind must be'), (dict(lining=dict(glow=True)), 'lining: unknown setting "glow"'), (dict(depth=100), 'unknown setting "depth"')):
            with self.subTest(more=more), self.assertRaisesRegex(model.PlanError, said): plan(niches=one(**more))

    def test_without_its_wall(self):
        for more, said, _ in LOST:
            m = plan(niches=one(**more))
            with self.subTest(more=more): self.assertEqual(m.niches, []); self.assertIn(said, ' '.join(m.warnings))
        for taken in (dict(windows=RAW['windows'] + [dict(at=[2000, 0, 2600, 400], sill=1000, head=2000)]), dict(niches=RAW['niches'] + [WIDE | dict(at=[4310, 150, 4600, 400])])):
            self.assertIn('is in the way', ' '.join(plan(**taken).warnings))
        self.assertEqual(plan(niches=[WIDE | dict(head=1700, shelves=0), WIDE | dict(sill=1720, head=2500, shelves=0)]).warnings, [])      # one above the other

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_the_shape(self):
        got = draw(plan(niches=one()))
        boards = [p for p in got['panels'] if p['mat'] == 'niche #8a6242']; xs, ys, zs = zip(*(p for b in boards for p in b['at']))
        self.assertEqual([round(v, 3) for v in (min(xs), max(xs), min(zs), max(zs))], [1.1, 4.3, .15, .402]); self.assertEqual(sorted({round(y, 3) for y in ys}), [1.2, 1.212, 1.625, 1.65, 2.055, 2.08])
        self.assertTrue(any(p['mat'] == 'niche #6d8f7c' for p in got['panels']))           # under its top, in the colour of its lining
        lamps = [p for p, way in got['lights'] if way[1] < -.99 and p[2] < .42]
        self.assertEqual(len(lamps), 3)                                                    # below the top and below each shelf
        wall = [p['at'] for p in got['panels'] if p['mat'] == 'wall']
        self.assertTrue(any({round(q[2], 3) for q in p} == {.15} and min(q[0] for q in p) > 1.09 and max(q[0] for q in p) < 4.31 for p in wall))      # the back of it
        self.assertEqual(draw(plan(niches=one(shelf='glass', light=None)))['glass'] - draw(plan(niches=[]))['glass'], 2)

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_a_curved_top_cuts_the_finish_on_its_side_only(self):
        """The finish beside the arch in the wall between the two rooms is cut, and the one on the other face of that wall stays whole."""
        finishes = [dict(room='Cafe', kind='paint', line=[5400, 2700, 5400, 500]), dict(room='Shower room', kind='paint', line=[5650, 500, 5650, 2500])]
        kinds = lambda got, n: [q for q in got['parts'] + got['panels'] if q['mat'].startswith(f'wf{n}')]
        bare, cut = (draw(plan(niches=n, wall_finishes=finishes)) for n in ([], [RAW['niches'][4]]))
        self.assertEqual(kinds(bare, 1), kinds(cut, 1)); self.assertNotEqual(kinds(bare, 0), kinds(cut, 0))
        tops = {round(p[1], 2) for q in kinds(cut, 0) for p in spots(q) if 1.35 < p[2] < 2.15 and p[1] < 2.9}
        self.assertTrue({y for y in tops if 1.76 < y < 2.19})                              # it follows the curve

    def test_finishes_and_lists(self):
        m = plan(); tiles, paint = m.wall_finishes[:2]
        self.assertAlmostEqual(tiles.area, 4.4 * 2.7 - 3.2 * 1.3, places=2)
        self.assertAlmostEqual(m.niches[3].lining.area, 3.2 * 1.3 + 2 * .25 * 1.3, places=2)
        self.assertEqual([q['kind'] for q in web.data(m, None)['wallFinishes']], ['tile', 'paint', 'tile', 'tile', 'paint', 'petal_tiles'])
        rows = [r for r in schedule.wall_rows(m) if r['mark'].startswith('N')]
        self.assertEqual([(r['mark'], r['room'], r['low'], r['high']) for r in rows], [('N4', 'Cafe', 1200, 2500), ('N5', 'Cafe', 0, 2200), ('N6', 'Shower room', 1100, 1500)])

    def test_the_light(self):
        """A plan without niches keeps its light, and one with a niche gets a new one."""
        seen, real = [], bake.hashlib.sha256
        with unittest.mock.patch.object(bake.hashlib, 'sha256', lambda data: (seen.append(data.decode()), real(data))[1]):
            for v in ([], [RAW['niches'][3]], [RAW['niches'][0]]): m = plan(niches=v); bake.floor_light(m.floors[0], m.floors, ROOT / 'nowhere', False, 1)
        self.assertEqual([[word in text for word in ('/*niche*/', '/*arch*/')] for text in seen], [[False, False], [True, False], [True, True]])

    def test_the_drawing(self):
        with tempfile.TemporaryDirectory() as folder:
            count, walls = [], []
            for name, m in (('with', plan()), ('without', plan(niches=[]))):
                cad.draw(m.floors[0], Path(folder), name); space = ezdxf.readfile(next(Path(folder).glob(f'{name}*.dxf'))).modelspace()
                count.append((len(space.query('LINE[layer=="A-WALL-NICHE"]')) > 40, sorted(t.dxf.text for t in space.query('TEXT[layer=="A-WALL-NICHE"]')))); walls.append(len(space.query('*[layer=="A-WALL"]')))
        self.assertEqual(count, [(True, ['N1', 'N2', 'N3', 'N4', 'N5', 'N6']), (False, [])]); self.assertEqual(*walls)      # the walls stay whole

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_studio_agrees(self):
        m = plan(); refused = WRONG + LOST
        with tempfile.TemporaryDirectory() as folder:
            editor.write(m, Path(folder) / 'editor.html')
            got = json.loads(subprocess.check_output(['node', ROOT / 'tests/editor.cjs', Path(folder) / 'editor.html', 'niches'], text=True, encoding='utf-8', timeout=60))
        self.assertEqual(got['tried'], [q[0] for q in refused])      # the same list as here
        there = json.loads(json.dumps(web.data(m, None)))
        self.assertEqual(got['niches'], there['niches']); self.assertAlmostEqual(got['plan'], area(there['plan']) / 1e6, places=3)
        self.assertEqual(len(got['wallFinishes']), len(there['wallFinishes']))
        for a, b in zip(got['wallFinishes'], there['wallFinishes']):
            self.assertEqual({**a, 'runs': 0}, {**b, 'runs': 0}); self.assertEqual(sorted([round(v, 1) for v in r] for r in a['runs']), sorted([round(v, 1) for v in r] for r in b['runs']))
        self.assertEqual(got['low'], [dict(head=1050, cap=1050, arch=None, shelves=[])] * 3 + [dict(head=1050, cap=1050, arch=None, shelves=[])])      # what the 3D view with cut walls shows
        right, left, end, thin, near = got['placed']
        self.assertEqual(right, dict(at=[7850, 4200, 7970, 4800], face='left')); self.assertEqual(left, dict(at=[230, 4700, 350, 5300], face='right')); self.assertIsInstance(end, (str, dict))
        self.assertEqual((thin, near), (dict(at=[5530, 600, 5650, 1200], face='right'), 'A door, a window or another niche is in the way')); self.assertEqual(got['names'][0], 'Niche 1 · 250 × 800 mm')
        self.assertEqual([ok for ok, _ in got['wrong']], [False] * len(refused))
        for (_, said), (more, _, words) in zip(got['wrong'], refused):
            with self.subTest(more=more): self.assertIn(words, said)
        self.assertEqual(got['moved'], [[400, 1200, 650, 2000], [7650, 1000, 7900, 1800], 'left', [200, 2000, 700, 3600]]); self.assertEqual(got['riding'], ['niches-0', 'niches-1', 'niches-2'])
        self.assertEqual(got['along'], ['', [50, 1000, 300, 1800], 6])                     # they go with their wall
        self.assertEqual((got['quarter']['at'], got['quarter']['face'], got['group']), ([1000, -350, 1800, -100], 'up', 'left'))
        self.assertEqual(got['shifted'], [[100, 800, 350, 1600], [6700, 230, 7400, 400]])
        self.assertEqual(got['blocked'][0], False); self.assertIn('is in the way', got['blocked'][1])
        q, deep, wide, same, tidy = got['fields']
        self.assertEqual(q, dict(left=100, top=2200, width=800, deep=250, bottom=900, high=2400, rise=400)); self.assertEqual(deep, [150, 2200, 350, 3000]); self.assertEqual((wide['at'], wide['rise']), ([100, 2200, 350, 3200], 300))
        self.assertEqual(same, RAW['niches'][1] | {'id': same['id']}); self.assertEqual(tidy, dict(at=[0, 0, 1, 1], face='up', sill=0))
        self.assertEqual((got['lost'], got['gone']), ([3, True], [False, True, False])); self.assertEqual(len(model.parse(yaml.safe_load(got['saved']), PLAN).niches), 6)


if __name__ == '__main__': unittest.main()

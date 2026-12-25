"""Furniture that DraftTour draws itself: its settings in the plan, on the drawing, in the 3D model and in the layout check."""
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from drafttour import basics, model, symbols, web

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / 'projects/_starter/plan.yaml'
VIEWER = ROOT / 'drafttour/viewer'
NUMBER = re.compile(r'-?\d+(?:\.\d+)?')


def plan(*items):
    return model.parse(yaml.safe_load(STARTER.read_text(encoding='utf-8')) | dict(items=list(items)), STARTER)


def one(kind, wide=1600, deep=800, **more):
    return dict(type=kind, at=[1000, 1000, 1000 + wide, 1000 + deep], **more)


class Basics(unittest.TestCase):
    def test_what_a_plan_may_say(self):
        for item in (one('desk', chairs='none', height=1100), one('desk', chairs='dining'), one('bench', chairs='none'), one('bed', headboard=0, pillows=1), one('sofa', seats=2),
                     one('cupboard', height=900), one('divider', height=1800), one('table', height=900, seats=0), one('coffee_table', height=300)):
            made = plan(item).items[0]
            self.assertTrue({k: v for k, v in item.items() if k not in ('type', 'at')}.items() <= made.opts.items(), made.opts)
        for item, said in ((one('desk', height=300), 'height must be from 600 to 1300'), (one('cupboard', height=5000), 'height must be from 600'), (one('table', chairs='none'), 'seats: 0'),
                           (one('sofa', headboard=900), 'bed without a model'), (one('bed', headboard=100), 'headboard must be'), (one('bed', pillows=5), 'pillows must be'),
                           (one('bed', pillows=True), 'pillows must be'), (one('desk', chairs='sofa'), 'chairs must be')):
            with self.assertRaisesRegex(model.PlanError, said):
                plan(item)

    def test_the_usual_is_left_out(self):
        for item in (one('bed', headboard=1050), one('desk', height=745), one('divider', height=1300)):
            self.assertEqual(plan(item).items[0].opts, {})
        self.assertFalse(basics.drawn(dict(type='desk', height=1100, model='x')))

    def test_the_drawing(self):
        parts = lambda **o: len(symbols.SYMBOLS[o.pop('kind')](2000, 900, o)[2])
        self.assertEqual(parts(kind='desk') - parts(kind='desk', chairs='none'), 4)
        self.assertEqual([parts(kind='bed', pillows=n) for n in (0, 1, 2)], [1, 2, 3])
        self.assertEqual(parts(kind='sofa', seats=5) - parts(kind='sofa', seats=2), 3)

    def test_the_editor_draws_the_same(self):
        cases = [(kind, w, l, o) for kind, all_of in dict(
            desk=({}, dict(drawers='left'), dict(drawers='right', chairs='none')), bench=({}, dict(seats=4)), sofa=({}, dict(seats=1)), table=({}, dict(seats=0), dict(seats=3, ends=True)),
            bed=({}, dict(pillows=0), dict(pillows=1), dict(pillows=2)), bar=({}, dict(seats=0), dict(seats=3))).items() for o in all_of for w, l in ((900, 500), (1600, 800), (2437.5, 1900))]
        script = 'const tenth=v=>Math.round(v*10)/10;' + (ROOT / 'drafttour/editor/basicplan.js').read_text(encoding='utf-8') + \
            ';console.log(JSON.stringify(JSON.parse(process.argv[1]).map(([type,w,l,o])=>basicPlan({type,...o},w,l))))'
        out = json.loads(subprocess.run(['node', '-e', script, json.dumps(cases)], capture_output=True, text=True, check=True).stdout)
        for (kind, w, l, o), drawn in zip(cases, out):
            _, outline, detail = symbols.SYMBOLS[kind](w, l, o)
            for name, ours in (('svg', symbols.svg([outline] if isinstance(outline, tuple) else outline)), ('detail', symbols.svg(detail))):
                with self.subTest(kind=kind, w=w, o=o, part=name):
                    self.assertEqual(NUMBER.sub('#', ours), NUMBER.sub('#', drawn[name]))
                    for a, b in zip(NUMBER.findall(ours), NUMBER.findall(drawn[name])):
                        self.assertLessEqual(abs(float(a) - float(b)), .1501)

    def test_the_model(self):
        items = [one('desk'), one('desk', chairs='none', height=1100), one('desk', chairs='dining', drawers='left', height=650), one('bed'), one('bed', headboard=0, pillows=0), one('bed', headboard=1500), one('sofa'), one('sofa', seats=5),
                 one('cupboard'), one('cupboard', height=900), one('divider', height=1800), one('coffee_table', height=600), one('table', seats=0), one('table', seats=0, height=900)]
        floors = [web.data(plan(i)) for i in items]
        for f in floors: f['fittings'] = []
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'floors.json').write_text(json.dumps(floors), encoding='utf-8')
            made = subprocess.run(['node', str(ROOT / 'tests/basics.cjs'), str(Path(folder) / 'floors.json')], capture_output=True, text=True)
        self.assertEqual(made.returncode, 0, made.stderr)
        desk, high, home, bed, bare, tall, sofa, wide, cupboard, low, divider, coffee, table, bar = json.loads(made.stdout)
        self.assertGreater(desk['mats'].get('mesh', 0), 0)
        self.assertNotIn('mesh', high['mats'])
        self.assertNotIn('mesh', home['mats'])
        self.assertAlmostEqual(high['oak'], 1.1, 3)
        self.assertAlmostEqual(bed['oak'], 1.05, 3); self.assertAlmostEqual(bare['oak'], .3, 3); self.assertAlmostEqual(tall['oak'], 1.5, 3)
        self.assertNotIn('white', bare['mats'])
        self.assertGreater(wide['mats']['fabric'], sofa['mats']['fabric'])
        for part, top in ((cupboard, 2.1), (low, .9), (divider, 1.8), (coffee, .6), (table, .75), (bar, .9)):
            self.assertAlmostEqual(part['oak'], top, 3)
            self.assertLessEqual(part['top'], top + .001)

    def test_other_plans_keep_their_light(self):
        scene = (VIEWER / 'scene.js').read_text(encoding='utf-8')
        self.assertEqual(scene.count('/*basics*/'), scene.count('/*endBasics*/'))
        self.assertNotIn('\n', ''.join(re.findall(r'/\*basics\*/(.*?)/\*endBasics\*/', scene, flags=re.S)))


if __name__ == '__main__':
    unittest.main()

"""The indoor shower: what a plan may say, how it is drawn, and that the tour, the drawing and Studio put its glass in the same place."""
import json
import re
import subprocess
import unittest
from pathlib import Path

import numpy as np
from shapely.geometry import Point

from drafttour import bake, model, showers, symbols, web
from drafttour.bake import NODE, program
import test_bathroom

SHOWER = dict(type='shower', at=[1000, 150, 2400, 1050])
ROOT = Path(__file__).resolve().parents[1]


class Showers(unittest.TestCase):
    load = test_bathroom.Bathroom.load

    def test_what_a_plan_may_say(self):
        item = lambda **o: web.data(m := self.load(SHOWER | o), m.floors)['items'][0]
        for o in ({}, dict(glass='front'), dict(glass=['front'], opening='right', metal='chrome')): self.assertFalse({'glass', 'opening', 'metal'} & set(item(**o)))      # what it is anyway
        self.assertEqual(item(glass=['right', 'front'])['glass'], ['front', 'right']); self.assertEqual(item(glass='none')['glass'], []); self.assertEqual(item(opening='left', metal='brass')['metal'], 'brass')
        for o, said in ((dict(glass='back'), 'glass must be front'), (dict(glass=[1]), 'glass must be front'), (dict(opening='up'), 'opening must be'), (dict(opening='left', glass='none'), 'opening needs glass'), (dict(metal='gold'), 'metal must be'),
                        (dict(metal=['black']), 'metal must be'), (dict(at=[1000, 150, 1600, 1050]), '700 mm or more'), (dict(type='basin', glass='front'), 'is for a shower')):
            with self.subTest(o=o), self.assertRaisesRegex(model.PlanError, said): self.load(SHOWER | o)

    def test_walk_in_or_door(self):
        self.assertIsNone(showers.parts(1400, {})['door']); self.assertEqual(showers.parts(1400, {})['panel'], [-700, 70])
        self.assertEqual(showers.parts(1400, dict(opening='left'))['panel'], [-70, 700]); self.assertGreater(showers.parts(1400, dict(opening='left'))['head'], 0)
        for w in (1200, 1500, 2400): self.assertTrue(500 <= w / 2 - showers.parts(w, {})['panel'][1] <= 700)
        self.assertEqual(showers.parts(900, {})['door'], [-250, 450]); self.assertEqual(showers.parts(800, {})['door'], [-400, 400]); self.assertIsNone(showers.parts(800, {})['panel'])
        self.assertIsNone(showers.parts(900, dict(glass=['left']))['door'])

    def test_stays_in_its_place(self):
        js = test_bathroom.BUILD.replace("p.mat === 'china'", 'true').replace('for (const p of s.parts) if (true) {', "for (const p of [...s.parts.filter(p => ['silver', 'black', 'brass', 'steel', 'stone', 'amber'].includes(p.mat) && (p.geo.computeBoundingBox(), p.geo.boundingBox.max.y < 2.4)), ...s.glass]) {")
        for w, l in ((700, 700), (800, 800), (900, 900), (1200, 800), (2000, 1000)):
            for o in ({}, dict(opening='left', metal='black'), dict(glass=['front', 'left', 'right'], metal='brass'), dict(glass='none')):
                with self.subTest(w=w, l=l, o=o):
                    m = self.load(dict(type='shower', at=[1000, 150, 1000 + w, 150 + l], **o))
                    done = subprocess.run([program('node', 'NODE', *NODE), '-e', js], cwd=ROOT, input=json.dumps(web.data(m, m.floors)), capture_output=True, text=True, timeout=60)
                    self.assertEqual(done.returncode, 0, done.stderr); s = json.loads(done.stdout); (x0, y0, z0), (x1, y1, z1) = s['china']
                    self.assertEqual(s['bad'], 0); self.assertTrue(x0 >= .999 and x1 <= 1.001 + w / 1000 and y0 >= -.001 and y1 < 2.3 and z0 >= .149 and z1 <= .151 + l / 1000 + .05 * (w < 1200), s['china'])      # the handle of a door stands out

    def test_glass_is_where_it_is_drawn(self):
        """The tour and Studio work out the glass themselves. Both must agree with the drawing."""
        plan = re.search(r'const showerGlass=.*?\n}\n', (ROOT / 'drafttour/editor/app.js').read_text(encoding='utf-8'), re.S)[0]
        js = "const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js');" + plan + """
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(([p,w,l,o])=>[build(T,p).glass.map(g=>{g.geo.computeBoundingBox();const b=g.geo.boundingBox;return [b.min.x,b.min.z,b.max.x,b.max.z]}),showerPlan(w,l,o).detail])))"""
        cases = [(w, 900, o) for w in (750, 900, 1400) for o in ({}, dict(opening='left'), dict(glass=['front', 'right']), dict(glass=['left']), dict(glass='none'))]
        rows = [(web.data(m := self.load(dict(type='shower', at=[1000, 150, 1000 + w, 150 + l], **o)), m.floors), w, l, o) for w, l, o in cases]
        done = subprocess.run([program('node', 'NODE', *NODE), '-e', js], cwd=ROOT, input=json.dumps(rows), capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-800:])
        for (w, l, o), (panes, detail) in zip(cases, json.loads(done.stdout), strict=True):
            q = showers.parts(w, model_opts(o)); want = [q[k] for k in ('panel', 'door') if q[k]]
            with self.subTest(w=w, o=o):
                mine = sorted([round(a * 1000 - 1000 - w / 2), round(b * 1000 - 1000 - w / 2)] for a, _, b, _ in panes if b - a > .02)
                self.assertEqual(len(mine), len(want)); [self.assertAlmostEqual(a, b, delta=5) for x, y in zip(mine, sorted(want)) for a, b in zip(x, y)]
                self.assertEqual(sum(b - a < .02 for a, _, b, _ in panes), sum(s in q['glass'] for s in ('left', 'right')))
                points = lambda path: sorted((round(float(x), 1), round(float(y), 1)) for x, y in re.findall(r'[ML](-?[\d.]+) (-?[\d.]+)', path))
                lines = [(p[0], -p[1]) for kind, *s in symbols.shower(w, l, model_opts(o))[2] if kind == 'p' and not s[1] and len(s[0]) == 2 and not s[0][0][2] for p in s[0]]
                got = points(detail)
                for x, y in lines: self.assertTrue(any(abs(x - a) < .2 and abs(y - b) < .2 for a, b in got), (x, y, got))

    def test_name_of_its_block(self):
        for o in ({}, dict(glass=[]), dict(glass=['front', 'left', 'right'], opening='left', metal='brass'), dict(glass=['right'], metal='black')):
            text = showers.written('SHOWER_1400X900' + showers.mark(o)); said = model.yaml.safe_load('{type: shower' + text + '}')
            self.assertEqual({k: v for k, v in said.items() if k != 'type'}, {k: v or 'none' for k, v in o.items()})
        self.assertEqual(showers.written('SHOWER_1400X900'), '')

    def test_other_plans_keep_their_light(self):
        text = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8')
        self.assertNotIn('shower', re.sub(r'/\*shower\*/.*?/\*endShower\*/', '', text, flags=re.S))


def model_opts(o):
    return {k: [] if v == 'none' else v for k, v in o.items()}

    def test_one_walks_into_a_shower_without_a_door(self):
        """The glass stands in the way, on whichever side the shower has it, and a way in stays free."""
        for face, at in (('down', [1000, 150, 3000, 1350]), ('right', [150, 1000, 1350, 3000])):
            for o, free in (dict(), True), (dict(opening='left'), True), (dict(glass='none'), True), (dict(glass=['front', 'left', 'right']), True), (dict(at=[at[0], at[1], at[0] + 900, at[1] + 900]), False):
                m = self.load(dict(type='shower', at=at, face=face) | o); i = m.items[0]; inside = i.area.buffer(-200)
                with self.subTest(face=face, **o): self.assertEqual(any(inside.contains(Point((k % m.nx + .5) * model.CELL, (k // m.nx + .5) * model.CELL)) for k in np.flatnonzero(np.repeat(np.arange(len(m.runs)) % 2, m.runs))), free)
        m = self.load(dict(type='shower', at=[1000, 150, 3000, 1350], face='down')); a, b = showers.parts(2000, {})['panel']
        self.assertTrue(m.blocks.contains(Point(2000 + (a + b) / 2, 1350))); self.assertFalse(m.blocks.intersects(Point(2000 + (b + 1000) / 2, 1350)))
        for o, k in ({}, 1), (dict(opening='left'), -1): m = self.load(dict(type='shower', at=[1000, 150, 3000, 1350], face='down') | o); self.assertAlmostEqual(m.blocks.distance(Point(2000 + k * 1000, 1350)) , 0, delta=1); self.assertFalse(m.blocks.intersects(Point(2000 + k * (b - 50), 1350)))

    def test_light_from_before_the_bar_moved_is_kept(self):
        """The bar over the glass is too thin to change the light, so what was calculated with the old one still counts."""
        project = ROOT / 'projects/reef-house'; m = model.load(project / 'plan.yaml'); self.assertIn('shower', {i['type'] for f in m.floors for i in web.data(f, m.floors)['items']})
        text = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8'); self.assertEqual(len(re.findall(r'/\*steady\*/', text)), 1)
        self.assertNotIn('/*', bake.STEADY_BEFORE); self.assertIn('k, z); }', bake.STEADY_BEFORE)
        for f in m.floors: self.assertEqual(bake.floor_light(f, m.floors, project, False, 1)[1], 'baked')


if __name__ == '__main__':
    unittest.main()

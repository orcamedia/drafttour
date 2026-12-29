"""Bathtubs, and tubs and bowls of clear coloured glass: what a plan may say, the drawings, the tour, the rendered pictures and Studio."""
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from drafttour import cad, dxf, model, symbols, tubs, web
from drafttour.bake import NODE, program
import test_bathroom
import test_render

ROOT = Path(__file__).resolve().parents[1]
TUB = dict(type='tub', at=[1000, 150, 2800, 1100])
AMBER = '#b5651d'
SCENE = """
const T = require('./drafttour/vendor/three.min.js'), s = require('./drafttour/viewer/scene.js')(T, JSON.parse(require('fs').readFileSync(0, 'utf8'))), all = new T.Box3(), mats = {};
let bad = 0;
for (const p of s.parts) { p.geo.computeBoundingBox(); all.union(p.geo.boundingBox); mats[p.mat] = (mats[p.mat] || 0) + 1; for (const v of p.geo.attributes.position.array) if (!Number.isFinite(v)) bad++; }
console.log(JSON.stringify({ bad, mats, at: [all.min.toArray(), all.max.toArray()], clear: Object.fromEntries(Object.entries(s.MATS).filter(([k]) => k.startsWith('tint ')).map(([k, v]) => [k, v.clear])), free: s.parts.filter(p => p.free).length }));
"""


class Tubs(unittest.TestCase):
    load = test_bathroom.Bathroom.load

    def scene(self, *items):
        done = subprocess.run([program('node', 'NODE', *NODE), '-e', SCENE], cwd=ROOT, input=json.dumps(web.data(m := self.load(*items), m.floors)), capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-800:]); return json.loads(done.stdout)

    def test_what_a_plan_may_say(self):
        item = lambda o: web.data(m := self.load(o), m.floors)['items'][0]
        self.assertFalse({'metal', 'height', 'tint'} & set(item(TUB | dict(metal='chrome', height=580))))      # what it is anyway
        self.assertEqual(item(TUB | dict(tint=AMBER, metal='brass', height=600))['height'], 600)
        for o, said in ((TUB | dict(at=[1000, 150, 2200, 1100]), '1300 mm or more'), (TUB | dict(at=[1000, 150, 2800, 800]), 'and 700 the other'), (TUB | dict(metal='gold'), 'metal must be'), (TUB | dict(height=300), 'height must be'),
                        (TUB | dict(tint='amber'), 'tint needs a colour'), (TUB | dict(tint=[1]), 'tint needs a colour'), (TUB | dict(glass='front'), 'is for a shower'), (dict(type='table', at=TUB['at'], tint=AMBER), 'for a tub or a basin'),
                        (dict(type='basin', at=[300, 150, 900, 600], tint=AMBER), 'needs a bowl')):
            with self.subTest(o=o), self.assertRaisesRegex(model.PlanError, said): self.load(o)

    def test_stays_in_its_place(self):
        for w, l in ((1300, 700), (1800, 950), (900, 1800)):
            for o in ({}, dict(tint=AMBER, metal='black', height=750)):
                with self.subTest(w=w, l=l, o=o):
                    s = self.scene(dict(type='tub', at=[1000, 150, 1000 + w, 150 + l], **o)); (x0, y0, z0), (x1, y1, z1) = s['at']; self.assertEqual(s['bad'], 0)
                    self.assertTrue(x0 >= .999 and x1 <= 1.001 + w / 1000 and y0 >= -.001 and y1 < 1.1 and z0 >= .149 and z1 <= .151 + l / 1000, s['at'])

    def test_glass_lets_light_through(self):
        name = 'tint ' + AMBER; s = self.scene(TUB | dict(tint=AMBER)); self.assertEqual(s['mats'][name], 1); self.assertNotIn('china', s['mats']); self.assertLess(s['clear'][name], .7); self.assertEqual(s['free'], 1)
        s = self.scene(TUB); self.assertEqual((s['clear'], s['free'], s['mats']['china']), ({}, 0, 1))
        for o, n in ((dict(at=[300, 150, 1400, 600], design='vanity'), 1), (dict(at=[300, 150, 1200, 600]), 1), (dict(at=[300, 150, 1900, 600]), 2)):
            self.assertEqual(self.scene(dict(type='basin', tint=AMBER, **o))['mats'][name], n)

    def test_in_a_rendered_picture(self):
        said = test_render.told(self.load(TUB | dict(tint=AMBER)))[0]['materials']; glass, = [o for o in said if o['kind'] == 'tint']; self.assertGreater(glass['color'][0], glass['color'][2] * 3)

    def test_the_drawing(self):
        points = tubs.ring(1800, 950); self.assertEqual([round(max(p[k] for p in points)) for k in (0, 1)], [900, 335]); self.assertEqual(round(min(p[1] for p in points)), -475)
        self.assertEqual(symbols.tub(1800, 950, {})[0], 'A-FIXTURE')
        for o in ({}, dict(metal='black'), dict(tint=AMBER), dict(tint='#00ff10', metal='brass')):
            for end in ('', '$0'): self.assertEqual(model.yaml.safe_load('{type: tub' + tubs.written('TUB_1800X950' + tubs.mark(o) + end) + '}'), dict(type='tub', **o))

    def test_other_plans_keep_their_light(self):
        """Without the marked parts scene.js says nothing of tubs or coloured glass, and bake leaves those parts out of the key of a plan without them."""
        text = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8'); rest = re.sub(r'/\*tint\*/.*?/\*endTint\*/\n?|/\*tub\*/.*?/\*endTub\*/\n?', '', text, flags=re.S)
        for word in ("'tint ", 'tinted(', 'tub:', 'bathtub'): self.assertNotIn(word, rest)

    def test_a_drawing_comes_back(self):
        """A tub that DraftTour drew keeps its size, its tap and its glass when the drawing is imported, and so do the bowls of a basin."""
        m = self.load(TUB | dict(tint=AMBER, metal='brass'), dict(type='basin', at=[2950, 150, 3800, 600], tint='#3d6fa8'))
        with tempfile.TemporaryDirectory() as home:
            cad.draw(m, Path(home), 'a'); dxf.write(dxf.read(Path(home) / 'a.dxf'), 'Back', Path(home) / 'b'); back = model.load(Path(home) / 'b/plan.yaml')
        tub, basin = [next(i for i in back.items if i.type == t) for t in ('tub', 'basin')]
        self.assertEqual((tub.w, tub.l, tub.turn, tub.opts), (1800, 950, m.items[0].turn, dict(tint=AMBER, metal='brass'))); self.assertEqual((basin.w, basin.opts), (850, dict(tint='#3d6fa8')))


if __name__ == '__main__':
    unittest.main()

"""Washbasins, vanities and toilets: what a plan may say, how they are drawn and what the tour builds."""
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from drafttour import bake, model, symbols, wall_finishes, web
from drafttour.bake import NODE, program

ROOT = Path(__file__).resolve().parents[1]
ROOM = dict(name='Bath', ceiling=2700, outline=[[0, 0], [4000, 0], [4000, 3000], [0, 3000]],
            walls=[[0, 0, 4000, 150], [0, 150, 150, 3000], [3850, 150, 4000, 3000], [150, 2850, 3850, 3000]],
            rooms=[dict(name='Bath', rects=[[150, 150, 3850, 2850]], stand=[2000, 2000], look=[2000, 150])])
BASIN = dict(type='basin', at=[300, 150, 1400, 600])

BUILD = """
const T = require('./drafttour/vendor/three.min.js'), build = require('./drafttour/viewer/scene.js');
const s = build(T, JSON.parse(require('fs').readFileSync(0, 'utf8'))), box = new T.Box3();
let bad = 0;
for (const p of s.parts) for (const n in p.geo.attributes) for (const v of p.geo.attributes[n].array) if (!Number.isFinite(v)) bad++;
for (const p of s.parts) if (p.mat === 'china') { p.geo.computeBoundingBox(); box.union(p.geo.boundingBox); }
const mats = {}; for (const p of s.parts) mats[p.mat] = (mats[p.mat] || 0) + 1;
console.log(JSON.stringify({ bad, mats, mirrors: s.mirrors, lights: s.lights.length, china: [box.min.toArray(), box.max.toArray()] }));
"""


class Bathroom(unittest.TestCase):
    def load(self, *items, **plan):
        with tempfile.TemporaryDirectory() as home:
            return model.parse(dict(ROOM, items=list(items), **plan), Path(home) / 'plan.yaml')

    def scene(self, *items, **plan):
        m = self.load(*items, **plan)
        done = subprocess.run([program('node', 'NODE', *NODE), '-e', BUILD], cwd=ROOT, input=json.dumps(web.data(m, m.floors)), capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_what_a_basin_may_have(self):
        item = lambda **o: web.data(m := self.load(BASIN | o), m.floors)['items'][0]
        self.assertEqual(item(design='vanity')['design'], 'vanity')
        self.assertIs(item(design='vanity', wall_lights=False)['wall_lights'], False)
        self.assertNotIn('wall_lights', item(design='vanity', wall_lights=True))
        self.assertNotIn('design', item(design='washbasin'))            # what a basin is anyway
        for o, said in ((dict(design='round'), 'design must be'), (dict(mirror=True), 'mirror must be'), (dict(design='vanity', wall_lights='no'), 'wall_lights must be'),
                        (dict(design='vanity', wall_lights=1), 'wall_lights must be'), (dict(wall_lights=False), 'needs design: vanity'),
                        (dict(type='table', design='vanity'), 'design must be'), (dict(model='arc_wash_stand', mirror='none'), 'mirror must be')):
            with self.subTest(o=o), self.assertRaisesRegex(model.PlanError, said):
                self.load(BASIN | o)

    def test_the_mirror(self):
        for o, arch in (({}, False), (dict(mirror='arched'), True), (dict(design='vanity'), True), (dict(design='vanity', mirror='square'), False)):
            with self.subTest(o=o):
                mirror, = self.scene(BASIN | o)['mirrors']
                self.assertEqual(bool(mirror['arch']), arch)
        self.assertEqual(self.scene(BASIN | dict(mirror='none'))['mirrors'], [])
        window = [dict(at=[300, 0, 1400, 150], sill=1000, head=2100)]
        self.assertEqual(self.scene(BASIN | dict(design='vanity'), windows=window)['mirrors'], [])

    def test_wall_lights(self):
        lamps = lambda **o: self.scene(BASIN | dict(design='vanity') | o)['mats'].get('lamp', 0)
        self.assertEqual(lamps(), 2)
        self.assertEqual(lamps(wall_lights=False), 0)
        self.assertEqual(lamps(at=[300, 150, 1100, 600]), 0)            # no room for them
        self.assertEqual(lamps(at=[300, 150, 1900, 600]), 4)            # on both sides of the mirror

    def test_pieces_stay_in_their_place(self):
        """Every size gives shapes without broken corners, inside the footprint that the walking routes go around."""
        for o in (dict(type='wc', at=[1000, 150, 1360, 750]), dict(type='wc', at=[1000, 150, 1400, 900]),
                  *(dict(type='basin', at=[1000, 150, 1000 + w, 150 + d], mirror='none', **more) for w, d in ((400, 300), (550, 450), (900, 500), (1600, 550)) for more in ({}, dict(design='vanity')))):
            with self.subTest(o=o):
                s = self.scene(o)
                self.assertEqual(s['bad'], 0)
                x0, d0, x1, d1 = (v / 1000 for v in o['at'])
                (lo_x, _, lo_z), (hi_x, high, hi_z) = s['china']
                self.assertLess(high, 1.1)
                self.assertGreaterEqual(lo_x, x0 - .001); self.assertLessEqual(hi_x, x1 + .001)
                self.assertGreaterEqual(lo_z, d0 - .001); self.assertLessEqual(hi_z, d1 + .001)

    def test_the_tap_beside_a_bowl_reaches_over_it(self):
        ends = """
const T = require('./drafttour/vendor/three.min.js'), build = require('./drafttour/viewer/scene.js');
const s = build(T, JSON.parse(require('fs').readFileSync(0, 'utf8'))), size = p => { p.geo.computeBoundingBox(); const b = p.geo.boundingBox; return [b.min.toArray(), b.max.toArray()]; };
const bowl = size(s.parts.filter(p => p.mat === 'china').sort((a, b) => b.geo.attributes.position.count - a.geo.attributes.position.count)[0]);
console.log(JSON.stringify({ bowl, brass: s.parts.filter(p => p.mat === 'brass').map(size) }));
"""
        for o in (dict(at=[300, 150, 1400, 600]), dict(at=[300, 150, 1100, 600]), dict(at=[150, 300, 600, 1400], face='right')):
            with self.subTest(o=o):
                m = self.load(BASIN | dict(design='vanity', mirror='none', wall_lights=False) | o)
                done = subprocess.run([program('node', 'NODE', *NODE), '-e', ends], cwd=ROOT, input=json.dumps(web.data(m, m.floors)), capture_output=True, text=True, timeout=60)
                self.assertEqual(done.returncode, 0, done.stderr)
                s = json.loads(done.stdout); (x0, _, z0), (x1, top, z1) = s['bowl']
                above = [((a[0] + b[0]) / 2, (a[2] + b[2]) / 2) for a, b in s['brass'] if a[1] > top]      # the parts of the tap that hang over the bowl
                self.assertTrue(any(x0 + .05 < x < x1 - .05 and z0 + .05 < z < z1 - .05 for x, z in above), above)

    def test_the_drawing_shows_the_bowls(self):
        rounds = lambda w, **o: sorted(round(s[1]) for s in symbols.basin(w, 500, o)[2] if s[0] == 'c')
        self.assertEqual(rounds(900), [0, 0])                            # one bowl with its tap behind it
        self.assertEqual(rounds(1600), [-400, -400, 400, 400])
        self.assertEqual(len(rounds(550)), 1)                            # one piece of china
        self.assertEqual(rounds(1100, design='vanity')[0], -50)          # the wall lights are to its right

    def test_plans_without_a_bathroom_keep_their_light(self):
        """The bake compares the code that draws. What bathrooms added is marked, so that it can be left out."""
        text = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8')
        text = re.sub(r'/\*shower\*/.*?/\*endShower\*/', '', text, flags=re.S)      # a plan without a shower
        text = re.sub(r'/\*tub\*/.*?/\*endTub\*/\n?', '', text, flags=re.S)      # or a bathtub
        text = re.sub(r'/\*sconce\*/.*?/\*endSconce\*/\n?', '', text, flags=re.S)      # or a light on a wall
        text = re.sub(r'/\*doorParts\*/.*?/\*endDoorParts\*/\n?', '', text, flags=re.S)      # or handles of brass on its doors
        plain = re.sub(r'(/\*bath\*/  basin: .*?/\*endBath\*/\n)', '', text, flags=re.S)
        plain = re.sub(r'/\*bath\*/.*?/\*endBath\*/', '', plain, flags=re.S)
        for word in ('china', 'brass', 'skinned', 'mirrors', 'vanity', 'toilet'):
            self.assertNotIn(word, plain)

    def test_handmade_tiles(self):
        finish = lambda **o: self.load(wall_finishes=[dict(room='Bath', kind='tile', **o)])
        self.assertEqual([f.pattern for f in finish(pattern='handmade').wall_finishes], ['handmade'])
        self.assertEqual(wall_finishes.TILES, dict(handmade=1.))
        for o in (dict(pattern='stripes'), dict(kind='wood', pattern='handmade'), dict(kind='wallpaper', pattern='handmade')):
            with self.subTest(o=o), self.assertRaisesRegex(model.PlanError, 'pattern'):
                self.load(wall_finishes=[dict(dict(room='Bath', kind='tile'), **o)])


    def test_china_is_baked_without_smudges(self):
        rng = np.random.default_rng(5)
        n = 600
        flat = np.column_stack([rng.uniform(0, .3, n), np.zeros(n), rng.uniform(0, .3, n)]).astype(np.float32)
        light = np.repeat(1 + rng.normal(0, .1, (2 * n, 1)), 3, axis=1)
        with tempfile.TemporaryDirectory() as folder:
            np.concatenate([flat, flat]).tofile(Path(folder) / 'pos.f32')
            np.tile(np.float32([0, 1, 0]), (2 * n, 1)).tofile(Path(folder) / 'nor.f32')
            got = bake.glaze(light, Path(folder), [dict(mat='china', n=n), dict(mat='oak', n=n)])
        self.assertLess(got[:n].std(), light[:n].std() / 3)
        self.assertAlmostEqual(got[:n].mean(), light[:n].mean(), delta=.02)
        np.testing.assert_array_equal(got[n:], light[n:])               # only the china

    def test_wooden_fronts(self):
        """The fronts of such a run carry a grain in metres, and brass bars take the place of the black ones."""
        js = """
        const T = require('./drafttour/vendor/three.min.js'), { buildThings } = require('./drafttour/viewer/things.js');
        const run = o => buildThings(T, { items: [{ type: 'cabinet', units: [['tall_unit', 500, { height: 2100, fronts: 2 }]], w: 500, l: 350, x: 0, d: 0, turn: 0, ...o }] }, {});
        console.log(JSON.stringify([{}, { wood: true, handles: 'brass', fronts: { tall: '#b98a5c' } }].map(o => run(o).map(t => { const uv = t.geo.attributes.uv; let high = 0; for (let i = 0; i < uv.count; i++) high = Math.max(high, uv.getY(i)); return [t.p.c, !!t.p.grain, high]; }))));
        """
        done = subprocess.run([program('node', 'NODE', *NODE), '-e', js], cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        plain, wood = json.loads(done.stdout)
        self.assertFalse(any(grain for _, grain, _ in plain))
        self.assertIn('#1b1b1c', [c for c, *_ in plain]); self.assertNotIn('#c3a063', [c for c, *_ in plain])
        self.assertIn('#c3a063', [c for c, *_ in wood])
        (color, _, high), = [q for q in wood if q[1]]
        self.assertEqual(color, '#b98a5c'); self.assertGreater(high, 2)


if __name__ == '__main__':
    unittest.main()

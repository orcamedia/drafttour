"""Ceilings with a curve: their shape, what follows it, the drawings, the light and Studio."""
import base64
import copy
import io
import json
import math
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
import yaml
from PIL import Image
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from drafttour import bake, ceilingcurves, ceilings, editor, model, sections, web
from drafttour.bake import shapes

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'examples/curved-ceilings.yaml'
RAW = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
FORMS = [dict(low=2400, high=2900, curve='vault'), dict(low=2400, high=5000, curve='vault', runs='down'), dict(low=2400, high=2700, curve='waves'), dict(low=2400, high=2700, curve='waves', waves=5, runs='down'),
         dict(low=2400, high=2700, curve='coved'), dict(low=2400, high=3200, curve='coved', edge=1500)]
WRONG = [(dict(low=2400, high=2700, curve='waves', waves=13), 'from 1 to 12', 'from 1 to 12'), (dict(low=2400, high=2700, curve='waves', waves=2.5), 'whole number', 'whole number'),
         (dict(low=2400, high=2700, curve='coved', edge=1376), 'edge must be from 100 to 1375', 'from 100 to 1375'), (dict(low=2400, high=2700, curve='coved', edge=50), 'edge must be from 100', 'from 100')]


def plan(ceiling=None, room=0, **o):
    raw = copy.deepcopy(RAW) | o
    if ceiling: raw['rooms'][room]['ceiling'] = ceiling
    return model.parse(raw, PLAN)


def whole(ps): return unary_union([Polygon(p[0], p[1:]) for p in ps])


class CeilingCurves(unittest.TestCase):
    def test_the_example(self):
        m = plan(); data = web.data(m, None)
        self.assertEqual((m.warnings, [r.heights for r in m.rooms]), ([], [(2650, 3000), (2500, 3700), (2600, 2950)]))
        for r in m.tall:                                   # every point has one ceiling
            here = [whole(t['polys']).intersection(r.region).area for t in data['tops']]
            self.assertAlmostEqual(sum(here), r.region.area, delta=200)
        self.assertEqual(sum('bend' in t for t in data['tops']), 64 + 24 + 41)
        self.assertEqual([p for _, p in m.caps], [(3850, 0, 0)])      # the roof over the vault is flat

    def test_heights(self):
        m = plan()
        for x, h in ((200, 2650), (1150, 3000), (2100, 2650), (1625, 2825), (7800, 2650)): self.assertAlmostEqual(ceilings.high(m, x, 3000), h, delta=1)      # four waves of 1900
        r = (1850 ** 2 + 1200 ** 2) / 2400                 # the vault is part of a circle, 3700 wide and 1200 high
        for d in (201, 500, 1100, 2050, 3000): self.assertAlmostEqual(ceilings.high(m, 9000, d), 3700 - r + math.sqrt(r ** 2 - (d - 2050) ** 2), delta=8)
        self.assertAlmostEqual(ceilings.high(m, 9900, 5400), 2950); self.assertAlmostEqual(ceilings.high(m, 8550, 5400), 2950, delta=1)
        self.assertAlmostEqual(ceilings.high(m, 7950 + 300, 5400), 2600 + 350 * math.sqrt(.75), delta=4)
        self.assertAlmostEqual(ceilings.high(m, 8100, 4100), 2600 + 350 * math.sqrt(1 - (550 / 600) ** 2), delta=6)      # in a corner the lower of its two sides
        m = plan(dict(low=2400, high=5000, curve='vault'), 1); self.assertEqual(m.rooms[1].heights, (2400, 5000))       # higher than half a circle
        m = plan(dict(low=2500, high=3700, curve='vault', runs='across', over=[7950, 200, 11800, 6800]), 1); self.assertEqual(m.rooms[1].heights, (2500, 3700)); self.assertAlmostEqual(ceilings.high(m, 9000, 3500), 3700, delta=1)

    def test_the_faces_close_the_gap(self):
        m = plan(); inner = [f for f in m.rises if max(f[4:]) <= 3700 and 200 <= min(f[1], f[3]) and max(f[1], f[3]) <= 3900 and min(f[0], f[2]) >= 7950 and max(f[0], f[2]) <= 11800]
        size = lambda f: ((f[7] + f[6]) - (f[4] + f[5])) / 2 * math.dist(f[:2], f[2:4])
        r = (1850 ** 2 + 1200 ** 2) / 2400; end = sum(max(0, 700 - r + math.sqrt(r ** 2 - (d - 1850) ** 2)) for d in range(3700))      # over the walls at 3000
        self.assertAlmostEqual(sum(map(size, inner)) / (2 * end), 1, places=2)
        # two rooms side by side with nothing between them: a face where one is higher, whichever that is
        raw = dict(name='T', ceiling=2700, outline=[[0, 0], [8000, 0], [8000, 4000], [0, 4000]], walls=[[0, 0, 8000, 200], [0, 3800, 8000, 4000], [0, 200, 200, 3800], [7800, 200, 8000, 3800]],
                   rooms=[dict(name='A', rects=[[200, 200, 4000, 3800]], ceiling=2600), dict(name='B', rects=[[4000, 200, 7800, 3800]], ceiling=dict(low=2400, high=2800, curve='waves', waves=2, runs='across'))])
        m = model.parse(raw, PLAN); between = [f for f in m.rises if f[0] == f[2] == 4000]
        want = sum(abs(ceilings.high(m, 4001, 200.5 + k) - 2600) for k in range(3600))
        self.assertAlmostEqual(sum(map(size, between)) / want, 1, places=2)

    def test_strips_are_shaded_as_round(self):
        for o in FORMS:
            for ring, p in ceilingcurves.strips(o, [0, 0, 4000, 3000]):
                if not p.bend: continue
                u, v, s, t, a, b, l, m = p.bend; along = [u * x + v * d for x, d in ring]
                with self.subTest(o=o, bend=p.bend):
                    self.assertAlmostEqual(min(along), min(s, t), delta=.1); self.assertAlmostEqual(max(along), max(s, t), delta=.1); self.assertLess(s, t); self.assertGreaterEqual(m - l, t - s - .2)      # it is longer than it looks from below
                    m = u * p[1] + v * p[2]; self.assertLessEqual(min(a, b) - .01, m) if abs(m) < 5 else None; self.assertLessEqual(m, max(a, b) + .01) if abs(m) < 5 else None      # the slope of a strip lies between those of its sides
        maker = shapes.Scene.__new__(shapes.Scene); maker.ears, maker.data, maker.solid = (lambda rings: [[0, 1, 2], [0, 2, 3]]), dict(span=10), []
        q = maker.sheet('ceil', [2.5, 0, 0], False, (.8,) * 3, [[[0, 0], [100, 0], [100, 100], [0, 100]]], True, [1, 0, 0, 100, .5, 0, 0, 100])
        self.assertTrue(np.allclose(np.linalg.norm(q.normals, axis=1), 1)); self.assertTrue((q.normals[:, 2] < 0).all())      # z is up there, and a ceiling looks down
        self.assertEqual({round(float(n[0] / -n[2]), 3) for n in q.normals}, {.5, 0})

    def test_what_follows_it(self):
        m = plan()
        for f in m.fittings:
            if 'at' in f and len(f['at']) == 2: self.assertAlmostEqual(f.get('top', 3000), ceilings.high(m, *f['at']), delta=1)
        low = plan(dict(low=1200, high=2900, curve='vault', runs='down'), 2)
        cells, on = [], False
        for n in low.runs: cells += [on] * n; on = not on
        free = lambda x, d: cells[int(d // 100) * low.nx + int(x // 100)]
        self.assertTrue(free(9900, 5800)); self.assertFalse(free(11700, 6300))       # nobody walks where it is too low

    def test_a_section_shows_it(self):
        m = plan(sections=[dict(name='A', at=[9000, -500, 9000, 7500], look='right')]); cut = sections.make(m, m.sections[0]).cuts
        at = lambda kind, d: cut[kind].intersection(LineString([(d + 500, 2450), (d + 500, 3950)])).bounds
        middle, side, lounge = (at('board', d) for d in (2050, 700, 5400))
        self.assertAlmostEqual(middle[1], 3700, delta=6); self.assertAlmostEqual(side[1], ceilings.high(m, 9000, 700), delta=6); self.assertAlmostEqual(lounge[1], 2950, delta=1)
        self.assertEqual(at('wall', 2050)[1::2], (3700, 3850))      # what closes the room, flat over the curve

    def test_openings_need_a_flat_part(self):
        self.assertEqual(len(plan(ceiling_openings=[dict(at=[9200, 5100, 10200, 5700])]).sky_data), 1)
        with self.assertRaisesRegex(model.PlanError, 'under one slope'): plan(ceiling_openings=[dict(at=[9200, 1000, 10200, 2000])])

    def test_wrong(self):
        more = [(dict(low=2400, high=2700, curve='dome'), 'curve must be vault, waves or coved'), (dict(low=2400, high=2700, curve='vault', waves=2), 'waves is for waves'), (dict(low=2400, high=2700, curve='coved', runs='down'), 'runs is for vault and waves'),
                (dict(low=2400, high=2700, curve='vault', runs='up'), 'runs must be across or down'), (dict(low=2400, high=2700, curve='vault', ridge='down'), 'give rise'), (dict(low=2400, high=2700, rise='up', edge=300), 'edge is for a ceiling with a curve'), (dict(low=2900, high=2700, curve='vault'), 'needs low and high')]
        for o, says in [(o, says) for o, says, _ in WRONG] + more:
            with self.subTest(o), self.assertRaisesRegex(model.PlanError, says): plan(o, 2)

    def test_studio_agrees(self):
        m = plan()
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'; editor.write(m, page)
            text = page.read_text(encoding='utf-8'); at = text.rindex('</script>')
            page.write_text(text[:at] + f';globalThis.FORMS={json.dumps(FORMS)};globalThis.WRONG={json.dumps([o for o, *_ in WRONG])};' + text[at:], encoding='utf-8', newline='\n')
            got = json.loads(subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'ceilingcurves'], text=True, encoding='utf-8', timeout=60))
        near = lambda a, b, by=.11: self.assertTrue(np.allclose(np.array(a, float), np.array(b, float), atol=by), (a, b))
        for o, there in zip(FORMS, got['forms']):
            here = ceilingcurves.strips(o, [0, 0, 4000, 3000]); self.assertEqual(len(here), len(there))
            for (ring, p), (r, q, bend) in zip(here, there): near(ring, r, 1e-6); near(p, q, 1e-6); self.assertEqual(p.bend is None, bend is None); near(p.bend or [0], bend or [0])
        there = web.data(m, None)
        self.assertEqual(len(got['tops']), len(there['tops']))
        for a, b in zip(got['tops'], there['tops']):
            near(a['plane'], b['plane'], 1e-6); self.assertAlmostEqual(a['area'], whole(b['polys']).area, delta=1500)      # to a tenth of a millimetre
            near(a['bend'] or [0], b.get('bend') or [0])
        inside = [f for f in there['rises'] if max(f[4:]) <= 3700 and 200 <= min(f[1], f[3]) and max(f[1], f[3]) <= 6800 and 200 <= min(f[0], f[2]) and max(f[0], f[2]) <= 11800]      # the build also has the outside of what rises above the roof
        def sides(faces):                                  # the build also ends a face where a door or a window does
            out = {}
            for x0, d0, x1, d1, *h in faces:
                key = (round(x0), None) if abs(x0 - x1) < 1 else (None, round(d0)); out.setdefault(key, []).append(Polygon([((x0 + d0) if key[0] is None else d0, h[0]), (x1 + d1 if key[0] is None else d1, h[1]), (x1 + d1 if key[0] is None else d1, h[2]), (x0 + d0 if key[0] is None else d0, h[3])]).buffer(0))
            return {k: unary_union(v) for k, v in out.items()}
        a, b = sides(got['rises']), sides(inside); self.assertEqual(set(a), set(b)); self.assertGreater(len(a), 0)
        for k in a: self.assertLess(a[k].symmetric_difference(b[k]).area, 2500)
        near(got['heights'], [ceilings.high(m, *p) for p in ([1150, 3000], [2100, 3000], [4000, 5000], [10000, 2050], [10000, 300], [8000, 5000], [9900, 5400], [11700, 4100])])
        self.assertEqual(got['low'], 0); near(sorted(got['lamps']), sorted(f.get('top', m.ceiling) for f in m.fittings))
        for said, (_, _, words) in zip(got['wrong'], WRONG): self.assertIn(words, said)
        self.assertEqual(got['fields'], [['c-kind', 'c-low', 'c-high', 'c-waves', 'c-runs'], ['c-kind', 'c-low', 'c-high', 'c-runs'], ['c-kind', 'c-low', 'c-high', 'c-edge']])
        self.assertEqual(got['notes'], ['ceiling 2650 to 3000 · 4 waves', 'ceiling 2500 to 3700 · vault', 'ceiling 2600 to 2950 · coved'])
        for o in got['starts']: plan(o, 2)                 # what Studio starts with can be built
        self.assertEqual(got['mirrored'], [r['ceiling'] for r in RAW['rooms']]); self.assertEqual(got['changed'], [2900, True])
        self.assertEqual([r.heights for r in model.parse(yaml.safe_load(got['saved']), PLAN).rooms], [r.heights for r in m.rooms])

    def test_a_wall_under_a_curve_has_one_patch_of_light(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'plan.json').write_text(json.dumps(web.data(plan(), None)), encoding='utf-8')
            code = """const T=require(process.argv[1]+'/vendor/three.min.js'),build=require(process.argv[1]+'/viewer/scene.js'),s=build(T,JSON.parse(require('fs').readFileSync(process.argv[2],'utf8')));
                console.log(JSON.stringify({size:s.SIZE,all:s.panels.map(p=>[p.lm,p.patch||null,p.o,p.u,p.v,p.len,p.from||null,p.n]),round:build.round([1,0,0,1000,.5,0,0,1200],.5,2)}))"""
            got = json.loads(subprocess.check_output(['node', '-e', code, str(ROOT / 'drafttour'), str(Path(d) / 'plan.json')], text=True, encoding='utf-8', timeout=60))
        shared = {}
        for lm, patch, *p in got['all']:
            if patch: shared.setdefault(tuple(patch), []).append((lm, *p))
        self.assertEqual(len(shared), 2);          # both ends of the vault, the only ceiling above the walls
        self.assertGreater(max(map(len, shared.values())), 10)
        for (x, y, w, h, turn), run in shared.items():
            for (a, b, c, e, t), *_ in run:                # each piece stays inside the patch
                self.assertEqual(t, turn); self.assertGreaterEqual(min(a - x, b - y), -1e-6); self.assertLessEqual(a + c, x + w + 1e-6); self.assertLessEqual(b + e, y + h + 1e-6)
            k = 1 if turn else 0; start = min(run, key=lambda r: r[5][0]); self.assertEqual(start[5][0], 0)
            dense = [(r[0][k + 2] - 1) / r[4][0] for r in run]; self.assertLess(max(dense) - min(dense), .01)      # and its light lies where the piece is
            for lm, o, u, v, size, begin, n in run:
                self.assertAlmostEqual(lm[k], (x, y)[k] + begin[0] * dense[0], delta=.02); self.assertAlmostEqual(math.dist([o[0], o[2]], [start[1][0], start[1][2]]), begin[0], delta=.003); self.assertAlmostEqual(o[1], begin[1], delta=.001)
        end = [(patch, o) for _, patch, o, u, v, size, begin, n in got['all'] if abs(o[0] - 11.8) < .001 and n[0] < -.9 and o[2] < 3.8]      # the end wall with its window: beside, below, above and under the curve
        self.assertGreater(len(end), 14); self.assertTrue(end[0][0]); self.assertEqual(len({tuple(p) for p, _ in end}), 1); self.assertLess(min(o[1] for _, o in end), .001)
        own = [lm for lm, patch, *_ in got['all'] if not patch] + [list(k) for k in shared]
        for i, (x, y, w, h, _) in enumerate(own):
            self.assertLessEqual(max(x + w, y + h), got['size'])
            for a, b, c, e, _ in own[:i]: self.assertFalse(x < a + c and a < x + w and y < b + e and b < y + h)
        self.assertEqual(got['round'], dict(slope=[.25, 0], flat=[.6, 2]))

    def test_light_from_above_the_ceiling_is_left_out(self):
        """A wall that rises above the ceiling in front of it is lit by the sun there. The tour would show that as a bright line along the ceiling."""
        strip = dict(plane=[2000, .5, 0], bend=[1, 0, 0, 2000, 0, 0, 0, 2000], polys=[[[[0, 0], [2000, 0], [2000, 1000], [0, 1000]]]])
        for turn in (0, 1):
            wall = dict(o=[0, 0, 0], u=[2, 0, 0], v=[0, 4, 0], n=[0, 0, 1], lm=[3, 5, *((41, 21) if turn else (21, 41)), turn])
            a = np.ones((60, 60, 3)); bake.above(a, wall, [strip]); part = a[5:5 + wall['lm'][3], 3:3 + wall['lm'][2], 0]
            part = part.T if turn else part
            for column, x in ((0, 0), (10, 1), (20, 2)):
                self.assertAlmostEqual(part[:, column].sum() * .1, 2 + .5 * x, delta=.16); self.assertTrue(part[0, column]); self.assertFalse(part[-1, column])
            self.assertEqual((a == 0).sum(), (part == 0).sum() * 3)        # nothing beside its patch
            bake.fill(a, a.max(2) <= 0); self.assertEqual(a.min(), 1)

    def test_the_ceiling_has_no_black_edge(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); lit = np.zeros((64, 64, 3)); lit[10:40, 10:40] = .3; lit[9, 10:40] = .001
            (d / 'scene.json').write_text(json.dumps(dict(panels=[], parts=[], total=3, corners=0)), encoding='utf-8')
            for n, a in dict(ceil=lit, floor=np.full((8, 8, 3), .3), small=np.full((3, 3), .3)).items(): np.save(d / n, a)
            for n in ('pos', 'nor'): np.eye(3, dtype=np.float32).tofile(d / f'{n}.f32')
            light = json.loads(bake.pack(d, 'x')[len('const LIGHT='):-2])
        shown = np.asarray(Image.open(io.BytesIO(base64.b64decode(light['ceil'].split(',')[1]))).convert('L')).astype(int)
        self.assertLess(shown.max() - shown.min(), 4)

    def test_the_picture_goes_on_from_strip_to_strip(self):
        for o in FORMS:
            ways = {}
            for _, p in ceilingcurves.strips(o, [0, 0, 4000, 3000]):
                if p.bend and p.bend[4:6] != [0, 0]: ways.setdefault((tuple(p.bend[:2]), p.bend[2] < (2000 if p.bend[0] else 1500) if o['curve'] == 'coved' else 0), []).append(p.bend)
            self.assertTrue(ways)
            for list_ in ways.values():
                list_.sort(key=lambda b: b[2])
                for a, b in zip(list_, list_[1:]): self.assertAlmostEqual(a[3], b[2], delta=.2); self.assertAlmostEqual(a[7], b[6], delta=.3)

    def test_other_plans_get_the_same_scene_without_the_blocks(self):
        text = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8'); left = re.sub(r'/\*vault\*/.*?/\*endVault\*/\n?', '', text, flags=re.S)
        self.assertNotIn('vault', left.lower()); self.assertLess(len(left), len(text))
        path = ROOT / 'examples/roof-windows.yaml'         # with sloped ceilings
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'left.js').write_text(left, encoding='utf-8', newline='\n'); (Path(d) / 'plan.json').write_text(json.dumps(web.data(model.load(path), None)), encoding='utf-8')
            code = """const T=require(process.argv[1]+'/vendor/three.min.js'),plan=require('fs').readFileSync(process.argv[3],'utf8'),made=f=>{const s=require(f)(T,JSON.parse(plan));return JSON.stringify([s.panels.map(({rise,...p})=>p),s.SIZE,s.parts.length])};
                console.log(made(process.argv[1]+'/viewer/scene.js')===made(process.argv[2]))"""
            self.assertEqual(subprocess.check_output(['node', '-e', code, str(ROOT / 'drafttour'), str(Path(d) / 'left.js'), str(Path(d) / 'plan.json')], text=True, timeout=60).strip(), 'true')


if __name__ == '__main__': unittest.main()

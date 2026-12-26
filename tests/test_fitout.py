"""What an office fit-out needs: drawers under a desk, lockers, a rack of its own height, a colour for the frames of
glass walls, lights that hang or sit on a ceiling without tiles, bends where ducts meet, and beams."""
from pathlib import Path
from unittest.mock import patch
import copy
import json
import re
import shutil
import subprocess
import tempfile
import unittest

import ezdxf
import numpy as np

from drafttour import bake, cad, model, symbols, web

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'
SCENE = ROOT / 'drafttour/viewer/scene.js'
NODE = shutil.which('node') or next((p for p in bake.NODE if Path(p).exists()), None)
MARKS = dict(desk=True, frame=True, locker=False, rack=False, hung=False, beam=True, bends=False, cone=False)     # True: the key takes the line break after it out too
DESK = dict(type='desk', at=[1000, 1000, 2200, 1530])      # faces down the page: the person looks up it, with x to the right
LINE = [400, 1000, 4700, 1000]


class FitOut(unittest.TestCase):
    def setUp(self):
        self.raw = model.read_yaml(START.read_text(encoding='utf-8'))

    def load(self, *items, **more):
        return model.parse(dict(self.raw, items=list(items), **more), START)

    def hung(self, *fittings, **more):
        return self.load(fittings=[dict(type='downlight', at=[2000, 5300]), *fittings], **more)

    def scene(self, m):
        """The scene as the bake gets it. Every part and panel knows where it is: lo and hi, each x, y, z in metres."""
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / 'plan.json').write_text(json.dumps(web.data(m, m.floors)), encoding='utf-8')
            (home / 'models.json').write_text('{}', encoding='utf-8')
            subprocess.run([NODE, ROOT / 'drafttour/bake/export.js', home / 'plan.json', home], check=True, timeout=60)
            scene = json.loads((home / 'scene.json').read_text(encoding='utf-8'))
            pos, first = np.fromfile(home / 'pos.f32', '<f4').reshape(-1, 3), 0
        for p in scene['parts']:
            own = pos[first:first + p['n']]
            p['lo'], p['hi'], first = own.min(0), own.max(0), first + p['n']
        for p in scene['panels']:
            corners = np.array([p['o'], np.add(p['o'], p['u']), np.add(p['o'], p['v']), np.add(np.add(p['o'], p['u']), p['v'])])
            p['lo'], p['hi'] = corners.min(0), corners.max(0)
        return scene

    def of(self, scene, mat, kind='parts'):
        return [p for p in scene[kind] if p['mat'] == mat]

    # ---------- a desk
    def test_a_desk_takes_drawers_and_can_leave_its_lamp_off(self):
        item = lambda **o: web.data(m := self.load(dict(DESK, **o)), m.floors)['items'][0]
        self.assertEqual([item(drawers=side).get('drawers') for side in ('left', 'right')], ['left', 'right'])
        self.assertIs(item(lamp=False)['lamp'], False)
        self.assertNotIn('lamp', item(lamp=True))            # what a desk has anyway, so the plan keeps its light
        self.assertNotIn('drawers', item())
        for o, said in ((dict(drawers='both'), 'drawers must be'), (dict(drawers=True), 'drawers must be'), (dict(lamp='off'), 'lamp must be'),
                        (dict(type='table', drawers='left'), 'drawers must be'), (dict(type='table', lamp=False), 'lamp must be'),
                        (dict(model='wooden_table', drawers='left'), 'drawers must be'), (dict(model='wooden_table', lamp=False), 'lamp must be')):
            with self.subTest(o=o), self.assertRaisesRegex(model.PlanError, said):
                self.load(dict(DESK, **o))

    def test_the_drawing_shows_the_drawers(self):
        plain, right, left = (symbols.desk(1200, 530, o)[2] for o in ({}, dict(drawers='right'), dict(drawers='left')))
        ends = lambda shapes: sorted({x for kind, pts, *_ in shapes if kind == 'p' for x, _, _ in pts if abs(x) in (300, 600)})
        self.assertEqual(ends(right), [300, 600])            # the unit is 300 wide, at the end that was asked for
        self.assertEqual(ends(left), [-600, -300])
        self.assertEqual(len(right) - len(plain), 3)         # its outline and the two lines between three drawers
        middle = lambda shapes: sum(x for _, pts, *_ in shapes[-4:] for x, _, _ in pts) / sum(len(pts) for _, pts, *_ in shapes[-4:])
        self.assertAlmostEqual(middle(right) - middle(plain), -150)      # the chair moves to the free side
        self.assertAlmostEqual(middle(left) - middle(plain), 150)

    @unittest.skipUnless(NODE, 'needs Node.js')
    def test_a_desk_in_the_tour(self):
        plain, right, left, dark = (self.scene(self.load(dict(DESK, **o))) for o in ({}, dict(drawers='right'), dict(drawers='left'), dict(lamp=False)))
        unit = lambda s: [p for p in self.of(s, 'oak', 'panels') if abs(p['lo'][1] - .03) < 1e-4]       # stands 30 mm above the floor, on its plinth
        self.assertEqual(unit(plain), [])
        for scene, (x0, x1) in ((right, (1.9, 2.2)), (left, (1.0, 1.3))):
            self.assertTrue(unit(scene))
            self.assertTrue(all(x0 - 1e-4 <= p['lo'][0] and p['hi'][0] <= x1 + 1e-4 and p['hi'][1] <= .71 + 1e-4 for p in unit(scene)))
        legs = lambda s: [p for p in self.of(s, 'black') if p['lo'][1] < 1e-4 and abs(p['hi'][1] - .71) < 1e-4]      # upright, floor to top
        self.assertEqual((len(legs(plain)), len(legs(right))), (4, 2))
        self.assertTrue(all(p['hi'][0] < 1.2 for p in legs(right)))          # the legs that are left are at the other end
        self.assertEqual(len(self.of(dark, 'black')), len(self.of(plain, 'black')) - 4)      # the four parts of its lamp

    # ---------- frames
    @unittest.skipUnless(NODE, 'needs Node.js')
    def test_frames_take_the_colour_of_the_palette(self):
        self.assertIn('frame', model.MATERIALS)
        black, brown = self.scene(model.parse(self.raw, START)), self.scene(model.parse(dict(self.raw, palette=dict(frame='#7a5c3e')), START))
        self.assertEqual((black['mats']['frame'], brown['mats']['frame']), ('#1d1d1e', '#7a5c3e'))
        self.assertEqual(self.of(black, 'frame'), [])
        self.assertTrue(self.of(brown, 'frame'))
        self.assertEqual(len(self.of(black, 'black')) - len(self.of(brown, 'black')), len(self.of(brown, 'frame')))     # the same parts, in another colour
        slide = copy.deepcopy(self.raw); slide['doors'][0]['slide'] = 'wall'          # the rail a sliding door hangs from is a frame too
        rail = lambda scene, mat: [p for p in self.of(scene, mat, 'panels') if abs(p['hi'][1] - p['lo'][1] - .05) < 1e-4 and p['lo'][1] > 2]
        black, brown = self.scene(model.parse(slide, START)), self.scene(model.parse(dict(slide, palette=dict(frame='#7a5c3e')), START))
        self.assertTrue(rail(black, 'black') and not rail(black, 'frame'))
        self.assertTrue(rail(brown, 'frame') and not rail(brown, 'black'))
        post = self.load(dict(type='box', at=[2000, 2000, 2050, 2050], above_floor=745, height=1900, material='frame'))
        self.assertEqual(post.items[0].opts['material'], 'frame')

    # ---------- lockers and racks
    def test_lockers(self):
        m = self.load(dict(type='locker', at=[1000, 1000, 3400, 1435]))
        self.assertTrue(m.items[0].solid)
        layer, outline, detail = symbols.SYMBOLS['locker'](2400, 435, {})
        self.assertEqual((layer, len(outline), len(detail)), ('A-JOINERY', 1, 3))      # four doors
        self.assertEqual(len(symbols.SYMBOLS['locker'](300, 435, {})[2]), 0)

    @unittest.skipUnless(NODE, 'needs Node.js')
    def test_lockers_and_racks_in_the_tour(self):
        tall = lambda scene, mat: max(p['hi'][1] for p in self.of(scene, mat, 'panels'))
        for height, top in ((None, 1.8), (2000, 2.0)):
            scene = self.scene(self.load(dict(type='locker', at=[1000, 1000, 3400, 1435], **(dict(height=height) if height else {}))))
            self.assertAlmostEqual(tall(scene, 'locker'), top, places=4)
            slots = [p for p in self.of(scene, 'black') if p['hi'][1] - p['lo'][1] < .011 and top - .25 < p['lo'][1] < top]
            self.assertEqual(len(slots), 12)                 # three for each of four doors
        rack = dict(type='shelf', at=[1000, 1000, 3000, 1600])
        usual, high, low = (self.scene(self.load(dict(rack, **o))) for o in ({}, dict(height=2438), dict(height=1200)))
        posts = lambda scene: max(p['hi'][1] for p in self.of(scene, 'black') if p['lo'][1] < 1e-4 and p['hi'][0] - p['lo'][0] < .04)      # upright, from the floor
        self.assertEqual([round(float(posts(s)), 3) for s in (usual, high, low)], [2.1, 2.438, 1.2])
        self.assertEqual([round(float(tall(s, 'shelf')), 2) for s in (usual, high, low)], [2.05, 2.43, 1.19])
        shelves = lambda scene: len({round(float(p['hi'][1]), 3) for p in self.of(scene, 'shelf', 'panels') if p['hi'][1] - p['lo'][1] < 1e-4})
        self.assertEqual([shelves(s) for s in (usual, high, low)], [10, 12, 6])       # the top and underside of 5, 6 and 3 shelves

    # ---------- under a ceiling without tiles
    def test_what_a_track_and_a_downlight_may_have(self):
        m = self.hung(dict(type='track', line=LINE, drop=315), dict(type='downlight', at=[2000, 2000], surface=90))
        self.assertEqual([(f.get('drop'), f.get('surface')) for f in m.fittings], [(None, None), (315, None), (None, 90)])
        self.assertEqual(m.warnings, [])
        for entry, said in ((dict(type='downlight', at=[2000, 2000], drop=100), 'drop is for'), (dict(type='track', line=LINE, surface=90), 'surface is for a downlight'),
                            (dict(type='downlight', at=[2000, 2000], surface=5), 'from 20 to 300'), (dict(type='downlight', at=[2000, 2000], surface=True), 'from 20 to 300'),
                            (dict(type='track', line=LINE, drop=-5), 'drop must be between 0 and 3000'), (dict(type='track', line=LINE, width=100), 'width is for')):
            with self.subTest(entry=entry), self.assertRaisesRegex(model.PlanError, said):
                self.hung(entry)
        low = self.hung(dict(type='track', line=LINE, drop=600)).warnings
        self.assertEqual(len(low), 1)
        self.assertRegex(low[0], r'track light at 400, 1000: its underside is 1930 mm')

    @unittest.skipUnless(NODE, 'needs Node.js')
    def test_lights_come_down_with_what_carries_them(self):
        lit = lambda *f: sorted(round(p['p'][1], 3) for p in self.scene(self.hung(*f))['lights'] if p['g'] == 'ceil')[:-1]      # without the downlight every plan here has
        up, down = lit(dict(type='track', line=LINE)), lit(dict(type='track', line=LINE, drop=315))
        self.assertTrue(up and len(up) == len(down))
        self.assertTrue(all(abs(a - b - .315) < 1e-3 for a, b in zip(up, down)))
        self.assertEqual((lit(dict(type='downlight', at=[2000, 2000])), lit(dict(type='downlight', at=[2000, 2000], surface=90))), ([2.68], [2.59]))
        wires = lambda *f: [p for p in self.of(self.scene(self.hung(*f)), 'black') if abs(p['hi'][1] - 2.7) < 1e-4 and p['hi'][0] - p['lo'][0] < .01 and p['hi'][1] - p['lo'][1] > .3]
        self.assertEqual((len(wires(dict(type='track', line=LINE))), len(wires(dict(type='track', line=LINE, drop=315)))), (0, 4))      # one at each end and two between
        can = self.of(self.scene(self.hung(dict(type='downlight', at=[2000, 2000], surface=90))), 'white')
        self.assertTrue(any(abs(p['hi'][1] - 2.7) < 1e-4 and abs(p['lo'][1] - 2.61) < 1e-4 and abs(p['hi'][0] - p['lo'][0] - .11) < 2e-3 for p in can))

    @unittest.skipUnless(NODE, 'needs Node.js')
    def test_a_corner_of_two_ducts_is_closed(self):
        for kind, o in (('duct', {}), ('duct', dict(depth=200)), ('pipe', {})):
            count = lambda a, b, **more: len(self.scene(self.hung(dict(type=kind, line=a, **o), dict(type=kind, line=b, **{**o, **more})))['parts'])
            apart = count([400, 1000, 2400, 1000], [2900, 1000, 2900, 3000])
            with self.subTest(kind=kind, o=o):
                self.assertEqual(count([400, 1000, 2400, 1000], [2400, 1000, 2400, 3000]) - count([400, 1000, 2400, 1000], [2400, 1500, 2400, 3500]), 1)     # they meet and turn
                self.assertEqual(count([400, 1000, 2400, 1000], [2900, 1000, 2900, 3000]), apart)
                self.assertEqual(count([400, 1000, 2400, 1000], [2400, 1000, 4400, 1000]), count([400, 1000, 2400, 1000], [2900, 1000, 4900, 1000]))      # straight on: no corner
                self.assertEqual(count([400, 1000, 2400, 1000], [2400, 1000, 2400, 3000], width=120), count([400, 1000, 2400, 1000], [2400, 1500, 2400, 3500], width=120))   # two sizes

    def test_a_beam(self):
        m = self.hung(dict(type='beam', line=LINE), dict(type='beam', line=[2400, 150, 2400, 5850], width=36, depth=202, drop=48, material='frame'))
        self.assertEqual(m.fittings[1], dict(type='beam', line=LINE, width=200, drop=0))
        self.assertEqual(m.fittings[2], dict(type='beam', line=[2400, 150, 2400, 5850], width=36, depth=202, drop=48, material='frame'))
        self.assertEqual(m.warnings, [])
        self.assertRegex(self.hung(dict(type='beam', line=LINE, depth=800)).warnings[0], r'beam at 400, 1000: its underside is 1900 mm')
        with self.assertRaisesRegex(model.PlanError, 'depth is for a duct, a beam or a floating light'):
            self.hung(dict(type='tray', line=LINE, depth=100))
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(m, Path(folder), 'plan')
            doc = ezdxf.readfile(Path(folder) / 'plan.dxf')
        drawn = [e for e in doc.modelspace() if e.dxf.layer == 'S-BEAM' and e.dxftype() == 'LWPOLYLINE']
        self.assertEqual(sorted(round(max(p[0] for p in e.get_points()) - min(p[0] for p in e.get_points())) for e in drawn), [36, 4300])     # at their width

    @unittest.skipUnless(NODE, 'needs Node.js')
    def test_a_beam_in_the_tour(self):
        scene = self.scene(self.hung(dict(type='beam', line=LINE, width=190, depth=120)))
        beam = [p for p in self.of(scene, 'white') if abs(p['hi'][1] - 2.7) < 1e-4 and abs(p['lo'][1] - 2.58) < 1e-4]
        self.assertEqual(len(beam), 4)                       # 4.3 m in lengths of 1.2 m at most
        self.assertAlmostEqual(float(max(p['hi'][0] for p in beam) - min(p['lo'][0] for p in beam)), 4.3, places=4)
        self.assertTrue(all(abs(p['hi'][2] - p['lo'][2] - .19) < 1e-4 for p in beam))
        self.assertEqual(self.of(scene, 'steel'), [])        # it hangs on nothing

    # ---------- baked light
    def test_additions_to_the_scene_are_marked(self):
        """The baked light of a plan without any of this must survive it: the key leaves the marked parts out."""
        text = SCENE.read_text(encoding='utf-8')
        rest = text
        for mark, line_too in MARKS.items():
            end = f'end{mark[0].upper()}{mark[1:]}'
            self.assertEqual(text.count(f'/*{mark}*/'), text.count(f'/*{end}*/'), mark)
            self.assertGreater(text.count(f'/*{mark}*/'), 0, mark)
            rest = re.sub(rf'/\*{mark}\*/.*?/\*{end}\*/' + ('\n?' if line_too else ''), '', rest, flags=re.S)
        self.assertNotRegex(rest, r'pedestal|FRAME|locker|rows \|\||surface|beam|met\[')
        simulate = lambda plan, key, *rest: 'const LIGHT=' + json.dumps(dict(key=key)) + ';'
        rack, duct = dict(type='shelf', at=[1000, 1000, 3000, 1600]), dict(type='duct', line=[400, 1000, 2400, 1000])
        same = dict(desk=self.load(DESK), lamp_on=self.load(dict(DESK, lamp=True)), rack=self.load(rack), starter=model.parse(self.raw, START),
                    track=self.hung(dict(type='track', line=LINE)), ducts=self.hung(duct, dict(type='duct', line=[2900, 1000, 2900, 3000]), dict(type='aircon', at=[2200, 4300], drop=60)))
        new = dict(drawers=self.load(dict(DESK, drawers='left')), dark=self.load(dict(DESK, lamp=False)), frame=model.parse(dict(self.raw, palette=dict(frame='#7a5c3e')), START),
                   locker=self.load(dict(type='locker', at=[1000, 1000, 3400, 1435])), tall=self.load(dict(rack, height=2438)), hung=self.hung(dict(type='track', line=LINE, drop=315)),
                   can=self.hung(dict(type='downlight', at=[2000, 2000], surface=90)), beam=self.hung(dict(type='beam', line=LINE)), cone=self.hung(dict(type='downlight', at=[2000, 2000], beam='narrow')),
                   corner=self.hung(duct, dict(type='duct', line=[2400, 1000, 2400, 3000])))
        with tempfile.TemporaryDirectory() as folder, patch.object(bake, 'run', simulate):
            before = Path(folder) / 'before/bake'
            for p in (before, before.parent / 'viewer'): p.mkdir(parents=True)
            (before.parent / 'viewer/scene.js').write_text(rest, encoding='utf-8')
            kept = {}
            for name, m in {**same, **new}.items():
                (Path(folder) / name).mkdir()
                kept[name] = bake.light(m, Path(folder) / name, True, 1)[0]
            with patch.object(bake, 'HERE', before):       # the file as it was before these were added
                for name, m in same.items():
                    with self.subTest(keeps=name): self.assertEqual(bake.light(m, Path(folder) / name, False, 1)[0], kept[name])
                for name, m in new.items():
                    with self.subTest(new=name): self.assertIsNone(bake.light(m, Path(folder) / name, False, 1)[0])


if __name__ == '__main__':
    unittest.main()

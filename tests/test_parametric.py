from pathlib import Path
from unittest.mock import patch
import json
import re
import shutil
import subprocess
import tempfile
import unittest

from drafttour import bake, editor, model, symbols, web

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'
SCENE = ROOT / 'drafttour/viewer/scene.js'
ROBE = dict(type='cupboard', at=[200, 200, 1550, 800], height=2200, material='oak', parametric=dict(panel=18, columns=3, feet=70))

TV = dict(type='cabinet', at=[200, 200, 2600, 650], height=420, above_floor=180, parametric=dict(fronts=4, radius=180, top=30))


class Parametric(unittest.TestCase):
    def test_invalid_parameters(self):
        plan = model.read_yaml(START.read_text(encoding='utf-8'))
        spec = dict(panel=22, rows=3, columns=3, doors=2, drawers=1, feet=0)
        item = dict(type='cabinet', at=[200, 200, 1400, 600], height=1200, parametric=spec)
        invalid = [dict(parametric=dict(spec, **change)) for change in (
            dict(rows=True), dict(columns=2.3), dict(doors=9), dict(drawers=-1), dict(panel=10),
            dict(feet=400), dict(unknown=1), dict(columns=9))]
        invalid += [dict(height=2900), dict(height='1000'), dict(material=[]), dict(model='desk'),
                    dict(parametric=None), dict(at=[100, 200, 400, 500]), dict(type='box'),
                    dict(type='table', parametric=dict(panel=30, leg=80, inset=120))]
        for change in invalid:
            with self.subTest(change=change), self.assertRaisesRegex(model.PlanError, 'parametric|item 1[.]height'):
                model.parse(dict(plan, items=[item | change]), START)

    def test_wardrobe(self):
        """A cupboard with parametric is a wardrobe made to measure: a door in each column, on a plinth."""
        plan = model.read_yaml(START.read_text(encoding='utf-8'))
        m = model.parse(dict(plan, items=[ROBE]), START)
        item = web.data(m, m.floors)['items'][0]
        self.assertEqual((item['type'], item['w'], item['l'], item['height']), ('cupboard', 1350, 600, 2200))
        self.assertEqual(item['parametric'], dict(panel=18, columns=3, feet=70))
        self.assertEqual(m.warnings, [])
        for change in (dict(columns=1), dict(columns=8), dict(feet=301), dict(rows=1), dict(columns=2.5), dict(panel=8)):      # doors 1350 and 169 wide are not doors
            with self.subTest(change=change), self.assertRaisesRegex(model.PlanError, 'parametric'):
                model.parse(dict(plan, items=[ROBE | dict(parametric=ROBE['parametric'] | change)]), START)
        with self.assertRaisesRegex(model.PlanError, 'above the plinth'):
            model.parse(dict(plan, items=[ROBE | dict(height=800, parametric=dict(panel=18, columns=3, feet=300))]), START)
        with self.assertRaisesRegex(model.PlanError, 'parametric'): model.parse(dict(plan, items=[ROBE | dict(model='wardrobe')]), START)

    def test_round_ends(self):
        """A cabinet with fronts is a sideboard: round at its front corners, lifted off the floor if you like."""
        plan = model.read_yaml(START.read_text(encoding='utf-8'))
        read = lambda spec=None, **more: model.parse(dict(plan, items=[TV | more | dict(parametric=TV['parametric'] | (spec or {}))]), START)
        m = read()
        item = web.data(m, m.floors)['items'][0]
        self.assertEqual(item['parametric'], dict(fronts=4, radius=180, top=30, color='#e3d3bd', top_color='#eeeae3', strip='brass', light=False))
        self.assertEqual(m.warnings, [])
        layer, outline, detail = symbols.kitchen(2400, 450, dict(parametric=item['parametric']))
        self.assertEqual((layer, len(outline[0][1]), detail), ('A-JOINERY', 6, []))
        self.assertAlmostEqual(outline[0][1][1][2], .41421, 4)                                   # a quarter of a circle, turning out
        self.assertEqual({p[2] for p in symbols.kitchen(2400, 450, dict(parametric=item['parametric'] | dict(radius=0)))[1][0][1]}, {0})
        read(at=[200, 200, 4600, 650], spec=dict(fronts=6))                                      # wider than other custom furniture
        for wrong, spec, more in (('radius', dict(radius=440), {}), ('200 mm wide', dict(fronts=10, radius=0, light=True), dict(at=[200, 200, 1200, 650])), ('gap below', dict(light=True), dict(above_floor=0)), ('color', dict(color='red'), {}),
                                  ('color', dict(color=None), {}), ('strip', dict(strip='gold'), {}), ('strip', dict(strip=[]), {}), ('light', dict(light=1), {}), ('expected', dict(rows=2), {}), ('expected', dict(panel=18), {}),
                                  ('150 mm of height', dict(top=80), dict(height=220)), ('height', {}, dict(height=1300)), ('in place of a material', {}, dict(material='oak')), ('type', {}, dict(type='sideboard')), ('expected', {}, dict(type='table'))):
            with self.subTest(wrong=wrong, spec=spec, more=more), self.assertRaisesRegex(model.PlanError, wrong): read(spec, **more)

    def test_notes_name_what_fits(self):
        """A wardrobe or a bed of the library that is stretched or squeezed into its place: the note says what fits there."""
        plan = model.read_yaml(START.read_text(encoding='utf-8'))
        notes = lambda **item: str(model.parse(dict(plan, items=[item]), START).warnings)
        self.assertIn('parametric: {panel: 18, columns: 3, feet: 70}', notes(type='cupboard', at=[200, 200, 1550, 800], model='wardrobe'))
        self.assertIn('parametric: {panel: 18, columns: 4, feet: 70}', notes(type='cupboard', at=[200, 200, 2000, 800], model=['wardrobe']))
        self.assertIn('use queen_bed: its mattress is 1500 wide', notes(type='bed', at=[200, 200, 1700, 2200], model='double_bed'))
        self.assertRegex(notes(type='bed', at=[200, 200, 1200, 2200], model='single_bed'), 'made smaller to fit a place 1000 wide. Write at: .x, d. of its middle to keep the real size\'')      # an older bed is as large as its covers
        self.assertNotIn('item 1', notes(type='bed', at=[200, 200, 1700, 2200], model='queen_bed'))      # a newer one is its mattress, so it fits as drawn

    def test_wardrobe_is_marked_in_the_scene(self):
        """The baked light of a plan with other custom furniture must survive this feature: the key leaves the marked part out."""
        text = SCENE.read_text(encoding='utf-8')
        rest = re.sub(r'  /\*robe\*/.*?/\*endRobe\*/\n', '', text, flags=re.S)
        self.assertEqual((text.count('/*round*/'), text.count('/*endRound*/')), (3, 3))
        self.assertNotIn('ideboard', re.sub(r'/\*round\*/.*?/\*endRound\*/', '', text, flags=re.S))
        self.assertEqual((text.count('/*robe*/'), text.count('/*endRobe*/')), (1, 1))
        self.assertNotIn('cupboard', re.search(r'/\*parametric\*/.*?/\*endParametric\*/', rest, re.S)[0])
        simulate = lambda plan, key, *rest: 'const LIGHT=' + json.dumps(dict(key=key)) + ';'
        plan = model.read_yaml(START.read_text(encoding='utf-8'))
        case = dict(type='cabinet', at=[200, 200, 1400, 600], height=1200, parametric=dict(panel=22, rows=3, columns=3, doors=2, drawers=1, feet=0))
        plain, robe = (model.parse(dict(plan, items=[item]), START) for item in (case, ROBE))
        with tempfile.TemporaryDirectory() as folder, patch.object(bake, 'run', simulate):
            one, two, before = Path(folder) / 'one', Path(folder) / 'two', Path(folder) / 'before/bake'
            for p in (one, two, before, before.parent / 'viewer'): p.mkdir(parents=True)
            (before.parent / 'viewer/scene.js').write_text(rest, encoding='utf-8')
            kept = [bake.light(m, p, True, 1)[0] for m, p in ((plain, one), (robe, two))]
            with patch.object(bake, 'HERE', before):       # the file as it was before the feature
                self.assertEqual(bake.light(plain, one, False, 1)[0], kept[0])
                self.assertIsNone(bake.light(robe, two, False, 1)[0])

    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(START), page)
            draft = subprocess.check_output(['node', ROOT/'tests/editor.cjs', page, 'parametric'],
                                            text=True, timeout=45)
            path = page.with_suffix('.yaml')
            path.write_text(draft, encoding='utf-8')
            m = model.load(path)
            cabinet, table, robe, tv = web.data(m, m.floors)['items'][-4:]
            self.assertEqual((tv['type'], tv['w'], tv['l'], tv['height'], tv['above_floor'], tv['parametric']['fronts']), ('cabinet', 2400, 450, 420, 150, 3))
            self.assertEqual((robe['type'], robe['w'], robe['l'], robe['height'], robe['parametric']), ('cupboard', 1500, 600, 2200, dict(panel=18, columns=3, feet=70)))
            self.assertEqual((cabinet['w'], cabinet['l'], cabinet['height']), (1500, 420, 800))
            self.assertEqual(cabinet['parametric']['drawers'], 2)
            self.assertTrue(cabinet['detail'])
            self.assertEqual(table['parametric']['inset'], 70)
            self.assertEqual(table['seats'], 0)
            self.assertFalse(table['detail'])
            editor.write(m, page)

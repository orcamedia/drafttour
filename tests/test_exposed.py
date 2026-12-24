"""Services in the open under a ceiling: air ducts, pipes, cable trays, and an air conditioner that hangs down."""
from pathlib import Path
from unittest.mock import patch
import json
import re
import tempfile
import unittest

import ezdxf
from drafttour import bake, cad, model, web

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'
SCENE = ROOT / 'drafttour/viewer/scene.js'
LIGHT = dict(type='downlight', at=[1400, 1800])


class Exposed(unittest.TestCase):
    def setUp(self):
        self.raw = model.read_yaml(START.read_text(encoding='utf-8'))

    def load(self, *fittings):
        return model.parse(dict(self.raw, fittings=[LIGHT, *fittings]), START)

    def test_sizes_are_filled_in(self):
        m = self.load(dict(type='duct', line=[400, 1000, 4700, 1000]), dict(type='pipe', line=[400, 600, 400, 3000], width=40, material='black'),
                      dict(type='tray', line=[400, 3000, 3300, 3000], drop=300), dict(type='duct', line=[400, 4000, 3300, 4000], width=500, depth=250), dict(type='aircon', at=[2200, 4300], drop=60))
        got = web.data(m, m.floors)['fittings'][1:]
        self.assertEqual([(f['type'], f['width'], f['drop']) for f in got[:4]], [('duct', 300, 100), ('pipe', 40, 60), ('tray', 300, 300), ('duct', 500, 100)])
        self.assertEqual((got[1]['material'], got[3]['depth'], got[4]['drop']), ('black', 250, 60))
        self.assertNotIn('depth', got[0])
        self.assertEqual(m.warnings, [])
        self.assertEqual(model.FITTINGS['duct'], 'line')

    def test_other_fittings_stay_as_they_were(self):
        fittings = web.data(self.load(dict(type='aircon', at=[2200, 4300]), dict(type='track', line=[500, 2100, 3000, 2100])), None)['fittings']
        self.assertEqual(fittings, [LIGHT, dict(type='aircon', at=[2200, 4300]), dict(type='track', line=[500, 2100, 3000, 2100])])

    def test_validation(self):
        line = [400, 1000, 4700, 1000]
        for entry, said in ((dict(type='duct', line=[400, 1000, 4700, 1200]), 'straight'), (dict(type='duct', at=[400, 1000]), 'line'),
                            (dict(type='pipe', line=line, depth=100), 'depth is for a duct'), (dict(type='track', line=line, width=100), 'width is for a duct, pipe, tray or beam'),
                            (dict(type='downlight', at=[400, 1000], drop=100), 'drop is for'), (dict(type='tray', line=line, material='gold'), 'unknown material "gold"'),
                            (dict(type='duct', line=line, width=5), 'width must be between 10 and 3000'), (dict(type='duct', line=line, depth='deep'), 'depth must be'),
                            (dict(type='aircon', at=[2200, 4300], drop=-1), 'drop must be between 0 and 3000'), (dict(type='aircon', at=[2200, 4300], width=900), 'width is for')):
            with self.subTest(entry=entry), self.assertRaisesRegex(model.PlanError, said):
                self.load(entry)

    def test_warnings(self):
        duct = dict(type='duct', line=[400, 1000, 4700, 1000])
        m = model.parse(dict(self.raw, fittings=[duct]), START)
        self.assertEqual(len(m.warnings), 1)
        self.assertIn('no lights are listed', m.warnings[0])
        m = self.load(dict(duct, width=400, drop=400), dict(type='aircon', at=[2200, 4300], drop=500))
        self.assertEqual(len(m.warnings), 2)
        self.assertIn('air duct at 400, 1000: its underside is 1900 mm above the floor', m.warnings[0])
        self.assertIn('air conditioner at 2200, 4300: its underside is 1990 mm', m.warnings[1])
        self.assertEqual(model.parse(dict(self.raw, fittings=[]), START).warnings, [])

    def test_a_room_open_to_the_floor_above_has_room_for_more(self):
        """The warning looks at the real ceiling, which the floor above gives."""
        shell, walls = [[0, 0], [8000, 0], [8000, 6000], [0, 6000]], [[0, 0, 8000, 200], [0, 5800, 8000, 6000], [0, 0, 200, 6000], [7800, 0, 8000, 6000]]
        ducts = [dict(type='duct', line=[x, 1000, x + 3000, 1000], width=400, drop=400) for x in (500, 4500)]      # under the normal ceiling, and in the room that is open above
        m = model.parse(dict(name='T', ceiling=2700, start=dict(at=[1000, 1000]), floors=[
            dict(name='G', outline=shell, walls=walls, fittings=[LIGHT, *ducts], rooms=[dict(name='Hall', rects=[[200, 200, 4000, 5800]]), dict(name='Den', rects=[[4000, 200, 7800, 5800]], ceiling='open')]),
            dict(name='F', outline=shell, walls=walls, rooms=[dict(name='Loft', rects=[[200, 200, 7800, 5800]])])]), START)
        self.assertEqual([f.get('top') for f in m.floors[0].fittings[1:]], [None, 5700])
        low = [w for w in m.warnings if 'underside' in w]
        self.assertEqual(len(low), 1)
        self.assertTrue(low[0].startswith('G: air duct at 500, 1000'), low)

    def test_the_examples_in_the_starter_plan_work(self):
        text = START.read_text(encoding='utf-8')
        lines = text[text.index('# fittings:'):].split('\n\n')[0].splitlines()
        shown = model.read_yaml('\n'.join(l[2:] for l in lines if l.startswith(('# fittings:', '#   - '))))['fittings']
        self.assertEqual([f['type'] for f in shown], ['track', 'pendant', 'downlight', 'panel', 'cove', 'aircon', 'duct', 'pipe', 'tray', 'aircon', 'beam', 'track', 'downlight', 'led_ceiling', 'floating'])
        m = model.parse(dict(self.raw, fittings=shown[:5] + shown[6:]), START)        # one air conditioner at that place
        self.assertEqual(m.warnings, [])

    def test_drawing(self):
        m = self.load(dict(type='duct', line=[400, 1000, 4700, 1000], width=350), dict(type='pipe', line=[400, 600, 400, 3000]), dict(type='tray', line=[400, 3000, 3300, 3000]))
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(m, Path(folder), 'plan')
            doc = ezdxf.readfile(Path(folder) / 'plan.dxf')
        on = lambda layer: [e for e in doc.modelspace() if e.dxf.layer == layer]
        for layer in ('M-HVAC', 'P-PIPE', 'E-POWER', 'E-LIGHT'):
            self.assertTrue(doc.layers.get(layer).is_off())
            self.assertTrue(on(layer), layer)
        duct = next(e for e in on('M-HVAC') if e.dxftype() == 'LWPOLYLINE')
        xs, ys = zip(*[p[:2] for p in duct.get_points()])
        self.assertEqual((max(xs) - min(xs), max(ys) - min(ys)), (4300, 350))       # at its real width
        self.assertIn('AD', [e.dxf.text for e in on('M-HVAC') if e.dxftype() == 'TEXT'])

    def test_additions_to_the_scene_are_marked(self):
        """The baked light of a plan without these must survive this feature: the key leaves the marked parts out."""
        text = SCENE.read_text(encoding='utf-8')
        rest = re.sub(r'/\*exposed\*/.*?/\*endExposed\*/', '', text, flags=re.S)
        rest = re.sub(r'/\*led\*/.*?/\*endLed\*/', '', rest, flags=re.S)     # test_led_ceiling.py
        rest = re.sub(r'/\*beam\*/.*?/\*endBeam\*/\n?|/\*bends\*/.*?/\*endBends\*/', '', rest, flags=re.S)     # added later with marks of their own (test_fitout.py)
        self.assertEqual(text.count('/*exposed*/'), text.count('/*endExposed*/'))
        self.assertNotRegex(rest, r'duct|tray|pipe:|cassette|hung\(')
        simulate = lambda plan, key, *rest: 'const LIGHT=' + json.dumps(dict(key=key)) + ';'
        plain, hung = self.load(dict(type='aircon', at=[2200, 4300])), self.load(dict(type='pipe', line=[400, 600, 400, 3000]))
        with tempfile.TemporaryDirectory() as folder, patch.object(bake, 'run', simulate):
            one, two, before = Path(folder) / 'one', Path(folder) / 'two', Path(folder) / 'before/bake'
            for p in (one, two, before, before.parent / 'viewer'): p.mkdir(parents=True)
            (before.parent / 'viewer/scene.js').write_text(rest, encoding='utf-8')
            kept = [bake.light(m, p, True, 1)[0] for m, p in ((plain, one), (hung, two))]
            with patch.object(bake, 'HERE', before):       # the file as it was before the feature
                self.assertEqual(bake.light(plain, one, False, 1)[0], kept[0])
                self.assertIsNone(bake.light(hung, two, False, 1)[0])


if __name__ == '__main__':
    unittest.main()

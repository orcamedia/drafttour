"""Ceilings with hidden light: a lowered border or panel with a strip behind its edge, and long lights that float on wires."""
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
EXAMPLE = ROOT / 'examples/ceiling-lights.yaml'
SCENE = ROOT / 'drafttour/viewer/scene.js'
AT = [200, 200, 4800, 5800]
LINE = [6000, 600, 6000, 3000]


class LedCeiling(unittest.TestCase):
    def setUp(self):
        self.raw = model.read_yaml(START.read_text(encoding='utf-8'))

    def load(self, *fittings, **more):
        return model.parse(dict(self.raw, fittings=[dict(type='downlight', at=[6400, 4300]), *fittings], **more), START)

    def test_sizes_are_filled_in(self):
        m = self.load(dict(type='led_ceiling', at=AT), dict(type='floating', line=LINE), dict(type='led_ceiling', at=[5300, 3500, 7500, 5500], form='panel', drop=100, tone='cool'))
        self.assertEqual(web.data(m, m.floors)['fittings'][1:], [
            dict(type='led_ceiling', at=AT, width=500, drop=150, form='border'), dict(type='floating', line=LINE, width=200, depth=100, drop=400),
            dict(type='led_ceiling', at=[5300, 3500, 7500, 5500], drop=100, form='panel', tone='cool')])
        self.assertEqual(m.warnings, [])

    def test_validation(self):
        led, floating = dict(type='led_ceiling', at=AT), dict(type='floating', line=LINE)
        for entry, said in ((dict(led, at=[200, 200]), 'expected 4 numbers'), (dict(led, at=[200, 200, 1500, 5800]), 'at least 1400 each way'), (dict(led, width=2200), 'at least 4800 each way'),
                            (dict(led, width=100), 'width must be 200 or more'), (dict(led, drop=20), 'drop must be from 80 to 1000'), (dict(led, form='round'), 'form must be border or panel'),
                            (dict(led, form='panel', width=300), 'width is for a border'), (dict(led, form='panel', at=[200, 200, 700, 5800]), 'at least 600 each way'),
                            (dict(led, tone='pink'), 'tone must be warm, neutral or cool'), (dict(led, shine='up'), 'shine is for floating'), (dict(led, depth=100), 'depth is for a duct'),
                            (dict(led, material='gold'), 'unknown material "gold"'), (dict(floating, shine='left'), 'shine must be up, down or both'), (dict(floating, form='panel'), 'form is for led_ceiling'),
                            (dict(floating, width=20), 'width must be 60 or more'), (dict(floating, drop=10), 'drop 50 or more'), (dict(floating, line=[6000, 600, 6300, 3000]), 'straight'),
                            (dict(type='downlight', at=[400, 1000], tone='warm'), 'tone is for floating or led_ceiling')):
            with self.subTest(entry=entry), self.assertRaisesRegex(model.PlanError, said):
                self.load(entry)

    def test_what_hangs_under_the_lowered_part(self):
        """Lamps in the border start at its underside, and those in the raised middle at the ceiling."""
        lamps = [dict(type='downlight', at=[450, 450]), dict(type='downlight', at=[2500, 3000]), dict(type='pendant', at=[450, 3000], height=2600), dict(type='track', line=[1000, 400, 4000, 400]),
                 dict(type='track', line=[450, 3000, 4000, 3000])]
        m = self.load(dict(type='led_ceiling', at=AT, drop=200), *lamps)
        got = m.fittings[2:]
        self.assertEqual([f.get('top') for f in got], [2500, None, 2500, 2500, None])
        self.assertEqual(got[2]['height'], 2350)
        m = self.load(dict(type='led_ceiling', at=AT, drop=200, form='panel'), *lamps[:2])
        self.assertEqual([f.get('top') for f in m.fittings[2:]], [2500, 2500])

    def test_warnings(self):
        said = self.load(dict(type='led_ceiling', at=AT, drop=800), dict(type='floating', line=LINE, drop=700)).warnings
        self.assertTrue(any(w.startswith('LED ceiling at 200, 200') and 'its underside is 1900 mm above the floor' in w for w in said), said)
        self.assertTrue(any(w.startswith('floating light at 6000, 600') and '1900 mm' in w for w in said), said)
        self.assertTrue(any('covers the top of a' in w for w in said), said)

    def test_only_these_lights(self):
        """They are lights: a floor with nothing else has no warning about missing lamps."""
        for f in (dict(type='led_ceiling', at=AT), dict(type='floating', line=LINE)):
            self.assertEqual(model.parse(dict(self.raw, fittings=[f]), START).warnings, [])

    def test_example_and_drawing(self):
        m = model.load(EXAMPLE)
        self.assertEqual(m.warnings, [])
        self.assertEqual([f['top'] for f in m.fittings if f['type'] == 'downlight'], [2800] * 4)
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(m, Path(folder), 'plan')
            doc = ezdxf.readfile(Path(folder) / 'plan.dxf')
        on = [e for e in doc.modelspace() if e.dxf.layer == 'E-LIGHT']
        sizes = []
        for e in on:
            if e.dxftype() == 'LWPOLYLINE':
                xs, ys = zip(*[p[:2] for p in e.get_points()]); sizes.append((round(max(xs) - min(xs)), round(max(ys) - min(ys))))
        for size in ((5250, 6700), (3850, 5300), (260, 5600)): self.assertIn(size, sizes)      # the room, the raised middle, a floating light
        self.assertLessEqual({'LED CEILING', 'FL'}, {e.dxf.text for e in on if e.dxftype() == 'TEXT'})

    def test_additions_to_the_scene_are_marked(self):
        """The baked light of a plan without these must survive this feature: the key leaves the marked parts out."""
        text = SCENE.read_text(encoding='utf-8')
        rest = re.sub(r'/\*sconce\*/.*?/\*endSconce\*/\n?', '', text, flags=re.S)      # a light on a wall has a glow as well, in marks of its own
        rest = re.sub(r'/\*sign\*/.*?/\*endSign\*/\n?', '', rest, flags=re.S)             # and so do letters with light behind them
        rest = re.sub(r'/\*led\*/.*?/\*endLed\*/', '', rest, flags=re.S)
        self.assertEqual(text.count('/*led*/'), text.count('/*endLed*/'))
        self.assertNotRegex(rest, r'halo|led_ceiling|floating:|TONE')
        simulate = lambda plan, key, *rest: 'const LIGHT=' + json.dumps(dict(key=key)) + ';'
        plain, lit = self.load(dict(type='track', line=[500, 2100, 3000, 2100])), self.load(dict(type='led_ceiling', at=AT))
        with tempfile.TemporaryDirectory() as folder, patch.object(bake, 'run', simulate):
            one, two, before = Path(folder) / 'one', Path(folder) / 'two', Path(folder) / 'before/bake'
            for p in (one, two, before, before.parent / 'viewer'): p.mkdir(parents=True)
            (before.parent / 'viewer/scene.js').write_text(rest, encoding='utf-8')
            kept = [bake.light(m, p, True, 1)[0] for m, p in ((plain, one), (lit, two))]
            with patch.object(bake, 'HERE', before):       # the file as it was before the feature
                self.assertEqual(bake.light(plain, one, False, 1)[0], kept[0])
                self.assertIsNone(bake.light(lit, two, False, 1)[0])


if __name__ == '__main__':
    unittest.main()

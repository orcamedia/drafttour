import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

from plan2tour import bake, model, web


class LightingTests(unittest.TestCase):
    def test_lighting_reaches_every_level_and_viewer(self):
        path = Path(__file__).resolve().parents[1] / 'projects/reef-house/plan.yaml'
        raw = yaml.safe_load(path.read_text())
        raw.update(sun=[1, 2, -3], lighting=dict(direct=.85, softness=.6, exposure=1.2))
        building = model.parse(raw, path)
        self.assertGreater(len(building.floors), 1)
        for floor in building.floors:
            self.assertEqual(floor.lighting, raw['lighting'])
            self.assertEqual(floor.sun, raw['sun'])
        with tempfile.TemporaryDirectory() as folder:
            html = Path(folder) / 'tour.html'
            web.write(building, html)
            text = html.read_text()
            plan = json.JSONDecoder().raw_decode(text.split('const PLAN=', 1)[1])[0]
            self.assertEqual(plan['lighting'], raw['lighting'])
            self.assertIn('function createDaylight(', text)

    def test_bake_uses_sun_and_lamps_but_exposure_stays_live(self):
        path = Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'
        m = model.load(path)
        m.lighting = dict(lamps=.3, direct=1.2, exposure=1.1)

        def simulate(plan, key, samples, shapes):
            self.assertEqual(json.loads(plan)['lighting'], dict(lamps=.3, direct=1.2))
            return 'const LIGHT=' + json.dumps(dict(key=key)) + ';'

        with tempfile.TemporaryDirectory() as folder, patch.object(bake, 'run', simulate):
            baked, _ = bake.light(m, Path(folder), True, 1)
            m.lighting['exposure'] = .8
            self.assertEqual(bake.light(m, Path(folder), False, 1)[0], baked)
            m.lighting['lamps'] = 1
            self.assertIsNone(bake.light(m, Path(folder), False, 1)[0])

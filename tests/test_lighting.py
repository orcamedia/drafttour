import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import yaml

from drafttour import bake, model, web
from drafttour.bake.blender_lighting import set_daylight


class LightingTests(unittest.TestCase):
    def test_lighting_reaches_every_level_and_viewer(self):
        path = Path(__file__).resolve().parents[1] / 'projects/reef-house/plan.yaml'
        raw = yaml.safe_load(path.read_text(encoding='utf-8'))
        raw.update(sun=[1, 2, -3], lighting=dict(direct=.85, softness=.6, exposure=1.2, lamps=.9))     # the house has lamps, which start off unless the plan says otherwise
        building = model.parse(raw, path)
        self.assertGreater(len(building.floors), 1)
        for floor in building.floors:
            self.assertEqual(floor.lighting, raw['lighting'])
            self.assertEqual(floor.sun, raw['sun'])
        with tempfile.TemporaryDirectory() as folder:
            html = Path(folder) / 'tour.html'
            web.write(building, html)
            text = html.read_text(encoding='utf-8')
            plan = json.JSONDecoder().raw_decode(text.split('const PLAN=', 1)[1])[0]
            self.assertEqual(plan['lighting'], raw['lighting'])
            self.assertIn('function createDaylight(', text)

    def test_unknown_lighting_key_lists_options(self):
        path = Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'
        raw = yaml.safe_load(path.read_text(encoding='utf-8'))
        raw['lighting'] = {'sunlight': 1}
        with self.assertRaises(model.PlanError) as caught:
            model.parse(raw, path)
        self.assertIn('lighting: unknown setting "sunlight". Allowed: direct, sky, warmth, softness, lamps, exposure',
                      str(caught.exception))

    def test_blender_daylight_settings(self):
        path = Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'
        m = model.load(path)
        m.sun = [1, 2, -3]
        # Exercise the actual Blender property assignments without needing a GPU.
        cases = [
            ({}, 13, .018, (1, .82, .68), 2.2),
            ({'direct': .5}, 6.5, .018, (1, .82, .68), 2.2),
            (dict(direct=1.2, sky=.25, warmth=.8, softness=.75), 15.6, .034, (1, .64, .36), .55),
            (dict(direct=0, sky=0, warmth=0, softness=0), 0, .004, (1, 1, 1), 0),
        ]
        for settings, energy, angle, color, strength in cases:
            with self.subTest(settings=settings), tempfile.TemporaryDirectory() as folder:
                m.lighting = settings
                with patch.object(bake, 'run', return_value='const LIGHT={};') as run:
                    bake.light(m, Path(folder), True, 1)
                plan = json.loads(run.call_args.args[0])
                sun = SimpleNamespace(data=SimpleNamespace())
                sky = SimpleNamespace(inputs=[SimpleNamespace(), SimpleNamespace()])
                vector = Mock()
                set_daylight(sun, sky, plan, vector)
                self.assertAlmostEqual(sun.data.energy, energy)
                self.assertAlmostEqual(sun.data.angle, angle)
                self.assertEqual(len(sun.data.color), 3)
                for actual, expected in zip(sun.data.color, color):
                    self.assertAlmostEqual(actual, expected)
                self.assertAlmostEqual(sky.inputs[1].default_value, strength)
                vector.assert_called_once_with((1, 3, 2))
                vector.return_value.to_track_quat.assert_called_once_with('Z', 'Y')
                self.assertIs(sun.rotation_euler, vector.return_value.to_track_quat.return_value.to_euler.return_value)

    def test_bake_cache_uses_effective_settings_except_exposure(self):
        path = Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'
        m = model.load(path)
        m.lighting = dict(lamps=.3, direct=1.2, exposure=1.1)

        def simulate(plan, key, samples, shapes, *rest):
            self.assertEqual(json.loads(plan)['lighting'], dict(lamps=.3, direct=1.2, sky=1, warmth=.4, softness=.35))
            return 'const LIGHT=' + json.dumps(dict(key=key)) + ';'

        with tempfile.TemporaryDirectory() as folder, patch.object(bake, 'run', simulate):
            baked, _ = bake.light(m, Path(folder), True, 1)
            m.lighting.update(exposure=.8, warmth=.4, softness=.35, sky=1)
            self.assertEqual(bake.light(m, Path(folder), False, 1)[0], baked)
            for key in ('lamps', 'direct', 'sky', 'warmth', 'softness'):
                with self.subTest(key=key), patch.dict(m.lighting, {key: 0}):
                    self.assertIsNone(bake.light(m, Path(folder), False, 1)[0])
            m.sun = [1, 2, 3]
            self.assertIsNone(bake.light(m, Path(folder), False, 1)[0])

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
        path = Path(__file__).resolve().parents[1] / 'tests/projects/reef-house/plan.yaml'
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

    def test_a_kept_light_file_is_never_run_as_a_script(self):
        m = model.load(Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml')
        picture = 'data:image/png;base64,iVBORw0KGgo='
        with tempfile.TemporaryDirectory() as folder:
            project, kept = Path(folder), Path(folder) / 'light/light.js'
            with patch.object(bake, 'run', lambda plan, key, *rest: 'const LIGHT=' + json.dumps(dict(key=key, top=3.2, n=5, floor=picture)) + ';\n'):
                bake.light(m, project, True, 1)
            good = kept.read_text(encoding='utf-8')
            key = json.loads(good[len('const LIGHT='):].rstrip(';\n'))['key']
            text, said = bake.light(m, project, False, 1)
            self.assertEqual((said, json.loads(text[len('const LIGHT='):-1])), ('baked', [dict(key=key, top=3.2, n=5, floor=picture)]))
            start = f'const LIGHT={{"key":"{key}"'
            for bad in (start + ',"n":(window.bad=1,5)};', start + '};window.bad=1;', start + '}/*', start + ',"floor":"</script><script>window.bad=1</script>"};',
                        start + f',"floor":"{picture}\\u2028"}};', start + ',"other":1};', start + ',"n":NaN};', start + ',"n":"5"};', start + ',"floor":"https://example.com/a.png"};',
                        f'window.bad=1;{good}', '[' * 100000, '[]', ''):
                with self.subTest(bad=bad[:90]):
                    kept.write_text(bad, encoding='utf-8')
                    text, said = bake.light(m, project, False, 1)
                    self.assertIsNone(text)
                    self.assertIn('could not be read', said)
            kept.write_bytes(b'\xff\xfe')
            self.assertIsNone(bake.light(m, project, False, 1)[0])

    def test_furniture_takes_more_samples_than_the_walls(self):
        """The denoiser cleans walls, floors and ceilings. Furniture is measured at single points, which nothing cleans."""
        self.assertEqual([bake.shares(n) for n in (256, 64, 1)], [(64, 512), (16, 128), (1, 2)])
        asked = []

        class Job:
            def at(self, *said): pass

            def run(self, command, line=None):
                asked.append([str(c) for c in command]); return (0, 'BAKE done', '')
        with patch.object(bake, 'program', lambda name, *rest: name), patch.object(bake, 'maker', lambda: ('blender', False)), patch.object(bake, 'pack', lambda *rest: 'light'):
            self.assertEqual(bake.run('{"lighting": {}}', 'key', 256, {}, Job()), 'light')
        self.assertEqual(asked[1][-2:], ['64', '512'])

    def test_the_light_of_the_samples_passes_unchanged(self):
        for file in (Path(__file__).resolve().parents[1] / 'projects').glob('*/light/*.js'):
            text = file.read_text(encoding='utf-8')
            self.assertEqual(bake.clean(text)[1], text, file)

    def test_night_has_light_of_its_own(self):
        path = Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'
        m = model.load(path)
        m.lighting = dict(lamps=0)
        ran = []

        def simulate(plan, key, samples, shapes, job, title):
            ran.append((title, json.loads(plan)))
            return 'const LIGHT=' + json.dumps(dict(key=key)) + ';\n'

        with tempfile.TemporaryDirectory() as folder, patch.object(bake, 'run', simulate):
            project = Path(folder)
            day = bake.light(m, project, True, 1)[0]
            m.lighting['night'] = True
            text, said = bake.light(m, project, False, 1)
            self.assertEqual(text, day)                    # the day keeps its light, and the tour goes without the night
            self.assertIn('Night: not worked out', said)
            self.assertTrue(bake.no_night(m, text))
            text = bake.light(m, project, True, 1)[0]      # only the night is worked out
            self.assertEqual([title for title, _ in ran], [m.title, 'Night'])
            self.assertEqual(ran[1][1]['lighting'], dict(direct=0, sky=.02, warmth=0, softness=0, lamps=1, night=1))
            self.assertTrue(text.startswith(day) and 'const NIGHT=[{' in text)
            self.assertFalse(bake.no_night(m, text))
            self.assertEqual(sorted(p.name for p in (project / 'light').iterdir()), ['light-night.js', 'light.js'])
            m.sun = [1, 2, 3]
            bake.light(m, project, True, 1)                # the sun does not reach the night
            self.assertEqual([title for title, _ in ran], [m.title, 'Night', m.title])
            m.lighting['lamps'] = .5
            bake.light(m, project, True, 1)
            self.assertEqual(ran[-1][1]['lighting']['lamps'], .5)
            self.assertEqual(len(ran), 5)
            del m.lighting['night']
            self.assertNotIn('NIGHT', bake.light(m, project, False, 1)[0])

    def test_night_is_yes_or_no(self):
        path = Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'
        raw = yaml.safe_load(path.read_text(encoding='utf-8'))
        raw['lighting'] = dict(night=True)
        self.assertIs(model.parse(raw, path).lighting['night'], True)
        raw['lighting'] = dict(night=1)
        with self.assertRaisesRegex(model.PlanError, 'night must be true or false'):
            model.parse(raw, path)

    def test_night_sky_is_dark_blue(self):
        sun, sky = SimpleNamespace(data=SimpleNamespace()), SimpleNamespace(inputs=[SimpleNamespace(), SimpleNamespace()])
        set_daylight(sun, sky, dict(sun=[0, 1, 0], lighting=dict(bake.NIGHT, lamps=1, night=1)), Mock())
        self.assertEqual(sun.data.energy, 0)
        red, _, blue, _ = sky.inputs[0].default_value
        self.assertGreater(blue, 3 * red)
        self.assertLess(sky.inputs[1].default_value, .1)

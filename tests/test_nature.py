"""Solar orientation, atmosphere, garden movement and saved plan settings."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from drafttour import editor, model, web

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'


class Nature(unittest.TestCase):
    def test_limits(self):
        raw = model.read_yaml(START.read_text(encoding='utf-8'))
        for key in ('rays', 'haze', 'breeze', 'ripples'):
            for value in (-.1, 1.1, True):
                with self.subTest(key=key, value=value), self.assertRaisesRegex(model.PlanError, key):
                    model.parse(dict(raw, environment={key: value}), START)

    @unittest.skipUnless(shutil.which('node'), 'Node needed for editor')
    def test_nature(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(START), page)
            draft = subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'nature'], text=True, timeout=60)
            raw = model.read_yaml(draft)
            data = web.whole(model.parse(raw, START))
            self.assertGreater(len(data['outside']['plants']), 1)
            self.assertEqual(len(data['outside']['pools']), 1)
            self.assertNotIn('2026-06-21', draft)
            self.assertAlmostEqual(data['sun'][1], .959, delta=.005)
            self.assertEqual(data['environment'], dict(haze=.32, breeze=.32, ripples=.55, rays=.48))

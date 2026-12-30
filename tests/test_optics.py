"""The editor, standalone tour and plan agree on the camera and glass."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from drafttour import editor, model, web

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'


class WalkOptics(unittest.TestCase):
    def test_limits(self):
        raw = model.read_yaml(START.read_text(encoding='utf-8'))
        for key, value in dict(ior=3, fov=120, thickness=0, glass='ice', tone='xyz',
                               auto_exposure=1, reflections='yes').items():
            with self.subTest(key=key), self.assertRaisesRegex(model.PlanError, key):
                model.parse(dict(raw, environment={key: value}), START)

    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_camera_and_glass(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(START), page)
            draft = subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'optics'], text=True, timeout=45)
            data = web.whole(model.parse(model.read_yaml(draft), START))
            self.assertEqual(data['environment'], dict(ior=1.5, fov=55, thickness=10, glass='clear',
                                                       tone='agx', auto_exposure=True, reflections=True))

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from plan2tour import editor, model

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('node'), 'Node needed for editor')
class InteriorThemes(unittest.TestCase):
    def check_themes(self, project):
        path = ROOT / 'projects' / project / 'plan.yaml'
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(path), page)
            drafts = json.loads(subprocess.check_output(
                ['node', ROOT / 'tests/editor.cjs', page, 'themes'], text=True, encoding='utf-8', timeout=60))
            self.assertEqual(len(drafts), 9)
            for draft in drafts:
                plan = model.parse(model.read_yaml(draft), path)
                self.assertIn('floor', plan.finishes)
                self.assertIn('warmth', plan.lighting)
            for level in plan.floors:
                self.assertEqual(level.palette['fabric'], '#17665f')
                self.assertEqual(level.finishes['floor']['kind'], 'marble')
                self.assertEqual(level.lighting['warmth'], .72)

    def test_single_floor(self):
        self.check_themes('_starter')

    def test_multiple_floors(self):
        self.check_themes('reef-house')

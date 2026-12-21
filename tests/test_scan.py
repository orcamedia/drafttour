import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from drafttour import editor, model

ROOT = Path(__file__).resolve().parents[1]


class Scan(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node needed for editor')
    def test_import(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder)/'editor.html'
            editor.write(model.load(ROOT/'projects/_starter/plan.yaml'), page)
            output = subprocess.check_output(['node', ROOT/'tests/editor.cjs', page, 'scan'], text=True, encoding='utf-8', timeout=30)
            for text in json.loads(output):
                plan = model.parse(model.read_yaml(text), page.with_suffix('.yaml'))
                self.assertTrue(plan.rooms)
                self.assertTrue(plan.walls or plan.slants)
                if plan.rooms[0].name == 'Lounge':
                    self.assertEqual(plan.rooms[0].area, 15.84)
                    self.assertEqual(len(plan.doors), 1)
                    self.assertEqual(len(plan.windows), 1)

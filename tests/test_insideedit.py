"""First-person furniture editing and selected surface finishes in the exported plan."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from drafttour import editor, model, web

ROOT = Path(__file__).resolve().parents[1]


class InsideEdit(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node needed for Studio')
    def test_walk_edits(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(ROOT / 'projects/_starter/plan.yaml'), page)
            draft = subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'insideedit'],
                                            text=True, encoding='utf-8', timeout=50)
            raw = model.read_yaml(draft)
            m = model.parse(raw, page.with_suffix('.yaml'))
            self.assertEqual(raw['rooms'][0]['floor']['kind'], 'tile')
            self.assertEqual(raw['items'][0]['face'], 'right')
            self.assertEqual(len(raw['items']), 1)
            self.assertEqual(raw['wall_finishes'][0]['kind'], 'marble')
            self.assertEqual(len(web.whole(m)['floors'][0]['wallFinishes']), 1)

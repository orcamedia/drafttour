"""Portable client boards in the offline editor."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml

from drafttour import editor, model

ROOT = Path(__file__).resolve().parents[1]


class MoodBoards(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_board(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / 'plan.yaml'
            raw = yaml.safe_load((ROOT / 'projects/_starter/plan.yaml').read_text(encoding='utf-8'))
            raw['pricing'] = dict(currency='USD', budget=9876543.21, prices={})
            src.write_text(yaml.safe_dump(raw), encoding='utf-8')
            page = src.with_suffix('.html')
            editor.write(model.load(src), page)
            result = subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'mood'],
                                             text=True, encoding='utf-8', timeout=60)
            self.assertIn('Suite', result)
            self.assertIn('Japandi', result)
            self.assertNotIn('9876543', result)
            self.assertNotIn('Salt & oak', result)
            self.assertNotIn('data:image/', result)

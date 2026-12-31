"""Decorate uses the room geometry, catalogue, swaps and undo in the offline editor."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml

from drafttour import editor, model

ROOT = Path(__file__).resolve().parents[1]


def empty_editor(folder):
    src = Path(folder) / 'plan.yaml'
    page = src.with_suffix('.html')
    raw = yaml.safe_load((ROOT / 'projects/_starter/plan.yaml').read_text(encoding='utf-8'))
    raw['items'] = []
    src.write_text(yaml.safe_dump(raw), encoding='utf-8')
    editor.write(model.load(src), page)
    return page


class Decorate(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node needed for Studio')
    def test_rooms(self):
        with tempfile.TemporaryDirectory() as folder:
            page = empty_editor(folder)
            draft = subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'decorate'],
                                            text=True, encoding='utf-8', timeout=60)
            raw = yaml.safe_load(draft)
            model.parse(raw, page.with_suffix('.yaml'))
            self.assertEqual([item['type'] for item in raw['items']], ['bed', 'plant'])

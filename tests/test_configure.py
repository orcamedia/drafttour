"""Individual mesh dimensions in the editor, saved YAML and generated tour."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml

from drafttour import editor, model, web

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'


class ConfigureFurniture(unittest.TestCase):
    def setUp(self):
        self.raw = model.read_yaml(START.read_text(encoding='utf-8'))
        self.raw['items'] = [
            dict(type='chair', model='armchair', at=[3000, 2700], face='right'),
            dict(type='chair', model='armchair', at=[3000, 4100]),
            dict(type='decor', model='globe_pendant', at=[3000, 2700]),
        ]

    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_dimensions_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            path = page.with_suffix('.yaml')
            path.write_text(yaml.safe_dump(self.raw), encoding='utf-8')
            editor.write(model.load(path), page)
            draft = subprocess.check_output(['node', ROOT/'tests/editor.cjs', page, 'configure'],
                                            text=True, timeout=45)
            path.write_text(draft, encoding='utf-8')
            m = model.load(path)
            chair, other, pendant = web.data(m, m.floors)['items']
            self.assertEqual((chair['w'], chair['l'], chair['height']), (930, 740, 870))
            self.assertEqual((chair['angle'], chair['turn'], chair['above_floor']), (23, 1, 55))
            self.assertEqual((other['w'], other['l']), (820, 987))
            self.assertEqual(pendant['above_floor'], 2100)
            editor.write(m, page)

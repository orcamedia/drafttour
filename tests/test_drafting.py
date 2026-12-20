from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from plan2tour import editor, model, web


class Drafting(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_wall_drafting(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(root/'projects/_starter/plan.yaml'), page)
            draft = subprocess.check_output(['node', root/'tests/editor.cjs', page, 'drafting'], text=True, timeout=45)
            raw = model.read_yaml(draft)
            m = model.parse(raw, page.with_suffix('.yaml'))
            data = web.data(m, m.floors)
            self.assertEqual(data['lowWalls'][0]['height'], 1100)
            self.assertNotEqual(data['fullWalls'], data['plan'])
            self.assertIn(1100, [b['z1'] for b in data['bands']])
            raw['walls'][0]['height'] = 99999
            with self.assertRaisesRegex(model.PlanError, 'height'):
                model.parse(raw, page.with_suffix('.yaml'))

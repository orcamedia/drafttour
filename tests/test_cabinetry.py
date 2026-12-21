from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from plan2tour import editor, model, web


@unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
class Cabinetry(unittest.TestCase):
    def test_designer_round_trip(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(root/'projects/_starter/plan.yaml'), page)
            draft = subprocess.check_output(['node', root/'tests/editor.cjs', page, 'cabinetry'],
                                            text=True, timeout=45)
            m = model.parse(model.read_yaml(draft), page.with_suffix('.yaml'))
            kitchen, vanity = web.data(m, m.floors)['items'][-2:]
            self.assertEqual(kitchen['w'], 1800)
            self.assertEqual(kitchen['above'][-1], ['cooker_hood', 600])
            self.assertEqual(vanity['above'][1], ['arched_mirror', 486])
            self.assertEqual(vanity['l'], 500)
            self.assertTrue(vanity['detail'])

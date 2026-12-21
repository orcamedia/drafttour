from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from plan2tour import editor, model


class Sketch(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node needed for editor')
    def test_draw_imported_plan(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(root/'projects/_starter/plan.yaml'), page)
            draft = subprocess.check_output(['node', root/'tests/editor.cjs', page, 'sketch'], text=True, timeout=45)
            plan = model.parse(model.read_yaml(draft), page.with_suffix('.yaml'))
            self.assertEqual(len(plan.floors), 2)
            self.assertEqual(plan.gross, 44)
            self.assertEqual(len(plan.stairs), 1)
            self.assertEqual(len(plan.partitions), 1)
            self.assertEqual(len(plan.slants), 6)

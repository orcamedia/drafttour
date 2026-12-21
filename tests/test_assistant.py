from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from plan2tour import editor, model


class DesignAssistant(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node needed for editor')
    def test_design_edits(self):
        root = Path(__file__).resolve().parents[1]
        path = root / 'projects/_starter/plan.yaml'
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(path), page)
            draft = subprocess.check_output(['node', root / 'tests/editor.cjs', page, 'assistant'],
                                            text=True, encoding='utf-8', timeout=45)
            plan = model.parse(model.read_yaml(draft), path)
            self.assertEqual(plan.finishes['wall']['color'], '#a3b59c')
            self.assertEqual(plan.palette['fabric'], '#aaaf98')
            self.assertEqual(plan.lighting['exposure'], 1.2)

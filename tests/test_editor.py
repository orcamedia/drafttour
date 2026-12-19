from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml

from plan2tour import editor, model


class EditorTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is needed to exercise the editor scripts')
    def test_export(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            for project in ('_starter', 'lagoon-apartment', 'reef-house'):
                with self.subTest(project=project):
                    src = root / 'projects' / project / 'plan.yaml'
                    original = yaml.safe_load(src.read_text())
                    editor.write(model.load(src), page)
                    draft = subprocess.check_output(['node', root / 'tests/editor.cjs', page], text=True, timeout=60)
                    edited = yaml.safe_load(draft)
                    model.parse(edited, src)
                    item = (edited['floors'][-1] if 'floors' in edited else edited)['items'].pop()
                    self.assertEqual(item['type'], 'rug')
                    self.assertEqual(item['at'][0], 1000)
                    if 'floors' not in original:               # the edits made in editor.cjs
                        for index in (1, 3):
                            original['doors'][0]['at'][index] += 50
                        original['rooms'][0]['rects'][0][2] -= 100
                        original['rooms'][0]['size'][0] -= 100
                        original['dimensions'][1]['across'][1] -= 100
                        original['dimensions'][1]['mm'] -= 100
                        original['dimensions'][1]['line'] -= 50
                    self.assertEqual(edited, original)

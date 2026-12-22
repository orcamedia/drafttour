"""Text briefs become editable, connected design options."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from drafttour import editor, model, web

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'


class GeneratedPlans(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_generate(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            path = Path(folder) / 'plan.yaml'
            editor.write(model.load(START), page)
            result = json.loads(subprocess.check_output(
                ['node', ROOT/'tests/editor.cjs', page, 'generate'], text=True, timeout=45))
            for doc in result['drafts']:
                with self.subTest(outline=doc['outline'], rooms=len(doc['rooms'])):
                    m = model.parse(doc, path)
                    self.assertEqual(m.warnings, [])
                    self.assertEqual([dim.mm for dim in m.dims[:2]], doc['outline'][2])
                    for i, room in enumerate(m.rooms):
                        for other in m.rooms[:i]:
                            self.assertEqual(room.U.intersection(other.U).area, 0)
            path.write_text(result['draft'], encoding='utf-8')
            m = model.load(path)
            self.assertEqual(len(m.alternatives), 1)
            self.assertEqual(len(m.rooms), 7)
            self.assertEqual(len(m.alternatives[0].items), len(model.load(START).items))
            editor.write(m, page)
            web.write(m, path.with_suffix('.html'))

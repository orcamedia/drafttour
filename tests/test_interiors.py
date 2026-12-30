"""Exercise interior detailing on the curtain example in Studio and the exported plan."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from drafttour import editor, model, web

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'examples/curtains.yaml'


class Interiors(unittest.TestCase):
    def test_limits(self):
        raw = model.read_yaml(PLAN.read_text(encoding='utf-8'))
        for key, value in [('bounce', True), ('bounce', -.1), ('bounce', 1.1),
                           ('textile', 'steel'), ('casing', 'heavy')]:
            with self.subTest(key=key, value=value), self.assertRaisesRegex(model.PlanError, key):
                model.parse(dict(raw, environment={key: value}), PLAN)

    @unittest.skipUnless(shutil.which('node'), 'Node needed for editor')
    def test_interiors(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(PLAN), page)
            draft = subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'interiors'],
                                            text=True, timeout=60)
            data = web.whole(model.parse(model.read_yaml(draft), PLAN))
            self.assertEqual(data['environment'], dict(preset='hills', textile='velvet',
                                                       casing='classic', bounce=.55))

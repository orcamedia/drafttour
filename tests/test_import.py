import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from PIL import Image
import yaml

from plan2tour import cad, editor, model, web


class DrawingImport(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is needed for the inline editor')
    def test_import_round_trip(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            project = root / 'projects/reef-house/plan.yaml'
            editor.write(model.load(project), base / 'editor.html')
            starter = model.load(root / 'projects/_starter/plan.yaml')
            cad.draw(starter.floors[0], base, 'studio')
            Image.new('RGB', (800, 600), 'white').save(base / 'sheet.png')
            output = subprocess.check_output(['node', root / 'tests/import.cjs', base / 'editor.html',
                                              base / 'studio.dxf', base / 'sheet.png'], timeout=60)
            drafts = json.loads(output)
            for key, body in drafts.items():
                with self.subTest(key=key):
                    path = base / 'draft.yaml'
                    path.write_text(body)
                    m = model.load(path)
                    editor.write(m, base / 'rebuilt.html')
                    web.write(m, base / 'tour.html')
                    f = m.floors[-1]
                    if key == 'cadDraft':
                        self.assertLess(f.wall_shape.symmetric_difference(starter.floors[0].wall_shape).area, 1)
                    else:
                        web.overlay(f, base / 'overlay.png')
                        with Image.open(base / 'overlay.png') as im:
                            self.assertEqual(im.size, (1600, 1200))
                            if key == 'tracing':
                                self.assertEqual(im.getpixel((85, 200)), (255, 30, 60))
                        if key == 'upstairs':
                            self.assertEqual(yaml.safe_load(project.read_text())['floors'][0],
                                             yaml.safe_load(body)['floors'][0])

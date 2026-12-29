import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from PIL import Image, ImageDraw
import yaml

from drafttour import cad, editor, ids, model, models, web


class DrawingImport(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is needed for the inline editor')
    def test_import_round_trip(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            project = root / 'tests/projects/reef-house/plan.yaml'
            editor.write(model.load(project), base / 'editor.html')
            starter = model.load(root / 'projects/_starter/plan.yaml')
            cad.draw(starter.floors[0], base, 'studio')
            sheet = Image.new('RGB', (800, 600), 'white')
            draw = ImageDraw.Draw(sheet)
            for a, b in [(40, 200), (290, 470), (590, 760)]:
                draw.rectangle((a, 200, b - 1, 214), fill='black')
            draw.line((200, 215, 200, 304), fill='black', width=2)
            draw.arc((110, 125, 290, 305), 0, 90, fill='black')
            for y in (203, 211):
                draw.line((470, y, 589, y), fill='black', width=2)
            sheet.save(base / 'sheet.png')
            (base / 'sheet.rgba').write_bytes(sheet.convert('RGBA').tobytes())
            output = subprocess.check_output(['node', root / 'tests/import.cjs', base / 'editor.html',
                                              base / 'studio.dxf', base / 'sheet.png'], timeout=60, env={**os.environ, 'SAMPLE_MODEL': str(models.find('armchair', None))})
            drafts = json.loads(output)
            for key, body in drafts.items():
                with self.subTest(key=key):
                    path = base / 'draft.yaml'
                    path.write_text(body, encoding='utf-8')
                    m = model.load(path)
                    editor.write(m, base / 'rebuilt.html')
                    web.write(m, base / 'tour.html')
                    f = m.floors[-1]
                    if key == 'levels':
                        self.assertEqual(len(m.floors), 2)
                        self.assertEqual(f.title, 'Gallery')
                        self.assertEqual(f.elevation, 3200)
                        self.assertEqual(len(f.voids), 1)
                        self.assertEqual(len(m.stairs[0].flights), 2)
                        continue
                    if key == 'custom':
                        self.assertEqual(f.items[0].model, 'custom_wedge_2')
                        self.assertEqual(f.items[0].w, 500)
                        self.assertIn('custom_wedge_2', (base / 'tour.html').read_text(encoding='utf-8'))
                        self.assertIn('"group": "Imported"', (base / 'rebuilt.html').read_text(encoding='utf-8'))
                    if key == 'decorated':
                        self.assertEqual(f.finishes['wall']['kind'], 'wood')
                        self.assertIn('"finishes":{"wall":{"kind":"wood"', (base / 'tour.html').read_text(encoding='utf-8'))
                    if key == 'cadDraft':
                        self.assertLess(f.wall_shape.symmetric_difference(starter.floors[0].wall_shape).area, 1)
                    else:
                        web.overlay(f, base / 'overlay.png')
                        with Image.open(base / 'overlay.png') as im:
                            self.assertEqual(im.size, (1600, 1200))
                            if key == 'furnished':
                                self.assertEqual(f.items[0].model, 'armchair')
                                self.assertEqual((f.items[0].x, f.items[0].d), (3050, 4000))
                                self.assertIn('armchair', (base / 'tour.html').read_text(encoding='utf-8'))
                                self.assertNotIn('stone_coffee_table', (base / 'tour.html').read_text(encoding='utf-8'))
                            if key == 'detected':
                                self.assertEqual(len(f.doors), 1)
                                self.assertEqual(len(f.windows), 1)
                                self.assertEqual(len(f.wall_boxes), 1)
                            if key == 'tracing':
                                self.assertEqual(im.getpixel((85, 200)), (255, 30, 60))
                        if key == 'upstairs':
                            self.assertEqual(yaml.safe_load(project.read_text(encoding='utf-8'))['floors'][0],
                                             ids.plain(yaml.safe_load(body))['floors'][0])

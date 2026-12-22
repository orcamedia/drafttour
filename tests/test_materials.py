from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from PIL import Image

from drafttour import editor, model, web


@unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
class Materials(unittest.TestCase):
    def test_saved_finishes(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(root/'projects/_starter/plan.yaml'), page)
            samples = [Path(folder) / f'{color}.jpg' for color in ('tan', 'blue')]
            for path in samples:
                Image.new('RGB', (32, 16), path.stem).save(path)
            draft = subprocess.check_output(['node', root/'tests/editor.cjs', page, 'materials', *samples],
                                            text=True, timeout=45)
            m = model.parse(model.read_yaml(draft), page.with_suffix('.yaml'))
            floor = web.data(m, m.floors)['finishes']['floor']
            self.assertEqual(floor['rotation'], 90)
            self.assertEqual(floor['color'], '#abcdef')
            self.assertTrue(floor['image'].startswith('data:image/jpeg;base64,'))

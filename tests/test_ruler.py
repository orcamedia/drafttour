from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import ezdxf

from plan2tour import cad, editor, model


@unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
class Ruler(unittest.TestCase):
    def test_measure_place_and_export(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            original = model.load(root/'projects/_starter/plan.yaml')
            editor.write(original, page)
            draft = subprocess.check_output(['node', root/'tests/editor.cjs', page, 'ruler'], text=True, timeout=45)
            m = model.parse(model.read_yaml(draft), page.with_suffix('.yaml'))
            self.assertEqual(len(m.dims), len(original.dims) + 4)
            self.assertEqual([d.mm for d in m.dims[-4:]], [5000, 2000, 2500, 2500])
            self.assertEqual(m.dims[-4].offset, 500)
            self.assertEqual(m.dims[-3].ext, [1000, 1600])
            self.assertTrue(m.dims[-2].v)
            cad.draw(m, Path(folder), 'measured')
            doc = ezdxf.readfile(Path(folder)/'measured.dxf')
            self.assertEqual(len(doc.modelspace().query('DIMENSION')), len(m.dims))
            self.assertTrue((Path(folder)/'measured.pdf').is_file())

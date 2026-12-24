"""The elevations: every cabinet on its wall, with sizes that add up, on sheets that print to scale."""
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import ezdxf
from ezdxf import bbox

from drafttour import cad, elevations, joinery, model, output

ROOT = Path(__file__).resolve().parents[1]
KITCHENS = [ROOT / f'examples/{n}.yaml' for n in ('fitted-kitchen', 'joined-kitchen', 'plain-kitchen', 'framed-kitchen', 'kitchen-details', 'island-kitchen', 'bar-island')]


class Elevations(unittest.TestCase):
    def test_every_kitchen(self):
        for path in KITCHENS:
            with self.subTest(kitchen=path.name), tempfile.TemporaryDirectory() as folder:
                m, out = model.load(path), Path(folder); runs = joinery.runs(m); scale = elevations.write(m, out, 'k', runs)
                doc = ezdxf.readfile(out / 'k.dxf'); msp = doc.modelspace(); sheets = [n for n in doc.layout_names() if n != 'Model']
                self.assertFalse(doc.audit().errors); self.assertEqual(len(sheets), len(list(out.glob('k*.png')))); self.assertTrue((out / 'k.pdf').is_file())
                texts = Counter(t.dxf.text for t in msp.query('TEXT'))
                want = Counter(c.mark for r in runs for v in r.views for c in [*v.units, *(q.unit for q in v.corners)])
                for mark, n in want.items(): self.assertEqual(texts[mark], n, mark)      # a corner cabinet stands on both walls
                sizes = Counter(round(d.get_measurement()) for d in msp.query('DIMENSION'))
                for r in runs:
                    for v in r.views: self.assertGreaterEqual(sizes[round(v.wide + sum(v.over))], 1)
                views = [next(p for p in doc.paperspace(n).query('VIEWPORT') if p.dxf.id != 1) for n in sheets]
                for p in views: self.assertAlmostEqual(p.dxf.view_height / p.dxf.height, scale, places=6)
                for e in msp:                              # nothing falls outside a sheet
                    b = bbox.extents([e], fast=True)
                    if b.has_data: self.assertTrue(any(abs(b.center.x - p.dxf.view_center_point.x) + b.size.x / 2 <= cad.VW * scale / 2 and abs(b.center.y - p.dxf.view_center_point.y) + b.size.y / 2 <= cad.VH * scale / 2 for p in views), e)

    def test_chain_numbers(self):
        with tempfile.TemporaryDirectory() as folder:
            m = model.load(KITCHENS[3]); elevations.write(m, Path(folder), 'k', joinery.runs(m)); doc = ezdxf.readfile(Path(folder) / 'k.dxf')
            for d in doc.modelspace().query('DIMENSION'):
                self.assertEqual([t.text for t in doc.blocks[d.dxf.geometry].query('MTEXT')], [str(joinery.half_up(d.get_measurement()))])

    def test_dashes(self):
        """The lines to the hinge are dashed in the picture, 2 mm long with 1 mm between them."""
        with tempfile.TemporaryDirectory() as folder, patch('drafttour.elevations.schedule.book') as book:
            m = model.load(KITCHENS[3]); elevations.write(m, Path(folder), 'k', joinery.runs(m)); figure = next(iter(book.call_args[0][0]))
        lengths = [float(((s[-1] - s[0]) ** 2).sum() ** .5) for c in figure.axes[0].collections if hasattr(c, 'get_segments') for s in c.get_segments()]
        self.assertGreater(sum(abs(n - 2) < .01 for n in lengths), 100)

    def test_scale_and_sheets(self):
        walls = [(None, None, w, 2600) for w in (3000, 3000, 2000)]
        scale, sheets = elevations.arrange(walls)
        self.assertIn(scale, elevations.SCALES); self.assertEqual([w for p in sheets for w, *_ in p], walls)
        scale, sheets = elevations.arrange([(None, None, 30000, 9000)]); self.assertEqual((scale, len(sheets)), (150, 1))

    def test_removed_with_the_kitchen(self):
        with tempfile.TemporaryDirectory() as folder:
            home, out, m = Path(folder), Path(folder) / 'output', model.load(KITCHENS[3])
            self.assertLessEqual({'k-elevations.dxf', 'k-elevations.pdf', 'k-elevations.png'}, set(output.write(m, home, out, 'k').files))
            m.items = []; output.write(m, home, out, 'k'); self.assertFalse(list(out.glob('k-elevations*')))


if __name__ == '__main__':
    unittest.main()

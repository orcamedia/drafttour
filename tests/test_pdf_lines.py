"""Reading the lines of a PDF with the CAD importer."""
import io
import tempfile
import unittest
from pathlib import Path

import pypdfium2 as pdfium

import plans

from drafttour import cad, dxf, model, pdf, pdf_lines

PROJECTS = Path(__file__).resolve().parents[1] / 'projects'
ALL = (0, 0, 1, 1)


def written(body, layers=(), size='1190.55 841.89'):
    """A PDF with this page content, CAD layers and a form that holds /Inner."""
    content, inner = body if isinstance(body, tuple) else (body, '')
    groups = [f'<< /Type /OCG /Name ({n}) >>' for n in layers]
    use = ' '.join(f'/L{i} {7 + i} 0 R' for i in range(len(groups)))
    res = f'<< /Font << /F 5 0 R >> /XObject << /Inner 6 0 R >> /Properties << {use} >> >>'
    things = ['<< /Type /Catalog /Pages 2 0 R /OCProperties << /OCGs [' + ' '.join(f'{7 + i} 0 R' for i in range(len(groups))) + '] /D << >> >> >>',
              '<< /Type /Pages /Kids [3 0 R] /Count 1 >>', f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {size}] /Resources {res} /Contents 4 0 R >>',
              f'<< /Length {len(content)} >>\nstream\n{content}\nendstream', '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
              f'<< /Type /XObject /Subtype /Form /BBox [-9999 -9999 9999 9999] /Matrix [1 0 0 1 100 100] /Resources {res} /Length {len(inner)} >>\nstream\n{inner}\nendstream'] + groups
    out, spots = b'%PDF-1.5\n', []
    for i, t in enumerate(things):
        spots.append(len(out))
        out += f'{i + 1} 0 obj\n{t}\nendobj\n'.encode()
    table = len(out)
    return out + (f'xref\n0 {len(things) + 1}\n0000000000 65535 f \n' + ''.join(f'{s:010} 00000 n \n' for s in spots) + f'trailer << /Size {len(things) + 1} /Root 1 0 R >>\nstartxref\n{table}\n%%EOF').encode()


P = 72 / 25.4 / 100                                        # points for one mm at 1:100
BOX = lambda a, b, d, e: f'{a * P:.4f} {b * P:.4f} {(d - a) * P:.4f} {(e - b) * P:.4f} re'
# 8 x 6 m, walls of 200, a room divided by a wall of 100 with a gap of 900, a window of 1800 at the bottom
HOUSE = ' '.join(BOX(*b) for b in ((0, 0, 3000, 200), (4800, 0, 8000, 200), (0, 5800, 8000, 6000), (0, 200, 200, 5800), (7800, 200, 8000, 5800), (4000, 200, 4100, 3000), (4000, 3900, 4100, 5800))) + ' f'
GLASS = ' '.join(BOX(*b) for b in ((3000, 0, 4800, 200), (3000, 90, 4800, 110))) + ' S'
K = .5522847498 * 900
DOOR = ' '.join(f'{v * P:.4f}' for v in (4100, 3900)) + ' m ' + ' '.join(f'{v * P:.4f}' for v in (5000, 3900)) + ' l ' + ' '.join(f'{v * P:.4f}' for v in (5000, 3900 - K, 4100 + K, 3000, 4100, 3000)) + ' c S'


def read(data, scale=100, clip=ALL, **kinds):
    doc, guess, corner = pdf_lines.drawing(data, 1, clip, scale)
    return dxf.read(Path('plan.pdf'), 'mm', guess | kinds, doc), guess


def facts(m):
    ox, oy = m.origin
    near = lambda b: [round(v - (oy if i % 2 else ox)) for i, v in enumerate(b)]
    return sorted(near(w[:4]) for w in m.walls), sorted((near(d.at), d.swing, d.hinge) for d in m.doors), sorted(near(w.at) for w in m.windows)


class PdfLines(unittest.TestCase):
    def near(self, a, b, delta):
        self.assertEqual(len(a), len(b))
        for p, q in zip(a, b):
            for u, v in zip(p, q):
                self.assertAlmostEqual(u, v, delta=delta)

    def test_by_colour(self):
        """Without layer names it gives the same plan as the DXF of the same drawing."""
        for name in ('lagoon-apartment', '_starter'):
            for turn in (0, 90):
                with self.subTest(name, turn=turn), tempfile.TemporaryDirectory() as folder:
                    cad.draw(model.load(PROJECTS / name / 'plan.yaml'), Path(folder), 'flat', 75)
                    page = pdfium.PdfDocument((Path(folder) / 'flat.pdf').read_bytes())
                    page[0].set_rotation(turn)
                    data = io.BytesIO()
                    page.save(data)
                    got, kinds = read(data.getvalue(), 75, (0, 0, .75, 1) if not turn else (0, 0, 1, .75))
                    self.assertEqual(sorted(k for k in set(kinds.values()) if k in ('wall', 'door', 'window')), ['door', 'wall', 'window'])
                    want = dxf.read(Path(folder) / 'flat.dxf')
                    self.assertAlmostEqual(got.area, want.area, delta=.15)
                    self.assertEqual([len(v) for v in facts(got)[1:]], [len(v) for v in facts(want)[1:]])
                    if not turn:
                        for a, b in zip(facts(got)[::2], facts(want)[::2]):
                            self.near(a, b, 6)
                        self.assertEqual([d[1:] for d in facts(got)[1]], [d[1:] for d in facts(want)[1]])

    def test_two_floors(self):
        """Angled walls, and sliding doors in the colour of the door leaves."""
        for floor in model.load(plans.of('reef-house')).floors:
            with self.subTest(floor.title), tempfile.TemporaryDirectory() as folder:
                cad.draw(floor, Path(folder), 'flat', 50)
                got, want = read((Path(folder) / 'flat.pdf').read_bytes(), 50, (0, 0, .75, 1))[0], dxf.read(Path(folder) / 'flat.dxf')
                self.assertAlmostEqual(got.area, want.area, delta=.1)
                for m in (got, want):
                    m.kinds = sorted((getattr(d, 'slide', None) or 'swing', round(d.b - d.a, -1)) for d in m.doors)
                self.assertEqual(got.kinds, want.kinds)
                self.assertEqual((len(got.windows), len(got.lean.walls)), (len(want.windows), len(want.lean.walls)))

    def test_layers_and_names(self):
        """Layers of the CAD program, real text, and a plan inside a form."""
        parts = [('A-WALL', HOUSE), ('A-GLAZ', GLASS), ('A-DOOR', DOOR), ('A-ANNO', f'BT /F 8 Tf {1000 * P} {2500 * P} Td (Kitchen) Tj ET BT /F 8 Tf {5500 * P} {2500 * P} Td (Bedroom) Tj ET')]
        body = ' '.join(f'/OC /L{i} BDC {t} EMC' for i, (_, t) in enumerate(parts))
        for where, content in (('page', '1 0 0 1 100 100 cm ' + body), ('form', ('q /Inner Do Q', body)), ('twice as large', '2 0 0 2 100 100 cm ' + body)):
            with self.subTest(where):
                m, kinds = read(written(content, [n for n, _ in parts]), 50 if where == 'twice as large' else 100)
                self.assertNotIn('wall', kinds.values())            # the names say it, nothing to guess
                self.assertEqual({n['name'] for n in dxf.layers(m.raw, {})} & {'A-WALL', 'A-GLAZ', 'A-DOOR'}, {'A-WALL', 'A-GLAZ', 'A-DOOR'})
                walls, doors, windows = facts(m)
                self.assertAlmostEqual(m.area, 48, delta=.02)
                self.near(windows, [[3000, 5800, 4800, 6000]], 1)
                self.near([doors[0][0]], [[4000, 2100, 4100, 3000]], 1)
                self.assertEqual((len(doors), doors[0][1:]), (1, ('right', 'top')))
                self.assertEqual(sorted(r.name for r in m.rooms), ['Bedroom', 'Kitchen'])

    def test_choice_wins(self):
        body = f'1 0 0 1 100 100 cm {HOUSE} 0 0 1 RG {GLASS}'
        m, kinds = read(written(body))
        glass = next(k for k, v in kinds.items() if v == 'window')
        self.assertTrue(glass.startswith('Blue lines'))
        self.assertEqual(len(m.windows), 1)
        self.assertEqual(read(written(body), **{glass: 'ignore'})[0].windows, [])

    def test_part_of_the_page(self):
        body = f'q 1 0 0 1 100 100 cm {HOUSE} Q q 1 0 0 1 700 500 cm {HOUSE} Q'
        m, _ = read(written(body), clip=(0, .5, .5, 1))
        self.assertAlmostEqual(m.area, 48, delta=.02)

    def test_nothing_to_read(self):
        with self.assertRaisesRegex(dxf.ImportProblem, 'No wall layer'):
            read(written('0 0 m 100 100 l S'))
        with self.assertRaisesRegex(pdf.PdfError, 'page from 1 to 1'):
            pdf_lines.drawing(written(''), 2, ALL, 100)
        self.assertFalse(pdf.page(written('0 0 m 100 100 l S'))['lines'])
        self.assertTrue(pdf.page(written(HOUSE + ' ' + HOUSE + ' ' + HOUSE))['lines'])
        most, pdf_lines.MOST = pdf_lines.MOST, 10
        self.addCleanup(setattr, pdf_lines, 'MOST', most)
        with self.assertRaisesRegex(pdf.PdfError, 'too many lines'):
            read(written(HOUSE))


if __name__ == '__main__':
    unittest.main()

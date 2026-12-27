"""Wall drawings: the lines that the editor finds, on sheets with sizes that are true."""
import base64
import copy
import tempfile
import unittest
from pathlib import Path

import ezdxf

from drafttour import model, wallsheets

ROOT = Path(__file__).resolve().parents[1]
WALL = dict(title='Hall · Top wall', long=4000, high=2700, outline=[[1000, 0, 1000, 2100]], detail=[[1200, 100, 1500, 100]], things=[
    dict(name='Door', kind='door', u0=150, u1=950, z0=0, z1=2100, size=True, hinges=[150]),
    dict(name='Window', kind='window', u0=1500, u1=2700, z0=900, z1=2100, size=True),
    dict(name='Vase', kind='item', u0=3000, u1=3200, z0=750, z1=1000, deep=200, size=False),
    dict(name='Slats', kind='finish', u0=2800, u1=4000, z0=0, z1=2700, size=True),
    dict(name='Outlet', kind='', point='outlet', count=2, amps=15, label='Lamp', u0=3314, u1=3486, z0=257, z1=343),
    dict(name='Switch', kind='', point='switch', open=True, u0=1057, u1=1143, z0=1057, z1=1143)])


def drawn(walls, scale=None):
    folder = tempfile.TemporaryDirectory()
    m = model.load(ROOT / 'examples/tv-wall.yaml')
    done = wallsheets.write(m, Path(folder.name), 'w', wallsheets.read(copy.deepcopy(walls)), scale)
    return folder, done, ezdxf.readfile(Path(folder.name) / 'w.dxf')


class WallSheets(unittest.TestCase):
    def test_one_wall(self):
        folder, scale, doc = drawn([WALL])
        with folder:
            self.assertEqual(scale, 20); self.assertFalse(doc.audit().errors); self.assertTrue((Path(folder.name) / 'w.pdf').read_bytes().startswith(b'%PDF'))
            sizes = sorted(round(d.get_measurement()) for d in doc.modelspace().query('DIMENSION'))
            # along the floor: door and slats, then the whole; above: the window; up: the door on the left, the window on the right, then the whole
            self.assertEqual(sizes, sorted([150, 800, 1850, 1200, 4000, 1500, 1200, 1300, 2100, 600, 900, 1200, 600, 2700]))
            for d in doc.modelspace().query('DIMENSION'): self.assertEqual([t.text for t in doc.blocks[d.dxf.geometry].query('MTEXT')], [str(round(d.get_measurement()))])
            said = [t.dxf.text for t in doc.paperspace('A3 Sheet 1').query('TEXT')]
            for words in ('800 × 2100', '200 × 250 × 200', 'Outlet ×2, 15 A · Lamp', '3400', '300', 'not set'): self.assertIn(words, said)
            hinge = [(e.dxf.start, e.dxf.end) for e in doc.modelspace().query('LINE[layer=="E-HINGE"]')]; left = min(p.x for e in doc.modelspace().query('LWPOLYLINE[layer=="E-ROOM"]') for p in e.vertices_in_wcs())
            self.assertEqual({round(q.x - left) for _, q in hinge}, {150}); self.assertEqual({round(p.x - left) for p, _ in hinge}, {950})

    def test_scale_and_sheets(self):
        folder, scale, doc = drawn([WALL] * 3, 50)
        with folder: self.assertEqual((scale, len(doc.layout_names()) - 1), (50, 1))
        folder, scale, doc = drawn([dict(WALL, long=30000)], 10)      # larger than asked for: the first scale at which it fits
        with folder: self.assertEqual(scale, 150)
        many = dict(WALL, things=[dict(WALL['things'][2], u0=n * 90, u1=n * 90 + 50) for n in range(30)])
        folder, scale, doc = drawn([many] * 2, 50)                     # one title block does not list them all
        with folder: self.assertEqual(len(doc.layout_names()) - 1, 2)

    def test_numbers_apart(self):
        """Many small things in one corner: no number lies over another, and each stays on its wall."""
        small = dict(WALL, things=[dict(name='Post', kind='item', u0=100 + n * 45, u1=130 + n * 45, z0=0, z1=900, size=False) for n in range(20)])
        folder, scale, doc = drawn([small], 50)
        with folder: spots = [c.dxf.center for c in doc.modelspace().query('CIRCLE[layer=="A-TEXT"]')]
        self.assertEqual(len(spots), 20); self.assertGreater(min(p.distance(q) for i, p in enumerate(spots) for q in spots[:i]), 6.8 * scale)

    def test_the_language_of_the_project(self):
        m = model.load(ROOT / 'examples/tv-wall.yaml'); m.language = 'de'; got = wallsheets.studio(m, dict(walls=[WALL], scale=None))
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'w.dxf'; file.write_bytes(base64.b64decode(got['dxf'])); words = {e.dxf.text for e in ezdxf.readfile(file).paperspace().query('TEXT')}
        self.assertIn('MASSSTAB', words); self.assertNotIn('SCALE', words)

    def test_answer(self):
        m = model.load(ROOT / 'examples/tv-wall.yaml'); got = wallsheets.studio(m, dict(walls=[WALL], scale=None))
        self.assertEqual((got['scale'], got['sheets']), (20, 1)); self.assertTrue(base64.b64decode(got['pdf']).startswith(b'%PDF')); self.assertIn(b'HEADER', base64.b64decode(got['dxf'])[:200])

    def test_refused(self):
        for walls in ([], None, [WALL] * 201): self.assertRaises(model.PlanError, wallsheets.read, walls)
        for change in (dict(long=float('nan')), dict(high=0), dict(long='4000'), dict(outline=[[0, 0, 1]]), dict(things=[dict(WALL['things'][4], point='wire')])):
            with self.subTest(change=change), self.assertRaises((ValueError, KeyError)): wallsheets.read([dict(WALL, **change)])
        with self.assertRaises(model.PlanError): wallsheets.studio(model.load(ROOT / 'examples/tv-wall.yaml'), dict(walls=[WALL], scale=33))

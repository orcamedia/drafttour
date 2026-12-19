"""Draw the demo apartment as DXF, read it back, and compare. Run: .venv/bin/python -m unittest discover tests"""
import sys
import tempfile
import unittest
from pathlib import Path
import ezdxf
from ezdxf.math import Matrix44
from shapely.geometry import box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plan2tour import cad, dxf, model


class ReadBack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.plan = model.load(ROOT / 'projects/lagoon-apartment/plan.yaml')
        cad.draw(cls.plan, cls.dir, 'demo')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def back(self, change=None, **how):
        doc = ezdxf.readfile(self.dir / 'demo.dxf')
        if change:
            change(doc)
        doc.saveas(self.dir / 'changed.dxf')
        m = dxf.read(self.dir / 'changed.dxf', **how)
        dxf.write(m, 'Back: "again"', self.dir / 'back')
        return m, model.load(self.dir / 'back' / 'plan.yaml')

    def same(self, q, off=2):
        p = self.plan
        shape = lambda rs: unary_union([box(*r) for r in rs])
        self.assertLess(shape(p.walls).symmetric_difference(shape(q.walls)).area, off * 2e5)
        for a, b in ((p.doors, q.doors), (p.windows, q.windows)):
            self.assertEqual(len(a), len(b))
            for i in a:
                self.assertTrue(any(all(abs(u - v) <= off for u, v in zip(i.at, j.at)) for j in b), i.at)
        leaf = lambda m: sorted((round(d.at[0], -2), round(d.at[1], -2), tuple(d.leaves[0]['open']), tuple(d.leaves[0]['shut']), d.outside) for d in m.doors)
        self.assertEqual(leaf(p), leaf(q))
        self.assertEqual(sorted(r.name for r in p.rooms), sorted(r.name for r in q.rooms))

    def test_same_drawing(self):
        m, q = self.back()
        self.same(q)
        self.assertEqual(sorted(d.mm for d in self.plan.dims), sorted(d.mm for d in q.dims))
        self.assertEqual(len([i for i in self.plan.items if i.type != 'decor']), len(q.items))      # decor is not drawn
        kinds = lambda m: sorted((i.type, round(i.turn * 90 - i.angle) % 360, i.model or '', i.opts.get('seats', -1), [u for k in ('units', 'above') for u, _ in i.opts.get(k, [])]) for i in m.items if i.type != 'decor')
        self.assertEqual(kinds(self.plan), kinds(q))

    def test_turned_moved_and_in_inches(self):
        def change(doc):
            t = Matrix44.chain(Matrix44.scale(1 / 25.4), Matrix44.z_rotate(.3), Matrix44.translate(5000, -900, 0))
            for e in list(doc.modelspace()):
                if e.dxftype() == 'DIMENSION':
                    doc.modelspace().delete_entity(e)
                else:
                    e.transform(t)
            doc.units = 0
        m, q = self.back(change, units='in')
        self.same(q, 12)

    def test_wrong_unit_in_file(self):
        m, q = self.back(lambda doc: setattr(doc, 'units', 6))
        self.assertEqual(m.unit, 'mm')
        self.same(q)

    def test_lines_only_on_odd_layers(self):
        def change(doc):
            names = {'A-WALL': 'Murs', 'A-DOOR': 'Porte', 'A-DOOR-SWING': 'Porte', 'A-WINDOW': 'Fenêtres'}
            for n in set(names.values()):
                doc.layers.add(n)
            for e in list(doc.modelspace()):
                if e.dxftype() == 'HATCH':
                    doc.modelspace().delete_entity(e)
                elif e.dxf.layer in names:
                    e.dxf.layer = names[e.dxf.layer]
                    if e.dxftype() == 'LWPOLYLINE':
                        e.explode()
        self.same(self.back(change)[1])

    def test_unknown_wall_layer(self):
        def change(doc):
            doc.layers.add('XYZ')
            for e in doc.modelspace():
                if e.dxf.layer.startswith('A-WALL'):
                    e.dxf.layer = 'XYZ'
        with self.assertRaisesRegex(dxf.ImportProblem, 'No wall layer'):
            self.back(change)
        self.same(self.back(change, override={'xyz': 'wall'})[1])


if __name__ == '__main__':
    unittest.main()

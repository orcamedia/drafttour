"""Draw the demo apartment as DXF, read it back, and compare. Run: .venv/bin/python -m unittest discover tests"""
import math
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
import ezdxf
from ezdxf.math import Matrix44
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plan2tour import cad, dxf, dxf_stairs, model, stairs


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


class Curves(unittest.TestCase):
    """A house of 12 x 9 m with one round corner (a door and a window in it), a curved inner wall and a round room with a door."""
    def house(self):
        doc = ezdxf.new(setup=True)
        doc.units = 4
        m = doc.modelspace()
        for n in ('A-WALL', 'A-DOOR', 'A-WINDOW', 'A-TEXT'):
            doc.layers.add(n)

        def line(layer, *pts):
            for a, b in zip(pts, pts[1:]):
                m.add_line(a, b, dxfattribs=dict(layer=layer))
        arc = lambda layer, c, r, a, b: m.add_arc(c, r, a, b, dxfattribs=dict(layer=layer))
        at = lambda c, r, t: (c[0] + r * math.cos(math.radians(t)), c[1] + r * math.sin(math.radians(t)))

        def door(hinge, shut, side):
            r, a = math.dist(hinge, shut), math.degrees(math.atan2(shut[1] - hinge[1], shut[0] - hinge[0]))
            arc('A-DOOR', hinge, r, *sorted((a, a + side)))
            line('A-DOOR', hinge, at(hinge, r, a + side))
        line('A-WALL', (8000, 0), (0, 0), (0, -9000), (12000, -9000), (12000, -4000))
        line('A-WALL', (8000, -200), (200, -200), (200, -8800), (11800, -8800), (11800, -4000))
        c, half = (8000, -4000), lambda w, r: math.degrees(math.asin(w / 2 / r))
        d, w = half(900, 3900), half(1400, 3900)
        for a, b in ((0, 25 - d), (25 + d, 65 - w), (65 + w, 90)):
            for r in (4000, 3800):
                arc('A-WALL', c, r, a, b)
        for t in (25 - d, 25 + d, 65 - w, 65 + w):
            line('A-WALL', at(c, 3800, t), at(c, 4000, t))
        for r in (4000, 3900, 3800):
            arc('A-WINDOW', c, r, 65 - w, 65 + w)
        door(at(c, 3800, 25 - d), at(c, 3800, 25 + d), 90)
        for r in (3000, 3100):
            m.add_lwpolyline([(200, -8800 + r, -math.tan(math.radians(22.5))), (200 + r, -8800)], format='xyb', dxfattribs=dict(layer='A-WALL'))
        c, k = (7000, -5500), half(800, 1500)
        for r in (1450, 1550):
            arc('A-WALL', c, r, 180 + k, 180 - k)
        for t in (180 - k, 180 + k):
            line('A-WALL', at(c, 1450, t), at(c, 1550, t))
        door(at(c, 1550, 180 - k), at(c, 1550, 180 + k), -90)
        for t, p in (('LIVING ROOM', (4000, -2500)), ('STUDY', (1300, -7800)), ('WC', (7000, -5500))):
            m.add_text(t, height=200, dxfattribs=dict(layer='A-TEXT')).set_placement(p, align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
        return doc

    def check(self, change=None):
        ring = lambda c, r, R: Point(c).buffer(R, 256).difference(Point(c).buffer(r, 256))
        truth = unary_union([box(0, 0, 8000, 200), box(0, 0, 200, 9000), box(0, 8800, 12000, 9000), box(11800, 4000, 12000, 9000),
                             ring((8000, 4000), 3800, 4000).intersection(box(8000, 0, 12000, 4000)), ring((200, 8800), 3000, 3100).intersection(box(200, 5000, 4000, 8800)), ring((7000, 5500), 1450, 1550)])
        doc = self.house()
        if change:
            for e in doc.modelspace():
                e.transform(change)
        with tempfile.TemporaryDirectory() as tmp:
            doc.saveas(Path(tmp) / 'a.dxf')
            m = dxf.read(Path(tmp) / 'a.dxf')
            dxf.write(m, 'Curves', Path(tmp) / 'b')
            q = model.load(Path(tmp) / 'b' / 'plan.yaml')
        self.assertEqual((len(m.bent.walls), len(q.doors), len(q.windows)), (3, 2, 1))
        self.assertEqual(sorted(r.name for r in q.rooms), ['Living room', 'Study', 'WC'])
        self.assertEqual([w for w in m.warn if 'turned' not in w], [])
        return q, truth

    def test_curved_walls(self):
        q, truth = self.check()
        self.assertLess(q.wall_shape.difference(truth).area, 1.2e5)                  # nothing drawn beside the real walls
        self.assertLess(truth.difference(q.wall_shape).area, 8e5)                    # only the doors and the window are open

    def test_turned_and_mirrored(self):
        self.check(Matrix44.chain(Matrix44.z_rotate(.4), Matrix44.translate(9000, 500, 0)))
        self.check(Matrix44.scale(-1, 1, 1))


class FoldingDoors(unittest.TestCase):
    def plan(self, **door):
        return model.parse(dict(name='Doors', outline=[[0, 0], [8000, 0], [8000, 8000], [0, 8000]],
                                walls=[[0, 0, 8000, 200], [0, 7800, 8000, 8000], [0, 0, 200, 8000], [7800, 0, 8000, 8000], [3900, 200, 4100, 7800]], doors=[dict(fold=True, **door)],
                                rooms=[dict(name='Left', rects=[[200, 200, 3900, 7800]]), dict(name='Right', rects=[[4100, 200, 7800, 7800]])]), ROOT / 'projects/_starter/plan.yaml')

    def back(self, plan, change=None):
        with tempfile.TemporaryDirectory() as tmp:
            cad.draw(plan, Path(tmp), 'a')
            doc = ezdxf.readfile(Path(tmp) / 'a.dxf')
            if change:
                change(doc)
            doc.saveas(Path(tmp) / 'b.dxf')
            m = dxf.read(Path(tmp) / 'b.dxf')
            dxf.write(m, 'Back', Path(tmp) / 'c')
            return m, model.load(Path(tmp) / 'c' / 'plan.yaml')

    def test_our_own_symbol(self):
        for at, swings, ends in (([3900, 3600, 4100, 4500], ('left', 'right'), ('top', 'bottom')), ([1000, 0, 2800, 200], ('up', 'down'), ('left', 'right'))):
            for swing in swings:
                for end in (*ends, None):
                    with self.subTest(swing=swing, end=end):
                        p = self.plan(at=at, swing=swing, **(dict(hinge=end) if end else dict(double=True)))
                        m, q = self.back(p)
                        self.assertEqual([(d.at, d.fold, d.leaves) for d in q.doors], [(d.at, d.fold, d.leaves) for d in p.doors])
                        self.assertEqual(m.warn, [])

    def test_the_plan_stays_in_the_middle_of_the_sheet(self):
        with tempfile.TemporaryDirectory() as tmp:
            cad.draw(self.plan(at=[3900, 3600, 4100, 4500], swing='right', hinge='top'), Path(tmp), 'a')
            view = [v for v in ezdxf.readfile(Path(tmp) / 'a.dxf').paperspace().query('VIEWPORT') if v.dxf.status == 2 or v.dxf.id > 1][-1]
            self.assertAlmostEqual(view.dxf.view_center_point.x, 4000, delta=1)
            self.assertAlmostEqual(view.dxf.view_center_point.y, 4000, delta=1)

    def redrawn(self, leaves, degrees):
        """The door as single lines, stacked to the bottom end and folding to the left, on a turned sheet."""
        def change(doc):
            s = doc.modelspace()
            for e in list(s):
                if e.dxftype() == 'DIMENSION' or e.dxf.layer == 'A-DOOR' and e.dxftype() == 'LINE' and min(abs(e.dxf.start.x - e.dxf.end.x), abs(e.dxf.start.y - e.dxf.end.y)) > 1:
                    s.delete_entity(e)
            w, c, t = 1600 / leaves, math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
            pts = [(4000 - (w * t if i % 2 else 0), 8000 - (5200 - i * w * c)) for i in range(leaves + 1)]
            for a, b in zip(pts, pts[1:]):
                s.add_line(a, b, dxfattribs=dict(layer='A-DOOR'))
            for e in s:
                e.transform(Matrix44.z_rotate(.5))
        return self.back(self.plan(at=[3900, 3600, 4100, 5200], swing='right', hinge='top'), change)

    def test_other_ways_to_draw_it(self):
        for leaves, degrees, says in ((2, 60, None), (2, 30, None), (4, 60, 'more leaves'), (2, 15, 'drawn shut')):
            with self.subTest(leaves=leaves, degrees=degrees):
                m, q = self.redrawn(leaves, degrees)
                self.assertEqual([(d.fold, d.swing, d.hinge, d.slide) for d in m.doors], [(True, 'left', 'bottom', None)])
                self.assertEqual(len(q.doors[0].leaves), 2)
                self.assertEqual([w for w in m.warn if 'olding' in w and says not in w] if says else [w for w in m.warn if 'olding' in w], [])
                self.assertEqual(any(says in w for w in m.warn) if says else True, True)
                self.assertFalse(any('opening without' in w for w in m.warn), 'walls of a turned drawing stay whole')


class Stairs(unittest.TestCase):
    def test_every_shape_and_direction(self):
        size = dict(straight=(1000, 4200), l=(2600, 3000), u=(2100, 3200))
        for up in stairs.AHEAD:
            for shape, (a, b) in size.items():
                at = [1000, 1000, 1000 + (a if up in ('up', 'down') else b), 1000 + (b if up in ('up', 'down') else a)]
                for turn in ('right', 'left') if shape != 'straight' else (None,):
                    st = stairs.build(at, up, shape, turn or 'right', None, 3000)
                    segs = [NS(a=tuple(q[:2]), b=tuple(q[2:]), kind='stair') for q in stairs.symbol(st)]
                    for word in ('UP', 'DOWN', None):                                # None: only the arrow tells
                        names = []
                        if word:
                            (x, d), (x1, d1) = (st.line[0][:2], st.line[1][:2]) if word == 'UP' else (st.line[-1][:2], st.line[-2][:2])
                            k = 180 / max(1, math.hypot(x1 - x, d1 - d))
                            names = [NS(text=word, at=(x - (x1 - x) * k, d - (d1 - d) * k))]
                        with self.subTest(up=up, shape=shape, turn=turn, word=word):
                            found, notes = dxf_stairs.find(segs, [], names, Polygon(), dxf.axis_lines)
                            self.assertEqual([(q.up, q.shape, q.turn, q.sure) for q in found], [(up, shape, turn, True)])
                            self.assertTrue(all(abs(u - v) < 3 for u, v in zip(found[0].at, at)))

    def test_written_as_comments(self):
        with tempfile.TemporaryDirectory() as tmp:
            house = model.load(ROOT / 'projects/reef-house/plan.yaml')
            ground = house.floors[0]
            cad.draw(ground, Path(tmp), 'ground')
            m = dxf.read(Path(tmp) / 'ground.dxf')
            dxf.write(m, 'Ground', Path(tmp) / 'b')
            text = (Path(tmp) / 'b' / 'plan.yaml').read_text()
            self.assertIn('#   - {at: [8700, 200, 10800, 3400], up: up, shape: u, turn: right}', text)
            model.load(Path(tmp) / 'b' / 'plan.yaml')                                # the draft itself is a valid plan


if __name__ == '__main__':
    unittest.main()

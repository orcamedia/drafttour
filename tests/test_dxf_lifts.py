"""Spiral stairs and lifts read from a drawing."""
import copy
import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

import ezdxf
import yaml
from shapely.geometry import Polygon

from drafttour import cad, dxf, dxf_stairs, model, stairs


def lines(rows):
    return [NS(a=tuple(q[:2]), b=tuple(q[2:]), kind='stair') for q in rows]


def spiral(first=90, way=1, sweep=300, n=12, r=900, arrow=True, back=False, c=(5000, 5000)):
    """As another office draws it: a circle, a post, the steps and a curved arrow. Angles run clockwise on the page."""
    P = lambda t, q: (c[0] + q * math.cos(math.radians(first + way * t)), c[1] + q * math.sin(math.radians(first + way * t)))
    out = [[*P(i * 10, q), *P(i * 10 + 10, q)] for q in (r, 80) for i in range(36)]
    out += [[*P(sweep * i / n, 80), *P(sweep * i / n, r)] for i in range(n + 1)]
    if arrow:
        turn = [P(t, .6 * r) for t in (range(int(sweep) - 10, 9, -10) if back else range(10, int(sweep) - 9, 10))]
        out += [[*a, *b] for a, b in zip(turn, turn[1:])]
        (x0, d0), (x, d) = turn[-2:]
        k = math.dist((x0, d0), (x, d)); u, v = (x - x0) / k, (d - d0) / k
        out += [[x, d, x - 160 * u + s * 90 * v, d - 160 * v - s * 90 * u] for s in (-1, 1)]
    return out, P


def drawing(word='LIFT', cross='', panel=False, open_=True, block=False, shafts=1, size=1600, stairs_at=None):
    doc = ezdxf.new(units=4)
    for n in ('A-WALL', 'A-DOOR', 'A-FLOR-EVTR', 'A-GLAZ', 'A-TEXT'): doc.layers.add(n)
    m = doc.modelspace()
    rect = lambda s, x0, y0, x1, y1, n: s.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs=dict(layer=n))
    for b in ((0, 0, 8000, 200), (0, 5800, 3000, 6000), (4500, 5800, 8000, 6000), (0, 200, 200, 5800), (7800, 200, 8000, 5800)): rect(m, *b, 'A-WALL')
    for y in (5800, 5900, 6000): m.add_line((3000, y), (4500, y), dxfattribs=dict(layer='A-GLAZ'))
    wide = size * shafts
    x0, x1, y0, y1 = 3000, 3000 + wide, 2000, 3700
    for b in ((x0 - 150, y0 - 150, x0, y1 + 150), (x1, y0 - 150, x1 + 150, y1 + 150), (x0, y1, x1, y1 + 150)): rect(m, *b, 'A-WALL')
    at = x0
    for i in range(shafts):
        c = x0 + size * (i + .5)
        if open_: rect(m, at, y0 - 150, c - 450, y0, 'A-WALL'); at = c + 450
        if panel:
            for u in (c - 450, c): rect(m, u, y0 - 100, u + 450, y0 - 50, 'A-DOOR')
        if cross and not block:
            for p, q in (((c - size / 2, y0), (c + size / 2, y1)), ((c - size / 2, y1), (c + size / 2, y0))): m.add_line(p, q, dxfattribs=dict(layer=cross))
        if word: m.add_text(word, height=150, dxfattribs=dict(layer='A-TEXT')).set_placement((c, 2800), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    rect(m, at, y0 - 150, x1, y0, 'A-WALL')
    if block:
        b = doc.blocks.new('Elevator 8 person')
        rect(b, 0, 0, 1400, 1500, '0'); b.add_line((0, 0), (1400, 1500)); b.add_line((0, 1500), (1400, 0))
        m.add_blockref(b.name, (3100, 2100), dxfattribs=dict(layer='0'))
    m.add_text('HALL', height=200, dxfattribs=dict(layer='A-TEXT')).set_placement((1500, 3000), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    if stairs_at:                                          # y runs up in a drawing
        doc.layers.add('A-FLOR-STRS')
        for x, d, x1, d1 in spiral(c=stairs_at)[0]: m.add_line((x, 6000 - d), (x1, 6000 - d1), dxfattribs=dict(layer='A-FLOR-STRS'))
    return doc


class Spirals(unittest.TestCase):
    def read(self, rows, names=()):
        found, notes = dxf_stairs.find(lines(rows), [], list(names), Polygon(), dxf.axis_lines)
        self.assertEqual((len(found), notes), (1, []))
        return found[0]

    def test_our_own_drawing_in_every_direction(self):
        for up in stairs.AHEAD:
            for turn in ('right', 'left'):
                for leave in stairs.AHEAD:
                    try: st = stairs.build([1000, 1000, 2800, 2800], up, 'spiral', turn, None, 3000, leave)
                    except ValueError: continue
                    with self.subTest(up=up, turn=turn, leave=leave):
                        q = self.read(stairs.symbol(st))
                        self.assertEqual((q.shape, q.leave), ('spiral', leave))
                        if st.spiral['sweep'] < 360: self.assertEqual((q.up, q.turn, q.sure), (up, turn, True))
                        else: self.assertFalse(q.sure, 'the line goes all the way round, so it looks the same both ways')
                        self.assertTrue(all(abs(a - b) < 12 for a, b in zip(q.at, st.at)), q.at)

    def test_a_curved_arrow(self):
        for way, turn in (1, 'right'), (-1, 'left'):
            rows, _ = spiral(way=way)
            q = self.read(rows)
            self.assertEqual((q.up, q.turn, q.sure, q.down), ('up', turn, True, False))
            rows, P = spiral(way=way, back=True)              # on the floor above, the arrow leads down
            q = self.read(rows, [NS(text='DN', at=P(300, 1200))])
            self.assertEqual((q.up, q.turn, q.sure, q.down), ('up', turn, True, True))

    def test_circles_arcs_and_arrowheads(self):
        P = lambda t, q: (6300 + q * math.cos(math.radians(t)), 3400 + q * math.sin(math.radians(t)))
        for way, turn in (-1, 'right'), (1, 'left'):          # y runs up in a drawing
            for head in 'strokes', 'filled', 'leader':
                doc = drawing()
                m, on = doc.modelspace(), dict(layer='STAIRS')
                for r in (900, 80): m.add_circle(P(0, 0), r, dxfattribs=on)
                for i in range(13): m.add_line(P(-90 + way * 25 * i, 80), P(-90 + way * 25 * i, 900), dxfattribs=on)
                a, b = -90 + way * 12, -90 + way * 288
                if head == 'leader': m.add_leader([P(b - way * 15 * i, 550) for i in range(18)], dxfattribs=on)
                else: m.add_arc(P(0, 0), 550, min(a, b), max(a, b), dxfattribs=on)
                if head == 'strokes':
                    for r in (480, 620): m.add_line(P(b, 550), P(b - way * 15, r), dxfattribs=on)
                if head == 'filled': m.add_lwpolyline([(*P(b - way * 15, 550), 100, 0), (*P(b, 550), 0, 0)], format='xyse', dxfattribs=on)
                with self.subTest(turn=turn, head=head):
                    [q] = dxf.read(Path('spiral.dxf'), doc=doc).stairs
                    self.assertEqual((q.shape, q.up, q.turn, q.leave, q.sure), ('spiral', 'up', turn, turn, True))

    def test_only_a_word_or_nothing(self):
        for way, turn in (1, 'right'), (-1, 'left'):
            rows, P = spiral(way=way, sweep=270, arrow=False)
            q = self.read(rows, [NS(text='UP', at=P(0, 1200))])
            self.assertEqual((q.up, q.turn, q.sure), ('up', turn, True))
            q = self.read(rows, [NS(text='DOWN', at=P(270, 1200))])
            self.assertEqual((q.up, q.turn, q.sure), ('up', turn, True))
        self.assertFalse(self.read(rows).sure)
        self.assertFalse(self.read(spiral(sweep=330, arrow=False)[0], [NS(text='UP', at=(5000, 6200))]).sure, 'steps all around, so nothing says which way')

    def test_too_small(self):
        found, notes = dxf_stairs.find(lines(spiral(r=500)[0]), [], [], Polygon(), dxf.axis_lines)
        self.assertEqual(found, [])
        self.assertIn('at least 1200 mm across', notes[0])

    def test_other_stairs_are_no_spiral(self):
        for shape in ('straight', 'l', 'u'):
            st = stairs.build([0, 0, 1000 if shape == 'straight' else 2600, 3600], 'up', shape, 'right', None, 3000)
            self.assertEqual(self.read(stairs.symbol(st)).shape, shape)


class Lifts(unittest.TestCase):
    """A shaft of 1600 by 1700 inside, in a hall of 8 by 6 m. Its walls are 150 mm, with an opening of 900 towards the bottom of the page."""

    draw = staticmethod(lambda **how: dxf.read(Path('lift.dxf'), doc=drawing(**how)))

    def test_ways_to_draw_one(self):
        for how in (dict(), dict(word='Elevator'), dict(word='Aufzug'), dict(word='ELEV'), dict(word=None, cross='A-FLOR-EVTR'), dict(cross='A-FLOR-EVTR'), dict(panel=True), dict(panel=True, cross='A-FLOR-EVTR'), dict(word=None, block=True)):
            with self.subTest(**how):
                m = self.draw(**how)
                self.assertEqual([([v - m.origin[i % 2] for i, v in enumerate(q.at)], q.door, q.sure) for q in m.lifts], [([2900, 2200, 4700, 4100], 'down', True)])
                self.assertEqual((m.stairs, m.doors, m.unknown), ([], [], []))
                self.assertFalse(any('was not understood' in w for w in m.warn), m.warn)
                with tempfile.TemporaryDirectory() as tmp:
                    dxf.write(m, 'Lift', Path(tmp))
                    self.assertIn('#   - {at: [2900, 2200, 4700, 4100], door: down}', (Path(tmp) / 'plan.yaml').read_text(encoding='utf-8'))
                    model.load(Path(tmp) / 'plan.yaml')

    def test_the_draft_with_its_lift_on_two_floors(self):
        for how in dict(), dict(panel=True):
            with self.subTest(**how), tempfile.TemporaryDirectory() as tmp:
                dxf.write(self.draw(**how), 'Lift', Path(tmp))
                plan = model.read_yaml((Path(tmp) / 'plan.yaml').read_text(encoding='utf-8'))
                whole = {k: plan.pop(k) for k in ('project', 'notes', 'reference', 'start') if k in plan}
                floors = [dict(copy.deepcopy(plan), name=n) for n in ('Ground', 'First')]
                for r in floors[1]['rooms']: r['name'] += ' above'
                floors[0]['lifts'] = [dict(at=[2900, 2200, 4700, 4100], door='down')]
                whole.pop('reference', None)
                (Path(tmp) / 'two.yaml').write_text(yaml.safe_dump(dict(whole, name='Lift', floors=floors)), encoding='utf-8')
                m = model.load(Path(tmp) / 'two.yaml')
                self.assertEqual(len(m.floors[1].lifts), 1)

    def test_with_a_spiral_beside_it(self):
        m = self.draw(stairs_at=(6300, 2600))
        self.assertEqual([(q.shape, q.up, q.turn, q.leave, q.sure) for q in m.stairs], [('spiral', 'up', 'right', 'right', True)])
        self.assertEqual(len(m.lifts), 1)
        with tempfile.TemporaryDirectory() as tmp:
            dxf.write(m, 'Both', Path(tmp))
            text = (Path(tmp) / 'plan.yaml').read_text(encoding='utf-8')
            self.assertIn('#   - {at: [5400, 1700, 7200, 3500], up: up, shape: spiral, turn: right, leave: right}', text)
            self.assertEqual(model.load(Path(tmp) / 'plan.yaml').warnings, [])

    def test_no_door_side(self):
        m = self.draw(open_=False)
        self.assertEqual([q.sure for q in m.lifts], [False])
        self.assertTrue(any('does not show the side of the door' in w for w in m.warn))

    def test_two_beside_each_other(self):
        m = self.draw(shafts=2, cross='A-FLOR-EVTR')
        self.assertEqual([([v - m.origin[i % 2] for i, v in enumerate(q.at)], q.door, q.sure) for q in m.lifts], [([2900, 2200, 4600, 4100], 'down', True), ([4600, 2200, 6300, 4100], 'down', True)])

    def test_two_names_in_one_shaft(self):
        m = self.draw(shafts=2)
        self.assertEqual([([v - m.origin[i % 2] for i, v in enumerate(q.at)], q.door, q.sure) for q in m.lifts], [([2900, 2200, 4600, 4100], 'down', True), ([4600, 2200, 6300, 4100], 'down', True)])

    def test_the_shaft_is_no_room(self):
        m = self.draw()
        self.assertEqual([r.name for r in m.rooms], ['Hall'])
        self.assertFalse(any('open space' in w for w in m.warn), m.warn)

    def test_what_is_no_lift(self):
        for how in dict(word='LIFT LOBBY'), dict(word='SHAFT'), dict(word='ELEV. +3.00'), dict(word=None, cross='A-WALL'), dict(word='STORE', cross='A-FLOR'):
            with self.subTest(**how): self.assertEqual(self.draw(**how).lifts, [])
        m = self.draw(size=1000)
        self.assertEqual(m.lifts, [])
        self.assertTrue(any('was left out: inside' in w for w in m.warn), m.warn)


if __name__ == '__main__':
    unittest.main()

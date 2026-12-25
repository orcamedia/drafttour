"""Drawings from other offices, drawn in the ways that were once read wrongly. tests/import_accuracy.py has many more."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_accuracy as drawn
from drafttour import dxf


class FromOtherOffices(unittest.TestCase):
    def right(self, habit, *buildings):
        """Every wall, door, window, room and name is as in the building."""
        for b in buildings or drawn.BUILDINGS:
            with self.subTest(habit=habit, building=b):
                _, _, result, why, _ = drawn.one((b, habit, None))
                self.assertEqual(why, '')
                self.assertEqual(result['miss'], [])
                self.assertTrue(drawn.perfect(result), {k: result[k] for k in ('size', 'missing', 'extra')})

    def test_the_usual_way(self):
        self.right('usual')

    def test_room_numbers_of_three_digits(self):
        for text, name in {'OFFICE 101': 'Office 101', 'Office 101A': 'Office 101A', 'Meeting 210 (12 seats)': 'Meeting 210', 'Bedroom 2700': 'Bedroom', 'Bedroom 120 x 300': 'Bedroom'}.items():
            self.assertEqual(dxf.room_name(text), name, text)

    def test_a_wall_at_an_angle_meets_a_straight_one(self):
        for habit in ('usual', 'wall lines up to 0.5 mm off', 'PDF, a colour for each layer', 'far from the origin'):
            self.right(habit, 'corner')

    def test_lines_a_millimetre_off(self):
        self.right('wall lines up to 1 mm off')

    def test_a_wall_that_leans_a_little_is_not_made_straight(self):
        line = lambda *q: NS(a=q[:2], b=q[2:])
        self.assertTrue(dxf.level(line(0, 0, 200, 2)))
        self.assertFalse(dxf.level(line(0, 0, 3000, 52)))
        self.assertFalse(dxf.level(line(0, 0, 60, 60)))

    def test_german_layers(self):
        self.right('German layers', 'flat')
        for name in ('Wände', 'Wa\u0308nde', 'AUSSENWAENDE', 'Innenwand'):
            self.assertEqual(dxf.kind_of(name, {}), 'wall', name)
        self.assertEqual(dxf.kind_of('Tueren', {}), 'door')

    def test_walls_in_layers(self):
        self.right('outer walls in layers of brick and insulation')
        self.right('whole sheet, from ArchiCAD')

    def test_lines_further_apart_than_a_wall_are_not_one(self):
        strips = sorted(dxf.paired({p: [[0, 1000]] for p in (0, 120, 180, 300, 900, 1000)}))
        self.assertEqual(strips, [(0, 1000, 0, 300), (0, 1000, 900, 1000)])

    def test_walls_as_wide_lines(self):
        self.right('walls as wide polylines')

    def test_doors_beside_a_corner(self):
        for habit in ('each wall a rectangle of its own', 'doors with a frame', 'doors on the wall layer'):
            self.right(habit)


if __name__ == '__main__':
    unittest.main()

"""Drawings from other offices, drawn in the ways that were once read wrongly. tests/import_accuracy.py has many more."""
import math
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
import ezdxf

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

    def test_doors_drawn_other_ways(self):
        for habit in ('door swings as short lines', 'door swings as short lines, on the wall layer', 'doors half open', 'doors open further than square', 'doors without a swing', 'doors without a swing, with a thick leaf and a frame'):
            self.right(habit)

    def test_a_door_without_a_swing_is_mentioned(self):
        self.assertTrue(any('a leaf without a swing' in w for w in drawn.one(('flat', 'doors without a swing', None))[4]))
        self.assertFalse(any('without a swing' in w for w in drawn.one(('flat', 'usual', None))[4]))

    def test_windows_without_a_layer_of_their_own(self):
        for habit in ('windows on the wall layer', 'windows on the wall layer, as two lines', 'windows on the wall layer, as one line', 'windows on the wall layer, with posts', 'windows on the wall layer, with a sill', 'PDF, walls filled black, the rest black'):
            self.right(habit)
        said = lambda habit: ' '.join(drawn.one(('flat', habit, None))[4])
        self.assertIn('5 window(s) are drawn on the layer of the walls or the doors', said('windows on the wall layer'))
        self.right('windows on the wall layer, walls in layers')
        self.assertIn('5 window(s) are drawn on the layer of the walls or the doors', said('windows on the wall layer, walls in layers'))
        self.assertNotIn('indow', said('usual'))

    def plan(self, *lines, names=(), size=9000):
        """A closed house of 200 mm walls with more lines in it, read."""
        doc = ezdxf.new()
        doc.units = 4
        for layer, *pts in (('WALL', (0, 0), (size, 0), (size, 6000), (0, 6000), (0, 0)), ('WALL', (200, 200), (size - 200, 200), (size - 200, 5800), (200, 5800), (200, 200)), *lines):
            doc.modelspace().add_lwpolyline(pts, dxfattribs=dict(layer=layer))
        for text, at in names: doc.modelspace().add_text(text, height=200, dxfattribs=dict(layer='TEXT')).set_placement(at)
        return dxf.read(Path('made.dxf'), doc=doc)

    def test_a_thin_wall_between_two_thick_ends_is_no_window(self):
        thin = 'WALL', (4400, 200), (4400, 1500), (4450, 1500), (4450, 4500), (4400, 4500), (4400, 5800)
        other = 'WALL', *((9000 - x, y) for x, y in thin[1:])
        self.assertEqual(self.plan(thin, other).windows, [])
        ends = [('WALL', (4400, y), (4600, y)) for y in (1500, 4500)]                 # closed off across the wall: now it is one
        self.assertEqual([w.at for w in self.plan(thin, other, *ends).windows], [[4400, -4500, 4600, -1500]])

    def test_a_drawing_with_a_window_layer_keeps_its_walls(self):
        pane = ('WALL', (2000, 80), (3500, 80)), ('WALL', (2000, 120), (3500, 120)), ('WALL', (2000, 0), (2000, 200)), ('WALL', (3500, 0), (3500, 200))
        self.assertEqual(len(self.plan(*pane).windows), 1)
        glass = [('WINDOW', (6000, y), (7000, y)) for y in (0, 100, 200)]
        self.assertFalse(any(w.at[0] < 5000 for w in self.plan(*pane, *glass).windows))

    def test_a_round_rug_in_a_doorway_is_no_door(self):
        doc = ezdxf.new()
        doc.units = 4
        for q in (((0, 0), (4000, 0), (4000, 200), (200, 200), (200, 5800), (4000, 5800), (4000, 6000), (0, 6000)), ((5000, 0), (9000, 0), (9000, 6000), (5000, 6000), (5000, 5800), (8800, 5800), (8800, 200), (5000, 200))):
            doc.modelspace().add_lwpolyline(q, close=True, dxfattribs=dict(layer='WALL'))
        doc.modelspace().add_arc((4000, 200), 1000, 0, 130, dxfattribs=dict(layer='0'))
        self.assertEqual(dxf.read(Path('made.dxf'), doc=doc).doors, [])
        doc.modelspace().add_line((4000, 200), (4000 + 1000 * math.cos(math.radians(130)), 200 + 1000 * math.sin(math.radians(130))), dxfattribs=dict(layer='0'))
        self.assertEqual([d.at for d in dxf.read(Path('made.dxf'), doc=doc).doors], [[4000, -200, 5000, 0]])

    def test_the_door_of_the_neighbours_is_not_in_our_wall(self):
        turn = lambda a: (9100 + 900 * math.cos(math.radians(a)), 2000 + 900 * math.sin(math.radians(a)))
        leaf = lambda layer: self.plan((layer, (9100, 2000), turn(50)), (layer, *map(turn, range(50, 91, 10)))).doors
        self.assertEqual(leaf('ADJOINING'), [])
        self.assertEqual(len(leaf('DOOR')), 1)

    def test_a_wall_around_the_site(self):
        self.right('a boundary wall around the site')
        self.right('whole sheet, by hand')

    def test_a_glass_room_in_a_hall_is_not_the_building(self):
        room = [('WALL', (3000, 2000), (6000, 2000), (6000, 4000), (3000, 4000), (3000, 2000)), ('WALL', (3100, 2100), (5900, 2100), (5900, 3900), (3100, 3900), (3100, 2100)),
                *(('WINDOW', (4000, y), (5000, y)) for y in (2000, 2050, 2100))]
        names = [('Office', (4500, 3000)), ('Workshop', (1000, 1000)), ('Storage', (8000, 5000))]
        self.assertEqual(round(self.plan(*room, names=names).area), 54)
        self.assertEqual(round(self.plan(*room, names=names[:1]).area), 6)

    def test_names_on_more_lines(self):
        self.right('names on two lines')
        self.right('names as mtext, with the number above')
        for lines, name in {('LIVING', 'ROOM'): 'LIVING ROOM', ('01', 'KITCHEN', '12.4 m²'): 'KITCHEN', ('LIVING AND', 'DINING'): 'LIVING AND DINING', ('BEDROOM', '2'): 'BEDROOM 2',
                            ('KITCHEN', 'TILES 600 x 600'): 'KITCHEN', ('OFFICE 101', '12 m²'): 'OFFICE 101', ('KITCHEN',): 'KITCHEN', (): ''}.items():
            self.assertEqual(dxf.name_of(list(lines)), name, lines)

    def test_two_rooms_above_each_other_keep_their_own_names(self):
        text = lambda s, y, high=200: NS(text=s, at=(0, y), high=high)
        read = lambda *q: [n.text for n in dxf.stacked(list(q))]
        self.assertEqual(read(text('LIVING', 0), text('ROOM', 300)), ['LIVING ROOM'])
        self.assertEqual(read(text('KITCHEN', 0), text('STORE', 1500)), ['KITCHEN', 'STORE'])
        self.assertEqual(read(text('LIVING', 0), text('ROOM', 300, 120)), ['LIVING', 'ROOM'])

    def test_layers_in_more_languages(self):
        for habit in ('Italian layers', 'Dutch layers', 'Portuguese layers'):
            self.right(habit)
        for name, kind in dict(MURI='wall', Tramezzi='wall', FINESTRE='window', PORTE='door', RAMEN='window', DEUREN='door', TRAPPEN='stair', JANELAS='window', PORTAS='door', ESCADA='stair', COTAS='ignore', QUOTE='ignore', ARREDI='furniture',
                               FRAMES='other', SUPPORT='other', PARAMETER='other', TRAPEZOID='other', MURAL='other').items():
            self.assertEqual(dxf.kind_of(name, {}), kind, name)

    def test_walls_as_multilines_and_one_layer(self):
        for habit in ('walls as multilines', 'all on one layer', 'all on one layer, the user names it wall', 'PDF, all one black line'):
            self.right(habit)
        said = drawn.one(('flat', 'all on one layer', None))[4]
        self.assertTrue(any('Everything is drawn on one layer' in w for w in said))
        self.assertFalse(any('switched off' in w for w in said))


if __name__ == '__main__':
    unittest.main()

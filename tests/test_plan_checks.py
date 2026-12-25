"""A mistake in a plan is named, never a crash, and a plan that is far too large is refused at once."""
import copy
import time
import unittest
from pathlib import Path
from drafttour import model, stairs

HERE = Path(__file__).resolve().parents[1] / 'examples/room.yaml'
SHELL = [[0, 0], [8000, 0], [8000, 6000], [0, 6000]]
WALLS = [[0, 0, 8000, 150], [0, 5850, 8000, 6000], [0, 150, 150, 5850], [7850, 150, 8000, 5850], [4000, 150, 4100, 5850]]
HOUSE = dict(name='House', tour=['A'], notes=['Check on site'], outline=SHELL, walls=WALLS,
             rooms=[dict(name='A', rects=[[150, 150, 4000, 5850]]), dict(name='B', rects=[[4100, 150, 7850, 5850]])],
             doors=[dict(at=[4000, 2000, 4100, 2900], swing='left', hinge='top')], windows=[dict(at=[5000, 0, 6500, 150], glazed=True)],
             items=[dict(type='table', at=[5000, 3000, 6200, 3800])], railings=[dict(line=[600, 1500, 1600, 1500])],
             wall_finishes=[dict(room='A', line=[150, 1000, 150, 3000])])


def house(where=(), value=None):
    plan = copy.deepcopy(HOUSE)
    if where:
        part = plan
        for k in where[:-1]: part = part[k]
        part[where[-1]] = value
    return model.parse(plan, HERE)


class PlanCheckTests(unittest.TestCase):
    def test_doors_fit_under_the_ceiling(self):
        with self.assertRaisesRegex(model.PlanError, 'door_height: the doors are 3000 mm high and the ceiling is at 2700'):
            model.parse(copy.deepcopy(dict(HOUSE, door_height=3000, windows=[])), HERE)
        low = model.parse(copy.deepcopy(dict(HOUSE, ceiling=2000, windows=[])), HERE).floors[0]       # the usual height is not a mistake of the plan
        self.assertEqual((low.door_height, low.doors[0].high), (2000, 2000))
        own = dict(HOUSE, door_height=3000, windows=[], doors=[dict(HOUSE['doors'][0], height=1900)])
        self.assertEqual(model.parse(copy.deepcopy(own), HERE).floors[0].doors[0].high, 1900)         # no door has the usual height
        self.assertEqual(model.parse(copy.deepcopy(dict(HOUSE, door_height=2700, ceiling=2700, windows=[])), HERE).floors[0].doors[0].high, 2700)

    def test_mistakes_are_named(self):
        self.assertEqual(house().warnings, [])
        for where, value, says in (
                (('scale',), 'x', 'scale: the scale of the sheets'), (('scale',), -50, 'from 1 to 5000'), (('tour',), 101, 'tour: expected a list'), (('notes',), 101, 'notes: expected a list'),
                (('doors', 0), None, 'door 1: expected "key: value"'), (('doors', 0), 'words', 'door 1: expected'), (('windows', 0, 'joints'), 'words', 'window 1: joints'),
                (('rooms', 0, 'label'), [], 'room "A": label must be text'), (('railings', 0, 'type'), [], 'railing 1: type'),
                (('wall_finishes', 0, 'kind'), [], 'wall finish 1: kind'), (('wall_finishes', 0, 'pattern'), {}, 'wall finish 1'), (('wall_finishes', 0, 'face'), [], 'wall finish 1: face'),
                (('wall_finishes', 0, 'edge'), [], 'wall finish 1: edge'), (('items', 0, 'seats'), 3000, 'from 1 to 100')):
            with self.subTest(where=where, value=value), self.assertRaisesRegex(model.PlanError, says): house(where, value)
        leaning = dict(line=[4000, 2000, 4500, 2900], swing='left', hinge=[])
        with self.assertRaisesRegex(model.PlanError, 'hinge must be'): house(('doors', 0), leaning)
        several = dict(name='T', floors=[{k: v for k, v in HOUSE.items() if k not in ('tour', 'notes')} | dict(name='Low', stairs=[dict(at=[5000, 4700, 7800, 5800], up=[])]),
                                         dict(name='High', outline=SHELL, walls=WALLS[:4], rooms=[dict(name='C', rects=[[150, 150, 7850, 5850]])])])
        with self.assertRaisesRegex(model.PlanError, 'stairs 1: up is'): model.parse(several, HERE)

    def test_a_number_is_a_label(self):
        self.assertEqual(house(('rooms', 0, 'label'), 101).rooms[0].label, '101')
        self.assertEqual(house(('rooms', 0, 'label'), '').rooms[0].label, '')          # no name on the drawing
        self.assertEqual(house(('items', 0, 'seats'), 100).items[0].opts['seats'], 100)

    def test_spirals_without_room_for_a_head(self):
        """Every way onto and off a spiral either has steps or a reason."""
        told = 0
        for rise in (2000, 2100, 2700, 3000):
            for up in stairs.AHEAD:
                for turn in ('left', 'right'):
                    for leave in (None, *stairs.AHEAD):
                        try: self.assertGreater(stairs.build([0, 0, 1800, 1800], up, 'spiral', turn, None, rise, leave).going, 0)
                        except ValueError as error: told += 1; self.assertIn('leave', str(error))
        self.assertGreater(told, 0)

    def test_a_floor_that_is_far_too_large(self):
        def square(side): return dict(name='Q', outline=[[0, 0], [side, 0], [side, side], [0, side]], walls=[[0, 0, side, 150]], rooms=[dict(name='R', rects=[[150, 150, side - 150, side - 150]])])
        start = time.monotonic()
        for side in (300_000, 1e9):
            with self.assertRaisesRegex(model.PlanError, 'The largest is 40,000 sq m'): model.parse(square(side), HERE)
        self.assertLess(time.monotonic() - start, 5)
        self.assertEqual(model.parse(square(60_000), HERE).nx, 600)


if __name__ == '__main__':
    unittest.main()

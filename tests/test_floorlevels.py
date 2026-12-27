"""Floors that lie higher or lower, the steps between them, and what stands on them. The plan is made up."""
import copy
import unittest
from pathlib import Path

from shapely.geometry import Point, Polygon

from drafttour import floorlevels, model

PLAN = dict(
    name='Split', ceiling=2800, outline=[[0, 0], [9000, 0], [9000, 6000], [0, 6000]],
    walls=[[0, 0, 9000, 200], [0, 5800, 9000, 6000], [0, 200, 200, 5800], [8800, 200, 9000, 5800], [6000, 200, 6100, 5800], [6100, 3000, 8800, 3100]],
    doors=[dict(at=[6000, 1000, 6100, 1900], hinge='top', swing='right'), dict(at=[6000, 4000, 6100, 4900], hinge='top', swing='right'), dict(at=[2000, 5800, 2900, 6000], hinge='left', swing='up', outside=True)],
    rooms=[dict(name='Living', rects=[[200, 200, 6000, 5800]]), dict(name='Bath', rects=[[6100, 200, 8800, 3000]], level=-150), dict(name='Study', rects=[[6100, 3100, 8800, 5800]], level=150)],
    levels=[dict(at=[600, 600, 3600, 3400], level=-450)],
    level_steps=[dict(at=[3000, 1500, 3600, 2500], up='right')])


def read(**changes):
    return model.parse(copy.deepcopy(PLAN) | changes, Path('plan.yaml'))


class FloorLevels(unittest.TestCase):
    def setUp(self):
        self.whole = read(); self.m = self.whole.floors[0]

    def at(self, x, d): return floorlevels.at(self.m, x, d)

    def wrong(self, text, **changes):
        with self.assertRaises(model.PlanError) as e: read(**changes)
        self.assertIn(text, str(e.exception))

    def test_heights(self):
        self.assertEqual([self.at(*p) for p in ((5000, 5000), (1000, 1000), (7000, 1000), (7000, 5000))], [0, -450, -150, 150])
        self.assertEqual([self.at(x, 2000) for x in (2900, 3100, 3500, 3700)], [-450, -300, -150, 0])

    def test_a_door_stands_on_the_higher_side(self):
        self.assertEqual([d.base for d in self.m.doors], [0, 150, 0])
        band = lambda z, x, d: next(any(inside(p, x, d) for p in polys) for a, b, polys in self.m.bands if a <= z < b)
        self.assertTrue(band(100, 6050, 4500)); self.assertFalse(band(200, 6050, 4500))      # wall under the threshold
        self.assertFalse(band(2200, 6050, 4500)); self.assertTrue(band(2300, 6050, 4500))    # and the head as much higher
        self.assertEqual(self.at(6050, 4500), 150); self.assertEqual(self.at(6050, 1500), 0)

    def test_one_walks_over_the_steps_only(self):
        self.assertEqual(self.whole.warnings, [])
        self.assertFalse(free(self.m, 3650, 3000)); self.assertTrue(free(self.m, 3600, 2000))
        self.assertTrue(free(self.m, 6050, 1500))           # one step down through the door
        deep = read(levels=[dict(at=[200, 200, 3600, 5800], level=-450)], level_steps=[], start=dict(at=[5000, 3000]), rooms=[dict(name='Living', rects=[[3600, 200, 6000, 5800]]), dict(name='Pit', rects=[[200, 200, 3600, 5800]]), *PLAN['rooms'][1:]])
        self.assertTrue(any('"Pit": cannot be reached' in w for w in deep.warnings), deep.warnings)

    def test_what_is_refused(self):
        self.wrong('level must be from', levels=[dict(at=[600, 600, 3600, 3400], level=-3000)])
        self.wrong('outside the outline', levels=[dict(at=[-900, 600, 3600, 3400], level=-300)])
        self.wrong('need a length of', level_steps=[dict(at=[3400, 1500, 3600, 2500], up='right')])
        self.wrong('Turn the steps', level_steps=[dict(at=[3000, 1500, 3600, 2500], up='left')])
        self.wrong('either at', levels=[dict(level=-300)])
        self.wrong('reaches over the ceiling', door_height=2700)

    def test_a_plan_without_levels_is_as_it_was(self):
        flat = {k: v for k, v in PLAN.items() if k not in ('levels', 'level_steps')} | dict(rooms=[{k: v for k, v in r.items() if k != 'level'} for r in PLAN['rooms']])
        m = model.parse(copy.deepcopy(flat), Path('plan.yaml'))
        self.assertEqual((m.floors[0].uneven, m.floors[0].flights, m.floors[0].brinks), ([], [], []))


def inside(rings, x, d):
    return Polygon(rings[0], rings[1:]).contains(Point(x, d))


def free(m, x, d):
    k, n, on = int(d // 100) * m.nx + int(x // 100), 0, False
    for run in m.runs:
        n += run
        if k < n: return on
        on = not on


if __name__ == '__main__': unittest.main()

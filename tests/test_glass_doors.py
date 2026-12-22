"""Doors that stand in a partition, such as the front of a glass cabin."""
import copy
import json
import math
import re
import unittest
from pathlib import Path

import yaml

from drafttour import cad, model, web

PATH = Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'


class GlassDoors(unittest.TestCase):
    def load(self, part, *doors, **more):
        raw = yaml.safe_load(PATH.read_text(encoding='utf-8'))
        raw['partitions'] = [part]
        raw['doors'] += doors
        raw.update(more)
        self.before = len(raw['doors']) - len(doors)
        m = model.parse(copy.deepcopy(raw), PATH)
        return m, m.doors[self.before:], m.partitions[0]

    def test_door_makes_its_own_opening(self):
        line = dict(line=[200, 3600, 4900, 3600])
        _, _, closed = self.load(line)
        self.assertEqual(closed.segs, [[200, 4900]])
        m, (door,), part = self.load(line, dict(at=[2000, 3580, 2900, 3620], swing='down', hinge='left'))
        self.assertEqual(part.segs, [[200, 1950], [2950, 4900]])            # the door and its frame
        self.assertTrue(door.screen and door.leaves[0]['glass'])
        self.assertEqual(m.warnings, [])                                    # in a wall, and the room behind can be reached
        self.assertEqual(part.shown, part.segs)
        data = web.data(m, m.floors)
        text = json.dumps(data)
        self.assertEqual(text.count('"screen"'), 1)
        self.assertEqual(text.count('"shown"'), 1)

    def test_written_as_a_line_and_wood_on_request(self):
        _, (door,), part = self.load(dict(line=[200, 3600, 4900, 3600]), dict(line=[2000, 3600, 2900, 3600], swing='down', hinge='left', glass=False))
        self.assertEqual(part.segs, [[200, 1950], [2950, 4900]])
        self.assertFalse(door.leaves[0]['glass'])
        self.assertTrue(door.screen)

    def test_joins_a_gap_and_the_end(self):
        _, _, part = self.load(dict(line=[200, 3600, 4900, 3600], gaps=[[2500, 3300], [4200, 4500]]), dict(at=[2000, 3580, 2900, 3620], swing='up', hinge='left'),
                               dict(at=[200, 3580, 900, 3620], swing='up', hinge='left'))
        self.assertEqual(part.gaps, [[200, 950], [1950, 3300], [4200, 4500]])
        self.assertEqual(part.segs, [[950, 1950], [3300, 4200], [4500, 4900]])
        self.assertEqual(part.shown, part.segs)

    def test_hidden_gaps_stay_off_the_sheet(self):
        _, _, part = self.load(dict(line=[200, 3600, 4900, 3600], gaps=[[3500, 4300]], gaps_on_plan=False), dict(at=[2000, 3580, 2900, 3620], swing='up', hinge='left'))
        self.assertEqual(part.shown, [[200, 1950], [2950, 4900]])

    def test_at_an_angle(self):
        start, end = (1000, 1500), (3400, 4700)                             # 4000 mm long
        spot = lambda u: [start[0] + .6 * u, start[1] + .8 * u]
        for a, b in ((1000, 1900), (1900, 1000)):
            _, (door,), part = self.load(dict(line=[*start, *end]), dict(line=[*spot(a), *spot(b)], swing='right', hinge='top'))
            for s, t in zip(sum(part.segs, []), [0, 950, 1950, 4000]): self.assertAlmostEqual(s, t, places=3)
            self.assertTrue(door.screen)

    def test_sliding_along_glass(self):
        m, (door,), _ = self.load(dict(line=[200, 3600, 4900, 3600]), dict(at=[2500, 3580, 3400, 3620], swing='down', hinge='left', slide='wall'))
        self.assertEqual(m.warnings, [])
        m, _, _ = self.load(dict(line=[2000, 3600, 4900, 3600]), dict(at=[2100, 3580, 3000, 3620], swing='down', hinge='left', slide='wall'))
        self.assertIn('plain wall to slide along', str(m.warnings))

    def test_solid_partition_keeps_a_wooden_door(self):
        _, (door,), part = self.load(dict(line=[200, 3600, 4900, 3600], thickness=60), dict(at=[2000, 3570, 2900, 3630], swing='down', hinge='left'))
        self.assertFalse(door.screen or door.leaves[0]['glass'])
        self.assertEqual(part.segs, [[200, 1950], [2950, 4900]])

    def test_other_doors_are_left_alone(self):
        raw = yaml.safe_load(PATH.read_text(encoding='utf-8'))
        wall = raw['doors'][0]['at']
        middle = (wall[0] + wall[2]) / 2
        m, _, part = self.load(dict(line=[middle, 200, middle, 5800]))       # runs along the wall that holds the first door
        self.assertFalse(any(d.screen for d in m.doors))
        self.assertEqual(part.segs, [[200, 5800]])
        self.assertNotIn('"screen"', json.dumps(web.data(m, m.floors)))

    def test_additions_to_the_scene_are_marked(self):
        """The baked light of a plan without doors in glass must survive this feature: the key leaves the marked parts out."""
        text = (PATH.parents[2] / 'drafttour/viewer/scene.js').read_text(encoding='utf-8')
        rest = re.sub(r'/\*\+\*/.*?/\*-\*/', '', text)
        self.assertNotRegex(rest, r'lift, screen|!screen|\|\| screen')
        self.assertEqual(text.count('/*+*/'), text.count('/*-*/'))


if __name__ == '__main__':
    unittest.main()

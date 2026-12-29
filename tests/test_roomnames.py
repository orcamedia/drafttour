"""The name of a room on the drawing stands clear of the furniture. Run: .venv/bin/python -m unittest discover tests"""
import copy
import sys
import unittest
from pathlib import Path

from shapely.geometry import box

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from drafttour import cad, model, roomnames

PLAN = dict(name='Names', outline=[[0, 0], [6000, 0], [6000, 5000], [0, 5000]], walls=[[0, 0, 6000, 150], [0, 0, 150, 5000], [5850, 0, 6000, 5000], [0, 4850, 6000, 5000]],
            doors=[dict(at=[0, 300, 150, 1200], swing='right', hinge='top')], rooms=[dict(name='Room', rects=[[150, 150, 5850, 4850]])], start=dict(at=[1000, 1000], look=[3000, 2500]))
words = lambda r, at, K=1: box(at[0] - len(r.label) * r.label_height * K * .4, at[1] - r.label_height * K * .8, at[0] + len(r.label) * r.label_height * K * .4, at[1] + r.label_height * K * .8)


class RoomNames(unittest.TestCase):
    def at(self, *items, **room):
        raw = copy.deepcopy(PLAN); raw['items'] = list(items); raw['rooms'][0].update(room)
        m = model.parse(raw, ROOT / 'plan.yaml')
        return m, roomnames.places(m)[0]

    def test_in_the_middle_when_that_is_free(self):
        self.assertEqual(self.at()[1], [3000, 2500])
        self.assertEqual(self.at(dict(type='rug', at=[2000, 1500, 4000, 3500]))[1], [3000, 2500])        # a name can lie on a rug

    def test_moves_to_the_nearest_free_place(self):
        m, at = self.at(dict(type='bed', at=[2000, 1500, 4000, 2700], face='up'))
        self.assertEqual(at[0], 3000); self.assertGreater(at[1], 2700); self.assertLess(at[1], 3200)
        self.assertFalse(words(m.rooms[0], at).intersects(m.items[0].area))
        m, at = self.at(dict(type='table', at=[2400, 2000, 3600, 3000], face='up'))                       # and past the chairs of a table
        self.assertFalse(words(m.rooms[0], at).intersects(m.items[0].area.buffer(roomnames.CHAIRS - 1, join_style='mitre')))

    def test_a_pinned_name_stays(self):
        self.assertEqual(self.at(dict(type='bed', at=[2000, 1500, 4000, 2700], face='up'), pin=[3000, 2000])[1], [3000, 2000])

    def test_a_full_room(self):
        self.assertEqual(self.at(dict(type='box', at=[1300, 200, 5800, 4800]), name='A room with a long name')[1], [3000, 2500])       # nowhere else to go

    def test_the_examples(self):
        for name in ('tests/projects/reef-house/plan.yaml', 'projects/_starter/plan.yaml', 'projects/lagoon-apartment/plan.yaml', 'examples/styled-home.yaml'):
            for f in model.load(ROOT / name).floors:
                K = cad.fit(f) / 75
                for r, at in zip(f.rooms, roomnames.places(f, K)):
                    if r.pinned or at == r.pin: continue
                    with self.subTest(name, room=r.name):
                        self.assertTrue(r.U.contains(words(r, at, K)))
                        self.assertFalse([i.type for i in f.items if i.type != 'rug' and i.area.intersects(words(r, at, K))])


if __name__ == '__main__':
    unittest.main()

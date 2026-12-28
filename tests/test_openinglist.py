"""The door and window schedule, and its marks on the floor plan. Run: .venv/bin/python -m unittest discover tests"""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

import ezdxf
import yaml
from shapely.geometry import Point

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from drafttour import cad, dxf, model, openinglist

# two rooms side by side: the wall between them stands at 4000
ROOM = '''
name: Two rooms
ceiling: 2700
door_height: 2100
outline: [[0, 0], [8000, 0], [8000, 5000], [0, 5000]]
walls: [[0, 0, 8000, 150], [0, 4850, 8000, 5000], [0, 150, 150, 4850], [7850, 150, 8000, 4850], [4000, 150, 4100, 4850]]
rooms:
  - {name: Left, rects: [[150, 150, 4000, 4850]]}
  - {name: Right, rects: [[4100, 150, 7850, 4850]]}
'''
ACROSS = [4000, 2000, 4100, 2900]


class OpeningList(unittest.TestCase):
    def rows(self, **more):
        return openinglist.rows(model.parse({**yaml.safe_load(ROOM), **more}, ROOT / 'projects/_starter/plan.yaml'))

    def test_hinges_as_seen_from_the_side_it_opens_to(self):
        # it opens to the right, so you stand in Right and look left: up on the plan is on your right
        for swing, hinge, hand, into in (('right', 'top', 'right', 'Right'), ('right', 'bottom', 'left', 'Right'), ('left', 'top', 'left', 'Left'), ('left', 'bottom', 'right', 'Left')):
            row, = self.rows(doors=[dict(at=ACROSS, swing=swing, hinge=hinge)])
            self.assertEqual((row['hand'], row['to'], row['how']), (hand, into, f'Opens into {into}, hinged on its {hand} side'))
        for swing, hinge, hand in (('up', 'left', 'right'), ('up', 'right', 'left'), ('down', 'left', 'left'), ('down', 'right', 'right')):
            row, = self.rows(doors=[dict(at=[1000, 4850, 1900, 5000], swing=swing, hinge=hinge)])
            self.assertEqual((row['hand'], {row['room'], row['to']}), (hand, {'Left', 'Outside'}))
            self.assertEqual(row['how'].split(',')[0], 'Opens into Left' if swing == 'up' else 'Opens outwards')

    def test_sizes_and_kinds(self):
        rows = self.rows(doors=[dict(at=ACROSS, swing='right', hinge='top', height=2300), dict(at=[1000, 4850, 2600, 5000], swing='up', double=True), dict(at=[5000, 4850, 6000, 5000], swing='up', passage=True, hinge='left'),
                                dict(at=[4000, 3400, 4100, 4300], swing='left', hinge='top', slide='wall')],
                         windows=[dict(at=[600, 0, 2600, 150], columns=2, opens=['left', 'fixed'], frame='#112233', opens_in=True), dict(at=[5000, 0, 6000, 150], sill=1000, head=2000, glass='none'), dict(at=[7850, 1000, 8000, 2000], sill=800, head=2200)])
        self.assertEqual([r['mark'] for r in rows], ['D1', 'D2', 'D3', 'W1', 'W2', 'O1', 'O2'])
        self.assertEqual([r['type'] for r in rows], ['Door', 'Double door', 'Sliding door', 'Window', 'Window', 'Opening', 'Opening'])
        self.assertEqual([(r['width'], r['height']) for r in rows], [(1000, 2300), (1760, 2100), (1000, 2100), (2000, 1200), (1000, 1400), (1000, 2100), (1000, 1000)])    # doors with their frame
        self.assertEqual([r['leaves'] for r in rows], ['1 × 900', '2 × 800', '1 × 900', '2 panes', '1 pane', '', ''])
        self.assertEqual([r['glass'] for r in rows], ['None', 'Clear', 'None', 'Clear', 'Clear', '', ''])
        self.assertEqual((rows[3]['how'], rows[3]['colour'], rows[4]['how']), ('1 side-hung, 1 fixed · opens inwards', '#112233', 'How it opens is not in the plan'))
        self.assertEqual([(r['room'], r['to']) for r in rows[3:6]], [('Left', 'Outside'), ('Right', 'Outside'), ('Outside', 'Right')])
        self.assertEqual(openinglist.total(rows), '3 doors  ·  2 windows  ·  2 openings')

    def test_marks_of_the_next_floor_do_not_move(self):
        m = model.load(ROOT / 'tests/projects/reef-house/plan.yaml')
        upstairs = [k for k, _, _ in openinglist.openings(m.floors[1])]
        self.assertEqual(upstairs[:2], ['D101', 'D102'])
        m.floors[0].doors.append(m.floors[0].doors[0])
        self.assertEqual([k for k, _, _ in openinglist.openings(m.floors[1])], upstairs)
        marks = [r['mark'] for r in openinglist.rows(m)]
        self.assertEqual(len(marks), len(set(marks)))

    def test_every_mark_is_on_the_plan_and_clear_of_it(self):
        for name in ('tests/projects/reef-house/plan.yaml', 'projects/lagoon-apartment/plan.yaml', 'projects/_starter/plan.yaml', 'examples/windows-and-doors.yaml', 'examples/arches.yaml', 'examples/curved-wall.yaml'):
            m = model.load(ROOT / name)
            for f in m.floors:
                with self.subTest(name, floor=f.level):
                    K = cad.fit(f) / 75
                    spots = openinglist.spots(f, K)
                    self.assertEqual([s[0] for s in spots], [k for k, _, _ in openinglist.openings(f)])
                    round_ = [Point(x, d).buffer(r) for _, _, x, d, r in spots]
                    self.assertTrue(all(p.intersection(f.wall_shape).area < .05 * p.area for p in round_))
                    self.assertTrue(all(p.distance(q) > 0 for i, p in enumerate(round_) for q in round_[i + 1:]))
                    for (_, _, x, d, r), (_, _, o) in zip(spots, openinglist.openings(f)):      # beside its own opening
                        self.assertLess(model.shape_of(o).distance(Point(x, d)), 900 * max(1, K))

    def test_files_and_the_drawing(self):
        m = model.load(ROOT / 'examples/arches.yaml')
        m.rooms[0].name = '=Living'
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            self.assertGreater(openinglist.write(m, out, 'list').stat().st_size, 2000)
            table = list(csv.DictReader((out / 'list.csv').read_text(encoding='utf-8-sig').splitlines()))
            self.assertEqual([r['mark'] for r in table], ['D1', 'D2', 'D3', 'W1', 'W2', 'W3', 'W4', 'O1'])
            self.assertEqual((table[0]['top'], table[0]['room'], table[0]['hinges']), ('round arch', "'=Living", 'right'))
            cad.draw(m, out, 'plan')
            doc = ezdxf.readfile(out / 'plan.dxf')
            texts = [e.dxf.text for e in doc.modelspace().query('TEXT[layer=="A-OPENING-MARK"]')]
            self.assertEqual(sorted(texts), sorted(r['mark'] for r in table))
            self.assertEqual((dxf.kind_of('A-OPENING-MARK', {}), [dxf.room_name(t) for t in texts]), ('other', [None] * len(texts)))    # an import takes them for nothing
            self.assertIsNone(openinglist.write(model.parse(yaml.safe_load(ROOM), ROOT / 'projects/_starter/plan.yaml'), out, 'none'))
            self.assertFalse((out / 'none.csv').exists())


if __name__ == '__main__':
    unittest.main()

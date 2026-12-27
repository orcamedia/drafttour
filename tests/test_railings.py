"""Balconies and railings: on the open sides of a balcony, drawn by hand, open to the sky, in the tour, on the sheet and in the schedule."""
from pathlib import Path
import copy
import csv
import json
import re
import shutil
import subprocess
import tempfile
import unittest

import ezdxf
import yaml
from shapely.geometry import Point, Polygon
from drafttour import bake, cad, editor, model, schedule, web

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'
SCENE = ROOT / 'drafttour/viewer/scene.js'
# A flat with a cut corner. Three balconies along the bottom: one stops short of the edge, one has a column on its edge and
# one has a side at an angle. The nook is called a balcony but has walls all around.
PLAN = dict(
    name='Balconies', ceiling=2700, outline=[[0, 0], [12000, 0], [12000, 6000], [9000, 9000], [0, 9000]],
    walls=[[0, 0, 12000, 150], [0, 0, 150, 6000], [11850, 0, 12000, 6000], [0, 5850, 12000, 6000], [2950, 6000, 3050, 9000], [6000, 6000, 6100, 9000], [8000, 150, 8100, 5850]],
    columns=[[4500, 8900, 300, 300]],
    doors=[dict(at=[5000, 0, 5900, 150], hinge='left', swing='down', outside=True), dict(at=[1000, 5850, 1900, 6000], hinge='left', swing='up'),
           dict(at=[4000, 5850, 4900, 6000], hinge='left', swing='up'), dict(at=[7000, 5850, 7900, 6000], hinge='left', swing='up'),
           dict(at=[8000, 2500, 8100, 3400], hinge='top', swing='left')],
    rooms=[dict(name='Living', rects=[[150, 150, 8000, 5850]]),
           dict(name='Front', rects=[[100, 6000, 2950, 8900]], balcony=True),
           dict(name='Middle', rects=[[3050, 6000, 6000, 9000]], balcony='bars', railing_height=1000, ceiling='sky'),
           dict(name='Loggia', shape=[[6100, 6000], [11850, 6000], [9000, 8850], [6100, 8850]], balcony='parapet_glass'),
           dict(name='Nook', rects=[[8100, 150, 11850, 5850]], balcony='rails')],
    railings=[dict(line=[1000, 3000, 4000, 3000], type='rails', height=900), dict(path=[[5000, 1000], [7000, 1000], [7000, 2500]], type='parapet')])
NO_SIDE = 'room "Nook": none of its sides is open at the edge of the building, so it has no railing. Draw one under railings, or write balcony: none'


class Railings(unittest.TestCase):
    def load(self, **changes):
        return model.parse(copy.deepcopy(dict(PLAN, **changes)), START)

    def bad(self, **changes):
        with self.assertRaises(model.PlanError) as e:
            self.load(**changes)
        return str(e.exception)

    def rooms(self, i, **changes):
        rooms = copy.deepcopy(PLAN['rooms'])
        rooms[i].update(changes)
        return rooms

    def test_open_sides_of_a_balcony(self):
        m = self.load()
        got = [(r.type, r.height, [[round(v) for v in p] for p in r.path]) for r in m.railings]
        self.assertEqual(got, [
            ('bars', 1000, [[6000, 8940], [4650, 8940]]),                  # up to the column on the edge
            ('bars', 1000, [[4350, 8940], [3050, 8940]]),                  # and on from it to the wall
            ('glass', 1100, [[2950, 8940], [60, 8940], [60, 6000]]),       # the room stops 100 short of the edge: its railing still turns the corner
            ('parapet_glass', 1100, [[11915, 6000], [8975, 8940], [6100, 8940]]),     # from the end of the wall, down the side at an angle and around
            ('rails', 900, [[1000, 3000], [4000, 3000]]),                  # the two that are drawn
            ('parapet', 1100, [[5000, 1000], [7000, 1000], [7000, 2500]])])
        self.assertEqual(m.warnings, [NO_SIDE])
        self.assertEqual([(r.name, r.outdoor, r.tile, r.sky) for r in m.rooms],
                         [('Living', False, False, False), ('Front', True, True, False), ('Middle', True, True, True), ('Loggia', True, True, False), ('Nook', True, True, False)])
        every = web.data(m, None)['railings']
        self.assertEqual(every, [dict(type=r.type, height=r.height, path=r.path) for r in m.railings])

    def test_a_window_or_a_door_in_an_open_side(self):
        """Something that stands in an open side takes the place of the railing there."""
        m = self.load(walls=PLAN['walls'] + [[0, 6000, 150, 7000], [0, 8000, 150, 9000]], windows=[dict(at=[0, 7000, 150, 8000], sill=900)], rooms=self.rooms(1, rects=[[150, 6000, 2950, 9000]]))
        glass = [r.path for r in m.railings if r.type == 'glass']
        self.assertEqual(glass, [[[2950, 8940], [150, 8940]]])            # only the bottom: a wall with a window is on the left
        m = self.load(rooms=self.rooms(4, balcony='none'))                # no railing wanted
        self.assertEqual(m.warnings, [])
        self.assertEqual(len(m.railings), 6)
        self.assertEqual(m.rooms[4].railing, None)

    def test_nobody_walks_through_a_railing(self):
        m, plain = self.load(), self.load(rooms=[{k: v for k, v in r.items() if k not in ('balcony', 'railing_height')} for r in PLAN['rooms']], railings=[])
        def free(m, x, d):
            cells, on = [], False
            for n in m.runs: cells += [on] * n; on = not on
            return cells[int(d // 100) * m.nx + int(x // 100)]
        self.assertTrue(free(plain, 2500, 3050) and free(plain, 6050, 1050))
        self.assertFalse(free(m, 2500, 3050) or free(m, 6050, 1050))       # the two drawn ones are in the way
        self.assertTrue(free(m, 2500, 3550))

    def test_open_to_the_sky(self):
        m = self.load()
        d = web.data(m, None)
        roof = sum(Polygon(p[0], p[1:]).area for p in d['roof'])
        self.assertAlmostEqual(roof, m.shell.area - 2950 * 3000, delta=3e5)                # no roof over the middle balcony, but for its column
        spots = [Point(q) for f in m.fittings for q in ([f['at'][:2]] if 'at' in f else [f['line'][:2], f['line'][2:]])]
        over = lambda a, b, c, e: sum(p.within(Polygon([[a, b], [c, b], [c, e], [a, e]])) for p in spots)
        self.assertEqual(over(3050, 6000, 6000, 9000), 0)                 # no ceiling to hold a light
        self.assertGreater(over(100, 6000, 2950, 8900), 0)                # the balcony beside it has its lights
        with tempfile.TemporaryDirectory() as folder:
            web.write(m, Path(folder) / 'tour.html')
            page = (Path(folder) / 'tour.html').read_text(encoding='utf-8')
        self.assertIn('Open to the sky: Middle', page)
        rows = {r['room']: r for r in schedule.rows(m)}
        self.assertEqual(rows['Middle']['ceiling'], 'sky')
        self.assertEqual(schedule.high('sky'), ('open sky', 'open sky'))
        self.assertIn('sky', self.bad(rooms=self.rooms(0, ceiling='heaven')))

    def test_no_floor_over_the_sky(self):
        """A floor above may not lie over a room that is open to the sky: it is drawn around it."""
        shell, walls = [[0, 0], [8000, 0], [8000, 6000], [0, 6000]], [[0, 0, 8000, 200], [0, 5800, 8000, 6000], [0, 0, 200, 6000], [3900, 0, 4100, 6000]]
        ground = dict(name='G', outline=shell, walls=walls, rooms=[dict(name='Hall', rects=[[200, 200, 3900, 5800]]), dict(name='Yard', rects=[[4100, 200, 8000, 5800]], balcony='rails', ceiling='sky')])
        upper = lambda right: dict(name='F', outline=[[0, 0], [right, 0], [right, 6000], [0, 6000]], walls=[[0, 0, right, 200], [0, 5800, right, 6000], [0, 0, 200, 6000], [right - 200, 0, right, 6000]],
                                   rooms=[dict(name='Loft', rects=[[200, 200, right - 200, 5800]])])
        house = lambda right: model.parse(dict(name='T', ceiling=2700, start=dict(at=[1000, 1000]), floors=[copy.deepcopy(ground), upper(right)]), START)
        with self.assertRaises(model.PlanError) as e:
            house(8000)
        self.assertIn('room "Yard" on the floor below is open to the sky, but this floor lies over it', str(e.exception))
        m = house(4100)                                                    # the floor above stops at the wall of the yard
        self.assertEqual([(r.type, [[round(v) for v in q] for q in r.path]) for r in m.floors[0].railings], [('rails', [[7940, 200], [7940, 5800]])])

    def test_what_is_wrong_is_said(self):
        self.assertIn('balcony must be one of glass, bars, rails, timber, parapet, parapet_glass, or none', self.bad(rooms=self.rooms(1, balcony='wood')))
        self.assertIn('railing_height goes with balcony, and must be from 300 to 1500', self.bad(rooms=self.rooms(0, railing_height=1000)))
        self.assertIn('railing_height goes with balcony, and must be from 300 to 1500', self.bad(rooms=self.rooms(1, railing_height=2000)))
        for o, said in [(dict(line=[1000, 3000, 4000, 3000], path=[[0, 0], [1, 1]]), 'give either line'), (dict(), 'give either line'), (dict(line=[1000, 3000, 4000]), 'railing 1'),
                        (dict(path=[[1000, 3000]]), 'a path needs two or more'), (dict(path=[[1000, 3000], [1000, 3000]]), 'in the same place'),
                        (dict(line=[1000, 3000, 4000, 3000], type='rope'), 'type must be one of'), (dict(line=[1000, 3000, 4000, 3000], height=2000), 'height must be from 300 to 1500'),
                        (dict(line=[1000, 3000, 14000, 3000]), 'part of it lies outside the outline'), (dict(line=[1000, 3000, 4000, 3000], colour='red'), 'colour')]:
            self.assertIn(said, self.bad(railings=[o]), o)

    def test_sheet_and_schedule(self):
        lines = schedule.rows(self.load())
        self.assertEqual([(r['room'], r['finish'], r['outdoor']) for r in lines],
                         [('Living', '—', False), ('Front', 'Tile · glass railing', True), ('Middle', 'Tile · railing of upright bars', True), ('Loggia', 'Tile · low wall with glass', True), ('Nook', 'Tile · railing of level rails', True)])
        indoors, outdoors = schedule.parts(lines)
        self.assertEqual((indoors[0], outdoors[0]), ('Indoor rooms', 'Balconies and terraces'))
        self.assertAlmostEqual(indoors[1], lines[0]['area'])
        self.assertAlmostEqual(indoors[1] + outdoors[1], sum(r['area'] for r in lines))
        self.assertEqual(schedule.parts(lines[:1]), [])                   # nothing outdoors: the schedule is as it was
        self.assertEqual(len(schedule.split(list(range(12)), schedule.LAST - 1)), 2)      # the two areas take a row of the last sheet

    def test_drawing_has_a_layer_for_them(self):
        m = self.load()
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(m, Path(folder), 'plan')
            doc = ezdxf.readfile(Path(folder) / 'plan.dxf')
            on = [e for e in doc.modelspace() if e.dxf.layer == 'A-RAILING']
            self.assertGreaterEqual(len(on), 6)                           # each railing is an outline as wide as it is
            schedule.write(m, Path(folder), 'rooms')
            text = list(csv.reader((Path(folder) / 'rooms.csv').read_text(encoding='utf-8').splitlines()))
        names = [r[1] for r in text]
        self.assertLess(names.index('Indoor rooms'), names.index('Balconies and terraces'))
        self.assertLess(names.index('Balconies and terraces'), names.index('Rooms total'))
        self.assertIn('open sky', [c for r in text for c in r])

    def test_plans_without_them_keep_their_light(self):
        """The part of scene.js that draws railings is left out of the key of a plan that has none."""
        text = SCENE.read_text(encoding='utf-8')
        self.assertEqual(text.count('/*rail*/'), 1)
        self.assertEqual(text.count('/*endRail*/\n'), 1)
        self.assertNotIn('railings', re.sub(r'/\*rail\*/.*?/\*endRail\*/\n', '', text, flags=re.S))
        self.assertIn('railings', bake.GEOMETRY)
        plain = model.load(START)
        self.assertNotIn('railings', web.data(plain.floors[0], plain.floors))
        self.assertTrue(all(not r.outdoor for r in plain.floors[0].rooms))

    def test_timber_railings_change_no_other_light(self):
        """Without the marked parts for timber, scene.js is what it was, so a balcony with glass or bars keeps its light."""
        text = SCENE.read_text(encoding='utf-8'); rest = re.sub(r'/\*timber\*/.*?/\*endTimber\*/', '', text, flags=re.S)
        self.assertEqual(text.count('/*timber*/'), 3); self.assertNotIn("'timber'", rest); self.assertNotIn("'rail'", rest)

    def in_editor(self, raw, tool='railings'):
        with tempfile.TemporaryDirectory() as folder:
            plan = Path(folder) / 'plan.yaml'; plan.write_text(yaml.safe_dump(raw, sort_keys=False), encoding='utf-8')
            m = model.load(plan); editor.write(m, Path(folder) / 'editor.html')
            return m, json.loads(subprocess.check_output(['node', ROOT / 'tests/editor.cjs', Path(folder) / 'editor.html', tool], text=True, encoding='utf-8', timeout=45))

    def test_balconies_side_by_side(self):
        """Two balconies of one kind share a railing, and each is asked by itself whether it has one."""
        raw = copy.deepcopy(PLAN)
        raw['walls'] = [w for w in raw['walls'] if w != [2950, 6000, 3050, 9000]]
        raw['rooms'][1] = dict(name='Front', rects=[[0, 6000, 3000, 9000]], balcony='bars', railing_height=1000)       # as Middle beside it
        raw['rooms'][2]['rects'] = [[3000, 6000, 6000, 9000]]
        raw['rooms'][4]['balcony'] = 'bars'; raw['rooms'][4]['railing_height'] = 1000                                  # and as the nook, which has walls all around
        m = model.parse(raw, START)
        self.assertEqual([[[round(v) for v in p] for p in r.path] for r in m.railings if r.type == 'bars'], [[[6000, 8940], [4650, 8940]], [[4350, 8940], [60, 8940], [60, 6000]]])
        self.assertEqual([w for w in m.warnings if 'railing' in w], ['room "Nook": none of its sides is open at the edge of the building, so it has no railing. Draw one under railings, or write balcony: none'])

    def test_example(self):
        """The flat of the README: glass around the corner of its balcony, a low wall with glass around its terrace, and bars drawn between them."""
        m = model.load(ROOT / 'examples/balconies.yaml')
        self.assertEqual(m.warnings, [])
        self.assertEqual([(r.type, r.height, [[round(v) for v in p] for p in r.path]) for r in m.railings],
                         [('glass', 1100, [[4000, 7940], [60, 7940], [60, 5500]]), ('parapet_glass', 1200, [[10940, 5500], [10940, 7940], [4120, 7940]]), ('bars', 1100, [[4060, 5500], [4060, 7940]])])
        self.assertEqual([(r.name, r.outdoor, r.sky, r.tile) for r in m.rooms], [('Living room', False, False, False), ('Bedroom', False, False, False), ('Balcony', True, False, True), ('Terrace', True, True, True)])
        self.assertEqual(len(web.data(m)['railings']), 3)

    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_editor_places_them_as_the_build_does(self):
        """The plan, the 3D view and a tour made in the editor find the railings themselves: they are the build's, to a tenth of a millimetre."""
        m, got = self.in_editor(PLAN)
        self.assertEqual(len(got['own']), 6)
        for own, build in zip(got['own'], got['build'], strict=True):
            self.assertEqual((own['type'], own['height'], len(own['path'])), (build['type'], build['height'], len(build['path'])))
            self.assertLess(max(abs(a - b) for p, q in zip(own['path'], build['path']) for a, b in zip(p, q)), .11, own)
        self.assertEqual(got['names'], ['Front · Glass', 'Middle · Upright bars · Open to the sky', 'Loggia · Low wall with glass', 'Nook · Level rails',
                                        'Railing 1 · Level rails · 3000 mm', 'Railing 2 · Low wall · 3500 mm'])
        self.assertEqual(got['lost'], ['Nook'])                           # the one with walls all around
        self.assertEqual(got['tour'], 6)                                  # a tour made in the editor has them too
        self.assertEqual(got['tiles'], [False, True, True, True, True])    # and its balconies have tiles
        self.assertEqual(got['notes'][2], 'open to the sky')
        self.assertEqual(got['blocked'], 9)                               # one box to walk around for each straight piece


if __name__ == '__main__':
    unittest.main()

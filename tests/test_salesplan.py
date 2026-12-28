"""The sales plan: each floor in colour and furnished, with room names, sizes and areas, a key plan, north and a scale bar."""
from pathlib import Path
import copy
import math
import tempfile
import unittest

from matplotlib.colors import to_hex
from PIL import Image
from shapely.geometry import Point, box
from shapely.prepared import prep
from drafttour import model, salesplan, schedule

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'
# A flat with a living room, a tiled bathroom and a balcony along the bottom.
PLAN = dict(
    name='Corner flat', ceiling=2700, accent='#aa3355', outline=[[0, 0], [9000, 0], [9000, 7000], [0, 7000]],
    walls=[[0, 0, 9000, 150], [0, 0, 150, 5000], [8850, 0, 9000, 5000], [0, 4850, 9000, 5000], [6000, 150, 6100, 4850]],
    doors=[dict(at=[1000, 0, 1900, 150], hinge='left', swing='down', outside=True), dict(at=[6000, 2000, 6100, 2800], hinge='top', swing='right'),
           dict(at=[2000, 4850, 2900, 5000], hinge='left', swing='up')],
    windows=[dict(at=[3500, 4850, 5500, 5000])],
    items=[dict(type='sofa', at=[1900, 2050, 4100, 2950]), dict(type='rug', at=[1500, 1500, 4500, 3500]), dict(type='wc', at=[8150, 400, 8850, 790], face='left'),
           dict(type='plant', at=[500, 6400], added=True)],           # not on the client's plan: off the CAD drawing, on the sales plan
    rooms=[dict(name='Living room', rects=[[150, 150, 6000, 4850]], size=[5850, 4700], pin=[3000, 2500]),
           dict(name='Bathroom', rects=[[6100, 150, 8850, 4850]], floor='tile'),
           dict(name='Balcony', rects=[[60, 5000, 8940, 6940]], balcony='glass')])
KEY = dict(floor=[[0, 0], [30, 0], [30, 20], [0, 20]], unit=[[10, 10], [20, 10], [20, 20], [10, 20]], parts=[[[0, 0], [10, 0], [10, 10], [0, 10]]])


class SalesPlan(unittest.TestCase):
    def load(self, **changes):
        return model.parse(copy.deepcopy(dict(PLAN, **changes)), START)

    def sheet(self, m, floor=0, rows=None):
        scale, middle = salesplan.fit(m.floors)
        lines = schedule.rows(m)
        fig = salesplan.sheet(m, m.floors[floor], rows or [r for r in lines if len(m.floors) == 1 or r['floor'] == m.floors[floor].title], scale, middle)
        return fig, [t.get_text() for ax in fig.axes for t in ax.texts]

    def test_a_sheet_for_each_floor(self):
        m = model.load(ROOT / 'tests/projects/reef-house/plan.yaml')
        with tempfile.TemporaryDirectory() as tmp:
            made = salesplan.write(m, Path(tmp), 'house')
            self.assertEqual(made, ['house-sales-plan-ground-floor', 'house-sales-plan-first-floor'])
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), sorted(f'{name}{ext}' for name in made for ext in ('.pdf', '.png')))
            with Image.open(Path(tmp) / 'house-sales-plan-first-floor.png') as im:
                self.assertEqual(im.size, (3307, 2338))     # A3 at 200 dots to the inch
                self.assertGreater(len(im.convert('RGB').getcolors(1 << 24)), 200)      # in colour, not a line drawing
            self.assertTrue((Path(tmp) / 'house-sales-plan-ground-floor.pdf').read_bytes().startswith(b'%PDF'))
        ground, first = (self.sheet(m, n)[1] for n in (0, 1))
        self.assertIn('Ground floor', ground)
        self.assertIn('GROSS AREA OF THIS FLOOR', ground)
        self.assertTrue({'KITCHEN AND DINING', 'Kitchen and dining', 'STUDY'} <= set(ground) and 'MAIN BEDROOM' not in ground)
        self.assertTrue({'MAIN BEDROOM', 'Main bedroom', 'First floor'} <= set(first) and 'STUDY' not in first)
        self.assertEqual(len(salesplan.names(self.load(), 'flat')), 1)
        self.assertEqual(salesplan.names(self.load(), 'flat'), ['flat-sales-plan'])

    def test_one_scale_for_all_floors(self):
        m = model.load(ROOT / 'tests/projects/reef-house/plan.yaml')
        scale, middle = salesplan.fit(m.floors)
        self.assertIn(scale, salesplan.SCALES)
        views = [self.sheet(m, n)[0].axes[1] for n in (0, 1)]
        self.assertEqual(views[0].get_xlim(), views[1].get_xlim())      # so that one floor lies over the other
        for f, view in zip(m.floors, views):
            a, b, c, e = f.shell.bounds
            self.assertTrue(view.get_xlim()[0] < a and c < view.get_xlim()[1] and view.get_ylim()[0] < -e and -b < view.get_ylim()[1])
            box_ = view.get_position()
            self.assertAlmostEqual((view.get_xlim()[1] - view.get_xlim()[0]) / (box_.width * 420), scale, places=6)      # to scale on the sheet, across
            self.assertAlmostEqual((view.get_ylim()[1] - view.get_ylim()[0]) / (box_.height * 297), scale, places=6)     # and down
        big = self.load(outline=[[0, 0], [90000, 0], [90000, 7000], [0, 7000]])
        self.assertGreater(salesplan.fit(big.floors)[0], scale)

    def test_words_of_each_room(self):
        m = self.load()
        fig, words = self.sheet(m)
        for s in ('LIVING ROOM', '27.5 m² · 296 sq ft', '5.85 × 4.70 m', 'BATHROOM', 'BALCONY', 'Indoor rooms', 'Balconies and terraces', 'Rooms total', '1:40 at A3', 'GROSS AREA', 'Corner flat'):
            self.assertIn(s, words)
        self.assertIn('~2.75 × 4.70 m', words)             # measured off the plan: one mark says it for both
        self.assertIn('63.0 m² · 678 sq ft', words)        # the whole flat, walls and all
        self.assertNotIn('N', words)
        self.assertNotIn('KEY PLAN', words)
        metric = self.sheet(self.load(sales_plan=dict(units='metric')))[1]
        self.assertTrue('27.5 m²' in metric and '63.0 m²' in metric and not [s for s in metric if 'sq ft' in s.lower() or "'" in s])
        imperial = self.sheet(self.load(sales_plan=dict(units='imperial')))[1]
        self.assertTrue('296 sq ft' in imperial and '19\'2" × 15\'5"' in imperial and '678 sq ft' in imperial and not [s for s in imperial if 'm²' in s.lower()])
        self.assertIn('1,500 Sqft', self.sheet(self.load(area='1,500 Sqft'))[1])
        self.assertIn('TOTAL AREA', self.sheet(self.load(area='1,500 Sqft'))[1])

    def test_words_keep_clear_of_the_furniture(self):
        m = self.load()
        fig, _ = self.sheet(m)
        view = fig.axes[1]
        name = next(t for t in view.texts if t.get_text() == 'LIVING ROOM')
        x, y = name.get_position()
        sofa = next(i for i in m.items if i.type == 'sofa')
        self.assertFalse(sofa.area.buffer(50).contains(Point(x, -y)))      # the pin is in the middle of the sofa
        self.assertTrue(m.rooms[0].U.contains(Point(x, -y)))
        room = prep(box(0, 0, 4000, 3000))
        self.assertEqual(salesplan.spot(m.rooms[0], 1000, 400, prep(m.rooms[0].U), prep(box(-10, -10, -5, -5))), m.rooms[0].pin)
        self.assertIsNone(salesplan.spot(m.rooms[0], 1000, 400, room, prep(box(0, 0, 9000, 9000))))
        self.assertIsNone(salesplan.spot(m.rooms[0], 9000, 400, prep(m.rooms[0].U), prep(box(-10, -10, -5, -5))))

    def test_floors(self):
        m = self.load()
        kinds = [(kind, color) for _, kind, color in salesplan.floors_of(m)]
        self.assertEqual([k for k, _ in kinds], ['wood', 'tile', 'deck'])
        self.assertEqual(len({c for _, c in kinds}), 3)
        stone = self.load(finishes=dict(floor=dict(kind='marble', color='#806040', scale=1, rotation=0)))
        self.assertEqual([(k, c) for _, k, c in salesplan.floors_of(stone)][:2], [('tile', salesplan.tint('#806040', .5))] * 2)
        self.assertEqual(salesplan.floors_of(stone)[2][1], 'deck')
        for r in stone.rooms: r.finish = dict(kind='wood', color='#a06030', scale=1, rotation=0)        # each room's own floor, also on a balcony
        self.assertEqual([(k, c) for _, k, c in salesplan.floors_of(stone)], [('wood', salesplan.tint('#a06030', .5))] * 3)
        self.assertEqual(salesplan.tint('#000000', .5), '#808080')
        self.assertEqual(salesplan.tint('#102030', 0), '#102030')
        boards = salesplan.planks(box(0, 0, 3000, 1000), 0, 0)
        self.assertTrue(all(0 <= x <= 3000 and -1000 <= y <= 0 for seg in boards for x, y in seg))
        self.assertGreater(len(boards), 8)
        self.assertEqual(len(salesplan.squares(box(0, 0, 900, 600), 0, 0, 300)), 4 + 3)

    def test_shapes_of_furniture(self):
        half, closed = salesplan.trace(('p', [(0, 0, 1), (2, 0, 0)], False))      # a half circle from one point to the other
        self.assertFalse(closed)
        self.assertEqual(half[0], (0, 0))
        self.assertTrue(all(abs(math.hypot(x - 1, y) - 1) < 1e-9 for x, y in half))
        self.assertTrue(all(y <= 1e-9 for x, y in half))   # to the right of the way it goes
        ring, closed = salesplan.trace(('c', 5, 5, 2))
        self.assertTrue(closed and all(abs(math.hypot(x - 5, y - 5) - 2) < 1e-9 for x, y in ring))
        fig, _ = self.sheet(self.load())
        fills = {to_hex(p.get_facecolor()) for p in fig.axes[1].patches}
        self.assertTrue({salesplan.SOFT, salesplan.WHITE, salesplan.GREEN, salesplan.RUG, salesplan.WALL, salesplan.GLASS} <= fills)

    def test_north_and_the_key_plan(self):
        m = self.load(north=90, sales_plan=dict(subtitle='Type A · Level 3', key_plan=KEY))
        self.assertEqual((m.north, m.sales.subtitle, m.sales.units, m.sales.key.unit), (90, 'Type A · Level 3', 'both', KEY['unit']))
        fig, words = self.sheet(m)
        self.assertTrue({'N', 'KEY PLAN', 'Type A · Level 3'} <= set(words))
        n = next(t for t in fig.axes[0].texts if t.get_text() == 'N')
        ring = next(p for p in fig.axes[0].patches if type(p).__name__ == 'Circle')
        self.assertGreater(n.get_position()[0], ring.center[0] + ring.radius)      # north lies to the right of the plan
        self.assertAlmostEqual(n.get_position()[1], ring.center[1])
        marked = [p for p in fig.axes[0].patches if to_hex(p.get_facecolor()) == '#aa3355' and type(p).__name__ == 'Polygon']
        self.assertEqual(len(marked), 1)                   # this home, in the plan's own colour
        xs, ys = zip(*marked[0].get_xy())
        whole = next(p for p in fig.axes[0].patches if type(p).__name__ == 'Polygon' and to_hex(p.get_facecolor()) == '#efede8')
        wx, wy = zip(*whole.get_xy())
        self.assertAlmostEqual((max(xs) - min(xs)) / (max(wx) - min(wx)), 1 / 3)
        self.assertAlmostEqual(min(ys), min(wy))           # at the bottom of the floor, as it is drawn: d grows downwards
        self.assertTrue(salesplan.SIDE[0] <= min(wx) and max(wx) <= salesplan.SIDE[1])
        self.assertIsNone(self.load().north)
        self.assertIsNone(self.load().sales.key)

    def test_a_long_list_of_rooms(self):
        m = self.load(sales_plan=dict(key_plan=KEY))
        rows = schedule.rows(m) * 30
        fig, words = self.sheet(m, rows=rows)
        more = [s for s in words if s.endswith('more, in the room schedule')]
        self.assertEqual(len(more), 1)
        shown = words.count('Living room')
        self.assertEqual(int(more[0].split()[1]), 90 - sum(words.count(n) for n in ('Living room', 'Bathroom', 'Balcony')))
        self.assertTrue(0 < shown < 30)
        table = [t for t in fig.axes[0].texts if t.get_text() in ('Living room', 'Rooms total', more[0])]
        key = next(t for t in fig.axes[0].texts if t.get_text() == 'KEY PLAN')
        self.assertTrue(all(t.get_position()[1] > key.get_position()[1] + 3 for t in table))      # the list stops above the key plan

    def test_settings_are_checked(self):
        for changes, message in (
                (dict(north=360), 'north: write how many degrees'), (dict(north='up'), 'north: write how many degrees'), (dict(north=-10), 'north: write how many degrees'),
                (dict(sales_plan=dict(units='feet')), 'sales_plan: units must be one of both, metric, imperial'),
                (dict(sales_plan=dict(subtitle=4)), 'sales_plan: subtitle must be text'),
                (dict(sales_plan=dict(title='x')), 'sales_plan'),
                (dict(sales_plan=dict(key_plan=dict(floor=KEY['floor']))), 'key_plan'),
                (dict(sales_plan=dict(key_plan=dict(KEY, unit=[[0, 0], [1, 1]]))), 'sales_plan.key_plan: floor, unit and each of parts are outlines'),
                (dict(sales_plan=dict(key_plan=dict(KEY, parts=[[[0, 0], [1, 'a'], [2, 2]]]))), 'sales_plan.key_plan: floor, unit and each of parts are outlines'),
                (dict(sales_plan=dict(key_plan=dict(KEY, colour='red'))), 'key_plan')):
            with self.subTest(changes=changes), self.assertRaisesRegex(model.PlanError, message):
                self.load(**changes)
        self.assertEqual(self.load(north=0).north, 0)

    def test_example(self):
        m = model.load(ROOT / 'examples/balconies.yaml')
        self.assertEqual(m.warnings, [])
        fig, words = self.sheet(m)
        self.assertTrue({'N', 'KEY PLAN', 'TERRACE', 'Balconies and terraces'} <= set(words))


if __name__ == '__main__':
    unittest.main()

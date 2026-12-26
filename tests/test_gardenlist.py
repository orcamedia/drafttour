"""The garden schedule: what a garden needs, counted and measured, with the marks of the site plan."""
import copy
import csv
import json
import tempfile
import unittest
from pathlib import Path

import ezdxf
import yaml

import outside_shapes
from drafttour import gardenlist, model, siteplan, web

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / 'examples/garden-house.yaml'


class GardenList(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = yaml.safe_load(SAMPLE.read_text(encoding='utf-8')); cls.m = model.load(SAMPLE)

    def garden(self, **more):
        raw = copy.deepcopy(self.raw); raw['outside'].update(more)
        for k in [k for k, v in more.items() if v is None]: del raw['outside'][k]
        return model.parse(raw, SAMPLE)

    def test_plants_are_counted(self):
        """The same name, kind and height is one thing to order, however the name is written. The botanical name has a column of its own."""
        m = self.garden(plants=[dict(type='palm', at=[18000, 13000], name='Areca palm (Dypsis lutescens)'), dict(type='shrub', at=[17000, 15000]), dict(type='palm', at=[18000, 15000], name=' areca Palm (dypsis lutescens)'),
                                dict(type='palm', at=[18000, 17000], name='Areca palm (Dypsis lutescens)', height=3000), dict(type='tree', at=[-2000, 15000], name='Neem')])
        rows = gardenlist.rows(m)['plants']
        self.assertEqual([(q['mark'], q['name'], q['botanical'], q['kind'], q['height'], q['count']) for q in rows],
                         [('P1', 'Areca palm', 'Dypsis lutescens', 'Palm', 6000, 2), ('P2', 'Shrub', '', 'Shrub', 1000, 1), ('P3', 'Areca palm', 'Dypsis lutescens', 'Palm', 3000, 1), ('P4', 'Neem', '', 'Tree', 5500, 1)])
        self.assertEqual({i: mark for (what, i), mark in gardenlist.marks(m).items() if what == 'plants'}, {0: 'P1', 2: 'P1', 1: 'P2', 3: 'P3', 4: 'P4'})
        for wrong in ('', 7, 'x' * 61, 'two\nlines'):
            with self.subTest(name=wrong), self.assertRaisesRegex(model.PlanError, 'plant 1: name must be'): self.garden(plants=[dict(type='palm', at=[18000, 13000], name=wrong)])

    def test_names_leave_the_tour_alone(self):
        """So realistic light that was made before a plant got its name still fits."""
        plain = self.garden(plants=[{k: v for k, v in q.items() if k != 'name'} for q in self.raw['outside']['plants']])
        self.assertEqual(json.dumps(web.whole(plain), default=str), json.dumps(web.whole(self.m), default=str))

    def test_everything_adds_up(self):
        """The ground, the water, its edge and the building are the whole plot."""
        rows = gardenlist.rows(self.m); figures = dict(siteplan.figures(self.m))
        whole = sum(q['area'] for q in rows['ground']) + sum(q['area'] + q['edge'] for q in rows['pools']) + figures['Building on the ground']
        self.assertAlmostEqual(whole, figures['Plot'], delta=.1)
        self.assertEqual([(q['mark'], q['name'], q['count']) for q in rows['lights']], [('L1', 'Spotlight', 5), ('L2', 'Path light', 9)])
        fence, *gates = rows['fence']
        self.assertAlmostEqual(fence['length'], 4 * 26000 - 6600, delta=2); self.assertEqual([(q['width'], q['count']) for q in gates], [(1600, 1), (5000, 1)])

    def test_walls_and_steps(self):
        """The walls that hold raised ground by their height, without the building, the steps and the higher ground beside them."""
        rows = gardenlist.rows(model.parse(copy.deepcopy(outside_shapes.LEVELS), SAMPLE))['stone']
        self.assertEqual([(q['name'], q['height'], q['count']) for q in rows], [('Retaining wall', 600, None), ('Retaining wall', 450, None), ('Retaining wall', 150, None), ('4 steps up', 600, 1), ('3 steps up', 450, 1), ('Low wall', 1050, 1), ('Low wall', 1200, 1), ('Low wall', 500, 1)])
        self.assertAlmostEqual(rows[0]['length'], 10000 + 2 * 3500 + 1000 - 2000, delta=20)      # its long side but for the steps, both ends, and what stands out beside the building

    def test_water(self):
        """A floor that falls from 1 to 2 m, with the water 100 mm under the edge."""
        q, = gardenlist.rows(self.garden(pools=[dict(at=[8000, 12000, 16000, 16000], depth=2000, shallow=1000)]))['pools']
        self.assertAlmostEqual(q['area'], 32, delta=.01); self.assertAlmostEqual(q['volume'], 32 * 1.4, delta=.05); self.assertFalse(q['lit'])

    def test_sheets(self):
        """Long lists go on over several sheets, without losing a row or leaving a head alone."""
        for n in range(1, 60):
            lists = dict(plants=list(range(n)), lights=list(range(3)), ground=list(range(6))); pages = gardenlist.sheets(lists)
            with self.subTest(plants=n):
                for key, all_ in lists.items(): self.assertEqual([q for page in pages for k, _, some in page if k == key for q in some], all_)
                for page in pages:
                    self.assertTrue(page and all(some for *_, some in page))
                    self.assertLessEqual(sum(gardenlist.HEAD + gardenlist.STEP * len(some) for *_, some in page), gardenlist.TOP - gardenlist.LOW)

    def test_the_files(self):
        plants = [dict(type='shrub', at=[-4000 + 400 * i, 17800], height=500 + 10 * i, name='=1+1' if not i else f'Shrub {i}') for i in range(30)]
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder); m = self.garden(plants=plants)
            self.assertGreater(gardenlist.write(m, out, 'g').stat().st_size, 2000)
            self.assertTrue((out / 'g-2.png').exists())
            with (out / 'g.csv').open(encoding='utf-8-sig', newline='') as f: rows = list(csv.DictReader(f))
            self.assertEqual(sum(int(q['number']) for q in rows if q['list'] == 'plants'), 30); self.assertEqual(rows[0]['name'], "'=1+1")
            self.assertEqual({q['list'] for q in rows}, {'plants', 'lights', 'ground', 'stone', 'fence', 'pools'})
            siteplan.write(self.m, out, 's'); words = [e.dxf.text for e in ezdxf.readfile(out / 's.dxf').modelspace().query('TEXT')]
            for mark, _, each in gardenlist.groups(self.m): self.assertEqual(words.count(mark), len(each), mark)

    def test_nothing_to_order(self):
        """A roof on a lawn has no schedule, and a plan without an outside neither. A pool on a terrace is listed with its floor."""
        with tempfile.TemporaryDirectory() as folder:
            bare = self.garden(**dict.fromkeys(k for k in ('areas', 'steps', 'low_walls', 'pools', 'plants', 'lights', 'fence') if k in self.raw['outside']))
            self.assertIsNone(gardenlist.write(bare, Path(folder), 'g')); self.assertFalse(list(Path(folder).iterdir()))
        rows = gardenlist.rows(model.parse(copy.deepcopy(outside_shapes.TERRACE), SAMPLE))
        self.assertTrue(any(q['name'].startswith('Pool on ') for q in rows['pools']), rows['pools'])


if __name__ == '__main__':
    unittest.main()

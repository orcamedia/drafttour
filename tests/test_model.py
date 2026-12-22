from pathlib import Path
import tempfile
import unittest
import ezdxf
import yaml
from drafttour import cad, model, web


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'
        self.raw = yaml.safe_load(self.path.read_text(encoding='utf-8'))

    def load(self):
        return model.parse(self.raw, self.path)

    def test_lighting_limits(self):
        for value in [[], {'unknown': 1}, {'direct': -1}, {'sky': 2.1}, {'lamps': True},
                      {'softness': 1.1}, {'warmth': 'warm'}, {'exposure': 0}]:
            self.raw['lighting'] = value
            with self.subTest(value=value), self.assertRaisesRegex(model.PlanError, 'lighting'):
                self.load()

    def test_bounds(self):
        for p in ([3000, 8000], [-1, 200], [8000, 0], [True, 30], [float('nan'), 0]):
            self.raw['rooms'][0]['stand'] = p
            with self.assertRaisesRegex(model.PlanError, 'stand'):
                self.load()

    def test_empty(self):
        self.raw.update(rooms=[], tour=[])
        with self.assertRaisesRegex(model.PlanError, 'rooms'):
            self.load()

    def test_span(self):
        self.raw.update(dimensions=[dict(across=[0], line=20, mm=50)])
        with self.assertRaisesRegex(model.PlanError, 'dimension 1'):
            self.load()

    def test_dimension_starts_at_the_nearer_side(self):
        x0, d0, x1, d1 = self.load().shell.bounds
        self.raw['dimensions'] = [dict(across=[x0, x1], line=line, mm=x1 - x0) for line in (-900, d1 + 900)] + [dict(down=[d0, d1], line=line, mm=d1 - d0) for line in (-900, x1 + 900)]
        self.assertEqual([d.ext[0] for d in self.load().dims], [d0, d1, x0, x1])

    def test_laptop_on_a_desk(self):
        desk = dict(type='desk', at=[3500, 4900, 4750, 5530])
        for value, kept in (('laptop', 'laptop'), ('monitor', None)):
            self.raw['items'] = [dict(desk, computer=value)]
            self.assertEqual(web.data(self.load(), self.load().floors)['items'][0].get('computer'), kept)
        for item in (dict(desk, computer='tablet'), dict(desk, computer=['laptop']), dict(desk, type='table', computer='laptop'), dict(desk, model='wooden_table', computer='laptop')):
            self.raw['items'] = [item]
            with self.subTest(item=item), self.assertRaisesRegex(model.PlanError, 'computer must be'):
                self.load()

    def test_suffix_on_the_sheet(self):
        self.raw['dimensions'] = [dict(across=[0, 8000], line=-900, mm=8000, suffix='*')]
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(self.load(), Path(folder), 'sheet')
            doc = ezdxf.readfile(Path(folder) / 'sheet.dxf')
        dims = list(doc.modelspace().query('DIMENSION'))
        self.assertTrue(dims[0].dxf.text.startswith('<>*'))
        self.assertIn('8000*', [t.dxf.text for t in dims[0].virtual_entities() if t.dxftype() == 'TEXT'] + [t.text for t in dims[0].virtual_entities() if t.dxftype() == 'MTEXT'])

    def test_notes_on_the_sheet(self):
        """A note is written on the sheet. With "to" it has an arrow: a line from the text and a filled head at the point."""
        self.raw['labels'] = [dict(text='Timber floor', at=[2500, 2000]), dict(text='Sliding door', at=[6400, 2500], to=[4900, 3600], height=300),
                              dict(text='Covers its own point', at=[3000, 4000], to=[3100, 4050]), dict(text='North boundary', at=[4000, -2500], to=[9500, -1000])]
        plan = self.load()
        self.assertEqual([[t.text, t.at, t.to, t.height] for t in plan.labels][:2], [['Timber floor', [2500, 2000], None, 220], ['Sliding door', [6400, 2500], [4900, 3600], 300]])
        self.assertEqual([plan.extent[1], plan.extent[2]], [-2500, 9500])              # a note outside the building is on the sheet too
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(plan, Path(folder), 'sheet', 75)
            space = ezdxf.readfile(Path(folder) / 'sheet.dxf').modelspace()
            written = {e.dxf.text: e.dxf.height for e in space.query('TEXT[layer=="A-TEXT"]')}
            self.assertEqual([written[t] for t in ('Timber floor', 'Sliding door', 'North boundary')], [220, 300, 220])
            lines = [(e.dxf.start, e.dxf.end) for e in space.query('LINE[layer=="A-TEXT"]')]
            heads = [[tuple(round(v) for v in p[:2]) for p in h.paths[0].vertices] for h in space.query('HATCH[layer=="A-TEXT"]')]
            self.assertEqual([len(lines), len(heads)], [2, 2])                         # no arrow for the note that covers its own point
            self.assertEqual([h[0] for h in heads], [(4900, plan.depth - 3600), (9500, plan.depth + 1000)])   # each head ends at the point
            start, end = lines[0]
            self.assertTrue(4900 < end.x < start.x < 6400 and plan.depth - 3600 < end.y < start.y < plan.depth - 2500)   # from the text toward the point
        for bad, said in (([1, 2, 3], r'label 1\.to: expected 2 numbers'), ('there', r'label 1\.to: expected 2 numbers')):
            self.raw['labels'] = [dict(text='Note', at=[2500, 2000], to=bad)]
            with self.subTest(to=bad), self.assertRaisesRegex(model.PlanError, said):
                self.load()
        self.raw['labels'] = [dict(text='Note', at=[2500])]
        with self.assertRaisesRegex(model.PlanError, r'label 1\.at: expected 2 numbers'):
            self.load()

    def test_doors_open(self):
        self.assertNotIn('doorsOpen', web.data(self.load(), self.load().floors))
        self.raw['doors_open'] = True
        self.assertTrue(web.data(self.load(), self.load().floors)['doorsOpen'])
        self.raw['doors_open'] = 'yes please'
        with self.assertRaisesRegex(model.PlanError, 'doors_open'):
            self.load()

    def test_blocked_start(self):
        self.raw['start']['at'] = [50, 50]
        m = self.load()
        x, y = m.start['at']
        cells = [i % 2 for i, n in enumerate(m.runs) for _ in range(n)]
        self.assertTrue(cells[int(y // model.CELL) * m.nx + int(x // model.CELL)])
        self.assertIn('start.at', str(m.warnings))

    def test_closed_room(self):
        self.raw['doors'] = []
        self.assertIn('cannot be reached', str(self.load().warnings))

    def test_stand_in_bed(self):
        self.raw['rooms'][2]['stand'] = [6700, 3500]
        x, y = self.load().rooms[2].stand
        self.assertFalse(5700 <= x <= 7700 and 3000 <= y <= 4500)
        self.assertTrue(5000 < x < 7850 and 2500 < y < 5850)

    def test_partition(self):
        for gaps in ([[3200]], [[3200, 4100], [3900, 4700]], [[3200, 6000]]):
            self.raw['partitions'][0]['gaps'] = gaps
            with self.assertRaisesRegex(model.PlanError, 'partition'):
                self.load()

    def test_opening_out_of_place(self):
        self.assertEqual(self.load().warnings, [])
        self.raw['windows'].append(dict(at=[3000, -900, 4200, -700]))
        self.raw['windows'].append(dict(at=[1000, 1500, 2200, 1650]))
        found = str(self.load().warnings)
        self.assertIn('lies outside the building', found)
        self.assertIn('is not in a wall', found)

    def test_seats(self):
        self.raw['items'].append(dict(type='bar', at=[1000, 2000, 2200, 2500], seats=0))
        self.load()
        self.raw['items'][-1]['type'] = 'bench'
        with self.assertRaisesRegex(model.PlanError, 'seats'):
            self.load()

    def test_floor_height(self):
        house = yaml.safe_load((self.path.parents[1] / 'reef-house/plan.yaml').read_text(encoding='utf-8'))
        house['floors'][0]['height'] = 3100
        self.assertEqual([f.elevation for f in model.parse(house, self.path).floors], [0, 3100])
        house['floors'][0]['height'] = 'tall'
        with self.assertRaisesRegex(model.PlanError, 'height'):
            model.parse(house, self.path)

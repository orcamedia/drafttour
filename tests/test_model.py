from pathlib import Path
import unittest
import yaml
from plan2tour import model


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'
        self.raw = yaml.safe_load(self.path.read_text())

    def load(self):
        return model.parse(self.raw, self.path)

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

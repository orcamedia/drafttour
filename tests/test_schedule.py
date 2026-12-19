"""Room schedule beside the drawings. Run: .venv/bin/python -m unittest discover tests"""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plan2tour import model, schedule


class Schedule(unittest.TestCase):
    def test_starter_rooms(self):
        m = model.load(ROOT / 'projects/_starter/plan.yaml')
        lines = schedule.rows(m)
        self.assertEqual([r['room'] for r in lines], ['Living room', 'Bathroom', 'Bedroom'])
        bath = lines[1]
        self.assertEqual((bath['across'], bath['down'], bath['across_approx'], bath['down_approx'], bath['finish']),
                         (2850, 2250, False, True, 'Tile'))
        self.assertEqual(lines[0]['finish'], '—')
        self.assertEqual(lines[0]['ceiling'], 2700)
        self.assertAlmostEqual(sum(r['area'] for r in lines), sum(r.area for r in m.rooms))

    def test_house_keeps_floors_and_overall_sizes(self):
        m = model.load(ROOT / 'projects/reef-house/plan.yaml')
        lines = schedule.rows(m)
        self.assertEqual(len(lines), sum(len(f.rooms) for f in m.floors))
        self.assertEqual({r['floor'] for r in lines}, {'Ground floor', 'First floor'})
        living = next(r for r in lines if r['room'] == 'Living room')
        self.assertTrue(living['across_approx'] and living['down_approx'])
        self.assertEqual((living['across'], living['down']), tuple(next(r.box for r in m.floors[0].rooms if r.name == 'Living room')))
        self.assertEqual(next(r['finish'] for r in lines if r['room'] == 'Guest toilet'), 'Tile')

    def test_files_hold_the_same_rooms(self):
        m = model.load(ROOT / 'projects/_starter/plan.yaml')
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            schedule.write(m, out, 'starter-room-schedule')
            for ext in ('.pdf', '.png', '.csv'):
                self.assertGreater((out / f'starter-room-schedule{ext}').stat().st_size, 100)
            with (out / 'starter-room-schedule.csv').open(encoding='utf-8') as f:
                table = list(csv.DictReader(f))
        self.assertEqual([r['room'] for r in table[:3]], ['Living room', 'Bathroom', 'Bedroom'])
        self.assertEqual(table[1]['down_approx'], '1')
        self.assertIn('~', table[1]['down_ft'])
        self.assertEqual(table[-2]['room'], 'Rooms total')
        self.assertEqual(table[-1]['room'], 'Outline')

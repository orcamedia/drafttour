"""Room schedule beside the drawings. Run: .venv/bin/python -m unittest discover tests"""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from drafttour import model, schedule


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
        m = model.load(ROOT / 'tests/projects/reef-house/plan.yaml')
        lines = schedule.rows(m)
        self.assertEqual(len(lines), sum(len(f.rooms) for f in m.floors))
        self.assertEqual({r['floor'] for r in lines}, {'Ground floor', 'First floor'})
        living = next(r for r in lines if r['room'] == 'Living room')
        self.assertTrue(living['across_approx'] and living['down_approx'])
        self.assertEqual((living['across'], living['down']), tuple(next(r.box for r in m.floors[0].rooms if r.name == 'Living room')))
        self.assertEqual(next(r['finish'] for r in lines if r['room'] == 'Guest toilet'), 'Tile')

    def test_a_name_is_no_formula(self):
        raw = model.read_yaml((ROOT / 'projects/_starter/plan.yaml').read_text(encoding='utf-8'))
        name = '=HYPERLINK("https://example.org")'
        raw['tour'] = None; del raw['tour']
        raw['rooms'][0]['name'] = name; raw['wall_finishes'] = [dict(room=name, kind='paint', color='#aa8866')]
        m = model.parse(raw, ROOT / 'projects/_starter/plan.yaml')
        with tempfile.TemporaryDirectory() as d:
            schedule.write(m, Path(d), 's'); schedule.walls(m, Path(d), 'w')
            for file in ('s.csv', 'w.csv'):
                cells = [c for row in csv.reader((Path(d) / file).read_text(encoding='utf-8-sig').splitlines()) for c in row]
                self.assertIn("'" + name, cells); self.assertNotIn(name, cells)

    def test_files_hold_the_same_rooms(self):
        m = model.load(ROOT / 'projects/_starter/plan.yaml')
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            schedule.write(m, out, 'starter-room-schedule')
            for ext in ('.pdf', '.png', '.csv'):
                self.assertGreater((out / f'starter-room-schedule{ext}').stat().st_size, 100)
            with (out / 'starter-room-schedule.csv').open(encoding='utf-8-sig') as f:
                table = list(csv.DictReader(f))
        self.assertEqual([r['room'] for r in table[:3]], ['Living room', 'Bathroom', 'Bedroom'])
        self.assertEqual(table[1]['down_approx'], '1')
        self.assertIn('~', table[1]['down_ft'])
        self.assertEqual(table[-2]['room'], 'Rooms total')
        self.assertEqual(table[-1]['room'], 'Outline')

    def test_finish_follows_the_tour(self):
        m = model.load(ROOT / 'projects/_starter/plan.yaml')
        m.floors[0].finishes = dict(floor=dict(kind='wood', color='#c2a37d', scale=1, rotation=0))
        self.assertEqual({r['finish'] for r in schedule.rows(m)}, {'Wood'})
        m.floors[0].rooms[1].finish = dict(kind='marble', color='#eeeae3', scale=1, rotation=0)      # a room's own floor goes first
        self.assertEqual([r['finish'] for r in schedule.rows(m)], ['Wood', 'Marble', 'Wood'])

    def test_totals_have_room(self):
        for n in range(60):
            pages = schedule.split(list(range(n)))
            self.assertEqual(sum(pages, []), list(range(n)))
            self.assertLessEqual(len(pages[-1]), schedule.LAST)
            self.assertTrue(all(0 < len(p) <= schedule.ROWS for p in pages) or n == 0)

    def test_long_names_accents_and_old_sheets(self):
        m = model.load(ROOT / 'projects/_starter/plan.yaml')
        m.name = 'A family residence with a garden and a guest house in Hulhumalé phase two'
        m.date = '20 December 2026'
        m.floors[0].rooms[0].name = 'Café'
        lines = schedule.rows(m)
        fig = schedule.sheet(m, lines, lines, False, 1, 1)
        title = next(t for t in fig.axes[0].texts if t.get_text() == m.name.upper())
        date = next(t for t in fig.axes[0].texts if t.get_text() == m.date)
        box = lambda t: t.get_window_extent(fig.canvas.get_renderer())
        self.assertGreater(title.get_fontsize(), 10)
        self.assertLess(box(title).x1, box(date).x0)
        rooms = m.floors[0].rooms
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            m.floors[0].rooms = rooms * 10
            schedule.write(m, out, 's')
            self.assertEqual(sorted(p.name for p in out.glob('*.png')), ['s-2.png', 's-3.png', 's.png'])
            m.floors[0].rooms = rooms
            schedule.write(m, out, 's')
            self.assertEqual([p.name for p in out.glob('*.png')], ['s.png'])
            raw = (out / 's.csv').read_bytes()
        self.assertTrue(raw.startswith(b'\xef\xbb\xbf'))
        self.assertIn('Café', raw.decode('utf-8-sig'))

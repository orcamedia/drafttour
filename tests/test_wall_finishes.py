"""Finishes on walls: for a room, one wall or a part of one, around doors and windows, in the tour, on the sheet and in their schedule."""
from pathlib import Path
from unittest.mock import patch
import csv
import json
import re
import shutil
import subprocess
import tempfile
import unittest

import ezdxf
import yaml
from drafttour import bake, cad, editor, model, schedule, wall_finishes, web

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'
SCENE = ROOT / 'drafttour/viewer/scene.js'
BED_WALL = [5400, 5850, 7400, 5850]                        # two metres of the wall at the foot of the bedroom


class WallFinishes(unittest.TestCase):
    def setUp(self):
        self.raw = model.read_yaml(START.read_text(encoding='utf-8'))

    def load(self, *finishes):
        return model.parse(dict(self.raw, wall_finishes=list(finishes)), START)

    def bad(self, **finish):
        with self.assertRaises(model.PlanError) as e:
            self.load(dict(dict(room='Bedroom', line=BED_WALL), **finish))
        return str(e.exception)

    def test_part_of_a_wall(self):
        m = self.load(dict(room='Bedroom', line=BED_WALL, kind='slats', color='#A97F52'))
        f, = m.wall_finishes
        self.assertEqual(f.runs, [[7400, 5850, 5400, 5850, 0, 2700]])         # the room is on the right of a run
        self.assertAlmostEqual(f.area, 5.4)
        self.assertEqual(m.warnings, [])
        self.assertEqual(web.data(m, None)['wallFinishes'], [dict(kind='slats', color='#a97f52', rough=.6, deep=6, runs=f.runs)])

    def test_between_two_heights(self):
        low, band = self.load(dict(room='Bedroom', line=BED_WALL, kind='tile', to=1200), dict(room='Bedroom', line=BED_WALL, **{'from': 1200, 'to': 1500})).wall_finishes
        self.assertEqual([r[4:] for f in (low, band) for r in f.runs], [[0, 1200], [1200, 1500]])
        self.assertAlmostEqual(low.area + band.area, 3)

    def test_a_room_goes_around_its_openings(self):
        m = self.load(dict(room='Bedroom', kind='wallpaper', pattern='leaves'))
        f, = m.wall_finishes
        door = next(d.hole for d in m.doors if d.hole[1] < 3400 < d.hole[3] and d.hole[0] < 5000)      # the opening with its frame
        self.assertAlmostEqual(f.area, (2850 + 3350) * 2 * 2700 / 1e6 - (door[3] - door[1]) * 2100 / 1e6 - 1.5 * 1.2, places=2)     # less its door and the glass of its window
        door = [r for r in f.runs if r[0] == r[2] == 5000 and min(r[1], r[3]) < 3800 and max(r[1], r[3]) > 3000]
        self.assertEqual([r[4:] for r in door], [[2100, 2700]])               # over the door only
        window = sorted(r[4:] for r in f.runs if r[0] == r[2] == 7850 and {r[1], r[3]} == {3500, 5000})
        self.assertEqual(window, [[0, 900], [2100, 2700]])                    # under and over the window
        self.assertEqual(web.data(self.load(dict(room='Bedroom', kind='wallpaper', pattern='leaves')), None)['wallFinishes'][0]['finish'],
                         dict(kind='leaves', color='#e4dccb', scale=.9, rotation=0))

    def test_the_later_finish_shows(self):
        paint, wood = self.load(dict(room='Bedroom', color='#c9d3c5'), dict(room='Bedroom', line=BED_WALL, kind='wood', to=2000)).wall_finishes
        on_wall = [r for r in paint.runs if r[1] == r[3] == 5850]
        self.assertAlmostEqual(sum(abs(r[2] - r[0]) * (r[5] - r[4]) for r in on_wall) / 1e6, 2.85 * 2.7 - 2 * 2)
        self.assertEqual(wood.runs, [[7400, 5850, 5400, 5850, 0, 2000]])
        self.assertEqual(self.load(dict(room='Bedroom', line=BED_WALL, kind='wood')).wall_finishes[0].rotation, 90)   # the grain runs up the wall

    def test_glow(self):
        m = self.load(dict(room='Bedroom', line=BED_WALL, glow=True, **{'from': 300, 'to': 2400}))
        got, = web.data(m, None)['wallFinishes']
        self.assertEqual(got['deep'], wall_finishes.GLOW)                     # it stands off the wall, with the light behind its two ends
        self.assertEqual(sorted(g[:4] for g in got['glow']), [[5400, 5850, 300, 2400], [7400, 5850, 300, 2400]])
        self.assertEqual({tuple(g[4:6]) for g in got['glow']}, {(-1, 0), (1, 0)})       # each shines away from the board
        self.assertIn('glow needs a line', self.bad(line=None, glow=True))

    def test_validation(self):
        self.assertIn('kind must be one of paint, wallpaper, tile, wood, marble, concrete, slats, fluted, panels', self.bad(kind='brick'))
        self.assertIn('color needs to be written like', self.bad(color='green'))
        self.assertIn('only wallpaper has a pattern', self.bad(kind='paint', pattern='leaves'))
        self.assertIn('pattern must be one of stripes, lattice, grasscloth, leaves', self.bad(kind='wallpaper', pattern='dots'))
        self.assertIn('from below to', self.bad(to=2800))
        self.assertIn('from below to', self.bad(**{'from': 1500, 'to': 1500}))
        self.assertIn('two ends that are apart', self.bad(line=[5400, 5850, 5400, 5850]))
        self.assertIn('unknown setting "colour"', self.bad(colour='#ffffff'))
        self.assertIn('face must be one of', self.bad(face='north'))
        self.assertIn('only wallpaper has an image', self.bad(kind='paint', image='data:image/jpeg;base64,AAAA'))
        with self.assertRaises(model.PlanError) as e:
            model.parse(dict(self.raw, wall_finishes=dict(room='Bedroom')), START)
        self.assertIn('wall_finishes: expected a list', str(e.exception))

    def test_notes(self):
        off = self.load(dict(room='Bedroom', line=[5400, 4000, 7400, 4000]))
        self.assertEqual(off.wall_finishes[0].runs, [])
        self.assertIn('wall finish 1: its line has to run along a wall of Bedroom', off.warnings[0])
        self.assertNotIn('wallFinishes', web.data(off, None))
        gone = self.load(dict(room='Study'), dict(room='Bedroom', line=BED_WALL))
        self.assertIn('wall finish 1: there is no room called "Study", so it is left out', gone.warnings[0])
        self.assertEqual([f.n for f in gone.wall_finishes], [2])              # the others keep their marks
        other = self.load(dict(room='Living room', line=BED_WALL))            # a wall of another room
        self.assertIn('has to run along a wall of Living room', other.warnings[0])

    def test_wall_that_stands_free_in_a_room(self):
        self.raw['walls'] = self.raw['walls'] + [[2000, 3000, 2100, 4500], [3000, 3000, 3050, 4500]]
        line = lambda x, **more: dict(room='Living room', line=[x, 3000, x, 4500], **more)
        m = self.load(line(2100, kind='tile'), line(2000, kind='wood'), line(3025), line(3025, face='left'), line(3040))
        self.assertEqual([f.runs for f in m.wall_finishes], [[[2100, 4500, 2100, 3000, 0, 2700]], [[2000, 3000, 2000, 4500, 0, 2700]], [],
                                                             [[3000, 3000, 3000, 4500, 0, 2700]], [[3050, 4500, 3050, 3000, 0, 2700]]])    # each on the face nearest its line
        self.assertEqual([w for w in m.warnings if 'wall finish' in w], ['wall finish 3: its line is between two faces of a thin wall. Add face: up, down, left or right'])

    def test_own_picture(self):
        picture = 'data:image/jpeg;base64,' + 'A' * 40
        got, = web.data(self.load(dict(room='Bedroom', line=BED_WALL, kind='wallpaper', image=picture, scale=1.2)), None)['wallFinishes']
        self.assertEqual(got['finish'], dict(kind='custom', color='#e4dccb', scale=1.2, rotation=0, image=picture))
        self.assertIn('in place of a pattern', self.bad(kind='wallpaper', image=picture, pattern='leaves'))

    def test_sheet_and_schedule(self):
        m = self.load(dict(room='Bedroom', line=BED_WALL, kind='slats'), dict(room='Bedroom', kind='panels', to=1000), dict(room='Bedroom', line=BED_WALL, kind='tile', to=1000))
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(m, Path(folder), 'plan')
            doc = ezdxf.readfile(Path(folder) / 'plan.dxf')
            on = [e for e in doc.modelspace() if e.dxf.layer == 'A-WALL-FINISH']
            marks = [e for e in on if e.dxftype() == 'TEXT']
            self.assertEqual(sorted(e.dxf.text for e in marks), ['WF1', 'WF2', 'WF3'])
            spots = [e.get_placement()[1] for e in marks]
            self.assertTrue(all(a.distance(b) > 200 for i, a in enumerate(spots) for b in spots[i + 1:]))     # two marks of one wall stand apart
            lines = [e for e in on if e.dxftype() == 'LINE']
            self.assertIn((5400, 7400), {tuple(sorted((round(e.dxf.start.x), round(e.dxf.end.x)))) for e in lines})
            self.assertFalse(any(abs(e.dxf.start.x - 5040) < 1 and abs(e.dxf.end.x - 5040) < 1 and {round(m.depth - e.dxf.start.y), round(m.depth - e.dxf.end.y)} == {3000, 3800} for e in lines))   # no finish across the door
            pdf = schedule.walls(m, Path(folder), 'walls')
            self.assertTrue(pdf.stat().st_size > 2000 and (Path(folder) / 'walls.png').exists())
            rows = list(csv.reader((Path(folder) / 'walls.csv').read_text(encoding='utf-8-sig').splitlines()))
            self.assertEqual(rows[0], ['floor', 'mark', 'room', 'finish', 'colour', 'from_mm', 'to_mm', 'area_sqm', 'area_sqft'])
            self.assertEqual(rows[1][1:7], ['WF1', 'Bedroom', 'Slats', '#b9966b', '0', '2700'])
            self.assertEqual((rows[1][7], rows[3][3], rows[3][7]), ('3.40', 'Tiles', '2.00'))      # the tiles cover the foot of the slats
            self.assertEqual(rows[-1][2], 'Total')
            self.assertAlmostEqual(float(rows[-1][7]), sum(float(r[7]) for r in rows[1:-1]), places=1)
            plain = model.parse(self.raw, START)
            self.assertIsNone(schedule.walls(plain, Path(folder), 'none'))
            self.assertFalse((Path(folder) / 'none.csv').exists())
            cad.draw(plain, Path(folder), 'plain')
            self.assertFalse([e for e in ezdxf.readfile(Path(folder) / 'plain.dxf').modelspace() if e.dxf.layer == 'A-WALL-FINISH'])

    def test_marked_in_the_scene(self):
        """The baked light of a plan without these must survive this feature: the key leaves the marked part out."""
        text = SCENE.read_text(encoding='utf-8')
        rest = re.sub(r'/\*wallFinish\*/.*?/\*endWallFinish\*/\n', '', text, flags=re.S)
        self.assertEqual((text.count('/*wallFinish*/'), text.count('/*endWallFinish*/')), (1, 1))
        self.assertNotIn('wallFinishes', rest)
        self.assertNotIn('wallFinishes', web.data(model.parse(self.raw, START), None))
        simulate = lambda plan, key, *rest: 'const LIGHT=' + json.dumps(dict(key=key)) + ';'
        plain, done = model.parse(self.raw, START), self.load(dict(room='Bedroom', line=BED_WALL, kind='fluted'))
        with tempfile.TemporaryDirectory() as folder, patch.object(bake, 'run', simulate):
            one, two, before = Path(folder) / 'one', Path(folder) / 'two', Path(folder) / 'before/bake'
            for p in (one, two, before, before.parent / 'viewer'): p.mkdir(parents=True)
            (before.parent / 'viewer/scene.js').write_text(rest, encoding='utf-8')
            kept = [bake.light(m, p, True, 1)[0] for m, p in ((plain, one), (done, two))]
            self.assertNotEqual(*kept)
            with patch.object(bake, 'HERE', before):       # the file as it was before the feature
                self.assertEqual(bake.light(plain, one, False, 1)[0], kept[0])
                self.assertIsNone(bake.light(done, two, False, 1)[0])
            moved = self.load(dict(room='Bedroom', line=[5400, 5850, 7000, 5850], kind='fluted'))
            self.assertIsNone(bake.light(moved, two, False, 1)[0])            # a finish that changes needs new light

    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_editor_keeps_them_with_their_room(self):
        self.raw['wall_finishes'] = [dict(room='Bedroom', line=BED_WALL, kind='slats'), dict(room='Living room', kind='paint', color='#d8cfc0')]
        with tempfile.TemporaryDirectory() as folder:
            plan = Path(folder) / 'plan.yaml'; plan.write_text(yaml.safe_dump(self.raw, sort_keys=False), encoding='utf-8')
            editor.write(model.load(plan), Path(folder) / 'editor.html')
            got = json.loads(subprocess.check_output(['node', ROOT / 'tests/editor.cjs', Path(folder) / 'editor.html', 'walls'], text=True, timeout=45))
        self.assertEqual(got['wrong'], '')
        renamed = model.parse(model.read_yaml(got['renamed']), START)
        self.assertEqual([(f.room.name, f.kind, len(f.runs)) for f in renamed.wall_finishes], [('Suite', 'slats', 1), ('Living room', 'paint', len(renamed.wall_finishes[1].runs))])
        self.assertEqual(renamed.warnings, [])
        self.assertEqual(model.read_yaml(got['gone'])['wall_finishes'], [dict(room='Living room', kind='paint', color='#d8cfc0')])


if __name__ == '__main__':
    unittest.main()

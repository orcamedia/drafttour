"""Finishes on walls: for a room, one wall or a part of one, around doors and windows, in the tour, on the sheet and in their schedule."""
from pathlib import Path
from unittest.mock import patch
import csv
import json
import math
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

    def test_round_corners_and_an_edge(self):
        """The wall runs from right to left as the bedroom sees it: a board with one round corner, and the paint that shows behind it."""
        paint, reeds = dict(room='Bedroom', line=BED_WALL), dict(room='Bedroom', line=[5400, 5850, 6400, 5850], kind='fluted', corners='top_right', radius=400, edge='brass')
        m = self.load(paint, reeds); under, over = m.wall_finishes; gone = .16 * (1 - math.pi / 4)
        self.assertAlmostEqual(over.area, 2.7 - gone, delta=.002)
        self.assertAlmostEqual(under.area, 2.7 + .16, delta=.002)              # it goes on under the square around the corner
        got = web.data(m, None)['wallFinishes'][1]
        self.assertEqual((got['deep'], got['board']['corners'], got['board']['edge']), (wall_finishes.BOARD, [False, True, False, False], 'brass'))
        self.assertEqual(got['board']['spans'], [[6400, 5850, 5400, 5850, 0, 2700, 400, *got['board']['spans'][0][7:]]])
        self.assertTrue(got['board']['spans'][0][7])                          # its left end is free
        self.assertEqual(wall_finishes.words(over), 'Fluted panel, round corners, brass edge')
        arch, = self.load(dict(paint, corners=['top_left', 'top_right'], radius=3000)).wall_finishes
        self.assertEqual(arch.boards[0][6], 1000)                             # as much as fits
        self.assertAlmostEqual(arch.area, 5.4 - 2 * (1 - math.pi / 4), delta=.005)
        lit, = self.load(dict(paint, corners=['top_left'], glow=True)).wall_finishes
        self.assertEqual(sorted(g[3] for g in lit.glows), [2500, 2700])       # the light stops where the curve starts
        for words, change in (('corners are the round ones', dict(corners='left')), ('corners are the round ones', dict(corners=7)), ('radius must be', dict(corners='top_left', radius=5)),
                              ('radius goes with corners', dict(radius=100)), ('edge must be one of brass, black, steel', dict(edge='gold')), ('corners need a line', dict(line=None, corners='top_left')),
                              ('edge needs a line', dict(line=None, edge='black')), ('frames of their own', dict(kind='panels', corners='top_left'))):
            with self.subTest(change=change): self.assertIn(words, self.bad(**change))

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_nothing_stands_outside_a_round_corner(self):
        plain = dict(room='Bedroom', line=BED_WALL, corners=['top_left', 'top_right', 'bottom_left'], radius=500, edge='steel', **{'from': 300, 'to': 2300})
        js = """const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const r=build(T,JSON.parse(s)),out=[];
          for(const p of r.parts){const a=p.geo.attributes.position.array;if([...a].some(v=>!Number.isFinite(v)))throw Error('not a number in '+p.mat);if(p.mat.startsWith('wf')||p.mat==='silver')for(let i=0;i<a.length;i+=3)out.push([p.mat,a[i],a[i+1],a[i+2]]);}
          for(const p of r.panels)if(p.mat.startsWith('wf'))for(const [i,j] of p.cut||[[0,0],[1,0],[1,1],[0,1]])out.push([p.mat,...[0,1,2].map(k=>p.o[k]+p.u[k]*i+p.v[k]*j)]);console.log(JSON.stringify(out));});"""
        for kind in ('wood', 'fluted', 'slats'):
            m = self.load(dict(plain, kind=kind))
            done = subprocess.run(['node', '-e', js], cwd=ROOT, input=json.dumps(web.data(m, None)), capture_output=True, text=True, encoding='utf-8', timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr[-600:]); points = [p for p in json.loads(done.stdout) if 5.8 < p[3] < 5.86 and 5.39 < p[1] < 7.41]
            with self.subTest(kind=kind):
                self.assertGreater(len(points), 100)
                for _, x, y, _ in points:
                    u = 7.4 - x                                               # from the left, as the room sees it
                    for right, top in ((0, 1), (1, 1), (0, 0)):
                        a, b = .5 - (2 - u if right else u), (y - 1.8 if top else .8 - y)
                        if a > 0 and b > 0: self.assertLess(math.hypot(a, b), .5025)
                self.assertTrue(any(7.4 - x > 1.98 and y < .31 for _, x, y, _ in points))         # the fourth corner stays square

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_battens_go_up_to_a_door(self):
        """A door or a window cuts through a batten, and what is left of it stays: no bare strip wider than the usual gap."""
        js = """const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const r=build(T,JSON.parse(s)),out=[];
          for(const p of r.parts)if(p.mat.startsWith('wf')){const a=p.geo.attributes.position.array;if([...a].some(v=>!Number.isFinite(v)))throw Error('not a number');for(let i=0;i<a.length;i+=9)out.push([...a.slice(i,i+9)]);}console.log(JSON.stringify(out));});"""
        at = self.raw['doors'][0]['at']; at[1], at[3] = 1213, 1937       # no whole number of battens
        for kind, gap in (('slats', .021), ('fluted', .0045)):
            m = self.load(dict(room='Bathroom', kind=kind)); runs = [q for q in m.wall_finishes[0].runs if q[0] == q[2] == 5000 and q[4] == 0]
            done = subprocess.run(['node', '-e', js], cwd=ROOT, input=json.dumps(web.data(m, None)), capture_output=True, text=True, encoding='utf-8', timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr[-600:]); faces = json.loads(done.stdout)
            self.assertEqual(len(runs), 2)
            for q in runs:
                lo, hi = sorted((q[1] / 1000, q[3] / 1000)); done = lo
                spans = sorted((min(f[2::3]), max(f[2::3])) for f in faces if all(5 < x < 5.05 for x in f[::3]) and min(f[1::3]) < .5 and min(f[2::3]) > lo - .001 and max(f[2::3]) < hi + .001)
                with self.subTest(kind=kind, wall=(lo, hi)):
                    self.assertGreater(len(spans), 20)
                    for a, b in spans:
                        self.assertLess(a - done, gap); done = max(done, b)
                    self.assertLess(hi - done, gap)

    def test_validation(self):
        self.assertIn('kind must be one of paint, wallpaper, tile, wood, marble, concrete, slats, fluted, panels', self.bad(kind='brick'))
        self.assertIn('color needs to be written like', self.bad(color='green'))
        self.assertIn('only wallpaper and tiles have a pattern', self.bad(kind='paint', pattern='leaves'))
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
            got = json.loads(subprocess.check_output(['node', ROOT / 'tests/editor.cjs', Path(folder) / 'editor.html', 'walls'], text=True, encoding='utf-8', timeout=45))
        self.assertEqual(got['wrong'], '')
        renamed = model.parse(model.read_yaml(got['renamed']), START)
        self.assertEqual([(f.room.name, f.kind, len(f.runs)) for f in renamed.wall_finishes], [('Suite', 'slats', 1), ('Living room', 'paint', len(renamed.wall_finishes[1].runs))])
        self.assertEqual(renamed.warnings, [])
        self.assertEqual([{k: v for k, v in f.items() if k != 'id'} for f in model.read_yaml(got['gone'])['wall_finishes']], [dict(room='Living room', kind='paint', color='#d8cfc0')])

    def in_editor(self, raw):
        """What the editor makes of a plan's wall finishes, and the plan as the build reads it."""
        with tempfile.TemporaryDirectory() as folder:
            plan = Path(folder) / 'plan.yaml'; plan.write_text(yaml.safe_dump(raw, sort_keys=False), encoding='utf-8')
            m = model.load(plan); editor.write(m, Path(folder) / 'editor.html')
            return m, json.loads(subprocess.check_output(['node', ROOT / 'tests/editor.cjs', Path(folder) / 'editor.html', 'wallfinish'], text=True, encoding='utf-8', timeout=45))

    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_editor_places_them_as_the_build_does(self):
        """The 3D view of the editor works the runs out by itself. On walls that run straight they are the build's, to a tenth of a millimetre."""
        raw = dict(name='Walls', ceiling=2800, outline=[[0, 0], [10000, 0], [10000, 6000], [0, 6000]],
                   walls=[[0, 0, 10000, 150], [0, 5850, 10000, 6000], [0, 0, 150, 6000], [9850, 0, 10000, 6000], [5000, 150, 5120, 3000], [5000, 3900, 5120, 5850],
                          [2000, 2500, 2100, 4200], dict(path=[[5120, 2000], [7000, 2000]], thickness=100, height=1100)],        # one stands free, one is low
                   doors=[dict(at=[5000, 3000, 5120, 3900], hinge='top', swing='left'), dict(at=[1000, 5850, 1900, 6000], hinge='left', swing='up', outside=True)],
                   windows=[dict(at=[0, 1500, 150, 3300], sill=300, head=2400), dict(at=[9850, 3000, 10000, 4400], sill=900, head=2200), dict(at=[6000, 0, 7600, 150], sill=1100)],
                   rooms=[dict(name='Hall', rects=[[150, 150, 5000, 5850]]), dict(name='Den', rects=[[5120, 150, 9850, 2000], [5120, 2000, 8000, 5850], [8000, 2000, 9850, 4000]])],
                   wall_finishes=[dict(room='Hall', color='#d9d2c3'), dict(room='Hall', line=[2100, 2500, 2100, 4200], kind='tile', face='right'),
                                  dict(room='Hall', line=[2000, 2700, 2000, 4000], kind='wood', **{'from': 200, 'to': 2200}), dict(room='Hall', line=[5000, 150, 5000, 5850], kind='slats'),
                                  dict(room='Hall', line=[600, 150, 3200, 150], color='#2f3b3a', glow=True, **{'from': 300, 'to': 2500}), dict(room='Den', kind='wallpaper', pattern='grasscloth'),
                                  dict(room='Den', kind='panels', to=1000), dict(room='Den', line=[5600, 150, 9000, 150], kind='marble'), dict(room='Den', line=[5120, 1950, 7000, 1950], kind='fluted'),
                                  dict(room='Hall', line=[3500, 150, 4600, 150], kind='slats', corners=['top_left', 'bottom_right'], radius=350, edge='brass', glow=True, to=2370),
                                  dict(room='Gone', kind='tile'), dict(room='Den', line=[6000, 3000, 7000, 3000], kind='wood')])       # the last two have no wall
        m, got = self.in_editor(raw)
        self.assertEqual(len(got['build']), 10)
        self.assertEqual(len(got['own']), 10)
        ends = lambda r: (r[4], r[5], *sorted([(round(r[0]), round(r[1])), (round(r[2]), round(r[3]))]))
        for own, build in zip(got['own'], got['build']):
            self.assertEqual({k: v for k, v in own.items() if k != 'runs'}, {k: v for k, v in build.items() if k != 'runs'})       # the look, and the ends of a glow
            mine, theirs = sorted(own['runs'], key=ends), sorted(build['runs'], key=ends)
            self.assertEqual(len(mine), len(theirs), own['kind'])
            for a, b in zip(mine, theirs):
                self.assertLess(max(abs(p - q) for p, q in zip(a, b)), .11, (own['kind'], a, b))
        self.assertEqual(got['areas'][:10], [round(f.area, 2) for f in m.wall_finishes[:10]])
        self.assertEqual(got['notes'], [''] * 10 + ['There is no room called Gone', 'It is not on a wall of Den'])
        self.assertEqual(got['cutaway'], 1050)                 # the cutaway stops at its low walls, and so do the finishes on them
        self.assertEqual(got['tour'], 10)                        # a tour made in the editor has them too
        self.assertEqual(got['names'][5:7], ['WF6 · Wallpaper · Den · every wall', 'WF7 · Panelling · Den · every wall'])

    def hung(self):
        """A room with something on every wall, and how far a tour moves each piece: (the piece, its move across and down)."""
        picture = lambda x, y, face='down', **more: dict(type='decor', model='wall_picture', at=[x, y], face=face, **more)
        lamp = lambda *at, face='down', **more: dict(type='wall_light', at=list(at), face=face, **more)
        return [(lamp(970, 150, 1030, 260), (0, 29)), (lamp(4740, 1970, 4850, 2030, face='left'), (-16, 0)), (lamp(970, 3740, 1030, 3850, face='up'), (0, -68)), (lamp(150, 1970, 260, 2030, face='right'), (24, 0)),
                (lamp(2970, 150, 3030, 260), (0, 0)),          # beside the slats
                (lamp(3970, 150, 4030, 260), (0, 0)),          # on tiles, which are thin
                (lamp(970, 179, 1030, 289), (0, 0)),           # in front already
                (lamp(1970, 900, 2030, 1010), (0, 0)),         # not at the wall
                (lamp(150, 2970, 260, 3030, face='right', above_floor=1900), (0, 0)),         # above the panelling
                (dict(type='chair', model='dining_chair', at=[1200, 150, 1700, 650], face='down'), (0, 0)),         # stands on the floor
                (dict(type='box', model='cooker_hood', at=[1500, 150, 2100, 650], face='down'), (0, 0)),        # deep, and its back is hidden
                (picture(1800, 165), (0, None)), (dict(picture(165, 1000, 'right')), (None, 0))]

    def hanging(self, items):
        return dict(name='Hung', ceiling=2700, outline=[[0, 0], [5000, 0], [5000, 4000], [0, 4000]], walls=[[0, 0, 5000, 150], [0, 3850, 5000, 4000], [0, 0, 150, 4000], [4850, 0, 5000, 4000]],
                    rooms=[dict(name='Room', rects=[[150, 150, 4850, 3850]])], items=items,
                    wall_finishes=[dict(room='Room', line=[300, 150, 2500, 150], kind='slats'), dict(room='Room', line=[3500, 150, 4500, 150], kind='tile'), dict(room='Room', line=[4850, 1000, 4850, 3000], kind='fluted'),
                                   dict(room='Room', line=[300, 3850, 2500, 3850], kind='slats', glow=True), dict(room='Room', line=[150, 200, 150, 3800], kind='panels', to=1800)])

    def test_what_hangs_on_a_wall_is_in_front_of_its_finish(self):
        """The plan keeps a picture on its wall. The tour draws it in front of slats and panels, by as much as they stand out."""
        pieces = self.hung(); m = model.parse(self.hanging([i for i, _ in pieces]), START); drawn = web.data(m, None)['items']
        for (piece, want), i, q in zip(pieces, m.items, drawn):
            got = q['x'] - i.x, q['d'] - i.d
            for a, b in zip(got, want):
                if b is None: self.assertGreater(a, 5, piece)
                else: self.assertAlmostEqual(a, b, 1, str(piece))
        front = drawn[11]['d'] - drawn[11]['l'] / 2; self.assertAlmostEqual(front, 150 + 29, 0)       # the back of the picture is where the slats end

    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_editor_hangs_them_in_front_as_the_build_does(self):
        pieces = [i for i, _ in self.hung()]; raw = self.hanging(pieces)
        m, got = self.in_editor(raw)
        for a, q in zip(got['items'], web.data(m, None)['items']): self.assertLess(max(abs(a[0] - q['x']), abs(a[1] - q['d'])), .11, q['type'])
        self.assertEqual(got['kept'], [i['at'] for i in pieces])

    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_editor_on_a_wall_at_an_angle(self):
        """The editor draws a wall at an angle half its thickness longer than the build does, so a finish on it is as much longer there."""
        self.raw['walls'] = self.raw['walls'] + [dict(path=[[1500, 4000], [3200, 2600]], thickness=120)]
        self.raw['wall_finishes'] = [dict(room='Living room', line=[1538, 4046, 3238, 2646], kind='wood')]
        m, got = self.in_editor(self.raw)
        (own,), (build,) = got['own'], got['build']
        self.assertEqual((len(own['runs']), len(build['runs'])), (1, 1))
        self.assertLess(max(abs(p - q) for p, q in zip(own['runs'][0], build['runs'][0])), 70)
        self.assertEqual(got['notes'], [''])


if __name__ == '__main__':
    unittest.main()

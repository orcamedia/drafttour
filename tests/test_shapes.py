"""Windows and openings that are not a rectangle, and frames of glass doors: what a plan may say, and that the tour, the light, the finishes and the schedule follow the outline."""
import copy
import json
import math
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml
from shapely.geometry import Point, Polygon, box

from drafttour import bake, model, openinglist, shapes, web
from drafttour.bake import NODE, program

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'examples/window-shapes.yaml'
RAW = yaml.safe_load(PLAN.read_text(encoding='utf-8'))


def plan(change=lambda raw: None):
    raw = copy.deepcopy(RAW); change(raw)
    return model.parse(raw, PLAN)


def window(i, **o):
    def change(raw): raw['windows'][i].update(o)
    return change


def wrong(change):
    try: plan(change)
    except Exception as e: return str(e)
    return ''


class Shapes(unittest.TestCase):
    def test_every_shape_fills_its_window(self):
        for shape in [*shapes.SHAPES, [[0, 0], [4, 0], [4, 1], [2, 3]]]:
            q = Polygon(shapes.points(shape, 1500, 1200))
            with self.subTest(shape=shape):
                self.assertEqual(q.bounds, (0, 0, 1500, 1200)); self.assertTrue(q.is_valid); self.assertTrue(q.exterior.is_ccw)
                self.assertTrue(shapes.fits(shapes.points(shape, 1500, 1200), 45))
        self.assertAlmostEqual(Polygon(shapes.points('oval', 1000, 1000)).area / 1e6, math.pi / 4, delta=.003)
        left = Polygon(shapes.points('l_left', 1000, 1000)); self.assertTrue(left.contains(Point(100, 900))); self.assertFalse(left.contains(Point(900, 900)))

    def test_left_is_left_from_inside(self):
        walls = dict(top=[1000, 0, 2000, 150], bottom=[7600, 5850, 8600, 6000], left=[0, 1000, 150, 2000], right=[10850, 200, 11000, 1200])
        for wall, first in dict(top=True, bottom=False, left=False, right=True).items():
            for more in ({}, dict(columns=2)):
                def change(raw): raw['windows'] = [dict(at=walls[wall], sill=900, head=2100, shape='l_left', **more)]
                with self.subTest(wall=wall, more=more): self.assertEqual(Polygon(plan(change).windows[0].form).contains(Point(100, 1100)), first)

    def test_what_is_wrong_is_said(self):
        for more, words in ((dict(shape='star'), 'shape must be'), (dict(shape=[[0, 0], [1, 0]]), '3 to 40 points'), (dict(shape=[[0, 0], [1, 0], [2, 0]]), 'on one line'), (dict(shape=[[0, 0], [1, 1], [1, 0], [0, 1]]), 'crosses itself'),
                            (dict(arch='round'), 'a shape and an arch'), (dict(opens='left'), 'whole rectangle'), (dict(shape=[[0, 0], [20, 0], [20, 20], [19, 1], [0, 20]]), 'too narrow')):
            with self.subTest(more=more): self.assertIn(words, wrong(window(0, **more)))
        plan(window(1, columns=[1, 1], rows=[1, 1], opens=[['left', 'fixed'], ['fixed', 'right']]))      # these panes are whole

    def drawn(self, m):
        """The triangles of the walls and of what lies on them, each as its kind and nine numbers."""
        js = '''const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const r=build(T,JSON.parse(s)),out=[];
          for(const p of r.parts){const a=p.geo.attributes.position.array;if([...a].some(v=>!Number.isFinite(v)))throw Error('not a number in '+p.mat);if(/^(wall|wf)/.test(p.mat))for(let i=0;i<a.length;i+=9)out.push([p.mat.slice(0,2),...a.slice(i,i+9)]);}console.log(JSON.stringify(out));});'''
        run = subprocess.run([program('node', 'NODE', *NODE), '-e', js], cwd=ROOT, input=json.dumps(web.data(m, m.floors)), capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr[-600:]); return json.loads(run.stdout)

    def test_the_tour_has_nothing_in_the_opening(self):
        """The wall and its paint stop at the outline and fill the rest of the rectangle."""
        m = plan(); tris = self.drawn(m)
        for w in m.windows:
            a, b, c, e = w.at; wide, high = max(c - a, e - b), w.head - w.sill; form = Polygon(w.form); rest = wide * high - form.area
            for mat in ('wa', 'wf'):
                area = {}
                for kind, *p in tris:
                    if kind != mat: continue
                    q = [((p[i + 2] * 1000 - b) if w.v else (p[i] * 1000 - a), p[i + 1] * 1000 - w.sill, (p[i] if w.v else p[i + 2]) * 1000) for i in (0, 3, 6)]
                    if max(t for *_, t in q) - min(t for *_, t in q) > .5 or not (a if w.v else b) - 30 < q[0][2] < (c if w.v else e) + 30: continue      # a face along the wall
                    piece = Polygon([k[:2] for k in q]).intersection(box(0, 0, wide, high))
                    if not piece.area: continue
                    self.assertLess(piece.intersection(form.buffer(-3)).area, 1, (w.at, mat))
                    area[round(q[0][2])] = area.get(round(q[0][2]), 0) + piece.area
                with self.subTest(at=w.at, mat=mat):
                    self.assertTrue(area)
                    for size in area.values(): self.assertAlmostEqual(size / rest, 1, delta=.01)

    def test_slats_reeds_panels_and_boards_follow_the_outline(self):
        """Nothing of them stands in the opening, and what lies on the wall fills the rest of the rectangle around it."""
        room = RAW['wall_finishes'][0]['room']; W, H = RAW['outline'][2]
        for more in (dict(kind='slats'), dict(kind='fluted'), dict(kind='panels'), *(dict(kind=k, edge='brass', corners='top_left', radius=300) for k in ('wood', 'slats', 'fluted'))):
            def change(raw):
                boards = [[150, 150, W - 150, 150], [150, H - 150, W - 150, H - 150], [150, 150, 150, H - 150], [W - 150, 150, W - 150, H - 150]] if 'edge' in more else [None]
                raw['wall_finishes'] = [dict(more, room=room, **({'line': q} if q else {})) for q in boards]
            m = plan(change); tris = [p for kind, *p in self.drawn(m) if kind == 'wf']; self.assertAlmostEqual(sum(f.area for f in m.wall_finishes), plan().wall_finishes[0].area, delta=.5)
            for w in m.windows:
                a, b, c, e = w.at; wide, high = max(c - a, e - b), w.head - w.sill; form = Polygon(w.form); there = {}
                for p in tris:
                    q = [((p[i + 2] * 1000 - b) if w.v else (p[i] * 1000 - a), p[i + 1] * 1000 - w.sill, (p[i] if w.v else p[i + 2]) * 1000) for i in (0, 3, 6)]
                    if not all((a if w.v else b) - 60 < t < (c if w.v else e) + 60 for *_, t in q): continue
                    piece = Polygon([k[:2] for k in q]).intersection(box(0, 0, wide, high))
                    if not piece.area: continue
                    self.assertLess(piece.intersection(form.buffer(-3)).area, 1, (w.at, more))
                    if max(t for *_, t in q) - min(t for *_, t in q) < .5: there[round(q[0][2])] = there.get(round(q[0][2]), 0) + piece.area / (wide * high - form.area)
                with self.subTest(at=w.at, **more):
                    self.assertAlmostEqual(max(there.values()), 1, delta=.02)
                    if more['kind'] in ('slats', 'fluted'): self.assertTrue(any(abs(v - (.6 if more['kind'] == 'slats' else .45)) < .1 for v in there.values()), there)

    def test_paint_counts_without_the_opening(self):
        m = plan(); f = m.wall_finishes[0]
        doors = sum((d.at[2] - d.at[0] if not d.v else d.at[3] - d.at[1]) + 2 * d.frame for d in m.doors[:1]) * 2500 + (3000 + 2 * m.doors[1].frame) * m.doors[1].high
        self.assertAlmostEqual(f.area, ((2 * 10700 + 2 * 5700) * 3000 - doors - sum(Polygon(w.form).area for w in m.windows)) / 1e6, delta=.02)

    def test_the_schedule_names_and_counts(self):
        m = plan(); lines = {r['mark']: r for r in openinglist.rows(m)}
        self.assertEqual((lines['W2']['leaves'], openinglist.top(lines['W2']), openinglist.top(lines['W1']), lines['W5']['shape']), ('3 panes', 'L', 'circle', RAW['windows'][5]['shape']))      # one of its four is wall
        self.assertEqual((lines['D1']['colour'], lines['O1']['type']), ('#6f4a37', 'Opening'))
        with tempfile.TemporaryDirectory() as folder: self.assertTrue(openinglist.write(m, Path(folder), 'x').exists())

    def test_frames_of_glass_doors(self):
        q = web.data(*(lambda m: (m, m.floors))(plan()))['doors']
        self.assertEqual([d['trim'] for d in q], [dict(c='#6f4a37', w=90), dict(c='#f4f3ef', w=30)])
        self.assertIn('frame_width must be', wrong(lambda raw: raw['doors'][0].update(frame_width=5)))
        m = plan(lambda raw: raw['doors'].append(dict(at=[8000, 5850, 8900, 6000], swing='up', hinge='left', frame='#ffffff'))); self.assertTrue(any('door of glass' in w for w in m.warnings))

    def test_a_plan_without_shapes_keeps_its_light(self):
        text = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8'); left = re.sub(r'/\*(form|trim)\*/.*?/\*end(Form|Trim)\*/', '', text, flags=re.S)
        self.assertFalse(re.search(r'\bform[,.) ]*(?=\)|=>|\}|\.map)|outlined\(|FORMED\b|\btrim\b|buildScene\.(cells|inset)', left))


if __name__ == '__main__':
    unittest.main()

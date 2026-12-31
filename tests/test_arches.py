"""Openings with a curved top: what a plan may say, and that the wall, the door, the finishes and the area follow the curve."""
import copy
import json
import math
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import ezdxf
import yaml

from drafttour import arches, cad, dxf, model, web
from drafttour.bake import NODE, program

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'examples/arches.yaml'
RAW = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
SHAPES = [(s, w, r) for s in arches.SHAPES for w in (900, 1700) for r in (arches.usual(s, w), w / 2)]


def plan(change=lambda raw: None):
    raw = copy.deepcopy(RAW); change(raw)
    return model.parse(raw, PLAN)


def node(code, data=''):
    done = subprocess.run([program('node', 'NODE', *NODE), '-e', code], cwd=ROOT, input=data, capture_output=True, text=True, encoding='utf-8', timeout=60)
    if done.returncode: raise AssertionError(done.stderr[-800:])
    return json.loads(done.stdout)


class Arches(unittest.TestCase):
    def test_curves(self):
        for shape, wide, rise in SHAPES:
            q = dict(shape=shape, rise=rise)
            with self.subTest(shape=shape, wide=wide, rise=rise):
                self.assertAlmostEqual(arches.height(q, wide, 0), 0, places=4); self.assertAlmostEqual(arches.height(q, wide, wide / 2), rise, places=4)
                self.assertAlmostEqual(arches.height(q, wide, wide * .2), arches.height(q, wide, wide * .8), places=4)
        self.assertAlmostEqual(arches.height(dict(shape='round', rise=500), 1000, 200), 400)       # 3, 4, 5
        self.assertEqual(arches.height(dict(shape='corners', rise=200), 1000, 300), 200)

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_tour_and_studio_have_the_same_curve(self):
        studio = (ROOT / 'drafttour/editor/arches.js').read_text(encoding='utf-8')
        height = studio[studio.index('function archHeight'):studio.index('const archable')]
        got = node(f'''const b=require('./drafttour/viewer/scene.js');{height}
          console.log(JSON.stringify({json.dumps(SHAPES)}.map(([shape,w,rise])=>[b.arch({{shape,rise}},w/1000),Array.from({{length:21}},(_,i)=>archHeight({{shape,rise}},w,w*i/20))])))''')
        for (shape, wide, rise), (points, heights) in zip(SHAPES, got, strict=True):
            q = dict(shape=shape, rise=rise)
            with self.subTest(shape=shape, wide=wide, rise=rise):
                self.assertAlmostEqual(points[len(points) // 2][1] * 1000, rise, places=3)
                self.assertEqual([p[0] for p in points], sorted(p[0] for p in points))
                for u, y in points: self.assertAlmostEqual(y * 1000, arches.height(q, wide, u * 1000), delta=.01 if 1 < u * 1000 < wide - 1 else 30)       # straight up at the sides
                for i, y in enumerate(heights): self.assertAlmostEqual(y, arches.height(q, wide, wide * i / 20), places=4)

    def test_what_is_wrong_is_said(self):
        door = lambda i, **o: lambda raw: raw['doors'][i].update(o)
        window = lambda i, **o: lambda raw: raw['windows'][i].update(o)
        for change, words in ((window(0, arch='dome'), 'arch must be'), (window(0, arch=True), 'arch must be'), (window(0, rise=5), 'rise of this arch'), (window(0, rise='high'), 'rise of this arch'), (window(2, rise=200), 'from 600'), (window(3, rise=900), 'from 20 to 600'),
                              (window(0, sill=2000, head=2400), 'straight sides'), (door(2, height=1801), 'a door needs 1000'), (door(1, slide='panel'), 'flat top'), (door(1, fold=True), 'flat top'), (door(0, glass=True), 'has no door'),
                              (door(0, slide='wall'), 'has no door'), (door(0, passage='yes'), 'passage must be'), (lambda raw: raw['windows'][0].pop('arch') and raw['windows'][0].update(rise=300), 'belongs to an arch')):
            with self.subTest(words=words), self.assertRaisesRegex(model.PlanError, words): plan(change)

    def test_a_passage_is_open(self):
        m = plan(); d = m.doors[0]
        self.assertEqual((d.leaves, d.hole, d.frame), ([], d.at, 0))
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(m, Path(folder), 'a'); path = next(Path(folder).glob('*.dxf')); drawn = ezdxf.readfile(path).modelspace()
            self.assertGreater(len(drawn.query('LINE[layer=="A-OVERHEAD"]')), 10)
            got = dxf.read(path)
        self.assertEqual(len(got.windows), 4); self.assertEqual(len(got.doors), 3)              # the passage is a gap in the wall, not a door

    def test_area_of_a_finish(self):
        """The wall with the passage and the round door, less what is open: straight sides and half a circle."""
        m = plan(); f = m.wall_finishes[1]                                                     # paint, so that nothing else counts
        open_ = sum(w * (h - w / 2) + math.pi * (w / 2) ** 2 / 2 for w, h in ((1400, 2400), (1000, 2300)))
        self.assertAlmostEqual(f.area, (5200 * 2900 - open_) / 1e6, delta=.01)

    def test_the_tour_follows_the_curve(self):
        """Nothing of the wall, its finishes or a leaf stands in the opening, and the wall reaches down to the curve."""
        m = plan(); js = '''const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const r=build(T,JSON.parse(s)),out=[];
          for(const p of r.parts){const a=p.geo.attributes.position.array;if([...a].some(v=>!Number.isFinite(v)))throw Error('not a number in '+p.mat);if(/^(wall|wf|door|frame|black|frosted)/.test(p.mat))for(let i=0;i<a.length;i+=9)out.push([p.mat,p.leaf?1:0,(a[i]+a[i+3]+a[i+6])/3,(a[i+1]+a[i+4]+a[i+7])/3,(a[i+2]+a[i+5]+a[i+8])/3]);}
          for(const p of r.panels)if(/^(wall|wf)/.test(p.mat))for(let i=1;i<20;i++)for(let j=1;j<20;j++)out.push([p.mat,0,...[0,1,2].map(k=>p.o[k]+p.u[k]*i/20+p.v[k]*j/20)]);console.log(JSON.stringify(out));});'''
        points = node(js, json.dumps(web.data(m, m.floors)))
        for o, low, top in [(d, 0, d.high) for d in m.doors] + [(w, w.sill, w.head) for w in m.windows]:
            a, b, c, e = getattr(o, 'hole', o.at); wide = e - b if o.v else c - a; near = []
            for mat, leaf, x, y, z in points:
                x, y, z = x * 1000, y * 1000, z * 1000; u, t = (z - b, x) if o.v else (x - a, z)
                if leaf or not mat.startswith(('wall', 'wf')) or not 5 < u < wide - 5 or not (a - 40 < t < c + 40 if o.v else b - 40 < t < e + 40) or not low + 5 < y < top + 5: continue
                over = y - (top - o.arch['rise'] + arches.height(o.arch, wide, u)); near.append(over)
            with self.subTest(at=o.at):
                self.assertGreater(min(near), -45)                                             # a batten starts on the curve at each of its corners, and flat pieces between its points
                self.assertLess(min(near), 12)
        self.assertTrue(any(leaf for mat, leaf, *_ in points if mat == 'door'))

    def test_a_plan_without_arches_keeps_its_light(self):
        import re
        text = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8'); left = re.sub(r'/\*(arch|curve|cut|attic|relief|rib|vault|doorParts)\*/.*?/\*end(Arch|Curve|Cut|Attic|Relief|Rib|Vault|DoorParts)\*/', '', re.sub(r'/\*form\*/.*?/\*endForm\*/', '', text, flags=re.S), flags=re.S)
        self.assertFalse(re.search(r'ARCHED|\bbent\b|curved\(|arch\.|buildScene\.', left))


if __name__ == '__main__':
    unittest.main()

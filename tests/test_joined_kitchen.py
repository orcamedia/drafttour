"""Kitchens whose runs are joined around a corner."""
import json
import math
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from shapely.geometry import Point, Polygon

from drafttour import cabinets, cad, dxf, model, models, web
from drafttour.models import LIBRARY

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / 'examples/joined-kitchen.yaml'


def node(js, data):
    r = subprocess.run(['node', '-e', js], input=json.dumps(data), capture_output=True, text=True, encoding='utf-8', cwd=ROOT)
    if r.returncode: raise AssertionError(r.stderr[-1500:])
    return json.loads(r.stdout.splitlines()[-1])


class JoinedKitchen(unittest.TestCase):
    def plan(self, drop=(), **change):
        raw = model.read_yaml(EXAMPLE.read_text(encoding='utf-8'))
        for k in drop: raw['items'][0].pop(k)
        raw['items'][0] |= change
        return model.parse(raw, EXAMPLE)

    def test_example(self):
        m = self.plan(); i = m.items[0]
        self.assertEqual(m.warnings, [])
        self.assertEqual([round(q['w']) for q in cabinets.legs(i.w, i.l, i.opts)], [2400, 2100, 2100])
        self.assertTrue(i.area.contains(Point(300, 2800)) and i.area.contains(Point(4000, 2800)))
        self.assertFalse(i.area.contains(Point(2000, 2000)))                             # a person can stand inside the U
        self.assertEqual(set(models.used([m])), {'base_unit', 'drawer_unit', 'sink_unit', 'dishwasher', 'fridge', 'tall_oven', 'oven_unit', 'bar_stool'})

    def test_turned(self):
        """The floor it covers turns with it."""
        for face, at, free in (('up', [1000, 1000, 5000, 3750], (3000, 1500)), ('right', [1000, 500, 3750, 4500], (3000, 2500)), ('left', [1000, 500, 3750, 4500], (1500, 2500))):
            with self.subTest(face=face):
                i = self.plan(face=face, at=at).items[0]
                self.assertEqual([round(v) for v in i.area.bounds], at); self.assertFalse(i.area.contains(Point(free)))

    def test_wrong_settings(self):
        base = dict(model=['base_unit'])
        for text, change in (('left needs its own model', dict(left=['base_unit'])), ('cannot have above', dict(right=dict(model=['base_unit'], above=['wall_unit'], overhang=300))), ('overhang must be', dict(right=base | dict(overhang=900))),
                             ('corner must be from 650', dict(corner=500)), ('corner must be from 750', dict(corner=700, right=base | dict(depth=700))), ('tall_depth must be', dict(tall_depth=100)), ('depth must be', dict(right=base | dict(depth=200))), ('splashback must be', dict(splashback=900)), ('depth must be', dict(depth=200)), ('too small for its corners', dict(at=[150, 150, 1750, 2900])), ('left: above is wider', dict(left=base | dict(above=['wall_unit', 'wall_unit']))), ('higher than the ceiling', dict(left=dict(model=[dict(unit='tall_unit', height=2700)])))):
            with self.subTest(text=text), self.assertRaisesRegex(model.PlanError, text): self.plan(**change)
        with self.assertRaisesRegex(model.PlanError, 'needs a list of units'): self.plan(drop=('fronts', 'above', 'splashback'), model='sink_unit')
        with self.assertRaisesRegex(model.PlanError, 'corner is for a run with'): self.plan(drop=('left', 'right'), corner=900)
        self.assertIn('stretched', ' '.join(self.plan(at=[150, 150, 4150, 3700]).warnings))

    def test_splashback_and_window(self):
        raw = model.read_yaml(EXAMPLE.read_text(encoding='utf-8')); raw['windows'].append(dict(at=[1500, 0, 2500, 150], sill=1100))
        self.assertIn('covers part of a window', ' '.join(model.parse(raw, EXAMPLE).warnings))
        raw['items'][0]['splashback'] = 150
        self.assertEqual(model.parse(raw, EXAMPLE).warnings, [])

    def test_drawing_comes_back(self):
        with tempfile.TemporaryDirectory() as folder:
            m = self.plan(corner=700, at=[150, 150, 4250, 2950]); cad.draw(m, Path(folder), 'kitchen')
            back = dxf.read(next(Path(folder).glob('*.dxf'))).items[0].extra
        o = model.read_yaml('{' + back.lstrip(', ') + '}'); again = self.plan(drop=('model', 'above', 'left', 'right', 'splashback', 'fronts'), at=[150, 150, 4250, 2950], **o).items[0]
        for k in ('units', 'above', 'left', 'right', 'corner', 'splashback'): self.assertEqual(json.dumps(again.opts[k]).replace('{}', ''), json.dumps(m.items[0].opts[k]).replace('{}', ''))

    def test_depths(self):
        """A slim side, and tall cabinets that stand out from the rest."""
        raw = model.read_yaml(EXAMPLE.read_text(encoding='utf-8'))['items'][0]
        m = self.plan(right=raw['right'] | dict(depth=420), tall_depth=700, at=[150, 150, 3970, 2900]); i = m.items[0]; q = {k['side']: k for k in cabinets.legs(i.w, i.l, i.opts)}
        self.assertEqual(m.warnings, []); self.assertEqual([(round(k['w']), k['l'], k['tall']) for k in q.values()], [(2400, 600, 700), (2100, 600, 700), (2100, 420, 700)])
        self.assertTrue(i.area.contains(Point(840, 2500)) and not i.area.contains(Point(840, 1200)))      # beside the fridge, and beside the drawers
        self.assertTrue(i.area.contains(Point(3300, 2500)) and not i.area.contains(Point(3200, 2500)))
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(m, Path(folder), 'kitchen'); back = model.read_yaml('{' + dxf.read(next(Path(folder).glob('*.dxf'))).items[0].extra.lstrip(', ') + '}')
        self.assertEqual((back['tall_depth'], back['right']['depth']), (700, 420))

    def test_strange_notes_are_left_out(self):
        good = dict(model='base_unit-sink_unit')
        self.assertEqual(cabinets.noted('DraftTour ' + json.dumps(good), LIBRARY), ', model: [base_unit, sink_unit]')
        for bad in ('', 'x', '[]', '{"model":"base_unit]}, evil: ["}', json.dumps(good | dict(evil=1)), json.dumps(good | dict(left='x')), json.dumps(good | dict(depth='1}'))): self.assertEqual(cabinets.noted('DraftTour ' + bad, LIBRARY), '')

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to draw the cabinets')
    def test_drawn(self):
        """Both languages agree on the outline, and the worktop covers it in one piece, without the tall cabinets and the sink."""
        js = """const T=require('./drafttour/vendor/three.min.js'),{buildThings,cabinetRing,cabinetJoinery}=require('./drafttour/viewer/things.js'),q=JSON.parse(require('fs').readFileSync(0)),out=[];
          for(const {plan,models} of q){const i=plan.items[0],all=new T.Box3(),stone=new Set();let area=0,bad=0;
            for(const t of buildThings(T,{...plan,items:[i]},models)){const g=t.geo.clone().applyMatrix4(t.matrix);g.computeBoundingBox();all.union(g.boundingBox);
              const p=g.attributes.position,n=g.attributes.normal,x=g.index.array;if(t.p.n!==p.count)bad++;
              if(t.p.dye==='stone'){stone.add(t.name);const a=new T.Vector3(),b=new T.Vector3(),c=new T.Vector3(),m=new T.Vector3();
                for(let k=0;k<x.length;k+=3){a.fromBufferAttribute(p,x[k]);b.fromBufferAttribute(p,x[k+1]);c.fromBufferAttribute(p,x[k+2]);m.fromBufferAttribute(n,x[k]);const w=b.clone().sub(a).cross(c.clone().sub(a)).multiplyScalar(.5);if(w.dot(m)<=0)bad++;if(m.y>.9&&Math.abs(a.y-.9)<1e-4)area+=w.length();}}}
            out.push({ring:cabinetRing(i),min:all.min.toArray(),max:all.max.toArray(),stone:stone.size,area,bad});}
          console.log(JSON.stringify(out))"""
        plans = [self.plan(), self.plan(corner=900, at=[150, 150, 4650, 3150]), self.plan(drop=('right',), at=[150, 150, 3200, 2900]), self.plan(drop=('left',), at=[150, 150, 3500, 2900]), self.plan(face='left', at=[1000, 500, 3750, 4500]), self.plan(at=[150, 150, 3970, 2900], tall_depth=700, right=dict(model=['drawer_unit', 'oven_unit', dict(unit='base_unit', width=900)], overhang=300, depth=420), handles='channel', plinth=150)]
        for m, got in zip(plans, node(js, [dict(plan=web.data(m), models=models.used([m])) for m in plans]), strict=True):
            i = m.items[0]; ring = cabinets.ring(i.w, i.l, i.opts)
            with self.subTest(at=i.at, turn=i.turn):
                for a, b in zip(ring, got['ring'], strict=True): self.assertAlmostEqual(math.dist(a, b), 0, delta=.2)
                self.assertEqual((got['stone'], got['bad']), (2, 0))                     # one worktop and one splashback, every face turned outward
                tall = 1300 * i.opts.get('tall_depth', 600) if 'left' in i.opts else 0
                self.assertAlmostEqual(got['area'], (Polygon(ring).area - tall - 640 * 370) / 1e6, delta=.02)
                x0, d0, x1, d1 = i.area.bounds
                for a, b in zip((got['min'][0], got['min'][2], got['max'][0], got['max'][2]), (x0, d0, x1, d1)): self.assertAlmostEqual(a, b / 1000, delta=.012)

"""Kitchen cabinets with a size of their own."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from drafttour import cabinets, cad, dxf, model, models, web

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / 'examples/fitted-kitchen.yaml'


class Cabinets(unittest.TestCase):
    def plan(self, **change):
        raw = model.read_yaml(EXAMPLE.read_text(encoding='utf-8'))
        raw['items'][0] |= change
        return model.parse(raw, EXAMPLE)

    def test_example(self):
        m = self.plan(); i = m.items[0]
        self.assertEqual(m.warnings, [])
        self.assertEqual(i.opts['units'][:3], [['fridge', 700, {'height': 2650}], ['tall_oven', 600, {'height': 2650}], ['base_unit', 450, {}]])
        self.assertEqual(set(models.used([m])), {'fridge', 'tall_oven', 'sink_unit', 'oven_unit', 'cooker_hood'})     # a cabinet needs no model
        self.assertEqual(web.data(m)['items'][0]['fronts']['wall'], '#efe9dd')

    def test_wrong_settings(self):
        for text, change in (('from 150 to 1200', dict(model=[dict(unit='base_unit', width=90)])), ('cannot have height', dict(model=[dict(unit='base_unit', height=900)])),
                             ('cannot have doors', dict(model=[dict(unit='drawer_unit', doors=2)])), ('whole number', dict(model=[dict(unit='base_unit', doors=1.5)])),
                             ('4 doors need', dict(model=[dict(unit='base_unit', width=300, doors=4)])), ('needs its name', dict(model=[dict(width=450)])), ('no model "cooker"', dict(model=[dict(unit='cooker')])), ('from 390 to 900', dict(model=[dict(unit='sink_unit', width=2000)])),
                             ('higher than the ceiling', dict(model=[dict(unit='tall_unit', height=2700)], above=None)), ('from 2220', dict(model=[dict(unit='tall_oven', height=2000)], above=None)),
                             ('fronts needs', dict(fronts=dict(door='#ffffff'))), ('needs a colour', dict(fronts=dict(base='red')))):
            with self.subTest(text=text), self.assertRaisesRegex(model.PlanError, text): self.plan(**change)

    def test_drawing_comes_back(self):
        """The DXF names every unit with its size, so that importing it gives the same run."""
        with tempfile.TemporaryDirectory() as folder:
            m = self.plan(); cad.draw(m, Path(folder), 'kitchen')
            text = str([i.extra for i in dxf.read(next(Path(folder).glob('*.dxf'))).items])
        for u in m.items[0].opts['units'] + m.items[0].opts['above']:
            if len(u) > 2: self.assertIn(cabinets.written(cabinets.label(u).lower())[1], text)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to draw the cabinets')
    def test_drawn_to_size(self):
        m = self.plan()
        js = """const T=require('./drafttour/vendor/three.min.js'),{buildThings,cabinetBoxes}=require('./drafttour/viewer/things.js'),q=JSON.parse(require('fs').readFileSync(0));
          const all=new T.Box3(),colours={};for(const t of buildThings(T,q.plan,q.models)){const g=t.geo.clone().applyMatrix4(t.matrix);g.computeBoundingBox();all.union(g.boundingBox);if(t.p.dye)(colours[t.name.split(' ')[0]]||=new Set()).add(t.p.c);}
          const bad=[];for(const name of ['base_unit','drawer_unit','tall_unit','wall_unit','cupboard'])for(const w of [150,450,501,1200])for(const h of name==='wall_unit'?[300,1500]:name==='tall_unit'?[1800,2220,2300,3600]:name==='cupboard'?[40,430,900]:[0])for(const fronts of [undefined,1,4]){if(fronts*100>w&&name!=='drawer_unit')continue;
            const l=name==='wall_unit'?350:600,top=h||900;let high=0;for(const [,a,b,c,d,e,f] of cabinetBoxes({name,w,h,l,fronts})){high=Math.max(high,d);if(!(a<b&&c<d&&e<f&&a>=-w/2-.01&&b<=w/2+.01&&c>=-4&&d<=top+.01&&e>=-l/2-.01&&f<=l/2+.01))bad.push([name,w,h,fronts,a,b,c,d,e,f]);}
            if(Math.abs(high-top)>.01)bad.push([name,w,h,'reaches',high]);}
          console.log(JSON.stringify({min:all.min.toArray(),max:all.max.toArray(),bad:bad.slice(0,5),colours:Object.fromEntries(Object.entries(colours).map(([k,v])=>[k,[...v]]))}))"""
        r = subprocess.run(['node', '-e', js], input=json.dumps(dict(plan=web.data(m), models=models.used([m]))), capture_output=True, text=True, encoding='utf-8', cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        got = json.loads(r.stdout.splitlines()[-1])
        self.assertEqual(got['bad'], [])
        for a, b in zip(got['min'] + got['max'], (.15, 0, .15, 4.7, 2.65, .75)): self.assertAlmostEqual(a, b, delta=.012)
        self.assertEqual(got['colours']['wall_unit'], ['#efe9dd']); self.assertEqual(got['colours']['cupboard'], ['#b9ad94'])
        self.assertEqual(set(got['colours']['oven_unit']), {'#b9ad94', '#f4f1ea'})

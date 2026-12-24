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

    def test_made_with(self):
        """Hobs, hood, glass, shelves and the black fridge: what is allowed, and that a drawing keeps them."""
        path = ROOT / 'examples/kitchen-details.yaml'; m = model.parse(model.read_yaml(path.read_text(encoding='utf-8')), path); o = m.items[0].opts
        self.assertEqual(m.warnings, [])
        self.assertEqual({u[2]['with'] for q in (o['units'], o['above'], o['left']['units']) for u in q if len(u) > 2 and 'with' in u[2]}, {k for v in cabinets.WITH.values() for k in v} - {'induction_hob', 'black_bottom_freezer', 'framed_glass', 'black_oven', *cabinets.INSIDE})
        self.assertEqual(set(models.used([m])), {'tall_oven', 'sink_unit', 'dishwasher'})      # the black fridge needs no model
        for name, options in cabinets.WITH.items():
            for extra in options: self.assertEqual(cabinets.written(cabinets.label([name, 700, {'with': extra}]).lower()), (name, f'{{unit: {name}, width: 700, with: {extra}}}'))
        for text, unit in (('with must be gas_hob or induction_hob', dict(unit='base_unit', **{'with': 'hood'})), ('hob needs a width of 500', dict(unit='base_unit', width=450, **{'with': 'gas_hob'})), ('cannot have with', dict(unit='sink_unit', **{'with': 'gas_hob'})),
                           ('cannot have doors', dict(unit='wall_unit', doors=2, **{'with': 'open_shelves'}))):
            with self.subTest(text=text), self.assertRaisesRegex(model.PlanError, text): self.plan(model=[unit], above=None)

    def test_joinery_details(self):
        """Drawers above doors, a niche, boards, framed glass and black ovens: what is allowed, and that a drawing keeps them."""
        path = ROOT / 'examples/framed-kitchen.yaml'; m = model.parse(model.read_yaml(path.read_text(encoding='utf-8')), path); o = m.items[0].opts
        self.assertEqual(m.warnings, []); self.assertEqual(set(models.used([m])), {'tall_oven', 'sink_unit'})      # boards need no model
        self.assertEqual((o['units'][0], o['units'][-1], o['above'][0][2]), (['base_unit', 900, {'drawers': 2}], ['filler', 50, {}], {'height': 1000, 'niche': 250, 'with': 'framed_glass'}))
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(m, Path(folder), 'kitchen'); text = str([i.extra for i in dxf.read(next(Path(folder).glob('*.dxf'))).items])
        for u in o['units'] + o['above'] + o['left']['units'] + o['left']['above']:
            if len(u) > 2: self.assertIn(cabinets.written(cabinets.label(u).lower())[1], text)
        for text, change in (('from 10 to 150', dict(model=[dict(unit='filler', width=300)])), ('wall_filler belongs in above', dict(model=['wall_filler'], above=None)), ('side_panel belongs in model', dict(model=['base_unit'], above=['side_panel'])),
                             ('from 1 to 2', dict(model=[dict(unit='base_unit', drawers=3)], above=None)), ('leaves less than 250', dict(model=['base_unit'], above=[dict(unit='wall_unit', niche=500)])), ('cannot have niche', dict(model=['base_unit'], above=[dict(unit='wall_unit', niche=200, **{'with': 'hood'})])),
                             ('top_panel must be from 10 to 400', dict(top_panel=5)), ('higher than the ceiling', dict(top_panel=400))):
            with self.subTest(text=text), self.assertRaisesRegex(model.PlanError, text): self.plan(**change)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to draw the cabinets')
    def test_joinery_is_drawn(self):
        """Every piece stays inside its cabinet, the niche is open, and only a black oven is black."""
        js = """const T=require('./drafttour/vendor/three.min.js'),{buildThings,cabinetBoxes}=require('./drafttour/viewer/things.js'),models=JSON.parse(require('fs').readFileSync(0)),bad=[];
          for(const [name,more,h,l,top] of [['base_unit',{drawers:1},0,600,900],['base_unit',{drawers:2},0,600,900],['filler',{},0,600,900],['side_panel',{cap:90},2300,600,2390],['wall_filler',{cap:90},720,350,810],['wall_unit',{niche:200,with:'framed_glass'},900,350,900],['wall_unit',{niche:200,cap:90,lights:true},900,350,990],['wall_unit',{with:'framed_glass'},720,350,720]])
            for(const w of name.startsWith('base')||name==='wall_unit'?[150,600,1200]:[10,50,150])for(const look of [{},{bare:true,plinth:180}]){let high=0;for(const [mat,a,b,c,d,e,f] of cabinetBoxes({name,w,h,l,...more,...look})){high=Math.max(high,d);if(!(a<b&&c<d&&e<f&&a>=-w/2-.01&&b<=w/2+.01&&c>=-8&&e>=-l/2-.01&&f<=l/2+.01))bad.push([name,w,mat,a,b,c,d,e,f]);
              if(more.niche&&c<more.niche-5&&d>19&&f>0&&b-a>20&&mat!=='glow')bad.push(['closed niche',w,mat,a,b,c,d,e,f]);}if(Math.abs(high-top)>.01)bad.push([name,w,'reaches',high]);}
          const oven=(made,handles)=>buildThings(T,{items:[{type:'kitchen',units:[['tall_oven',600,made],['oven_unit',600,made.with?made:undefined]],w:1200,l:600,x:0,d:0,turn:0,handles}]},models).map(t=>t.p).filter(p=>p.m>0&&p.c==='#b9bbbd').length;
          console.log(JSON.stringify({bad:bad.slice(0,4),steel:[oven({}),oven({},'channel'),oven({with:'black_oven'}),oven({with:'black_oven'},'channel')].map(n=>n>0)}))"""
        r = subprocess.run(['node', '-e', js], input=json.dumps(models.used([self.plan(model=['tall_oven', 'oven_unit'], above=None)])), capture_output=True, text=True, encoding='utf-8', cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stderr[-800:]); self.assertEqual(json.loads(r.stdout), dict(bad=[], steel=[True, True, False, False]))

    def test_finish_settings(self):
        for text, change in (('handles must be one of bar, channel, brass', dict(handles='knob')), ('plinth must be from 60 to 200', dict(plinth=300)), ('under_lights must be true', dict(under_lights='yes')), ('wood must be true', dict(wood='oak')), ('tall_depth is for a run with', dict(tall_depth=650))):
            with self.subTest(text=text), self.assertRaisesRegex(model.PlanError, text): self.plan(**change)
        with self.assertRaisesRegex(model.PlanError, 'plinth is for a list of units'): model.parse(dict(name='x', outline=[[0, 0], [4000, 0], [4000, 4000], [0, 4000]], walls=[[0, 0, 4000, 100]], rooms=[dict(name='Room', rects=[[0, 100, 4000, 4000]])], items=[dict(type='kitchen', at=[0, 0, 600, 600], plinth=120)]), EXAMPLE)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to draw the cabinets')
    def test_plain_fronts_plinth_and_lights(self):
        """Appliances keep their own parts when the cabinet around them is drawn, and every wall cabinet gets a lamp under it."""
        js = """const T=require('./drafttour/vendor/three.min.js'),{buildThings,cabinetBoxes,cabinetLights}=require('./drafttour/viewer/things.js'),{plan,models}=JSON.parse(require('fs').readFileSync(0)),look={bare:true,plinth:180,lights:true},bad=[];
          for(const [name,h,l] of [['base_unit',0,600],['drawer_unit',0,600],['sink_unit',0,600],['oven_unit',0,600],['dishwasher',0,600],['tall_oven',2220,600],['tall_unit',2400,600],['wall_unit',720,350]])for(const w of [400,600,900])for(const [mat,a,b,c,d,e,f] of cabinetBoxes({name,w,h,l,...look}))
            if(!(a<b&&c<d&&e<f&&a>=-w/2-.01&&b<=w/2+.01&&c>=-8&&d<=(h||900)+.01&&e>=-l/2-.01&&f<=l/2+.01)||mat==='black'||mat==='char'&&name!=='wall_unit'&&c<180)bad.push([name,w,mat,a,b,c,d,e,f]);
          const run=turn=>({type:'kitchen',units:[['sink_unit',800],['oven_unit',600],['tall_oven',600]],above:[['wall_unit',800],['wall_unit',600]],w:2000,l:600,x:2000,d:3000,turn,handles:'channel',under_lights:true,fronts:{plinth:'#123456'}});
          const things=buildThings(T,{items:[run(0)]},models),steel=things.filter(t=>t.name.includes('appliance')).map(t=>t.p.c),count=things.filter(t=>t.p.n!==t.geo.attributes.position.count||Math.max(...t.geo.index.array)>=t.p.n).length;
          const off=things.filter(t=>t.name.includes('appliance')&&t.p.c==='#1b1b1c').map(t=>{t.geo.computeBoundingBox();return t.geo.boundingBox.min.y}),plinths=new Set(things.filter(t=>t.p.dye==='plinth').map(t=>t.p.c));
          console.log(JSON.stringify({bad:bad.slice(0,4),steel:steel.includes('#b9bbbd')&&!steel.includes('#3b3a38'),count,off,plinths:[...plinths],lights:[0,1].map(t=>cabinetLights(T,[run(t)],models).map(l=>[...l.p,l.w])),none:cabinetLights(T,[{...run(0),under_lights:false}],models).length}))"""
        m = self.plan(model=['sink_unit', 'oven_unit', 'tall_oven'], above=['wall_unit'])
        r = subprocess.run(['node', '-e', js], input=json.dumps(dict(plan={}, models=models.used([m]))), capture_output=True, text=True, encoding='utf-8', cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stderr[-800:]); got = json.loads(r.stdout)
        self.assertEqual((got['bad'], got['count'], got['plinths'], got['none'], got['steel']), ([], 0, ['#123456'], 0, True))
        self.assertEqual(len(got['off']), 3); self.assertGreater(min(got['off']), .5)      # the drain and the knobs stay, the bars and the plinth go
        for a, b in zip([v for l in got['lights'][0] for v in l], (1.4, 1.489, 2.998, .78, 2.1, 1.489, 2.998, .58)): self.assertAlmostEqual(a, b, delta=.002)
        for a, b in zip(got['lights'][1][0], (1.998, 1.489, 3.6, .78)): self.assertAlmostEqual(a, b, delta=.002)      # turned to face right

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to draw the cabinets')
    def test_pieces_stay_in_their_place(self):
        js = """const T=require('./drafttour/vendor/three.min.js'),{buildThings,cabinetBoxes}=require('./drafttour/viewer/things.js'),bad=[];
          for(const [name,extra,l,top,out] of [['base_unit','gas_hob',600,946,0],['drawer_unit','gas_hob',600,946,0],['base_unit','induction_hob',600,907.2,0],['wall_unit','glass_doors',350,0,0],['wall_unit','open_shelves',350,0,0],['wall_unit','hood',350,0,25],['fridge','black_doors',699,1800,0],['fridge','black_bottom_freezer',699,1800,0]])
            for(const w of [500,600,900,1200])for(const h of name==='wall_unit'?[300,720,1500]:[name==='fridge'?1800:0]){let high=0;for(const [mat,a,b,c,d,e,f] of cabinetBoxes({name,w,h,l,with:extra})){high=Math.max(high,d);if(!(a<b&&c<d&&e<f&&a>=-w/2-.01&&b<=w/2+.01&&c>=-4&&e>=-l/2-.01&&f<=l/2+out+.01))bad.push([extra,w,h,mat,a,b,c,d,e,f]);}if(Math.abs(high-(top||h))>.01)bad.push([extra,w,h,'reaches',high]);}
          const item=(units,above)=>({type:'kitchen',units,above,w:900,l:600,x:0,d:0,turn:0}),make=(...q)=>buildThings(T,{items:[item(...q)]},{});
          const glass=make([['base_unit',900,{}]],[['wall_unit',900,{with:'glass_doors'}]]).filter(t=>t.p.clear),built=new T.Box3();for(const t of make([['fridge',900,{with:'black_doors',height:2400}]])){const g=t.geo.clone().applyMatrix4(t.matrix);g.computeBoundingBox();built.union(g.boundingBox);if(t.p.n!==g.attributes.position.count||Math.max(...g.index.array)>=t.p.n)bad.push(t.name);}
          console.log(JSON.stringify({bad:bad.slice(0,4),glass:glass.length,built:[...built.min.toArray(),...built.max.toArray()]}))"""
        r = subprocess.run(['node', '-e', js], capture_output=True, text=True, encoding='utf-8', cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stderr[-800:]); got = json.loads(r.stdout)
        self.assertEqual((got['bad'], got['glass']), ([], 1))
        for a, b in zip(got['built'], (-.45, 0, -.3, .45, 2.4, .3)): self.assertAlmostEqual(a, b, delta=.021)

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

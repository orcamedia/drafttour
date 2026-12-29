"""What a piece of furniture is made of, cloth, wood or stone: what a plan may say, that it is laid on at its real size, and that the tour, the pictures and the 3D file have it."""
import json
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from drafttour import bake, cabinetlist, glb, joinery, model, models, photofinish, render, web

ROOT = Path(__file__).resolve().parents[1]
ROOM = dict(name='Made up', outline=[[0, 0], [8000, 0], [8000, 4000], [0, 4000]], walls=[[0, 0, 8000, 150]], rooms=[dict(name='Room', rects=[[150, 150, 7850, 3850]])])
DRAWN, LIBRARY = dict(type='sofa', at=[1000, 1000, 3000, 1900]), dict(type='sofa', model='sofa_2', at=[4000, 2500, 7000, 3450])      # the second one is stretched to 3 m
NODE = shutil.which('node') or bake.NODE


def room(*items):
    return model.parse(dict(ROOM, items=list(items)), ROOT / 'plan.yaml')


class Fabrics(unittest.TestCase):
    def test_cloth_is_cut_up_for_calculated_light(self):
        """Light is known at corners only: a mattress gets enough of them, and stays the same shape. Wood keeps its own."""
        js = """const T=require('%s/drafttour/vendor/three.min.js'),{finerCloth}=require('%s/drafttour/viewer/things.js'),box=new T.BoxGeometry(2,.2,1.5),sum=g=>{let area=0,most=0;const p=g.attributes.position,i=g.index.array,at=k=>new T.Vector3().fromBufferAttribute(p,i[k]);
          for(let n=0;n<i.length;n+=3){const [a,b,c]=[at(n),at(n+1),at(n+2)];most=Math.max(most,a.distanceTo(b),b.distanceTo(c),c.distanceTo(a));area+=b.sub(a).cross(c.sub(a)).length()/2;}return [area,most];};
          const q=finerCloth(T,{geo:box,p:{dye:'linen',n:24}});console.log(JSON.stringify([sum(box)[0],...sum(q.geo),q.p.n===q.geo.attributes.position.count,finerCloth(T,{geo:box,p:{dye:'oak',n:24}}).geo===box]));""" % ((ROOT.as_posix(),) * 2)
        run = subprocess.run([NODE, '-e', js], capture_output=True, text=True, encoding='utf-8'); self.assertEqual(run.returncode, 0, run.stderr[-500:]); before, after, most, counted, wood = json.loads(run.stdout)
        self.assertAlmostEqual(before, after, 4); self.assertLessEqual(most, .12); self.assertTrue(counted and wood)
        self.assertIsNotNone(bake.clean('const LIGHT={"key":"0123456789abcdef","top":4,"n":1,"m":2,"fine":1};')[0])

    def test_bedding_is_shown_as_linen(self):
        """Cushions and sheets with the faint cotton of the library get the photo of linen, and its picture goes along only then."""
        cotton = dict(dye='linen', map='a picture', tone=1)
        for prim, is_plain in ((cotton, True), (dict(cotton, dye='white'), True), (dict(cotton, bump='relief'), False), (dict(dye='linen'), False), (dict(cotton, dye='oak'), False), (dict(cotton, shade=1), False)):
            with self.subTest(prim=prim):
                self.assertEqual(web.plain_cloth({'a': dict(prims=[prim])}), is_plain)
                js = f"console.log(require({json.dumps((ROOT / 'drafttour/viewer/things.js').as_posix())}).plainCloth({json.dumps(prim)}))"
                self.assertEqual(subprocess.run([NODE, '-e', js], capture_output=True, text=True, encoding='utf-8').stdout.strip(), 'true' if is_plain else 'false')      # the tour asks the same

    def test_what_a_plan_may_say(self):
        self.assertEqual(photofinish.FABRICS, ['woven_linen', 'boucle', 'saddle_leather', 'wicker', 'loop_rug'])
        m = room(dict(DRAWN, finishes=dict(fabric='boucle', leather='saddle_leather'), colors=dict(leather='#30506a')), dict(LIBRARY, finishes=dict(part2='wicker')), LIBRARY)
        first, second, plain = web.data(m, m.floors)['items']
        self.assertEqual(first['cloth'], dict(fabric=dict(kind='boucle', color=photofinish.KINDS['boucle']['color'], scale=photofinish.KINDS['boucle']['size'], rotation=0),
                                              leather=dict(kind='saddle_leather', color='#30506a', scale=.4, rotation=0)))      # a colour of its own goes first
        self.assertEqual(second['cloth']['part2']['kind'], 'wicker')
        self.assertFalse({'cloth', 'finishes'} & set(plain) | {'finishes'} & set(first))
        self.assertEqual(photofinish.used(web.whole(m)['floors']), {'boucle', 'saddle_leather', 'wicker'})
        for item, said in ((dict(DRAWN, finishes=dict(velvet='boucle')), 'unknown material "velvet"'), (dict(DRAWN, finishes=dict(part1='boucle')), 'unknown material "part1"'),
                           (dict(DRAWN, finishes=dict(fabric='herringbone')), 'fabric must be one of woven_linen'), (dict(DRAWN, finishes=dict(fabric=['boucle'])), 'fabric must be one of'),
                           (dict(DRAWN, finishes='boucle'), 'needs one for each material'), (dict(DRAWN, finishes={}), 'needs one for each material'),
                           (dict(type='kitchen', at=[1000, 200, 2200, 800], model=['base_unit', 'base_unit'], finishes=dict(char='boucle')), 'finishes of cabinets are for'),
                           (dict(type='kitchen', at=[1000, 200, 2200, 800], model=['base_unit', 'base_unit'], finishes=dict(base='boucle')), 'base must be one of oak_planks')):
            with self.subTest(item=item), self.assertRaisesRegex(model.PlanError, re.escape(said)): room(item)

    @unittest.skipUnless(NODE, 'Node is needed')
    def test_laid_on_at_its_real_size(self):
        """Along every triangle of a covered part a metre is a metre of cloth, seen from its side, also when the piece is stretched or mirrored. The other parts stay as they are."""
        m = room(dict(LIBRARY, finishes=dict(fabric='boucle')), dict(LIBRARY, at=[1000, 2500, 3000, 3450], flipped=True, finishes=dict(fabric='boucle')), dict(DRAWN, finishes=dict(fabric='woven_linen')))
        script = """const V=process.argv[1],T=require(V+'/vendor/three.min.js'),build=require(V+'/viewer/scene.js'),{ownItems,buildThings,layCloth}=require(V+'/viewer/things.js');
const {floor,models}=JSON.parse(require('fs').readFileSync(0,'utf8')),things=buildThings(T,floor,models),bare=buildThings(T,{...floor,items:floor.items.map(({cloth,...i})=>i)},models);let worst=0,turned=0,count=0,parts=0;
const check=geo=>{const g=geo.index?geo.toNonIndexed():geo,{position:p,normal:n,uv}=g.attributes,v=(i)=>new T.Vector3().fromBufferAttribute(p,i),q=i=>new T.Vector2().fromBufferAttribute(uv,i);parts++;
  for(let i=0;i<p.count;i+=3){const a=v(i),b=v(i+1),c=v(i+2),e=b.clone().sub(a),f=c.clone().sub(a),x=e.clone().cross(f),area=x.length();if(area<1e-7) continue;
    const s=q(i+1).sub(q(i)),t=q(i+2).sub(q(i)),flat=s.x*t.y-s.y*t.x,most=Math.max(Math.abs(x.x),Math.abs(x.y),Math.abs(x.z));count++;
    const N=new T.Vector3().fromBufferAttribute(n,i).add(new T.Vector3().fromBufferAttribute(n,i+1)).add(new T.Vector3().fromBufferAttribute(n,i+2));
    if(Math.abs(flat)>1e-7&&Math.sign(flat)!==Math.sign(x.dot(N))) turned++;                       // the cloth is never seen from behind
    if(Math.abs(flat)>area*1.0001) worst=9;if(s.length()>e.length()*1.0001) worst=9;worst=Math.max(worst,most/area>.98?Math.abs(Math.abs(flat)/area-1):0);}};
for(const t of things) if(t.p.cloth) check(t.geo.clone().applyMatrix4(new T.Matrix4().makeScale(...new T.Vector3().setFromMatrixScale(t.matrix).toArray())));
const s=build(T,{...floor,items:ownItems(floor.items,floor.doors,floor.doorH,floor.palette)}),drawn=s.parts.filter(p=>s.MATS[p.mat].cloth);for(const p of drawn){const n=p.geo.attributes.position.count;check(layCloth(T,p.geo));if(p.geo.attributes.position.count!==n) worst=9;}
console.log(JSON.stringify({worst,turned,count,parts,drawn:[...new Set([...s.parts,...s.panels].filter(p=>s.MATS[p.mat]?.cloth).map(p=>p.mat))],
  corners:things.every(t=>t.p.n===t.geo.attributes.position.count),same:things.every((t,k)=>t.geo.index.count===bare[k].geo.index.count&&(t.p.cloth?!t.p.map:t.geo===t.geo&&t.p.mean===bare[k].p.mean)),
  left:things.filter(t=>t.p.dye==='fabric'&&!t.p.cloth).length}));"""
        run = subprocess.run([NODE, '-e', script, (ROOT / 'drafttour').as_posix()], input=json.dumps(dict(floor=json.loads(json.dumps(web.data(m, m.floors))), models=models.used(m.floors))), capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(run.returncode, 0, run.stderr[-800:])
        got = json.loads(run.stdout)
        self.assertLess(got['worst'], .05); self.assertEqual(got['turned'], 0); self.assertGreater(got['count'], 1000)
        self.assertEqual(got['drawn'], [f"fabric woven_linen {photofinish.KINDS['woven_linen']['color']}"])
        self.assertEqual((got['corners'], got['same'], got['left']), (True, True, 0))      # the light has one value for each corner

    @unittest.skipUnless(NODE, 'Node is needed')
    def test_grain_runs_along_every_board(self):
        """A top, a leg and a board, also of a piece that stands at an angle: a step along the longest side is a step along the grain, which goes across the picture."""
        m = room(dict(type='desk', at=[1000, 1000, 2400, 1700], finishes=dict(oak='walnut_veneer')), dict(type='desk', at=[3000, 1000, 4400, 1700], angle=30, finishes=dict(oak='walnut_veneer')),
                 dict(type='table', model='arc_dining_table', at=[6000, 2500], finishes=dict(oak='oak_planks')))
        self.assertEqual([i['cloth']['oak'].get('grain') for i in web.data(m, m.floors)['items']], [1, 1, 1])
        script = """const V=process.argv[1],T=require(V+'/vendor/three.min.js'),build=require(V+'/viewer/scene.js'),{ownItems,buildThings,layCloth,panelShape}=require(V+'/viewer/things.js');
const {floor,models}=JSON.parse(require('fs').readFileSync(0,'utf8')),out={};
// boards made up here: 2 m along x, along y and along z, each turned on the plan
for(const [name,size] of [['x',[2,.1,.2]],['y',[.1,2,.12]],['z',[.2,.1,2]]]) for(const turn of [0,30,-40,90]){
  const geo=new T.BoxGeometry(...size).rotateY(turn*Math.PI/180).toNonIndexed(),{position:p,uv}=layCloth(T,geo,undefined,1).attributes;let wide=0,high=0,lost=0;
  for(let i=0;i<p.count;i+=3) for(const [a,b] of [[0,1],[1,2],[2,0]]){const d=new T.Vector3().fromBufferAttribute(p,i+a).distanceTo(new T.Vector3().fromBufferAttribute(p,i+b)),u=Math.abs(uv.getX(i+a)-uv.getX(i+b)),v=Math.abs(uv.getY(i+a)-uv.getY(i+b));
    wide=Math.max(wide,u);high=Math.max(high,v);lost=Math.max(lost,Math.abs(Math.hypot(u,v)-d));}
  out[name+turn]=[wide,high,lost];}
const s=build(T,{...floor,items:ownItems(floor.items,floor.doors,floor.doorH,floor.palette)}),at=(x0,x1)=>{const list=s.panels.filter(p=>s.MATS[p.mat]?.cloth&&p.o[0]>x0&&p.o[0]<x1),{uv}=layCloth(T,panelShape(T,list),undefined,1).attributes;const U=[];
  for(let i=0;i<uv.count;i+=3){const l=[0,1,2].map(k=>uv.getX(i+k));U.push(Math.max(...l)-Math.min(...l));}return [list.length,Math.max(...U)];};
out.desk=at(.8,2.6);out.turned=at(2.8,4.6);
out.table=buildThings(T,floor,models).filter(t=>t.p.cloth).length;console.log(JSON.stringify(out));"""
        run = subprocess.run([NODE, '-e', script, (ROOT / 'drafttour').as_posix()], input=json.dumps(dict(floor=json.loads(json.dumps(web.data(m, m.floors))), models=models.used(m.floors))), capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(run.returncode, 0, run.stderr[-800:])
        got = json.loads(run.stdout)
        for name in [a + str(b) for a in 'xyz' for b in (0, 30, -40, 90)]:
            with self.subTest(board=name):
                wide, high, lost = got[name]
                self.assertAlmostEqual(wide, 2, delta=.001); self.assertLess(high, .21); self.assertLess(lost, .001)
        self.assertGreater(got['table'], 0)
        for name in ('desk', 'turned'):
            with self.subTest(piece=name): self.assertGreater(got[name][0], 3); self.assertAlmostEqual(got[name][1], 1.4, delta=.03)

    def test_what_a_kitchen_is_made_of(self):
        run = dict(type='kitchen', at=[1000, 200, 2200, 800], model=['base_unit', 'base_unit'], finishes=dict(base='walnut_veneer', worktop='white_marble'))
        made = lambda **more: web.data(m := room(dict(run, **more)), m.floors)['items'][0]
        item, color = made(splashback=600, fronts=dict(base='#805030')), photofinish.KINDS['white_marble']['color']
        self.assertEqual({k: (q['kind'], q['color'], q.get('grain')) for k, q in item['cloth'].items()}, dict(base=('walnut_veneer', '#805030', 1), worktop=('white_marble', color, None), splashback=('white_marble', color, None)))
        self.assertEqual(item['fronts'], dict(base='#805030', worktop=color, splashback=color))
        self.assertNotIn('splashback', made()['cloth'])
        self.assertNotIn('splashback', made(splashback=600, fronts=dict(splashback='#ffffff'))['cloth'])      # it has a colour of its own
        with tempfile.TemporaryDirectory() as d:
            m = room(run); cabinetlist.write(m, Path(d), 'list', joinery.runs(m))
            said = (Path(d) / 'list.csv').read_text(encoding='utf-8-sig')
        self.assertIn('Walnut veneer #', said); self.assertIn('White marble ' + color, said)

    @unittest.skipUnless(NODE, 'Node is needed')
    def test_kitchen_is_one_slab(self):
        """What it is made of goes on from unit to unit, so a point has one place in it from both sides. Grain stands upright on the fronts, and follows a worktop around the corner."""
        straight = dict(type='kitchen', at=[200, 200, 2000, 800], model=['base_unit', 'drawer_unit', dict(unit='base_unit', width=600)], above=['wall_unit', 'wall_unit', 'wall_unit'], finishes=dict(base='walnut_veneer', wall='oak_planks', worktop='green_marble', plinth='terrazzo'))
        corner = dict(type='kitchen', at=[3000, 200, 5450, 2650], model=['base_unit', 'base_unit', 'base_unit'], left=dict(model=['base_unit', 'base_unit', 'base_unit']), finishes=dict(worktop='oak_planks', base='walnut_veneer'))
        m = room(straight, corner)
        script = """const V=process.argv[1],T=require(V+'/vendor/three.min.js'),{buildThings}=require(V+'/viewer/things.js');
const {floor,models}=JSON.parse(require('fs').readFileSync(0,'utf8')),out={kinds:[],torn:0,joins:0,upright:[0,0],top:[0,0],side:[0,0]},[line,L]=floor.items;
const each=(t,f)=>{const {position:p,uv}=t.geo.attributes,ix=t.geo.index.array,at=i=>new T.Vector3().fromBufferAttribute(p,i).applyMatrix4(t.matrix);for(let k=0;k<ix.length;k+=3){const i=[ix[k],ix[k+1],ix[k+2]],P=i.map(at),n=P[1].clone().sub(P[0]).cross(P[2].clone().sub(P[0])).normalize();f(P,i.map(j=>[uv.getX(j),uv.getY(j)]),n);}};
// how far u, the grain, goes with a step along a way
const along=(P,U,way,to)=>{for(const [a,b] of [[0,1],[1,2],[2,0]]){const d=P[b].clone().sub(P[a]),l=d.length();if(l<.02||Math.abs(d.dot(way))<l*.999)continue;to[Math.abs(Math.abs(U[a][0]-U[b][0])-l)<.002?0:1]++;}};
const X=new T.Vector3(1,0,0),Y=new T.Vector3(0,1,0),Z=new T.Vector3(0,0,1),A=buildThings(T,{items:[line]},models).filter(t=>t.p.cloth),B=buildThings(T,{items:[L]},models).filter(t=>t.p.cloth),seen=new Map();
out.kinds=[...new Set(A.map(t=>t.p.cloth.kind))].sort();
for(const t of A) each(t,(P,U,n)=>{if(t.p.cloth.kind==='green_marble'&&n.y>.99) P.forEach((q,i)=>{const key=[q.x,q.y,q.z].map(v=>Math.round(v*1000)).join(),was=seen.get(key);if(was&&was[0]!==t){out.joins++;out.torn=Math.max(out.torn,Math.hypot(was[1][0]-U[i][0],was[1][1]-U[i][1]));}else seen.set(key,[t,U[i]]);});
  if(t.p.cloth.grain&&n.z>.99) along(P,U,Y,out.upright);});
const front=.801;for(const t of B) each(t,(P,U,n)=>{const z=(P[0].z+P[1].z+P[2].z)/3;if(t.p.cloth.kind==='oak_planks'&&Math.abs(n.y)>.99) z>front?along(P,U,Z,out.side):along(P,U,X,out.top);});
console.log(JSON.stringify(out));"""
        run = subprocess.run([NODE, '-e', script, (ROOT / 'drafttour').as_posix()], input=json.dumps(dict(floor=json.loads(json.dumps(web.data(m, m.floors))), models=models.used(m.floors))), capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(run.returncode, 0, run.stderr[-800:])
        got = json.loads(run.stdout)
        self.assertEqual(got['kinds'], ['green_marble', 'oak_planks', 'terrazzo', 'walnut_veneer'])
        self.assertGreater(got['joins'], 3); self.assertLess(got['torn'], .003)
        for name in ('upright', 'top', 'side'):
            with self.subTest(part=name): self.assertGreater(got[name][0], 3); self.assertEqual(got[name][1], 0)

    def test_what_round_ends_are_made_of(self):
        tv = lambda **p: dict(type='cabinet', at=[1000, 200, 3400, 650], height=420, above_floor=180, parametric=dict(fronts=4, radius=180, top=30, **p))
        made = lambda **p: web.data(m := room(tv(**p)), m.floors)['items'][0]
        color = lambda kind: photofinish.KINDS[kind]['color']
        item = made(finish='walnut_veneer', top_finish='white_marble', top_color='#ffeedd')
        self.assertEqual({k: (q['kind'], q['color']) for k, q in item['cloth'].items()}, dict(body=('walnut_veneer', color('walnut_veneer')), top=('white_marble', '#ffeedd')))
        self.assertEqual((item['parametric']['color'], 'finish' in item['parametric']), (color('walnut_veneer'), False))
        self.assertNotIn('cloth', made())
        for wrong in ('boucle', [], None):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(model.PlanError, 'finish must be one of oak_planks'): made(finish=wrong)
        shelf = dict(type='cabinet', at=[1000, 200, 2200, 580], height=1200, parametric=dict(panel=22, rows=3, columns=3, doors=1, drawers=1, feet=0))
        self.assertIn('cloth', web.data(m := room(dict(shelf, colors=dict(oak='#aa8866'), finishes=dict(oak='walnut_veneer'))), m.floors)['items'][0])      # what the editor offers, the build takes
        with self.assertRaisesRegex(model.PlanError, 'incompatible fields: finishes'): room(dict(tv(), finishes=dict(oak='oak_planks')))

    @unittest.skipUnless(NODE, 'Node is needed')
    def test_grain_goes_around_the_ends(self):
        """On a round cabinet a step along the outline is a step along the grain, on the curve too, and no front starts it anew. In a bookcase the sides stand."""
        m = room(dict(type='cabinet', at=[1000, 1000, 3400, 1450], angle=20, height=420, parametric=dict(fronts=4, radius=180, top=30, finish='walnut_veneer', top_finish='oak_planks')),
                 dict(type='cabinet', at=[4000, 1000, 5200, 1380], height=1200, parametric=dict(panel=22, rows=3, columns=3, doors=0, drawers=0, feet=0), finishes=dict(oak='walnut_veneer')))
        script = """const V=process.argv[1],T=require(V+'/vendor/three.min.js'),build=require(V+'/viewer/scene.js'),{layCloth}=require(V+'/viewer/things.js');
const f=JSON.parse(require('fs').readFileSync(0,'utf8')),s=build(T,f),out={lost:0,torn:0,joins:0,body:0,faces:0,stand:[0,0],lie:[0,0]},seen=new Map(),v=()=>new T.Vector3();
for(const p of s.parts){const c=s.MATS[p.mat].cloth;if(!c)continue;const {position:P,normal:N,uv}=layCloth(T,p.geo,undefined,c.grain).attributes,round=/^(body|top) /.test(p.mat);
  for(let i=0;i<P.count;i+=3){const q=[0,1,2].map(k=>v().fromBufferAttribute(P,i+k)),w=[0,1,2].map(k=>[uv.getX(i+k),uv.getY(i+k)]),n=q[1].clone().sub(q[0]).cross(q[2].clone().sub(q[0])).normalize();
    if(round){out.body++;if(n.dot(v().fromBufferAttribute(N,i))<.9)out.faces++;for(const [a,b] of [[0,1],[1,2],[2,0]])out.lost=Math.max(out.lost,Math.abs(q[a].distanceTo(q[b])-Math.hypot(w[a][0]-w[b][0],w[a][1]-w[b][1])));
      if(/^body/.test(p.mat)&&Math.abs(n.y)<.1)q.forEach((x,k)=>{const key=[x.x,x.y,x.z].map(t=>Math.round(t*1000)).join(),was=seen.get(key);if(was){out.joins++;if(Math.abs(n.dot(was[1]))>.5)out.torn=Math.max(out.torn,Math.abs(was[0][0]-w[k][0]));}else seen.set(key,[w[k],n]);});}
    else if(Math.abs(n.x)>.99||n.z>.99)for(const [a,b] of [[0,1],[1,2],[2,0]]){const d=q[a].clone().sub(q[b]),upright=Math.abs(d.y)>.3&&Math.hypot(d.x,d.z)<.001,flat=Math.abs(d.x)>1&&Math.hypot(d.y,d.z)<.001;if(upright||flat)out[flat?'lie':'stand'][Math.abs(Math.abs(w[a][0]-w[b][0])-d.length())<.001?0:1]++;}}}
console.log(JSON.stringify(out));"""
        run = subprocess.run([NODE, '-e', script, (ROOT / 'drafttour').as_posix()], input=json.dumps(web.data(m, m.floors)), capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(run.returncode, 0, run.stderr[-800:])
        got = json.loads(run.stdout)
        self.assertGreater(got['body'], 200); self.assertGreater(got['joins'], 100); self.assertEqual(got['faces'], 0)
        self.assertLess(got['lost'], .001); self.assertLess(got['torn'], .001)
        for name in ('stand', 'lie'):
            with self.subTest(boards=name): self.assertGreater(got[name][0], 3); self.assertEqual(got[name][1], 0)

    def test_tour_and_light(self):
        with tempfile.TemporaryDirectory() as d:
            page = lambda *items: (web.write(room(*items), Path(d) / 'tour.html'), (Path(d) / 'tour.html').read_text(encoding='utf-8'))[1]
            self.assertNotIn('const PHOTOS=', page(DRAWN, LIBRARY))
            self.assertIn('const PHOTOS={"boucle":', page(DRAWN, dict(LIBRARY, finishes=dict(fabric='boucle'))))
        drawn = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8')
        self.assertEqual(len(re.findall(r'/\*cloth\*/.*?/\*endCloth\*/', drawn, re.S)), 3)
        self.assertNotIn('.cloth', re.sub(r'/\*cloth\*/.*?/\*endCloth\*/', '', drawn, flags=re.S))      # other plans keep the light they have

    @unittest.skipUnless(NODE, 'Node is needed')
    def test_room_pictures(self):
        m = room(dict(LIBRARY, finishes=dict(fabric='boucle'), colors=dict(fabric='#5d7391')), dict(DRAWN, finishes=dict(fabric='saddle_leather')))
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / 'scene.json').write_text(json.dumps(dict(floors=[web.data(f, m.floors) for f in m.floors], models=models.used(m.floors), outside=None)), encoding='utf-8')
            run = subprocess.run([NODE, str(ROOT / 'drafttour/render/export.js')], cwd=d, capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(run.returncode, 0, run.stderr[-800:])
            said = json.loads((d / 'surfaces.json').read_text(encoding='utf-8'))['materials']
            render.write_photo(d, m, [], 16)
            made = json.loads((d / 'photo.json').read_text(encoding='utf-8'))['materials']
            corners = np.fromfile(d / 'vertices.bin', '<f4').reshape(-1, 9)
        cloth = {s['kind']: (i, s, o) for i, (s, o) in enumerate(zip(said, made)) if s.get('kind') in photofinish.FABRICS}
        self.assertEqual(set(cloth), {'boucle', 'saddle_leather'})
        self.assertEqual(cloth['boucle'][1]['color'], '#5d7391')
        for kind, (i, s, o) in cloth.items():
            with self.subTest(kind=kind):
                self.assertEqual((set(o['maps']), o['box'], o['model'], o['scale'], o['sheen']), ({'colour', 'normal'}, False, False, photofinish.KINDS[kind]['size'], photofinish.KINDS[kind]['sheen']))
                self.assertGreater(np.ptp(corners[corners[:, 8] == i, 6]), .5)      # metres of cloth, not a picture from 0 to 1

    @unittest.skipUnless(shutil.which('node'), 'Node needed')
    def test_3d_file(self):
        with tempfile.TemporaryDirectory() as d:
            glb.write(room(dict(LIBRARY, finishes=dict(fabric='boucle')), dict(DRAWN, finishes=dict(fabric='saddle_leather'))), Path(d) / 'model.glb')
            raw = (Path(d) / 'model.glb').read_bytes()
        size = struct.unpack('<I', raw[12:16])[0]
        doc, body = json.loads(raw[20:20 + size]), raw[28 + size:]
        def numbers(i, w): a = doc['accessors'][i]; v = doc['bufferViews'][a['bufferView']]; return np.frombuffer(body, '<f4', a['count'] * w, v['byteOffset']).reshape(-1, w)
        covered = [i for i, m in enumerate(doc['materials']) if 'normalTexture' in m and m['pbrMetallicRoughness']['roughnessFactor'] in (.55, .95)]
        self.assertEqual(sorted(doc['materials'][i]['pbrMetallicRoughness']['roughnessFactor'] for i in covered), [.55, .95])
        for i in covered:
            repeat = .335 if doc['materials'][i]['pbrMetallicRoughness']['roughnessFactor'] == .95 else .4
            for p in (p for m in doc['meshes'] for p in m['primitives'] if p['material'] == i):
                at, uv = numbers(p['attributes']['POSITION'], 3), numbers(p['attributes']['TEXCOORD_0'], 2)
                self.assertGreater(np.ptp(uv[:, 0]) * repeat, .3); self.assertLess(np.ptp(uv[:, 1]) * repeat, 4)


if __name__ == '__main__':
    unittest.main()

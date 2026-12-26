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

from drafttour import bake, glb, model, models, photofinish, render, web

ROOT = Path(__file__).resolve().parents[1]
ROOM = dict(name='Made up', outline=[[0, 0], [8000, 0], [8000, 4000], [0, 4000]], walls=[[0, 0, 8000, 150]], rooms=[dict(name='Room', rects=[[150, 150, 7850, 3850]])])
DRAWN, LIBRARY = dict(type='sofa', at=[1000, 1000, 3000, 1900]), dict(type='sofa', model='sofa_2', at=[4000, 2500, 7000, 3450])      # the second one is stretched to 3 m
NODE = shutil.which('node') or bake.NODE


def room(*items):
    return model.parse(dict(ROOM, items=list(items)), ROOT / 'plan.yaml')


class Fabrics(unittest.TestCase):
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
                           (dict(type='kitchen', at=[1000, 200, 2200, 800], model=['base_unit', 'base_unit'], finishes=dict(char='boucle')), 'finishes is not for cabinets')):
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

    def test_tour_and_light(self):
        with tempfile.TemporaryDirectory() as d:
            page = lambda *items: (web.write(room(*items), Path(d) / 'tour.html'), (Path(d) / 'tour.html').read_text(encoding='utf-8'))[1]
            self.assertNotIn('const PHOTOS=', page(DRAWN, LIBRARY))
            self.assertIn('const PHOTOS={"boucle":', page(DRAWN, dict(LIBRARY, finishes=dict(fabric='boucle'))))
        drawn = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8')
        self.assertEqual(len(re.findall(r'/\*cloth\*/.*?/\*endCloth\*/', drawn, re.S)), 1)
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

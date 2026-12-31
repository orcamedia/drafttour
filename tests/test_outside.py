"""What lies around the building: the roof, the garden, the pools, and how the tour and the 3D file show them."""
import base64
import io
import json
import math
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
import yaml
from PIL import Image
from shapely import contains_xy
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from drafttour import editor, gardenlist, glb, model, outside, pools, render, siteplan, web
from drafttour.render import pano
import outside_shapes

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / 'examples/garden-house.yaml'
RAW = yaml.safe_load(SAMPLE.read_text(encoding='utf-8'))
del RAW['outside']['planting']
RAW['items'] = [i for i in RAW['items'] if not str(i.get('model')).startswith('garden/')]      # no test waits for a collection from the internet


def load(**change):
    """The sample with other settings outside. None takes one away."""
    return model.parse(sample(**change), SAMPLE)


def sample(**change):
    raw = json.loads(json.dumps(RAW))
    raw['outside'] = {k: v for k, v in {**raw['outside'], **change}.items() if v is not None}
    return raw


def outline(ring, roof):
    """An empty building on this outline."""
    a, b = [min(p[k] for p in ring) for k in (0, 1)]
    return dict(name='Shape', ceiling=2600, outline=ring, walls=[], rooms=[dict(name='Room', rects=[[a + 300, b + 300, a + 2300, b + 2300]])], outside=dict(roof=roof))


SPA = [dict(at=[9000, 13800, 12000, 16000], form='oval', name='Spa')]      # near a terrace with a name of its own, and in a deck with one
NAMED = dict(beside=dict(pools=SPA, plants=[], steps=[], areas=[dict(type='paving', at=[7000, 9500, 15000, 12000], name='Terrace')]), around=dict(pools=SPA, plants=[], steps=[], areas=[dict(type='decking', at=[7000, 11000, 15000, 17500], name='Deck')]))
BAY = [[8000 + 2500 * math.sin(math.pi * k / 12), 3000 - 2500 * math.cos(math.pi * k / 12)] for k in range(13)]


def levels(**change):
    """A garden with raised ground, steps and low walls, with other settings outside."""
    raw = json.loads(json.dumps(outside_shapes.LEVELS)); raw['outside'].update(change)
    return raw


def terrace(**change):
    """A house with a pool on its roof terrace, with other settings outside."""
    raw = json.loads(json.dumps(outside_shapes.TERRACE)); raw['outside'].update(change)
    return raw


shapes = lambda rings: unary_union([Polygon(a, holes) for a, *holes in rings])


class Outside(unittest.TestCase):
    def wrong(self, *words, **change):
        with self.assertRaises(model.PlanError) as e: load(**change)
        for w in words: self.assertIn(w, str(e.exception))

    def test_sample(self):
        m = model.load(SAMPLE)
        self.assertEqual([w for w in m.warnings if 'not on this computer yet' not in w], []); self.assertEqual(load().warnings, [])
        self.assertEqual(m.outside.data['planting'], 'realistic')
        self.assertEqual(m.tour, ['Living room', 'Kitchen', 'Main bedroom', 'Bedroom', 'Garden', 'Pool', 'Terrace', 'Drive'])
        self.assertTrue(m.outside.reached)
        self.assertEqual([p['name'] for p in m.outside.places if not p['reached']], [])

    def test_roofs(self):
        """Every sloped roof covers the building and its overhang once, without a gap, and rises from its eaves at the slope that was asked for."""
        whole = Polygon(RAW['outline']).buffer(500, join_style='mitre')
        for kind in ('hip', 'gable', 'shed'):
            with self.subTest(kind=kind):
                r = load(roof=dict(type=kind, pitch=30)).outside.data['roof']
                faces = [(shapes(f['polys']), f['plane']) for f in r['faces']]
                self.assertAlmostEqual(sum(f.area for f, _ in faces) / 1e6, whole.area / 1e6, delta=.01)
                self.assertLess(unary_union([f for f, _ in faces]).symmetric_difference(whole).area, 5000)
                for _, (_, x, d) in faces: self.assertAlmostEqual((x * x + d * d) ** .5, .57735, delta=.001)
                if kind != 'shed': continue
                self.assertEqual(len({tuple(p) for _, p in faces}), 1)
        flat = load(roof='flat').outside.data['roof']
        self.assertEqual((flat['parapet']['height'], [f['plane'] for f in flat['faces']]), (300, [[0, 0, 0]]))
        self.assertIsNone(load(roof='none').outside.data['roof'])

    def test_a_hip_on_a_rectangle(self):
        """Its ridge is as high as half the shorter side times the slope."""
        raw = json.loads(json.dumps(RAW)); raw.update(outline=[[0, 0], [10000, 0], [10000, 6000], [0, 6000]], items=[], windows=[], doors=[dict(at=[4000, 5800, 5000, 6000], outside=True, swing='up', hinge='left')],
            walls=[[0, 0, 10000, 200], [0, 5800, 10000, 6000], [0, 0, 200, 6000], [9800, 0, 10000, 6000]], rooms=[dict(name='Room', rects=[[200, 200, 9800, 5800]])], outside=dict(roof=dict(type='hip', pitch=45, overhang=0, thickness=200)))
        m = model.parse(raw, SAMPLE); r = m.outside.data['roof']
        self.assertEqual((r['base'], r['top'], len(r['faces'])), (2700, 2700 + 3000 + 200, 4))

    def test_the_garden(self):
        """Visitors reach the garden through the door, and walk around the pool, the plants and the house."""
        m = load(); o = m.outside.data; g = o['grid']
        self.assertEqual((g['x0'], g['y0']), (-5000, -7000))
        free, at = set(), 0
        for k, n in enumerate(g['runs']):
            if k % 2: free |= set(range(at, at + n))
            at += n
        self.assertEqual(at, g['nx'] * g['ny'])
        def can(x, d): return int((d - g['y0']) // g['cell']) * g['nx'] + int((x - g['x0']) // g['cell']) in free
        self.assertTrue(can(8000, 7000) and can(10000, 18000) and can(6000, 3000))
        water = shapes(o['pools'][0]['water'])
        inside = water.representative_point()
        self.assertFalse(can(inside.x, inside.y) or can(-2500, 14500) or can(100, 3000))
        self.assertTrue(box(7600, 12100, 16000, 16700).buffer(1).contains(water))
        shut = json.loads(json.dumps(RAW))
        for d in shut['doors']: d.pop('outside', None)
        m = model.parse(shut, SAMPLE)
        if not m.outside.reached:
            self.assertIn('no door leads into the garden', ' '.join(m.warnings)); self.assertNotIn('Garden', m.tour)

    def test_a_pool_leaves_its_name_to_what_lies_beside_it(self):
        """Around a pool one is at the pool, but a terrace nearby with a name of its own keeps it. A deck that the pool lies in does not take that away."""
        beside, around = [{q['name']: q for q in load(**NAMED[k]).outside.places} for k in ('beside', 'around')]
        at = lambda q, x, y: Polygon(q['poly']).contains(Point(x, y))
        for name, other in (('Terrace', 'Spa'), ('Spa', 'Terrace')):
            self.assertTrue(at(beside[name], *beside[name]['spot'])); self.assertFalse(at(beside[other], *beside[name]['spot']))
        self.assertFalse(at(beside['Spa'], 10000, 11500)); self.assertTrue(at(beside['Spa'], 10000, 12500))
        self.assertTrue(at(around['Spa'], *around['Spa']['spot']) and at(around['Spa'], 10000, 13000))

    def test_pool_floor(self):
        """The floor falls from the shallow end to the deep one, which lies on the side that was asked for."""
        for deep, points in dict(right=((8000, 13000), (12000, 13000)), left=((12000, 13000), (8000, 13000)), down=((10000, 12000), (10000, 15000)), up=((10000, 15000), (10000, 12000))).items():
            h, x, d = load(pools=[dict(at=[8000, 12000, 12000, 15000], depth=2000, shallow=1000, deep=deep)]).outside.data['pools'][0]['plane']
            for p, z in zip(points, (-1000, -2000)): self.assertAlmostEqual(h + x * p[0] + d * p[1], z, delta=1, msg=deep)

    def test_lights(self):
        """Their glow is drawn into two pictures of the plot, where the building throws a shadow, and an unlit garden has none."""
        data = load().outside.data; self.assertEqual([q['h'] for q in data['lights'] if q['type'] == 'path'][0], 700); self.assertTrue(data['pools'][0]['lit'])
        js = """const T=require('./drafttour/vendor/three.min.js');Object.assign(global,require('./drafttour/viewer/plants.js'));const log=[],pen=()=>new Proxy({},{get:(_,k)=>k==='createRadialGradient'?()=>({addColorStop(){}}):k==='canvas'?{}:(...a)=>log.push(k),set:()=>true});
          global.document={createElement:()=>{const g=pen();return {getContext:()=>g};}};
          const {buildOutside,gardenGlow}=require('./drafttour/viewer/outside.js'),O=JSON.parse(require('fs').readFileSync(0,'utf8')),off={...O,lights:[],pools:O.pools.map(p=>({...p,lit:undefined}))},geo=new T.BoxGeometry(1,1,1);
          const glow=gardenGlow(T,O,[[0,0],[1000,0],[1000,1000]]),drawn=log.filter(k=>k==='drawImage').length;glow.lay(geo);const uv=[...geo.attributes.uv1.array];
          const lamps=o=>buildOutside(T,o).parts.filter(p=>p.name==='Lights');
          console.log(JSON.stringify({none:gardenGlow(T,off,null),drawn,inside:uv.every(v=>v>=0&&v<=1),of:['ground_grass','pool0','outerwall'].map(m=>!!glow.of('x',m)),plants:glow.of('Plants','leaves')!==glow.of('x','ground_grass'),lamps:[lamps(O).length,lamps(off).length],odd:lamps(O).some(p=>[...p.geo.attributes.position.array].some(v=>!isFinite(v)))}));"""
        got = outside_shapes.node(js.replace("'./drafttour", f"'{ROOT.as_posix()}/drafttour"), json.dumps(data))
        paths, spots = (sum(q['type'] == t for q in data['lights']) for t in ('path', 'spot'))
        self.assertEqual(got, dict(none=None, drawn=2 * paths + 2 * spots, inside=True, of=[True, True, False], plants=True, lamps=[2, 0], odd=False))

    def test_light_on_the_furniture(self):
        """A piece beside a lamp is lit on the side that faces it, and less further away. None gets through the house, or up past the cap of a lamp. A lit pool lights it from below."""
        js = """const T=require('./drafttour/vendor/three.min.js');Object.assign(global,require('./drafttour/viewer/plants.js'));const {sideGlow}=require('./drafttour/viewer/outside.js');
          const lamp={type:'path',x:0,d:0,h:700},O={drop:200,lights:[lamp],pools:[]},house=[[1000,-500],[1200,-500],[1200,500],[1000,500]],ring=[[0,0],[4000,0],[4000,4000],[0,4000]];
          // how warm and how wet a small box at x is, on its sides to the left, to the right and below
          const at=(o,shell,x,y=.5)=>{const g=new T.BoxGeometry(.1,.1,.1),n=g.attributes.normal;sideGlow(T,o,shell).lay(g,new T.Matrix4().makeTranslation(x,y,0));const u=g.attributes.uv1,side=(i,s,k)=>{for(let j=0;j<n.count;j++)if(n.getComponent(j,i)===s)return +(k?u.getY(j):u.getX(j)).toFixed(3);};
            return {left:side(0,-1),right:side(0,1),wet:side(1,-1,1)};};
          const pool={lit:true,water:[[ring]]};
          console.log(JSON.stringify({none:sideGlow(T,{...O,lights:[]},null),near:at(O,null,.8),far:at(O,null,2.5),off:at(O,null,9),behind:at(O,house,1.6),free:at(O,null,1.6),high:at(O,null,.3,2.4),level:at(O,null,1.9,.5),raised:at({...O,lights:[{...lamp,up:2000}]},null,.3,2.4),wet:at({...O,lights:[],pools:[pool]},null,-.5,-.1),dry:at({...O,lights:[],pools:[{...pool,lit:undefined},pool].slice(1)},null,-5,-.1)}));"""
        got = outside_shapes.node(js.replace("'./drafttour", f"'{ROOT.as_posix()}/drafttour"), ''); dark = got['off']['left']; self.assertIsNone(got['none'])
        self.assertGreater(got['near']['left'], 2 * got['near']['right']); self.assertGreater(got['near']['left'], got['far']['left']); self.assertGreater(got['far']['left'], dark)
        self.assertEqual(got['behind']['left'], dark); self.assertGreater(got['free']['left'], dark + .1)
        self.assertLess(got['high']['left'], got['level']['left']); self.assertGreater(got['raised']['left'], got['high']['left'])
        self.assertGreater(got['wet']['wet'], got['dry']['wet'] + .2)

    def test_light_on_the_walls(self):
        """A wall gets more corners where a lamp shines on it, and keeps its size. One far away stays as it is. The side in the house stays dark."""
        js = """const T=require('./drafttour/vendor/three.min.js');Object.assign(global,require('./drafttour/viewer/plants.js'));const {sideGlow}=require('./drafttour/viewer/outside.js');
          const house=[[0,0],[8000,0],[8000,6000],[0,6000]],glow=sideGlow(T,{drop:200,lights:[{type:'path',x:4000,d:-600,h:700}],pools:[]},house),at=new T.Matrix4();
          // a wall of 8 m by 2.7 m at depth z, which faces the lamp or the room
          const wall=(z,out)=>{const g=new T.PlaneGeometry(8,2.7);if(out)g.rotateY(Math.PI);g.translate(4,1.35,z);return g;};
          const size=g=>{const p=g.attributes.position,t=new T.Triangle();let s=0;for(let i=0;i<p.count;i+=3){t.setFromAttributeAndIndices(p,i,i+1,i+2);s+=t.getArea();}return +s.toFixed(4);};
          const most=g=>{glow.lay(g,at);const u=g.attributes.uv1;let m=0;for(let i=0;i<u.count;i++)m=Math.max(m,u.getX(i));return +m.toFixed(3);};
          const near=wall(0,true),fine=glow.finer(near,at),far=wall(-30,true),room=wall(.2,false),inside=glow.finer(wall(.2,true),at);
          console.log(JSON.stringify({corners:fine.attributes.position.count,size:size(fine),names:Object.keys(fine.attributes).sort(),lit:most(fine),coarse:most(near),far:glow.finer(far,at)===far,reached:[near,far].map(g=>!!glow.reach(g,at)),dark:[most(room),most(inside)]}));"""
        got = outside_shapes.node(js.replace("'./drafttour", f"'{ROOT.as_posix()}/drafttour"), '')
        self.assertTrue(100 < got['corners'] < 6000, got); self.assertAlmostEqual(got['size'], 21.6, places=3); self.assertEqual(got['names'], ['normal', 'position', 'uv'])
        self.assertGreater(got['lit'], .4); self.assertLess(got['coarse'], .1); self.assertTrue(got['far']); self.assertEqual(got['reached'], [True, False]); self.assertLess(max(got['dark']), .01)

    def test_light_on_frames_and_doors(self):
        """What stands in an opening of an outer wall gets the light of a lamp on its outer side, also in a wall at an angle. A door between two rooms does not count, and a door that swings into the house goes dark."""
        js = """const T=require('./drafttour/vendor/three.min.js');Object.assign(global,require('./drafttour/viewer/plants.js'));const {sideGlow,outerOpenings,inOpening}=require('./drafttour/viewer/outside.js');
          const posed=(p,[x,d])=>{if(!p)return[x,d];const t=p[2]*Math.PI/180;return[p[0]+x*Math.cos(t)-d*Math.sin(t),p[1]+x*Math.sin(t)+d*Math.cos(t)];};
          const P={outline:[[0,0],[8000,0],[8000,6000],[0,6000]],windows:[{at:[3000,0,5000,200],v:false},{pose:[8000,2000,90],at:[0,0,1500,200],v:false}],doors:[{hole:[7800,4000,8000,5000],v:true},{hole:[4000,2000,4100,3000],v:true}]};
          const open=outerOpenings(P,posed),glow=sideGlow(T,{drop:200,lights:[{type:'path',x:4000,d:-600,h:700}],pools:[]},P.outline,open),at=new T.Matrix4();
          // a frame 100 mm behind the face of the wall: the most light on the side that faces out, and on the one that faces the room
          const sides=(x,z)=>{const g=glow.finer(new T.BoxGeometry(1.8,2,.05).toNonIndexed().translate(x,1,z),at);glow.lay(g,at);const n=g.attributes.normal,u=g.attributes.uv1,m=[0,0];for(let i=0;i<n.count;i++)if(Math.abs(n.getZ(i))>.9){const k=n.getZ(i)<0?0:1;m[k]=Math.max(m[k],u.getX(i));}return m.map(v=>+v.toFixed(3));};
          const leaf=new T.BoxGeometry(1,2,.04),lit=()=>{glow.lay(leaf,at);return Math.max(...Array.from(leaf.attributes.uv1.array).filter((_,i)=>i%2===0));};leaf.translate(4,1,.1);const shut=lit(),kept=leaf.attributes.uv1;leaf.translate(0,0,1);const ajar=lit();
          console.log(JSON.stringify({open:open.map(q=>[q.c,q.out].map(v=>v.map(Math.round))),frame:sides(4,.1),inside:sides(4,.6),past:inOpening(open[0],5200,100),shut,ajar,same:kept===leaf.attributes.uv1}));"""
        got = outside_shapes.node(js.replace("'./drafttour", f"'{ROOT.as_posix()}/drafttour"), '')
        self.assertEqual(got['open'], [[[4000, 100], [0, -1]], [[7900, 2750], [1, 0]], [[7900, 4500], [1, 0]]])
        self.assertGreater(got['frame'][0], .3); self.assertLess(max(got['frame'][1], *got['inside'], got['ajar']), .01); self.assertGreater(got['shut'], .1); self.assertIsNone(got['past']); self.assertTrue(got['same'])

    def test_shadows_on_the_ground(self):
        """A piece near a lamp throws a shadow away from it, longer when it is higher. What is higher than the lamp only has one for its lower part, and what is far away or hangs over it has none."""
        js = """const T=require('./drafttour/vendor/three.min.js');Object.assign(global,require('./drafttour/viewer/plants.js'));const {lampShadow,fillRings}=require('./drafttour/viewer/outside.js');
          // a box of half a metre, from one metre to the right of a lamp that shines from 700 mm over ground at -200
          const box=(h,up=0,x=1.25)=>lampShadow(T,{geo:new T.BoxGeometry(.5,h,.5),at:new T.Matrix4().makeTranslation(x,-.2+up+h/2,0)},0,0,-200,700,3000),far=l=>l.length?[Math.min,Math.max].map(f=>Math.round(f(...l.flat().map(p=>p[0])))):null;
          const turn=l=>l.every(r=>r.reduce((s,q,i)=>{const e=r[(i+1)%r.length];return s+q[0]*e[1]-e[0]*q[1];},0)>0);
          console.log(JSON.stringify({low:far(box(.35)),high:far(box(.525)),tall:far(box(2)),over:far(box(.1,1)),away:far(box(.35,0,9)),same:turn(box(.525))&&turn(box(2)),filled:fillRings([[[1,1],[4,1],[4,3],[1,3]],[[2,2],[9,2],[9,3],[2,3]]],6,p=>p).reduce((s,v)=>s+v/255,0)}));"""
        got = outside_shapes.node(js.replace("'./drafttour", f"'{ROOT.as_posix()}/drafttour"), '')
        self.assertEqual((got['low'], got['high'], got['tall']), ([1000, 3000], [1000, 6000], [1000, 30000])); self.assertEqual((got['over'], got['away'], got['same']), (None, None, True)); self.assertEqual(got['filled'], 8)

    def test_what_is_wrong(self):
        self.wrong('unknown setting "rof"', rof='hip')
        self.wrong('roof: type must be one of', roof=dict(type='dome'))
        self.wrong('roof: ridge is for a gable roof', roof=dict(type='hip', ridge='across'))
        self.wrong('lies partly under the building', pools=[dict(at=[5000, 9000, 9000, 13000])])
        self.wrong('over the edge of the plot', pools=[dict(at=[15000, 15000, 25000, 18000])])
        self.wrong('stands in a pool', plants=[dict(type='tree', at=[11000, 14500])])
        self.wrong('stands in the building', plants=[dict(type='tree', at=[2000, 2000])])
        self.wrong('garden light 1: it stands in the building', lights=[dict(type='path', at=[2000, 2000])])
        self.wrong('Give the pool light: true', lights=[dict(type='spot', at=[11000, 14500])])
        self.wrong('light must be true or false', pools=[dict(at=[8000, 12000, 12000, 15000], light='blue')])
        self.wrong('type must be one of path, spot', lights=[dict(type='lantern', at=[-1000, 2000])])
        self.wrong('more than a metre from the edge', fence=dict(type='wall', gates=[dict(at=[0, 0])]))
        self.wrong('go around the building', plot=[1000, 0, 20000, 20000])
        self.wrong('waist is for the form kidney', pools=[dict(at=[8000, 12000, 12000, 15000], waist='up')])
        self.wrong('a room is called Kitchen too', name='Kitchen')
        self.wrong('every place needs its own name', pools=[dict(at=[8000, 12000, 12000, 15000], name='Garden')])
        for odd in ([], 'hip', 3, dict(areas=3), dict(areas=[None]), dict(pools=[dict()]), dict(plants=[dict(type='tree', at='x')]), dict(fence=[]), dict(plot=[1, 2]), dict(roof=[]), dict(name=[]), dict(walls=3)):
            with self.subTest(odd=odd), self.assertRaises(model.PlanError): model.parse({**RAW, 'outside': odd}, SAMPLE)

    def test_only_with_the_setting(self):
        """A plan without it has the page it had, and its tour names no garden."""
        m = model.load(ROOT / 'projects/_starter/plan.yaml')
        self.assertIsNone(m.outside)
        self.assertNotIn('outside', web.whole(m))
        self.assertIn('outside', web.whole(load()))

    def test_the_ground_in_photos(self):
        """A tour carries the pictures of the ground it shows and no others. A picture leaves the colour of the plan as it is, and is small."""
        every = web.ground()
        grown = {'plants', 'bark', 'hedge'}; self.assertLessEqual(set(every), set(outside.GROUNDS) | grown)
        for kind, q in every.items():
            for name in ('map', 'bumps'):
                if name not in q: continue
                data = base64.b64decode(q[name].split(',')[1]); self.assertLess(len(data), 350_000, kind)
                picture = np.asarray(Image.open(io.BytesIO(data)).convert('RGB'), float) / 255
                if name == 'map' and kind != 'plants':     # that one is cut out, in its own colours
                    light = np.where(picture <= .04045, picture / 12.92, ((picture + .055) / 1.055) ** 2.4).mean((0, 1)) * q['gain']
                    self.assertLess(abs(light - 1).max(), .06, kind)
        said = json.loads((ROOT / 'drafttour/viewer/ground/ground.json').read_text(encoding='utf-8'))
        for kind, q in said.items(): self.assertTrue(q['by'] and q['source'].startswith('https://') and q['licence'] == 'CC0', kind)
        with tempfile.TemporaryDirectory() as folder:
            def shown(m):
                page = Path(folder) / 'tour.html'; web.write(m, page)
                found = re.search(r'const GROUND=(\{.*?\});', page.read_text(encoding='utf-8'))
                return set(json.loads(found[1])) if found else None
            self.assertIsNone(shown(model.load(ROOT / 'projects/_starter/plan.yaml')))
            bare = dict.fromkeys(('areas', 'pools', 'steps', 'low_walls'))
            self.assertEqual(shown(load()), {'grass', 'paving', 'decking', 'flowerbed'})
            self.assertEqual(shown(load(**bare, ground='sand', roof=dict(type='flat'))), {'gravel'})
            self.assertEqual(shown(load(**bare, ground='concrete')), set())
            self.assertEqual(shown(load(**bare | dict(low_walls=[dict(at=[17000, 9000, 19000, 9300])]), ground='concrete')), {'paving'})      # its stone
            self.assertEqual(shown(load(**bare, ground='concrete', planting='realistic')), grown)
            self.assertEqual(shown(load(**bare, ground='concrete', planting='realistic', fence=None)), grown - {'hedge'})
            self.assertEqual(shown(load(**bare, ground='concrete', planting='realistic', fence=None, plants=None)), set())       # nothing grows there
            self.assertEqual(shown(load(**bare | dict(areas=[dict(type='flowerbed', at=[17000, 9000, 19000, 9900])]), ground='concrete', planting='realistic', fence=None, plants=None)), {'flowerbed'} | grown - {'hedge'})

    def test_realistic_plants(self):
        """They stand where the plan says, about as wide as on the drawings, the same each time, and a park of them is not much heavier than a garden."""
        self.assertEqual(load().outside.data['planting'], 'simple'); self.wrong('planting', planting='lush')
        js = """const T=require('./drafttour/vendor/three.min.js');Object.assign(global,require('./drafttour/viewer/plants.js'));const {buildOutside}=require('./drafttour/viewer/outside.js');
          const O=JSON.parse(require('fs').readFileSync(0)),run=(more,lush=true)=>buildOutside(T,{...O,flowers:[],fence:null,...more},lush).parts.filter(p=>p.name==='Plants');
          const about=p=>{let far=0,low=9,high=0,bad=0,n=0;for(const {geo} of p) for(const k of ['position','normal','uv','color']){const a=geo.attributes[k];if(!a||a.count!==geo.attributes.position.count||!a.array.every(Number.isFinite)) bad++;if(k==='position'){n+=a.count/3;for(let i=0;i<a.count;i++){far=Math.max(far,Math.hypot(a.getX(i)-3,a.getZ(i)-4));low=Math.min(low,a.getY(i));high=Math.max(high,a.getY(i));}}}return {far,low:low+O.drop/1000,high:high+O.drop/1000,bad,n};};
          const one=type=>[{type,x:3000,d:4000,h:5000}],out={};for(const type of ['tree','pine','palm','shrub']) out[type]=about(run({plants:one(type)}));
          const many=Array.from({length:300},(_,i)=>({type:['tree','pine','palm','shrub'][i%4],x:i*900,d:0,h:5000})),whole=()=>run({plants:one('tree'),flowers:O.flowers,fence:O.fence}).map(p=>p.geo.attributes.position.array.join()).join();
          console.log(JSON.stringify({out,park:run({plants:many}).reduce((s,p)=>s+p.geo.attributes.position.count/3,0),same:whole()===whole(),simple:run({plants:one('tree')},false).map(p=>p.mat).sort(),all:about(run({plants:one('tree'),flowers:O.flowers,fence:O.fence})).bad}));"""
        q = json.loads(subprocess.run(['node', '-e', js], input=json.dumps(load().outside.data), capture_output=True, text=True, encoding='utf-8', cwd=ROOT, check=True).stdout)
        for kind, p in q['out'].items():
            self.assertEqual(p['bad'], 0, kind); self.assertLess(p['far'], 5 * outside.SPREAD[kind] + .45, kind); self.assertGreater(p['far'], 5 * outside.SPREAD[kind] * .5, kind)
            self.assertGreater(p['low'], -.4, kind); self.assertTrue(4 < p['high'] < 5.7, (kind, p['high'])); self.assertLess(p['n'], 5000, kind)
        self.assertLess(q['park'], 220_000); self.assertTrue(q['same']); self.assertEqual(q['simple'], ['leaves', 'trunk']); self.assertEqual(q['all'], 0)

    def test_3d_file(self):
        with tempfile.TemporaryDirectory() as folder:
            d, _ = glb.read(glb.write(load(), Path(folder) / 'x.glb').read_bytes())
        names = [n.get('name') for n in d['nodes']]
        for n in ('Outside', 'Roof', 'Outer walls', 'Ground', 'Pools', 'Fence', 'Plants'): self.assertIn(n, names)
        by = {m['name']: m for m in d['materials']}; picture = lambda name: d['images'][d['textures'][by[name]['pbrMetallicRoughness']['baseColorTexture']['index']]['source']]['mimeType']
        for name in ('grass', 'paving', 'decking', 'flowerbed', 'roof', 'pool', 'coping'): self.assertEqual(picture(name), 'image/jpeg', name)       # the ground in its photos, tiles in their pattern
        self.assertTrue('normalTexture' in by['grass'] and 'normalTexture' not in by['paving'])
        self.assertEqual({'leaves', 'bark', 'hedge'} & {n for n in by if 'baseColorTexture' in by[n]['pbrMetallicRoughness']}, set())
        for m in d['materials']: self.assertTrue(all(0 <= v <= 1 for v in m['pbrMetallicRoughness'].get('baseColorFactor', [])), m)

    def test_realistic_plants_in_the_3d_file(self):
        """With their pictures and colours, each leaf once. The picture of the leaves keeps what is cut out of it."""
        with tempfile.TemporaryDirectory() as folder:
            d, body = glb.read(glb.write(load(planting='realistic'), Path(folder) / 'x.glb').read_bytes())
        by = {m['name']: i for i, m in enumerate(d['materials'])}; leaves = d['materials'][by['leaves']]
        self.assertEqual((leaves['alphaMode'], leaves['alphaCutoff'], leaves['doubleSided']), ('MASK', .4, True))
        kinds = {name: d['images'][d['textures'][d['materials'][by[name]]['pbrMetallicRoughness']['baseColorTexture']['index']]['source']]['mimeType'] for name in ('leaves', 'bark', 'hedge')}
        self.assertEqual(kinds, dict(leaves='image/png', bark='image/jpeg', hedge='image/jpeg'))
        parts = {p['material']: p for m in d['meshes'] for p in m['primitives']}; accessor = lambda i: d['accessors'][i]
        def numbers(i):
            a = accessor(i); v = d['bufferViews'][a['bufferView']]; return np.frombuffer(body, '<f4', a['count'] * {'VEC2': 2, 'VEC3': 3}[a['type']], v['byteOffset'])
        for name in ('leaves', 'bark'):
            at = parts[by[name]]['attributes']; self.assertEqual(accessor(at['COLOR_0'])['count'], accessor(at['POSITION'])['count'])
            self.assertTrue(0 < numbers(at['COLOR_0']).min() and numbers(at['COLOR_0']).max() <= 1, name)
        uv = numbers(parts[by['leaves']]['attributes']['TEXCOORD_0']); self.assertTrue(-.001 < uv.min() and uv.max() < 1.001)
        corners = accessor(parts[by['leaves']]['indices'])['count']; self.assertTrue(corners % 6 == 0 and 12000 < corners < 60000, corners)

    def test_dormers_and_roof_windows(self):
        """They stand on their slope: down is the way the roof falls, and the slope is that of the roof."""
        gable = dict(type='gable', pitch=32, dormers=[dict(at=[6500, 8800], width=1800, height=1000)], windows=[dict(at=[10200, 5000]), dict(at=[11800, 5000], width=700, length=900)])
        r = load(roof=gable).outside.data['roof']
        self.assertEqual((len(r['dormers']), len(r['windows'])), (1, 2))
        self.assertAlmostEqual(r['dormers'][0]['down'][0] ** 2 + r['dormers'][0]['down'][1] ** 2, 1, delta=.001)
        self.assertNotIn('dormers', load(roof=dict(gable, dormers=[], windows=[])).outside.data['roof'])
        wrong = lambda words, **change: self.wrong(words, roof=dict(gable, **change))
        wrong('dormer 1: it is not on the roof', dormers=[dict(at=[-9000, 0])])
        wrong('dormer 1: it does not fit on this slope', dormers=[dict(at=[6500, 8800], width=8000)])
        wrong('it overlaps', windows=[dict(at=[10200, 5000]), dict(at=[10300, 5000])])
        wrong('dormer 1: width must be from 800 to 8000', dormers=[dict(at=[6500, 8800], width=100)])
        wrong('roof window 1: unknown setting "height"', windows=[dict(at=[10200, 5000], height=3)])
        wrong('dormers must be a list', dormers='two')
        self.wrong('dormers are for a gable or hip or shed roof', roof=dict(type='flat', dormers=[dict(at=[6500, 8800])]))

    def test_a_pool_on_a_floor(self):
        """It stands on its floor, holds its depth of water there, is in the way of whoever walks, and is no place of the garden."""
        m = model.parse(terrace(), SAMPLE)
        self.assertEqual(m.warnings, [])
        garden, up = m.outside.data['pools']
        self.assertNotIn('level', garden)
        self.assertEqual((up['level'], up['stand'], up['y']), (1, 3000, 3800))
        self.assertEqual([p['name'] for p in m.outside.places], ['Garden', 'Pool'])
        self.assertEqual([len(f.pools) for f in m.floors], [0, 1])
        self.assertTrue(m.floors[1].pools[0].rim.contains(m.floors[1].pools[0].shape))
        room = next(r for r in m.floors[1].rooms if r.name == 'Terrace')
        self.assertFalse(m.floors[1].pools[0].rim.contains(Point(room.stand)))
        pool = lambda **q: dict(dict(at=[6300, 800, 9300, 3000], floor=2, depth=700, edge=250), **q)
        for words, q in (('from 1 to 2', pool(floor=3)), ('from 1 to 2', pool(floor='2')), ('no name of its own', pool(name='Spa')), ('on a floor, depth is from 100 to 2000', pool(depth=2500)), ('in one room or on one terrace of floor 2', pool(at=[4000, 800, 9300, 3000]))):
            with self.subTest(words=words), self.assertRaises(model.PlanError) as e: model.parse(terrace(pools=[q]), SAMPLE)
            self.assertIn(words, str(e.exception))
        with tempfile.TemporaryDirectory() as folder:
            d, _ = glb.read(glb.write(m, Path(folder) / 'x.glb').read_bytes())
        self.assertIn('Pool on floor 2', [n.get('name') for n in d['nodes']])

    def test_sharp_corners_and_bays(self):
        """A roof covers its building once on outlines with sharp corners and with round bays too."""
        for name, ring in dict(sharp=[[0, 0], [12000, 0], [3000, 5000], [0, 5000]], bay=[[0, 0], [8000, 0], *BAY, [8000, 7000], [0, 7000]]).items():
            for kind in ('hip', 'gable'):
                with self.subTest(name=name, kind=kind):
                    r = model.parse(outline(ring, dict(type=kind, pitch=35, overhang=600)), SAMPLE).outside.data['roof']
                    whole = Polygon(ring).buffer(600, join_style='mitre', mitre_limit=2)
                    self.assertLess(unary_union([shapes(f['polys']) for f in r['faces']]).symmetric_difference(whole).buffer(-5).area, 5e4)
                    self.assertAlmostEqual(sum(shapes(f['polys']).area for f in r['faces']) / whole.area, 1, delta=.002)

    def test_levels(self):
        """Raised ground with what stands on it, the steps up to it, and where one can walk because of them."""
        load = lambda **change: model.parse(levels(**change), SAMPLE)
        m = load(); d = m.outside.data; at = {p['name']: p for p in d['places']}
        self.assertEqual(m.outside.warnings, [])
        self.assertEqual({k: (p.get('up', 0), p['reached']) for k, p in at.items()}, {'Garden': (0, True), 'Pool': (450, True), 'Terrace': (600, True), 'Upper lawn': (450, True), 'Deck': (150, True)})
        self.assertEqual([q.get('up', 0) for q in d['plants'] + d['lights'] + d['pools']], [450, 0, 600, 450, 450])
        self.assertEqual(m.floors[0].items[0].opts['above_floor'], 0)                      # the table stands on a terrace as high as the floor
        self.assertTrue(d['flowers']); self.assertEqual({f[4] for f in d['flowers']}, {450})      # the bed lies on the raised lawn
        self.assertEqual([(q['height'], q['garden']) for q in d['steps']], [(150, True), (300, True), (450, True), (150, True), (300, True)])      # no more at the door, which leads out on a level
        self.assertEqual([(q['foot'], q['top']) for q in d['low_walls']], [(600, 1050), (600, 1200), (0, 500)])
        self.assertEqual(sum(h == 450 for h in d['fence']['ups']), 1)
        low = load(steps=[]).outside; self.assertTrue(all(p['reached'] for p in low.places)); self.assertEqual(low.warnings, [])      # 600 mm is not too high to get down without steps
        high = [dict(q, level=800) if q.get('name') == 'Terrace' else q for q in outside_shapes.LEVELS['outside']['areas']]
        shut = load(steps=[], drop=800, areas=high).outside; self.assertEqual([p['name'] for p in shut.places if p['reached']], ['Terrace'])
        self.assertIn('no steps lead to the rest of the garden', ' '.join(shut.warnings))
        for key in ('levels', 'low_walls'): self.assertNotIn(key, load(areas=[], steps=[], low_walls=[]).outside.data)
        for words, change in {'need a length of 750 mm': dict(steps=[dict(at=[4000, 10500, 6000, 11000], up='up')]), 'lies 600 mm lower than': dict(steps=[dict(at=[4000, 10500, 6000, 11700], up='down')]), 'as high as': dict(steps=[dict(at=[12000, 8000, 14000, 9000], up='up')]),
                              '600 mm wide or more': dict(steps=[dict(at=[4000, 10500, 4500, 11700], up='up')]), '"up" is missing': dict(steps=[dict(at=[4000, 10500, 6000, 11700])]), 'lie partly in the building': dict(steps=[dict(at=[4000, 6000, 6000, 7600], up='up')]),
                              'over other steps': dict(steps=[dict(at=[4000, 10500, 6000, 11700], up='up')] * 2), 'partly on raised or sunken ground': dict(pools=[dict(at=[3500, 12500, 7000, 19500])]), 'stands in a pool': dict(low_walls=[dict(at=[4000, 17000, 5000, 17300])]),
                              'level must be from -2000 to 3000': dict(areas=[dict(type='grass', at=[2000, 14000, 8000, 22000], level=-2200)])}.items():
            with self.subTest(words=words), self.assertRaisesRegex(model.PlanError, words): load(**change)

    def test_curved_steps(self):
        """Half round steps: each one inside the one below, climbed from the front and the side, and what is not possible."""
        load = lambda **q: model.parse(levels(steps=[dict(at=[3800, 10500, 7800, 11700], up='up', form='curved') | q]), SAMPLE)
        m = load(); made = m.outside.lists['steps'][0]; treads = [g for _, g in made['treads']]
        self.assertEqual([h for h, _ in made['treads']], [150, 300, 450]); self.assertAlmostEqual(sum(g.area for g in treads), math.pi * 2000 * 1200 / 2, delta=3e4)
        self.assertTrue(all(g.is_valid and g.intersection(k).area < 1 for i, g in enumerate(treads) for k in treads[:i]))
        self.assertTrue({p['name']: p['reached'] for p in m.outside.places}['Terrace'])
        self.assertIn('4 curved steps up', [q['name'] for q in gardenlist.rows(m)['stone']])
        for words, change in {'need a width of': dict(at=[4000, 10500, 6000, 11700]), 'form': dict(form='round'), 'in front of the higher ground': dict(at=[500, 14000, 3500, 14900], up='down')}.items():
            with self.subTest(words=words), self.assertRaisesRegex(model.PlanError, words): load(**change)

    def test_sunken_ground(self):
        """Ground that is lower than the garden, one part lower than the other: its walls, what stands in it, the steps out of it, and what is not possible."""
        low = [dict(type='paving', at=[13000, 12000, 18000, 18000], level=-300, name='Fire pit'), dict(type='gravel', at=[13000, 15000, 18000, 18000], level=-600)]; up = [dict(at=[14000, 12000, 15500, 12300], up='up'), dict(at=[16000, 15000, 17500, 15300], up='up')]
        load = lambda **change: model.parse(levels(**dict(plot=[-5000, -5000, 20000, 22000], areas=low, steps=up, pools=[], low_walls=[dict(at=[12700, 12000, 13000, 18000]), dict(at=[13500, 13500, 15000, 13800])], plants=[], lights=[dict(type='path', at=[17500, 13000])]) | change), SAMPLE)
        m = load(); d = m.outside.data; at = {p['name']: (p.get('up', 0), p['reached']) for p in d['places']}
        self.assertEqual(m.outside.warnings, []); self.assertEqual(at['Fire pit'], (-600, True)); self.assertEqual(d['lights'][0]['up'], -300)
        self.assertEqual([(q['lo'], q['hi'], round(shapes(q['polys']).area / 1e6, 1)) for q in d['pits']], [(-600, -300, 15.0), (-300, 0, 30.0)])      # the deeper wall stands around the deeper part, the other one around both
        self.assertEqual([q['height'] for q in d['steps'] if q.get('garden')], [-150, -450]); self.assertEqual([(q['foot'], q['top']) for q in d['low_walls']], [(0, 450), (-300, 150)])
        self.assertAlmostEqual(m.outside.lists['held'][300, '#b5aa9a'], 22000 + 16000, delta=5)
        self.assertTrue({p['name']: p['reached'] for p in load(steps=[]).outside.places}['Fire pit'])      # low enough to get in and out
        shut = load(steps=[], areas=[dict(low[0], level=-700)]).outside; self.assertFalse({p['name']: p['reached'] for p in shut.places}['Fire pit']); self.assertIn('no steps lead to the ground sunken by 700 mm', ' '.join(shut.warnings))      # one cannot climb out
        for words, change in {'300 mm away': dict(areas=[dict(type='paving', at=[-3000, 7200, 3000, 9000], level=-300)], steps=[]), 'must stand in it': dict(steps=[dict(at=[14000, 11850, 15500, 12150], up='up')])}.items():
            with self.subTest(words=words), self.assertRaisesRegex(model.PlanError, words): load(**change)

    def test_over_water(self):
        """A building and its decks over water: where one can walk, how high things stand, the pool that sticks out, the schedule, and what is not possible."""
        load = lambda **change: model.parse(outside_shapes.lagoon(**change), SAMPLE)
        m = load(); d = m.outside.data; at = {p['name']: (p.get('up', 0), p['reached']) for p in d['places']}
        self.assertEqual(m.outside.warnings, []); self.assertEqual(at, {'Deck': (0, True), 'Pool': (0, True), 'Swim deck': (-900, True)})
        self.assertEqual({k: d['sea'][k] for k in ('below', 'depth')}, dict(below=1500, depth=1600)); self.assertNotIn('pits', d); self.assertEqual((d['roof']['cover'], d['roof']['thick']), ('thatch', 300))
        self.assertEqual([i.opts['above_floor'] for i in m.floors[0].items], [-150, -1650])      # the table stands on the deck, the raft floats
        self.assertLess(min(q['height'] for q in d['steps']), -1900); self.assertAlmostEqual(shapes(d['pools'][0]['side']).area, 8300 * 4300, delta=10)
        free, g = outside_shapes.cells(d['grid']), d['grid']; spots = [(g['x0'] + (k % g['nx'] + .5) * 100, g['y0'] + (k // g['nx'] + .5) * 100) for k in np.flatnonzero(free)]
        dry = [box(-3000, 7000, 11000, 13000), box(-3000, 13000, 2000, 18500), box(2000, 16500, 5500, 18000), box(0, 0, 10000, 7000)]
        self.assertTrue(spots and all(any(k.contains(Point(p)) for k in dry) for p in spots)); self.assertFalse(any(x > 4800 and y > 16000 for x, y in spots))      # nobody walks into the sea
        self.assertEqual([q['name'] for q in gardenlist.rows(m)['ground']], ['Decking', 'Decking', 'Garden steps']); self.assertIn('Open water', [k for k, _ in siteplan.figures(m)])
        for words, change in {'stands along the edge': dict(fence='timber'), 'stands in the water': dict(plants=[dict(type='palm', at=[15000, 5000])]), 'lies under the water': dict(areas=[dict(type='decking', at=[0, 7000, 5000, 9000], level=-1600)]), 'is for ground: water': dict(ground='sand'),
                              'type must be one of': dict(areas=[dict(type='water', at=[0, 7000, 5000, 9000])]), 'different heights': dict(areas=[dict(type='decking', at=[0, 7000, 5000, 14000]), dict(type='decking', at=[5000, 7000, 11000, 14000], level=300)], steps=[]), 'cover is for': dict(roof=dict(type='flat', cover='thatch'))}.items():
            with self.subTest(words=words), self.assertRaisesRegex(model.PlanError, words): load(**change)
        with self.assertRaisesRegex(model.PlanError, 'wall_color is for'): model.parse(sample(pools=[dict(at=[8000, 12000, 12000, 15000], wall_color='#8f6b48')]), SAMPLE)

    def test_by_the_sea(self):
        load = lambda side='down', **change: model.parse(outside_shapes.shore(side, **change), SAMPLE)
        for side, edge, start in (('right', 21000, 17000), ('left', -11000, -7000), ('down', 19000, 15000), ('up', -12000, -8000)):
            d = load(side).outside.data; q = d['shore']
            self.assertEqual((q['edge'], q['start'], q['below'], q['depth']), (edge, start, 700, 2500)); self.assertTrue(-700 < d['plants'][0]['up'] < 0, side)      # it stands on the slope
            self.assertAlmostEqual(sum(Polygon(r[0]).area for r in q['polys']) / 1e6, 4 * (31 if side in ('left', 'right') else 32), 3); self.assertGreater(len(d['fence']['paths'][0]), 3)
            self.assertFalse(any((k if side in ('down', 'up') else p) == edge for path in d['fence']['paths'] for p, k in path), side)     # no fence in the water
        m = load(); at = m.floors[0].items[0]; self.assertLess(at.opts.get('above_floor', 0), -300)
        for said, change in (('has to be a box', dict(plot=[[-11000, -12000], [21000, -12000], [15000, 19000], [-11000, 19000]])), ('the building stands on that part', dict(shore=dict(side='down', beach=14000))), ('side', dict(shore=dict(beach=4000))),
                             ('sea is all around', dict(ground='water', fence=None)), ('falls to the sea', dict(areas=[dict(type='decking', at=[0, 14000, 3000, 17000])])), ('falls to the sea', dict(pools=[dict(at=[0, 14000, 3000, 17000])])),
                             ('falls to the sea', dict(low_walls=[dict(at=[0, 14000, 3000, 16000])]))):
            raw = outside_shapes.shore(**change); raw['outside'] = {k: v for k, v in raw['outside'].items() if v is not None}
            with self.subTest(said, change=change), self.assertRaisesRegex(Exception, said): model.parse(raw, SAMPLE)

    def test_the_sea_faces_up_on_every_side(self):
        """The water of a tour lies outside the plot, on the side of the sea, and is seen from above."""
        js = """const T=require('./drafttour/vendor/three.min.js'),{seaWater,seaward}=require('./drafttour/viewer/outside.js');global.document={createElement:()=>({getContext:()=>({createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),putImageData(){}})})};
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(O=>{const g=seaWater(T,{},O,1,null,[1,1,1]).geometry,p=g.attributes.position,i=g.index.array,[k,s]=seaward(O.shore.side);let down=0,far=-1e9,near=1e9;
            for(let n=0;n<i.length;n+=3){const [a,b,c]=[0,1,2].map(m=>new T.Vector3().fromBufferAttribute(p,i[n+m]));if(b.sub(a).cross(c.sub(a)).y<=0)down++;}
            for(let n=0;n<p.count;n++){const u=((k?p.getZ(n):p.getX(n))*1000-O.shore.edge)*s;far=Math.max(far,u);near=Math.min(near,u);}return [down,Math.round(near),far>5e6];})));"""
        data = [model.parse(outside_shapes.shore(side), SAMPLE).outside.data for side in outside.SIDES]
        self.assertEqual(outside_shapes.node(js.replace("'./drafttour", f"'{ROOT.as_posix()}/drafttour"), json.dumps(data)), [[0, -6000, True]] * 4)

    def test_the_wall_of_a_pool_ends_under_its_stone_edge(self):
        """Two faces in one place would show through each other: the tiles stop where the side of the stone edge starts."""
        js = """const T=require('./drafttour/vendor/three.min.js');Object.assign(global,require('./drafttour/viewer/plants.js'));const {buildOutside}=require('./drafttour/viewer/outside.js'),O=JSON.parse(require('fs').readFileSync(0)),{parts}=buildOutside(T,O);
          const ends=n=>{const g=parts.find(p=>p.mat===n).geo.attributes,y=[];for(let i=0;i<g.position.count;i++)if(Math.abs(g.normal.getY(i))<.01)y.push(g.position.getY(i)+(O.drop||0)/1000);return [Math.min(...y),Math.max(...y)].map(v=>+v.toFixed(3));};console.log(JSON.stringify([ends('pool0'),ends('coping')]));"""
        for pool in (dict(at=[8000, 12000, 12000, 15000], depth=1400), dict(at=[8000, 12000, 12000, 15000], depth=1400, form='oval')):
            with self.subTest(pool=pool):
                tiles, stone = outside_shapes.node(js.replace("'./drafttour", f"'{ROOT.as_posix()}/drafttour"), json.dumps(load(pools=[pool]).outside.data)); self.assertEqual(tiles[1], stone[0])

    def test_a_fence_along_the_beach(self):
        load = lambda side='down', gates=(), **more: model.parse(outside_shapes.shore(side, fence=dict(type='hedge', beach=900, gates=list(gates), **more)), SAMPLE)
        gate = dict(at=[9000, 15000], width=1600, leaf='boards'); m = load(gates=[gate]); f = m.outside.data['fence']; g = f['gates'][0]
        low = [p for p, h in zip(f['paths'], f['highs']) if h == 900]; self.assertEqual([sorted(p) for p in low], [[[-11000, 15000], [7830, 15000]], [[10170, 15000], [21000, 15000]]]); self.assertEqual(set(f['highs']), {900, 1500})
        self.assertEqual((g['height'], len(g['posts']), len(g['leaves'])), (900, 2, 2)); self.assertTrue(all(y < 15000 for r in g['leaves'] for _, y in r))      # open towards the garden, not to the sea
        self.assertEqual(box(8200, 14000, 9800, 16000).intersection(unary_union([Polygon(r) for r in g['posts'] + g['leaves']])).area, 0)       # the whole width is free
        free = lambda m, x, d: (lambda q: bool(np.repeat(np.arange(len(q['runs'])) % 2, q['runs'])[int((d - q['y0']) // q['cell']) * q['nx'] + int((x - q['x0']) // q['cell'])]))(m.outside.data['grid'])
        self.assertTrue(all(free(m, 9000, d) for d in range(13500, 17000, 100))); self.assertFalse(free(m, 5000, 15000)); self.assertTrue(free(load(gates=[dict(gate, at=[5000, 15000])]), 5000, 15000))
        self.assertNotIn('highs', model.parse(outside_shapes.shore('down', fence='hedge'), SAMPLE).outside.data['fence'])
        for said, raw in (('no shore', sample(fence=dict(type='hedge', beach=900))), ('leaf needs a fence', outside_shapes.shore(fence=dict(type='hedge', gates=[dict(at=[9000, 19000], leaf='boards')]))), ('leaf must be one of', sample(fence=dict(type='hedge', gates=[dict(at=[8500, -7000], leaf='gold')])))):
            with self.subTest(said), self.assertRaisesRegex(model.PlanError, said): model.parse(raw, SAMPLE)

    def test_a_roof_over_a_lower_floor(self):
        m = model.parse(outside_shapes.tucked(), SAMPLE); r = m.outside.data['roof']; b = unary_union([Polygon(q[0]) for f in r['faces'] for q in f['polys']]).bounds
        self.assertEqual((r['floor'], b[0], b[2]), (0, -400, 12500)); self.assertEqual(m.outside.warnings, [])
        self.assertEqual(model.parse(outside_shapes.tucked(overhang_ends=1500), SAMPLE).outside.data['roof']['floor'], 0)
        for said, change in (('ridge', dict(ridge=None)), ('overhang_ends', dict(overhang_ends=[1, 2, 3])), ('floor', dict(floor=3))):
            raw = outside_shapes.tucked(**change); raw['outside']['roof'] = {k: v for k, v in raw['outside']['roof'].items() if v is not None}
            with self.subTest(said), self.assertRaisesRegex(Exception, said): model.parse(raw, SAMPLE)
        self.assertEqual([[p[0] for p in r.path] for r in m.floors[1].railings], [[10070, 13940, 13940, 10070]])      # none along the gable, which goes on up beside the deck
        m = model.parse(outside_shapes.tucked(overhang_ends=[400, 800], overhang_ridge=[400, 3800]), SAMPLE); g = unary_union([Polygon(q[0]) for f in m.outside.data['roof']['faces'] for q in f['polys']])
        self.assertEqual((g.bounds[0], g.bounds[2]), (-400, 13800)); self.assertAlmostEqual(g.area / 1e6, 11.2 * 8.2 + 3 * 8.2 / 2, 2)      # the gable comes to a point over the middle
        self.assertFalse(g.contains(Point(12000, 0))); self.assertTrue(g.contains(Point(13500, 3500)))
        with self.assertRaisesRegex(Exception, 'overhang_ridge must be as much'): model.parse(outside_shapes.tucked(overhang_ridge=[400, 1000]), SAMPLE)
        raw = outside_shapes.tucked(); raw['floors'][1]['rooms'][0].pop('ceiling')
        with self.assertRaisesRegex(Exception, 'sky'): model.parse(raw, SAMPLE)

    def test_posts_and_the_frame_of_a_deck(self):
        o = model.parse(outside_shapes.timbered(), SAMPLE).outside; p, f = o.data['posts'], o.data['frames'][0]
        self.assertEqual([(q['z0'], q['z1']) for q in p], [(-150, 2700), (150, 2700), (-150, 2700), (-150, 2450), (-150, 1050)])      # up to the floor above, 2600 where there is none, or as the plan says
        self.assertEqual([q.get('foot') for q in p], [500, 2550, None, None, None]); self.assertEqual(p[2]['color'], '#554433'); self.assertEqual((f['y'], f['h'], f['color']), (2700, 180, outside.TIMBER))
        under, edge, beams = (unary_union([Polygon(r[0], r[1:]) for r in f[k]]) for k in ('under', 'edge', 'beams')); house = box(0, 0, 10000, 7000)
        self.assertGreater(len(f['beams']), 8); self.assertLess(under.intersection(house).area, 1e3); self.assertLess(edge.intersection(house).area, 1e3); self.assertLess(beams.difference(under.buffer(1)).area, 1e3); self.assertLess(beams.intersection(edge).area, 1e3)
        js = "const {buildOutside}=require('./drafttour/viewer/outside.js'),q=buildOutside(require('./drafttour/vendor/three.min.js'),JSON.parse(require('fs').readFileSync(0)));console.log(JSON.stringify(q.parts.map(p=>[p.name,q.mats[p.mat].c])))"
        ran = subprocess.run(['node', '-e', js], cwd=ROOT, input=json.dumps(o.data), capture_output=True, text=True, encoding='utf-8'); self.assertEqual(ran.returncode, 0, ran.stderr)
        made = {tuple(q) for q in json.loads(ran.stdout)}; self.assertLessEqual({('Posts', outside.TIMBER), ('Posts', '#554433'), ('Posts', '#f1efe9'), ('Posts', '#ffffff'), ('Frame', outside.TIMBER)}, made)
        for change, said in ((dict(at=[5000, 3000]), 'in the building'), (dict(at=[15000, 3000], width=20), 'width must be from'), (dict(at=[15000, 3000], foot_color='red'), 'foot_color needs'), (dict(at=[15000]), 'give at')):
            raw = outside_shapes.timbered(); raw['outside']['posts'] = [change]
            with self.assertRaisesRegex(Exception, said): model.parse(raw, SAMPLE)
        with self.assertRaisesRegex(Exception, 'along must be one of'): model.parse(outside_shapes.timbered(along='up'), SAMPLE)
        raw = outside_shapes.tucked(); raw['floors'][1]['outline'] = [[0, 0], [10000, 0], [10000, 7000], [0, 7000]]; raw['floors'][1]['rooms'][0]['rects'] = [[0, 0, 10000, 7000]]; raw['outside'] = dict(roof=dict(type='none'), frame={})
        self.assertTrue(any('no floor reaches' in w for w in model.parse(raw, SAMPLE).warnings))

    def test_the_frame_is_open_where_stairs_come_up(self):
        for along in ('right', 'down'):
            m = model.parse(outside_shapes.climbed(along=along), SAMPLE); f, hole = m.outside.data['frames'][0], m.floors[1].below[0].hole; clear = hole.buffer(-outside.FRAME['lip'] - 1)
            under, edge, beams = (unary_union([Polygon(r[0], r[1:]) for r in f[k]]) for k in ('under', 'edge', 'beams'))
            for name, g in (('under', under), ('edge', edge), ('beams', beams)): self.assertLess(g.intersection(clear).area, 1, f'{name} {along}')
            self.assertLess(hole.buffer(60, join_style='mitre').difference(hole).difference(edge).area, 1e3)      # timber all around it
            whole = model.parse(outside_shapes.timbered(False, along=along), SAMPLE).outside.data['frames'][0]; self.assertGreater(len(whole['beams']), 5); self.assertLess(beams.difference(unary_union([Polygon(r[0], r[1:]) for r in whole['beams']])).area, 1e3)      # the other beams stay where they were

    def test_a_deck_open_to_the_sky_is_pictured_in_daylight(self):
        shots = render.cameras(model.parse(outside_shapes.tucked(), SAMPLE), [], True, True, 640, 1)
        self.assertEqual({s['name'] for s in shots if 'bright' in s and s['floor']}, {'Upper deck'}); self.assertTrue(any('bright' not in s for s in shots))
        lit = [next(s['bright'] for s in render.cameras(m, [], False, True, 640, 1) if s['name'] == 'Upper deck') for m in (model.parse(outside_shapes.tucked(), SAMPLE), pano.dark(model.parse(outside_shapes.tucked(), SAMPLE)))]
        self.assertEqual(lit, [render.DAYLIGHT, render.NIGHT])       # the 360° tour shows it at night as well

    def test_stairs_that_start_in_the_garden(self):
        """The garden's own floor says whether their foot is free, not that of the house."""
        def said(**outside):
            raw = outside_shapes.tucked(); raw['outside'] |= dict(plot=[-5000, -5000, 25000, 12000]) | outside
            raw['floors'][1] |= dict(outline=[[10000, 0], [18000, 0], [18000, 7000], [10000, 7000]], rooms=[dict(name='Upper deck', rects=[[10000, 0, 18000, 7000]], balcony='timber', ceiling='sky')])
            raw['floors'][0]['stairs'] = [dict(at=[13500, 1000, 17500, 2000], up='left')]
            m = model.parse(raw, SAMPLE); return [w for w in m.warnings if 'foot of the stairs' in w]
        self.assertEqual(said(), [])
        self.assertRegex(' '.join(said(low_walls=[dict(at=[17500, 500, 18600, 2500], height=2000)])), 'is blocked')

    def test_nobody_walks_through_the_parked_glass_of_a_sliding_door(self):
        """Seen from the garden too, only the open part of the doorway is free."""
        raw = dict(name='Glass', ceiling=2700, outline=[[0, 0], [8000, 0], [8000, 6000], [0, 6000]], walls=[[0, 0, 8000, 200], [0, 5800, 8000, 6000], [0, 0, 200, 6000], [7800, 0, 8000, 6000]], rooms=[dict(name='Living', rects=[[200, 200, 7800, 5800]])],
                   doors=[dict(at=[7800, 1000, 8000, 5000], swing='right', hinge='top', slide='panel', double=True, panels=4, outside=True)], outside=dict(plot=[-4000, -4000, 14000, 10000]))
        m = model.parse(raw, SAMPLE); g = m.outside.data['grid']; free = outside_shapes.cells(g)
        at = lambda x, d: bool(free[int((d - g['y0']) // g['cell']) * g['nx'] + int((x - g['x0']) // g['cell'])])
        self.assertTrue(m.doors[0].block); self.assertTrue(at(7900, 3000))
        for a, b, c, e in m.doors[0].block: self.assertFalse(at((a + c) / 2, (b + e) / 2))

    def test_low_walls_around_a_yard_carry_no_roof(self):
        """The roof stops at the house. A wall up to the ceiling, or one beside a room, still lies under it."""
        def roof(height, sky=True):
            raw = dict(name='Yard', ceiling=2700, outline=[[0, 0], [12000, 0], [12000, 6000], [0, 6000]], walls=[[4000, 0, 12000, 200], [4000, 5800, 12000, 6000], [4000, 0, 4200, 6000], [11800, 0, 12000, 6000], dict(path=[[4000, 100], [100, 100], [100, 5900], [4000, 5900]], thickness=200, height=height)],
                       rooms=[dict(name='Living', rects=[[4200, 200, 11800, 5800]]), dict(name='Yard', rects=[[200, 200, 4000, 5800]], **(dict(ceiling='sky') if sky else {}))], outside=dict(plot=[-4000, -4000, 16000, 10000], roof=dict(type='gable', ridge='across', overhang=0)))
            return unary_union([Polygon(q[0], q[1:]) for f in model.parse(raw, SAMPLE).outside.data['roof']['faces'] for q in f['polys']])
        self.assertAlmostEqual(roof(2000).bounds[0], 4000, delta=1); self.assertAlmostEqual(roof(2000).area / 1e6, 48, delta=.1)
        self.assertLess(roof(2700).bounds[0], 1); self.assertLess(roof(2000, sky=False).bounds[0], 1)

    def test_plants_beyond_the_plot(self):
        """They stand around the plot and never on it, and leave the side of the sea and its beach free."""
        for raw in (sample(beyond='tree', planting='realistic'), outside_shapes.shore('right', beyond='palm', planting='realistic')):
            d = model.parse(raw, SAMPLE).outside.data; a, b, c, e = d['bounds']
            got = json.loads(subprocess.run(['node', '-e', "const o=require('./drafttour/viewer/outside.js');console.log(JSON.stringify(o.beyondPlants(JSON.parse(require('fs').readFileSync(0,'utf8')))))"], input=json.dumps(d), capture_output=True, text=True, encoding='utf-8', check=True, cwd=ROOT).stdout)
            self.assertEqual(set(got), {'up', 'down', 'left', 'right'} - ({d['shore']['side']} if 'shore' in d else set())); every = [p for them in got.values() for p in them]
            self.assertGreater(len(every), 40); self.assertLess(len(every), 220); self.assertFalse([p for p in every if a < p['x'] < c and b < p['d'] < e]); self.assertEqual({p['type'] for p in every}, {d['beyond'], 'shrub'})
            if 'shore' in d: self.assertLess(max(p['x'] for p in every), d['shore']['start'])
            self.assertTrue({'plants', 'bark'} <= web.grounds(d))
        self.assertNotIn('beyond', load().outside.data)
        for said, change in (('need planting: realistic', dict(beyond='palm', planting='simple')), ('must be one of', dict(beyond='cactus', planting='realistic'))):
            with self.subTest(said), self.assertRaisesRegex(model.PlanError, said): load(**change)

    def test_climbing_plants(self):
        wall = dict(at=[-3000, 1000, -2800, 5000], height=2200)
        o = load(low_walls=[wall], plants=[dict(type='climber', at=[-2600, 3000]), dict(type='climber', at=[-3300, 3000], color='#e6762f', height=2000), dict(type='climber', at=[-1500, 5500])]).outside.data['plants']
        self.assertEqual([(q.get('n'), q.get('gap'), q['color'], q['h']) for q in o], [([1, 0], 200, outside.BLOOM, 2600), ([-1, 0], 300, '#e6762f', 2000), (None, None, outside.BLOOM, 2600)])
        with self.assertRaisesRegex(model.PlanError, 'color is for the flowers of a climber'): load(plants=[dict(type='palm', at=[-2600, 3000], color='#e6762f')])

    def test_the_editor_makes_the_same(self):
        """The editor's own script, which draws the 3D view and tours without Studio, against the build: roofs, pools, fence, ground and where one can walk."""
        gable = dict(type='gable', pitch=32, overhang=500, dormers=[dict(at=[6500, 8800], width=1800, height=1000)], windows=[dict(at=[10200, 5000])])
        made = {'sample': sample(), 'dormers': sample(roof=gable), 'flat': sample(roof='flat'), 'shed': sample(roof=dict(type='shed', pitch=12, rise='left')), 'no roof': sample(roof='none'), 'terrace': terrace(),
                'terrace, gable': terrace(roof=dict(type='gable', pitch=40), fence=dict(type='wall', gates=[dict(at=[4500, 13000])])),
                'pools': sample(pools=[dict(at=[8000, 12000, 12000, 15000], form='kidney', waist='down', deep='left'), dict(at=[13000, 12500, 16000, 15000], form='oval', name='Splash')]),
                'pool with steps': sample(pools=[dict(at=[8000, 12000, 16000, 16000], form='roman', shallow=1000, shelf='left', steps=dict(side='left'), bench='right')]),
                'sharp': outline([[0, 0], [12000, 0], [3000, 5000], [0, 5000]], dict(type='hip', pitch=35, overhang=600)), 'bay': outline([[0, 0], [8000, 0], *BAY, [8000, 7000], [0, 7000]], dict(type='hip', pitch=35, overhang=600))}
        half = [dict(at=[3800, 10500, 7800, 11700], up='up', form='curved'), dict(at=[500, 13100, 3500, 14000], up='down', form='curved', color='#998877')]
        made |= {'curved steps': levels(steps=half), 'curved steps to the side': levels(areas=[dict(type='grass', at=[3000, 12000, 9000, 20000], level=600)], pools=[], low_walls=[], lights=[], steps=[dict(at=[1000, 13000, 3000, 18000], up='right', form='curved'), dict(at=[9000, 13000, 11000, 18000], up='left', form='curved')]),
                 'levels': levels(), 'levels, without steps': levels(steps=[]), 'levels, door steps on a terrace': levels(drop=1000, steps=[]),
                 'levels, one on another': levels(areas=[dict(type='grass', shape=[[-5000, 12000], [12000, 13000], [9000, 22000], [-5000, 22000]], level=300), dict(type='paving', at=[-2000, 15000, 3000, 19000], level=600), dict(type='gravel', at=[4000, 20000, 6000, 21000], level=0),
                                                         dict(type='flowerbed', at=[-3000, 16000, 1000, 20000])], pools=[], steps=[dict(at=[3000, 16000, 4000, 17200], up='left'), dict(at=[4000, 7000, 5000, 9000], up='up')], lights=[])}
        made['sunken'] = levels(plot=[-5000, -5000, 20000, 22000], areas=[dict(type='paving', at=[13000, 12000, 18000, 18000], level=-300), dict(type='gravel', at=[13000, 15000, 18000, 18000], level=-600), dict(type='grass', at=[17000, 11000, 19000, 13000], level=300)], pools=[], plants=[],
                                steps=[dict(at=[14000, 12000, 15500, 12300], up='up')], low_walls=[dict(at=[12700, 12000, 13000, 18000]), dict(at=[13500, 13500, 15000, 13800])], lights=[])
        lagoon = outside_shapes.lagoon; made |= {'over water': lagoon(), 'over water, no steps': lagoon(steps=[], pools=[], drop=700), 'over water, a high deck': lagoon(areas=[dict(type='decking', at=[-3000, 7000, 11000, 13000], level=300), dict(type='paving', at=[-3000, 14000, 2000, 18000])], steps=[], low_walls=[dict(at=[-3000, 12700, 1500, 13000])]),
                 'over water, no decks': lagoon(areas=[], steps=[], lights=[])}
        made |= {f'the sea {side}': outside_shapes.shore(side) for side in outside.SIDES} | {'the roof under a deck': outside_shapes.tucked(), 'stairs through a deck': outside_shapes.climbed(), 'the same at both ends': outside_shapes.tucked(overhang_ends=1500), 'a gable with a point': outside_shapes.tucked(overhang_ends=[400, 800], overhang_ridge=[400, 3800]), 'a deck on posts': outside_shapes.timbered(), 'its beams the long way': outside_shapes.timbered(False, along='down', spacing=900, height=240), 'points at both ends': outside_shapes.tucked(overhang_ends=600, overhang_ridge=2000)}
        made |= {f'a named place {k} a pool': sample(**q) for k, q in NAMED.items()}
        made['trees around'] = sample(beyond='tree', planting='realistic')
        for side, at in dict(right=[17000, 9000], left=[-7000, 9000], down=[9000, 15000], up=[9000, -8000]).items():      # the fence goes on along the top of the beach
            made[f'a gate to the beach {side}'] = outside_shapes.shore(side, fence=dict(type='hedge', beach=900, gates=[dict(at=at, width=1600, leaf='boards'), dict(at=[at[0] + 3000 * (side in ('up', 'down')), at[1] - 4000 * (side in ('left', 'right'))], width=1000)]))
        made['gates with leaves'] = sample(fence=dict(type='bars', height=1300, gates=[dict(at=[8500, -7000], width=1000, leaf='bars'), dict(at=[-6000, 4000], width=3000, leaf='boards')]))
        made['a gate on raised ground'] = levels(fence=dict(type='wall', gates=[dict(at=[-5000, 15000], width=1400, leaf='boards')]))
        made['climbers'] = sample(low_walls=[dict(at=[-3000, 1000, -2800, 5000], height=2200, finish='boards')], plants=[dict(type='climber', at=[-2600, 3000]), dict(type='climber', at=[-3300, 3000], color='#e6762f', height=2000), dict(type='climber', at=[-200, 3000]), dict(type='climber', at=[-1500, 5500])])
        built = [model.parse(raw, SAMPLE) for raw in made.values()]
        got = outside_shapes.javascript([[raw['outside'], *outside_shapes.given(m)] for raw, m in zip(made.values(), built)])
        for name, m, mine in zip(made, built, got, strict=True):
            with self.subTest(name=name):
                self.assertNotIn('error', mine)
                self.assertEqual(outside_shapes.apart(json.loads(json.dumps(m.outside.data)), mine), [])

    def test_editor_draws_the_same_pools(self):
        """Every form, turned every way, with every kind of steps on every side, in both languages: the same water, treads and ladder, or the same words when they do not fit."""
        turns = {'kidney': [dict(waist=w) for w in outside.SIDES], 'l_shape': [dict(corner=c) for c in pools.CORNERS], 'freeform': [dict(corner=c) for c in pools.CORNERS]}
        made = [dict(at=at, form=form, shallow=900, **turn) for form in pools.FORMS for turn in turns.get(form, [{}]) for at in ([100, 200, 9100, 5200], [100, 200, 4100, 9200])]
        entries = [dict(steps=dict(side=side, form=form, along=along)) for side in outside.SIDES for form in pools.ENTRIES for along in (0, 50, 80)] + [dict(steps=dict(side='left', width=1500, along=100), shelf='left'), dict(bench='right', steps=dict(side='left')),
                   dict(bench='all'), dict(shelf='up', steps=dict(side='up', form='curved')), dict(shelf='down', bench='up'), dict(steps=dict(side='up', form='ladder'), bench='up'), dict(shallow=0), dict(shallow=300, steps=dict(side='left')), dict(overflow='all', edge=500),
                   dict(shelf='left', shelf_width=3000, shelf_depth=900, steps=dict(side='left'), depth=1600), dict(shelf='up', shelf_width=1000, shelf_depth=850, steps=dict(side='up')), dict(shelf='left', shelf_width=2400, shelf_depth=200, steps=dict(side='left', form='square', along=0))]
        made += [dict(at=[100, 200, 9100, 5200], form='rounded', overflow=over) for over in (['right'], ['down', 'left'], ['up', 'down'])] + [dict(at=[100, 200, 9100, 5200], steps=dict(side=side, form='curved', platform=True, along=30), depth=1400) for side in ('up', 'left', 'right', 'down')] + [dict(at=[100, 200, 9100, 5200], form='rounded', edge=0, steps=dict(side='left', form='curved', width=1600, platform=True))]
        made += [dict(at=[100, 200, 9100, 5200], overflow=over) for over in (['down'], ['down', 'right'], ['up', 'left', 'down'], ['left', 'right'])]
        made += [p | e for p in made for e in entries]
        rules = json.dumps(dict(forms=pools.FORMS)); part = lambda name: (ROOT / 'drafttour/editor' / name).read_text(encoding='utf-8')
        code = (f"const DATA={{outsideRules:{rules}}},tenth=v=>Math.round(v*10)/10,boxRing=([a,b,c,d])=>[[a,b],[c,b],[c,d],[a,d]];const bounds=r=>[0,1].map(k=>Math.min(...r.map(p=>p[k]))).concat([0,1].map(k=>Math.max(...r.map(p=>p[k]))));" +
                '\n'.join(map(part, ('regions.js', 'outsideshape.js', 'gardenpools.js', 'garden.js'))) +
                "\nconsole.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0,'utf8')).map(p=>{try{return poolShape(p).data;}catch(e){return e.message;}})));")
        fit = 0
        for p, theirs in zip(made, outside_shapes.node(code, json.dumps(made)), strict=True):
            try: mine = outside.pool(p, outside.pool_shape(p))
            except ValueError as e: mine = str(e)
            with self.subTest(pool=p):
                if isinstance(mine, str) or isinstance(theirs, str): self.assertEqual(mine, theirs); continue
                fit += 1
                off = lambda a, b: outside_shapes.shapes(a).symmetric_difference(outside_shapes.shapes(b)).buffer(-1).area
                self.assertLess(off(mine['water'], theirs['water']), 3000); self.assertLess(off(mine['edge'], theirs['edge']), 3000)
                self.assertEqual((mine.get('fall'), 'over' in mine), (theirs.get('fall'), 'over' in theirs)); self.assertTrue(all(off(a, b) < 3000 for a, b in zip(mine.get('over', ()), theirs.get('over', ()))))
                self.assertEqual(len(mine.get('treads', ())), len(theirs.get('treads', ()))); self.assertEqual(mine.get('ladder'), theirs.get('ladder'))
                for a, b in zip(mine.get('treads', ()), theirs.get('treads', ())): self.assertAlmostEqual(a['z'], b['z'], delta=.11); self.assertLess(off(a['polys'], b['polys']), 3000)
        self.assertGreater(fit, len(made) * .6)

    def test_what_is_in_a_pool(self):
        """Steps one can climb, each inside the water, and clear words when something does not fit."""
        at = [8000, 12000, 16000, 16000]; one = lambda **p: load(areas=None, steps=None, low_walls=None, pools=[dict(at=at, **p)]).outside.data['pools'][0]
        for form in pools.FORMS:
            p = one(form=form, shallow=1000, steps=dict(side='left', form='curved')); water = outside_shapes.shapes(p['water']); z = [t['z'] for t in p['treads']]
            self.assertLessEqual(max(b - a for a, b in zip([0, *z], z)), pools.RISE + .2, form); self.assertEqual(z, sorted(z))
            shapes = [outside_shapes.shapes(t['polys']) for t in p['treads']]
            for k, s in enumerate(shapes): self.assertLess(s.difference(water.buffer(2)).area, 1, form); self.assertLess(shapes[k - 1].difference(s.buffer(2)).area if k else 0, 1)
            self.assertAlmostEqual(water.bounds[2] - water.bounds[0], 8000, delta=1); self.assertAlmostEqual(water.bounds[3] - water.bounds[1], 4000, delta=1)
        self.assertEqual(one()['treads'] if 'treads' in one() else None, None)             # as before
        self.assertEqual(one(shelf='left', steps=dict(side='left'))['treads'][0]['z'], 250)
        shelf, *steps = [outside_shapes.shapes(t['polys']) for t in one(shelf='left', steps=dict(side='left', form='curved'))['treads']]; self.assertTrue(steps and all(s.intersection(shelf).area < 1 for s in steps))      # they start at its end
        self.assertEqual(one(steps=dict(side='up', form='ladder'))['ladder'], dict(at=[12000, 12000], way=[0, -1], depth=1500))
        self.assertEqual(one(shallow=0)['depth'], [0, 1500])
        deep = one(shelf='left', shelf_width=3000, shelf_depth=900, depth=1600, steps=dict(side='left')); self.assertEqual([t['z'] for t in deep['treads']], [225, 450, 675, 900])       # down onto the shallow part
        self.assertEqual([round(pools.under(deep, x, 14000)) for x in (8100, 10900, 11100)], [225, 900, 1600])
        spill = one(overflow=['down', 'right']); whole = outside_shapes.shapes(one(edge=600)['edge']); rim, channel, stone = map(outside_shapes.shapes, (*spill['over'], spill['edge']))
        self.assertAlmostEqual((rim.area + channel.area + stone.area) / whole.area, 1, 4); self.assertLess(rim.intersection(channel).area + rim.intersection(stone).area + channel.intersection(stone).area, 100)
        self.assertEqual([round(v) for v in rim.union(channel).bounds], [8000, 12000, 16480, 16480]); self.assertEqual(spill['fall'], 20)
        for k, x in (('dry', 5000), ('wet', 9000)):                                     # a table on the grass, and in the shallow water
            raw = sample(pools=[dict(at=at, shelf='left', shelf_depth=200)], areas=None, steps=None, low_walls=None); raw['items'] = [dict(type='table', at=[x, 14000, x + 800, 14800])]
            m = model.parse(raw, SAMPLE); made = next(i for i in m.floors[0].items if i.type == 'table').opts['above_floor']
            if k == 'dry': dry = made
        self.assertEqual(dry - made, 200)
        round_ = one(form='rounded', overflow=['right']); rim, channel = map(outside_shapes.shapes, round_['over']); bend = pools.bend(at)      # the pebbles go around the two corners of that side, and no further
        self.assertAlmostEqual(channel.bounds[0], at[2] - bend, delta=1); self.assertAlmostEqual(channel.bounds[2], at[2] + 480, delta=1); self.assertEqual(len(getattr(channel, 'geoms', [channel])), 1); self.assertGreater(channel.area, 240 * (at[3] - at[1]))
        flat = one(steps=dict(side='left', form='curved', width=1400, platform=True)); top = outside_shapes.shapes(flat['treads'][0]['polys']); self.assertEqual(flat['treads'][0]['z'], 0); self.assertAlmostEqual(top.area / (math.pi * 700**2 / 2), 1, delta=.01)
        self.assertAlmostEqual(outside_shapes.shapes(flat['edge']).bounds[0], at[0] - 700, delta=1)      # the other half lies on the ground
        for said, steps, more in (('platform is true or false', dict(side='left', platform=True), {}), ('platform is true or false', dict(side='left', form='curved', platform=1), {}), ('without a shelf', dict(side='left', form='curved', platform=True), dict(shelf='left'))): self.wrong(said, pools=[dict(at=at, steps=steps, **more)])
        self.wrong('go with shelf', pools=[dict(at=at, shelf_depth=300)]); self.wrong('single sides of a rectangle', pools=[dict(at=at, form='oval', overflow=['up'])]); self.wrong('overflow must be', pools=[dict(at=at, overflow='up')])
        self.wrong('Make the shelf longer', pools=[dict(at=at, shelf='left', shelf_width=700, shelf_depth=900, steps=dict(side='left'))])
        self.wrong('the steps need', pools=[dict(at=[8000, 12000, 9500, 15000], steps=dict(side='left'))])
        self.wrong('it needs no steps', pools=[dict(at=at, shallow=0, steps=dict(side='left'))])
        self.wrong('a ladder needs a side without', pools=[dict(at=at, bench='all', steps=dict(side='left', form='ladder'))])
        self.wrong('"side" is missing', pools=[dict(at=at, steps=dict(form='ladder'))]); self.wrong('a ladder has no width', pools=[dict(at=at, steps=dict(side='up', form='ladder', width=900))])
        self.wrong('corner is for', pools=[dict(at=at, corner='up_left')]); self.wrong('too shallow for a bench', pools=[dict(at=at, depth=400, bench='left')])
        self.wrong('expected "key: value"', pools=[dict(at=at, steps='left')])


if __name__ == '__main__':
    unittest.main()

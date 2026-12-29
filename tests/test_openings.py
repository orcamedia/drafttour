"""Designed windows and doors of glass panels: what a plan may say, and that the tour, the drawing and the light have them."""
import copy
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import ezdxf
import yaml

from drafttour import cad, doors, dxf, model, openinglist, openings, photofinish, web
from drafttour.bake import NODE, program

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'examples/windows-and-doors.yaml'
RAW = yaml.safe_load(PLAN.read_text(encoding='utf-8'))


def plan(change=lambda raw: None):
    raw = copy.deepcopy(RAW); change(raw)
    return model.parse(raw, PLAN)


def window(i=0, **o):
    def change(raw): raw['windows'][i] = {k: v for k, v in raw['windows'][i].items() if k in ('at', 'sill', 'head')} | o
    return change


def door(i=0, **o):
    def change(raw): raw['doors'][i].update(o)
    return change


class Openings(unittest.TestCase):
    def test_panes_share_the_window(self):
        q = plan().windows[0].design
        self.assertEqual((q['us'][0], q['us'][-1], q['zs'][0], q['zs'][-1]), (22.5, 2377.5, 1977.5, 22.5))
        wide = [b - a - 45 for a, b in zip(q['us'], q['us'][1:])]
        self.assertAlmostEqual(wide[1], 2 * wide[0], delta=.3); self.assertAlmostEqual(wide[0], wide[2], delta=.3)
        self.assertEqual(q['opens'], [['fixed'] * 3, ['left', 'fixed', 'right']])             # a list is for the highest row

    def test_left_is_left_from_inside(self):
        """On each of the four walls: the side of the plan where the hinge of a pane on the left is."""
        walls = dict(top=[1000, 0, 2000, 150], bottom=[7600, 5350, 8600, 5500], left=[0, 1000, 150, 2000], right=[8850, 200, 9000, 1100])
        for wall, low in (('top', True), ('bottom', False), ('left', False), ('right', True)):
            def change(raw): raw['windows'] = [dict(at=walls[wall], sill=900, head=2100, opens='left')]
            w = plan(change).windows[0]; hinge = openings.lines(w)[1][0][0]
            with self.subTest(wall=wall):
                along = hinge[1] - w.at[1] if w.v else hinge[0] - w.at[0]
                self.assertEqual(along < 300, low)
                across = [p[0] if w.v else p[1] for p in openings.lines(w)[1][0]]                  # it turns away from the room
                self.assertTrue(max(across) <= 150 if wall in ('top', 'left') else min(across) >= (8850 if w.v else 5350))

    def test_a_window_without_a_design_is_as_it_was(self):
        m = plan(window(0)); self.assertIsNone(m.windows[0].design); self.assertNotIn('design', web.data(m, m.floors)['windows'][0])
        text = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8')
        for mark in ('skyhole', 'corner', 'design', 'arch', 'relief'): text = re.sub(rf'/\*{mark}\*/.*?/\*end{mark.capitalize()}\*/', '', text, flags=re.S)        # one after the other: some are inside others
        self.assertFalse(re.search(r'designed\(|design\)|frosted|look\b', text))

    def test_panels_and_tracks(self):
        q = doors.slide('panel', [0, 0, 3000, 150], False, [0, 1], [True], False, True, 3, 3)
        self.assertEqual([k['stay'] for k in q['leaves']], [True, False, False]); self.assertEqual([k['rest'][0] for k in q['leaves']], [0, 1000, 2000])
        self.assertEqual(sorted({k['h'][1] for k in q['leaves']}), [9, 53, 97])                    # each on a track of its own
        q = doors.slide('panel', [0, 0, 4000, 150], False, [0, 1], [True], False, True, 4, 2)
        self.assertEqual([k['stay'] for k in q['leaves']], [True] * 3 + [False]); self.assertEqual(q['leaves'][3]['rest'][0], 3000)
        self.assertEqual(json.dumps(doors.slide('panel', [0, 0, 3000, 150], False, [0, 1], [True], False, True)), json.dumps(doors.slide('panel', [0, 0, 3000, 150], False, [0, 1], [True], False, True, 2, 2)))
        thin = plan(lambda raw: (raw['walls'].__setitem__(1, [0, 5400, 9000, 5500]), raw['doors'][0].update(at=[1200, 5400, 5400, 5500]), raw['doors'][2].update(at=[6500, 5400, 7400, 5500]), raw['rooms'][0].update(rects=[[150, 150, 8850, 5400]])))
        self.assertEqual(sum(not k['stay'] for k in thin.doors[0].leaves), 1)                       # a wall of 100 has room for two tracks

    def test_height_of_a_door(self):
        m = plan(); self.assertEqual([d.high for d in m.doors], [2500, 2100, 2300])
        at = lambda x, d, z: any(z0 <= z < z1 and any(model.Polygon(p[0], p[1:]).contains(model.Point(x, d)) for p in polys) for z0, z1, polys in m.bands)
        self.assertFalse(at(3000, 5425, 2400)); self.assertTrue(at(3000, 5425, 2600)); self.assertTrue(at(8925, 3000, 2200))

    def test_what_a_door_is_made_of(self):
        room = dict(name='Made up', ceiling=2700, outline=[[0, 0], [9000, 0], [9000, 6000], [0, 6000]], walls=[[0, 0, 9000, 200], [0, 3000, 5000, 3150], [0, 5800, 9000, 6000]], partitions=[dict(line=[5000, 3075, 9000, 3075])],
                    rooms=[dict(name='Front', rects=[[0, 3150, 9000, 5800]]), dict(name='Back', rects=[[0, 200, 9000, 3000]])])
        def made(*own, **more): return model.parse(dict(room, doors=[dict(at=[1000, 3000, 1900, 3150], swing='down', hinge='left', **more), *own]), ROOT / 'plan.yaml')
        look = lambda m: [{k: d[k] for k in ('cloth', 'paint') if k in d} for d in web.data(m, m.floors)['doors']]
        walnut = photofinish.KINDS['walnut_veneer']
        pair = dict(at=[2500, 3000, 4000, 3150], swing='down', double=True)
        m = made(dict(pair, finish='white_marble', color='#eeddcc'), dict(at=[6000, 3060, 6900, 3090], swing='down', hinge='left', color='#59645d'), finish='walnut_veneer')
        self.assertEqual(look(m), [dict(cloth=dict(kind='walnut_veneer', color=walnut['color'], scale=walnut['size'], rotation=0, grain=1)), dict(cloth=dict(kind='white_marble', color='#eeddcc', scale=photofinish.KINDS['white_marble']['size'], rotation=0)), dict(paint='#59645d')])
        self.assertEqual([q['glass'] for d in m.doors for q in d.leaves], [False] * 4)      # a pair, and a door in a partition of glass, are solid then
        self.assertEqual(photofinish.used(web.whole(m)['floors']), {'walnut_veneer', 'white_marble'})
        self.assertEqual([r['made'] for r in openinglist.rows(m)[:3]], ['Walnut veneer', 'White marble, #eeddcc', 'Painted #59645d'])
        self.assertEqual(look(made()), [{}]); self.assertTrue(made(pair).doors[1].leaves[0]['glass'])
        for more, words in ((dict(finish='boucle'), 'finish must be one of oak_planks'), (dict(finish=['walnut_veneer']), 'finish must be one of'), (dict(finish=None), 'finish must be one of'), (dict(color='green'), 'color needs a colour'),
                            (dict(finish='walnut_veneer', glass=True), 'not glass'), (dict(color='#59645d', glass='frosted'), 'not glass'), (dict(finish='walnut_veneer', slide='panel'), 'not glass|needs 90|tracks need')):
            with self.subTest(more=more), self.assertRaisesRegex(model.PlanError, words): made(**more)
        with self.assertRaisesRegex(model.PlanError, 'a passage has no door'): model.parse(dict(room, doors=[dict(at=[1000, 3000, 1900, 3150], swing='down', passage=True, finish='walnut_veneer')]), ROOT / 'plan.yaml')

        # drawn: leaf and frame, also of the pair, and the handles as they were. Other plans keep their light
        script = """const V=process.argv[1],T=require(V+'/vendor/three.min.js'),build=require(V+'/viewer/scene.js'),{layCloth}=require(V+'/viewer/things.js');global.buildScene=build;global.layCloth=layCloth;
const f=JSON.parse(require('fs').readFileSync(0,'utf8')),s=build(T,f),n={};for(const p of [...s.panels,...s.parts]) if(/^(door|black)/.test(p.mat)){const k=p.mat+(p.leaf?' leaf':'');n[k]=(n[k]||0)+1;}
const setup=eval('('+require('fs').readFileSync(V+'/viewer/doors.js','utf8').replace(/^\\/\\/.*\\n/,'').trim()+')'),scene=new T.Scene(),skins=new Map(),skin=c=>{const k=c.kind;if(!skins.has(k))skins.set(k,new T.MeshStandardMaterial({name:k}));return skins.get(k);};
setup(T,[{P:f,y:0,SC:s,g:{base:{visible:true}}}],scene,{M:v=>v/1000,posed:(p,q)=>q,baked:true,skin});
const moving=scene.children[0].children.map(g=>{const m=g.children.reduce((a,b)=>{const h=q=>{q.geometry.computeBoundingBox();const o=q.geometry.boundingBox;return o.max.y-o.min.y;};return h(b)>h(a)?b:a;}),{uv,position:p,light}=m.geometry.attributes;let lost=0;
  for(let i=0;i<m.geometry.index.count;i+=3){const [a,b]=[0,1].map(k=>m.geometry.index.getX(i+k));lost=Math.max(lost,Math.abs(Math.hypot(p.getX(a)-p.getX(b),p.getY(a)-p.getY(b),p.getZ(a)-p.getZ(b))-Math.hypot(uv.getX(a)-uv.getX(b),uv.getY(a)-uv.getY(b))));}
  return [m.material.name||'#'+m.material.color.getHexString(),m.material.name?lost<.001:null,light?.count===p.count,uv.array.join()];});
console.log(JSON.stringify({n,moving:moving.map(q=>q.slice(0,3)),apart:moving[1][3]!==moving[2][3]}));"""
        def drawn(m):
            run = subprocess.run([program('node', 'NODE', *NODE), '-e', script, (ROOT / 'drafttour').as_posix()], input=json.dumps(web.data(m, m.floors)), capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(run.returncode, 0, run.stderr[-800:]); return json.loads(run.stdout)
        got = drawn(m); marble = 'door white_marble #eeddcc'
        self.assertEqual({k: v for k, v in got['n'].items() if k.startswith('door') and 'leaf' not in k}, {f"door walnut_veneer {walnut['color']}": 3, marble: 3, 'door #59645d': 3})
        self.assertTrue(got['n'][marble + ' leaf']); self.assertNotIn('door', got['n'])
        self.assertEqual(got['moving'], [['walnut_veneer', True, True], ['white_marble', True, True], ['white_marble', True, True], ['#59645d', None, True]])
        self.assertTrue(got['apart'])                                                       # the two leaves of a pair are not twins
        green = made(pair, dict(pair, at=[2500, 5800, 4000, 6000], glass=False)); green.palette = dict(door='#336644')
        self.assertEqual([q[0] for q in drawn(green)['moving']][0], '#336644')              # the leaves that move have the door colour of the plan
        scene = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8')
        self.assertEqual(len(re.findall(r'/\*doorLook\*/.*?/\*endDoorLook\*/', scene, re.S)), 4)
        self.assertNotRegex(re.sub(r'/\*doorLook\*/.*?/\*endDoorLook\*/', '', scene, flags=re.S), r'\bpaint\b|cloth \|\|')

    def test_what_is_wrong_is_said(self):
        for change, words in ((window(columns=0), 'columns must be'), (window(columns=True), 'columns must be'), (window(rows=[1, -1]), 'rows must be'), (window(columns=2, opens=['left']), 'opens must be'), (window(opens='up'), 'does not know up'),
                              (window(opens=[[['left']]]), 'does not know'), (window(columns=2, opens=[1, 2]), 'opens must be'), (window(frame='white'), 'frame must be'), (window(frame_width=5), 'frame_width'), (window(glass='green'), 'glass must be'), (window(opens_in='yes'), 'opens_in'),
                              (window(columns=2, inside='left'), 'along the wall'), (window(3, columns=9), 'less than 100'), (door(panels=1), 'from 2 to 6'), (door(tracks=4), 'tracks must be'), (door(1, panels=5), 'even number'), (door(2, panels=3), 'are for slide: panel'),
                              (door(height=900), 'from 1800'), (door(height=3500), 'from 1800'), (door(glass='milk'), 'glass must be')):
            with self.subTest(words=words), self.assertRaisesRegex(model.PlanError, words): plan(change)

    def test_opening_without_glass(self):
        """glass: none is a hole in the wall with a sill: nothing stands in it, and its drawing has no strokes."""
        m = plan(window(glass='none', arch='round')); w = m.windows[0]
        self.assertEqual((w.hatch, w.own, w.design, m.windows[1].hatch), (True, None, None, False))
        data = web.data(m, m.floors); self.assertEqual([q.get('hatch') for q in data['windows']], [1] + [None] * (len(m.windows) - 1))
        js = """const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const p=JSON.parse(s);
          const n=(...w)=>{const r=build(T,{...p,windows:w,doors:[],partitions:[]});return [r.parts.filter(p=>/^frame|black/.test(p.mat)).length,r.glass.length,r.panels.filter(p=>p.mat==='black').length];};
          const [w]=p.windows,{hatch,arch,...rest}=w;console.log(JSON.stringify([n(w),n(),n({...w,arch:undefined}),n(rest)]));});"""
        done = subprocess.run([program('node', 'NODE', *NODE), '-e', js], cwd=ROOT, input=json.dumps(data), capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-800:]); arched, none, flat, glazed = json.loads(done.stdout)
        self.assertEqual([arched, flat], [none, none]); self.assertNotEqual(glazed, none)
        with tempfile.TemporaryDirectory() as folder:
            count = lambda q: (cad.draw(q, Path(folder), 'w'), len(ezdxf.readfile(next(Path(folder).glob('*.dxf'))).modelspace().query('*[layer=="A-WINDOW"]')))[1]
            self.assertLess(count(m), count(plan(window())))
        for o in (dict(columns=2), dict(frame='#ffffff'), dict(glazed=True), dict(curtains='blind')):
            with self.subTest(o=o), self.assertRaisesRegex(model.PlanError, 'only an opening'): plan(window(glass='none', **o))

    def test_drawing_reads_back(self):
        m = plan()
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(m, Path(folder), 'w'); path = next(Path(folder).glob('*.dxf'))
            self.assertGreater(len(ezdxf.readfile(path).modelspace().query('LWPOLYLINE[layer=="A-SASH"]')), 5)
            got = dxf.read(path)
        x, y = got.origin
        self.assertEqual(sorted([w.at[0] - x, w.at[1] - y, w.at[2] - x, w.at[3] - y] for w in got.windows), sorted(w.at for w in m.windows)); self.assertEqual(len(got.doors), 3)

    def test_the_tour_has_every_pane(self):
        data = web.data(m := plan(), m.floors)
        js = '''const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const r=build(T,JSON.parse(s));
          const size=l=>{const b=new T.Box3();for(const p of l){p.geo.computeBoundingBox();b.union(p.geo.boundingBox);}return [...b.min.toArray(),...b.max.toArray()];};
          console.log(JSON.stringify({frames:[0,1,2,3,4].map(i=>size(r.parts.filter(p=>p.mat==='frame'+i))),colour:r.MATS.frame0.c,panes:r.glass.filter(p=>!p.leaf).length,through:r.panels.filter(p=>['frosted','tinted'].includes(p.mat)).every(p=>p.free),frosted:r.panels.filter(p=>p.mat==='frosted').length,bad:r.parts.some(p=>[...p.geo.attributes.position.array].some(v=>!Number.isFinite(v)))}));})'''
        done = subprocess.run([program('node', 'NODE', *NODE), '-e', js], cwd=ROOT, input=json.dumps(data), capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-800:]); got = json.loads(done.stdout)
        for w, (x0, y0, z0, x1, y1, z1) in zip(m.windows, got['frames']):
            along = (z0, z1, w.at[1], w.at[3]) if w.v else (x0, x1, w.at[0], w.at[2])
            with self.subTest(at=w.at):
                self.assertAlmostEqual(along[0] * 1000, along[2], delta=1); self.assertAlmostEqual(along[1] * 1000, along[3], delta=1)
                self.assertAlmostEqual(y0 * 1000, w.sill, delta=1); self.assertAlmostEqual(y1 * 1000, w.head, delta=1)
        self.assertEqual((got['colour'], got['panes'], got['through'], got['frosted'], got['bad']), ('#f4f3ef', 6 + 2 + 1, True, 4, False))      # frosted: a pane and a door, seen from both sides


if __name__ == '__main__':
    unittest.main()

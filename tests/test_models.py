"""Realistic furniture models."""
import base64
import json
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path
import numpy as np
import yaml
from drafttour import editor, model, models, packs, web
from drafttour.symbols import SYMBOLS

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / 'projects/_starter/plan.yaml'


def glb(g, data=b''):
    j = json.dumps(g).encode(); j += b' ' * (-len(j) % 4)
    body = struct.pack('<I4s', len(j), b'JSON') + j + struct.pack('<I4s', len(data), b'BIN\0') + data
    return struct.pack('<4sII', b'glTF', 2, 12 + len(body)) + body


def block(node=None, **more):
    """A plain 2 x 1 x 0.5 m wedge without normals or pictures."""
    data = struct.pack('<12f', 0, 0, 0, 2, 0, 0, 0, 1, 0, 0, 0, .5) + struct.pack('<12H', 0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3)
    return glb(dict(asset=dict(version='2.0'), scenes=[dict(nodes=[0])], nodes=[dict(mesh=0, **(node or {}))], meshes=[dict(primitives=[dict(attributes=dict(POSITION=0), indices=1)])],
                    accessors=[dict(bufferView=0, componentType=5126, type='VEC3', count=4), dict(bufferView=1, componentType=5123, type='SCALAR', count=12)],
                    bufferViews=[dict(buffer=0, byteOffset=0, byteLength=48), dict(buffer=0, byteOffset=48, byteLength=24)], buffers=[dict(byteLength=72)], **more), data)


class ModelTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.home = Path(d.name) / 'house'; self.home.mkdir()
        self.raw = yaml.safe_load(STARTER.read_text(encoding='utf-8'))

    def load(self, **item):
        raw = {**self.raw, 'items': [dict(type='chair', at=[2500, 3500], model='armchair') | item]}
        return model.parse(raw, self.home / 'plan.yaml')

    def test_embedded_model(self):
        asset = models.unpack(block())
        self.raw['custom_models'] = {'custom_wedge': asset}
        m = self.load(model='custom_wedge')
        self.assertEqual(models.used([m]), self.raw['custom_models'])
        for change in (dict(idx='////'), dict(map='https://example.org/image.png'), dict(n=-1), dict(t=4)):
            with self.subTest(change=change), self.assertRaisesRegex(model.PlanError, 'custom_models'):
                self.raw['custom_models']['custom_wedge'] = dict(asset, prims=[dict(asset['prims'][0], **change)])
                self.load(model='custom_wedge')

    def test_library(self):
        for n in models.LIBRARY:
            q = models.read(models.find(n, self.home))
            self.assertLess(q['triangles'], 11000, n); self.assertLess(len(json.dumps(q)), 450_000, n)
            self.assertTrue(all('map' in p or p.get('diffuser') for p in q['prims']) or models.LIBRARY[n]['source'] in ('make.py', 'originals.cjs'), n)     # a bulb needs no picture
        self.assertEqual({p.stem for p in models.HERE.glob('*.glb')}, set(models.LIBRARY) - set(packs.known()))     # our own; those of a collection are kept once on the computer

    def test_original_collection(self):
        entries = {k: v for k, v in models.LIBRARY.items() if v['source'] == 'originals.cjs'}
        self.assertEqual(len(entries), 368)
        kinds = {}
        for k, v in entries.items(): kinds.setdefault(k.split('_', 1)[1], set()).add(v['style'])
        self.assertEqual((len(kinds), {len(styles) for styles in kinds.values()}), (46, {8}))       # every kind in every style
        self.assertEqual(len({v['group'] for v in entries.values()}), 11)
        self.assertEqual(len({v['style'] for v in entries.values()}), 8)
        assets = {k: models.read(models.find(k, None)) for k in entries}
        self.assertEqual(len({tuple(a['size']) for a in assets.values()}), len(entries))
        # a shape of its own, but for three in each of five kinds (four lamps and the herb pot), which are another one made larger or smaller
        self.assertGreaterEqual(len({tuple(p['pos']['d'] for p in a['prims']) for a in assets.values()}), len(entries) - 15)
        self.assertLess(len(models.script(assets)), 1_250_000)
        self.assertEqual(list(models.used([self.load(model='arc_lounge_chair')])), ['arc_lounge_chair'])

    def test_styled_home(self):
        """The example home can be furnished in each of the eight styles by changing one word."""
        text = (ROOT / 'examples/styled-home.yaml').read_text(encoding='utf-8')
        styles = {k.split('_', 1)[0]: v['style'] for k, v in models.LIBRARY.items() if v['source'] == 'originals.cjs'}
        self.assertEqual(len(styles), 8)
        for word, style in styles.items():
            with self.subTest(style=style), tempfile.TemporaryDirectory() as home:
                plan = Path(home) / 'plan.yaml'; plan.write_text(text.replace('birch_', word + '_'), encoding='utf-8')
                m = model.load(plan)
                self.assertEqual(m.warnings, [])
                self.assertEqual({models.LIBRARY[n]['style'] for n in models.used([m]) if 'style' in models.LIBRARY[n]}, {style})

    def test_original_shapes(self):
        """A round part has the sides that its size needs, and a counter stool fits under a counter."""
        for key, meta in models.LIBRARY.items():
            if meta['source'] != 'originals.cjs': continue
            raw = models.find(key, None).read_bytes(); g = json.loads(raw[20:20 + struct.unpack_from('<I', raw, 12)[0]])
            for node in g['nodes']:
                part = g['meshes'][node['mesh']]['primitives'][0]; corners = g['accessors'][part['attributes']['POSITION']]['count']
                wide, tall, deep = (v * 1000 for v in node['scale'])
                if corners == 100: self.assertLess(max(wide, deep), 250, key)       # a cylinder of 16 sides
                if corners == 117 and g['materials'][part['material']]['name'] == 'light': self.assertLess(max(wide, tall, deep), 135, key)     # a ball of 12, up to 120 before a lamp is made larger
            if key.endswith('counter_stool'):
                seat = next(p['pos'] for p in models.read(models.find(key, None))['prims'] if p.get('dye') == 'fabric')
                self.assertAlmostEqual((seat['lo'][1] + seat['k'][1] * 65535) * 1000, 650, delta=3, msg=key)

    def test_pantry(self):
        """What stands on a worktop is small, lands on what is under it and is in nobody's way. The water stands on the floor."""
        pantry = {n: e for n, e in models.LIBRARY.items() if e['group'] == 'Pantry'}
        self.assertEqual(len(pantry), 14)
        for n, e in pantry.items():
            w, h, d = models.read(models.find(n, None))['size']
            if n == 'water_dispenser':
                self.assertEqual((e['type'], 'rests' in e), ('box', False))
                self.assertTrue(1300 < h < 1400 and w < 350 and d < 400, (w, h, d))        # with its bottle on top
            else:
                self.assertEqual((e['type'], e.get('rests')), ('decor', True), n)
                self.assertTrue(max(w, d) < 500 and 90 < h < 420, (n, w, h, d))            # it fits on a worktop of 600, under the wall units
        self.assertEqual([round(v) for v in models.read(models.find('microwave', None))['size']], [480, 280, 384])
        kettle = self.load(type='decor', model='electric_kettle', above_floor=900).items[0]
        self.assertEqual((kettle.opts['above_floor'], kettle.solid), (900, False))
        self.assertTrue(self.load(type='box', model='water_dispenser').items[0].solid)
        self.assertEqual(self.load(type='box', model='water_dispenser').warnings, [])

    def test_library_lights(self):
        lamps = {k: v for k, v in models.LIBRARY.items() if v.get('lampWatts')}
        self.assertEqual(len(lamps), 58)
        for name, meta in lamps.items():
            with self.subTest(name=name):
                m = self.load(type=meta['type'], model=name)
                item = web.data(m)['items'][0]
                self.assertEqual(item['lampWatts'], meta['lampWatts'])
                self.assertEqual(m.lighting['lamps'], 0)
                parts = models.used([m])[name]['prims']
                self.assertEqual([p['c'] for p in parts if p.get('diffuser')], ['#ffffff'])
                self.assertTrue(any(not p.get('diffuser') for p in parts))
                self.assertEqual(m.items[0].solid, meta['type'] == 'box')          # only a floor lamp is in the way
                if meta.get('hangs') == 'ceiling':
                    height = models.read(models.find(name, None))['size'][1]
                    self.assertAlmostEqual(item['above_floor'] + height, m.ceiling, delta=1)
                elif 'hangs' in meta:
                    self.assertEqual(item['above_floor'], meta['hangs'])
                else:                                                               # it stands on the floor or on a table
                    self.assertNotIn('above_floor', item)
                    self.assertAlmostEqual(item['lampAt'], meta['lampAt'], delta=1)
        self.assertNotIn('lampWatts', web.data(self.load())['items'][0])
        self.assertNotIn('lamps', self.load().lighting)
        self.raw['lighting'] = dict(lamps=.65)
        self.assertEqual(self.load(type='decor', model='arc_chandelier').lighting['lamps'], .65)

    def test_real_size(self):
        i = self.load(face='right').items[0]
        self.assertEqual((i.w, i.l, i.turn), (820, 987, 1))
        self.assertEqual([round(i.at[2] - i.at[0]), round(i.at[3] - i.at[1])], [987, 820])
        self.assertEqual(self.load().warnings, [])
        self.assertIn('stretched', str(self.load(at=[1500, 3000, 3500, 3600]).warnings))

    def test_bed_on_the_plan(self):
        """A newer bed of the library is its mattress on the plan. Its covers hang past that in 3D only, so they are in nobody's way."""
        i = self.load(type='bed', model='queen_bed', at=[4000, 3000]).items[0]
        self.assertEqual((i.w, i.l, i.opts['past']), (1499, 2060, [183, 182]))
        drawn = self.load(type='bed', model='queen_bed', at=[3250, 2000, 4750, 4000])            # as on a drawing: 1500 by 2000
        self.assertNotIn('item 1', str(drawn.warnings)); self.assertEqual(web.data(drawn)['items'][0]['past'], [183, 182])
        self.assertIn('use king_bed: its mattress is 1800 wide', str(self.load(type='bed', model='queen_bed', at=[3100, 2000, 4900, 4000]).warnings))
        old = self.load(type='bed', model='double_bed', at=[4000, 3000]).items[0]                # as it always was: as large as its covers
        self.assertEqual((old.w, old.l), (1959, 2248)); self.assertNotIn('past', old.opts)
        for name in ('small_double_bed', 'queen_bed', 'king_bed'):
            wide, _, long = models.plan_size(name, models.read(models.find(name, None)))
            self.assertLess(abs(wide - models.LIBRARY[name]['mattress']), 2, name); self.assertLess(abs(long - 2060), 2, name)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to place the models')
    def test_covers_hang_past_the_place(self):
        js = """const {placed}=require('./drafttour/viewer/things.js'),M={bed:{size:[1865,1050,2242]}};
          console.log(JSON.stringify([placed({model:'bed',w:1499,l:2060,past:[183,182]},M),placed({model:'bed',w:1865,l:2242},M),placed({model:'bed',w:749.5,l:2060,past:[183,182]},M)].map(q=>q[0])))"""
        new, old, half = json.loads(subprocess.run(['node', '-e', js], capture_output=True, text=True, encoding='utf-8', check=True, cwd=ROOT).stdout)
        self.assertEqual((old['s'], old['z']), ([1, 1, 1], 0))                                  # without past: as before
        self.assertEqual([round(v, 3) for v in new['s']], [1, 1, 1]); self.assertEqual(new['z'], .091)      # its head stays at the head of its place
        self.assertEqual(round(half['s'][0], 3), .5)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed for the editor')
    def test_editor_places_a_bed_alike(self):
        self.raw['items'] = [dict(type='bed', model='queen_bed', at=[4000, 3000], face='right'), dict(type='bed', model='double_bed', at=[4000, 1200], face='down')]
        plan = self.home / 'plan.yaml'; plan.write_text(yaml.safe_dump(self.raw), encoding='utf-8')
        m = model.load(plan); editor.write(m, self.home / 'editor.html')
        ours, old = web.data(m, m.floors)['items']
        got = json.loads(subprocess.check_output(['node', ROOT / 'tests/editor.cjs', self.home / 'editor.html', 'beds'], text=True, timeout=45))
        self.assertEqual(got, dict(x=ours['x'], d=ours['d'], w=ours['w'], l=ours['l'], turn=ours['turn'], past=ours['past'], box=[2060, 1499], old=[old['w'], old['l']]))

    def test_page(self):
        m = self.load()
        self.assertEqual(web.data(m)['items'][0]['model'], 'armchair')
        self.assertEqual(list(models.used([m])), ['armchair'])

    def test_own_file(self):
        (self.home / 'my sofa.glb').write_bytes(block())
        self.assertEqual(models.read(self.home / 'my sofa.glb')['size'], [2000, 1000, 500])
        self.assertEqual(round(self.load(model='my sofa.glb').items[0].w), 2000)
        (self.home / 'turned.glb').write_bytes(block(dict(rotation=[0, .70710678, 0, .70710678], scale=[2, 1, 1])))
        self.assertEqual(models.read(self.home / 'turned.glb')['size'], [500, 1000, 4000])

    def test_mistakes_are_named(self):
        for text, change in (('no model "throne"', dict(model='throne')), ('was not found', dict(model='gone.glb')), ('inside the project', dict(model='../x.glb')),
                             ('a chair needs a model', dict(model=None))):
            with self.assertRaisesRegex(model.PlanError, text): self.load(**change)
        loop = block(dict(children=[0]))
        for name, data, text in (('text.glb', b'hello world', 'not a glTF'), ('short.glb', block()[:-40], 'could not be read'), ('loop.glb', loop, 'nested without end'),
                                 ('packed.glb', block(extensionsRequired=['KHR_draco_mesh_compression']), 'draco')):
            (self.home / name).write_bytes(data)
            with self.assertRaisesRegex(model.PlanError, text): self.load(model=name)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to read the models back')
    def test_pictures_are_written_once(self):
        shapes = {n: models.read(models.find(n, None)) for n in ('double_bed', 'single_bed', 'books', 'fridge')}
        pictures = [p[k] for q in shapes.values() for p in q['prims'] for k in ('map', 'bump', 'rough') if k in p]
        text = models.script(shapes)
        self.assertLess(len(set(pictures)), len(pictures)); self.assertEqual(text.count('data:image'), len(set(pictures)))
        js = """const {shape}=require('./drafttour/viewer/things.js'),b=eval(require('fs').readFileSync(0,'utf8')),B=a=>Buffer.from(a.buffer,a.byteOffset,a.byteLength).toString('base64');
          for(const q of Object.values(b))q.prims=q.prims.map(p=>{const x=shape(p),{t,...o}=p;o.pos={...p.pos,d:B(x.pos)};o.nor=B(x.nor);o.idx=B(x.idx);if(p.uv)o.uv={...p.uv,d:B(x.uv)};return o;});console.log(JSON.stringify(b))"""
        back = subprocess.run(['node', '-e', js], input=text, capture_output=True, text=True, encoding='utf-8', check=True, cwd=ROOT).stdout
        self.assertEqual(json.loads(back), json.loads(json.dumps(shapes)))        # packed, but nothing is lost

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to open the numbers')
    def test_packed_numbers(self):
        """Every way deflate can store bytes, the largest steps between numbers, and more corners than 16 bits can count."""
        rng = np.random.default_rng(1); b64 = lambda a: base64.b64encode(a.tobytes()).decode()
        lists = [('Uint16Array', np.array([0, 65535, 0, 32768, 1, 32769], np.uint16)), ('Int8Array', np.array([-128, 127, -1, 0, 127, -128], np.int8)),
                 ('Uint32Array', rng.integers(0, 200000, 3000).astype(np.uint32)), ('Uint32Array', np.arange(210000, dtype=np.uint32)), ('Uint16Array', rng.integers(0, 65536, 90000).astype(np.uint16))]
        whole = [b'', b'a', b'abc' * 3, bytes(70000), rng.bytes(70000), b'plan to tour ' * 9000]
        raw = []
        for data in whole:
            for level, way in ((0, zlib.Z_DEFAULT_STRATEGY), (9, zlib.Z_DEFAULT_STRATEGY), (9, zlib.Z_FIXED), (9, zlib.Z_HUFFMAN_ONLY)):
                z = zlib.compressobj(level, zlib.DEFLATED, -15, 9, way); raw.append([base64.b64encode(z.compress(data) + z.flush()).decode(), base64.b64encode(data).decode()])
        js = """const {inflate,unpack}=require('./drafttour/viewer/things.js'),q=JSON.parse(require('fs').readFileSync(0,'utf8')),same=(a,b)=>{if(Buffer.from(a.buffer).compare(Buffer.from(b,'base64')))throw Error('not the same');};
          for(const [z,b] of q.raw)same(inflate(Uint8Array.from(Buffer.from(z,'base64')),Buffer.from(b,'base64').length),b);for(const [k,z,b,n] of q.lists)same(unpack(z,globalThis[k],n,3),b);console.log('same')"""
        q = dict(raw=raw, lists=[[k, models.pack(b64(a), a.dtype, 3), b64(a), len(a) // 3] for k, a in lists])
        self.assertEqual(subprocess.run(['node', '-e', js], input=json.dumps(q), capture_output=True, text=True, encoding='utf-8', check=True, cwd=ROOT).stdout, 'same\n')

    def test_decor(self):
        """It hangs where it belongs, is left out of the drawing and is never in the way."""
        fan = self.load(type='decor', model='ceiling_fan').items[0]
        self.assertEqual(round(fan.opts['above_floor'] + models.read(models.find('ceiling_fan', None))['size'][1]), 2700)
        self.assertFalse(fan.solid); self.assertEqual(web.data(self.load(type='decor', model='ceiling_fan'))['items'][0]['svg'], '')
        self.assertEqual(self.load(type='decor', model='wall_picture').items[0].opts['above_floor'], 1350)
        self.assertEqual(self.load(type='decor', model='wall_picture', above_floor=1800).items[0].opts['above_floor'], 1800)
        self.assertNotIn('above_floor', self.load(type='decor', model='slim_vase').items[0].opts)
        with self.assertRaisesRegex(model.PlanError, 'a decor needs a model'): self.load(type='decor', model=None)

    def test_catalogue(self):
        for n, e in models.LIBRARY.items():
            self.assertIn(e['type'], SYMBOLS, n); self.assertTrue(e['group'] and e['source'] and e['by'], n)
            self.assertTrue('hangs' not in e or e['hangs'] == 'ceiling' or e['hangs'] > 0, n)

    def test_row(self):
        kitchen = dict(type='kitchen', at=[1000, 3000, 3200, 3600], model=['drawer_unit', 400, 'sink_unit', 'oven_unit'], above=[1000, 'wall_unit'])
        m = self.load(**kitchen); i = m.items[0]
        self.assertEqual(i.opts['units'], [['drawer_unit', 600], [None, 400], ['sink_unit', 600], ['oven_unit', 600]]); self.assertEqual(m.warnings, [])
        self.assertEqual(set(models.used([m])), {'drawer_unit', 'sink_unit', 'oven_unit', 'wall_unit'})
        self.assertEqual(web.data(m)['items'][0]['above'], [[None, 1000], ['wall_unit', 600]])
        self.assertIn('stretched', str(self.load(**kitchen | dict(at=[1000, 3000, 2500, 3600])).warnings))
        for text, change in (('no model "cooker"', dict(model=['cooker'])), ('at least one unit', dict(model=[600])), ('not a name', dict(model=[-5])), ('list of names', dict(model=[])),
                             ('needs a list', dict(model='fridge')), ('more than', dict(above=['wall_unit'] * 4)), ('own height', dict(height=900)), ('four|4|2200', dict(at=[2000, 3000]))):
            with self.assertRaisesRegex(model.PlanError, text): self.load(**kitchen | change)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to place the models')
    def test_row_in_the_tour(self):
        """Left to right as seen from the front, backs against the wall, wall units higher, in the colours of the plan."""
        self.raw['palette'] = dict(char='#204060')
        for face, back, along in (('down', (1, 3.0), 1), ('up', (1, 3.6), -1), ('right', (0, 1.0), -1), ('left', (0, 1.6), 1)):
            at = [1000, 3000, 2200, 3600] if face in ('up', 'down') else [1000, 3000, 1600, 4200]
            m = self.load(type='kitchen', at=at, face=face, model=['drawer_unit', 'oven_unit'], above=[600, 'wall_unit'])
            js = """const T=require('./drafttour/vendor/three.min.js'),{buildThings}=require('./drafttour/viewer/things.js'),q=JSON.parse(require('fs').readFileSync(0));
              const out={};for(const t of buildThings(T,q.plan,q.models)){const g=t.geo.clone().applyMatrix4(t.matrix);g.computeBoundingBox();const o=out[t.name]||=[new T.Box3(),[]];o[0].union(g.boundingBox);if(t.p.dye)o[1].push(t.p.c);}
              console.log(JSON.stringify(Object.fromEntries(Object.entries(out).map(([n,[b,c]])=>[n,[b.min.toArray(),b.max.toArray(),c]]))))"""
            r = subprocess.run(['node', '-e', js], input=json.dumps(dict(plan=web.data(m), models=models.used([m]))), capture_output=True, text=True, encoding='utf-8', cwd=ROOT, check=True)
            got = json.loads(r.stdout.splitlines()[-1]); mid = {n: [(a + b) / 2 for a, b in zip(q[0], q[1])] for n, q in got.items()}
            axis = 0 if face in ('up', 'down') else 2
            self.assertAlmostEqual((mid['oven_unit'][axis] - mid['drawer_unit'][axis]) * along, .6, 2, face)
            self.assertAlmostEqual(mid['wall_unit'][axis], mid['oven_unit'][axis], 2, face)
            for q in got.values():
                side = 2 if back[0] else 0
                self.assertLess(min(abs(q[0][side] - back[1]), abs(q[1][side] - back[1])), .002, face)
            self.assertAlmostEqual(got['wall_unit'][0][1], 1.5, 1); self.assertAlmostEqual(got['drawer_unit'][0][1], 0, 2)
            self.assertIn('#204060', got['drawer_unit'][2])

    def test_table_without_chairs(self):
        self.load(type='table', at=[2000, 3000, 3600, 3800], model=None, seats=0)


@unittest.skipUnless(shutil.which('node'), 'Node is needed to join the parts')
class PlainParts(unittest.TestCase):
    def test_parts_with_only_a_colour_are_one_thing_to_draw(self):
        """They keep their colours, every corner keeps its own light, and what has a picture, a palette colour or another shine stays apart."""
        js = """const T=require('./drafttour/vendor/three.min.js'),{joinPlain}=require('./drafttour/viewer/things.js');
          const shape=(n,x)=>{const g=new T.BufferGeometry();g.setAttribute('position',new T.BufferAttribute(new Float32Array(n*3).fill(x),3));g.setAttribute('normal',new T.BufferAttribute(new Float32Array(n*3).fill(1),3));g.setIndex(new T.BufferAttribute(Uint16Array.from({length:n},(_,i)=>i),1));return g;};
          const one=new T.Matrix4(),two=new T.Matrix4(),parts=[[3,{c:'#ff0000'}],[6,{c:'#ffffff',map:'x'}],[3,{c:'#0000ff'}],[3,{c:'#00ff00',dye:'oak'}],[3,{c:'#00ff00',r:.2}],[6,{c:'#808080'}]].map(([n,p],k)=>({geo:shape(n,k),p:{n,r:.6,m:0,...p},k}));
          const things=[one,two].flatMap(matrix=>parts.map(q=>({g:'base',name:'palm',matrix,...q}))),out=joinPlain(T,things,{}),light=things.flatMap((t,i)=>Array(t.p.n).fill(i));
          console.log(JSON.stringify({many:out.length,shared:out[0].geo===out[4].geo,apart:out[0].matrix===one&&out[4].matrix===two,all:out.reduce((a,t)=>a+t.p.n,0)===light.length,
            right:out.every(t=>t.runs.every(([from,to,n])=>Array.from({length:n},(_,i)=>things[light[from+i]].geo.attributes.position.getX(0)===t.geo.attributes.position.getX(to+i)).every(Boolean))),
            colours:[0,3,6].map(i=>[0,1,2].map(k=>+out[0].geo.attributes.color.array[i*3+k].toFixed(2))),corners:Array.from(out[0].geo.index.array),tinted:out.map(t=>t.p.tinted||0)}))"""
        r = subprocess.run(['node', '-e', js], capture_output=True, text=True, encoding='utf-8', cwd=ROOT); self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertEqual(json.loads(r.stdout), dict(many=8, shared=True, apart=True, all=True, right=True, colours=[[1, 0, 0], [0, 0, 1], [.22, .22, .22]], corners=list(range(12)), tinted=[1, 0, 0, 0] * 2))
        page = (ROOT / 'drafttour/viewer/app.js').read_text(encoding='utf-8'); self.assertIn('joinPlain(T, f.TH', page); self.assertIn('p.tinted && { vertexColors: true }', page)


if __name__ == '__main__':
    unittest.main()

import copy
import json
import re
import subprocess
import unittest
from pathlib import Path

from drafttour import doors, model, openinglist, openingstyles, web
from drafttour.bake import NODE, program

ROOT = Path(__file__).resolve().parents[1]
PLAN = dict(name='Made up', ceiling=2700, outline=[[0, 0], [9000, 0], [9000, 6000], [0, 6000]], walls=[[0, 0, 9000, 200], [0, 3000, 5000, 3150], [0, 5800, 9000, 6000]],
            partitions=[dict(line=[5000, 3075, 9000, 3075])], rooms=[dict(name='Front', rects=[[0, 3150, 9000, 5800]]), dict(name='Back', rects=[[0, 200, 9000, 3000]])],
            windows=[dict(at=[1000, 0, 1600, 200], sill=900, head=2100), dict(at=[3000, 0, 5400, 200], sill=900, head=2100)], doors=[dict(at=[1000, 3000, 1900, 3150], swing='down', hinge='left')])


def made(**more): return model.parse(copy.deepcopy({**PLAN, **more}), ROOT / 'plan.yaml')
def drawn(m): return web.data(m, m.floors)
def windows(*own, **more): return [w.design for w in made(windows=[{**a, **b} for a, b in zip(PLAN['windows'], own or ({}, {}))], **more).windows]
def door(style, **own): return drawn(made(doors=[{**PLAN['doors'][0], **own}], door_style=style))['doors'][0]


class OpeningStyles(unittest.TestCase):
    def test_a_plan_without_a_style_is_as_before(self):
        self.assertEqual(windows(), [None, None]); self.assertEqual(windows(window_style='grid'), [None, None])
        d = drawn(made())['doors'][0]
        for k in ('parts', 'relief', 'paint', 'cloth', 'trim'): self.assertNotIn(k, d)

    def test_panes_follow_from_the_size_of_the_window(self):
        small, wide = windows(window_style='casement')
        self.assertEqual((small['opens'], wide['opens']), ([['left']], [['left', 'fixed', 'right']]))
        for name in openingstyles.STYLES:
            for w in range(300, 6001, 300):
                for h in (300, 900, 1400, 2600):
                    with self.subTest(style=name, size=(w, h)):
                        q = openingstyles.panes(name, w, h, openingstyles.STYLES[name].get('frame_width', 45)); self.assertTrue(q)
                        self.assertNotIn('opens', openingstyles.panes(name, w, h, 45, True))
                        model.parse(copy.deepcopy({**PLAN, 'windows': [dict(at=[1000, 0, 1000 + w, 200], sill=50, head=50 + h)], 'window_style': name}), ROOT / 'plan.yaml')
        self.assertIsNone(openingstyles.panes('timber', 200, 900, 80))

    def test_what_a_window_says_goes_first(self):
        mine, plan = windows(dict(style='steel'), {}, window_style=dict(style='casement', frame='#112233'))
        self.assertEqual((mine['frame'], plan['frame']), ('#1d1d1e', '#112233'))           # the colour of the plan goes with the style of the plan
        self.assertEqual(windows(dict(frame='#445566'), {}, window_style='casement')[0]['frame'], '#445566')
        self.assertEqual(windows(dict(columns=2), {}, window_style='casement')[0]['opens'], [['fixed'] * 2])
        self.assertEqual({w for row in windows(dict(arch='round'), {}, window_style='casement')[0]['opens'] for w in row}, {'fixed'})

    def test_what_a_door_says_goes_first(self):
        style = dict(color='#59645d', relief='shaker', handle='lever', metal='brass')
        self.assertEqual({k: door(style).get(k) for k in ('paint', 'relief', 'parts')}, dict(paint='#59645d', relief='shaker', parts=dict(handle='lever', metal='brass')))
        self.assertNotIn('paint', door(style, finish='oak_planks')); self.assertNotIn('relief', door(style, relief='none'))
        self.assertEqual(door(style, handle='knob')['parts'], dict(handle='knob', metal='brass'))
        self.assertEqual(door(style, metal='black')['parts'], dict(handle='lever', metal='black'))
        self.assertEqual(door({}, metal='chrome')['parts'], dict(handle='bar', metal='chrome'))
        glass = door({**style, 'bars': [2, 4]}, glass=True)
        self.assertEqual(glass['parts'], dict(bars=[2, 4], handle='lever', metal='brass')); self.assertNotIn('relief', glass)
        self.assertNotIn('bars', door({**style, 'bars': [2, 4]})['parts'])
        self.assertEqual(door({**style, 'bars': [2, 4]}, glass=True, bars=[1, 1])['parts']['bars'], [1, 1])

    def test_doors_in_glass_and_passages(self):
        style = dict(color='#59645d', relief='shaker', frame='#ffffff', bars=[2, 4], handle='lever')
        d = door(style, at=[6000, 3060, 6900, 3090])
        self.assertTrue(d['leaves'][0]['glass']); self.assertEqual(d['parts'], dict(handle='lever', metal='black'))
        for k in ('paint', 'relief', 'trim'): self.assertNotIn(k, d)
        m = made(doors=[dict(at=[1000, 3000, 1900, 3150], swing='down', hinge='left', passage=True)], door_style=style); self.assertFalse(m.doors[0].parts)
        self.assertEqual(drawn(made(doors=[{**PLAN['doors'][0], 'glass': True}], window_style='casement'))['doors'][0]['trim']['c'], '#f4f3ef')

    def test_wrong_settings_are_named(self):
        for more, words in ((dict(window_style='gothic'), 'window_style: style must be'), (dict(window_style=['grid']), 'window_style: write'), (dict(window_style=dict(style='grid', glass=['x'])), 'glass must be'),
                            (dict(window_style=dict(style='grid', frame='red')), 'frame must be'), (dict(door_style=dict(swing='up')), 'door_style: it can have'), (dict(door_style=dict(finish=['x'])), 'door_style: finish'),
                            (dict(door_style=dict(relief='waves')), 'door_style: relief'), (dict(door_style=dict(handle='rope')), 'door_style: handle must be'), (dict(door_style=dict(metal=1)), 'metal must be'),
                            (dict(windows=[{**PLAN['windows'][0], 'style': 'gothic'}]), 'style must be'), (dict(windows=[{**PLAN['windows'][0], 'style': 'steel', 'columns': 2}]), 'Leave out columns')):
            with self.subTest(more=more), self.assertRaisesRegex(model.PlanError, words): made(**more)
        for own, words in ((dict(handle='rope'), 'handle must be'), (dict(metal=['brass']), 'metal must be'), (dict(glass=True, bars=[7, 1]), 'bars must be'), (dict(glass=True, bars=2), 'bars must be'), (dict(glass=True, bars=[True, 2]), 'bars must be'),
                           (dict(glass=True, solid_below=100), 'solid_below must be'), (dict(bars=[2, 2]), 'door of glass'), (dict(solid_below=800), 'door of glass'), (dict(passage=True, handle='knob'), 'a passage has no door')):
            with self.subTest(own=own), self.assertRaisesRegex(model.PlanError, words): made(doors=[{**PLAN['doors'][0], **own}])

    def test_the_schedule_says_and_draws_it(self):
        m = model.load(ROOT / 'examples/door-looks.yaml'); rows = {r['mark']: r for r in openinglist.rows(m)}
        self.assertEqual(rows['D3']['made'], 'Painted #f4f3ef. Louvred. Round knob in brass')
        self.assertEqual(rows['D9']['made'], 'Glass in 2 × 3, solid up to 800, lever in brass')
        self.assertEqual({d.relief for d in m.doors} - {None}, set(doors.RELIEFS) - {'panels', 'arch'})
        for d in m.doors:
            for x, z in (q for line in doors.face(d, 900, 2050) for q in line): self.assertTrue(0 <= x <= 900 and 0 <= z <= 2050)
            self.assertEqual(bool(doors.face(d, 900, 2050)), bool(d.relief or 'bars' in d.parts))

    def test_plans_without_them_keep_their_light(self):
        text = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8')
        left = re.sub(r'/\*(carve|doorParts)\*/.*?/\*end(Carve|DoorParts)\*/', '', text, flags=re.S)
        self.assertNotRegex(left, r'doorParts|buildScene\.carve|more\?|louvred')
        bake = (ROOT / 'drafttour/bake/__init__.py').read_text(encoding='utf-8')
        for mark in ('carve', 'doorParts'): self.assertIn(rf'/\*{mark}\*/', bake)

    def test_carving_shows_in_calculated_light(self):
        script = '''const V=process.argv[1],T=require(V+'/vendor/three.min.js'),build=require(V+'/viewer/scene.js');global.buildScene=build;
const f=JSON.parse(require('fs').readFileSync(0,'utf8')),s=build(T,f);let n=0;for(const p of s.parts){p.at=n;n+=p.geo.attributes.position.count;}
const setup=eval('('+require('fs').readFileSync(V+'/viewer/doors.js','utf8').replace(/^\\/\\/.*\\n/,'').trim()+')'),scene=new T.Scene();
const D=setup(T,[{P:f,y:0,SC:s,VL:new Uint8Array(n*3).fill(150),g:{base:{visible:true}}}],scene,{M:v=>v/1000,posed:(p,q)=>q,baked:true});D.light();
console.log(JSON.stringify(scene.children[0].children.map(g=>{const seen=new Set();for(const m of g.children){const l=m.geometry.attributes.light,p=m.geometry.attributes.normal;if(l&&!/Sphere|Cylinder/.test(m.geometry.type))for(let i=0;i<l.count;i++)if(Math.abs(p.getZ(i))>.9)seen.add(l.getX(i));}return seen.size;})));'''
        def shades(relief):
            m = made(doors=[{**PLAN['doors'][0], **({'relief': relief} if relief else {})}])
            run = subprocess.run([program('node', 'NODE', *NODE), '-e', script, (ROOT / 'drafttour').as_posix()], input=json.dumps(drawn(m)), capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(run.returncode, 0, run.stderr[-800:]); return json.loads(run.stdout)[0]
        for relief in (None, 'panels', 'arch'): self.assertEqual(shades(relief), 1)          # as they always were
        for relief in ('shaker', 'three', 'six', 'grooves', 'louvred', 'barn'):
            with self.subTest(relief=relief): self.assertGreater(shades(relief), 1)


if __name__ == '__main__':
    unittest.main()

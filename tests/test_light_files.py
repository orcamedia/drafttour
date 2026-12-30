"""Light files: reading what makers of lamps measure, in Python and in Studio, and the light that a lamp has with it."""
from pathlib import Path
import json
import math
import re
import shutil
import subprocess
import tempfile
import unittest

import numpy as np

from drafttour import bake, lightfiles, model, render, web
from drafttour.render import cycles

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'
DRAW = """const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>console.log(JSON.stringify(build(T,JSON.parse(s)).lights)));"""


def ies(shine, around=(0,), step=5, kind=1, scale=1):
    """A light file as makers write it. shine: candela for an angle up from straight down and one around."""
    up = range(0, 181, step)
    rows = '\r\n'.join(' '.join(f'{shine(v, h):.2f}' for v in up) for h in around)
    return f'IESNA:LM-63-2002\r\n[TEST] made up\r\nTILT=NONE\r\n1 1000 {scale} {len(up)} {len(around)} {kind} 2 .1 .1 0\r\n1 1 9\r\n{" ".join(map(str, up))}\r\n{" ".join(map(str, around))}\r\n{rows}\r\n'


def ldt(same, shine, planes, step=10, lumens=1000, count=1):
    """The same in EULUMDAT. planes: the angles around that are written."""
    up = range(0, 181, step)
    head = ['Nobody', '1', str(same), '24', '15', str(len(up)), str(step), 'r', 'lamp', 'n', 'f', 'd', *['100'] * 3, *['0'] * 6, '100', '100', '1', '0', '1']
    lamps = [str(count), 'LED', str(lumens), '3000', '80', '10', *['0'] * 10]
    return '\r\n'.join(head + lamps + [str(i * 15) for i in range(24)] + [str(v) for v in up] + [f'{shine(v, h):.2f}'.replace('.', ',') for h in planes for v in up])


even = lambda v, h=0: 100 * max(0, math.cos(math.radians(v)))                      # as an ordinary lamp shines: 314 lumens
narrow = lambda v, h=0: 1000 * math.exp(-(v / 12) ** 2)
sideways = lambda v, h: max(0, 60 + 40 * math.sin(math.radians(h))) * max(0, math.cos(math.radians(v)))      # to C90
leans = lambda v, h: max(0, 60 + 40 * math.cos(math.radians(h))) * max(0, math.cos(math.radians(v)))
FILES = {
    'even': ies(even), 'narrow': ies(narrow), 'leans': ies(leans, range(0, 361, 15)), 'half': ies(leans, range(0, 181, 15)), 'quarter': ies(lambda v, h: 100 + h, range(0, 91, 15)),
    'side': ies(lambda v, h: 100 + abs(180 - h), range(90, 271, 15)), 'open': ies(leans, range(0, 360, 30)), 'scaled': ies(even, scale=2),
    'ldt all': ldt(0, leans, range(0, 360, 15)), 'ldt round': ldt(1, even, [0]), 'ldt half': ldt(2, leans, range(0, 181, 15)), 'ldt side': ldt(3, sideways, [*range(270, 360, 15), *range(0, 91, 15)]), 'sideways': ies(sideways, range(0, 361, 15)), 'ldt quarter': ldt(4, even, range(0, 91, 15)),
    'ldt plain': ldt(1, even, [0], lumens=314, count=-1), 'ldt share': ldt(1, lambda v, h: even(v) * 1000 / 314, [0], lumens=314, count=-1),
    **{f'ldt lines {i}': ldt(1, even, [0]).replace('\r\n', end) for i, end in enumerate(('\n', '\r'))},      # as Linux and old Macs end a line
    'below zero': ies(lambda v, h: 50 - v), 'type b': ies(even, kind=2), 'cut': ies(even)[:-60], 'words': 'hello', 'dark': ies(lambda v, h: 0), 'tilt': ies(even).replace('NONE', 'other.tlt'),
}

MARKS = [7845, 115, 47.7, 1632, 710, 76.7, 1873, 486, 270, 344, 415, 383, 68.7, 2281, 484, 1706, 331, 2.4]      # candela of each pattern at 0, 20 and 40 degrees


class LightFiles(unittest.TestCase):
    def setUp(self):
        self.raw = model.read_yaml(START.read_text(encoding='utf-8'))
        self.folder = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.folder)
        for name in ('even', 'narrow', 'leans'): (self.folder / f'{name}.ies').write_bytes(FILES[name].encode())

    def load(self, *fittings, files=('even', 'narrow', 'leans'), **more):
        raw = {**self.raw, 'light_files': {n: f'{n}.ies' for n in files}, 'fittings': list(fittings), **more}
        return model.parse(raw, self.folder / 'plan.yaml')

    def lamps(self, m):
        done = subprocess.run(['node', '-e', DRAW], cwd=ROOT, input=json.dumps(web.data(m, None)), capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-600:])
        return [l for l in json.loads(done.stdout) if l['p'][1] > 1.9]                             # not the light above the basin

    def wrong(self, words, *fittings, **more):
        with self.assertRaises(model.PlanError) as e: self.load(*fittings, **more)
        self.assertIn(words, str(e.exception))

    def test_reads_what_makers_write(self):
        lumens = {n: lightfiles.parse(FILES[n])['lumens'] for n in ('even', 'ldt round', 'ldt quarter', 'ldt plain', 'ldt share', 'scaled')}
        self.assertEqual(lumens['scaled'], 2 * lumens['even'])
        self.assertEqual([lightfiles.parse(FILES[f'ldt lines {i}']) for i in range(2)], [lightfiles.parse(FILES['ldt round'])] * 2)
        for n in ('even', 'ldt round', 'ldt quarter', 'ldt plain', 'ldt share'): self.assertAlmostEqual(lumens[n], 314, delta=3)      # an even lamp of 100 candela gives pi times that
        whole = lightfiles.parse(FILES['leans'])
        self.assertEqual((len(whole['h']), len(lightfiles.parse(FILES['even'])['h'])), (24, 1))
        for n, other in {**dict.fromkeys(('half', 'open', 'ldt all', 'ldt half'), 'leans'), 'ldt side': 'sideways'}.items():      # the last starts at C270
            self.assertTrue(np.allclose(lightfiles.parse(FILES[n])['cd'], lightfiles.parse(FILES[other])['cd'], atol=1.6), n)
        self.assertAlmostEqual(whole['cd'][0][0], 100, delta=.2); self.assertAlmostEqual(whole['cd'][12][30], 20 * math.cos(math.radians(30)), delta=.3)
        for n, words in dict(cut='stops too early', words='stops too early', dark='gives no light', **{'below zero': 'below zero'}, tilt='another file', **{'type b': 'type A or B'}).items():
            with self.assertRaises(lightfiles.Wrong, msg=n) as e: lightfiles.parse(FILES[n])
            self.assertIn(words, str(e.exception))

    def test_studio_reads_the_same(self):
        rules = dict(v=lightfiles.V, around=lightfiles.AROUND, most=lightfiles.MOST, takes=lightfiles.TAKES)
        code = f'const DATA={{lightRules:{json.dumps(rules)}}},all={{}},plan={{}};' + (ROOT / 'drafttour/editor/lightfile.js').read_text(encoding='utf-8') + """
let s='';process.stdin.on('data',d=>s+=d).on('end',()=>console.log(JSON.stringify(Object.fromEntries(Object.entries(JSON.parse(s)).map(([k,t])=>{try{const q=parseLight(t);return [k,[q,lightHalves(q),lightCone(q)]];}catch(e){return [k,e.message];}})))));"""
        (self.folder / 'read.js').write_text(code, encoding='utf-8')
        done = subprocess.run(['node', str(self.folder / 'read.js')], input=json.dumps(FILES), capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-600:]); got = json.loads(done.stdout)
        for name, text in FILES.items():
            with self.subTest(name):
                try: q = lightfiles.parse(text)
                except lightfiles.Wrong as e: self.assertEqual(got[name], str(e)); continue
                self.assertEqual(got[name][0], json.loads(json.dumps(q))); self.assertEqual(got[name][2], lightfiles.cone(q))
                self.assertTrue(np.allclose(got[name][1], lightfiles.light(q)))

    def test_an_even_lamp_shines_as_one_without_a_file(self):
        full = lambda name: lightfiles.data({name: lightfiles.parse(FILES[name])}, {name})[name]
        g = np.array(lightfiles.gain(full('even'), False))[0]
        self.assertTrue(np.allclose(g[:80], 1, atol=.03), g[:80])
        g = np.array(lightfiles.gain(full('narrow'), False))[0]; a = np.radians(np.arange(91))
        self.assertAlmostEqual(np.trapezoid(g * np.cos(a) * np.sin(a), a) * 2, 1, delta=.02)      # the light goes elsewhere, none is added

    def test_lamps_take_them(self):
        at = [2000, 2000]
        lamp, = self.lamps(self.load(dict(type='downlight', at=at, light_file='leans', light_turn=90)))
        self.assertEqual((lamp['file'], lamp['up'], lamp['dir']), ('leans', 0, [0, -1, 0])); self.assertTrue(np.allclose(lamp['c0'], [0, 1], atol=1e-6))      # a quarter clockwise from the right is down on the plan
        self.assertAlmostEqual(lamp['e'], 14 * lightfiles.parse(FILES['leans'])['lumens'] / 800, delta=.02)
        half = lambda q: [(l['up'], [round(v) for v in l['c0']]) for l in q]
        both = ies(lambda v, h: 100); (self.folder / 'both.ies').write_bytes(both.encode())
        files = ('both', 'narrow')
        self.assertEqual(half(self.lamps(self.load(dict(type='pendant', at=at, light_file='both'), files=files))), [(0, [0, 1]), (1, [0, 1])])
        self.assertEqual(half(self.lamps(self.load(dict(type='pendant', at=at, light_file='narrow'), files=files))), [(0, [0, 1])])
        self.assertGreater(len(self.lamps(self.load(dict(type='track', line=[500, 2000, 4500, 2000], light_file='narrow')))), 1)
        self.assertNotIn('file', self.lamps(self.load(dict(type='downlight', at=at)))[0])
        self.assertNotIn('beam', self.load(dict(type='downlight', at=at, light_file='even'), lighting=dict(beam='narrow')).fittings[0])

    def test_what_a_plan_cannot_say(self):
        lamp = dict(type='downlight', at=[2000, 2000])
        self.wrong('there is no light file "other"', dict(lamp, light_file='other'))
        self.wrong('not both', dict(lamp, light_file='even', beam='narrow'))
        self.wrong('light_turn goes with', dict(lamp, light_turn=20))
        self.wrong('light_turn must be', dict(lamp, light_file='even', light_turn=400))
        self.wrong('light_file is for', dict(type='cove', line=[500, 500, 3000, 500], light_file='even'))
        self.wrong('there is no file', lamp, files=('gone',))
        self.wrong('in the folder of the plan', lamp, light_files=dict(a='../a.ies'))

    def test_our_own_patterns(self):
        """They need no file, shine as much as an ordinary lamp, and never change: a plan only has their name."""
        own = lightfiles.patterns()
        self.assertEqual({n: (q['lumens'], lightfiles.cone(q), len(q['h'])) for n, q in own.items()}, {
            'narrow spot': (800, 14, 1), 'soft spot': (800, 36, 1), 'scallop': (800, 28, 1), 'even floor': (800, 82, 1), 'wall washer': (800, 66, 24), 'up and down': (800, 26, 1)})
        self.assertEqual([own[n]['cd'][0][a] for n in own for a in (0, 20, 40)], MARKS)
        floor = own['even floor']['cd'][0]; self.assertLess(max(q := [floor[a] * math.cos(math.radians(a)) ** 3 for a in range(31)]) / min(q), 1.03)      # as bright on the floor at the side as below it
        wash = [own['wall washer']['cd'][0][round(a)] * math.sin(math.radians(a)) ** 3 for a in (math.degrees(math.atan2(900, z)) for z in (400, 800, 1200, 1600, 2000))]
        self.assertLess(max(wash) / min(wash), 1.25)                                                                       # and on a wall 900 mm away, from high to low
        lamp, = self.lamps(self.load(dict(type='downlight', at=[2000, 2000], light_file='wall washer', light_turn=180), light_files=None))
        self.assertEqual((lamp['file'], [round(v) for v in lamp['c0']]), ('wall washer', [-1, 0])); self.assertAlmostEqual(lamp['e'], 14, delta=.02)
        self.assertEqual([l['up'] for l in self.lamps(self.load(dict(type='pendant', at=[2000, 2000], light_file='up and down')))], [0, 1])
        mine = self.load(dict(type='downlight', at=[2000, 2000], light_file='scallop'), light_files=dict(scallop='even.ies'))      # the plan's own goes first
        self.assertEqual(web.data(mine, None)['lightFiles']['scallop']['lumens'], lightfiles.parse(FILES['even'])['lumens'])

    def test_a_plan_can_hold_what_was_read(self):
        q = json.loads(json.dumps(lightfiles.parse(FILES['leans'])))
        m = self.load(dict(type='downlight', at=[2000, 2000], light_file='x'), light_files=dict(x=q))
        self.assertEqual(web.data(m, None)['lightFiles']['x']['cd'], q['cd'])
        self.wrong('light_files: x', light_files=dict(x={**q, 'cd': [[1, 2]]}))
        self.assertNotIn('lightFiles', web.data(self.load(), None))                                                       # none uses one

    def test_only_these_plans_need_their_light_again(self):
        plain = self.load(dict(type='downlight', at=[2000, 2000])); one = web.data(plain, None)
        two = web.data(self.load(dict(type='downlight', at=[2000, 2000], light_file='leans')), None); turned = web.data(self.load(dict(type='downlight', at=[2000, 2000], light_file='leans', light_turn=5)), None)
        self.assertEqual(len({json.dumps(q['fittings']) + json.dumps(q.get('lightFiles')) for q in (one, two, turned)}), 3)
        self.assertIn('lightFiles', bake.GEOMETRY)

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_what_the_renderers_get(self):
        m = self.load(dict(type='downlight', at=[2000, 2000], light_file='leans'), dict(type='downlight', at=[3000, 2000], light_file='narrow'), dict(type='downlight', at=[2000, 3000]))
        lamps = self.lamps(m); lightfiles.prepare(self.folder, lamps, lightfiles.data(m.light_files, m.lights_used))
        self.assertEqual([l.get('ies') for l in lamps], ['lamp-0.ies', 'lamp-1.ies', None])
        self.assertEqual((lamps[0]['a0'], lamps[0]['a90']), tuple(map(list, ((1, 0, 0), (0, 0, -1)))) if isinstance(lamps[0]['a0'], list) else ((1, 0, 0), (0, 0, -1)))
        self.assertGreater(lightfiles.parse((self.folder / 'lamp-0.ies').read_text(encoding='utf-8'))['lumens'], 1)
        parts = []; names = cycles.lamp_shaders(lamps, cycles.turned, parts)
        self.assertEqual(names, ['light0', 'light1', 'light']); text = ''.join(map(str, parts))
        self.assertEqual(len(re.findall('<ies_light ', text)), 2); self.assertIn('filename="lamp-1.ies"', text)


if __name__ == '__main__':
    unittest.main()

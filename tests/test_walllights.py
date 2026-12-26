"""Lights on a wall: a tube that shines up, down and at the wall behind it."""
from pathlib import Path
from unittest.mock import patch
import json
import re
import subprocess
import tempfile
import unittest

from drafttour import bake, model, symbols, walllights, web

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'
SCENE = ROOT / 'drafttour/viewer/scene.js'
LAMP = dict(type='wall_light', at=[1000, 150, 1060, 260])
BUILD = """const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js'),plan=JSON.parse(require('fs').readFileSync(0)),s=build(T,plan),none=build(T,{...plan,items:[]});
const size=p=>[p.mat,...[0,1,2].flatMap(k=>{const v=[...p.geo.attributes.position.array].filter((_,i)=>i%3===k);return [Math.min(...v),Math.max(...v)]})];
const more=(a,b)=>{const had=new Set(b.map(q=>JSON.stringify(q)));return a.filter(q=>!had.has(JSON.stringify(q)))};     // what the items add to the room
console.log(JSON.stringify({lights:more(s.lights,none.lights),halos:s.halos.length,own:more(s.parts.map(size),none.parts.map(size))}))"""


class WallLights(unittest.TestCase):
    def setUp(self):
        self.raw = model.read_yaml(START.read_text(encoding='utf-8'))

    def load(self, *items):
        return model.parse(dict(self.raw, items=list(items)), START)

    def scene(self, m):
        return json.loads(subprocess.check_output(['node', '-e', BUILD], input=json.dumps(web.data(m, m.floors)), text=True, cwd=ROOT, timeout=60))

    def test_usual_values_and_what_does_not_fit(self):
        m = self.load(LAMP)
        item = web.data(m, m.floors)['items'][0]
        self.assertEqual({k: item.get(k, 'even') for k in walllights.USUAL}, walllights.USUAL)
        self.assertNotIn('beam', item)                      # so that light made before there were beams stays
        self.assertEqual(m.warnings, [])
        self.assertFalse(m.items[0].solid)                  # nobody walks into it
        for change, wrong in ((dict(at=[1000, 150, 1020, 260]), 'width'), (dict(at=[1000, 150, 1060, 215]), 'depth'), (dict(at=[1000, 150, 1100, 260]), 'depth must be 115'), (dict(height=100), 'height'), (dict(height='tall'), 'height'),
                              (dict(above_floor=2300), 'above_floor'), (dict(above_floor=-1), 'above_floor'), (dict(metal='gold'), 'metal'), (dict(metal=['brass']), 'metal'), (dict(shine='left'), 'shine'), (dict(tone='red'), 'tone'), (dict(beam='thin'), 'beam'),
                              (dict(material='oak'), 'remove material'), (dict(seats=2), 'remove seats')):
            with self.subTest(change=change), self.assertRaisesRegex(model.PlanError, wrong): self.load(LAMP | change)
        for key, value in dict(shine='up', tone='warm', metal='brass').items():
            with self.subTest(key=key), self.assertRaisesRegex(model.PlanError, key): self.load(dict(type='box', at=[1000, 1000, 1500, 1500], **{key: value}))

    def test_it_needs_a_wall_behind_it(self):
        self.assertRegex(str(self.load(LAMP | dict(face='up')).warnings), 'no wall behind it')
        self.assertRegex(str(self.load(LAMP | dict(at=[2000, 2000, 2060, 2110])).warnings), 'no wall behind it')
        self.assertEqual(self.load(LAMP | dict(at=[150, 4800, 260, 4860], face='right')).warnings, [])

    def test_symbol(self):
        layer, outline, detail = symbols.SYMBOLS['wall_light'](60, 110, {})
        self.assertEqual((layer, outline), ('A-FURNITURE', [('c', 0, -25, 30)]))
        self.assertEqual(max(p[1] for p in detail[0][1]), 55)      # its arm ends at the wall

    def test_where_the_light_goes(self):
        ways = lambda **o: [[round(v) for v in l['dir']] for l in self.scene(self.load(LAMP | o))['lights']]
        self.assertEqual(ways(), [[0, 1, 0], [0, -1, 0], [0, 0, -1]])
        self.assertEqual(ways(shine='both'), [[0, 1, 0], [0, -1, 0]])
        self.assertEqual(ways(shine='up'), [[0, 1, 0]])
        self.assertEqual(ways(shine='down'), [[0, -1, 0]])
        self.assertEqual(ways(at=[150, 4800, 260, 4860], face='right')[2], [-1, 0, 0])      # at its own wall
        s = self.scene(self.load(LAMP | dict(height=900, above_floor=1000, metal='black')))
        self.assertGreater(s['halos'], 0)
        self.assertEqual({p[0] for p in s['own']}, {'black'})
        self.assertAlmostEqual(min(p[3] for p in s['own']), 1.0, places=4); self.assertAlmostEqual(max(p[4] for p in s['own']), 1.9, places=4)
        self.assertAlmostEqual(min(p[5] for p in s['own']), .15, places=4); self.assertAlmostEqual(max(p[6] for p in s['own']), .26, places=4)
        self.assertNotEqual(*(self.scene(self.load(LAMP | dict(tone=t)))['lights'][0]['c'] for t in ('warm', 'cool')))

    def test_marked_in_the_scene(self):
        """Plans without one keep their baked light."""
        text = SCENE.read_text(encoding='utf-8')
        rest = re.sub(r'/\*sconce\*/.*?/\*endSconce\*/\n?', '', text, flags=re.S)
        self.assertNotIn('wall_light:', rest)
        simulate = lambda plan, key, *rest: 'const LIGHT=' + json.dumps(dict(key=key)) + ';'
        plain, lamp = self.load(dict(type='box', at=[1000, 1000, 1500, 1500])), self.load(LAMP)
        with tempfile.TemporaryDirectory() as folder, patch.object(bake, 'run', simulate):
            one, two, before = Path(folder) / 'one', Path(folder) / 'two', Path(folder) / 'before/bake'
            for p in (one, two, before, before.parent / 'viewer'): p.mkdir(parents=True)
            (before.parent / 'viewer/scene.js').write_text(rest, encoding='utf-8')
            kept = [bake.light(m, p, True, 1)[0] for m, p in ((plain, one), (lamp, two))]
            with patch.object(bake, 'HERE', before):
                self.assertEqual(bake.light(plain, one, False, 1)[0], kept[0])
                self.assertIsNone(bake.light(lamp, two, False, 1)[0])


if __name__ == '__main__':
    unittest.main()

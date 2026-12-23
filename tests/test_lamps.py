"""Every lamp of the library lights up: its bulb glows, its shade is lit from inside, and it casts light."""
from pathlib import Path
from unittest.mock import patch
import json
import re
import tempfile
import unittest

from drafttour import bake, model, models, web

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'
SCENE = ROOT / 'drafttour/viewer/scene.js'
LAMPS = {k: v for k, v in models.LIBRARY.items() if v.get('lampWatts')}
STAND = {k: v for k, v in LAMPS.items() if not v.get('hangs')}


class Lamps(unittest.TestCase):
    def setUp(self):
        self.raw = model.read_yaml(START.read_text(encoding='utf-8'))

    def load(self, *items, **more):
        return model.parse(dict(self.raw, items=list(items), **more), START)

    def test_every_lamp_of_the_library_is_a_light(self):
        self.assertEqual({k for k, v in models.LIBRARY.items() if v['group'] == 'Lighting'} - set(LAMPS), {'ceiling_fan'})
        self.assertEqual(len(STAND), 11)
        for name in ('cove_floor_lamp', 'atoll_table_lamp', 'lagoon_woven_pendant', 'globe_pendant', 'desk_lamp'):
            with self.subTest(name=name):
                prims = models.read(models.find(name, None))['prims']
                self.assertEqual(sum(1 for p in prims if p.get('diffuser')), 1)
                self.assertTrue(all('map' not in p for p in prims if p.get('diffuser')))

    def test_a_bulb_is_what_the_file_of_a_lamp_lets_glow(self):
        """The two downloaded lamps have no part named light. One has a material that glows, the other a picture of where it glows."""
        globe, desk = (models.read(models.find(n, None))['prims'] for n in ('globe_pendant', 'desk_lamp'))
        self.assertEqual([bool(p.get('diffuser')) for p in globe], [False, False, True])
        self.assertEqual([bool(p.get('diffuser')) for p in desk], [False, True])
        self.assertLess(desk[1]['n'], desk[0]['n'] / 20)           # only the bulb, not the whole lamp
        raw = models.find('desk_lamp', None).read_bytes()         # wherever the file is kept
        self.assertEqual(len(models.unpack(raw)['prims']), 1)     # a model that is not a lamp of the library stays whole
        self.assertEqual(models.unpack(raw)['triangles'], models.unpack(raw, fixture=True)['triangles'])

    def test_a_lamp_that_stands_lights_from_under_its_bulb(self):
        for name, meta in STAND.items():
            with self.subTest(name=name):
                bulb = next(p for p in models.read(models.find(name, None))['prims'] if p.get('diffuser'))
                self.assertAlmostEqual(bulb['pos']['lo'][1] * 1000, meta['lampAt'], delta=5)       # the feet of a tripod dip a few mm under where the generator counts from
                item = web.data(self.load(dict(type=meta['type'], at=[2500, 3500], model=name)))['items'][0]
                self.assertEqual(item['lampWatts'], meta['lampWatts'])
                self.assertAlmostEqual(item['lampAt'], meta['lampAt'], delta=1)       # the place is rounded to whole mm, so the lamp is a hair off its real size
        tall = models.read(models.find('cove_floor_lamp', None))['size'][1]
        item = web.data(self.load(dict(type='box', at=[2500, 3500], model='cove_floor_lamp', height=2000)))['items'][0]
        self.assertAlmostEqual(item['lampAt'], STAND['cove_floor_lamp']['lampAt'] * 2000 / tall, delta=1)
        for name in ('lagoon_woven_pendant', 'globe_pendant', 'arc_chandelier', 'line_wall_sconce'):       # these give their light from their underside
            self.assertNotIn('lampAt', web.data(self.load(dict(type='decor', at=[2500, 3500], model=name)))['items'][0])

    def test_a_shade_glows_with_its_lamp(self):
        shades = lambda name, **o: [bool(p.get('shade')) for p in models.read(models.find(name, None))['prims']]
        self.assertEqual(sum(shades('cove_floor_lamp')), 1)
        self.assertEqual(sum(shades('globe_pendant')), 1)             # its glass
        self.assertEqual(sum(shades('desk_lamp')), 0)                 # a bare bulb
        self.assertEqual(sum(shades('sofa_3')), 0)                    # fabric that is not on a lamp
        m = self.load(dict(type='box', at=[2500, 3500], model='cove_floor_lamp'))
        marked = models.mark([m])
        with patch.dict(models.used([m])['cove_floor_lamp']['prims'][1], shade=0):      # the light a bake works out does not depend on it
            self.assertEqual(models.mark([m]), marked)

    def test_a_plan_with_a_lamp_starts_with_the_lights_off(self):
        lamp = dict(type='decor', at=[2500, 3500], model='atoll_table_lamp', above_floor=720)
        self.assertEqual(self.load(lamp).lighting['lamps'], 0)
        self.assertEqual(self.load(lamp, lighting=dict(lamps=1)).lighting['lamps'], 1)
        self.assertNotIn('lamps', self.load(dict(type='chair', at=[2500, 3500], model='armchair')).lighting)

    def test_additions_to_the_scene_are_marked(self):
        """The baked light of a plan without a standing lamp must survive this feature: the key leaves the marked parts out."""
        text = SCENE.read_text(encoding='utf-8')
        rest = text
        for mark in ('taskLamp', 'stands'):
            self.assertEqual(text.count(f'/*{mark}*/'), text.count(f'/*end{mark[0].upper()}{mark[1:]}*/'))
            rest = re.sub(rf'/\*{mark}\*/.*?/\*end{mark[0].upper()}{mark[1:]}\*/\n?', '', rest, flags=re.S)
        self.assertNotRegex(rest, r'lampAt|bulb\(')
        simulate = lambda plan, key, *rest: 'const LIGHT=' + json.dumps(dict(key=key)) + ';'
        desk, hung = self.load(dict(type='desk', at=[600, 400, 2000, 1100])), self.load(dict(type='decor', at=[2500, 3500], model='arc_chandelier'))
        stands = self.load(dict(type='box', at=[2500, 3500], model='cove_floor_lamp'))
        with tempfile.TemporaryDirectory() as folder, patch.object(bake, 'run', simulate):
            one, two, three, before = (Path(folder) / n for n in ('one', 'two', 'three', 'before/bake'))
            for p in (one, two, three, before, before.parent / 'viewer'): p.mkdir(parents=True)
            (before.parent / 'viewer/scene.js').write_text(rest, encoding='utf-8')
            kept = [bake.light(m, p, True, 1)[0] for m, p in ((desk, one), (hung, two), (stands, three))]
            with patch.object(bake, 'HERE', before):       # the file as it was before the feature
                self.assertEqual(bake.light(desk, one, False, 1)[0], kept[0])        # a desk's lamp only glows
                self.assertEqual(bake.light(hung, two, False, 1)[0], kept[1])        # a lamp that hangs lights as before
                self.assertIsNone(bake.light(stands, three, False, 1)[0])


if __name__ == '__main__':
    unittest.main()

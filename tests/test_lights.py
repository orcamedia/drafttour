"""Ceiling lights for plans that list none: what the build places, and that the editor places the same."""
import json
import os
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

from drafttour import editor, lights, model

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = [ROOT / 'projects' / n / 'plan.yaml' for n in ('_starter', 'reef-house', 'lagoon-apartment')] + [p for p in sorted((ROOT / 'examples').glob('*.yaml')) if p.stem != 'furniture-pricing']


def room(w=6000, d=5000, style=None, **more):
    raw = dict(name='One room', ceiling=2700, door_height=2100, outline=[[0, 0], [w, 0], [w, d], [0, d]],
               walls=[[0, 0, w, 150], [0, d - 150, w, d], [0, 0, 150, d], [w - 150, 0, w, d]], doors=[dict(at=[500, d - 150, 1400, d], swing='up', hinge='left', outside=True)],
               rooms=[dict(name='Room', rects=[[150, 150, w - 150, d - 150]])])
    if style: raw['lighting'] = dict(ceiling=style)
    return raw | more


class Lights(unittest.TestCase):
    def of(self, **more):
        return model.parse(room(**more), ROOT / 'plan.yaml').fittings

    def test_downlights_unless_the_plan_says_otherwise(self):
        for w, d, count in ((3000, 2600, 2), (6000, 5000, 6), (12000, 9000, 12)):
            with self.subTest(size=(w, d)):
                got = self.of(w=w, d=d)
                self.assertEqual({f['type'] for f in got}, {'downlight'})
                self.assertEqual(len(got), count)
                self.assertTrue(all(600 <= f['at'][0] - 150 <= w - 900 and 600 <= f['at'][1] - 150 <= d - 900 for f in got))      # not against a wall
        self.assertEqual(self.of(), self.of(style='downlights'))

    def test_other_styles(self):
        self.assertEqual({f['type'] for f in self.of(style='tracks')}, {'track'})
        self.assertEqual({f['type'] for f in self.of(w=3000, d=2600, style='tracks')}, {'downlight'})
        self.assertEqual(self.of(style='none'), [])
        self.assertEqual(sorted(f['line'] for f in self.of(style='cove')), [[190, 190, 190, 4810], [190, 190, 5810, 190], [190, 4810, 5810, 4810], [5810, 190, 5810, 4810]])
        sloped = dict(name='Room', rects=[[150, 150, 5850, 4850]], ceiling=dict(low=2400, high=3600, rise='right'))
        self.assertEqual({f['type'] for f in self.of(style='cove', rooms=[sloped])}, {'downlight'})
        own = [dict(type='downlight', at=[1000, 1000])]
        self.assertEqual(self.of(style='cove', fittings=own), own)

    def test_no_strip_between_the_parts_of_a_room(self):
        parts = [dict(name='Room', rects=[[150, 150, 3000, 4850], [3000, 150, 5850, 2500]])]
        lines = [f['line'] for f in self.of(style='cove', rooms=parts)]
        self.assertEqual([q for q in lines if q[0] == q[2] and 2900 < q[0] < 3100], [[2960, 2540, 2960, 4810]])
        shape = [dict(name='Room', shape=[[150, 150], [5850, 150], [5850, 2500], [3000, 2500], [3000, 4850], [150, 4850]])]
        self.assertEqual(len(self.of(style='cove', rooms=shape)), 6)

    def test_a_hanging_lamp_takes_the_place_of_downlights(self):
        plain = self.of()
        lamp = lambda at, name='arc_chandelier': self.of(items=[dict(type='decor', model=name, at=at)])
        left = lamp(plain[0]['at'])
        self.assertEqual(left, plain[1:])
        self.assertEqual(lamp([3000, 2500]), [f for f in plain if abs(f['at'][0] - 3000) > 900 or abs(f['at'][1] - 2500) > 900])
        self.assertEqual(lamp(plain[0]['at'], 'arc_vanity_light'), plain)      # on a wall

    def test_mistakes(self):
        for wrong in ('spots', 1, ['cove'], True):
            with self.subTest(wrong), self.assertRaisesRegex(model.PlanError, 'ceiling must be downlights, tracks, cove or none'): self.of(style=wrong)

    def test_beams(self):
        plan = lambda **more: model.parse(dict(name='Made up', outline=[[0, 0], [5400, 0], [5400, 4400], [0, 4400]], walls=[[0, 0, 5400, 200], [0, 4200, 5400, 4400], [0, 0, 200, 4400], [5200, 0, 5400, 4400]],
                                               rooms=[dict(name='Room', rects=[[200, 200, 5200, 4200]])], **more), ROOT / 'plan.yaml')
        beams = lambda **more: [f.get('beam') for f in plan(**more).fittings]
        spot, track, pendant = dict(type='downlight', at=[1000, 1000]), dict(type='track', line=[700, 2600, 4700, 2600]), dict(type='pendant', at=[3000, 3000])
        self.assertEqual(set(beams()), {None})             # nothing changes for a plan that says nothing, nor does its light
        self.assertEqual(set(beams(lighting=dict(beam='medium'))), {'medium'})
        self.assertEqual(beams(lighting=dict(beam='medium'), fittings=[spot, dict(spot, beam='narrow'), dict(track, beam='even'), pendant]), ['medium', 'narrow', None, None])
        self.assertEqual(beams(fittings=[dict(track, beam='wide'), spot]), ['wide', None])
        lamp = dict(type='wall_light', at=[4500, 200, 4560, 310], face='down')
        self.assertNotIn('beam', plan(items=[lamp]).items[0].opts)
        self.assertEqual(plan(items=[dict(lamp, beam='narrow')]).items[0].opts['beam'], 'narrow')
        for wrong, says in ((dict(lighting=dict(beam='thin')), 'beam must be even, narrow, medium or wide'), (dict(fittings=[dict(spot, beam=24)]), 'beam must be even, narrow, medium or wide'),
                            (dict(fittings=[dict(pendant, beam='wide')]), 'beam is for a downlight or a track'), (dict(items=[dict(lamp, beam='thin')]), 'beam must be even, narrow, medium or wide'),
                            (dict(items=[dict(type='sofa', at=[1000, 1000, 3000, 1900], beam='wide')]), 'beam is for a wall_light')):
            with self.subTest(says=says, wrong=wrong), self.assertRaisesRegex(model.PlanError, says): plan(**wrong)

    def test_the_editor_places_the_same(self):
        """Every sample without its own lights, in every style."""
        plain = lambda list_: sorted([f['type'], f.get('at') or f['line'], f.get('v', 0), f.get('top', 0)] for f in list_)
        with tempfile.TemporaryDirectory() as folder:
            def ask(n):
                raw = yaml.safe_load(SAMPLES[n].read_text(encoding='utf-8'))
                for part in (raw, *raw.get('floors', [])): part.pop('fittings', None)
                raw.pop('design_options', None)
                raw['lighting'] = {k: v for k, v in (raw.get('lighting') or {}).items() if k != 'ceiling'}
                path, page = Path(folder) / f'{n}.yaml', Path(folder) / f'{n}.html'
                path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding='utf-8')
                want = {}
                for style in lights.STYLES:
                    raw['lighting']['ceiling'] = style
                    want[style] = [plain(f.fittings) for f in model.parse(raw, SAMPLES[n]).floors]
                editor.write(model.load(path), page)
                ran = subprocess.run(['node', ROOT / 'tests/editor.cjs', page, 'lights'], capture_output=True, text=True, encoding='utf-8', timeout=180)
                return want, json.loads(ran.stdout) if not ran.returncode and ran.stdout else ran.stderr[:1500]
            with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool: results = list(pool.map(ask, range(len(SAMPLES))))
        for path, (want, got) in zip(SAMPLES, results, strict=True):
            with self.subTest(plan=path.parent.name if path.stem == 'plan' else path.stem):
                self.assertIsInstance(got, dict, got)
                got, off = {k: [plain(f) for f in v] for k, v in got.items()}, 120 if path.stem == 'curved-wall' else 1      # the two follow a curve in steps of their own
                shape = lambda all_: {k: [[(t, v, top) for t, _, v, top in f] for f in fs] for k, fs in all_.items()}
                self.assertEqual(shape(got), shape(want))
                near = lambda p, q: p[::2] == q[::2] and all(abs(a - b) <= off for a, b in zip(p[1], q[1]))
                self.assertEqual([p for k in want for f, g in zip(got[k], want[k]) for p in f if not any(near(p, q) for q in g)], [])


if __name__ == '__main__':
    unittest.main()

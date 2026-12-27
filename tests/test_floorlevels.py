"""Floors that lie higher or lower, the steps between them, and what stands on them. The plan is made up."""
import copy
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from drafttour import bake, cad, editor, floorlevels, model, schedule, web

ROOT = Path(__file__).resolve().parents[1]

PLAN = dict(
    name='Split', ceiling=2800, outline=[[0, 0], [9000, 0], [9000, 6000], [0, 6000]],
    walls=[[0, 0, 9000, 200], [0, 5800, 9000, 6000], [0, 200, 200, 5800], [8800, 200, 9000, 5800], [6000, 200, 6100, 5800], [6100, 3000, 8800, 3100]],
    doors=[dict(at=[6000, 1000, 6100, 1900], hinge='top', swing='right'), dict(at=[6000, 4000, 6100, 4900], hinge='top', swing='right'), dict(at=[2000, 5800, 2900, 6000], hinge='left', swing='up', outside=True)],
    rooms=[dict(name='Living', rects=[[200, 200, 6000, 5800]]), dict(name='Bath', rects=[[6100, 200, 8800, 3000]], level=-150), dict(name='Study', rects=[[6100, 3100, 8800, 5800]], level=150)],
    levels=[dict(at=[600, 600, 3600, 3400], level=-450)],
    level_steps=[dict(at=[3000, 1500, 3600, 2500], up='right')])


def read(**changes):
    return model.parse(copy.deepcopy(PLAN) | changes, Path('plan.yaml'))


class FloorLevels(unittest.TestCase):
    def setUp(self):
        self.whole = read(); self.m = self.whole.floors[0]

    def at(self, x, d): return floorlevels.at(self.m, x, d)

    def wrong(self, text, **changes):
        with self.assertRaises(model.PlanError) as e: read(**changes)
        self.assertIn(text, str(e.exception))

    def test_heights(self):
        self.assertEqual([self.at(*p) for p in ((5000, 5000), (1000, 1000), (7000, 1000), (7000, 5000))], [0, -450, -150, 150])
        self.assertEqual([self.at(x, 2000) for x in (2900, 3100, 3500, 3700)], [-450, -300, -150, 0])

    def test_a_door_stands_on_the_higher_side(self):
        self.assertEqual([d.base for d in self.m.doors], [0, 150, 0])
        band = lambda z, x, d: next(any(inside(p, x, d) for p in polys) for a, b, polys in self.m.bands if a <= z < b)
        self.assertTrue(band(100, 6050, 4500)); self.assertFalse(band(200, 6050, 4500))      # wall under the threshold
        self.assertFalse(band(2200, 6050, 4500)); self.assertTrue(band(2300, 6050, 4500))    # and the head as much higher
        self.assertEqual(self.at(6050, 4500), 150); self.assertEqual(self.at(6050, 1500), 0)

    def test_one_walks_over_the_steps_only(self):
        self.assertEqual(self.whole.warnings, [])
        self.assertFalse(free(self.m, 3650, 3000)); self.assertTrue(free(self.m, 3600, 2000))
        self.assertTrue(free(self.m, 6050, 1500))           # one step down through the door
        deep = read(levels=[dict(at=[200, 200, 3600, 5800], level=-450)], level_steps=[], start=dict(at=[5000, 3000]), rooms=[dict(name='Living', rects=[[3600, 200, 6000, 5800]]), dict(name='Pit', rects=[[200, 200, 3600, 5800]]), *PLAN['rooms'][1:]])
        self.assertTrue(any('"Pit": cannot be reached' in w for w in deep.warnings), deep.warnings)

    def test_what_is_refused(self):
        self.wrong('level must be from', levels=[dict(at=[600, 600, 3600, 3400], level=-3000)])
        self.wrong('outside the outline', levels=[dict(at=[-900, 600, 3600, 3400], level=-300)])
        self.wrong('need a length of', level_steps=[dict(at=[3400, 1500, 3600, 2500], up='right')])
        self.wrong('Turn the steps', level_steps=[dict(at=[3000, 1500, 3600, 2500], up='left')])
        self.wrong('either at', levels=[dict(level=-300)])
        self.wrong('reaches over the ceiling', door_height=2700)

    def test_a_plan_without_levels_is_as_it_was(self):
        flat = {k: v for k, v in PLAN.items() if k not in ('levels', 'level_steps')} | dict(rooms=[{k: v for k, v in r.items() if k != 'level'} for r in PLAN['rooms']])
        m = model.parse(copy.deepcopy(flat), Path('plan.yaml'))
        self.assertEqual((m.floors[0].uneven, m.floors[0].flights, m.floors[0].brinks), ([], [], []))

    def test_what_stands_on_it(self):
        m = read(**FURNISHED); f = m.floors[0]; data = web.whole(m)['floors'][0]
        self.assertEqual(m.warnings, [])
        self.assertEqual([i.get('lift', 0) for i in data['items']], [-450, -450, 150, -150])
        self.assertEqual([p.get('base', 0) for p in data['partitions']], [-150])
        self.assertEqual([r.get('base', 0) for r in data['railings']], [0])                    # it stands on the edge, not in the lounge
        self.assertEqual((min(r[4] for r in data['wallFinishes'][0]['runs']), max(r[5] for r in data['wallFinishes'][0]['runs'])), (-150, 2800))
        self.assertEqual(min(r[4] for r in data['wallFinishes'][1]['runs']), 150)
        rows = {r['room']: r for r in schedule.rows(m)}
        self.assertEqual([rows[n]['ceiling'] for n in ('Living', 'Bath', 'Study')], [2800, 2950, 2650])
        self.assertIn('150 mm lower', rows['Bath']['finish'])
        self.assertEqual(sorted(t for _, _, t in floorlevels.marks(f)), ['+150', '-150', '-450'])

    def test_what_is_worth_saying(self):
        deep = read(levels=[dict(at=[600, 600, 3600, 3400], level=-800)], level_steps=[dict(at=[2400, 1500, 3600, 2500], up='right')], items=[dict(type='rug', at=[3000, 700, 4400, 1300]), dict(type='table', at=[3000, 2700, 4400, 3300])])
        self.assertTrue(any('drops 800 mm' in w for w in deep.warnings), deep.warnings)
        self.assertEqual([w for w in deep.warnings if 'two heights' in w], ['table near 3700, 3000: it stands on two heights of the floor. Move it to one of them'])

    def test_on_an_upper_floor(self):
        up = {k: v for k, v in PLAN.items() if k != 'name'}
        ground = dict(name='Ground', ceiling=2800, outline=PLAN['outline'], walls=PLAN['walls'], rooms=[dict(name='Hall', rects=[[200, 200, 6000, 5800]])])
        whole = lambda level, high: model.parse(dict(name='Two', floors=[ground | dict(height=high), up | dict(name='Up', levels=[dict(at=[600, 600, 3600, 3400], level=level)], level_steps=[])]), Path('plan.yaml'))
        with self.assertRaises(model.PlanError) as e: whole(-450, 3100)
        self.assertIn('the slab over the floor below is 300 thick', str(e.exception))
        self.assertEqual(whole(-450, 3400).floors[1].uneven[0][0] in (-150, 150, -450), True)

    def test_the_drawing(self):
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(self.m, Path(folder), 'plan', scale=50)
            text = (Path(folder) / 'plan.dxf').read_text(encoding='utf-8')
        for word in ('+150', '-150', '-450', 'UP'): self.assertIn(f'\n{word}\n', text)

    def test_level_floors_keep_their_light(self):
        """Without its marked parts scene.js is what it was, so no other plan has to be baked again. A plan with levels is, when one changes."""
        text = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8'); rest = re.sub(r'/\*level\*/.*?/\*endLevel\*/', '', text, flags=re.S)
        self.assertEqual(text.count('/*level*/'), text.count('/*endLevel*/'))
        for word in ('floorLevels', 'wells', 'treads', 'base ||', 'base)', 'i.lift', 'endLevel'): self.assertNotIn(word, rest)
        self.assertLessEqual({'floorLevels', 'wells', 'treads'}, set(bake.GEOMETRY))
        self.assertFalse({'floorLevels', 'wells', 'treads'} & set(web.whole(model.load(ROOT / 'projects/_starter/plan.yaml'))['floors'][0]))

    def test_the_light_has_one_floor_everywhere(self):
        """What lies under the steps would share its place in the light picture with them."""
        seen = [(h, shape(p)) for h, polys in floorlevels.bare(web.whole(self.m)['floors'][0]) for p in polys]
        self.assertAlmostEqual(sum(g.area for _, g in seen), unary_union([g for _, g in seen]).area, delta=10)
        self.assertEqual({h for h, g in seen if g.contains(Point(3200, 2000))}, {-300})

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to exercise the editor scripts')
    def test_the_editor_says_the_same(self):
        m = read(**FURNISHED); f = web.whole(m)['floors'][0]
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'; plan = Path(folder) / 'plan.yaml'
            plan.write_text(yaml.safe_dump(copy.deepcopy(PLAN) | FURNISHED, sort_keys=False), encoding='utf-8')
            editor.write(model.load(plan), page)
            out = json.loads(subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'floorlevels'], text=True, encoding='utf-8', timeout=60))
        area = lambda polys: sum(shape(p).area for p in polys); made = out['made']
        for key in ('floorLevels', 'wells', 'treads'):
            mine = made['uneven' if key == 'floorLevels' else key]
            for a, b in zip(sorted(f[key], key=str), sorted(mine, key=str), strict=True): self.assertEqual({k: v for k, v in a.items() if k != 'polys'}, {k: v for k, v in b.items() if k != 'polys'})
            self.assertAlmostEqual(sum(area(q['polys']) for q in f[key]), sum(area(q['polys']) for q in mine), delta=5000)
        self.assertAlmostEqual(made['floor'] / area(f['floor']), 1, places=3)
        self.assertEqual(made['doors'], [d.get('base', 0) for d in f['doors']])
        self.assertEqual(made['lifts'], [i.get('lift', 0) for i in f['items']])
        self.assertEqual(made['partitions'], [-150]); self.assertEqual(made['railings'], [0])
        self.assertEqual(made['laid'], [[q['h'] for q in r.get('laid', [])] for r in f['rooms']])
        self.assertLess(abs(made['free'] - sum(f['grid']['runs'][1::2])), 40)       # they differ along the railing, as they do on a level floor
        for mine, theirs in zip(made['finishes'], f['wallFinishes'], strict=True):
            self.assertEqual((min(float(r.split()[0]) for r in mine), max(float(r.split()[1]) for r in mine)), (min(r[4] for r in theirs['runs']), max(r[5] for r in theirs['runs'])))
        self.assertTrue(out['deeper']); self.assertIn('Steps 1: 5 steps up 700 mm need a length of 1000 mm', out['help'])
        self.assertEqual(out['refused'][::2], [False, False]); self.assertIn('Keep it inside', out['refused'][3])
        self.assertEqual((out['turned'], out['kept']), (dict(up='left'), dict(up='right'))); self.assertIn('as high as', out['none']['why'])
        self.assertEqual(out['mirrored'], [[dict(at=[5400, 600, 8400, 3400], level=-450)], [dict(at=[5400, 1500, 6000, 2500], up='left')]])
        self.assertEqual(out['moved'], [[dict(at=[700, 650, 3700, 3450], level=-450)], [dict(at=[3100, 1550, 3700, 2550], up='right')]])
        self.assertIsNone(out['level']['uneven']); self.assertEqual(set(out['level']['lifts'] + out['level']['doors']), {0}); self.assertGreater(out['level']['floor'], 53.9e6)


FURNISHED = dict(partitions=[dict(line=[7600, 200, 7600, 1500])], railings=[dict(line=[600, 3440, 3600, 3440], type='glass')],
                 items=[dict(type='sofa', at=[700, 1100, 1600, 2900], face='right'), dict(type='coffee_table', at=[1900, 1700, 2500, 2300]), dict(type='bed', at=[7000, 3500, 8600, 5500], face='up'), dict(type='wc', at=[6300, 2300, 6700, 2950], face='up')],
                 wall_finishes=[dict(room='Bath', kind='tile'), dict(room='Study', color='#7a8b6f')], rooms=[PLAN['rooms'][0], PLAN['rooms'][1] | dict(floor='tile'), PLAN['rooms'][2]])


def shape(rings): return Polygon(rings[0], rings[1:])


def inside(rings, x, d):
    return Polygon(rings[0], rings[1:]).contains(Point(x, d))


def free(m, x, d):
    k, n, on = int(d // 100) * m.nx + int(x // 100), 0, False
    for run in m.runs:
        n += run
        if k < n: return on
        on = not on


if __name__ == '__main__': unittest.main()

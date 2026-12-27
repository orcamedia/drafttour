"""Openings in a ceiling and the roof, windows whose glass goes on into the ceiling, and glass around a corner of the house."""
import copy
import re
import tempfile
import unittest
from pathlib import Path

import ezdxf
import yaml
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from drafttour import bake, cad, model, openinglist, web

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'examples/roof-windows.yaml'
RAW = yaml.safe_load(PLAN.read_text(encoding='utf-8'))


def plan(change=lambda raw: None):
    raw = copy.deepcopy(RAW); change(raw)
    return model.parse(raw, PLAN)


def wrong(change):
    try: plan(change)
    except model.PlanError as e: return str(e)
    return ''


def data(m, i=0): return web.data(m.floors[i], m.floors)
def area(polys): return unary_union([Polygon(p[0], p[1:]) for p in polys])
def opening(i=0, **more): return lambda raw: raw['ceiling_openings'][i].update(more)


class CeilingHoles(unittest.TestCase):
    def test_nothing_is_left_in_the_way(self):
        """Neither the ceiling, its lid nor the roof covers an opening, and the shaft goes all the way around it."""
        m = plan(); q = data(m); roof = m.outside.data['roof']
        self.assertEqual(len(q['skyholes']), 4)
        for hole in q['skyholes']:
            ring = Polygon(hole['ring']); room = ring.intersection(unary_union([r.U for r in m.rooms])).buffer(-5)
            with self.subTest(at=ring.bounds):
                for polys in [q['roof'], *(t['polys'] for t in q['tops'])]: self.assertLess(area(polys).intersection(room).area, 1)
                for f in roof['faces']: self.assertLess(area(f['polys']).intersection(ring).area, 1)
                sides = sum(((a - c) ** 2 + (b - e) ** 2) ** .5 for a, b, c, e, *_ in q['rises'] if all(ring.exterior.distance(Point(p)) < .2 for p in ((a, b), (c, e))))
                self.assertAlmostEqual(sides, ring.length - (3000 if hole.get('front') else 0), delta=2)
                a, b, c = hole['plane']; self.assertTrue(all(a + b * x + c * d > 2500 for x, d in hole['ring']))
        self.assertEqual([bool(h.get('hatch')) for h in q['skyholes']], [False, False, True, False])

    def test_without_a_roof_and_in_a_flat_ceiling(self):
        def flat(raw): raw.pop('outside'); raw['rooms'][0].pop('ceiling')
        m = plan(flat); q = data(m)
        self.assertEqual({tuple(h['plane']) for h in q['skyholes']}, {(2500 + 150 + 80, 0, 0)}); self.assertNotIn('tops', q); self.assertTrue(q['rises'])
        self.assertEqual(data(plan(lambda raw: (flat(raw), opening(1, up=400)(raw))))['skyholes'][1]['plane'][0], 3050)

    def test_what_is_wrong_is_said(self):
        for change, words in ((opening(at=[5500, 900, 6700, 2100]), 'has to lie in one room'), (opening(at=[1000, 2400, 2200, 3600]), 'under one slope'), (opening(at=[1000, 900, 1100, 2100]), 'from 200 to'), (opening(at=[2250, 900, 3360, 2100]), 'from another one'),
                              (opening(shape='star'), 'shape must be'), (opening(glass='blue'), 'glass must be'), (opening(2, columns=2), 'only an opening'), (opening(1, columns=12, frame_width=100), 'less than 100 mm'), (opening(up=-1), 'up must be'), (opening(colour='#ffffff'), 'colour'),
                              (lambda raw: raw['windows'][0].update(over=100), 'over must be'), (lambda raw: raw['windows'][0].update(over=5000), 'reach less far'), (lambda raw: raw['windows'][0].update(head=2000), 'Leave out head'), (lambda raw: raw['windows'][0].update(shape='oval'), 'does not go with')):
            with self.subTest(words=words): self.assertIn(words, wrong(change))
        raw = dict(name='Two', ceiling=2500, floors=[dict(outline=RAW['outline'], walls=RAW['walls'][:4], rooms=[dict(name=n, rects=[[200, 200, 9800, 5800]])], **more) for n, more in (('Below', dict(ceiling_openings=RAW['ceiling_openings'][:1])), ('Above', {}))])
        with self.assertRaisesRegex(model.PlanError, 'a floor above it'): model.parse(raw, PLAN)

    def test_lights_keep_out(self):
        m = plan(); holes = unary_union([Polygon(h['ring']) for h in m.sky_data])
        self.assertTrue(m.fittings); self.assertFalse([f for f in m.fittings if holes.contains(Point(f['at'][:2]))])
        self.assertTrue(any('hangs in an opening' in w for w in plan(lambda raw: raw.update(fittings=[dict(type='downlight', at=[1600, 1500])])).warnings))

    def test_glass_around_a_corner(self):
        m = plan(); q = data(m)['windows']
        self.assertEqual([w.get('wall') for w in q], [None, [7600, 5800, 10000, 6000], [9800, 3400, 10000, 5800]])       # the corner of the wall belongs to one of them
        self.assertEqual([w['design'].get('ends') for w in q], [None, [0, 2330], [0, 2515]])
        for change in (dict(sill=700), dict(at=[9800, 3400, 10000, 5700]), dict(frame_width=60)):
            self.assertFalse(any('wall' in w for w in data(plan(lambda raw: raw['windows'][2].update(change)))['windows']))
        def bare(raw): [w.clear() or w.update(at=at, sill=600, head=2200, glass='none') for w, at in zip(raw['windows'][1:], ([7600, 5800, 10000, 6000], [9800, 3400, 10000, 6000]))]
        self.assertEqual([bool(w.get('wall')) for w in data(plan(bare))['windows']], [False, True, True])

    def test_drawings_and_schedule(self):
        m = plan(); lines = {r['mark']: r for r in openinglist.rows(m)}
        self.assertEqual(list(lines), ['D1', 'D2', 'W1', 'W2', 'W3', 'R1', 'R2', 'O1'])
        self.assertEqual((lines['R1']['glass'], openinglist.top(lines['R1']), lines['R2']['leaves'], lines['O1']['type']), ('Clear', 'circle', '3 panes', 'Opening in the ceiling')); self.assertIn('1800 mm into the ceiling', lines['W1']['how'])
        self.assertEqual(openinglist.total(list(lines.values())), '2 doors  ·  3 windows  ·  2 windows in the ceiling  ·  1 opening')
        with tempfile.TemporaryDirectory() as folder:
            self.assertTrue(openinglist.write(m, Path(folder), 'x').exists()); cad.draw(m, Path(folder), 'x')
            ink = ezdxf.readfile(next(Path(folder).glob('*.dxf'))).modelspace().query('LINE[layer=="A-SKYLIGHT"]'); self.assertGreater(len(ink), 60)

    def test_other_plans_keep_their_light(self):
        text = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8'); left = re.sub(r'/\*(skyhole|corner)\*/.*?/\*end(Skyhole|Corner)\*/', '', text, flags=re.S)
        self.assertFalse(re.search(r'skyholes|skyframe|\bround\) \{|endCorner', left))
        def none(raw): raw.pop('ceiling_openings'); raw['windows'] = raw['windows'][1:2]
        q = data(plan(none)); self.assertNotIn('skyholes', q); self.assertFalse(any('wall' in w for w in q['windows']))
        self.assertIn('skyholes', bake.GEOMETRY)


if __name__ == '__main__':
    unittest.main()

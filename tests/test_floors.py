"""Angled walls, stairs and several floors. Run: .venv/bin/python -m unittest discover tests"""
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import yaml
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from drafttour import cad, dxf, lifts, model, stairs, web

HOUSE = ROOT / 'tests/projects/reef-house/plan.yaml'


class House(unittest.TestCase):
    def setUp(self):
        self.raw = yaml.safe_load(HOUSE.read_text(encoding='utf-8'))

    def load(self, raw):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'plan.yaml'
            p.write_text(yaml.safe_dump(raw), encoding='utf-8')
            return model.load(p)

    def test_house(self):
        m = model.load(HOUSE)
        self.assertEqual(m.warnings, [])
        self.assertEqual([f.elevation for f in m.floors], [0, 3000])
        self.assertEqual(m.floors[1].voids[0]['ring'], [[round(x), round(d)] for x, d in m.floors[0].stairs[0].hole.exterior.coords[:-1]])
        json.dumps(web.whole(m))

    def test_one_floor_needs_no_floors(self):
        m = model.load(ROOT / 'projects/_starter/plan.yaml')
        self.assertEqual((len(m.floors), m.title), (1, ''))

    def test_mistakes_are_named(self):
        def wrong(text, change):
            raw = yaml.safe_load(HOUSE.read_text(encoding='utf-8'))
            change(raw)
            with self.assertRaisesRegex(model.PlanError, text):
                self.load(raw)
        wrong('does not follow a wall', lambda r: r['floors'][0]['doors'][2].update(line=[5000, 4000, 5600, 4600]))
        wrong('no floor above', lambda r: r['floors'][1].update(stairs=r['floors'][0]['stairs']))
        wrong('its own name', lambda r: r['floors'][1]['rooms'][0].update(name='Study'))
        wrong('inside each floor', lambda r: r.update(walls=[]))
        wrong('too small', lambda r: r['floors'][0]['stairs'][0].update(at=[8700, 200, 10800, 1500]))
        wrong('two points are', lambda r: r['floors'][0]['dimensions'][4].update(mm=5200))

    def test_missing_stairs_are_noticed(self):
        del self.raw['floors'][0]['stairs']
        self.assertTrue(any('no stairs lead here' in w for w in self.load(self.raw).warnings))

    def test_tiles_leave_the_stairs_open(self):
        """The own floor of a room upstairs, tiles or a finish, does not lie over the opening of the stairs."""
        room = dict(name='Landing', rects=[[200, 200, 7800, 5800]])
        raw = dict(name='Two', ceiling=2600, floors=[dict(outline=[[0, 0], [8000, 0], [8000, 6000], [0, 6000]], walls=[[0, 0, 8000, 200], [0, 5800, 8000, 6000], [0, 0, 200, 6000], [7800, 0, 8000, 6000]], rooms=[dict(room, name=n)], **more)
                                                    for n, more in (('Hall', dict(stairs=[dict(at=[2000, 2000, 6000, 3000], up='right')])), ('Landing', {}))])
        for change in (dict(floor='tile'), dict(floor=dict(kind='paint', color='#aa8866'))):
            with self.subTest(change):
                raw['floors'][1]['rooms'][0].update(change); m = model.parse(raw, ROOT / 'x.yaml')
                below, above = (web.data(f, m.floors)['rooms'][0] for f in m.floors); hole = m.floors[1].below[0].hole; self.assertNotIn('laid', below)
                laid = unary_union([Polygon(p[0], p[1:]) for q in above['laid'] for p in q['polys']]); self.assertLess(laid.intersection(hole).area, 1); self.assertAlmostEqual(laid.area, 7600 * 5600 - hole.area, delta=5)
                self.assertEqual([q['h'] for q in above['laid']], [0])
                raw['floors'][1]['levels'] = [dict(at=[200, 3800, 2200, 5800], level=150)]; m = model.parse(raw, ROOT / 'x.yaml'); del raw['floors'][1]['levels']      # a part of it lies higher too
                area = {q['h']: sum(Polygon(p[0], p[1:]).area for p in q['polys']) for q in web.data(m.floors[1], m.floors)['rooms'][0]['laid']}
                self.assertEqual(set(area), {0, 150}); self.assertAlmostEqual(area[150], 2000 * 2000, delta=5); self.assertAlmostEqual(area[0], 7600 * 5600 - 2000 * 2000 - hole.area, delta=5)

    def test_stairs_of_timber(self):
        """Their colour goes to the steps and to the railing around the opening they come up through."""
        self.raw['floors'][0]['stairs'][0]['color'] = '#8a4a2b'; m = self.load(self.raw); below, above = (web.data(f, m.floors) for f in m.floors[:2])
        self.assertEqual((below['stairs'][0]['color'], above['voids'][0]['color']), ('#8a4a2b', '#8a4a2b'))
        self.raw['floors'][0]['stairs'][0]['color'] = 'brown'
        with self.assertRaisesRegex(model.PlanError, 'color is that of timber stairs'): self.load(self.raw)

    def test_stairs_outside_the_house_reach_a_deck(self):
        """The slab of a deck over the garden is open where they come up, also when the roof lies over the floor below."""
        raw = dict(name='Deck', ceiling=2600, outside=dict(plot=[-5000, -5000, 15000, 12000], roof=dict(type='gable', floor=1)), floors=[
            dict(outline=[[0, 0], [8000, 0], [8000, 6000], [0, 6000]], walls=[[0, 0, 8000, 200], [0, 5800, 8000, 6000], [0, 0, 200, 6000], [7800, 0, 8000, 6000]], rooms=[dict(name='Hall', rects=[[200, 200, 7800, 5800]])], stairs=[dict(at=[8600, 200, 12400, 1200], up='right')]),
            dict(outline=[[8000, 0], [14000, 0], [14000, 6000], [8000, 6000]], walls=[], rooms=[dict(name='Deck', rects=[[8000, 0, 14000, 6000]], balcony='timber', ceiling='sky')])])
        m = model.parse(raw, ROOT / 'x.yaml'); slab, hole = web.data(m.floors[1], m.floors)['slab'], m.floors[1].below[0].hole
        for key in ('polys', 'over'): self.assertLess(unary_union([Polygon(p[0], p[1:]) for p in slab[key]]).intersection(hole).area, 1, key)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed for editor geometry')
    def test_editor_stairs_match_build(self):
        cases = [dict(at=[100, 200, 4300, 4100], shape=shape, up=up, turn=turn, width=900)
                 for shape in ('straight', 'l', 'u') for up in stairs.AHEAD for turn in ('left', 'right')]
        js = ROOT / 'drafttour/editor'
        code = (js / 'angles.js').read_text(encoding='utf-8') + (js / 'measure.js').read_text(encoding='utf-8')
        code += (js / 'stairs.js').read_text(encoding='utf-8') + """
const faces=['up','down','left','right'];
console.log(JSON.stringify(%s.map(s=>staircase(s,3150))));
""" % json.dumps(cases)
        # On standard input: Windows takes at most 32,767 characters on a command line, and these files are about that long.
        results = json.loads(subprocess.check_output(['node', '-'], input=code, text=True, encoding='utf-8'))
        for case, result in zip(cases, results):
            with self.subTest(**case):
                expected = stairs.build(**case, rise=3150)
                self.assertEqual(result['line'], [list(p) for p in expected.line])
                self.assertEqual(result['foot'], expected.foot)
                self.assertEqual(result['head'], expected.head)
                self.assertEqual(result['flights'], [vars(f) for f in expected.flights])
                self.assertEqual(result['landings'], [vars(q) for q in expected.landings])
                self.assertTrue(Polygon(result['hole']).equals(expected.hole))

    @unittest.skipUnless(shutil.which('node'), 'Node is needed for editor geometry')
    def test_editor_winders_and_three_flights_match_build(self):
        cases = [dict(at=at if up in ('up', 'down') else [at[1], at[0], at[3], at[2]], shape=shape, up=up, turn=turn, winders=winders, **({'width': width} if width else {}))
                 for shape, at, width in (('l', [100, 200, 3300, 3500], 900), ('u', [100, 200, 2300, 3700], None), ('three', [100, 200, 3200, 3400], 950), ('three', [100, 200, 3200, 3400], None))
                 for up in stairs.AHEAD for turn in ('left', 'right') for winders in (False, True)]
        js = ROOT / 'drafttour/editor'
        code = ''.join((js / f'{n}.js').read_text(encoding='utf-8') for n in ('angles', 'shape', 'measure', 'stairs')) + """
const faces=['up','down','left','right'];
console.log(JSON.stringify(JSON.parse(%s).map(s=>{const t=staircase(s,3150);return {...t,winders:t.winders||[],opening:stairOpening(t)};})));
""" % json.dumps(json.dumps(cases))
        flat = lambda v: [n for q in v for n in flat(q)] if isinstance(v, (list, tuple)) else [v]
        ways = lambda rails: sorted(sorted([[round(v) for v in r[:len(r) // 2]], [round(v) for v in r[len(r) // 2:]]]) for r in rails)
        for case, result in zip(cases, json.loads(subprocess.check_output(['node', '-'], input=code, text=True, encoding='utf-8'))):
            with self.subTest(**case):
                st = stairs.build(**{'width': None, **case}, rise=3150)
                stairs.rails(st, Polygon())
                self.assertEqual([f['dir'] for f in result['flights']], [f.dir for f in st.flights])
                expected = dict(line=st.line, foot=st.foot, head=st.head, going=[st.going], flights=[[*f.rect, f.h0, f.h1, f.n] for f in st.flights],
                                landings=[[*g.rect, g.h] for g in st.landings], winders=[[g.ring, g.h] for g in st.winders])
                got = {**result, 'going': [result['going']], 'flights': [[*f['rect'], f['h0'], f['h1'], f['n']] for f in result['flights']],
                       'landings': [[*g['rect'], g['h']] for g in result['landings']], 'winders': [[g['ring'], g['h']] for g in result['winders']]}
                for k, v in expected.items():
                    self.assertEqual(len(flat(v)), len(flat(got[k])), k)
                    for x, y in zip(flat(v), flat(got[k])): self.assertAlmostEqual(x, y, delta=.01, msg=k)
                self.assertLess(Polygon(result['hole']).symmetric_difference(st.hole).area, 1)
                if case['winders'] or case['shape'] == 'three': self.assertEqual(ways(result['rails']), ways(st.rails))
                here, there = (unary_union([LineString([r[:2], r[2:]]) for r in rails]) for rails in (result['opening']['rails'], stairs.edge(st, Polygon())))
                self.assertLess(here.hausdorff_distance(there), 12)

    def test_winders_and_three_flights(self):
        """The steps fill the stairs without gaps or overlaps, each is as high as the next, and the way up stays on them."""
        for up in stairs.AHEAD:
            for shape, at in (('l', [0, 0, 3200, 3200]), ('u', [0, 0, 2100, 3600]), ('three', [0, 0, 3200, 3400])):
                if up in ('left', 'right'): at = [0, 0, at[3], at[2]]
                for turn in ('left', 'right'):
                    for winders in (False, True):
                        with self.subTest(up=up, shape=shape, turn=turn, winders=winders):
                            st = stairs.build(at, up, shape, turn, None, 3000, None, winders)
                            parts = [box(*q.rect) for q in st.flights + st.landings] + [Polygon(g.ring) for g in st.winders]
                            whole = unary_union(parts)
                            self.assertEqual((len(st.flights), len(st.landings), len(st.winders)), (3 if shape == 'three' else 2, 0 if winders else 2 if shape == 'three' else 1, (3 if shape == 'l' else 6) * winders))
                            self.assertEqual(sum(f.n for f in st.flights) + len(st.winders), st.steps)
                            self.assertAlmostEqual(sum(p.area for p in parts), whole.area, delta=5)
                            tops = sorted([f.h0 + (f.h1 - f.h0) * (i + 1) / f.n for f in st.flights for i in range(f.n)] + [g.h for g in st.winders])
                            for i, h in enumerate(tops): self.assertAlmostEqual(h, 3000 * (i + 1) / st.steps, delta=.01)
                            heights = [p[2] for p in st.line]
                            self.assertEqual((heights, heights[0], heights[-1]), (sorted(heights), 0, 3000))
                            self.assertTrue(whole.buffer(1).contains(LineString([p[:2] for p in st.line])))
                            for p in (st.foot, st.head): self.assertGreater(st.hole.distance(Point(p)), 300)

    def test_mistakes_in_stairs_that_turn(self):
        stair = self.raw['floors'][0]['stairs'][0]
        def load(**more):
            stair.clear(); stair.update(at=[8700, 200, 10800, 3400], up='up', **more)
            return self.load(self.raw)
        self.assertEqual(len(load(shape='u', winders=True).floors[0].stairs[0].winders), 6)
        self.assertIn('winders', web.data(load(shape='u', winders=True).floors[0])['stairs'][0])
        self.assertNotIn('winders', web.data(load(shape='u').floors[0])['stairs'][0])        # plans without them keep their baked light
        for more, text in ((dict(winders=True), 'for stairs that turn'), (dict(shape='u', winders='yes'), 'true or false'), (dict(shape='l', width=650, winders=True), 'at least 700 mm wide'), (dict(shape='three', width=1200), 'too small for its flights')):
            with self.subTest(text=text), self.assertRaisesRegex(model.PlanError, text): load(**more)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed for editor geometry')
    def test_editor_spirals_match_build(self):
        cases = [dict(at=[100, 200, 1900, 2100], shape='spiral', up=up, turn=turn, **({'leave': leave} if leave else {}))
                 for up in stairs.AHEAD for turn in ('left', 'right') for leave in (None, *stairs.AHEAD)]
        js = ROOT / 'drafttour/editor'
        code = ''.join((js / f'{n}.js').read_text(encoding='utf-8') for n in ('angles', 'shape', 'measure', 'stairs')) + """
const faces=['up','down','left','right'];
console.log(JSON.stringify(JSON.parse(process.argv.at(-1)).map(s=>{const t=staircase(s,3150);return {...t,opening:stairOpening(t)};})));
"""
        flat = lambda v: [n for q in v for n in flat(q)] if isinstance(v, (list, tuple)) else [v]
        for case, result in zip(cases, json.loads(subprocess.check_output(['node', '-', json.dumps(cases)], input=code.encode()))):
            with self.subTest(**case):
                st = stairs.build(**{'width': None, **case}, rise=3150)
                stairs.rails(st, Polygon())
                expected = dict(line=st.line, foot=st.foot, head=st.head, rails=st.rails, hole=list(st.hole.exterior.coords)[:-1], symbol=stairs.symbol(st), going=st.going, spiral=list(st.spiral.values()))
                got = {**{k: result[k] for k in expected}, 'spiral': [result['spiral'][k] for k in st.spiral]}
                for k, v in expected.items():
                    self.assertEqual(len(flat(v)), len(flat(got[k])), k)
                    for x, y in zip(flat(v), flat(got[k])): self.assertAlmostEqual(x, y, delta=.06, msg=k)
                for x, y in zip(flat(stairs.edge(st, Polygon())), flat(result['opening']['rails'])): self.assertAlmostEqual(x, y, delta=.51)

    def test_spiral_stairs(self):
        for up in stairs.AHEAD:
            for turn in ('left', 'right'):
                for leave in (None, *stairs.AHEAD):
                    for rise in (2600, 3000, 3600):
                        with self.subTest(up=up, turn=turn, leave=leave, rise=rise):
                            st = stairs.build([0, 0, 1800, 1800], up, 'spiral', turn, None, rise, leave)
                            q, (dx, dy) = st.spiral, stairs.AHEAD[up]
                            self.assertEqual((st.line[0][2], st.line[-1][2]), (0, rise))
                            self.assertTrue(all(b[2] >= a[2] - 1e-9 for a, b in zip(st.line, st.line[1:])))
                            self.assertLess(math.dist([900 - dx * 1250, 900 - dy * 1250], st.foot), 1)       # you walk on towards the post
                            ox, oy = stairs.AHEAD[leave] if leave else (-dx, -dy)
                            self.assertLess(math.dist([900 + ox * 1250, 900 + oy * 1250], st.head), 1)
                            (x, d, _), (u, v, _) = st.line[2:4]
                            self.assertGreater(((x - 900) * (v - d) - (d - 900) * (u - x)) * (1 if turn == 'right' else -1), 0)     # clockwise on the page
                            self.assertGreater(st.going, 130)
                            if q['sweep'] > 360: self.assertGreaterEqual(rise * 360 / q['sweep'], 1990)

    def test_lifts(self):
        shell = [[0, 0], [8000, 0], [8000, 8000], [0, 8000]]
        walls = [[0, 0, 8000, 200], [0, 7800, 8000, 8000], [0, 0, 200, 8000], [7800, 0, 8000, 8000]]

        def house(lift, on=0, **more):
            floors = [dict(name=n, outline=shell, walls=walls, rooms=[dict(name=n + ' room', rects=[[200, 200, 7800, 7800]])]) for n in 'ABC']
            floors[on]['lifts'] = [lift]
            floors[0] |= more
            return self.load(dict(name='T', floors=floors))
        for door, at, front in [('left', [6100, 3000, 7900, 4700], [5600, 3850]), ('up', [3000, 5000, 4800, 6700], [3900, 4500]), ('right', [100, 3000, 1800, 4800], [2300, 3900]), ('down', [3000, 100, 4800, 1800], [3900, 2300])]:
            with self.subTest(door=door):
                m = house(dict(at=at, door=door))
                self.assertEqual(m.warnings, [])           # visitors get to every floor without stairs
                for f in m.floors:
                    l = f.lifts[0]
                    self.assertEqual((l.lo, l.hi, l.front), (0, 2, front))
                    self.assertTrue(f.wall_shape.intersects(Point(at[0] + 50, at[1] + 50)))
                    self.assertFalse(f.wall_shape.intersects(Point((l.entry['at'][0] + l.entry['at'][2]) / 2, (l.entry['at'][1] + l.entry['at'][3]) / 2)))
                    self.assertFalse(f.rooms[0].U.contains(Point(l.inside)))
                    self.assertEqual([d['lift'] for d in web.data(f, m.floors)['doors']], [0])
        self.assertEqual([len(f.lifts) for f in house(dict(at=[6100, 3000, 7900, 4700], door='left', floors=2)).floors], [1, 1, 0])
        self.assertTrue(any('no lift stops here' in w for w in house(dict(at=[6100, 3000, 7900, 4700], door='left', floors=2)).warnings))
        self.assertNotIn('lifts', web.data(self.load(self.raw)))        # plans without a lift keep their baked light
        good = dict(at=[6100, 3000, 7900, 4700], door='left')
        for lift, on, more, text in [
                (dict(good, at=[6100, 3000, 7000, 4700]), 0, {}, 'at least 1300'), (dict(good, door='north'), 0, {}, 'door is the side'), (dict(good, floors=4), 0, {}, 'from 2 to 3'),
                (dict(good, floors=True), 0, {}, 'floors is the number'), (dict(good, width=1300), 0, {}, 'width of the door'), (dict(good, colour='red'), 0, {}, 'unknown setting colour'),
                (good, 2, {}, 'no floor above'), (dict(good, at=[6100, 3000, 8400, 4700]), 0, {}, 'outside the outline'),
                (good, 0, dict(stairs=[dict(at=[5500, 1000, 6500, 5000], up='up')]), 'overlaps the stairs')]:
            with self.subTest(text=text), self.assertRaisesRegex(model.PlanError, text): house(lift, on, **more)
        # a door on two sides: both open on every floor, unless opens names one of them, the lowest floor first
        through = dict(at=[3000, 3000, 4800, 4800], door='left', second_door='right')
        m = house(dict(through, opens=['left', 'both', 'right']))
        self.assertEqual(m.warnings, [])
        self.assertEqual([[s.door for s in f.lifts[0].used] for f in m.floors], [['left'], ['left', 'right'], ['right']])
        self.assertEqual([len([d for d in web.data(f, m.floors)['doors'] if d.get('lift') == 0]) for f in m.floors], [1, 2, 1])
        self.assertEqual([(q['door'], q.get('also', {}).get('door')) for q in (web.data(f, m.floors)['lifts'][0] for f in m.floors)], [('left', None), ('left', 'right'), ('right', None)])
        self.assertEqual([f.wall_shape.intersects(Point(4750, 3900)) for f in m.floors], [True, False, False])
        self.assertEqual([len(f.lifts[0].used) for f in house(through).floors], [2, 2, 2])
        for lift, text in ((dict(through, second_door='left'), 'another side than door'), (dict(good, opens=['left']), 'opens needs a second_door'), (dict(through, opens=['up']), 'left, right or both'), (dict(through, opens=['left'] * 4), 'left, right or both')):
            with self.subTest(text=text), self.assertRaisesRegex(model.PlanError, text): house(lift)
        with self.assertRaisesRegex(model.PlanError, 'several floors'):
            self.load(dict(name='T', outline=shell, walls=walls, lifts=[good], rooms=[dict(name='A', rects=[[200, 200, 7800, 7800]])]))

    def test_spiral_mistakes(self):
        shell, walls = [[0, 0], [8000, 0], [8000, 8000], [0, 8000]], [[0, 0, 8000, 200]]
        def build(**more):
            return self.load(dict(name='T', floors=[dict(name='G', outline=shell, walls=walls, stairs=[dict(at=[3000, 3000, 4700, 4700], up='up', shape='spiral', **more)], rooms=[dict(name='A', rects=[[0, 200, 8000, 8000]])]),
                                                    dict(name='F', outline=shell, walls=walls, rooms=[dict(name='B', rects=[[0, 200, 8000, 8000]])])]))
        m = build()
        self.assertEqual(m.warnings, [])
        self.assertTrue(m.floors[1].voids[0]['rails'])
        for more, says in ((dict(leave='north'), 'leave is for'), (dict(width=900), 'leave width out')):
            with self.assertRaisesRegex(model.PlanError, says): build(**more)
        raw = dict(at=[3000, 3000, 4000, 4000])
        with self.assertRaisesRegex(model.PlanError, '1200 by 1200'):
            self.load(dict(name='T', floors=[dict(name='G', outline=shell, walls=walls, stairs=[dict(raw, up='up', shape='spiral')], rooms=[dict(name='A', rects=[[0, 200, 8000, 8000]])]),
                                             dict(name='F', outline=shell, walls=walls, rooms=[dict(name='B', rects=[[0, 200, 8000, 8000]])])]))

    def test_open_door_beside_the_stairs(self):
        def warnings(swing):
            raw = yaml.safe_load((ROOT / 'projects/_starter/plan.yaml').read_text(encoding='utf-8'))
            ground = {k: raw.pop(k) for k in list(raw) if k in model.KEYS['floor'].split() and k not in ('name', 'ceiling', 'door_height')}
            next(d for d in ground['doors'] if d.get('outside'))['swing'] = swing
            names = [r['name'] for r in ground['rooms']]
            raw['floors'] = [dict(ground, name='Ground', stairs=[dict(at=[2200, 1000, 3100, 4600], up='up')]),
                             dict(name='Upper', outline=ground['outline'], walls=[], rooms=[dict(name='Loft', shape=ground['outline'])])]
            raw['tour'] = [*names, 'Loft']
            return [w for f in self.load(raw).floors for w in f.warnings if 'open door' in w]
        self.assertEqual(warnings('down'), [])                             # outwards
        self.assertTrue(any('Bathroom' in w for w in warnings('up')))      # into the room, against the foot of the stairs

    def test_every_kind_of_stairs(self):
        for up in stairs.AHEAD:
            for shape, at in (('straight', [0, 0, 1000, 4500]), ('l', [0, 0, 3200, 3200]), ('u', [0, 0, 2100, 3600])):
                if up in ('left', 'right') and shape != 'l':
                    at = [0, 0, at[3], at[2]]
                for turn in ('left', 'right'):
                    st = stairs.build(at, up, shape, turn, None, 3000)
                    with self.subTest(up=up, shape=shape, turn=turn):
                        self.assertEqual((st.line[0][2], st.line[-1][2]), (0, 3000))
                        self.assertEqual(sum(f.n for f in st.flights), st.steps)
                        self.assertTrue(st.hole.buffer(1).contains(LineString([p[:2] for p in st.line])))
                        for p in (st.foot, st.head):
                            self.assertGreater(st.hole.distance(Point(p)), 300)
                        dx, dy = stairs.AHEAD[up]
                        a, b = st.line[0], st.line[1]
                        self.assertGreater((b[0] - a[0]) * dx + (b[1] - a[1]) * dy, 0)
                        if shape != 'straight':            # to the right of someone walking up, or to the left
                            side = (st.head[0] - st.foot[0]) * -dy + (st.head[1] - st.foot[1]) * dx
                            self.assertGreater(side * (1 if turn == 'right' else -1), 0)

    def test_angled_walls_through_dxf(self):
        m = model.load(HOUSE)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            cad.draw(m, d, 'house')
            dxf.write(dxf.read(d / 'house.dxf'), 'Back', d / 'back')
            q = model.load(d / 'back/plan.yaml')
        self.assertLess(m.shell.symmetric_difference(q.shell).area, 1e4)
        self.assertLess(m.wall_shape.symmetric_difference(q.wall_shape).area, 5e4)
        for name in ('doors', 'windows'):
            a, b = ([model.shape_of(o) for o in getattr(k, name)] for k in (m, q))
            self.assertEqual(len(a), len(b))
            for i in a:
                self.assertTrue(any(i.symmetric_difference(j).area < .03 * i.area for j in b), i)
        mine, back = (next(o for o in k.doors if o.pose) for k in (m, q))
        for k in ('open', 'shut'):
            u, v = (o.pose.out(*o.leaves[0][k]) for o in (mine, back))
            self.assertLess(math.dist((u[0] - mine.pose.x, u[1] - mine.pose.d), (v[0] - back.pose.x, v[1] - back.pose.d)), .02)
        self.assertEqual(sorted(i.angle for i in m.items if not i.added and i.type != 'decor'), sorted(i.angle for i in q.items))
        self.assertEqual(sorted(k.mm for k in m.dims), sorted(k.mm for k in q.dims))


if __name__ == '__main__':
    unittest.main()

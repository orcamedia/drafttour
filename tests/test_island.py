"""Kitchen islands: one worktop over cabinets that face one way or both, an overhang for stools and closed ends."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import ezdxf

from drafttour import cabinets, editor, elevations, joinery, model, web

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / 'examples/island-kitchen.yaml'
UNITS = ['dishwasher', dict(unit='sink_unit', width=800), dict(unit='drawer_unit', width=600, **{'with': 'gas_hob'})]
KINDS = dict(open=dict(overhang=300), plain={}, panel=dict(overhang=250, ends='panel'), both=dict(model=[dict(unit='base_unit', width=1000), 'sink_unit', dict(unit='filler')], overhang=300, depth=350, ends='waterfall'), halves=dict(model=['base_unit'] * 3))
FACES = 'down', 'right', 'up', 'left'
BARS = dict(bar=dict(overhang=300, bar=1100), hood=dict(overhang=300, hood=900), all=dict(overhang=300, hood=1200, bar=1050, ends='waterfall'), panel=dict(overhang=250, bar=1000, hood=600, ends='panel'),
            back=dict(model=[dict(unit='base_unit', width=1000)] * 2, depth=350, overhang=300, bar=1150, hood=700, ends='waterfall'), turned=dict(model=[dict(unit='drawer_unit', width=900, **{'with': 'gas_hob'}), dict(unit='base_unit', width=1100)], depth=400, hood=800))


def plan(island, face='down', deep=1200, wide=2000, **more):
    w, l = (wide, deep) if face in ('down', 'up') else (deep, wide)
    raw = dict(name='Island', ceiling=2600, outline=[[0, 0], [6000, 0], [6000, 6000], [0, 6000]], walls=[[0, 0, 6000, 100]], rooms=[dict(name='Room', rects=[[0, 100, 6000, 6000]])],
               items=[dict(type='kitchen', at=[1000, 1500, 1000 + w, 1500 + l], face=face, model=UNITS, island=island) | more])
    return raw


def parse(raw): return model.parse(raw, ROOT / 'plan.yaml')


def size(island): return dict(deep=900) if 'model' not in island else {}


def node(js, data):
    r = subprocess.run(['node', '-e', js], input=json.dumps(data), capture_output=True, text=True, encoding='utf-8', cwd=ROOT)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


class Island(unittest.TestCase):
    def test_sizes(self):
        i = parse(plan(KINDS['both'])).items[0]; front, back = cabinets.legs(i.w, i.l, i.opts)
        self.assertEqual((front['l'], back['l'], front['w'], back['turn']), (550, 350, 1940, 2))
        self.assertAlmostEqual(sum(u[1] for u in back['units']), 1940, delta=1)
        self.assertEqual(cabinets.island(900, dict(island={})), (0, 20, 0, 880))
        self.assertEqual(cabinets.island(1200, dict(island=dict(units=[1]))), (0, 0, 600, 600))

    def test_refused(self):
        for wrong, more in (('stands free', dict(above=['wall_unit'])), ('stands free', dict(splashback=300)), ('stands free', dict(left=dict(model=['base_unit']))), ('as deep as its at', dict(depth=600)),
                            ('list of units', dict(model='bar_stool')), ('does not fit under', dict(model=['fridge', 'base_unit'])), ('does not fit under', dict(model=['wall_unit', 'base_unit']))):
            with self.subTest(more=more), self.assertRaisesRegex(model.PlanError, wrong): parse(plan({}, **more))
        for wrong, island in (('can have model', dict(colour=1)), ('can have model', True), ('ends must be', dict(ends='round')), ('ends must be', dict(ends=['panel'])), ('overhang must be', dict(overhang=900)), ('needs a model', dict(depth=350)),
                              ('leaves 150', dict(model=['base_unit'], overhang=600, depth=450)), ('does not fit under', dict(model=['tall_unit'])), ('must be from 350', dict(overhang=20))):
            with self.subTest(island=island), self.assertRaisesRegex(model.PlanError, wrong): parse(plan(island))

    def test_told_when_stretched(self):
        self.assertTrue(any('back of the island' in w for w in parse(plan(dict(model=['base_unit']))).warnings))

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to draw the cabinets')
    def test_drawn_as_planned(self):
        """The 3D model has the same runs as the plan, and nothing of the island stands outside its place."""
        js = """const t=require('./drafttour/viewer/things.js');console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(i=>({legs:t.cabinetLegs(i).map(({side,w,l,x,z,turn})=>({side,w,l,x,z,turn})),ring:t.cabinetRing(i),
          parts:t.cabinetJoinery(i).map(q=>[q.front,q.cabinet.boxes?.map(b=>b.slice(0,7)),q.cabinet.slab])}))))"""
        items = [web.data(parse(plan(k, face, **size(k))))['items'][0] for k in KINDS.values() for face in FACES]
        for i, got in zip(items, node(js, items), strict=True):
            for a, b in zip(cabinets.legs(i['w'], i['l'], i), got['legs'], strict=True):
                for k in b: self.assertEqual(a[k], b[k]) if k == 'side' else self.assertAlmostEqual(a[k], b[k], places=6)
            self.assertEqual(got['ring'], cabinets.ring(i['w'], i['l'], i))
            slab = next(s for _, _, s in got['parts'] if s); self.assertEqual(slab['tops'], [[-i['w'] / 2, i['w'] / 2, -i['l'] / 2, i['l'] / 2]])
            self.assertEqual(len(slab['holes']), sum(u[0] == 'sink_unit' for q in (i, i['island']) for u in q.get('units') or []))
            for x0, x1, z0, z1 in slab['holes']: self.assertTrue(-i['w'] / 2 < x0 < x1 < i['w'] / 2 and -i['l'] / 2 < z0 < z1 < i['l'] / 2)
            for _, x0, x1, y0, y1, z0, z1 in (b for _, boxes, _ in got['parts'] for b in boxes or []):
                self.assertTrue(-i['w'] / 2 - .1 <= x0 < x1 <= i['w'] / 2 + .1 and -i['l'] / 2 - .1 <= z0 < z1 <= i['l'] / 2 + .1 and (y0, y1) == (0, 870))

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to draw the cabinets')
    def test_hood_and_bar_as_planned(self):
        js = """const t=require('./drafttour/viewer/things.js');console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(i=>({hood:t.islandHood(i),parts:t.cabinetJoinery(i).map(q=>[q.cabinet.boxes,q.cabinet.slab])}))))"""
        plans = [(k, parse(plan(k, face, **size(k)))) for k in BARS.values() for face in FACES]; items = [web.data(m)['items'][0] for _, m in plans]
        for (k, m), i, got in zip(plans, items, node(js, items), strict=True):
            with self.subTest(island=k, face=m.items[0].turn):
                q, hood = m.items[0], cabinets.island_hood(i['w'], i['l'], i); self.assertEqual(hood is None, 'hood' not in k)
                boxes = [b for b, _ in got['parts'] for b in b or []]; slabs = [s for _, s in got['parts'] if s]; x, z = i['w'] / 2, i['l'] / 2
                if hood:
                    for a, b in zip(hood, got['hood'], strict=True): self.assertAlmostEqual(a, b, places=6)
                    self.assertEqual(hood[2], k['hood']); self.assertEqual(max(b[4] for b in boxes), 2600); self.assertEqual(i['island']['top'], 2600)
                    self.assertTrue(abs(hood[0]) + hood[2] / 2 <= x + .1 and abs(hood[1]) + hood[3] / 2 <= z + .1)
                self.assertEqual(len(slabs), 2 if 'bar' in k else 1)
                if 'bar' in k:                             # the worktop and the bar cover the island, and the panel stands between them
                    work, bar = slabs[0]['tops'][0], slabs[1]['tops'][0]; step, deep = cabinets.raised(i['l'], i)
                    self.assertEqual((work, bar), ([-x, x, step - z, z], [-x, x, -z, deep - z])); self.assertEqual((slabs[1]['low'], slabs[1]['high']), (k['bar'] - 30, k['bar']))
                    self.assertEqual([b[1:7] for b in boxes if b[3] == 900], [[-x, x, 900, k['bar'] - 30, step - z, deep - z]])

    def test_hood_and_bar_refused(self):
        for wrong, island in (('hood must be', dict(hood=300)), ('hood must be', dict(hood=True)), ('bar must be', dict(overhang=300, bar=900)), ('needs an overhang', dict(bar=1100)), ('needs an overhang', dict(overhang=100, bar=1100)),
                              ('under the raised bar', dict(model=['sink_unit', dict(unit='base_unit', width=1200)], overhang=300, depth=350, bar=1100))):
            with self.subTest(island=island), self.assertRaisesRegex(model.PlanError, wrong): parse(plan(island))
        with self.assertRaisesRegex(model.PlanError, 'needs a hob'): parse(plan(dict(hood=900), model=['sink_unit', 'base_unit'], deep=900))
        with self.assertRaisesRegex(model.PlanError, 'the ceiling is 1800 high above the hood'): parse(plan(dict(hood=900), deep=900) | dict(ceiling=1800))

    def test_hood_follows_the_ceiling(self):
        """Under a sloping ceiling its duct ends at the lowest point above it."""
        raw = plan(dict(hood=900), deep=900); raw['rooms'][0]['ceiling'] = dict(low=2400, high=3600, rise='right')
        i = parse(raw).items[0]
        hood = cabinets.island_hood(i.w, i.l, i.opts); at = 2400 + 1200 * (i.x + hood[0] - 150) / 6000
        self.assertAlmostEqual(i.opts['island']['top'], at, delta=.2)

    def test_bar_on_the_drawings(self):
        i = parse(plan(BARS['all'], deep=900)).items[0]; r = joinery.run(i, ROOT); front, back = r.views
        self.assertEqual([(q.what, q.long, q.size.split(' ')[0]) for q in r.lengths if 'thick' in q.size], [('Worktop', 2000, '620'), ('Raised bar', 2000, '320'), ('Panel under the bar', 2000, '120'),
                         *[('Worktop, down to the floor', 870, '620')] * 2, *[('Raised bar, down to the floor', 1020, '280')] * 2])
        self.assertEqual([u.name for u in r.units].count('island_hood'), 1)
        mid = lambda v: v.hood.x + v.hood.w / 2
        self.assertAlmostEqual(mid(front) + mid(back), front.wide); self.assertEqual([b[3] for b in front.boards + back.boards if b[2]], [870, 870, 1020, 1020])

    def test_dxf_goes_back(self):
        for kind, island in (KINDS | {'+' + k: v for k, v in BARS.items()}).items():
            with self.subTest(kind=kind):
                i = parse(plan(island, **size(island))).items[0]; text = cabinets.note(i.opts)
                again = model.read_yaml('{' + cabinets.noted(text, {*(u[0] for u in i.opts['units']), 'base_unit', 'filler'}).lstrip(', ') + '}')
                q = parse(plan(island, **size(island)) | dict(items=[dict(type='kitchen', at=[1000, 1500, 3000, 1500 + i.l], **again)])).items[0]
                self.assertEqual({k: v for k, v in q.opts['island'].items() if k != 'units'}, {k: v for k, v in i.opts['island'].items() if k != 'units'})
                self.assertEqual([u[0] for u in q.opts['island'].get('units', [])], [u[0] for u in i.opts['island'].get('units', [])])
        self.assertEqual(cabinets.noted('DraftTour {"model":"base_unit","island":{"ends":"x}, evil: 1"}}', {'base_unit'}), '')

    def test_symbol(self):
        """On the plan the cabinets lie at the front, and the overhang is free."""
        from drafttour.symbols import SYMBOLS
        i = parse(plan(KINDS['open'], deep=900)).items[0]; _, outline, detail = SYMBOLS['kitchen'](i.w, i.l, i.opts)
        ys = [p[1] for s in detail if s[0] == 'p' for p in s[1]]
        self.assertAlmostEqual(max(ys), 450 - 300, places=6); self.assertAlmostEqual(min(ys), -450, places=6)      # y points up, and the front is below

    def test_list_and_elevations(self):
        m = model.load(EXAMPLE); wall, isle = joinery.runs(m)
        self.assertTrue(isle.name.endswith('island')); self.assertEqual([v.title for v in isle.views], ['Front', 'Back']); self.assertEqual(sum(q.long for q in isle.lengths if q.what.startswith('Worktop')), 2560 + 2 * 870)
        with tempfile.TemporaryDirectory() as folder:
            for kind, island in (KINDS | {'+' + k: v for k, v in BARS.items()}).items():
                with self.subTest(kind=kind):
                    r = joinery.runs(m := parse(plan(island, **size(island)))); self.assertEqual(len(r[0].views), 2)
                    self.assertEqual(any(q.what == 'Back panel' for q in r[0].lengths), 'model' not in island); self.assertEqual(sum(q.what == 'End panel' for q in r[0].lengths), 2 * (island.get('ends') == 'panel'))
                    elevations.write(m, Path(folder), 'k', r); doc = ezdxf.readfile(Path(folder) / 'k.dxf')
                    self.assertGreaterEqual([round(d.get_measurement()) for d in doc.modelspace().query('DIMENSION')].count(2000), 2)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed for the editor')
    def test_editor(self):
        with tempfile.TemporaryDirectory() as folder:
            page, file = Path(folder) / 'e.html', Path(folder) / 'plan.yaml'
            def run(raw, tool):
                file.write_text(raw if isinstance(raw, str) else json.dumps(raw), encoding='utf-8'); editor.write(model.load(file), page)
                return subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, tool], text=True, encoding='utf-8', timeout=45)
            for kind, island in (KINDS | {'+' + k: v for k, v in BARS.items()}).items():
                for face in ('down', 'left'):
                    with self.subTest(kind=kind, face=face):
                        raw = plan(island, face, **size(island)); m = parse(raw)
                        self.assertEqual(sorted(json.loads(run(raw, 'cabinetlist'))), sorted(map(list, joinery.prices(m.items[0], ROOT))))
            for raw in (EXAMPLE.read_text(encoding='utf-8'), (ROOT / 'examples/bar-island.yaml').read_text(encoding='utf-8'), plan(KINDS['panel'], 'right', deep=900)):
                saved = run(raw, 'island'); model.parse(model.read_yaml(saved), file)      # what the designer writes builds


if __name__ == '__main__':
    unittest.main()

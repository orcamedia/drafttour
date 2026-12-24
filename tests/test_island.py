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

    def test_dxf_goes_back(self):
        for kind, island in KINDS.items():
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
            for kind, island in KINDS.items():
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
            for kind, island in KINDS.items():
                for face in ('down', 'left'):
                    with self.subTest(kind=kind, face=face):
                        raw = plan(island, face, **size(island)); m = parse(raw)
                        self.assertEqual(sorted(json.loads(run(raw, 'cabinetlist'))), sorted(map(list, joinery.prices(m.items[0], ROOT))))
            for raw in (EXAMPLE.read_text(encoding='utf-8'), plan(KINDS['panel'], 'right', deep=900)):
                saved = run(raw, 'island'); model.parse(model.read_yaml(saved), file)      # what the designer writes builds


if __name__ == '__main__':
    unittest.main()

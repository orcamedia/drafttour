"""Sections: the building cut along a line, read back from the DXF and compared with sizes worked out by hand."""
import copy
import tempfile
import unittest
from pathlib import Path

import ezdxf
from playwright.sync_api import sync_playwright
from shapely.geometry import Polygon

from drafttour import cad, editor, model, output, sections, sheetwords
from editor_browser import launch

ROOT = Path(__file__).resolve().parents[1]
W, D, T = 6000, 4000, 200
AROUND = [[0, 0, W, T], [0, D - T, W, D], [0, T, T, D - T], [W - T, T, W, D - T]]
ROOM = [T, T, W - T, D - T]


def plan(**more):
    """One room of 6 x 4 m with walls of 200 mm, a ceiling at 2.7 m and a window in its right wall."""
    return dict(name='Box', ceiling=2700, outline=[[0, 0], [W, 0], [W, D], [0, D]], walls=copy.deepcopy(AROUND), rooms=[dict(name='Room', rects=[ROOM])],
                windows=[dict(at=[W - T, 1000, W, 3000], sill=900, head=2100)], doors=[dict(at=[1000, 0, 1900, T], hinge='left', swing='down')], sections=[dict(name='A', at=[-500, 2000, 6500, 2000], look='up')]) | more


def read(raw):
    return model.parse(copy.deepcopy(raw), ROOT / 'examples/plain-kitchen.yaml')


def drawn(m):
    with tempfile.TemporaryDirectory() as folder:
        sections.write(m, Path(folder), 'box-sections'); doc = ezdxf.readfile(Path(folder) / 'box-sections.dxf')
        return doc, sorted(p.name for p in Path(folder).iterdir())


def area(doc, layer='A-SECT-FILL'):
    """What is filled on a layer, in sq mm: the outer rings less the holes in them."""
    return sum(Polygon([v[:2] for v in p.vertices]).area * (1 if p.path_type_flags & 1 else -1) for h in doc.modelspace().query(f'HATCH[layer=="{layer}"]') for p in h.paths)


def texts(doc): return {t.dxf.text for t in doc.modelspace().query('TEXT')}


class Sections(unittest.TestCase):
    def test_a_cut_worked_out_by_hand(self):
        doc, files = drawn(read(plan()))
        self.assertEqual(files, ['box-sections.dxf', 'box-sections.pdf', 'box-sections.png'])
        slab, left, right = W * sections.GROUND, T * 2700, T * (2700 - 1200)      # the window takes 1200 out of the right wall
        self.assertAlmostEqual(area(doc), slab + left + right, delta=10)
        self.assertTrue({'Section A–A', '±0.000', '+2.700', 'Room'} <= texts(doc), texts(doc))
        self.assertFalse(doc.modelspace().query('LWPOLYLINE[layer=="A-SECT-GROUND"]'))      # the plan does not say where the ground is
        self.assertEqual({round(d.get_measurement()) for d in doc.modelspace().query('DIMENSION')}, {200, 5600, 6000, 2700})

    def test_a_niche_in_the_cut_wall(self):
        walls = [[0, 0, W, T], [0, D - T, W, D], [0, T, 400, D - T], [W - T, T, W, D - T]]; room = [dict(name='Room', rects=[[400, T, W - T, D - T]])]
        cut = lambda **o: sections.make(m := read(plan(walls=walls, rooms=room, niches=[dict(at=[200, 1500, 400, 2500], face='right', sill=900, head=2100) | o])), m.sections[0]).cuts
        whole = sections.make(m := read(plan(walls=walls, rooms=room)), m.sections[0]).cuts['wall'].area
        self.assertAlmostEqual(whole - cut()['wall'].area, 200 * 1200, delta=10)
        self.assertAlmostEqual(cut(shelves=2)['frame'].area - cut()['frame'].area, 2 * 200 * 25, delta=10)
        beside = dict(sections=[dict(name='A', at=[-500, 1510, 6500, 1510], look='up')])      # near its end a round top comes down
        side = lambda **o: sections.make(m := read(plan(walls=walls, rooms=room, niches=[dict(at=[200, 1500, 400, 2500], face='right', sill=900, head=2100) | o], **beside)), m.sections[0]).cuts['wall'].area
        self.assertGreater(side(arch='round') - side(), 200 * 300)

    def test_which_way_it_looks(self):
        up, down = (sections.make(m, m.sections[0]) for m in (read(plan()), read(plan(sections=[dict(name='A', at=[6500, 2000, -500, 2000], look='down')]))))
        glass = lambda s: s.cuts['glass'].centroid.x
        self.assertAlmostEqual(glass(up), 500 + W - T / 2, delta=1); self.assertAlmostEqual(glass(down), 500 + T / 2, delta=1)
        doors = [[q for q in s.behind.get('A-BEYOND', ()) if abs(q.bounds[3] - 2100) < 1] for s in (up, down)]
        self.assertTrue(doors[0]); self.assertFalse(doors[1])      # the door is in the upper wall
        self.assertAlmostEqual(min(q.bounds[0] for q in doors[0]), 1450, delta=1)      # with its frame of 50

    def test_a_roof_over_it(self):
        m = read(plan(outside=dict(drop=300, roof=dict(type='gable', pitch=45, ridge='down', overhang=500)), sections=[dict(name='A', at=[-900, 2000, 6900, 2000], look='up')]))
        s = sections.make(m, m.sections[0]); thick = m.outside.data['roof']['thick']
        self.assertAlmostEqual(s.cuts['roof'].area, (W + 1000) * thick, delta=(W + 1000) * thick * .002)
        self.assertAlmostEqual(s.bounds[3], 2700 + W / 2 + thick, delta=2)        # 45 degrees: it rises by half its width
        doc, _ = drawn(m)
        self.assertTrue({f'{(2700 + 3000 + thick) / 1000:+.3f}', '-0.300'} <= texts(doc), texts(doc)); self.assertTrue(doc.modelspace().query('LWPOLYLINE[layer=="A-SECT-GROUND"]'))

    def test_two_floors_and_stairs(self):
        floor = {k: v for k, v in plan().items() if k not in ('name', 'sections')}
        low = floor | dict(name='Ground floor', height=3000, stairs=[dict(at=[1000, 1000, 5000, 2000], up='right')]); high = floor | dict(name='First floor', doors=[], rooms=[dict(name='Room above', rects=[ROOM])])
        cut = lambda d: read(dict(name='Two', floors=[copy.deepcopy(low), copy.deepcopy(high)], sections=[dict(name='B', at=[-500, d, 6500, d], look='up')]))
        m = cut(3000); beside = sections.make(m, m.sections[0]).cuts['wall']; m = cut(1500); through = sections.make(m, m.sections[0]).cuts['wall']
        band = lambda g: g.intersection(Polygon([(500, 2700), (500 + W, 2700), (500 + W, 3000), (500, 3000)])).area
        self.assertAlmostEqual(band(beside), W * 300, delta=10)                   # the slab between the floors, whole beside the stairs
        hole = m.stairs[0].hole.bounds; steps = [f.n for f in m.stairs[0].flights]
        self.assertLess(band(through), (W - (hole[2] - hole[0])) * 300 + (hole[2] - hole[0]) * 300 * .6)
        self.assertGreater(sum(len(r.coords) for g in sections.flat(through.simplify(1)) for r in (g.exterior, *g.interiors)), 2 * steps[0])

    def test_the_examples(self):
        for path, at, look in (('projects/reef-house/plan.yaml', [9900, -900, 9900, 13000], 'right'), ('examples/garden-house.yaml', [-900, 3000, 15000, 3000], 'down'), ('examples/roof-windows.yaml', [2000, -900, 2000, 7000], 'right')):
            with self.subTest(path), sheetwords.use('de'):
                raw = model.read_yaml((ROOT / path).read_text(encoding='utf-8')); m = model.parse(raw | dict(sections=[dict(name='A', at=at, look=look)]), ROOT / path)
                sheetwords.MISSED = set(); self.addCleanup(setattr, sheetwords, 'MISSED', None); doc, _ = drawn(m); missed = sheetwords.MISSED
                self.assertEqual(missed - {'Dining area'}, set()); self.assertFalse(doc.audit().errors); self.assertIn('Schnitt A–A', texts(doc))
                parts = [q for kind, q in sections.cut(sections.building(m), sections.View(m.sections[0]))]; self.assertTrue(all(q.is_valid for q in parts))

    def test_mistakes(self):
        for wrong, said in ((dict(at=[0, 0, 900, 900]), 'straight across'), (dict(look='left'), 'up or down'), (dict(name='ABCD'), 'one to three'), (dict(at=[-500, 9000, 6500, 9000]), 'does not go through'), (dict(at=[1000, 2000, 1100, 2000]), 'long or more'), (dict(depth=5), 'unknown setting'), (dict(look=None), 'missing')):
            with self.subTest(said), self.assertRaisesRegex(model.PlanError, said): read(plan(sections=[dict(name='A', at=[-500, 2000, 6500, 2000], look='up') | wrong]))
        with self.assertRaisesRegex(model.PlanError, 'another section called A'): read(plan(sections=plan()['sections'] * 2))
        self.assertTrue(any('ends inside' in w for w in read(plan(sections=[dict(name='A', at=[1000, 2000, 6500, 2000], look='up')])).warnings))
        self.assertTrue(any('along inside a wall' in w for w in read(plan(sections=[dict(name='A', at=[-500, 100, 6500, 100], look='down')])).warnings))

    def test_the_floor_plan_shows_where(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            for name, raw in (('with', plan()), ('without', {k: v for k, v in plan().items() if k != 'sections'})): cad.draw(read(raw), out, name)
            docs = [ezdxf.readfile(out / f'{n}.dxf') for n in ('with', 'without')]
        self.assertEqual([t.dxf.text for t in docs[0].modelspace().query('TEXT[layer=="A-SECTION-MARK"]')], ['A', 'A'])
        self.assertNotIn('A-SECTION-MARK', docs[1].layers)

    def test_the_build(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder); out = project / 'output'
            self.assertIn('box-sections.pdf', output.write(read(plan()), project, out, 'box').files)
            files = output.write(read({k: v for k, v in plan().items() if k != 'sections'}), project, out, 'box').files
            self.assertFalse([n for n in files if 'sections' in n]); self.assertFalse(list(out.glob('*sections*')))

    def test_studio_keeps_them(self):
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            import yaml
            path = Path(folder) / 'plan.yaml'; path.write_text(yaml.safe_dump(plan(), sort_keys=False), encoding='utf-8'); html = Path(folder) / 'edit.html'; editor.write(model.load(path), html)
            browser = launch(runtime); page = browser.new_page(); page.goto(html.as_uri()); page.wait_for_function("typeof all!=='undefined'&&!!all")
            self.assertEqual(yaml.safe_load(page.evaluate('yaml()'))['sections'], plan()['sections'])
            moved, turned = page.evaluate("[movedPlan(all,100,50).sections, mirroredPlan(all,mirrorOf(6000,0)).sections]")
            self.assertEqual((moved[0]['at'], turned[0]['at'], turned[0]['look']), ([-400, 2050, 6600, 2050], [6500, 2000, -500, 2000], 'up'))
            page.evaluate("async()=>{all.sections[0].look='down';await mirrorFloor(1);}")
            self.assertEqual(yaml.safe_load(page.evaluate('yaml()'))['sections'], [dict(name='A', at=[-500, 2000, 6500, 2000], look='up')])
            browser.close()


if __name__ == '__main__': unittest.main()

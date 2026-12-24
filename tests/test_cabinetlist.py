"""The cabinet list: the same cabinets as the 3D model draws, and the same prices in the editor and the client packet."""
import csv
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from shapely.geometry import box
from shapely.ops import unary_union

from drafttour import cabinetlist, editor, joinery, model, models, output, pricing, web

ROOT = Path(__file__).resolve().parents[1]
KITCHENS = [ROOT / f'examples/{n}-kitchen.yaml' for n in ('fitted', 'joined', 'plain', 'framed')] + [ROOT / 'examples/kitchen-details.yaml']


def node(js, data):
    r = subprocess.run(['node', '-e', js], input=json.dumps(data), capture_output=True, text=True, encoding='utf-8', cwd=ROOT)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


def turned(raw, face):
    """The same kitchen looking another way, on a large floor."""
    o = raw['items'][0]; w, l = o['at'][2] - o['at'][0], o['at'][3] - o['at'][1]
    if face in ('left', 'right'): w, l = l, w
    return dict(name='Turned', ceiling=3000, outline=[[0, 0], [9000, 0], [9000, 9000], [0, 9000]], walls=[[0, 0, 9000, 100]], rooms=[dict(name='Room', rects=[[0, 100, 9000, 9000]])], items=[o | dict(face=face, at=[1000, 1000, 1000 + w, 1000 + l])])


class CabinetList(unittest.TestCase):
    def test_every_cabinet_once(self):
        r = joinery.runs(model.load(ROOT / 'examples/framed-kitchen.yaml'))[0]
        self.assertEqual([u.mark for u in r.units], 'P1 T1 P2 B1 B2 W1 W2 B3 W3 B4 B5 B6 B7 P3 W4 W5 W6 W7 P4'.split())
        got = {u.mark: cabinetlist.cabinet(u, r) for u in r.units}; pick = lambda mark, *keys: tuple(got[mark][k] for k in keys)
        self.assertEqual(pick('B4', 'cabinet', 'width', 'height', 'depth', 'doors', 'drawers', 'colour'), ('Base cabinet', 900, 870, 600, 2, 2, '#8c9a86'))
        self.assertEqual(pick('W4', 'made', 'height', 'depth', 'doors'), ('framed glass doors, open niche 250 high', 1000, 350, 2))
        self.assertEqual(pick('T1', 'made', 'doors', 'drawers'), ('black, cupboard above', 3, 2))
        self.assertEqual(pick('B3', 'made', 'width', 'doors'), ('650 along the other wall, closed', 650, 0))
        self.assertEqual({(q.what, q.side): round(q.long) for q in r.lengths}, {('Worktop', 'left'): 1368, ('Worktop', 'main'): 3800, ('Plinth', ''): 5168, ('Board above', ''): 5704})

    def test_marks_go_on(self):
        raw = turned(model.read_yaml(KITCHENS[0].read_text(encoding='utf-8')), 'down'); raw['items'] *= 2; raw['items'][1] = raw['items'][0] | dict(at=[1000, 5000, *[a + b for a, b in zip(raw['items'][0]['at'][2:], (0, 4000))]])
        first, second = joinery.runs(model.parse(raw, KITCHENS[0])); marks = [u.mark for r in (first, second) for u in r.units]
        self.assertEqual(len(marks), len(set(marks))); self.assertEqual(second.units[0].mark, 'T3')

    def test_files(self):
        with tempfile.TemporaryDirectory() as folder:
            home, out = Path(folder), Path(folder) / 'output'; m = model.load(KITCHENS[1])
            files = output.write(m, home, out, 'k').files
            self.assertLessEqual({'k-cabinet-list.pdf', 'k-cabinet-list.csv', 'k-cabinet-list.png', 'k-cabinet-list-2.png'}, set(files))
            with (out / 'k-cabinet-list.csv').open(encoding='utf-8-sig') as f: rows = list(csv.DictReader(f))
            r = joinery.runs(m)[0]
            self.assertEqual([q['no'] for q in rows if q['no']], [u.mark for u in r.units]); self.assertEqual(sum(q['item'] == 'Worktop' for q in rows), 3)
            (out / 'k-cabinet-list-notes.txt').write_text('mine')
            m.items = []; output.write(m, home, out, 'k')      # without a kitchen there is no list
            self.assertEqual([p.name for p in out.glob('k-cabinet-list*')], ['k-cabinet-list-notes.txt'])

    def test_sheets(self):
        lines = [('head', 'Kitchen'), ('side', 'Back wall')] + [('cabinet', dict(mark=f'B{i}')) for i in range(60)] + [('head', 'Bar'), ('side', 'Left side'), ('cabinet', dict(mark='B60'))]
        pages = cabinetlist.split(lines); fit = int((cabinetlist.FIRST - cabinetlist.LAST) / cabinetlist.STEP)
        self.assertTrue(all(len(p) <= fit and p[-1][0] == 'cabinet' for p in pages)); self.assertEqual(pages[1][0], ('side', 'Back wall, continued'))
        self.assertEqual([v['mark'] for p in pages for kind, v in p if kind == 'cabinet'], [f'B{i}' for i in range(61)])

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to draw the cabinets')
    def test_fronts_as_drawn(self):
        """The doors and drawers of the list lie where the 3D model has them."""
        cases = [(name, w, h, made, finish) for finish in (None, dict(bare=True, plinth=140, top=0)) for w in (300, 501, 900) for name, h, made in (
            ('base_unit', 870, {}), ('base_unit', 870, dict(drawers=1)), ('base_unit', 870, dict(drawers=2, fronts=3)), ('drawer_unit', 870, {}), ('drawer_unit', 870, dict(fronts=1)), ('drawer_unit', 870, dict(fronts=5)), ('wall_unit', 720, {}),
            ('wall_unit', 1000, dict(niche=250)), ('wall_unit', 900, {'with': 'hood'}), ('tall_unit', 2220, {}), ('tall_unit', 2300, {}), ('tall_unit', 2700, dict(fronts=1)), ('cupboard', 150, {}), ('cupboard', 700, {}))]
        cases += [(name, w, h, {}, dict(bare=False, plinth=120, top=0)) for w in (450, 600, 800) for name, h in (('sink_unit', 870), ('tall_oven', 2220), ('oven_unit', 870))]
        js = """const {cabinetBoxes}=require('./drafttour/viewer/things.js');console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(([name,w,h,made,look])=>cabinetBoxes({name,w,h,l:600,...made,...(look&&{bare:look.bare,plinth:look.plinth})}).filter(b=>b[0]==='char'&&b[5]===279&&b[6]===298).map(b=>[b[1]+w/2,b[2]+w/2,b[3],b[4]]))))"""
        for case, drawn in zip(cases, node(js, cases), strict=True):
            mine = [q[1:5] for q in joinery.faces(*case) if q[0] in ('door', 'drawer', 'board')]
            with self.subTest(case=case):
                self.assertEqual(len(mine), len(drawn))
                for a, b in zip(sorted(mine), sorted(drawn)):
                    for p, q in zip(a, b): self.assertAlmostEqual(p, q, places=3)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to draw the cabinets')
    def test_worktops_and_corners_as_drawn(self):
        js = """const {cabinetJoinery}=require('./drafttour/viewer/things.js');console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(i=>{const q=cabinetJoinery(i),slab=q.find(p=>p.front==='worktop'),doors=k=>q.filter(p=>p.front===k).flatMap(p=>p.cabinet.boxes).filter(b=>b[0]==='char'&&Math.min(b[2]-b[1],b[6]-b[5])===19).length;return [slab.cabinet.slab.tops,doors('wall')];})))"""
        runs = [joinery.runs(model.load(p))[0] for p in KITCHENS[1:]]
        for r, (tops, walls) in zip(runs, node(js, [web.data(model.load(p))['items'][0] for p in KITCHENS[1:]]), strict=True):
            area = unary_union([box(a, c, b, d) for a, b, c, d in tops]).area; mine = sum(q.long * float(q.size.split()[0]) for q in r.lengths if q.what == 'Worktop')
            self.assertAlmostEqual(area / 1e6, mine / 1e6, places=2); self.assertEqual(sum(len(c.faces) for v in r.views for c in v.corners if c.unit.name == 'corner_wall'), walls)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed for the editor')
    def test_editor_finds_the_same_prices(self):
        with tempfile.TemporaryDirectory() as folder:
            for path in KITCHENS:
                for face in ('down', 'left'):
                    raw = turned(model.read_yaml(path.read_text(encoding='utf-8')), face); m = model.parse(raw, path); plan = Path(folder) / 'plan.yaml'; plan.write_text(json.dumps(raw), encoding='utf-8')
                    page = Path(folder) / 'e.html'; editor.write(model.load(plan), page)
                    with self.subTest(kitchen=path.name, face=face):
                        got = json.loads(subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'cabinetlist'], text=True, encoding='utf-8', timeout=45))
                        self.assertEqual(sorted(got), sorted(map(list, joinery.prices(m.items[0], path.parent))))

    def test_prices(self):
        m = model.load(KITCHENS[3]); f, i = m.floors[0], m.items[0]
        self.assertEqual(pricing.parts({}, f, i), [['type:kitchen', 1]])
        book = dict(cabinets=True, share=True, prices={'unit:filler 50': 20, 'type:kitchen': 9000, 'unit:worktop 600 deep': 150, 'unit:base_unit 1': 5})
        self.assertEqual(pricing.public(book, m.floors)['prices'], {'unit:filler 50': 20, 'unit:worktop 600 deep': 150})
        self.assertIn(['unit:worktop 600 deep', 3.8], pricing.parts(book, f, i)); pricing.validate(book)
        with self.assertRaisesRegex(ValueError, 'cabinets must be true'): pricing.validate(dict(cabinets='yes'))


if __name__ == '__main__':
    unittest.main()

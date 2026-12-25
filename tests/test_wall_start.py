"""Wall cabinets that do not start 1500 above the floor."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import ezdxf
from drafttour import cabinets, cad, elevations, joinery, model, models, web

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'examples/wall-cabinets.yaml'


class WallStart(unittest.TestCase):
    def raw(self, **more):
        raw = model.read_yaml(PLAN.read_text(encoding='utf-8'))
        raw['items'][0] = {k: v for k, v in (raw['items'][0] | more).items() if v is not None}
        return raw

    def load(self, **more): return model.parse(self.raw(**more), PLAN)

    def test_read(self):
        o = self.load().items[0].opts
        self.assertEqual([u[2]['start'] for u in o['above'] if u[0]], [1400, 1650]); self.assertEqual([u[2]['start'] for u in o['left']['above']], [1400, 1400])
        self.assertNotIn('start', json.dumps(self.load(wall_start=None, above=None).items[0].opts))

    def test_mistakes(self):
        wall = lambda **o: dict(unit='wall_unit', width=600, **o)
        for more, words in [(dict(wall_start=900), 'wall_start must be from 1000 to 2400'), (dict(above=[wall(start=2500)]), 'start must be from 1000'),
                            (dict(model=[dict(unit='base_unit', start=1400), 'sink_unit']), 'base_unit cannot have start'), (dict(model=[wall(start=1400), 'sink_unit']), 'start is for a unit in above'),
                            (dict(above=[wall(height=300, start=2300), 800]), 'need 300 of height in common'), (dict(above=[500, wall(start=2100)]), 'higher than the ceiling')]:
            with self.subTest(words=words), self.assertRaisesRegex(model.PlanError, words): self.load(**more)

    def test_corner(self):
        wall = lambda h, **o: [dict(unit='wall_unit', width=600, height=h, **o)]
        for a, b, want in [(wall(820), wall(820), (1400, 820)), (wall(720, start=1500), wall(820), (1500, 720)), (wall(600), wall(900, start=1300), (1400, 600))]:
            m = self.load(above=a, left=dict(self.raw()['items'][0]['left'], above=[600, *b]))
            q = next(u for u in joinery.runs(m)[0].units if u.name == 'corner_wall'); self.assertEqual((q.y, q.h), want)
            drawn = self.boxes(m); self.assertEqual((min(c for c, _ in drawn), max(d for _, d in drawn)), (want[0], sum(want)))

    def boxes(self, m):
        """[lowest, highest] of the closed parts of the wall cabinet in the corner, as the tour draws it."""
        code = 'const {cabinetJoinery}=require(process.argv[1]);const i=JSON.parse(process.argv[2]);console.log(JSON.stringify(cabinetJoinery(i).filter(q=>q.front==="wall").flatMap(q=>q.cabinet.boxes).filter(b=>b[0]==="char"&&b[4]-b[3]>200).map(b=>[Math.floor(b[3]),Math.ceil(b[4])])))'
        i = dict(web.data(m, m.floors)['items'][0], under_lights=False)
        return json.loads(subprocess.check_output(['node', '-e', code, ROOT / 'drafttour/viewer/things.js', json.dumps(i, default=str)], text=True, encoding='utf-8'))

    def test_drawn_and_listed_alike(self):
        m = self.load()
        code = 'const {placed}=require(process.argv[1]);const i=JSON.parse(process.argv[2]),L=JSON.parse(require("fs").readFileSync(0));console.log(JSON.stringify(placed(i,L).filter(p=>p.front==="wall"&&p.cabinet?.name).map(p=>[Math.round(p.y*1000),p.cabinet.h])))'
        i = web.data(m, m.floors)['items'][0]
        drawn = json.loads(subprocess.check_output(['node', '-e', code, ROOT / 'drafttour/viewer/things.js', json.dumps(i, default=str)], input=json.dumps(models.used([m])), text=True, encoding='utf-8'))
        listed = [[u.y, u.h] for u in joinery.runs(m)[0].units if u.name == 'wall_unit']
        self.assertEqual(sorted(drawn), sorted(listed)); self.assertIn([1650, 570], drawn)

    def test_drawings(self):
        with tempfile.TemporaryDirectory() as folder:
            m, out = self.load(), Path(folder); elevations.write(m, out, 'k', joinery.runs(m))
            sizes = {round(d.get_measurement()) for d in ezdxf.readfile(out / 'k.dxf').modelspace().query('DIMENSION')}
            self.assertTrue({820, 570} <= sizes, sizes)
        m = self.load(left=None, at=[150, 150, 3050, 750], wall_start=1400)
        for u in m.items[0].opts['above']:
            if u[0]: self.assertIn(f'start: {u[2]["start"]}', cabinets.written(cabinets.label(u).lower())[1])
        self.assertIn('S1400', cabinets.note(self.load().items[0].opts)); self.assertIn('start: 1650', cabinets.noted(cabinets.note(self.load().items[0].opts), {*cad.LIBRARY, *cabinets.BOARDS}))

    def test_usual_height_draws_the_same(self):
        a, b = self.load(wall_start=1500), self.load(wall_start=None)
        tops = lambda m: [[u.name, u.x, u.y, u.w, u.h] for u in joinery.runs(m)[0].units]
        self.assertEqual(tops(a), tops(b))


if __name__ == '__main__':
    unittest.main()

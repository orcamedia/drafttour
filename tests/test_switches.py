import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import ezdxf
from drafttour import cad, editor, model, switches, web

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'examples/switches.yaml'


class Switches(unittest.TestCase):
    def raw(self, **more):
        return dict(model.read_yaml(PLAN.read_text(encoding='utf-8')), **more)

    def test_routes(self):
        m = model.load(PLAN)
        self.assertEqual(m.warnings, [])
        legs = dict(switches.routes(m))
        self.assertEqual(list(legs), ['a', 'b', 'c'])
        # on from light to light, and the second switch to the light nearest to it
        self.assertEqual(legs['a'], [((1700, 4350), (1400, 3100)), ((1400, 3100), (1400, 1300)), ((1400, 1300), (3600, 1300)), ((3600, 1300), (3600, 3100)), ((4950, 3000), (3600, 3100))])
        self.assertEqual(legs['b'][0], ((1700, 4350), (205, 2930)))

    def test_mistakes(self):
        switch, light = dict(type='switch', at=[1700, 4350]), dict(type='downlight', at=[1400, 1300])
        for more, words in [(dict(services=[dict(switch, lights='a')]), 'service 1: lights must be a list'), (dict(services=[dict(switch, lights=[1])]), 'must be a list'),
                            (dict(services=[dict(switch, lights=[])]), 'must be a list'), (dict(services=[dict(switch, lights=['a', 'b'])]), 'count must be 2'),
                            (dict(services=[dict(switch, count='x', lights=['a', 'b'])]), 'count must be'),
                            (dict(services=[dict(switch, count=2, lights=['a', 'a'])]), 'same name twice'), (dict(services=[dict(type='outlet', at=[1700, 4350], lights=['a'])]), 'lights is for a switch'),
                            (dict(fittings=[dict(light, switch='long name')]), 'fitting 1'), (dict(fittings=[dict(type='aircon', at=[1400, 1300], switch='a')]), 'switch is for a light'),
                            (dict(items=[dict(type='sofa', at=[1900, 2900, 4100, 3800], switch='a')]), 'switch is for a wall_light')]:
            with self.subTest(words=words), self.assertRaisesRegex(model.PlanError, words): model.parse(self.raw(**more), PLAN)

    def test_warnings(self):
        raw = self.raw(); raw['fittings'][0].pop('switch'); raw['services'][2]['lights'] = ['d']
        said = '\n'.join(model.parse(raw, PLAN).warnings)
        for words in ('switch d works no light', 'the lights c have no switch', '1 light has no switch'): self.assertIn(words, said)
        # a switch upstairs may work the light of the stairs below
        one = {k: v for k, v in self.raw().items() if k not in ('name', 'ceiling')}
        up = dict(one, name='Up', rooms=[dict(r, name=r['name'] + ' up') for r in one['rooms']], fittings=[dict(type='downlight', at=[1400, 1300], switch='z')], items=[], services=[dict(type='switch', at=[1700, 4350], count=2, lights=['c', 'z'])])
        said = [w for w in model.parse(dict(name='Two', ceiling=2700, floors=[dict(one, name='Ground', height=3000), up]), PLAN).warnings if 'switch' in w]
        self.assertEqual(said, [])

    def test_the_tour_stays_as_it_was(self):
        raw = self.raw()
        for o in raw['fittings'] + raw['items']: o.pop('switch')
        for o in raw['services']: o.pop('lights')
        a, b = (web.data(m, m.floors) for m in (model.load(PLAN), model.parse(raw, PLAN)))
        self.assertEqual(json.dumps(a, default=str), json.dumps(b, default=str))

    def test_drawing(self):
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(model.load(PLAN), Path(folder), 'switches')
            doc = ezdxf.readfile(Path(folder) / 'switches.dxf')
            self.assertTrue(doc.layers.get('E-SWITCH').is_off())
            on = [e for e in doc.modelspace() if e.dxf.layer == 'E-SWITCH']
            self.assertEqual(sorted(e.dxf.text for e in on if e.dxftype() == 'TEXT'), ['a'] * 5 + ['a b', 'b', 'b', 'c', 'c'])
            self.assertEqual(sum(e.dxftype() == 'LINE' for e in on), 8 * 8)

    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_editor(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            m = model.load(PLAN); editor.write(m, page)
            data = json.loads(subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'switches'], text=True, encoding='utf-8', timeout=45))
            self.assertEqual(data['routes'], json.loads(json.dumps(switches.routes(m))))
            self.assertIn('Switch a   4 × Downlight   from 2 places', data['sheet']); self.assertIn('Switch b   2 × Wall light', data['sheet'])
            made = model.parse(model.read_yaml(data['saved']), PLAN)
            self.assertEqual([o.get('lights') for o in made.services], [['a', 'b'], ['a'], None, ['d']])
            self.assertEqual([q['name'] for q in made.lamps], [None, 'd', 'a', 'a', 'c', 'd', 'b'])


if __name__ == '__main__':
    unittest.main()

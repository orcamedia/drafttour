"""Wardrobes that show what is in them: rails, shelves and drawers in the plan, the 3D model, the elevations and the cabinet list."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from drafttour import bake, cabinetlist, cabinets, joinery, model, web

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'examples/dressing-room.yaml'


def node(js, data=None):
    r = subprocess.run(['node', '-e', js], input=json.dumps(data), capture_output=True, text=True, encoding='utf-8', cwd=ROOT)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


class Inside(unittest.TestCase):
    def test_settings(self):
        size = (600, 2220, 600)
        self.assertEqual(cabinets.unit(dict(unit='tall_unit', width=900, height=2400, doors=2, **{'with': 'shelves'}), size), ['tall_unit', 900, {'with': 'shelves', 'fronts': 2, 'height': 2400}])
        for bad in ('shoes', 'glass_doors'):
            with self.assertRaisesRegex(cabinets.CabinetError, 'with must be hanging'): cabinets.unit({'unit': 'tall_unit', 'with': bad}, size)

    def test_room_for_clothes(self):
        for h in range(1800, 3601, 100):
            for kick in (60, 100, 200):
                for kind in cabinets.INSIDE:
                    q = cabinets.inside(kind, h, kick); levels = sorted(q['shelves'])
                    with self.subTest(h=h, kick=kick, kind=kind):
                        self.assertTrue(all(kick + 18 < y < h - 36 for y in levels + q['rails'])); self.assertTrue(all(b - a > 250 for a, b in zip(levels, levels[1:])))
                        self.assertEqual((len(q['rails']), len(q['drawers'])), dict(hanging=(1, 0), double_hanging=(2, 0), shelves=(0, 0), hanging_drawers=(1, 3))[kind])

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to draw the cabinets')
    def test_drawn_as_listed(self):
        """The heights are the same in both languages, and every piece stays inside the cabinet, also behind doors."""
        cases = [(kind, h, kick) for kind in cabinets.INSIDE for h in (1800, 2220, 2400, 2750, 3600) for kick in (60, 100, 200)]
        for case, got in zip(cases, node("const {insideOf}=require('./drafttour/viewer/things.js');console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(q=>insideOf(...q))))", cases), strict=True):
            mine = cabinets.inside(*case)
            for k in mine: self.assertEqual(json.loads(json.dumps(mine[k])), got[k], (case, k))
        bad = node("""const {cabinetBoxes}=require('./drafttour/viewer/things.js'),bad=[];
          for(const kind of ['hanging','double_hanging','shelves','hanging_drawers'])for(const w of [150,450,900,1200])for(const h of [1800,2400,3600])for(const fronts of [0,1,2])for(const look of [{},{bare:true,plinth:180,lights:true}])if(fronts*100<=w)
            for(const [mat,a,b,c,d,e,f] of cabinetBoxes({name:'tall_unit',w,h,l:600,with:kind,fronts,...look}))if(!(a<b&&c<d&&e<f&&a>=-w/2-.01&&b<=w/2+.01&&c>=0&&d<=h+.01&&e>=-300.01&&f<=321)||fronts&&mat!=='black'&&mat!=='pane'&&f>279)bad.push([kind,w,h,fronts,mat,a,b,c,d,e,f]);
          console.log(JSON.stringify(bad.slice(0,4)))""")
        self.assertEqual(bad, [])

    def test_list_and_elevation(self):
        r, = joinery.runs(model.load(PLAN)); rows = [cabinetlist.cabinet(u, r) for u in r.units]
        self.assertEqual([(q['made'], q['doors'], q['drawers']) for q in rows], [('hanging rail', 0, 0), ('two hanging rails', 0, 0), ('shelves', 0, 0), ('hanging rail over drawers', 0, 3), ('two hanging rails', 2, 0)])
        self.assertNotEqual(joinery.key('tall_unit', 1000, {'with': 'shelves'}), joinery.key('tall_unit', 1000, {'with': 'shelves', 'fronts': 2}))      # glass doors have a price

    def test_name_of_its_block(self):
        for kind in cabinets.INSIDE:
            name, text = cabinets.written(cabinets.label(['tall_unit', 900, {'with': kind, 'fronts': 2, 'height': 2400}]).lower())
            self.assertEqual(model.yaml.safe_load(text), {'unit': 'tall_unit', 'width': 900, 'height': 2400, 'doors': 2, 'with': kind})
        self.assertEqual(len(set(cabinets.MARKS.values())), len(cabinets.MARKS))

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to draw the cabinets')
    def test_light_under_the_top_shelf(self):
        m = model.load(PLAN)
        y = node("const T=require('./drafttour/vendor/three.min.js'),{cabinetLights}=require('./drafttour/viewer/things.js');console.log(JSON.stringify(cabinetLights(T,JSON.parse(require('fs').readFileSync(0)),{}).map(l=>l.p[1])))", web.data(m, m.floors)['items'])
        self.assertEqual(len(y), 5)
        for v in y: self.assertAlmostEqual(v, cabinets.inside('hanging', 2400)['shelves'][0] / 1000 - .011, places=3)

    def test_other_cabinets_keep_their_light(self):
        text = (ROOT / 'drafttour/viewer/things.js').read_text(encoding='utf-8')
        text = re.search(r'/\*cabinets\*/.*?/\*endCabinets\*/', text, re.S)[0]      # the part that the light depends on
        plain = re.sub(r'/\*inside\*/.*?/\*endInside\*/', '', text, flags=re.S)
        for word in ('INSIDE', 'cloth', 'insideOf(', 'sloped'): self.assertNotIn(word, plain)


if __name__ == '__main__':
    unittest.main()

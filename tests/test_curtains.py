"""Curtains: what a plan may say, where they hang, and that the tour, the drawing and the pictures have them."""
import copy
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import ezdxf
import yaml

from drafttour import cad, curtains, dxf, model, web
from drafttour.bake import NODE, program

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'examples/curtains.yaml'
RAW = yaml.safe_load(PLAN.read_text(encoding='utf-8'))


def plan(change=lambda raw: None):
    raw = copy.deepcopy(RAW); change(raw)
    return model.parse(raw, PLAN)


def first(value, **window):
    def change(raw): raw['windows'][0].pop('curtains'); raw['windows'][0].update(window); raw['windows'][0]['curtains'] = value
    return change


class Curtains(unittest.TestCase):
    def test_where_they_hang(self):
        q = [c for c, _ in plan().curtains]
        self.assertEqual([c['kind'] for c in q], ['both', 'blind', 'drapes', 'sheer'])
        self.assertEqual([c['k'] for c in q], [1, 1, -1, 1])                        # each on the side with the room
        self.assertEqual((q[0]['u0'], q[0]['u1'], q[0]['top'], q[0]['low']), (-150, 2350, 2700, 15))      # on the ceiling, past the window, to the floor
        self.assertEqual((q[1]['u0'], q[1]['top'], q[1]['low']), (-50, 2380, 2300 - .4 * 1400))
        self.assertEqual([c['drawn'] for c in q], [0, .4, .3, 1])

    def test_beside_a_wall_the_rail_is_shorter(self):
        q = plan(first('drapes', at=[200, 0, 2400, 150])).curtains[0][0]
        self.assertTrue(-50 <= q['u0'] <= -40)                                      # the wall stands 50 from the window
        self.assertEqual(q['u1'], 2350)

    def test_high_ceiling_and_sill(self):
        q = plan(lambda raw: (raw.update(ceiling=3600), first(dict(kind='drapes', to='sill'), sill=900)(raw))).curtains[0][0]
        self.assertEqual((q['top'], q['low']), (2600, 750))

    def test_wall_at_an_angle(self):
        def change(raw):
            raw['windows'] = [dict(line=[2000, 3000, 3000, 4000], thickness=150, sill=900, head=2200, curtains=dict(kind='drapes', side='up'))]
            raw['walls'].append(dict(path=[[1500, 2500], [3500, 4500]], thickness=150)); raw['items'] = []
        q, pose = plan(change).curtains[0]
        x, d = curtains.lines(q, pose)[0][0]
        self.assertGreater(x - d, -1000)                                            # up and to the right of the wall
        self.assertAlmostEqual(pose.angle % 180, 45)

    def test_what_is_wrong_is_said(self):
        def door(**o):
            def change(raw): raw['doors'][0] = dict(at=[0, 1500, 150, 3900], swing='right', hinge='top', curtains='sheer', **o)
            return change
        inside = lambda raw: raw['windows'].append(dict(at=[3000, 2000, 3150, 3000], curtains='drapes'))
        for change, words in ((first('velvet'), 'kind of curtains'), (first(dict(kind='drapes', drawn=2)), 'from 0, open'), (first(dict(kind='drapes', drawn=True)), 'from 0, open'), (first(dict(kind='blind', to='sill')), 'blind has no to'),
                              (first(dict(kind='drapes', color='red')), 'color of curtains'), (first(dict(kind='drapes', lining=1)), 'do not know lining'), (first(3), 'must be one of'), (first(dict(kind=['drapes'])), 'kind of curtains'),
                              (first(dict(kind='drapes', side='up')), 'no room up'), (first(dict(kind='drapes', side='left')), 'along the wall'), (inside, 'both sides'), (door(), 'glass door'), (door(glass=True), 'opens into its curtains')):
            with self.subTest(words=words), self.assertRaisesRegex(model.PlanError, words): plan(change)
        plan(lambda raw: raw['doors'].__setitem__(0, dict(at=[0, 1500, 150, 3900], swing='left', hinge='top', glass=True, curtains='sheer')))      # opens away from them

    def test_a_balcony_is_not_the_side(self):
        def change(raw):
            raw['outline'] = [[0, 0], [7000, 0], [7000, 7000], [0, 7000]]
            raw['rooms'].append(dict(name='Balcony', rects=[[0, 5000, 7000, 7000]], balcony=True))
            raw['doors'].append(dict(at=[1500, 4850, 3500, 5000], swing='down', hinge='left', slide='panel', curtains='both'))
        self.assertEqual([c['k'] for c, _ in plan(change).curtains][-1], -1)

    def test_drawings(self):
        m = plan()
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(m, Path(folder), 'c')
            path = next(Path(folder).glob('*.dxf')); sheet = ezdxf.readfile(path)
            found = sheet.modelspace().query('LWPOLYLINE[layer=="A-CURTAIN"]')
            self.assertEqual(len(found), 4 + 1 + 2 + 2)
            got = dxf.read(path)                                                    # and they are no walls or windows when it is read again
            self.assertEqual((len(got.walls), len(got.windows)), (4, 3))

    def test_the_tour_hangs_them_where_the_drawing_does(self):
        data = web.data(m := plan(), m.floors)
        js = '''const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const p=JSON.parse(s),r=build(T,p);
          console.log(JSON.stringify([r.MATS.sheer.clear,r.parts.filter(q=>/^(drape|sheer)/.test(q.mat)&&q.geo.attributes.position.count>99).map(q=>{q.geo.computeBoundingBox();const b=q.geo.boundingBox,n=q.geo.attributes.normal;let ok=0;const P=q.geo.attributes.position;
          for(let i=0;i<P.count;i+=3){const v=k=>new T.Vector3().fromBufferAttribute(P,i+k),a=v(0);ok+=v(1).sub(a).cross(v(2).sub(a)).dot(new T.Vector3().fromBufferAttribute(n,i))>0;}
          return [q.mat,q.free||0,ok===P.count/3,...b.min.toArray(),...b.max.toArray()];})]))})'''
        done = subprocess.run([program('node', 'NODE', *NODE), '-e', js], cwd=ROOT, input=json.dumps(data), capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-800:])
        clear, cloth = json.loads(done.stdout)
        self.assertLess(clear, 1)
        lines = [(k, l) for k, (q, pose) in enumerate(plan().curtains) if q['kind'] != 'blind' for l in curtains.lines(q, pose)]
        self.assertEqual(len(cloth), len(lines))
        for (mat, free, turned, x0, y0, z0, x1, y1, z1), (k, l) in zip(cloth, lines):
            with self.subTest(mat=mat, k=k):
                self.assertTrue(turned)                                              # every face looks the way its light is measured
                self.assertEqual(free, int(mat == 'sheer'))                          # thin cloth lets the light in
                for a, b in ((x0, min(p[0] for p in l)), (x1, max(p[0] for p in l)), (z0, min(p[1] for p in l)), (z1, max(p[1] for p in l))): self.assertAlmostEqual(a * 1000, b, delta=2)
                self.assertAlmostEqual(y0, .015, delta=.001)

    def test_other_plans_keep_their_light(self):
        text = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8')
        self.assertNotIn('curtain', re.sub(r'/\*curtains\*/.*?/\*endCurtains\*/', '', text, flags=re.S))
        def bare(raw):
            for o in raw['windows'] + raw['doors']: o.pop('curtains', None)
        self.assertNotIn('curtains', web.data(m := plan(bare), m.floors))


if __name__ == '__main__':
    unittest.main()

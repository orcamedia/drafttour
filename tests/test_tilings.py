"""Tiles in two colours and ribbed glass: their pictures, the plan, and that the tour, the pictures, the 3D file and Studio know them."""
import base64
import csv
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from drafttour import bake, glb, model, photofinish, render, salesplan, schedule, tilings, web

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import tilings as drawn  # noqa: E402

FLOOR = dict(kind='checkerboard', color='#ece7dc', second='#2B2A28', scale=.6, rotation=45)
NAME = 'checkerboard #ece7dc #2b2a28'
light = lambda v: np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4)


def plan(floor=None, **more):
    room = dict(name='Room', rects=[[200, 200, 5200, 4200]]) | (dict(floor=floor) if floor else {})
    return model.parse(dict(name='Made up', outline=[[0, 0], [5400, 0], [5400, 4400], [0, 4400]], walls=[[0, 0, 5400, 200], [0, 4200, 5400, 4400], [0, 0, 200, 4400], [5200, 0, 5400, 4400]],
                            rooms=[room], **more), ROOT / 'plan.yaml')


def shown(picture):
    """The picture of a finish in its colour, as light."""
    image = np.asarray(Image.open(io.BytesIO(base64.b64decode(picture['map'].split(',', 1)[1]))).convert('RGB'), float) / 255
    return light(image) * picture['gain'] * np.array(tilings.rgb(picture['color']))


class Tilings(unittest.TestCase):
    def test_the_file_is_what_the_tool_makes(self):
        for kind, (name, first, second, size, rough, shapes) in drawn.KINDS.items():
            with self.subTest(kind): self.assertEqual([drawn.share(shapes), len(shapes)], [tilings.KINDS[kind]['share'], len(tilings.KINDS[kind]['shapes'])])

    def test_pictures(self):
        for kind, q in tilings.KINDS.items():
            with self.subTest(kind):
                self.assertAlmostEqual(sum(q['share']), 1, 3)
                made = tilings.picture(tilings.laid(dict(kind=kind, color='#e8e0d0', second='#a03020'))['kind']); lit = shown(made)
                for got, want in zip(lit.mean((0, 1)), tilings.rgb(made['color'])): self.assertAlmostEqual(got, want, delta=.012)      # its average is its colour
                for colour in ('#e8e0d0', '#a03020'):      # and both colours are in it as the plan gives them
                    near = np.abs(lit - np.array(tilings.rgb(colour))).max(2) < .02
                    self.assertGreater(near.mean(), .2, colour)
                for a in (0, 1):                           # it goes on without a seam
                    line = np.moveaxis(lit, a, 0); self.assertLess(np.abs(line[0] - line[-1]).mean(), .05)

    def test_how_shiny_stays(self):
        self.assertEqual(tilings.laid(FLOOR | dict(roughness=.2, metalness=.1)), tilings.laid(FLOOR) | dict(roughness=.2, metalness=.1))

    def test_in_a_plan(self):
        m = plan(FLOOR, finishes=dict(wall=dict(kind='star_tiles', color='#ebe4d6', scale=.2, rotation=0)),
                 wall_finishes=[dict(room='Room', kind='scallop_tiles', second='#224466', line=[200, 200, 5200, 200], **{'from': 900, 'to': 1500})])
        data = web.data(m, m.floors); wall = data['wallFinishes'][0]
        self.assertEqual(data['rooms'][0]['finish'], dict(tilings.laid(FLOOR), scale=.6, rotation=45)); self.assertEqual(data['rooms'][0]['finish']['kind'], NAME)
        self.assertEqual(data['finishes']['wall']['kind'], 'star_tiles #ebe4d6 #2f4f6d')
        self.assertEqual((wall['finish']['kind'], wall['color'], wall['finish']['scale'], wall['deep']), ('scallop_tiles #e9e2d3 #224466', wall['finish']['color'], .24, 10))
        self.assertEqual(set(photofinish.pictures(photofinish.used([data]))), {NAME, 'star_tiles #ebe4d6 #2f4f6d', 'scallop_tiles #e9e2d3 #224466'})
        self.assertEqual([k for _, k, _ in salesplan.floors_of(m.floors[0])], ['tile'])
        self.assertEqual(plan(dict(kind='petal_tiles', color='#ffffff')).rooms[0].finish['scale'], .2)      # its own repeat when the plan gives none
        with tempfile.TemporaryDirectory() as d:
            web.write(m, Path(d) / 'tour.html'); self.assertIn(f'"{NAME}": {{"name": "Checkerboard"', (Path(d) / 'tour.html').read_text(encoding='utf-8'))
            schedule.walls(m, Path(d), 'x'); rows = list(csv.reader((Path(d) / 'x.csv').read_text(encoding='utf-8-sig').splitlines()))
            self.assertEqual(rows[1][3:5], ['Scallop tiles', '#e9e2d3 / #224466'])
        self.assertEqual(schedule.rows(m)[0]['finish'], 'Checkerboard')

    def test_mistakes(self):
        for floor, says in ((dict(FLOOR, second='black'), 'second needs a colour'), (dict(kind='marble', color='#eeeae3', second='#000000'), 'only tiles in two colours'), (dict(FLOOR, kind='chess'), 'unknown texture. Use .*checkerboard')):
            with self.subTest(floor), self.assertRaisesRegex(model.PlanError, says): plan(floor)
        for more, says in ((dict(kind='petal_tiles', second='black'), 'second needs to be written'), (dict(kind='paint', second='#000000'), 'only tiles in two colours')):
            with self.subTest(more), self.assertRaisesRegex(model.PlanError, says): plan(wall_finishes=[dict(room='Room', **more)])

    def test_pictures_of_rooms_and_3d_file(self):
        m = plan(FLOOR)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'scene.json').write_text(json.dumps(dict(floors=[web.data(m, m.floors)], models={}, outside=None)), encoding='utf-8')
            subprocess.run([bake.program('node', 'NODE', *bake.NODE), ROOT / 'drafttour/render/export.js'], cwd=d, check=True, capture_output=True); _, _, materials, said = render.surfaces(Path(d), m)
            floor = next(o for o in materials if o['kind'] == NAME)
            self.assertTrue(floor['own']); self.assertEqual((floor['rough'], floor['scale']), (.22, .6))
            doc, _ = glb.read(glb.write(m, Path(d) / 'x.glb').read_bytes())
            one = next(q for q in doc['materials'] if q['name'] == 'floor of Room'); self.assertIn('baseColorTexture', one['pbrMetallicRoughness'])

    def test_studio_agrees(self):
        kinds = [dict(kind=k, color=a, second=b) for k in tilings.KINDS for a, b in (('#ECE7DC', '#2b2a28'), ('#000000', '#ff0000'), ('#336699', '#ffffff'))]
        code = (ROOT / 'drafttour/editor/tilings.js').read_text(encoding='utf-8').split('// The same for a surface of this plan')[0]
        code += 'const K=' + json.dumps(tilings.KINDS) + ';console.log(JSON.stringify(' + json.dumps(kinds) + '.map(s=>{const q=laidTiling(K,s),t=tilingShapes(K,q.kind);return [q,t.color,t.gain];}).concat([[laidTiling(K,{kind:"paint"})]])))'
        got = json.loads(subprocess.run([bake.program('node', 'NODE', *bake.NODE), '-'], input=code, capture_output=True, text=True, encoding='utf-8', check=True).stdout)
        for s, (q, color, gain) in zip(kinds, got):
            with self.subTest(s): self.assertEqual(q, tilings.laid(s)); made = tilings.picture(q['kind']); self.assertEqual((color, gain), (made['color'], made['gain']))
        self.assertEqual(got[-1], [dict(kind='paint')])


class RibbedGlass(unittest.TestCase):
    def test_ribs(self):
        more = dict(windows=[dict(at=[1000, 0, 3000, 200], columns=2, glass='ribbed')], doors=[dict(at=[0, 1000, 200, 1900], hinge='top', swing='right', glass='ribbed')])
        m = plan(**more); data = web.data(m, m.floors)
        self.assertEqual((data['windows'][0]['design']['glass'], data['doors'][0]['look']), ('ribbed', 'ribbed'))
        with tempfile.TemporaryDirectory() as d:
            code = """const T=require(%s),build=require(%s),r=build(T,%s),p=r.parts.filter(q=>q.mat==='ribbed');
              const size=q=>{q.geo.computeBoundingBox();const b=q.geo.boundingBox;return [b.max.x-b.min.x,b.max.y-b.min.y,b.max.z-b.min.z];};
              console.log(JSON.stringify({n:p.length,free:p.every(q=>q.free),sizes:p.map(size),bad:p.some(q=>[...q.geo.attributes.position.array,...q.geo.attributes.normal.array].some(v=>!Number.isFinite(v)))}))""" % tuple(json.dumps(v) for v in (
                (ROOT / 'drafttour/vendor/three.min.js').as_posix(), (ROOT / 'drafttour/viewer/scene.js').as_posix(), data))
            got = json.loads(subprocess.run([bake.program('node', 'NODE', *bake.NODE), '-'], input=code, capture_output=True, text=True, encoding='utf-8', check=True, cwd=d).stdout)
        self.assertEqual((got['n'], got['free'], got['bad']), (3, True, False))
        for wide, high, deep in got['sizes']: self.assertLess(min(wide, deep), .016); self.assertGreater(max(wide, deep), .7); self.assertGreater(high, .8)

    def test_other_plans_keep_their_light(self):
        text = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8')
        self.assertEqual(text.count('/*rib*/'), text.count('/*endRib*/'))
        self.assertNotRegex(re.sub(r'/\*rib\*/.*?/\*endRib\*/\n?', '', text, flags=re.S), r'ribbed|buildScene\.ribs')


if __name__ == '__main__':
    unittest.main()

"""The finished model as one GLB file: the surfaces of the tour, every piece of furniture an object of its own, pictures that 3D programs read."""
import base64
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image
import yaml

from drafttour import bake, glb, model, models, web
from drafttour.bake import NODE, program

ROOT = Path(__file__).resolve().parents[1]
KINDS = {5126: '<f4', 5123: '<u2', 5125: '<u4'}
WIDE = dict(SCALAR=1, VEC2=2, VEC3=3)
ROOM = dict(name='Room to export', ceiling=2700, outline=[[0, 0], [6000, 0], [6000, 4000], [0, 4000]],
            walls=[[0, 0, 6000, 150], [0, 3850, 6000, 4000], [0, 0, 150, 4000], [5850, 0, 6000, 4000]],
            windows=[dict(at=[900, 0, 3100, 150], sill=900, head=2300)], doors=[dict(at=[4600, 3850, 5500, 4000], swing='up', hinge='right')],
            rooms=[dict(name='Living room', rects=[[150, 150, 5850, 3850]])],
            items=[dict(type='plant', at=[400, 400, 880, 880]), dict(type='desk', at=[2000, 200, 3400, 900], face='down'), dict(type='plant', at=[5300, 3300, 5780, 3780])])


def values(doc, body, i):
    """The numbers of one accessor, a row for each corner."""
    a = doc['accessors'][i]; v = doc['bufferViews'][a['bufferView']]; kind = np.dtype(KINDS[a['componentType']]); wide = WIDE[a['type']]
    assert v['byteOffset'] % 4 == 0 and v['byteOffset'] + v['byteLength'] <= len(body) and a['count'] * wide * kind.itemsize == v['byteLength'], (a, v)
    return np.frombuffer(body, kind, a['count'] * wide, v['byteOffset']).reshape(-1, wide)


def children(doc, name):
    return [doc['nodes'][c] for n in doc['nodes'] if n['name'] == name for c in n.get('children', [])]


class Glb(unittest.TestCase):
    def sound(self, raw):
        """The file is what glTF 2.0 asks for, as far as a program that opens it relies on it. Returns (the description, the binary part)."""
        doc, body = glb.read(raw)
        self.assertEqual((raw[:4], doc['asset']['version'], doc['buffers'], len(body) % 4), (b'glTF', '2.0', [dict(byteLength=len(body))], 0))
        self.assertEqual(struct.unpack_from('<II', raw, 20 + struct.unpack_from('<I', raw, 12)[0]), (len(body), 0x004E4942))
        for key, value in doc.items():
            self.assertTrue(value or not isinstance(value, list), key)                       # a list with nothing in it is not allowed
        for mesh in doc['meshes']:
            for p in mesh['primitives']:
                at = p['attributes']; P, N, a = values(doc, body, at['POSITION']), values(doc, body, at['NORMAL']), doc['accessors'][at['POSITION']]
                self.assertTrue(np.isfinite(P).all() and np.allclose(P.min(0), a['min'], atol=1e-5) and np.allclose(P.max(0), a['max'], atol=1e-5), mesh['name'])
                self.assertTrue(len(N) == len(P) and np.allclose(np.linalg.norm(N, axis=1), 1, atol=2e-3), mesh['name'])
                if 'TEXCOORD_0' in at: self.assertEqual(len(values(doc, body, at['TEXCOORD_0'])), len(P))
                if 'indices' in p:
                    corners = values(doc, body, p['indices']); self.assertTrue(len(corners) % 3 == 0 and corners.max() < len(P), mesh['name'])
                self.assertLess(p['material'], len(doc['materials']))
        seen = []
        def walk(i):
            seen.append(i)
            for c in doc['nodes'][i].get('children', []): walk(c)
        walk(doc['scenes'][doc['scene']]['nodes'][0])
        self.assertEqual(sorted(seen), list(range(len(doc['nodes']))))                       # every object once, under the building
        for m in doc['materials']:
            for t in (m['pbrMetallicRoughness'].get('baseColorTexture'), m['pbrMetallicRoughness'].get('metallicRoughnessTexture'), m.get('normalTexture')):
                if t: self.assertLess(doc['textures'][t['index']]['source'], len(doc['images']))
        for i in doc.get('images', []):
            v = doc['bufferViews'][i['bufferView']]; head = body[v['byteOffset']:v['byteOffset'] + 4]
            self.assertEqual(i['mimeType'], 'image/png' if head == b'\x89PNG' else 'image/jpeg' if head[:2] == b'\xff\xd8' else head)   # what every 3D program reads
            Image.open(io.BytesIO(body[v['byteOffset']:v['byteOffset'] + v['byteLength']])).load()
        return doc, body

    def write(self, m):
        with tempfile.TemporaryDirectory() as d:
            return self.sound(glb.write(m, Path(d) / 'model.glb').read_bytes())

    def beside_tour(self, m):
        """For each level: its name, the surface in the file and in the tour, and how many triangles face away from their corners."""
        with tempfile.TemporaryDirectory() as d:
            scene = Path(d) / 'scene.json'
            scene.write_text(json.dumps(dict(name=m.name, floors=[web.data(f, m.floors) for f in m.floors], models=models.used(m.floors))), encoding='utf-8')
            done = subprocess.run([program('node', 'NODE', *NODE), ROOT / 'tests/glb.cjs', scene], capture_output=True, text=True, encoding='utf-8', timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr[-800:])
        return json.loads(done.stdout)

    def test_the_surfaces_of_the_tour(self):
        """Nothing is left out and nothing is there twice: each level has the surface that the scene of the tour has, with its furniture."""
        plans = ['projects/_starter/plan.yaml', 'tests/projects/reef-house/plan.yaml', *(f'examples/{n}.yaml' for n in
                 ('arches', 'balconies', 'bathroom', 'curtains', 'curved-wall', 'fitted-kitchen', 'island-kitchen', 'parametric-furniture', 'styled-home', 'wall-finishes', 'wall-lights'))]
        for plan in plans:
            with self.subTest(plan=plan):
                m = model.load(ROOT / plan); levels = self.beside_tour(m)
                self.assertEqual([q['name'] for q in levels], [f.title or 'Level 1' for f in m.floors])
                for q in levels:
                    self.assertGreater(q['tour'], 50)
                    self.assertAlmostEqual(q['file'] / q['tour'], 1, 6)
                    self.assertLess(q['away'], q['triangles'] / 200)                         # a few in models that were drawn so

    def test_plants_as_in_the_tour(self):
        """A plant has its leaves by chance and keeps them off the walls. The second one is not the first once more, and both are the tour's."""
        m = model.parse(ROOM, ROOT / 'examples/room.yaml'); (level,) = self.beside_tour(m)
        self.assertAlmostEqual(level['file'] / level['tour'], 1, 6)
        self.assertEqual(level['away'], 0)                                                   # all of it is drawn by the scene, and faces out
        doc, body = self.write(m); first, _, second = children(doc, 'Furniture')
        self.assertEqual([n['name'] for n in children(doc, 'Furniture')], ['plant', 'desk', 'plant 2'])
        count = lambda n: sum(doc['accessors'][p['indices']]['count'] for p in doc['meshes'][n['mesh']]['primitives'])
        self.assertNotEqual(first['mesh'], second['mesh'])
        self.assertGreater(min(count(first), count(second)), 300)                            # a pot alone has 108 corners: the leaves are there
        leaves = lambda n: sorted(tuple(doc['accessors'][p['attributes']['POSITION']]['max']) for p in doc['meshes'][n['mesh']]['primitives'])
        self.assertNotEqual(leaves(first), leaves(second))

    def test_objects(self):
        """The building, its level, and in it walls, glass, floor, ceiling and each piece of furniture where it stands. Metres, Y up."""
        m = model.load(ROOT / 'projects/_starter/plan.yaml'); doc, body = self.write(m)
        self.assertEqual((doc['nodes'][0]['name'], [n['name'] for n in children(doc, 'Example studio')]), ('Example studio', ['Level 1']))
        self.assertEqual([n['name'] for n in children(doc, 'Level 1')], ['Walls', 'Glass', 'Floor', 'Ceiling', 'Furniture'])
        furniture = children(doc, 'Furniture')
        self.assertEqual([n['name'] for n in furniture], ['sofa', 'coffee table', 'desk', 'basin', 'wc', 'bed', 'cupboard', 'kitchen', 'rug', 'box', 'plant'])
        self.assertEqual([n['translation'] for n in furniture], [[i.x / 1000, 0, i.d / 1000] for i in m.items])
        box = lambda name: [doc['accessors'][p['attributes']['POSITION']][k] for n in doc['nodes'] if n['name'] == name for p in doc['meshes'][n['mesh']]['primitives'] for k in ('min', 'max')]
        low, high = np.min(box('Walls'), 0), np.max(box('Walls'), 0)
        np.testing.assert_allclose([low, high], [[0, 0, 0], [m.width / 1000, m.ceiling / 1000, m.depth / 1000]], atol=.02)
        self.assertGreaterEqual(np.min(box('Ceiling'), 0)[1], m.ceiling / 1000 - .5)          # what hangs from the ceiling goes with it
        self.assertLessEqual(np.max(box('Floor'), 0)[1], .01)
        sofa = np.array(box('sofa')); self.assertLess(np.abs(sofa[:, [0, 2]]).max(), 1.2)      # a piece is drawn around where it stands
        by = {q['name']: q for q in doc['materials']}
        self.assertEqual((by['glass']['alphaMode'], by['glass']['doubleSided'], by['glass']['pbrMetallicRoughness']['baseColorFactor'][3]), ('BLEND', True, .22))
        self.assertEqual(by['wall']['pbrMetallicRoughness']['baseColorFactor'], [0.81485, 0.76052, 0.67244, 1])   # #e9e2d6 as light
        self.assertGreater(by['lamp']['emissiveFactor'][0], .9)
        self.assertNotIn('images', doc)

    def test_levels(self):
        """Each floor is an object at its height, and holds its own rooms and furniture."""
        m = model.load(ROOT / 'tests/projects/reef-house/plan.yaml'); doc, body = self.write(m)
        levels = children(doc, m.name)
        self.assertEqual([(n['name'], n.get('translation')) for n in levels], [('Ground floor', None), ('First floor', [0, m.floors[1].elevation / 1000, 0])])
        for n in levels:
            self.assertEqual([doc['nodes'][c]['name'] for c in n['children']], ['Walls', 'Glass', 'Floor', 'Ceiling', 'Furniture'])
        kitchen = next(n for n in children(doc, 'Furniture') if n['name'] == 'kitchen')
        self.assertEqual([doc['nodes'][c]['name'] for c in kitchen['children']][:3], ['drawer unit', 'dishwasher', 'sink unit'])   # its cabinets, each one
        stools = [n for n in doc['nodes'] if n['name'].startswith('bar stool')]
        self.assertEqual((len(stools), len({n['mesh'] for n in stools}), len({tuple(n['matrix']) for n in stools})), (2, 1, 2))     # the model is stored once
        used = [t for q in doc['materials'] for t in (q['pbrMetallicRoughness'].get('baseColorTexture'), q['pbrMetallicRoughness'].get('metallicRoughnessTexture'), q.get('normalTexture')) if t]
        self.assertGreater(len(doc['images']), 5); self.assertEqual({t['index'] for t in used}, set(range(len(doc['textures']))))

    def test_finishes(self):
        """A finish is a picture of one repeat in its colour, laid in metres: boards 2 m long on a floor of 6 m by 4 m. A photograph keeps its shape."""
        photo = io.BytesIO(); Image.new('RGB', (40, 20), '#bfd7af').save(photo, 'JPEG')
        raw = dict(ROOM, finishes=dict(floor=dict(kind='wood', color='#cb9b68', scale=2, rotation=0), ceil=dict(kind='paint', color='#ffffff', scale=1, rotation=0),
                                       wall=dict(kind='custom', color='#ffffff', scale=1.5, rotation=0, image='data:image/jpeg;base64,' + base64.b64encode(photo.getvalue()).decode())))
        doc, body = self.write(model.parse(raw, ROOT / 'examples/room.yaml')); by = {q['name']: q for q in doc['materials']}
        picture = lambda name: doc['images'][doc['textures'][by[name]['pbrMetallicRoughness']['baseColorTexture']['index']]['source']]
        data = lambda i: body[doc['bufferViews'][i['bufferView']]['byteOffset']:][:doc['bufferViews'][i['bufferView']]['byteLength']]
        boards = Image.open(io.BytesIO(data(picture('floor'))))
        self.assertEqual((boards.format, boards.size, by['floor']['pbrMetallicRoughness']['baseColorFactor']), ('JPEG', (glb.SIDE, glb.SIDE), [1, 1, 1, 1]))
        mean = np.asarray(boards.convert('RGB'), float).mean((0, 1))
        self.assertTrue((np.abs(mean - [0xcb, 0x9b, 0x68]) < 40).all() and np.asarray(boards.convert('L'), float).std() > 3, mean)    # the colour, with a pattern on it
        self.assertEqual((by['floor']['pbrMetallicRoughness']['roughnessFactor'], by['ceiling']['pbrMetallicRoughness'].get('baseColorTexture')), (.52, None))
        self.assertEqual((picture('wall')['mimeType'], data(picture('wall'))), ('image/jpeg', photo.getvalue()))                  # a photograph goes in as it is
        floor = next(n for n in doc['nodes'] if n['name'] == 'Floor'); (p,) = [p for p in doc['meshes'][floor['mesh']]['primitives'] if doc['materials'][p['material']]['name'] == 'floor']
        uv = values(doc, body, p['attributes']['TEXCOORD_0'])
        np.testing.assert_allclose(uv.max(0) - uv.min(0), [3, 2], atol=1e-4)                  # 6 m and 4 m in repeats of 2 m
        walls = next(n for n in doc['nodes'] if n['name'] == 'Walls'); span = np.zeros(2)
        for p in doc['meshes'][walls['mesh']]['primitives']:
            if doc['materials'][p['material']]['name'] == 'wall':
                uv = values(doc, body, p['attributes']['TEXCOORD_0'])[np.abs(values(doc, body, p['attributes']['NORMAL'])[:, 1]) < .5]    # the faces that stand
                span = np.maximum(span, uv.max(0) - uv.min(0))
        np.testing.assert_allclose(span[1], 2.7 / .75, atol=1e-3)                             # 1.5 m wide, so 0.75 m high: the wall is 2.7 m

    def test_floor_of_a_room(self):
        """A room with a floor of its own has it in the file, on the floor of the rest and named after the room."""
        raw = yaml.safe_load((ROOT / 'projects/_starter/plan.yaml').read_text(encoding='utf-8'))
        raw['rooms'][2]['floor'] = dict(kind='carpet', color='#8795a4', scale=.45)
        doc, body = self.write(model.parse(raw, ROOT / 'projects/_starter/plan.yaml'))
        floor = next(n for n in doc['nodes'] if n['name'] == 'Floor'); made = {doc['materials'][p['material']]['name']: p for p in doc['meshes'][floor['mesh']]['primitives']}
        self.assertEqual(set(made), {'floor', 'tile', 'floor of Bedroom'})
        at = values(doc, body, made['floor of Bedroom']['attributes']['POSITION'])
        np.testing.assert_allclose((at.min(0)[[0, 2]], at.max(0)[[0, 2]]), ((5, 2.5), (7.85, 5.85)), atol=1e-4)

    def test_lighter_than_its_picture(self):
        """A glTF colour only takes light away, so a piece in a colour lighter than its own gets a picture that is lighter."""
        im = Image.new('RGB', (4, 4), '#7f5030')
        self.assertTrue(all(abs(a - b) < 3 for a, b in zip(glb.shifted(im, [4, 1, .5]).getpixel((0, 0)), (237, 80, 32))), glb.shifted(im, [4, 1, .5]).getpixel((0, 0)))
        self.assertEqual(glb.shifted(Image.new('RGBA', (2, 2), (10, 20, 30, 77)), [1, 1, 1]).getpixel((0, 0)), (10, 20, 30, 77))
        brown = io.BytesIO(); im.save(brown, 'JPEG')
        mime, data = glb.picture(brown.getvalue(), [2, 2, 2])
        self.assertEqual(mime, 'image/jpeg'); self.assertGreater(Image.open(io.BytesIO(data)).getpixel((0, 0))[0], 160)

    def test_pattern(self):
        """An unknown kind is its colour alone, and a picture that is a PNG or a JPEG stays as it is."""
        mime, data = glb.pattern('no such kind', '#336699')
        self.assertEqual(mime, 'image/jpeg')
        np.testing.assert_allclose(Image.open(io.BytesIO(data)).convert('RGB').getpixel((1, 1)), (0x33, 0x66, 0x99), atol=2)
        clear, solid = io.BytesIO(), io.BytesIO()                                             # WebP, as the models of the library have their pictures
        Image.new('RGBA', (8, 8), (10, 20, 30, 0)).save(clear, 'WEBP', lossless=True); Image.new('RGB', (8, 8), '#336699').save(solid, 'WEBP')
        self.assertEqual((glb.picture(clear.getvalue())[0], glb.picture(solid.getvalue())[0]), ('image/png', 'image/jpeg'))   # what has holes keeps them
        png = io.BytesIO(); Image.new('RGB', (8, 8)).save(png, 'PNG')
        self.assertEqual(glb.picture(png.getvalue()), ('image/png', png.getvalue()))

    def test_without_node(self):
        with patch.object(bake, 'program', side_effect=bake.BakeError('node was not found')), tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(glb.GlbError, 'needs Node.js.*Export 3D'):
                glb.write(model.load(ROOT / 'projects/_starter/plan.yaml'), Path(d) / 'model.glb')
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as d:
            run = lambda *a: subprocess.run([sys.executable, ROOT / 'build.py', '--projects', d, *a], capture_output=True, text=True, encoding='utf-8', env={**os.environ, 'DRAFTTOUR_HOME': str(Path(d) / 'home')})
            self.assertEqual(run('--new', 'Flat').returncode, 0)
            done = run('flat', '--glb'); self.assertEqual(done.returncode, 0, done.stderr[-600:])
            self.assertIn('flat-model.glb', done.stdout)
            doc, body = self.sound((Path(d) / 'flat/output/flat-model.glb').read_bytes())
            self.assertEqual(doc['nodes'][0]['name'], 'Flat')
            self.assertFalse((Path(d) / 'flat/output/model.glb').exists())


if __name__ == '__main__':
    unittest.main()

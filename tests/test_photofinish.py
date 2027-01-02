"""Finishes from photos: their pictures, the plan, and that everything which draws a finish knows them."""
import base64
import io
import json
import re
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from drafttour import editor, glb, model, photofinish, render, salesplan, schedule, web
from drafttour.render import looks

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import coral  # noqa: E402
import zellige  # noqa: E402
opened = lambda src: Image.open(io.BytesIO(base64.b64decode(src.split(',', 1)[1])))


def light(v):
    v = np.asarray(v, float) / 255
    return np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4)


def plan(floor=None, **more):
    room = dict(name='Room', rects=[[200, 200, 5200, 4200]]) | (dict(floor=floor) if floor else {})
    return model.parse(dict(name='Made up', outline=[[0, 0], [5400, 0], [5400, 4400], [0, 4400]], walls=[[0, 0, 5400, 200], [0, 4200, 5400, 4400], [0, 0, 200, 4400], [5200, 0, 5400, 4400]],
                            rooms=[room], **more), ROOT / 'plan.yaml')


PARQUET = dict(kind='herringbone', color='#94704e', scale=3.4, rotation=0)


class PhotoFinishes(unittest.TestCase):
    def test_pictures(self):
        self.assertFalse(set(photofinish.KINDS) & (set(looks.SPEC) | set(model.MATERIALS)))      # a name says one thing only
        total = 0
        for kind, p in photofinish.pictures().items():
            with self.subTest(kind=kind):
                said = photofinish.KINDS[kind]
                self.assertEqual(said['licence'], 'CC0'); self.assertRegex(said['source'], r'^(https://(polyhaven\.com/a/|3dtextures\.me/)\S+|tools/\w+\.py)$'); self.assertTrue(said['by'])
                self.assertIn(said['like'], ('wood', 'tile', 'marble', 'carpet', 'concrete')); self.assertRegex(said['color'], r'^#[0-9a-f]{6}$')
                image = opened(p['map']).convert('RGB'); total += len(p['map'])
                self.assertEqual(image.width, image.height)
                for v in light(np.asarray(image)).mean((0, 1)) * p['gain']: self.assertAlmostEqual(v, 1, delta=.04)      # so the average is the colour of the plan
                if 'bumps' in p:
                    lean = np.asarray(opened(p['bumps']).convert('RGB'), float).mean((0, 1)) / 127.5 - 1; total += len(p['bumps'])
                    self.assertLess(abs(lean[:2]).max(), .06); self.assertGreater(lean[2], .7)
                self.assertEqual('deep' in p, 'height' in p); total += len(p.get('height', ''))      # a wall that stands out needs both
        self.assertLess(total, 2_700_000)                  # every editor page carries them

    def test_zellige_repeats_and_no_tile_stands_out(self):
        colour, normal = zellige.draw(500)
        self.assertTrue((zellige.draw(500)[0] == colour).all())                      # the same tiles each time
        for picture in (colour, normal):
            for a in (0, 1):                               # the last row goes on in the first, as any row goes on in the next one like it
                lines = np.moveaxis(picture, a, 0); seam = np.abs(lines[0] - lines[-1]).mean()
                self.assertLess(seam, 1.6 * max(np.abs(lines[k] - lines[k - 1]).mean() for k in range(50, 500, 50)))
        tiles = colour.mean(2).reshape(10, 50, 10, 50)[:, 10:40, :, 10:40].mean((1, 3)).ravel()
        far = np.abs(tiles / tiles.mean() - 1)
        self.assertGreater(tiles.std() / tiles.mean(), .05); self.assertLess(far.max(), .25)
        slant = (normal * 2 - 1).reshape(10, 50, 10, 50, 3)[:, 10:40, :, 10:40, :2].mean((1, 3))
        self.assertGreater(np.abs(slant).max(), .02)       # each catches the light in another place

    def test_zellige_in_a_plan(self):
        m = plan(dict(kind='zellige', color='#3f6d86', scale=.5, rotation=0), wall_finishes=[dict(room='Room', kind='zellige', line=[200, 200, 5200, 200], **{'from': 900, 'to': 1500})])
        self.assertEqual([k for _, k, _ in salesplan.floors_of(m.floors[0])], ['tile'])
        wall = web.data(m, m.floors)['wallFinishes'][0]
        self.assertEqual((wall['finish']['scale'], wall['finish']['rotation'], wall['deep']), (1, 0, 10))
        run = lambda **made: plan(items=[dict(type='kitchen', at=[200, 200, 1400, 800], model=['base_unit', 'base_unit'], splashback=600, finishes=made)])
        cloth = web.data(m := run(splashback='zellige', base='walnut_veneer'), m.floors)['items'][0]['cloth']
        self.assertEqual((cloth['splashback']['kind'], 'worktop' in cloth), ('zellige', False))
        self.assertEqual(web.data(m := run(worktop='zellige'), m.floors)['items'][0]['cloth']['splashback']['kind'], 'zellige')      # it goes with the worktop
        for part in ('base', 'plinth'):
            with self.subTest(part=part), self.assertRaisesRegex(model.PlanError, f'{part} must be one of oak_planks'): run(**{part: 'zellige'})

    def test_coral_stone_repeats(self):
        colour, normal, height = coral.draw(512)
        self.assertTrue((coral.draw(512)[0] == colour).all())                        # the same stones each time
        for picture in (colour, normal, height):
            for a in (0, 1):
                lines = np.moveaxis(picture, a, 0); seam = np.abs(lines[0] - lines[-1]).mean()
                self.assertLess(seam, 1.6 * max(np.abs(lines[k] - lines[k - 1]).mean() for k in range(8, 512, 8)))
        parts = colour.mean(2).reshape(4, 128, 4, 128).mean((1, 3))
        self.assertLess(np.abs(parts / parts.mean() - 1).max(), .06)                 # no light or dark patch that shows where it repeats
        self.assertGreater((normal[..., :2] * 2 - 1).std(), .2)                      # and it is rough

    def test_photos_on_the_outer_walls(self):
        house = lambda **walls: plan(outside=dict(walls=walls))
        m = house(kind='coral_stone', color='#e9e2d3'); data = dict(floors=[web.data(m, m.floors)], outside=m.outside.data)
        self.assertEqual(data['outside']['walls'], dict(kind='coral_stone', color='#e9e2d3', scale=photofinish.KINDS['coral_stone']['size'], rotation=0))
        self.assertEqual(photofinish.used(data['floors'], data['outside']), {'coral_stone'})       # else the tour shows a plain wall
        self.assertEqual(house(kind='wood', color='#aa8855').outside.data['walls']['scale'], 1)
        for kind in ('boucle', 'herringbone'):
            with self.subTest(kind=kind), self.assertRaises(model.PlanError): house(kind=kind, color='#aa8855')

    def test_a_tour_has_only_the_photos_it_shows(self):
        with tempfile.TemporaryDirectory() as d:
            def shown(m):
                web.write(m, Path(d) / 'tour.html')
                found = re.search(r'const PHOTOS=(\{.*?\});</script>', (Path(d) / 'tour.html').read_text(encoding='utf-8'))
                return found and set(json.loads(found[1]))
            self.assertIsNone(shown(plan(dict(PARQUET, kind='wood'))))
            self.assertEqual(shown(plan(PARQUET)), {'herringbone'})
            self.assertEqual(shown(plan(PARQUET, finishes=dict(ceil=dict(PARQUET, kind='limewash')), wall_finishes=[dict(room='Room', kind='wicker')])), {'herringbone', 'limewash', 'wicker'})

    def test_plan(self):
        m = plan(PARQUET, wall_finishes=[dict(room='Room', kind='walnut_veneer', line=[200, 200, 5200, 200]), dict(room='Room', kind='terrazzo', line=[200, 4200, 5200, 4200])])
        walnut, terrazzo = (w['finish'] for w in web.data(m, m.floors)['wallFinishes'])
        self.assertEqual((walnut['rotation'], walnut['scale'], walnut['color']), (90, 1, photofinish.KINDS['walnut_veneer']['color']))      # the grain runs up a wall
        self.assertEqual(terrazzo['rotation'], 0)
        self.assertEqual(schedule.rows(m)[0]['finish'], 'Parquet')
        self.assertEqual([k for _, k, _ in salesplan.floors_of(m.floors[0])], ['wood'])
        self.assertEqual([k for _, k, _ in salesplan.floors_of(plan(dict(PARQUET, kind='terrazzo')).floors[0])], ['tile'])
        for bad in ('parquet', ['herringbone']):
            with self.subTest(bad=bad), self.assertRaisesRegex(model.PlanError, 'unknown texture. Use .*herringbone'): plan(dict(PARQUET, kind=bad))
        with self.assertRaisesRegex(model.PlanError, 'images require a custom texture'): plan(dict(PARQUET, image='x'))

    def test_room_pictures(self):
        with tempfile.TemporaryDirectory() as d:
            color = '#a67f56'
            (Path(d) / 'surfaces.json').write_text(json.dumps(dict(lights=[], materials=[dict(color=color, kind='wicker', scale=.7, rotation=90), dict(color=color, kind='walnut_veneer', r=.9), dict(color=color, kind='wood')])), encoding='utf-8')
            render.write_photo(Path(d), plan(), [], 16)
            wicker, walnut, wood = json.loads((Path(d) / 'photo.json').read_text(encoding='utf-8'))['materials']
            with Image.open(Path(d) / wicker['maps']['colour']) as image: mean = light(np.asarray(image.convert('RGB'))).mean((0, 1)) * wicker['color']
        for seen, wanted in zip(mean, light(list(bytes.fromhex(color[1:])))): self.assertAlmostEqual(seen, wanted, delta=.02)
        self.assertEqual((wicker['scale'], round(wicker['sin'], 6), wicker['rough'], set(wicker['maps'])), (.7, 1, .6, {'colour', 'normal'}))
        self.assertEqual((walnut['scale'], walnut['rough'], set(walnut['maps'])), (1, .5, {'colour'}))
        self.assertIn('height', wood['maps'])              # the drawn ones stay as they were

    @unittest.skipUnless(shutil.which('node'), 'Node needed')
    def test_3d_file(self):
        with tempfile.TemporaryDirectory() as d:
            glb.write(plan(dict(PARQUET, kind='wicker', color='#a67f56', scale=.5)), Path(d) / 'model.glb')
            raw = (Path(d) / 'model.glb').read_bytes()
        size = struct.unpack('<I', raw[12:16])[0]
        doc, body = json.loads(raw[20:20 + size]), raw[28 + size:]
        floor = next(m for m in doc['materials'] if m['name'] == 'floor of Room')
        picture = lambda t: doc['images'][doc['textures'][t['index']]['source']]
        colour, bumps = picture(floor['pbrMetallicRoughness']['baseColorTexture']), picture(floor['normalTexture'])
        self.assertTrue({colour['mimeType'], bumps['mimeType']} <= {'image/jpeg', 'image/png'})      # glTF has no WebP
        v = doc['bufferViews'][colour['bufferView']]
        with Image.open(io.BytesIO(body[v['byteOffset']:v['byteOffset'] + v['byteLength']])) as image: mean = light(np.asarray(image.convert('RGB'))).mean((0, 1))
        for seen, wanted in zip(mean, light([0xa6, 0x7f, 0x56])): self.assertAlmostEqual(seen, wanted, delta=.04)
        self.assertEqual(floor['pbrMetallicRoughness']['roughnessFactor'], .6)


if __name__ == '__main__':
    unittest.main()

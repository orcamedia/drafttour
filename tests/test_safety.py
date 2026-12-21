"""A plan, picture or model from someone else cannot reach outside its project or fill the memory."""
import base64
import io
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
import numpy as np
import yaml
from PIL import Image
from drafttour import model, models, studio, web
from test_models import STARTER, glb


def claims(w, h):
    """A tiny PNG that says it is very large."""
    part = lambda k, b: struct.pack('>I', len(b)) + k + b + struct.pack('>I', zlib.crc32(k + b))
    return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + part(b'IDAT', zlib.compress(bytes(99))) + part(b'IEND', b'')


def picture(kind, size=(40, 20), **more):
    b = io.BytesIO(); Image.new('RGB', size, '#a08060').save(b, kind, **more)
    return b.getvalue()


class SafetyTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.top = Path(d.name); self.home = self.top / 'house'; self.home.mkdir()

    def overlay(self, image):
        m = model.load(STARTER); m.path = self.home / 'plan.yaml'; m.reference = dict(image=image, mm_per_px=10, origin_px=[0, 0])
        web.overlay(m, self.top / 'out.png')
        with Image.open(self.top / 'out.png') as im: return im.size

    def test_reference_stays_in_the_project(self):
        (self.top / 'secret.png').write_bytes(picture('PNG')); (self.home / 'source').mkdir(); (self.home / 'source/plan.png').write_bytes(picture('PNG'))
        (self.home / 'link.png').symlink_to(self.top / 'secret.png')
        for name in ('../secret.png', str(self.top / 'secret.png'), 'source/../../secret.png', 'link.png'):
            with self.assertRaisesRegex(ValueError, 'inside the project'): self.overlay(name)
        self.assertEqual(self.overlay('source/plan.png'), (80, 40))

    def test_reference_picture(self):
        turned = Image.Exif(); turned[274] = 6
        photo = picture('JPEG', exif=turned)
        (self.home / 'photo.jpg').write_bytes(photo); (self.home / 'a.gif').write_bytes(picture('GIF')); (self.home / 'large.png').write_bytes(claims(12000, 12000)); (self.home / 'huge.png').write_bytes(claims(30000, 30000))
        self.assertEqual(self.overlay('photo.jpg'), (40, 80)); self.assertEqual(self.overlay('data:image/jpeg;base64,' + base64.b64encode(photo).decode()), (40, 80))
        with self.assertRaisesRegex(ValueError, 'PNG, JPEG or WebP'): self.overlay('a.gif')
        for name in ('large.png', 'huge.png'):
            with self.assertRaisesRegex(ValueError, '80 megapixels'): self.overlay(name)
        with self.assertRaisesRegex(ValueError, '16 megapixels'): self.overlay('data:image/png;base64,' + base64.b64encode(claims(5000, 5000)).decode())

    def test_model_picture(self):
        def made(im):
            data = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 1]], '<f4').tobytes() + bytes(24) + im
            return glb(dict(asset=dict(version='2.0'), scenes=[dict(nodes=[0])], nodes=[dict(mesh=0)], meshes=[dict(primitives=[dict(attributes=dict(POSITION=0, TEXCOORD_0=1), material=0)])],
                            materials=[dict(pbrMetallicRoughness=dict(baseColorTexture=dict(index=0)))], textures=[dict(source=0)], images=[dict(bufferView=2)],
                            accessors=[dict(bufferView=0, componentType=5126, type='VEC3', count=3), dict(bufferView=1, componentType=5126, type='VEC2', count=3)],
                            bufferViews=[dict(buffer=0, byteOffset=0, byteLength=36), dict(buffer=0, byteOffset=36, byteLength=24), dict(buffer=0, byteOffset=60, byteLength=len(im))], buffers=[dict(byteLength=len(data))]), data)
        f = self.home / 'a.glb'
        for im, text in ((picture('GIF'), 'PNG, JPEG or WebP'), (claims(12000, 12000), '80 megapixels'), (claims(30000, 30000), '80 megapixels')):
            f.write_bytes(made(im))
            with self.assertRaisesRegex(models.ModelError, text): models.read(f)
        f.write_bytes(made(picture('PNG'))); self.assertIn('map', models.read(f)['prims'][0])

    def test_aliases(self):
        lines = lambda n: 'a0: &a0 [x, x, x, x, x, x, x, x, x]\n' + ''.join(f'a{i}: &a{i} [{", ".join([f"*a{i - 1}"] * 9)}]\n' for i in range(1, n))
        merge = 'a0: &a0 {k: 1}\n' + ''.join(f'a{i}: &a{i} {{<<: [{", ".join([f"*a{i - 1}"] * 9)}]}}\n' for i in range(1, 12))
        for text, says in ((lines(12), 'more than'), (merge, 'more than'), ('a: &a [*a]', 'contains itself'), ('[' * 3000 + ']' * 3000, 'too deeply')):
            f = self.home / 'plan.yaml'; f.write_text(text, encoding='utf-8')
            with self.assertRaisesRegex(model.PlanError, says): model.load(f)
            with self.assertRaisesRegex(model.PlanError, says): studio.generate(text, self.home)
        for text in (STARTER.read_text(encoding='utf-8'), 'a: &a [1, 2]\nb: [*a, *a]', ''): self.assertEqual(model.read_yaml(text), yaml.safe_load(text))

    def test_tour_asks_nobody(self):
        f = self.top / 'tour.html'; web.write(model.load(STARTER), f); page = f.read_text(encoding='utf-8')
        self.assertNotIn('googleapis', page); self.assertNotIn('<link', page); self.assertEqual(page.count('data:font/woff2'), 2)


if __name__ == '__main__':
    unittest.main()

"""A plan, picture or model from someone else cannot reach outside its project or fill the memory."""
import base64
import io
import json
import struct
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch
import ezdxf
import numpy as np
import yaml
from PIL import Image
from drafttour import cad, collection, dxf, model, models, pdf, pdf_lines, sizes, studio, web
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

    def quick(self, make, error, said):
        """It is refused, and before it has taken long. Without a limit each of these runs for minutes."""
        start = time.monotonic()
        with self.assertRaisesRegex(error, said): make()
        self.assertLess(time.monotonic() - start, 30)

    def test_a_small_model_cannot_stand_for_millions_of_parts(self):
        corners = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 1]], '<f4').tobytes()
        def nested(deep, wide, mesh=True):
            nodes = [dict(children=[i + 1] * wide) for i in range(deep)] + [dict(mesh=0) if mesh else {}]
            return glb(dict(asset=dict(version='2.0'), scene=0, scenes=[dict(nodes=[0])], nodes=nodes, buffers=[dict(byteLength=36)], bufferViews=[dict(buffer=0, byteLength=36)],
                            accessors=[dict(bufferView=0, componentType=5126, count=3, type='VEC3')], meshes=[dict(primitives=[dict(attributes=dict(POSITION=0))])]), corners)
        self.assertEqual(models.unpack(nested(3, 2))['triangles'], 8)
        for mesh in (True, False): self.quick(lambda: models.unpack(nested(22, 2, mesh)), models.ModelError, 'too many parts')

    def test_a_gltf_that_names_one_buffer_a_thousand_times(self):
        buffer = bytes(5 * 1024 * 1024)
        text = json.dumps(dict(asset=dict(version='2.0'), buffers=[dict(uri='a.bin', byteLength=len(buffer))] * 1000)).encode()
        taken = []
        with patch.object(collection, '_named', lambda files, uri: taken.append(uri) or buffer):
            self.quick(lambda: collection.pack('big.gltf', text, {}), collection.LibraryError, 'larger than 24 MB')
        self.assertLess(len(taken), 8)

    def test_a_small_drawing_cannot_stand_for_millions_of_lines(self):
        doc = ezdxf.new(); part = doc.blocks.new('B0'); part.add_line((0, 0), (1, 1), dxfattribs=dict(layer='WALLS'))
        for i in range(1, 7):
            part = doc.blocks.new(f'B{i}')
            for x in range(12): part.add_blockref(f'B{i - 1}', (x, 0))
        doc.modelspace().add_blockref('B6', (0, 0)); doc.saveas(self.top / 'bomb.dxf')
        with patch.object(dxf, 'MOST', 20000):             # the same limit, reached sooner
            self.quick(lambda: dxf.read(self.top / 'bomb.dxf'), dxf.ImportProblem, 'too many objects')
            self.assertEqual(dxf.all_layers(self.top / 'bomb.dxf'), [])
        doc = ezdxf.new(); doc.modelspace().add_ellipse((0, 0), (1e15, 0), .3); doc.saveas(self.top / 'wide.dxf')     # one curve, cut into short lines
        with patch.object(dxf, 'MOST', 2000): self.quick(lambda: dxf.read(self.top / 'wide.dxf'), dxf.ImportProblem, 'too many objects')

    def test_a_small_pdf_cannot_stand_for_millions_of_lines(self):
        deep, content = 6, lambda i: b'/X Do ' * 14 if i < deep - 1 else b'0 0 m 9 9 l n '
        parts = [b'<</Type/Catalog/Pages 2 0 R>>', b'<</Type/Pages/Kids[3 0 R]/Count 1>>',
                 b'<</Type/Page/Parent 2 0 R/MediaBox[0 0 500 500]/Contents 4 0 R/Resources<</XObject<</X 5 0 R>>>>>>', b'<</Length 5>>stream\n/X Do\nendstream']
        for i in range(deep):
            inner = b'/Resources<</XObject<</X %d 0 R>>>>' % (6 + i) if i < deep - 1 else b''
            parts.append(b'<</Type/XObject/Subtype/Form/BBox[0 0 500 500]%s/Length %d>>stream\n%s\nendstream' % (inner, len(content(i)), content(i)))
        out, at = b'%PDF-1.4\n', []
        for i, part in enumerate(parts): at.append(len(out)); out += b'%d 0 obj\n%s\nendobj\n' % (i + 1, part)
        end = len(out)
        out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(parts) + 1) + b''.join(b'%010d 00000 n \n' % n for n in at) + b'trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF' % (len(parts) + 1, end)
        with patch.object(pdf_lines, 'MOST', 20000): self.quick(lambda: pdf_lines.drawing(out, 1, (0, 0, 1, 1), 100), pdf.PdfError, 'too many lines')

    def test_a_name_in_a_drawing_adds_no_setting(self):
        cad.draw(model.load(STARTER), self.top, 'flat', 75)
        file = next(self.top.glob('flat*.dxf')); doc = ezdxf.readfile(file)
        found = dxf.read(file)
        for sign in ('\u2028', '\u2029', '\x85', '\r', '\n'):
            found.unknown = [(f'THING{sign}accent: "#123456"{sign}#', (0, 0, 900, 900))]; found.warn = [f'one{sign}accent: "#123456"']
            home = self.top / 'read'; dxf.write(found, f'A{sign}accent: x', home)
            raw = model.read_yaml((home / 'plan.yaml').read_text(encoding='utf-8'))
            self.assertNotIn('accent', raw); self.assertEqual(raw['name'], 'A accent: x')

    def test_sizes_are_read_only_from_pictures_of_a_sane_size(self):
        with patch.object(sizes, 'reader', side_effect=AssertionError('it was unpacked')):
            for data in (claims(60000, 60000), claims(10000, 8001), picture('BMP')):
                with self.assertRaisesRegex(sizes.SizesError, 'could not be read'): sizes.from_picture(data)

    def test_a_name_does_not_stop_the_page(self):
        plan = model.read_yaml(STARTER.read_text(encoding='utf-8')); plan['name'] = 'Flat <!--<script> 7'
        web.write(model.parse(plan, STARTER), self.top / 'tour.html')
        self.assertNotIn('<!--<script', (self.top / 'tour.html').read_text(encoding='utf-8'))



if __name__ == '__main__':
    unittest.main()

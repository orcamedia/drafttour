"""OBJ, STL and PLY models, which are read without another program (drafttour/meshes.py)."""
import base64
import io
import json
import random
import struct
import unittest

import numpy as np
from PIL import Image
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from drafttour import meshes, models

BOX = [(x, y, z) for x in (0, .6) for y in (0, .45) for z in (0, .4)]
SIDES = [(1, 2, 4, 3), (5, 7, 8, 6), (1, 5, 6, 2), (3, 4, 8, 7), (1, 3, 7, 5), (2, 6, 8, 4)]


def lines(*text):
    return '\n'.join(text).encode()


def obj(*more, corners=BOX, sides=SIDES):
    return lines(*(f'v {x} {y} {z}' for x, y, z in corners), *more, *('f ' + ' '.join(map(str, q)) for q in sides))


def png(colour='#c85', size=(16, 16), mode='RGB', kind='PNG'):
    out = io.BytesIO()
    Image.new(mode, size, colour).save(out, kind)
    return out.getvalue()


def ball(n=60, m=80):
    """A round shape: its corners, and faces with four corners. The two ends stay open."""
    a, b = np.meshgrid(np.linspace(.3, np.pi - .3, n), np.linspace(0, 2 * np.pi, m, endpoint=False), indexing='ij')
    at = np.stack([np.sin(a) * np.cos(b), np.cos(a), np.sin(a) * np.sin(b)], -1).reshape(-1, 3) / 2
    return at, [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(n - 1) for j in range(m)]


def stl(triangles, head=b'made by a program'):
    return head.ljust(80, b' ') + struct.pack('<I', len(triangles)) + b''.join(struct.pack('<12fH', 0, 0, 0, *np.ravel(t), 0) for t in triangles)


class MeshTest(unittest.TestCase):
    def take(self, name, content, most=200000, pixels=2048, **files):
        raw, notes = meshes.glb(meshes.read(name, content, {k.replace('_', '.'): v for k, v in files.items()}), {k.replace('_', '.'): v for k, v in files.items()}, most, pixels)
        size = struct.unpack_from('<I', raw, 12)[0]
        self.assertEqual(len(raw), struct.unpack_from('<I', raw, 8)[0])
        self.data, self.notes = json.loads(raw[20:20 + size]), notes
        return models.unpack(raw)

    def corners(self, shape):
        """Each triangle as (three points, three normals)."""
        out = []
        for p in shape['prims']:
            get = lambda t, d: np.frombuffer(base64.b64decode(d), t)
            at = get('<u2' if p['n'] < 65536 else '<u4', p['idx']).reshape(-1, 3)
            out.append((get('<u2', p['pos']['d']).reshape(-1, 3)[at] * p['pos']['k'] + p['pos']['lo'], get('i1', p['nor']).reshape(-1, 3)[at] / 127))
        return tuple(np.concatenate(q) for q in zip(*out))

    def area(self, shape):
        p, _ = self.corners(shape)
        return np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum() / 2

    # ---------- OBJ

    def test_the_ways_to_write_an_obj(self):
        """Counted from the end, with a line that goes on, with a tab, and with \\r\\n: the same box each time."""
        back = obj(sides=[[i - 9 for i in q] for q in SIDES])
        long = obj().replace(b'f 1 2 4 3', b'f 1 2 \\\n 4 3')
        for content in (obj(), back, long, obj().replace(b'v ', b'v\t'), obj().replace(b'\n', b'\r\n'), b'\xef\xbb\xbf' + obj(), obj('# caf\xe9'.encode().decode('utf-8')).replace('é'.encode(), b'\xe9')):
            shape = self.take('box.obj', content)
            self.assertEqual((shape['size'], shape['triangles'], self.notes), ([600, 450, 400], 12, []))
            self.assertAlmostEqual(self.area(shape), 2 * (.6 * .45 + .6 * .4 + .45 * .4), places=3)

    def test_units(self):
        for unit, size, says in ((1, 600, []), (100, 600, ['read as centimetres']), (1000, 600, ['read as millimetres']), (3000, 1800, ['read as millimetres'])):
            shape = self.take('box.obj', obj(corners=np.array(BOX) * unit))
            self.assertEqual((shape['size'][0], self.notes), (size, says))

    def test_a_face_that_turns_inwards(self):
        """An L with one face at each end, as many programs write it. A fan of triangles would cover its notch."""
        flat = [(0, 0), (2, 0), (2, 1), (1, 1), (1, 3), (0, 3)]
        for turn in range(6):                              # from whichever corner it begins
            some = flat[turn:] + flat[:turn]
            corners = [(x, y, z) for z in (0, .5) for x, y in some]
            sides = [range(6, 0, -1), range(7, 13)] + [(i + 1, (i + 1) % 6 + 1, (i + 1) % 6 + 7, i + 7) for i in range(6)]
            self.assertAlmostEqual(self.area(self.take('l.obj', obj(corners=corners, sides=sides))), 2 * 4 + 10 * .5, places=3)

        arrow = [(0, 0), (2, 0), (.5, .5), (0, 2)]
        for turn in range(4):
            for way in (1, -1):
                corners = [(x, y, z) for z, points in ((0, arrow[turn:] + arrow[:turn]), (1, [(0, 0), (1, 0), (1, 1), (0, 1)])) for x, y in points]
                self.assertAlmostEqual(self.area(self.take('arrow.obj', obj(corners=corners, sides=[range(1, 5)[::way], range(5, 9)]))), 1 + 1, places=3)

    def test_flat_and_round(self):
        """Without normals a box is flat. A file can ask for round."""
        for more, flat in (((), True), (('s off',), True), (('s 1',), False)):
            p, n = self.corners(self.take('box.obj', obj(*more)))
            face = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]); face /= np.linalg.norm(face, axis=1)[:, None]
            self.assertEqual(bool(((n * face[:, None]).sum(2) > .99).all()), flat, more)

    def test_materials(self):
        sheet = lines('newmtl red', 'Kd 1 0 0', 'Ns 250', 'd 0.4', 'newmtl steel', 'Ka 0.9 0.9 0.9', 'Kd 0.5 0.5 0.5', 'illum 3', 'newmtl new', 'Pr 0.25', 'Pm 1', 'Kd what', 'Tr 1')
        content = obj().split(b'\nf ')
        content = b'\nf '.join(content[:2]) + b'\nusemtl red\nf ' + b'\nf '.join(content[2:4]) + b'\nusemtl steel\nf ' + content[4] + b'\nusemtl new\nf ' + content[5] + b'\nusemtl gone\nf ' + content[6]
        self.take('box.obj', b'mtllib some.mtl\n' + content, some_mtl=sheet)
        got = {m['name']: (m['pbrMetallicRoughness']['baseColorFactor'], m['pbrMetallicRoughness']['roughnessFactor'], m['pbrMetallicRoughness']['metallicFactor'], m.get('alphaMode')) for m in self.data['materials']}
        self.assertEqual(got, dict(material=([.8, .8, .8, 1], .8, 0, None), red=([1, 0, 0, .4], .5, 0, 'BLEND'), steel=([.5, .5, .5, 1], .8, .9, None), new=([.8, .8, .8, 1], .25, 1, None),
                                   gone=([.8, .8, .8, 1], .8, 0, None)))
        self.assertTrue(all(m['doubleSided'] for m in self.data['materials']))
        self.take('box.obj', b'mtllib some.mtl\n' + content)
        self.assertEqual(self.notes, ['without some.mtl: choose the files together with the model'])
        self.take('box.obj', b'mtllib old name.mtl\n' + content, box_mtl=sheet)      # both files got another name
        self.assertIn('red', [m['name'] for m in self.data['materials'] if m['pbrMetallicRoughness']['baseColorFactor'][0] == 1])
        self.assertEqual(self.notes, [])

    def pictured(self, *sheet, **files):
        faces = [' '.join(f'{v}/{n + 1}' for n, v in enumerate(q)) for q in SIDES]
        content = lines('mtllib a.mtl', *(f'v {x} {y} {z}' for x, y, z in BOX), 'vt 0 0', 'vt 1 0', 'vt 1 1', 'vt 0 1', 'usemtl m', *('f ' + q for q in faces))
        return self.take('a.obj', content, a_mtl=lines('newmtl m', 'Kd 0.1 0.1 0.1', *sheet), **files)

    def image(self, i=0):
        raw = self.data['images'][i]
        self.assertIn(raw['mimeType'], ('image/png', 'image/jpeg'))
        return raw['mimeType']

    def test_pictures(self):
        shape = self.pictured(r'map_Kd -s 2 2 1 -o 0.5 0 C:\Users\me\Oak.PNG', oak_png=png())
        p = shape['prims'][0]
        self.assertIn('map', p)
        self.assertEqual((p['c'], [round(v, 2) for v in p['uv']['lo']], round(p['uv']['k'][0] * 65535, 2)), ('#ffffff', [.5, -1], 2))      # the colour is in the picture, which repeats
        for kind, name in (('WEBP', 'a_webp'), ('BMP', 'a_bmp'), ('TGA', 'a_tga')):
            self.assertIn('map', self.pictured('map_Kd ' + name.replace('_', '.'), **{name: png(kind=kind)})['prims'][0])
            self.assertEqual(self.image(), 'image/jpeg')
        self.pictured('map_Kd big.png', big_png=png(size=(300, 200)))
        raw, _ = meshes.glb(meshes.read('a.obj', b'v 0 0 0\nv 1 0 0\nv 0 1 1\nvt 0 0\nusemtl m\nf 1/1 2/1 3/1', {'a.mtl': b'newmtl m\nmap_Kd big.png'}), {'big.png': png(size=(3000, 200))}, 9, 1024)
        self.assertLess(len(raw), 20000)
        for broken in (b'no picture', png()[:60], b''):
            self.assertNotIn('map', self.pictured('map_Kd a.png', a_png=broken)['prims'][0])
            self.assertEqual(self.notes, ['without a.png, which could not be read: save the picture as PNG or JPEG'])

    def test_holes_and_relief(self):
        leaf = Image.new('L', (16, 16), 0); leaf.paste(255, (0, 0, 16, 8))
        out = io.BytesIO(); leaf.save(out, 'PNG')
        shape = self.pictured('map_Kd leaf.png', 'map_d cut.png', leaf_png=png('#3a3', (32, 32)), cut_png=out.getvalue())
        self.assertEqual((shape['prims'][0]['holes'], self.data['materials'][0]['alphaMode'], self.image()), (.5, 'MASK', 'image/png'))
        self.assertIn('bump', self.pictured('map_Kd a.png', 'map_Bump -bm 0.5 n.png', a_png=png(), n_png=png('#8080ff'))['prims'][0])
        self.assertNotIn('bump', self.pictured('map_Kd a.png', 'bump h.png', a_png=png(), h_png=png('#777'))['prims'][0])      # heights, which mean something else

    # ---------- STL and PLY

    def test_stl(self):
        """As numbers and as text, z up. Some programs begin the numbers with the word that marks text."""
        at = np.array(BOX)[np.array([t for a, b, c, d in SIDES for t in ((a, b, c), (a, c, d))]) - 1]
        text = b'solid box\n' + b''.join(b'facet normal 0 0 0\n outer loop\n' + b''.join(b'  vertex %g %g %g\n' % tuple(p) for p in t) + b' endloop\nendfacet\n' for t in at) + b'endsolid box\n'
        for content in (stl(at), stl(at, b'solid box'), text, text.upper(), text.replace(b'\n', b'\r\n')):
            shape = self.take('box.stl', content)
            self.assertEqual((shape['size'], shape['triangles'], shape['prims'][0]['m']), ([600, 400, 450], 12, 0))
            p, n = self.corners(shape)
            out = (n.mean(1) * (p.mean(1) - [0, .2, 0])).sum(1)
            self.assertTrue((out > 0).all())              # the sides look outwards
        self.assertEqual(self.take('chair.stl', stl(at * 2000))['size'], [1200, 800, 900])
        self.assertEqual(self.notes, ['read as millimetres'])

    def test_ply(self):
        head = lambda kind, more='', face='uchar int': lines('ply', f'format {kind} 1.0', 'comment made here', 'element vertex 8', 'property float x', 'property float y', 'property float z', *more.split(';')[bool(not more):],
                                                         'element face 6', f'property list {face} vertex_indices', 'end_header', '')
        text = head('ascii') + lines(*('%g %g %g' % p for p in BOX), *('4 ' + ' '.join(str(i - 1) for i in q) for q in SIDES))
        all_ = [text]
        for kind, o in (('binary_little_endian', '<'), ('binary_big_endian', '>')):
            all_.append(head(kind) + b''.join(struct.pack(o + '3f', *p) for p in BOX) + b''.join(struct.pack(o + 'B4i', 4, *(i - 1 for i in q)) for q in SIDES))
            mixed = SIDES[:4] + [(1, 3, 7), (1, 7, 5)]     # not the same number of corners for all
            all_.append(head(kind) + b''.join(struct.pack(o + '3f', *p) for p in BOX) + b''.join(struct.pack(f'{o}B{len(q)}i', len(q), *(i - 1 for i in q)) for q in mixed))
        for n, content in enumerate(all_):
            shape = self.take('box.ply', content)
            self.assertEqual((shape['size'], shape['triangles'], self.notes), ([600, 400, 450], 12 if n % 2 or not n else 10, []))
        coloured = head('ascii', 'property uchar red;property uchar green;property uchar blue') + lines(*('%g %g %g 255 %d 0' % (*p, 255 * (p[0] > 0)) for p in BOX), *('4 ' + ' '.join(str(i - 1) for i in q) for q in SIDES))
        got = self.take('box.ply', coloured)['prims'][0]
        self.assertEqual((got['c'], self.notes), ('#ff7f00', ['its many colours became one']))
        with self.assertRaisesRegex(meshes.MeshError, 'it has points, and no faces between them'):
            meshes.read('scan.ply', lines('ply', 'format ascii 1.0', 'element vertex 1', 'property float x', 'property float y', 'property float z', 'end_header', '1 2 3'), {})

    # ---------- lighter

    def test_a_heavy_model_keeps_its_shape(self):
        at, faces = ball()
        lone = [[at[i] for i in t] for a, b, c, d in faces for t in ((a, b, c), (a, c, d))]
        spots = [f'vt {j / 80} {i / 59}' for i in range(60) for j in range(81)]        # the picture ends where it begins: a seam
        spot = lambda i, n: i // 80 * 81 + (i % 80 or 80 * (n in (1, 2))) + 1
        pictured = [' '.join(f'{i + 1}/{spot(i, n)}/{i + 1}' for n, i in enumerate(q)) for q in faces]
        seam = lines('mtllib a.mtl', *('v %g %g %g' % tuple(p) for p in at), *spots, *('vn %g %g %g' % tuple(p) for p in at), 'usemtl m', *('f ' + q for q in pictured))
        for name, content, files in (('ball.obj', obj(corners=at, sides=np.array(faces) + 1), {}), ('ball.stl', stl(lone), {}), ('seam.obj', seam, dict(a_mtl=b'newmtl m\nmap_Kd a.png', a_png=png()))):
            with self.subTest(name=name, files=len(files)):
                whole, few = self.take(name, content, **files), self.take(name, content, most=1500, **files)
                self.assertEqual(whole['triangles'], 9440)
                self.assertRegex(self.notes[0], r'^made lighter, from 9,440 to 1,4\d\d triangles$')
                self.assertLess(np.abs(np.array(few['size']) - whole['size']).max(), 12)
                self.assertAlmostEqual(self.area(few) / self.area(whole), 1, delta=.02)
                p, n = self.corners(few)
                far = np.linalg.norm(p - [0, whole['size'][1] / 2000, 0], axis=2)
                self.assertLess(np.abs(far - .5).max(), .002)                 # every corner lies on the round shape
                face = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]); face /= np.linalg.norm(face, axis=1)[:, None]
                self.assertGreater(np.abs((n.mean(1) * face).sum(1)).min(), .8)      # nothing turned over
                if files:                                  # and nothing on the picture was drawn across it
                    q = few['prims'][0]
                    uv = np.frombuffer(base64.b64decode(q['uv']['d']), '<u2').reshape(-1, 2) * q['uv']['k']
                    self.assertLess(np.ptp(uv[np.frombuffer(base64.b64decode(q['idx']), '<u2').reshape(-1, 3)][..., 0], axis=1).max(), .5)

    def test_a_heavy_model_keeps_its_edges_and_its_picture(self):
        """An open box, 1 m, with a notch in every side and a part of the picture for each: flat, so it can lose nearly all
        its triangles and still has to be exactly the same shape, with every corner at its own place on the picture."""
        n, corners, spots, faces = 24, [], [], []
        sides = [lambda a, b: (a, b, 0), lambda a, b: (1 - a, b, 1), lambda a, b: (0, b, 1 - a), lambda a, b: (1, b, a), lambda a, b: (a, 0, 1 - b)]
        for k, side in enumerate(sides):
            for i in range(n + 1):
                for j in range(n + 1):
                    corners.append(side(i / n, j / n)); spots.append((k / 5 + i / n * .19, j / n))
            for i in range(n):
                for j in range(n):
                    if k < 4 and 8 <= i < 16 and j >= 12: continue                      # the notch, open at the top
                    a = k * (n + 1) ** 2 + i * (n + 1) + j + 1
                    faces.append((a, a + n + 1, a + n + 2, a + 1))
        welded = {c: i + 1 for i, c in enumerate(dict.fromkeys(tuple(np.round(c, 6)) for c in corners))}
        content = lines('mtllib a.mtl', *('v %f %f %f' % c for c in welded), *('vt %f %f' % c for c in spots), 'usemtl m', *('f ' + ' '.join(f'{welded[tuple(np.round(corners[i - 1], 6))]}/{i}' for i in q) for q in faces))
        for most in (100, 8):                              # 8 is too few for the shape, but it may not tear either
            shape = self.take('box.obj', content, most=most, a_mtl=b'newmtl m\nmap_Kd a.png', a_png=png())
            if most == 100:
                self.assertLessEqual(shape['triangles'], 100)
                self.assertEqual(shape['size'], [1000, 1000, 1000])
                self.assertAlmostEqual(self.area(shape), 5 - 4 / 6, places=3)
            q = shape['prims'][0]
            at = np.frombuffer(base64.b64decode(q['idx']), '<u2').reshape(-1, 3)
            uv = (np.frombuffer(base64.b64decode(q['uv']['d']), '<u2').reshape(-1, 2) * q['uv']['k'] + q['uv']['lo'])[at]
            points, edges = self.corners(shape)[0] + [.5, 0, .5], {}
            for p, spot in zip(points, uv):
                k = int(spot[:, 0].mean() * 5)
                for a, b in zip(p, spot): np.testing.assert_allclose(a, sides[k]((b[0] - k / 5) / .19, 1 - b[1]), atol=.002)
                some = [tuple(c) for c in (p * 100).round().astype(int).tolist()]
                for a in range(3): edges[frozenset((some[a], some[a - 1]))] = edges.get(frozenset((some[a], some[a - 1])), 0) + 1
            self.assertLessEqual(max(edges.values()), 2)   # no two sheets on one line

    def test_a_heavy_model_does_not_close_up(self):
        """Asked for far too few triangles: a ring keeps its hole, a tube stays a tube, and a cut in the picture stays closed."""
        def ways(at):
            edge, many = np.unique(np.sort(at[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), 1), axis=0, return_counts=True)
            return edge[many == 1], many.max()
        turn = np.linspace(0, 2 * np.pi, 48, endpoint=False)
        ring = [(r * np.cos(a), 0, r * np.sin(a)) for a in turn for r in (.8, 1)]
        ringed = [(2 * i + 1, 2 * i + 2, (2 * i + 3) % 96 + 1, (2 * i + 2) % 96 + 1) for i in range(48)]
        tube = [(np.cos(a), y / 9, np.sin(a)) for y in range(40) for a in (0, 2, 4)]
        tubed = [(3 * y + i + 1, 3 * y + (i + 1) % 3 + 1, 3 * y + (i + 1) % 3 + 4, 3 * y + i + 4) for y in range(39) for i in range(3)]
        for name, corners, sides in (('ring', ring, ringed), ('tube', tube, tubed)):
            left = meshes.lighter(meshes.read('a.obj', obj(corners=corners, sides=sides), {}), 2)
            rim, most = ways(left.at)
            self.assertLess(len(left.at), len(sides))
            self.assertLessEqual(most, 2, name)
            self.assertEqual(set(np.unique(rim, return_counts=True)[1]), {2}, name)    # every corner of a rim lies between two others
            self.assertEqual(connected_components(coo_matrix((np.ones(len(rim)), rim.T), (left.at.max() + 1,) * 2))[0] - (left.at.max() + 1 - len(np.unique(rim))), 2, name)
        n = 20                                             # a sheet whose picture is cut from one side to the middle
        spot = lambda i, j, under: f'{i * (n + 1) + j + 1}/{i * (n + 1) + j + 1 + (n + 1) ** 2 * (under and j == n // 2 and i < n // 2)}'
        content = lines(*(f'v {i} 0 {j}' for i in range(n + 1) for j in range(n + 1)), *(f'vt {i + d} {j}' for d in (0, 100) for i in range(n + 1) for j in range(n + 1)),
                        *('f ' + ' '.join(spot(a, b, j < n // 2) for a, b in ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j))) for i in range(n) for j in range(n)))
        for most in (12, 2):
            left = meshes.lighter(meshes.read('a.obj', content, {}), most)
            upper = left.points[left.at][..., 2].mean(1) > n / 2
            uv, p = left.uv, left.points[left.at]
            np.testing.assert_allclose(uv[..., 0] % 100, p[..., 0], atol=.01)
            cut = (p[..., 2] == n / 2) & (p[..., 0] < n / 2)
            np.testing.assert_array_equal(uv[..., 0] >= 100, cut & ~upper[:, None])       # each side has its own picture up to the cut
            if most == 12: self.assertAlmostEqual(np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum() / 2, n * n, places=3)

    # ---------- what cannot be read

    def test_bad_files(self):
        head = b'ply\nformat binary_little_endian 1.0\nelement vertex %d\nproperty float x\nproperty float y\nproperty float z\nelement face %d\nproperty list uint int vertex_indices\nend_header\n'
        for name, content, says in (('a.obj', b'', 'nothing to show'), ('a.obj', b'v 0 0 0\n', 'nothing to show'), ('a.obj', obj(sides=[(1, 2, 99)]), 'corners that do not exist'),
                                    ('a.obj', obj(sides=[(0, 1, 2)]), 'corners that do not exist'), ('a.obj', obj(sides=[(-9, 1, 2)]), 'corners that do not exist'), ('a.obj', b'f a b c', 'not an OBJ file'),
                                    ('a.obj', obj(sides=['1/7 2/7 3/7'.split()]), 'corners that do not exist'), ('a.obj', obj(corners=[('nan', 0, 0), (1, 0, 0), (0, 1, 0)], sides=[(1, 2, 3)]), 'without a position'),
                                    ('a.obj', obj(corners=[(0, 0, 0)] * 3, sides=[(1, 2, 3)]), 'nothing to show'), ('a.stl', b'', 'not a STL file'), ('a.stl', b'solid', 'nothing to show'), ('a.stl', bytes(84), 'nothing to show'),
                                    ('a.stl', bytes(80) + b'\xff' * 9, 'not a STL file'), ('a.ply', b'ply', 'not a PLY file'), ('a.ply', head % (1 << 40, 1), 'not a PLY file'), ('a.ply', head % (3, 1) + bytes(36), 'not a PLY file'),
                                    ('a.ply', head % (3, 1) + bytes(36) + b'\xff' * 40, 'not a PLY file'), ('a.ply', head % (3, -1), 'not a PLY file')):
            with self.subTest(name=name, content=content[:40], says=says), self.assertRaisesRegex(meshes.MeshError, says):
                meshes.read(name, content, {})

    def test_damaged_files(self):
        """Whatever is in a file, there is a model or a reason, and never another error."""
        at = np.array(BOX)[np.array([q[:3] for q in SIDES]) - 1]
        ply = b'ply\nformat binary_little_endian 1.0\nelement vertex 8\nproperty float x\nproperty float y\nproperty float z\nelement face 6\nproperty list uchar int vertex_indices\nend_header\n' \
            + b''.join(struct.pack('<3f', *p) for p in BOX) + b''.join(struct.pack('<B4i', 4, *(i - 1 for i in q)) for q in SIDES)
        sheet, dice = b'newmtl m\nKd 1 1 1\nmap_Kd -s 2 2 2 a.png\nmap_d b.png\nNs 3\nd .5\n', random.Random(4)
        for name, whole in (('a.obj', b'mtllib a.mtl\nvt 0 1\nvn 0 0 1\nusemtl m\ns 2\n' + obj()), ('a.stl', stl(at)), ('a.ply', ply)):
            for _ in range(150):
                files = {'a.mtl': bytearray(sheet), 'a.png': bytearray(png()), 'b.png': png('white', mode='L')}
                content = bytearray(whole)
                for some in (content, content, content, files['a.mtl'], files['a.png']):
                    some[dice.randrange(len(some))] = dice.choice((0, 32, 45, 57, 255, dice.randrange(256)))
                if dice.random() < .3: del content[dice.randrange(len(content)):]
                files = {k: bytes(v) for k, v in files.items()}
                try:
                    raw, _ = meshes.glb(meshes.read(name, bytes(content), files), files, dice.choice((4, 200000)), 64)
                    models.unpack(raw)
                except (meshes.MeshError, models.ModelError):
                    pass


if __name__ == '__main__':
    unittest.main()

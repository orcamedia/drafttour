"""Realistic furniture models."""
import json
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
import yaml
from plan2tour import model, models, web

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / 'projects/_starter/plan.yaml'


def glb(g, data=b''):
    j = json.dumps(g).encode(); j += b' ' * (-len(j) % 4)
    body = struct.pack('<I4s', len(j), b'JSON') + j + struct.pack('<I4s', len(data), b'BIN\0') + data
    return struct.pack('<4sII', b'glTF', 2, 12 + len(body)) + body


def block(node=None, **more):
    """A plain 2 x 1 x 0.5 m wedge without normals or pictures."""
    data = struct.pack('<12f', 0, 0, 0, 2, 0, 0, 0, 1, 0, 0, 0, .5) + struct.pack('<12H', 0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3)
    return glb(dict(asset=dict(version='2.0'), scenes=[dict(nodes=[0])], nodes=[dict(mesh=0, **(node or {}))], meshes=[dict(primitives=[dict(attributes=dict(POSITION=0), indices=1)])],
                    accessors=[dict(bufferView=0, componentType=5126, type='VEC3', count=4), dict(bufferView=1, componentType=5123, type='SCALAR', count=12)],
                    bufferViews=[dict(buffer=0, byteOffset=0, byteLength=48), dict(buffer=0, byteOffset=48, byteLength=24)], buffers=[dict(byteLength=72)], **more), data)


class ModelTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.home = Path(d.name) / 'house'; self.home.mkdir()
        self.raw = yaml.safe_load(STARTER.read_text())

    def load(self, **item):
        raw = {**self.raw, 'items': [dict(type='chair', at=[2500, 3500], model='armchair') | item]}
        return model.parse(raw, self.home / 'plan.yaml')

    def test_library(self):
        for n in models.LIBRARY:
            q = models.read(models.find(n, self.home))
            self.assertLess(q['triangles'], 6500, n); self.assertLess(len(json.dumps(q)), 450_000, n)
            self.assertTrue(all('map' in p for p in q['prims']), n)
        self.assertEqual({p.stem for p in models.HERE.glob('*.glb')}, set(models.LIBRARY))

    def test_real_size(self):
        i = self.load(face='right').items[0]
        self.assertEqual((i.w, i.l, i.turn), (820, 987, 1))
        self.assertEqual([round(i.at[2] - i.at[0]), round(i.at[3] - i.at[1])], [987, 820])
        self.assertEqual(self.load().warnings, [])
        self.assertIn('stretched', str(self.load(at=[1500, 3000, 3500, 3600]).warnings))

    def test_page(self):
        m = self.load()
        self.assertEqual(web.data(m)['items'][0]['model'], 'armchair')
        self.assertEqual(list(models.used([m])), ['armchair'])

    def test_own_file(self):
        (self.home / 'my sofa.glb').write_bytes(block())
        self.assertEqual(models.read(self.home / 'my sofa.glb')['size'], [2000, 1000, 500])
        self.assertEqual(round(self.load(model='my sofa.glb').items[0].w), 2000)
        (self.home / 'turned.glb').write_bytes(block(dict(rotation=[0, .70710678, 0, .70710678], scale=[2, 1, 1])))
        self.assertEqual(models.read(self.home / 'turned.glb')['size'], [500, 1000, 4000])

    def test_mistakes_are_named(self):
        for text, change in (('no model "throne"', dict(model='throne')), ('was not found', dict(model='gone.glb')), ('inside the project', dict(model='../x.glb')),
                             ('a chair needs a model', dict(model=None))):
            with self.assertRaisesRegex(model.PlanError, text): self.load(**change)
        loop = block(dict(children=[0]))
        for name, data, text in (('text.glb', b'hello world', 'not a glTF'), ('short.glb', block()[:-40], 'could not be read'), ('loop.glb', loop, 'nested without end'),
                                 ('packed.glb', block(extensionsRequired=['KHR_draco_mesh_compression']), 'draco')):
            (self.home / name).write_bytes(data)
            with self.assertRaisesRegex(model.PlanError, text): self.load(model=name)

    def test_table_without_chairs(self):
        self.load(type='table', at=[2000, 3000, 3600, 3800], model=None, seats=0)


if __name__ == '__main__':
    unittest.main()

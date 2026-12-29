import base64
import io
import json
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import yaml
from PIL import Image

from drafttour import collection, model, models, places, studio, workspace

ROOT = Path(__file__).resolve().parents[1]
POUF, CACTUS = (ROOT / 'drafttour/library' / f'{n}.glb' for n in ('arc_pouf', 'arc_cactus'))


def apart(raw, stem):
    """A .glb as a .gltf with its data and its pictures in files of their own: {name: content}."""
    size = struct.unpack_from('<I', raw, 12)[0]
    g, data = json.loads(raw[20:20 + size]), raw[28 + size:]
    files = {}
    for n, image in enumerate(g.get('images', [])):
        view = g['bufferViews'][image.pop('bufferView')]
        name = f'{stem} picture {n}.' + image.pop('mimeType').split('/')[1]
        files[name] = data[view.get('byteOffset', 0):view.get('byteOffset', 0) + view['byteLength']]
        image['uri'] = 'pictures/' + name.replace(' ', '%20')                 # as a program writes it: in a folder, with %20
    g['buffers'][0]['uri'] = stem + '.bin'
    files[stem + '.bin'] = data
    files[stem + '.gltf'] = json.dumps(g).encode()
    return files


def crate(unit=1):
    """A box of 600 x 450 x 400 mm with a picture on it, as an OBJ with its material: {name: content}. unit: how many of its units are a metre."""
    w, h, d = .6 * unit, .45 * unit, .4 * unit
    corners = [(x, y, z) for x in (0, w) for y in (0, h) for z in (0, d)]
    faces = [(1, 2, 4, 3), (5, 7, 8, 6), (1, 5, 6, 2), (3, 4, 8, 7), (1, 3, 7, 5), (2, 6, 8, 4)]
    obj = ['mtllib crate.mtl', 'o crate'] + [f'v {x} {y} {z}' for x, y, z in corners] + ['vt 0 0', 'vt 1 0', 'vt 1 1', 'vt 0 1', 'usemtl wood']
    obj += ['f ' + ' '.join(f'{v}/{n + 1}' for n, v in enumerate(face)) for face in faces]
    picture = io.BytesIO()
    Image.new('RGB', (64, 64), (150, 100, 60)).save(picture, 'PNG')
    return {'crate.obj': '\n'.join(obj).encode(), 'crate.mtl': b'newmtl wood\nKd 1 1 1\nmap_Kd textures\\Crate Wood.png\n', 'Crate Wood.png': picture.getvalue()}


def PICTURE():
    png = io.BytesIO()
    Image.new('RGB', (320, 240), '#c85').save(png, 'PNG')
    return png.getvalue()


def plan_with(name, at=(3000, 2500)):
    raw = yaml.safe_load((ROOT / 'projects/_starter/plan.yaml').read_text(encoding='utf-8'))
    raw['items'] = [dict(type='box', model=name, at=list(at))]
    return yaml.safe_dump(raw, sort_keys=False)


class CollectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.library = self.base / 'library'
        self.addCleanup(setattr, models, 'SHARED', models.SHARED)
        models.SHARED = self.library

    def test_a_model_is_added_once_and_keeps_its_id(self):
        key, entry, notes = collection.add(self.library, 'Reading Pouf-2.GLB', POUF.read_bytes())
        self.assertEqual(notes, [])
        self.assertEqual((key, entry['name'], entry['group'], entry['picture']), ('reading_pouf_2', 'Reading Pouf 2', 'Studio', False))
        self.assertEqual(entry['size'], models.read(POUF)['size'])
        self.assertEqual(collection.add(self.library, 'the same file.glb', POUF.read_bytes())[0], key)       # the same file is one model
        self.assertEqual(collection.add(self.library, 'Reading Pouf-2.glb', CACTUS.read_bytes())[0], 'reading_pouf_2_2')
        self.assertEqual(collection.add(self.library, 'كرسي.glb', CACTUS.read_bytes())[0], 'reading_pouf_2_2')
        self.assertEqual(collection.edit(self.library, key, '  Wool\tpouf ', '')['name'], 'Wool pouf')
        self.assertEqual(collection.edit(self.library, key, 'Wool pouf', 'Seating')['group'], 'Seating')
        self.assertEqual(sorted(collection.catalog(self.library)), ['reading_pouf_2', 'reading_pouf_2_2'])
        self.assertEqual((self.library / 'models/reading_pouf_2.glb').read_bytes(), POUF.read_bytes())       # as it was added
        self.assertEqual(json.loads((self.library / 'library.json').read_text(encoding='utf-8'))['format'], 1)
        shape = json.loads(collection.mesh(self.library, key))
        self.assertEqual((shape['size'], len(shape['prims'])), (entry['size'], len(models.read(POUF)['prims'])))
        with self.assertRaisesRegex(collection.LibraryError, 'name'):
            collection.edit(self.library, key, ' ', 'Seating')

    def test_what_it_refuses(self):
        for name, content, says in (('chair.skp', POUF.read_bytes(), 'takes GLB, glTF, FBX, OBJ, STL, PLY and USD files'),
                                    ('chair', POUF.read_bytes(), 'takes GLB'),
                                    ('chair.glb', b'glTF' + bytes(40), 'not a glTF 2 binary file'),
                                    ('chair.glb', b'glTF' + struct.pack('<II', 2, 1 << 30) + bytes(8), 'chair.glb'),
                                    ('chair.glb', bytes(collection.MOST + 1), 'larger than 24 MB')):
            with self.subTest(says=says), self.assertRaisesRegex(collection.LibraryError, says):
                collection.add(self.library, name, content)
        self.assertFalse(self.library.exists())
        self.assertEqual(collection.catalog(self.library), {})
        key, *_ = collection.add(self.library, 'pouf.glb', POUF.read_bytes())
        for wrong in (b'not a picture', b'<svg xmlns="http://www.w3.org/2000/svg"/>'):
            with self.assertRaises(collection.LibraryError):
                collection.picture(self.library, key, wrong)
        with self.assertRaises(collection.LibraryError):
            collection.picture(self.library, 'nothing', b'')
        for wrong in ('../pouf', 'pouf/../pouf', 'Pouf', '', 'nothing'):
            self.assertIsNone(collection.file(self.library, wrong))
            with self.assertRaises(collection.LibraryError):
                collection.mesh(self.library, wrong)
        (self.library / 'library.json').write_text('{"models": [', encoding='utf-8')
        with self.assertRaisesRegex(collection.LibraryError, 'cannot be read'):
            collection.catalog(self.library)
        with self.assertRaisesRegex(collection.LibraryError, 'cannot be read'):        # and a damaged list is not written over
            collection.add(self.library, 'cactus.glb', CACTUS.read_bytes())

    def test_a_picture_is_kept_small_and_a_removed_model_is_gone(self):
        key, *_ = collection.add(self.library, 'pouf.glb', POUF.read_bytes())
        png = io.BytesIO()
        Image.new('RGBA', (320, 240), (200, 90, 60, 255)).save(png, 'PNG')                 # Safari sends PNG
        collection.picture(self.library, key, png.getvalue())
        with Image.open(self.library / 'pictures/pouf.webp') as im:
            self.assertEqual((im.format, im.size), ('WEBP', (320, 240)))
        self.assertTrue(collection.catalog(self.library)[key]['picture'])
        (self.library / 'models/pouf.glb').unlink()                                         # a file that someone took away is not offered
        self.assertEqual(collection.catalog(self.library), {})
        collection.remove(self.library, key)
        collection.remove(self.library, '../library')
        self.assertEqual(sorted(p.name for p in self.library.rglob('*') if p.is_file()), ['library.json'])

    def test_a_project_gets_its_own_copy_when_it_is_saved(self):
        key, *_ = collection.add(self.library, 'pouf.glb', POUF.read_bytes())
        shelf = places.Shelf(self.base / 'projects', None, library=self.library)
        project = shelf.own / shelf.create('First')
        name = f'models/{key}.glb'
        draft = plan_with(name)
        self.assertEqual(list(model.parse(model.read_yaml(draft), project / 'plan.yaml').items[-1].files), [name])   # before a save, from the library
        workspace.save(project, draft, workspace.version(project / 'plan.yaml'))
        self.assertEqual((project / name).read_bytes(), POUF.read_bytes())
        copy = shelf.own / shelf.create('Second', draft, project)                      # Save a copy takes it along
        self.assertEqual((copy / name).read_bytes(), POUF.read_bytes())
        fresh = shelf.own / shelf.create('Third', draft)                               # and so does a new project from a draft
        self.assertEqual((fresh / name).read_bytes(), POUF.read_bytes())
        collection.remove(self.library, key)
        models.SHARED = None                                                           # on another computer, with no library at all
        self.assertEqual(len(model.load(project / 'plan.yaml').items), 1)
        with self.assertRaisesRegex(model.PlanError, 'was not found'):
            model.parse(model.read_yaml(plan_with('models/never.glb')), project / 'plan.yaml')

    def test_a_gltf_is_packed_with_its_files(self):
        whole = models.find('armchair', None).read_bytes()
        files = apart(whole, 'Arm chair')
        self.assertGreater(len(files), 3)                                              # it has pictures
        model = files.pop('Arm chair.gltf')
        key, entry, notes = collection.add(self.library, 'Arm chair.gltf', model, {name.upper(): content for name, content in files.items()})
        before, after = models.unpack(whole), models.unpack((self.library / f'models/{key}.glb').read_bytes())
        self.assertEqual((key, entry['source'], notes), ('arm_chair', 'Arm chair.gltf', []))
        self.assertEqual((after['size'], after['triangles'], [p.get('map') for p in after['prims']]), (before['size'], before['triangles'], [p.get('map') for p in before['prims']]))
        self.assertEqual(collection.add(self.library, 'the same.gltf', model, files)[0], key)                # chosen again
        self.assertEqual(collection.add(self.library, 'the same.gltf', model, dict(files, **{'other.png': b'x'}))[0], key)     # with a picture it does not use
        self.assertEqual(collection.add(self.library, 'as one file.glb', (self.library / f'models/{key}.glb').read_bytes())[0], key)
        files.pop('Arm chair.bin')
        with self.assertRaisesRegex(collection.LibraryError, r'needs Arm chair\.bin\. Choose it together with the model'):
            collection.add(self.library, 'other.gltf', model + b' ', files)
        with self.assertRaisesRegex(collection.LibraryError, 'could not be read as a glTF'):
            collection.add(self.library, 'other.gltf', b'{"buffers": 3}', files)
        inside = json.loads(model)                                                         # everything in the one file
        inside['buffers'][0]['uri'] = 'data:application/octet-stream;base64,' + base64.b64encode(apart(whole, 'a')['a.bin']).decode()
        inside['images'] = [dict(i, uri='data:image/png;base64,' + base64.b64encode(files[i['uri'].rsplit('/', 1)[-1].replace('%20', ' ')]).decode()) for i in inside['images']]
        self.assertEqual(collection.add(self.library, 'inside.gltf', json.dumps(inside).encode())[1]['size'], before['size'])

    def test_a_model_is_made_as_wide_as_it_really_is(self):
        key, entry, _ = collection.add(self.library, 'pouf.glb', POUF.read_bytes())
        w, h, d = entry['size']
        twice = collection.resize(self.library, key, w * 2)
        self.assertEqual(twice['size'], [round(v * 2, 1) for v in (w, h, d)])
        self.assertEqual(models.read(self.library / 'models/pouf.glb')['size'], twice['size'])
        self.assertNotEqual(twice['sha256'], entry['sha256'])
        again = collection.resize(self.library, key, w)                                # and back: the file does not grow a node each time
        self.assertEqual(again['size'], entry['size'])
        raw = (self.library / 'models/pouf.glb').read_bytes()
        g = json.loads(raw[20:20 + struct.unpack_from('<I', raw, 12)[0]])
        self.assertEqual([n.get('name') for n in g['nodes']].count('DraftTour size'), 1)
        for wrong in (0, -5, 'wide', None, 1e9):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(collection.LibraryError, 'width in mm'):
                collection.resize(self.library, key, wrong)
        with self.assertRaises(collection.LibraryError):
            collection.resize(self.library, 'nothing', 500)

    def test_without_blender_other_formats_are_explained(self):
        with unittest.mock.patch.object(collection, 'blender', return_value=None):
            self.assertEqual(collection.formats(), ('.glb', '.gltf', '.obj', '.stl', '.ply'))
            with self.assertRaisesRegex(collection.LibraryError, r'crate\.fbx: FBX and USD files are converted with Blender, which is free'):
                collection.add(self.library, 'crate.fbx', b'Kaydara FBX Binary')
            self.assertEqual(collection.add(self.library, 'crate.obj', crate()['crate.obj'], crate())[1]['size'], [600, 450, 400])
            self.assertEqual(collection.add(self.library, 'pouf.glb', POUF.read_bytes())[0], 'pouf')

    def test_what_a_studio_notes_about_a_model(self):
        key = collection.add(self.library, 'pouf.glb', POUF.read_bytes())[0]
        got = collection.edit(self.library, key, 'Wool pouf', 'Seating', dict(tags='Outdoor, wool ,, outdoor', supplier=' Island Living ', price=1250.5, currency='mvr', licence='Bought\nfor client work'))
        self.assertEqual([got[f] for f in collection.NOTED], [['Outdoor', 'wool'], 'Island Living', 1250.5, 'MVR', 'Bought for client work'])
        self.assertEqual(collection.edit(self.library, key, 'Pouf', '')['tags'], ['Outdoor', 'wool'])          # the small form of the editor leaves them
        got = collection.edit(self.library, key, 'Pouf', '', dict(tags=[], price='', supplier=''))           # empty takes a note away
        self.assertEqual(sorted(set(collection.NOTED) & set(got)), ['licence'])
        self.assertNotIn('supplier', json.loads((self.library / 'library.json').read_text(encoding='utf-8'))['models'][key])
        for more, said in ((dict(price=12), 'currency'), (dict(price=12.345, currency='USD'), 'two decimals'), (dict(price=-1, currency='USD'), 'two decimals'),
                           (dict(price='12', currency='USD'), 'two decimals'), (dict(price=float('nan'), currency='USD'), 'two decimals'),
                           (dict(tags=', '.join(map(str, range(13)))), '12 tags'), (dict(colour='red'), 'Give the details'), ('tags', 'Give the details')):
            with self.assertRaisesRegex(collection.LibraryError, said, msg=more):
                collection.edit(self.library, key, 'Pouf', '', more)
        self.assertEqual(sorted(set(collection.NOTED) & set(collection.catalog(self.library)[key])), ['licence'])   # a refused change changes nothing

    def test_another_file_takes_the_place_of_a_model(self):
        key = collection.add(self.library, 'pouf.glb', POUF.read_bytes())[0]
        collection.edit(self.library, key, 'Wool pouf', 'Seating', dict(tags='wool'))
        collection.picture(self.library, key, PICTURE())
        before = collection.catalog(self.library)[key]
        same, notes = collection.replace(self.library, key, 'again.glb', POUF.read_bytes())                   # the file that is there: nothing changes
        self.assertEqual((same, notes), (before, []))
        files = apart(CACTUS.read_bytes(), 'cactus')
        got, notes = collection.replace(self.library, key, 'cactus.gltf', files.pop('cactus.gltf'), files)
        self.assertEqual((got['name'], got['group'], got['tags'], got['added'], got['source'], got['picture']), ('Wool pouf', 'Seating', ['wool'], before['added'], 'cactus.gltf', False))
        self.assertEqual((got['size'], got['triangles']), (models.read(CACTUS)['size'], models.read(CACTUS)['triangles']))
        self.assertEqual(models.read(self.library / f'models/{key}.glb')['size'], got['size'])
        self.assertEqual(json.loads(collection.mesh(self.library, key))['size'], got['size'])
        self.assertEqual(collection.add(self.library, 'pouf.glb', POUF.read_bytes())[0], 'pouf_2')            # the model it was is not in the library any more
        self.assertNotIn('source', collection.replace(self.library, key, 'pouf.glb', POUF.read_bytes())[0])   # and what it was made from goes with the file
        with self.assertRaisesRegex(collection.LibraryError, 'this is not a glTF 2 binary file'):
            collection.replace(self.library, key, 'broken.glb', b'glTF' + bytes(40))
        with self.assertRaisesRegex(collection.LibraryError, 'takes GLB, glTF'):
            collection.replace(self.library, key, 'pouf.skp', POUF.read_bytes())
        with self.assertRaisesRegex(collection.LibraryError, 'not in the studio library any more'):
            collection.replace(self.library, 'nothing', 'pouf.glb', POUF.read_bytes())
        self.assertEqual(models.read(self.library / f'models/{key}.glb')['size'], models.read(POUF)['size'])

    def test_an_obj_with_its_material_and_picture(self):
        files = crate(100)                                                             # drawn in centimetres
        key, entry, said = collection.add(self.library, 'crate.obj', files.pop('crate.obj'), files)
        self.assertEqual(entry['size'], [600, 450, 400])
        self.assertEqual((key, entry['triangles'], said), ('crate', 12, ['read as centimetres']))
        self.assertIn('map', models.read(self.library / 'models/crate.glb')['prims'][0])
        files = crate()                                                                # in metres, and its picture was not chosen
        del files['Crate Wood.png']
        key, entry, said = collection.add(self.library, 'crate.obj', files.pop('crate.obj'), files)
        self.assertEqual(entry['size'], [600, 450, 400])
        self.assertEqual((key, said), ('crate_2', ['without Crate Wood.png: choose the pictures together with the model']))
        self.assertNotIn('map', models.read(self.library / 'models/crate_2.glb')['prims'][0])
        files = crate()                                                                # chosen again, now with its picture: that is the first one
        self.assertEqual(collection.add(self.library, 'crate.obj', files['crate.obj'], dict(files, **{'crate.obj': b''}))[0], 'crate')
        self.assertEqual(collection.add(self.library, 'crate.obj', files['crate.obj'], {'crate.mtl': files['crate.mtl']})[0], 'crate_2')   # and without it, the one there is

    def test_which_unit_a_model_may_have(self):
        for longest, unit, fits in ((.6, 'metres', []), (12, 'centimetres', [('centimetres', 120), ('inches', 304.8)]), (60, 'centimetres', [('centimetres', 600), ('inches', 1524)]),
                                    (250, 'centimetres', [('millimetres', 250), ('centimetres', 2500), ('inches', 6350)]), (600, 'millimetres', [('millimetres', 600), ('centimetres', 6000)]),
                                    (3000, 'millimetres', []), (30000, 'millimetres', [])):
            size = [longest * (1000 if unit == 'metres' else collection.UNITS[unit]) * k for k in (.5, 1, .25)]
            got = collection.units(dict(size=size), [f'read as {unit}'] if unit != 'metres' else [])
            self.assertEqual([(way['unit'], round(way['longest'], 3)) for way in got], fits)
            self.assertTrue(all(abs(way['width'] * 2 - way['longest']) < 1e-6 and way['now'] == (way['unit'] == unit) for way in got))
        self.assertEqual(collection.units(dict(size=[.5, 600, 600]), ['read as centimetres']), [])      # too thin to be made smaller by its width

    def test_which_projects_use_a_model(self):
        pouf, cactus = (collection.add(self.library, f'{n}.glb', f.read_bytes())[0] for n, f in (('pouf', POUF), ('cactus', CACTUS)))
        one, two, three = (Path(workspace.create(self.base, name, plan_with('models/pouf.glb')) and self.base / name.lower()) for name in ('One', 'Two', 'Three'))
        (three / 'models/pouf.glb').unlink()                                         # named, and no copy yet: it takes the library's
        (two / 'plan.yaml').write_text(plan_with('models/elsewhere.glb'), encoding='utf-8')
        self.assertEqual(collection.used(self.library, [one, two, three, self.base / 'gone']), {pouf: [(one, True), (three, True)]})
        collection.resize(self.library, pouf, 700)
        self.assertEqual(collection.used(self.library, [one, three]), {pouf: [(one, False), (three, True)]})
        collection.renew(self.library, pouf, one)
        collection.renew(self.library, pouf, three)
        self.assertEqual(collection.used(self.library, [one, three]), {pouf: [(one, True), (three, True)]})
        self.assertEqual(models.read(three / 'models/pouf.glb')['size'][0], 700)
        with self.assertRaisesRegex(collection.LibraryError, 'not in the studio library any more'):
            collection.renew(self.library, 'nothing', one)

    def test_only_a_library_name_reaches_the_library(self):
        collection.add(self.library, 'pouf.glb', POUF.read_bytes())
        (self.library / 'secret.glb').write_bytes(POUF.read_bytes())
        for name in ('models/../secret.glb', 'models/pouf.glb/../../secret.glb', 'models/Pouf.glb', 'pouf.glb', 'models/pouf.GLB', 'models/' + 'a' * 70 + '.glb'):
            self.assertIsNone(models.shared(name), name)
        self.assertEqual(models.shared('models/pouf.glb'), self.library / 'models/pouf.glb')
        self.assertEqual(workspace.borrowed('model: models/../secret.glb', None), {})


@unittest.skipUnless(collection.blender(), 'Blender is needed to convert other formats')
class ConvertTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """The armchair of the built-in library in the other formats, written by Blender itself."""
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.made = Path(cls.folder.name)
        script = cls.made / 'make.py'
        script.write_text('''
import sys
from pathlib import Path
import bpy
from mathutils import Matrix
src, out = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
bpy.ops.object.camera_add()                                # a file may bring more than the model
bpy.ops.export_scene.fbx(filepath=out + '/chair.fbx', path_mode='COPY', embed_textures=True)
bpy.ops.wm.usd_export(filepath=out + '/chair.usdz')
for n, image in enumerate(bpy.data.images):                # and one that names its pictures where they were on this computer
    image.filepath_raw, image.file_format = out + f'/somewhere/Chair {n}.png', 'PNG'
    image.save()
bpy.ops.export_scene.fbx(filepath=out + '/linked.fbx', path_mode='ABSOLUTE', embed_textures=False)
bpy.ops.wm.ply_export(filepath=out + '/chair.ply')
for o in bpy.context.scene.objects:                        # drawn in millimetres
    if not o.parent: o.matrix_world = Matrix.Scale(1000, 4) @ o.matrix_world
bpy.ops.wm.stl_export(filepath=out + '/chair mm.stl')
''', encoding='utf-8')
        subprocess.run([collection.blender(), '-b', '--factory-startup', '-P', str(script), '--', str(models.find('armchair', None)), str(cls.made)],
                       check=True, capture_output=True, timeout=120)
        cls.chair = models.read(models.find('armchair', None))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.library = Path(folder.name) / 'library'

    def near(self, size, expected, within=2):
        for got, want in zip(size, expected):
            self.assertAlmostEqual(got, want, delta=within)

    def test_each_format_becomes_the_same_model(self):
        for name, notes, pictures in (('chair.fbx', [], True), ('chair.usdz', [], True), ('chair.ply', [], False), ('chair mm.stl', ['read as millimetres'], False)):
            with self.subTest(name=name):
                key, entry, said = collection.add(self.library, name, (self.made / name).read_bytes())
                self.near(entry['size'], self.chair['size'])
                self.assertEqual((entry['triangles'], entry['source'], said), (self.chair['triangles'], name, notes))
                shape = models.read(self.library / f'models/{key}.glb')
                self.assertEqual(any('map' in p for p in shape['prims']), pictures)
                self.assertEqual(collection.add(self.library, 'again' + Path(name).suffix, (self.made / name).read_bytes())[0], key)
        self.assertEqual(sorted(collection.catalog(self.library)), ['chair', 'chair_2', 'chair_3', 'chair_mm'])

    def test_an_fbx_finds_its_pictures_by_name(self):
        pictures = {p.name: p.read_bytes() for p in (self.made / 'somewhere').iterdir()}
        self.assertGreater(len(pictures), 1)
        (self.made / 'somewhere').rename(self.made / 'moved')                        # where the model says they are, there is nothing now
        self.addCleanup((self.made / 'moved').rename, self.made / 'somewhere')
        linked = (self.made / 'linked.fbx').read_bytes()
        self.assertLess(len(linked), len((self.made / 'chair.fbx').read_bytes()) / 2)      # the pictures are not inside
        key, entry, said = collection.add(self.library, 'linked.fbx', linked, pictures)
        self.assertEqual(said, [])
        self.assertTrue(all('map' in p for p in models.read(self.library / f'models/{key}.glb')['prims']))
        raw, said = collection.convert('linked.fbx', linked, {})
        self.assertRegex(said[0], r'^without Chair \d\.png, .*: choose the pictures together with the model$')
        self.assertFalse(any('map' in p for p in models.unpack(raw)['prims']))

    def test_a_heavy_model_is_made_lighter_and_a_bad_file_is_refused(self):
        raw, notes = collection.convert('chair.fbx', (self.made / 'chair.fbx').read_bytes(), {}, most=1000)
        shape = models.unpack(raw)
        self.assertLessEqual(shape['triangles'], 1000)
        self.assertGreater(shape['triangles'], 700)
        self.near(shape['size'], self.chair['size'], 15)                               # with fewer corners its outline moves a little
        self.assertRegex(notes[0], r'^made lighter, from 5,000 to \d+ triangles$')
        for name, content, says in (('chair.fbx', b'not a model', r'^chair\.fbx: Blender could not read it'),
                                    ('../../chair.fbx', b'not a model', r'chair\.fbx: Blender could not read it'),
                                    ('empty.obj', b'# nothing\n', r'^empty\.obj: there is nothing to show in it\.$'),
                                    ('../../chair.obj', b'v 0 0 0\n', r'chair\.obj: there is nothing to show in it')):
            with self.subTest(name=name), self.assertRaisesRegex(collection.LibraryError, says) as raised:
                collection.add(self.library, name, content, {'../outside.mtl': b'newmtl a\n', '.hidden': b''})
            self.assertNotIn(tempfile.gettempdir(), str(raised.exception))
        self.assertEqual(collection.catalog(self.library), {})


class StudioLibraryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.addCleanup(setattr, models, 'SHARED', models.SHARED)
        self.shelf = places.Shelf(self.base / 'projects', ROOT / 'projects', library=self.base / 'library')
        self.shelf.create('First')
        self.desk = studio.Desk(self.shelf, None)
        self.session = self.desk.studio('first')

    def call(self, method, path, body='', session=None, **headers):
        handler = studio.Handler.__new__(studio.Handler)
        handler.server = SimpleNamespace(desk=self.desk, host='127.0.0.1:7890')
        data = body.encode()
        handler.path = path
        handler.headers = {'Host': handler.server.host, 'Cookie': self.desk.door.cookie(handler.server.host).split(';')[0], 'Origin': 'http://' + handler.server.host,
                           'X-Studio': (session or self.session).token, 'Content-Length': str(len(data)), **headers}
        handler.rfile = io.BytesIO(data)
        handler.respond = Mock()
        getattr(handler, 'do_' + method)()
        return handler.respond.call_args.args

    def info(self, session=None):
        """What the editor's page is told about Studio."""
        page = (session or self.session).editor().decode()
        return json.loads(page.split('const DATA=', 1)[1].split(',"library":', 1)[0] + '}')['studio']

    def ask(self, session=None, **job):
        status, body, *_ = self.call('POST', '/library', json.dumps(job), session)
        return status, json.loads(body) if status == 200 else body.decode()

    def test_the_library_through_studio(self):
        self.assertEqual(models.SHARED, self.base / 'library')
        info = self.info()
        self.assertEqual((info['library'], Path(info['libraryFolder']).name), ({}, 'library'))
        data = base64.b64encode(POUF.read_bytes()).decode()
        status, got = self.ask(do='add', name='Pouf.glb', data=data)
        self.assertEqual((status, got['id'], got['entry']['name']), (200, 'pouf', 'Pouf'))
        self.assertEqual(self.ask(do='add', name='Pouf.glb', data='not base64 !')[0], 400)
        self.assertEqual(self.ask(do='add', name='Pouf.txt', data=data), (400, 'Pouf.txt: the studio library takes GLB, glTF, FBX, OBJ, STL, PLY and USD files. Export the model as one of these.'))
        self.assertEqual(self.ask(do='add', name='Pouf.gltf', data=data, files=[dict(name='a.bin', data='not base64 !')])[0], 400)
        self.assertEqual(self.info()['libraryTakes'][:2], ['glb', 'gltf'])
        self.assertEqual(self.ask(do='nothing', id='pouf')[0], 400)
        self.assertEqual(self.call('POST', '/library', json.dumps(dict(do='add', name='Pouf.glb', data=data)), **{'X-Studio': 'wrong'})[0], 403)
        self.assertEqual(self.call('POST', '/library', json.dumps(dict(do='add', name='Pouf.glb', data=data)), Origin='https://example.org')[0], 403)
        png = io.BytesIO()
        Image.new('RGB', (320, 240), '#c85').save(png, 'PNG')
        self.assertEqual(self.ask(do='picture', id='pouf', data=base64.b64encode(png.getvalue()).decode()), (200, {}))
        self.assertEqual(self.ask(do='edit', id='pouf', name='Wool pouf', group='Seating')[1]['entry']['group'], 'Seating')
        status, body, mime = self.call('GET', '/library/pouf.json')
        self.assertEqual((status, mime, json.loads(body)['size']), (200, 'application/json', got['entry']['size']))
        status, body, mime = self.call('GET', '/library/pouf.webp')
        self.assertEqual((status, mime, body[:4]), (200, 'image/webp', b'RIFF'))
        for path in ('/library/nothing.json', '/library/nothing.webp', '/library/..%2Fpouf.json', '/library/pouf.glb', '/library/library.json'):
            self.assertEqual(self.call('GET', path)[0], 404, path)
        self.assertEqual(self.call('GET', '/library/pouf.json', Host='example.org')[0], 404)
        listed = self.info()['library']['pouf']                                      # the page lists it and does not carry it
        self.assertEqual((listed['name'], listed['group'], listed['picture'], listed['triangles']), ('Wool pouf', 'Seating', True, got['entry']['triangles']))
        self.assertNotIn('"models/pouf.glb":', self.session.editor().decode())

        # placed and saved: the project has its own copy, and the page of that project carries the model as it does any used one
        draft = plan_with('models/pouf.glb')
        status, body, *_ = self.call('POST', '/save', json.dumps(dict(draft=draft, version=self.info()['version'], force=False)))
        self.assertEqual(status, 200, body)
        self.assertEqual((self.session.project / 'models/pouf.glb').read_bytes(), POUF.read_bytes())
        self.assertIn('"models/pouf.glb":', self.session.editor().decode())

        # made as wide as it really is: the list, the library's file and the copy of the project that is open follow, another project keeps its own
        self.shelf.create('Other', draft)
        other = self.shelf.own / 'other/models/pouf.glb'
        status, sized = self.ask(do='edit', id='pouf', name='Wool pouf', group='Seating', width=954)
        self.assertEqual((status, sized['entry']['size'][0]), (200, 954.0))
        self.assertEqual(models.read(self.session.project / 'models/pouf.glb')['size'], sized['entry']['size'])
        self.assertEqual(other.read_bytes(), POUF.read_bytes())
        self.assertEqual(self.ask(do='edit', id='pouf', name='Wool pouf', group='Seating', width='wide')[0], 400)
        self.assertEqual(json.loads(self.call('GET', '/library/pouf.json')[1])['size'], sized['entry']['size'])

        # an OBJ in millimetres does not say so: the page gets both sizes to ask about, and the width that the answer gives
        stool = crate(1000)
        status, got = self.ask(do='add', name='stool.obj', data=base64.b64encode(stool.pop('crate.obj')).decode(), files=[])
        self.assertEqual((status, [(w['unit'], round(w['longest']), w['now']) for w in got['units']]), (200, [('millimetres', 600, True), ('centimetres', 6000, False)]))
        for way in got['units'][::-1]:
            self.assertEqual(max(self.ask(do='edit', id='stool', name='Stool', group='Studio', width=way['width'])[1]['entry']['size']), round(way['longest']))
        self.assertEqual(self.ask(do='remove', id='stool')[0], 200)

        # a .gltf comes with the files it names
        files = apart(CACTUS.read_bytes(), 'cactus')
        gltf = files.pop('cactus.gltf')
        status, got = self.ask(do='add', name='cactus.gltf', data=base64.b64encode(gltf).decode(),
                               files=[dict(name=name, data=base64.b64encode(content).decode()) for name, content in files.items()])
        self.assertEqual((status, got['id'], got['notes'], got['entry']['size']), (200, 'cactus', [], models.read(CACTUS)['size']))
        self.assertEqual(self.ask(do='remove', id='cactus'), (200, {}))

        # removed while a plan that is not saved yet uses it: that project keeps a copy, an example is not changed
        self.shelf.create('Second')
        second = self.desk.studio('second')
        example = self.desk.studio('_starter')
        self.assertEqual(self.ask(example, do='remove', id='pouf', placed=True)[0], 400)
        self.assertTrue(collection.file(self.shelf.library, 'pouf'))
        self.assertEqual(self.ask(second, do='remove', id='pouf', placed=True), (200, {}))
        self.assertEqual(models.read(second.project / 'models/pouf.glb')['size'], sized['entry']['size'])
        self.assertEqual(collection.catalog(self.shelf.library), {})
        self.assertEqual(self.call('GET', '/library/pouf.json')[0], 404)
        self.assertEqual(self.ask(do='edit', id='pouf', name='Pouf', group='')[0], 400)
        self.assertEqual(len(model.load(self.session.project / 'plan.yaml').items), 1)       # the first project still opens

    def start(self, **job):
        """Ask as the Library screen does: with the key of the start screen, and no project."""
        status, body, *_ = self.call('POST', '/library', json.dumps(job), SimpleNamespace(token=self.desk.token))
        return status, json.loads(body) if status == 200 else body.decode()

    def shown(self):
        status, body, mime = self.call('GET', '/library/')
        self.assertEqual((status, mime), (200, 'text/html; charset=utf-8'))
        return json.loads(body.decode().split('const DATA=', 1)[1].split(';\n', 1)[0])

    def test_the_library_screen(self):
        page = self.shown()
        self.assertEqual((page['models'], page['uses'], page['error'], page['token'], page['takes'][:2]), ({}, {}, '', self.desk.token, ['glb', 'gltf']))
        self.assertIsNone(json.loads(self.desk.home().decode().split('const DATA=', 1)[1].split(';\n', 1)[0])['library'] or None)
        data = lambda file: base64.b64encode(file.read_bytes()).decode()
        status, got = self.start(do='add', name='Pouf.glb', data=data(POUF))
        self.assertEqual((status, got['id']), (200, 'pouf'))
        self.assertEqual(self.start(do='picture', id='pouf', data=base64.b64encode(PICTURE()).decode()), (200, {}))
        status, got = self.start(do='edit', id='pouf', name='Wool pouf', group='Seating', more=dict(tags='wool, round', supplier='Island Living', price=1250, currency='MVR', licence=''))
        self.assertEqual((status, got['entry']['tags'], got['entry']['price'], 'uses' in got), (200, ['wool', 'round'], 1250, False))
        self.assertEqual(self.start(do='edit', id='pouf', name='Wool pouf', group='Seating', more=dict(price=1))[0], 400)

        # two projects place it and save: each has its copy. An example and a project that does not name it are not counted
        draft = plan_with('models/pouf.glb')
        for name in ('Villa', 'Office'):
            self.shelf.create(name, draft)
        page = self.shown()
        self.assertEqual(sorted(page['uses']['pouf'], key=lambda u: u['folder']), [dict(folder=f.lower(), name=f, same=True) for f in ('Office', 'Villa')])
        shown = page['models']['pouf']
        self.assertEqual((shown['name'], shown['supplier'], shown['picture'], shown['bytes'], 'sha256' in shown), ('Wool pouf', 'Island Living', True, POUF.stat().st_size, False))
        self.assertEqual(json.loads(self.desk.home().decode().split('const DATA=', 1)[1].split(';\n', 1)[0])['library'], 1)

        # made as wide as it really is from here: no project is open, so every copy is an earlier version until its project takes the new one
        status, got = self.start(do='edit', id='pouf', name='Wool pouf', group='Seating', width=700)
        self.assertEqual((status, got['entry']['size'][0], got['entry']['tags'], {u['folder']: u['same'] for u in got['uses']}), (200, 700.0, ['wool', 'round'], dict(office=False, villa=False)))
        status, got = self.start(do='renew', id='pouf', project='villa')
        self.assertEqual((status, {u['folder']: u['same'] for u in got['uses']}), (200, dict(office=False, villa=True)))
        self.assertEqual(models.read(self.shelf.own / 'villa/models/pouf.glb')['size'][0], 700)
        self.assertEqual((self.shelf.own / 'office/models/pouf.glb').read_bytes(), POUF.read_bytes())
        for project in ('first', '_starter', 'nothing', '../villa', ''):               # it does not use the model, is an example, or is not there
            self.assertEqual(self.start(do='renew', id='pouf', project=project)[0], 400, project)
        self.assertEqual(self.start(do='renew', id='nothing', project='villa')[0], 400)
        self.assertEqual(self.ask(do='renew', id='pouf', project='office'), (400, 'Unknown library request.'))     # only the Library screen names another project

        # another file in its place: the picture goes, the notes stay, and both projects keep what they have
        status, got = self.start(do='replace', id='pouf', name='cactus.glb', data=data(CACTUS))
        self.assertEqual((status, got['notes'], got['entry']['name'], got['entry']['picture'], got['entry']['size']), (200, [], 'Wool pouf', False, models.read(CACTUS)['size']))
        self.assertEqual({u['folder']: u['same'] for u in got['uses']}, dict(office=False, villa=False))
        self.assertEqual(self.call('GET', '/library/pouf.webp')[0], 404)
        self.assertEqual(self.start(do='replace', id='pouf', name='broken.glb', data=base64.b64encode(b'glTF' + bytes(40)).decode())[0], 400)
        self.assertEqual(self.start(do='replace', id='nothing', name='cactus.glb', data=data(CACTUS))[0], 400)

        # removed while a plan names it and has no copy: that project gets one first
        (self.shelf.own / 'office/models/pouf.glb').unlink()
        self.assertEqual(self.start(do='remove', id='pouf'), (200, {}))
        self.assertEqual(models.read(self.shelf.own / 'office/models/pouf.glb')['size'], models.read(CACTUS)['size'])
        self.assertEqual(models.read(self.shelf.own / 'villa/models/pouf.glb')['size'][0], 700)
        self.assertEqual((self.shown()['models'], self.shown()['uses']), ({}, {}))
        for name in ('villa', 'office'):
            self.assertEqual(len(model.load(self.shelf.own / name / 'plan.yaml').items), 1)

        # only this server's own pages may ask, and only with a key
        job = json.dumps(dict(do='add', name='Pouf.glb', data=data(POUF)))
        self.assertEqual(self.call('POST', '/library', job, SimpleNamespace(token='wrong'))[0], 403)
        self.assertEqual(self.call('POST', '/library', job, SimpleNamespace(token=self.desk.token), Origin='https://example.org')[0], 403)
        self.assertEqual(self.call('GET', '/library/', Host='example.org')[0], 404)
        self.assertEqual(self.call('GET', '/library')[0], 404)

    def test_a_list_that_cannot_be_read_is_said_and_not_replaced(self):
        self.shelf.library.mkdir()
        (self.shelf.library / 'library.json').write_text('[]', encoding='utf-8')
        info = self.info()
        self.assertEqual(info['library'], {})
        self.assertIn('The list of the studio library cannot be read', info['libraryError'])
        status, said = self.ask(do='add', name='Pouf.glb', data=base64.b64encode(POUF.read_bytes()).decode())
        self.assertEqual(status, 400)
        self.assertIn('cannot be read', said)
        page = self.shown()
        self.assertEqual(page['models'], {})
        self.assertIn('The list of the studio library cannot be read', page['error'])
        self.assertEqual(self.start(do='add', name='Pouf.glb', data=base64.b64encode(POUF.read_bytes()).decode())[0], 400)
        self.assertEqual((self.shelf.library / 'library.json').read_text(encoding='utf-8'), '[]')

    def test_where_the_library_is(self):
        with unittest.mock.patch.dict('os.environ', DRAFTTOUR_HOME=str(self.base / 'data')):
            self.assertEqual(places.Shelf.usual().library, (self.base / 'data').resolve() / 'library')
        self.assertEqual(places.Shelf(self.base / 'p').library, self.base / 'p/.library')


if __name__ == '__main__':
    unittest.main()

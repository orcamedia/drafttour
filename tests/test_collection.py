import base64
import io
import json
import struct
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
        key, entry = collection.add(self.library, 'Reading Pouf-2.GLB', POUF.read_bytes())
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
        for name, content, says in (('chair.fbx', POUF.read_bytes(), 'takes .glb files'),
                                    ('chair.glb', b'glTF' + bytes(40), 'not a glTF 2 binary file'),
                                    ('chair.glb', b'glTF' + struct.pack('<II', 2, 1 << 30) + bytes(8), 'chair.glb'),
                                    ('chair.glb', bytes(collection.MOST + 1), 'larger than 24 MB')):
            with self.subTest(says=says), self.assertRaisesRegex(collection.LibraryError, says):
                collection.add(self.library, name, content)
        self.assertFalse(self.library.exists())
        self.assertEqual(collection.catalog(self.library), {})
        key, _ = collection.add(self.library, 'pouf.glb', POUF.read_bytes())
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
        key, _ = collection.add(self.library, 'pouf.glb', POUF.read_bytes())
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
        key, _ = collection.add(self.library, 'pouf.glb', POUF.read_bytes())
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

    def test_only_a_library_name_reaches_the_library(self):
        collection.add(self.library, 'pouf.glb', POUF.read_bytes())
        (self.library / 'secret.glb').write_bytes(POUF.read_bytes())
        for name in ('models/../secret.glb', 'models/pouf.glb/../../secret.glb', 'models/Pouf.glb', 'pouf.glb', 'models/pouf.GLB', 'models/' + 'a' * 70 + '.glb'):
            self.assertIsNone(models.shared(name), name)
        self.assertEqual(models.shared('models/pouf.glb'), self.library / 'models/pouf.glb')
        self.assertEqual(workspace.borrowed('model: models/../secret.glb', None), {})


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
        handler.headers = {'Host': handler.server.host, 'Origin': 'http://' + handler.server.host,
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
        self.assertEqual(self.ask(do='add', name='Pouf.txt', data=data), (400, 'The studio library takes .glb files. Export one .glb file with everything inside.'))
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

        # removed while a plan that is not saved yet uses it: that project keeps a copy, an example is not changed
        self.shelf.create('Second')
        second = self.desk.studio('second')
        example = self.desk.studio('_starter')
        self.assertEqual(self.ask(example, do='remove', id='pouf', placed=True)[0], 400)
        self.assertTrue(collection.file(self.shelf.library, 'pouf'))
        self.assertEqual(self.ask(second, do='remove', id='pouf', placed=True), (200, {}))
        self.assertEqual((second.project / 'models/pouf.glb').read_bytes(), POUF.read_bytes())
        self.assertEqual(collection.catalog(self.shelf.library), {})
        self.assertEqual(self.call('GET', '/library/pouf.json')[0], 404)
        self.assertEqual(self.ask(do='edit', id='pouf', name='Pouf', group='')[0], 400)
        self.assertEqual(len(model.load(self.session.project / 'plan.yaml').items), 1)       # the first project still opens

    def test_a_list_that_cannot_be_read_is_said_and_not_replaced(self):
        self.shelf.library.mkdir()
        (self.shelf.library / 'library.json').write_text('[]', encoding='utf-8')
        info = self.info()
        self.assertEqual(info['library'], {})
        self.assertIn('The list of the studio library cannot be read', info['libraryError'])
        status, said = self.ask(do='add', name='Pouf.glb', data=base64.b64encode(POUF.read_bytes()).decode())
        self.assertEqual(status, 400)
        self.assertIn('cannot be read', said)
        self.assertEqual((self.shelf.library / 'library.json').read_text(encoding='utf-8'), '[]')

    def test_where_the_library_is(self):
        with unittest.mock.patch.dict('os.environ', DRAFTTOUR_HOME=str(self.base / 'data')):
            self.assertEqual(places.Shelf.usual().library, (self.base / 'data').resolve() / 'library')
        self.assertEqual(places.Shelf(self.base / 'p').library, self.base / 'p/.library')


if __name__ == '__main__':
    unittest.main()

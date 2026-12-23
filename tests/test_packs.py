"""Collections of models that are kept once on this computer."""
import functools
import hashlib
import http.server
import json
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import yaml

from drafttour import editor, model, models, packs, places, studio

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / 'projects/_starter/plan.yaml'
CHAIR, VASE = (models.HERE / 'base_unit.glb').read_bytes(), (models.HERE / 'drawer_unit.glb').read_bytes()      # two of our own, which are always in the source


class Pins(unittest.TestCase):
    def test_they_fit_the_catalogue(self):
        pins = json.loads(packs.PINS.read_text(encoding='utf-8'))
        for collection in pins.values():
            self.assertRegex(collection['from'], r'^https://raw\.githubusercontent\.com/drafttour/drafttour-assets/[0-9a-f]{40}/[a-z0-9-]+$')    # one exact version
        self.assertEqual(set(packs.known()), {name for name, entry in models.LIBRARY.items() if entry['by'] != 'DraftTour'})
        for name, (_, _, _, entry) in packs.known().items():
            self.assertEqual(set(entry), {'bytes', 'sha256', 'size'}, name)
            self.assertTrue(len(entry['size']) == 3 and all(type(v) in (int, float) and v > 0 for v in entry['size']), name)

    def test_the_source_has_none_of_them(self):
        tracked = subprocess.run(['git', 'ls-files', 'drafttour/library'], cwd=ROOT, capture_output=True, text=True, encoding='utf-8').stdout.split()
        self.assertFalse({Path(name).stem for name in tracked if name.endswith('.glb')} & set(packs.known()))

    def test_they_are_on_this_computer(self):
        missing = [name for name in packs.known() if isinstance(models.find(name, None), dict)]         # asking takes them, once
        self.assertEqual(missing, [], 'The tests need these models: run python -m drafttour.packs with a connection')
        for name, (_, _, _, entry) in packs.known().items():
            file = models.find(name, None)
            self.assertEqual((file.stat().st_size, hashlib.sha256(file.read_bytes()).hexdigest()), (entry['bytes'], entry['sha256']), name)

    def test_an_address_has_to_prove_who_it_is(self):
        trusted = packs._trusted()
        self.assertEqual((trusted.verify_mode, trusted.check_hostname), (ssl.CERT_REQUIRED, True))

    def test_the_command_explains_itself(self):
        done = subprocess.run([sys.executable, '-m', 'drafttour.packs', 'something'], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(done.returncode, 1)
        self.assertIn('--into FOLDER', done.stderr)


class Kept(unittest.TestCase):
    """Two models of a collection that are not in the source: kept_chair and kept_vase, served by this computer."""

    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.top = Path(d.name).resolve()
        self.served = self.top / 'served/test/models'; self.served.mkdir(parents=True)
        (self.served / 'kept_chair.glb').write_bytes(CHAIR); (self.served / 'kept_vase.glb').write_bytes(VASE)
        self.asked = []

        class Answer(http.server.SimpleHTTPRequestHandler):
            def do_GET(handler):
                self.asked.append(handler.path)
                super().do_GET()

            def log_message(handler, *a):
                pass
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Answer, directory=str(self.top / 'served')))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.stop)
        entry = lambda content, size: dict(bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), size=size)
        pins = dict(test={'name': 'Test Collection', 'from': f'http://127.0.0.1:{self.server.server_port}/test',
                          'models': dict(kept_chair=entry(CHAIR, [450, 900, 520]), kept_vase=entry(VASE, [200, 400, 200]))})
        (self.top / 'collections.json').write_text(json.dumps(pins), encoding='utf-8')
        more = dict(kept_chair=dict(type='chair', group='Dining', source='x', by='Someone'), kept_vase=dict(type='decor', group='Decor', source='y', by='Someone', rests=True))
        ours = {name: entry for name, entry in models.LIBRARY.items() if entry['by'] == 'DraftTour'}      # in this catalogue the two are the only ones of a collection
        for patch in (mock.patch.object(packs, 'PINS', self.top / 'collections.json'), mock.patch.object(packs, 'SECURE', ('https://', 'http://127.0.0.1:')),
                      mock.patch.object(packs, 'TRIED', None), mock.patch.dict(models.LIBRARY, {**ours, **more}, clear=True),
                      mock.patch.dict('os.environ', DRAFTTOUR_COLLECTIONS=str(self.top / 'kept'), DRAFTTOUR_OFF='')):
            patch.start(); self.addCleanup(patch.stop)
        self.fresh(); self.addCleanup(self.fresh)
        self.said = []
        said = mock.patch('builtins.print', lambda *a, **k: self.said.append(' '.join(map(str, a))) if k.get('file') is sys.stderr else None)
        said.start(); self.addCleanup(said.stop)
        self.home = self.top / 'house'; self.home.mkdir()

    def fresh(self):
        packs.known.cache_clear(); models.stand_in.cache_clear()

    def stop(self):
        self.server.shutdown(); self.server.server_close()

    def again(self):
        """As if the program had been started again."""
        packs.TRIED = None

    def plan(self, **item):
        raw = yaml.safe_load(STARTER.read_text(encoding='utf-8'))
        raw['items'] = [dict(type='chair', at=[2500, 3500], model='kept_chair') | item]
        (self.home / 'plan.yaml').write_text(yaml.safe_dump(raw, sort_keys=False), encoding='utf-8')
        return model.load(self.home / 'plan.yaml')

    def test_a_model_is_taken_once_and_found_by_every_project(self):
        found = models.find('kept_chair', self.home)
        self.assertEqual(found, self.top / 'kept/test/models/kept_chair.glb')
        self.assertEqual(found.read_bytes(), CHAIR)
        self.assertEqual(sorted(self.asked), ['/test/models/kept_chair.glb', '/test/models/kept_vase.glb'])        # everything that was missing, in one go
        self.assertRegex(self.said[0], r'^Getting 2 models of Test Collection, once \(0 MB\)\. They are kept in .*kept$')
        self.assertEqual(models.read(found), models.read(models.HERE / 'base_unit.glb'))
        self.again()
        self.assertEqual(models.find('kept_vase', self.top / 'another house'), self.top / 'kept/test/models/kept_vase.glb')
        self.assertEqual(len(self.asked), 2)               # nothing is asked for twice
        m = self.plan()
        self.assertEqual(m.warnings, [])
        self.assertEqual(m.items[0].files, {'kept_chair': found})
        self.assertEqual([p.name for p in self.home.iterdir()], ['plan.yaml'])          # and the project has no copy of it

    def test_studio_takes_them_when_it_starts(self):
        packs.prepare()
        self.assertEqual(sorted(p.name for p in (self.top / 'kept/test/models').iterdir()), ['kept_chair.glb', 'kept_vase.glb'])
        packs.prepare(); models.find('kept_chair', self.home)
        self.assertEqual(len(self.asked), 2)
        began = threading.Event()
        with mock.patch.object(packs, 'prepare', began.set), mock.patch.object(studio, 'until_stopped'), mock.patch('webbrowser.open'):
            studio.run(places.Shelf(self.top / 'projects', None), None)
            self.assertTrue(began.wait(10))                # beside the start, which does not wait for it

    def test_a_file_that_is_not_the_known_one_is_refused(self):
        for wrong in (CHAIR[:-1] + bytes([CHAIR[-1] ^ 1]), CHAIR + b' ', CHAIR[:100], b''):
            (self.served / 'kept_chair.glb').write_bytes(wrong)
            with self.assertRaisesRegex(packs.Unreachable, r'kept_chair\.glb is not the file that this version of DraftTour knows'):
                packs.fetch()
            self.assertFalse((self.top / 'kept/test/models/kept_chair.glb').exists())
        self.assertLessEqual({p.name for p in (self.top / 'kept').rglob('*') if p.is_file()}, {'kept_vase.glb'})    # no half-written file is left either
        found = models.find('kept_chair', self.home)
        self.assertEqual((found['missing'], found['size'], found['triangles']), ('Test Collection', [450.0, 900.0, 520.0], 12))
        self.assertRegex(self.said[-1], r'^1 models of Test Collection are not on this computer, and could not be taken: .*kept_chair\.glb is not the file')

    def test_a_kept_file_that_was_changed_is_not_used(self):
        kept = models.find('kept_chair', self.home)
        kept.write_bytes(CHAIR[:-1] + bytes([CHAIR[-1] ^ 1]))
        self.assertIsNone(packs.file('kept_chair'))
        self.assertEqual(models.find('kept_chair', self.home)['missing'], 'Test Collection')        # this run has had its try
        self.again()
        self.assertEqual(models.find('kept_chair', self.home).read_bytes(), CHAIR)      # the next one takes it anew
        self.assertEqual(self.asked.count('/test/models/kept_chair.glb'), 2)

    def test_without_a_connection_a_box_stands_in_and_the_plan_says_so(self):
        self.stop()
        with mock.patch.object(packs, '_get', wraps=packs._get) as get:
            m = self.plan()
            self.assertEqual(m.warnings, ['kept_chair is not on this computer yet, so a plain box stands in its place. It belongs to Test Collection, '
                                          'which DraftTour downloads once, the next time it starts with a connection'])
            item = m.items[0]
            self.assertEqual([item.at[2] - item.at[0], item.at[3] - item.at[1]], [450, 520])        # the place it will have when the model is here
            self.assertEqual(models.used([m])['kept_chair']['triangles'], 12)
            asked = get.call_count
            self.assertIn(asked, (1, 2))                   # the second is not asked for if the first has failed by then
            for _ in range(3):
                self.plan(); models.find('kept_vase', self.home)
            self.assertEqual(get.call_count, asked)        # one try in a run, however often a model is asked for
        self.assertEqual(len([line for line in self.said if 'could not be taken' in line]), 1)
        self.assertTrue(self.said[-1].endswith('DraftTour tries again when it starts the next time.'))
        self.assertFalse((self.top / 'kept').exists())

    def test_units_in_a_row(self):
        self.stop()
        raw = yaml.safe_load(STARTER.read_text(encoding='utf-8'))
        raw['items'] = [dict(type='kitchen', at=[1000, 1000, 2050, 1600], model=['base_unit', 'kept_chair']), dict(type='decor', at=[3000, 3000], model='kept_vase'),
                        dict(type='chair', at=[2500, 3500], model='kept_chair')]
        m = model.parse(raw, self.home / 'plan.yaml')
        self.assertEqual(len(m.warnings), 1, m.warnings)   # one line for the floor, however many pieces
        self.assertRegex(m.warnings[0], '^kept_chair, kept_vase are not on this computer yet, so a plain box stands in their place. They belong to Test Collection,')

    def test_downloading_can_be_switched_off(self):
        with mock.patch.dict('os.environ', DRAFTTOUR_OFF='light, download'):
            self.assertEqual(models.find('kept_chair', self.home)['missing'], 'Test Collection')
            with self.assertRaisesRegex(packs.Unreachable, 'switched off with DRAFTTOUR_OFF'):
                packs.fetch()
        self.assertEqual(self.asked, [])
        self.assertEqual(self.said, ['2 models of Test Collection are not on this computer, and could not be taken: downloading is switched off with DRAFTTOUR_OFF. '
                                     'A plain box stands in for each of them.'])

    def test_only_a_secure_address_is_asked(self):
        with mock.patch.object(packs, 'SECURE', ('https://',)), self.assertRaisesRegex(packs.Unreachable, 'is not a secure address'):
            packs.fetch()
        self.assertEqual(self.asked, [])

    def test_an_app_is_built_with_the_models_inside(self):
        inside = self.top / 'app/library'
        self.assertEqual(packs.fetch(inside), 2)
        self.assertEqual({p.name: p.read_bytes() for p in inside.iterdir()}, {'kept_chair.glb': CHAIR, 'kept_vase.glb': VASE})
        self.assertFalse((self.top / 'kept').exists())     # nothing else is touched
        self.assertEqual(packs.fetch(inside), 0)
        self.assertEqual(len(self.asked), 2)
        with mock.patch.object(models, 'HERE', inside), mock.patch.object(packs, 'HERE', inside):       # and the app finds them there, asking nobody
            self.again()
            self.assertEqual(models.find('kept_chair', self.home), inside / 'kept_chair.glb')
            self.assertEqual(packs.fetch(), 0)
            self.assertEqual(packs.fetch(self.top / 'another app'), 2)                  # from this computer
        self.assertEqual(len(self.asked), 2)

    def test_the_editor_keeps_every_name_and_shows_the_boxes(self):
        self.stop()
        editor.write(self.plan(), self.top / 'editor.html')
        page = (self.top / 'editor.html').read_text(encoding='utf-8')
        catalog = json.loads(re.search(r'"catalog": (\{.*?\}\}), "', page)[1])
        self.assertLessEqual({'kept_chair', 'kept_vase', 'base_unit'}, set(catalog))       # what its room presets and lists name is all there
        self.assertIn('"kept_chair":{"size":[450.0,900.0,520.0],"triangles":12', page)
        self.assertIn('"kept_vase":{"size":[200.0,400.0,200.0],"triangles":12', page)


if __name__ == '__main__':
    unittest.main()

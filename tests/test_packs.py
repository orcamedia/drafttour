"""Collections of models that are kept once on this computer."""
import functools
import hashlib
import http.server
import json
import os
import re
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import yaml

from drafttour import editor, layoutcheck, model, models, packs, places, studio, symbols, web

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
        packs.known.cache_clear(); packs.with_drafttour.cache_clear(); models._stand_in.cache_clear()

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
        later = kept.stat().st_mtime_ns + 10 ** 9; os.utime(kept, ns=(later, later))        # the clock of Windows can give both writes the same time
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
                                          'which DraftTour downloads once, the next time it has a connection'])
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

    def test_a_busy_server_is_asked_again(self):
        """GitHub now and then answers 429 or 503. Two more tries, and an answer that will not change is not asked for again."""
        def ask(*codes):
            left = list(codes)
            def answer(address, most):
                if left: raise packs.urllib.error.HTTPError(address, left.pop(0), '', {}, None)
                return b'model'
            with mock.patch.object(packs, '_ask', side_effect=answer) as asked, mock.patch.object(packs.time, 'sleep') as slept, mock.patch.object(packs, 'off', return_value=False):
                try: got = packs._get('https://example.org/a.glb', 9)
                except packs.Unreachable as error: got = type(error).__name__, str(error)
                return got, asked.call_count, [c.args[0] for c in slept.call_args_list]
        self.assertEqual(ask(503, 429), (b'model', 3, [2, 6]))
        self.assertEqual(ask(503, 503, 503), (('Busy', 'https://example.org/a.glb answers 503'), 3, [2, 6]))
        self.assertEqual(ask(404), (('Missing', 'https://example.org/a.glb answers 404'), 1, []))
        self.assertEqual(ask(403)[1:], (1, []))

    def test_the_command_waits_for_a_busy_server(self):
        for answers, waits in (([packs.Busy('busy'), packs.Busy('busy'), 7], [15, 30]), ([packs.Busy('busy')] * 5, [15, 30, 60, 120]), ([packs.Unreachable('no connection')], [])):
            with mock.patch.object(packs, 'fetch', side_effect=answers) as tried, mock.patch.object(packs.time, 'sleep') as slept:
                if answers[-1] == 7: self.assertEqual(packs.insist(), 7)
                else: self.assertRaises(packs.Unreachable, packs.insist)
            self.assertEqual([c.args[0] for c in slept.call_args_list], waits)
            self.assertEqual(tried.call_count, len(answers))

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


class Offered(unittest.TestCase):
    """A collection that an address offers: "kit", with a stool and a shelf that hangs on the wall. A plan names them kit/stool
    and kit/shelf."""
    WEBP = b'RIFF' + struct.pack('<I', 4) + b'WEBP'

    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.top = Path(d.name).resolve()
        self.served = self.top / 'served'
        self.offer(stool=CHAIR, shelf=VASE)
        self.asked = []

        class Answer(http.server.SimpleHTTPRequestHandler):
            def do_GET(handler):
                self.asked.append(handler.path)
                super().do_GET()

            def log_message(handler, *a):
                pass
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Answer, directory=str(self.served)))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.stop)
        given = dict(given={'name': 'Given', 'from': 'https://example.invalid/given', 'models': {}})       # one that comes with DraftTour, with nothing in it
        (self.top / 'pins.json').write_text(json.dumps(given), encoding='utf-8')
        ours = {name: entry for name, entry in models.LIBRARY.items() if entry['by'] == 'DraftTour'}      # so that no other collection is asked for
        for patch in (mock.patch.object(packs, 'PINS', self.top / 'pins.json'), mock.patch.object(packs, 'SECURE', ('https://', 'http://127.0.0.1:')),
                      mock.patch.dict(models.LIBRARY, ours, clear=True),
                      mock.patch.dict('os.environ', DRAFTTOUR_COLLECTIONS=str(self.top / 'kept'), DRAFTTOUR_ASSETS=f'http://127.0.0.1:{self.server.server_port}', DRAFTTOUR_OFF='')):
            patch.start(); self.addCleanup(patch.stop)
        self.fresh(); self.addCleanup(self.fresh)
        self.said = []
        said = mock.patch('builtins.print', lambda *a, **k: self.said.append(' '.join(map(str, a))) if k.get('file') is sys.stderr else None)
        said.start(); self.addCleanup(said.stop)
        self.home = self.top / 'house'; self.home.mkdir()
        self.kept = self.top / 'kept/kit'

    def offer(self, **files):
        """Lay the address out as the assets repository is, with these models in the collection "kit"."""
        kit = self.served / 'kit'
        (kit / 'models').mkdir(parents=True, exist_ok=True); (kit / 'pictures').mkdir(exist_ok=True)
        listed = {}
        for key, content in files.items():
            (kit / 'models' / f'{key}.glb').write_bytes(content); (kit / 'pictures' / f'{key}.webp').write_bytes(self.WEBP)
            listed[key] = dict(name=key.capitalize(), group='Seating' if key == 'stool' else 'Storage', type='chair' if key == 'stool' else 'shelf', size=models.unpack(content)['size'],
                               triangles=models.unpack(content)['triangles'], bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), licence='CC0 1.0', source=key, by='Someone',
                               **(dict(hangs=1400) if key == 'shelf' else {}))
        (kit / 'preview.webp').write_bytes(self.WEBP)
        (kit / 'library.json').write_text(json.dumps(dict(format=1, name='Kit', about='Two models', licence='CC0 1.0', models=listed)), encoding='utf-8')
        (self.served / 'collections.json').write_text(json.dumps(dict(format=1, collections=dict(kit=dict(name='Kit', about='Two models', licence='CC0 1.0', models=len(listed),
                                                                                                         bytes=sum(m['bytes'] for m in listed.values()))))), encoding='utf-8')

    def say(self, key, **more):
        """Let the list of the collection say more about one of its models."""
        file = self.served / 'kit/library.json'
        said = json.loads(file.read_text(encoding='utf-8')); said['models'][key].update(more)
        file.write_text(json.dumps(said), encoding='utf-8')

    def fresh(self):
        packs.known.cache_clear(); packs.with_drafttour.cache_clear(); packs._described.cache_clear(); models._stand_in.cache_clear()
        for kept in packs.ASKED, packs.MISSED, packs.TAKING:
            kept.clear()

    def stop(self):
        self.server.shutdown(); self.server.server_close()

    def plan(self, *named):
        raw = yaml.safe_load(STARTER.read_text(encoding='utf-8'))
        raw['items'] = [dict(type='chair', at=[2000 + 700 * n, 3500], model=name) for n, name in enumerate(named or ['kit/stool'])]
        (self.home / 'plan.yaml').write_text(yaml.safe_dump(raw, sort_keys=False), encoding='utf-8')
        return model.load(self.home / 'plan.yaml')

    def files(self):
        return sorted(p.relative_to(self.kept).as_posix() for p in self.kept.rglob('*') if p.is_file()) if self.kept.exists() else []

    def test_the_list_says_what_is_offered_and_what_is_here(self):
        told = packs.state()
        self.assertEqual((told['error'], told['source']), ('', os.environ['DRAFTTOUR_ASSETS']))
        self.assertEqual(told['collections'], [dict(id='kit', name='Kit', about='Two models', licence='CC0 1.0', models=2, bytes=len(CHAIR) + len(VASE), here=0, kept=0, comes=False,
                                                    offered=True, taking=None)])
        packs.state()
        self.assertEqual(self.asked, ['/collections.json'])                # the address is asked once, and nothing is taken yet
        self.assertEqual(packs.shown(), {})
        self.assertFalse((self.top / 'kept').exists())

    def test_a_collection_is_downloaded_once_and_only_named_in_a_plan(self):
        done = packs.download('kit')
        self.assertEqual(done, dict(done=2, of=2, error='', over=True))
        self.assertEqual(self.files(), ['library.json', 'models/shelf.glb', 'models/stool.glb', 'pictures/shelf.webp', 'pictures/stool.webp', 'preview.webp'])
        self.assertEqual((self.kept / 'models/stool.glb').read_bytes(), CHAIR)
        told = packs.state()['collections'][0]
        self.assertEqual((told['here'], told['kept'], told['models']), (2, len(CHAIR) + len(VASE), 2))
        self.assertEqual(packs.shown()['kit/shelf'], dict(name='Shelf', group='Storage', size=models.unpack(VASE)['size'], triangles=models.unpack(VASE)['triangles'], hangs=1400,
                                                          type='shelf', style='Kit', collection='kit', picture=True))
        before = len(self.asked)
        m = self.plan('kit/stool', 'kit/shelf')
        self.assertEqual(m.warnings, [])
        self.assertEqual([i.files for i in m.items], [{'kit/stool': self.kept / 'models/stool.glb'}, {'kit/shelf': self.kept / 'models/shelf.glb'}])
        self.assertEqual(m.items[1].opts['above_floor'], 1400)             # it hangs where its collection says
        self.assertEqual(models.read(m.items[0].files['kit/stool']), models.read(models.HERE / 'base_unit.glb'))
        self.assertEqual([p.name for p in self.home.iterdir()], ['plan.yaml'])          # the project has no copy
        self.assertEqual(len(self.asked), before)                          # and a plan asks nobody for what is here
        packs.download('kit')
        self.assertEqual(sorted(self.asked[before:]), ['/kit/library.json'])            # no model is taken twice

    def test_visitors_walk_around_the_posts_of_a_piece(self):
        """A parasol has a pole, and the rest of it is overhead. The build and the editor put the pole in the same place, however the piece is turned."""
        self.offer(stool=CHAIR, shelf=VASE)
        wide, _, deep = models.unpack(CHAIR)['size']; self.say('stool', type='decor', posts=[[wide / 4, deep / 2 - 20, 40]])
        self.say('shelf', type='decor', posts=[[9e4, 0, 40]])                   # beside the piece itself: left out
        packs.download('kit')
        self.assertIn('posts', packs.shown()['kit/stool']); self.assertNotIn('posts', packs.shown()['kit/shelf'])
        self.plan('kit/stool', 'kit/shelf'); file = self.home / 'plan.yaml'; file.write_text(file.read_text(encoding='utf-8').replace('type: chair', 'type: decor'), encoding='utf-8')
        m = model.load(file); one, other = m.items
        self.assertEqual((one.solid, len(model.posts(one)), model.posts(other)), (False, 1, []))
        self.assertLess(model.posts(one)[0].difference(m.blocks).area, 1)
        one.through = True; self.assertEqual(model.posts(one), []); one.through = False
        walk = (Path(model.__file__).parent / 'editor/walk.js').read_text(encoding='utf-8'); code = walk[walk.index('function postsOf'):walk.index('function canStand')]
        turns, spots = [(face, angle) for face in ('down', 'right', 'up', 'left') for angle in (0, 25)], []
        for face, angle in turns:
            one.turn, one.angle, one.w, one.l, one.x, one.d = model.TURN[face], angle, wide * 2, deep * 1.5, 3000, 2000
            p = model.posts(one)[0]; spots.append([p.centroid.x, p.centroid.y])
        size = lambda face: [deep * 1.5, wide * 2] if face in ('left', 'right') else [wide * 2, deep * 1.5]
        calls = [[dict(model='kit/stool', face=face, angle=angle), 3000, 2000, *size(face)] for face, angle in turns]
        said = json.loads(subprocess.run(['node', '-e', f"const DATA={json.dumps(dict(catalog={'kit/stool': packs.shown()['kit/stool']}))};{code};console.log(JSON.stringify({json.dumps(calls)}.map(c=>postsOf(...c)[0])))"],
                                         capture_output=True, text=True, encoding='utf-8', check=True).stdout)
        for want, ring in zip(spots, said):
            for k in (0, 1): self.assertAlmostEqual(sum(p[k] for p in ring) / len(ring), want[k], delta=1)

    def test_visitors_walk_under_a_tree(self):
        """A tree is a plant whose list says where its trunk stands. Only that is in the way: of a plant without one, all of it is."""
        self.offer(stool=CHAIR, bush=CHAIR)
        wide, _, deep = models.unpack(CHAIR)['size']; self.say('stool', type='plant', posts=[[wide / 4, 0, 30]]); self.say('bush', type='plant')
        packs.download('kit'); self.plan('kit/stool', 'kit/bush'); file = self.home / 'plan.yaml'; file.write_text(re.sub('type: (chair|shelf)', 'type: plant', file.read_text(encoding='utf-8')), encoding='utf-8')
        m = model.load(file); tree, bush = m.items; [trunk] = model.posts(tree)
        self.assertEqual((tree.type, tree.solid, bush.type, bush.solid), ('plant', False, 'plant', True))
        self.assertLess(trunk.difference(m.blocks).area, 1); self.assertAlmostEqual(tree.area.intersection(m.blocks).area, trunk.area, delta=1)
        solid = layoutcheck.Floor(m).solid; self.assertAlmostEqual(tree.area.intersection(solid).area, trunk.area, delta=1); self.assertLess(bush.area.difference(solid).area, 1)
        walk = (Path(model.__file__).parent / 'editor/walk.js').read_text(encoding='utf-8'); line = next(s for s in walk.splitlines() if s.startswith('const hasTrunk'))
        ask = "[['plant','kit/stool'],['plant','kit/bush'],['chair','kit/stool'],['plant']].map(([type,model])=>hasTrunk({type,model}))"
        said = subprocess.run(['node', '-e', f'const DATA={json.dumps(dict(catalog=packs.shown()))};{line}\nconsole.log(JSON.stringify({ask}))'], capture_output=True, text=True, encoding='utf-8', check=True).stdout
        self.assertEqual(json.loads(said), [True, False, False, False])

    def test_a_lamp_of_a_collection_gives_light(self):
        """What the list says of a lamp reaches the plan, the tour and the editor, and its bulb and shade can glow."""
        lamp = (models.HERE / 'birch_table_lamp.glb').read_bytes()
        self.offer(stool=CHAIR, lamp=lamp)
        self.say('lamp', type='decor', rests=True, lampWatts=9, lampAt=317)
        self.say('stool', lampWatts='9', lampAt=300, long='up')                 # not as a list says it: left out
        packs.download('kit')
        self.assertEqual({k: v for k, v in packs.shown()['kit/lamp'].items() if k.startswith('lamp')}, dict(lampWatts=9, lampAt=317))
        self.assertFalse({'lampWatts', 'lampAt', 'long'} & set(packs.shown()['kit/stool']))
        m = self.plan('kit/lamp', 'kit/stool')
        light, stool = web.data(m)['items']
        self.assertEqual((light['lampWatts'], light['lampAt']), (9, 317))
        self.assertNotIn('lampWatts', stool)
        self.assertEqual(m.lighting['lamps'], 0)                                # off until the plan or the viewer turns it on, as a lamp of the library
        shape, own = models.read(models.find('kit/lamp', self.home)), models.read(models.HERE / 'birch_table_lamp.glb')
        self.assertTrue(any(p.get('diffuser') for p in shape['prims']))
        self.assertEqual([(p.get('diffuser'), p.get('shade')) for p in shape['prims']], [(p.get('diffuser'), p.get('shade')) for p in own['prims']])

    def test_a_lamp_that_drafttour_knows_gives_light_without_being_told(self):
        """The list of Poly Haven says nothing of light. Its two lamps are the same files as those that come with DraftTour, so they shine alike."""
        own, pins = (json.loads((packs.HERE / f'{n}.json').read_text(encoding='utf-8')) for n in ('models', 'collections')); pins, size = pins['poly-haven']['models'], [300, 400, 300]
        listed = {key: dict(size=size, bytes=pins[key]['bytes'], sha256=pins[key]['sha256'], **more) for key, more in dict(globe_pendant=dict(hangs='ceiling'), desk_lamp={}, armchair={}).items()}
        listed['other_file'] = dict(listed['desk_lamp'], sha256='0' * 64); listed['its_own'] = dict(listed['desk_lamp'], lampWatts=3, lampAt=100)
        got = packs._checked(json.dumps(dict(format=1, models=listed)))['models']
        light = lambda q: {k: v for k, v in q.items() if k.startswith('lamp')}
        for key in ('globe_pendant', 'desk_lamp'): self.assertEqual(light(got[key]), light(own[key])); self.assertTrue(light(got[key]))
        self.assertEqual([light(got[key]) for key in ('armchair', 'other_file', 'its_own')], [{}, {}, dict(lampWatts=3, lampAt=100)])

    def test_a_lamp_that_does_not_say_where_its_bulb_is(self):
        """One that stands has it at 60% of its height, and one that hangs gives its light from below."""
        lamp, pendant = ((models.HERE / f'birch_{n}.glb').read_bytes() for n in ('table_lamp', 'woven_pendant'))
        self.offer(lamp=lamp, high=lamp, pendant=pendant)
        self.say('lamp', type='decor', lampWatts=9); self.say('high', type='decor', lampWatts=9, lampAt=4000)            # above the lamp itself: not right
        self.say('pendant', type='decor', lampWatts=20, hangs='ceiling')
        packs.download('kit')
        told, tall = packs.shown(), models.unpack(lamp)['size'][1]
        self.assertEqual([told[f'kit/{n}'].get('lampAt') for n in ('lamp', 'high', 'pendant')], [round(tall * .6)] * 2 + [None])

    def test_the_part_of_a_lamp_that_glows(self):
        """Also when its file has only a picture of the glow, or calls the part something_bulb."""
        raw = (models.HERE / 'birch_table_lamp.glb').read_bytes()
        size = struct.unpack('<I', raw[12:16])[0]; told, rest = json.loads(raw[20:20 + size]), raw[20 + size:]

        def named(name, **more):
            made = json.loads(json.dumps(told)); part = next(m for m in made['materials'] if m['name'] == 'light')
            part.pop('emissiveFactor', None); part.update(name=name, **more)
            text = json.dumps(made).encode(); text += b' ' * (-len(text) % 4)
            return b'glTF' + struct.pack('<III', 2, 20 + len(text) + len(rest), len(text)) + b'JSON' + text + rest
        glows = lambda file, **k: any(p.get('diffuser') for p in models.unpack(file, **k)['prims'])
        self.assertFalse(glows(named('brass'), fixture=True))
        self.assertTrue(glows(named('sconce_bulb'), fixture=True)); self.assertFalse(glows(named('sconce_bulb')))
        self.assertTrue(glows(named('brass', emissiveTexture=dict(index=0)), fixture=True))

    def test_a_corner_sofa_of_a_collection_is_an_l_on_the_plan(self):
        self.offer(stool=CHAIR)
        self.say('stool', type='sofa', long='right')
        packs.download('kit')
        self.assertEqual(packs.shown()['kit/stool']['long'], 'right')
        for flipped, side in ((False, 'right'), (True, 'left')):
            item = types.SimpleNamespace(type='sofa', model='kit/stool', w=2500, l=1600, opts=dict(flipped=flipped))
            self.assertEqual(symbols.drawn(item), symbols.corner_sofa(2500, 1600, side))

    def test_another_computer_takes_what_the_plan_names(self):
        m = self.plan('kit/shelf')
        self.assertEqual(m.warnings, [])
        self.assertEqual(m.items[0].files, {'kit/shelf': self.kept / 'models/shelf.glb'})
        self.assertEqual(sorted(self.asked), ['/kit/library.json', '/kit/models/shelf.glb'])
        self.assertEqual(self.files(), ['library.json', 'models/shelf.glb'])
        told = packs.state()['collections'][0]
        self.assertEqual((told['here'], told['models']), (1, 2))           # the Library screen offers the rest
        self.assertEqual(list(packs.shown()), ['kit/shelf'])               # and the editor lists what is here
        self.plan('kit/shelf')
        self.assertEqual(len(self.asked), 3)                               # the list of collections, and nothing else again

    def test_without_a_connection_a_box_stands_in_and_the_plan_says_so(self):
        self.stop()
        with mock.patch.object(packs, '_get', wraps=packs._get) as get:
            m = self.plan('kit/stool', 'kit/shelf')
        self.assertEqual(get.call_count, 1)                                # one wait, not one for each model
        self.assertEqual(m.warnings, ['kit/shelf, kit/stool are not on this computer yet, so a plain box stands in their place. They belong to kit, '
                                      'which DraftTour downloads once, the next time it has a connection'])
        self.assertEqual([(i.files[i.model]['missing'], i.files[i.model]['size'], i.files[i.model]['triangles']) for i in m.items], [('kit', [600.0, 600.0, 600.0], 12)] * 2)
        self.assertRegex(self.said[0], r'^2 models of kit are not on this computer, and could not be taken: .*\. A plain box stands in for each of them\.$')
        self.assertFalse(self.kept.exists())

    def test_a_box_has_the_size_of_a_model_that_is_known(self):
        packs.download('kit')
        (self.kept / 'models/stool.glb').unlink()
        self.stop(); packs.MISSED.clear()
        m = self.plan()
        self.assertEqual(m.items[0].files['kit/stool']['missing'], 'Kit')
        self.assertEqual(m.items[0].files['kit/stool']['size'], [float(v) for v in models.unpack(CHAIR)['size']])
        self.assertIn('They belong to Kit' if len(m.items) > 1 else 'It belongs to Kit', m.warnings[0])

    def test_a_name_that_the_address_does_not_have(self):
        m = self.plan('kit/stool', 'kit/sofa', 'nowhere/chair')
        self.assertEqual(m.items[0].files, {'kit/stool': self.kept / 'models/stool.glb'})
        self.assertEqual(m.warnings[0], f'kit/sofa, nowhere/chair are named as part of Kit and nowhere, but {os.environ["DRAFTTOUR_ASSETS"]} does not have them, '
                                        'so a plain box stands in their place. Check the names, or the address the collection comes from')
        self.assertTrue(all(i.files[i.model]['unknown'] for i in m.items[1:]))
        self.assertEqual(self.said, [])
        with self.assertRaisesRegex(models.ModelError, 'there is no model "models/chair"'):      # that is how the studio library names its own, with .glb
            models.find('models/chair', self.home)

    def test_a_model_that_was_published_stays_the_file_it_was(self):
        packs.download('kit')
        self.offer(stool=VASE, shelf=VASE, lamp=CHAIR)                     # the address now describes another file as the stool
        done = packs.download('kit')
        self.assertRegex(done['error'], r'describes another file for "stool" than the one this computer took\. A model that was published has to stay as it is$')
        self.assertEqual((self.kept / 'models/stool.glb').read_bytes(), CHAIR)
        self.assertEqual(sorted(packs.described('kit')['models']), ['shelf', 'stool'])
        self.offer(shelf=VASE, lamp=CHAIR)                                 # and one where the stool is gone and a lamp is new
        self.assertEqual(packs.download('kit')['error'], '')
        self.assertEqual(sorted(packs.described('kit')['models']), ['lamp', 'shelf', 'stool'])        # what a plan may name is still known
        self.assertEqual(self.plan('kit/stool', 'kit/lamp').warnings, [])

    def test_a_list_that_cannot_be_read_for_a_moment(self):
        """On Windows a virus scanner can keep the new list closed for a moment. That is not remembered as having no list."""
        real, held = Path.read_bytes, [True]

        def read(path):
            if held[0] and path.name == 'library.json':
                raise PermissionError(13, 'Permission denied')
            return real(path)
        with mock.patch.object(Path, 'read_bytes', read):
            done = packs.download('kit')
            self.assertEqual((done['error'], done['over'], done['done']), ('', True, done['of']))
            self.assertIsNone(packs.described('kit'))
            held[0] = False
            self.assertEqual(len(packs.described('kit')['models']), done['of'])

    def test_a_file_that_is_not_the_described_one_is_refused(self):
        (self.served / 'kit/models/stool.glb').write_bytes(CHAIR[:-1] + b'!')
        done = packs.download('kit')
        self.assertRegex(done['error'], r'kit/models/stool\.glb is not the file that the list of the collection describes$')
        self.assertFalse((self.kept / 'models/stool.glb').exists())
        self.assertEqual([p.name for p in (self.kept / 'models').iterdir() if p.name.startswith('.')], [])        # and no half of one

    def test_a_list_that_cannot_be_read_takes_nothing(self):
        (self.served / 'kit/library.json').write_text('{"format": 2, "models": {}}', encoding='utf-8')
        self.assertRegex(packs.download('kit')['error'], r'kit/library\.json is not a list of models that this version of DraftTour reads$')
        (self.served / 'kit/library.json').write_text(json.dumps(dict(format=1, models={'../up': dict(size=[1, 1, 1], bytes=4, sha256='0' * 64), 'stool': dict(size=[1, 1], bytes=4, sha256='0' * 64),
                                                                                         'big': dict(size=[1, 1, 1], bytes=packs.MOST + 1, sha256='0' * 64)})), encoding='utf-8')
        self.assertEqual(packs.download('kit'), dict(done=0, of=0, error='', over=True))           # no name that leaves the folder, no size that is wrong
        self.assertEqual(self.files(), ['library.json', 'preview.webp'])
        (self.served / 'collections.json').write_text('[]', encoding='utf-8')
        self.assertRegex(packs.state(True)['error'], r'collections\.json is not a list of collections that this version of DraftTour reads$')

    def test_a_collection_is_taken_off_this_computer(self):
        packs.download('kit')
        packs.forget('kit')
        self.assertFalse(self.kept.exists())
        self.assertEqual((packs.state()['collections'][0]['here'], packs.shown()), (0, {}))
        packs.forget('kit')                                                # nothing to do, and no error
        for name in 'given', '../kept', 'models':
            with self.assertRaisesRegex(packs.Unreachable, 'is not a collection that was downloaded' if name != 'models' else 'no collection to download'):
                packs.forget(name) if name != 'models' else packs.start(name)
        self.assertEqual(self.plan().warnings, [])                         # a plan that names a model takes it again
        self.assertEqual(self.files(), ['library.json', 'models/stool.glb'])

    def test_a_download_that_ends_while_its_files_are_counted(self):
        packs.download('kit')
        last = self.kept / 'models/stool.glb'; content = last.read_bytes(); last.unlink()
        going = packs.TAKING['kit'] = dict(done=1, of=2, error='', over=False)
        there = packs._there

        def ends(*asked):                                  # the last file arrives just after it was looked for
            found = there(*asked)
            if not last.exists(): last.write_bytes(content); going.update(done=2, over=True)
            return found
        with mock.patch.object(packs, '_there', ends):
            for _ in range(2):
                told = packs.state()['collections'][0]
                if told['taking']['over']: self.assertEqual(told['here'], 2)
        self.assertEqual((told['taking']['over'], told['here']), (True, 2))

    def test_studio_downloads_beside_everything_else(self):
        desk = studio.Desk(places.Shelf(self.top / 'projects', None, library=self.top / 'library'), None)
        ask = lambda **job: desk.stock(json.dumps(job))
        self.assertEqual([(c['id'], c['here']) for c in ask(do='collections')['collections']], [('kit', 0)])
        told = ask(do='download', collection='kit')
        for _ in range(200):
            if told['collections'][0]['taking']['over']: break
            time.sleep(.05); told = ask(do='collections')
        self.assertEqual((told['collections'][0]['taking'], told['collections'][0]['here']), (dict(done=2, of=2, error='', over=True), 2))
        self.assertEqual(ask(do='forget', collection='kit')['collections'][0]['here'], 0)
        with self.assertRaisesRegex(studio.StudioError, r'^"given" is no collection to download\.$'):
            ask(do='download', collection='given')

    def test_downloading_can_be_switched_off(self):
        with mock.patch.dict('os.environ', DRAFTTOUR_OFF='download'):
            self.assertEqual(packs.state()['error'], 'downloading is switched off with DRAFTTOUR_OFF')
            self.assertEqual(packs.download('kit')['error'], 'downloading is switched off with DRAFTTOUR_OFF')
            self.assertIn('not on this computer yet', self.plan().warnings[0])
        self.assertEqual(self.asked, [])

    def test_a_folder_serves_as_the_address(self):
        self.stop()
        with mock.patch.dict('os.environ', DRAFTTOUR_ASSETS=str(self.served), DRAFTTOUR_OFF='download'):         # a shared drive is not a download
            self.assertEqual([(c['name'], c['models']) for c in packs.state()['collections']], [('Kit', 2)])
            self.assertEqual(self.plan('kit/stool', 'kit/sofa').items[0].files, {'kit/stool': self.kept / 'models/stool.glb'})
            self.assertEqual(packs.download('kit'), dict(done=2, of=2, error='', over=True))
            env = dict(os.environ, PYTHONPATH=str(ROOT))
            told = subprocess.run([sys.executable, '-m', 'drafttour.packs', '--list'], cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8')
            self.assertEqual((told.returncode, told.stdout.split('\n')[0]), (0, 'kit                     Kit: 2 models, ' + f'{max(1, round((len(CHAIR) + len(VASE)) / 1e3))} KB. All of it is on this computer.'))
            packs.forget('kit')
            got = subprocess.run([sys.executable, '-m', 'drafttour.packs', '--get', 'kit'], cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8')
            self.assertEqual((got.returncode, got.stdout.strip().split('\n')[-1]), (0, '2 models of Kit are on this computer.'))
            self.assertEqual(len(self.files()), 6)
        with mock.patch.dict('os.environ', DRAFTTOUR_ASSETS=str(self.top / 'unplugged')):
            packs.MISSED.clear(); packs.ASKED.clear()
            self.assertRegex(packs.state()['error'], r'unplugged.collections\.json is not there$')

    def test_the_editor_lists_what_the_plan_uses(self):
        packs.download('kit')
        editor.write(self.plan('kit/stool', 'kit/gone'), self.top / 'editor.html')
        page = (self.top / 'editor.html').read_text(encoding='utf-8')
        catalog = json.loads(re.search(r'"catalog": (\{.*?\}\}), "', page)[1])
        self.assertEqual(catalog['kit/stool'], dict(name='Stool', group='Seating', size=models.unpack(CHAIR)['size'], triangles=models.unpack(CHAIR)['triangles'], type='chair', style='Kit',
                                                    collection='kit', picture=True))
        self.assertEqual(catalog['kit/gone'], dict(type='box', group='Collection', collection='kit'))
        self.assertIn('"kit/gone":{"size":[600.0,600.0,600.0],"triangles":12', page)


if __name__ == '__main__':
    unittest.main()

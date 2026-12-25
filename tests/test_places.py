"""Projects live outside the program. Older ones inside it keep working and can be moved."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from drafttour import places, studio, workspace


class PlacesTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.top = Path(d.name).resolve()
        self.own, self.shared = self.top / 'data/projects', self.top / 'program'
        self.shelf = places.Shelf(self.own, self.shared)
        for name in ('_starter', 'old', 'flat'):
            self.put(self.shared / name)

    def put(self, folder, text=workspace.EMPTY):
        folder.mkdir(parents=True)
        (folder / 'plan.yaml').write_text(text, encoding='utf-8')

    def test_data_folder(self):
        with patch.dict(os.environ, DRAFTTOUR_HOME=str(self.top / 'x')):
            self.assertEqual(places.data_folder(), self.top / 'x')
            self.assertEqual(places.Shelf.usual().roots(), [self.top / 'x/projects', workspace.HOME])
        if os.name == 'nt':                                # Windows itself knows where Documents is
            with patch.dict(os.environ, DRAFTTOUR_HOME=''):
                self.assertEqual((places.data_folder().name, places.data_folder().parent.is_dir()), ('DraftTour', True))
            return
        with patch.dict(os.environ, DRAFTTOUR_HOME=''), patch.object(Path, 'home', return_value=self.top):
            self.assertEqual(places.data_folder(), self.top / 'DraftTour')
            (self.top / 'Documents').mkdir()
            self.assertEqual(places.data_folder(), self.top / 'Documents/DraftTour')
            (self.top / 'Documents/Plan2tour').mkdir()       # projects made before the program was called DraftTour
            self.assertEqual(places.data_folder(), self.top / 'Documents/Plan2tour')
            (self.top / 'Documents/DraftTour').mkdir()
            self.assertEqual(places.data_folder(), self.top / 'Documents/DraftTour')

    def test_settings_with_the_old_name(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(('DRAFTTOUR_', 'PLAN2TOUR_'))}
        say = lambda **more: subprocess.run([sys.executable, '-c', 'import os, drafttour; print(os.environ["DRAFTTOUR_HOME"])'], cwd=ROOT, env=env | more,
                                            capture_output=True, text=True, encoding='utf-8', check=True).stdout.strip()
        self.assertEqual(say(PLAN2TOUR_HOME='old'), 'old')
        self.assertEqual(say(PLAN2TOUR_HOME='old', DRAFTTOUR_HOME='new'), 'new')

    def test_looking_does_not_create_anything(self):
        self.shelf.check()
        self.assertEqual({r['folder'] for r in self.shelf.rows()}, {'_starter', 'old', 'flat'})
        self.assertEqual(self.shelf.find('old'), self.shared / 'old')
        self.assertIsNone(self.shelf.find('none'))
        self.assertFalse(self.own.exists())

    def test_new_names_never_hide_another_project(self):
        self.assertEqual([self.shelf.create(n) for n in ('Old', 'Old', 'Villa')], ['old-2', 'old-3', 'villa'])
        self.assertEqual(self.shelf.find('villa'), self.own / 'villa')

    def test_moving(self):
        (self.shared / 'old/source').mkdir(); (self.shared / 'old/source/plan.png').write_bytes(b'picture')
        self.put(self.own / 'flat', '# mine\n' + workspace.EMPTY)
        desk = studio.Desk(self.shelf, None)
        window = desk.studio('old')
        self.assertEqual(desk.bring(), dict(moved=2))
        self.assertEqual(window.project, self.own / 'old')
        self.assertIs(desk.studio('old'), window)
        self.assertEqual((self.own / 'old/source/plan.png').read_bytes(), b'picture')
        self.assertTrue((self.own / 'flat/plan.yaml').read_text(encoding='utf-8').startswith('# mine'))
        self.assertTrue((self.own / 'flat-2/plan.yaml').is_file())
        self.assertEqual([p.name for p in self.shared.iterdir()], ['_starter'])
        self.assertEqual(desk.bring(), dict(moved=0))

    def test_moving_to_another_disk(self):
        real = os.rename
        across = lambda a, b: real(a, b) if Path(a).is_relative_to(self.own) else (_ for _ in ()).throw(OSError(18, 'Cross-device link'))
        with patch('os.rename', across):
            with patch('shutil.copytree', side_effect=OSError(28, 'No space left')), self.assertRaises(studio.StudioError):
                studio.Desk(self.shelf, None).bring()
            self.assertEqual(len(self.shelf.left()), 2)    # nothing lost when it fails
            self.assertEqual(list(self.own.iterdir()), [])
            self.assertEqual(len(list(self.shelf.bring())), 2)
        self.assertEqual(sorted(p.name for p in self.own.iterdir()), ['flat', 'old'])

    def test_a_plan_saved_while_it_moves_to_another_disk_is_not_lost(self):
        desk = studio.Desk(self.shelf, None)
        window, copied, real = desk.studio('old'), shutil.copytree, os.rename
        across = lambda a, b: real(a, b) if Path(a).is_relative_to(self.own) else (_ for _ in ()).throw(OSError(18, 'Cross-device link'))
        plan = self.shared / 'old/plan.yaml'
        draft = plan.read_text(encoding='utf-8') + '# changed meanwhile\n'
        body, errors = json.dumps(dict(draft=draft, version=workspace.version(plan))), []

        def save():
            try: window.save(body)
            except Exception as error: errors.append(error)
        saving = threading.Thread(target=save)

        def copy(source, *a, **k):
            done = copied(source, *a, **k)
            if Path(source).name == 'old': saving.start(); saving.join(.3)      # after its plan was copied, before the original goes
            return done
        with patch('os.rename', across), patch('shutil.copytree', copy): desk.bring()
        saving.join(10)
        self.assertEqual(errors, [])
        self.assertTrue((self.own / 'old/plan.yaml').read_text(encoding='utf-8').endswith('# changed meanwhile\n'))

    @unittest.skipIf(os.name == 'nt' or not hasattr(os, 'geteuid') or os.geteuid() == 0, 'needs file permissions')
    def test_a_locked_folder_is_not_an_empty_one(self):
        self.own.mkdir(parents=True); self.own.chmod(0)
        self.addCleanup(self.own.chmod, 0o755)
        with self.assertRaisesRegex(places.NoAccess, 'DRAFTTOUR_HOME'):
            self.shelf.check()

    def test_command_line(self):
        run = lambda *a: subprocess.run([sys.executable, ROOT / 'build.py', *a], capture_output=True, text=True, encoding='utf-8', env={**os.environ, 'DRAFTTOUR_HOME': str(self.top / 'cli')})
        made = run('--new', 'Acme House')
        self.assertEqual(made.returncode, 0, made.stderr)
        built = run('acme-house')
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertTrue((self.top / 'cli/projects/acme-house/output/acme-house-tour.html').is_file())
        self.assertIn('already exists', run('--new', 'Reef House').stderr)
        self.assertIn('acme-house', run('nothing').stderr)
        self.assertIn('acme-house, ', run('nothing').stderr)
        self.assertNotEqual(run('--new', 'Acme House').returncode, 0)
        self.assertNotIn('reef-house', run('nothing', '--projects', str(self.own)).stderr)

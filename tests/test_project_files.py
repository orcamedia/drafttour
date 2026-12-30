"""Copies of a project, a project as one file, and projects that are in other folders."""
import base64
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import yaml
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from drafttour import bake, chooser, model, places, studio, workspace
from test_workspace import PLAN, png


def files(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file())


def packed(**more):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, content in more.items(): z.writestr(name, content)
    return out.getvalue()


class ProjectFiles(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.base = Path(d.name).resolve()
        self.root = self.base / 'projects'
        self.flat = self.project(self.root / 'flat')
        self.desk = studio.Desk(places.Shelf(self.root, None, library=self.base / 'library'), None)

    def project(self, home):
        """With a logo, a model of its own, a photo, light, and things that only belong to this folder."""
        for part in ('brand', 'photos', 'light', 'backups', 'output'): (home / part).mkdir(parents=True)
        (home / 'brand/logo.png').write_bytes(png())
        (home / 'photos/photo-1.png').write_bytes(png('blue'))
        (home / 'own.glb').write_bytes((ROOT / 'drafttour/library/sofa_2.glb').read_bytes())
        for name in ('backups/plan-20260101-000000-000000.yaml', 'output/flat-tour.html', 'secret.txt'): (home / name).write_text('private', encoding='utf-8')
        text = PLAN.replace('{name: Room 1,', '{name: Room 1, photo: photos/photo-1.png,') + 'brand: {firm: Acme, logo: brand/logo.png}\nitems:\n  - {type: box, at: [3000, 2500], model: own.glb}   # her sofa\n'
        (home / 'plan.yaml').write_text(text, encoding='utf-8')
        (home / 'light/light.js').write_text('const LIGHT=1;', encoding='utf-8')
        return home

    BELONGS = ['brand/logo.png', 'light/light.js', 'own.glb', 'photos/photo-1.png', 'plan.yaml']

    def ask(self, path, body, token=None, **more):
        h = studio.Handler.__new__(studio.Handler)
        h.server = SimpleNamespace(desk=self.desk, host='127.0.0.1:1')
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        h.path, h.rfile, h.respond = path, io.BytesIO(data), Mock()
        h.headers = {'Host': h.server.host, 'Cookie': self.desk.door.cookie(h.server.host).split(';')[0], 'Origin': 'http://127.0.0.1:1', 'X-Studio': token or self.desk.token, 'Content-Length': str(len(data)), **more}
        h.do_POST()
        status, content = h.respond.call_args.args[:2]
        return status, json.loads(content) if status == 200 and content[:1] == b'{' else content if status == 200 else content.decode()

    # ---------- a copy

    def test_a_copy_from_the_start_screen(self):
        status, got = self.ask('/duplicate', dict(folder='flat', name='Flat with a study'))
        made = self.root / got['folder']
        self.assertEqual((status, made.name, files(made)), (200, 'flat-with-a-study', self.BELONGS))
        text = (made / 'plan.yaml').read_text(encoding='utf-8')
        self.assertIn('# her sofa', text)
        self.assertEqual(model.load(made / 'plan.yaml', made).name, 'Flat with a study')
        self.assertEqual(model.load(self.flat / 'plan.yaml', self.flat).name, 'Beach flat')
        self.assertEqual(self.ask('/duplicate', dict(folder='gone', name='x')), (400, 'This project is not there any more. Reload this page.'))
        self.assertEqual(self.ask('/duplicate', dict(folder='../flat', name='x'))[0], 400)
        self.assertEqual(self.ask('/duplicate', dict(folder='flat', name=' '))[0], 400)

    def test_the_light_of_a_copy_is_still_right(self):
        """The name of a project is not in the light, so a copy need not make it again."""
        m = model.load(self.flat / 'plan.yaml', self.flat)
        with patch('drafttour.bake.run', side_effect=lambda text, key, *more: 'const LIGHT=' + json.dumps(dict(key=key, top=1)) + ';'):
            bake.light(m, self.flat, True, 1)
        made = self.root / self.ask('/duplicate', dict(folder='flat', name='Other'))[1]['folder']
        self.assertEqual(bake.light(model.load(made / 'plan.yaml', made), made, False, 1)[1], 'baked')

    # ---------- its picture

    def shot(self, colour='green', size=(800, 600)):
        out = io.BytesIO(); Image.new('RGB', size, colour).save(out, 'PNG')
        return 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode()

    def colour(self, content):
        with Image.open(io.BytesIO(content)) as im: return im.format, im.size, max('red green blue'.split(), key=lambda c: dict(zip(('red', 'green', 'blue'), im.getpixel((400, 300))))[c])

    def test_the_picture_of_a_project(self):
        token, seen = self.desk.studio('flat').token, self.flat / workspace.PICTURE
        self.assertEqual([r['seen'] for r in self.desk.shelf.rows()], [0])
        self.assertEqual(self.ask('/picture', dict(picture=self.shot()), token)[0], 200)
        self.assertEqual(self.colour(seen.read_bytes()), ('JPEG', (800, 600), 'green'))
        self.assertGreater(self.desk.shelf.rows()[0]['seen'], 0)
        kept = seen.read_bytes()
        for bad in ('data:text/html;base64,aGk=', 'data:image/png;base64,aGk=', 'data:image/png;base64,%%', self.shot(size=(5000, 10))):
            self.assertEqual(self.ask('/picture', dict(picture=bad), token)[0], 400, bad[:30])
        self.assertEqual(seen.read_bytes(), kept)
        made = self.root / self.ask('/duplicate', dict(folder='flat', name='Copy'))[1]['folder']            # a copy has it too
        self.assertEqual((made / workspace.PICTURE).read_bytes(), kept)
        self.assertEqual(zipfile.ZipFile(io.BytesIO(self.ask('/pack', dict(folder='flat'))[1])).read(workspace.PICTURE), kept)
        # what is on screen goes into the file, not into the project
        draft = (self.flat / 'plan.yaml').read_text(encoding='utf-8')
        now = zipfile.ZipFile(io.BytesIO(self.ask('/pack', dict(draft=draft, picture=self.shot('blue')), token)[1])).read(workspace.PICTURE)
        self.assertEqual((self.colour(now)[2], seen.read_bytes()), ('blue', kept))
        # no picture for who does not want one, also not of the walls, until it is wanted again
        self.assertEqual(self.ask('/picture', dict(wanted=False), token)[0], 200)
        self.assertEqual((seen.exists(), b'"picture": false' in self.desk.studio('flat').editor()), (False, True))
        self.assertEqual([n for n in zipfile.ZipFile(io.BytesIO(self.ask('/pack', dict(folder='flat'))[1])).namelist() if 'preview' in n], [])
        self.assertEqual([n for n in zipfile.ZipFile(io.BytesIO(self.ask('/pack', dict(draft=draft, plain=True), token)[1])).namelist() if 'preview' in n], [])
        self.ask('/picture', dict(picture=self.shot('red')), token)
        self.assertEqual(self.colour(seen.read_bytes())[2], 'red')

    def test_what_is_in_a_file_before_it_is_opened(self):
        content = self.ask('/pack', dict(folder='flat'))[1]
        status, seen = self.ask('/look-file', content, **{'X-Name': 'a.drafttour'})
        self.assertEqual((status, seen['name'], seen['floors'], seen['rooms']), (200, 'Beach flat', 1, 1)); self.assertGreater(seen['area'], 5)
        self.assertEqual(Image.open(io.BytesIO(base64.b64decode(seen['picture'].split(',')[1]))).size, (800, 600))       # its walls
        self.assertEqual([p.name for p in self.root.iterdir()], ['flat'])                                          # and no project yet
        self.assertEqual(self.ask('/look-file', PLAN.encode(), **{'X-Name': 'draft.yaml'})[1]['name'], 'Beach flat')
        self.assertIn('damaged', self.ask('/look-file', b'no', **{'X-Name': 'a.drafttour'})[1])
        # a picture of somebody else is drawn anew, and one that is none is left out
        note = io.BytesIO(); Image.new('RGB', (900, 300), 'blue').save(note, 'JPEG', comment=b'hidden words')
        for name, sent, kept in (('one', note.getvalue(), True), ('two', b'<script>', False)):
            made = self.root / self.ask('/open-file', packed(**{'plan.yaml': PLAN.replace('Beach flat', name), workspace.PICTURE: sent}), **{'X-Name': 'a.drafttour'})[1]['folder']
            self.assertEqual((made / workspace.PICTURE).exists(), kept)
            if kept: self.assertNotIn(b'hidden words', (made / workspace.PICTURE).read_bytes())

    def test_a_file_that_was_double_clicked(self):
        """The Mac and Windows apps say on Studio's input which file it was."""
        file = self.base / 'från Ann.drafttour'; file.write_bytes(self.ask('/pack', dict(folder='flat'))[1])
        self.assertEqual(self.ask('/offered', dict(do='look')), (400, 'Open the file again.'))
        closed = Mock()
        with patch('builtins.print') as said: self.desk.listen(io.BytesIO(f'Open {file}\r\n'.encode()).readline, closed)
        said.assert_called_once_with('Offered', flush=True); closed.assert_called_once_with()
        self.assertIn('"offered": "fr\\u00e5n Ann.drafttour"', self.desk.home().decode())
        self.assertEqual(self.ask('/offered', dict(do='look'))[1]['name'], 'Beach flat')
        self.assertEqual(self.ask('/offered', dict(do='look'), self.desk.studio('flat').token)[0], 404)     # the page of a project cannot ask
        self.assertEqual(self.ask('/offered', dict(do='open'))[1], dict(folder='beach-flat'))
        self.assertEqual(self.ask('/offered', dict(do='open'))[0], 400)                                   # once
        self.desk.offered = self.base / 'gone.drafttour'
        self.assertIn('Cannot read', self.ask('/offered', dict(do='look'))[1])
        self.assertEqual((self.ask('/offered', dict(do='drop')), self.desk.offered), ((200, {}), None))
        with patch('builtins.print'): self.desk.listen(io.BytesIO(b'Open plan.yaml\nnoise\n').readline, closed)
        self.assertIsNone(self.desk.offered)

    # ---------- one file

    def test_a_project_as_one_file_and_back(self):
        status, content = self.ask('/pack', dict(folder='flat'))
        self.assertEqual(status, 200)
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            self.assertEqual(sorted(z.namelist()), sorted([*self.BELONGS, 'drafttour.json', workspace.PICTURE]))
        self.desk = studio.Desk(self.base / 'elsewhere', None)                         # another computer
        status, got = self.ask('/open-file', content, **{'X-Name': 'from%20Ann.drafttour'})
        made = self.base / 'elsewhere' / got['folder']
        self.assertEqual((status, made.name, files(made)), (200, 'beach-flat', sorted([*self.BELONGS, workspace.PICTURE])))
        for name in self.BELONGS[:-1]: self.assertEqual((made / name).read_bytes(), (self.flat / name).read_bytes())
        self.assertIn('# her sofa', (made / 'plan.yaml').read_text(encoding='utf-8'))
        self.assertEqual(self.ask('/open-file', content, **{'X-Name': 'a.drafttour'})[1]['folder'], 'beach-flat-2')     # nothing is replaced

    def test_what_is_on_screen_as_one_file(self):
        token = self.desk.studio('flat').token
        draft = yaml.safe_load((self.flat / 'plan.yaml').read_text(encoding='utf-8')) | dict(ceiling=3100)
        status, content = self.ask('/pack', dict(draft=yaml.safe_dump(draft)), token)
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            self.assertEqual(yaml.safe_load(z.read('plan.yaml'))['ceiling'], 3100)
            self.assertIn('own.glb', z.namelist())
        self.assertEqual(yaml.safe_load((self.flat / 'plan.yaml').read_text(encoding='utf-8'))['ceiling'], 2700)
        self.assertEqual(self.ask('/duplicate', dict(folder='flat', name='x'), token)[0], 404)      # the page of a project does not reach the others

    def test_an_exported_plan(self):
        status, got = self.ask('/open-file', PLAN.encode(), **{'X-Name': 'draft.yaml'})
        self.assertEqual((status, got), (200, dict(folder='beach-flat')))
        self.assertIn('# Ask about the balcony.', (self.root / 'beach-flat/plan.yaml').read_text(encoding='utf-8'))
        nameless = PLAN.replace('name: Beach flat\n', '')
        self.assertEqual(self.ask('/open-file', nameless.encode(), **{'X-Name': 'Villa%20B.yml'})[1], dict(folder='villa-b'))

    def test_files_that_are_no_project(self):
        before = files(self.root)
        lost = self.ask('/open-file', (PLAN + 'items: [{type: box, at: [3000, 2500], model: own.glb}]').encode(), **{'X-Name': 'draft.yaml'})[1]
        self.assertIn('own.glb was not found', lost); self.assertIn('Ask for the project as one file', lost); self.assertNotIn(tempfile.gettempdir(), lost)
        locked = bytearray(packed(**{'plan.yaml': PLAN})); locked[6] |= 1; at = locked.rindex(b'PK\x01\x02'); locked[at + 8] |= 1
        for name, content, says in (('a.drafttour', b'no zip', 'damaged'), ('a.drafttour', packed(x='1'), 'There is no plan in it'), ('a.drafttour', packed(**{'plan.yaml': PLAN})[:-30], 'damaged'),
                                    ('a.drafttour', bytes(locked), 'damaged'), ('a.drafttour', packed(**{'plan.yaml': 'a: ['}), 'could not be read as a plan'), ('a.drafttour', packed(**{'plan.yaml': '[1]'}), ''),
                                    ('a.drafttour', packed(**{'plan.yaml': b'\xff\xfe'}), 'could not be read'), ('a.yaml', b'name: only a name', 'a.yaml'), ('a.yaml', b'\x00\x01', ''), ('a.zip', packed(), 'Choose a project file'),
                                    ('a.drafttour', packed(**{'plan.yaml': PLAN.replace('rooms:', 'items: [{type: box, at: [1, 1], model: gone.glb}]\nrooms:')}), 'gone.glb')):
            with self.subTest(name=name, content=content[:20], says=says):
                status, text = self.ask('/open-file', content, **{'X-Name': name})
                self.assertEqual(status, 400)
                self.assertIn(says, text)
        self.assertEqual(files(self.root), before)
        with patch.object(workspace, 'PACKED', (10, 3000)): self.assertIn('too large', self.ask('/open-file', packed(**{'plan.yaml': PLAN}), **{'X-Name': 'a.drafttour'})[1])
        with patch.object(workspace, 'PACKED', (10 ** 9, 1)): self.assertIn('too large', self.ask('/open-file', packed(**{'plan.yaml': PLAN, 'b.png': 'x'}), **{'X-Name': 'a.drafttour'})[1])

    def test_a_file_reaches_nothing_outside_its_project(self):
        """Paths that lead out, names that hide, and files that a plan cannot use."""
        bad = ['../out.png', '/tmp/out.png', 'a/../../out.png', '..\\\\out.png', 'C:/out.png', '.hidden.png', 'x/.ssh/a.png', 'run.exe', 'tool.py', 'page.html', 'a//b.png']
        text = PLAN + 'notes: [' + ', '.join(json.dumps(b) for b in [*bad, 'ok.png', '../../secret.png']) + ']\n'
        (self.base / 'secret.png').write_bytes(png())
        with tempfile.TemporaryDirectory() as folder:
            workspace.unpack(packed(**{'plan.yaml': text, 'ok.png': 'x', 'light/light.js': 'y', **{b: 'bad' for b in bad}}), Path(folder) / 'in' if (Path(folder) / 'in').mkdir() is None else None)
            self.assertEqual(files(Path(folder)), ['in/light/light.js', 'in/ok.png', 'in/plan.yaml'])
        got = self.ask('/open-file', packed(**{'plan.yaml': text, 'ok.png': 'x', 'other.png': 'not used', **{b: 'bad' for b in bad}}), **{'X-Name': 'a.drafttour'})[1]
        self.assertEqual(files(self.root / got['folder']), ['ok.png', 'plan.yaml'])

    # ---------- other folders

    def test_a_project_in_another_folder_stays_there(self):
        other = self.project(self.base / 'client work' / 'flat')                       # the same name as one that is there
        status, got = self.ask('/open', dict(path=str(other)))
        self.assertEqual((status, got), (200, dict(folder='flat-2')))
        self.assertEqual(self.ask('/open', dict(path=str(other)))[1], got)             # once
        session = self.desk.studio('flat-2')
        self.assertEqual((session.project, session.name), (other, 'flat-2'))
        self.assertIn(b'"folder": "flat-2"', session.editor())
        self.assertEqual(self.desk.studio('flat').project, self.flat)
        text = (other / 'plan.yaml').read_text(encoding='utf-8').replace('2700', '3000')
        self.assertEqual(self.ask('/save', dict(draft=text, version=workspace.version(other / 'plan.yaml')), session.token)[0], 200)
        self.assertEqual(yaml.safe_load((other / 'plan.yaml').read_text(encoding='utf-8'))['ceiling'], 3000)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ['.opened.json', 'flat'])
        again = studio.Desk(places.Shelf(self.root), None)                             # Studio started again
        row = next(r for r in again.shelf.rows() if r['folder'] == 'flat-2')
        self.assertEqual((row['name'], row['at'], row['gone'], row['example']), ('Beach flat', str(other), False, False))
        self.assertIn('client work', again.home().decode())
        self.assertEqual(self.ask('/new', dict(name='flat 2'))[1]['folder'], 'flat-2-2')       # its name is taken

        moved = other.rename(other.with_name('moved'))                                 # a disk that was taken out, say
        row = next(r for r in self.desk.shelf.rows() if r['folder'] == 'flat-2')
        self.assertTrue(row['gone'])
        self.assertIsNone(self.desk.studio('flat-2'))
        self.assertEqual([r['folder'] for r, _ in self.desk.mine()].count('flat-2'), 0)
        moved.rename(other)
        self.assertEqual(self.ask('/open', dict(drop='flat-2')), (200, {}))
        self.assertIsNone(self.desk.studio('flat-2'))
        self.assertTrue((other / 'plan.yaml').is_file())

    def test_folders_that_are_no_project(self):
        (self.base / 'empty').mkdir()
        for path, says in ((self.base / 'empty', 'no DraftTour project in this folder'), (self.root, 'several projects'), ('relative/flat', 'no DraftTour project'), (self.base / 'nothing', 'no DraftTour project')):
            status, text = self.ask('/open', dict(path=str(path)))
            self.assertEqual(status, 400); self.assertIn(says, text)
        self.assertEqual(self.ask('/open', dict(path=str(self.flat)))[1], dict(folder='flat'))        # it is in the list anyway
        self.assertFalse((self.root / '.opened.json').exists())
        for broken in ('{', '{"a": 1}', '[1, "relative", "/"]'):
            (self.root / '.opened.json').write_text(broken, encoding='utf-8')
            self.assertEqual(self.desk.shelf.links(), {})

    def test_a_team_does_not_reach_other_folders(self):
        other = self.project(self.base / 'private')
        self.ask('/open', dict(path=str(other)))
        self.assertIn('private', self.desk.shelf.links())
        members = SimpleNamespace(sign=lambda what: 'key of ' + what)
        desk = studio.Desk(places.Shelf(self.root), None, (), members)
        self.assertEqual(desk.shelf.links(), {})
        self.assertIsNone(desk.studio('private'))
        with self.assertRaisesRegex(studio.StudioError, 'On a server'): desk.link(json.dumps(dict(path=str(other))))

    def test_the_window_to_choose_a_folder(self):
        answer = lambda out, code=0, err=b'': SimpleNamespace(stdout=out, returncode=code, stderr=err)
        for system in ('darwin', 'linux', 'win32'):
            with patch.object(chooser.sys, 'platform', system), patch('drafttour.chooser.shutil.which', side_effect=lambda n: n == 'zenity'), patch('drafttour.chooser.subprocess.run') as run:
                run.return_value = answer((str(self.flat) + '\n').encode())
                self.assertEqual(self.ask('/open', {})[1], dict(folder='flat'))
                told = run.call_args.kwargs['env']['DRAFTTOUR_ASK'] if system == 'win32' else run.call_args.args[0]
                self.assertIn('Choose the folder of a DraftTour project', told)
                self.assertEqual(run.call_args.args[0][0] == 'powershell.exe', system == 'win32')
                run.return_value = answer(b'', 1, b'User canceled. (-128)')
                self.assertEqual(self.ask('/open', {}), (200, {}))
                run.side_effect = OSError
                self.assertIn('Type its address', self.ask('/open', {})[1])
                run.side_effect = subprocess.TimeoutExpired('x', 1)
                self.assertEqual(self.ask('/open', {}), (200, {}))
        with patch.object(chooser.sys, 'platform', 'linux'), patch('drafttour.chooser.shutil.which', return_value=None):
            self.assertIn('no window to choose a folder', self.ask('/open', {})[1])
        with chooser.ASKING: self.assertIn('open already', self.ask('/open', {})[1])

    @unittest.skipUnless(sys.platform == 'darwin' or os.name == 'nt', 'the window of the Mac or of Windows')
    def test_the_words_for_the_window_are_right(self):
        """Read by the system, without opening the window."""
        ask = chooser.command('Choose “it”')
        with tempfile.TemporaryDirectory() as folder:
            if sys.platform == 'darwin': check, env = ['/usr/bin/osacompile', '-o', folder + '/ask.scpt', *ask[1:-1]], None
            else: check, env = ['powershell.exe', '-NoProfile', '-Command', '$ErrorActionPreference = "Stop"; [void][scriptblock]::Create($env:ASK); Add-Type -AssemblyName System.Windows.Forms; [void](New-Object System.Windows.Forms.FolderBrowserDialog)'], {**os.environ, 'ASK': ask[-1]}
            done = subprocess.run(check, capture_output=True, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)

    @unittest.skipUnless(hasattr(os, 'geteuid') and os.geteuid(), 'a folder that may only be read')
    def test_a_folder_that_may_only_be_read(self):
        token = self.desk.studio('flat').token
        self.flat.chmod(0o500); self.addCleanup(self.flat.chmod, 0o700); (self.flat / 'backups').chmod(0o500); self.addCleanup((self.flat / 'backups').chmod, 0o700)
        status, text = self.ask('/save', dict(draft=PLAN, version=workspace.version(self.flat / 'plan.yaml')), token)
        self.assertEqual(status, 400); self.assertIn('Choose Save as', text)


if __name__ == '__main__':
    unittest.main()

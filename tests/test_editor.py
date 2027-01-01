from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import yaml

import plans

from drafttour import editor, ids, model


class EditorTests(unittest.TestCase):
    def test_invalid_finishes(self):
        src = Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'
        raw = yaml.safe_load(src.read_text(encoding='utf-8'))
        valid = dict(kind='wood', color='#bcbcbc', scale=1, rotation=90)
        for change in [dict(kind='unknown'), dict(scale=0), dict(rotation=361), dict(color='red'),
                       dict(kind='custom', image='https://example.org/texture.jpg')]:
            with self.subTest(change=change), self.assertRaisesRegex(model.PlanError, 'finishes'):
                model.parse(dict(raw, finishes={'floor': {**valid, **change}}), src)


    def test_floor_of_a_room(self):
        """A room's own floor finish goes before that of the level, and is checked in the same way."""
        src = Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'
        raw = yaml.safe_load(src.read_text(encoding='utf-8'))
        def rooms(floor): return dict(raw, rooms=[dict(r, floor=floor) if r['name'] == 'Bedroom' else r for r in raw['rooms']])
        m = model.parse(rooms(dict(kind='marble', color='#eeeae3')), src)
        self.assertEqual({r.name: (r.tile, r.finish) for r in m.rooms}, {'Living room': (False, None), 'Bathroom': (True, None),
                         'Bedroom': (False, dict(scale=1, rotation=0, kind='marble', color='#eeeae3'))})
        for floor in (dict(kind='gold', color='#eeeae3'), dict(kind='wood'), dict(kind='wood', color='#eeeae3', scale=20), dict(kind='wood', color='#eeeae3', shine=1),
                      dict(kind='custom', color='#ffffff'), 3):
            with self.subTest(floor=floor), self.assertRaisesRegex(model.PlanError, 'Bedroom.*floor'):
                model.parse(rooms(floor), src)

    def test_every_script_is_loaded_once(self):
        found = editor.scripts()
        names = [name for name, _ in found]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(names[-1], 'app')                     # it starts the editor, so it comes last
        for name, file in found:
            self.assertTrue(file.is_file(), name)
        self.assertEqual({file for _, file in found if file.parent == editor.EDITOR}, set(editor.EDITOR.glob('*.js')))
        self.assertEqual((editor.EDITOR / 'index.html').read_text(encoding='utf-8').count('<!--scripts-->'), 1)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to exercise the editor scripts')
    def test_a_new_tool_is_only_a_new_file(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / 'editor'
            shutil.copytree(editor.EDITOR, copy)
            # named nowhere else. Each uses a function of hold.js, which editor.py names, and says that it ran
            for name in ('zebra', 'aardvark'):
                (copy / f'{name}.js').write_text(f"if(typeof isHeld!=='function') throw new Error('{name} came too early');\nconsole.error('{name} is loaded');\n", encoding='utf-8')
            page = Path(folder) / 'editor.html'
            with mock.patch.object(editor, 'EDITOR', copy):
                names = [name for name, _ in editor.scripts()]
                editor.write(model.load(root / 'projects/_starter/plan.yaml'), page)
            unnamed = sorted({p.stem for p in copy.glob('*.js')} - {*editor.ORDER, 'app'})   # the two here, and the tools that are named nowhere
            self.assertEqual(names, [*editor.ORDER, *unnamed, 'app'])
            self.assertLessEqual({'aardvark', 'zebra'}, set(unnamed))
            text = page.read_text(encoding='utf-8')
            self.assertNotIn('<!--scripts-->', text)
            begins = lambda name: text.index('<script>' + (copy / f'{name}.js').read_text(encoding='utf-8')[:200])
            self.assertLess(begins(editor.ORDER[-1]), begins('aardvark'))
            self.assertLess(begins('aardvark'), begins('zebra'))
            self.assertLess(begins('zebra'), begins('app'))
            ran = subprocess.run(['node', root / 'tests/editor.cjs', page], capture_output=True, text=True, encoding='utf-8', timeout=60)
            self.assertEqual(ran.returncode, 0, ran.stderr[-600:])
            self.assertEqual([line for line in ran.stderr.split('\n') if line.endswith('is loaded')], ['aardvark is loaded', 'zebra is loaded'])
            self.assertIn('rooms:', ran.stdout)                # the editor still works with them in the page

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to exercise the editor scripts')
    def test_room_review(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), page)
            subprocess.run(['node', root / 'tests/editor.cjs', page, 'room_review'], check=True, timeout=60)

    def test_one_look(self):
        """Text sizes, corners and typefaces come from the few values at the top of the stylesheet, and every dialog has the same frame:
        its title and a cross that closes it in its head, and one of the widths."""
        page = (editor.EDITOR / 'index.html').read_text(encoding='utf-8')
        css = page[page.index('/* end of tokens */'):page.index('</style>')]
        values = re.search(r':root\{--small.*?\}', css, re.S).group(0)
        for name in 'small text body title big ctl-s ctl ctl-l round-s round round-l sans mono dlg-s dlg-m dlg-l dlg-xl'.split():
            self.assertIn(f'--{name}:', values)
        rest = css.replace(values, '')
        # a font inside brackets is a question put to the browser (@supports), not a font that is set
        sizes = set(re.findall(r'font-size:\s*([\d.]+px)', rest))
        sizes |= {size for font in re.findall(r'(?<![-\w(])font:\s*([^;}]+)', rest) for size in re.findall(r'(?<![\w./(,-])([\d.]+px)', font)}
        self.assertEqual(sizes, {'16px'})                      # the one size written out keeps a phone from zooming into a field
        for corner in set(re.findall(r'border-radius:\s*([^;}]+)', rest)):
            self.assertNotRegex(corner, r'[1-9]\d*px', corner)
        faces = set(re.findall(r'font-family:\s*([^;}!]+)', rest)) | {font.split(')')[-1].split('px')[-1].strip() or font for font in re.findall(r'(?<![-\w(])font:\s*([^;}]+)', rest)}
        self.assertEqual({face for face in faces if not re.search(r'var\(--(sans|mono)\)$|^inherit$|Georgia', face) and face}, set())
        own = {'askDialog', 'seatDialog', 'decorDialog'}       # a question that has to be answered, and a screen of its own
        dialogs = re.findall(r'<dialog\b([^>]*)>(.*?)</dialog>', page, re.S)
        self.assertGreater(len(dialogs), 30)
        for attrs, body in dialogs:
            name = re.search(r'id="([^"]+)"', attrs).group(1)
            with self.subTest(dialog=name):
                crosses = re.findall(r'<button\b[^>]*class="dialogX"[^>]*>', body)
                self.assertEqual(len(crosses), 0 if name in own else 1)
                for cross in crosses:
                    self.assertIn('aria-label="Close"', cross)
                    presses = re.search(r'data-closes="([^"]+)"', cross)
                    self.assertTrue(presses or ' id="' in cross)                     # it is the way out itself, or it presses the one there is
                    if presses:
                        self.assertRegex(body, r'<button\b[^>]*\bid="' + presses.group(1) + '"')
                        self.assertLess(body.index(cross), body.index(f'id="{presses.group(1)}"'))
                width = re.search(r'#' + name + r'\{[^}]*?(?<![-\w])width:([^;}]+)', css)
                if width and name not in own:
                    self.assertRegex(width.group(1), r'^var\(--dlg-(s|m|l|xl)\)$')

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to exercise the editor scripts')
    def test_one_function_of_a_name(self):
        """The scripts of the editor share one scope, so a second function of a name takes the place of the first without a word."""
        found = {}
        for script in sorted((Path(__file__).resolve().parents[1] / 'drafttour/editor').glob('*.js')):
            for name in re.findall(r'^(?:async\s+)?function\*?\s+([A-Za-z_$][\w$]*)\s*\(', script.read_text(encoding='utf-8'), re.M):
                found.setdefault(name, []).append(script.name)
        self.assertEqual({name: scripts for name, scripts in found.items() if len(scripts) > 1}, {})

    def test_other_languages(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), page)
            subprocess.run(['node', root / 'tests/editor.cjs', page, 'speech'], check=True, timeout=60)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to exercise the editor scripts')
    def test_device_loss(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), page)
            subprocess.run(['node', root / 'tests/editor.cjs', page, 'device-loss'], check=True, timeout=30)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to exercise the editor scripts')
    def test_export(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            for project in ('_starter', 'lagoon-apartment', 'reef-house'):
                with self.subTest(project=project):
                    src = plans.of(project)
                    original = yaml.safe_load(src.read_text(encoding='utf-8'))
                    editor.write(model.load(src), page)
                    draft = subprocess.check_output(['node', root / 'tests/editor.cjs', page], text=True, encoding='utf-8', timeout=60)
                    edited = yaml.safe_load(draft)
                    model.parse(edited, src)
                    named = [o for f in edited.get('floors', [edited]) for kind in ids.KINDS for o in f.get(kind, [])]
                    self.assertEqual(len({o['id'] for o in named}), len(named))       # each object that can have an id has one of its own
                    self.assertEqual(edited['schema'], ids.SCHEMA)
                    edited = ids.plain(edited)                                         # and nothing else is new
                    item = (edited['floors'][-1] if 'floors' in edited else edited)['items'].pop()
                    self.assertEqual(item['type'], 'rug')
                    self.assertEqual(item['at'][0], 1000)
                    if 'floors' not in original:               # the edits made in editor.cjs
                        for index in (1, 3):
                            original['doors'][0]['at'][index] += 50
                        original['rooms'][0]['rects'][0][2] -= 100
                        original['rooms'][0]['size'][0] -= 100
                        original['dimensions'][1]['across'][1] -= 100
                        original['dimensions'][1]['mm'] -= 100
                        original['dimensions'][1]['line'] -= 50
                    self.assertEqual(edited, original)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to exercise the editor scripts')
    def test_furnishing(self):
        root = Path(__file__).resolve().parents[1]
        raw = yaml.safe_load((root / 'projects/_starter/plan.yaml').read_text(encoding='utf-8'))
        raw['items'] = []
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            src = page.with_name('plan.yaml')
            src.write_text(yaml.safe_dump(raw), encoding='utf-8')
            editor.write(model.load(src), page)
            draft = subprocess.check_output(['node', root / 'tests/editor.cjs', page, 'furnish'], text=True, encoding='utf-8', timeout=60)
            furnished = yaml.safe_load(draft)
            model.parse(furnished, src)
            self.assertEqual(furnished['items'][0]['type'], 'sofa')

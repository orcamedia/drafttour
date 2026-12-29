"""Saving from Studio keeps comments, backups and everything outside the project as it was."""
import base64
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from PIL import Image
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from drafttour import model, studio, workspace

PLAN = '''# Measured on site by hand.
name: Beach flat
ceiling: 2700      # asked the client

outline: [[0, 0], [6000, 0], [6000, 5000], [0, 5000]]
# The north wall is new.
walls:
  - [0, 0, 6000, 150]       # north
  - [0, 4850, 6000, 5000]
  - [0, 150, 150, 4850]
  - [5850, 150, 6000, 4850]
# Door as built, not as drawn.
doors:
  - {at: [2550, 4850, 3450, 5000], swing: up, hinge: left, outside: true}   # sticks
rooms:
  - {name: Room 1, rects: [[150, 150, 5850, 4850]]}
# Ask about the balcony.
'''


def png(colour='red'):
    b = io.BytesIO(); Image.new('RGB', (40, 30), colour).save(b, 'PNG')
    return b.getvalue()


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.root = Path(d.name) / 'projects'
        self.home = self.root / 'flat'; self.home.mkdir(parents=True)
        self.file = self.home / 'plan.yaml'; self.file.write_text(PLAN, encoding='utf-8')

    def draft(self, **change):
        return yaml.safe_dump({**yaml.safe_load(self.file.read_text(encoding='utf-8')), **change}, sort_keys=False)

    def save(self, text, **more):
        return workspace.save(self.home, text, workspace.version(self.file), **more)

    def test_comments_survive(self):
        self.assertEqual(self.save(self.draft()), (workspace.version(self.file), None))
        self.assertEqual(self.file.read_text(encoding='utf-8'), PLAN)
        self.assertFalse((self.home / 'backups').exists())
        _, kept = self.save(self.draft(doors=[dict(at=[1000, 4850, 1900, 5000], swing='up', hinge='left', outside=True)], sun=[1, 2, 3]))
        text = self.file.read_text(encoding='utf-8')
        for note in ('# Measured on site', '# asked the client', '# The north wall is new.', '# north', '# Door as built', '# Ask about the balcony.'):
            self.assertIn(note, text)
        self.assertNotIn('# sticks', text)                 # it was about the door that changed
        self.assertEqual(yaml.safe_load(text)['doors'][0]['at'], [1000, 4850, 1900, 5000])
        self.assertEqual((self.home / 'backups' / kept).read_text(encoding='utf-8'), PLAN)
        gone = yaml.safe_load(text); del gone['sun']
        self.save(yaml.safe_dump(gone, sort_keys=False))
        self.assertNotIn('sun', yaml.safe_load(self.file.read_text(encoding='utf-8')))

    def test_ids_go_into_the_text(self):
        """Studio gives an older plan ids when it saves. What somebody wrote around them stays, on every floor and in every layout."""
        old = PLAN.replace('- {name: Room 1, rects: [[150, 150, 5850, 4850]]}', '''- name: Room 1            # the client calls it the snug
    rects:
      - [150, 150, 5850, 4850]
items:
  - {type: sofa, at: [500, 500, 2500, 1400],   # from the old flat
     face: down}
  - {type: chair, at: [3000, 500, 3500, 1000]}   # {not} sure, "yet"''')
        def tagged(raw):
            for level in raw.get('floors', [raw]):
                level['walls'] = [dict(at=w, id=f'wall-{i}') for i, w in enumerate(level['walls'])]
                for kind in ('doors', 'rooms', 'items'):
                    for i, o in enumerate(level[kind]): o['id'] = '7' if kind == 'doors' else f'{kind[:-1]}-{i}'
            return raw
        floors = 'name: Two\nfloors:\n' + ''.join(f'  - name: {n}\n' + ''.join('    ' + q + '\n' if q else '\n' for q in old.split('ceiling: 2700      # asked the client\n')[1].rstrip().split('\n')) for n in ('Lower', 'Upper'))
        for text in (old, floors):
            want = tagged(yaml.safe_load(text))
            got = workspace.merge(text, yaml.safe_dump(want, sort_keys=False))
            self.assertEqual(yaml.safe_load(got), want)
            for note in ('# north', '# The north wall is new.', '# sticks', '# the client calls it the snug', '# from the old flat', '# {not} sure, "yet"'): self.assertEqual(got.count(note), text.count(note), note)
            self.assertIn('- {at: [0, 0, 6000, 150], id: wall-0}       # north', got)
            self.assertIn('outside: true, id: "7"}   # sticks', got)
        moved = tagged(yaml.safe_load(old)); moved['items'][0]['at'][0] = 600
        got = workspace.merge(old, yaml.safe_dump(moved, sort_keys=False))       # a list with another change is written anew, the others are not
        self.assertEqual(yaml.safe_load(got), moved); self.assertNotIn('old flat', got); self.assertIn('the snug', got)

    def test_any_layout_gives_the_same_plan(self):
        new = self.draft(name='Other: "flat" #2')
        for old in ('{name: a, walls: []}', 'name: &n a\nwalls: *n\n', 'not yaml: [', '- 1\n', '', PLAN.replace('\n', '\r\n'), '---\n' + PLAN + '...\n', 'notes: |\n  a\n\n# b\nname: c'):
            self.assertEqual(yaml.safe_load(workspace.merge(old, new)), yaml.safe_load(new), old)

    def test_refuses_conflicts_and_broken_plans(self):
        seen = workspace.version(self.file)
        self.file.write_text(PLAN.replace('2700', '2600'), encoding='utf-8')
        with self.assertRaises(workspace.Conflict):
            workspace.save(self.home, PLAN, seen)
        self.assertIn('2600', self.file.read_text(encoding='utf-8'))
        _, kept = workspace.save(self.home, PLAN, seen, force=True)
        self.assertIn('2600', (self.home / 'backups' / kept).read_text(encoding='utf-8'))
        before = self.file.read_text(encoding='utf-8')
        with self.assertRaises(model.PlanError):
            self.save(self.draft(rooms=[]))
        self.assertEqual(self.file.read_text(encoding='utf-8'), before)
        self.assertEqual([p.name for p in self.home.glob('.saving*')], [])

    def test_old_backups_go_but_the_first_stays(self):
        _, first = self.save(self.draft(ceiling=2000))
        for n in range(workspace.BACKUPS + 5):
            self.save(self.draft(ceiling=2100 + n))
        kept = sorted(p.name for p in (self.home / 'backups').iterdir())
        self.assertEqual((len(kept), kept[0]), (workspace.BACKUPS + 1, first))

    def test_autosave_keeps_a_version_now_and_then(self):
        from unittest import mock
        from drafttour import studio
        one, clock = studio.Studio(None, self.home, None), [5000]
        def save(ceiling, **more):
            seen = one.save(json.dumps(dict(draft=self.draft(ceiling=ceiling), version=workspace.version(self.file), **more)))
            self.assertEqual(seen['version'], workspace.version(self.file))
            return bool(seen['backup'])
        with mock.patch.object(studio.time, 'monotonic', lambda: clock[0]):
            self.assertTrue(save(2000, auto=True))         # the plan as it was before Studio
            self.assertEqual([save(2001, auto=True), save(2002, auto=True)], [False, False])
            clock[0] += studio.KEEP
            self.assertEqual([save(2003, auto=True), save(2004, auto=True)], [True, False])
            self.assertTrue(save(2005))                    # by hand
            self.assertTrue(save(2006, auto=True))         # so what was saved by hand is kept
            self.assertFalse(save(2007, auto=True))
            self.file.write_text(self.draft(ceiling=2500), encoding='utf-8')
            self.assertTrue(save(2008, auto=True))         # and what another program wrote
        kept = [yaml.safe_load(p.read_text(encoding='utf-8'))['ceiling'] for p in sorted((self.home / 'backups').iterdir())]
        self.assertEqual(kept, [2700, 2002, 2004, 2005, 2500])

    def test_going_back_to_an_earlier_version(self):
        self.assertEqual(workspace.versions(self.home), [])
        self.save(self.draft(ceiling=2000, items=[dict(type='sofa', at=[1000, 1000, 3000, 1900])]))
        (self.home / 'backups/plan-notes.yaml').write_text('name: mine', encoding='utf-8')
        (self.home / 'backups/plan-20200101-000000-000000.yaml').write_text('not: [a plan', encoding='utf-8')
        one, = workspace.versions(self.home)               # what is no plan is not offered
        self.assertFalse(one['same'])
        had = len(yaml.safe_load(PLAN).get('items') or [])
        self.assertEqual(one['counts'].get('items'), [had, 1] if had != 1 else None)
        self.assertLess(abs(one['when'] - __import__('time').time()), 60)
        latest = self.file.read_text(encoding='utf-8')
        with self.assertRaises(workspace.Conflict): workspace.restore(self.home, one['name'], 'other')
        for wrong in ('../plan.yaml', 'plan-notes.yaml', 'plan-20990101-000000-000000.yaml'):
            with self.assertRaises(model.PlanError): workspace.restore(self.home, wrong, workspace.version(self.file))
        self.assertEqual(self.file.read_text(encoding='utf-8'), latest)
        self.assertEqual(workspace.restore(self.home, one['name'], workspace.version(self.file)), workspace.version(self.file))
        self.assertEqual(self.file.read_text(encoding='utf-8'), PLAN)              # with its comments
        new, old = workspace.versions(self.home)
        self.assertEqual((new['same'], old['same']), (False, True))
        workspace.restore(self.home, new['name'], workspace.version(self.file))    # and forward again
        self.assertEqual(self.file.read_text(encoding='utf-8'), latest)

    def test_studio_has_the_same_address_each_time(self):
        import socket
        from unittest import mock
        from drafttour import studio
        with socket.socket() as busy, socket.socket() as spare:
            busy.bind(('127.0.0.1', 0)); busy.listen()
            spare.bind(('127.0.0.1', 0)); free = spare.getsockname()[1]
            spare.close()
            with mock.patch.object(studio, 'PORTS', (busy.getsockname()[1], free)):
                for _ in range(2):
                    with studio.local() as server: self.assertEqual(server.server_port, free)
                with studio.local() as server, studio.local() as other:
                    self.assertEqual(server.server_port, free)
                    self.assertNotIn(other.server_port, studio.PORTS)

    def test_tracing_images_stay_files(self):
        (self.home / 'source').mkdir(); (self.home / 'source/plan.png').write_bytes(png())
        ref = dict(image='source/plan.png', mm_per_px=5, origin_px=[0, 0])
        self.file.write_text(self.draft(reference=ref), encoding='utf-8')
        raw = yaml.safe_load(self.file.read_text(encoding='utf-8'))
        workspace.embed(raw, self.home)
        self.assertTrue(raw['reference']['image'].startswith('data:image/png;base64,'))
        _, kept = self.save(yaml.safe_dump(raw, sort_keys=False))
        self.assertIsNone(kept)                            # the same picture: nothing changed
        raw['reference']['image'] = 'data:image/png;base64,' + base64.b64encode(png('blue')).decode()
        self.save(yaml.safe_dump(raw, sort_keys=False))
        name = yaml.safe_load(self.file.read_text(encoding='utf-8'))['reference']['image']
        self.assertEqual((self.home / name).read_bytes(), png('blue'))
        (self.root / 'secret.png').write_bytes(png())
        raw['reference']['image'] = '../secret.png'
        workspace.embed(raw, self.home)
        self.assertEqual(raw['reference']['image'], '../secret.png')

    def test_a_plan_without_sense_does_not_hide_the_others(self):
        for name, text in dict(endless='name: Endless\noutline: [[0, 0], [.inf, 0], [1, 1]]\nwalls: [[0, 0, .inf, 1]]\n', deep='a: ' + '[' * 3000 + ']' * 3000).items():
            (self.root / name).mkdir(); (self.root / name / 'plan.yaml').write_text(text, encoding='utf-8')
        rows = {r['folder']: r for r in workspace.projects(self.root)}
        self.assertTrue({'flat', 'endless', 'deep'} <= rows.keys())
        self.assertTrue(rows['flat']['sketch']); self.assertIsNone(rows['endless']['sketch'])
        (self.home / 'backups').mkdir(exist_ok=True); (self.home / 'backups/plan-20260101-000000-000000.yaml').write_text((self.root / 'endless/plan.yaml').read_text(encoding='utf-8'), encoding='utf-8')
        self.assertEqual([v for v in workspace.versions(self.home) if v['name'].startswith('plan-20260101')], [])

    def test_create(self):
        self.assertEqual([workspace.create(self.root, n) for n in ('Villa "A": #1', 'Villa A 1', 'ދިވެހި', '../up')], ['villa-a-1', 'villa-a-1-2', 'project', 'up'])
        self.assertEqual(model.load(self.root / 'villa-a-1/plan.yaml').name, 'Villa "A": #1')
        self.assertEqual(model.load(self.root / 'project/plan.yaml').name, 'ދިވެހި')
        for name in ('', '  ', 'x' * 81):
            with self.assertRaises(ValueError):
                workspace.create(self.root, name)
        (self.root / 'broken').mkdir(); (self.root / 'broken/plan.yaml').write_text('a: [', encoding='utf-8')
        rows = {r['folder']: r for r in workspace.projects(self.root)}
        self.assertIsNone(rows['broken']['sketch'])
        self.assertEqual(len(rows['flat']['sketch']['walls']), 4)

    def test_copy_brings_its_files(self):
        home = self.root / '_firm'
        (home / 'brand').mkdir(parents=True)
        (home / 'brand/logo.png').write_bytes(png())
        (home / 'own.glb').write_bytes((ROOT / 'drafttour/library/sofa_2.glb').read_bytes())
        (home / 'private.png').write_bytes(png('blue'))
        (self.root / 'secret.png').write_bytes(png())
        text = self.draft(brand=dict(firm='Acme', logo='brand/logo.png'), items=[dict(type='box', at=[3000, 2500], model='own.glb')], notes=['../secret.png', 'nothing.png'])
        (home / 'plan.yaml').write_text(text, encoding='utf-8')
        desk = studio.Desk(self.root, None)
        status, body, *_ = self.post(desk, '/copy', desk.studio('_firm').token, name='Villa', draft=text)
        self.assertEqual(status, 200, body)
        made = self.root / json.loads(body)['folder']
        self.assertEqual(model.load(made / 'plan.yaml').name, 'Villa')
        self.assertEqual(sorted(p.relative_to(made).as_posix() for p in made.rglob('*') if p.is_file()), ['brand/logo.png', 'own.glb', 'plan.yaml'])

    def post(self, desk, path, token, **job):
        h = studio.Handler.__new__(studio.Handler)
        h.server = SimpleNamespace(desk=desk, host='127.0.0.1:1')
        data = json.dumps(job).encode()
        h.path, h.rfile, h.respond = path, io.BytesIO(data), Mock()
        h.headers = {'Host': h.server.host, 'Cookie': desk.door.cookie(h.server.host).split(';')[0], 'Origin': 'http://127.0.0.1:1', 'X-Studio': token, 'Content-Length': str(len(data))}
        h.do_POST()
        return h.respond.call_args.args

    def test_requests(self):
        desk = studio.Desk(self.root, None)
        flat = desk.studio('flat')
        for name in ('..', '../flat', '.', '', 'nothing', 'flat/../flat'):
            self.assertIsNone(desk.studio(name))
        seen = workspace.version(self.file)
        self.assertEqual(self.post(desk, '/save', '', draft=PLAN, version=seen)[0], 403)
        self.assertEqual(self.post(desk, '/save', desk.token, draft=PLAN, version=seen)[0], 404)
        self.assertEqual(self.post(desk, '/new', flat.token, name='x')[0], 404)
        self.assertEqual(self.post(desk, '/save', flat.token, draft=PLAN, version='old')[0], 409)
        status, body, _ = self.post(desk, '/save', flat.token, draft=self.draft(ceiling=2500), version=seen)
        self.assertEqual((status, json.loads(body)['version']), (200, workspace.version(self.file)))
        made = json.loads(self.post(desk, '/new', desk.token, name='Scan', drawing=dict(name='a.PNG', data=base64.b64encode(png()).decode()))[1])['folder']
        scan = desk.studio(made)
        self.assertEqual(self.post(desk, '/drawing', scan.token)[:2], (200, png()))
        self.assertEqual(self.post(desk, '/drawing', scan.token)[0], 400)
        self.assertEqual(self.post(desk, '/new', desk.token, name='x', drawing=dict(name='a.exe', data=''))[0], 400)
        self.assertFalse((self.root / 'x').exists())

    def test_examples_are_not_written(self):
        for name in workspace.EXAMPLES:
            file = workspace.HOME / name / 'plan.yaml'
            before = file.read_bytes()
            with self.assertRaises(ValueError):
                workspace.save(file.parent, before.decode(), workspace.version(file), force=True)
            self.assertEqual(file.read_bytes(), before)

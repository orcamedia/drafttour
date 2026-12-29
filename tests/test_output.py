import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import plans

from drafttour import model, output, studio

PROJECTS = Path(__file__).resolve().parents[1] / 'projects'


class OutputTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name) / 'house'
        shutil.copytree(plans.of('reef-house').parent, self.project, ignore=shutil.ignore_patterns('output'))
        self.out = self.project / 'output'
        self.desk = studio.Desk(self.project.parent, None)
        self.session = self.desk.studio('house')

    def build(self, **options):
        return output.write(model.load(self.project / 'plan.yaml', self.project), self.project, self.out, 'house', **options)

    def ask(self, method, path, body=b'', **headers):
        handler = studio.Handler.__new__(studio.Handler)
        handler.server = SimpleNamespace(desk=self.desk, host='127.0.0.1:7890')
        handler.path, handler.rfile, handler.respond = path, io.BytesIO(body), Mock()
        handler.headers = {'Host': handler.server.host, 'Cookie': self.desk.door.cookie(handler.server.host).split(';')[0], 'Origin': 'http://' + handler.server.host, 'X-Studio': self.session.token, 'Content-Length': str(len(body)), **headers}
        getattr(handler, 'do_' + method)()
        return handler.respond.call_args.args

    def version(self):
        return json.dumps(dict(version=studio.workspace.version(self.project / 'plan.yaml'))).encode()

    def test_every_file(self):
        made = self.build(client_packet=True, review=True)
        self.assertEqual(made.files, sorted(p.name for p in self.out.iterdir()))
        for name in ('house-floor-plan-ground-floor.dxf', 'house-floor-plan-first-floor.pdf', 'house-sales-plan-ground-floor.pdf', 'house-sales-plan-first-floor.png', 'house-room-schedule.csv', 'house-door-window-schedule.csv', 'house-door-window-schedule-2.png', 'house-tour.html', 'house-packet.html', 'house-review.html'):
            self.assertIn(name, made.files)
        self.assertTrue(made.baked)
        self.assertNotIn('const LIGHT=null', (self.out / 'house-tour.html').read_text(encoding='utf-8'))
        self.assertNotIn('house-packet.html', self.build().files)

    def test_a_failed_build_keeps_the_last_files(self):
        self.build(client_packet=True)
        before = {p.name: p.read_bytes() for p in self.out.iterdir()}
        with patch('drafttour.output.web.write', side_effect=OSError(28, 'No space left')), self.assertRaises(OSError):
            self.build()
        with self.assertRaisesRegex(output.BuildError, 'Unknown photo room'):
            self.build(photos=[('Nowhere', 'x.png')])
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, before)

    def test_old_schedule_pages_go_but_other_files_stay(self):
        self.out.mkdir()
        for name in ('house-door-window-schedule-7.png', 'house-door-window-schedule-notes.txt', 'house-room-schedule-7.png', 'house-room-schedule-notes.png', 'letter.pdf', 'house-sales-plan-attic.pdf', 'house-sales-plan.png', 'house-sales-plan-notes.txt'):
            (self.out / name).write_text('x', encoding='utf-8')
        self.build()
        self.assertFalse((self.out / 'house-room-schedule-7.png').exists() or (self.out / 'house-door-window-schedule-7.png').exists())
        self.assertTrue((self.out / 'house-door-window-schedule-notes.txt').exists())
        self.assertFalse((self.out / 'house-sales-plan-attic.pdf').exists() or (self.out / 'house-sales-plan.png').exists())      # of a floor with another name now
        self.assertTrue((self.out / 'house-sales-plan-notes.txt').exists() and (self.out / 'house-sales-plan-ground-floor.png').exists())
        self.assertTrue((self.out / 'house-room-schedule-notes.png').exists() and (self.out / 'letter.pdf').exists())

    def test_floors_with_nearly_one_name_keep_their_own_sheets(self):
        plan = self.project / 'plan.yaml'
        text = plan.read_text(encoding='utf-8')
        plan.write_text(text.replace('name: Ground floor', 'name: Étage').replace('name: First floor', 'name: tage'), encoding='utf-8')
        first = {n for n in self.build().files if 'floor-plan' in n or 'sales-plan' in n}
        self.assertEqual(first, {f'house-{kind}{end}' for kind, ends in (('floor-plan', ('dxf', 'pdf', 'png')), ('sales-plan', ('pdf', 'png'))) for e in ends for end in (f'-tage.{e}', f'-tage-2.{e}')})
        (self.out / 'house-floor-plan-notes.txt').write_text('x', encoding='utf-8')
        plan.write_text(text, encoding='utf-8')            # other names: the sheets of the old ones go
        made = self.build().files
        self.assertEqual({p.name for p in self.out.glob('house-*-plan*')}, {n for n in made if '-plan' in n} | {'house-floor-plan-notes.txt'})

    def test_a_dollar_is_a_dollar(self):
        plan = self.project / 'plan.yaml'
        raw = model.read_yaml(plan.read_text(encoding='utf-8'))
        raw['name'], raw['area'] = 'Under $100_$200', 'About $5 ^ $6'
        room = raw['floors'][0]['rooms'][0]
        room['name'], room['label'] = 'Shop $\\foo$', 'Shop $5 to $9'
        del raw['tour']
        for finish in raw['floors'][0].get('wall_finishes', []): finish.pop('line', None); finish['room'] = room['name']
        raw['brand'] = dict(raw.get('brand') or {}, firm='Homes $1 to $2', disclaimer='Paid $50 deposit, 5% ^ of $900')
        m = model.parse(raw, plan, self.project)
        seen = []
        from matplotlib.text import Text
        real = Text._preprocess_math
        with patch.object(Text, '_preprocess_math', lambda self, s: seen.append((s, real(self, s)[1])) or real(self, s)):
            output.write(m, self.project, self.out, 'house')
        self.assertTrue(any('$' in s for s, _ in seen))
        self.assertEqual([s for s, how in seen if how], [])

    def test_missing_reference_is_a_warning(self):
        m = model.load(self.project / 'plan.yaml', self.project)
        m.floors[0].reference = dict(image='source/gone.png', origin_px=[0, 0], mm_per_px=5)
        made = output.write(m, self.project, self.out, 'house')
        self.assertIn('Cannot open reference image', made.warnings[-1])
        self.assertIn('house-tour.html', made.files)

    def test_studio_builds_and_offers_only_those_files(self):
        self.assertEqual(self.ask('GET', '/p/house/output/house-tour.html')[0], 404)
        self.assertEqual(self.ask('POST', '/build', self.version(), Origin='https://example.com')[0], 403)
        self.assertEqual(self.ask('POST', '/build', b'{"version":"old"}')[0], 409)
        self.assertFalse(self.out.exists())
        status, body, _ = self.ask('POST', '/build', self.version())
        result = json.loads(body)
        self.assertEqual((status, result['baked'], result['stale']), (200, True, False))
        self.assertIn('house-review.html', [f['name'] for f in result['files']])
        for f in result['files']:
            status, content, _ = self.ask('GET', '/p/house/output/' + f['name'])
            self.assertEqual((status, len(content)), (200, f['size']))
        (self.out / 'private.txt').write_text('x', encoding='utf-8')
        for path in ('private.txt', '..%2Fplan.yaml', '%2Fetc%2Fhosts', '../plan.yaml'):
            self.assertEqual(self.ask('GET', '/p/house/output/' + path)[0], 404, path)
        self.assertEqual(self.ask('GET', '/p/house/output/house-tour.html', Host='example.com')[0], 404)

    def test_examples_are_not_built_in_place(self):
        self.desk = studio.Desk(PROJECTS, None)
        self.session = self.desk.studio('_starter')
        with patch('drafttour.output.write') as write:
            self.assertEqual(self.ask('POST', '/build', b'{"version":""}')[0], 400)
            write.assert_not_called()


if __name__ == '__main__':
    unittest.main()

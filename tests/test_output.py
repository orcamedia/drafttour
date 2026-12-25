import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from drafttour import model, output, studio

PROJECTS = Path(__file__).resolve().parents[1] / 'projects'


class OutputTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name) / 'house'
        shutil.copytree(PROJECTS / 'reef-house', self.project, ignore=shutil.ignore_patterns('output'))
        self.out = self.project / 'output'
        self.desk = studio.Desk(self.project.parent, None)
        self.session = self.desk.studio('house')

    def build(self, **options):
        return output.write(model.load(self.project / 'plan.yaml', self.project), self.project, self.out, 'house', **options)

    def ask(self, method, path, body=b'', **headers):
        handler = studio.Handler.__new__(studio.Handler)
        handler.server = SimpleNamespace(desk=self.desk, host='127.0.0.1:7890')
        handler.path, handler.rfile, handler.respond = path, io.BytesIO(body), Mock()
        handler.headers = {'Host': handler.server.host, 'Origin': 'http://' + handler.server.host, 'X-Studio': self.session.token, 'Content-Length': str(len(body)), **headers}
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

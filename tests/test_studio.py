import base64
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import yaml
from PIL import Image

from drafttour import cad, model, studio


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.project = Path(__file__).resolve().parents[1] / 'projects/_starter'
        source = self.project / 'plan.yaml'
        self.raw = yaml.safe_load(source.read_text(encoding='utf-8'))
        self.desk = studio.Desk(self.project.parent, 'example/plans')
        self.session = self.desk.studio('_starter')

    def request(self, path, body, **overrides):
        # Run the actual request handler without opening a listening socket.
        handler = studio.Handler.__new__(studio.Handler)
        handler.server = SimpleNamespace(desk=self.desk, host='127.0.0.1:7890')
        data = body.encode()
        handler.path = path
        handler.headers = {'Host': handler.server.host, 'Cookie': self.desk.door.cookie(handler.server.host).split(';')[0], 'Origin': 'http://' + handler.server.host,
                           'X-Studio': self.session.token, 'Content-Length': str(len(data)), **overrides}
        handler.rfile = io.BytesIO(data)
        handler.respond = Mock()
        handler.do_POST()
        return handler.respond.call_args.args

    @patch('drafttour.design.HTTPConnection')
    def test_design(self, connect):
        self.session.assistant = ''
        job = json.dumps(dict(request='Make it cosy', rooms=['Study'], draft='private'))
        self.assertEqual(self.request('/design', job)[0], 400)
        self.session.assistant = 'test-model'
        self.assertEqual(self.request('/design', job, Origin='https://example.org')[0], 403)
        connect.assert_not_called()
        response = connect.return_value.getresponse.return_value
        response.status = 200
        edits = [['light', 'warmer']]
        response.read.return_value = json.dumps(dict(message=dict(content=json.dumps(dict(edits=edits))))).encode()
        status, body, mime = self.request('/design', job)
        self.assertEqual((status, json.loads(body), mime), (200, edits, 'application/json'))
        connect.assert_called_once_with('127.0.0.1', 11434, timeout=60)
        call = connect.return_value.request.call_args.args
        self.assertEqual(call[:2], ('POST', '/api/chat'))
        self.assertNotIn('private', call[2])
        self.assertNotIn(self.session.token, call[2])
        response.read.return_value = b'not JSON'
        self.assertEqual(self.request('/design', job)[0], 400)
        self.assertIsNone(self.session.key)

    @patch('drafttour.design.HTTPConnection')
    def test_reference_photo(self, connect):
        self.session.assistant = 'local-vision'
        jpeg = io.BytesIO()
        Image.new('RGB', (64, 64), '#adcdef').save(jpeg, 'JPEG')
        image = base64.b64encode(jpeg.getvalue()).decode()
        job = json.dumps(dict(task='makeover', image=image, rooms=['private room'], draft='private plan'))
        for bad in ('not base64', 'YQ==', 'A' * 62000):
            self.assertEqual(self.request('/design', json.dumps(dict(task='makeover', image=bad)))[0], 400)
        connect.assert_not_called()
        response = connect.return_value.getresponse.return_value
        response.status = 200
        match = dict(style='Japandi', material='tile', wall='#fefefe', floor='#554433', wood='#ccbb99', fabric='#769785')
        for change in ({}, {'wall': 'url(bad)'}, {'style': 'unknown'}, {'material': 'custom'}, {'extra': 'no'}):
            response.read.return_value = json.dumps(dict(message=dict(content=json.dumps(match | change)))).encode()
            result = self.request('/design', job)
            self.assertEqual(result[0], 400 if change else 200)
            if not change:
                self.assertEqual(json.loads(result[1]), match)
        request = connect.return_value.request.call_args.args[2]
        self.assertNotIn('private', request)
        self.assertEqual(json.loads(request)['messages'][1]['images'], [image])

    @patch('drafttour.design.HTTPConnection')
    def test_floorplan_brief(self, connect):
        self.session.assistant = 'local'
        job = json.dumps(dict(task='floorplan', request='9x8 m studio', rooms=['private'], draft='private'))
        response = connect.return_value.getresponse.return_value
        response.status = 200
        for spec, expected in [({'width': 9, 'depth': 8, 'rooms': ['studio', 'bathroom']}, 200),
                               ({'area': 90, 'rooms': ['open', 'bathroom']}, 200),
                               ({'walls': []}, 400)]:
            response.read.return_value = json.dumps(dict(message=dict(content=json.dumps(spec)))).encode()
            status, body, *_ = self.request('/design', job)
            self.assertEqual(status, expected)
            if status == 200:
                self.assertEqual(json.loads(body), spec)
            payload = connect.return_value.request.call_args.args[2]
            self.assertNotIn('private', payload)
            self.assertEqual(json.loads(payload)['messages'][1]['content'], '9x8 m studio')

    def test_render_is_local_and_does_not_change_publish_key(self):
        draft = yaml.safe_dump(self.raw)
        key = self.request('/generate', draft)[3]
        job = dict(draft=draft, room='Living room', kind='both', quality='draft')
        def make_gallery(m, out, rooms, still, panorama, width, samples, job):
            self.assertEqual((rooms, still, panorama, width, samples), (['Living room'], True, True, 640, 4))
            (out/'gallery.html').write_text('gallery', encoding='utf-8')
            return [1, 2]
        with patch('drafttour.studio.render.run', side_effect=make_gallery) as run, patch('drafttour.studio.render.missing', return_value=''), \
                patch('drafttour.studio.render.photographer', return_value=None):       # as on a computer without Blender or Cycles. With them, each quality has more rays: see test_render
            self.assertEqual(self.request('/render', json.dumps(job), Origin='https://example.com')[0], 403)
            self.assertEqual(self.request('/render', json.dumps(dict(job, quality='bad')))[0], 400)
            self.assertEqual(self.request('/render', json.dumps(dict(job, room='Attic')))[0], 400)
            self.assertEqual(self.request('/render', json.dumps(job))[0], 200)
            self.desk.jobs.thread.join(10)
            self.assertEqual(json.loads(self.request('/job', '{}')[1])['result'], dict(count=2))     # an example, so nothing is saved
            self.assertEqual(self.request('/gallery', '{}')[:2], (200, b'gallery'))
            run.assert_called_once()
        self.assertEqual(self.session.key, key)
        rays = []                                          # Blender is given more rays for a pixel: its pictures are finished sooner all the same

        def by_blender(m, out, rooms, still, panorama, width, samples, job):
            rays.append((width, samples))
            (out/'gallery.html').write_text('gallery', encoding='utf-8')
            return [1]
        for quality in ('draft', 'standard', 'high'):
            with patch('drafttour.studio.render.run', side_effect=by_blender), patch('drafttour.studio.render.missing', return_value=''), patch('drafttour.studio.render.photographer', return_value=('blender', 'node', False)):
                self.assertEqual(self.request('/render', json.dumps(dict(job, quality=quality)))[0], 200)
                self.desk.jobs.thread.join(10)
        self.assertEqual(rays, [(640, 32), (1280, 128), (2048, 256)])

    @patch('drafttour.studio.github')
    def test_a_360_tour_is_made_and_published(self, gh):
        self.raw['lighting'] = dict(night=True)
        draft, asked = yaml.safe_dump(self.raw), []
        key = self.request('/generate', draft)[3]

        def make(m, out, width, samples, job):
            asked.append((width, samples))
            out.write_text('around', encoding='utf-8')
            return [1] * 6
        ask = lambda quality='standard': self.request('/render', json.dumps(dict(draft=draft, room='', kind='tour', quality=quality)))
        with patch('drafttour.studio.pano.tour', side_effect=make), patch('drafttour.studio.render.missing', return_value='') as missing, patch('drafttour.studio.render.photographer', return_value=('blender', 'node', False)):
            for quality in ('draft', 'standard', 'high'):
                self.assertEqual(ask(quality)[0], 200)
                self.desk.jobs.thread.join(10)
            missing.return_value = 'Install it.'
            self.assertEqual(ask()[:2], (400, b'Install it.'))
        self.assertEqual(asked, [(1024, 32), (2048, 64), (4096, 64)])
        done = json.loads(self.request('/job', '{}')[1])['result']
        self.assertEqual((done['count'], done['night'], done['file'][-9:]), (3, True, '-360.html'))
        self.assertEqual(self.request('/gallery', '{}')[:2], (200, b'around'))
        gh.assert_not_called()
        gh.side_effect = [dict(source=dict(branch='main', path='/docs'), html_url='https://example.github.io/plans/'), dict(login='author', id=42), dict(content={})]
        status, body, _ = self.request('/publish', done['tour'])
        self.assertEqual((status, json.loads(body)['url']), (200, f"https://example.github.io/plans/tours/{done['tour']}/"))
        self.assertEqual(base64.b64decode(gh.call_args.args[1]['content']), b'around')
        self.assertEqual(self.request('/publish', done['tour'])[1], body)      # once only
        self.assertEqual(gh.call_count, 3)
        self.assertEqual(self.session.key, key)            # the 3D tour is still the one that was generated

    @patch('drafttour.studio.github')
    def test_generate_and_publish(self, gh):
        self.raw['name'] = 'Edited studio'
        self.raw['reference'] = dict(image='data:image/png;base64,YWJj', mm_per_px=5, origin_px=[0, 0])
        status, page, mime, key = self.request('/generate', yaml.safe_dump(self.raw))
        self.assertEqual(status, 200)
        self.assertIn('text/html', mime)
        self.assertIn(b'Edited studio', page)
        self.assertIn(b'const PLAN=', page)
        self.assertNotIn(self.session.token.encode(), page)
        self.assertNotIn(b'YWJj', page)
        self.assertNotIn(b'const DATA=', page)
        gh.assert_not_called()
        gh.side_effect = [dict(source=dict(branch='main', path='/docs'), html_url='https://example.github.io/plans/'),
                          dict(login='author', id=42), dict(content={})]
        status, body, _ = self.request('/publish', key)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)['url'], f'https://example.github.io/plans/tours/{key}/')
        path, payload = gh.call_args.args
        self.assertEqual(path, f'repos/example/plans/contents/docs/tours/{key}/index.html')
        self.assertEqual(base64.b64decode(payload['content']), page)
        self.assertEqual(payload['author'], payload['committer'])
        self.assertEqual(payload['author']['email'], '42+author@users.noreply.github.com')
        self.assertNotIn('sha', payload)
        self.assertEqual(self.request('/publish', key)[1], body)
        self.assertEqual(gh.call_count, 3)

    @patch('drafttour.studio.github')
    def test_reject_stale_or_external_requests(self, gh):
        draft = yaml.safe_dump(self.raw)
        old = self.request('/generate', draft)[3]
        key = self.request('/generate', draft)[3]
        self.assertEqual(self.request('/publish', old)[0], 400)
        for override in [{'Origin': 'https://example.com'}, {'Host': 'example.com'}, {'X-Studio': ''}]:
            self.assertEqual(self.request('/publish', key, **override)[0], 403)
        self.assertEqual(self.request('/generate', 'walls: []')[0], 400)
        gh.assert_not_called()

    @patch('drafttour.studio.github')
    def test_publishing_needs_a_repository(self, gh):
        self.desk = studio.Desk(self.project.parent, None)
        self.session = self.desk.studio('_starter')
        status, _, _, key = self.request('/generate', yaml.safe_dump(self.raw))
        self.assertEqual(status, 200)
        status, body = self.request('/publish', key)
        self.assertEqual(status, 400)
        self.assertIn(b'--pages-repo', body)
        gh.assert_not_called()
        for name in ('', 'plans', 'example/..', 'a/b/c'):
            with self.assertRaises(studio.StudioError):
                studio.Studio(None, self.project, name)

    @patch('drafttour.studio.github')
    def test_unsupported_pages_config(self, gh):
        gh.return_value = dict(build_type='workflow', html_url='https://example.github.io/')
        key = self.request('/generate', yaml.safe_dump(self.raw))[3]
        self.assertEqual(self.request('/publish', key)[0], 400)
        self.assertEqual(gh.call_count, 1)

    def test_packet_is_private(self):
        self.raw['name'] = 'Edited client packet'
        status, page, mime = self.request('/generate', yaml.safe_dump(self.raw), **{'X-Client-Packet': '1'})
        self.assertEqual(status, 200)
        self.assertIn('text/html', mime)
        self.assertIn(b'Edited client packet', page)
        self.assertIn(b'Download reviewed HTML', page)
        self.assertNotIn(self.session.token.encode(), page)
        self.assertIsNone(self.session.page)
        self.assertEqual(self.request('/generate', 'x', **{'X-Client-Packet': '1', 'X-Studio': 'wrong'})[0], 403)

    def test_written_sizes(self):
        from tests.test_sizes import sheet_pdf
        data = base64.b64encode(sheet_pdf()).decode()
        status, body, _ = self.request('/sizes', json.dumps(dict(data=data, page=1)))
        self.assertEqual((status, sorted(w['text'] for w in json.loads(body)['words'])), (200, ['4200', '8000']))
        self.assertEqual(self.request('/sizes', json.dumps(dict(data=data)), **{'X-Studio': ''})[0], 403)
        self.assertEqual(self.request('/sizes', json.dumps(dict(image='nothing')))[0], 400)

    def test_pdf_page(self):
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(model.load(self.project.parent / 'lagoon-apartment/plan.yaml'), Path(folder), 'flat')
            data = base64.b64encode((Path(folder) / 'flat.pdf').read_bytes()).decode()
        status, body, _ = self.request('/page', json.dumps(dict(data=data, clip=[0, 0, .5, .5])))
        read = json.loads(body)
        self.assertEqual((status, read['pages'], read['clip']), (200, 1, [0, 0, .5, .5]))
        self.assertEqual(self.request('/page', json.dumps(dict(data=data)), **{'X-Studio': ''})[0], 403)
        job = dict(name='Flat', data=data, page=dict(number=1, clip=[0, 0, .75, 1], scale=75))
        read = json.loads(self.request('/import', json.dumps(job))[1])
        self.assertEqual((len(read['doc']['doors']), len(read['doc']['windows'])), (5, 10))
        self.assertIn('wall', [k['kind'] for k in read['layers']])
        x, y = read['doc']['reference']['origin_px']       # the page lies under the plan
        step = read['doc']['reference']['mm_per_px']
        dark = Image.open(io.BytesIO(base64.b64decode(read['doc']['reference']['image'].split(',')[1]))).convert('L')
        for at, ink in (((100, 100), True), ((14900, 100), True), ((10100, 8000), True), ((-300, -300), False)):
            self.assertEqual(dark.getpixel((round(x + at[0] / step), round(y + at[1] / step))) < 200, ink, at)
        for wrong in (dict(scale=0), dict(scale='x'), dict(clip=[0]), dict(number=3)):
            self.assertEqual(self.request('/import', json.dumps(dict(job, page=job['page'] | wrong)))[0], 400, wrong)
        for wrong in (dict(page=2), dict(page='x'), dict(clip=[0]), dict(clip='abcd'), dict(data='?'), dict(data='')):
            self.assertEqual(self.request('/page', json.dumps(dict(dict(data=data), **wrong)))[0], 400, wrong)

    def test_import_dwg(self):
        data = base64.b64encode(b'AC1032 a closed drawing').decode()
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(model.load(self.project.parent / 'lagoon-apartment/plan.yaml'), Path(folder), 'flat')
            drawing = (Path(folder) / 'flat.dxf').read_bytes()
        with patch('drafttour.dwg.converter', return_value=None):
            read = json.loads(self.request('/import', json.dumps(dict(name='Flat', data=data)))[1])
        self.assertIn('ODA File Converter', read['error'])
        self.assertEqual(read['layers'], [])
        with patch('drafttour.dwg.to_dxf', return_value=drawing):
            read = json.loads(self.request('/import', json.dumps(dict(name='Flat', data=data)))[1])
        self.assertTrue(read['doc']['walls'] and read['doc']['doors'])

    def test_import_every_layer(self):
        with tempfile.TemporaryDirectory() as folder:
            cad.draw(model.load(self.project.parent / 'lagoon-apartment/plan.yaml'), Path(folder), 'flat')
            data = base64.b64encode((Path(folder) / 'flat.dxf').read_bytes()).decode()
        before = sorted(self.project.rglob('*'))
        job = dict(name='Flat', data=data)
        self.assertEqual(self.request('/import', json.dumps(job), **{'X-Studio': ''})[0], 403)
        status, body, _ = self.request('/import', json.dumps(job))
        self.assertEqual(status, 200)
        read = json.loads(body)
        for key in ('walls', 'doors', 'windows', 'rooms', 'dimensions'):
            self.assertTrue(read['doc'][key], key)
        self.assertEqual((read['doc']['name'], read['unit']), ('Flat', 'mm'))
        self.assertTrue(read['doc']['reference']['image'].startswith('data:image/png;base64,'))
        model.parse(read['doc'], Path('draft.yaml'))
        kinds = {k['name']: k['kind'] for k in read['layers']}
        self.assertEqual((kinds['A-WALL'], kinds['A-DOOR']), ('wall', 'door'))
        # without its walls the drawing cannot be read, but the layers are still listed so that they can be changed
        out = {name: 'ignore' for name, kind in kinds.items() if kind == 'wall'}
        read = json.loads(self.request('/import', json.dumps(dict(job, layers=out)))[1])
        self.assertIn('No wall layer', read['error'])
        self.assertNotIn('--layer', read['error'])
        self.assertEqual(next(k['kind'] for k in read['layers'] if k['name'] == 'A-WALL'), 'ignore')
        for wrong in (dict(layers={'A-WALL': 'roof'}), dict(units='miles'), dict(data='?')):
            self.assertEqual(self.request('/import', json.dumps(dict(job, **wrong)))[0], 400)
        self.assertIn('error', json.loads(self.request('/import', json.dumps(dict(job, data=base64.b64encode(b'no drawing').decode())))[1]))
        self.assertEqual(sorted(self.project.rglob('*')), before)

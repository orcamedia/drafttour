import base64
import io
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import yaml

from plan2tour import model, studio


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.project = Path(__file__).resolve().parents[1] / 'projects/_starter'
        source = self.project / 'plan.yaml'
        self.raw = yaml.safe_load(source.read_text())
        self.session = studio.Studio(model.load(source), self.project, 'example/plans')

    def request(self, path, body, **overrides):
        # Run the actual request handler without opening a listening socket.
        handler = studio.Handler.__new__(studio.Handler)
        handler.server = SimpleNamespace(studio=self.session, host='127.0.0.1:7890')
        data = body.encode()
        handler.path = path
        handler.headers = {'Host': handler.server.host, 'Origin': 'http://' + handler.server.host,
                           'X-Studio': self.session.token, 'Content-Length': str(len(data)), **overrides}
        handler.rfile = io.BytesIO(data)
        handler.respond = Mock()
        handler.do_POST()
        return handler.respond.call_args.args

    @patch('plan2tour.studio.github')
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

    @patch('plan2tour.studio.github')
    def test_reject_stale_or_external_requests(self, gh):
        draft = yaml.safe_dump(self.raw)
        old = self.request('/generate', draft)[3]
        key = self.request('/generate', draft)[3]
        self.assertEqual(self.request('/publish', old)[0], 400)
        for override in [{'Origin': 'https://example.com'}, {'Host': 'example.com'}, {'X-Studio': ''}]:
            self.assertEqual(self.request('/publish', key, **override)[0], 403)
        self.assertEqual(self.request('/generate', 'walls: []')[0], 400)
        gh.assert_not_called()

    @patch('plan2tour.studio.github')
    def test_publishing_needs_a_repository(self, gh):
        self.session = studio.Studio(model.load(self.project / 'plan.yaml'), self.project, None)
        status, _, _, key = self.request('/generate', yaml.safe_dump(self.raw))
        self.assertEqual(status, 200)
        status, body = self.request('/publish', key)
        self.assertEqual(status, 400)
        self.assertIn(b'--pages-repo', body)
        gh.assert_not_called()
        for name in ('', 'plans', 'example/..', 'a/b/c'):
            with self.assertRaises(studio.StudioError):
                studio.Studio(None, self.project, name)

    @patch('plan2tour.studio.github')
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

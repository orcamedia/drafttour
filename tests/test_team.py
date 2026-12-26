import json
import os
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from drafttour import places, studio, team, workspace

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = 'right password ü'


class TeamTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.plan = self.data / 'projects/flat/plan.yaml'
        self.plan.parent.mkdir(parents=True)
        self.plan.write_text((ROOT / 'projects/_starter/plan.yaml').read_text(encoding='utf-8'))
        self.start()

    def start(self, password=PASSWORD):
        server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.team = team.Team(password, self.data)
        self.desk = server.desk = studio.Desk(places.Shelf(self.data / 'projects', None, self.data / 'firm'), None, ['headset'], self.team)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.port = server.server_port
        quiet = patch.object(studio.Handler, 'log_message')
        quiet.start()
        self.addCleanup(quiet.stop)

    def ask(self, method, path, body=None, cookie='', **headers):
        c = HTTPConnection('127.0.0.1', self.port, timeout=10)
        here = {'Host': 'plans.example', 'Origin': 'https://plans.example', 'Cookie': cookie} | {k.replace('_', '-'): v for k, v in headers.items()}
        c.request(method, path, body, here)
        answer = c.getresponse()
        out = answer.status, answer.read(), dict(answer.getheaders())
        c.close()
        return out

    def sign_in(self, name, password=PASSWORD, to='/', **headers):
        return self.ask('POST', '/login', urlencode(dict(name=name, password=password, to=to)), **headers)

    def cookie(self, name):
        return self.sign_in(name)[2]['Set-Cookie'].split(';')[0]

    def post(self, path, page, cookie, **job):
        status, body, _ = self.ask('POST', path, json.dumps(job), cookie, X_Studio=self.desk.studio('flat').token, X_Page=page)
        return status, json.loads(body) if status == 200 else body.decode()

    def test_nothing_without_signing_in(self):
        token = self.desk.studio('flat').token
        for path in ('/', '/p/flat/', '/p/flat/output/flat-tour.html', '/p/none/', '/health/../p/flat/'):
            status, body, _ = self.ask('GET', path)
            self.assertEqual((status, b'Team password' in body, token.encode() in body), (401, True, False), path)
        self.assertEqual(self.ask('GET', '/health')[:2], (200, b'ok'))
        self.assertEqual(self.ask('POST', '/save', '{}', X_Studio=token)[0], 403)
        for cookie in ('drafttour=x', 'drafttour=W10=.00', 'drafttour=' + 'é.é', self.cookie('A')[:-1] + 'x'):
            self.assertEqual(self.ask('GET', '/', cookie=cookie.encode('latin-1', 'replace').decode('latin-1'))[0], 401)

    def test_signing_in(self):
        status, _, headers = self.sign_in(' Aisha\n<b> ', to='/p/flat/')
        self.assertEqual((status, headers['Location']), (303, '/p/flat/'))
        for part in ('HttpOnly', 'SameSite=Lax', 'Secure'):
            self.assertIn(part, headers['Set-Cookie'])
        self.assertNotIn('Secure', self.sign_in('A', Origin='http://plans.example')[2]['Set-Cookie'])
        for to in ('//evil.example', 'https://evil.example', '/p/a\r\nX: y/', '/\\evil.example'):
            self.assertEqual(self.sign_in('A', to=to)[2]['Location'], '/')
        self.assertEqual(self.sign_in('A', Origin='https://evil.example')[0], 403)
        self.assertEqual(self.sign_in('A', Origin='null')[0], 403)
        self.assertEqual(self.sign_in('')[0], 401)
        status, page, _ = self.sign_in('"><script>', 'wrong')
        self.assertEqual((status, b'not right' in page, b'"><script>' in page), (401, True, False))
        cookie = headers['Set-Cookie'].split(';')[0]
        home = self.ask('GET', '/', cookie=cookie)
        self.assertEqual((home[0], b'Aisha \\u003cb>' in home[1]), (200, True))
        self.assertIn('Max-Age=0', self.ask('POST', '/logout', '', cookie)[2]['Set-Cookie'])
        self.assertEqual(self.ask('POST', '/save', '{}', cookie, Origin='https://evil.example', X_Studio=self.desk.studio('flat').token)[0], 403)

    def test_other_cookies_do_not_hide_ours(self):
        desk, ours = self.desk.team, self.desk.team.cookie('Aisha', False).split(';')[0]
        for header in (ours, 'a="b c; ' + ours, 'a=b c; ' + ours, 'x={"y": 1}; ' + ours + '; z=1', 'drafttour=old.mark; ' + ours, 'drafttour=; ' + ours):
            with self.subTest(header=header[:20]): self.assertEqual(desk.who(header), 'Aisha')
        for header in (None, '', 'drafttour', 'drafttour=a.b', ours[:-2] + 'zz', 'xdrafttour=' + ours.split('=', 1)[1], 'drafttour=é.é'):
            with self.subTest(header=header): self.assertIsNone(desk.who(header))

    def test_guessing_is_slowed_down(self):
        inside = self.cookie('A')
        for _ in range(team.TRIES):
            self.sign_in('B', 'wrong')
        self.assertIn(b'Wait a minute', self.sign_in('B')[1])
        self.assertEqual(self.ask('GET', '/', cookie=inside)[0], 200)
        self.team.until = 0
        self.assertEqual(self.sign_in('B')[0], 303)

    def test_passwords(self):
        with self.assertRaisesRegex(team.TeamError, 'DRAFTTOUR_PASSWORD'):
            team.Team('short', self.data)
        mine = self.team.cookie('A', False)
        self.assertEqual(team.Team(PASSWORD, self.data).who(mine), 'A')                  # a restart
        self.assertIsNone(team.Team('another password', self.data).who(mine))
        with patch('time.time', return_value=9e9):
            self.assertIsNone(self.team.who(mine))
        if os.name != 'nt':                                # Windows has other rights, and a profile folder is private already
            self.assertEqual((self.data / '.secret').stat().st_mode & 0o777, 0o600)

    def test_one_person_edits(self):
        a, b, draft = self.cookie('Aisha'), self.cookie('Ben'), self.plan.read_text(encoding='utf-8')
        seen = workspace.version(self.plan)
        self.assertEqual(self.post('/seat', 'a', a, version=seen)[1], dict(mine=True, who='', version=seen))
        self.assertEqual(self.post('/seat', 'b', b, version=seen)[1]['who'], 'Aisha')
        self.assertIn(b'"who": "Aisha"', self.ask('GET', '/', cookie=b)[1])
        new = draft.replace('\nname:', '\nname: Changed #', 1)
        self.assertEqual(self.post('/save', 'b', b, draft=new, version=seen)[0], 423)
        self.assertEqual(self.plan.read_text(encoding='utf-8'), draft)
        status, result = self.post('/save', 'a', a, draft=new, version=seen)
        self.assertEqual(status, 200)
        self.post('/seat-leave', 'b', b)                   # only one's own seat
        self.assertEqual(self.post('/seat', 'b', b, version=seen)[1]['who'], 'Aisha')
        self.post('/seat-leave', 'a', a)
        self.assertEqual(self.post('/seat', 'b', b, version=seen)[1], dict(mine=False, who='', version=result['version']))     # an old plan on screen
        self.assertEqual(self.post('/seat', 'b', b, version=result['version'])[1]['mine'], True)
        self.assertTrue(self.post('/seat', 'a', a, version='', take=True)[1]['mine'])
        self.assertEqual(self.post('/seat', 'b', b, version=result['version'])[1]['who'], 'Aisha')
        self.desk.studio('flat').seat.seen -= team.STALE    # gone without a word
        self.assertTrue(self.post('/seat', 'b', b, version=result['version'])[1]['mine'])
        # Ben's page loads itself again: the new page gets the seat of the old one, and nobody else can
        self.assertFalse(self.post('/seat', 'a2', a, version=result['version'], was='b')[1]['mine'])
        self.assertFalse(self.post('/seat', 'b2', b, version=result['version'])[1]['mine'])                    # another window of his
        self.assertTrue(self.post('/seat', 'b2', b, version=result['version'], was='b')[1]['mine'])
        self.assertEqual(self.post('/seat', 'b', b, version=result['version'])[1]['mine'], False)

    def test_pages_stay_open_over_a_restart(self):
        a, seen, token = self.cookie('Aisha'), workspace.version(self.plan), self.desk.studio('flat').token
        self.start()
        status, _, _ = self.ask('POST', '/save', json.dumps(dict(draft=self.plan.read_text(encoding='utf-8'), version=seen)), a, X_Studio=token, X_Page='a')
        self.assertEqual(status, 200)
        self.start('a new password')
        self.assertEqual(self.ask('POST', '/save', '{}', a, X_Studio=token)[0], 403)

    def test_headset_is_off_and_paths_are_short(self):
        self.assertIn('headset', self.desk.studio('flat').off)
        with patch.object(studio, 'SERVER', self.data):
            self.assertEqual(studio.short(self.plan.parent / 'output'), 'projects/flat/output on the server')


if __name__ == '__main__':
    unittest.main()

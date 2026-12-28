"""Every account of a computer can reach the address of Studio. Only who has the link that it opens or prints may use it."""
import http.client
import io
import re
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

import plans
from drafttour import packs, places, studio


class TheDoor(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.shelf = Path(folder.name) / 'projects'
        (self.shelf / 'secret-house').mkdir(parents=True)
        (self.shelf / 'secret-house/plan.yaml').write_text(plans.of('reef-house').read_text(encoding='utf-8'), encoding='utf-8')
        self.server, self.said, self.log, ready = None, io.StringIO(), io.StringIO(), threading.Event()
        def wait(server):
            self.server = server; ready.set(); server.serve_forever()
        self.opened = []
        def work():
            studio.run(places.Shelf(self.shelf, None), None)
        for change in (patch.object(studio, 'until_stopped', wait), patch.object(studio.webbrowser, 'open', self.opened.append), patch.object(packs, 'prepare'), redirect_stdout(self.said), redirect_stderr(self.log)):
            change.__enter__(); self.addCleanup(change.__exit__, None, None, None)
        thread = threading.Thread(target=work); thread.start(); self.addCleanup(thread.join, 20)
        self.assertTrue(ready.wait(20)); self.addCleanup(lambda: self.server.shutdown())
        self.printed = re.search(r'Open (\S+) to edit', self.said.getvalue())[1]

    def ask(self, path, method='GET', body=None, **headers):
        line = http.client.HTTPConnection(self.server.host, timeout=20)
        try:
            line.request(method, path, body, headers); r = line.getresponse()
            return r.status, r.read().decode('utf-8', 'replace'), r
        finally:
            line.close()

    def enter(self, link):
        at = urlsplit(link)
        status, _, r = self.ask(f'{at.path}?{at.query}')
        return status, (r.getheader('Set-Cookie') or '').split(';')[0], r.getheader('Location')

    def test_an_address_alone_shows_nothing(self):
        for path in ('/', '/library/', '/p/secret-house/', '/p/secret-house/output/plan.yaml', '/collections/poly-haven.webp', '/languages/nl.json', '/?key=', '/?key=wrong', '/p/secret-house/?key=' + 'x' * 43):
            status, said, r = self.ask(path)
            self.assertEqual(status, 403, path); self.assertIsNone(r.getheader('Set-Cookie'))
            self.assertNotIn('secret-house', said); self.assertNotIn('"token"', said)
        self.assertIn('This Studio is private', said)
        for cookie in ('drafttour-1=x', self.server.desk.door.name(self.server.host) + '=', 'x' * 50):
            self.assertEqual(self.ask('/', Cookie=cookie)[0], 403)

    def test_the_key_of_a_page_is_not_enough_to_save(self):
        token, own = self.server.desk.token, dict(Origin='http://' + self.server.host)
        self.assertEqual(self.ask('/new', 'POST', '{}', **own, **{'X-Studio': token})[0], 403)
        cookie = self.enter(self.printed)[1]
        self.assertEqual(self.ask('/new', 'POST', '{}', Cookie=cookie, **own, **{'X-Studio': token})[0], 400)            # let in, and there is nothing to make

    def test_the_link_that_is_opened_works_once_and_the_printed_one_stays(self):
        self.assertEqual(len(self.opened), 1); self.assertNotEqual(self.opened[0], self.printed)
        status, cookie, to = self.enter(self.opened[0])
        self.assertEqual((status, to), (303, '/'))
        self.assertIn('secret-house', self.ask('/', Cookie=cookie)[1])
        self.assertEqual(self.enter(self.opened[0])[:2], (403, ''))                # for whoever saw it on its way to the browser
        at = urlsplit(self.opened[0])
        self.assertEqual(self.ask(f'/?{at.query}', Cookie=cookie)[0], 303)         # the browser that used it may load it again
        for _ in range(2): self.assertEqual(self.enter(self.printed)[0], 303)

    def test_a_link_goes_to_a_project_and_nowhere_else(self):
        key = urlsplit(self.printed).query
        self.assertEqual(self.enter(f'http://x/p/secret-house/?{key}')[2], '/p/secret-house/')
        for path in ('//evil.example/', '/p/a/../../b', '/logout'): self.assertEqual(self.enter(f'http://x{path}?{key}')[2] if not path.startswith('//') else self.ask(f'{path}?{key}')[2].getheader('Location'), '/')

    def test_the_log_does_not_tell_the_key(self):
        self.enter(self.printed); self.enter(self.opened[0])
        for link in (self.printed, self.opened[0]): self.assertNotIn(link.split('key=')[1], self.log.getvalue())
        self.assertIn('/?key=*** HTTP', self.log.getvalue())

    def test_the_next_studio_has_other_keys(self):
        one, other = studio.Door(), studio.Door()
        host = '127.0.0.1:5'
        self.assertFalse(other.fits(one.key)); self.assertFalse(other.knows(host, one.cookie(host)))
        self.assertTrue(one.knows(host, 'a="b c"; ' + one.cookie(host).split(';')[0]))
        self.assertFalse(one.knows('127.0.0.1:6', one.cookie(host)))               # a browser has one jar for all ports, so each Studio has a name in it

    def test_a_browser(self):
        with sync_playwright() as runtime:
            browser = runtime.chromium.launch()
            page = browser.new_page(); page.goto(self.opened[0])
            self.assertEqual(page.url, f'http://{self.server.host}/')
            page.goto(f'http://{self.server.host}/p/secret-house/'); page.wait_for_function('DATA.studio.token')
            self.assertIn('versions', page.evaluate("fetch('/versions',{method:'POST',headers:{'X-Studio':DATA.studio.token},body:'{}'}).then(r=>r.json())"))
            page.reload(); self.assertTrue(page.evaluate('!!DATA.studio.token'))
            other = browser.new_context().new_page()                               # as from another account
            self.assertEqual(other.goto(f'http://{self.server.host}/p/secret-house/').status, 403)
            self.assertEqual(other.locator('h1').inner_text(), 'This Studio is private')
            browser.close()


if __name__ == '__main__':
    unittest.main()

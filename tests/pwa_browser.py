"""Run with PYTHONPATH=tests python -m unittest pwa_browser."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import unittest

from playwright.sync_api import expect, sync_playwright

from drafttour import model, pwa
from editor_browser import launch


class MobileStudio(unittest.TestCase):
    def test_install_and_reopen(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            pwa.write(model.load(root / 'projects/_starter/plan.yaml'), Path(folder) / 'app')
            server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=folder))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            browser = launch(runtime)
            context = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{server.server_port}/app/')
            for width, height in [(320, 568), (844, 390), (390, 844)]:
                page.set_viewport_size({'width': width, 'height': height})
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
                initial = page.locator('#stage').bounding_box()
                page.tap('#dockToggle')
                expect(page.locator('#dock')).to_be_hidden()
                larger = page.locator('#stage').bounding_box()
                axis = 'width' if width > height else 'height'
                self.assertGreater(larger[axis], initial[axis])
                page.tap('#dockToggle')
                expect(page.locator('#dock')).to_be_visible()
            expect(page.locator('#generateTour')).to_be_visible()
            page.tap('#exportMenu')
            expect(page.locator('#exportModel')).to_be_visible()
            page.tap('#exportMenu')
            expect(page.locator('#exportModel')).to_be_hidden()
            page.tap('#deviceProjects')
            expect(page.locator('#deviceStatus')).to_have_text('Ready for offline use')
            page.fill('#projectName', 'My room')
            page.tap('#projectsDialog summary')
            page.tap('#blankProject')
            page.tap('#deviceProjects')
            page.tap('#saveProject')
            expect(page.locator('#projectList li')).to_have_count(1)
            page.wait_for_function('!!navigator.serviceWorker.controller')
            context.set_offline(True)
            page.reload()
            page.tap('#deviceProjects')
            page.get_by_role('button', name='Open', exact=True).tap()
            expect(page.locator('#projectsDialog')).to_be_hidden()
            self.assertEqual(page.evaluate('all.name'), 'My room')
            page.tap('#deviceProjects')
            page.once('dialog', lambda question: question.accept())
            page.get_by_role('button', name='Delete', exact=True).tap()
            expect(page.locator('#projectList li')).to_have_count(0)
            self.assertEqual(errors, [])
            browser.close()

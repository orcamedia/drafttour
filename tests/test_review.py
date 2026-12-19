"""Client review tour: private link, comment pins, sign-off. Run: .venv/bin/python -m unittest discover tests"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plan2tour import model, web

STARTER = ROOT / 'projects/_starter/plan.yaml'


class ReviewPage(unittest.TestCase):
    def test_public_tour_has_no_review_key(self):
        m = model.load(STARTER)
        with tempfile.TemporaryDirectory() as d:
            tour, review = Path(d) / 'tour.html', Path(d) / 'review.html'
            web.write(m, tour)
            web.write(m, review, review='secret-key')
            public, private = tour.read_text(), review.read_text()
        self.assertIn('const REVIEW=null;', public)
        self.assertNotIn('secret-key', public)
        self.assertIn('const REVIEW={"key":"secret-key"};', private)
        self.assertIn('id="bNote"', private)
        self.assertIn('Copy private link', private)

    def test_review_needs_the_private_key(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright is needed for the review page')
        m = model.load(STARTER)
        with tempfile.TemporaryDirectory() as d:
            page = Path(d) / 'review.html'
            web.write(m, page, review='secret-key')
            with sync_playwright() as p:
                gl = ['--use-angle=metal'] if sys.platform == 'darwin' else ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']
                try:
                    b = p.chromium.launch(args=[*gl, '--ignore-gpu-blocklist'])
                except Exception:
                    try:
                        b = p.chromium.launch(channel='chrome', args=[*gl, '--ignore-gpu-blocklist'])
                    except Exception:
                        self.skipTest('Chromium is needed for the review page')
                g = b.new_page(viewport=dict(width=1280, height=800))
                g.goto(page.resolve().as_uri())
                g.wait_for_function("!!window.__kit && !document.getElementById('say').textContent.includes('Loading')")
                self.assertTrue(g.locator('#bNote').is_hidden())
                self.assertTrue(g.locator('#review').is_hidden())
                g.goto(page.resolve().as_uri() + '#k=wrong')
                g.wait_for_function("!!window.__kit && !document.getElementById('say').textContent.includes('Loading')")
                self.assertTrue(g.locator('#bNote').is_hidden())
                g.goto('about:blank')
                g.goto(page.resolve().as_uri() + '#k=secret-key')
                g.wait_for_function("!!window.__kit && !document.getElementById('say').textContent.includes('Loading')")
                self.assertTrue(g.locator('#bNote').is_visible())
                g.click('#bNote')
                box = g.locator('#c').bounding_box()
                g.mouse.click(box['x'] + box['width'] * .42, box['y'] + box['height'] * .55)
                g.wait_for_selector('#note:not([hidden])')
                g.fill('#noteText', 'Move the sofa off this wall.')
                g.click('#saveNote')
                self.assertIn('Move the sofa off this wall.', g.locator('#notes').inner_text())
                g.fill('#reviewer', 'Amina')
                g.click('#changes')
                self.assertIn('Changes requested by Amina', g.locator('#reviewState').inner_text())
                self.assertEqual(g.evaluate('__kit.review.notes()[0].text'), 'Move the sofa off this wall.')
                b.close()

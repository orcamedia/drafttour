"""Touch editing in Walk, the cutaway and the full-screen decorator."""
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

from drafttour import editor, model


class InsideBrowser(unittest.TestCase):
    def test_modes(self):
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'), page)
            browser = runtime.chromium.launch(args=['--enable-unsafe-swiftshader'])
            for w, h in [(390, 844), (1280, 850)]:
                with self.subTest(width=w):
                    tab = browser.new_page(viewport=dict(width=w, height=h), has_touch=True)
                    errors = []
                    tab.on('pageerror', lambda error, errors=errors: errors.append(str(error)))
                    tab.goto(page.as_uri() + '?renderer=webgl')
                    tab.tap('#walk')
                    tab.wait_for_function('walking && view && scene && !walkTimer')
                    tab.tap('#walkEdit')
                    tab.evaluate('view.pitch=1;paintWalk()')
                    box = tab.locator('#model').bounding_box()
                    tab.touchscreen.tap(box['x'] + box['width']/2, box['y'] + box['height']/2)
                    tab.locator('#insideChoices [data-kind="paint"]').first.tap()
                    self.assertTrue(tab.evaluate("plan.finishes.ceil.kind==='paint'"))
                    tab.tap('#insideUndo')
                    tab.tap('#insideClose')
                    tab.tap('#preview')
                    tab.tap('#cutEdit')
                    self.assertTrue(tab.locator('#insideDock').is_visible())
                    tab.tap('#decorate')
                    tab.tap('#decorEdit')
                    self.assertTrue(tab.locator('#decorDialog #insideDock').is_visible())
                    tab.tap('#insideClose')
                    tab.tap('#decorDone')
                    self.assertEqual(tab.locator('#stage #insideDock').count(), 1)
                    self.assertFalse(errors, errors[:3])
                    tab.close()
            browser.close()

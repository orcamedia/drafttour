"""Check the furniture tray, canvas and returning to the editor on a phone and desktop."""
import tempfile
import unittest

from playwright.sync_api import sync_playwright

from test_decorate import empty_editor


class DecorateBrowser(unittest.TestCase):
    def test_decorate(self):
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            page = empty_editor(folder)
            browser = runtime.chromium.launch(args=['--enable-unsafe-swiftshader'])
            for width, height in [(390, 844), (1240, 820)]:
                with self.subTest(width=width):
                    tab = browser.new_page(viewport=dict(width=width, height=height), has_touch=True)
                    errors = []
                    tab.on('pageerror', lambda error, errors=errors: errors.append(str(error)))
                    tab.goto(page.as_uri() + '?renderer=webgl')
                    tab.tap('#decorate')
                    tab.wait_for_function('scene && renderer && decorating && canvas.clientHeight>180')
                    self.assertTrue(tab.locator('#decorScene #model').is_visible())
                    self.assertTrue(tab.evaluate('decorating.pins.length>0 && document.querySelector("#decorDialog").scrollWidth<=innerWidth'))
                    tab.locator('.decorPin.add').first.tap()
                    tab.locator('#decorTray .catalogTile:visible [data-model]').first.tap()
                    tab.wait_for_function('plan.items.length===1')
                    tab.tap('.decorPin.replace')
                    tab.locator('#decorTray [data-model="sofa_2"]').tap()
                    tab.tap('#decorRevert')
                    tab.tap('#decorUndo')
                    self.assertEqual(tab.evaluate('plan.items.length'), 0)
                    tab.tap('#decorDone')
                    self.assertEqual(tab.locator('#stage #model').count(), 1)
                    self.assertEqual(tab.locator('#catalog #catalogList').count(), 1)
                    self.assertFalse(errors, errors[:3])
                    tab.close()
            browser.close()

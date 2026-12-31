"""Exercise the two offline client surfaces on a narrow touchscreen."""
from pathlib import Path
import tempfile
import unittest

from playwright.sync_api import sync_playwright

from drafttour import editor, model, web


class PresentationBrowser(unittest.TestCase):
    def test_client(self):
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            browser = runtime.chromium.launch(args=['--enable-unsafe-swiftshader'])
            tab = browser.new_page(viewport=dict(width=390, height=844), has_touch=True)
            errors = []
            tab.on('pageerror', lambda error: errors.append(str(error)))
            src = Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'
            page = Path(folder) / 'client.html'
            home = model.load(src)
            editor.write(home, page)
            tab.goto(page.as_uri())
            tab.click('#openDesigns')
            tab.click('#designDuplicate')
            tab.click('#openDesigns')
            tab.check('#designReveal')
            frame = tab.frame_locator('#comparisonFrame')
            frame.locator('main').wait_for()
            frame.locator('button').first.click()
            self.assertEqual(frame.locator('input').input_value(), '100')
            frame.locator('button').last.click()
            self.assertEqual(frame.locator('input').input_value(), '0')
            with tab.expect_download() as download:
                tab.click('#designDownload')
            output = Path(folder) / 'comparison.html'
            download.value.save_as(output)
            tab.goto(output.as_uri())
            self.assertTrue(tab.evaluate('[...document.images].every(i=>i.naturalWidth>0)'))
            box = tab.locator('main').bounding_box()
            tab.touchscreen.tap(round(box['width'] * .25), round(box['y'] + 40))
            self.assertAlmostEqual(int(tab.locator('input').input_value()), 25, delta=1)
            web.write(home, page)
            tab.goto(page.as_uri() + '?renderer=webgl')
            tab.evaluate('window.tourReady')
            tab.click('#roomForward')
            self.assertEqual(tab.locator('#room').input_value(), '0')
            tab.click('#roomForward')
            self.assertEqual(tab.locator('#room').input_value(), '1')
            tab.click('#roomBack')
            tab.click('#go')
            tab.click('#roomForward')
            tab.wait_for_function('__kit.inRoom()===__kit.rooms[1]')
            self.assertTrue(tab.evaluate('__kit.tour().done'))
            self.assertFalse(errors, errors[:3])
            browser.close()

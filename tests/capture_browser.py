"""Camera and IndexedDB integration without a real camera or server."""
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from playwright.sync_api import expect, sync_playwright

from drafttour import model, pwa
from editor_browser import launch


class CaptureBrowser(unittest.TestCase):
    def test_capture(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            out = Path(folder)
            pwa.write(model.load(root / 'projects/_starter/plan.yaml'), out)
            browser = launch(runtime)
            page = browser.new_page(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
            page.set_default_timeout(8000)
            page.route('https://capture.test/**', lambda route: route.fulfill(path=out/'index.html')
                       if route.request.is_navigation_request() else route.abort())
            page.add_init_script("""navigator.mediaDevices.getUserMedia=async()=>{
                const canvas=document.createElement('canvas');
                canvas.width=640;canvas.height=480;
                const ctx=canvas.getContext('2d');
                const feed=canvas.captureStream(5);
                window.testTrack=feed.getTracks()[0];
                setInterval(()=>ctx.fillRect(0,0,640,480),200);
                return feed;
            }""")
            page.goto('https://capture.test/')
            page.tap('#openCapture')
            page.fill('#capName', 'Guest bedroom')
            page.tap('#capNew')
            page.tap('#capStart')
            page.wait_for_function("document.querySelector('#capVideo').videoWidth===640")
            page.tap('#capShutter')
            expect(page.locator('#capStrip img')).to_have_count(1)
            page.tap('#capOverlay')
            expect(page.locator('#capGhost')).to_be_visible()
            page.tap('#capClose')
            page.wait_for_function("testTrack.readyState==='ended'")
            page.reload()
            page.tap('#openCapture')
            page.locator('#capSessions button').first.tap()
            page.tap('#capStrip button')
            expect(page.locator('#capReview')).to_be_visible()
            page.set_input_files('#capSingle', out/'icon-192.png')
            expect(page.locator('#capReview')).to_be_hidden()
            page.tap('#capNext')
            page.set_input_files('#capFiles', [out/'icon-180.png', out/'icon-512.png'])
            expect(page.locator('#capStrip img')).to_have_count(2)
            page.locator('#capStrip button').first.tap()
            page.once('dialog', lambda question: question.accept())
            page.tap('#capRemove')
            expect(page.locator('#capStrip img')).to_have_count(1)
            with page.expect_download() as got:
                page.tap('#capExport')
            with zipfile.ZipFile(got.value.path()) as archive:
                self.assertIsNone(archive.testzip())
                meta = json.loads(archive.read('capture.json'))
                self.assertEqual(meta['name'], 'Guest bedroom')
                self.assertEqual([p['width'] for p in meta['photos']], [192, 512])
            page.tap('#capBack')
            page.once('dialog', lambda question: question.accept())
            page.locator('#capSessions button').last.tap()
            expect(page.locator('#capSessions')).to_have_text('No sessions yet.')
            browser.close()

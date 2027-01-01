"""Run with .venv/bin/python -m unittest discover tests -p movie_browser.py"""
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

from drafttour import editor, model


class MovieBrowser(unittest.TestCase):
    def test_export_and_decode(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            file = Path(folder) / 'editor.html'
            editor.write(model.load(root / 'examples/curtains.yaml'), file)
            browser = runtime.chromium.launch(args=['--enable-unsafe-webgpu', '--enable-unsafe-swiftshader'])
            for query, shape, width, height in [('?renderer=webgl', 'wide', 1280, 720), ('?renderer=webgpu', 'tall', 720, 1280)]:
                with self.subTest(query=query, shape=shape):
                    page = browser.new_page(viewport=dict(width=1100, height=760))
                    errors = []
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.goto(file.as_uri() + query)
                    page.click('#walk')
                    page.wait_for_function('walking && !!view && !!scene && !walkTimer')
                    # A browser without a window can lose its WebGPU device in the first seconds. Studio then goes on with
                    # WebGL and stops a clip that has begun, so begin after that
                    page.wait_for_function('!!renderer && !!scene && !walkTimer && (!renderer.isWebGPURenderer || performance.now() > 8000)')
                    page.click('#movieOpen')
                    page.select_option('#movieMove', 'pan')
                    page.select_option('#movieSeconds', '4')
                    page.select_option('#movieShape', shape)
                    page.click('#movieStart')
                    page.wait_for_selector('#movieBar')
                    page.wait_for_function('document.querySelector("#moviePlayer").readyState >= 2')
                    dimensions = page.eval_on_selector('#moviePlayer', 'v => [v.videoWidth,v.videoHeight]')
                    self.assertEqual(dimensions, [width, height])
                    with page.expect_download() as saved:
                        page.click('#movieSave')
                    self.assertIn(Path(saved.value.suggested_filename).suffix, ('.mp4', '.webm'))
                    self.assertGreater(saved.value.path().stat().st_size, 1000)
                    self.assertFalse(errors, errors[:3])
                    page.close()
            browser.close()

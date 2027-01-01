"""Run with .venv/bin/python -m unittest discover tests -p renderer_browser.py"""
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

from drafttour import editor, model, web


class RendererBrowser(unittest.TestCase):
    def test_offline_renderers(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            plan = model.load(root / 'projects/_starter/plan.yaml')
            tour, preview = Path(folder) / 'tour.html', Path(folder) / 'editor.html'
            web.write(plan, tour, review=True)
            editor.write(plan, preview)
            browser = runtime.chromium.launch(args=['--enable-unsafe-webgpu', '--enable-unsafe-swiftshader'])
            for query in ('', '?renderer=webgl', '?renderer=webgpu'):
                for file in (tour, preview):
                    with self.subTest(file=file.name, query=query):
                        page = browser.new_page(viewport=dict(width=1100, height=750))
                        errors = []
                        page.on('pageerror', lambda error, errors=errors: errors.append(str(error)))
                        page.on('console', lambda msg, errors=errors: errors.append(msg.text[:500]) if msg.type == 'error' else None)
                        page.goto(file.as_uri() + query)
                        available = page.evaluate('async () => !!(await navigator.gpu?.requestAdapter())')
                        if file == preview:
                            page.click('#preview')
                            page.wait_for_function('!!document.querySelector("#model").dataset.renderer')
                        else:
                            page.wait_for_function('!!window.__kit?.review')
                            page.evaluate('__kit.enter(0)')
                        api = page.locator('canvas[data-renderer]').first.get_attribute('data-renderer')
                        print(file.name, query or 'auto', api, flush=True)
                        self.assertEqual(api, 'webgpu' if available and query == '?renderer=webgpu' else 'webgl')
                        if file == preview:
                            page.click('#walk')
                            page.wait_for_function('walking && !!view && !!scene && walkTimer === null')
                            if query != '?renderer=webgl':
                                before = page.evaluate('JSON.stringify([plan,view])')
                                # Exercise actual device loss, including Three's callback.
                                page.wait_for_timeout(800)
                                page.evaluate('''() => { window.lost = renderer; if (renderer.backend?.isWebGPUBackend) return renderer.backend.device.destroy();
                                    const gone = renderer.getContext().getExtension('WEBGL_lose_context'); gone.loseContext(); setTimeout(() => gone.restoreContext(), 300); }''')
                                page.wait_for_function('''renderer !== window.lost && renderer?.isWebGLRenderer && renderer.info.render.calls > 0
                                    && document.getElementById("model").dataset.renderer === "webgl"''')
                                self.assertTrue(page.evaluate('walking && !canvas.hidden'))
                                self.assertEqual(page.evaluate('JSON.stringify([plan,view])'), before)
                                page.click('#preview')
                                page.wait_for_function('!walking && !!scene && renderer.info.render.calls > 0')
                        page.wait_for_timeout(800)
                        # a browser without a window can let go of WebGPU by itself
                        errors = [e for e in errors if 'external Instance reference no longer exists' not in e]
                        self.assertFalse(errors, errors[:3])
                        page.close()
            browser.close()

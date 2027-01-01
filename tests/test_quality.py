"""Picture quality in the tour: Auto, High and Fast. Run: .venv/bin/python -m unittest discover tests"""
import contextlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from drafttour import model, web

SLOW = """() => { const real = requestAnimationFrame; window.requestAnimationFrame = f => real(t => { const end = performance.now() + window.delay; while (performance.now() < end); f(t); }); window.delay = 0; }"""


class Quality(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.home = Path(d.name)
        m = model.load(ROOT / 'projects/_starter/plan.yaml')
        web.write(m, self.home / 'live.html')
        web.write(m, self.home / 'baked.html', (ROOT / 'projects/_starter/light/light.js').read_text(encoding='utf-8'))

    @contextlib.contextmanager
    def opened(self, **view):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright is needed for the tour')
        with sync_playwright() as p:
            gl = ['--use-angle=metal'] if sys.platform == 'darwin' else ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']
            try:
                b = p.chromium.launch(args=[*gl, '--ignore-gpu-blocklist'])
            except Exception as e:
                if "Executable doesn't exist" in str(e): self.skipTest('Chromium is needed for the tour')
                raise
            self.errors = []
            c = b.new_context(**{'viewport': dict(width=900, height=600), 'device_scale_factor': 2, **view})
            c.add_init_script(f'({SLOW})()')
            g = c.new_page(); g.set_default_timeout(120000)      # without a graphics card the first picture of a garden alone can take half a minute
            g.on('pageerror', lambda e: self.errors.append(str(e)))
            yield g
            b.close()
            self.assertEqual(self.errors, [])

    def visit(self, g, page):
        g.goto((self.home / page).as_uri())
        g.wait_for_function("!!window.__kit && !document.getElementById('say').textContent.includes('Loading')")
        g.evaluate('() => window.tourReady')

    state = staticmethod(lambda g: g.evaluate('__kit.quality()'))
    wide = staticmethod(lambda g: g.evaluate("document.getElementById('c').width / document.getElementById('c').clientWidth"))

    def becomes(self, g, wide):
        """Pixels per point of the picture, once the page has drawn it. A slow computer needs its time."""
        for _ in range(50):
            if abs(self.wide(g) - wide) < .05: return
            g.wait_for_timeout(200)
        self.assertAlmostEqual(self.wide(g), wide, 1)

    def test_chosen_by_the_visitor(self):
        with self.opened() as g:
            for page in ('live.html', 'baked.html'):
                self.visit(g, page)
                g.evaluate('localStorage.clear()'); g.reload(); self.visit(g, page)
                self.assertEqual(g.input_value('#quality'), 'auto')
                self.becomes(g, 2)
                g.select_option('#quality', 'fast')
                g.wait_for_timeout(200)
                self.becomes(g, 1)
                self.assertTrue(self.state(g)['plain'])
                self.visit(g, page)                        # the choice is kept
                self.assertEqual((g.input_value('#quality'), self.state(g)['mode']), ('fast', 'fast'))
                g.set_viewport_size(dict(width=800, height=500)); g.wait_for_timeout(200)
                self.becomes(g, 1)
                g.select_option('#quality', 'high'); g.wait_for_timeout(200)
                self.becomes(g, 2)
                self.assertFalse(self.state(g)['plain'])
                g.evaluate("localStorage.setItem('plan2tour-quality', 'nonsense')"); self.visit(g, page)
                self.assertEqual(g.input_value('#quality'), 'auto')

    @unittest.skipIf(sys.platform == 'win32', 'starts as a quick device, which GitHub’s Windows computers are not')
    def test_auto_on_a_slow_device(self):
        with self.opened() as g:
            self.visit(g, 'live.html')
            g.click('#mWalk')
            g.keyboard.down('ArrowLeft'); g.wait_for_timeout(1800)
            self.assertEqual(self.state(g)['level'], 0, 'a quick device stays sharp')
            g.evaluate('window.delay = 70'); g.wait_for_timeout(6000)
            q = self.state(g)
            self.assertEqual((q['level'], q['ratio'], q['plain']), (2, q['low'], True))
            self.assertAlmostEqual(self.wide(g), 1, 1)
            g.keyboard.up('ArrowLeft'); g.wait_for_timeout(1200)
            self.assertAlmostEqual(self.wide(g), 2, 1)     # standing still: sharp again
            g.keyboard.down('ArrowLeft'); g.wait_for_timeout(500)
            self.assertAlmostEqual(self.wide(g), 1, 1)
            g.keyboard.up('ArrowLeft')
            g.select_option('#quality', 'high')
            g.keyboard.down('ArrowLeft'); g.wait_for_timeout(2500)
            self.assertAlmostEqual(self.wide(g), 2, 1)     # High never gives way
            g.keyboard.up('ArrowLeft')

    def test_auto_at_the_limit_of_a_phone(self):
        """A phone that saves its battery draws 24 pictures a second, however small they are. Auto tries fewer pixels, and keeps the fewest only if they help."""
        # The made-up clock goes on from the first picture after the change: one that was already on its way can come seconds later, and time would run back
        clock = """gap => { const real = window.requestAnimationFrame; let t = 0, was = 0; window.requestAnimationFrame = f => real(now => { if (now !== was) { was = now; t = t ? t + gap(__kit.quality().level) : now; } f(t); }); }"""
        for gap, says in (('() => 41.7', (1, True)), ('level => level ? 25 : 41.7', (1, False))):
            # A small window: Auto counts pictures, and a computer without a graphics card draws a large one in seconds
            with self.subTest(gap), self.opened(viewport=dict(width=480, height=320)) as g:
                self.visit(g, 'live.html')
                g.click('#mWalk')
                # Already turning when the clock changes, or a slow computer notices the pace while it stands still. And from the top: it may have started lower
                g.keyboard.down('ArrowLeft'); g.wait_for_timeout(300)
                g.evaluate(f"() => {{ ({clock})({gap}); localStorage.setItem('plan2tour-quality-found', '0'); const q = document.getElementById('quality'); q.value = 'auto'; q.onchange(); }}")
                g.wait_for_function('__kit.quality().level > 0', timeout=120000)
                if says[1]: g.wait_for_function('__kit.quality().limited', timeout=120000)
                g.wait_for_timeout(2500)
                q = self.state(g); g.keyboard.up('ArrowLeft')
                self.assertEqual((q['level'], q['limited'], q['plain']), (*says, False))

    @unittest.skipIf(sys.platform == 'win32', 'starts as a quick device, which GitHub’s Windows computers are not')
    def test_a_phone_that_saves_its_battery(self):
        """The browser calls the page 30 times a second, also while nothing moves. A page that is late now and then is not held back."""
        slow = "gap => { const real = window.requestAnimationFrame; let t = 0, was = 0; window.requestAnimationFrame = f => real(now => { if (now !== was) { was = now; t = t ? t + gap() : now; } f(t); }); }"
        with self.opened() as g:
            self.visit(g, 'live.html'); g.click('#mWalk'); g.wait_for_timeout(1500)
            self.assertFalse(self.state(g)['saving'])
            g.evaluate(f'() => ({slow})(() => 33.4)')
            g.wait_for_function('__kit.quality().saving', timeout=20000)
            self.assertAlmostEqual(self.wide(g), 2, 1)     # sharp while it stands still
            g.keyboard.down('ArrowLeft'); g.wait_for_timeout(2500)
            q = self.state(g)
            self.assertEqual((q['step'], q['level'], q['plain']), (0, 1, False))
            self.assertAlmostEqual(self.wide(g), 1.5, 1)
            g.keyboard.up('ArrowLeft'); g.wait_for_timeout(1200)
            self.assertAlmostEqual(self.wide(g), 2, 1)
            self.assertIn(g.evaluate("localStorage.getItem('plan2tour-quality-found')"), ('0', None))     # not remembered: the next visit may be with a full battery
        with self.opened() as g:
            self.visit(g, 'live.html'); g.evaluate(f'() => {{ let n = 0; ({slow})(() => n++ % 2 ? 12 : 60); }}'); g.wait_for_timeout(2500)
            self.assertFalse(self.state(g)['saving'])

    @unittest.skipIf(sys.platform == 'win32', 'starts as a quick device, which GitHub’s Windows computers are not')
    def test_trial_while_loading(self):
        found = "localStorage.getItem('plan2tour-quality-found')"
        with self.opened() as g:
            # the graphics card takes this long for every picture
            g.add_init_script("""for (const [of, name] of [[window.GPUQueue?.prototype, 'onSubmittedWorkDone'], [window.WebGL2RenderingContext?.prototype, 'readPixels']]) { const real = of?.[name]; if (real) of[name] = function (...a) { const end = performance.now() + +(sessionStorage.getItem('card') || 0); while (performance.now() < end); return real.apply(this, a); }; }""")
            self.visit(g, 'live.html')
            self.assertEqual((self.state(g)['step'], g.evaluate(found)), (0, '0'))
            g.evaluate("sessionStorage.setItem('card', 45)"); self.visit(g, 'live.html')
            q = self.state(g)
            self.assertGreater(q['step'], 0); self.assertEqual(g.evaluate(found), str(q['step']))     # it starts lower, before anything moved
            self.becomes(g, 2)                             # and is sharp while it stands still
            g.evaluate("sessionStorage.setItem('card', 20)"); self.visit(g, 'live.html')
            self.assertEqual(self.state(g)['step'], q['step'])     # neither slow nor easy: as it was
            g.select_option('#quality', 'high'); self.visit(g, 'live.html')
            self.assertEqual((self.state(g)['mode'], self.state(g)['step']), ('high', 0))       # what the visitor chose goes first
            g.select_option('#quality', 'auto'); g.evaluate("sessionStorage.setItem('card', 0)"); self.visit(g, 'live.html')
            self.assertEqual((self.state(g)['step'], g.evaluate(found)), (0, '0'))      # quick again
            g.evaluate("localStorage.setItem('plan2tour-quality-found', 'nonsense')"); self.visit(g, 'live.html')
            self.assertEqual(self.state(g)['step'], 0)

    def test_while_the_trial_runs(self):
        """A picture to keep waits for the trial and is always at its best, and a view that was chosen meanwhile stays."""
        m = model.load(ROOT / 'examples/garden-house.yaml'); web.write(m, self.home / 'garden.html')
        for page in ('live.html', 'garden.html'):
            with self.subTest(page), self.opened() as g:
                g.add_init_script("""for (const [of, name] of [[window.GPUQueue?.prototype, 'onSubmittedWorkDone'], [window.WebGL2RenderingContext?.prototype, 'readPixels']]) { const real = of?.[name]; if (real) of[name] = async function (...a) { window.tried = (window.tried || 0) + 1; await new Promise(f => setTimeout(f, 60)); return real.apply(this, a); }; }""")
                g.goto((self.home / page).as_uri()); g.wait_for_function('window.tried > 0')
                width = g.evaluate("""async () => { const i = new Image(); i.src = await __view.roomPhoto(0); await i.decode(); return i.width / __view.canvas().clientWidth; }""")
                self.assertAlmostEqual(width, 2, 1); self.assertFalse(self.state(g)['plain'])
                self.assertEqual(g.evaluate('__view.mode()'), 'walk')
                for button, mode in (('mWalk', 'walk'), ('mPlan', 'plan')):
                    g.goto((self.home / page).as_uri()); g.wait_for_function('window.tried > 0')
                    g.evaluate(f"document.getElementById('{button}').click()"); g.evaluate('() => window.tourReady')
                    self.assertEqual(g.evaluate('__view.mode()'), mode)
                g.goto((self.home / page).as_uri()); g.evaluate('() => window.tourReady')
                self.assertEqual(g.evaluate('__view.mode()'), 'over')

    def test_nothing_is_left_to_prepare(self):
        """Shaders are made while the tour loads. Made later, each one stops the picture for a moment while someone walks or turns."""
        m = model.load(ROOT / 'examples/garden-house.yaml'); web.write(m, self.home / 'garden.html')
        for page in ('live.html', 'garden.html'):
            with self.subTest(page), self.opened() as g:
                g.add_init_script("""window.made = 0; for (const [of, name] of [[window.GPUDevice?.prototype, 'createRenderPipeline'], [window.GPUDevice?.prototype, 'createRenderPipelineAsync'], [window.WebGL2RenderingContext?.prototype, 'linkProgram']]) { const real = of?.[name]; if (real) of[name] = function (...a) { window.made++; return real.apply(this, a); }; }""")
                self.visit(g, page); g.evaluate('() => window.tourReady')
                self.assertGreater(g.evaluate('made'), 0); g.evaluate('made = 0')
                for button in ('mOut', 'mWalk', 'm3d', 'mOut', 'mWalk'):
                    if not g.locator('#' + button).is_visible(): continue
                    g.click('#' + button); g.wait_for_timeout(500)
                    self.assertEqual(g.evaluate('made'), 0, button)
                for at in [(8300, 7000), (3000, -3000)] if page == 'garden.html' else [(2500, 3000)]:
                    g.evaluate(f'() => __view.stand({at[0]}, {at[1]})')
                    for turn in range(8):
                        g.evaluate(f'() => __view.face({at[0]} + 1000 * Math.sin({turn} * Math.PI / 4), {at[1]} + 1000 * Math.cos({turn} * Math.PI / 4))'); g.wait_for_timeout(60)
                    self.assertEqual(g.evaluate('made'), 0, at)

    def test_fits_on_a_phone(self):
        with self.opened(viewport=dict(width=360, height=740), has_touch=True, is_mobile=True) as g:
            self.visit(g, 'baked.html')
            self.assertLessEqual(g.evaluate('document.documentElement.scrollWidth'), 360)
            box = g.locator('#quality').bounding_box()
            self.assertLessEqual(box['x'] + box['width'], 360)
            self.assertLessEqual(box['y'] + box['height'], 740)


if __name__ == '__main__':
    unittest.main()

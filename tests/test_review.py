"""Client review tour: comment pins, files, sign-off. Run: .venv/bin/python -m unittest discover tests"""
import contextlib
import copy
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from drafttour import model, web
from test_ids import full, house, named

HOUSE = ROOT / 'tests/projects/reef-house/plan.yaml'
SAYS = 'Please move the sofa and add a wide window, 2-3 m'
COMMENT = dict(floor=0, x=5500, d=4500, y=0, room='Hall', wall=False, text='Ok')


class ReviewPage(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.home = Path(d.name)
        self.m = model.load(HOUSE)

    def page(self, **more):
        web.write(self.m, self.home / 'review.html', **more)
        return (self.home / 'review.html').read_text(encoding='utf-8')

    def settle(self, g):
        """Wait until the camera stands still: the same view in six drawn frames. Not a time, as one frame can take a second on a slow machine."""
        g.evaluate('''async()=>{const at=()=>JSON.stringify([[0,0,0],[9000,3000,0]].map(p=>__view.proj(...p)));let was='',same=0;
            for(let n=0;n<2000&&same<6;n++){await new Promise(requestAnimationFrame);const now=at();same=now===was?same+1:0;was=now;}
            if(same<6)throw Error('The camera keeps moving');}''')

    @contextlib.contextmanager
    def opened(self, **view):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright is needed for the review page')
        with sync_playwright() as p:
            gl = ['--use-angle=metal'] if sys.platform == 'darwin' else ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']
            try:
                b = p.chromium.launch(args=[*gl, '--ignore-gpu-blocklist'])
            except Exception as e:
                if "Executable doesn't exist" in str(e): self.skipTest('Chromium is needed for the review page')
                raise
            self.errors = []
            c = b.new_context(**{'viewport': dict(width=1280, height=800), **view})
            g = c.new_page(); g.on('pageerror', lambda e: self.errors.append(str(e)))
            self.visit(g)
            yield g
            b.close()
            self.assertEqual(self.errors, [])

    def visit(self, g):
        g.goto((self.home / 'review.html').as_uri())
        g.wait_for_function("!!window.__kit && !document.getElementById('say').textContent.includes('Loading')", timeout=90000)      # a computer without a graphics card draws the first picture slowly
        g.evaluate('() => window.tourReady')

    def load(self, g, q):
        data = q if isinstance(q, bytes) else json.dumps(q).encode()
        g.evaluate("document.getElementById('say').textContent=''")
        g.set_input_files('#reviewFile', files=[dict(name='r.json', mimeType='application/json', buffer=data)])
        g.wait_for_function("document.getElementById('say').textContent!==''")
        return g.inner_text('#say')

    def tap(self, g, across, down):
        box = g.locator('#c').bounding_box()
        g.mouse.click(box['x'] + box['width'] * across, box['y'] + box['height'] * down)
        g.wait_for_selector('#note:not([hidden])')

    def test_the_tour_cannot_take_comments(self):
        self.assertIn('const REVIEW=null;', self.page())
        with self.opened() as g:
            self.assertTrue(g.is_hidden('#bNote')); self.assertTrue(g.is_hidden('#review'))
            g.locator('.pin:visible').first.click(); self.assertTrue(g.is_visible('#card'))

    def test_version_follows_the_plan(self):
        version = lambda: re.search(r'const REVIEW=\{"version": "(\w+)"\};', self.page(review=True))[1]
        a = version(); self.assertEqual(version(), a)
        self.m.floors[0].ceiling += 100; b = version(); self.assertNotEqual(b, a)
        self.m.notes = [*self.m.notes, 'The kitchen is not included']; c = version(); self.assertNotEqual(c, b)
        self.m.brand = dict(self.m.brand, firm='Another firm'); d = version(); self.assertNotEqual(d, c)
        with patch.object(web.models, 'script', return_value='({"sofa":{}})'): self.assertNotEqual(version(), d)      # another model under the same name

    def test_comment_and_sign_off(self):
        self.page(review=True)
        with self.opened() as g:
            g.click('#bNote'); self.tap(g, .5, .5)
            g.locator('#noteText').press_sequentially(SAYS)        # the keys that walk must reach the box
            self.assertEqual(g.input_value('#noteText'), SAYS)
            g.click('#saveNote'); self.assertIn(SAYS, g.inner_text('#notes'))
            g.click('#bNote'); g.locator('.pin:visible', has_text='Study').click()      # the name of a room
            self.assertIn('Study', g.inner_text('#noteWhere')); self.assertTrue(g.is_hidden('#card'))
            g.fill('#noteText', 'Second'); g.click('#saveNote')
            self.assertEqual(g.locator('.mark:visible').count(), 2)
            g.locator('.mark').first.click(); self.assertEqual(g.input_value('#noteText'), SAYS); g.keyboard.press('Escape')
            self.assertTrue(g.is_hidden('#note'))
            g.click('#changes'); self.assertIn('your name', g.inner_text('#say'))
            g.fill('#reviewer', 'Amina'); g.click('#changes'); self.assertIn('Changes requested by Amina', g.inner_text('#reviewState'))
            with g.expect_download() as d: g.click('#saveReview')
            saved = json.loads(Path(d.value.path()).read_text(encoding='utf-8'))
            self.assertEqual([c['text'] for c in saved['comments']], [SAYS, 'Second'])
            self.visit(g); self.assertIn('Amina', g.inner_text('#reviewState')); self.assertEqual(g.locator('#notes button').count(), 2)
            self.m.floors[0].ceiling += 100; self.page(review=True); self.visit(g)      # comments stay, the sign-off is for the old plan
            self.assertEqual(g.locator('#notes button').count(), 2); self.assertIn('earlier version', g.inner_text('#reviewState'))

    def test_a_comment_stays_with_its_object(self):
        """The review page knows what a client points at by its id, and a page built anew shows the pin where that is now."""
        raw = named(yaml.safe_load(HOUSE.read_text(encoding='utf-8'))); self.m = model.parse(raw, HOUSE)
        page = self.page(review=True); self.assertIn('"things": [[{"id": "wall-0-0"', page); self.assertIn('const REVIEW=null;', self.page())
        things = web.things(self.m)['things']; at = {t['id']: t['at'] for f in things for t in f}
        for f, level in zip(self.m.floors, things):
            self.assertEqual([(t['kind'], t['i']) for t in level], [(kind, i) for kind, i, _, _ in f.named if kind != 'dimensions'])      # the tour does not show those as things
            for t in level:
                if t['kind'] == 'items': self.assertAlmostEqual(f.items[t['i']].x, t['at'][0], delta=.1); self.assertAlmostEqual(f.items[t['i']].d, t['at'][1], delta=.1)
        sofa = next(i for i, o in enumerate(raw['floors'][0]['items']) if o['type'] == 'sofa'); name = f'item-0-{sofa}'
        self.page(review=True)
        with self.opened() as g:
            def comment(thing, y, text):
                x, d = g.evaluate('([x,d,y])=>{const p=__view.proj(x,d,y),b=document.getElementById("c").getBoundingClientRect();return [p[0]+b.left,p[1]+b.top]}', [*at[thing], y])
                g.click('#bNote'); g.mouse.click(x, d); g.wait_for_selector('#note:not([hidden])'); where = g.inner_text('#noteWhere')
                g.fill('#noteText', text); g.click('#saveNote'); return where
            g.wait_for_timeout(500)
            self.assertIn('Living room, sofa', comment(name, .4, 'A softer one'))
            g.click('#bNote'); g.locator('.pin:visible', has_text='Study').click(); g.fill('#noteText', 'Too dark'); g.click('#saveNote')
            study = next(t for t in things[0] if t['kind'] == 'rooms' and self.m.floors[0].rooms[t['i']].name == 'Study')
            with g.expect_download() as d: g.click('#saveReview')
            saved = json.loads(Path(d.value.path()).read_text(encoding='utf-8'))['comments']
            self.assertEqual([(c.get('id'), c.get('thing'), c.get('from')) for c in saved], [(name, 'sofa', at[name]), (study['id'], None, study['at'])])
            spots = lambda: g.evaluate('__kit.review.spots()')
            was = spots(); self.assertEqual([s['gone'] for s in was], [False, False])
            moved = copy.deepcopy(raw); o = moved['floors'][0]['items'][sofa]; o['at'] = [o['at'][0] - 600, o['at'][1] - 300]
            self.m = model.parse(moved, HOUSE); self.page(review=True); self.visit(g)
            now = spots(); self.assertAlmostEqual(now[0]['x'], was[0]['x'] - 600, delta=1); self.assertAlmostEqual(now[0]['d'], was[0]['d'] - 300, delta=1); self.assertEqual(now[1], was[1])
            del moved['floors'][0]['items'][sofa]; self.m = model.parse(moved, HOUSE); self.page(review=True); self.visit(g)
            self.assertEqual(spots()[0], dict(floor=0, x=saved[0]['x'], d=saved[0]['d'], gone=True)); self.assertIn('Living room, sofa', g.inner_text('#notes')); self.assertEqual(g.inner_text('#notes').count('no longer in the plan'), 1)
            self.m = model.load(HOUSE); self.page(review=True); self.visit(g)          # a page without ids says nothing about what is gone
            self.assertNotIn('no longer', g.inner_text('#notes')); self.assertEqual([(s['x'], s['d']) for s in spots()], [(c['x'], c['d']) for c in saved])

    def test_a_comment_on_a_pool_a_light_or_stairs(self):
        """What hangs from the ceiling, stairs and pools are pointed at like a sofa, and a comment in the garden is not lost however far it is."""
        raw = named(house()); self.m = model.parse(raw, HOUSE); self.page(review=True)
        at = {t['id']: t['at'] for f in web.things(self.m)['things'] for t in f}
        with self.opened(reduced_motion='reduce') as g:
            def comment(x, d, y, text):
                p = g.evaluate('([x,d,y])=>{const p=__view.proj(x,d,y),b=document.getElementById("c").getBoundingClientRect();return [p[0]+b.left,p[1]+b.top]}', [x, d, y])
                g.click('#bNote'); g.mouse.click(*p); g.wait_for_selector('#note:not([hidden])'); where = g.inner_text('#noteWhere')
                g.fill('#noteText', text); g.click('#saveNote'); return where
            g.click('#mPlan'); self.settle(g); self.assertIn('stairs', comment(9200, 2800, .3, 'Oak steps'))
            g.click('#mOut'); self.settle(g); self.assertIn('Pool', comment(*at['pool-0'], -.2, 'Longer'))
            for name, y, word in (('fitting-0-2', 1.965, 'pendant light'), ('fitting-0-1', 2.25, 'floating light')):
                x, d = at[name]; g.evaluate('([x,d])=>{__view.stand(x+300,d-2500);__view.face(x,d,.3)}', [x, d]); self.settle(g)
                self.assertIn(word, comment(x, d, y, 'Warmer'))
            with g.expect_download() as q: g.click('#saveReview')
            review = Path(q.value.path()).read_text(encoding='utf-8')
            self.assertEqual([c.get('id') for c in json.loads(review)['comments']], ['stair-0-0', 'pool-0', 'fitting-0-2', 'fitting-0-1'])
            moved = copy.deepcopy(raw); moved['outside']['pools'][0]['at'] = [17000, 3000, 23000, 7000]; moved['floors'][0]['fittings'].pop(1)
            was = g.evaluate('__kit.review.spots()'); self.m = model.parse(moved, HOUSE); self.page(review=True); self.visit(g); now = g.evaluate('__kit.review.spots()')
            self.assertEqual(len(now), 4); self.assertEqual([s['gone'] for s in now], [False, False, False, True]); self.assertEqual(now[0], was[0])
            self.assertAlmostEqual(now[1]['x'], was[1]['x'] + 2000, delta=1); self.assertAlmostEqual(now[1]['d'], was[1]['d'] + 1000, delta=1)

    def test_a_comment_on_a_column_a_railing_a_plant_or_an_area(self):
        """The rest of what stands in the tour is pointed at too, and a comment on it moves along."""
        raw = named(full()); self.m = model.parse(raw, HOUSE); self.page(review=True)
        things = {t['id']: t for f in web.things(self.m)['things'] for t in f}
        with self.opened(reduced_motion='reduce') as g:
            def comment(x, d, y, text):
                p = g.evaluate('([x,d,y])=>{const p=__view.proj(x,d,y),b=document.getElementById("c").getBoundingClientRect();return [p[0]+b.left,p[1]+b.top]}', [x, d, y])
                g.click('#bNote'); g.mouse.click(*p); g.wait_for_selector('#note:not([hidden])'); where = g.inner_text('#noteWhere')
                g.fill('#noteText', text); g.click('#saveNote'); return where
            g.click('#mOut'); self.settle(g)
            self.assertIn('Roses', comment(20000, 15800, -.15, 'White ones')); self.assertIn('shrub', comment(*things['plant-1']['at'], .3, 'Lower')); self.assertIn('path light', comment(*things['garden-light-0']['at'], -.15, 'Taller'))
            g.click('#mWalk'); self.settle(g)
            for x, d, look, y, pitch, word in ((4000, 6000, [4000, 5000], 1.5, 0, 'column'), (5000, 7000, [5000, 6000], .8, -.6, 'railing'), (3400, 1700, [3400, 3300], 1.6, 0, 'lift')):
                g.evaluate('([[a,b],x,d,p])=>{__view.stand(a,b);__view.face(x,d,p)}', [look, x, d, pitch]); self.settle(g)
                self.assertIn(word, comment(x, d, y, 'Slimmer'))
            with g.expect_download() as q: g.click('#saveReview')
            self.assertEqual([c.get('id') for c in json.loads(Path(q.value.path()).read_text(encoding='utf-8'))['comments']], ['area-1', 'plant-1', 'garden-light-0', 'column-0-0', 'railing-0-0', 'lift-0-0'])
            moved = copy.deepcopy(raw); moved['outside']['plants'].reverse(); moved['outside']['plants'][0]['at'] = [14500, 17000]; moved['floors'][0]['columns'].pop(0)
            was = g.evaluate('__kit.review.spots()'); self.m = model.parse(moved, HOUSE); self.page(review=True); self.visit(g); now = g.evaluate('__kit.review.spots()')
            self.assertEqual([s['gone'] for s in now], [False, False, False, True, False, False]); self.assertAlmostEqual(now[1]['x'], was[1]['x'] + 500, delta=1); self.assertEqual(now[0], was[0])

    def test_approve_without_comments(self):
        self.page(review=True)
        with self.opened(timezone_id='Indian/Maldives') as g:
            g.clock.set_fixed_time('2026-12-19T21:00:00Z')
            g.fill('#reviewer', 'Amina'); g.click('#changes'); self.assertIn('Pin a comment first', g.inner_text('#say'))
            g.click('#approve'); self.assertIn('Approved by Amina on 2026-12-20', g.inner_text('#reviewState'))
            self.assertTrue(g.is_disabled('#bNote'))
            g.click('#changes'); self.assertTrue(g.is_enabled('#bNote')); self.assertIn('Pin a comment', g.inner_text('#reviewState'))

    def test_files_are_not_trusted(self):
        self.page(review=True); bad = '"><img src=x onerror="window.hacked=1">'
        review = lambda *c, **more: dict(plan='Reef House', comments=list(c)) | more
        with self.opened() as g:
            for q, says in ((b'hello', 'not a review'), ([], 'not a review'), (review(COMMENT, plan='Other ' + bad), 'another plan: Other'), (dict(comments=[COMMENT]), 'another plan')):
                self.assertIn(says, self.load(g, q)); self.assertEqual(g.locator('#notes button').count(), 0)
            odd = [COMMENT | dict(floor=7), COMMENT | dict(x=None), COMMENT | dict(x=1e9), COMMENT | dict(text=5), None]
            said = self.load(g, review(COMMENT | dict(id=bad, text=bad, room=bad), *odd, sign=dict(name=bad, decision='approved', at=bad, version=bad)))
            self.assertIn('5 of its comments', said); self.assertEqual(g.evaluate('__kit.review.spots()[0].gone'), False)
            g.locator('#notes button').click(); self.assertEqual(g.input_value('#noteText'), bad)
            g.wait_for_timeout(300); self.assertFalse(g.evaluate('!!window.hacked')); self.assertEqual(g.locator('main img').count(), 0)
            asked = []; g.once('dialog', lambda d: (asked.append(d.message), d.dismiss()))
            g.set_input_files('#reviewFile', files=[dict(name='r.json', mimeType='application/json', buffer=json.dumps(review()).encode())]); g.wait_for_timeout(300)
            self.assertIn('Replace', asked[0]); self.assertEqual(g.locator('#notes button').count(), 1)

    def test_phone(self):
        self.page(review=True)
        with self.opened(viewport=dict(width=390, height=844), has_touch=True, is_mobile=True) as g:
            self.assertLess(g.locator('#review').bounding_box()['height'], 60)
            g.tap('#fold'); self.assertTrue(g.is_visible('#approve'))
            g.tap('#bNote'); self.assertTrue(g.is_hidden('#approve'))
            g.locator('.pin:visible').first.tap(); self.assertTrue(g.is_visible('#note'))


if __name__ == '__main__':
    unittest.main()

"""Open the finished tour in a hidden browser, go through every view and list what is wrong.

Pictures of every view are saved for a quick look, also together in one page, check.html. Nothing is sent anywhere: the
tour is opened from disk.
"""
import base64
import html
import io
import sys

from PIL import Image

from . import jobs


class Broken(Exception):
    pass


class CheckError(Exception):
    """The check itself could not run."""


def run(page, shots, job=None):
    bad, views = [], []                                    # views: (file name, what it shows)
    try:
        look(page, shots, bad, views, job or jobs.Job())
    except Broken:
        bad.append('the page did not start, so nothing else was tested')
    (shots / 'check.html').write_text(report(shots, bad, views), encoding='utf-8')
    return bad


def report(shots, bad, views):
    def picture(name):
        small = Image.open(shots / name).convert('RGB')
        small.thumbnail((900, 900))
        out = io.BytesIO()
        small.save(out, 'JPEG', quality=82)
        return base64.b64encode(out.getvalue()).decode()
    found = '<ul>' + ''.join(f'<li>{html.escape(b)}</li>' for b in bad) + '</ul>' if bad else '<p>Nothing wrong was found.</p>'
    figures = ''.join(f'<figure><img alt="" src="data:image/jpeg;base64,{picture(n)}"><figcaption>{html.escape(text)}</figcaption></figure>' for n, text in views)
    return f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Tour check</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;margin:24px;color:#172a3a;background:#f3f6f8}}main{{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,380px),1fr));gap:18px}}
figure{{margin:0;background:white;border-radius:10px;overflow:hidden}}img{{display:block;width:100%;height:260px;object-fit:contain;background:#dde5ea}}figcaption{{padding:8px 12px}}</style>
<h1>Tour check</h1>{found}<main>{figures}</main></html>"""


def look(page, shots, bad, views, job):
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise CheckError('The tour check needs Playwright: uv pip install --python .venv/bin/python playwright, then .venv/bin/playwright install chromium')
    shots.mkdir(parents=True, exist_ok=True)
    job.at(0, 'Opening the tour')
    for old in shots.glob('*.png'):
        old.unlink()
    gl = ['--use-angle=metal'] if sys.platform == 'darwin' else ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(args=[*gl, '--ignore-gpu-blocklist'])
        except Error:
            for installed in ('chrome', 'msedge'):         # every Windows has Edge
                try:
                    b = p.chromium.launch(channel=installed, args=[*gl, '--ignore-gpu-blocklist'])
                    break
                except Error:
                    pass
            else:
                raise CheckError('The tour check needs a browser. Install Google Chrome, or run .venv/bin/playwright install chromium')

        def open_page(**how):
            g = b.new_context(**how).new_page()
            g.on('pageerror', lambda e: bad.append(f'page error: {e}'))
            g.on('console', lambda q: bad.append('page error: ' + q.text[:200]) if q.type == 'error' and 'ERR_' not in q.text else None)
            g.set_default_timeout(120000)                     # an old computer needs its time
            g.goto(page.resolve().as_uri(), wait_until='commit')
            ready = "window.tourReady?.then(() => { window.__checked = true; }), !!window.__checked && !!window.__kit && !document.getElementById('say').textContent.includes('Loading')"      # the first view shows before the walk is ready
            for _ in range(480):                              # up to two minutes, less when the page has already failed
                if g.evaluate(ready): break
                if bad or _ == 479: raise Broken
                job.check()
                g.wait_for_timeout(250)
            g.wait_for_timeout(1200)
            return g

        g = open_page(viewport=dict(width=1280, height=800))

        floors, rooms = g.evaluate('__kit.floors'), g.evaluate('__kit.rooms')
        steps = 11 + 2 * len(floors) + len(rooms)          # about as many pictures, and a little for the end

        def shot(name, text, wait=1100, q=None):
            job.at(min(.95, len(views) / steps), text)
            (q or g).wait_for_timeout(wait)
            (q or g).screenshot(path=shots / f'{name}.png')
            views.append((f'{name}.png', text))
        on = lambda i: f' · {floors[i]}' if len(floors) > 1 else ''
        shot('1-overview', 'Overview' + on(0))
        labels = lambda q, where: [bad.append(f'the label of "{n}" does not fit in the {where}. Move its pin or give it a short name') for n in q.evaluate('__kit.hidden()')]
        labels(g, 'overview')
        for i in range(1, len(floors)):
            g.click(f'#floors [data-f="{i}"]'); shot(f'1-overview-floor-{i + 1}', 'Overview' + on(i)); labels(g, f'overview of {floors[i]}')
        if len(floors) > 1: g.click('#floors [data-f="0"]'); g.wait_for_timeout(1000)
        g.click('#tLow'); shot('2-low-walls', 'Low walls'); g.click('#tLow')
        g.click('#mPlan'); shot('3-top-down', 'Top view'); labels(g, 'top view'); g.click('#bLine'); shot('4-line-drawing', 'Line drawing' + on(0))
        for i in range(1, len(floors)):
            g.click(f'#floors [data-f="{i}"]'); shot(f'4-line-drawing-floor-{i + 1}', 'Line drawing' + on(i))
        g.click('#bLine')
        if len(floors) > 1: g.click('#floors [data-f="0"]')
        if g.is_visible('#mOut'): g.click('#mOut'); shot('4-outside', 'Outside')
        g.click('#mWalk'); shot('5-walk-start', 'Start of the walk')
        for i, name in enumerate(rooms):
            g.evaluate('i => __kit.enter(i)', i)
            shot(f'6-room-{i + 1:02d}', name, 500)
            if not g.evaluate('__kit.free()'): bad.append(f'room "{name}": the visitor stands inside something')
            if g.evaluate('__kit.inRoom()') != name: bad.append(f'room "{name}": the visitor stands in {g.evaluate("__kit.inRoom()") or "a doorway"} instead')
            far = g.evaluate('__kit.ahead()')
            if far < .6: bad.append(f'room "{name}": the view is blocked by something {far:.1f} m away. Change stand or look')
            moved = False
            for key in 'wasd':                                # at least one direction must be open
                a = g.evaluate('__kit.at()'); g.keyboard.down(key)
                for _ in range(20):                           # a slow computer takes longer than a moment to draw the next picture
                    g.wait_for_timeout(100); moved = g.evaluate('__kit.at()') != a
                    if moved: break
                g.keyboard.up(key)
                if moved: break
            if not moved: bad.append(f'room "{name}": the visitor cannot move')
        for i in range(g.evaluate('__kit.stairs')):
            for up in (True, False):
                job.check()
                c = g.evaluate('([i, up]) => __kit.climb(i, up)', [i, up])
                way = f'walking {"up" if up else "down"} stairs {i + 1}'
                if not c['free']: bad.append(f'{way} ends inside something')
                if any(abs(a - b) > .25 for a, b in zip(c['ys'], c['ys'][1:])): bad.append(f'{way}: the height jumps')
                if up: shot(f'6-stairs-{i + 1}-top', f'Top of stairs {i + 1}', 300)
        for i, stops in enumerate(g.evaluate('__kit.lifts')):
            for start, end in [*zip(stops, stops[1:]), (stops[-1], stops[0])]:
                job.check()
                c = g.evaluate('([i, start, end]) => __kit.ride(i, start, end)', [i, start, end])
                if c['floor'] != end or not c['free'] or not c['out']: bad.append(f'lift {i + 1} does not take visitors from {floors[start]} to {floors[end]}')
                if end == stops[1]: shot(f'6-lift-{i + 1}', f'Lift {i + 1}', 300)
        job.at(min(.95, len(views) / steps), 'Playing the guided tour')
        t = g.evaluate('__kit.tour()')
        bad += t['bad']
        if not t['done']: bad.append('the tour does not reach its end')
        print(f"  tour length: about {t['seconds']:.0f} seconds")
        m = open_page(viewport=dict(width=390, height=780), device_scale_factor=2, has_touch=True, is_mobile=True, color_scheme='dark')
        shot('7-phone-overview', 'Phone · overview', 0, m)
        labels(m, 'phone overview')
        if m.evaluate('document.documentElement.scrollWidth') > 390: bad.append('the page is wider than a phone screen')
        m.tap('#mWalk'); shot('8-phone-walk', 'Phone · walk', 900, m)
        box = [m.locator(i).bounding_box() for i in ('#sMove', '#mini', '#sLook')]
        if any(p['x'] + p['width'] > q['x'] for p, q in zip(box, box[1:])) or box[0]['x'] < 0 or box[2]['x'] + box[2]['width'] > 390: bad.append('the joysticks and the map overlap on a phone')
        m.evaluate("Object.defineProperty(document, 'fullscreenEnabled', {value: false})")    # a window in full screen cannot be resized
        m.tap('#expandWalk')
        if m.is_visible('header'): bad.append('full view did not hide the header')
        m.set_viewport_size(dict(width=780, height=390))
        shot('9-phone-landscape', 'Phone on its side', 300, m)
        for name in ('#sMove', '#mini', '#sLook', '#expandWalk'):
            box = m.locator(name).bounding_box()
            if not box or box['x'] < 0 or box['y'] < 0 or box['x'] + box['width'] > 780 or box['y'] + box['height'] > 390:
                bad.append(f'{name} is outside the landscape phone viewport')
        m.tap('#expandWalk')
        if not m.is_visible('header'): bad.append('leaving full view did not restore the header')
        b.close()

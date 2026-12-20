"""Open the finished tour in a hidden browser, go through every view and list what is wrong.

Pictures of every view are saved for a quick look. Nothing is sent anywhere: the page is opened from disk.
"""
import sys


class Broken(Exception):
    pass


def run(page, shots):
    bad = []
    try:
        look(page, shots, bad)
    except Broken:
        bad.append('the page did not start, so nothing else was tested')
    return bad


def look(page, shots, bad):
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        sys.exit('The tour check needs Playwright: uv pip install --python .venv/bin/python playwright, then .venv/bin/playwright install chromium')
    shots.mkdir(exist_ok=True)
    for old in shots.glob('*.png'):
        old.unlink()
    gl = ['--use-angle=metal'] if sys.platform == 'darwin' else ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(args=[*gl, '--ignore-gpu-blocklist'])
        except Error:
            b = p.chromium.launch(channel='chrome', args=[*gl, '--ignore-gpu-blocklist'])    # the installed Chrome

        def open_page(**how):
            g = b.new_context(**how).new_page()
            g.on('pageerror', lambda e: bad.append(f'page error: {e}'))
            g.on('console', lambda q: bad.append('page error: ' + q.text[:200]) if q.type == 'error' and 'ERR_' not in q.text else None)
            g.goto(page.resolve().as_uri())
            for _ in range(240):                              # up to a minute, less when the page has already failed
                if g.evaluate("!!window.__kit && !document.getElementById('say').textContent.includes('Loading')"): break
                if bad or _ == 239: raise Broken
                g.wait_for_timeout(250)
            g.wait_for_timeout(1200)
            return g

        g = open_page(viewport=dict(width=1280, height=800))

        def shot(name, wait=1100):
            g.wait_for_timeout(wait)
            g.screenshot(path=shots / f'{name}.png')
        shot('1-overview')
        labels = lambda q, where: [bad.append(f'the label of "{n}" does not fit in the {where}. Move its pin or give it a short name') for n in q.evaluate('__kit.hidden()')]
        floors = g.evaluate('__kit.floors')
        labels(g, 'overview')
        for i in range(1, len(floors)):
            g.click(f'#floors [data-f="{i}"]'); shot(f'1-overview-floor-{i + 1}'); labels(g, f'overview of {floors[i]}')
        if len(floors) > 1: g.click('#floors [data-f="0"]'); g.wait_for_timeout(1000)
        g.click('#tLow'); shot('2-low-walls'); g.click('#tLow')
        g.click('#mPlan'); shot('3-top-down'); labels(g, 'top view'); g.click('#bLine'); shot('4-line-drawing')
        for i in range(1, len(floors)):
            g.click(f'#floors [data-f="{i}"]'); shot(f'4-line-drawing-floor-{i + 1}')
        g.click('#bLine')
        if len(floors) > 1: g.click('#floors [data-f="0"]')
        g.click('#mWalk'); shot('5-walk-start')
        for i, name in enumerate(g.evaluate('__kit.rooms')):
            g.evaluate('i => __kit.enter(i)', i)
            shot(f'6-room-{i + 1:02d}', 500)
            if not g.evaluate('__kit.free()'): bad.append(f'room "{name}": the visitor stands inside something')
            if g.evaluate('__kit.inRoom()') != name: bad.append(f'room "{name}": the visitor stands in {g.evaluate("__kit.inRoom()") or "a doorway"} instead')
            far = g.evaluate('__kit.ahead()')
            if far < .6: bad.append(f'room "{name}": the view is blocked by something {far:.1f} m away. Change stand or look')
            moved = False
            for key in 'wasd':                                # at least one direction must be open
                a = g.evaluate('__kit.at()'); g.keyboard.down(key); g.wait_for_timeout(180); g.keyboard.up(key)
                moved = moved or g.evaluate('__kit.at()') != a
            if not moved: bad.append(f'room "{name}": the visitor cannot move')
        for i in range(g.evaluate('__kit.stairs')):
            for up in (True, False):
                c = g.evaluate('([i, up]) => __kit.climb(i, up)', [i, up])
                way = f'walking {"up" if up else "down"} stairs {i + 1}'
                if not c['free']: bad.append(f'{way} ends inside something')
                if any(abs(a - b) > .25 for a, b in zip(c['ys'], c['ys'][1:])): bad.append(f'{way}: the height jumps')
                if up: shot(f'6-stairs-{i + 1}-top', 300)
        for i, stops in enumerate(g.evaluate('__kit.lifts')):
            for start, end in [*zip(stops, stops[1:]), (stops[-1], stops[0])]:
                c = g.evaluate('([i, start, end]) => __kit.ride(i, start, end)', [i, start, end])
                if c['floor'] != end or not c['free'] or not c['out']: bad.append(f'lift {i + 1} does not take visitors from {floors[start]} to {floors[end]}')
                if end == stops[1]: shot(f'6-lift-{i + 1}', 300)
        t = g.evaluate('__kit.tour()')
        bad += t['bad']
        if not t['done']: bad.append('the tour does not reach its end')
        print(f"  tour length: about {t['seconds']:.0f} seconds")
        m = open_page(viewport=dict(width=390, height=780), device_scale_factor=2, has_touch=True, is_mobile=True, color_scheme='dark')
        m.screenshot(path=shots / '7-phone-overview.png')
        labels(m, 'phone overview')
        if m.evaluate('document.documentElement.scrollWidth') > 390: bad.append('the page is wider than a phone screen')
        m.tap('#mWalk'); m.wait_for_timeout(900); m.screenshot(path=shots / '8-phone-walk.png')
        box = [m.locator(i).bounding_box() for i in ('#sMove', '#mini', '#sLook')]
        if any(p['x'] + p['width'] > q['x'] for p, q in zip(box, box[1:])) or box[0]['x'] < 0 or box[2]['x'] + box[2]['width'] > 390: bad.append('the joysticks and the map overlap on a phone')
        m.evaluate("Object.defineProperty(document, 'fullscreenEnabled', {value: false})")    # a window in full screen cannot be resized
        m.tap('#expandWalk')
        if m.is_visible('header'): bad.append('full view did not hide the header')
        m.set_viewport_size(dict(width=780, height=390))
        m.wait_for_timeout(300)
        m.screenshot(path=shots / '9-phone-landscape.png')
        for name in ('#sMove', '#mini', '#sLook', '#expandWalk'):
            box = m.locator(name).bounding_box()
            if not box or box['x'] < 0 or box['y'] < 0 or box['x'] + box['width'] > 780 or box['y'] + box['height'] > 390:
                bad.append(f'{name} is outside the landscape phone viewport')
        m.tap('#expandWalk')
        if not m.is_visible('header'): bad.append('leaving full view did not restore the header')
        b.close()

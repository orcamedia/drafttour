"""Run with python -m unittest discover -s tests -p editor_browser.py."""
import base64
import copy
from contextlib import contextmanager
import hashlib
import io
import json
import math
import os
import re
import shutil
from pathlib import Path
import struct
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile
from http.server import ThreadingHTTPServer

import ezdxf
from playwright.sync_api import expect, sync_playwright
from PIL import Image, ImageDraw, ImageFont, ImageOps
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union
import yaml

import plans
import outside_shapes
import test_dxf_lifts
from drafttour import brand, cad, collection, curtains, editor, glb, ids, languages, lifts, model, models, openingstyles, outside, packet, packs, places, pools, roomnames, salesplan, schedule, stairs, studio, team, web, workspace
from test_collection import apart, crate
from test_ids import named


def workspace_files(file):
    """What is in a project file."""
    with zipfile.ZipFile(file) as z: return z.namelist()


expect.set_options(timeout=30000)                          # a slow computer needs its time
ENGINE = os.environ.get('DRAFTTOUR_BROWSER', 'chromium')     # webkit is the engine of the Mac app's window


def setUpModule():
    patched = patch.object(studio.Door, 'knows', return_value=True)          # these browsers are let in. tests/test_door.py tries the door itself
    patched.start(); unittest.addModuleCleanup(patched.stop)


def launch(runtime, drawn=False, autosave=False):
    """The browser to test in. Chromium draws 3D without a graphics card when a test looks at the picture.
    Autosave is off, so that a test decides when a plan is saved. The panel is kept open at the side, so that a test reaches what is in it with one click:
    test_the_panel_is_away_and_its_groups_are_menus has the panel as a wide window first shows it."""
    browser = getattr(runtime, ENGINE).launch() if ENGINE != 'chromium' else runtime.chromium.launch(args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] if drawn else [])
    def quiet(make):
        def made(**options):
            place = make(**options)
            place.add_init_script("window.draftTourPanel='kept';" + ('' if autosave else "try{localStorage.setItem('drafttour.autosave','off')}catch{}"))
            if hasattr(place, 'set_content'): place.evaluate("window.draftTourPanel='kept'")           # a page written with set_content runs no such script
            return place
        return made
    browser.new_page, browser.new_context = quiet(browser.new_page), quiet(browser.new_context)
    return browser


def finger(page):
    """Fingers that can stay on the screen: Playwright's own can only tap. press and slide take where each finger is, lift takes them all off.
    Chromium is sent real touches, so its own long press comes too, as on a phone. The other engines get pointer events written by hand."""
    if ENGINE == 'chromium':
        wire = page.context.new_cdp_session(page)
        send = lambda kind, points: wire.send('Input.dispatchTouchEvent', dict(type=kind, touchPoints=[dict(x=round(x), y=round(y), id=i) for i, (x, y) in enumerate(points)]))
        return (lambda *points: send('touchStart', points)), (lambda *points: send('touchMove', points)), (lambda: send('touchEnd', []))
    page.evaluate("""() => { window.fingers = [];
        for (const name of ['setPointerCapture', 'releasePointerCapture']) { const real = Element.prototype[name]; Element.prototype[name] = function (id) { try { real.call(this, id); } catch (error) { if (id < 40) throw error; } }; }
        window.fingerSays = (kind, points) => { const say = (type, i, [x, y], on) => on.dispatchEvent(new PointerEvent(type, { pointerId: 40 + i, pointerType: 'touch', isPrimary: i === 0, button: type === 'pointermove' ? -1 : 0,
            buttons: type === 'pointerup' ? 0 : 1, clientX: x, clientY: y, bubbles: true, cancelable: true, composed: true }));
          if (kind === 'lift') { fingers.forEach((f, i) => { say('pointerup', i, f.at, f.on); say('lostpointercapture', i, f.at, f.on); }); fingers.length = 0; return; }
          points.forEach((at, i) => { if (fingers[i]) { fingers[i].at = at; say('pointermove', i, at, fingers[i].on); return; }       // what took the press keeps the finger, as the plan and the 3D view do
            const under = document.elementFromPoint(...at); fingers[i] = { at, on: under.closest('#drawing,#model') || under }; say('pointerdown', i, at, under); }); }; }""")
    return (lambda *points: page.evaluate('p=>fingerSays("press",p)', [list(p) for p in points])), (lambda *points: page.evaluate('p=>fingerSays("slide",p)', [list(p) for p in points])), (lambda: page.evaluate('fingerSays("lift")'))


def last_said(page):
    """What the editor said last: at the field whose value was not taken, or else in the notice over the plan."""
    return page.locator('#fieldWrong, #noticeText').last


def told(page, text, whole=True):
    """The editor says this, wherever that belongs: in the line under the plan, in a notice over it, or at a field."""
    page.wait_for_function("""([text, whole]) => ['hint', 'fieldWrong', 'noticeText'].some(id => { const said = document.getElementById(id)?.textContent.replace(/\\s+/g, ' ').trim();
        return said !== undefined && (whole ? said === text : said.includes(text)); })""", arg=[' '.join(text.split()), whole], timeout=10000)


def export(page, click=None):
    """Asks for the plan as a file. On a small screen, and with Studio, its button is in the Export menu."""
    click = click or page.click
    if not page.locator('#export').is_visible(): click('#exportMenu')
    click('#export')


def bare(o):
    """An object of a plan, or a list of them, without the ids."""
    return [bare(q) for q in o] if isinstance(o, list) else {k: bare(v) for k, v in o.items() if k != 'id'} if isinstance(o, dict) else o


def even_light(page):
    """Calculated light that was not made in Blender, the same everywhere, for the tour that page shows."""
    corners, more = page.evaluate("""() => { const P = PLAN.floors[0], items = ownItems(P.items, P.doors, P.doorH, P.palette);
        return [buildScene(THREE, {...P, items}).parts.reduce((n, p) => n + p.geo.attributes.position.count, 0),
                buildThings(THREE, P, MODELS, {}).reduce((n, t) => n + t.p.n, 0)]; }""")

    def picture(side):
        out = io.BytesIO()
        Image.new('RGB', (side, side), (150,) * 3).save(out, 'PNG')
        return 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode()
    light = dict(key='test', top=3.2, n=corners, small=picture(int(corners ** .5) + 1), **{k: picture(64) for k in ('atlas', 'floor', 'ceil')})
    if more: light |= dict(m=more, things=picture(int(more ** .5) + 1))
    return f'const LIGHT=[{json.dumps(light)}];'


class EditorBrowser(unittest.TestCase):
    def test_parametric_furniture(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8'))
            page.click('#pfNew')
            page.select_option('#pfPreset', 'console')
            expect(page.locator('#pfInfo')).to_contain_text('8 compartments')
            page.fill('#pf-columns', '1')
            expect(page.locator('#pfApply')).to_be_disabled()
            page.fill('#pf-columns', '3')
            expect(page.locator('#pfInfo')).to_contain_text('6 compartments')
            page.click('#pfApply')
            page.click('#rotate')
            page.click('#pfEdit')
            expect(page.locator('#pf-columns')).to_have_value('3')
            page.set_viewport_size(dict(width=375, height=700))
            page.select_option('#pfPreset', 'coffee')
            expect(page.locator('#pfStorage')).to_be_hidden()
            expect(page.locator('#pfView svg')).to_be_visible()
            self.assertTrue(page.locator('#pfDialog').evaluate('el=>el.scrollWidth<=el.clientWidth'))
            page.click('#pfCancel')
            expect(page.locator('#pfDialog')).to_be_hidden()
            self.assertEqual(errors, [])
            browser.close()

    def test_wall_light(self):
        """Added from the list, set in the sidebar, and the same light in the exported plan and in the tour."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8'))
            page.select_option('#library', 'wall_light')
            page.click('#add')
            expect(page.locator('#w')).to_have_value('60')
            expect(page.locator('#h')).to_have_value('110')
            page.select_option('#wl-metal', 'black')
            page.select_option('#wl-shine', 'both')
            page.fill('#wl-height', '5000'); page.press('#wl-height', 'Tab')
            expect(last_said(page)).to_contain_text('Height must be between 150 and 2400')
            expect(page.locator('#wl-height')).to_have_value('650')
            page.fill('#wl-height', '900'); page.press('#wl-height', 'Tab')
            item = page.evaluate('plan.items.at(-1)')
            self.assertEqual({k: item.get(k) for k in ('type', 'metal', 'shine', 'height', 'tone')}, dict(type='wall_light', metal='black', shine='both', height=900, tone=None))
            made = page.evaluate('tourData().floors[0].items.at(-1)')
            self.assertEqual((made['above_floor'], made['tone'], made['height']), (1250, 'warm', 900))
            self.assertTrue(made['svg'].startswith('M-30 '))
            page.select_option('#wl-beam', 'narrow')
            self.assertEqual((page.evaluate('plan.items.at(-1).beam'), page.evaluate('tourData().floors[0].items.at(-1).beam')), ('narrow', 'narrow'))
            page.select_option('#wl-beam', 'even')
            self.assertNotIn('beam', page.evaluate('plan.items.at(-1)'))
            page.select_option('#wl-metal', 'brass')                 # the usual value is left out again
            self.assertNotIn('metal', page.evaluate('plan.items.at(-1)'))
            page.click('#rotate')
            expect(page.locator('#w')).to_have_value('110')
            self.assertEqual(errors, [])
            browser.close()

    def test_tv_wall(self):
        """A whole television wall in one go, changed by opening it again, on every wall of a room."""
        root = Path(__file__).resolve().parents[1]
        raw = model.read_yaml((root / 'examples/tv-wall.yaml').read_text(encoding='utf-8'))
        for k in ('wall_finishes', 'fittings'): raw.pop(k)
        raw['items'] = [dict(type='sofa', at=[1900, 3100, 4100, 4000], face='up')]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            path, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            path.write_text(json.dumps(raw), encoding='utf-8')
            editor.write(model.load(path), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=1000))
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8'))
            items, finishes = lambda: page.evaluate('plan.items'), lambda: page.evaluate('plan.wall_finishes||[]')
            def build():
                path.write_text(page.evaluate('yaml()'), encoding='utf-8')
                return model.load(path)
            before = page.evaluate('yaml()')
            page.click('#tvNew')
            expect(page.locator('#tv-wall option:checked')).to_contain_text('Top wall')            # the sofa looks at it
            expect(page.locator('#tvView svg')).to_be_visible()
            page.fill('#tv-width', '9000')
            expect(page.locator('#tvError')).to_contain_text('reaches past')
            expect(page.locator('#tvApply')).to_be_disabled()
            page.fill('#tv-width', '5700')
            page.click('#tvApply')
            self.assertEqual([o['type'] for o in items()], ['sofa', 'cabinet', 'box', 'wall_light', 'wall_light', 'decor', 'decor'])
            self.assertEqual([f['kind'] for f in finishes()], ['paint', 'fluted', 'fluted'])
            self.assertEqual(finishes()[1]['line'], [150, 150, 1050, 150])
            self.assertEqual([f.get('corners') for f in finishes()], [None, 'top_right', 'top_left'])
            m = build()
            self.assertEqual(m.warnings, [])
            self.assertTrue(all(f.runs for f in m.wall_finishes))

            page.click('#tvNew')                                                                   # in wood and marble: in the plan, in the build, and there again
            page.select_option('#tv-cabinetMade', 'walnut_veneer'); page.select_option('#tv-topMade', 'white_marble')
            expect(page.locator('#tv-cabinet')).to_have_value(page.evaluate('DATA.photos.walnut_veneer.color'))
            page.click('#tvApply')
            made = items()[1]['parametric']
            self.assertEqual((made['finish'], made['top_finish'], made['color']), ('walnut_veneer', 'white_marble', page.evaluate('DATA.photos.walnut_veneer.color')))
            self.assertEqual(web.data(m := build(), m.floors)['items'][1]['cloth'], page.evaluate('sceneObjects(true).items[1].cloth'))
            page.evaluate("selected='items-1';refresh()"); page.click('#pfEdit')                   # custom furniture has the same lists
            expect(page.locator('#pf-finish')).to_have_value('walnut_veneer')
            page.select_option('#pf-top_finish', '')
            page.click('#pfApply')
            self.assertEqual({k: v for k, v in items()[1]['parametric'].items() if 'finish' in k}, dict(finish='walnut_veneer'))
            page.click('#tvNew')
            expect(page.locator('#tv-cabinetMade')).to_have_value('walnut_veneer')
            page.select_option('#tv-cabinetMade', '')
            page.click('#tvApply')
            self.assertNotIn('finish', items()[1]['parametric'])
            for _ in range(3): page.evaluate("$('undo').click()")
            self.assertNotIn('finish', items()[1]['parametric'])

            # opened again it reads what is there, keeps what it does not ask for, and takes its place
            page.evaluate("edit(()=>{const c=plan.items.find(o=>o.type==='cabinet');c.height=500;})")
            page.click('#tvNew')
            expect(page.locator('#tvApply')).to_have_text('Change TV wall')
            expect(page.locator('#tv-width')).to_have_value('5700')
            expect(page.locator('#tv-inches')).to_have_value('75')
            page.fill('#tv-width', '5000'); page.fill('#tv-long', '4000'); page.fill('#tv-panel', '700')
            page.select_option('#tv-inches', '65'); page.select_option('#tv-metal', 'black'); page.uncheck('#tv-decor')
            page.click('#tvApply')
            self.assertEqual([o['type'] for o in items()], ['sofa', 'cabinet', 'box', 'wall_light', 'wall_light'])
            cabinet = items()[1]
            self.assertEqual((cabinet['at'][0], cabinet['at'][2], cabinet['height'], cabinet['parametric']['strip']), (1000, 5000, 500, 'black'))
            self.assertEqual([f['line'] for f in finishes()], [[150, 150, 5850, 150], [500, 150, 1200, 150], [4800, 150, 5500, 150]])
            self.assertEqual({o.get('metal') for o in items() if o['type'] == 'wall_light'}, {'black'})
            self.assertEqual(build().warnings, [])
            for _ in range(3): page.click('#undo')
            self.assertEqual(page.evaluate('yaml()'), before)

            # with an LED ceiling the panels end at its border, and the tracks that were placed by themselves go
            page.click('#tvNew'); page.check('#tv-led'); page.click('#tvApply')
            self.assertEqual([f.get('to') for f in finishes()], [None, 2550, 2550])
            self.assertEqual([f['type'] for f in page.evaluate('plan.fittings')], ['led_ceiling'] + ['downlight'] * 3)
            self.assertEqual(build().warnings, [])
            page.click('#tvNew')
            expect(page.locator('#tvLedBox')).to_be_hidden()                  # it has one now
            page.click('#tvCancel')

            # the left wall has nothing in it, the right one only what its window leaves
            page.click('#undo')
            page.click('#tvNew')
            sides = page.locator('#tv-wall option').all_text_contents()
            self.assertEqual([s.split(' ')[0] for s in sides], ['Top', 'Left', 'Bottom'])
            page.select_option('#tv-wall', '1'); page.click('#tvApply')
            self.assertEqual({o.get('face') for o in items()[1:] if o['type'] != 'decor'}, {'right'})
            m = build()
            self.assertEqual(m.warnings, [])
            self.assertTrue(all(f.runs for f in m.wall_finishes))
            self.assertEqual(errors, [])
            browser.close()

    def test_sales_plan_settings(self):
        """Subtitle, units, north and the key plan: set in Studio, read by the build, and gone again with Undo."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            browser = launch(runtime, drawn=True)
            errors = []
            def studio(source):
                m, html = model.load(root / source), Path(folder) / 'editor.html'
                editor.write(m, html)
                page = browser.new_page(viewport=dict(width=1280, height=900))
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(html.as_uri())
                return m, page
            def built(page):
                made = Path(folder) / 'plan.yaml'; made.write_text(page.evaluate('yaml()'), encoding='utf-8')
                return model.load(made)
            for source in ('projects/_starter/plan.yaml', 'examples/balconies.yaml'):      # the example of a room reads as on the sheet
                m, page = studio(source)
                for units in model.SALES_UNITS:
                    for row, r in zip(schedule.rows(m), m.rooms):
                        self.assertEqual(page.evaluate('([u,n])=>salesSample(u,plan.rooms.find(r=>r.name===n))', [units, r.name]),
                                         ' · '.join([salesplan.size(row, units), *salesplan.areas(row['area'], units)]))
                if 'balconies' in source:                        # what is there opens as it is, and saving changes nothing
                    before = page.evaluate('yaml()')
                    page.click('#openSales')
                    self.assertEqual([page.input_value('#spSubtitle'), page.is_checked('#spKeyOn'), page.is_checked('#spNorthOn')], [m.sales.subtitle, True, True])
                    page.click('#spSave')
                    self.assertEqual([page.evaluate('yaml()') == before, page.is_disabled('#undo')], [True, True])
                page.close()

            m, page = studio('projects/_starter/plan.yaml')
            before = page.evaluate('yaml()')
            page.click('#openSales')
            page.fill('#spSubtitle', ' Type B · Level 4 ')
            page.select_option('#spUnits', 'imperial')
            page.check('#spNorthOn')
            box = page.locator('#spDial').bounding_box()
            page.mouse.click(box['x'] + box['width'] - 6, box['y'] + box['height'] / 2)
            self.assertEqual(page.input_value('#spNorth'), '90')
            page.fill('#spNorth', '360')
            self.assertTrue(page.is_disabled('#spSave'))
            page.fill('#spNorth', '35')
            page.check('#spKeyOn')
            expect(page.locator('#spWrong')).to_contain_text('Draw the whole floor')
            self.assertTrue(page.is_disabled('#spSave'))
            page.locator('#spBoard').scroll_into_view_if_needed()
            spot = lambda x, d: page.evaluate('([x,d])=>{const p=new DOMPoint(x,d).matrixTransform($("spBoard").getScreenCTM());return [p.x,p.y];}', [x, d])
            tap = lambda x, d: page.mouse.click(*spot(x, d))
            def drag(a, b):
                a, b = spot(*a), spot(*b); page.mouse.move(*a); page.mouse.down(); page.mouse.move(*b, steps=4); page.mouse.up()
            drag((-8000, -30), (16000, 6060))                    # the sides fall in line with the home
            page.click('#spDraw-part')
            for x, d in ((-8000, 0), (-4000, 0), (-4000, 6000), (-8000, 6000), (-8000, 0)): tap(x, d)
            page.click('#spDraw-part'); tap(9000, 1000); tap(10000, 1000); tap(9500, 1500)
            page.keyboard.press('Backspace'); tap(9000, 2000); tap(9000, 1000)
            page.keyboard.press('Delete')                        # a triangle, taken out again
            page.click('#spUndo')
            page.click('#spSave')
            key = page.evaluate('all.sales_plan.key_plan')
            self.assertEqual((key['unit'], len(key['parts']), len(key['parts'][1])), (m.outline, 2, 3))
            self.assertEqual([[p[1] for p in key['floor']], len(key['floor'])], [[0, 0, 6000, 6000], 4])
            expect(page.locator('#salesBadge')).to_have_text('Type B · Level 4')
            got = built(page).floors[0]
            self.assertEqual((got.sales.subtitle, got.sales.units, got.north, got.sales.key.unit), ('Type B · Level 4', 'imperial', 35, key['unit']))
            salesplan.write(built(page), Path(folder), 'x')       # and the sheet can be made

            page.click('#openSales')                             # a corner, a new corner, and the whole shape
            page.locator('#spBoard').scroll_into_view_if_needed()
            tap(4000, 3000)
            drag((8000, 6000), (7000, 5000))
            corner = page.evaluate("[...document.querySelectorAll('#spBoard [data-corner]')].map(e=>[+e.getAttribute('cx'),+e.getAttribute('cy')])")
            self.assertTrue(any(abs(x - 7000) < 300 and abs(d - 5000) < 300 for x, d in corner), corner)
            mid = page.evaluate("(e=>[+e.getAttribute('cx'),+e.getAttribute('cy')])(document.querySelector('#spBoard [data-mid=\"0\"]'))")
            drag(mid, (mid[0], mid[1] + 1000))
            self.assertEqual(page.locator('#spBoard [data-corner]').count(), len(m.outline) + 1)
            page.click('#spUndo'); page.click('#spUndo')
            page.select_option('#spUnits', 'both')
            page.uncheck('#spKeyOn'); page.uncheck('#spNorthOn'); page.fill('#spSubtitle', '')
            page.click('#spSave')
            self.assertEqual(page.evaluate("['sales_plan' in all,'north' in all]"), [False, False])
            self.assertEqual(page.evaluate('yaml()'), before)
            page.click('#undo')
            self.assertEqual(page.evaluate('all.sales_plan.key_plan'), key)
            page.click('#undo')
            self.assertEqual(page.evaluate('yaml()'), before)
            page.close()

            m, page = studio('tests/projects/reef-house/plan.yaml')    # with floors it is one setting for them all
            page.click('#openSales'); page.fill('#spSubtitle', 'House 4'); page.check('#spNorthOn'); page.fill('#spNorth', '10'); page.click('#spSave')
            self.assertEqual([(f.sales.subtitle, f.north) for f in built(page).floors], [('House 4', 10)] * len(m.floors))
            self.assertEqual(errors, [])
            browser.close()

    def test_one_camera(self):
        """Turning the model and looking around in Walk draw with the camera of the frame before. With a new one, three prepares the whole house again for each frame."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as playwright:
            browser = launch(playwright, drawn=True); html = Path(folder) / 'edit.html'
            editor.write(model.load(Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'), html)
            page = browser.new_page(viewport=dict(width=1100, height=700)); page.goto(html.as_uri())
            for button, move in (('#preview', 'angle+=.1'), ('#decorate', 'angle+=.1'), ('#walk', 'view.yaw+=.1')):
                page.click(button); page.wait_for_function('scene&&renderer&&!canvas.hidden&&!walkTimer&&!viewWait', timeout=30000)     # the view before stays for a moment
                seen = page.evaluate("""move => { const draw = renderer.render, eyes = new Set(), places = new Set();
                    renderer.render = (world, eye) => { if (world === scene) { eyes.add(eye); places.add(eye.quaternion.toArray().join()); } };
                    try { for (let i = 0; i < 3; i++) { eval(move); paint(); } } finally { renderer.render = draw; }
                    return [eyes.size, places.size]; }""", move)
                self.assertEqual(seen, [1, 3], button)
                if button == '#decorate': page.get_by_role('button', name='Done').first.click()
            browser.close()

    def test_moving_in_3d(self):
        """The 3D views zoom to the pointer and slide, a right-click there has a menu, a sign says that a view is being made, and Walk goes out into the garden."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as playwright:
            browser = launch(playwright, drawn=True); html, errors = Path(folder) / 'edit.html', []
            editor.write(model.load(Path(__file__).resolve().parents[1] / 'examples/garden-house.yaml'), html)
            page = browser.new_page(viewport=dict(width=1100, height=800)); page.on('pageerror', lambda e: errors.append(str(e))); page.goto(html.as_uri())
            expect(page.locator('#opening')).to_be_hidden()
            ready = lambda: page.wait_for_function('scene&&!viewWait&&$("viewBusy").hidden', timeout=30000)
            shown = page.evaluate("""() => new Promise(done => { new MutationObserver((_, me) => { me.disconnect(); done([$('viewBusy').hidden, scene ?? null]); }).observe($('viewBusy'), {attributes: true}); $('preview').click(); })""")
            self.assertEqual(shown, [False, None]); ready()                    # the sign is there before the work starts

            box = page.locator('#model').bounding_box(); far = [round(box['x'] + box['width'] * .75), round(box['y'] + box['height'] * .35)]
            under = lambda level: page.evaluate('([x,y,z])=>modelLevel({clientX:x,clientY:y},z)', [*far, level])
            for button, level, centre in ((None, 0, '[cx,cy]'), ('#fromOutside', 1000, 'viewShift'), ('#decorate', 500, 'viewShift')):
                if button: page.click(button); ready()
                if button == '#decorate': box = page.locator('#model').bounding_box(); far = [round(box['x'] + box['width'] * .6), round(box['y'] + box['height'] * .45)]
                page.mouse.move(*far); before = under(level)
                for _ in range(4): page.mouse.wheel(0, -100)
                page.wait_for_function('zoom>1.4')
                for a, b in zip(before, under(level)): self.assertAlmostEqual(a, b, delta=1)
                was = page.evaluate(centre); page.mouse.down(button='right'); page.mouse.move(far[0] - 60, far[1] - 30, steps=4); page.mouse.up(button='right')
                self.assertNotEqual(page.evaluate(centre), was); self.assertTrue(page.evaluate('$("planMenu").hidden'))     # a slide is not a click
                if button == '#fromOutside': page.click('#justRooms'); ready()
            does = lambda: page.evaluate("[...document.querySelectorAll('#planMenu [data-do]')].map(b=>b.dataset.do)")
            page.click('#decorFit'); page.mouse.click(*far, button='right'); self.assertIn('zoomHere', does()); page.keyboard.press('Escape'); page.click('#decorDone'); ready()

            page.click('#fit')
            spot = page.evaluate("""() => { const room = plan.rooms.find(r => freeSpot(roomCentre(r), r)), [x, y] = freeSpot(roomCentre(room), room), r = canvas.getBoundingClientRect(), eye = cutawayCamera(r.width / r.height);
                eye.updateMatrixWorld(); const v = new THREE.Vector3(x / 1000, 0, y / 1000).project(eye); return [r.left + (1 + v.x) * r.width / 2, r.top + (1 - v.y) * r.height / 2]; }""")
            page.mouse.click(*spot, button='right'); self.assertLessEqual({'standHere', 'zoomHere', 'fitView', 'showPlan'}, set(does()))
            page.click('#planMenu [data-do="standHere"]'); page.wait_for_function('walking&&scene&&!walkTimer&&!viewWait&&view', timeout=30000)
            self.assertFalse(page.evaluate('inYard()'))

            name = page.evaluate('outsideNames()[0]'); page.select_option('#jump', label=name)
            page.wait_for_function('inYard()&&scene?.userData.yard===true&&!viewWait', timeout=30000)
            door = page.evaluate("""() => { const [x, y, b, d] = upright(plan.doors.find(d => d.outside)).at, across = b - x > d - y, at = [(x + b) / 2, (y + d) / 2], step = k => across ? [at[0], at[1] + k] : [at[0] + k, at[1]];
                const free = [-900, 900].map(k => canStray(...step(k))); return [free, canStray(...at), canStand(...at)]; }""")
            self.assertEqual(door, [[True, True], True, False])                  # through the open door
            page.evaluate('setView(freeSpot(roomCentre(plan.rooms[0])));paintWalk()'); page.wait_for_function('scene?.userData.yard===false&&!viewWait', timeout=30000)
            self.assertEqual(errors, []); browser.close()

    def test_pool_types(self):
        """A pool of every type, with its steps where one wants them. What does not fit is said, and what is saved can be built and mirrored."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as playwright:
            browser = launch(playwright); html, made = Path(folder) / 'edit.html', Path(folder) / 'plan.yaml'; errors = []
            raw = copy.deepcopy(outside_shapes.TERRACE); raw['outside'] = dict(plot=[-6000, -6000, 22000, 24000], pools=[dict(at=[2000, 10000, 11000, 14500], id='pool')])
            made.write_text(yaml.safe_dump(raw), encoding='utf-8'); editor.write(model.load(made), html)
            page = browser.new_page(viewport=dict(width=1400, height=1000)); page.on('pageerror', lambda e: errors.append(str(e))); page.goto(html.as_uri())
            page.click('#openOutside'); page.locator('#ouBoard').scroll_into_view_if_needed(); before = page.evaluate('JSON.stringify(all.outside)')
            page.mouse.click(*page.evaluate('()=>{const p=new DOMPoint(6500,12000).matrixTransform($("ouBoard").getScreenCTM());return [p.x,p.y];}'))
            wrong, pool = page.locator('#ouWrong'), lambda: page.evaluate('all.outside.pools[0]')
            self.assertTrue(page.is_hidden('#ouStepsForm')); self.assertTrue(page.is_hidden('#ouCorner'))
            for type_ in page.evaluate('Object.keys(POOL_TYPES)'):
                page.select_option('#ouSetUp', type_); expect(wrong).to_have_text('')
                for form in pools.FORMS: page.select_option('#ouForm', form); expect(wrong).to_have_text('')
                page.select_option('#ouForm', 'rectangle')
            page.select_option('#ouForm', 'l_shape'); page.select_option('#ouCorner', 'up_left')
            page.select_option('#ouSetUp', 'family'); self.assertEqual((page.input_value('#ouSteps'), page.input_value('#ouShallow')), ('left', '1000'))
            page.select_option('#ouSteps', 'up'); page.select_option('#ouStepsForm', 'curved'); page.fill('#ouStepsAlong', '75'); page.press('#ouStepsAlong', 'Tab'); page.fill('#ouStepsWide', '1500'); page.press('#ouStepsWide', 'Tab')
            page.fill('#ouStepsAlong', '140'); expect(wrong).to_contain_text('from 0 to 100 percent'); page.fill('#ouStepsAlong', '75'); page.press('#ouStepsAlong', 'Tab')
            page.check('#ouStepsFlat'); expect(wrong).to_have_text(''); page.uncheck('#ouStepsFlat')
            page.check('#ouSpill-all'); self.assertTrue(page.is_hidden('#ouSpill-up')); self.assertEqual(page.evaluate("document.querySelectorAll('#ouBoard path').length>0"), True); page.uncheck('#ouSpill-all')
            page.select_option('#ouBench', 'right'); page.fill('#ouShallow', '100'); page.press('#ouShallow', 'Tab'); page.fill('#ouDepth', '300'); page.press('#ouDepth', 'Tab'); expect(wrong).to_contain_text('too shallow for a bench'); self.assertTrue(page.is_disabled('#ouSave'))
            page.click('#ouUndo'); page.click('#ouUndo'); expect(wrong).to_have_text('')
            page.click('#ouSave'); self.assertEqual(pool(), dict(at=[2000, 10000, 11000, 14500], id='pool', form='l_shape', corner='up_left', shallow=1000, steps=dict(side='up', form='curved', along=75, width=1500), bench='right'))
            made.write_text(page.evaluate('yaml()'), encoding='utf-8'); self.assertEqual(len(model.load(made).outside.data['pools'][0]['treads']), 6)      # five steps and the bench
            page.evaluate('mirrorFloor(0)'); page.wait_for_function("all.outside.pools[0].bench==='left'"); got = pool()
            self.assertEqual((got.get('corner'), got['steps'], got['deep']), ('up_right', dict(side='up', form='curved', along=25, width=1500), 'left'))
            page.click('#openOutside'); page.locator('#ouBoard').scroll_into_view_if_needed(); page.mouse.click(*page.evaluate('()=>{const p=new DOMPoint(3500,13800).matrixTransform($("ouBoard").getScreenCTM());return [p.x,p.y];}'))
            page.select_option('#ouSetUp', 'villa'); expect(wrong).to_have_text(''); self.assertTrue(page.is_checked('#ouSpill-down')); page.uncheck('#ouSpill-down'); page.fill('#ouShelfDeep', '200'); page.press('#ouShelfDeep', 'Tab'); page.click('#ouSave')
            got = pool(); self.assertEqual((got['shelf_width'], got['shelf_depth'], got['steps']['form'], len(got['overflow'])), (2400, 200, 'square', 1))
            made.write_text(page.evaluate('yaml()'), encoding='utf-8'); model.load(made); self.assertEqual(errors, []); self.assertIn('pools', before); browser.close()

    def test_over_water(self):
        """In the dialog Outside: put the house over water with a deck, steps into the sea, a pool that sticks out and a thatched roof. What it saves builds, and the 3D view shows it."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            browser = launch(runtime); errors = []; m, html = model.load(root / 'projects/_starter/plan.yaml'), Path(folder) / 'editor.html'; editor.write(m, html)
            page = browser.new_page(viewport=dict(width=1280, height=900)); page.on('pageerror', lambda e: errors.append(str(e))); page.goto(html.as_uri())
            page.click('#openOutside'); page.check('#ouOn'); expect(page.locator('#ouBelowRow')).to_be_hidden(); page.select_option('#ouFence', 'timber')
            page.select_option('#ouGround', 'water'); expect(page.locator('#ouWrong')).to_contain_text('Choose Fence: None'); page.select_option('#ouFence', ''); expect(page.locator('#ouWrong')).to_have_text('')
            page.fill('#ouBelow', '1200'); page.press('#ouBelow', 'Tab'); page.select_option('#ouCover', 'thatch'); self.assertEqual(page.input_value('#ouRoofColour'), '#a88c60')
            page.locator('#ouBoard').scroll_into_view_if_needed()
            def drag(a, b):
                a, b = (page.evaluate('([x,d])=>{const p=new DOMPoint(x,d).matrixTransform($("ouBoard").getScreenCTM());return [p.x,p.y];}', p) for p in (a, b)); page.mouse.move(*a); page.mouse.down(); page.mouse.move(*b, steps=5); page.mouse.up()
            deep = m.depth
            page.click('#ouDraw-area'); self.assertEqual(page.input_value('#ouNew'), 'decking'); drag([0, deep], [3000, deep + 4000])
            page.click('#ouDraw-steps'); drag([3000, deep + 2700], [6000, deep + 3700]); self.assertEqual(page.input_value('#ouUp'), 'left'); expect(page.locator('#ouWrong')).to_have_text('')
            page.click('#ouDraw-pool'); drag([4000, deep + 700], [8000, deep + 1900]); expect(page.locator('#ouSideRow')).to_be_visible(); expect(page.locator('#ouWrong')).to_have_text('')
            page.click('#ouSave'); o = page.evaluate('all.outside'); self.assertEqual((o['ground'], o['water_below'], o['roof']['cover'], o['areas'][0]['type']), ('water', 1200, 'thatch', 'decking'))
            made = Path(folder) / 'plan.yaml'; made.write_text(page.evaluate('yaml()'), encoding='utf-8'); got = model.load(made).outside
            self.assertEqual((got.data['sea']['below'], len(got.data['pools'])), (1200, 1)); self.assertEqual(page.evaluate('outsideParts().sea.below'), 1200)
            page.click('#preview'); page.click('#fromOutside'); page.wait_for_timeout(800); self.assertEqual(errors, [])
            page.close()

    def test_garden_levels(self):
        """In the dialog Outside: raise a piece of ground, lead steps up to it and put a low wall beside it. What it saves builds, and mirrors with the building."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            browser = launch(runtime); errors = []; m, html = model.load(root / 'projects/_starter/plan.yaml'), Path(folder) / 'editor.html'; editor.write(m, html)
            page = browser.new_page(viewport=dict(width=1280, height=900)); page.on('pageerror', lambda e: errors.append(str(e))); page.goto(html.as_uri())
            page.click('#openOutside'); page.check('#ouOn'); page.locator('#ouBoard').scroll_into_view_if_needed()
            def drag(a, b):
                a, b = (page.evaluate('([x,d])=>{const p=new DOMPoint(x,d).matrixTransform($("ouBoard").getScreenCTM());return [p.x,p.y];}', p) for p in (a, b)); page.mouse.move(*a); page.mouse.down(); page.mouse.move(*b, steps=5); page.mouse.up()
            deep = m.depth
            page.click('#ouDraw-steps'); drag([1000, deep + 3000], [2500, deep + 4000]); expect(page.locator('#ouWrong')).to_contain_text('as high as'); page.click('#ouUndo')
            page.click('#ouDraw-area'); drag([500, deep + 1000], [5500, deep + 3000]); page.fill('#ouLevel', '9999'); expect(page.locator('#ouWrong')).to_contain_text('from -2000 to 3000')
            page.fill('#ouLevel', '450'); page.press('#ouLevel', 'Tab'); page.fill('#ouName', 'Terrace'); page.press('#ouName', 'Tab')
            page.click('#ouDraw-steps'); drag([1000, deep + 3000], [2700, deep + 4000])
            self.assertEqual(page.input_value('#ouUp'), 'up'); expect(page.locator('#ouWrong')).to_have_text('')      # it finds the higher side by itself
            page.select_option('#ouUp', 'left'); self.assertTrue(page.is_disabled('#ouSave')); page.select_option('#ouUp', 'up')
            page.select_option('#ouTurned', 'curved'); expect(page.locator('#ouWrong')).to_have_text('')
            page.click('#ouDraw-low'); drag([5500, deep + 1000], [5800, deep + 3000]); page.fill('#ouHigh', '500'); page.press('#ouHigh', 'Tab')
            page.click('#ouSave'); o = page.evaluate('all.outside')
            self.assertEqual((o['areas'][0]['level'], o['steps'][0]['up'], o['low_walls'][0]['height']), (450, 'up', 500)); self.assertEqual(o['steps'][0]['form'], 'curved')
            made = Path(folder) / 'plan.yaml'; made.write_text(page.evaluate('yaml()'), encoding='utf-8'); got = model.load(made).outside
            self.assertEqual([len(got.data[k]) for k in ('levels', 'low_walls')], [1, 1]); self.assertEqual([q['height'] for q in got.data['steps'] if q.get('garden')], [150, 300])
            page.evaluate("()=>edit(()=>{all.outside.steps[0].up='right';})"); page.evaluate('mirrorFloor(0)'); page.wait_for_function("all.outside.steps[0].up==='left'")
            self.assertEqual(page.evaluate('all.outside.steps[0].at[2]'), m.width - o['steps'][0]['at'][0])
            page.close()

            web.write(model.load(root / 'examples/garden-house.yaml'), html)      # a tap on the raised terrace leads up the steps to that very spot
            page = browser.new_page(viewport=dict(width=1100, height=700), reduced_motion='reduce'); page.on('pageerror', lambda e: errors.append(str(e))); page.goto(html.as_uri()); page.wait_for_function('window.__view&&__view.proj')
            page.evaluate('()=>{__view.stand(6500,12000);__view.face(8600,8600,-.4);}')
            page.wait_for_function("()=>{const now=JSON.stringify(__view.proj(8600,8600,0));window.same=now===window.was?(window.same||0)+1:0;window.was=now;return window.same>5;}", polling=200, timeout=60000)      # the eye has come down to the lawn
            page.mouse.click(*page.evaluate("()=>{const p=__view.proj(8600,8600,0),b=__view.canvas().getBoundingClientRect();return [p[0]+b.left,p[1]+b.top];}"))
            page.wait_for_function("()=>{const [x,d]=document.getElementById('me').getAttribute('transform').match(/[\\d.-]+/g).map(Number);return Math.hypot(x-8600,d-8600)<60;}", timeout=120000)
            self.assertEqual(errors, []); browser.close()

    def test_outside(self):
        """The dialog Outside: the roof, the ground, a pool, a plant, a fence with a gate. What it saves builds, moves and mirrors with the building."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            browser = launch(runtime)
            errors = []
            def studio(source):
                m, html = model.load(root / source), Path(folder) / 'editor.html'
                editor.write(m, html)
                page = browser.new_page(viewport=dict(width=1280, height=900))
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.goto(html.as_uri())
                return m, page
            def built(page):
                made = Path(folder) / 'plan.yaml'; made.write_text(page.evaluate('yaml()'), encoding='utf-8')
                return model.load(made)
            m, page = studio('projects/_starter/plan.yaml')
            before = page.evaluate('yaml()')
            expect(page.locator('#outsideBadge')).to_have_text('Off')
            page.click('#openOutside'); page.click('#ouSave')
            self.assertEqual(page.evaluate('yaml()'), before)            # opened and saved: nothing changes
            page.click('#openOutside'); page.check('#ouOn')
            self.assertEqual(page.input_value('#ouPlanting'), 'realistic')           # for a new garden
            page.locator('#ouBoard').scroll_into_view_if_needed()
            spot = lambda x, d: page.evaluate('([x,d])=>{const p=new DOMPoint(x,d).matrixTransform($("ouBoard").getScreenCTM());return [p.x,p.y];}', [x, d])
            tap = lambda x, d: page.mouse.click(*spot(x, d))
            def drag(a, b):
                a, b = spot(*a), spot(*b); page.mouse.move(*a); page.mouse.down(); page.mouse.move(*b, steps=5); page.mouse.up()
            wide, deep = m.width, m.depth
            page.click('#ouDraw-pool'); drag((500, deep + 1500), (4500, deep + 4000))
            page.select_option('#ouForm', 'kidney'); page.fill('#ouDepth', '1800'); page.press('#ouDepth', 'Tab'); page.fill('#ouShallow', '900'); page.fill('#ouName', 'Plunge pool'); page.press('#ouName', 'Tab')
            page.click('#ouDraw-area'); page.select_option('#ouNew', 'decking'); drag((5500, deep + 500), (7500, deep + 3000))
            page.click('#ouDraw-plant'); page.select_option('#ouNew', 'palm'); tap(-3000, 1000)
            page.fill('#ouHigh', '99999'); expect(page.locator('#ouWrong')).to_contain_text('The height is from')
            self.assertTrue(page.is_disabled('#ouSave'))
            page.fill('#ouHigh', '5000'); page.press('#ouHigh', 'Tab')
            page.select_option('#ouFence', 'timber'); page.click('#ouDraw-gate'); tap(-6000, 3000)
            page.click('#ouDraw-plant'); page.select_option('#ouNew', 'climber'); tap(-300, 3000)      # against the wall
            self.assertEqual((page.is_visible('#ouBloom'), page.input_value('#ouBloom')), (True, outside.BLOOM))
            page.locator('#ouBloom').evaluate("el=>{el.value='#e6762f';el.dispatchEvent(new Event('change',{bubbles:true}))}")
            expect(page.locator('#ouWrong')).to_have_text(''); page.select_option('#ouType', 'palm'); self.assertFalse(page.is_visible('#ouBloom'))
            for _ in range(3): page.click('#ouUndo')
            page.click('#ouDraw-plant'); page.select_option('#ouNew', 'palm'); tap(2000, 2000)                 # in the building
            expect(page.locator('#ouWrong')).to_contain_text('stands in the building')
            page.click('#ouUndo'); expect(page.locator('#ouWrong')).to_have_text('')
            page.click('#ouDraw-light'); page.select_option('#ouNew', 'spot'); expect(page.locator('#ouPrompt')).to_contain_text('beside the plant'); tap(-2500, 1500)
            page.fill('#ouHigh', '5000'); self.assertTrue(page.is_disabled('#ouSave')); page.fill('#ouHigh', '300'); page.press('#ouHigh', 'Tab')
            page.click('#ouDraw-light'); tap(2000, 2000); expect(page.locator('#ouWrong')).to_contain_text('A light stands in the building'); page.click('#ouUndo')
            page.select_option('#ouRoof', 'gable'); page.fill('#ouPitch', '30'); page.press('#ouPitch', 'Tab')
            page.check('#ouWallsOn'); page.select_option('#ouWallsKind', label='Coral stone')
            drag((2500, deep + 2700), (2500, deep + 3200))               # the pool as a whole
            page.click('#ouSave')
            o = page.evaluate('all.outside')
            self.assertEqual(({k: o['roof'][k] for k in ('type', 'pitch')}, o['walls']['kind'], o['fence']['type'], len(o['fence']['gates'])), (dict(type='gable', pitch=30), 'coral_stone', 'timber', 1))
            self.assertIn('coral_stone', page.evaluate('(d=>Object.keys(photosOf(d.floors,d.outside)))(tourData())'))      # a tour made here brings its picture
            pool = o['pools'][0]
            self.assertEqual({k: pool[k] for k in ('name', 'form', 'depth', 'shallow')}, dict(name='Plunge pool', form='kidney', depth=1800, shallow=900))
            self.assertTrue(abs(pool['at'][1] - deep - 2000) <= 200 and abs(pool['at'][0] - 500) <= 200, pool)
            self.assertEqual([o['areas'][0]['type'], o['plants'][0]['type'], o['plants'][0]['height']], ['decking', 'palm', 5000])
            self.assertEqual([(q['type'], q['height']) for q in o['lights']], [('spot', 300)])
            expect(page.locator('#outsideBadge')).to_have_text('Gable roof · Pool')
            got = built(page)
            self.assertEqual([p['name'] for p in got.outside.places], ['Garden', 'Plunge pool'])

            page.evaluate("()=>{edit(()=>{plan.outline=plan.outline.map(([x,y])=>[x===0?-500:x,y]);});settleOutline('edge-0');}")      # the building grows to the left: the garden stays where it is around it
            self.assertEqual(page.evaluate('all.outside.pools[0].at[0]'), pool['at'][0] + 500)
            page.click('#undo'); page.evaluate('mirrorFloor(0)'); page.wait_for_function('all.outside.plants[0].at[0]>0')
            self.assertEqual(page.evaluate('all.outside.plants[0].at[0]'), wide - o['plants'][0]['at'][0])
            self.assertEqual(page.evaluate('all.outside.pools[0].deep'), 'left')
            built(page)
            page.click('#openOutside'); page.uncheck('#ouOn'); page.click('#ouSave')
            self.assertFalse(page.evaluate("'outside' in all"))
            page.close()

            m, page = studio('examples/garden-house.yaml')              # what is there opens as it is, and its places are stops of the tour
            before = page.evaluate('yaml()')
            page.click('#openOutside'); page.click('#ouSave')
            self.assertEqual([page.evaluate('yaml()') == before, page.is_disabled('#undo')], [True, True])
            self.assertEqual(page.evaluate('tourStops()'), m.tour)
            page.evaluate("()=>{edit(()=>{all.tour=['Kitchen','Pool'];});}")
            page.click('#openOutside'); page.locator('#ouBoard').scroll_into_view_if_needed(); tap(11500, 14500); page.keyboard.press('Delete'); page.click('#ouSave')
            self.assertEqual(page.evaluate('all.tour'), ['Kitchen'])
            self.assertNotIn('pools', page.evaluate('all.outside'))
            built(page)
            self.assertEqual(errors, [])
            browser.close()

    def test_outside_in_the_editor(self):
        """The 3D view, Export 3D and a downloaded tour show the roof and the garden, without Studio. A dormer, a roof window and a pool on a floor are placed in the dialog."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            source, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            source.write_text(json.dumps(outside_shapes.TERRACE), encoding='utf-8')
            m = model.load(source); editor.write(m, html)
            browser, errors = launch(runtime, drawn=True), []
            page = browser.new_page(viewport=dict(width=1280, height=1100), color_scheme='dark'); page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(html.as_uri())
            self.assertEqual(outside_shapes.apart(json.loads(json.dumps(m.outside.data)), page.evaluate('outsideForTour()')), [])
            expect(page.locator('#modelUI')).to_be_hidden()
            page.click('#preview'); expect(page.locator('#justRooms')).to_have_attribute('aria-pressed', 'true')
            dark = lambda name: page.evaluate("i=>getComputedStyle($(i)).color.match(/\\d+/g).slice(0,3).every(v=>v<90)", name)
            self.assertEqual([dark('justRooms'), dark('fromOutside')], [True, True])       # their ground is light in dark mode too
            seen = lambda: set(page.evaluate("(()=>{const out=[];gardenGroup(outsideParts(),!fromOutside).children.forEach(o=>o.visible&&out.push(o.userData.part));return out;})()"))
            self.assertTrue({'Ground', 'Pools', 'Land'} <= seen() and 'Roof' not in seen(), seen())
            page.click('#fromOutside'); expect(page.locator('#fromOutside')).to_have_attribute('aria-pressed', 'true')
            page.wait_for_function("gardenGroup(outsideParts(),false).children.some(o=>o.userData.part==='Roof')")
            self.assertTrue({'Roof', 'Pools', 'Fence', 'Pool on floor 2'} <= seen(), seen())
            red = """()=>new Promise(done=>requestAnimationFrame(()=>{paint();const c=document.createElement('canvas');c.width=200;c.height=150;const g=c.getContext('2d');g.drawImage($('model'),0,0,200,150);
                const d=g.getImageData(0,0,200,150).data;let n=0;for(let i=0;i<d.length;i+=4)if(d[i]>d[i+1]+45&&d[i]>d[i+2]+45)n++;done(n/30000);}))"""
            def tiles(shown):                                             # the 3D view starts in its own time, so the picture may still be empty
                for _ in range(40):
                    if (page.evaluate(red) > .02) == shown: return True
                    page.wait_for_timeout(250)
                return False
            self.assertTrue(tiles(True)); page.click('#justRooms'); self.assertTrue(tiles(False))
            with page.expect_download(timeout=60000) as got: page.evaluate("$('exportModel').click()")
            got.value.save_as(Path(folder) / 'x.glb')
            names = [n.get('name') for n in glb.read((Path(folder) / 'x.glb').read_bytes())[0]['nodes']]
            for name in ('Roof', 'Outer walls', 'Ground', 'Pools', 'Fence', 'Pool on floor 2'): self.assertIn(name, names)
            tour = Path(folder) / 'tour.html'; tour.write_text(page.evaluate('offlineTour()'), encoding='utf-8')
            other = browser.new_page(viewport=dict(width=900, height=600)); other.on('pageerror', lambda e: errors.append(str(e))); other.goto(tour.as_uri())
            other.wait_for_function("window.__kit && !document.getElementById('say').textContent.includes('Loading')", timeout=30000); other.evaluate('window.tourReady')
            other.click('#mOut', timeout=30000); expect(other.locator('#mOut')).to_have_attribute('aria-pressed', 'true')
            self.assertEqual(other.evaluate('__kit.tour()')['bad'], [])
            pool = next(p for p in m.outside.data['pools'] if p.get('level') is None); ring = Polygon(pool['water'][0][0]); spot = ring.representative_point()
            under = other.evaluate('([x,d])=>__view.below(x,d)', [spot.x, spot.y])         # nothing lies between the water and the floor of the pool
            h, x, d = pool['plane']; floor = -m.outside.data['drop'] / 1000 + (h + x * spot.x + d * spot.y) / 1000
            wet = [y for name, y in under if name == 'Pools']
            self.assertAlmostEqual(wet[-1], floor, places=2); self.assertLess(wet[-1], wet[0] - .3)
            self.assertEqual([name for name, y in under if wet[-1] < y < wet[0] and name != 'Pools'], []); other.close()
            self.assertEqual(set(page.evaluate('Object.keys(groundsOf(outsideForTour()))')), web.grounds(m.outside.data) & set(web.ground()))

            before = page.evaluate('yaml()')
            page.click('#openOutside'); page.click('#ouSave'); self.assertEqual(page.evaluate('yaml()'), before)
            looks = "[...new Set(gardenGroup(outsideParts(),false).children.filter(c=>c.userData.part==='Plants').map(c=>!!c.material.alphaTest&&!!c.material.map))]"
            page.evaluate("()=>{const [a,b]=outsideData(false).bounds;all.outside.plants=[{type:'tree',at:[a+300,b+300]}];}"); planted = page.evaluate('yaml()')
            self.assertEqual(page.evaluate(looks), [False])                                # leaves cut out of a photo, only when they are asked for
            page.click('#openOutside'); expect(page.locator('#ouBeyondRow')).to_be_hidden(); page.select_option('#ouPlanting', 'realistic'); page.select_option('#ouBeyond', 'pine'); page.select_option('#ouPlanting', 'simple'); page.select_option('#ouPlanting', 'realistic'); expect(page.locator('#ouBeyond')).to_have_value(''); page.click('#ouSave'); self.assertIn('"planting":"realistic"', page.evaluate('yaml()'))
            self.assertIn(True, page.evaluate(looks)); self.assertLessEqual({'plants', 'bark'}, set(page.evaluate('Object.keys(groundsOf(outsideForTour()))')))
            with page.expect_download(timeout=60000) as got: page.evaluate("$('exportModel').click()")
            got.value.save_as(Path(folder) / 'grown.glb'); d, _ = glb.read((Path(folder) / 'grown.glb').read_bytes()); leaves = next(m for m in d['materials'] if m['name'] == 'leaves')
            self.assertEqual((leaves['alphaMode'], d['images'][d['textures'][leaves['pbrMetallicRoughness']['baseColorTexture']['index']]['source']]['mimeType']), ('MASK', 'image/png'))
            self.assertTrue(all('baseColorTexture' in m['pbrMetallicRoughness'] for m in d['materials'] if m['name'] in ('grass', 'roof', 'pool')))
            self.assertTrue(any('COLOR_0' in p['attributes'] for m in d['meshes'] for p in m['primitives']))
            page.click('#openOutside'); page.select_option('#ouPlanting', 'simple'); page.click('#ouSave'); self.assertEqual(page.evaluate('yaml()'), planted)
            page.evaluate('()=>{delete all.outside.plants;}'); self.assertEqual(page.evaluate('yaml()'), before)
            page.click('#openOutside'); page.locator('#ouBoard').scroll_into_view_if_needed()
            tap = lambda x, d: page.mouse.click(*page.evaluate('([x,d])=>{const p=new DOMPoint(x,d).matrixTransform($("ouBoard").getScreenCTM());return [p.x,p.y];}', [x, d]))
            # a plant gets a name as it is placed, the next one is the same, and another kind has other names to choose from
            a, b, *_ = page.evaluate('outsideData(false).bounds'); offered = lambda: page.locator('#ouSpecies option').evaluate_all('l=>l.map(o=>o.value)')
            page.click('#ouDraw-plant'); page.select_option('#ouNew', 'palm'); self.assertIn('Areca palm (Dypsis lutescens)', offered()); page.fill('#ouNewName', 'Areca palm (Dypsis lutescens)'); tap(a + 1000, b + 1000)
            page.click('#ouDraw-plant'); self.assertEqual((page.input_value('#ouNew'), page.input_value('#ouNewName')), ('palm', 'Areca palm (Dypsis lutescens)')); tap(a + 3000, b + 1000)
            tap(a + 3000, b + 1000); self.assertEqual(page.input_value('#ouName'), 'Areca palm (Dypsis lutescens)'); page.fill('#ouName', 'Royal palm (Roystonea regia)'); page.press('#ouName', 'Tab')
            page.click('#ouSave'); self.assertEqual(page.evaluate('all.outside.plants.map(p=>[p.type,p.name])'), [['palm', 'Areca palm (Dypsis lutescens)'], ['palm', 'Royal palm (Roystonea regia)']])
            page.click('#openOutside'); tap(a + 3000, b + 1000); page.select_option('#ouType', 'pine'); self.assertEqual(page.input_value('#ouName'), ''); self.assertIn('Stone pine (Pinus pinea)', offered())
            page.click('#ouSave'); self.assertEqual(page.evaluate('all.outside.plants[1].name'), None)
            # what grows in a hedge and a flowerbed. Another kind of ground, or of fence, has none
            page.evaluate('()=>{window.was=JSON.stringify(all.outside);}')
            page.click('#openOutside'); page.select_option('#ouFence', 'hedge'); self.assertEqual(page.input_value('#ouHedgeSpacing'), '400'); page.fill('#ouHedgePlant', 'Box (Buxus sempervirens)'); page.press('#ouHedgePlant', 'Tab'); page.fill('#ouHedgeSpacing', '250'); page.press('#ouHedgeSpacing', 'Tab')
            page.click('#ouSave'); self.assertEqual(page.evaluate('all.outside.fence'), dict(type='hedge', plant='Box (Buxus sempervirens)', spacing=250))
            page.evaluate("()=>{const [a,b]=outsideData(false).bounds;all.outside.areas=[{type:'flowerbed',at:[a+500,b+2500,a+2500,b+4500]}];}")
            page.click('#openOutside'); tap(a + 1500, b + 3500); self.assertEqual(page.input_value('#ouSpacing'), '300'); page.fill('#ouBedPlant', 'Rose (Rosa hybrida)'); page.press('#ouBedPlant', 'Tab'); page.fill('#ouSpacing', '450'); page.press('#ouSpacing', 'Tab')
            page.click('#ouSave'); self.assertEqual(page.evaluate('[all.outside.areas[0].plant,all.outside.areas[0].spacing]'), ['Rose (Rosa hybrida)', 450])
            page.click('#openOutside'); tap(a + 1500, b + 3500); page.select_option('#ouType', 'gravel'); self.assertTrue(page.is_hidden('#ouSpacingRow')); page.select_option('#ouFence', 'timber'); self.assertTrue(page.is_hidden('#ouHedgeSpacingRow'))
            page.click('#ouSave'); self.assertEqual(page.evaluate('[Object.keys(all.outside.areas[0]).includes("plant"),all.outside.areas[0].spacing,all.outside.fence]'), [False, None, dict(type='timber')])
            page.evaluate('()=>{all.outside=JSON.parse(was);}')
            page.evaluate('()=>{delete all.outside.plants;}'); self.assertEqual(page.evaluate('yaml()'), before)
            page.click('#openOutside'); page.locator('#ouBoard').scroll_into_view_if_needed()
            tap(7800, 1900); self.assertEqual((page.input_value('#ouFloor'), page.input_value('#ouDepth')), ('2', '700'))
            page.fill('#ouDepth', '2500'); expect(page.locator('#ouWrong')).to_contain_text('2000'); self.assertTrue(page.is_disabled('#ouSave'))
            page.fill('#ouDepth', '800'); page.press('#ouDepth', 'Tab')
            page.click('#ouDraw-dormer'); tap(600, 3300); page.fill('#ouWide', '900'); page.press('#ouWide', 'Tab')
            page.click('#ouDraw-window'); tap(6500, 6300); page.fill('#ouLong', '900'); page.press('#ouLong', 'Tab')
            expect(page.locator('#ouWrong')).to_have_text(''); page.click('#ouSave')
            made = Path(folder) / 'made.yaml'; made.write_text(page.evaluate('yaml()'), encoding='utf-8'); got = model.load(made).outside.data
            self.assertEqual((len(got['roof']['dormers']), len(got['roof']['windows']), got['pools'][1]['depth'][0]), (1, 1, 800))
            page.evaluate('mirrorFloor(0)')
            made.write_text(page.evaluate('yaml()'), encoding='utf-8'); turned = model.load(made).outside.data
            self.assertAlmostEqual(turned['roof']['dormers'][0]['at'][0], 10000 - got['roof']['dormers'][0]['at'][0], delta=1)
            page.select_option('#floor', index=1); page.evaluate("$('removeLevel').click()"); page.click('#askYes')       # the pool on the terrace goes with its floor
            self.assertEqual([p.get('floor') for p in page.evaluate('all.outside.pools')], [None])
            self.assertEqual(errors, [])
            browser.close()

    def test_furniture_goes_into_the_garden(self):
        """A piece from the list can stand on the plot, clear of the house, the pool and other furniture. A tree needs room for its trunk only. Fit shows the plot when the house is in view already, and then the house again."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            source, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            plan = copy.deepcopy(outside_shapes.TERRACE); plan['outside']['plot'] = [-8000, -6000, 18000, 24000]; source.write_text(json.dumps(plan), encoding='utf-8')
            editor.write(model.load(source), html)
            browser, errors = launch(runtime, drawn=True), []
            page = browser.new_page(viewport=dict(width=1280, height=900)); page.on('pageerror', lambda e: errors.append(str(e))); page.goto(html.as_uri())
            expect(page.locator('#gardenInk polygon')).to_have_count(2)                  # the plot and the pool on the ground
            seen = lambda x, d: page.evaluate("([x,d])=>{const p=new DOMPoint(x,d).matrixTransform(drawing.getScreenCTM()),r=drawing.getBoundingClientRect();return p.x>r.left&&p.x<r.right&&p.y>r.top&&p.y<r.bottom;}", [x, d])
            self.assertFalse(seen(0, 23900)); page.click('#fit')
            self.assertTrue(all(seen(x, d) for x in (-7900, 17900) for d in (-5900, 23900)))
            page.click('#fit'); self.assertFalse(seen(0, 23900)); page.click('#fit')
            # the tree has its trunk off the middle, as a leaning palm
            page.evaluate("""()=>{const k=Object.keys(library).find(n=>DATA.catalog[n].type==='chair'&&!DATA.catalog[n].hangs);window.seat=k;
              library.leaning={...library[k],size:[8000,9000,8000]};DATA.catalog.leaning={...DATA.catalog[k],name:'Leaning',type:'plant',size:[8000,9000,8000],posts:[[-3000,0,200]]};furnitureTypes.leaning='plant';}""")
            clear = lambda name, x, d, turn=0: page.evaluate("([n,x,d,t])=>{piece={name:n,turn:t,yard:gardenPlaces(),blocks:walkObstacles(true)};const got=piecePosition(x,d).clear;piece=null;return got;}", [name, x, d, turn])
            seat = page.evaluate('seat')
            self.assertEqual([clear(seat, *at) for at in ((-4000, 15000), (5000, 11000), (1000, 9500), (5000, 7000), (-7900, 15000), (30000, 15000), (5000, 4000))], [True, False, True, False, False, False, True])
            self.assertEqual([clear('leaning', 5000, 16000), clear('leaning', 7000, 11000), clear('leaning', 12000, 11000)], [True, False, True])      # its leaves may hang over the pool
            self.assertEqual([clear('leaning', -5500, 15000), clear('leaning', -5500, 15000, 2)], [False, True])                                # the trunk turns with it
            page.evaluate('()=>{delete furnitureTypes.leaning;showFurniture(true);}'); page.click(f'#catalogList [data-model="{seat}"]'); page.click('#fit')
            if not seen(-7900, 23900): page.click('#fit')
            tap = lambda x, d: page.mouse.click(*page.evaluate("([x,d])=>{const p=new DOMPoint(x,d).matrixTransform(drawing.getScreenCTM());return [p.x,p.y];}", [x, d]))
            tap(5000, 11000); expect(page.locator('#hint')).to_contain_text('in the garden'); self.assertEqual(page.evaluate('(plan.items||[]).length'), 0)
            tap(-4000, 15000); self.assertEqual(page.evaluate('plan.items[0].at'), [-4000, 15000])
            self.assertFalse(clear(seat, -4000, 15000))                                  # taken now
            source.write_text(page.evaluate('yaml()'), encoding='utf-8'); got = model.load(source).floors[0].items[-1]; self.assertEqual((got.x, got.d), (-4000, 15000))
            page.click('#preview'); page.wait_for_function('scene&&!walkTimer&&!viewWait')      # in the 3D view a piece lands under the pointer, on ground 300 mm lower
            got = page.evaluate("""()=>{const r=canvas.getBoundingClientRect(),out=[];piece={name:seat,turn:0,yard:gardenPlaces(),blocks:walkObstacles(true)};
              for(let i=1;i<20;i++) for(let j=1;j<20;j++){const e={clientX:r.left+r.width*i/20,clientY:r.top+r.height*j/20},t=pieceTarget(e);if(!t?.low||!t.clear)continue;
                const p=t.project(t.at,-t.low),q=t.project([t.at[0]+50,t.at[1]+50],-t.low);out.push([t.low,Math.hypot(p.x-e.clientX,p.y-e.clientY),Math.hypot(p.x-q.x,p.y-q.y),...t.at,i,j]);}
              piece=null;return out;}""")
            self.assertGreater(len(got), 5); self.assertEqual({low for low, *_ in got}, {300}); self.assertTrue(all(off <= step + 1 for _, off, step, *_ in got), [q for q in got if q[1] > q[2] + 1])
            page.click('#plan')
            page.select_option('#floor', '1')
            expect(page.locator('#gardenInk')).to_have_count(0); self.assertFalse(clear(seat, -4000, 18000))
            self.assertEqual(errors, []); browser.close()

    def test_outside_as_the_build_has_it(self):
        """The dialog says which side of a one-slope roof is high, and stops what the build would refuse."""
        root = Path(__file__).resolve().parents[1]; plan = root / 'projects/_starter/plan.yaml'; raw = model.read_yaml(plan.read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            browser, errors, m = launch(runtime), [], model.load(plan); w, h = m.width, m.depth
            editor.write(m, Path(folder) / 'editor.html'); page = browser.new_page(viewport=dict(width=1280, height=900)); page.on('pageerror', lambda e: errors.append(str(e))); page.goto((Path(folder) / 'editor.html').as_uri())
            slope = lambda o: [round(v, 3) for v in model.parse(dict(raw, outside=o), plan).outside.data['roof']['faces'][0]['plane'][1:]]
            page.click('#openOutside'); page.check('#ouOn'); page.select_option('#ouRoof', 'shed')
            shown = page.input_value('#ouRise'); page.click('#ouSave'); saved = page.evaluate('all.outside')
            self.assertEqual(slope(saved), slope(dict(roof=dict(type='shed', rise=shown))))
            page.click('#openOutside'); page.select_option('#ouRise', 'right'); page.click('#ouSave')      # each side can be chosen at once
            self.assertEqual(page.evaluate('all.outside.roof.rise'), 'right')
            for o in (dict(roof='shed'), dict(roof=dict(type='shed'))):                                    # mirrored, a side that was not written stays as it was built
                page.evaluate('o=>edit(()=>{all.outside=o;})', o); self.assertEqual(slope(page.evaluate("mirroredOutside(all.outside,{side:s=>({left:'right',right:'left'}[s]||s)})")), slope(o))
            at = lambda *a, **more: dict(at=list(a), **more)
            for o, said in ((dict(pools=[at(w + 100, 500, w + 3000, 3000)]), 'under the building'), (dict(pools=[at(w + 400, 500, w + 3000, 3000)]), ''), (dict(pools=[at(w + 100, 500, w + 3000, 3000, edge=0)]), ''),
                            (dict(pools=[at(-3000, 500, w + 3000, 1500, edge=0)]), 'under the building'), (dict(pools=[at(w, 500, w + 3000, 3000, edge=0)]), ''),
                            (dict(pools=[at(w + 1500, 500, w + 6000, 3000)]), 'edge of the plot'), (dict(pools=[at(w + 1500, 500, w + 5600, 3000)]), ''), (dict(pools=[at(-3000, 500, w + 3000, 1500)]), 'under the building'),
                            (dict(pools=[at(w + 1000, 500, w + 3000, 3000), at(w + 2000, 1000, w + 5000, 2000)]), 'overlaps Pool'), (dict(pools=[at(w + 400, 500, w + 2000, 3000), at(w + 2300, 500, w + 4000, 3000)]), 'overlaps Pool'),
                            (dict(pools=[at(w + 400, 500, w + 2000, 3000), at(w + 2700, 500, w + 4000, 3000)]), ''), (dict(pools=[at(w + 1000, 500, w + 5000, 3000, form='oval')], plants=[dict(type='palm', at=[w + 900, 1750])]), 'stone around it'),
                            (dict(pools=[at(w + 1000, 500, w + 5000, 3000, form='oval')], plants=[dict(type='palm', at=[w + 600, 1750])]), '')):
                got = page.evaluate('o=>outsideProblem(o)', o)
                with self.subTest(o=o, got=got):
                    self.assertIn(said, got); self.assertEqual(bool(said), bool(got))
                    if said:
                        with self.assertRaises(model.PlanError): model.parse(dict(raw, outside=o), plan)
                    else: model.parse(dict(raw, outside=o), plan)
            self.assertEqual(errors, []); browser.close()

    def test_outside_in_the_tour(self):
        """The view from outside, and a walk through the door into the garden and back in. The ground lies lower than the floor, and the roof is on while one stands out there."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            raw = dict(name='Hut', ceiling=2600, outline=[[0, 0], [8000, 0], [8000, 5000], [0, 5000]], walls=[[0, 0, 8000, 200], [0, 4800, 8000, 5000], [0, 0, 200, 5000], [7800, 0, 8000, 5000]],
                       doors=[dict(at=[3500, 4800, 4500, 5000], swing='up', hinge='left', outside=True)], rooms=[dict(name='Room', rects=[[200, 200, 7800, 4800]])], start=dict(at=[4000, 3300], look=[4000, 9000]),
                       outside=dict(drop=300, roof=dict(type='hip'), pools=[dict(at=[500, 9500, 7500, 11500])], plot=[-3000, -3000, 11000, 14000]))
            m = model.parse(raw, Path(folder) / 'plan.yaml'); page_file = Path(folder) / 'tour.html'; web.write(m, page_file)
            self.assertEqual((m.warnings, m.tour), ([], ['Room', 'Garden', 'Pool']))
            browser, errors = launch(runtime, drawn=True), []
            page = browser.new_page(viewport=dict(width=1000, height=700)); page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(page_file.as_uri()); page.wait_for_function("window.__kit && !document.getElementById('say').textContent.includes('Loading')", timeout=30000); page.evaluate('window.tourReady')
            page.click('#mOut')
            expect(page.locator('#mOut')).to_have_attribute('aria-pressed', 'true')
            expect(page.locator('#bMeas')).to_be_hidden()
            page.wait_for_timeout(900)
            seen = [e.inner_text() for e in page.locator('#labels > *:visible').all()] if page.locator('#labels').count() else None
            if seen is not None: self.assertEqual(sorted(seen), ['Garden', 'Pool'])
            page.click('#mWalk', timeout=30000); page.wait_for_function('__kit.eye()<2', timeout=30000)      # the first picture of the walk can take a while
            self.assertEqual((page.evaluate('__kit.inRoom()'), round(page.evaluate('__kit.eye()'), 2)), ('Room', 1.6))
            page.keyboard.press('e')                             # the door starts closed
            page.wait_for_timeout(1200); page.keyboard.down('w')
            try: page.wait_for_function('__kit.at()[1]>8000', timeout=30000)
            finally: page.keyboard.up('w')
            page.wait_for_timeout(900)
            self.assertEqual(page.evaluate('__kit.inRoom()') in ('Garden', 'Pool'), True)
            self.assertAlmostEqual(page.evaluate('__kit.eye()'), 1.3, delta=.02)
            page.keyboard.down('w'); page.wait_for_timeout(2500); page.keyboard.up('w')       # the pool is in the way
            self.assertLess(page.evaluate('__kit.at()')[1], 9500)
            page.keyboard.down('s')
            try: page.wait_for_function('__kit.at()[1]<4200', timeout=30000)
            finally: page.keyboard.up('s')
            page.wait_for_timeout(900)
            self.assertAlmostEqual(page.evaluate('__kit.eye()'), 1.6, delta=.02)
            self.assertEqual(page.evaluate('__kit.tour()')['bad'], [])
            page.close()
            web.write(model.parse({k: v for k, v in raw.items() if k != 'outside'}, Path(folder) / 'plan.yaml'), page_file)       # without the setting the button is not there
            page = browser.new_page(); page.goto(page_file.as_uri()); expect(page.locator('#mWalk')).to_be_visible(); expect(page.locator('#mOut')).to_be_hidden()
            self.assertEqual(errors, [])
            browser.close()

    def test_curved_walls(self):
        """A wall is curved, dragged, typed, turned over and made straight. Rooms and finishes follow as the build draws them."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html, plan = Path(folder) / 'editor.html', root / 'examples/curved-wall.yaml'
            built = model.load(plan); editor.write(built, html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(html.as_uri())
            spot = lambda x, d: page.evaluate('([x,d])=>{const p=new DOMPoint(x,d).matrixTransform(drawing.getScreenCTM());return [p.x,p.y];}', [x, d])
            wall = lambda: page.evaluate('plan.walls[4]')
            hint = lambda words: told(page, words, whole=False)
            def type_in(field, text):
                page.fill(field, text); page.press(field, 'Tab')
            before = page.evaluate('yaml()')
            self.assertIn('"bow":-900', before)
            got, want = page.evaluate('curveData(plan)')[0], built.curved[0][0].data()
            for key in ('r', 't', 'half'): self.assertAlmostEqual(got[key], want[key], delta=.1)
            for key in ('c', 'out'):
                for a, b in zip(got[key], want[key]): self.assertAlmostEqual(a, b, delta=.1)
            for area, room in zip(page.evaluate('plan.rooms.map(r=>areaOf(r))'), built.rooms): self.assertAlmostEqual(area, room.area, delta=.06)
            for q, f in zip(page.evaluate('wallFinishRuns().map(q=>({area:q.area,note:q.note}))'), built.wall_finishes):
                self.assertEqual(q['note'], ''); self.assertAlmostEqual(q['area'], f.area, delta=.15)
            self.assertEqual(page.evaluate('tourData().floors[0].curves.length'), 1)

            page.select_option('#objects', 'walls-4')
            x, d = page.evaluate('curveMiddle(plan.walls[4])')
            page.mouse.move(*spot(x, d)); page.mouse.down(); page.mouse.move(*spot(x - 300, d + 80), steps=4); page.mouse.up()
            self.assertAlmostEqual(wall()['bow'], -600, delta=60)
            type_in('#s-radius', '3000'); self.assertAlmostEqual(wall()['bow'], -730.9, delta=.1)
            type_in('#s-radius', '100'); hint('Use a radius from 1963'); self.assertAlmostEqual(wall()['bow'], -730.9, delta=.1)
            type_in('#s-bow', '5000'); hint('Use a curve from 10 to 1962')
            type_in('#s-bow', '500'); self.assertEqual(wall()['bow'], -500)
            page.click('#s-turn'); self.assertEqual(wall()['bow'], 500)
            page.click('#s-straight'); self.assertEqual(wall(), [4440, 75, 4560, 4000])
            page.click('#s-curve'); self.assertGreaterEqual(abs(wall()['bow']), 10)
            for i, words in ((0, 'Doors and windows go in straight walls'), (2, 'outer walls are straight')):
                page.select_option('#objects', f'walls-{i}'); page.click('#s-curve'); hint(words)
            for _ in range(6): page.click("#undo")
            self.assertEqual(page.evaluate('yaml()'), before)
            page.evaluate('mode(true)')                          # the 3D view draws it
            page.wait_for_function('scene')
            self.assertEqual(errors, [])
            browser.close()

    def test_a_floor_with_stairs_and_levels(self):
        """Tiles upstairs lie by their height and leave the stairs open, in Studio as in the build."""
        errors, walls = [], [[0, 0, 8000, 200], [0, 5800, 8000, 6000], [0, 0, 200, 6000], [7800, 0, 8000, 6000]]
        floor = lambda n, **more: dict(outline=[[0, 0], [8000, 0], [8000, 6000], [0, 6000]], walls=walls, rooms=[dict(name=n, rects=[[200, 200, 7800, 5800]], floor='tile')], **more)
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            plan, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'; browser = launch(runtime)
            for levels in [], [dict(at=[200, 3800, 2200, 5800], level=150)]:
                plan.write_text(yaml.safe_dump(dict(name='Two', ceiling=2600, floors=[floor('Hall', stairs=[dict(at=[2000, 2000, 6000, 3000], up='right')]), floor('Landing', **(dict(levels=levels) if levels else {}))])), encoding='utf-8')
                m = model.load(plan); editor.write(m, html); page = browser.new_page(); page.on('pageerror', lambda error: errors.append(str(error)))
                page.set_content(html.read_text(encoding='utf-8')); mine = page.evaluate('tourData().floors.map(f=>f.rooms[0].laid||null)'); page.close()
                ring = lambda q: abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, q[1:] + q[:1]))) / 2; size = lambda laid: {q['h']: sum(ring(p[0]) - sum(map(ring, p[1:])) for p in q['polys']) for q in laid}
                self.assertIsNone(mine[0]); his = size(web.data(m.floors[1], m.floors)['rooms'][0]['laid']); got = size(mine[1]); self.assertEqual(sorted(got), sorted(his)); self.assertEqual(len(his), 1 + len(levels))
                for h in his: self.assertAlmostEqual(got[h], his[h], delta=50)
            browser.close()
        self.assertEqual(errors, [])

    def test_floor_levels(self):
        """A sunken part and its steps are drawn, changed and taken back, a room gets a level of its own, and one stands on each in Walk and in the tour."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            plan, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            plan.write_text(yaml.safe_dump(dict(name='Split', ceiling=2800, outline=[[0, 0], [9000, 0], [9000, 6000], [0, 6000]],
                walls=[[0, 0, 9000, 200], [0, 5800, 9000, 6000], [0, 0, 200, 6000], [8800, 0, 9000, 6000], [6000, 0, 6100, 6000]], doors=[dict(at=[6000, 1000, 6100, 1900], swing='right', hinge='top')],
                rooms=[dict(name='Living', rects=[[200, 200, 6000, 5800]]), dict(name='Bath', rects=[[6100, 200, 8800, 5800]])], start=dict(at=[5300, 4600], look=[1500, 1500]))), encoding='utf-8')
            editor.write(model.load(plan), html)
            page = launch(runtime, drawn=True).new_page(viewport=dict(width=1280, height=850))
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(html.as_uri())
            tap = lambda x, d: page.mouse.click(*page.evaluate('([x,d])=>{const p=new DOMPoint(x,d).matrixTransform(drawing.getScreenCTM());return [p.x,p.y];}', [x, d]))
            def type_in(field, text):
                page.fill(field, text); page.press(field, 'Tab')
            bare = lambda key: [{k: v for k, v in o.items() if k != 'id'} for o in page.evaluate(f'plan.{key}||[]')]
            near = lambda got, want, off=60: self.assertTrue(all(abs(a - b) <= off for a, b in zip(got, want, strict=True)), (got, want))
            before = page.evaluate('yaml()')
            page.click('#layer-structure'); page.click('#st-tool-level'); tap(600, 600); tap(3600, 3400)
            near(bare('levels')[0]['at'], [600, 600, 3600, 3400]); self.assertEqual(bare('levels')[0]['level'], -450)
            expect(page.locator('#hint')).to_contain_text('needs steps')
            page.click('#st-tool-steps'); tap(3000, 1500); tap(3600, 2500)
            self.assertEqual(bare('level_steps')[0]['up'], 'right')
            page.select_option('#st-up', 'left')                 # there is no higher floor on that side
            self.assertEqual(bare('level_steps')[0]['up'], 'right'); expect(last_said(page)).to_contain_text('not higher')
            page.click('#layer-rooms'); page.evaluate("selected=entries().find(o=>o.name.startsWith('Bath')).id;refresh()")
            type_in('#r-level', '-9000')
            expect(last_said(page)).to_contain_text('A level is from -1500 to 1500'); self.assertNotIn('level', page.evaluate('plan.rooms[1]'))
            type_in('#r-level', '-150'); self.assertEqual(page.evaluate('plan.rooms[1].level'), -150)
            made = model.parse(yaml.safe_load(page.evaluate('yaml()')), plan)     # what it saves builds as it is
            self.assertEqual((sorted(h for h, _ in made.floors[0].uneven), len(made.floors[0].flights), made.warnings), ([-450, -150], 1, []))

            page.click('#layer-objects'); page.click('#walk')
            expect(page.locator('#walk')).to_have_attribute('aria-pressed', 'true')
            eyes = page.evaluate('[[5300,4600],[1500,2500],[7500,4000]].map(at=>{setView(at,[1000,1000]);return Math.round(walkCamera(1).position.y*1000)})')
            self.assertEqual(eyes, [1600, 1150, 1450])
            page.click('#plan')
            for _ in range(3): page.click('#undo')
            self.assertEqual(page.evaluate('yaml()'), before)
            for _ in range(3): page.click('#redo')
            offline, built = Path(folder) / 'offline.html', Path(folder) / 'tour.html'
            offline.write_text(page.evaluate('offlineTour()'), encoding='utf-8'); web.write(made, built)
            for tour in (offline, built):
                page.goto(tour.as_uri()); page.evaluate('window.tourReady')
                here = page.evaluate('[[5300,4600],[1500,2500],[7500,4000]].map(at=>__kit.stand(...at))')
                self.assertEqual([q['floor'] for q in here], [0, -450, -150], tour.name)
                near([q['eye'] for q in here], [1600, 1150, 1450], 2)
            self.assertEqual(errors, [])

    def test_structure(self):
        """Columns, surrounds, cladding and the surroundings are drawn with the mouse, changed, undone and built."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(html.as_uri())
            spot = lambda x, d: page.evaluate('([x,d])=>{const p=new DOMPoint(x,d).matrixTransform(drawing.getScreenCTM());return [p.x,p.y];}', [x, d])
            tap = lambda x, d: page.mouse.click(*spot(x, d))
            def drag(a, b):
                page.mouse.move(*spot(*a)); page.mouse.down(); page.mouse.move(*spot(*b), steps=4); page.mouse.up()
            def type_in(field, text):
                page.fill(field, text); page.press(field, 'Tab')
            near = lambda got, want, off=30: self.assertTrue(len(got) == len(want) and all(abs(a - b) <= off for a, b in zip(got, want)), (got, want))
            before = page.evaluate('yaml()')
            page.click('#layer-structure')
            expect(page.locator('#stCount')).to_have_text('1 column')
            self.assertEqual(page.evaluate('yaml()'), before)

            page.click('#st-tool-column')                        # the tool stays for a row of columns
            tap(2500, 3000); tap(3500, 3000)
            page.keyboard.press('Escape')
            self.assertTrue(page.is_hidden('#stStop'))
            columns = page.evaluate('plan.columns')
            near(columns[1], [2500, 3000, 300, 300]); near(columns[2], [3500, 3000, 300, 300])
            type_in('#st-x', '3400'); type_in('#st-width', '400')
            self.assertEqual(page.evaluate('[plan.columns[2][0],plan.columns[2][2]]'), [3400, 400])
            x, d = page.evaluate('plan.columns[2]')[:2]
            drag((x, d), (x, d + 500))
            self.assertEqual(page.evaluate('plan.columns[2][1]'), d + 500)
            self.assertEqual(page.eval_on_selector_all('#drawing [data-handle]', 'l=>l.map(e=>e.dataset.handle)'), ['se'])
            corner = page.evaluate('columnBox(plan.columns[2])')[2:]
            drag(corner, (corner[0] + 200, corner[1] + 100))
            self.assertEqual(page.evaluate('plan.columns[2]'), [x + 100, d + 550, 600, 400])
            page.click('#undo')
            kept = page.evaluate('yaml()')
            type_in('#st-width', '10')
            expect(last_said(page)).to_contain_text('from 50 to 5000 mm')
            self.assertEqual([page.evaluate('yaml()') == kept, page.evaluate("$('st-width').valueAsNumber")], [True, 400])
            self.assertTrue(page.evaluate('walkObstacles().some(b=>b.length===4&&b[2]-b[0]===400)'))
            self.assertEqual(page.evaluate('[tourData().floors[0].columns.length,floorColumns().length]'), [3, 3])
            page.click('#st-copy')
            self.assertEqual(page.evaluate('plan.columns.length'), 4)
            page.keyboard.press('Delete')
            self.assertEqual(page.evaluate('plan.columns.length'), 3)

            page.click('#st-tool-surround')
            tap(2500, 4500)
            expect(page.locator('#stPrompt')).to_have_text('Tap a window.')
            window = page.evaluate('plan.windows.find(o=>o.at).at')
            tap((window[0] + window[2]) / 2, (window[1] + window[3]) / 2)
            hood = page.evaluate('plan.hoods[0]')
            self.assertEqual(sorted(a - b for a, b in zip(hood['at'], window)), [-200, -60, 0, 60] if window[0] == 0 or window[1] == 0 else [-60, 0, 60, 200])
            page.click('#st-tool-surround')
            tap((window[0] + window[2]) / 2, (window[1] + window[3]) / 2)
            expect(page.locator('#stPrompt')).to_have_text('This window has a surround already.')
            page.click('#stStop')

            page.click('#st-tool-canopy'); tap(2500, 3000)
            expect(page.locator('#stPrompt')).to_have_text('Tap a door, a window or a straight outer wall.')
            tap((window[0] + window[2]) / 2, (window[1] + window[3]) / 2)
            page.select_option('#st-kind', 'awning'); page.check('#st-hasStripe'); type_in('#st-under', '2600')
            self.assertEqual(page.evaluate("(({kind,stripe,height,thickness})=>[kind,stripe,height,thickness??null])(plan.canopies[0])"), ['awning', '#f3efe4', 2600, None])
            page.click('#st-tool-sign'); tap((window[0] + window[2]) / 2, (window[1] + window[3]) / 2)
            type_in('#st-text', 'Bread & tea'); page.select_option('#st-lit', 'front'); page.check('#st-hasBoard')
            type_in('#st-text', 'ކެފޭ')
            expect(last_said(page)).to_contain_text('There is no letter for')
            self.assertEqual(page.evaluate("[plan.signs[0].text,plan.signs[0].lit,plan.signs[0].board,$('st-text').value]"), ['Bread & tea', 'front', '#20322a', 'Bread & tea'])
            self.assertEqual(page.evaluate("[tourData().floors[0].canopies.length,tourData().floors[0].signs[0].text]"), [1, 'Bread & tea'])

            page.click('#st-tool-niche'); tap(2500, 3000)
            expect(page.locator('#stPrompt')).to_have_text('Tap the face of a straight wall.')
            side = page.evaluate("(()=>{for(const w of plan.walls.filter(Array.isArray)) for(const t of [.3,.5,.7]) for(const p of [[w[0]+(w[2]-w[0])*t,w[3]],[w[0]+(w[2]-w[0])*t,w[1]],[w[2],w[1]+(w[3]-w[1])*t],[w[0],w[1]+(w[3]-w[1])*t]]) if(typeof nicheFor(p)!=='string') return p;})()")
            tap(*side)
            self.assertEqual(page.evaluate('[plan.niches.length,selected]'), [1, 'st-niche-0'])
            page.select_option('#st-arch', 'round'); type_in('#st-shelves', '2'); page.select_option('#st-light', 'shelves'); page.select_option('#st-lining', 'petal_tiles')
            type_in('#st-rise', '200'); type_in('#st-high', '2100')
            self.assertEqual(page.evaluate("(({arch,rise,shelves,light,lining,head,sill})=>[arch,rise,shelves,light,lining.kind,head,sill??null])(plan.niches[0])"), ['round', 200, 2, 'shelves', 'petal_tiles', 2100, None])
            type_in('#st-deep', '900')                           # deeper than the wall
            expect(last_said(page)).to_contain_text('wall')
            self.assertLess(page.evaluate('nicheDeep(plan.niches[0])'), 900)
            self.assertEqual(page.evaluate("[tourData().floors[0].niches.length,tourData().floors[0].wallFinishes.at(-1).kind]"), [1, 'petal_tiles'])

            page.click('#st-opening')                            # a hole in a wall with a sill, among the doors and windows
            wall = page.evaluate("plan.walls.filter(Array.isArray).map(w=>[w,Math.max(w[2]-w[0],w[3]-w[1])]).filter(([w])=>w[0]>500&&w[1]>500&&w[2]<M.X-500&&w[3]<M.Y-500).sort((a,b)=>b[1]-a[1])[0]?.[0]||null")
            spots = page.evaluate("([a,b,c,d])=>Array.from({length:19},(_,i)=>{const t=(i+1)/20;return [d-b>c-a?(a+c)/2:a+(c-a)*t,d-b>c-a?b+(d-b)*t:(b+d)/2];})", wall or page.evaluate('plan.walls.filter(Array.isArray)[1]'))
            count = page.evaluate('plan.windows.length')
            for x, d in spots:
                tap(x, d)
                if page.evaluate('plan.windows.length') > count: break
            self.assertEqual(page.evaluate('[plan.windows.length,plan.windows.at(-1).glass,plan.windows.at(-1).sill,layer]'), [count + 1, 'none', 900, 'objects'])
            page.keyboard.press('Escape')
            self.assertEqual(page.input_value('#winDesign'), 'none')
            type_in('#winSill', '1000')
            self.assertEqual(page.evaluate("[sceneObjects(true).windows.at(-1).hatch,plan.windows.at(-1).sill]"), [1, 1000])
            page.select_option('#winDesign', 'own')
            self.assertEqual(page.evaluate("['glass' in plan.windows.at(-1),plan.windows.at(-1).columns]"), [False, 2])
            page.select_option('#winDesign', 'none')
            page.click('#layer-structure')

            X, Y = page.evaluate('[M.X,M.Y]')
            page.click('#st-tool-lines'); tap(-500, 1000); tap(-500, 3000)
            near(page.evaluate('plan.context.lines[0]'), [-500, 1000, -500, 3000])
            page.click('#st-tool-rects'); tap(X + 600, 2000); tap(X + 200, 1000)      # from any corner
            near(page.evaluate('plan.context.rects[0]'), [X + 200, 1000, X + 600, 2000])
            self.assertRegex(page.evaluate("structEntries().find(o=>o.kind==='rects').name"), r'· \d+ × \d+ mm$')
            page.click('#st-tool-arcs'); tap(-500, 4000); tap(-500, 3600); tap(-100, 4000)
            arc = page.evaluate('plan.context.arcs[0]')
            near(arc, [-500, 4000, 400, 0, 90])
            page.click('#st-tool-cladding'); tap(1000, Y + 100); tap(2000, Y + 100); tap(2000, Y + 300); tap(1000, Y + 300); tap(1000, Y + 100)
            self.assertEqual(page.evaluate('[plan.cladding.length,plan.cladding[0].length]'), [1, 4])
            mid = page.evaluate('middle([...plan.cladding[0][0],...plan.cladding[0][1]])')
            drag(mid, (mid[0], mid[1] + 100))                  # the dot in the middle of a side is a new corner
            self.assertEqual(page.evaluate('plan.cladding[0].length'), 5)
            page.select_option('#st-out', '1')
            self.assertEqual(page.evaluate('plan.cladding[0].length'), 4)
            expect(page.locator('#stCount')).to_have_text('3 columns · 1 surround · 1 canopy · 1 sign · 1 niche · 1 piece of cladding · 3 around the building')

            made = Path(folder) / 'plan.yaml'
            made.write_text(page.evaluate('yaml()'), encoding='utf-8')
            m = model.load(made)
            self.assertEqual([len(m.columns), len(m.hoods), len(m.canopies), len(m.signs), len(m.niches), len(m.cladding), len(m.context.lines), len(m.context.rects), len(m.context.arcs)], [3, 1, 1, 1, 1, 1, 1, 1, 1])
            self.assertEqual([page.evaluate('floorColumns()'), [w.hatch for w in m.windows][-1]], [m.columns, True])
            for _ in range(100):
                if page.is_disabled('#undo'): break
                page.click('#undo')
            self.assertEqual(page.evaluate('yaml()'), before)
            self.assertEqual(errors, [])
            browser.close()

    def test_feet_and_inches(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(html.as_uri())                             # from an address, so that the browser keeps the choice
            seen = lambda field: page.eval_on_selector(field, "e=>Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').get.call(e)")
            def type_in(field, text):
                page.fill(field, text)
                page.press(field, 'Tab')
            before = page.evaluate('yaml()')
            page.evaluate("selected=records().find(o=>o.key==='items').id;refresh()")
            page.select_option('#rulerUnits', 'ft')
            self.assertEqual([seen('#w'), page.evaluate("$('w').valueAsNumber")], ["2' 11 7/16\"", 900])
            expect(page.locator('#selection')).to_have_text("2' 11 7/16\" × 6' 6 3/4\"")
            page.focus('#w')
            page.press('#w', 'Tab')                              # looking at a field changes nothing
            self.assertEqual(page.evaluate('yaml()'), before)
            type_in('#w', "6' 2 1/2\"")
            self.assertEqual([page.evaluate('current().obj.at'), seen('#w')], [[300, 600, 2192.3, 2600], "6' 2 1/2\""])
            type_in('#w', '900 mm')
            self.assertEqual(page.evaluate('yaml()'), before)
            type_in('#w', 'wide')
            expect(last_said(page)).to_contain_text('That is not a length')
            self.assertEqual([page.evaluate('yaml()') == before, seen('#w')], [True, "2' 11 7/16\""])
            page.focus('#w')
            page.press('#w', 'ArrowUp')                          # an inch
            self.assertEqual(page.evaluate('current().obj.at[2]'), 1225.4)
            page.click('#undo')

            page.evaluate("selected=records().find(o=>o.key==='walls').id;refresh()")
            self.assertEqual(page.get_attribute('#s-angle', 'type'), 'number')      # an angle is no length
            type_in('#s-thick', "9'")
            expect(last_said(page)).to_have_text("Use 13/16\" to 6' 6 3/4\".")
            page.click('#layer-rooms')
            page.evaluate("selected=entries()[0].id;refresh()")
            type_in('#m-width', "15'")
            self.assertEqual(page.evaluate('current().box[2]-current().box[0]'), 4572)
            self.assertIn("15' 0\" × ", page.inner_html('#drawing'))
            page.click('#undo')
            self.assertEqual(page.evaluate('yaml()'), before)

            page.click('#layer-objects')
            page.click('#cabNew')
            expect(page.locator('#cabDialog')).to_contain_text('Width (ft in)')
            type_in('#cabWidth', "5'")
            expect(page.locator('#cabError')).to_have_text("Enter a width from 5' 10 7/8\" to 9' 10 1/8\".")
            type_in('#cabWidth', "8'")
            type_in('#cabSplash', 'high')                        # not taken for an empty field
            expect(page.locator('#cabError')).to_contain_text('or leave it empty')
            type_in('#cabSplash', '')
            expect(page.locator('#cabError')).to_be_empty()
            self.assertTrue(page.eval_on_selector('#cabRows [data-wide]', 'e=>e.scrollWidth<=e.clientWidth'))
            page.click('#cabApply')
            self.assertAlmostEqual(page.evaluate('current().w'), 2438.4, 6)
            self.assertNotRegex(page.evaluate('yaml()'), r'\d\.\d{4}')               # no noise from sums in the plan
            drawn = Path(folder) / 'plan.yaml'
            drawn.write_text(page.evaluate('yaml()'), encoding='utf-8')
            self.assertIn(2438.4, [round(i.w, 1) for i in model.load(drawn).items])

            page.on('dialog', lambda box: box.accept())
            page.reload()
            self.assertEqual(page.input_value('#rulerUnits'), 'ft')                 # this computer keeps the choice
            page.select_option('#rulerUnits', 'm')
            page.evaluate("selected=records().find(o=>o.key==='items').id;refresh()")
            type_in('#w', '1.2')
            self.assertEqual(page.evaluate('current().w'), 1200)
            page.select_option('#rulerUnits', 'mm')
            self.assertEqual([page.get_attribute('#w', 'type'), page.input_value('#w')], ['number', '1200'])
            expect(page.locator('#selection')).to_have_text('1200 × 2000 mm')
            self.assertEqual(errors, [])
            browser.close()

    def test_lighting(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8'))
            page.click('#browseLighting')
            canvas = page.locator('#model')
            expect(canvas).to_be_visible()
            page.click('#preset-Morning')
            morning = canvas.screenshot()
            page.click('#preset-Sunset')
            self.assertNotEqual(morning, canvas.screenshot())
            page.click('#walk')
            page.wait_for_function('walking && !!scene && scene.userData.daylight.sun.shadow.map !== null && !walkTimer')
            page.locator('#light-exposure').press('ArrowRight')
            expect(page.locator('#read-exposure')).to_have_text('109%')
            page.click('#undo')
            expect(page.locator('#read-exposure')).to_have_text('108%')
            self.assertEqual(errors, [])
            browser.close()

    def test_light_for_the_night(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            home = Path(folder)
            m = model.load(root / 'projects/_starter/plan.yaml')
            editor.write(m, home / 'editor.html')
            web.write(m, home / 'tour.html')
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content((home / 'editor.html').read_text(encoding='utf-8'))
            page.click('#browseLighting')
            page.check('#bakeNight')
            page.click('#preset-Sunset')                   # a preset keeps the choice
            expect(page.locator('#bakeNight')).to_be_checked()
            self.assertIs(yaml.safe_load(page.evaluate('yaml()'))['lighting']['night'], True)
            page.uncheck('#bakeNight')
            self.assertNotIn('night', yaml.safe_load(page.evaluate('yaml()'))['lighting'])

            # The viewer with light that was not made in Blender: even, bright by day and dim by night.
            page.goto((home / 'tour.html').as_uri())
            page.evaluate('window.tourReady')
            corners, more = page.evaluate("""() => { const P = PLAN.floors[0], items = ownItems(P.items, P.doors, P.doorH, P.palette);
                return [buildScene(THREE, {...P, items}).parts.reduce((n, p) => n + p.geo.attributes.position.count, 0),
                        buildThings(THREE, P, MODELS, {}).reduce((n, t) => n + t.p.n, 0)]; }""")

            def even(name, level):
                def picture(side):
                    out = io.BytesIO()
                    Image.new('RGB', (side, side), (level,) * 3).save(out, 'PNG')
                    return 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode()
                light = dict(key='test', top=3.2, n=corners, small=picture(int(corners ** .5) + 1), **{k: picture(64) for k in ('atlas', 'floor', 'ceil')})
                if more: light |= dict(m=more, things=picture(int(more ** .5) + 1))
                return f'const {name}=[{json.dumps(light)}];'
            shown = lambda: ImageOps.grayscale(Image.open(io.BytesIO(base64.b64decode(page.evaluate('window.__view.roomPhoto(0)').split(',')[1])))).resize((1, 1)).getpixel((0, 0))
            for light, both in ((even('LIGHT', 150), False), (even('LIGHT', 150) + even('NIGHT', 60), True)):
                web.write(m, home / 'baked.html', light)
                page.goto((home / 'baked.html').as_uri())
                page.evaluate('window.tourReady')
                self.assertEqual(page.locator('#timeOfDay').is_visible(), both)
            page.select_option('#quality', 'high')
            day = shown()
            page.click('#viewNight')
            expect(page.locator('#viewNight')).to_have_attribute('aria-pressed', 'true')
            page.wait_for_function('window.__view.night()')
            self.assertLess(shown(), day - 30)
            page.evaluate("for (const id of ['viewDay', 'viewNight', 'viewDay']) document.getElementById(id).click()")     # the last one counts
            page.wait_for_function('!window.__view.night()')
            page.wait_for_timeout(500)
            self.assertAlmostEqual(shown(), day, delta=1)
            self.assertEqual(errors, [])
            browser.close()

    def test_a_ceiling_light_that_is_off_is_not_black(self):
        """With calculated light: a light that is off by day is pale glass, and one that is on glows."""
        room = dict(name='Room', ceiling=2700, outline=[[0, 0], [5000, 0], [5000, 4000], [0, 4000]], palette=dict(wall='#ffffff', ceil='#ffffff', floor='#ffffff'),
                    walls=[[0, 0, 5000, 150], [0, 150, 150, 4000], [4850, 150, 5000, 4000], [150, 3850, 4850, 4000]], rooms=[dict(name='Room', rects=[[150, 150, 4850, 3850]])],
                    fittings=[dict(type='downlight', at=[3500, 2000])])
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            home, browser, seen = Path(folder), launch(runtime, drawn=True), []
            for lamps in (0, 1):
                m = model.parse(room | dict(lighting=dict(lamps=lamps)), home / 'plan.yaml')
                web.write(m, home / 'tour.html')
                page = browser.new_page(viewport=dict(width=900, height=700)); errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto((home / 'tour.html').as_uri()); page.evaluate('window.tourReady')
                web.write(m, home / 'baked.html', even_light(page))
                page.goto((home / 'baked.html').as_uri()); page.evaluate('window.tourReady')
                page.click('#mWalk')
                page.evaluate('() => { __view.stand(1500, 2000); __view.face(3500, 2000, .52); }')      # up at the light
                page.wait_for_timeout(1200)
                shot = Image.open(io.BytesIO(page.screenshot(clip=dict(x=350, y=300, width=200, height=120)))).convert('RGB')
                seen.append([min(max(q) for q in shot.getdata()), max(q[0] - q[2] for q in shot.getdata())])
                self.assertEqual(errors, [])
            browser.close()
        (dark, tint), (_, warm) = seen
        self.assertGreater(dark, 90); self.assertGreater(warm, tint + 30)

    def test_coral_stone_in_calculated_light(self):
        """The stones are lit from the side of the window, and a gable is as bright as the wall below it."""
        def house(x):
            return dict(name='House', ceiling=2700, outline=[[0, 0], [6000, 0], [6000, 4000], [0, 4000]], walls=[[0, 0, 6000, 200], [0, 200, 200, 3800], [5800, 200, 6000, 3800], [0, 3800, 6000, 4000]],
                        windows=[dict(at=[x, 800, x + 200, 2800], sill=300, head=2500)], rooms=[dict(name='Room', rects=[[200, 200, 5800, 3800]])], wall_finishes=[dict(room='Room', line=[200, 200, 5800, 200], kind='coral_stone')],
                        outside=dict(plot=[[-6000, -5000], [12000, -5000], [12000, 9000], [-6000, 9000]], roof=dict(type='gable', pitch=40), walls=dict(kind='coral_stone', color='#e9e2d3')))
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            home, browser, walls = Path(folder), launch(runtime, drawn=True), []
            for x in (0, 5800):
                m = model.parse(house(x), home / 'plan.yaml'); web.write(m, home / 'tour.html')
                page = browser.new_page(viewport=dict(width=900, height=700)); errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.on('console', lambda said: errors.append(said.text) if said.type == 'error' else None)
                page.goto((home / 'tour.html').as_uri()); page.evaluate('window.tourReady')
                web.write(m, home / 'baked.html', even_light(page))
                page.goto((home / 'baked.html').as_uri()); page.evaluate('window.tourReady')
                page.click('#mWalk')
                seen = lambda box: Image.open(io.BytesIO(page.screenshot(clip=dict(zip(('x', 'y', 'width', 'height'), box))))).convert('L')
                page.evaluate('() => { __view.stand(3000, 1500); __view.face(3000, 200); }'); page.wait_for_timeout(1200)
                walls.append(seen((250, 250, 400, 200)).tobytes())
                if x:                                                                            # the side without a window, from the garden
                    page.evaluate('() => { __view.stand(-4000, 2000); __view.face(0, 2000, .25); }'); page.wait_for_timeout(1200)
                    sides = [sum(q) / len(q) for q in (seen((400, y, 100, 50)).tobytes() for y in (200, 400))]
                    self.assertLess(abs(sides[0] / sides[1] - 1), .06, sides)
                self.assertEqual(errors, [])
            browser.close()
        self.assertGreater(sum(abs(a - b) for a, b in zip(*walls)) / len(walls[0]), 4)          # the same stones in the same even light: only the window moved

    def test_shiny_things_reflect_their_room(self):
        """With calculated light: a red room shows red in a box as smooth as a mirror. An L-shaped room keeps its own outline, and an opened door is seen again."""
        room = dict(name='Rooms', ceiling=2700, outline=[[0, 0], [9000, 0], [9000, 6000], [0, 6000]], palette=dict(wall='#c81414', ceil='#c81414', floor='#c81414'),
                    walls=[[0, 0, 9000, 150], [0, 150, 150, 6000], [8850, 150, 9000, 6000], [150, 5850, 8850, 6000], [5850, 150, 6000, 5850]],
                    doors=[dict(at=[5850, 1000, 6000, 1900], swing='right', hinge='top')],
                    rooms=[dict(name='Living', rects=[[150, 150, 5850, 3000], [150, 3000, 3000, 5850]], pin=[1500, 4000], stand=[3000, 1500], look=[4500, 700]),
                           dict(name='Study', rects=[[6000, 150, 8850, 5850]], stand=[7500, 3000], look=[7500, 5800]),
                           dict(name='Corner', rects=[[3000, 3000, 5850, 5850]], stand=[4500, 4500], look=[4500, 5800])],
                    items=[dict(type='box', at=[4000, 200, 5000, 800], height=2000, material='mirror')])
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            home = Path(folder)
            m = model.parse(room, home / 'plan.yaml')
            web.write(m, home / 'tour.html')
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=900, height=700))
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('console', lambda said: errors.append(said.text) if said.type == 'error' else None)
            page.goto((home / 'tour.html').as_uri())
            page.evaluate('window.tourReady')
            page.evaluate('__view.stand(3000,1500)')
            self.assertFalse(page.evaluate('__view.reflections().on'))              # without calculated light the studio stays
            light = even_light(page)
            self.assertEqual(page.evaluate("roomWalls({rects:[[0,0,4,2],[0,2,2,4]]}).length"), 6)
            self.assertEqual(page.evaluate("roomWalls({rects:[[0,0,4,2]]})"), [[0, 0, 0, 2], [4, 0, 4, 2], [0, 0, 4, 0], [0, 2, 4, 2]])
            self.assertEqual(page.evaluate("roomWalls({poly:[[0,0],[4,0],[0,4]]})"), [[0, 0, 4, 0], [4, 0, 0, 4], [0, 4, 0, 0]])

            web.write(m, home / 'baked.html', light)
            page.goto((home / 'baked.html').as_uri())
            page.evaluate('window.tourReady')
            told = lambda: page.evaluate('__view.reflections()')
            self.assertEqual((told()['on'], told()['kept']), (True, []))            # nothing is taken before someone walks in

            # one side of the picture with each frame, so that a slow phone does not stop
            busy = page.evaluate('''async()=>{__view.stand(4500,2300);__view.face(4500,700,0);let n=0;
                for(let i=0;i<60;i++){await new Promise(requestAnimationFrame);n+=__view.reflections().busy}return n}''')
            self.assertGreaterEqual(busy, 5)
            page.wait_for_function('__view.reflections().share===1')
            self.assertEqual((told()['kept'], told()['walls']), (['0|0'], 6))
            x, _, z = told()['eye']
            self.assertTrue(.15 < x < 5.85 and .15 < z < 5.85 and not (x > 3 and z > 3), told()['eye'])
            page.wait_for_timeout(300)
            red, green, _ = Image.open(io.BytesIO(page.screenshot())).convert('RGB').crop((420, 330, 480, 380)).resize((1, 1)).getpixel((0, 0))
            self.assertGreater(red, green + 10)                                    # the studio is grey

            page.evaluate('__view.stand(4500,4500)')                                # another room: a soft change, and both are kept
            page.wait_for_function("__view.reflections().room==='0|2'&&__view.reflections().share===1")
            self.assertEqual((told()['kept'], told()['walls']), (['0|0', '0|2'], 0))
            page.evaluate('__view.stand(5200,1450);__view.face(5925,1450,0)')
            page.wait_for_function("__view.reflections().room==='0|0'&&__view.reflections().share===1")
            self.assertEqual(told()['kept'], ['0|2', '0|0'])                        # the newest is the last
            page.keyboard.press('e')                                                # the door: when it stands still every room is seen anew
            page.wait_for_function("__view.reflections().kept.length===1&&__view.reflections().taken===3", timeout=10000)
            self.assertEqual((told()['room'], told()['share']), ('0|0', 1))         # the one before stayed until then
            page.evaluate('__view.lookAt(3000,1500)')                      # the overview
            page.wait_for_function('__view.reflections().share===0')
            self.assertEqual(errors, [])
            browser.close()

    def test_sun_on_the_garden_in_realistic_light(self):
        """A tour with calculated light has no sun of its own: the shadows on its ground are drawn once. They lie on the side away from the sun, not beyond the plot, and go at night."""
        raw = dict(outside_shapes.LEVELS, sun=[10, 10, 0])
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            home, errors = Path(folder), []; browser = launch(runtime, drawn=True); page = browser.new_page(viewport=dict(width=800, height=600)); page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('console', lambda said: errors.append(said.text) if said.type == 'error' else None); m = model.parse(raw, home / 'plan.yaml')
            web.write(m, home / 'tour.html'); page.goto((home / 'tour.html').as_uri()); page.evaluate('window.tourReady'); self.assertIsNone(page.evaluate('__view.shaded(-1500,0,3500)??null'))     # the live sun throws its own
            web.write(m, home / 'baked.html', even_light(page)); page.goto((home / 'baked.html').as_uri()); page.evaluate('window.tourReady')
            shaded = lambda x, d, y=0: page.evaluate('([x,y,d])=>__view.shaded(x,y,d)', [x, y, d])
            self.assertLess(shaded(-1500, 3500), .75); self.assertGreater(shaded(12000, 3000), .97); self.assertGreater(shaded(-13990, 3500), .97)
            self.assertGreater(shaded(-1500, 3500, 20000), .97); self.assertGreater(shaded(-200000, 3500), .97)     # above the shadow, and far beyond it
            # someone in the garden has the light of the garden, not of the floor of the house, which has none out there
            page.click('[data-m=walk]'); page.check('#tPerson'); light = {}
            for name, x, d in (('sun', 12000, 3000), ('shade', -1500, 3500)):
                page.evaluate('([x,d])=>__view.stand(x,d)', [x, d]); page.wait_for_function('([x,d])=>{const [a,,b]=__view.person().at;return Math.hypot(a-x/1000,b-d/1000)<.7}', arg=[x, d]); light[name] = page.evaluate('__view.person().light[0]')
            self.assertGreater(light['sun'], 3); self.assertGreater(light['shade'], .8); self.assertLess(light['shade'], light['sun'] * .8)
            page.click('[data-m=out]'); self.assertEqual(errors, []); browser.close()

    def test_sky_and_the_mirror_of_the_water(self):
        """Whoever walks or looks at the outside sees a sky, darker at night. Water mirrors what is around it, with and without calculated light, also on Fast: a pool without it looks empty."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            home, errors = Path(folder), []; browser = launch(runtime, drawn=True); page = browser.new_page(viewport=dict(width=800, height=600)); page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('console', lambda said: errors.append(said.text) if said.type == 'error' else None); m = model.parse(outside_shapes.LEVELS, home / 'plan.yaml'); web.write(m, home / 'tour.html'); visit = lambda name: (page.goto((home / name).as_uri()), page.evaluate('window.tourReady'))
            visit('tour.html'); web.write(m, home / 'baked.html', even_light(page))
            for name in ('tour.html', 'baked.html'):
                with self.subTest(name):
                    visit(name); sky = lambda: page.evaluate('__view.sky()'); page.select_option('#quality', 'high'); self.assertFalse(sky()[0]); page.click('[data-m=out]'); page.wait_for_function('__view.sky()[0]'); day = sky()[1]
                    self.assertEqual(page.evaluate('__view.mirror()'), [[True, True]]); page.select_option('#quality', 'fast'); self.assertEqual(page.evaluate('__view.mirror()'), [[True, True]]); page.select_option('#quality', 'high'); self.assertEqual(page.evaluate('__view.mirror()'), [[True, True]])
                    if name == 'tour.html': page.click('#viewNight'); page.wait_for_function('b=>__view.sky()[1][1]<b/4', arg=day[1])
            self.assertEqual(errors, []); browser.close()

    def test_reflections_under_the_roof(self):
        """A ray that is reflected up meets the slopes of the room, not a flat ceiling. Dormers are left out."""
        from drafttour import ceilings
        from test_ceilings import attic, one
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            home, errors = Path(folder), []
            browser = launch(runtime, drawn=True)
            dormer = dict(dormers=[dict(at=[2600, 7000], width=2200, height=1300, type='flat')])
            for name, plan, slopes in (('gable', attic(ridge='across'), 2), ('dormer', attic(ridge='across', **dormer), 2), ('own', one(dict(low=2400, high=4000, ridge='across')), 0), ('flat', one(3300), 0)):
                with self.subTest(name):
                    m = model.parse(plan, home / 'plan.yaml')
                    page = browser.new_page(viewport=dict(width=800, height=600))
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.on('console', lambda said: errors.append(said.text) if said.type == 'error' else None)
                    web.write(m, home / 'tour.html'); page.goto((home / 'tour.html').as_uri()); page.evaluate('window.tourReady')
                    web.write(m, home / 'baked.html', even_light(page)); page.goto((home / 'baked.html').as_uri()); page.evaluate('window.tourReady')
                    page.evaluate('__view.stand(2000,3600)')
                    page.wait_for_function('__view.reflections().share===1')
                    told = page.evaluate('__view.reflections()')
                    self.assertEqual(len(told['slopes']), slopes)
                    x, y, z = told['eye']
                    self.assertLess(y * 1000, ceilings.high(m, x * 1000, z * 1000))
                    for at in ((1000, 1000), (4000, 3000), (800, 5500)) if slopes else ():
                        self.assertAlmostEqual(min(a + b * at[0] / 1000 + c * at[1] / 1000 for a, b, c in told['slopes']) * 1000, ceilings.high(m, *at), delta=3)
                    if not slopes: self.assertAlmostEqual(told['high'], 2.7, 3)          # this room is flat, whatever the one beside it has
                    page.close()
            self.assertEqual(errors, [])
            browser.close()

    def test_the_person(self):
        """Someone who walks with the visitor: the camera stands behind them, or in their eyes where there is no room."""
        room = dict(name='Room', ceiling=2700, outline=[[0, 0], [6000, 0], [6000, 6000], [0, 6000]],
                    walls=[[0, 0, 6000, 150], [0, 150, 150, 6000], [5850, 150, 6000, 6000], [150, 5850, 5850, 6000]],
                    rooms=[dict(name='Room', rects=[[150, 150, 5850, 5850]], stand=[3000, 3000], look=[3000, 150])], items=[])
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            tour, errors = Path(folder) / 'tour.html', []
            web.write(model.parse(room, Path(folder) / 'plan.yaml'), tour)
            browser = launch(runtime, drawn=True)
            for renderer in ('webgl', 'webgpu'):
                with self.subTest(renderer=renderer):
                    context = browser.new_context(viewport=dict(width=900, height=800))
                    page = context.new_page()
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    url = tour.as_uri() + f'?renderer={renderer}'
                    page.goto(url)
                    page.evaluate('window.tourReady')
                    person = lambda: page.evaluate('__view.person()')
                    self.assertFalse(person()['on'])
                    page.evaluate('__view.stand(3000,3000);__view.face(3000,150,0)')
                    page.wait_for_timeout(500)
                    alone = page.locator('#c').screenshot()
                    page.check('#tPerson')
                    page.wait_for_timeout(500)
                    self.assertTrue(person()['shown'])
                    self.assertGreater(person()['back'], 2)
                    self.assertNotEqual(page.locator('#c').screenshot(), alone)
                    # they walk with the keys, also right after the box was ticked, and face the way they go
                    start = person()['at']
                    page.keyboard.down('d')
                    page.wait_for_function('__view.person().at[0]>%f && __view.person().pace>.5' % (start[0] + .8))
                    page.keyboard.up('d')
                    self.assertAlmostEqual(math.sin(person()['heading']), 1, delta=.1)
                    page.wait_for_function('__view.person().pace===0')
                    page.evaluate('__view.stand(3000,5500);__view.face(3000,150,0)')   # their back to the wall
                    page.wait_for_function('!__view.person().shown')
                    page.evaluate("localStorage.setItem('drafttour-person','on')")      # what an earlier version kept
                    page.reload(); page.evaluate('window.tourReady')
                    self.assertFalse(page.is_checked('#tPerson') or person()['on'])     # every visit starts without them
                    page.check('#tPerson'); self.assertTrue(person()['on'])
                    page.uncheck('#tPerson')
                    self.assertFalse(person()['on'])
                    context.close()
            self.assertEqual(errors, [])
            browser.close()

    def test_arches(self):
        """Studio has the same curves, passages and areas as the build, and gives an opening a curved top."""
        errors = []
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            start, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            start.write_text((Path(__file__).resolve().parents[1] / 'examples/arches.yaml').read_text(encoding='utf-8'), encoding='utf-8')
            m = model.load(start)
            editor.write(m, html)
            browser = launch(runtime)
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8'))
            page.set_default_timeout(10000)
            mine, his = page.evaluate('tourData().floors[0]'), web.data(m, m.floors)
            for kind in ('windows', 'doors'):
                for a, b in zip(mine[kind], his[kind], strict=True): self.assertEqual(a.get('arch'), b.get('arch'))
            for a, b in zip(mine['doors'], his['doors'], strict=True): self.assertEqual((a['hole'], len(a['leaves'])), (b['hole'], len(b['leaves'])))
            for a, b in zip(page.evaluate('wallFinishRuns().map(q=>q.area)'), m.wall_finishes, strict=True): self.assertAlmostEqual(a, b.area, places=2)
            page.evaluate('makeModel(true)')
            change = lambda at, value: page.locator(at).evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('change'));}", value)
            page.evaluate("selected='doors-1';refresh()")
            page.select_option('#archShape', 'corners')
            self.assertEqual(page.evaluate("(({at,id,...o})=>o)(plan.doors[1])"), dict(swing='right', hinge='top', height=2300, arch='corners'))
            change('#archRise', '300')
            self.assertEqual(page.evaluate('plan.doors[1].rise'), 300)
            change('#archRise', '900')
            expect(page.locator('#openingWrong')).to_contain_text('from 20 to 500')
            change('#archRise', '200')                                              # the usual one is not written
            self.assertIsNone(page.evaluate('plan.doors[1].rise??null'))
            page.check('#doorPassage')
            self.assertEqual(page.evaluate("(({at,id,...o})=>o)(plan.doors[1])"), dict(swing='right', hinge='top', height=2300, arch='corners', passage=True))
            self.assertEqual(page.locator('#opens').count(), 0)
            model.parse(yaml.safe_load(page.evaluate('planYaml()')), start)
            page.uncheck('#doorPassage'); page.select_option('#archShape', '')
            self.assertEqual(page.evaluate("(({at,id,...o})=>o)(plan.doors[1])"), dict(swing='right', hinge='top', height=2300))
            page.evaluate("selected='windows-0';refresh()")
            page.select_option('#archShape', 'pointed')
            self.assertEqual(page.evaluate('windowArch(plan.windows[0])'), dict(shape='pointed', rise=900))
            model.parse(yaml.safe_load(page.evaluate('planYaml()')), start)
            browser.close()
        self.assertEqual(errors, [])

    def test_windows_and_panels(self):
        """Studio designs a window and a glass door as the build does, and a tour made there has them."""
        errors = []
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            start, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            start.write_text((Path(__file__).resolve().parents[1] / 'examples/windows-and-doors.yaml').read_text(encoding='utf-8'), encoding='utf-8')
            m = model.load(start)
            editor.write(m, html)
            browser = launch(runtime)
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8'))
            page.set_default_timeout(10000)
            mine, his = page.evaluate('tourData().floors[0]'), web.data(m, m.floors)
            for a, b in zip(mine['windows'], his['windows'], strict=True):
                self.assertEqual({k: a['design'][k] for k in b['design'] if k != 'moves'}, {k: v for k, v in b['design'].items() if k != 'moves'})
                for l, n in zip(a['design']['moves'], b['design']['moves'], strict=True):
                    for p, q in zip(l, n, strict=True): self.assertLess(max(abs(p[0] - q[0]), abs(p[1] - q[1])), .2)
            for a, b in zip(mine['doors'], his['doors'], strict=True):
                self.assertEqual((a.get('height'), a.get('look'), len(a['leaves'])), (b.get('height'), b.get('look'), len(b['leaves'])))
            change = lambda at, value: page.locator(at).evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('change'));}", value)
            window = lambda: page.evaluate("(({at,id,...o})=>o)(plan.windows[0])")
            page.evaluate("selected='windows-0';refresh()")
            page.select_option('#winDesign', '')
            self.assertEqual(window(), dict(sill=500, head=2500))
            page.select_option('#winDesign', 'own')
            change('#winCols', '1, 2, 1')
            page.select_option('[data-pane="0,0"]', 'louvre')
            page.select_option('[data-pane="0,2"]', 'slide_left')
            change('#winRows', '2'); change('#winHead', '2400'); page.select_option('#winGlass', 'frosted'); page.check('#winIn')
            self.assertEqual(window(), dict(sill=500, head=2400, columns=[1, 2, 1], rows=2, opens=['louvre', 'fixed', 'slide_left'], glass='frosted', opens_in=True))
            change('#winCols', 'many')                                             # not a number: nothing changes
            self.assertEqual(window()['columns'], [1, 2, 1])
            model.parse(yaml.safe_load(page.evaluate('planYaml()')), start)
            change('#winSill', '2390')
            expect(page.locator('#openingWrong')).to_contain_text('less than 100')
            change('#winSill', '500')
            change('#winSill', '-50'); expect(last_said(page)).to_have_text('The sill cannot be below the floor'); self.assertEqual(window()['sill'], 500)
            change('#winHead', '400'); expect(last_said(page)).to_have_text('The top has to be above the sill at 500 mm'); self.assertEqual(window()['head'], 2400)
            page.evaluate("selected='doors-0';refresh()")
            page.select_option('#doorPanels', '4'); page.select_option('#doorTracks', '2'); page.select_option('#doorGlass', 'tinted'); change('#doorHigh', '2100')
            change('#doorHigh', '9000'); expect(last_said(page)).to_have_text('The height must be from 1800 mm to the ceiling at 2900 mm')      # refused at once, not when the plan is saved
            self.assertEqual(page.evaluate("(({at,id,...o})=>o)(plan.doors[0])"), dict(swing='up', hinge='left', slide='panel', panels=4, tracks=2, glass='tinted'))
            page.evaluate("selected='doors-2';refresh()")
            page.select_option('#doorGlass', 'wood')
            self.assertEqual(page.evaluate("(({at,id,...o})=>o)(plan.doors[2])"), dict(swing='up', hinge='right', height=2300))
            model.parse(yaml.safe_load(page.evaluate('planYaml()')), start)
            browser.close()
        self.assertEqual(errors, [])

    def test_ceiling_openings(self):
        """Studio cuts ceilings and the roof as the build does, and has openings in the ceiling to draw, change, mirror and take away."""
        errors = []
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            start, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            start.write_text((Path(__file__).resolve().parents[1] / 'examples/roof-windows.yaml').read_text(encoding='utf-8'), encoding='utf-8')
            m = model.load(start); editor.write(m, html)
            page = launch(runtime).new_page(viewport={'width': 1440, 'height': 900}); page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8')); page.set_default_timeout(10000)
            area = lambda polys: unary_union([Polygon(p[0], p[1:]) for p in polys])
            def same():
                m = model.parse(yaml.safe_load(page.evaluate('planYaml()')), start); mine, his = page.evaluate('tourData()'), json.loads(json.dumps(web.data(m.floors[0], m.floors))); a = mine['floors'][0]
                self.assertEqual(len(a.get('skyholes') or []), len(his.get('skyholes') or []))
                for p, q in zip(a.get('skyholes') or [], his.get('skyholes') or [], strict=True):
                    self.assertLess(Polygon(p['ring']).symmetric_difference(Polygon(q['ring'])).area, 50); self.assertLess(max(abs(u - v) for u, v in zip(p['plane'], q['plane'])), .02)
                    for k in ('rim', 'frame'): self.assertLess(area(p.get(k, [])).symmetric_difference(area(q.get(k, []))).area, 200)
                    self.assertEqual([p.get(k) for k in ('high', 'hatch', 'color', 'glass')], [q.get(k) for k in ('high', 'hatch', 'color', 'glass')])
                strip = lambda rises: round(sum(math.dist(r[:2], r[2:4]) for r in rises if r[1] == r[3] == 5800), 1); self.assertEqual(strip(a['rises']), strip(his['rises']))
                self.assertLess(area(a['roof']).symmetric_difference(area(his['roof'])).area, 200)
                self.assertEqual([(w.get('wall'), w.get('design', {}).get('ends'), w.get('design', {}).get('us')) for w in a['windows']], [(w.get('wall'), w.get('design', {}).get('ends'), w.get('design', {}).get('us')) for w in his['windows']])
                self.assertEqual(outside_shapes.apart(json.loads(json.dumps(m.outside.data)), mine['outside']), []); self.assertEqual(len(a['fittings']), len(his['fittings']))
                page.evaluate('makeModel(true)'); return page.evaluate('plan.ceiling_openings||[]')
            same()
            page.evaluate("layer='structure';selected='st-sky-1';refresh()")
            page.select_option('#skyShape', 'hexagon'); page.select_option('#skyGlass', 'tinted'); page.fill('#skyUp', '200'); page.press('#skyUp', 'Tab')
            got = same()[1]; self.assertEqual((got['shape'], got['glass'], got['up'], got['columns']), ('hexagon', 'tinted', 200, 3))
            page.select_option('#skyShape', 'own'); self.assertEqual(len(same()[1]['shape']), 6)
            page.select_option('#skyGlass', 'none'); self.assertNotIn('columns', same()[1])
            page.fill('#st-width', '100'); page.press('#st-width', 'Tab'); self.assertEqual(page.evaluate('plan.ceiling_openings[1].at'), [3400, 1000, 5200, 2000])          # too small, so it stays
            page.fill('#st-top', '2500'); page.press('#st-top', 'Tab'); self.assertIn('one slope', page.locator('#skyWrong').inner_text()); page.click('#undo'); same()
            page.evaluate("selected='st-sky-1';refresh()"); page.click('#remove'); self.assertEqual(len(same()), 2)
            page.click('#st-tool-sky'); draw = lambda a, b: page.evaluate("([a,b])=>{structTool.points=[a];addDrawn({at:[...a,...b]});}", [a, b])
            draw([5500, 900], [6700, 2000]); self.assertIn('one room', page.locator('#stPrompt').inner_text()); self.assertEqual(len(same()), 2)
            page.evaluate("structTool={type:'sky',points:[]}"); draw([3400, 1000], [4400, 2000]); self.assertEqual(same()[2]['at'], [3400, 1000, 4400, 2000])
            page.evaluate("layer='objects';selected='windows-0';refresh()"); page.fill('#winOver', '5000'); page.press('#winOver', 'Tab'); self.assertEqual(page.evaluate('plan.windows[0].over'), 1800)
            page.fill('#winOver', '1200'); page.press('#winOver', 'Tab'); same(); self.assertEqual(page.evaluate('plan.windows[0].over'), 1200)
            page.fill('#winOver', '0'); page.press('#winOver', 'Tab'); same(); self.assertFalse(page.evaluate("'over' in plan.windows[0]"))
            self.assertEqual(errors, [])

    def test_window_shapes(self):
        """Studio has the same outlines and areas as the build, ready-made styles, corners to drag and frames for glass doors."""
        errors = []
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            start, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            start.write_text((Path(__file__).resolve().parents[1] / 'examples/window-shapes.yaml').read_text(encoding='utf-8'), encoding='utf-8')
            m = model.load(start)
            editor.write(m, html)
            browser = launch(runtime)
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8'))
            page.set_default_timeout(10000)
            mine, his = page.evaluate('tourData().floors[0]'), web.data(m, m.floors)
            for a, b in zip(mine['windows'], his['windows'], strict=True):
                self.assertEqual(len(a['form']), len(b['form']))
                for p, q in zip(a['form'], b['form'], strict=True): self.assertLess(max(abs(p[0] - q[0]), abs(p[1] - q[1])), .11)
            self.assertEqual([d.get('trim') for d in mine['doors']], [d.get('trim') for d in his['doors']])
            for a, b in zip(page.evaluate('wallFinishRuns().map(q=>q.area)'), m.wall_finishes, strict=True): self.assertAlmostEqual(a, b.area, places=2)
            page.evaluate('makeModel(true)')
            check = lambda: model.parse(yaml.safe_load(page.evaluate('planYaml()')), start)
            for more in (dict(kind='slats'), dict(kind='fluted'), dict(kind='panels'), dict(kind='slats', edge='brass', corners=['top_left', 'top_right'], radius=500, to=2850)):      # they cover the wall around a shape in both, and follow its outline
                page.evaluate("o=>{plan.wall_finishes=['0','1'].map(k=>({...o,room:'Living room',line:k==='0'?[150,150,10850,150]:[150,150,150,5850]}));}", more)
                n = check(); drawn = page.evaluate('tourData().floors[0].wallFinishes')
                with self.subTest(**more):
                    self.assertEqual([f['runs'] for f in drawn], json.loads(json.dumps([f['runs'] for f in web.data(n, n.floors)['wallFinishes']]))); self.assertEqual([len(f['runs']) for f in drawn], [1, 1])
                    for a, b in zip(page.evaluate('wallFinishRuns().map(q=>q.area)'), n.wall_finishes, strict=True): self.assertAlmostEqual(a, b.area, places=2)
                    page.evaluate('makeModel(true)')
            window = lambda i=0: page.evaluate("i=>(({at,id,...o})=>o)(plan.windows[i])", i)
            page.evaluate("selected='windows-3';refresh()")
            page.select_option('#winShape', 'hexagon')
            self.assertEqual(window(3), dict(sill=1200, head=2400, shape='hexagon')); check()
            self.assertEqual(page.locator('#archShape').count(), 0)
            page.click('#shapeOwn')
            self.assertEqual(window(3)['shape'], [[300, 0], [900, 0], [1200, 600], [900, 1200], [300, 1200], [0, 600]])
            spot = page.locator('[data-corner="2"]').bounding_box(); x, y = spot['x'] + spot['width'] / 2, spot['y'] + spot['height'] / 2
            page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x, y - 20, steps=3); page.mouse.up()
            self.assertGreater(window(3)['shape'][2][1], 640); check()
            page.locator('[data-corner="0"]').focus(); page.keyboard.press('ArrowRight')
            self.assertEqual(window(3)['shape'][0], [310, 0])
            page.locator('[data-corner="0"]').focus(); page.keyboard.press('Delete')
            self.assertEqual((len(window(3)['shape']), page.evaluate('plan.windows.length')), (5, 7)); check()
            page.locator('[data-add="1"]').focus(); page.keyboard.press('Enter')
            self.assertEqual(len(window(3)['shape']), 6); check()
            page.select_option('#winShape', '')
            self.assertEqual(window(3), dict(sill=1200, head=2400))
            for style in page.evaluate('Object.keys(WINDOW_STYLES)'):
                page.select_option('#winStyle', style)
                with self.subTest(style=style): self.assertEqual(page.locator('#openingWrong').count(), 0); check()
            page.select_option('#winStyle', 'porthole'); page.select_option('[data-pane="0,0"]', 'left')
            expect(page.locator('#openingWrong')).to_contain_text('has to be a whole rectangle')
            with self.assertRaisesRegex(model.PlanError, 'has to be a whole rectangle'): check()
            page.select_option('[data-pane="0,0"]', 'fixed')
            page.evaluate("selected='doors-0';refresh()")
            page.click('#doorFrameOff'); page.fill('#doorFrameWide', '45'); page.keyboard.press('Tab')
            self.assertEqual(page.evaluate("[plan.doors[0].frame??0,plan.doors[0].frame_width??0]"), [0, 0])
            page.locator('#doorFrame').evaluate("e=>{e.value='#223344';e.dispatchEvent(new Event('change'));}")
            self.assertEqual(page.evaluate('doorTrim(plan.doors[0])'), dict(trim=dict(c='#223344'))); check()
            browser.close()
        self.assertEqual(errors, [])

    @contextmanager
    def openings_alike(self):
        """Studio, with a check that it has the same windows and doors as the build."""
        errors, root = [], Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            start, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            browser = launch(runtime)
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_default_timeout(10000)
            check = lambda: model.parse(yaml.safe_load(page.evaluate('planYaml()')), start)

            def same():
                m = check(); his = web.data(m, m.floors); mine = page.evaluate('tourData().floors[0]')
                for a, b in zip(mine['windows'], his['windows'], strict=True):
                    a, b = ({k: v for k, v in (q.get('design') or {}).items() if k not in ('moves', 'glassLines')} for q in (a, b))
                    for k in ('us', 'zs', 'ends'):
                        for x, y in zip(a.pop(k, []), b.pop(k, []), strict=True): self.assertAlmostEqual(x, y, delta=.11)
                    self.assertEqual(a, b)
                look = lambda d: [d.get(k) for k in ('relief', 'cloth', 'paint', 'trim', 'parts')] + [[bool(l['glass']) for l in d['leaves']]]
                self.assertEqual([look(d) for d in mine['doors']], json.loads(json.dumps([look(d) for d in his['doors']])))
                return m
            def show(name):
                start.write_text((root / f'examples/{name}.yaml').read_text(encoding='utf-8'), encoding='utf-8')
                editor.write(model.load(start), html); page.goto('about:blank'); page.set_content(html.read_text(encoding='utf-8'))
            yield page, show, same
            browser.close()
        self.assertEqual(errors, [])

    def test_one_style_for_all_openings(self):
        """A style for the whole plan gives the same windows and doors in Studio as in the build."""
        with self.openings_alike() as (page, show, same):
            for name in ('door-looks', 'garden-house', 'windows-and-doors', 'arches', 'roof-windows', 'window-shapes'):
                show(name)
                for style in openingstyles.STYLES:
                    page.evaluate("s=>{all.window_style={style:s,glass:'tinted'};all.door_style={color:'#59645d',relief:'louvred',frame_width:60,bars:[2,4],handle:'lever',metal:'brass'};}", style)
                    with self.subTest(plan=name, style=style): same()

    def test_choosing_a_style_for_openings(self):
        """The settings for the whole plan, a style for one window or several, and what has a look of its own goes first."""
        with self.openings_alike() as (page, show, same):
            show('styled-home')
            page.evaluate("selected='windows-0';refresh()"); page.click('#o-allLook')
            page.select_option('#osWindows', 'casement'); self.assertEqual(page.evaluate('all.window_style'), 'casement')
            m = same(); self.assertTrue(all(w.design['frame'] == '#f4f3ef' for w in m.windows))
            page.locator('#osFrame').evaluate("e=>{e.value='#223344';e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'));}")
            self.assertEqual(page.evaluate('all.window_style'), dict(style='casement', frame='#223344'))
            page.select_option('#osMade', 'walnut_veneer'); page.select_option('#osRelief', 'panels')
            m = same(); self.assertEqual({(d.finish, d.relief) for d in m.doors}, {('walnut_veneer', 'panels')})
            page.evaluate("selected='windows-0';refresh()")
            page.select_option('#winStyle', 'steel'); self.assertEqual(page.evaluate('plan.windows[0].style'), 'steel')
            self.assertEqual(same().windows[0].design['wide'], 25)
            seen = page.evaluate('designsOf(plan.windows)[0].us.length')
            page.select_option('#winDesign', 'own')                                                    # it starts from the panes that are there
            self.assertEqual((page.evaluate("[plan.windows[0].style??0,ownPanes(plan.windows[0])]"), len(same().windows[0].design['us'])), ([0, True], seen))
            page.click('#o-allLook'); page.click('#osWindowsFollow'); self.assertEqual(same().windows[0].design['frame'], '#223344')
            page.evaluate("pick(['windows-1','windows-2']);refresh()"); page.select_option('#o-style', 'louvre')
            self.assertEqual([w.get('style') for w in page.evaluate('plan.windows')][:4], [None, 'louvre', 'louvre', None]); same()
            page.evaluate("selected='doors-0';refresh()")
            page.select_option('#doorRelief', ''); page.select_option('#doorGlass', 'wood')            # flat and painted, where the others are carved walnut
            m = same(); self.assertEqual((m.doors[0].relief, m.doors[0].finish, bool(m.doors[0].color)), (None, None, True))
            page.click('#undo'); page.click('#undo'); self.assertEqual(same().doors[0].finish, 'walnut_veneer')
            page.select_option('#osReady', 'classic'); m = same()
            self.assertEqual({(d.finish, d.color, d.relief, d.parts['handle'], d.parts['metal']) for d in m.doors}, {(None, '#f1efe9', 'six', 'knob', 'brass')})
            page.select_option('#doorHandle', 'pull'); self.assertEqual(same().doors[0].parts, dict(handle='pull', metal='brass'))        # the metal is still that of the plan
            page.select_option('#doorGlass', 'frosted'); page.select_option('#doorBars', '2,5'); page.select_option('#doorBelow', '800')
            m = same(); self.assertEqual((m.doors[0].parts['bars'], m.doors[0].parts['below'], m.doors[0].look), ([2, 5], 800, 'frosted'))
            page.select_option('#doorGlass', 'wood'); self.assertNotIn('bars', same().doors[0].parts)
            page.click('#osDoorsFollow'); m = same(); self.assertEqual({d.parts['handle'] for d in m.doors}, {'knob'}); self.assertTrue(page.locator('#osDoorsFollow').is_hidden())
            page.evaluate("pick(['doors-0','doors-1']);refresh()"); page.select_option('#o-relief', 'barn'); page.select_option('#o-handle', 'pull'); page.select_option('#o-metal', 'black')
            m = same(); self.assertEqual({(d.relief, d.parts['handle'], d.parts['metal']) for d in m.doors[:2]}, {('barn', 'pull', 'black')})
            page.select_option('#o-relief', ''); page.select_option('#o-handle', 'knob'); m = same()
            self.assertEqual({(d.relief, d.parts['handle']) for d in m.doors[:2]}, {(None, 'knob')})
            page.evaluate('makeModel(true)')

    def test_curtains(self):
        """Studio hangs curtains where the build does, shows them on the plan and in the walk, and says what is wrong."""
        errors = []
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            start, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            start.write_text((Path(__file__).resolve().parents[1] / 'examples/curtains.yaml').read_text(encoding='utf-8'), encoding='utf-8')
            m = model.load(start)
            editor.write(m, html)
            browser = launch(runtime)
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8'))
            page.set_default_timeout(10000)
            same = 'k half u0 u1 top low kind drawn'.split()
            for mine, (his, _) in zip(page.evaluate('curtainsHung()'), m.curtains, strict=True):
                self.assertEqual({k: mine[k] for k in same}, {k: his[k] for k in same})
            points = page.evaluate("[...new DOMParser().parseFromString('<svg xmlns=\"http://www.w3.org/2000/svg\">'+curtainInk()+'</svg>','text/xml').querySelectorAll('path')].flatMap(p=>p.getAttribute('d').split('M').slice(1).map(l=>l.split('L').map(q=>q.split(' ').map(Number))))")
            drawn = [l for q, pose in m.curtains for l in curtains.lines(q, pose)]
            self.assertEqual([len(l) for l in points], [len(l) for l in drawn])
            for a, b in zip(points, drawn):
                for p, q in zip(a, b): self.assertLess(max(abs(p[0] - q[0]), abs(p[1] - q[1])), .2)
            lines = lambda list: [[tuple(p) for p in l] for q in list for l in q['lines']]
            for a, b in zip(lines(page.evaluate('tourData().floors[0].curtains')), lines(web.data(m, m.floors)['curtains']), strict=True):
                for p, q in zip(a, b, strict=True): self.assertLessEqual(max(abs(p[0] - q[0]), abs(p[1] - q[1])), 1)
            page.evaluate("selected='windows-0';refresh()")
            page.select_option('#curtainKind', 'drapes')
            page.locator('#curtainDrawn').evaluate("e=>{e.value=50;e.dispatchEvent(new Event('change'));}")
            page.select_option('#curtainTo', 'sill')
            self.assertEqual(page.evaluate('plan.windows[0].curtains'), dict(kind='drapes', drawn=.5, to='sill'))
            model.parse(yaml.safe_load(page.evaluate('planYaml()')), start)
            page.select_option('#curtainKind', 'sheer')
            self.assertEqual(page.evaluate('plan.windows[0].curtains'), dict(kind='sheer', to='sill'))
            page.select_option('#curtainTo', 'floor')
            self.assertEqual(page.evaluate('plan.windows[0].curtains'), 'sheer')
            page.select_option('#curtainKind', '')
            self.assertFalse(page.evaluate("'curtains' in plan.windows[0]"))
            self.assertEqual(page.evaluate('curtainsHung().length'), 3)
            self.assertEqual(page.evaluate('tourData().floors[0].curtains.length'), 3)            # a tour made in Studio has the curtains of now
            page.evaluate("selected='doors-0';refresh()")
            expect(page.locator('#curtainKind')).to_have_value('sheer')
            page.evaluate("selected='doors-1';refresh()")                        # a door of wood has none
            expect(page.locator('#curtainKind')).to_have_count(0)
            page.evaluate("plan.doors[0].slide=undefined;delete plan.doors[0].slide;plan.doors[0].glass=true;selected='doors-0';refresh()")
            expect(page.locator('#curtainWrong')).to_contain_text('opens into its curtains')
            browser.close()
        self.assertEqual(errors, [])

    def test_shower_and_wardrobe(self):
        """A shower gets its glass and its way in from the fields, and the cabinet designer starts a dressing room."""
        errors = []
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            start, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            start.write_text((Path(__file__).resolve().parents[1] / 'examples/dressing-room.yaml').read_text(encoding='utf-8'), encoding='utf-8')
            editor.write(model.load(start), html)
            browser = launch(runtime)
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8'))
            page.set_default_timeout(10000)
            page.evaluate("$('library').value='shower';$('add').click()")
            shower = lambda: page.evaluate("(({at,id,...o})=>o)(plan.items.find(i=>i.type==='shower'))")
            glass = lambda: page.evaluate("showerPlan(1400,900,current().obj).detail")
            before = glass()
            page.check('[data-glass=right]')
            page.select_option('#showerOpening', 'left')
            page.select_option('#showerMetal', 'brass')
            self.assertEqual(shower(), dict(type='shower', glass=['front', 'right'], opening='left', metal='brass'))
            self.assertNotEqual(glass(), before)
            self.assertIn(glass(), page.locator('#drawing').inner_html())       # the plan shows it at once
            model.parse(yaml.safe_load(page.evaluate('planYaml()')), start)
            page.uncheck('[data-glass=front]')
            expect(page.locator('#showerOpening')).to_have_count(0)
            page.uncheck('[data-glass=right]')
            self.assertEqual(shower(), dict(type='shower', glass='none', metal='brass'))
            page.check('[data-glass=front]')
            page.select_option('#showerMetal', 'chrome')
            self.assertEqual(shower(), dict(type='shower'))

            page.evaluate("selected='items-0';refresh()")                      # the wardrobes of the example come back as they were
            was = page.evaluate('plan.items[0]')
            page.click('#cabEdit')
            expect(page.locator('[data-base="1"]')).to_have_value('tall_unit+double_hanging')
            expect(page.locator('[data-fronts="4"]')).to_have_value('2')
            page.click('#cabApply')
            self.assertEqual(page.evaluate('plan.items[0]'), was)
            page.evaluate("$('cabNew').click()")
            page.select_option('#cabKind', 'wardrobe')
            expect(page.locator('#cabError')).to_have_text('')
            page.click('#cabApply')
            page.evaluate("$('cabNew').click()")                              # wood and stone: in the plan, in the model, and there again on the next visit
            page.fill('#cabSplash', '600')
            page.select_option('#cabMade-base', 'walnut_veneer')
            self.assertEqual(page.evaluate("['base','wall','tall','worktop','splashback','plinth'].filter(k=>$('cabMade-'+k).querySelector('[value=zellige]'))"), ['worktop', 'splashback'])
            page.select_option('#cabMade-splashback', 'zellige')
            expect(page.locator('#cab-splashback')).to_have_value(page.evaluate('DATA.photos.zellige.color'))
            page.select_option('#cabMade-splashback', '')
            page.select_option('#cabMade-worktop', 'green_marble')
            expect(page.locator('#cab-base')).to_have_value(page.evaluate('DATA.photos.walnut_veneer.color'))
            expect(page.locator('#cab-splashback')).to_have_value(page.evaluate('DATA.photos.green_marble.color'))
            page.click('#cabApply')
            made = page.evaluate('plan.items.at(-1)')
            self.assertEqual((made['finishes'], 'fronts' in made), (dict(base='walnut_veneer', worktop='green_marble'), False))
            self.assertEqual(page.evaluate("new Set(makeModel(true).children.filter(c=>c.material?.userData.cloth&&c.material.map&&c.geometry.attributes.uv).map(c=>c.material)).size"), 2)
            again = model.parse(yaml.safe_load(page.evaluate('planYaml()')), start)
            self.assertEqual(web.data(again, again.floors)['items'][-1]['cloth'], page.evaluate('sceneObjects(true).items.at(-1).cloth'))      # the build has the same
            page.click('#cabEdit')
            expect(page.locator('#cabMade-base')).to_have_value('walnut_veneer')
            page.select_option('#cabMade-base', '')
            page.click('#cabApply')
            self.assertEqual(page.evaluate('plan.items.at(-1).finishes'), dict(worktop='green_marble'))
            page.evaluate('plan.items.pop();refresh()')
            item = page.evaluate('plan.items.at(-1)')
            self.assertEqual((item['type'], [u['with'] for u in item['model']], item['under_lights']), ('cabinet', ['hanging', 'double_hanging', 'shelves', 'hanging_drawers'], True))
            model.parse(yaml.safe_load(page.evaluate('planYaml()')), start)
            browser.close()
        self.assertEqual(errors, [])

    def test_tub_and_coloured_glass(self):
        """Studio adds a bathtub, chooses its tap, its height and its glass, and offers glass for a basin that has a bowl."""
        errors = []; root = Path(__file__).resolve().parents[1]; start = root / 'examples/dressing-room.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'; editor.write(model.load(start), html)
            browser = launch(runtime); page = browser.new_page(viewport={'width': 1440, 'height': 900}); page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8')); page.set_default_timeout(10000)
            piece = lambda: page.evaluate("(({at,id,...o})=>o)(current().obj)")
            page.evaluate("$('library').value='tub';$('add').click()")
            page.select_option('#tintKind', '#b5651d'); page.select_option('#bs-metal', 'brass'); page.fill('#bs-height', '620'); page.press('#bs-height', 'Enter')
            self.assertEqual(piece(), dict(type='tub', tint='#b5651d', metal='brass', height=620)); model.parse(yaml.safe_load(page.evaluate('planYaml()')), start)
            page.evaluate("$('tintColour').value='#112233';$('tintColour').onchange()"); self.assertEqual(piece()['tint'], '#112233'); expect(page.locator('#tintKind')).to_have_value('own')
            page.select_option('#tintKind', ''); page.select_option('#bs-metal', 'chrome'); self.assertEqual(piece(), dict(type='tub', height=620)); expect(page.locator('#tintColour')).to_have_count(0)
            page.evaluate("$('library').value='basin';$('add').click();edit(()=>{const a=current().obj;a.at[2]=a.at[0]+600;})"); expect(page.locator('#tintKind')).to_have_count(0)
            page.select_option('#basinDesign', 'vanity'); page.select_option('#tintKind', '#3d6fa8'); self.assertEqual(piece()['tint'], '#3d6fa8')
            page.select_option('#basinDesign', 'washbasin'); self.assertNotIn('tint', piece())      # one piece of china has no bowl
            browser.close()
        self.assertEqual(errors, [])

    def test_basin_and_its_mirror(self):
        """Studio chooses what a basin is, and its mirror shows the room the right way up in both renderers."""
        root = Path(__file__).resolve().parents[1]
        start = root / 'projects/_starter/plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html, tour = Path(folder) / 'editor.html', Path(folder) / 'tour.html'
            editor.write(model.load(start), html)
            browser = launch(runtime, drawn=True)
            errors = []
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8'))
            page.set_default_timeout(10000)
            basin = lambda: page.evaluate("(({at,id,...o})=>o)(plan.items.find(i=>i.type==='basin'))")
            page.evaluate("selected='items-'+plan.items.findIndex(i=>i.type==='basin');refresh()")
            expect(page.locator('#basinMirror')).to_have_value('square')
            expect(page.locator('#basinLights')).to_have_count(0)
            page.select_option('#basinDesign', 'vanity')
            self.assertEqual(basin(), dict(type='basin', design='vanity'))
            expect(page.locator('#basinMirror')).to_have_value('arched')
            page.uncheck('#basinLights')
            page.select_option('#basinMirror', 'square')
            self.assertEqual(basin(), dict(type='basin', design='vanity', mirror='square', wall_lights=False))
            model.parse(yaml.safe_load(page.evaluate('planYaml()')), start)
            page.select_option('#basinDesign', 'washbasin')
            self.assertEqual(basin(), dict(type='basin'))
            page.close()

            # a green floor and a red ceiling: a mirror that is upside down shows them the other way round
            room = dict(name='Bath', ceiling=2700, outline=[[0, 0], [4000, 0], [4000, 4000], [0, 4000]], palette=dict(floor='#00ff00', ceil='#ff0000', tile='#00ff00'),
                        walls=[[0, 0, 4000, 150], [0, 150, 150, 4000], [3850, 150, 4000, 4000], [150, 3850, 3850, 4000]],
                        rooms=[dict(name='Bath', rects=[[150, 150, 3850, 3850]], stand=[2000, 1200], look=[2000, 150])],
                        items=[dict(type='basin', at=[1400, 150, 2600, 600])])
            web.write(model.parse(room, Path(folder) / 'plan.yaml'), tour)
            for renderer in ('webgl', 'webgpu'):
                with self.subTest(renderer=renderer):
                    page = browser.new_page(viewport=dict(width=900, height=800))
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.goto(tour.as_uri() + f'?renderer={renderer}')
                    page.evaluate('window.tourReady')
                    self.assertEqual(page.evaluate('__view.mirrors()'), 0)      # plain in the overview
                    page.evaluate('__view.stand(2000,1300);__view.face(2000,150,0)')
                    page.click('#bMap')                                         # the map would cover the floor in the mirror
                    page.wait_for_function('__view.mirrors()===1')
                    page.wait_for_timeout(500)
                    shot = Image.open(io.BytesIO(page.locator('#c').screenshot())).convert('RGB')
                    # how much greener than red each row is, down the middle of the mirror
                    rows = [sum(shot.getpixel((x, y))[1] - shot.getpixel((x, y))[0] for x in range(shot.width // 2 - 15, shot.width // 2 + 15)) / 30 for y in range(shot.height)]
                    self.assertGreater(rows.index(max(rows[:shot.height * 7 // 8])), rows.index(min(rows[:shot.height * 7 // 8])))
                    page.evaluate('__view.face(2000,3800,0)')
                    page.wait_for_function('__view.mirrors()===0')              # behind the visitor
                    page.close()
            self.assertEqual(errors, [])
            browser.close()

    def test_low_walls_in_the_picture(self):
        """Low walls take as much out of the picture with the node renderer as with the WebGL one. It once cut nothing where a browser has WebGPU and no adapter for it."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html, errors, cut = Path(folder) / 'tour.html', [], {}
            web.write(model.load(root / 'projects/_starter/plan.yaml'), html)
            browser = launch(runtime, drawn=True)
            for renderer in ('webgl', 'webgpu'):
                page = browser.new_page(viewport=dict(width=1100, height=760))
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(html.as_uri() + f'?renderer={renderer}')
                page.evaluate('window.tourReady')

                def picture():
                    """The 3D view in grey, once the note about the switch is gone and the picture stands still."""
                    expect(page.locator('#say')).to_have_text('')
                    last = None
                    for _ in range(40):
                        page.wait_for_timeout(250)
                        shot = page.locator('#c').screenshot()
                        if shot == last: break
                        last = shot
                    return Image.open(io.BytesIO(last)).convert('L').tobytes()
                differs = lambda a, b: sum(abs(x - y) > 24 for x, y in zip(a, b)) / len(a)   # the share of the picture that is not the same
                high = picture()
                page.check('#tLow')
                cut[renderer] = differs(high, picture())
                page.uncheck('#tLow')
                self.assertLess(differs(high, picture()), .01, renderer)                    # and the walls come back
                page.close()
            self.assertGreater(cut['webgl'], .03, cut)
            self.assertGreater(cut['webgpu'], cut['webgl'] * .7, cut)
            self.assertEqual(errors, [])
            browser.close()

    def test_tour_controls(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'tour.html'
            web.write(model.load(root / 'projects/_starter/plan.yaml'), html)
            browser = launch(runtime, drawn=True)
            errors = []

            def show(**how):
                page = browser.new_page(**how)
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(html.as_uri())
                page.evaluate('window.tourReady')
                return page
            page = show(viewport=dict(width=1100, height=760))
            unnamed = page.evaluate("[...document.querySelectorAll('button, input, select, summary')].filter(e => !e.hidden && !e.getAttribute('aria-label') && !e.textContent.trim() && !e.closest('label')).map(e => e.id)")
            self.assertEqual(unnamed, [])                  # an icon says what it does
            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 1100)
            pins = page.locator('.pin:visible')
            self.assertGreater(pins.count(), 0)
            page.uncheck('#tLab')
            expect(pins).to_have_count(0)
            page.focus('#tLab')
            page.keyboard.press('Space')
            expect(page.locator('#tLab')).to_be_checked()
            page.click('#mWalk')
            expect(page.locator('#tDim')).to_be_hidden()   # nothing to see of it inside
            page.click('#bMap')
            expect(page.locator('#map')).to_be_hidden()
            expect(page.locator('#where')).to_be_visible()
            page.reload()                                  # the choice is kept
            page.evaluate('window.tourReady')
            page.click('#mWalk')
            expect(page.locator('#map')).to_be_hidden()
            page.click('#bMap')
            expect(page.locator('#map')).to_be_visible()
            page.close()
            for width in (320, 390):
                phone = show(viewport=dict(width=width, height=700), has_touch=True, is_mobile=True)
                self.assertLessEqual(phone.evaluate('document.documentElement.scrollWidth'), width)
                boxes = [b.bounding_box() for b in phone.locator('footer .ib, #room').all() if b.is_visible()]
                self.assertTrue(all(b['x'] >= 0 and b['x'] + b['width'] <= width for b in boxes))
                for i, a in enumerate(boxes):
                    for b in boxes[i + 1:]:
                        self.assertTrue(a['x'] + a['width'] <= b['x'] + 1 or b['x'] + b['width'] <= a['x'] + 1 or a['y'] + a['height'] <= b['y'] + 1 or b['y'] + b['height'] <= a['y'] + 1, (a, b))
                phone.tap('#tLow')
                expect(phone.locator('#say')).to_have_text('Low walls on')
                expect(phone.locator('#say')).to_have_text('')
                phone.close()
            self.assertEqual(errors, [])
            browser.close()

    @contextmanager
    def tour_of(self, plan, query='?renderer=webgl', script=None, inner=None, long=None):
        """The tour of a plan, open in a browser. Nothing in it may fail. long: from how many ms for one picture it prepares everything before it shows, 0 for a computer without a graphics card."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html, errors = Path(folder) / 'tour.html', []
            web.write(plan, html)
            if inner: text = html.read_text(encoding='utf-8'); self.assertEqual(text.count('window.__view = {'), 1); html.write_text(text.replace('window.__view = {', 'window.__view = { ' + inner), encoding='utf-8')
            if long is not None: text = html.read_text(encoding='utf-8'); self.assertEqual(text.count('byHand() ? 0 : 250'), 1); html.write_text(text.replace('byHand() ? 0 : 250', f'false ? 0 : {long}'), encoding='utf-8')
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=900, height=600))
            page.set_default_timeout(20000)
            page.on('pageerror', lambda error: errors.append(str(error)))
            if script: page.add_init_script(script)
            page.goto(html.as_uri() + query)
            page.wait_for_function("window.__kit && document.getElementById('say').hidden", timeout=90000)      # a computer without a graphics card draws the first picture slowly
            page.evaluate('window.tourReady')      # the first view shows before the walk is ready
            yield page
            self.assertEqual(errors, [])
            browser.close()

    def test_lighter_plants_far_away(self):
        """Who walks sees plants that are far away with fewer and wider leaves, and whole again from near by, in every other view and in their shadows."""
        plan = model.load(Path(__file__).resolve().parents[1] / 'examples/garden-house.yaml'); plan.environment = dict(reflections=True, glass='clear')
        with self.tour_of(plan, inner='plants, leafy, fewer: fewerLeaves, far: farPlants, T: THREE, cam, draw: () => draw(), rend,') as page:
            self.assertGreater(page.evaluate('__view.leafy.length'), 0); self.assertEqual(page.evaluate('__view.plants.count()'), 0)
            got = page.evaluate("""() => { const { T, fewer, far } = __view, P = [], I = []; for (let i = 0; i < 1000; i++) { const x = i % 40, y = i / 40 | 0, n = P.length / 3; P.push(x, y, 0, x + .1, y, 0, x + .1, y + .8, 0, x, y + .8, 0); I.push(n, n + 1, n + 2, n, n + 2, n + 3); }
              const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setIndex(I); const half = fewer(T, g, 2), p = half.attributes.position, box = new T.BoxGeometry(1, 1, 1, 20, 20, 20);
              const area = q => { let s = 0; const ix = q.index.array, v = [0, 1, 2].map(() => new T.Vector3()); for (let i = 0; i < ix.length; i += 3) { v.forEach((w, k) => w.fromBufferAttribute(q.attributes.position, ix[i + k])); s += v[1].clone().sub(v[0]).cross(v[2].clone().sub(v[0])).length() / 2; } return s; };
              const m = new T.Mesh(g, new T.MeshStandardMaterial()), one = new T.Mesh(g, m.material); new T.Scene().add(m, one); const all = far(T, [m, one]), ahead = [all.next(), all.next(), all.next()], steps = [], r = 24; for (const d of [5, 17, 15, 13, 36, 34, 17]) { all.look(new T.Vector3(20, 12, d + r)); steps.push(g.index.count / m.geometry.index.count); }
              const shared = m.geometry === one.geometry; all.look(null); return { part: half.index.count / g.index.count, area: area(half) / area(g), solid: fewer(T, box, 2), steps, ahead, shared, whole: m.geometry === g }; }""")
            self.assertEqual([got[k] for k in ('part', 'solid', 'shared', 'whole')], [.5, None, True, True]); self.assertTrue(.8 < got['area'] < 1.2, got); self.assertEqual(got['steps'], [1, 2, 2, 1, 4, 4, 2]); self.assertEqual(got['ahead'], [True, True, False])
            page.evaluate("() => { __view.leafy.forEach(m => { m.position.x += 60; m.matrix.elements[12] += 60; }); }")        # before the walk, which keeps where each plant stands
            page.click('[data-m=walk]', timeout=30000)
            page.evaluate("() => { __view.plants.look(null); __view.draw(); for (let i = 0; i < 80; i++) __view.plants.look(__view.cam.position); }")        # one picture only: each takes long without a graphics card
            self.assertGreater(page.evaluate('__view.plants.count()'), 0)
            page.click('[data-m=over]'); page.evaluate('__view.draw()'); self.assertEqual(page.evaluate('__view.plants.count()'), 0)

    def test_the_bar_of_a_shower_stays_off_its_window(self):
        """The bar that holds the glass of a walk-in shower goes to the wall the glass starts from, and not to the one at the back, where a window can be."""
        for way in ('left', 'right'):
            plan = dict(name='Home', ceiling=2700, outline=[[0, 0], [3300, 0], [3300, 3300], [0, 3300]], walls=[[0, 0, 3300, 150], [0, 3150, 3300, 3300], [0, 150, 150, 3150], [3150, 150, 3300, 3150]],
                        windows=[dict(at=[800, 0, 2600, 150], sill=1000, head=2400)], rooms=[dict(name='Bathroom', rects=[[150, 150, 3150, 3150]])], start=dict(at=[1600, 2700], look=[1600, 500]),
                        items=[dict(type='shower', at=[150, 150, 3150, 1150], face='down', metal='brass', **(dict(opening='left') if way == 'left' else {}))])
            with self.subTest(way=way), self.tour_of(model.parse(plan, Path('plan.yaml')), inner='scene, T: THREE,') as page:
                met = page.evaluate("""() => { const { scene, T } = __view, r = new T.Raycaster(), out = {}; scene.updateMatrixWorld(true); const all = []; scene.traverse(m => { if (m.isMesh) all.push(m); });
                  for (const [n, d] of [['back', .5], ['front', 1]]) { out[n] = 0; for (const s of [1, -1]) { r.set(new T.Vector3(1.65, 2.04, d), new T.Vector3(s, 0, 0)); r.far = 1.4; out[n] += r.intersectObjects(all, false).length; } } return out; }""")
                self.assertEqual(met['back'], 0); self.assertGreater(met['front'], 0)

    def test_the_plan_while_loading(self):
        """The floor plan of the building is there while the tour loads, and gone with its message when the tour is ready."""
        seen = """new MutationObserver(() => { const q = document.querySelector('#opening'); if (q?.querySelector('.run path')) (window.__seen ||= { d: q.querySelector('path').getAttribute('d'), say: document.getElementById('say').textContent, run: getComputedStyle(q.querySelector('.run')).animationName }); }).observe(document, { childList: true, subtree: true });"""
        plan = model.load(Path(__file__).resolve().parents[1] / 'examples/garden-house.yaml')
        with self.tour_of(plan, script=seen) as page:
            got = page.evaluate('__seen'); self.assertRegex(got['d'], r'^M-?\d+ -?\d+L.*Z$'); self.assertEqual([got['say'], got['run']], ['Loading the 3D model', 'run']); expect(page.locator('#opening')).to_have_count(0)

    def test_the_first_view_comes_before_the_walk_is_ready(self):
        """A tour shows its first view before it has made ready for a walk. Someone who walks at once sees the floor plan until it is, and can turn back. Water mirrors the day, also when night
        was chosen meanwhile, and nothing moves or changes its view while the tour makes ready."""
        early = """window.__order = []; new MutationObserver(() => { const q = document.getElementById('opening'), now = !q || q.classList.contains('done'); if (now !== (__order.at(-1) ?? false)) __order.push(now);
            if (now && window.tourReady && !window.__first) { window.__first = true; tourReady.then(() => { window.__ready = true; }); window.__then?.(); } }).observe(document, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
          window.__then = () => { window.__soon = !window.__ready; const press = m => document.querySelector(`[data-m=${m}]`).click(), frame = () => new Promise(requestAnimationFrame), at = () => [document.querySelector('[data-m][aria-pressed=true]').dataset.m, !document.getElementById('opening').classList.contains('done'), document.getElementById('say').textContent];
            window.__told = (async () => { const all = []; await frame(); all.push(at()); press('walk'); await frame(); await frame(); all.push(at()); press('over'); await frame(); await frame(); all.push(at()); press('walk'); return all; })(); };"""
        plan = model.load(Path(__file__).resolve().parents[1] / 'examples/garden-house.yaml')
        with self.tour_of(plan, script=early, inner='mode: () => mode, walkable: () => walkable,', long=1e9) as page:
            self.assertTrue(page.evaluate('__soon')); first, walking, back = page.evaluate('__told'); self.assertEqual(first[:2], ['over', False]); self.assertEqual(walking, ['walk', True, 'Loading the 3D model']); self.assertEqual(back, ['over', False, ''])
            self.assertEqual(page.evaluate('[__view.mode(), __view.walkable(), __order.at(-1)]'), ['walk', True, True]); expect(page.locator('#say')).to_contain_text('Drag to look around'); expect(page.locator('#opening')).to_have_count(0)

    def test_a_slow_computer_prepares_everything_first(self):
        """Where one picture takes long, as without a graphics card, the plan stays until the whole tour is ready. Then the page answers at once."""
        seen = """window.__early = 0; new MutationObserver(() => { const q = document.getElementById('opening'); if (q?.classList.contains('done') && !window.__view.walkable()) __early++; }).observe(document, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });"""
        plan = model.load(Path(__file__).resolve().parents[1] / 'examples/garden-house.yaml')
        for long in (0, .0001):
          with self.subTest(long=long), self.tour_of(plan, script=seen, inner='walkable: () => walkable, mode: () => mode,', long=long) as page:
            self.assertEqual(page.evaluate('[__early, __view.walkable(), __view.mode()]'), [0, True, 'over']); page.click('[data-m=walk]', timeout=30000); expect(page.locator('#say')).to_contain_text('Drag to look around')

    def test_a_first_visit_and_its_reflections(self):
        """The graphics programs are made side by side, a group for each view, and not one for each thing that is drawn. Everything that is lit has a direction, or one lamp turns all
        reflections black, and water keeps its own picture of what is around it."""
        count = """{ const G = WebGL2RenderingContext.prototype, q = window.__made = { all: 0, run: 0, groups: [] };
          const link = G.linkProgram; G.linkProgram = function (p) { q.all++; q.run++; return link.call(this, p); };
          for (const k of ['drawElements', 'drawArrays']) { const draw = G[k]; G[k] = function (...a) { if (q.run) q.groups.push(q.run); q.run = 0; return draw.apply(this, a); }; } }"""
        plan = model.load(Path(__file__).resolve().parents[1] / 'examples/garden-house.yaml'); plan.environment = dict(reflections=True, glass='clear')
        with self.tour_of(plan, script=count, inner='scene, rooms: ROOMS,') as page:
            made = page.evaluate('__made'); self.assertGreater(sum(n for n in made['groups'] if n > 2), made['all'] * .6, made)
            self.assertEqual(page.evaluate("() => { const bad = []; __view.scene.traverse(m => { if (m.isMesh && m.material.isMeshStandardMaterial && !m.geometry.attributes.normal) bad.push(m.name || m.material.type); }); return bad; }"), [])
            water = "() => { let m; __view.scene.traverse(q => { if (q.material?.userData.water) m = q.material; }); return m.envMap?.uuid; }"
            before = page.evaluate(water); self.assertTrue(before); page.click('[data-m=walk]', timeout=30000)
            shown = "() => { let n = 0; __view.scene.traverse(q => { if (q.material?.userData.room) n++; }); return n > 0; }"
            page.wait_for_function(shown, timeout=60000); self.assertEqual(page.evaluate(water), before)
            page.evaluate("() => { const i = __view.rooms.findIndex(r => r.out); __kit.enter(i); }"); page.wait_for_timeout(1500); self.assertEqual(page.evaluate(water), before)
            page.select_option('#quality', 'fast'); page.wait_for_timeout(500)      # a pool without its mirror looks empty
            self.assertEqual(page.evaluate("() => { const seen = []; __view.scene.traverse(q => { if (q.material?.userData.water) seen.push(q.visible); }); return seen.every(Boolean) && seen.length > 0; }"), True)

    def test_walls_hide_what_stands_behind_them(self):
        """What a tour leaves out of a picture does not show, with doors shut and open: the picture is the same as when all is drawn, and so are its shadows."""
        inner = """rooms: ROOMS, rend, draw: () => draw(), sight, plants, scene, nodes: () => nodes ? daylight.sun.shadow.autoUpdate : null, doorsTo: o => { for (const q of DOORS.doors) if (q.d.lift === undefined) { q.t = o ? .999 : .001; q.to = o; } DOORS.step(.1, F, null); redraw(true); draw(); },"""
        look = """async () => { const v = __view, f = () => new Promise(requestAnimationFrame), cv = v.canvas(), size = [cv.width >> 1, cv.height >> 1], c = Object.assign(document.createElement('canvas'), { width: size[0], height: size[1] }), g = c.getContext('2d', { willReadFrequently: true }), without = v.sight.without;
          const shot = async () => { v.draw(); g.drawImage(cv, 0, 0, ...size); return g.getImageData(0, 0, ...size).data; }; let left = 0, saved = 0, most = 0, views = 0, where = ''; while (v.plants.next()); /* or a plant far away changes between two pictures */
          for (const [n, r] of v.rooms.entries()) { const open = n % 2; if (!r.spot || n > 7) continue; if (v.floor().i !== r.f.i) v.setFloor(r.f.i); v.doorsTo(open); v.stand(...r.spot);
            for (let i = 0; i < 2; i++) { v.face(r.spot[0] + 3000 * Math.cos(i * 2.1 + open), r.spot[1] + 3000 * Math.sin(i * 2.1 + open)); await f(); await f(); await shot(); const calls = () => v.rend.info.render.triangles, a = await shot(), few = calls(); left += v.behind().length;
              v.sight.without = (list, show) => show(); const b = await shot(); saved += calls() - few; v.sight.without = without; views++;
              let n = 0; for (let k = 0; k < a.length; k += 4) if (Math.abs(a[k] - b[k]) + Math.abs(a[k + 1] - b[k + 1]) + Math.abs(a[k + 2] - b[k + 2]) > 24) n++; if (n > most) { most = n; where = [r.name, open, i].join(' '); } } }
          return { saved: saved / views, left: left / views, most: most / size[0] / size[1], where, views, again: v.nodes() }; }"""
        with sync_playwright() as runtime, tempfile.TemporaryDirectory() as folder:
            browser = launch(runtime, drawn=True)
            for plan, query in (('examples/garden-house.yaml', '?renderer=webgpu'), ('tests/projects/reef-house/plan.yaml', '?renderer=webgl')):
                with self.subTest(plan=plan, query=query):
                    html, errors = Path(folder) / 'tour.html', []; web.write(model.load(Path(__file__).resolve().parents[1] / plan), html)
                    text = html.read_text(encoding='utf-8'); self.assertEqual(text.count('window.__view = {'), 1); html.write_text(text.replace('window.__view = {', 'window.__view = { ' + inner), encoding='utf-8')
                    page = browser.new_page(viewport=dict(width=480, height=320)); page.set_default_timeout(60000); page.on('pageerror', lambda error: errors.append(str(error)))
                    page.goto(html.as_uri() + query); page.wait_for_function("window.__kit && document.getElementById('say').hidden"); page.evaluate('window.tourReady'); page.click('[data-m=walk]'); page.evaluate("const q = document.getElementById('quality'); q.value = 'high'; q.dispatchEvent(new Event('change'))")        # auto may change how sharp it is between two pictures
                    got = page.evaluate(look); page.close()
                    self.assertEqual(errors, []); self.assertGreater(got['left'], 5); self.assertGreater(got['saved'], 1000, got); self.assertLess(got['most'], .0005, got)            # a hair of light beside a shut door is all that may differ
                    self.assertIsNot(got['again'], True)            # shadows are drawn when something moved, not for every picture
            browser.close()

    def test_the_tour_in_other_languages(self):
        """The visitor chooses, the page turns round for Arabic and Dhivehi, and English comes back as it was."""
        plan = model.load(plans.of('lagoon-apartment'))
        read = "()=>[document.documentElement.dir,document.getElementById('mWalk').textContent,document.querySelector('.pin').textContent,document.getElementById('bMeas').getAttribute('aria-label'),document.querySelector('details li').textContent,document.title,document.querySelector('h1').textContent,document.querySelector('hgroup p').textContent]"
        with self.tour_of(plan) as page:
            english = page.evaluate(read)
            self.assertEqual(english[1:4], ['Walk inside', page.evaluate('PLAN.floors[0].rooms[0].name'), 'Measure'])
            self.assertEqual(english[5:7], [f'{plan.name} interactive plan', plan.name])
            for code, way in (('ar', 'rtl'), ('dv', 'rtl'), ('de', 'ltr'), ('zh', 'ltr')):
                page.select_option('#language', code)
                now, names = page.evaluate(read), languages.read(code)
                self.assertEqual(now[:4], [way, names['tour']['Walk inside'], names['names'][english[2]], names['tour']['Measure']])
                self.assertEqual(now[4], names['tour'][english[4]])
                self.assertEqual(now[6], plan.name)                     # nobody translates the name of a project
                self.assertIn(plan.name, now[5])
            page.reload(); page.wait_for_function("window.__kit && document.getElementById('say').hidden", timeout=90000); page.evaluate('window.tourReady')
            self.assertEqual(page.evaluate('document.documentElement.lang'), 'zh')      # remembered
            page.select_option('#language', 'en')
            self.assertEqual(page.evaluate(read), ['ltr', *english[1:]])
            self.assertEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)

    def test_the_names_of_rooms_stay_on_a_phone_in_every_language(self):
        """A name is as wide as its script makes it. It is neither cut off at the edge nor on top of another one."""
        plan = model.load(plans.of('lagoon-apartment'))
        with self.tour_of(plan) as page:
            page.set_viewport_size(dict(width=390, height=820)); page.wait_for_timeout(500)
            for code in ('en', *languages.CODES):
                page.select_option('#language', code); page.evaluate('new Promise(done => { let n = 4; const next = () => n-- ? requestAnimationFrame(next) : done(); next(); })')     # the names are placed when the picture is drawn, however slow the computer
                boxes = page.evaluate("[...document.querySelectorAll('.pin')].filter(e=>!e.hidden).map(e=>{const q=e.getBoundingClientRect();return [e.textContent,q.left,q.right,q.top,q.bottom]})")
                self.assertGreater(len(boxes), 5, code)
                for i, (name, left, right, top, bottom) in enumerate(boxes):
                    self.assertGreaterEqual(left, 0, (code, name)); self.assertLessEqual(right, 390, (code, name))
                    for other, a, b, c, d in boxes[:i]:
                        self.assertFalse(left < b - 1 and right > a + 1 and top < d - 1 and bottom > c + 1, (code, name, other))
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 390, code)

    def test_the_packet_in_other_languages(self):
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            file = Path(folder) / 'packet.html'
            file.write_bytes(packet.studio_page(model.load(Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml')))
            browser = launch(runtime, drawn=True)
            page, errors = browser.new_page(viewport=dict(width=390, height=800)), []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(file.as_uri()); page.click('[data-page=furniture]')
            sizes = page.locator('#inventory .line').all_text_contents()
            page.select_option('#language', 'ar')
            self.assertEqual(page.locator('#furniture h2').text_content(), languages.read('ar')['packet']['Furniture'])
            now = page.locator('#inventory .line').all_text_contents()
            self.assertEqual(len(now), len(sizes))
            self.assertTrue(all('\u2068' in q for q in now))            # a size keeps its order in a text from right to left
            page.click('[data-page=live]')                               # the tour inside follows, also when the language changes later
            inside = "document.querySelector('iframe').contentWindow"
            page.wait_for_function(f"{inside}.__kit&&{inside}.document.documentElement.lang==='ar'", timeout=60000)
            page.click('#back'); page.select_option('#language', 'fr')
            page.wait_for_function(f"{inside}.document.documentElement.lang==='fr'&&{inside}.document.getElementById('language').value==='fr'", timeout=30000)
            page.select_option('#language', 'ar')
            page.click('[data-page=review]'); page.fill('#message', 'a wider door'); page.click('#add'); page.fill('#name', 'Sam'); page.click('#changes')
            self.assertIn('Sam', page.locator('#status').text_content())
            with page.expect_download() as got: page.click('#download')
            back = got.value.path().read_text(encoding='utf-8')
            self.assertIn('<html lang="en">', back)                      # the one who gets it reads it in their own language
            self.assertIn('a wider door', back)
            self.assertEqual(errors, [])
            browser.close()

    def test_the_bars_on_a_phone(self):
        """The name of the floor can be read, the sign of DraftTour is there, and so is what the button of the menu says."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as p:
            browser, html = launch(p), Path(folder) / 'editor.html'
            editor.write(model.load(root / 'tests/projects/reef-house/plan.yaml'), html)
            wide = lambda at: page.locator(at).bounding_box()['width']
            line = lambda *ids: {round(page.locator(at).bounding_box()['y'] / 10) for at in ids}
            for dark in ('light', 'dark'):
                page = browser.new_context(viewport=dict(width=390, height=844), has_touch=True, is_mobile=True, color_scheme=dark).new_page()
                page.goto(html.as_uri())
                self.assertGreater(wide('#floor'), 200)
                self.assertEqual(len(line('#floor', '#undo', '#redo')), 1)
                self.assertGreater(page.locator('#plan').bounding_box()['y'], page.locator('#floor').bounding_box()['y'] + 30)
                self.assertEqual(round(wide('header .logo')), 26)
                self.assertEqual(len(line('#importFile', '#exportMenu', '#generateTour')), 1)
                # on a small screen the plan and the model are exported from one menu
                expect(page.locator('#export')).to_be_hidden()
                page.tap('#exportMenu')
                for kind in ('#export', '#exportModel'): expect(page.locator(kind)).to_be_visible()
                self.assertGreaterEqual(page.locator('#export').bounding_box()['height'], 44)
                self.assertGreaterEqual(page.locator('#exportActions').bounding_box()['x'], 0)
                page.keyboard.press('Escape')
                expect(page.locator('#export')).to_be_hidden()
                ink, paper = page.evaluate("""(()=>{const s=getComputedStyle(document.querySelector('#exportMenu')),d=document.createElement('canvas').getContext('2d',{willReadFrequently:true}),
                    light=c=>{d.fillStyle=c;d.fillRect(0,0,1,1);const [r,g,b]=d.getImageData(0,0,1,1).data;return .2126*r+.7152*g+.0722*b;};return [light(s.color),light(s.backgroundColor)];})()""")
                self.assertGreater(abs(ink - paper), 120)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                page.evaluate("for(const i of ['home','save','saveAs'])document.getElementById(i).hidden=false")      # as in Studio
                expect(page.locator('header .logo')).to_be_hidden()
                self.assertEqual(len(line('#importFile', '#save', '#exportMenu', '#generateTour')), 1)
            browser.close()

    def test_a_turned_phone_shows_the_whole_plan(self):
        """Turned from wide to upright and back, the tour shows as much as before, also after zooming in."""
        with self.tour_of(model.load(Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml')) as page:
            # How far the corners of the plan reach from the middle of the picture: 1 is its edge.
            reach = lambda: page.evaluate("""async()=>{
                const far=()=>{const b=document.getElementById('c').getBoundingClientRect();return Math.max(...PLAN.floors[0].outline.map(([x,y])=>{const p=__view.proj(x,y);return Math.max(Math.abs(p[0]/b.width*2-1),Math.abs(p[1]/b.height*2-1));}));};
                for(let was=far(),same=0,n=0;same<8&&n<400;n++){await new Promise(requestAnimationFrame);const now=far();same=Math.abs(now-was)<1e-6?same+1:0;was=now;}      // until the view stands still
                return far();}""")
            def turn(w, h):
                page.set_viewport_size(dict(width=w, height=h)); page.wait_for_function('w=>Math.abs(document.getElementById("c").getBoundingClientRect().width-w)<w*.5', arg=w)
                return reach()
            for button in (None, '#mPlan'):
                if button: page.click(button)
                wide = turn(844, 390); self.assertLess(wide, 1)
                self.assertLess(turn(390, 844), 1)
                self.assertAlmostEqual(turn(844, 390), wide, 2)
            box = page.locator('#c').bounding_box(); page.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
            page.mouse.wheel(0, -300); near = reach(); self.assertGreater(near, wide * 1.1)
            turn(390, 844); self.assertAlmostEqual(turn(844, 390), near, 2)          # a closer look stays one

    def test_tour_with_many_dimensions(self):
        """Every label is on a picture that any graphics card takes."""
        src = Path(__file__).resolve().parents[1] / 'examples/room.yaml'
        shell = [[0, 0], [8000, 0], [8000, 6000], [0, 6000]]
        walls = [[0, 0, 8000, 150], [0, 5850, 8000, 6000], [0, 150, 150, 5850], [7850, 150, 8000, 5850]]
        room = lambda n: dict(outline=shell, rooms=[dict(name=n, rects=[[150, 150, 7850, 5850]])])
        dims = dict(name='Dimensions', walls=walls, **room('Room'), dimensions=[dict(across=[0, 8000], mm=8000, line=-300 - 100 * i) for i in range(140)])
        script = """{const make=document.createElement;window.sheets=[];document.createElement=function(...a){const e=make.apply(this,a);if(a[0]==='canvas')sheets.push(e);return e};
            const put=CanvasRenderingContext2D.prototype.fillText;window.labels=[];CanvasRenderingContext2D.prototype.fillText=function(t,x,y){const p=new DOMPoint(x,y).matrixTransform(this.getTransform());labels.push([this.canvas.width,this.canvas.height,p.x,p.y]);return put.call(this,t,x,y)}}"""
        with self.tour_of(model.parse(dims, src), script=script) as page:
            self.assertLessEqual(page.evaluate('Math.max(...sheets.flatMap(c=>[c.width,c.height]))'), 4096)
            labels = page.evaluate('labels.filter(q=>q[0]>=1024)')
            self.assertGreaterEqual(len({(x, y) for _, _, x, y in labels}), 280)
            self.assertTrue(all(0 < x < w and 0 < y < h for w, h, x, y in labels))

    def test_the_graphics_card_comes_back(self):
        """The tour is then as bright as before."""
        starter = model.load(Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml')
        light = """()=>new Promise(ok=>{__view.stand(...PLAN.start.at);requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(()=>{
            const c=document.createElement('canvas');c.width=c.height=16;const g=c.getContext('2d');__view.roomPhoto(0).then(src=>{const i=new Image();i.onload=()=>{g.drawImage(i,0,0,16,16);ok(g.getImageData(0,0,16,16).data.reduce((a,b)=>a+b)/1024)};i.src=src})})))})"""
        with self.tour_of(starter) as page:
            before = page.evaluate(light)
            page.evaluate("window.card=__view.canvas().getContext('webgl2').getExtension('WEBGL_lose_context');card.loseContext()")
            expect(page.locator('#say')).to_contain_text('Waiting for it')
            page.evaluate('card.restoreContext()')
            expect(page.locator('#say')).to_be_hidden()
            self.assertAlmostEqual(page.evaluate(light), before, delta=2)

    def test_the_graphics_card_is_lost_and_a_door_from_the_keyboard(self):
        """The tour offers to load again, and opens at the same place. There the E key opens a door."""
        starter = model.load(Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml')
        with self.tour_of(starter, '') as page:
            page.click('#mWalk')
            page.evaluate("()=>{__view.stand(4300,3400);__view.face(6000,3400)}")
            place = page.evaluate('__kit.at()')
            page.evaluate("__view.canvas().getContext('webgl2').getExtension('WEBGL_lose_context').loseContext()")
            page.click('#again')
            page.wait_for_function("!document.body.classList.contains('dead') && window.__kit && document.getElementById('say').textContent.startsWith('Drag')")
            self.assertEqual((page.evaluate('__view.mode()'), page.evaluate('__kit.at()')), ('walk', place))
            # a door opens and closes from the keyboard
            page.evaluate("""()=>{const d=PLAN.floors[0].doors.find(d=>d.leaves.length&&!d.pose),[a,b,c,e]=d.hole,x=(a+c)/2,y=(b+e)/2;__view.stand(...(d.v?[x-900,y]:[x,y-900]));__view.face(x,y)}""")
            start = page.evaluate('__kit.at()')
            page.keyboard.down('w')
            expect(page.locator('#say')).to_have_text('Tap the door or press E to open it.', timeout=20000)
            page.keyboard.press('e')
            page.wait_for_function('([x,y])=>Math.hypot(__kit.at()[0]-x,__kit.at()[1]-y)>1100', arg=start)      # through the opening
            page.keyboard.up('w')

    def test_nothing_pressed_in_a_lift_leaves_the_visitor_in_a_wall(self):
        src = Path(__file__).resolve().parents[1] / 'examples/room.yaml'
        shell = [[0, 0], [8000, 0], [8000, 6000], [0, 6000]]
        walls = [[0, 0, 8000, 150], [0, 5850, 8000, 6000], [0, 150, 150, 5850], [7850, 150, 8000, 5850]]
        room = lambda n: dict(outline=shell, rooms=[dict(name=n, rects=[[150, 150, 7850, 5850]])])
        tower = dict(name='Tower', start=dict(at=[2000, 3000]), floors=[
            dict(name='Low', **room('Low room'), walls=walls, lifts=[dict(at=[6000, 2000, 7800, 3700], door='left')]),
            dict(name='High', **room('High room'), walls=walls + [[3000, 150, 5000, 5000]])])
        with self.tour_of(model.parse(tower, src)) as page:
            page.click('#mWalk')
            ride = """()=>{const l=PLAN.floors[0].lifts[0];__view.stand(...l.inside);__view.face(...l.front)}"""
            def go():
                page.evaluate(ride)
                page.click('#lift button:has-text("High")')
                page.wait_for_function("/Going up/.test(document.getElementById('say').textContent)")
            go()
            page.evaluate("()=>{const m=document.getElementById('map'),p=new DOMPoint(4000,2000).matrixTransform(m.getScreenCTM());m.dispatchEvent(new MouseEvent('click',{clientX:p.x,clientY:p.y,bubbles:true}))}")
            page.wait_for_timeout(2500)
            self.assertEqual(page.evaluate('[__kit.floor(),__kit.free()]'), [0, True])
            go()
            page.evaluate("()=>{__view.face(4000,3000,-.5)}")
            self.assertEqual(page.evaluate('document.elementFromPoint(450,250).id'), 'c')
            page.mouse.click(450, 250)
            page.wait_for_function('__kit.floor()===1')
            for _ in range(30):
                page.wait_for_timeout(80)
                self.assertTrue(page.evaluate('__kit.free()'))

    def test_low_walls(self):
        """Low walls lowers the walls of the tour and leaves the furniture, the window and the curtains as tall as they are, with either way of drawing."""
        from test_low_walls import ROOM
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'tour.html'
            web.write(model.parse(ROOM, root / 'examples/room.yaml'), html)
            browser = launch(runtime, drawn=True)
            for query in ('?renderer=webgl', '?renderer=webgpu'):
                with self.subTest(query=query):
                    errors = []
                    page = browser.new_page(viewport=dict(width=1100, height=760))
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.goto(html.as_uri() + query)
                    page.evaluate('window.tourReady')
                    page.wait_for_function('!!window.__kit')
                    whole = page.evaluate('__kit.lowered()')
                    self.assertEqual((whole['at'], whole['lowered']), ([], 0))
                    page.check('#tLow')
                    low = page.evaluate('__kit.lowered()')
                    self.assertEqual(low['at'], [900])
                    self.assertGreater(low['lowered'], 3)                            # walls, the door, the glass partition and the finish on a wall
                    self.assertGreater(low['kept'], 3)
                    self.assertEqual(low['lowered'] + low['kept'], whole['kept'])
                    self.assertGreater(low['top'], 2000)                             # the cupboard and the curtains, to their tops
                    page.click('#mWalk', timeout=30000)
                    page.wait_for_function('__kit.lowered().at.length === 0')        # inside, every wall has its height
                    page.click('#m3d')
                    page.wait_for_function('__kit.lowered().at[0] === 900')
                    page.uncheck('#tLow')
                    self.assertEqual(page.evaluate('__kit.lowered()'), whole)
                    self.assertEqual(errors, [])
                    page.close()
            browser.close()

    def test_the_picture_of_a_project(self):
        """The editor keeps a picture of the project for the start screen, and a file that was double-clicked is shown before it opens."""
        import test_project_files
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder).resolve(); projects = base / 'projects'; (projects / 'flat').mkdir(parents=True)
            (projects / 'flat/plan.yaml').write_text(test_project_files.PLAN, encoding='utf-8'); seen = projects / 'flat' / workspace.PICTURE
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler); self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
            server.desk = studio.Desk(projects, None); server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime, drawn=True); page, errors = browser.new_page(), []; page.set_default_timeout(60000)
            page.on('pageerror', lambda error: errors.append(str(error))); home = f'http://{server.host}/'
            page.goto(home + 'p/flat/'); before = page.evaluate('[floor,nightPreview,selected]')
            page.evaluate('PICTURE.quiet=300;edit(()=>{all.sun=[1,2,3];});savePlan()')                      # by itself, a while after the plan was saved
            for _ in range(600):
                if seen.exists(): break
                page.wait_for_timeout(100)
            with Image.open(seen) as im:
                self.assertEqual((im.format, im.size), ('JPEG', (800, 600))); self.assertGreater(len(im.convert('RGB').getcolors(1 << 20)), 500)     # it is not empty
            self.assertEqual(page.evaluate('[floor,nightPreview,selected]'), before)
            page.goto(home); page.wait_for_function('document.querySelector("[data-project=flat] img").naturalWidth===800')
            page.goto(home + 'p/flat/'); page.click('#saveAs'); page.uncheck('#savePicture')
            for _ in range(100):
                if not seen.exists(): break
                page.wait_for_timeout(50)
            self.assertFalse(seen.exists()); page.goto(home); expect(page.locator('[data-project=flat] svg')).to_have_count(1)
            # double-clicked: cancelled, and then opened
            file = base / 'From Ann.drafttour'; file.write_bytes(workspace.pack(projects / 'flat'))
            server.desk.offered = file; page.goto(home); expect(page.locator('#seenFile')).to_have_text('From Ann.drafttour'); page.click('#seenClose')
            for _ in range(100):
                if not server.desk.offered: break
                page.wait_for_timeout(50)
            page.goto(home); expect(page.locator('#seenDialog')).to_be_hidden()
            server.desk.offered = file; page.goto(home); expect(page.locator('#seenName')).to_have_text('Beach flat'); page.click('#seenGo'); page.wait_for_url('**/p/beach-flat/')
            self.assertEqual(errors, []); browser.close()

    def test_save_as_and_other_places(self):
        """A copy under another name, a project as one file and back, and a project that stays in another folder."""
        import test_project_files
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder).resolve()
            projects, other = base / 'projects', base / 'client' / 'villa'
            for home in (projects / 'flat', other):
                home.mkdir(parents=True)
                (home / 'plan.yaml').write_text(test_project_files.PLAN.replace('Beach flat', 'Beach flat' if home.name == 'flat' else 'Villa'), encoding='utf-8')
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(projects, None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime)
            page, errors = browser.new_page(), []
            page.set_default_timeout(30000)
            page.on('pageerror', lambda error: errors.append(str(error)))
            home = f'http://{server.host}/'
            sun = lambda name: yaml.safe_load((projects / name / 'plan.yaml').read_text(encoding='utf-8')).get('sun')

            page.goto(home + 'p/flat/')                                    # the change goes into the copy, not into the project
            page.evaluate("$('autosave').checked=false;$('autosave').onchange()")
            page.evaluate("edit(()=>{all.sun=[1,2,3];})")
            page.keyboard.press('ControlOrMeta+Shift+S')
            expect(page.locator('#saveHeading')).to_have_text('Save as')
            expect(page.locator('#saveName')).to_have_value('Beach flat copy')
            with page.expect_download() as download:
                page.click('#saveFile')
            self.assertEqual(download.value.suggested_filename, 'Beach flat.drafttour')
            kept = base / 'Beach flat.drafttour'
            download.value.save_as(kept)
            expect(page.locator('#saveDialog')).to_be_hidden()
            page.click('#saveAs')
            page.fill('#saveName', 'Beach flat B')
            page.click('#saveGo')
            page.wait_for_url('**/p/beach-flat-b/')                        # and it does not ask about unsaved changes
            self.assertEqual((sun('flat'), sun('beach-flat-b')), (None, [1, 2, 3]))
            page.click('#exportMenu'); page.click('#buildFiles'); expect(page.locator('#buildStatus')).to_contain_text('files are ready', timeout=60000)
            expect(page.locator('#saveFile')).to_be_hidden()               # only where it is offered

            page.goto(home)
            card = lambda name: page.locator(f'[data-project="{name}"]')
            card('flat').get_by_role('button', name='Make a copy').click()
            page.fill('#copyName', 'Third'); page.click('#copyGo')
            page.wait_for_url('**/p/third/')
            page.goto(home)
            with page.expect_download() as download:
                card('flat').get_by_role('button', name='Save as file').click()
            self.assertEqual(download.value.suggested_filename, 'Beach flat.drafttour')
            self.assertIn('drafttour-preview.jpg', workspace_files(kept))
            page.set_input_files('#projectFile', kept)                    # first what is in it
            expect(page.locator('#seenName')).to_have_text('Beach flat'); expect(page.locator('#seenText')).to_contain_text('1 floor · ')
            page.wait_for_function('document.getElementById("seenPicture").naturalWidth===800')
            page.click('#seenClose'); expect(page.locator('#seenDialog')).to_be_hidden(); self.assertFalse((projects / 'beach-flat').exists())
            page.set_input_files('#projectFile', kept); page.click('#seenGo')
            page.wait_for_url('**/p/beach-flat/')
            self.assertEqual(sun('beach-flat'), [1, 2, 3])
            page.goto(home)
            page.set_input_files('#projectFile', files=[dict(name='bad.drafttour', mimeType='application/zip', buffer=b'no')])
            expect(page.locator('#openStatus')).to_contain_text('It is damaged')

            with patch('drafttour.chooser.folder', return_value=''):       # closed with Cancel
                page.click('#openFolder')
                expect(page.locator('#openStatus')).to_be_empty()
                expect(page.locator('#openPath')).to_be_hidden()
            with patch('drafttour.chooser.folder', return_value=str(other)):
                page.click('#openFolder')
                page.wait_for_url('**/p/villa/')
            page.evaluate("edit(()=>{all.sun=[3,2,1];})")
            page.click('#save') if page.locator('#save').is_enabled() else None
            expect(page.locator('#save')).to_have_text('Saved')
            self.assertEqual(yaml.safe_load((other / 'plan.yaml').read_text(encoding='utf-8'))['sun'], [3, 2, 1])
            page.goto(home)
            expect(card('villa')).to_contain_text('client')
            card('villa').get_by_role('button', name='Take off this list').click()
            expect(card('villa')).to_have_count(0)
            self.assertTrue((other / 'plan.yaml').is_file())
            with patch('drafttour.chooser.folder', side_effect=studio.chooser.NoWindow('No window here.')):
                page.click('#openFolder')
                page.fill('#path', f'"{other}"')
            page.click('#openPath button')
            page.wait_for_url('**/p/villa/')
            self.assertEqual(errors, [])
            browser.close()

    def test_materials(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8'))
            page.click('#browseMaterials', timeout=30000)                   # the first picture is drawn without a graphics card: 7 seconds on a busy computer
            expect(page.locator('#model')).to_be_visible()
            page.locator('[data-kind="wood"][title="Oak"]').drag_to(page.locator('#targetWalls'))
            expect(page.locator('#finishHint')).to_contain_text('Oak')
            page.locator('#finishRotation').press('ArrowRight')
            page.click('#targetCeiling')
            page.click('[data-kind="marble"]')
            page.click('#targetFloor')
            texture = Path(folder) / 'sample.png'
            Image.new('RGB', (100, 100), '#bfd7af').save(texture)
            page.set_input_files('#textureFile', texture)
            expect(page.locator('#finishHint')).to_contain_text('Uploaded texture')
            page.select_option('#materialCollection', 'catalog')
            page.click('[data-kind="checkerboard"]')
            expect(page.locator('#finishSecond')).to_have_value('#2b2a28')
            page.evaluate("$('finishSecond').value='#7a2f2f';$('finishSecond').oninput({target:$('finishSecond')});$('finishSecond').onchange()")
            self.assertEqual(page.evaluate("[plan.finishes.floor,scene.children.filter(m=>m.material?.userData.surface==='floor').length>0]"),
                             [dict(kind='checkerboard', color='#ece7dc', second='#7a2f2f', scale=.6, rotation=0), True])
            page.click('#undo'); page.click('#undo')
            expect(page.locator('#finishSecondRow')).to_be_hidden()
            page.click('#resetFinish')
            page.click('#undo')
            with page.expect_download() as download:
                page.click('#export')
            finishes = yaml.safe_load(download.value.path().read_text(encoding='utf-8'))['finishes']
            self.assertTrue(finishes['floor']['image'].startswith('data:image/jpeg;base64,'))
            self.assertEqual(finishes['wall']['rotation'], 1)
            self.assertEqual(finishes['ceil']['kind'], 'marble')
            tour = page.evaluate('offlineTour()')
            page.goto('about:blank')
            page.set_content(tour, timeout=60000)      # a whole tour in one page: slow on a busy computer
            self.assertEqual(errors, [])
            browser.close()

    def test_room_ceilings(self):
        root = Path(__file__).resolve().parents[1]
        shell = [[0, 0], [10000, 0], [10000, 8000], [0, 8000]]
        walls = [[0, 0, 10000, 200], [0, 7800, 10000, 8000], [0, 0, 200, 8000], [9800, 0, 10000, 8000]]
        raw = dict(name='Loft', ceiling=2700, start=dict(at=[7000, 6500]), floors=[
            dict(name='Ground', outline=shell, walls=walls, rooms=[dict(name='Living', rects=[[200, 200, 5000, 5000]]), dict(name='Hall', rects=[[200, 5000, 9800, 7800], [5000, 200, 9800, 5000]])]),
            dict(name='Attic', outline=shell, walls=walls, rooms=[dict(name='Gallery', rects=[[200, 200, 9800, 7800]])])])
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            src, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            src.write_text(yaml.safe_dump(raw), encoding='utf-8')
            editor.write(model.load(src), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1400, height=900))
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(html.as_uri())
            before = page.evaluate('yaml()')

            def same():                                        # the draft shows the ceilings that the builder makes
                plan = yaml.safe_load(page.evaluate('yaml()'))
                built = model.parse(copy.deepcopy(plan), src)
                for a, f in zip(page.evaluate('models'), built.floors):
                    b = web.data(f, built.floors)
                    for key in ('floor', 'roof'):
                        A, B = (unary_union([Polygon(p[0], p[1:]) for p in q[key]]) for q in (a, b))
                        self.assertLess(A.symmetric_difference(B).area, 10)
                    tops = lambda q: sorted(tuple(round(v, 3) for v in t['plane']) for t in q.get('tops', []))
                    self.assertEqual([list(t) for t in tops(a)], [list(t) for t in tops(b)])
                    self.assertEqual([len(v['rails']) for v in a['voids']], [len(v['rails']) for v in b['voids']])
                return plan
            page.click('#layer-rooms')
            page.select_option('#objects', label='Living')
            page.select_option('#c-kind', 'open')
            self.assertEqual(same()['floors'][0]['rooms'][0]['ceiling'], 'open')
            self.assertFalse(page.evaluate("(()=>{floor=1;M=models[1];plan=all.floors[1];obstacles=walkObstacles();const free=[canStand(2000,2000),canStand(8000,6000)];floor=0;M=models[0];plan=all.floors[0];return free[0]||!free[1]})()"))
            page.select_option('#c-kind', 'flat')
            page.fill('#c-flat', '3400')
            page.locator('#c-flat').press('Enter')
            expect(last_said(page)).to_contain_text('reaches into the floor above')
            page.select_option('#c-kind', 'open')
            page.select_option('#floor', '1')
            page.click('#layer-rooms')
            page.select_option('#objects', label='Gallery')
            page.select_option('#c-kind', 'ridge')
            page.fill('#c-low', '1400')
            page.locator('#c-low').press('Enter')
            page.select_option('#c-way', 'down')
            self.assertEqual(same()['floors'][1]['rooms'][0]['ceiling'], dict(low=1400, high=3600, ridge='down'))
            self.assertAlmostEqual(page.evaluate('ceilingOver([5001,4000],0)'), 2700)
            self.assertAlmostEqual(page.evaluate('ceilingOver([4999,4000],0)'), 6600, delta=2)
            page.click('#walk')
            page.wait_for_function('walking && !walkTimer && !!scene')
            while page.is_enabled('#undo'): page.click('#undo')
            self.assertEqual(page.evaluate('yaml()'), before)
            self.assertEqual(errors, [])
            browser.close()

    def test_rooms_under_the_roof(self):
        """A lower roof makes the rooms under it follow it, and dormers and roof windows open into them, as in the build."""
        from test_ceilings import attic
        from drafttour import ceilings
        lets = dict(dormers=[dict(at=[2600, 7000], width=2200, height=1300, type='flat'), dict(at=[7000, 7000], width=1700, height=1300)], windows=[dict(at=[1700, 2400]), dict(at=[7000, 2400], width=940, length=1400)])
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            src, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            raw = attic('gable', None, 2700, ridge='across', **lets)
            for r in raw['rooms']: del r['ceiling']
            src.write_text(yaml.safe_dump(raw), encoding='utf-8')
            editor.write(model.load(src), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1400, height=1000))
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(html.as_uri())
            before = page.evaluate('yaml()')

            def same():                                        # the draft shows what the builder makes
                plan = yaml.safe_load(page.evaluate('yaml()'))
                m = model.parse(copy.deepcopy(plan), src)
                a, b = page.evaluate('tourData()')['floors'][0], json.loads(json.dumps(web.data(m, m.floors)))
                self.assertEqual(outside_shapes.apart(json.loads(json.dumps(m.outside.data)), page.evaluate('outsideForTour()')), [])
                spots = [(x, y) for x in range(330, 8800, 370) for y in range(330, 7800, 370) if not 4980 < x < 5120]
                heights = page.evaluate('spots=>spots.map(p=>ceilingOver(p))', spots)
                self.assertEqual([(p, round(h), round(ceilings.high(m, *p))) for p, h in zip(spots, heights) if abs(h - ceilings.high(m, *p)) > 2], [])
                shape = lambda q, key: unary_union([Polygon(p[0], p[1:]).buffer(0) for t in q.get(key, []) for p in t['polys']])
                for key in ('tops', 'under', 'wallTops'): self.assertLess(shape(a, key).symmetric_difference(shape(b, key)).buffer(-3).area, 10, key)
                inside = unary_union([r.region for r in m.tall]).buffer(2)      # the build closes a high ceiling from outside too, under the roof
                flat = lambda q: unary_union([Polygon(p[0], p[1:]).buffer(0) for p in q['roof']])
                self.assertLess(flat(a).symmetric_difference(flat(b)).buffer(-3).area, 10)
                face = lambda q: sum(math.dist(f[:2], f[2:4]) * (f[6] + f[7] - f[4] - f[5]) / 2 for f in q['rises'] if inside.contains(Point((f[0] + f[2]) / 2, (f[1] + f[3]) / 2))) / 1e6
                self.assertAlmostEqual(face(a), face(b), delta=.02 + face(b) * .003)
                lamps = lambda q: sorted([round(v) for v in f['at']] for f in q['fittings'] if f['type'] == 'downlight')
                self.assertEqual(lamps(a), lamps(b))
                return plan
            page.click('#openOutside')
            page.fill('#ouEaves', '1200'); page.locator('#ouEaves').press('Enter')
            expect(page.locator('#ouWrong')).to_have_text('')
            page.click('#ouSave')
            plan = same()
            self.assertEqual([plan['outside']['roof']['eaves'], *(r['ceiling'] for r in plan['rooms'])], [1200, 'roof', 'roof'])
            page.click('#openOutside'); page.select_option('#ouRoof', 'flat')
            expect(page.locator('#ouWrong')).to_contain_text('Studio follows the roof')
            page.click('#ouCancel')
            page.evaluate("()=>edit(()=>{const {dormers,windows,...roof}=all.outside.roof;all.outside={...all.outside,roof};})"); same()
            lamp = page.evaluate("hangFittings().filter(f=>f.type==='downlight'&&f.at[1]<3400&&f.at[1]>1500)[0].at")        # a roof window where a lamp would hang: the lamp goes
            page.evaluate("at=>edit(()=>{all.outside={...all.outside,roof:{...all.outside.roof,windows:[{at}]}};})", lamp); same()
            self.assertNotIn(lamp, page.evaluate("hangFittings().map(f=>f.at)"))
            page.click('#undo')
            page.click('#openOutside'); page.select_option('#ouRidge', 'down')
            expect(page.locator('#ouWrong')).to_contain_text('A window is 2400 mm high and the roof comes down to 1200 mm there')
            page.click('#ouCancel')
            page.click('#layer-rooms'); page.select_option('#objects', label='Studio')
            page.select_option('#c-kind', 'floor')
            expect(last_said(page)).to_contain_text('The roof comes down to')
            page.evaluate("()=>edit(()=>{all.windows=[];all.outside={...all.outside,roof:{type:'hip',pitch:40,eaves:1200}};})"); same()
            page.evaluate("()=>edit(()=>{all.outside={...all.outside,roof:{type:'shed',pitch:12,rise:'right',eaves:1300}};})"); same()
            page.click('#walk')
            page.wait_for_function('walking && !walkTimer && !!scene')
            self.assertLess(page.evaluate("(()=>{let h=0;scene.traverse(o=>{if(o.isMesh&&!o.userData.garden&&o.geometry.attributes.position){const p=o.geometry.attributes.position;o.updateWorldMatrix(true,false);const v=new THREE.Vector3();for(let i=0;i<p.count;i++){v.fromBufferAttribute(p,i).applyMatrix4(o.matrixWorld);if(v.x<.19&&v.x>-.01) h=Math.max(h,v.y);}}});return h;})()"), 1.35)      # the wall on the low side ends under the roof
            page.click('#walk')
            while page.is_enabled('#undo'): page.click('#undo')
            self.assertEqual(page.evaluate('yaml()'), before)
            self.assertEqual(errors, [])
            browser.close()

    def test_spiral_stairs(self):
        shell = [[0, 0], [8000, 0], [8000, 8000], [0, 8000]]
        walls = [[0, 0, 8000, 200], [0, 7800, 8000, 8000], [0, 0, 200, 8000], [7800, 0, 8000, 8000]]
        floors = [dict(name=n, outline=shell, walls=walls, rooms=[dict(name=f'{n} room', rects=[[200, 200, 7800, 7800]])]) for n in ('Low', 'Middle', 'High')]
        floors[1]['stairs'] = [dict(at=[3000, 3000, 4700, 4700], up='up', shape='spiral')]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            src, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            src.write_text(yaml.safe_dump(dict(name='Spiral', start=dict(at=[6000, 6000]), floors=floors)), encoding='utf-8')
            editor.write(model.load(src), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1400, height=900))
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(html.as_uri())
            page.click('#browseLevels')
            expect(page.locator('#leaveField')).to_be_hidden()
            page.select_option('#stairShape', 'spiral')
            page.select_option('#stairLeave', 'right')
            expect(page.locator('#stairStats')).to_contain_text('Steep')
            page.select_option('#stairTurn', 'left')
            expect(page.locator('#stairStats')).not_to_contain_text('Steep')
            page.fill('#stairX', '3000')
            page.fill('#stairY', '3000')
            page.click('#saveStair')                           # in the same stairwell as the one above
            expect(page.locator('#floorNote')).to_have_text('Connected to Middle.')
            raw = ids.plain(yaml.safe_load(page.evaluate('yaml()')))
            self.assertEqual(raw['floors'][0]['stairs'], [dict(at=[3000, 3000, 4700, 4700], shape='spiral', up='up', turn='left', leave='right')])
            self.assertEqual(model.parse(copy.deepcopy(raw), src).warnings, [])
            page.click('#turnStair')                           # walk on where you walked off
            self.assertEqual(page.evaluate('[stairInput().up,stairInput().leave,stairInput().turn]'), ['left', 'down', 'right'])
            page.click('#closeLevels')
            page.click('#walk')
            page.wait_for_function('walking && !walkTimer && !!scene')
            self.assertTrue(page.evaluate('setView(M.stairs[0].foot)'))
            page.evaluate('updateWalk()')
            page.click('#crossLevel')
            self.assertEqual(page.evaluate('floor'), 1)
            self.assertEqual(errors, [])
            browser.close()

    def test_posts_and_a_frame_under_a_deck(self):
        """A post is placed in the garden dialog, gets a foot and a height, and timber goes under the floor that reaches out. The build makes the same of it."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            source, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            source.write_text(json.dumps(outside_shapes.timbered(False)), encoding='utf-8'); m = model.load(source); editor.write(m, html)
            browser, errors = launch(runtime), []; page = browser.new_page(viewport=dict(width=1280, height=1100)); page.on('pageerror', lambda e: errors.append(str(e))); page.goto(html.as_uri())
            page.click('#openOutside')
            expect(page.locator('#ouFrameOn')).to_be_checked(); page.uncheck('#ouFrameOn'); expect(page.locator('#ouFrameHigh')).to_be_hidden(); page.check('#ouFrameOn')
            page.fill('#ouFrameHigh', '240'); page.press('#ouFrameHigh', 'Tab'); page.select_option('#ouFrameAlong', 'down')
            page.click('#ouDraw-post'); at = page.evaluate("(()=>{const b=$('ouBoard'),p=new DOMPoint(15500,1000).matrixTransform(b.getScreenCTM());return [p.x,p.y];})()"); page.mouse.click(*at)
            expect(page.locator('#ouWide')).to_have_value('220'); expect(page.locator('#ouHigh')).to_have_value(''); expect(page.locator('#ouFootColour')).to_be_hidden()
            page.fill('#ouFoot', '500'); page.press('#ouFoot', 'Tab'); expect(page.locator('#ouFootColour')).to_be_visible()
            page.fill('#ouWide', '20'); expect(page.locator('#ouWrong')).to_contain_text('from 60 to 1000'); page.fill('#ouWide', '260'); page.press('#ouWide', 'Tab')
            page.fill('#ouHigh', '1500'); page.press('#ouHigh', 'Tab'); page.fill('#ouHigh', ''); page.press('#ouHigh', 'Tab')      # empty again: up to the floor above
            expect(page.locator('#ouWrong')).to_be_empty(); page.click('#ouSave')
            raw = page.evaluate('JSON.parse(JSON.stringify(all.outside))'); self.assertEqual(raw['frame'], dict(height=240, along='down')); [post] = raw['posts']; post.pop('id', None); self.assertEqual({k: v for k, v in post.items() if k != 'at'}, dict(foot=500, width=260)); self.assertLess(math.dist(post['at'], (15500, 1000)), 80)
            again = outside_shapes.timbered(False); again['outside'] = raw; self.assertEqual(outside_shapes.apart(json.loads(json.dumps(model.parse(again, source).outside.data)), page.evaluate('outsideForTour()')), [])
            source.write_text(json.dumps(outside_shapes.climbed()), encoding='utf-8'); m = model.load(source); editor.write(m, html); page.goto(html.as_uri())      # open where stairs come up through it
            self.assertEqual(outside_shapes.apart(json.loads(json.dumps(m.outside.data)), page.evaluate('outsideForTour()')), [])
            self.assertEqual(errors, []); browser.close()

    def test_by_the_sea(self):
        """In the dialog Outside: the sea along one side of the plot, a roof over the lower of two floors that reaches further at one end, and a timber railing. What it saves builds."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            raw = outside_shapes.tucked(); raw['outside'] = dict(drop=150, roof=dict(type='gable')); src, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'; src.write_text(json.dumps(raw), encoding='utf-8'); editor.write(model.load(src), html)
            browser = launch(runtime); errors = []; page = browser.new_page(viewport=dict(width=1280, height=900)); page.set_default_timeout(10000); page.on('pageerror', lambda e: errors.append(str(e))); page.goto(html.as_uri())
            page.click('#openOutside'); expect(page.locator('#ouEnd1Row')).to_be_hidden(); expect(page.locator('#ouBeachRow')).to_be_hidden()
            def put(name, value): page.fill(name, str(value)); page.press(name, 'Tab')
            page.select_option('#ouRoofFloor', '1'); page.select_option('#ouRidge', 'across'); put('#ouPitch', 45); put('#ouEnd2', 2500); expect(page.locator('#ouWrong')).to_have_text('')
            page.select_option('#ouShore', 'right'); expect(page.locator('#ouWrong')).to_have_text(''); put('#ouBeach', 9000); expect(page.locator('#ouWrong')).to_contain_text('The building stands where the beach falls to the sea'); put('#ouBeach', 5000); put('#ouTide', 800); expect(page.locator('#ouWrong')).to_have_text('')
            self.assertIn('Sea', page.locator('#ouBoard').inner_html()); page.click('#ouSave'); o = page.evaluate('all.outside')
            self.assertEqual((o['shore'], o['roof']), (dict(side='right', beach=5000, below=800), dict(type='gable', floor=1, ridge='across', pitch=45, overhang_ends=[500, 2500])))
            src.write_text(page.evaluate('yaml()'), encoding='utf-8'); got = model.load(src); self.assertEqual(got.outside.warnings, []); self.assertEqual(outside_shapes.apart(json.loads(json.dumps(got.outside.data)), page.evaluate('outsideForTour()')), [])
            page.select_option('#floor', '1'); self.assertEqual(page.evaluate('railingData().map(r=>r.path)'), [r.path for r in got.floors[1].railings]); page.select_option('#floor', '0')
            page.click('#openOutside'); put('#ouTip2', 1000); expect(page.locator('#ouWrong')).to_contain_text('must reach as far'); put('#ouTip2', 4000); expect(page.locator('#ouWrong')).to_have_text(''); page.click('#ouSave')
            self.assertEqual(page.evaluate('all.outside.roof.overhang_ridge'), [500, 4000]); page.evaluate('mirrorFloor(0)'); page.wait_for_function("all.outside.shore.side==='left'")
            self.assertEqual(page.evaluate('[all.outside.roof.overhang_ends,all.outside.roof.overhang_ridge]'), [[2500, 500], [4000, 500]]); page.click('#undo')
            page.click('#openOutside'); expect(page.locator('#ouFenceBeachRow')).to_be_hidden(); page.select_option('#ouFence', 'hedge'); put('#ouFenceBeach', 90); expect(page.locator('#ouWrong')).to_contain_text('The fence along the beach is from'); put('#ouFenceBeach', 900)
            [a, b], [c, d] = page.evaluate("beachTop(shoreOf(all.outside,outsidePlot(all.outside,all.floors[0].outline)))"); page.click('#ouDraw-gate')
            page.mouse.click(*page.evaluate("p=>{const q=new DOMPoint(...p).matrixTransform($('ouBoard').getScreenCTM());return [q.x,q.y];}", [(a + c) / 2 - 300, (b + d) / 2])); put('#ouWide', 1600); page.select_option('#ouLeaf', 'boards'); expect(page.locator('#ouWrong')).to_have_text('')
            put('#ouBeach', 4000); expect(page.locator('#ouWrong')).to_have_text(''); page.click('#ouSave')      # the gate goes with the top of the beach
            src.write_text(page.evaluate('yaml()'), encoding='utf-8'); got = model.load(src); f = got.outside.data['fence']; self.assertEqual(([g['height'] for g in f['gates']], {*f['highs']}), ([900], {900, 1500})); self.assertEqual(outside_shapes.apart(json.loads(json.dumps(got.outside.data)), page.evaluate('outsideForTour()')), [])
            page.click('#openOutside'); put('#ouFenceBeach', ''); page.click('#ouSave'); self.assertEqual(page.evaluate('all.outside.fence'), dict(type='hedge'))      # and with that part of the fence
            page.click('#openOutside'); page.select_option('#ouFence', ''); page.click('#ouSave')
            page.click('#preview'); page.click('#fromOutside'); page.wait_for_timeout(800); self.assertEqual(errors, [])
            page.click('#openOutside'); page.select_option('#ouGround', 'water'); expect(page.locator('#ouShoreRow')).to_be_hidden(); expect(page.locator('#ouWrong')).to_have_text(''); page.click('#ouSave'); self.assertNotIn('shore', page.evaluate('all.outside')); self.assertEqual(errors, [])
            browser.close()

    def test_the_sea_moves(self):
        """The sea goes on moving for someone who stands and looks at it, with and without calculated light, and not for one who chose Fast. With WebGPU the sea is a simpler one, which rests."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            home, errors = Path(folder), []; browser = launch(runtime, drawn=True); page = browser.new_page(viewport=dict(width=500, height=360)); page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('console', lambda said: errors.append(said.text) if said.type == 'error' else None); m = model.parse(outside_shapes.shore('down'), home / 'plan.yaml'); web.write(m, home / 'tour.html'); visit = lambda name, query='': (page.goto((home / name).as_uri() + query), page.evaluate('window.tourReady'))
            visit('tour.html'); web.write(m, home / 'baked.html', even_light(page))
            for name, query in (('tour.html', ''), ('baked.html', ''), ('tour.html', '?renderer=webgpu')):
                with self.subTest(name + query):
                    visit(name, query); page.click('[data-m=walk]'); page.select_option('#quality', 'high'); page.evaluate('__view.stand(12000,17000);__view.face(12000,60000,-.08)'); page.wait_for_timeout(1500)
                    shot = lambda: page.locator('#c').screenshot()
                    def rests():                                       # a busy computer still draws the last of the view for a while
                        for _ in range(12):
                            a = shot(); page.wait_for_timeout(900)
                            if a == shot(): return True
                        return False
                    self.assertEqual(rests(), bool(query))
                    page.select_option('#quality', 'fast'); page.wait_for_timeout(1500); self.assertTrue(rests())
            self.assertEqual(errors, []); browser.close()

    def test_round_corners(self):
        """A corner of the building made round, with its walls and rooms, given another radius, and made square again. An L has an inward corner too."""
        ring = [[0, 0], [9000, 0], [9000, 5000], [5000, 5000], [5000, 9000], [0, 9000]]
        walls = [[0, 0, 9000, 200], [8800, 0, 9000, 5000], [4800, 4800, 9000, 5000], [4800, 4800, 5000, 9000], [0, 8800, 5000, 9000], [0, 0, 200, 9000]]
        plan = dict(name='Round', outline=ring, walls=walls, doors=[dict(at=[3000, 0, 3900, 200], swing='down', hinge='left', outside=True)], rooms=[dict(name='Room', rects=[[200, 200, 8800, 4800], [200, 4800, 4800, 8800]])])
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            src, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            src.write_text(yaml.safe_dump(plan), encoding='utf-8'); editor.write(model.load(src), html)
            browser = launch(runtime); page = browser.new_page(viewport=dict(width=1400, height=900)); page.set_default_timeout(10000)
            errors = []; page.on('pageerror', lambda error: errors.append(str(error))); page.goto(html.as_uri()); page.click('#layer-outline')
            def built(): return model.parse(json.loads(json.dumps(page.evaluate('all'))), src)
            def radius(corner, mm):
                page.select_option('#objects', f'corner-{corner}'); page.fill('#o-radius', str(mm)); page.click('#o-round')
            radius(1, 2000); m = built(); self.assertEqual(m.warnings, []); self.assertEqual(len(m.curved), 1)
            self.assertAlmostEqual(m.curved[0][0].r, 1900, 0); lost = lambda r, wall: (1 - math.pi / 4) * (r + wall) ** 2 / 1e6
            area = Polygon(page.evaluate('plan.outline')).area / 1e6; self.assertAlmostEqual(65 - area, lost(2000, 0), 1)
            inside = m.rooms[0].area; self.assertAlmostEqual(8.6 * 4.6 + 4.6 * 4 - inside, lost(2000, -200), 1)
            expect(page.get_by_text('Radius of the round corner')).to_be_visible()
            page.fill('#o-radius', '3000'); page.click('#o-round'); m = built(); self.assertEqual((m.warnings, len(m.curved), round(m.curved[0][0].r)), ([], 1, 2900))      # another radius, not a second curve
            page.click('#o-square'); self.assertEqual(sorted(page.evaluate('plan.outline')), sorted(ring)); self.assertEqual(sorted(page.evaluate('plan.walls')), sorted(walls)); self.assertEqual(built().rooms[0].area, round(8.6 * 4.6 + 4.6 * 4, 2))
            at = page.evaluate('plan.outline').index([5000, 5000]); radius(at, 1500); m = built(); self.assertEqual(m.warnings, []); self.assertAlmostEqual(Polygon(page.evaluate('plan.outline')).area / 1e6 - 65, lost(1500, 0), 1)       # the inward one
            page.click('#o-square'); self.assertEqual(sorted(page.evaluate('plan.walls')), sorted(walls))
            at = page.evaluate('plan.outline').index([0, 0]); was = page.evaluate('plan.outline'); radius(at, 3500); expect(last_said(page)).to_contain_text('Door 1 is in the way'); self.assertEqual(page.evaluate('plan.outline'), was)
            radius(at, 9500); expect(last_said(page)).to_contain_text('9000 mm or less here'); self.assertEqual(page.evaluate('plan.outline'), was); self.assertEqual(errors, [])
            browser.close()

    def test_lifts(self):
        shell = [[0, 0], [8000, 0], [8000, 8000], [0, 8000]]
        walls = [[0, 0, 8000, 200], [0, 7800, 8000, 8000], [0, 0, 200, 8000], [7800, 0, 8000, 8000]]
        floors = [dict(name=n, outline=shell, walls=walls, rooms=[dict(name=f'{n} room', rects=[[200, 200, 7800, 7800]])]) for n in ('Low', 'Middle', 'High')]
        floors[1]['items'] = [dict(type='sofa', at=[300, 1500, 1200, 3500], face='right')]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            src, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            src.write_text(yaml.safe_dump(dict(name='Lift', start=dict(at=[6000, 6000]), floors=floors)), encoding='utf-8')
            editor.write(model.load(src), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1400, height=900))
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(html.as_uri())
            page.click('#browseLevels')
            expect(page.locator('#servedField')).to_be_hidden()
            page.select_option('#stairShape', 'lift')
            page.select_option('#stairUp', 'right')
            for key, value in dict(X=200, Y=1600, W=1800, D=1700).items(): page.fill(f'#stair{key}', str(value))
            page.click('#saveStair')                           # a sofa stands there on the floor above
            expect(page.locator('#floorNote')).to_contain_text('out of the way of the lift on Middle')
            page.select_option('#stairUp', 'left')
            page.fill('#stairX', '6100')
            page.fill('#stairY', '3000')
            page.click('#saveStair')
            expect(page.locator('#floorNote')).to_have_text('The lift serves Low, Middle, High.')
            raw = yaml.safe_load(page.evaluate('yaml()'))
            self.assertEqual(bare(raw['floors'][0]['lifts']), [dict(at=[6100, 3000, 7900, 4700], door='left')])
            built = model.parse(copy.deepcopy(raw), src)
            self.assertEqual(built.warnings, [])
            made = page.evaluate('tourData().floors.map(f=>({area:f.rooms[0].area,lifts:f.lifts,doors:f.doors.map(d=>d.lift)}))')
            for a, f in zip(made, built.floors):
                self.assertAlmostEqual(a['area'], f.rooms[0].area, delta=.006)
                self.assertEqual(a['doors'], [0])
                self.assertEqual(a['lifts'], [lifts.data(l) for l in f.lifts])
            page.select_option('#liftTop', '1')
            page.click('#saveStair')
            expect(page.locator('#floorNote')).to_have_text('The lift serves Low, Middle.')
            self.assertEqual(yaml.safe_load(page.evaluate('yaml()'))['floors'][0]['lifts'][0]['floors'], 2)
            page.click('#closeLevels')
            page.click('#walk')
            page.wait_for_function('walking && !walkTimer && !!scene')
            self.assertTrue(page.evaluate('setView(liftsOn()[0].front)'))
            page.evaluate('updateWalk()')
            expect(page.locator('#crossLevel')).to_have_text('Take the lift to Middle')
            page.click('#crossLevel')
            self.assertEqual(page.evaluate('floor'), 1)
            page.click('#crossLevel')
            self.assertEqual(page.evaluate('floor'), 0)
            page.click('#plan') if page.locator('#plan').count() else page.evaluate('mode(false)')
            page.click('#browseLevels')
            page.select_option('#stairIndex', 'l0')
            page.click('#deleteStair')
            expect(page.locator('#floorNote')).to_have_text('Lift removed.')
            self.assertFalse(yaml.safe_load(page.evaluate('yaml()'))['floors'][0].get('lifts'))
            self.assertEqual(errors, [])
            browser.close()

    def test_stairs_that_turn_and_a_lift_with_two_doors(self):
        """Three flights, winders and a second door for a lift are set in the panel, built the same as from the plan, and used in the tour."""
        shell = [[0, 0], [12000, 0], [12000, 8000], [0, 8000]]
        walls = [[0, 0, 12000, 200], [0, 7800, 12000, 8000], [0, 0, 200, 8000], [11800, 0, 12000, 8000]]
        floors = [dict(name=n, outline=shell, walls=walls, rooms=[dict(name=f'{n} room', rects=[[200, 200, 11800, 7800]])]) for n in ('Low', 'Middle', 'High')]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            src, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            src.write_text(yaml.safe_dump(dict(name='Turns', start=dict(at=[6000, 6000]), floors=floors)), encoding='utf-8')
            editor.write(model.load(src), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1400, height=900))
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(html.as_uri())
            page.click('#browseLevels')
            expect(page.locator('#windersField')).to_be_hidden()
            page.select_option('#stairShape', 'three')
            expect(page.locator('#widthField')).to_be_visible()
            page.check('#stairWinders')
            self.assertEqual(page.locator('#stairWinders').bounding_box()['width'], 18)
            for key, value in dict(X=200, Y=200, W=3000, D=2700).items(): page.fill(f'#stair{key}', str(value))
            expect(page.locator('#stairStats')).to_contain_text('17 steps')
            page.click('#saveStair')
            expect(page.locator('#floorNote')).to_have_text('Connected to Middle.')
            expect(page.locator('#stairIndex')).to_contain_text('Stair 1 · Three flights')
            before = page.evaluate('staircase(stairInput(),3000).line')
            page.click('#turnStair')                           # from the other end: the same way backwards
            after = page.evaluate('staircase(stairInput(),3000).line')
            for a, b in zip(before, after[::-1]): self.assertLess(math.dist(a[:2], b[:2]), 1)
            page.click('#turnStair')
            page.select_option('#stairIndex', '1')
            page.select_option('#stairShape', 'lift')
            page.select_option('#stairUp', 'left')
            expect(page.locator('#liftOpens')).to_be_hidden()
            page.select_option('#liftSecond', 'left')
            expect(page.locator('#stairStats')).to_have_text('Choose another side for the second door.')
            page.select_option('#liftSecond', 'right')
            for key, value in dict(X=6000, Y=3000, W=1800, D=1800).items(): page.fill(f'#stair{key}', str(value))
            self.assertEqual(page.locator('#liftOpens label span').all_text_contents(), ['Low', 'Middle', 'High'])
            page.locator('#liftOpens select').nth(0).select_option('left')
            page.locator('#liftOpens select').nth(2).select_option('right')
            page.click('#saveStair')
            expect(page.locator('#floorNote')).to_have_text('The lift serves Low, Middle, High.')
            raw = yaml.safe_load(page.evaluate('yaml()'))
            self.assertEqual(bare(raw['floors'][0]['lifts']), [dict(at=[6000, 3000, 7800, 4800], door='left', second_door='right', opens=['left', 'both', 'right'])])
            self.assertEqual(bare(raw['floors'][0]['stairs']), [dict(at=[200, 200, 3200, 2900], shape='three', up='up', turn='right', winders=True)])
            self.assertEqual(page.evaluate("[$('liftSecond').value,...[...document.querySelectorAll('#liftOpens select')].map(s=>s.value)]"), ['right', 'left', 'both', 'right'])
            turned = page.evaluate('mirroredPlan(plan,mirrorOf(M.X,0)).lifts[0]')
            self.assertEqual((turned['door'], turned['second_door'], turned['opens']), ('right', 'left', ['right', 'both', 'left']))
            built = model.parse(copy.deepcopy(raw), src)
            self.assertEqual(built.warnings, [])
            made = page.evaluate('tourData().floors.map(f=>({lifts:f.lifts,doors:f.doors.map(d=>d.lift),steps:f.stairs.map(s=>s.winders.map(w=>w.h))}))')
            for a, f in zip(made, built.floors):
                self.assertEqual(a['lifts'], [lifts.data(l) for l in f.lifts])
                self.assertEqual(a['doors'], [0] * len(f.lifts[0].used))
                self.assertEqual([[round(h) for h in s] for s in a['steps']], [[round(g.h) for g in s.winders] for s in f.stairs])
            page.click('#closeLevels')
            page.click('#walk')
            page.wait_for_function('walking && !walkTimer && !!scene')
            self.assertTrue(page.evaluate('setView([5500,3900])'))
            page.evaluate('updateWalk()')
            page.click('#crossLevel')                          # up in the lift, and out on the first side that opens there
            self.assertEqual(page.evaluate('floor'), 1)
            self.assertTrue(page.evaluate('setView([8300,3900])'))
            page.evaluate('updateWalk()')
            expect(page.locator('#crossLevel')).to_have_text('Take the lift to High')       # from its other side
            page.click('#crossLevel')
            self.assertEqual(page.evaluate('[floor,Math.round(view.x)>7800]'), [2, True])
            page.evaluate('mode(false)')
            page.click('#browseLevels')                        # without its top floor, the lift says nothing of it
            page.on('dialog', lambda d: d.accept())
            page.click('#removeLevel'); page.click('#askYes')
            self.assertEqual(yaml.safe_load(page.evaluate('yaml()'))['floors'][0]['lifts'][0]['opens'], ['left', 'both'])
            self.assertEqual(errors, [])
            browser.close()

    def test_a_lift_with_two_doors_in_the_tour(self):
        src = Path(__file__).resolve().parents[1] / 'examples/room.yaml'
        shell = [[0, 0], [9000, 0], [9000, 8000], [0, 8000]]
        walls = [[0, 0, 9000, 150], [0, 7850, 9000, 8000], [0, 150, 150, 7850], [8850, 150, 9000, 7850]]
        floors = [dict(name=n, outline=shell, walls=walls, rooms=[dict(name=f'{n} room', rects=[[150, 150, 8850, 7850]])]) for n in ('Low', 'Middle', 'High')]
        floors[0] |= dict(lifts=[dict(at=[5000, 5000, 6800, 6800], door='left', second_door='right', opens=['left', 'both', 'right'])],
                          stairs=[dict(at=[150, 150, 3150, 2850], up='up', shape='three', winders=True), dict(at=[5000, 150, 7100, 3150], up='up', shape='u', winders=True, color='#8a4a2b')])
        floors[1]['stairs'] = [dict(at=[150, 4900, 3050, 7800], up='down', shape='three')]
        with self.tour_of(model.parse(dict(name='Turns', start=dict(at=[4000, 4000]), floors=floors), src), inner='STAIRS, me, keys, step: t => step(t), on: () => !!climb,') as page:
            turned = page.evaluate("""() => { const v = __view, q = v.STAIRS[1], [a, b] = [q.foot, q.line[0]]; __kit.stand(...a, b); v.me.yaw = Math.atan2(a[0] - b[0], a[1] - b[1]); v.keys.add('f'); let n = 0; while (!v.on() && n++ < 200) v.step(.05); while (v.on() && n++ < 600) v.step(.05);
              v.keys.clear(); const top = v.me.yaw; for (let i = 0; i < 60; i++) v.step(.05); return [n < 600, Math.abs(v.me.yaw - top)]; }""")      # who walks up the stairs is not turned to the room at the top
            self.assertTrue(turned[0]); self.assertLess(turned[1], .01)
            for i in range(3):
                for up in (True, False):
                    walked = page.evaluate('([i,up])=>__kit.climb(i,up)', [i, up])
                    self.assertTrue(walked['free'])
                    self.assertEqual(walked['floor'], (i == 2) + up)
                    self.assertLess(max(abs(a - b) for a, b in zip(walked['ys'], walked['ys'][1:])), .1)
            for a, b, right in ((0, 1, False), (1, 2, True), (2, 0, False), (0, 2, True)):
                with self.subTest(a=a, b=b):
                    self.assertEqual(page.evaluate('([a,b])=>__kit.ride(0,a,b)', [a, b]), dict(floor=b, free=True, out=True))
                    self.assertEqual(page.evaluate('__kit.at()[0]>5900'), right)       # out on the side that opens there

    def test_footprint_walls_and_partitions(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            browser = launch(runtime, drawn=True)
            errors = []

            def start(project):
                src = plans.of(project)
                html = Path(folder) / f'{project}.html'
                editor.write(model.load(src), html)
                page = browser.new_page(viewport=dict(width=1400, height=900))
                page.set_default_timeout(10000)
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(html.as_uri())

                def drag(a, b):
                    (x, y), (u, v) = page.evaluate('points=>points.map(([x,y])=>{const p=new DOMPoint(x,y).matrixTransform(drawing.getScreenCTM());return [p.x,p.y]})', [a, b])
                    page.mouse.move(x, y)
                    page.mouse.down()
                    page.mouse.move((x + u) / 2, (y + v) / 2)
                    page.mouse.move(u, v)
                    page.mouse.up()

                def build():                               # the builder accepts what the editor exports, and makes the same partitions
                    raw = yaml.safe_load(page.evaluate('yaml()'))
                    built = model.parse(copy.deepcopy(raw), src)
                    made = [[dict(pose=p.pose.data() if p.pose else None, line=p.line, v=p.v, segs=p.segs, gaps=p.gaps, thick=p.thickness) for p in f.partitions] for f in built.floors]
                    for a, b in zip(page.evaluate('models.map(m=>m.partitions)'), made):
                        self.assertEqual(len(a), len(b))
                        for p, q in zip(a, b):
                            self.assertEqual((p['v'], p['thick'], bool(p['pose'])), (q['v'], q['thick'], bool(q['pose'])))
                            for s, t in zip(sum(p['segs'], p['line']), sum(q['segs'], q['line'])): self.assertAlmostEqual(s, t, places=3)
                    return ids.plain(raw), built           # without the ids: these checks are about the rest
                return page, drag, build

            page, drag, build = start('_starter')
            original = page.evaluate('yaml()')
            page.select_option('#objects', 'partitions-0')
            drag((4900, 3600), (4900, 4600))                              # turn it, keeping the gap at its start
            part = build()[0]['partitions'][0]
            self.assertEqual(part['line'], [3200, 3600, 4950, 4600])     # joined to the middle of the wall
            self.assertEqual(part['gaps'], [[0, 800]])
            page.fill('#s-angle', '0')
            page.press('#s-angle', 'Tab')
            self.assertEqual(build()[0]['partitions'][0]['gaps'], [[3200, 4000]])
            page.click('#s-addgap')
            self.assertEqual(len(build()[0]['partitions'][0]['gaps']), 2)
            page.select_option('#objects', 'walls-5')
            drag((5000, 2450), (6500, 2450))
            self.assertEqual(build()[0]['walls'][5], [6500, 2400, 7850, 2500])
            page.click('#undo')

            page.click('#layer-outline')
            drag((8000, 1000), (9200, 1000))                              # the walls, rooms, windows and dimensions follow
            raw, built = build()
            self.assertEqual(raw['outline'], [[0, 0], [9200, 0], [9200, 6000], [0, 6000]])
            self.assertEqual(raw['walls'][3], [9050, 0, 9200, 6000])
            self.assertEqual(raw['windows'][2]['at'], [9050, 3500, 9200, 5000])
            self.assertEqual(raw['rooms'][1]['size'], [4050, '~2250'])
            self.assertEqual(raw['dimensions'][0]['mm'], 9200)
            self.assertEqual(built.warnings, [])
            drag((0, 5000), (-1000, 5000))                                # the left edge stays at 0, everything else moves over
            raw, built = build()
            self.assertEqual(raw['outline'][1], [10200, 0])
            self.assertEqual(raw['columns'], [[3500, 300, 300]])
            self.assertEqual(raw['start']['at'], [3000, 5300])
            self.assertEqual(built.warnings, [])
            page.select_option('#objects', 'edge-2')
            page.click('#o-step')
            raw, built = build()
            self.assertEqual(len(raw['outline']), 6)
            self.assertEqual(built.warnings, [])
            page.click('#undo')
            page.uncheck('#square')
            drag((10200, 6000), (10600, 6400))                            # walls, rooms and openings turn along
            raw, built = build()
            self.assertEqual(sum(isinstance(w, dict) for w in raw['walls']), 2)
            self.assertTrue(raw['doors'][2].get('line'))
            self.assertEqual(built.warnings, [])
            before = page.evaluate('yaml()')
            page.select_option('#objects', 'edge-0')
            page.fill('#m-top', '5500')                                   # over the windows and through the rooms
            page.press('#m-top', 'Tab')
            self.assertEqual(page.evaluate('yaml()'), before)
            page.click('#generateTour')
            expect(page.locator('#tourStatus')).to_contain_text('Ready')
            page.click('#closeTour')
            while page.evaluate('past.length'): page.click('#undo')
            self.assertEqual(page.evaluate('yaml()'), original)

            page, drag, build = start('_starter')                         # doors in a glass partition
            original = page.evaluate('yaml()')
            page.evaluate("edit(()=>{plan.partitions[0]={line:[200,3600,4900,3600]};plan.doors.push({at:[2000,4000,2900,4150],swing:'down',hinge:'left'});})")
            page.select_option('#objects', 'doors-3')
            drag((2450, 4075), (2450, 3640))
            expect(page.locator('#hint')).not_to_contain_text('wall')
            raw, built = build()
            self.assertEqual(raw['doors'][3], dict(at=[2000, 3580, 2900, 3620], swing='down', hinge='left'))
            self.assertTrue(built.floors[0].doors[3].screen)
            self.assertEqual(built.warnings, [])
            self.assertEqual(page.evaluate('(d=>[d.screen,d.leaves[0].glass])(doorGeometry(plan.doors[3]))'), [True, True])
            self.assertTrue(page.evaluate('obstacles=walkObstacles(),canStand(2450,3600)&&!canStand(1200,3600)'))
            page.select_option('#objects', 'partitions-0')                # the door moves along
            page.fill('#y', '3900')
            page.press('#y', 'Tab')
            self.assertEqual(build()[0]['doors'][3]['at'], [2000, 3880, 2900, 3920])
            drag((4900, 3900), (4900, 4900))                              # and turns along
            raw, built = build()
            self.assertTrue(raw['doors'][3].get('line'))
            self.assertTrue(built.floors[0].doors[3].screen)
            page.fill('#s-long', '2000')                                  # too short for it
            page.press('#s-long', 'Tab')
            expect(last_said(page)).to_contain_text('would no longer fit')
            self.assertEqual(build()[0]['doors'][3], raw['doors'][3])
            page.fill('#s-angle', '0')
            page.press('#s-angle', 'Tab')
            raw, built = build()
            self.assertTrue(built.floors[0].doors[3].screen)
            page.select_option('#objects', 'doors-3')
            page.mouse.click(*page.evaluate("(()=>{const p=new DOMPoint(2450,3905).matrixTransform(drawing.getScreenCTM());return [p.x,p.y]})()"))
            self.assertEqual(page.evaluate('selected'), 'doors-3')        # the partition does not cover its door
            while page.evaluate('past.length'): page.click('#undo')
            self.assertEqual(page.evaluate('yaml()'), original)

            page, drag, build = start('reef-house')
            original = page.evaluate('yaml()')
            index = page.evaluate('plan.walls.findIndex(w=>w.path)')
            page.select_option('#objects', f'walls-{index}')
            line = page.evaluate('plan.windows.find(w=>w.line).line')
            page.fill('#s-long', '6000')
            page.press('#s-long', 'Tab')
            raw = build()[0]['floors'][0]
            (a, b), (c, d) = raw['walls'][index]['path']
            self.assertAlmostEqual(((c - a) ** 2 + (d - b) ** 2) ** .5, 6000, delta=1)
            for v, w in zip(page.evaluate('plan.windows.find(w=>w.line).line'), line): self.assertAlmostEqual(v, w, delta=1)
            page.fill('#s-long', '800')                                   # the window needs more
            page.press('#s-long', 'Tab')
            expect(last_said(page)).to_contain_text('no longer fit')
            page.click('#undo')
            page.select_option('#floor', '1')
            page.click('#layer-outline')
            page.select_option('#objects', 'edge-4')
            page.keyboard.press('Escape')
            drag((2500, 1500), (1900, 1500))                              # one floor reaches over the other now
            raw, built = build()
            self.assertEqual(raw['floors'][1]['outline'][0][0], 1900)
            over = page.evaluate('models[1].slab.over.reduce((n,[ring])=>n+ringArea(ring),0)')
            self.assertAlmostEqual(over, built.floors[1].shell.difference(built.floors[0].shell).area / 1e6, places=3)
            while page.evaluate('past.length'): page.click('#undo')
            self.assertEqual(page.evaluate('yaml()'), original)
            self.assertEqual(errors, [])
            browser.close()

    def test_furniture_library(self):
        root = Path(__file__).resolve().parents[1]
        plan = model.load(root / 'projects/_starter/plan.yaml')
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(plan, html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            page.set_default_timeout(10000)
            page.set_content(html.read_text(encoding='utf-8'))
            page.click('#browseFurniture')
            chair = page.locator('[data-model="armchair"]')
            expect(chair.locator('img')).to_be_visible()
            page.click('#catalogShelves button:text-is("Originals")')
            expect(page.locator('#catalogCount')).to_have_text('368 models')
            page.select_option('#catalogFilters', 'Outdoor')
            page.select_option('#catalogStyle', 'Tropical')
            expect(page.locator('#catalogCount')).to_have_text('5 models')
            page.click('[aria-label="Favourite Atoll pool cabana"]')
            page.click('#catalogShelves button:text-is("Favourites")')
            expect(page.locator('[data-model="atoll_pool_cabana"] img')).to_be_visible()
            page.click('#catalogReset')
            page.fill('#catalogSearch', 'armchair')
            expect(page.locator('#catalogList button[data-model]:visible')).to_have_count(2)      # and the classic one
            target = page.locator('#drawing').evaluate("""svg=>{
                const {x,y}=new DOMPoint(3300,1900).matrixTransform(svg.getScreenCTM());
                return {x,y};
            }""")
            box = chair.bounding_box()
            page.mouse.move(box['x']+box['width']/2, box['y']+30)
            page.mouse.down()
            page.mouse.move(target['x'], target['y'], steps=10)
            expect(page.locator('#pieceGhost')).to_be_visible()
            page.keyboard.press('r')
            page.mouse.up()
            expect(page.locator('#selection')).to_contain_text('987 × 820')
            page.click('#configureModel')
            expect(page.locator('#modelImage')).to_be_visible()
            expect(page.locator('#modelWidth')).to_have_value('820')
            page.fill('#modelHeight', '3000')
            expect(page.locator('#modelApply')).to_be_disabled()
            page.fill('#modelHeight', '860')
            page.fill('#modelWidth', '900')
            page.fill('#modelDepth', '740')
            page.click('#modelApply')
            expect(page.locator('#selection')).to_contain_text('740 × 900')
            page.click('#undo')
            expect(page.locator('#selection')).to_contain_text('987 × 820')
            page.click('#undo')
            page.click('#redo')
            with page.expect_download() as download:
                page.click('#export')
            item = yaml.safe_load(download.value.path().read_text(encoding='utf-8'))['items'][-1]
            self.assertEqual(bare(item), dict(type='chair', model='armchair', at=[3300, 1900], face='right'))
            browser.close()

    def test_swap_a_piece(self):
        """Another model in the place of one: at the same wall, with what stood on it, as one step for undo."""
        plan = dict(name='Room', ceiling=2700, door_height=2100, outline=[[0, 0], [6000, 0], [6000, 5000], [0, 5000]],
                    walls=[[0, 0, 6000, 100], [0, 4900, 6000, 5000], [0, 100, 100, 4900], [5900, 100, 6000, 4900]],
                    rooms=[dict(name='Room', rects=[[100, 100, 5900, 4900]])],
                    items=[dict(type='cabinet', model='nightstand', at=[1000, 350], face='down'),
                           dict(type='decor', model='atoll_table_lamp', at=[1000, 350], face='down', above_floor=500),
                           *[dict(type='chair', model='dining_chair', at=[2000 + 900 * k, 3000], face='down') for k in range(3)],
                           dict(type='table', at=[2000, 1500, 3400, 2300], face='down')])
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            source, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            m = model.parse(plan, source)
            night, lamp = (next(i for i in m.items if i.model == name) for name in ('nightstand', 'atoll_table_lamp'))
            plan['items'][0]['at'][1] = round(100 + night.l / 2, 1)                   # its back at the wall
            source.write_text(yaml.safe_dump(plan, sort_keys=False), encoding='utf-8')
            editor.write(model.load(source), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8'))
            items = lambda: page.evaluate('structuredClone(plan.items)')
            choose = lambda id: page.evaluate('id=>{selected=id;picked=[];refresh();}', id)
            page.evaluate("()=>{plan.items[1].above_floor=topAt(plan.items[1].at,1);refresh();}")
            before, note = items(), page.locator('#swapNote')

            # the most alike come first, and a tap puts it there
            choose('items-0')
            page.click('#swapPiece')
            expect(page.locator('#catalogTitle')).to_have_text('Swap for')
            expect(page.locator('#swapAllRow')).to_be_hidden()
            self.assertEqual(page.evaluate("[...$('catalogList').children].filter(t=>!t.hidden).sort((a,b)=>a.style.order-b.style.order)[0].children[0].dataset.model"), 'nightstand')
            other = page.evaluate("""()=>[...$('catalogList').children].filter(t=>!t.hidden&&furnitureTypes[t.children[0].dataset.model]==='cabinet')
                .map(t=>t.children[0].dataset.model).find(n=>library[n]&&Math.abs(planSize(n)[2]-planSize('nightstand')[2])>20&&Math.abs(planSize(n)[1]-planSize('nightstand')[1])>20&&planSize(n)[1]<900)""")
            card = lambda name: page.locator(f'#catalogList [data-model="{name}"]')
            card(other).click()
            expect(note).to_contain_text('is in its place')
            expect(card(other)).to_have_attribute('aria-pressed', 'true')
            now, size = items(), page.evaluate('n=>planSize(n)', other)
            self.assertEqual((now[0]['model'], now[0]['face']), (other, 'down'))
            self.assertAlmostEqual(now[0]['at'][1] - size[2] / 2, 100, delta=.2)                # still at the wall
            self.assertAlmostEqual(now[0]['at'][0], 1000, delta=.2)
            self.assertAlmostEqual(now[1]['above_floor'], page.evaluate('topAt(plan.items[1].at,1)'), delta=2)
            self.assertNotEqual(now[1]['above_floor'], before[1]['above_floor'])

            # the old size, and back again
            page.check('#swapSize')
            kept = items()[0]
            self.assertEqual(len(kept['at']), 4)
            self.assertAlmostEqual(kept['at'][3] - kept['at'][1], night.l, delta=.3)
            self.assertAlmostEqual(kept['height'], page.evaluate("planSize('nightstand')[1]"), delta=.2)
            page.click('#swapBack')
            self.assertEqual(items(), before)
            expect(page.locator('#undo')).to_be_disabled() if page.evaluate('past.length') == 0 else None
            steps = page.evaluate('past.length')

            # several tried are one step, and Escape leaves the plan as it was
            page.uncheck('#swapSize')
            card(other).click()
            page.click('#closeCatalog')
            self.assertEqual(page.evaluate('past.length'), steps + 1)
            page.click('#undo')
            self.assertEqual(items(), before)
            choose('items-0'); page.click('#swapPiece'); card(other).click()
            page.keyboard.press('Escape')
            expect(page.locator('#catalog')).to_be_hidden()
            self.assertEqual((items(), page.evaluate('past.length')), (before, steps))

            # one panel at a time, also when a swap starts while another is open
            for other_panel, start in (('layoutPanel', 'showLayoutCheck'), ('guidePanel', 'showGuidelines'), ('lightingPanel', 'showLighting'), ('materials', 'showMaterials'), ('floorPanel', 'showLevels')):
                page.evaluate(f'{start}(true)')
                choose('items-0')
                page.click('#swapPiece')
                self.assertEqual(page.evaluate("['properties','catalog','layoutPanel','guidePanel','lightingPanel','materials','floorPanel'].filter(i=>!$(i).hidden)"), ['catalog'], other_panel)
                page.click('#closeCatalog')
                self.assertEqual(page.evaluate("['properties','catalog','layoutPanel','guidePanel','lightingPanel','materials','floorPanel'].filter(i=>!$(i).hidden)"), ['properties'], other_panel)
            self.assertEqual(items(), before)

            # every chair like it
            choose('items-3')
            page.click('#swapPiece')
            expect(page.locator('#swapAllText')).to_have_text('Also the 2 others like it on this floor')
            page.check('#swapAll')
            card('armchair').click()
            expect(note).to_contain_text('in 3 of 3 places')
            self.assertEqual([i.get('model') for i in items()[2:5]], ['armchair'] * 3)
            page.click('#closeCatalog')
            expect(page.locator('#catalogTitle')).to_have_text('3D furniture')
            page.click('#undo')

            # a model that comes from the studio's library or a collection is fetched first; the last one tapped counts
            page.evaluate("()=>{window.kept=library.armchair;DATA.catalog.armchair.size=kept.size;delete library.armchair;DATA.catalog.armchair.at='https://studio.test/armchair';}")
            page.route('https://studio.test/**', lambda route: route.fulfill(json=page.evaluate('kept'), headers={'access-control-allow-origin': '*'}))
            choose('items-3')
            page.click('#swapPiece')
            card('armchair').click()
            expect(note).to_contain_text('Armchair is in its place')
            self.assertEqual(items()[3]['model'], 'armchair')
            page.click('#closeCatalog')
            page.click('#undo')

            # what does not fit is not put there; a built-in shape can be swapped too
            page.evaluate("()=>{plan.items[5].at=[100,100,1500,900];M.ceil=700;refresh();}")
            choose('items-5')
            page.click('#swapPiece')
            page.select_option('#catalogFilters', 'All')
            page.fill('#catalogSearch', 'wardrobe')
            tall = page.locator('#catalogList button[data-model]:visible').first
            tall.click()
            expect(note).to_contain_text('does not fit here: it is too high for this ceiling')
            self.assertNotIn('model', items()[5])
            self.assertEqual(errors, [])
            browser.close()

    def test_kitchen_from_the_library(self):
        root = Path(__file__).resolve().parents[1]
        plan = model.load(root / 'projects/_starter/plan.yaml')
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(plan, html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            page.set_default_timeout(10000)
            page.set_content(html.read_text(encoding='utf-8'))
            # the same spot twice: the hood hangs over the oven, a second unit on the floor would not fit
            for name in ('oven_unit', 'cooker_hood', 'drawer_unit'):
                page.click('#browseFurniture')
                page.select_option('#catalogFilters', 'Kitchen')
                page.click(f'[data-model="{name}"]')
                target = page.locator('#drawing').evaluate("""svg=>{
                    const {x,y}=new DOMPoint(3300,1900).matrixTransform(svg.getScreenCTM());
                    return {x,y};
                }""")
                page.mouse.click(target['x'], target['y'])
                if name == 'drawer_unit': page.click('#closeCatalog')
            with page.expect_download() as download:
                page.click('#export')
            draft = yaml.safe_load(download.value.path().read_text(encoding='utf-8'))
            self.assertEqual(bare(draft['items'][-2:]), [dict(type='kitchen', model='oven_unit', at=[3300, 1900], face='down'),
                                                   dict(type='box', model='cooker_hood', at=[3300, 1900], face='down')])
            self.assertEqual(model.parse(draft, plan.path).items[-2].opts['units'], [['oven_unit', 600]])
            browser.close()

    def test_decor_lands_on_furniture(self):
        root = Path(__file__).resolve().parents[1]
        plan = model.load(root / 'projects/_starter/plan.yaml')
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(plan, html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            page.set_default_timeout(10000)
            page.set_content(html.read_text(encoding='utf-8'))
            spot = lambda x, y: page.locator('#drawing').evaluate("""(svg,[x,y])=>{const p=new DOMPoint(x,y).matrixTransform(svg.getScreenCTM());return [p.x,p.y];}""", [x, y])

            def put(name, *at):
                page.click('#browseFurniture')
                page.click(f'[data-model="{name}"]')
                page.mouse.click(*spot(*at))

            def last():
                with page.expect_download() as download:
                    page.click('#export')
                return yaml.safe_load(download.value.path().read_text(encoding='utf-8'))
            put('ceiling_fan', 2500, 3000)
            put('slim_vase', 1850, 1650)                       # the middle of the coffee table
            draft = last()
            fan, vase = bare(draft['items'][-2:])
            self.assertEqual(fan, dict(type='decor', model='ceiling_fan', at=[2500, 3000], face='down'))
            self.assertEqual(set(vase), {'type', 'model', 'at', 'face', 'above_floor'})
            self.assertTrue(300 < vase['above_floor'] < 500, vase)
            fan, vase = model.parse(draft, plan.path).items[-2:]
            self.assertEqual(round(fan.opts['above_floor'] + 516), 2700)
            page.mouse.move(*spot(1850, 1650))
            page.mouse.down()
            page.mouse.move(*spot(3300, 3000), steps=6)
            page.mouse.up()
            vase = last()['items'][-1]
            self.assertNotIn('above_floor', vase)               # taken off the table it stands on the floor
            self.assertGreater(vase['at'][0], 3000)
            put('electric_kettle', 3300, 450)                   # on the worktop of the kitchen
            kettle = last()['items'][-1]
            self.assertEqual((kettle['type'], kettle['model']), ('decor', 'electric_kettle'))
            self.assertTrue(850 < kettle['above_floor'] < 950, kettle)
            self.assertIn('Pantry', page.locator('#catalogFilters option').all_inner_texts())
            browser.close()

    def test_tour_buttons(self):
        root = Path(__file__).resolve().parents[1]
        plan = model.load(root / 'projects/_starter/plan.yaml')
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(plan, html)
            browser = launch(runtime)
            page = browser.new_page()
            page.set_default_timeout(8000)
            page.set_content(html.read_text(encoding='utf-8'))
            # without Studio the plan is kept by exporting it: that button and the model are in the bar, with no menu
            for shown, ident in [(True, '#export'), (True, '#exportModel'), (False, '#exportMenu')]: expect(page.locator(ident)).to_be_visible(visible=shown)
            # one button makes the tour, and what is done with it is in its window
            expect(page.locator('#generateTour')).to_have_text('Tour')
            page.click('#generateTour')
            expect(page.locator('#previewTour')).to_be_visible()
            with page.expect_download() as download:
                page.click('#saveTour')
            self.assertIn('const PLAN=', download.value.path().read_text(encoding='utf-8'))
            page.click('#publishTour')
            expect(page.locator('#offlineShare')).to_be_visible()
            expect(page.locator('#confirmPublish')).to_be_hidden()
            expect(page.locator('#publishTour')).to_be_hidden()
            expect(page.locator('#tourHeading')).to_have_text('Publish & Share')
            page.click('#closeTour')
            page.click('#generateTour')                      # asked for again, it offers publishing again
            expect(page.locator('#publishTour')).to_be_visible()
            expect(page.locator('#offlineShare')).to_be_hidden()
            expect(page.locator('#tourHeading')).to_have_text('Tour')
            browser.close()

    def test_brand(self):
        source = Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            home = Path(folder)
            Image.new('RGBA', (600, 100), '#102030').save(home / 'logo.png')
            firm = 'Acme <b>' + 'W' * 60
            raw = dict(yaml.safe_load(source.read_text(encoding='utf-8')), brand=dict(firm=firm, logo='logo.png', disclaimer='Check sizes on site.'))
            (home / 'plan.yaml').write_text(yaml.safe_dump(raw), encoding='utf-8')
            m = model.load(home / 'plan.yaml')
            editor.write(m, home / 'editor.html')
            (home / 'packet.html').write_bytes(packet.studio_page(m))
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=800))
            page.goto((home / 'editor.html').as_uri())
            (home / 'tour.html').write_text(page.evaluate('offlineTour()'), encoding='utf-8')
            page.evaluate("applyImport({fresh:true,name:'Next',walls:[],width:6000,height:5000,left:0,top:0})")
            self.assertEqual(page.evaluate('all.brand'), raw['brand'])
            page.close()
            for scheme in ('light', 'dark'):
                page = browser.new_page(viewport=dict(width=390, height=844), color_scheme=scheme)
                page.goto((home / 'tour.html').as_uri())
                page.wait_for_function('window.__kit')
                expect(page.locator('.brand')).to_have_text(firm)
                expect(page.locator('.disclaimer')).to_have_text('Check sizes on site.')
                self.assertTrue(page.evaluate("document.querySelector('.brand span').getBoundingClientRect().right <= innerWidth"))
                back = page.evaluate("getComputedStyle(document.querySelector('.brand img')).backgroundColor")
                self.assertEqual(back, 'rgb(255, 255, 255)' if scheme == 'dark' else 'rgba(0, 0, 0, 0)')
                page.goto((home / 'packet.html').as_uri())
                expect(page.locator('#firm')).to_have_text(firm)
                expect(page.locator('#logo')).to_be_visible()
                expect(page.locator('#disclaimer')).to_have_text('Check sizes on site.')
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
                page.close()
            browser.close()

    def test_studio_in_other_languages(self):
        """Every page of Studio has the menu and keeps the choice. The editor changes as it is used, and what somebody wrote stays."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            shelf = places.Shelf(Path(folder) / 'projects', None, library=Path(folder) / 'library')
            self.addCleanup(setattr, models, 'SHARED', models.SHARED)
            shelf.create('Save')                                           # a project called as a button is
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
            server.desk = studio.Desk(shelf, None); server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime, drawn=True); page = browser.new_page(viewport=dict(width=1280, height=850)); page.set_default_timeout(10000)
            errors = []; page.on('pageerror', lambda error: errors.append(str(error)))
            de, ar = languages.studio('de'), languages.studio('ar')
            page.goto(f'http://{server.host}/')
            self.assertEqual(page.locator('#talk option').count(), len(languages.names()))
            page.select_option('#talk', 'de')
            expect(page.locator('#library')).to_contain_text(de['Library'])
            expect(page.locator('body')).to_contain_text('Save')           # the project
            page.goto(f'http://{server.host}/library/')                    # the choice goes with you
            expect(page.locator('h1')).to_have_text(de['Studio library'])
            page.goto(f'http://{server.host}/p/save/')
            expect(page.locator('#title')).to_contain_text('Save')
            expect(page.locator('#undo')).to_contain_text(de['Undo'])
            expect(page.locator('#importFile')).to_have_text(de['Import'])
            page.select_option('#talk', 'ar')
            expect(page.locator('#importFile')).to_have_text(ar['Import'])
            self.assertEqual(page.evaluate("document.documentElement.lang"), 'ar')
            self.assertEqual(page.evaluate("getComputedStyle(document.body).direction"), 'ltr')       # the tools stay where they are
            before = page.evaluate("JSON.stringify(plan)")
            page.click('#browseFurniture'); expect(page.locator('#catalogList')).to_contain_text(ar['Sofa'])
            page.keyboard.press('Escape')
            self.assertEqual(page.evaluate("JSON.stringify(plan)"), before)                          # nothing of it goes into the plan
            page.select_option('#talk', 'en')
            expect(page.locator('#importFile')).to_have_text('Import')
            self.assertFalse(errors); browser.close()

    def test_studio_library(self):
        """A model goes into the studio's library once. Every project lists it, fetches it when it is chosen, and keeps a copy when it is saved."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            shelf = places.Shelf(base / 'projects', None, library=base / 'library')
            self.addCleanup(setattr, models, 'SHARED', models.SHARED)
            for name in ('First', 'Second'):
                shelf.create(name)
            pouf, cactus = ((root / 'drafttour/library' / f'arc_{n}.glb').read_bytes() for n in ('pouf', 'cactus'))
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(shelf, None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            card = lambda key: page.locator(f'#catalogList [data-model="models/{key}.glb"]')
            spot = lambda x, y: page.locator('#drawing').evaluate("(svg,[x,y])=>{const p=new DOMPoint(x,y).matrixTransform(svg.getScreenCTM());return [p.x,p.y];}", [x, y])

            page.goto(f'http://{server.host}/p/first/')
            page.click('#browseFurniture')
            page.click('#catalogShelves button:text-is("Studio")')
            expect(page.locator('#catalogEmpty')).to_contain_text('Your studio library is empty')
            page.set_input_files('#modelFiles', [dict(name='Reading pouf.glb', mimeType='model/gltf-binary', buffer=pouf),
                                                 dict(name='tall-cactus.glb', mimeType='model/gltf-binary', buffer=cactus),
                                                 dict(name='broken.glb', mimeType='model/gltf-binary', buffer=b'glTF' + bytes(40))])
            expect(page.locator('#modelStatus')).to_contain_text('2 models are in your studio library. broken.glb: this is not a glTF 2 binary file')
            expect(page.locator('#catalogCount')).to_have_text('2 models')
            for key in ('reading_pouf', 'tall_cactus'):                    # each gets a picture, which the library keeps
                expect(card(key).locator('img')).to_be_visible()
            kept = lambda: sorted(p.name for p in (shelf.library / 'pictures').glob('*.webp'))
            for _ in range(100):                                           # sent after it is drawn
                if len(kept()) == 2: break
                page.wait_for_timeout(100)
            self.assertEqual(kept(), ['reading_pouf.webp', 'tall_cactus.webp'])
            self.assertEqual(sorted(p.name for p in (shelf.library / 'models').iterdir()), ['reading_pouf.glb', 'tall_cactus.glb'])
            self.assertFalse(page.evaluate("'models/reading_pouf.glb' in library"))          # listed, and not loaded yet

            card('reading_pouf').click()
            expect(card('reading_pouf')).to_have_attribute('aria-pressed', 'true')
            expect(page.locator('#studioName')).to_have_value('Reading pouf')
            page.fill('#studioName', 'Wool pouf')
            page.fill('#studioGroup', 'Seating')
            page.click('#studioPiece button:text-is("Save")')
            expect(page.locator('#studioNote')).to_have_text('Saved for every project.')
            expect(card('reading_pouf')).to_contain_text('Wool pouf')
            page.mouse.click(*spot(3300, 1900))
            expect(last_said(page)).to_contain_text('Wool pouf added')
            page.click('#save')
            expect(last_said(page)).to_contain_text('Saved to first/plan.yaml')
            self.assertEqual((shelf.own / 'first/models/reading_pouf.glb').read_bytes(), pouf)
            placed = model.load(shelf.own / 'first/plan.yaml').items[-1]
            self.assertEqual((list(placed.files), placed.x, placed.d), (['models/reading_pouf.glb'], 3300, 1900))

            # another project sees both, with the pictures the library kept, and its page does not carry them
            page.goto(f'http://{server.host}/p/second/')
            page.click('#browseFurniture')
            page.click('#catalogShelves button:text-is("Studio")')
            expect(card('reading_pouf').locator('img')).to_have_attribute('src', '/library/reading_pouf.webp')
            expect(card('reading_pouf')).to_contain_text('Seating')
            self.assertFalse(page.evaluate("'models/tall_cactus.glb' in library"))
            page.select_option('#catalogFilters', 'Seating')
            expect(page.locator('#catalogCount')).to_have_text('1 model')
            page.select_option('#catalogFilters', 'All')
            card('tall_cactus').click()
            expect(card('tall_cactus')).to_have_attribute('aria-pressed', 'true')
            page.mouse.click(*spot(3300, 1900))
            expect(last_said(page)).to_contain_text('Tall cactus added')

            # taken out of the library while this plan, not saved yet, uses it: the project keeps its copy
            page.click('#browseFurniture')
            card('tall_cactus').click()
            page.click('#studioRemove')
            expect(page.locator('#studioRemove')).to_have_text('Remove for all projects')
            expect(page.locator('#studioNote')).to_contain_text('This plan keeps its own copy')
            page.click('#studioRemove')
            expect(last_said(page)).to_have_text('Removed from the studio library')
            expect(card('tall_cactus')).to_have_count(0)
            self.assertEqual(sorted(p.name for p in (shelf.library / 'models').iterdir()), ['reading_pouf.glb'])
            self.assertEqual((shelf.own / 'second/models/tall_cactus.glb').read_bytes(), cactus)
            page.click('#closeCatalog')
            page.click('#save')
            expect(last_said(page)).to_contain_text('Saved to second/plan.yaml')
            page.reload()
            page.click('#preview')
            self.assertTrue(page.evaluate("yaml().includes('model: models/tall_cactus.glb')&&!!library['models/tall_cactus.glb']"))
            page.click('#browseFurniture')
            page.click('#catalogShelves button:text-is("Studio")')
            expect(page.locator('#catalogCount')).to_have_text('1 model')
            self.assertEqual(errors, [])
            browser.close()

    def test_studio_library_takes_other_formats(self):
        """A .gltf comes with the files it names, an OBJ with its material, and a model can be made as wide as it really is."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            shelf = places.Shelf(base / 'projects', None, library=base / 'library')
            self.addCleanup(setattr, models, 'SHARED', models.SHARED)
            shelf.create('First')
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(shelf, None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            card = lambda key: page.locator(f'#catalogList [data-model="models/{key}.glb"]')
            chosen = lambda files: [dict(name=name, mimeType='application/octet-stream', buffer=content) for name, content in files.items()]

            page.goto(f'http://{server.host}/p/first/')
            page.click('#browseFurniture')
            self.assertIn('.fbx', page.get_attribute('#modelFiles', 'accept'))
            # a chair as .gltf with its data and pictures, a crate as OBJ drawn in centimetres with its material and picture, and a format that is not read
            chair = models.find('armchair', None).read_bytes()
            page.set_input_files('#modelFiles', chosen({**apart(chair, 'Arm chair'), **crate(100), 'house.skp': b'SketchUp'}))
            expect(page.locator('#modelStatus')).to_contain_text('house.skp: Export it as GLB, glTF, FBX or OBJ first.', timeout=60000)
            expect(card('arm_chair').locator('img')).to_be_visible()
            self.assertEqual(collection.catalog(shelf.library)['arm_chair']['size'], models.unpack(chair)['size'])
            expect(page.locator('#modelStatus')).to_contain_text('2 models are in your studio library. Crate: read as centimetres.')
            expect(card('crate')).to_contain_text('600 × 400 mm')
            self.assertIn('map', models.read(shelf.library / 'models/crate.glb')['prims'][0])

            # a stool in millimetres may be 600 mm or 6 m: asked, and the list and the piece to place follow the answer, either way
            page.set_input_files('#modelFiles', chosen({'stool.obj': crate(1000)['crate.obj']}))
            ask = page.locator('#modelStatus .unitQuestion')
            expect(ask).to_contain_text('How long is the longest side of Stool?')
            expect(card('stool')).to_have_attribute('aria-pressed', 'true')
            expect(ask.get_by_role('button', name='600 mm (millimetres)')).to_have_attribute('aria-pressed', 'true')
            for button, size, width in (('6000 mm (centimetres)', '6000 × 4000 mm', 6000), ('600 mm (millimetres)', '600 × 400 mm', 600)):
                ask.get_by_role('button', name=button).click()
                expect(ask.get_by_role('button', name=button)).to_have_attribute('aria-pressed', 'true')
                expect(ask).to_contain_text('Saved.')
                expect(card('stool')).to_contain_text(size)
                expect(page.locator('#studioWidth')).to_have_value(str(width))
                self.assertEqual(page.evaluate("Math.round(library['models/stool.glb'].size[0])"), width)
                self.assertEqual(round(collection.catalog(shelf.library)['stool']['size'][0]), width)

            # only pictures: nothing to add
            page.set_input_files('#modelFiles', chosen({'Crate Wood.png': crate()['Crate Wood.png']}))
            expect(page.locator('#modelStatus')).to_have_text('Choose a model: a GLB, glTF, FBX, OBJ, STL, PLY or USD file, together with the pictures it uses.')

            # the chair is really 900 wide: the list, the piece to place and the saved project follow
            card('arm_chair').click()
            expect(card('arm_chair')).to_have_attribute('aria-pressed', 'true')
            expect(page.locator('#studioWidth')).to_have_value('820')
            page.fill('#studioWidth', '900')
            page.click('#studioPiece button:text-is("Save")')
            expect(page.locator('#studioNote')).to_contain_text('It is now 900 wide, 1082 deep and 1122 high (mm).')
            expect(card('arm_chair')).to_contain_text('900 × 1082 mm')
            expect(card('arm_chair')).to_have_attribute('aria-pressed', 'true')
            self.assertEqual(page.evaluate("Math.round(library['models/arm_chair.glb'].size[0])"), 900)
            page.mouse.click(*page.locator('#drawing').evaluate("svg=>{const p=new DOMPoint(3300,1900).matrixTransform(svg.getScreenCTM());return [p.x,p.y];}"))
            expect(last_said(page)).to_contain_text('Arm chair added')
            page.click('#save')
            expect(last_said(page)).to_contain_text('Saved to first/plan.yaml')
            self.assertEqual(models.read(shelf.own / 'first/models/arm_chair.glb')['size'][0], 900)

            # after that, 1000: the copy of this project follows too, and so does the piece that stands in the plan
            page.click('#browseFurniture')
            card('arm_chair').click()
            page.fill('#studioWidth', '1000')
            page.click('#studioPiece button:text-is("Save")')
            expect(page.locator('#studioNote')).to_contain_text('It is now 1000 wide')
            self.assertEqual(models.read(shelf.own / 'first/models/arm_chair.glb')['size'][0], 1000)
            page.reload()
            self.assertEqual(page.evaluate("Math.round(library['models/arm_chair.glb'].size[0])"), 1000)

            # dropped on the editor, a model in any of these formats goes to the library and not to the plan's import
            page.evaluate("""() => {
                const dt = new DataTransfer();
                dt.items.add(new File(['x'], 'villa.max'));
                window.dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true, cancelable: true}));
            }""")
            expect(page.locator('#modelStatus')).to_have_text('villa.max: Export it as GLB, glTF, FBX or OBJ first.')
            expect(page.locator('#importDialog')).to_be_hidden()
            self.assertEqual(errors, [])
            browser.close()

    def test_collections(self):
        """A collection is downloaded once in the Library screen. Every project lists its models, and a plan only names the ones it uses."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder).resolve()
            kit, listed, picture = base / 'offered/kit', {}, io.BytesIO()
            Image.new('RGB', (8, 6), '#c8d2d8').save(picture, 'WEBP')
            (kit / 'models').mkdir(parents=True); (kit / 'pictures').mkdir()
            for key in 'pouf', 'cactus':                                   # an address laid out as the assets repository is, here a folder
                content = (root / 'drafttour/library' / f'arc_{key}.glb').read_bytes()
                (kit / 'models' / f'{key}.glb').write_bytes(content); (kit / 'pictures' / f'{key}.webp').write_bytes(picture.getvalue())
                listed[key] = dict(name=f'Garden {key}', group='Garden', type='plant' if key == 'cactus' else 'box', size=models.unpack(content)['size'],
                                   triangles=models.unpack(content)['triangles'], bytes=len(content), sha256=hashlib.sha256(content).hexdigest())
            (kit / 'preview.webp').write_bytes(picture.getvalue())
            (kit / 'library.json').write_text(json.dumps(dict(format=1, name='Garden Kit', about='Two models for outside', licence='CC0 1.0', models=listed)), encoding='utf-8')
            (base / 'offered/collections.json').write_text(json.dumps(dict(format=1, collections=dict(kit=dict(name='Garden Kit', about='Two models for outside', licence='CC0 1.0', models=2,
                                                                                                                bytes=sum(m['bytes'] for m in listed.values()))))), encoding='utf-8')
            for given in packs.with_drafttour():                           # the models that come with DraftTour stay where this computer keeps them
                if (packs.folder() / given).is_dir(): shutil.copytree(packs.folder() / given, base / 'kept' / given)
            where = patch.dict('os.environ', DRAFTTOUR_COLLECTIONS=str(base / 'kept'), DRAFTTOUR_ASSETS=str(base / 'offered'))
            where.start(); self.addCleanup(where.stop)
            forget = lambda: [kept.clear() for kept in (packs.ASKED, packs.MISSED, packs.TAKING)]
            forget(); self.addCleanup(forget)
            shelf = places.Shelf(base / 'projects', None, library=base / 'library')
            self.addCleanup(setattr, models, 'SHARED', models.SHARED)
            shelf.create('First')
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(shelf, None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            page.set_default_timeout(10000)
            page.set_default_navigation_timeout(60000)      # Studio reads every model for its first page, 9 s on GitHub's Windows
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            row = page.locator('#kitsList li[data-collection="kit"]')
            card = lambda key: page.locator(f'#catalogList [data-model="kit/{key}"]')
            spot = lambda x, y: page.locator('#drawing').evaluate("(svg,[x,y])=>{const p=new DOMPoint(x,y).matrixTransform(svg.getScreenCTM());return [p.x,p.y];}", [x, y])
            kept = lambda: sorted(p.relative_to(base / 'kept/kit').as_posix() for p in (base / 'kept/kit').rglob('*') if p.is_file())

            # the Library screen offers it, and nothing is on this computer yet
            page.goto(f'http://{server.host}/library/')
            expect(row.locator('b')).to_have_text('Garden Kit')
            expect(row).to_contain_text('2 models')
            expect(row).to_contain_text('CC0 1.0')
            expect(row.locator('img')).to_have_js_property('naturalWidth', 8)          # its picture comes through Studio
            self.assertFalse((base / 'kept/kit').exists())
            row.locator('button:text-is("Download")').click()
            expect(row.locator('.state')).to_have_text('On this computer')
            self.assertEqual(kept(), ['library.json', 'models/cactus.glb', 'models/pouf.glb', 'pictures/cactus.webp', 'pictures/pouf.webp', 'preview.webp'])

            # every project lists its models. One is fetched when it is chosen, and the plan only names it
            page.goto(f'http://{server.host}/p/first/')
            page.click('#browseFurniture')
            page.click('#catalogShelves button:text-is("Collections")')
            expect(page.locator('#catalogCount')).to_have_text('2 models')
            expect(card('pouf').locator('img')).to_have_attribute('src', '/collections/kit/pouf.webp')
            expect(card('pouf')).to_contain_text('Garden Kit')
            expect(card('pouf')).to_contain_text('Garden pouf')
            self.assertFalse(page.evaluate("'kit/pouf' in library"))        # listed, and not loaded yet
            card('pouf').click()
            expect(card('pouf')).to_have_attribute('aria-pressed', 'true')
            expect(page.locator('#studioPiece')).to_be_hidden()            # not the studio's own, so nothing to rename here
            page.mouse.click(*spot(3300, 1900))
            expect(last_said(page)).to_contain_text('Garden pouf added')
            page.click('#save')
            expect(last_said(page)).to_contain_text('Saved to first/plan.yaml')
            placed = model.load(shelf.own / 'first/plan.yaml').items[-1]
            self.assertEqual((placed.files, placed.x, placed.d), ({'kit/pouf': base / 'kept/kit/models/pouf.glb'}, 3300, 1900))
            self.assertFalse((shelf.own / 'first/models').exists())         # no copy in the project
            page.reload()
            self.assertTrue(page.evaluate("'kit/pouf' in library && !('kit/cactus' in library)"))      # the page carries what the plan uses

            # taken off this computer, asked twice. A project that names a model takes that one again
            page.goto(f'http://{server.host}/library/')
            row.locator('button:text-is("Remove")').click()
            expect(row.locator('.say')).to_contain_text('downloads them again when it is opened')
            row.locator('button:text-is("Remove from this computer")').click()
            expect(row.locator('button:text-is("Download")')).to_be_visible()
            self.assertFalse((base / 'kept/kit').exists())
            page.goto(f'http://{server.host}/p/first/')
            self.assertTrue(page.evaluate("library['kit/pouf'].prims.length>0"))
            self.assertEqual(kept(), ['library.json', 'models/pouf.glb'])
            page.goto(f'http://{server.host}/library/')
            expect(row.locator('.state')).to_have_text('1 of 2 on this computer')
            expect(row.locator('button:text-is("Download the rest")')).to_be_visible()
            self.assertEqual(errors, [])
            browser.close()

    def test_library_screen(self):
        """The Library screen: add a folder of models, note what the studio knows of one, give it its real size, put another file in its place, update a project and remove it."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            shelf = places.Shelf(base / 'projects', None, library=base / 'library')
            self.addCleanup(setattr, models, 'SHARED', models.SHARED)
            pouf, cactus = ((root / 'drafttour/library' / f'arc_{n}.glb').read_bytes() for n in ('pouf', 'cactus'))
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(shelf, None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            collection.add(shelf.library, 'Reading pouf.glb', pouf)
            raw = yaml.safe_load((root / 'projects/_starter/plan.yaml').read_text(encoding='utf-8'))
            raw['items'] = [dict(type='box', model='models/reading_pouf.glb', at=[3000, 2500])]
            shelf.create('Beach villa', yaml.safe_dump(raw, sort_keys=False))                 # it places the pouf, and has its copy
            converts = bool(collection.blender())

            # a folder as a studio keeps it: each model with its own files, and things that are no models
            given = base / 'given'
            for name, content in apart(cactus, 'cactus').items():
                file = given / 'plants' / ('pictures/' * name.startswith('cactus picture') + name)
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(content)
            for name, content in crate(100).items():
                file = given / 'storage' / ('textures/' * name.endswith('.png') + name)
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(content)
            (given / 'broken.glb').write_bytes(b'glTF' + bytes(40))
            (given / 'Villa.skp').write_bytes(b'x')
            (given / 'read me.txt').write_text('Models of the studio', encoding='utf-8')
            (given / 'plants/.DS_Store').write_bytes(b'x')

            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=900))
            page.set_default_timeout(10000)
            errors, sent = [], []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('request', lambda r: sent.append(json.loads(r.post_data)) if r.method == 'POST' and r.url.endswith('/library') else None)
            card = lambda key: page.locator(f'#list .card[data-id="{key}"]')
            kept = lambda: sorted(p.name for p in (shelf.library / 'pictures').glob('*.webp'))
            listed = lambda key: json.loads((shelf.library / 'library.json').read_text(encoding='utf-8'))['models'][key]

            def until(test, what):
                for _ in range(100):
                    if test(): return
                    page.wait_for_timeout(100)
                self.fail(what)

            page.goto(f'http://{server.host}/')
            expect(page.locator('#library')).to_have_text('Library1')
            page.click('#library')
            expect(page.locator('h1')).to_have_text('Studio library')
            expect(page.locator('#count')).to_have_text('1 model')
            expect(card('reading_pouf')).to_contain_text('In 1 project')
            expect(card('reading_pouf').locator('img')).to_be_visible()                # drawn here, and kept by the library
            until(lambda: kept() == ['reading_pouf.webp'], 'the picture was not kept')
            expect(page.locator('#takes')).to_contain_text('FBX, OBJ, STL, PLY and USD models' if converts else 'FBX and USD are converted with Blender, which is free')

            page.set_input_files('#folder', str(given))
            expect(page.locator('#choose')).to_be_enabled(timeout=120000)
            expect(page.locator('#status')).to_have_text('2 models are now in your library. 2 files were not added.')
            expect(page.locator('#said')).to_contain_text('broken.glb: this is not a glTF 2 binary file')
            expect(page.locator('#said')).to_contain_text('Villa.skp: Export it as GLB, glTF, FBX or OBJ first.')
            expect(page.locator('#said')).to_contain_text('Crate: read as centimetres.')
            ask = page.locator('#said .unitQuestion')                                  # 60 may also be inches
            for button, width in (('1524 mm (inches)', 1524), ('600 mm (centimetres)', 600)):
                ask.get_by_role('button', name=button).click()
                expect(ask.get_by_role('button', name=button)).to_have_attribute('aria-pressed', 'true')
                expect(card('crate')).to_contain_text(str(width))
                self.assertEqual(round(listed('crate')['size'][0]), width)
            expect(page.locator('#count')).to_have_text('3 models')
            adds = {job['name']: sorted(f['name'] for f in job['files']) for job in sent if job['do'] == 'add'}
            self.assertEqual(adds['cactus.gltf'], sorted(n for n in apart(cactus, 'cactus') if n != 'cactus.gltf'))    # each model goes with its own files only
            self.assertEqual(adds['broken.glb'], [])
            self.assertEqual(adds['crate.obj'], ['Crate Wood.png', 'crate.mtl'])
            self.assertEqual([round(v) for v in listed('crate')['size']], [600, 450, 400])
            self.assertIn('map', models.read(shelf.library / 'models/crate.glb')['prims'][0])
            self.assertEqual(listed('cactus')['size'], models.read(root / 'drafttour/library/arc_cactus.glb')['size'])
            expect(card('cactus').locator('img')).to_be_visible()
            until(lambda: 'cactus.webp' in kept(), 'the picture of an added model was not kept')
            page.set_input_files('#files', [dict(name='cactus.glb', mimeType='model/gltf-binary', buffer=(shelf.library / 'models/cactus.glb').read_bytes())])
            expect(page.locator('#status')).to_have_text('1 was there already.')
            dropped = page.evaluate_handle("bytes=>{const t=new DataTransfer();t.items.add(new File([new Uint8Array(bytes)],'dropped.glb'));return t;}", list(b'glTF' + bytes(40)))
            page.dispatch_event('#add', 'drop', dict(dataTransfer=dropped))            # dropped on the page
            expect(page.locator('#status')).to_have_text('1 file was not added.')
            expect(page.locator('#said')).to_have_text('dropped.glb: this is not a glTF 2 binary file')

            # what the studio notes about a model
            card('cactus').click()
            expect(page.locator('#one')).to_be_visible()
            expect(page.locator('#facts')).to_contain_text('Made from cactus.gltf')
            expect(page.locator('#unused')).to_be_visible()
            page.fill('#name', 'Tall cactus')
            page.fill('#groupOf', 'Plants')
            page.fill('#tags', 'Outdoor, desert,  outdoor')
            page.fill('#supplier', 'Island Living')
            page.fill('#price', '89,5')
            page.click('#save')
            expect(page.locator('#note')).to_have_text('Give the currency of the price as three letters, such as USD or MVR.')
            page.fill('#currency', 'mvr')
            page.fill('#licence', 'Bought for client work')
            page.click('#save')
            expect(page.locator('#note')).to_have_text('Saved for every project.')
            expect(page.locator('#oneName')).to_have_text('Tall cactus')
            expect(page.locator('#tags')).to_have_value('Outdoor, desert')
            now = listed('cactus')
            self.assertEqual([now[f] for f in ('name', 'group', 'tags', 'supplier', 'price', 'currency', 'licence')], ['Tall cactus', 'Plants', ['Outdoor', 'desert'], 'Island Living', 89.5, 'MVR', 'Bought for client work'])
            page.click('#shut')
            expect(page.locator('#one')).to_be_hidden()
            expect(card('cactus')).to_contain_text('Plants')
            expect(card('cactus')).to_contain_text('Tall cactus')
            page.fill('#find', 'island desert')
            expect(page.locator('#count')).to_have_text('1 of 3 models')
            expect(card('reading_pouf')).to_be_hidden()
            page.fill('#find', 'nothing like it')
            expect(page.locator('#none')).to_have_text('No model fits this search.')
            page.fill('#find', '')
            page.select_option('#group', 'Plants')
            expect(page.locator('#count')).to_have_text('1 of 3 models')
            page.select_option('#group', '')

            # its real size: the project that saved it keeps what it has, until it is told to take the library's
            card('reading_pouf').click()
            expect(page.locator('#users li')).to_have_text('Beach villa')
            expect(page.locator('#currency')).to_have_value('MVR')                     # the currency used last
            page.fill('#width', '700')
            page.click('#save')
            expect(page.locator('#note')).to_contain_text('Saved. It is now 700 wide')
            expect(page.locator('#note')).to_contain_text('1 project keeps the size saved before')
            expect(page.locator('#users li')).to_contain_text('has an earlier version')
            expect(card('reading_pouf')).to_contain_text('1 with an earlier version')
            mine = shelf.own / 'beach-villa/models/reading_pouf.glb'
            self.assertEqual(mine.read_bytes(), pouf)
            page.click('#users button')
            expect(page.locator('#note')).to_contain_text('The copy it saved before is not kept.')
            self.assertEqual(mine.read_bytes(), pouf)                                  # asked first
            page.click('#users button')
            expect(page.locator('#note')).to_contain_text('Beach villa has the library’s version now.')
            expect(page.locator('#users li')).to_have_text('Beach villa')
            self.assertEqual(models.read(mine)['size'][0], 700)
            expect(card('reading_pouf')).to_contain_text('In 1 project')
            expect(card('reading_pouf')).not_to_contain_text('earlier version')

            # another file in its place: its name and its notes stay, and its picture is drawn again
            before = (shelf.library / 'pictures/reading_pouf.webp').read_bytes()
            page.set_input_files('#other', [dict(name='a.glb', mimeType='model/gltf-binary', buffer=pouf), dict(name='b.glb', mimeType='model/gltf-binary', buffer=cactus)])
            expect(page.locator('#note')).to_have_text('Choose one model, together with the pictures it uses.')
            page.set_input_files('#other', [dict(name='stool.obj', mimeType='text/plain', buffer=crate(1000)['crate.obj'])])
            ask = page.locator('#note .unitQuestion')                                  # a file without units is asked about here too
            ask.get_by_role('button', name='6000 mm (centimetres)').click()
            expect(ask).to_contain_text('Saved.')
            expect(page.locator('#width')).to_have_value('6000')
            page.set_input_files('#other', [dict(name='better pouf.glb', mimeType='model/gltf-binary', buffer=cactus)])
            expect(page.locator('#note')).to_contain_text('Replaced. It is now 394 wide')
            expect(page.locator('#note')).to_contain_text('1 project keeps the version saved before')
            expect(page.locator('#oneName')).to_have_text('Reading pouf')
            expect(page.locator('#oneArt img')).to_be_visible()
            until(lambda: 'reading_pouf.webp' in kept() and (shelf.library / 'pictures/reading_pouf.webp').read_bytes() != before, 'the picture was not drawn again')
            self.assertEqual(models.read(shelf.library / 'models/reading_pouf.glb')['size'], models.read(root / 'drafttour/library/arc_cactus.glb')['size'])
            self.assertEqual(models.read(mine)['size'][0], 700)

            # removed: asked twice, and the project keeps its copy
            page.click('#remove')
            expect(page.locator('#remove')).to_have_text('Remove for all projects')
            expect(page.locator('#note')).to_have_text('1 project uses it. It keeps the copy saved with the project.')
            page.click('#remove')
            expect(page.locator('#one')).to_be_hidden()
            expect(page.locator('#status')).to_have_text('Removed from your library.')
            expect(card('reading_pouf')).to_have_count(0)
            expect(page.locator('#count')).to_have_text('2 models')
            self.assertFalse((shelf.library / 'models/reading_pouf.glb').exists())
            self.assertEqual(models.read(mine)['size'][0], 700)

            # the editor of a project lists what the Library screen made
            page.click('header nav a:text-is("Projects")')
            page.click('a:has-text("Beach villa")')
            page.wait_for_url('**/p/**')                    # loaded, or a slow computer clicks before the buttons work
            page.click('#browseFurniture')
            page.click('#catalogShelves button:text-is("Studio")')
            expect(page.locator('#catalogList [data-model="models/cactus.glb"]')).to_contain_text('Tall cactus')
            expect(page.locator('#catalogList [data-model="models/cactus.glb"] img')).to_be_visible()
            self.assertEqual(errors, [])
            browser.close()

    def test_scan_a_room(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            projects, photo = Path(folder) / 'projects', Path(folder) / 'photo.jpg'
            workspace.create(projects, 'Sea view')
            Image.new('RGB', (1600, 1200), '#b98').save(photo)
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(projects, None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime, drawn=True)
            for width, height in [(1280, 850), (390, 844)]:
                with self.subTest(width=width):
                    page = browser.new_page(viewport=dict(width=width, height=height))
                    page.set_default_timeout(10000)
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.goto(f'http://{server.host}/p/sea-view/')
                    page.click('#importFile')
                    page.click('#scanStart')
                    page.set_input_files('#scanPhoto', photo)
                    page.fill('#refWidth', '2000')
                    page.fill('#refDepth', '1000')
                    page.click('#scanZoom')
                    for spot in [(600, 500), (1000, 500), (1000, 700), (600, 700), (300, 300), (1300, 300), (1300, 900), (300, 900)]:
                        at = page.evaluate("""([x,y])=>{
                            const view=document.querySelector('#scanView'),image=document.querySelector('#scanImage'),box=view.getBoundingClientRect();
                            let m=image.getScreenCTM();
                            view.scrollBy(m.a*x+m.e-box.left-box.width/2,m.d*y+m.f-box.top-box.height/2);
                            m=image.getScreenCTM();
                            return [m.a*x+m.e,m.d*y+m.f];
                        }""", list(spot))
                        page.mouse.click(*at)
                    expect(page.locator('#scanMessage')).to_contain_text('15.0')
                    expect(page.locator('#scanMessage')).to_contain_text('Lengths can be off by about')
                    self.assertTrue(page.evaluate("(d=>d.scrollWidth<=d.clientWidth)(document.querySelector('#scanDialog'))"))
                    page.set_input_files('#scanJSON', root / 'examples/room-scan.json')
                    expect(page.locator('#scanMessage')).to_contain_text('15.84 m² · 4 sides · 1 door (orange) · 1 window')
                    page.fill('#scanName', 'Lounge')
                    page.click('#scanApply')
                    expect(page.locator('#title')).to_have_text('Sea view')
                    page.click('#save')
                    expect(page.locator('#save')).to_have_text('Saved')
                    m = model.load(projects / 'sea-view/plan.yaml')
                    self.assertEqual((m.name, m.rooms[0].name, m.rooms[0].area, len(m.walls), len(m.doors)), ('Sea view', 'Lounge', 15.84, 4, 1))
                    self.assertEqual(errors, [])
                    page.click('#undo')
                    page.click('#save')
                    expect(page.locator('#save')).to_have_text('Saved')
                    page.close()
            browser.close()

    def test_client_packet(self):
        project = Path(__file__).resolve().parents[1] / 'tests/projects/reef-house'
        server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        server.desk = studio.Desk(project.parent, None)
        server.host = f'127.0.0.1:{server.server_port}'
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            saved, reply = Path(folder) / 'packet.html', Path(folder) / 'reply.html'
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=800))
            page.goto(f'http://{server.host}/p/reef-house/')
            page.click('#generateTour')
            expect(page.locator('#clientPacket')).to_be_enabled(timeout=30000)
            with page.expect_download(timeout=60000) as download:
                page.click('#clientPacket')
            self.assertTrue(download.value.suggested_filename.endswith('-packet.html'))
            download.value.save_as(saved)
            page.close()
            for width, height in [(1280, 800), (390, 844), (320, 568)]:
                with self.subTest(width=width):
                    context = browser.new_context(viewport=dict(width=width, height=height), has_touch=width < 1000, is_mobile=width < 1000)
                    page = context.new_page()
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.goto(saved.as_uri())
                    page.set_default_timeout(60000)
                    for name in ('plans', 'areas', 'furniture', 'review', 'photos'):
                        page.click(f'nav [data-page={name}]')
                        self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'), name)
                    inside = "document.querySelector('iframe').contentWindow"
                    for room in ('Ground floor / Study', 'First floor / Main bedroom'):
                        page.select_option('#scene', label=room)
                        expect(page.locator('#caption')).to_have_text(room + ' · View from the 3D model', timeout=60000)
                        self.assertEqual(page.evaluate(inside + '.__kit.inRoom()'), room.split(' / ')[1])
                        photo = Image.open(io.BytesIO(base64.b64decode(page.locator('#photo').get_attribute('src').split(',')[1])))
                        self.assertGreaterEqual(photo.width, 1600)
                        self.assertGreater(len(photo.resize((40, 30)).getcolors(1200)), 100)
                    page.click('#visit')
                    page.wait_for_function(inside + '.innerWidth === innerWidth')
                    page.click('#back')
                    page.click('nav [data-page=review]')
                    page.fill('#message', 'Move the desk')
                    page.click('#add')
                    page.fill('#name', 'Test reviewer')
                    page.click('#changes')
                    with page.expect_download() as download:
                        page.click('#download')
                    download.value.save_as(reply)
                    page.goto(reply.as_uri())
                    expect(page.locator('#status')).to_contain_text('Changes requested by Test reviewer')
                    expect(page.locator('#comments')).to_contain_text('Move the desk')
                    self.assertEqual(errors, [])
                    context.close()
            browser.close()

    def test_import_a_spiral_and_a_lift(self):
        """Both wait for a floor above, are offered then, and are placed as they were drawn."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            shutil.copytree(Path(__file__).resolve().parents[1] / 'projects/_starter', base / 'projects/_starter')
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(base / 'projects', None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            test_dxf_lifts.drawing(panel=True, stairs_at=(6300, 2600)).saveas(base / 'both.dxf')
            browser = launch(runtime)
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.set_default_timeout(20000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://{server.host}/p/_starter/')
            page.click('#importFile')
            page.set_input_files('#file', base / 'both.dxf')
            expect(page.locator('#importNow')).to_be_enabled(timeout=20000)
            expect(page.locator('#summary')).to_contain_text('1 staircase · 1 lift')
            expect(page.locator('#cadChecks')).to_contain_text('1 lift(s) were read. Lifts need several floors, so add a floor first')
            page.click('#importNow')
            expect(last_said(page)).to_contain_text('All layers imported')
            waiting = page.evaluate('yaml()')
            for words in '# stairs:', '"leave":"right"', '# lifts:', '"door":"down"': self.assertIn(words, waiting)
            turned = page.evaluate('[0,1].map(k=>mirroredModel(M,mirrorOf(k?M.Y:M.X,k)).found.map(s=>[s.up,s.leave,s.turn,s.door].map(v=>v??null)))')
            self.assertEqual(turned, [[['up', 'left', 'left', None], [None, None, None, 'down']], [['down', 'right', 'left', None], [None, None, None, 'up']]])
            page.click('#browseLevels')
            expect(page.locator('#floorNote')).to_contain_text('a staircase and a lift')
            page.click('#addLevel')
            page.select_option('#floor', '0')
            self.assertEqual([page.input_value(q) for q in ('#stairShape', '#stairUp', '#stairTurn', '#stairLeave')], ['spiral', 'up', 'right', 'right'])
            page.click('#saveStair')
            expect(page.locator('#floorNote')).to_contain_text('Connected')
            page.select_option('#stairIndex', 'f0')
            self.assertEqual([page.input_value(q) for q in ('#stairShape', '#stairUp')], ['lift', 'down'])
            expect(page.locator('#saveStair')).to_have_text('Add lift')
            page.click('#saveStair')
            expect(page.locator('#floorNote')).to_contain_text('The lift serves')
            self.assertEqual(page.evaluate('foundOn(0).length'), 0)
            done = page.evaluate('yaml()')
            self.assertNotIn('# lifts:', done)
            (base / 'done.yaml').write_text(done, encoding='utf-8')
            ground = model.load(base / 'done.yaml').floors[0]
            self.assertEqual(([q.at for q in ground.stairs], [q.at for q in ground.lifts]), ([[5400, 1700, 7200, 3500]], [[2900, 2200, 4700, 4100]]))
            self.assertEqual(errors, [])
            browser.close()

    def test_import_all_layers(self):
        projects = Path(__file__).resolve().parents[1] / 'projects'
        server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        server.desk = studio.Desk(projects, None)
        server.host = f'127.0.0.1:{server.server_port}'
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            cad.draw(model.load(plans.of('lagoon-apartment')), base, 'flat')
            browser = launch(runtime)
            page = browser.new_page()
            page.set_default_timeout(20000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://{server.host}/p/_starter/')
            before = page.evaluate('yaml()')
            page.click('#importFile')
            page.set_input_files('#file', base / 'flat.dxf')
            expect(page.locator('#importNow')).to_be_enabled(timeout=20000)
            expect(page.locator('#summary')).to_contain_text('windows')
            expect(page.locator('#destinationField')).to_be_hidden()
            page.click('#cadLayers summary')
            walls = page.get_by_label('A-WALL ·')
            expect(walls).to_have_value('wall')
            doors = page.locator('#layerKinds label', has_text='A-DOOR-SWING ·').locator('select')
            doors.select_option('ignore')
            expect(page.locator('#summary')).to_contain_text('Reading every layer')
            expect(page.locator('#importNow')).to_be_enabled(timeout=20000)
            expect(doors).to_have_value('ignore')
            leaves = "JSON.stringify(pendingFile.whole).includes('drawn as a leaf without a swing')"
            self.assertTrue(page.evaluate(leaves))         # without the swings the doors are read from their leaves
            doors.select_option('door')
            page.wait_for_function('pendingFile.whole.doc?.doors?.length>2')
            self.assertFalse(page.evaluate(leaves))
            page.select_option('#cadMode', 'one')
            expect(page.locator('#cadLayer')).to_be_visible()
            expect(page.locator('#summary')).not_to_contain_text('windows')
            page.select_option('#cadMode', 'all')
            expect(page.locator('#summary')).to_contain_text('windows')
            (base / 'flat.dwg').write_bytes(b'AC1032 a closed drawing')
            with patch('drafttour.dwg.converter', return_value=None):
                page.set_input_files('#file', base / 'flat.dwg')
                expect(page.locator('#importError')).to_contain_text('ODA File Converter')
                expect(page.locator('#importNow')).to_be_disabled()
            with patch('drafttour.dwg.to_dxf', return_value=(base / 'flat.dxf').read_bytes()):
                page.set_input_files('#file', base / 'flat.dwg')
                expect(page.locator('#importNow')).to_be_enabled(timeout=20000)
                expect(page.locator('#cadMode')).to_be_disabled()
                expect(page.locator('#importError')).to_be_empty()
            page.click('#importNow')
            expect(page.locator('#title')).to_have_text('flat')
            expect(page.locator('#drawing image')).to_be_visible()
            expect(page.locator('#fitPlan')).to_be_hidden()
            draft = yaml.safe_load(page.evaluate('yaml()'))
            plan = model.parse(draft, base / 'draft.yaml')
            self.assertGreater(min(len(plan.doors), len(plan.windows), len(plan.rooms)), 2)
            page.click('#generateTour')
            expect(page.locator('#previewTour')).to_be_visible(timeout=20000)
            page.click('#closeTour')
            page.click('#undo')
            self.assertEqual(page.evaluate('yaml()'), before)
            self.assertEqual(errors, [])
            browser.close()

    def test_import_pdf(self):
        source = plans.of('lagoon-apartment')
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            made = model.load(source)
            cad.draw(made, base, 'flat', 75)
            editor.write(made, base / 'editor.html')
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(base / 'projects', None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime)
            page = browser.new_page()
            page.set_default_timeout(20000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))

            def pick(*spots):
                for spot in spots:
                    page.mouse.click(*page.evaluate("""([x,y])=>{
                        const i=pendingFile.image,m=$('paper').getScreenCTM();
                        return [m.a*x*i.naturalWidth+m.e,m.d*y*i.naturalHeight+m.f];
                    }""", list(spot)))

            page.goto(f'http://{server.host}/')
            page.set_input_files('#file', base / 'flat.pdf')
            page.click('#create')
            expect(page.locator('#pdfNote')).to_contain_text('420 × 297 mm sheet')
            expect(page.locator('#pdfPageField')).to_be_hidden()
            expect(page.locator('#importNow')).to_be_disabled()          # no scale yet
            page.fill('#pdfScale', '75')
            expect(page.locator('#summary')).to_contain_text('15000 × 10200 mm · 16 walls · 5 doors · 10 windows', timeout=30000)
            expect(page.locator('#detectRow')).to_be_hidden()
            page.click('#cadLayers summary')
            glass = page.locator('#layerKinds label', has_text='Blue lines').locator('select').first
            expect(glass).to_have_value('window')
            glass.select_option('ignore')
            expect(page.locator('#summary')).not_to_contain_text('windows')
            expect(page.locator('#importNow')).to_be_enabled()
            page.fill('#pdfScale', '78')                                 # the choice stays
            expect(page.locator('#summary')).to_contain_text('15600 × 10608 mm')
            expect(page.locator('#summary')).not_to_contain_text('windows')
            page.fill('#pdfScale', '75')
            expect(page.locator('#summary')).to_contain_text('15000 × 10200 mm')
            page.locator('#layerKinds label', has_text='Blue lines').locator('select').first.select_option('window')
            expect(page.locator('#summary')).to_contain_text('10 windows')
            page.click('#importNow')
            self.assertEqual(page.evaluate('[plan.walls.length,plan.doors.length,plan.windows.length]'), [16, 5, 10])
            page.click('#undo')
            page.click('#importFile')
            page.set_input_files('#file', base / 'flat.pdf')
            page.select_option('#pdfMode', 'picture')
            page.fill('#pdfScale', '75')
            expect(page.locator('#importNow')).to_be_enabled()
            page.click('#pdfCrop')
            page.locator('#paper').scroll_into_view_if_needed()
            pick((.72, .9), (.1, .1))                                    # any two opposite corners
            page.wait_for_function("pendingFile.pdf.clip[0]>.05&&!$('detect').disabled")
            expect(page.locator('#pdfScale')).to_have_value('75')
            page.click('#detect')
            expect(page.locator('#matchCount')).to_contain_text('doors')
            size = page.evaluate('(({width,height})=>[width,height])(importSpec())')
            self.assertAlmostEqual(size[0], 15000, delta=60)
            self.assertAlmostEqual(size[1], 10200, delta=60)
            # a scale set by two points stays right when the page is drawn again
            page.click('#manualTrace')
            page.locator('#paper').scroll_into_view_if_needed()
            pick((.2, .5), (.7, .5))
            expect(page.locator('#pdfScale')).to_have_value('')
            page.fill('#known', '5000')
            page.click('#pdfWhole')
            page.wait_for_function("pendingFile.pdf.clip[0]===0&&!$('detect').disabled")
            self.assertAlmostEqual(page.evaluate("$('known').valueAsNumber/420"), 10000 / (420 * .62), delta=.3)
            page.fill('#pdfScale', '75')
            page.click('#detect')
            expect(page.locator('#matchCount')).to_contain_text('doors')
            page.click('#importNow')
            page.click('#save')
            expect(page.locator('#save')).to_have_text('Saved')
            self.assertGreater(len(model.load(base / 'projects/flat/plan.yaml').walls), 8)
            page.goto((base / 'editor.html').as_uri())                   # opened from disk
            page.set_input_files('#file', base / 'flat.pdf')
            expect(page.locator('#importError')).to_contain_text('local Studio')
            self.assertEqual(errors, [])
            browser.close()

    def test_autosave(self):
        """The plan is saved a moment after a change, without asking, and what is locked or hidden is there again next time."""
        starter = Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            projects = Path(folder) / 'projects'
            for name in ('_starter', 'flat'):
                (projects / name).mkdir(parents=True); (projects / name / 'plan.yaml').write_text(starter.read_text(encoding='utf-8'), encoding='utf-8')
            file = projects / 'flat/plan.yaml'
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(projects, None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime, autosave=True)
            page = browser.new_page()
            page.set_default_timeout(20000)
            errors, asked = [], []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('dialog', lambda dialog: (asked.append(dialog.type), dialog.accept()))
            save, hint, saved = page.locator('#save'), last_said(page), lambda: len(yaml.safe_load(file.read_text(encoding='utf-8'))['items'])
            page.goto(f'http://{server.host}/p/flat/')
            expect(save).to_have_text('Saved')
            before, count = file.read_text(encoding='utf-8'), saved()
            page.wait_for_timeout(2500)
            self.assertEqual(file.read_text(encoding='utf-8'), before)                 # looking changes nothing
            page.click('#add')
            expect(save).to_have_text('Save')
            expect(save).to_have_text('Saved')
            self.assertEqual(saved(), count + 1)
            page.click('#undo')                                                         # undone, so that is saved too
            expect(save).to_have_text('Save')
            expect(save).to_have_text('Saved')
            self.assertEqual(saved(), count)
            self.assertEqual(len(list((projects / 'flat/backups').iterdir())), 1)

            # back to the projects right after a change: saved at once, with no question
            page.click('#add'); page.click('#home')
            expect(page.locator('#mine a')).to_have_count(1)
            self.assertEqual((saved(), asked), (count + 1, []))

            # somebody else's change is never replaced, and no window opens by itself
            page.goto(f'http://{server.host}/p/flat/')
            file.write_text(file.read_text(encoding='utf-8') + '# by hand\n', encoding='utf-8')
            page.click('#add')
            expect(save).to_have_text('Not saved')
            expect(hint).to_contain_text('changed on disk')
            expect(page.locator('#saveDialog')).to_be_hidden()
            self.assertEqual(saved(), count + 1)
            save.click()
            expect(page.locator('#saveHeading')).to_have_text('The plan changed on disk')
            page.click('#saveGo')
            expect(save).to_have_text('Saved')
            self.assertEqual(saved(), count + 2)

            # Studio does not answer: it says so, and tries again by itself
            page.evaluate('AUTOSAVE.again=500')
            page.route('**/save', lambda route: route.abort())
            page.click('#add')
            expect(save).to_have_text('Not saved')
            expect(hint).to_contain_text('Studio is not running')
            page.unroute('**/save')
            expect(save).to_have_text('Saved')
            self.assertEqual(saved(), count + 3)

            # switched off, and remembered
            page.uncheck('#autosave')
            page.click('#add')
            page.wait_for_timeout(2500)
            expect(save).to_have_text('Save')
            save.click()
            expect(save).to_have_text('Saved')
            page.reload()
            expect(page.locator('#autosave')).not_to_be_checked()
            page.check('#autosave')

            # what is locked or hidden is there again, for this project only and not in the plan
            page.click('#lock-structure'); page.click('#hide-furniture')
            expect(save).to_have_text('Saved')
            page.reload()
            expect(page.locator('#lock-structure')).to_have_attribute('aria-pressed', 'true')
            expect(page.locator('#hide-furniture')).to_have_attribute('aria-pressed', 'true')
            expect(hint).to_contain_text('Furniture still hidden')
            expect(page.locator('#drawing [data-id^="items-"]')).to_have_count(0)
            self.assertNotIn('hide', file.read_text(encoding='utf-8'))
            page.goto(f'http://{server.host}/p/_starter/')
            expect(page.locator('#hide-furniture')).to_have_attribute('aria-pressed', 'false')
            page.goto(f'http://{server.host}/p/flat/')
            page.click('#lock-structure'); page.click('#hide-furniture'); page.reload()
            expect(page.locator('#hide-furniture')).to_have_attribute('aria-pressed', 'false')

            # back to an earlier version and forward again, with nothing lost
            page.goto(f'http://{server.host}/p/flat/')
            now = saved()
            page.click('#openVersions')
            rows = page.locator('#versionsList li')
            expect(rows.last).to_contain_text(f'Furniture {count}, now {now}')
            expect(rows.last.locator('svg')).to_be_visible()
            rows.last.locator('button').click()
            expect(hint).to_contain_text('The plan is as it was on')
            self.assertEqual((saved(), page.evaluate('plan.items.length')), (count, count))
            page.click('#add')                                                          # a change right before the list opens is kept as well
            page.click('#openVersions')
            expect(rows.nth(1)).to_contain_text(f'Furniture {now}, now {count + 1}')
            rows.nth(1).locator('button').click()
            expect(hint).to_contain_text('The plan is as it was on')
            self.assertEqual(saved(), now)
            page.click('#openVersions')
            expect(rows.first).to_contain_text(f'Furniture {count + 1}, now {now}')
            expect(rows.filter(has_text='The same as now').locator('button').first).to_be_hidden()
            page.click('#closeVersions')

            # an example is not saved by itself
            example = (projects / '_starter/plan.yaml').read_text(encoding='utf-8')
            page.goto(f'http://{server.host}/p/_starter/')
            expect(page.locator('#autosaveRow')).to_be_hidden()
            expect(page.locator('#openVersions')).to_be_hidden()
            page.click('#add'); page.wait_for_timeout(2500)
            expect(save).to_have_text('Save a copy')
            self.assertEqual((projects / '_starter/plan.yaml').read_text(encoding='utf-8'), example)
            self.assertEqual((asked, errors), ([], []))
            browser.close()

    def test_building_guidelines(self):
        """A guideline is added, asks what the plan does not say, shows on the plan what does not fit, and the answers are saved with the plan."""
        plan = dict(name='Flat', ceiling=2700, outline=[[0, 0], [8000, 0], [8000, 5000], [0, 5000]], walls=[[0, 0, 8000, 100], [0, 4900, 8000, 5000], [0, 100, 100, 4900], [7900, 100, 8000, 4900]],
                    doors=[dict(at=[0, 2000, 100, 3000], swing='right', hinge='top')], rooms=[dict(name='Bedroom', rects=[[100, 100, 7900, 4900]])], outside=dict(plot=[-1000, -1000, 9000, 6000]))
        rules = dict(format=1, id='town', name='Town homes', edition=3, status='draft', ask=dict(zone=dict(text='Which zone', choices=['a', 'b'])), rules=[
            dict(id='front', title='Front setback', article='4', text='Stay back.', measure='setback', at='front', limits=[dict(when=dict(zone='a'), min=900), dict(min=3000)]),
            dict(id='size', title='Bedrooms', text='Large enough.', measure='room_area', only=['bedroom'], limits=dict(min=9)), dict(id='trees', title='Old trees', text='<b>They stay.</b>')])
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            projects = Path(folder) / 'projects'
            (projects / 'flat').mkdir(parents=True); (projects / 'flat/plan.yaml').write_text(yaml.safe_dump(plan, sort_keys=False), encoding='utf-8')
            file = Path(folder) / 'town.yaml'; file.write_text(json.dumps(rules), encoding='utf-8')
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(projects, None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime)
            page = browser.new_page()
            page.set_default_timeout(20000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://{server.host}/p/flat/')
            page.click('#browseGuides')
            state = page.locator('#guideState'); expect(state).to_have_text('Add a guideline to begin.')
            page.set_input_files('#guideFile', dict(name='bad.yaml', mimeType='text/yaml', buffer=b'rules: 1')); expect(page.locator('#guideNotes')).to_contain_text('not a guideline file')
            page.set_input_files('#guideFile', str(file)); expect(state).to_have_text('1 rule needs an answer')
            page.select_option('#guide-ask-town-zone', label='b'); page.select_option('#guide-ask-town-front', label='Bottom')
            expect(state).to_have_text('1 rule does not fit'); expect(page.locator('#drawing [data-guide]')).to_have_count(1); expect(page.locator('.guide-fails')).to_contain_text('1000 mm')
            page.click('.guidePlace'); expect(page.locator('.guidePlace[aria-current]')).to_have_count(1)
            page.locator('.guide-self > summary').click(); expect(page.locator('.guide-self')).to_contain_text('<b>They stay.</b>'); page.locator('.guide-self input').check()
            expect(page.locator('.guide-self > summary')).to_have_text('Check yourself (1 of 1 done)')
            want = [dict(id='town', edition='3', answers=dict(zone='b', front='bottom'), checked=['trees'])]; self.assertEqual(page.evaluate('all.guidelines'), want); self.assertEqual(yaml.safe_load(page.evaluate('yaml()'))['guidelines'], want)
            page.select_option('#guide-ask-town-zone', label='a'); expect(state).to_contain_text('fits the measured rules'); expect(page.locator('#drawing [data-guide]')).to_have_count(0)
            page.click('#undo'); expect(state).to_have_text('1 rule does not fit')

            # one panel at a time, and gone from this computer only after a second click
            page.evaluate('closeLists()'); expect(page.locator('#guidePanel')).to_be_hidden(); page.evaluate('showLayoutCheck(true)'); page.evaluate('showMaterials(true)'); page.evaluate("$('browseGuides').onclick()")
            self.assertEqual(page.evaluate("['layoutPanel','materials','guidePanel'].filter(i=>!$(i).hidden)"), ['guidePanel'])
            away = page.locator('#guideKnown button', has_text='Remove'); away.click(); self.assertTrue((Path(folder) / 'projects/.guidelines/town.yaml').is_file()); away.click()
            expect(page.locator('#guideNotes')).to_contain_text('not on this computer'); self.assertFalse((Path(folder) / 'projects/.guidelines/town.yaml').is_file())
            page.keyboard.press('Escape'); expect(page.locator('#guidePanel')).to_be_hidden()
            self.assertEqual(errors, [])
            browser.close()

    def test_check_the_layout(self):
        """The findings are on the plan and in a list, follow each change, and what is set aside stays away."""
        plan = dict(name='Flat', ceiling=2700, door_height=2100, outline=[[0, 0], [8000, 0], [8000, 5000], [0, 5000]],
                    walls=[[0, 0, 8000, 100], [0, 4900, 8000, 5000], [0, 100, 100, 4900], [7900, 100, 8000, 4900], [4000, 100, 4100, 4900]],
                    doors=[dict(at=[0, 2000, 100, 3000], swing='right', hinge='top'), dict(at=[4000, 2000, 4100, 2650], swing='right', hinge='top')],
                    rooms=[dict(name='Living room', rects=[[100, 100, 4000, 4900]]), dict(name='Study', rects=[[4100, 100, 7900, 4900]])],
                    items=[dict(type='desk', at=[6700, 3000, 7300, 4200], face='right')])
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            projects = Path(folder) / 'projects'
            (projects / 'flat').mkdir(parents=True); (projects / 'flat/plan.yaml').write_text(yaml.safe_dump(plan, sort_keys=False), encoding='utf-8')
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(projects, None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime)
            page = browser.new_page()
            page.set_default_timeout(20000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://{server.host}/p/flat/')
            page.click('#browseLayout')
            state, rows = page.locator('#layoutState'), page.locator('#layoutList li')
            door, desk = rows.filter(has_text='D2 from'), rows.filter(has_text='seat in Study').first
            expect(door).to_contain_text('610 mm · aim for 750 mm')
            expect(door).to_contain_text('Make its opening 140 mm wider.')
            expect(desk).to_contain_text('600 mm · aim for 900 mm')
            count = rows.count()
            expect(page.locator('#drawing [data-finding]')).to_have_count(count)
            expect(page.locator('#drawing image')).to_have_count(1)
            self.assertEqual(rows.locator('.pin').all_inner_texts(), [str(i + 1) for i in range(count)])
            self.assertTrue(page.evaluate("fetch('/layout',{method:'POST',body:'{}'}).then(r=>r.status===403)"))

            # a finding selects what it is about, and the list follows the change
            door.locator('button').first.click()
            self.assertEqual(page.evaluate('selected'), 'doors-1')
            expect(page.locator('#layoutList [aria-current]')).to_have_count(1)
            page.fill('#h', '900'); page.press('#h', 'Tab')
            expect(door).to_have_count(0)
            expect(state).to_contain_text('1 solved since you started')
            page.click('#undo')
            expect(door).to_have_count(1)

            # set aside, also the next time, and not in the plan
            before = page.evaluate('yaml()')
            door.locator('.aside').click()
            expect(door).to_have_count(0)
            expect(page.locator('#layoutAsideTitle')).to_have_text('Set aside (1)')
            self.assertEqual(page.evaluate('yaml()'), before)
            page.uncheck('#layoutFloor')
            expect(page.locator('#drawing image')).to_have_count(0)
            page.reload()
            page.click('#browseLayout')
            expect(page.locator('#layoutAsideTitle')).to_have_text('Set aside (1)')
            expect(page.locator('#layoutFloor')).not_to_be_checked()
            page.click('#layoutAsideTitle'); page.click('#layoutAside button')
            expect(door).to_have_count(1)

            # other targets for a workplace, and other units
            page.select_option('#layoutJudge', 'work')
            expect(door).to_contain_text('aim for 800 mm')
            expect(page.locator('#layoutVisitorsRow')).to_be_visible()
            page.evaluate("listFindings(units='m')")
            expect(door).to_contain_text('0.61 m · aim for 0.8 m')

            page.click('#closeLayout')
            expect(page.locator('#properties')).to_be_visible()
            expect(page.locator('#drawing [data-finding]')).to_have_count(0)
            self.assertEqual(errors, [])
            browser.close()

    def test_projects_and_saving(self):
        source = Path(__file__).resolve().parents[1] / 'projects'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            projects = base / 'projects'
            (projects / '_starter').mkdir(parents=True)
            (projects / '_starter/plan.yaml').write_text((source / '_starter/plan.yaml').read_text(encoding='utf-8'))
            cad.draw(model.load(plans.of('lagoon-apartment')), base, 'flat')
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(projects, None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime)
            page = browser.new_page()
            page.set_default_timeout(20000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://{server.host}/')
            expect(page.locator('#none')).to_be_visible()
            page.set_input_files('#file', base / 'flat.dxf')
            page.fill('#name', 'Sea view')
            page.click('#create')
            page.wait_for_url('**/p/sea-view/')
            expect(page.locator('#importNow')).to_be_enabled(timeout=20000)
            page.click('#importNow')
            expect(page.locator('#title')).to_have_text('Sea view')
            page.click('#save')
            expect(page.locator('#save')).to_have_text('Saved')
            file = projects / 'sea-view/plan.yaml'
            self.assertGreater(len(model.load(file).doors), 2)
            self.assertNotIn('data:image', file.read_text(encoding='utf-8'))
            page.reload()                                  # no warning, no second import, and the drawing is still there
            expect(page.locator('#drawing image')).to_be_visible()
            expect(page.locator('#importDialog')).to_be_hidden()
            expect(page.locator('#save')).to_be_disabled()
            count = len(yaml.safe_load(file.read_text(encoding='utf-8'))['items'])
            page.click('#add')
            expect(page.locator('#save')).to_have_text('Save')
            file.write_text(file.read_text(encoding='utf-8') + '# by hand\n')
            page.keyboard.press('Control+s')
            expect(page.locator('#saveHeading')).to_have_text('The plan changed on disk')
            self.assertEqual(len(yaml.safe_load(file.read_text(encoding='utf-8'))['items']), count)
            page.click('#saveGo')
            expect(page.locator('#save')).to_have_text('Saved')
            self.assertEqual(len(yaml.safe_load(file.read_text(encoding='utf-8'))['items']), count + 1)
            self.assertIn('# by hand', file.read_text(encoding='utf-8'))
            page.click('#undo')
            expect(page.locator('#save')).to_have_text('Save')
            page.click('#browseLighting')                  # a slider that is still held while saving
            move = "v=>{const i=document.querySelector('#light-exposure');i.value=v;i.dispatchEvent(new Event('input',{bubbles:true}));}"
            page.evaluate(move, 1.3)
            page.keyboard.press('Control+s')
            expect(page.locator('#save')).to_have_text('Saved')
            page.evaluate(move, 1.6)
            expect(page.locator('#save')).to_have_text('Save')
            page.click('#save')
            expect(page.locator('#save')).to_have_text('Saved')
            page.reload()                                  # more steps than undo keeps, before anything was saved here
            page.evaluate('()=>{for(let n=0;n<105;n++)edit(()=>{plan.items[0].at[0]+=1});while(past.length)document.querySelector("#undo").onclick();}')
            expect(page.locator('#save')).to_have_text('Save')
            page.click('#save')
            expect(page.locator('#save')).to_have_text('Saved')
            page.click('#home')
            expect(page.locator('#mine a')).to_have_count(1)
            page.click('#examples a')
            page.click('#add')
            page.click('#save')
            page.fill('#saveName', 'My copy')
            page.click('#saveGo')
            page.wait_for_url('**/p/my-copy/')
            self.assertEqual(model.load(projects / 'my-copy/plan.yaml').name, 'My copy')
            self.assertEqual((projects / '_starter/plan.yaml').read_text(encoding='utf-8'), (source / '_starter/plan.yaml').read_text(encoding='utf-8'))
            self.assertEqual(errors, [])
            browser.close()

    def test_build_files(self):
        source = Path(__file__).resolve().parents[1] / 'projects'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            projects = Path(folder) / 'projects'
            for name in ('_starter', 'flat'):
                (projects / name).mkdir(parents=True)
                (projects / name / 'plan.yaml').write_text((source / '_starter/plan.yaml').read_text(encoding='utf-8'))
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(projects, None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime)
            page = browser.new_page()
            page.set_default_timeout(30000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://{server.host}/p/flat/')
            count = len(yaml.safe_load((projects / 'flat/plan.yaml').read_text(encoding='utf-8'))['items'])
            page.click('#add')                             # saved first, so that the files belong to the plan on disk
            page.click('#exportMenu'); page.click('#buildFiles')
            expect(page.locator('#buildStatus')).to_contain_text('files are ready', timeout=60000)
            self.assertEqual(len(yaml.safe_load((projects / 'flat/plan.yaml').read_text(encoding='utf-8'))['items']), count + 1)
            expect(page.locator('#save')).to_have_text('Saved')
            with page.expect_download() as got:
                page.click('[aria-label="Download flat-floor-plan.dxf"]')
            self.assertEqual(got.value.suggested_filename, 'flat-floor-plan.dxf')
            self.assertEqual(Path(got.value.path()).read_bytes(), (projects / 'flat/output/flat-floor-plan.dxf').read_bytes())
            with page.expect_popup() as tour:
                page.click('[aria-label="Open flat-review.html"]')
            tour.value.on('pageerror', lambda error: errors.append(str(error)))
            tour.value.wait_for_load_state()
            self.assertTrue(tour.value.evaluate('()=>!!REVIEW.version'))
            page.click('#closeBuild')
            (projects / 'flat/plan.yaml').write_text((projects / 'flat/plan.yaml').read_text(encoding='utf-8') + '# by hand\n')
            page.click('#exportMenu'); page.click('#buildFiles')
            expect(page.locator('#buildStatus')).to_contain_text('changed outside this window')
            page.goto(f'http://{server.host}/p/_starter/')
            page.click('#exportMenu'); page.click('#buildFiles')                      # an example is copied before it is built
            expect(page.locator('#saveHeading')).to_have_text('Save a copy')
            self.assertFalse((projects / '_starter/output').exists())
            self.assertEqual(errors, [])
            browser.close()

    def test_firm_profile_and_details(self):
        source = Path(__file__).resolve().parents[1] / 'projects'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base, projects = Path(folder), Path(folder) / 'projects'
            (projects / 'flat').mkdir(parents=True)
            file = projects / 'flat/plan.yaml'
            file.write_text((source / '_starter/plan.yaml').read_text(encoding='utf-8'))
            Image.new('RGB', (1600, 400), '#105e57').save(base / 'ours.jpg')
            Image.new('RGB', (200, 200), '#aa3311').save(base / 'theirs.png')
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(places.Shelf(projects, firm=base / 'firm'), None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime)
            page = browser.new_page()
            page.set_default_timeout(30000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://{server.host}/')
            page.click('#firmTitle')
            page.fill('#firmName', 'Acme <Architects>')
            page.fill('#firmNote', 'For planning only.')
            page.set_input_files('#logoFile', base / 'ours.jpg')
            expect(page.locator('#logoShow')).to_be_visible()
            page.click('#firmSave')
            expect(page.locator('#firmStatus')).to_contain_text('Saved')
            page.reload()
            expect(page.locator('#firmTitle')).to_have_text('Your firm · Acme <Architects>')
            page.goto(f'http://{server.host}/p/flat/')
            before = file.read_text(encoding='utf-8')
            page.click('#openDetails')
            expect(page.locator('#firmNow')).to_contain_text('Acme <Architects>')
            page.click('#detailSave')                      # nothing changed
            expect(page.locator('#save')).to_have_text('Saved')
            page.click('#openDetails')
            page.fill('#detailName', 'Sea view')
            page.fill('#detailDate', '20 December 2026')
            page.select_option('#detailLanguage', 'de')
            page.fill('#detailNotes', 'First note\n\nCeiling is {2700}')
            page.click('#detailSave')
            expect(page.locator('#title')).to_have_text('Sea view')
            page.click('#exportMenu'); page.click('#buildFiles')
            expect(page.locator('#buildStatus')).to_contain_text('files are ready', timeout=60000)
            page.click('#closeBuild')
            plan = yaml.safe_load(file.read_text(encoding='utf-8'))
            self.assertEqual((plan['name'], plan['date'], plan['notes']), ('Sea view', '20 December 2026', ['First note', 'Ceiling is {2700}']))
            self.assertEqual((plan['language'], plan['schema']), ('de', ids.SCHEMA))
            self.assertNotIn('brand', plan)
            self.assertEqual(yaml.safe_load(before)['walls'], ids.plain(plan)['walls'])   # the walls as they were, each now with an id
            for kind in ('walls', 'items', 'rooms'):        # and their text too, with the comments in it
                part = lambda text: text.split(f'\n{kind}:')[1].split('\n\n')[0]
                self.assertEqual(part(before), re.sub(r'\{at: (\[[^]]*\]), id: wall-\w{6}\}|, id: \w+-\w{6}(?=\})', lambda q: q[1] or '', part(file.read_text(encoding='utf-8'))))
            self.assertIn('Acme &lt;Architects&gt;', (projects / 'flat/output/flat-tour.html').read_text(encoding='utf-8'))
            page.click('#openDetails')                     # one project for another firm
            page.select_option('#detailBrand', 'own')
            expect(page.locator('#detailFirm')).to_have_value('Acme <Architects>')
            page.fill('#detailFirm', 'Other firm')
            page.set_input_files('#detailLogo', base / 'theirs.png')
            page.uncheck('#detailCheck')
            page.wait_for_function("document.querySelector('#detailLogoShow').naturalWidth===200")
            page.click('#detailSave')
            self.assertEqual(page.evaluate('brandNow().firm'), 'Other firm')
            page.click('#save')
            expect(page.locator('#save')).to_have_text('Saved')
            mark = yaml.safe_load(file.read_text(encoding='utf-8'))['brand']
            self.assertEqual((mark['firm'], mark['disclaimer'], mark['site_check']), ('Other firm', 'For planning only.', False))
            self.assertTrue((projects / 'flat' / mark['logo']).is_file())
            page.click('#undo')
            self.assertEqual(page.evaluate('brandNow().firm'), 'Acme <Architects>')
            self.assertEqual(errors, [])
            browser.close()

    def test_client_photos(self):
        source = Path(__file__).resolve().parents[1] / 'projects'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base, projects = Path(folder), Path(folder) / 'projects'
            (projects / 'house').mkdir(parents=True)
            (projects / 'house/plan.yaml').write_text(plans.of('reef-house').read_text(encoding='utf-8'))
            Image.new('RGB', (3000, 2000), '#aa3311').save(base / 'study.png')
            (base / 'broken.jpg').write_text('not a picture', encoding='utf-8')
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(projects, None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime)
            page = browser.new_page()
            page.set_default_timeout(30000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://{server.host}/p/house/')
            page.click('#openPhotos')

            def choose(name, file):
                with page.expect_file_chooser() as picker:
                    page.click(f'[aria-label="{name}"]')
                picker.value.set_files(base / file)
            choose('Choose photo · First floor · Bathroom', 'broken.jpg')
            expect(page.locator('#photosStatus')).to_contain_text('could not be read')
            choose('Choose photo · First floor · Bathroom', 'study.png')
            expect(page.locator('#photosStatus')).to_contain_text('Added')
            page.wait_for_function("document.querySelector('.photoRow img')?.naturalWidth===360")
            page.click('#closePhotos')
            page.click('#undo')
            self.assertFalse(page.evaluate("yaml().includes('photos/photo-')"))
            page.click('#redo')
            page.click('#exportMenu'); page.click('#buildFiles')
            expect(page.locator('#buildStatus')).to_contain_text('files are ready', timeout=60000)
            self.assertEqual(len(list((projects / 'house/photos').iterdir())), 1)
            client = browser.new_page()
            client.goto((projects / 'house/output/house-packet.html').as_uri())
            client.click('nav [data-page=photos]')
            client.select_option('#scene', label='First floor / Bathroom')
            expect(client.locator('#caption')).to_have_text('First floor / Bathroom · Embedded image')
            self.assertEqual(client.evaluate("document.querySelector('#photo').naturalWidth"), 1920)
            page.click('#closeBuild')
            page.click('#openPhotos')
            page.click('[aria-label="Remove photo · First floor · Bathroom"]')
            expect(page.locator('.photoRow img')).to_have_count(0)
            self.assertEqual(errors, [])
            browser.close()

    def test_build_files_with_the_360_tour(self):
        """Ticked once and remembered: it starts when the other files are ready, one can edit meanwhile, and it joins the list."""
        import test_pano
        go, told, wrong = threading.Event(), [], ['']

        def drawn(*args, **more):
            told.append(args[5])                                           # the width of its pictures
            go.wait(60)
            return test_pano.drawn(*args, **more)
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime, patch('drafttour.render.run', side_effect=drawn), patch('drafttour.render.missing', side_effect=lambda *a: wrong[0]):
            projects = Path(folder)
            (projects / 'flat').mkdir()
            (projects / 'flat/plan.yaml').write_text(yaml.safe_dump(test_pano.plan()), encoding='utf-8')
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            self.addCleanup(go.set)
            server.desk = studio.Desk(projects, None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime)
            page, errors = browser.new_page(), []
            page.set_default_timeout(30000)
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://{server.host}/p/flat/')
            ready = lambda: expect(page.locator('#buildStatus')).to_contain_text('files are ready', timeout=60000)
            row = page.locator('.built', has_text='flat-360.html')

            page.click('#exportMenu'); page.click('#buildFiles')                                      # not ticked: nothing more is made
            ready()
            expect(page.locator('#aroundToo')).not_to_be_checked()
            expect(page.locator('#aroundNow')).to_be_hidden()
            self.assertEqual(told, [])
            page.check('#aroundToo')                                       # ticked when the files are there: it waits for the button
            page.select_option('#aroundQuality', 'draft')
            expect(page.locator('#aroundNow')).to_be_visible()
            self.assertEqual(told, [])
            page.click('#closeBuild')

            page.reload()
            page.click('#exportMenu'); page.click('#buildFiles')                                      # remembered, and it starts by itself
            ready()
            expect(page.locator('#aroundStatus')).to_contain_text('Making the 360° tour')
            page.evaluate("TALK.use('de',GERMAN)".replace('GERMAN', (Path(studio.__file__).parent / 'languages/studio/de.json').read_text(encoding='utf-8')))
            expect(page.locator('#aroundStatus')).to_have_text(re.compile(r'^Der 360°-Rundgang wird erstellt · \d+%.*Sie können dieses Fenster schließen und weiterarbeiten\.$'))
            expect(page.locator('#buildAround label')).to_have_text('Auch den 360°-Rundgang erstellen')
            page.evaluate("TALK.use('en',{})")
            expect(page.locator('#aroundStatus')).to_contain_text('Making the 360° tour')
            expect(page.locator('#aroundQuality')).to_be_disabled()
            expect(page.locator('#jobDialog')).to_be_hidden()
            expect(row).to_have_count(0)
            go.set()
            expect(page.locator('#aroundStatus')).to_have_text('The 360° tour is ready.')
            expect(page.locator('#jobDialog')).to_be_hidden()
            self.assertEqual(told, [1024])
            self.assertEqual(page.evaluate("[...document.querySelectorAll('#buildList h3')].findIndex(h=>h.compareDocumentPosition([...document.querySelectorAll('.built')].find(r=>r.textContent.includes('flat-360')))&2)"), 1)      # still under the first heading
            with page.expect_popup() as tour:
                row.locator('a', has_text='Open').click()
            expect(tour.value.locator('#help')).to_contain_text('Drag to look around')
            tour.value.close()
            page.click('#closeBuild')

            go.clear()                                                     # closed meanwhile: the window of the work comes when it is ready
            page.click('#exportMenu'); page.click('#buildFiles')
            ready()
            expect(page.locator('#aroundStatus')).to_contain_text('Making the 360° tour')
            page.click('#closeBuild')
            expect(page.locator('#jobPill')).to_be_visible()
            page.click('#exportMenu'); page.click('#buildFiles')                                      # and built again while it is made
            ready()
            expect(page.locator('#aroundStatus')).to_contain_text('of the plan as it was before')
            page.wait_for_timeout(1500)                                    # not only until the next word of how far it is
            expect(page.locator('#aroundStatus')).to_contain_text('of the plan as it was before')
            page.click('#closeBuild')
            go.set()
            expect(page.locator('#jobText')).to_contain_text('The 360° tour is ready: 3 rooms.')
            page.click('#closeJob')

            wrong[0] = 'Install Blender or Node first.'                    # what is missing is said, and the files are there all the same
            page.click('#exportMenu'); page.click('#buildFiles')
            ready()
            expect(page.locator('#aroundStatus')).to_have_text('Install Blender or Node first.')
            expect(page.locator('#aroundNow')).to_be_visible()
            self.assertEqual(errors, [])
            browser.close()

    def test_the_360_tour(self):
        """Made from the dialog, then walked through: the names at the doors, the plan, the arrow keys, and the night."""
        import test_pano
        seen = {}

        def share(repo, page, key):
            seen['published'] = page
            return 'https://example.github.io/plans/tours/x/'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime, patch('drafttour.render.run', side_effect=test_pano.drawn), patch('drafttour.render.missing', return_value=''), \
                patch('drafttour.studio.publish', side_effect=share):
            projects = Path(folder)
            (projects / 'flat').mkdir()
            raw = test_pano.plan(lighting=dict(night=True))
            (projects / 'flat/plan.yaml').write_text(yaml.safe_dump(raw), encoding='utf-8')
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(projects, 'example/plans')
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime)
            page, errors = browser.new_page(), []
            page.set_default_timeout(20000)
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://{server.host}/p/flat/')
            page.click('#roomImages')
            expect(page.locator('#renderQuality option:checked')).to_have_text('Standard · 1280 px')
            page.select_option('#renderKind', 'tour')
            expect(page.locator('#renderRoom')).to_be_disabled()
            expect(page.locator('#renderQuality option:checked')).to_have_text('Standard · 2048 px')
            expect(page.locator('#renderStatus')).to_contain_text('It has Day and Night. Some call it a 720° tour.')
            page.click('#renderNow')
            expect(page.locator('#jobText')).to_contain_text('The 360° tour is ready: 3 rooms, by day and at night.')
            made = projects / 'flat/output/flat-360.html'
            self.assertTrue(made.is_file())
            page.click('#sharePano')
            expect(page.locator('#tourStatus')).to_contain_text('flat-360.html')
            expect(page.locator('#tourCheck')).to_be_hidden()
            page.click('#confirmPublish')
            expect(page.locator('#publicLink')).to_have_text('https://example.github.io/plans/tours/x/')
            self.assertEqual(seen['published'], made.read_bytes())
            page.click('#closeTour')
            page.click('#generateTour')                    # the 3D tour is made as before
            expect(page.locator('#tourStatus')).to_contain_text('-tour.html')
            expect(page.locator('#tourCheck')).to_be_visible()

            for size in (dict(width=1100, height=750), dict(width=390, height=844)):
                walk = browser.new_page(viewport=size)
                walk.set_default_timeout(20000)
                walk.on('pageerror', lambda error: errors.append(str(error)))
                walk.goto(made.as_uri())
                expect(walk.locator('#help')).to_contain_text('Drag to look around')
                expect(walk.locator('#view option:checked')).to_have_text('Hall')
                walk.locator('#ways button').focus()
                walk.keyboard.press('Shift')               # as with the Tab key: what has the focus is turned to
                walk.evaluate('turnTo(views[0].links[0])')
                door = walk.get_by_role('button', name='Go to Study')
                door.click()
                expect(walk.locator('#view option:checked')).to_have_text('Study')
                self.assertAlmostEqual(walk.evaluate('heading'), walk.evaluate('views[0].links[0].turn'))    # one goes on looking the way one went
                expect(walk.locator('#map .room.here')).to_have_count(1)
                walk.wait_for_function('!fading')
                self.assertEqual(walk.evaluate('balls.filter(b=>b.visible).length'), 1)
                before = walk.evaluate('heading')
                walk.focus('#sphere')
                walk.keyboard.press('ArrowRight')
                self.assertGreater(walk.evaluate('heading'), before)
                lit = lambda: walk.evaluate("""()=>{const c=document.createElement('canvas').getContext('2d');c.drawImage(balls[front].material.map.image,0,0,1,1);return c.getImageData(0,0,1,1).data[0]}""")
                day = lit()
                walk.click('#night')
                expect(walk.locator('#night')).to_have_attribute('aria-pressed', 'true')
                walk.wait_for_function('night&&!fading')
                walk.wait_for_timeout(300)
                self.assertGreater(day, lit() + 80)
                walk.locator('#map .spot').nth(2).click()  # the store, which has no door
                expect(walk.locator('#view option:checked')).to_have_text('Store')
                expect(walk.locator('#ways button')).to_have_count(0)
                walk.click('#plan')
                expect(walk.locator('#map')).to_be_hidden()
                self.assertFalse(walk.evaluate('document.documentElement.scrollWidth>innerWidth'))
                walk.close()
            self.assertEqual(errors, [])
            browser.close()

    def test_long_jobs(self):
        source = Path(__file__).resolve().parents[1] / 'projects'
        go = threading.Event()

        def slow(task, text):
            for part in (.1, .4):
                task.at(part, text)
            while not go.wait(.05):
                task.check()

        def pictures(m, out, rooms, still, panorama, width, samples, job):
            slow(job, 'Hall')
            (out / 'gallery.html').write_text('<title>Gallery</title>', encoding='utf-8')
            return [1, 2, 3]

        def light(m, project, bake, samples, job=None):
            if not bake:
                return None, 'simple'
            slow(job, 'Light on the floor')
            return 'x', 'baked'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime, patch('drafttour.render.run', pictures), patch('drafttour.render.missing', return_value=''), \
                patch('drafttour.bake.light', light), patch('drafttour.bake.missing', side_effect=['Install Blender first.', '', '']), \
                patch('drafttour.bake.slow', return_value=True), patch('drafttour.render.slow', return_value=True), patch('drafttour.render.engine_for', return_value='photo'):
            projects = Path(folder)
            for name in ('flat', 'other'):
                (projects / name).mkdir()
                (projects / name / 'plan.yaml').write_text((source / '_starter/plan.yaml').read_text(encoding='utf-8'))
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(projects, None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime)
            page, other = browser.new_page(), browser.new_page()
            errors = []
            for p in (page, other):
                p.set_default_timeout(20000)
                p.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://{server.host}/p/flat/')
            page.click('#roomImages')
            expect(page.locator('#renderStatus')).to_contain_text('The camera stands where it shows the most of the room.')
            expect(page.locator('#renderStatus')).to_contain_text('on its processor')
            page.select_option('#renderKind', 'tour')
            expect(page.locator('#renderStatus')).to_contain_text('on its processor')
            page.select_option('#renderKind', 'still')
            page.select_option('#renderRoom', label='Every room')
            page.click('#renderNow')
            expect(page.locator('#jobText')).to_contain_text('Hall')
            page.click('#closeJob')                        # go on editing
            page.click('#add')
            expect(page.locator('#jobPill')).to_have_text('Pictures 40%')
            other.goto(f'http://{server.host}/p/other/')   # one job at a time, also from another window
            expect(other.locator('#jobPill')).to_be_hidden()
            other.click('#roomImages')
            other.click('#renderNow')
            expect(other.locator('#renderStatus')).to_contain_text('already busy')
            page.click('#save')
            expect(page.locator('#save')).to_have_text('Saved')
            page.reload()                                  # it is still there
            page.click('#jobPill')
            go.set()
            expect(page.locator('#jobText')).to_contain_text('3 pictures are ready')
            self.assertTrue((projects / 'flat/output/renders/gallery.html').is_file())
            with page.expect_popup() as gallery:
                page.click('#openGallery')
            expect(gallery.value).to_have_title('Gallery')
            page.click('#closeJob')
            go.clear()
            page.click('#browseLighting')
            page.click('#makeLight')
            expect(page.locator('#bakeStatus')).to_have_text('Install Blender first.')
            expect(page.locator('#bakeNow')).to_be_disabled()
            page.click('#closeBake')
            page.click('#makeLight')
            expect(page.locator('#bakeStatus')).to_contain_text('simple light')
            expect(page.locator('#bakeStatus')).to_contain_text('on its processor')
            expect(page.locator('#bakeQuality')).to_have_value('quick')
            page.click('#bakeNow')
            expect(page.locator('#jobText')).to_contain_text('Light on the floor')
            page.click('#jobStop')
            expect(page.locator('#jobText')).to_contain_text('Stopped.')
            expect(page.locator('#jobPill')).to_be_hidden()
            self.assertEqual(errors, [])
            browser.close()

    def test_check_and_headset(self):
        source = Path(__file__).resolve().parents[1] / 'projects'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime, patch('drafttour.serve.address', return_value='192.0.2.7'):
            projects = Path(folder)
            (projects / 'flat').mkdir()
            (projects / 'flat/plan.yaml').write_text((source / '_starter/plan.yaml').read_text(encoding='utf-8'))
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(projects, None)
            self.addCleanup(server.desk.headset.stop)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime)
            page = browser.new_page()
            page.set_default_timeout(60000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://{server.host}/p/flat/')
            page.click('#exportMenu'); page.click('#buildFiles')
            page.click('#buildCheck')                      # the real check, of the real tour
            expect(page.locator('#jobText')).to_contain_text(re.compile('Everything works|to look at'), timeout=120000)
            found = re.findall(r'<li>(.*?)</li>', (projects / 'flat/output/check/check.html').read_text(encoding='utf-8'))
            self.assertEqual(found, [])                        # says what is wrong, not only how much
            expect(page.locator('#jobText')).to_contain_text('Everything works')
            self.assertTrue((projects / 'flat/output/check/check.html').is_file())
            with page.expect_popup() as report:
                page.click('#openGallery')
            expect(report.value).to_have_title('Tour check')
            page.click('#closeJob')
            page.click('#generateTour')
            page.click('#tourHeadset')
            expect(page.locator('#headsetUrl')).to_contain_text('https://192.0.2.7:')
            expect(page.locator('#headsetStatus')).to_contain_text('Waiting')
            page.reload()
            page.click('#headsetPill')
            page.click('#stopHeadset')
            expect(page.locator('#headsetStatus')).to_contain_text('not shown any more')
            page.click('#closeHeadset')
            expect(page.locator('#headsetPill')).to_be_hidden()
            self.assertEqual(errors, [])
            browser.close()

    def test_team(self):
        from drafttour import places, team
        source = Path(__file__).resolve().parents[1] / 'projects'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            data = Path(folder)
            (data / 'projects/flat').mkdir(parents=True)
            (data / 'projects/flat/plan.yaml').write_text((source / '_starter/plan.yaml').read_text(encoding='utf-8'))
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(places.Shelf(data / 'projects', None, data / 'firm'), None, ['headset'], team.Team('one for all', data))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser, pages, errors = launch(runtime), [], []
            for name in ('Aisha', 'Ben'):
                page = browser.new_context().new_page()
                page.set_default_timeout(20000)
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.on('dialog', lambda dialog: dialog.accept())
                page.goto(f'http://127.0.0.1:{server.server_port}/p/flat/')
                page.fill('[name=name]', name)
                page.fill('[name=password]', 'one for all')
                page.click('button')
                expect(page.locator('#save')).to_be_visible()
                if name == 'Aisha':
                    page.wait_for_function('DATA.studio.locked===false')
                pages.append(page)
            a, b = pages
            expect(b.locator('#seatHeading')).to_have_text('Aisha is editing this project')
            b.click('#closeSeat')
            expect(b.locator('#save')).to_have_text('Save a copy')
            self.assertTrue(b.evaluate("$('publishTour').hidden"))
            a.click('#add')
            a.click('#save')
            expect(a.locator('#save')).to_have_text('Saved')
            b.click('#seatPill')
            asked, held = [], []                           # his page comes back slowly: what it asks after it loaded again has to wait
            def gate(route):
                asked.append(1); route.continue_() if len(asked) == 1 else held.append(route)
            b.route('**/seat', gate)
            b.evaluate('window.before=true')
            b.click('#seatTake')                           # loads the plan that Aisha saved, and keeps the seat
            b.wait_for_function('!window.before&&typeof DATA!=="undefined"')
            for _ in range(100):
                if held: break
                b.wait_for_timeout(100)
            self.assertTrue(held)
            a.click('#add')
            a.click('#save')
            expect(a.locator('#saveText')).to_contain_text('Ben is editing')
            for route in held: route.continue_()
            b.unroute('**/seat', gate)
            b.wait_for_function('DATA.studio.locked===false')
            expect(b.locator('#seatPill')).to_be_hidden()
            expect(b.locator('#save')).to_have_text('Saved')
            a.click('#closeSave')
            expect(a.locator('#seatPill')).to_have_text('Ben is editing')
            if a.locator('#seatDialog').is_visible():
                a.click('#closeSeat')
            a.click('#save')
            a.fill('#saveName', 'Flat B')
            a.click('#saveGo')
            a.wait_for_url('**/p/flat-b/')
            b.click('#home')
            expect(b.locator('.busy')).to_have_text('Aisha is editing')
            self.assertEqual(server.desk.studio('flat').seat.holder(), '')        # Ben left it by leaving the page
            b.click('#out button')
            expect(b.locator('[name=password]')).to_be_visible()
            self.assertEqual(errors, [])
            browser.close()

    def test_older_projects_can_be_moved(self):
        starter = (Path(__file__).resolve().parents[1] / 'projects/_starter/plan.yaml').read_text(encoding='utf-8')
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            own, program = Path(folder) / 'data/projects', Path(folder) / 'program'
            for name in ('_starter', 'beach-flat'):
                (program / name).mkdir(parents=True)
                (program / name / 'plan.yaml').write_text(starter, encoding='utf-8')
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            server.desk = studio.Desk(places.Shelf(own, program), None)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = launch(runtime)
            page, home = browser.new_page(), browser.new_page()
            page.set_default_timeout(20000)
            page.goto(f'http://{server.host}/p/beach-flat/')
            page.click('#add')
            home.goto(f'http://{server.host}/')
            expect(home.locator('#moveText')).to_contain_text('1 project is still inside the program folder')
            home.click('#bring')
            expect(home.locator('#move')).to_be_hidden()
            expect(home.locator('#mine a')).to_have_count(1)
            page.click('#save')                            # the window that was open all along
            expect(page.locator('#save')).to_have_text('Saved')
            self.assertEqual(len(list((own / 'beach-flat/backups').iterdir())), 1)
            self.assertEqual([p.name for p in program.iterdir()], ['_starter'])
            browser.close()

    def test_drop_and_trace(self):
        root = Path(__file__).resolve().parents[1]
        plan = model.load(root / 'projects/_starter/plan.yaml')
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            editor.write(plan, base / 'editor.html')
            cad.draw(plan.floors[0], base, 'studio')
            drawing = Image.new('RGB', (800, 600), 'white')
            pen = ImageDraw.Draw(drawing)
            pen.rectangle((50, 100, 299, 114), fill='black')
            pen.rectangle((390, 100, 749, 114), fill='black')
            pen.line((300, 115, 300, 204), fill='black', width=2)
            drawing.save(base / 'drawing.png')
            browser = launch(runtime)
            page = browser.new_page()
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            page.set_default_timeout(5000)
            page.evaluate("""text=>{
              const files=new DataTransfer();
              files.items.add(new File([text],'studio.dxf'));
              window.dispatchEvent(new DragEvent('drop',{dataTransfer:files}));
            }""", (base / 'studio.dxf').read_text(encoding='utf-8'))
            expect(page.locator('#summary')).to_contain_text('8000 × 6000 mm')
            page.click('#importNow')
            expect(page.locator('#title')).to_have_text('studio')
            page.click('#undo')
            expect(page.locator('#title')).to_have_text(plan.name)
            page.click('#importFile')
            page.set_input_files('#file', base / 'drawing.png')
            expect(page.locator('#paper image')).to_be_visible()
            page.fill('#known', '8000')
            page.click('#detect')
            expect(page.locator('#matchCount')).to_contain_text('1 wall · 1 door')
            page.locator('[data-match="0:0"]').click()
            expect(page.locator('#matchCount')).to_contain_text('0 doors')
            page.click('#manualTrace')
            page.click('#importNow')
            expect(page.locator('#drawing image')).to_be_visible()
            page.locator('#drawing').click(position={'x': 150, 'y': 150})
            page.locator('#drawing').click(position={'x': 150, 'y': 350})
            expect(page.locator('[data-id="walls-0"]')).to_be_visible()
            page.keyboard.press('Escape')
            with page.expect_download() as download:
                page.click('#export')
            draft = yaml.safe_load(download.value.path().read_text(encoding='utf-8'))
            self.assertEqual(len(draft['walls']), 1)
            self.assertEqual(draft['reference']['mm_per_px'], 10)
            model.parse(draft, base / 'draft.yaml')
            browser.close()

    def test_angled_walls_in_an_image(self):
        root = Path(__file__).resolve().parents[1]
        # 10 mm to a pixel: 10 x 8 m with the top right corner cut off at 45 degrees, a window and a door in the cut
        corner = [(100, 100), (800, 100), (1100, 400), (1100, 900), (100, 900)]
        inside = [(120, 120), (792, 120), (1080, 408), (1080, 880), (120, 880)]
        at = lambda u, v: (800 + (u - v) * .70711, 100 + (u + v) * .70711)
        block = lambda a, b: [at(a, -2), at(b, -2), at(b, 22), at(a, 22)]

        def house(solid):
            im = Image.new('L', (3600, 3000), 255)         # drawn three times as large, for smooth edges
            pen = ImageDraw.Draw(im)
            big = lambda pts: [(x * 3, y * 3) for x, y in pts]
            line = lambda *pts: pen.line(big(pts), fill=0, width=4)
            if solid:
                pen.polygon(big(corner), fill=0)
                pen.polygon(big(inside), fill=255)
                pen.polygon(big(block(60, 180)), fill=255)
                for v in (0, 10, 20):
                    line(at(60, v), at(180, v))
            else:
                line(*corner, corner[0])
                line(*inside, inside[0])
            pen.polygon(big(block(240, 330)), fill=255)
            if not solid:
                for u in (240, 330):
                    line(at(u, 0), at(u, 20))
            line(at(240, 20), at(240, 110))
            x, y = at(240, 20)
            pen.arc([(x - 90) * 3, (y - 90) * 3, (x + 90) * 3, (y + 90) * 3], 45, 135, fill=0, width=4)
            for k in range(8):                             # a slanted pattern is not a wall
                line((200 + 30 * k, 600), (400 + 30 * k, 800))
            line((500, 300), (640, 380), (600, 450), (460, 370), (500, 300))
            return im.resize((1200, 1000), Image.LANCZOS)
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            for solid in (True, False):
                with self.subTest(solid=solid):
                    house(solid).save(base / 'house.png')
                    editor.write(model.load(plans.of('lagoon-apartment')), base / 'editor.html')
                    page = browser.new_page()
                    page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
                    page.set_default_timeout(5000)
                    page.click('#importFile')
                    page.set_input_files('#file', base / 'house.png')
                    expect(page.locator('#paper image')).to_be_visible()
                    page.fill('#known', '12000')
                    page.click('#detect')
                    expect(page.locator('#matchCount')).to_contain_text('5 walls · 1 door' + (' · 1 window' if solid else ''))
                    page.locator('#paper polygon').first.click()             # leave the angled wall out, and take it back
                    expect(page.locator('#matchCount')).to_contain_text('4 walls · 0 doors')
                    page.locator('#paper polygon').first.click()
                    page.click('#importNow')
                    with page.expect_download() as download:
                        page.click('#export')
                    draft = yaml.safe_load(download.value.path().read_text(encoding='utf-8'))
                    model.parse(draft, base / 'draft.yaml')
                    wall, = [w for w in ids.plain(draft)['walls'] if isinstance(w, dict)]
                    self.assertAlmostEqual(wall['thickness'], 200, delta=25)
                    for got, real in zip(sorted(wall['path']), ([6930, 70], [9930, 3070])):
                        self.assertLess(max(abs(a - b) for a, b in zip(got, real)), 60)
                    door, = draft['doors']
                    self.assertEqual((door['swing'], door['hinge']), ('left', 'left'))
                    near = lambda o, a, b: all(abs(p - (q - 100) * 10) < 60 for p, q in zip(o['line'], (*at(a, 10), *at(b, 10))))
                    self.assertTrue(near(door, 240, 330), door)
                    if solid:
                        self.assertTrue(near(draft['windows'][0], 60, 180), draft['windows'])
                    page.close()
            browser.close()

    def test_stairs_leave_the_doors_free(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), base / 'editor.html')
            page = browser.new_page()
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            def export():
                with page.expect_download() as download:
                    page.click('#export')
                return download.value.path().read_text(encoding='utf-8')
            before = export()
            page.click('#browseLevels')
            page.click('#addLevel')
            page.select_option('#floor', '0')
            def put(shape, up, x, y, w, d):
                page.select_option('#stairShape', shape)
                page.select_option('#stairUp', up)
                for field, value in zip(('X', 'Y', 'W', 'D'), (x, y, w, d)):
                    page.fill(f'#stair{field}', str(value))
                page.click('#saveStair')
                return page.locator('#floorNote')
            expect(put('u', 'down', 1200, 2200, 2100, 3400)).to_contain_text('block the way to')    # in front of the entrance
            expect(put('straight', 'up', 2200, 1000, 900, 3600)).to_contain_text('block the way to') # against its open leaf
            self.assertEqual(page.evaluate('M.stairs.length'), 0)
            expect(put('straight', 'down', 2700, 900, 900, 4000)).to_contain_text('Connected')
            after = export()
            (base / 'draft.yaml').write_text(after, encoding='utf-8')
            m = model.load(base / 'draft.yaml')
            self.assertEqual(len(m.floors[0].stairs), 1)
            self.assertEqual([w for f in m.floors for w in f.warnings if 'open door' in w or 'reached' in w], [])
            self.assertGreater(after.count('\n'), before.count('\n'))        # one thing to a line, as before the change
            self.assertLess(max(map(len, after.splitlines())), 400)
            text = {line.strip() for line in after.splitlines()}
            kept = before.split('\ntour:')[0]                                 # the new room joins the tour
            self.assertEqual([line for line in kept.splitlines() if line.strip() and line.strip() not in text], [])
            page.check('#stairTimber'); page.fill('#stairColor', '#704020'); page.click('#saveStair')         # of timber, in a colour of its own
            m = model.parse(yaml.safe_load(page.evaluate('planYaml()')), root / 'projects/_starter/plan.yaml'); self.assertEqual(m.floors[0].stairs[0].color, '#704020')
            mine, his = page.evaluate('tourData()')['floors'], [web.data(f, m.floors) for f in m.floors]
            for key, i in (('stairs', 0), ('voids', 1)): self.assertEqual((mine[i][key][0]['color'], his[i][key][0]['color']), ('#704020', '#704020'))
            page.evaluate('makeModel(true)')
            page.select_option('#stairShape', 'spiral'); expect(page.locator('#stairWoodRow')).to_be_hidden(); page.select_option('#stairShape', 'straight')
            page.uncheck('#stairTimber'); page.click('#saveStair'); self.assertNotIn('color', page.evaluate('plan.stairs[0]'))
            browser.close()

    def test_stairs_from_a_scan(self):
        root = Path(__file__).resolve().parents[1]

        def scan(specs, arrow=True, tiles=False):
            sheet = Image.new('RGB', (1160, 960), 'white')                 # 10 mm to a pixel, the building starts at 800, 800
            pen = ImageDraw.Draw(sheet)
            at = lambda *v: [(u + 800) / 10 for u in v]
            for wall in [(0, 0, 10000, 200), (0, 7800, 10000, 8000), (0, 0, 200, 8000), (9800, 0, 10000, 8000)]:
                pen.rectangle(at(*wall), fill='black')
            for spec in specs:
                made = stairs.build(spec['at'], spec['up'], spec.get('shape', 'straight'), spec.get('turn', 'right'), spec.get('width'), 3000)
                lines = stairs.symbol(made)
                for line in lines if arrow else lines[:-2]:
                    pen.line(at(*line), fill=(120, 120, 120))
            for i in range(11 if tiles else 0):
                pen.line(at(6000 + 300 * i, 1000, 6000 + 300 * i, 4000), fill='black')
                pen.line(at(6000, 1000 + 300 * i, 9000, 1000 + 300 * i), fill='black')
            return sheet
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            editor.write(model.load(plans.of('lagoon-apartment')), base / 'editor.html')
            page = browser.new_page()
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            page.set_default_timeout(5000)

            def read(sheet):
                sheet.save(base / 'scan.png')
                page.click('#importFile')
                page.set_input_files('#file', base / 'scan.png')
                expect(page.locator('#paper image')).to_be_visible()
                page.fill('#known', str(sheet.width * 10))
                page.click('#detect')
                expect(page.locator('#matchCount')).to_contain_text('4 walls · 0 doors')   # steps are not walls
                return page.evaluate('pendingFile.matches.stairs')
            for shape, at, width in (('straight', [2000, 1500, 3000, 5700], None), ('u', [200, 200, 2300, 3700], None), ('l', [3000, 2000, 6200, 5200], 1000), ('three', [3000, 2000, 6100, 4600], 1000)):
                for up in stairs.AHEAD:
                    for turn in ('left', 'right') if shape != 'straight' else (None,):
                        box = at if up in ('up', 'down') else [at[1], at[0], at[3], at[2]]
                        spec = {k: v for k, v in dict(at=box, up=up, shape=shape, turn=turn, width=width).items() if v}
                        with self.subTest(**spec):
                            [found] = read(scan([spec]))
                            self.assertEqual((found['shape'], found['up'], found.get('turn'), found['sure']), (shape, up, turn, True))
                            self.assertLess(max(abs(a - b - 800) for a, b in zip(found['at'], box)), 45)
                            page.click('#cancelImport')
            self.assertEqual(read(scan([], tiles=True)), [])
            page.click('#cancelImport')

            # it waits as a comment, and is offered once there is a floor above
            spec = dict(at=[2000, 1500, 3000, 5700], up='up')
            [found] = read(scan([spec], arrow=False))
            self.assertFalse(found['sure'])
            page.click('#importNow')

            def export():
                with page.expect_download() as download:
                    page.click('#export')
                return download.value.path().read_text(encoding='utf-8')
            waiting = export()
            self.assertIn('# stairs:', waiting)
            self.assertIn('check which way is up', waiting)
            self.assertNotIn('stairs', yaml.safe_load(waiting))
            page.click('#browseLevels')
            expect(page.locator('#floorNote')).to_contain_text('The scan shows a staircase')
            page.click('#addLevel')
            page.select_option('#floor', '0')
            expect(page.locator('#floorNote')).to_contain_text('check the direction')
            if page.input_value('#stairUp') == 'down':
                page.click('#turnStair')
            page.click('#saveStair')
            expect(page.locator('#floorNote')).to_contain_text('Connected')
            done = export()
            self.assertNotIn('# stairs:', done)
            (base / 'draft.yaml').write_text(done, encoding='utf-8')
            [made] = model.load(base / 'draft.yaml').floors[0].stairs
            self.assertLess(max(abs(a - b) for a, b in zip(made.at, spec['at'])), 45)
            self.assertGreater(made.line[0][1], made.line[-1][1])          # climbs up the page
            browser.close()

    def test_own_models(self):
        root = Path(__file__).resolve().parents[1]
        good = models.find('armchair', None).read_bytes()
        size = struct.unpack_from('<I', good, 12)[0]
        doc, data = json.loads(good[20:20 + size]), good[28 + size:]

        def glb(change):
            g, b = copy.deepcopy(doc), bytearray(data)
            change(g, b)
            text = json.dumps(g).encode()
            text += b' ' * (-len(text) % 4)
            return struct.pack('<4sII', b'glTF', 2, 28 + len(text) + len(b)) + struct.pack('<I4s', len(text), b'JSON') + text + struct.pack('<I4s', len(b), b'BIN\0') + b
        piece = doc['meshes'][0]['primitives'][0]

        def far(g, b):                                                     # a damaged texture coordinate
            a = g['accessors'][piece['attributes']['TEXCOORD_0']]
            struct.pack_into('<f', b, g['bufferViews'][a['bufferView']].get('byteOffset', 0) + a.get('byteOffset', 0), 1e30)

        def points(g, b):
            for mesh in g['meshes']:
                for p in mesh['primitives']:
                    p['mode'] = 0
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            editor.write(model.load(plans.of('lagoon-apartment')), base / 'editor.html')
            page = browser.new_page()
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            page.click('#browseFurniture')
            for name, raw, says in (
                    ('far', glb(far), 'Invalid model data'),
                    ('points', glb(points), 'no triangles'),
                    ('heavy', glb(lambda g, b: g['accessors'][piece['indices']].update(count=900000)), '200,000 triangles'),
                    ('scenes', glb(lambda g, b: g.pop('scenes')), 'Export it again'),
                    ('views', glb(lambda g, b: g.update(bufferViews=[])), 'Export it again'),
                    ('text', b'{"asset":', 'Export it again')):
                with self.subTest(name=name):
                    page.set_input_files('#modelFiles', [dict(name=name + '.glb', mimeType='model/gltf-binary', buffer=raw)])
                    expect(page.locator('#modelStatus')).to_contain_text(says)
                    page.evaluate("$('modelStatus').textContent=''")
            self.assertEqual(page.evaluate("Object.keys(library).filter(k=>k.startsWith('custom')).length"), 0)

            # dropped while the plan window is open
            page.click('#importFile')
            page.evaluate("""text => {
                const dt = new DataTransfer();
                dt.items.add(new File([Uint8Array.from(atob(text), c => c.charCodeAt(0))], 'My chair.glb'));
                window.dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true, cancelable: true}));
            }""", base64.b64encode(good).decode())
            expect(page.locator('#modelStatus')).to_contain_text('Custom my chair')
            expect(page.locator('#importDialog')).to_be_hidden()
            expect(page.locator('#catalogList button[data-model=custom_my_chair]')).to_be_visible()
            browser.close()

    def test_picture_with_glass_cabins(self):
        """Pale windows, sliding doors, glass walls and furniture, in the style and size of a drawing sent as a small picture."""
        root = Path(__file__).resolve().parents[1]
        im = Image.new('RGB', (3600, 2700), 'white')       # drawn three times as large. 15 mm to a pixel in the end, the corner at 100, 100
        pen = ImageDraw.Draw(im)
        at = lambda *v: [(u / 15 + 100) * 3 for u in v]
        wall = lambda *v: pen.rectangle(at(*v), fill=(66, 74, 84))
        line = lambda *v, c=0, w=3: pen.line(at(*v), fill=c if isinstance(c, tuple) else (c, c, c), width=w)
        red, blue, grey = (190, 60, 50), (120, 170, 215), (200, 200, 205)
        for box in [(0, 0, 12000, 150), (0, 0, 150, 9000), (11850, 0, 12000, 9000), (0, 8850, 12000, 9000), (7000, 150, 7100, 4000), (7000, 3900, 11850, 4000)]:
            wall(*box)
        for x in (1500, 4500, 8500):                       # windows
            pen.rectangle(at(x, 0, x + 1500, 150), fill='white')
            for d in (0, 75, 150): line(x, d, x + 1500, d, c=blue)
        pen.rectangle(at(7500, 3890, 8400, 4010), fill='white')      # a door that swings, close to the corner
        line(7500, 3000, 7500, 3900, c=red, w=4)
        x, y, r = *at(7500, 3900), 900 / 5
        pen.arc([x - r, y - r, x + r, y + r], 270, 360, fill=red, width=4)
        pen.rectangle(at(10000, 3890, 10900, 4010), fill='white')    # one that slides to the left
        pen.rectangle(at(9060, 4020, 10010, 4065), outline=red, width=3)
        pen.rectangle(at(11840, 5500, 12010, 7300), fill='white')    # two that slide apart outside
        pen.rectangle(at(12015, 4580, 12060, 5510), outline=red, width=3)
        pen.rectangle(at(12015, 7290, 12060, 8220), outline=red, width=3)
        line(150, 6000, 4000, 6000)                        # two glass cabins in the corner
        line(150, 7400, 4000, 7400)
        line(4000, 6000, 4000, 6500), line(4000, 7300, 4000, 8850)
        pen.rectangle(at(3930, 5600, 3975, 6510), outline=red, width=3)
        for x in (1000, 2200, 3400):                       # desks
            pen.rectangle(at(x, 150, x + 1200, 3750), outline=grey, width=3)
        line(7100, 2000, 11850, 2000, c=150)               # a size with ticks
        for x in (7100, 11850): line(x - 100, 2100, x + 100, 1900, c=150)
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            im.resize((1200, 900), Image.LANCZOS).save(base / 'cabins.jpg', quality=88)
            browser = launch(runtime)
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), base / 'editor.html')
            page = browser.new_page()
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            page.set_default_timeout(5000)
            page.click('#importFile')
            page.set_input_files('#file', base / 'cabins.jpg')
            expect(page.locator('#known')).to_have_value('')           # the size of the open plan says nothing about this picture
            expect(page.locator('#detect')).to_be_disabled()
            expect(page.locator('#importNow')).to_be_disabled()
            expect(page.locator('#summary')).to_contain_text('Set the scale first')
            page.fill('#known', '6000')
            expect(page.locator('#importNow')).to_have_text('Import without walls')
            page.click('#detect')
            expect(page.locator('#scaleCheck')).to_contain_text('mm thick')
            page.fill('#known', '18000')
            page.click('#detect')
            expect(page.locator('#matchCount')).to_have_text('6 walls · 4 doors · 3 windows · 3 glass walls')
            expect(page.locator('#scaleCheck')).to_be_hidden()
            expect(page.locator('#importNow')).to_have_text('Import plan')
            page.click('#importNow')
            with page.expect_download() as download:
                page.click('#export')
            draft = yaml.safe_load(download.value.path().read_text(encoding='utf-8'))
            built = model.parse(copy.deepcopy(draft), base / 'draft.yaml').floors[0]
            self.assertEqual(sorted(bool(d.get('slide')) for d in draft['doors']), [False, True, True, True])
            self.assertEqual([d['double'] for d in draft['doors'] if d.get('double')], [True])
            near = lambda a, b: max(abs(x - y) for x, y in zip(a, b)) <= 45
            for real in ([150, 6000, 4000, 6000], [150, 7400, 4000, 7400], [4000, 6000, 4000, 8850]):
                self.assertTrue(any(near(p['line'], real) for p in draft['partitions']), (real, draft['partitions']))
            self.assertEqual(sum(d.screen for d in built.doors), 1)    # the cabin door stands in the glass
            browser.close()

    def test_picture_footprint(self):
        """An L-shaped building: the draft takes the shape of its walls, not the box around them."""
        root = Path(__file__).resolve().parents[1]
        im = Image.new('RGB', (1400, 1400), 'white')       # 10 mm to a pixel, the corner at 200, 200
        pen = ImageDraw.Draw(im)
        at = lambda *v: [u / 10 + 200 for u in v]
        for box in [(0, 0, 10000, 200), (9800, 0, 10000, 6000), (4000, 5800, 10000, 6000), (4000, 5800, 4200, 10000),
                    (0, 9800, 4200, 10000), (0, 0, 200, 4500), (0, 5300, 200, 10000), (4000, 200, 4100, 3000)]:
            pen.rectangle(at(*box), fill='black')          # a gap in the left wall that nothing marks
        pen.line(at(10000, 3000, 11500, 3000), fill=(120, 120, 120), width=2)    # a size line that touches the wall
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            im.save(base / 'ell.png')
            browser = launch(runtime)
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), base / 'editor.html')
            page = browser.new_page()
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            page.set_default_timeout(5000)
            page.click('#importFile')
            page.set_input_files('#file', base / 'ell.png')
            page.fill('#known', '14000')
            page.click('#detect')
            expect(page.locator('#importNow')).to_have_text('Import plan')
            page.click('#importNow')
            with page.expect_download() as download:
                page.click('#export')
            draft = yaml.safe_load(download.value.path().read_text(encoding='utf-8'))
            built = model.parse(copy.deepcopy(draft), base / 'draft.yaml').floors[0]
            ring = draft['outline']
            self.assertEqual(len(ring), 6, ring)
            ell = [(0, 0), (10000, 0), (10000, 6000), (4200, 6000), (4200, 10000), (0, 10000)]
            for real in ell:
                self.assertTrue(any(max(abs(p[0] - real[0]), abs(p[1] - real[1])) <= 30 for p in ring), (real, ring))
            self.assertAlmostEqual(built.gross, 10 * 6 + 4.2 * 4, delta=1)
            self.assertEqual(draft['rooms'][0]['shape'], ring)
            page.click('#fitPlan')                          # fitting again keeps the shape
            self.assertEqual(len(page.evaluate('all.outline')), 6)
            expect(last_said(page)).to_contain_text('with the shape of its walls')
            browser.close()

    def test_picture_scale_points(self):
        """Clicks a little off the ends of a size still find them, and a wrong scale can be put right after import."""
        root = Path(__file__).resolve().parents[1]
        im = Image.new('RGB', (1100, 900), 'white')        # 10 mm to a pixel, the corner at 150, 250
        pen = ImageDraw.Draw(im)
        at = lambda *v: [u / 10 + (150, 250)[i % 2] for i, u in enumerate(v)]
        for box in [(0, 0, 8000, 200), (0, 0, 200, 5000), (7800, 0, 8000, 5000), (0, 4800, 8000, 5000)]:
            pen.rectangle(at(*box), fill='black')
        grey = (140, 140, 140)
        pen.line(at(-200, -1200, 8200, -1200), fill=grey, width=1)                 # the size line, a little long
        for x in (0, 8000):
            pen.line(at(x, -1500, x, -100), fill=grey, width=1)                    # the lines that lead to the wall
            pen.line(at(x - 120, -1080, x + 120, -1320), fill=grey, width=1)       # ticks
        pen.text(at(3800, -1500), '8000', fill=grey)
        pen.line(at(200, -600, 4000, -600), fill=grey, width=1)                    # a shorter size from the inside of the wall
        for x in (200, 4000):
            pen.line(at(x, -800, x, -100), fill=grey, width=1)
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            im.save(base / 'sized.png')
            browser = launch(runtime)
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), base / 'editor.html')
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            page.set_default_timeout(5000)
            page.click('#importFile')
            page.set_input_files('#file', base / 'sized.png')
            expect(page.locator('#paper image')).to_have_count(1)
            a, d, e, f = page.evaluate("(()=>{const c=$('paper').getScreenCTM();return [c.a,c.d,c.e,c.f]})()")
            ends = [at(0, -1200), at(8000, -1200)]
            page.mouse.move(e + ends[0][0] * a - 2, f + ends[0][1] * d + 2)
            expect(page.locator('#loupe')).to_have_count(1)                        # the magnifier follows the pointer
            click = lambda x, y, dx=0, dy=0: page.mouse.click(e + x * a + dx, f + y * d + dy)
            click(*at(200, -600))                           # the end of the other size: the two do not meet
            click(*ends[1])
            expect(page.locator('#summary')).to_contain_text('The two points are not on one line')
            for (x, y), (dx, dy) in zip(ends, [(-2, 2), (2, -2)]):                 # two screen pixels off
                click(x, y, dx, dy)
            self.assertEqual(page.evaluate('calibration'), ends)
            expect(page.locator('#summary')).to_contain_text('Both points are on one size line')
            click(*ends[0], 3, 9)                           # below the end, nearer the other size line
            click(*ends[1], -3, 4)
            self.assertEqual(page.evaluate('calibration'), ends)
            page.fill('#known', '8000')
            page.click('#detect')
            page.click('#importNow')
            corner = page.evaluate('all.outline')[2]
            for v, real in zip(corner, (8000, 5000)): self.assertAlmostEqual(v, real, delta=15)   # a drawn pixel each side
            was = page.evaluate('all.walls[0][2]-all.walls[0][0]')
            page.evaluate("selected='walls-0';refresh()")
            page.fill('#trueLength', '8200')                # as if the scale had been set from the wrong size
            page.click('#correctScale')
            expect(last_said(page)).to_contain_text('Scale corrected by +2.')
            with page.expect_download() as download:
                page.click('#export')
            draft = ids.plain(yaml.safe_load(download.value.path().read_text(encoding='utf-8')))
            wall = draft['walls'][0]
            self.assertEqual(wall[2] - wall[0], 8200)
            grow = 8200 / was                               # everything grows as much as the wall
            for v, old in zip(draft['outline'][2], corner): self.assertAlmostEqual(v, old * grow, delta=.1)
            self.assertAlmostEqual(draft['reference']['mm_per_px'], 10 * grow, delta=.01)
            model.parse(copy.deepcopy(draft), base / 'draft.yaml')
            page.click('#undo')
            self.assertEqual(page.evaluate('all.outline')[2], corner)
            browser.close()

    def test_scale_from_written_sizes(self):
        """Studio reads the sizes written on a picture; the editor pairs them with their lines and sets the scale."""
        root = Path(__file__).resolve().parents[1]
        im = Image.new('RGB', (1400, 1000), 'white')       # 12 mm to a pixel, the corner at 200, 250
        pen = ImageDraw.Draw(im)
        font = ImageFont.load_default(size=18)
        at = lambda *v: [u / 12 + (200, 250)[i % 2] for i, u in enumerate(v)]
        grey, words = (120, 120, 120), []
        for box in [(0, 0, 10000, 200), (0, 0, 200, 6000), (9800, 0, 10000, 6000), (0, 5800, 10000, 6000), (6000, 200, 6100, 5800)]:
            pen.rectangle(at(*box), fill='black')
        def size(text, a, b, line, upright=False, toward=False):
            """A size line with lines to what it measures and its number, written in the middle beside it."""
            ends = [(a, line), (b, line)] if not upright else [(line, a), (line, b)]
            pen.line(at(*ends[0], *ends[1]), fill=grey, width=1)
            for e in ends:
                lead = (e[0], e[1] + (-300 if toward else 300)) if not upright else (e[0] + (-300 if toward else 300), e[1])
                pen.line(at(*e, *lead), fill=grey, width=1)
            x, y = at((a + b) / 2, line) if not upright else at(line, (a + b) / 2)
            if upright:
                tile = Image.new('RGB', (70, 22), 'white')
                ImageDraw.Draw(tile).text((2, 1), text, fill=grey, font=font)
                tile = tile.rotate(90, expand=True)
                im.paste(tile, (int(x - 24), int(y - 35)))
                words.append(dict(text=text, box=[x - 24, y - 35, x - 2, y + 35]))
            else:
                left, top, right, bottom = pen.textbbox((0, 0), text, font=font)
                pen.text((x - right / 2, y - bottom - 3), text, fill=grey, font=font)
                words.append(dict(text=text, box=[x - right / 2, y - bottom - 2, x + right / 2, y - 3]))
        size('10000', 0, 10000, -1500)
        size('6000', 0, 6000, -800)                         # a chain on one line
        size('4000', 6000, 10000, -800)
        size('6000', 0, 6000, 11200, upright=True)          # upright, on the right
        size('2400*', 0, 2400, 7000, toward=True)           # not sure, so left out
        words.append(dict(text='OFFICE', box=[300, 400, 380, 420]))
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            im.save(base / 'sizes.png')
            browser = launch(runtime)
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), base / 'editor.html')
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            page.set_default_timeout(5000)
            page.evaluate("words=>{DATA.studio={token:'t'};studioRequest=async(action,body)=>({json:async()=>({words,source:'picture'})});}", words)
            page.click('#importFile')
            page.set_input_files('#file', base / 'sizes.png')
            expect(page.locator('#summary')).to_contain_text('Scale from 4 written sizes that agree')
            expect(page.locator('#summary')).to_contain_text('left out as not sure: 2400*')
            self.assertEqual(page.evaluate('calibration'), [[200, 125], [1033, 125]])   # the longest, as if clicked
            expect(page.locator('#known')).to_have_value('10000')
            expect(page.locator('#matchCount')).to_contain_text('5 walls')              # and detected at that scale
            page.click('#importNow')
            self.assertEqual(page.evaluate('all.outline')[2], [10000, 6000])         # fitted to the sizes
            browser.close()

    def test_walls_fitted_to_written_sizes(self):
        """Where a picture is drawn a little off its written sizes, the walls are moved to come out as written."""
        root = Path(__file__).resolve().parents[1]
        im = Image.new('RGB', (1400, 1000), 'white')       # 12 mm to a pixel, the corner at 200, 250
        pen = ImageDraw.Draw(im)
        font = ImageFont.load_default(size=18)
        at = lambda *v: [u / 12 + (200, 250)[i % 2] for i, u in enumerate(v)]
        grey, words = (120, 120, 120), []
        for box in [(0, 0, 10000, 200), (0, 0, 200, 6000), (9800, 0, 10000, 6000), (0, 5800, 10000, 6000), (6000, 200, 6100, 5800)]:
            pen.rectangle(at(*box), fill='black')
        def size(text, a, b, line, upright=False):
            """A size line with lines to what it measures and its number, written in the middle beside it."""
            ends = [(a, line), (b, line)] if not upright else [(line, a), (line, b)]
            pen.line(at(*ends[0], *ends[1]), fill=grey, width=1)
            for e in ends:
                pen.line(at(*e, *((e[0], e[1] + 300) if not upright else (e[0] + 300, e[1]))), fill=grey, width=1)
            x, y = at((a + b) / 2, line) if not upright else at(line, (a + b) / 2)
            if upright:
                tile = Image.new('RGB', (70, 22), 'white')
                ImageDraw.Draw(tile).text((2, 1), text, fill=grey, font=font)
                im.paste(tile.rotate(90, expand=True), (int(x - 24), int(y - 35)))
                words.append(dict(text=text, box=[x - 24, y - 35, x - 2, y + 35]))
            else:
                left, top, right, bottom = pen.textbbox((0, 0), text, font=font)
                pen.text((x - right / 2, y - bottom - 3), text, fill=grey, font=font)
                words.append(dict(text=text, box=[x - right / 2, y - bottom - 2, x + right / 2, y - 3]))
        size('10000', 0, 10000, -1500)
        size('6000', 0, 6000, 11200, upright=True)
        size('5970', 0, 6000, -800)                         # the room is drawn 30 mm too wide
        size('4030', 6000, 10000, -800)
        size('1400', 200, 1600, -400)                       # across nothing but a desk: left out
        size('3700*', 6100, 9800, -1150)                    # not sure: drawn with its mark, but nothing is fitted to it
        size('5600', 200, 5800, 3000, upright=True)         # inside the room
        pen.rectangle(at(1600, 200, 2800, 800), outline='black')
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            im.save(base / 'sizes.png')
            browser = launch(runtime)
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), base / 'editor.html')
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            page.set_default_timeout(5000)
            page.evaluate("words=>{DATA.studio={token:'t'};studioRequest=async(action,body)=>({json:async()=>({words,source:'picture'})});}", words)
            page.click('#importFile')
            page.set_input_files('#file', base / 'sizes.png')
            expect(page.locator('#matchCount')).to_contain_text('5 walls')
            found = page.evaluate("selectedGeometry(pendingFile.matches).walls.find(w=>w[0]>5000&&w[2]<9000)")
            page.click('#importNow')
            expect(last_said(page)).to_contain_text('fitted to 5 written sizes · 6 dimensions drawn')
            self.assertEqual(page.evaluate('all.outline')[2], [10000, 6000])
            drawn = page.evaluate('all.dimensions')
            wanted = [('across', 0, 10000, -1500, 0, ''), ('across', 0, 5970, -800, 0, ''), ('across', 5970, 10000, -800, 0, ''), ('down', 0, 6000, 11200, 10000, ''),
                      ('down', 200, 5800, 3000, 3000, ''), ('across', 6070, 9770, -1150, 0, '*')]     # where the drawing has them, as written
            self.assertEqual(len(drawn), len(wanted))
            for way, a, b, line, side, mark in wanted:
                near = [d for d in drawn if way in d and d['mm'] == b - a and d.get('suffix', '') == mark]
                self.assertEqual(len(near), 1, (way, a, b))
                self.assertEqual(near[0][way][1] - near[0][way][0], b - a)
                for got, want in ((near[0][way][0], a), (near[0]['line'], line), (near[0]['from'], side)): self.assertAlmostEqual(got, want, delta=18)    # a pixel and a half
            self.assertIn('marked as not sure', page.evaluate('all.notes')[0])
            (base / 'plan.yaml').write_text(page.evaluate('planYaml()'), encoding='utf-8')
            built = model.load(base / 'plan.yaml')          # the build checks each number against its two ends
            self.assertEqual(len(built.dims), 6)
            cad.draw(built, base, 'sheet')
            self.assertTrue((base / 'sheet.pdf').exists())
            # From a desk to a wall, while a wall of another room lines up with the desk: not a size between walls.
            walls = [[0, 0, 9000, 200], [0, 0, 200, 9000], [8800, 0, 9000, 9000], [0, 8800, 9000, 9000], [200, 5000, 8800, 5200], [3000, 5200, 3200, 8800], [7000, 200, 7200, 5000]]
            fit = "([walls,y])=>fitSizes({walls},[{a:[3215,y],b:[7000,y],px:3785,value:3800}],1).fitted"
            self.assertEqual([page.evaluate(fit, [walls, y]) for y in (2500, -500)], [0, 1])       # outside the building it is one
            self.assertEqual(page.evaluate("scaledPlan(all,2).dimensions.find(d=>d.suffix).mm"), 7400)  # a corrected scale is measured again
            inner = next(w for w in page.evaluate('all.walls') if isinstance(w, list) and w[0] > 5000 and w[2] < 9000)
            self.assertEqual(inner[0], 5970)                # the room as written
            self.assertAlmostEqual(inner[2] - inner[0], found[2] - found[0], delta=2)   # the wall keeps its thickness
            browser.close()

    def test_rooms_from_picture(self):
        """A new draft from a picture gets the rooms its walls and doors close off, named from the words in them."""
        root = Path(__file__).resolve().parents[1]
        im = Image.new('RGB', (1200, 900), 'white')        # 10 mm to a pixel, the corner at 150, 200
        pen = ImageDraw.Draw(im)
        at = lambda *v: [u / 10 + (150, 200)[i % 2] for i, u in enumerate(v)]
        red, grey = (190, 60, 50), (120, 120, 120)
        for box in [(0, 0, 9000, 200), (0, 0, 200, 6000), (8800, 0, 9000, 6000), (0, 5800, 9000, 6000),
                    (4000, 200, 4150, 2500), (4000, 3400, 4150, 5800),          # between the living room and the rest
                    (4150, 3000, 6000, 3150), (6900, 3000, 8800, 3150),         # between the kitchen and the bathroom
                    (1400, 200, 1500, 1300), (200, 1200, 1500, 1300)]:          # a closet with no way in
            pen.rectangle(at(*box), fill='black')
        def door(x, y, upright):
            """A door that swings, drawn as its leaf and the arc it sweeps."""
            r = 90
            px, py = at(x, y)
            if upright:
                pen.line([px, py, px + r, py], fill=red, width=3)
                pen.arc([px - r, py - r, px + r, py + r], 0, 90, fill=red, width=3)
            else:
                pen.line([px, py, px, py - r], fill=red, width=3)
                pen.arc([px - r, py - r, px + r, py + r], 270, 360, fill=red, width=3)
        door(4150, 2500, True)
        door(6000, 3000, False)
        pen.line(at(0, -800, 9000, -800), fill=grey, width=1)
        for x in (0, 9000):
            pen.line(at(x, -1000, x, -100), fill=grey, width=1)
        words = [dict(text='9000', box=[*at(4300, -1050), *at(4700, -820)]),
                 dict(text='LIVINGROOM', box=[*at(1300, 3000), *at(2900, 3300)]),
                 dict(text='24 m2', box=[*at(1700, 3500), *at(2300, 3700)]),
                 dict(text='DINING', box=[*at(1600, 4900), *at(2600, 5200)]),           # open to the living room
                 dict(text='KITCHEN', box=[*at(5800, 1300), *at(7000, 1600)]),
                 dict(text='BATHROOM', box=[*at(5800, 4300), *at(7000, 4600)])]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            im.save(base / 'flat.png')
            browser = launch(runtime)
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), base / 'editor.html')
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            page.set_default_timeout(5000)
            page.evaluate("words=>{DATA.studio={token:'t'};studioRequest=async(action,body)=>({json:async()=>({words,source:'picture'})});}", words)
            page.click('#importFile')
            page.set_input_files('#file', base / 'flat.png')
            expect(page.locator('#matchCount')).to_contain_text('2 doors')
            page.click('#importNow')
            expect(last_said(page)).to_contain_text('4 rooms')
            with page.expect_download() as download:
                page.click('#export')
            draft = yaml.safe_load(download.value.path().read_text(encoding='utf-8'))
            self.assertEqual(sorted(r['name'] for r in draft['rooms']), ['Bathroom', 'Dining', 'Kitchen', 'Living Room'])
            self.assertEqual([r['name'] for r in draft['rooms'] if r.get('floor') == 'tile'], ['Bathroom'])
            shape = {r['name']: r['shape'] for r in draft['rooms']}
            living, dining = (sorted({p[1] for p in shape[n]}) for n in ('Living Room', 'Dining'))
            self.assertEqual(living[-1], dining[0])             # cut across where they meet, in line with a wall face
            faces = [w[k] for w in draft['walls'] if isinstance(w, list) for k in (1, 3)] + [d['at'][k] for d in draft['doors'] for k in (1, 3)]
            self.assertTrue(any(abs(living[-1] - f) <= 25 for f in faces), (living, faces))
            built = model.parse(copy.deepcopy(draft), base / 'draft.yaml')
            self.assertEqual(built.warnings, [])            # each fits between the walls and can be reached
            kitchen = next(r for r in draft['rooms'] if r['name'] == 'Kitchen')['shape']
            walls = [w for w in ids.plain(draft)['walls'] if isinstance(w, list)]
            self.assertIn(min(p[0] for p in kitchen), [w[2] for w in walls])   # against the faces of the walls around it
            self.assertIn(min(p[1] for p in kitchen), [w[3] for w in walls])
            browser.close()

    def two_projects(self, runtime, base, first, second):
        """A Studio with these two plans as projects, and a browser context that opens them."""
        for name, text in (('first', first), ('second', second)):
            (base / 'projects' / name).mkdir(parents=True, exist_ok=True)
            (base / 'projects' / name / 'plan.yaml').write_text(text, encoding='utf-8')
        shelf = places.Shelf(base / 'projects', None, library=base / 'library')
        self.addCleanup(setattr, models, 'SHARED', models.SHARED)
        server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        server.desk = studio.Desk(shelf, None)
        server.host = f'127.0.0.1:{server.server_port}'
        threading.Thread(target=server.serve_forever, daemon=True).start()
        context, errors = launch(runtime).new_context(viewport=dict(width=1440, height=900)), []
        context.set_default_timeout(15000)

        def show(name, page=None):
            page = page or context.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://{server.host}/p/{name}/')
            return page
        return server, show, errors

    def test_copy_to_another_project(self):
        """A kitchen, a model from the project's own folder and one of the studio's library are copied in one project and pasted in another."""
        root = Path(__file__).resolve().parents[1]
        room = 'name: {}\nceiling: {}\noutline: [[0,0],[7000,0],[7000,5000],[0,5000]]\nwalls: [[0,0,7000,150]]\nrooms: [{{name: Room, rects: [[0,150,7000,5000]]}}]\n'
        first = room.format('Reef house', 2700) + '''items:
  - {type: kitchen, at: [500,150,1700,750], model: [sink_unit, {unit: tall_unit, height: 2600}], fronts: {base: "#59645d"}}
  - {type: chair, at: [2500,1000,3100,1600], model: own/reading.glb}
  - {type: box, at: [3500,1000,4000,1500], model: models/pouf.glb}
'''
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            collection.add(base / 'library', 'pouf.glb', (root / 'drafttour/library/arc_pouf.glb').read_bytes())
            (base / 'projects/first/own').mkdir(parents=True)
            (base / 'projects/first/own/reading.glb').write_bytes((root / 'drafttour/library/arc_cactus.glb').read_bytes())
            _, show, errors = self.two_projects(runtime, base, first, room.format('Lagoon flat', 2500))
            a, b = show('first'), show('second')
            expect(b.locator('#pasteHere')).to_be_hidden()
            a.evaluate("pick(['items-0','items-1','items-2']);refresh()")
            a.click('#copyThis')
            expect(last_said(a)).to_contain_text('3 objects copied')
            expect(a.locator('#pasteHere')).to_have_text('Paste 3 objects')
            expect(b.locator('#pasteHere')).to_have_text('Paste 3 objects from Reef house')      # the other tab knows at once
            self.assertFalse(b.evaluate("'models/pouf.glb' in library"))
            b.click('#pasteHere')
            expect(last_said(b)).to_contain_text('3 objects pasted from Reef house · Reaches 2600 mm, above the ceiling at 2500 mm')
            items = b.evaluate('plan.items')
            self.assertEqual([o['model'] for o in items][1:], ['custom_reading', 'models/pouf.glb'])
            self.assertEqual((items[0]['fronts'], items[0]['model'][1]), ({'base': '#59645d'}, {'unit': 'tall_unit', 'height': 2600}))
            self.assertEqual([round(q['at'][0] - items[0]['at'][0]) for q in items], [0, 2000, 3000])          # each keeps its place among the others
            self.assertEqual(b.evaluate('[picked.length,past.length]'), [3, 1])
            b.click('#pasteHere')                           # the same model again is not kept twice
            self.assertEqual(b.evaluate("[plan.items[4].model,Object.keys(library).filter(k=>k.startsWith('custom_'))]"), ['custom_reading', ['custom_reading']])
            b.keyboard.press('Control+z')
            b.evaluate('plan.items.splice(0,1);refresh()')  # the kitchen is too tall for this project
            b.click('#save')
            kept = base / 'projects/second'
            for _ in range(100):
                if 'custom_models' in (kept / 'plan.yaml').read_text(encoding='utf-8'): break
                b.wait_for_timeout(100)
            saved = model.load(kept / 'plan.yaml')          # it opens by itself: one model is in the plan, the other in its folder
            self.assertEqual([name for i in saved.items for name in i.files], ['custom_reading', 'models/pouf.glb'])
            self.assertTrue((kept / 'models/pouf.glb').is_file())
            self.assertFalse((kept / 'own').exists())
            same = lambda home, name: {k: v for k, v in models.read(models.find(name, home))['prims'][0].items() if k in ('n', 'pos', 'nor', 'idx', 'c')}
            now = model.read_yaml((kept / 'plan.yaml').read_text(encoding='utf-8'))['custom_models']['custom_reading']['prims'][0]
            self.assertEqual({k: now[k] for k in ('n', 'pos', 'nor', 'idx', 'c')}, same(base / 'projects/first', 'own/reading.glb'))      # to the last corner
            a.evaluate("pick(['items-1']);refresh()")       # copied, and the other project opened in the same tab
            a.keyboard.press('Control+c')
            expect(b.locator('#pasteHere')).to_have_text('Paste 1 object from Reef house')
            show('second', a)
            expect(a.locator('#pasteHere')).to_have_text('Paste 1 object from Reef house')
            a.click('#pasteHere')
            self.assertEqual(a.evaluate('plan.items.map(o=>o.model)'), ['custom_reading', 'models/pouf.glb', 'custom_reading'])
            c = show('second')
            c.wait_for_function('copied')
            c.evaluate("DATA.catalog['models/gone.glb']={at:'/library/gone'};copied={...copied,parts:[{key:'items',obj:{type:'box',at:[0,0,500,500],model:'models/gone.glb'}}]}")
            c.evaluate('pasteCopied()')
            expect(last_said(c)).to_contain_text('Not pasted · Gone is not on this computer')
            self.assertEqual(c.evaluate('plan.items.length'), 2)
            self.assertEqual(errors, [])

    def test_copy_a_tv_wall_to_another_project(self):
        """The paint, the panels and the pieces of a TV wall go to a shorter wall of another project."""
        root = Path(__file__).resolve().parents[1]
        second = 'name: Lagoon flat\nceiling: 2600\noutline: [[0,0],[4300,0],[4300,4000],[0,4000]]\nwalls: [[0,0,4300,150],[0,0,150,4000],[4150,0,4300,4000],[0,3850,4300,4000]]\nrooms: [{name: Living, rects: [[150,150,4150,3850]]}]\n'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            _, show, errors = self.two_projects(runtime, Path(folder), (root / 'examples/tv-wall.yaml').read_text(encoding='utf-8'), second)
            a, b = show('first'), show('second')
            a.click('#tvNew')
            expect(a.locator('#tvCopy')).to_be_visible()
            expect(a.locator('#tvPaste')).to_be_hidden()
            look = a.evaluate("['wall-colour','panelColor','cabinet','top'].map(k=>$('tv-'+k).value)")
            a.click('#tvCopy')
            expect(a.locator('#tvInfo')).to_contain_text('Copied')
            b.wait_for_function('copiedWall')
            b.click('#tvNew')
            expect(b.locator('#tvCopy')).to_be_hidden()
            expect(b.locator('#tvPaste')).to_contain_text('Use the copied TV wall from ')
            b.click('#tvPaste')
            self.assertEqual(b.evaluate("['wall-colour','panelColor','cabinet','top'].map(k=>$('tv-'+k).value)"), look)
            expect(b.locator('#tvError')).to_have_text('')
            b.click('#tvApply')
            there, here = (p.evaluate("(()=>{const c=plan.items.find(o=>o.type==='cabinet'&&o.parametric?.fronts);return [c.height,c.above_floor,c.parametric.radius,plan.wall_finishes.filter(f=>f.kind==='fluted').map(f=>[f.color,f.edge])]})()") for p in (a, b))
            self.assertEqual(here, there)
            self.assertEqual(b.evaluate("plan.wall_finishes.every(f=>f.room==='Living')"), True)
            drafts = b.evaluate('yaml()')
            model.parse(model.read_yaml(drafts), Path('plan.yaml'))
            b.click('#undo')
            self.assertFalse(b.evaluate('(plan.items||[]).length+(plan.wall_finishes||[]).length'))
            self.assertEqual(errors, [])

    def test_several_objects(self):
        """Several objects are selected, moved, lined up, duplicated, copied and deleted together."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), base / 'editor.html')
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            page.set_default_timeout(5000)
            spot = lambda x, y: page.evaluate('([x,y])=>{const p=new DOMPoint(x,y).matrixTransform(drawing.getScreenCTM());return [p.x,p.y]}', [x, y])
            at = lambda i: page.evaluate('i=>plan.items[i].at', i)
            state = lambda: page.evaluate('[selected,picked,past.length]')
            def press(x, y, shift=False):
                if shift: page.keyboard.down('Shift')
                page.mouse.click(*spot(x, y))
                if shift: page.keyboard.up('Shift')
            def pull(a, b, shift=False):
                if shift: page.keyboard.down('Shift')
                page.mouse.move(*spot(*a))
                page.mouse.down()
                page.mouse.move(*spot((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
                page.mouse.move(*spot(*b))
                page.mouse.up()
                if shift: page.keyboard.up('Shift')
            press(600, 1000)                                # the sofa, then the desk with it
            press(4100, 5200, shift=True)
            self.assertEqual(state(), ['items-2', ['items-0', 'items-2'], 0])
            expect(page.locator('#selection')).to_have_text('2 objects selected')
            expect(page.locator('#drawing rect[fill="#c97f4e33"]')).to_have_count(2)
            pull((4100, 5200), (4300, 4900))                # drag one: both move, in one step to undo
            self.assertEqual([at(0), at(2)], [[500, 300, 1400, 2300], [3700, 4600, 4950, 5230]])
            self.assertEqual(state(), ['items-2', ['items-0', 'items-2'], 1])
            page.keyboard.press('ArrowRight')
            self.assertEqual([at(0), at(2)], [[550, 300, 1450, 2300], [3750, 4600, 5000, 5230]])
            page.click('#line-top')
            expect(last_said(page)).to_have_text('Lined up on the top')
            self.assertEqual([at(0), at(2)], [[550, 300, 1450, 2300], [3750, 300, 5000, 930]])
            page.click('#line-top')
            expect(last_said(page)).to_have_text('Already lined up')
            page.click('#undo')                             # the group comes back with the step
            self.assertEqual(at(2), [3750, 4600, 5000, 5230])
            self.assertEqual(state(), ['items-2', ['items-0', 'items-2'], 2])
            press(4100, 4900)                               # a plain click on one of them selects it alone
            self.assertEqual(state()[:2], ['items-2', []])
            expect(page.locator('#selection')).to_have_text('1250 × 630 mm')

            page.keyboard.press('Control+d')                # a copy beside it; moved, the next copy takes the same step
            self.assertEqual((at(11), state()[0]), ([5000, 4600, 6250, 5230], 'items-11'))
            page.keyboard.press('ArrowDown')
            page.keyboard.press('ArrowLeft')
            page.click('#duplicate')
            self.assertEqual((at(12), state()[0]), ([6150, 4700, 7400, 5330], 'items-12'))
            page.click('#undo')
            page.click('#undo')
            page.click('#undo')
            page.keyboard.press('Control+d')                # after undo it starts again
            self.assertEqual(at(12), [6250, 4600, 7500, 5230])

            page.keyboard.press('Escape')
            pull((5150, 1100), (7600, 100), shift=True)     # a box to the right: the basin and the toilet inside it
            self.assertEqual(state()[1], ['items-3', 'items-4'])
            expect(page.locator('#hint')).to_contain_text('2 objects selected')
            page.keyboard.press('Escape')
            pull((7600, 1100), (5150, 700), shift=True)     # to the left: what it touches
            self.assertEqual(state()[:2], ['items-4', []])
            page.keyboard.press('Control+c')
            page.mouse.move(*spot(6200, 1500))
            page.keyboard.press('Control+v')
            self.assertEqual((at(13), state()[0]), ([6000, 1150, 6390, 1850], 'items-13'))

            press(4950, 2500)                               # a wall goes with its doors
            press(600, 1000, shift=True)
            before = page.evaluate('[plan.walls.length,plan.items.length,plan.rooms]')
            page.keyboard.press('ArrowRight')
            self.assertEqual(page.evaluate('[plan.walls[4],plan.doors[0].at,plan.doors[1].at,plan.items[0].at,plan.rooms]'),
                             [[4950, 150, 5050, 5850], [4950, 1200, 5050, 2000], [4950, 3000, 5050, 3800], [600, 300, 1500, 2300], before[2]])
            page.keyboard.press('Backspace')
            expect(last_said(page)).to_have_text('2 objects deleted')
            self.assertEqual(page.evaluate('[plan.walls.length,plan.items.length,selected,picked]'), [before[0] - 1, before[1] - 1, '', []])
            page.click('#undo')
            self.assertEqual(page.evaluate('[plan.walls.length,plan.items.length,picked]'), [before[0], before[1], ['walls-4', 'items-0']])
            page.keyboard.press('Escape')
            press(4500, 3600)                               # the glass with its gap, and the coffee table: cut, and pasted elsewhere
            press(1800, 1700, shift=True)
            self.assertEqual(state()[1], ['partitions-0', 'items-1'])
            pull((1800, 1700), (2300, 2400))                # then a drag let go of with Escape, which changes nothing
            page.mouse.move(*spot(2300, 2400))
            page.mouse.down()
            page.mouse.move(*spot(2500, 2700))
            page.mouse.move(*spot(2900, 3000))
            self.assertEqual(page.evaluate('plan.items[1].at'), [2700, 2500, 3200, 3400])
            page.keyboard.press('Escape')
            page.mouse.up()
            self.assertEqual(bare(page.evaluate('[plan.partitions[0],plan.items[1].at,picked.length]')), [dict(line=[3700, 4300, 5400, 4300], gaps=[[3700, 4500]]), [2100, 1900, 2600, 2800], 2])
            count = page.evaluate('plan.items.length')
            page.keyboard.press('Control+x')
            self.assertEqual(page.evaluate('[plan.partitions.length,plan.items.length]'), [0, count - 1])
            page.mouse.move(*spot(3000, 4000))
            page.keyboard.press('Control+v')
            expect(last_said(page)).to_have_text('2 objects pasted')
            self.assertEqual(bare(page.evaluate('[plan.partitions,plan.items.at(-1).at]')), [[dict(line=[2950, 5200, 4650, 5200], gaps=[[2950, 3750]])], [1350, 2800, 1850, 3700]])     # their middle under the pointer
            press(600, 1000)
            press(4100, 4900, shift=True)
            press(5550, 350, shift=True)                    # three: the same gap between them
            expect(page.locator('#selection')).to_have_text('3 objects selected')
            page.click('#space-across')
            expect(last_said(page)).to_contain_text('Spaced evenly')
            gaps = page.evaluate('(()=>{const g=group().sort((a,b)=>a.x-b.x);return [g[1].x-g[0].x-g[0].w,g[2].x-g[1].x-g[1].w]})()')
            self.assertAlmostEqual(gaps[0], gaps[1], delta=1)
            page.keyboard.press('Control+a')
            self.assertEqual(len(state()[1]), page.evaluate('records().length'))
            page.keyboard.press('Escape')
            page.keyboard.press('f')
            self.assertEqual(errors, [])
            model.parse(yaml.safe_load(page.evaluate('planYaml()')), root / 'projects/_starter/plan.yaml')    # copies are plain objects of the plan
            browser.close()

    def test_revised_drawing(self):
        """A revised drawing updates the walls of a floor and keeps its furniture, rooms and settings."""
        root = Path(__file__).resolve().parents[1]
        starter = root / 'projects/_starter/plan.yaml'
        raw = yaml.safe_load(starter.read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            cad.draw(model.load(starter).floors[0], base, 'same')
            revised = copy.deepcopy(raw)                    # the wall between bathroom and bedroom 500 lower, the front door 300 along
            revised['walls'][5] = [5000, 2900, 7850, 3000]
            revised['rooms'][1].update(rects=[[5000, 150, 7850, 2900]], size=[2850, '~2750'])
            revised['rooms'][2].update(rects=[[5000, 3000, 7850, 5850]], size=[2850, '~2850'])
            revised['doors'][2]['at'] = [1500, 5850, 3100, 6000]
            del revised['dimensions']
            cad.draw(model.parse(revised, starter).floors[0], base, 'revised')
            browser = launch(runtime)
            editor.write(model.load(starter), base / 'editor.html')
            errors = []
            def opened(name='editor'):
                page = browser.new_page(viewport={'width': 1440, 'height': 900})
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.set_content((base / f'{name}.html').read_text(encoding='utf-8'))
                page.set_default_timeout(5000)
                return page
            def saved(page):
                draft = yaml.safe_load(page.evaluate('planYaml()'))
                return ids.plain(draft), model.parse(copy.deepcopy(draft), starter).warnings   # it still builds; without the ids from here
            def update(page, name):
                page.click('#importFile')
                page.set_input_files('#file', base / f'{name}.dxf')
                expect(page.locator('#importNow')).to_be_enabled()
                page.select_option('#destination', 'update')
                expect(page.locator('#offsets')).to_be_hidden()
                page.click('#importNow')
            page = opened()
            before = page.evaluate('planYaml()')
            update(page, 'same')                            # the same drawing again: nothing changes
            expect(last_said(page)).to_have_text('Updated from same · walls as they were')
            self.assertEqual([page.evaluate('planYaml()'), page.evaluate('past.length')], [before, 1])
            page.click('#undo')
            update(page, 'revised')
            expect(last_said(page)).to_have_text('Updated from revised · walls: 5 kept, 2 new, 1 removed · doors: 2 kept, 1 moved · '
                                                       'rooms changed: Bathroom, Bedroom · 1 object no longer fits and is selected: Box 10')
            draft, warnings = saved(page)
            self.assertEqual(warnings, [])
            self.assertEqual(draft['walls'][:5], raw['walls'][:5])                                    # the walls that did not change, as they were
            was, now = yaml.safe_load(before), yaml.safe_load(page.evaluate('planYaml()'))
            self.assertEqual([w['id'] for w in now['walls'][:5]], [w['id'] for w in was['walls'][:5]])   # and who they were
            self.assertEqual([d['id'] for d in now['doors']], [d['id'] for d in was['doors']])           # the door that moved is still that door
            self.assertFalse({w['id'] for w in now['walls'][5:]} & {w['id'] for w in was['walls']})     # a new wall is nobody yet
            self.assertEqual(draft['doors'], raw['doors'][:2] + [dict(raw['doors'][2], at=[1500, 5850, 3100, 6000])])   # the door went with its gap and opens as before
            self.assertEqual([draft['items'], draft['windows'], draft['partitions'], draft.get('finishes'), draft['tour']],
                             [raw['items'], raw['windows'], raw['partitions'], raw.get('finishes'), raw['tour']])
            rooms = {r['name']: r for r in draft['rooms']}
            self.assertEqual([rooms['Bathroom']['rects'], rooms['Bedroom']['rects'], rooms['Bedroom']['short'], rooms['Bathroom']['floor']],
                             [[[5000, 150, 7850, 2900]], [[5000, 3000, 7850, 5850]], 'Bed', 'tile'])
            self.assertEqual(page.evaluate('[selected,picked.length,past.length]'), ['items-9', 0, 1])
            page.click('#undo')
            self.assertEqual(page.evaluate('planYaml()'), before)
            page.close()

            page = opened()                                 # drawings as the readers of pictures and of DXF files give them
            before = page.evaluate('planYaml()')            # this page gave the plan ids of its own
            old = ids.plain(page.evaluate('({walls:plan.walls,doors:plan.doors,windows:plan.windows,partitions:plan.partitions})'))
            picture = dict(image='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=', mm_per_px=10, origin_px=[0, 0])
            def drawn(name, walls, **more):
                spec = dict(dict(fresh=True, update=True, name=name, left=0, top=0, shape=None, walls=walls, labels=[]), **more)
                return page.evaluate('s=>{try{applyImport(s);return $("noticeText").textContent}catch(e){return "Error: "+e.message}}', spec)
            def along(o, dx=1000):
                key = 'at' if 'at' in o else 'line'
                return {**o, key: [o[key][0] + dx, o[key][1], o[key][2] + dx, o[key][3]]}
            plain = lambda o: {k: o[k] for k in ('at', 'line') if k in o}
            # a picture with one metre more on the left: the plan still starts at its corner, so what was there moves along
            wider = [[0, 0, 9000, 150], [0, 5850, 9000, 6000], [0, 0, 150, 6000], [8850, 0, 9000, 6000], [5900, 150, 6000, 5850], [6000, 2400, 8850, 2500]]
            said = drawn('wider.png', wider, width=9000, height=6000, reference=picture, doors=[plain(along(o)) for o in old['doors']], partitions=[along(o) for o in old['partitions']],
                         windows=[plain(along(o)) for i, o in enumerate(old['windows']) if i != 1] + [dict(at=[0, 2000, 150, 4400])])
            self.assertEqual(said, 'Updated from wider.png · walls: 3 kept, 3 new, 3 removed · windows: 3 kept, 1 new, 1 removed · rooms changed: Living room · 2 dimensions removed')
            draft, warnings = saved(page)
            self.assertEqual(warnings, [])
            self.assertEqual([draft['outline'], [i['at'] for i in draft['items']], draft['doors']], [[[0, 0], [9000, 0], [9000, 6000], [0, 6000]],
                             [[v + 1000 * (k % 2 == 0) for k, v in enumerate(i['at'])] for i in raw['items']], [along(o) for o in raw['doors']]])
            rooms = {r['name']: r for r in draft['rooms']}
            self.assertEqual([rooms['Living room']['rects'], rooms['Bathroom']['rects'], draft['start']['at']], [[[150, 150, 5900, 5850]], [[6000, 150, 8850, 2400]], [3000, 5300]])
            self.assertEqual([[d.get('across'), d.get('down')] for d in draft['dimensions']], [[[6000, 8850], None], [None, [0, 6000]]])   # the two that still end on a wall
            page.click('#undo')
            # a picture does not show every opening: a window it misses stays, to be checked, and a door a little along keeps how it opens
            said = drawn('scan.png', [[w[0] + 3, w[1] - 2, w[2] + 3, w[3] - 2] for w in old['walls']], width=8000, height=6000, reference=picture, partitions=old['partitions'],
                         doors=[plain(old['doors'][0]), dict(at=[4900, 3250, 5000, 4050]), plain(old['doors'][2])], windows=[plain(o) for o in old['windows'][:3]])
            self.assertEqual(said, 'Updated from scan.png · walls as they were · doors: 2 kept, 1 moved · windows: 3 kept, 1 not on the new drawing, kept to check')
            draft, warnings = saved(page)
            self.assertEqual([draft['walls'], draft['windows'], draft['doors'][1], draft['reference']['mm_per_px']],
                             [raw['walls'], raw['windows'], dict(raw['doors'][1], at=[4900, 3252, 5000, 4052]), 10])   # the drawing lay 3 mm right and 2 mm up
            page.click('#undo')
            # rooms planned anew: a room goes to the space where the new picture names it, here with the wall between the two 500 mm lower
            lower = [*old['walls'][:5], [5000, 2900, 7850, 3000]]
            shown = dict(width=8000, height=6000, reference=picture, partitions=old['partitions'], doors=[plain(o) for o in old['doors']], windows=[plain(o) for o in old['windows']])
            word = lambda text, x, y: dict(text=text, at=[x, y], tall=220)
            said = drawn('swapped.png', lower, **shown, labels=[word('LIVING ROOM', 2500, 3000), word('BEDROOM', 6400, 1500), word('BATHROOM', 6400, 4500)])
            self.assertIn(' · rooms changed: Bathroom, Bedroom · ', said)
            draft, warnings = saved(page)
            rooms = {r['name']: r for r in draft['rooms']}
            self.assertEqual([list(rooms), rooms['Bedroom']['rects'], rooms['Bathroom']['rects'], rooms['Bathroom']['floor'], rooms['Bedroom']['short'], draft['tour']],
                             [['Living room', 'Bathroom', 'Bedroom'], [[5000, 150, 7850, 2900]], [[5000, 3000, 7850, 5850]], 'tile', 'Bed', raw['tour']])
            self.assertEqual(warnings, [])
            page.click('#undo')
            # the space of a room that the new picture does not name now carries the name of another: that room goes, and what is left is a new room
            said = drawn('renamed.png', lower, **shown, labels=[word('LIVING ROOM', 2500, 3000), word('BEDROOM', 6400, 1500), word('STUDY', 6400, 4500)])
            self.assertIn(' · rooms changed: Bedroom · new rooms: Study · rooms removed, another room is named in their place: Bathroom · ', said)
            draft, warnings = saved(page)
            rooms = {r['name']: r for r in draft['rooms']}
            self.assertEqual([list(rooms), rooms['Bedroom']['rects'], sorted(map(tuple, rooms['Study']['shape'])), draft['tour']],
                             [['Living room', 'Bedroom', 'Study'], [[5000, 150, 7850, 2900]], [(5000, 3000), (5000, 5850), (7850, 3000), (7850, 5850)], ['Living room', 'Bedroom', 'Study']])
            self.assertEqual(warnings, [])
            page.click('#undo')
            self.assertEqual(page.evaluate('planYaml()'), before)
            # a DXF has the walls alone, with a gap at each opening. A smaller building: rooms with no space left go, the tour starts inside,
            # a door with wall now drawn through it goes, and what stood out there is selected
            page.evaluate("()=>{edit(()=>{all.start={at:[6500,4000],look:[6500,3000]};plan.wall_finishes=['Bathroom','Living room'].map(room=>({room,kind:'paint',color:'#aabbcc'}));});}")
            smaller = [[0, 0, 800, 150], [2000, 0, 5000, 150], [0, 5850, 1120, 6000], [2880, 5850, 5000, 6000], [0, 150, 150, 2000], [0, 4400, 150, 5850], [4900, 150, 5000, 5850]]
            said = drawn('smaller.dxf', smaller, width=5000, height=6000)
            self.assertEqual(said, 'Updated from smaller.dxf · walls: 2 kept, 2 new, 4 removed · doors: 1 kept, 2 removed · windows: 2 kept, 2 removed · rooms removed, outside the new drawing: Bathroom, Bedroom · '
                                   '2 dimensions removed · 5 objects no longer fit and are selected: Basin 4, Wc 5, Bed 6, Cupboard 7 and 1 more')
            draft, warnings = saved(page)
            self.assertEqual([warnings, [r['name'] for r in draft['rooms']], draft['tour'], page.evaluate('picked.length'), len(draft['items'])], [[], ['Living room'], ['Living room'], 5, len(raw['items'])])
            self.assertEqual([draft['walls'][2:], draft['doors'], draft['windows'], draft['partitions']],
                             [[[0, 0, 5000, 150], [0, 5850, 5000, 6000]], raw['doors'][2:], raw['windows'][:2], raw['partitions']])   # each wall runs through its openings again
            self.assertTrue(150 < draft['start']['at'][0] < 4900)
            self.assertEqual(page.evaluate('plan.wall_finishes.map(f=>f.room)'), ['Living room'])          # a new room called Bathroom does not get the paint of the old one
            page.click('#undo')
            page.click('#undo')
            # some drawings draw their walls through the windows: those stay, to be checked
            said = drawn('through.dxf', [[0, 0, 8000, 150], [0, 5850, 1120, 6000], [2880, 5850, 8000, 6000], [0, 150, 150, 5850], [7850, 150, 8000, 5850],
                                         [4900, 150, 5000, 1150], [4900, 1950, 5000, 2950], [4900, 3850, 5000, 5850], [5000, 2400, 7850, 2500]], width=8000, height=6000)
            self.assertEqual(said, 'Updated from through.dxf · walls as they were · windows: 4 not on the new drawing, kept to check')
            self.assertEqual(page.evaluate('planYaml()'), before)
            page.click('#undo')
            # another building, or the same one at another scale, is not taken
            said = drawn('other.dxf', [[0, 0, 5200, 120], [0, 4180, 5200, 4300], [0, 0, 120, 4300], [5080, 0, 5200, 4300], [2400, 120, 2520, 4180]], width=5200, height=4300)
            self.assertEqual(said, 'Error: This drawing does not line up with the walls of this floor: too few of them match. Check its scale, or choose New draft.')
            said = drawn('scaled.dxf', [[round(v * 1.1) for v in w] for w in old['walls']], width=8800, height=6600)
            self.assertIn('does not line up', said)
            self.assertEqual([page.evaluate('planYaml()'), page.evaluate('past.length')], [before, 0])
            page.close()

            # walls at an angle, several floors and an L-shaped building: each floor comes through its own drawing unchanged
            for name in ('reef-house', 'lagoon-apartment'):
                project = plans.of(name)
                built = model.load(project)
                editor.write(built, base / f'{name}.html')
                for index, level in enumerate(built.floors):
                    cad.draw(level, base, f'{name}-{index}')
                    page = opened(name)
                    if len(built.floors) > 1:
                        page.select_option('#floor', str(index))
                    before = page.evaluate('planYaml()')
                    update(page, f'{name}-{index}')
                    expect(last_said(page)).to_have_text(f'Updated from {name}-{index} · walls as they were')
                    self.assertEqual(page.evaluate('planYaml()'), before)
                    page.close()
            # a straight wall moves on a floor with walls at an angle: those stay, with the door and the window in them
            project = root / 'tests/projects/reef-house/plan.yaml'
            raw = yaml.safe_load(project.read_text(encoding='utf-8'))
            revised = copy.deepcopy(raw)
            revised['floors'][0]['walls'][5] = [8900, 200, 9000, 3400]
            revised['floors'][0]['walls'][7] = [6500, 2200, 8900, 2300]
            cad.draw(model.parse(revised, project).floors[0], base, 'moved')
            page = opened('reef-house')
            update(page, 'moved')
            expect(last_said(page)).to_have_text('Updated from moved · walls: 7 kept, 3 new, 2 removed')
            draft = yaml.safe_load(page.evaluate('planYaml()'))
            self.assertEqual(model.parse(copy.deepcopy(draft), project).warnings, [])
            draft = ids.plain(draft)
            ground, was = draft['floors'][0], raw['floors'][0]
            self.assertEqual([ground['walls'][:7], ground['walls'][8], ground['doors'], ground['windows'], ground['outline'], ground['items'], draft['floors'][1]],
                             [[was['walls'][i] for i in (0, 1, 2, 3, 4, 6, 8)], [6500, 2200, 9000, 2300], was['doors'], was['windows'], was['outline'], was['items'], raw['floors'][1]])
            page.close()
            # a wall at an angle that is new on the drawing is not taken, and one that is gone from it stays to be checked: both are said
            def angled(name, change, said):
                revised = copy.deepcopy(raw)
                change(revised['floors'][0])
                cad.draw(model.parse(revised, project).floors[0], base, name)
                page = opened('reef-house')
                before = page.evaluate('planYaml()')
                update(page, name)
                expect(last_said(page)).to_have_text(f'Updated from {name} · {said}')
                self.assertEqual(page.evaluate('planYaml()'), before)
                page.close()
            angled('added', lambda ground: ground['walls'].append({'path': [[4000, 4200], [5600, 5800]], 'thickness': 100}),
                   'walls as they were · walls at an angle are not taken from a drawing: draw the new one by hand')
            def without(ground):
                del ground['walls'][8]
                ground['doors'] = [door for door in ground['doors'] if 'line' not in door]
            angled('gone', without, 'walls: 8 kept, 1 not on the new drawing, kept to check')
            self.assertEqual(errors, [])
            browser.close()

    def test_lock_and_hide(self):
        """Walls, openings or furniture are locked against selection, or hidden from the floor plan."""
        root = Path(__file__).resolve().parents[1]
        starter = root / 'projects/_starter/plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            editor.write(model.load(starter), base / 'editor.html')
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            page.set_default_timeout(5000)
            spot = lambda x, y: page.evaluate('([x,y])=>{const p=new DOMPoint(x,y).matrixTransform(drawing.getScreenCTM());return [p.x,p.y]}', [x, y])
            state = lambda: page.evaluate('[selected,picked.length,past.length]')
            drawn = lambda kind: page.locator(f'#drawing [data-id^="{kind}-"]').count()
            listed = lambda: page.evaluate('[...$("objects").options].map(o=>o.value.split("-")[0]).filter(Boolean)')
            pressed = lambda id: page.get_attribute('#' + id, 'aria-pressed')
            def pull(a, b, shift=False):
                if shift: page.keyboard.down('Shift')
                page.mouse.move(*spot(*a))
                page.mouse.down()
                page.mouse.move(*spot((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
                page.mouse.move(*spot(*b))
                page.mouse.up()
                if shift: page.keyboard.up('Shift')
            before = page.evaluate('planYaml()')
            counts = page.evaluate('Object.fromEntries(["walls","partitions","doors","windows","items"].map(k=>[k,(plan[k]||[]).length]))')
            page.mouse.click(*spot(75, 1000))               # the wall on the left
            self.assertEqual(state(), ['walls-2', 0, 0])
            self.assertEqual([pressed('lock-structure'), pressed('hide-structure')], ['false', 'false'])
            page.click('#lock-structure')                   # locked: let go of, faded, and not in the list
            expect(last_said(page)).to_have_text('Walls locked · Clicks and selection boxes pass over them')
            self.assertEqual([state(), pressed('lock-structure'), drawn('walls'), drawn('partitions'), drawn('doors')], [['', 0, 0], 'true', 0, 0, counts['doors']])
            self.assertEqual(sorted(set(listed())), ['doors', 'items', 'windows'])
            self.assertEqual(page.locator('#drawing g[opacity=".5"]').count(), counts['walls'] + counts['partitions'])
            view = page.evaluate('[cx,cy]')
            page.mouse.click(*spot(75, 1000))
            self.assertEqual(state(), ['', 0, 0])
            pull((75, 1000), (600, 1400))                   # a drag on it moves the view, as on open floor
            self.assertEqual([page.evaluate('planYaml()'), state()], [before, ['', 0, 0]])
            self.assertNotEqual(page.evaluate('[cx,cy]'), view)
            page.click('#fit')
            free = counts['doors'] + counts['windows'] + counts['items']
            page.locator('#stage').focus()
            page.keyboard.press('Control+a')
            self.assertEqual([state()[1], page.evaluate('picked.some(id=>isHeld(id.split("-")[0]))')], [free, False])
            page.keyboard.press('Escape')
            pull((8300, 6300), (-300, -300), shift=True)    # a box that touches everything takes the rest
            self.assertEqual(state()[1], free)
            page.click('#lock-furniture')                   # the furniture leaves the selection
            expect(page.locator('#selection')).to_have_text(f"{counts['doors'] + counts['windows']} objects selected")
            self.assertTrue(page.evaluate('picked.every(id=>/^(doors|windows)-/.test(id))&&picked.includes(selected)'))
            page.click('#hide-openings')                    # hidden: gone from the floor plan and the selection
            expect(last_said(page)).to_have_text('Doors and windows hidden on the floor plan · The 3D views and the tour still show them')
            self.assertEqual([state(), drawn('doors'), drawn('windows'), drawn('items'), listed()], [['', 0, 0], 0, 0, 0, []])
            self.assertEqual(page.locator('#drawing g[opacity=".5"]').count(), counts['walls'] + counts['partitions'] + counts['items'])
            page.click('#add')                              # what is added can be placed: its kind is unlocked
            expect(last_said(page)).to_have_text('Furniture unlocked for what was added')
            self.assertEqual([state(), pressed('lock-furniture'), drawn('items')], [[f"items-{counts['items']}", 0, 1], 'false', counts['items'] + 1])
            page.click('#undo')
            page.mouse.click(*spot(600, 1000))              # the sofa moves, then furniture is locked: undo does not select it again
            page.keyboard.press('ArrowRight')
            self.assertEqual(state(), ['items-0', 0, 1])
            page.click('#lock-furniture')
            page.click('#undo')
            self.assertEqual([state(), page.evaluate('planYaml()')], [['', 0, 0], before])
            page.click('#lock-furniture')
            page.click('#lock-structure')                   # a locked door still goes along with its wall
            expect(last_said(page)).to_have_text('Walls unlocked')
            page.click('#hide-openings')
            page.click('#lock-openings')
            doors = page.evaluate('JSON.stringify(plan.doors)')
            page.mouse.click(*spot(4950, 500))
            self.assertEqual(state()[0], 'walls-4')
            page.keyboard.press('ArrowRight')
            self.assertNotEqual(page.evaluate('JSON.stringify(plan.doors)'), doors)
            page.click('#undo')
            self.assertEqual(page.evaluate('planYaml()'), before)
            page.click('#layer-rooms')                      # hiding also clears the other layers; locking does not fade there
            page.click('#hide-furniture')
            self.assertEqual([drawn('items'), drawn('walls'), page.locator('#drawing g[opacity=".5"]').count()], [0, counts['walls'], 0])
            page.click('#preview')                          # the 3D view shows everything
            page.wait_for_function('!canvas.hidden')
            page.click('#plan')
            self.assertEqual(page.evaluate('[lockedKinds,hiddenKinds]'), [dict(structure=False, openings=True, furniture=False), dict(structure=False, openings=False, furniture=True)])
            draft = yaml.safe_load(page.evaluate('planYaml()'))
            model.parse(copy.deepcopy(draft), starter)
            self.assertEqual(page.evaluate('planYaml()'), before)   # nothing of it is saved
            self.assertEqual(errors, [])
            browser.close()

    def test_shown_on(self):
        """A dimension gets a mark after its number and can be for the tour only. The gaps of a partition can be left off the drawing."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            errors = []
            editor.write(model.load(root / 'projects' / '_starter' / 'plan.yaml'), base / 'editor.html')
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.on('pageerror', errors.append)
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            page.set_default_timeout(5000)
            hint = last_said(page)
            def typed(field, text):
                page.fill(field, text)
                page.press(field, 'Tab')
            def built():
                text = page.evaluate('planYaml()')
                return text, model.parse(copy.deepcopy(yaml.safe_load(text)), root / 'projects' / '_starter' / 'plan.yaml')  # it still builds
            drawn = 'document.querySelector(\'[data-id="dim-1"]\')'
            size = dict(across=[150, 4900], line=-750, mm=4750)
            page.click('#layer-dimensions')
            page.select_option('#objects', 'dim-1')
            self.assertEqual(page.evaluate(f'[$("d-mark").value,$("d-tourOnly").checked,{drawn}.innerHTML.includes("stroke-dasharray")]'), ['', False, False])
            steps = page.evaluate('past.length')
            typed('#d-mark', ' * ')                         # a mark after the number, without the spaces around it
            expect(hint).to_have_text('Horizontal 2 is written 4750 mm* · Say what * means in the notes of the plan')
            self.assertEqual(bare(page.evaluate(f'[plan.dimensions[1],selected,$("d-mark").value,{drawn}.querySelector("text").textContent,past.length]')),
                             [dict(size, suffix='*'), 'dim-1', '*', '4750 mm*', steps + 1])
            typed('#d-mark', '*')                           # the same mark is no step to undo
            self.assertEqual(page.evaluate('past.length'), steps + 1)
            page.check('#d-tourOnly')                       # a broken line here: it is not on the drawing
            expect(hint).to_have_text('Horizontal 2 is drawn on the floor in the tour and left off the drawing')
            self.assertEqual(bare(page.evaluate(f'[plan.dimensions[1],$("d-tourOnly").checked,{drawn}.innerHTML.includes("stroke-dasharray")]')), [dict(size, suffix='*', tour_only=True), True, True])
            self.assertEqual(page.evaluate('tourData().floors[0].dims.map(d=>[d[4],d[6]])'), [['8000', 0], ['4750*', 1], ['2850', 0], ['6000', 0]])    # the tour made here has both
            text, made = built()
            self.assertIn('"suffix":"*","tour_only":true', text)
            self.assertEqual([(q.mm, q.suffix, q.tour_only) for q in made.dims], [(8000, '', False), (4750, '*', True), (2850, '', False), (6000, '', False)])
            typed('#d-mark', '<b>"')                        # any short text, written as it is
            self.assertEqual(page.evaluate(f'[plan.dimensions[1].suffix,$("d-mark").value,{drawn}.querySelector("text").textContent,{drawn}.querySelector("b")]'), ['<b>"', '<b>"', '4750 mm<b>"', None])
            self.assertEqual(built()[1].dims[1].suffix, '<b>"')
            typed('#d-mark', '')
            expect(hint).to_have_text('Horizontal 2 has no mark')
            page.uncheck('#d-tourOnly')
            expect(hint).to_have_text('Horizontal 2 is on the drawing and in the tour')
            self.assertEqual(bare(page.evaluate(f'[plan.dimensions[1],{drawn}.innerHTML.includes("stroke-dasharray")]')), [size, False])
            page.click('#undo')
            self.assertEqual(bare(page.evaluate('[plan.dimensions[1],$("d-tourOnly").checked]')), [dict(size, tour_only=True), True])
            page.click('#redo')
            page.select_option('#objects', 'dim-3')         # a vertical one
            page.check('#d-tourOnly')
            self.assertTrue(page.evaluate('document.querySelector(\'[data-id="dim-3"]\').innerHTML.includes("stroke-dasharray")'))
            page.click('#undo')

            page.click('#layer-objects')                    # the gaps of a partition, on the drawing or only in 3D
            page.select_option('#objects', 'partitions-0')
            glass = dict(line=[3200, 3600, 4900, 3600], gaps=[[3200, 4000]])
            line = 'document.querySelector(\'[data-id="partitions-0"] path\').getAttribute("stroke-dasharray")'
            self.assertEqual(bare(page.evaluate(f'[plan.partitions[0],$("s-gapsDrawn").checked,{line}]')), [glass, True, '40 50'])
            self.assertEqual([(p.drawn, p.shown, p.segs) for p in built()[1].partitions], [(True, [[4000, 4900]], [[4000, 4900]])])
            page.uncheck('#s-gapsDrawn')
            expect(hint).to_have_text('The drawing has an unbroken line for Partition 1 · The gaps stay open in 3D and in the tour')
            self.assertEqual(bare(page.evaluate(f'[plan.partitions[0],$("s-gapsDrawn").checked,{line},selected]')), [dict(glass, gaps_on_plan=False), False, None, 'partitions-0'])
            text, made = built()
            self.assertIn('"gaps_on_plan":false', text)
            self.assertEqual([(p.drawn, p.shown, p.segs) for p in made.partitions], [(False, [[3200, 4900]], [[4000, 4900]])])    # one line on the drawing, the gap open in 3D
            typed('#s-open0', '600')                        # the gap changes, and stays off the drawing
            self.assertEqual(bare(page.evaluate('plan.partitions[0]')), dict(glass, gaps=[[3200, 3800]], gaps_on_plan=False))
            page.click('#undo')
            page.select_option('#objects', 'partitions-0')
            page.check('#s-gapsDrawn')
            expect(hint).to_have_text('The drawing shows the gaps of Partition 1')
            self.assertEqual(bare(page.evaluate(f'[plan.partitions[0],{line}]')), [glass, '40 50'])
            page.click('#s-close0')                         # without gaps there is nothing to show or leave out
            self.assertEqual(bare(page.evaluate('[plan.partitions[0],!!document.getElementById("s-gapsDrawn")]')), [dict(line=glass['line']), False])
            self.assertEqual(errors, [])
            browser.close()

    def test_text_notes(self):
        """A note is written on the plan, with or without an arrow, then moved, changed and removed. It is saved and drawn on the sheet."""
        root = Path(__file__).resolve().parents[1]
        starter = root / 'projects' / '_starter' / 'plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            errors = []
            def opened(plan):
                editor.write(plan, base / 'editor.html')
                page = browser.new_page(viewport={'width': 1440, 'height': 900})
                page.on('pageerror', errors.append)
                page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
                page.set_default_timeout(5000)
                return page
            page = opened(model.load(starter))
            at = lambda x, y: page.evaluate('([x,y])=>{const p=new DOMPoint(x,y).matrixTransform(drawing.getScreenCTM());return [p.x,p.y]}', [x, y])
            notes = lambda: bare(page.evaluate('plan.labels||null'))
            def tap(x, y):
                page.mouse.move(*at(x, y))
                page.mouse.click(*at(x, y))
            def dragged(a, b):
                page.mouse.move(*at(*a))
                page.mouse.down()
                page.mouse.move(*at(*b), steps=4)
                page.mouse.up()
            hint = lambda text: told(page, text)
            # T takes the text tool from any layer; Escape puts it down
            page.focus('#stage')
            page.keyboard.press('t')
            hint('Pick where the text goes')
            self.assertEqual(page.evaluate('[layer,ruler.kind,$("ruler-note").getAttribute("aria-pressed")]'), ['dimensions', 'note', 'true'])
            page.keyboard.press('Escape')
            self.assertEqual(page.evaluate('[ruler,plan.labels||null,past.length]'), [None, None, 0])
            # one tap puts the note down, on the grid, and the words are typed straight away: they show on the plan as they are typed
            page.click('#ruler-note')
            tap(2512, 2004)
            hint('Type the note · Drag it to move it')
            expect(page.locator('#noteText')).to_be_focused()
            self.assertEqual([notes(), page.evaluate('[selected,past.length,ruler]')], [[dict(text='Note', at=[2500, 2000])], ['note-0', 1, None]])
            page.keyboard.type('Timber <floor>')
            self.assertEqual([notes()[0]['text'], page.locator('#drawing text', has_text='Timber <floor>').count()], ['Note', 1])
            page.keyboard.press('Enter')
            hint('Note changed')
            expect(page.locator('#stage')).to_be_focused()
            self.assertEqual([notes(), page.evaluate('past.length'), page.locator('#objects option:checked').text_content()],
                             [[dict(text='Timber <floor>', at=[2500, 2000])], 2, 'Note 1 · Timber <floor>'])
            page.fill('#noteText', '   ')
            page.press('#noteText', 'Enter')
            hint('Write the note, or delete it')
            self.assertEqual([notes()[0]['text'], page.input_value('#noteText'), page.evaluate('past.length')], ['Timber <floor>', 'Timber <floor>', 2])
            # with an arrow: first what it points at, which takes a corner of the plan, then where the text goes
            page.click('#ruler-arrow')
            hint('Pick what the arrow points at')
            tap(4940, 3560)
            expect(page.locator('#rulerReadout')).to_have_text('Pick where the text goes')
            tap(6400, 2500)
            expect(page.locator('#noteText')).to_be_focused()
            page.keyboard.type('Sliding door')
            page.keyboard.press('Enter')
            self.assertEqual([notes()[1], page.evaluate('[selected,past.length]')], [dict(text='Sliding door', at=[6400, 2500], to=[4900, 3600]), ['note-1', 4]])
            self.assertEqual(page.locator('#drawing polygon[fill="#96532c"]').count(), 1)       # its arrowhead, in the colour of the selection
            # the text is dragged and the arrow keeps its point; the point is dragged by its handle; the arrow keys move the text
            dragged((6400, 2500), (6600, 2300))
            self.assertEqual([notes()[1], page.evaluate('past.length')], [dict(text='Sliding door', at=[6600, 2300], to=[4900, 3600]), 5])
            dragged((4900, 3600), (5200, 4000))
            self.assertEqual([notes()[1]['to'], notes()[1]['at'], page.evaluate('past.length')], [[5200, 4000], [6600, 2300], 6])
            page.keyboard.press('ArrowLeft')
            self.assertEqual([notes()[1]['at'], notes()[1]['to']], [[6550, 2300], [5200, 4000]])
            # the fields: position, the point of the arrow, and the height of the letters
            self.assertEqual(page.evaluate('["x","y","height","arrow_x","arrow_y"].map(k=>$("m-"+k).valueAsNumber)'), [6550, 2300, 220, 5200, 4000])
            expect(page.locator('#selection')).to_have_text('Text note · Letters 2.9 mm tall on the sheet')
            page.fill('#m-height', '300')
            page.press('#m-height', 'Enter')
            self.assertEqual(notes()[1]['height'], 300)
            expect(page.locator('#selection')).to_have_text('Text note · Letters 4 mm tall on the sheet')
            page.fill('#m-height', '5')
            page.press('#m-height', 'Enter')
            hint('Use a letter height from 50 to 2000 mm')
            self.assertEqual([notes()[1]['height'], page.evaluate('$("m-height").valueAsNumber')], [300, 300])
            page.fill('#m-arrow_x', '5000')
            page.press('#m-arrow_x', 'Enter')
            self.assertEqual(notes()[1], dict(text='Sliding door', at=[6550, 2300], to=[5000, 4000], height=300))
            # an arrow is taken away and given again; a double-click on a note goes to its words
            page.click('#noteArrow')
            hint('Arrow removed')
            self.assertEqual([notes()[1], page.locator('#m-arrow_x').count(), page.locator('#noteArrow').text_content()], [dict(text='Sliding door', at=[6550, 2300], height=300), 0, 'Add arrow'])
            page.click('#noteArrow')
            hint('Drag the round handle to what the note is about')
            self.assertEqual(len(notes()[1]['to']), 2)
            page.click('#undo')
            page.click('#undo')
            self.assertEqual(notes()[1], dict(text='Sliding door', at=[6550, 2300], to=[5000, 4000], height=300))
            page.mouse.dblclick(*at(2500, 2000))
            expect(page.locator('#noteText')).to_be_focused()
            self.assertEqual(page.evaluate('[selected,$("noteText").value]'), ['note-0', 'Timber <floor>'])
            page.keyboard.press('Escape')
            # notes show on the other layers, where they are not in the way of a click; they are saved, and the sheet draws them
            page.click('#layer-objects')
            self.assertEqual([page.locator('#drawing text', has_text=t).count() for t in ('Timber <floor>', 'Sliding door')], [1, 1])
            tap(6550, 2300)
            self.assertNotIn('note', page.evaluate('selected'))
            draft = ids.plain(yaml.safe_load(page.evaluate('planYaml()')))
            self.assertEqual(draft['labels'], [dict(text='Timber <floor>', at=[2500, 2000]), dict(text='Sliding door', at=[6550, 2300], to=[5000, 4000], height=300)])
            built = model.parse(copy.deepcopy(draft), starter)
            cad.draw(built, base, 'sheet')
            space = ezdxf.readfile(base / 'sheet.dxf').modelspace()
            self.assertEqual([sorted(e.dxf.text for e in space.query('TEXT[layer=="A-TEXT"]') if e.dxf.text in ('Timber <floor>', 'Sliding door')), len(space.query('HATCH[layer=="A-TEXT"]'))],
                             [['Sliding door', 'Timber <floor>'], 1])
            self.assertEqual(page.evaluate('[sheetScale(),noteTall(plan.labels[1])]'), [cad.fit(built), 300 * cad.fit(built) / 75])   # as large here as on the sheet
            # the whole plan moved or made larger: notes go along, arrows too
            self.assertEqual(bare(page.evaluate('[movedPlan(plan,100,-50).labels[1],scaledPlan(plan,2).labels[1]]')),
                             [dict(text='Sliding door', at=[6650, 2250], to=[5100, 3950], height=300), dict(text='Sliding door', at=[13100, 4600], to=[10000, 8000], height=300)])
            # Delete removes the selected note; with the last one gone nothing is left in the plan
            page.click('#layer-dimensions')
            tap(2500, 2000)
            self.assertEqual(page.evaluate('selected'), 'note-0')
            page.keyboard.press('Delete')
            self.assertEqual([n['text'] for n in notes()], ['Sliding door'])
            page.select_option('#objects', 'note-0')
            page.click('#remove')
            self.assertEqual([notes(), 'labels' in yaml.safe_load(page.evaluate('planYaml()'))], [None, False])
            page.click('#undo')
            page.click('#undo')
            self.assertEqual(len(notes()), 2)
            (base / 'plan.yaml').write_text(page.evaluate('yaml()'), encoding='utf-8')
            page.close()
            # a plan that has notes opens with them
            page = opened(model.load(base / 'plan.yaml'))
            self.assertEqual([notes(), page.locator('#drawing text', has_text='Sliding door').count()], [draft['labels'], 1])
            page.click('#layer-dimensions')
            self.assertEqual(page.locator('#objects option', has_text='Note 2 · Sliding door').count(), 1)
            self.assertEqual(errors, [])
            browser.close()

    def test_selection_extras(self):
        """Several objects are turned together, a right-click opens a menu of commands, and Select several stands in for Shift on a touch screen."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            errors = []
            editor.write(model.load(root / 'projects' / '_starter' / 'plan.yaml'), base / 'editor.html')
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.on('pageerror', errors.append)
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            page.set_default_timeout(5000)
            at = lambda x, y: page.evaluate('([x,y])=>{const p=new DOMPoint(x,y).matrixTransform(drawing.getScreenCTM());return [p.x,p.y]}', [x, y])
            middle = lambda ident: page.evaluate('id=>{const o=records().find(o=>o.id===id);return [o.x+o.w/2,o.y+o.h/2]}', ident)
            box = lambda ident: page.evaluate('id=>{const o=records().find(o=>o.id===id);return [o.x,o.y,o.x+o.w,o.y+o.h]}', ident)
            hint = lambda text: told(page, text)
            menu = lambda: page.evaluate('$("planMenu").hidden?null:[...$("planMenu").querySelectorAll("button")].map(b=>b.textContent+(b.disabled?" (off)":""))')
            before = page.evaluate('planYaml()')
            # ---- several turned together: each keeps its place among the others, and four turns end where they began
            page.evaluate('pick(["items-0","items-1"],"items-0");refresh()')
            was = [box('items-0'), box('items-1')]
            faces = page.evaluate('[plan.items[0].face||"down",plan.items[1].face||"down"]')
            x0, y0, x1, y1 = [f(b[k] for b in was) for k, f in ((0, min), (1, min), (2, max), (3, max))]
            px, py = page.evaluate('([a,b])=>[Math.round(a),Math.round(b)]', [(x0 + x1) / 2, (y0 + y1) / 2])
            turned = lambda b: [px + b[1] - py, py - b[2] + px, px + b[3] - py, py - b[0] + px]      # counter-clockwise on the screen, as Rotate turns one object
            page.click('#rotate')
            hint('2 objects turned a quarter · Rotate again to go on')
            self.assertEqual([box('items-0'), box('items-1')], [turned(b) for b in was])
            order = ['down', 'right', 'up', 'left']
            self.assertEqual(page.evaluate('[plan.items[0].face||"down",plan.items[1].face||"down"]'), [order[(order.index(f) + 1) % 4] for f in faces])
            self.assertEqual(page.evaluate('[picked.length,past.length]'), [2, 1])
            page.focus('#stage')
            for _ in range(3):
                page.keyboard.press('r')                    # R turns the group too
            self.assertEqual([[box('items-0'), box('items-1')], page.evaluate('[plan.items[0].face||"down",plan.items[1].face||"down"]'), page.evaluate('past.length')], [was, faces, 4])
            for _ in range(4):
                page.click('#undo')
            self.assertEqual(page.evaluate('planYaml()'), before)
            # a wall turned with a piece of furniture takes its door and window along, and the door still opens to the same side of it
            riders = page.evaluate('["doors","windows"].flatMap(key=>(plan[key]||[]).map((o,i)=>plan.walls.findIndex(w=>rides(w,o,plan.walls))<0?null:[key+"-"+i,plan.walls.findIndex(w=>rides(w,o,plan.walls))])).filter(Boolean)')
            door, wall = next((i, w) for i, w in riders if i.startswith('doors'))
            swing = page.evaluate('i=>[plan.doors[i].swing,plan.doors[i].hinge||null]', int(door.split('-')[1]))
            page.evaluate('([wall])=>{pick(["walls-"+wall,"items-0"],"items-0");refresh()}', [wall])
            page.click('#rotate')
            hint('2 objects turned a quarter · Rotate again to go on')
            self.assertTrue(page.evaluate('([d,w])=>rides(plan.walls[w],plan.doors[d],plan.walls)', [int(door.split('-')[1]), wall]))
            now = page.evaluate('i=>[plan.doors[i].swing,plan.doors[i].hinge||null]', int(door.split('-')[1]))
            self.assertEqual(now, [order[(order.index(swing[0]) + 1) % 4], dict(left='bottom', bottom='right', right='top', top='left').get(swing[1])])
            model.parse(yaml.safe_load(page.evaluate('planYaml()')), root / 'projects' / '_starter' / 'plan.yaml')    # still a plan
            page.click('#undo')
            self.assertEqual(page.evaluate('planYaml()'), before)
            # ---- right-click: on an object it is selected and the menu has its commands
            page.keyboard.press('Escape')
            self.assertIsNone(menu())
            page.mouse.click(*at(*middle('items-1')), button='right')
            self.assertEqual([page.evaluate('[selected,picked.length]'), [t[:6] for t in menu()]], [['items-1', 0], ['Duplic', 'Copy' + menu()[1][4:6], 'Cut' + menu()[2][3:6], 'Rotate', 'Colour', 'Swap f', 'Mirror', 'Mirror', 'Delete']])
            expect(page.locator('#planMenu button').first).to_be_focused()
            page.keyboard.press('ArrowDown')                # Copy, by the keyboard
            page.keyboard.press('Enter')
            hint('1 object copied · Paste here, on another floor or in another project')
            self.assertIsNone(menu())
            expect(page.locator('#stage')).to_be_focused()
            # on open floor: paste where the pointer was, select everything, fit
            count = page.evaluate('plan.items.length')
            page.mouse.click(*at(2400, 4300), button='right')
            self.assertEqual([page.evaluate('selected'), [t.split('Ctrl')[0].split('⌘')[0] for t in menu()]], ['', ['Rename…', 'Floor finish…', 'Skirting…', 'Ceiling…', 'Walk from here', 'Paste here', 'Select all', 'Mirror the floor left to right', 'Mirror the floor top to bottom', 'Fit planF']])
            page.click('#planMenu button >> text=Paste here')
            hint('1 object pasted')
            self.assertEqual([page.evaluate('plan.items.length'), middle(f'items-{count}'), page.evaluate('selected')], [count + 1, [2400, 4300], f'items-{count}'])
            page.click('#undo')
            # Escape and a press elsewhere close it; nothing was changed
            page.mouse.click(*at(2400, 4300), button='right')
            page.keyboard.press('Escape')
            self.assertEqual([menu(), page.evaluate('past.length')], [None, 0])
            page.mouse.click(*at(2400, 4300), button='right')
            page.mouse.click(*at(7000, 5000))
            self.assertIsNone(menu())
            # on one of several it keeps them all, and Delete says how many
            page.evaluate('pick(["items-0","items-1"],"items-0");refresh()')
            page.mouse.click(*at(*middle('items-1')), button='right')
            self.assertEqual([page.evaluate('picked.length'), menu()[-1][:16]], [2, 'Delete 2 objects'])
            page.click('#planMenu button >> text=Delete 2 objects')
            hint('2 objects deleted')
            self.assertEqual(page.evaluate('plan.items.length'), count - 2)
            page.click('#undo')
            self.assertEqual(page.evaluate('planYaml()'), before)
            # with nothing copied Paste is off; the layers without commands have no menu
            page.evaluate('copied=null')
            page.mouse.click(*at(2400, 4300), button='right')
            self.assertEqual(menu()[5][:10] + menu()[5][-6:], 'Paste here (off)')
            page.keyboard.press('Escape')
            page.click('#layer-outline')
            page.mouse.click(*at(2400, 4300), button='right')
            self.assertIsNone(menu())
            expect(page.locator('#pickSeveral')).to_be_hidden()
            page.click('#layer-objects')
            # ---- Select several: taps add and take out, a drag over open floor is a box; Done selecting, and one drag moves them all
            page.keyboard.press('Escape')
            page.click('#pickSeveral')
            hint('Tap objects to add them or take them out · Drag over open floor for a box')
            self.assertEqual([page.get_attribute('#pickSeveral', 'aria-pressed'), page.text_content('#pickSeveral')], ['true', 'Done selecting'])
            a, b = middle('items-0'), middle('items-1')
            page.mouse.click(*at(*a))
            page.mouse.click(*at(*b))
            self.assertEqual(page.evaluate('picked'), ['items-0', 'items-1'])
            page.mouse.click(*at(*a))
            self.assertEqual(page.evaluate('[picked,selected]'), [[], 'items-1'])
            page.mouse.click(*at(*a))
            self.assertEqual(sorted(page.evaluate('picked')), ['items-0', 'items-1'])
            page.click('#pickSeveral')
            self.assertEqual([page.get_attribute('#pickSeveral', 'aria-pressed'), page.text_content('#pickSeveral'), page.evaluate('picked.length')], ['false', 'Select several', 2])
            page.mouse.move(*at(*a))
            page.mouse.down()
            page.mouse.move(*at(a[0] + 200, a[1] + 100), steps=4)
            page.mouse.up()
            self.assertEqual([middle('items-0'), middle('items-1')], [[a[0] + 200, a[1] + 100], [b[0] + 200, b[1] + 100]])
            page.click('#undo')
            page.click('#pickSeveral')
            page.keyboard.press('Escape')                   # Escape ends it as well
            self.assertEqual([page.get_attribute('#pickSeveral', 'aria-pressed'), page.evaluate('pickingSeveral')], ['false', False])
            self.assertEqual(page.evaluate('planYaml()'), before)
            self.assertEqual(errors, [])
            browser.close()

    def test_workspace(self):
        """Tools stand on a rail, what can be added is in the panel, and what is selected shows at the top of the inspector."""
        root = Path(__file__).resolve().parents[1]
        starter = root / 'projects' / '_starter' / 'plan.yaml'
        seen = """id => { const e = document.getElementById(id), r = e.getBoundingClientRect(), top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
            return r.width > 0 && r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth && !!top && (e.contains(top) || top.contains(e)); }"""
        twice = "() => { const ids = [...document.querySelectorAll('[id]')].map(e => e.id); return [...new Set(ids.filter((id, k) => ids.indexOf(id) !== k))]; }"
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(starter), html)
            browser = launch(runtime)
            for width, height in [(1440, 900), (1280, 720), (1024, 768), (768, 1024), (390, 844)]:
                with self.subTest(width=width):
                    phone, wide = width < 600, width >= 1180
                    page = browser.new_page(viewport=dict(width=width, height=height), has_touch=phone, is_mobile=phone)
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.set_content(html.read_text(encoding='utf-8'))
                    page.set_default_timeout(5000)
                    click = page.tap if phone else page.click
                    self.assertEqual(page.evaluate(twice), [])
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight'))
                    # the tools and the view are in reach without scrolling
                    for name in ['layer-objects', 'plan', 'preview', 'walk', 'undo', 'redo', 'fit'] + ([] if phone else ['rulerUnits', 'layer-structure', 'direct-wall', 'direct-opening', 'measureNow', 'theme', 'objects']):
                        self.assertTrue(page.evaluate(seen, name), name)
                    # the units are under the plan where its line is long, and with the plan's settings in the column where it is short: there the line is for the hint
                    self.assertEqual(page.evaluate("rulerUnits.closest('footer, #footChoices').id"), '' if width >= 1024 else 'footChoices')
                    if phone:
                        page.evaluate("rulerUnits.scrollIntoView({block: 'center'})"); self.assertTrue(page.evaluate(seen, 'rulerUnits'))
                        self.assertEqual(page.evaluate("hint.scrollHeight <= hint.clientHeight + 1 && hint.textContent.includes('pan')"), True)      # and the hint is whole
                        page.evaluate("dock.scrollTop = 0")
                    # the bar above the plan keeps to one row
                    self.assertEqual(page.evaluate("new Set([...document.querySelectorAll('main>article>nav>*')].filter(e => e.getClientRects().length).map(e => { const r = e.getBoundingClientRect(); return Math.round((r.top + r.bottom) / 40); })).size"), 1)
                    # what is selected is shown at once, also when the column was scrolled away from it
                    page.evaluate("for (const id of ['inspector', 'dock', 'panel']) document.getElementById(id).scrollTop = 600")
                    box = page.locator('[data-id="items-0"] path').first.bounding_box()
                    (page.touchscreen.tap if phone else page.mouse.click)(box['x'] + box['width']/2, box['y'] + box['height']/2)
                    expect(page.locator('#x')).to_have_value('300')
                    for name in ['objects'] + ([] if phone else ['x', 'rotate', 'remove']):
                        self.assertTrue(page.evaluate(seen, name), name)
                    # a value typed far down does not make the column jump
                    held = page.evaluate("['inspector', 'dock'].map(id => { const e = document.getElementById(id); e.scrollTop = 80; return e.scrollTop; })")
                    page.fill('#x', '350')
                    page.locator('#x').blur()
                    expect(page.locator('#x')).to_have_value('350')
                    expect(page.locator('#undo')).to_be_enabled()
                    self.assertEqual(page.evaluate("[inspector.scrollTop, dock.scrollTop]"), held)
                    # a door brings buttons of its own, and no id is used twice with them
                    page.evaluate("selected='doors-0';refresh()")
                    expect(page.locator('button#side')).to_have_text('Other side')
                    self.assertEqual(page.evaluate(twice), [])
                    click('#layer-rooms')
                    expect(page.locator('#layer-rooms')).to_have_attribute('aria-pressed', 'true')
                    expect(page.locator('#heading')).to_have_text('Room boundaries')
                    expect(page.locator('#snapping')).to_be_hidden()
                    click('#layer-objects')
                    expect(page.locator('#snapping')).to_be_visible()
                    # a draw tool says what it draws with in the inspector
                    click('#direct-wall')
                    expect(page.locator('#direct-wall')).to_have_attribute('aria-pressed', 'true')
                    expect(page.locator('#directOptions')).to_be_visible()
                    if not phone: self.assertTrue(page.evaluate(seen, 'directDone'))
                    click('#directDone')
                    expect(page.locator('#direct-wall')).to_have_attribute('aria-pressed', 'false')
                    # the furniture library opens in the panel, with the plan beside it
                    click('#browseFurniture')
                    expect(page.locator('#catalog')).to_be_visible()
                    expect(page.locator('#properties')).to_be_hidden()
                    self.assertTrue(page.evaluate(seen, 'closeCatalog'))
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
                    if wide: self.assertTrue(page.evaluate(seen, 'objects'))
                    click('#closeCatalog')
                    expect(page.locator('#properties')).to_be_visible()
                    # the panel is put away for more room, and is there while one of its lists is open
                    expect(page.locator('#panelToggle')).to_be_visible(visible=wide)
                    expect(page.locator('#panelMenus')).to_be_hidden()                 # kept open, or in a narrower window: the groups are in the panel
                    if wide:
                        room = page.evaluate('stage.clientWidth')
                        page.click('#panelToggle')
                        expect(page.locator('#panelToggle')).to_have_attribute('aria-expanded', 'false')
                        expect(page.locator('#panel')).to_be_hidden()
                        self.assertGreater(page.evaluate('stage.clientWidth'), room + 200)
                        page.click('#panelToggle')
                        expect(page.locator('#panel')).to_be_visible()
                        self.assertEqual(page.evaluate('stage.clientWidth'), room)
                        page.click('#panelToggle')
                        page.evaluate('showLevels(true)')
                        expect(page.locator('#floorPanel')).to_be_visible()
                        expect(page.locator('#panelToggle')).to_have_attribute('aria-expanded', 'true')
                        # the cards of the design options stand side by side: a rule for the plan's own article must not reach them
                        page.click('#closeLevels')
                        expect(page.locator('#panel')).to_be_hidden()
                        page.click('#menuProject')
                        page.click('#openDesigns')
                        cards = page.evaluate("[...document.querySelectorAll('dialog[open] article')].map(a => { const r = a.getBoundingClientRect(); return [r.left, r.right]; })")
                        self.assertEqual(len(cards), 2)
                        self.assertLessEqual(cards[0][1], cards[1][0])
                    self.assertEqual(errors, [])
                    page.close()
            browser.close()

    def test_every_dialog_has_the_same_frame(self):
        """A dialog has its title at the left of its head and a cross at the right. The cross does what Cancel does. The dialog still opens with its
        first field in hand, Cancel comes before the main button, and the widths are the few there are."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html, errors = Path(folder) / 'editor.html', []
            editor.write(model.load(root / 'tests/projects/reef-house/plan.yaml'), html)
            browser = launch(runtime)
            page = browser.new_page(viewport=dict(width=1440, height=900))
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(html.as_uri())
            value = page.evaluate
            page.click('#layer-objects'); page.click('#cabNew')
            expect(page.locator('#cabDialog')).to_be_visible()
            self.assertEqual(value('document.activeElement.id'), 'cabKind')            # the first field, not the cross before it
            expect(page.locator('#cabDialog .dialogHead h2')).to_have_text('Cabinetry designer')
            self.assertEqual(value("[...document.querySelectorAll('#cabActions button')].map(b=>b.id)"), ['cabCancel', 'cabApply'])
            before = value('yaml()')
            page.fill('#cabWidth', '2400')
            page.click('#cabDialog .dialogX'); expect(page.locator('#cabDialog')).to_be_hidden()
            self.assertEqual(value('yaml()'), before)                                   # it cancelled: nothing was added
            page.click('#showKeys'); expect(page.locator('#keysDialog')).to_be_visible()
            self.assertEqual(value('document.activeElement.id'), 'keysClose')           # the cross is the one thing to press there, so the keyboard is on it
            page.keyboard.press('Enter')
            expect(page.locator('#keysDialog')).to_be_hidden()
            frames = value("""[...document.querySelectorAll('dialog')].filter(d=>!['askDialog','seatDialog','decorDialog'].includes(d.id)).map(d=>{
              d.showModal(); const box=d.getBoundingClientRect(),cross=d.querySelector('.dialogX').getBoundingClientRect(),title=d.querySelector('h2,b');
              const found={id:d.id,width:Math.round(box.width),right:Math.round(box.right-cross.right),top:Math.round(cross.top-box.top),size:Math.round(Math.min(cross.width,cross.height)),
                title:Math.round(title.getBoundingClientRect().top-box.top),left:title.getBoundingClientRect().left<cross.left,focus:document.activeElement?.className==='dialogX'&&d.querySelectorAll('input:not([type=hidden]),select,textarea').length>0&&[...d.querySelectorAll('input:not([type=hidden]),select,textarea')].some(e=>e.getClientRects().length&&!e.disabled)};
              d.close(); return found})""")
            self.assertGreater(len(frames), 30)
            for frame in frames:
                with self.subTest(dialog=frame['id']):
                    self.assertIn(frame['width'], (440, 560, 920, 1120))
                    self.assertLessEqual(frame['right'], 20); self.assertLessEqual(frame['top'], 20)      # the cross is in the top corner
                    self.assertGreaterEqual(frame['size'], 36)
                    self.assertLessEqual(frame['title'], 34); self.assertTrue(frame['left'])             # the title is at the top, before the cross
                    self.assertFalse(frame['focus'])                                                      # a field there is has the keyboard, not the cross
            self.assertEqual(errors, [])
            browser.close()

    def test_what_the_editor_says_and_where(self):
        """The line under the plan says what the tool in hand does. What was done is a notice over the plan that goes away. A value that was not taken is said at its field.
        A question before something is lost is asked in the editor's own dialog, and the keys are listed behind the ? under the plan."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html, errors, boxes = Path(folder) / 'editor.html', [], []
            editor.write(model.load(root / 'tests/projects/reef-house/plan.yaml'), html)
            browser = launch(runtime)
            page = browser.new_page(viewport=dict(width=1440, height=900))
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('dialog', lambda box: (boxes.append(box.message), box.dismiss()))      # a box of the browser: there is to be none
            page.goto(html.as_uri())
            value = page.evaluate
            box = lambda s: value("s=>{const b=document.querySelector(s).getBoundingClientRect();return [b.left,b.top,b.right,b.bottom].map(Math.round)}", s)
            notice, words, note, hint = page.locator('#notice'), page.locator('#noticeText'), page.locator('#fieldWrong'), page.locator('#hint')
            rest = 'Drag an object to move · Shift-click to select several · Drag empty space to pan'
            expect(notice).to_be_hidden()
            self.assertEqual(value('[readingTime("Done"),readingTime("a".repeat(100)),readingTime("a".repeat(400))]'), [4000, 7500, 12000])    # long enough to read it
            piece = value("records().find(o=>o.key==='items'&&canTilt(o))")
            page.select_option('#objects', piece['id'])

            # what was done: a notice over the plan, in the stage, and the line under the plan goes on saying what the tool does
            page.fill('#bs-angle', '90'); page.press('#bs-angle', 'Enter')
            expect(notice).to_be_visible(); expect(words).to_have_text(piece['name'] + ' at 90°')
            self.assertEqual([notice.get_attribute('data-kind'), words.get_attribute('role'), words.get_attribute('aria-live')], ['done', 'status', 'polite'])
            expect(hint).to_have_text(rest)
            stage, at = box('#stage'), box('#notice')
            self.assertTrue(stage[0] < at[0] and at[2] < stage[2] and 0 < stage[3] - at[3] <= 16 and abs((at[0] + at[2]) - (stage[0] + stage[2])) <= 2, [stage, at])
            self.assertGreaterEqual(value("parseFloat(getComputedStyle(noticeText).fontSize)"), 14)
            # it waits while the pointer is on it, and goes away by itself after that
            page.hover('#noticeText'); page.wait_for_timeout(4400); expect(notice).to_be_visible()
            page.mouse.move(stage[0] + 40, stage[1] + 40); expect(notice).to_be_hidden(timeout=6000)
            expect(words).to_have_text(piece['name'] + ' at 90°')                          # what it said can still be read by a test
            value("sayDone('Done')"); expect(notice).to_be_visible(); page.click('#noticeClose'); expect(notice).to_be_hidden()

            # a value that was not taken: said at the field, which is marked and has the value it had. No notice says it a second time
            page.fill('#bs-angle', '999'); page.press('#bs-angle', 'Enter')
            expect(note).to_be_visible(); expect(note).to_have_text('Enter an angle between −360° and 360°.')
            expect(notice).to_be_hidden()
            self.assertEqual([note.get_attribute('role'), page.get_attribute('#bs-angle', 'aria-invalid'), page.get_attribute('#bs-angle', 'aria-describedby'), page.input_value('#bs-angle')],
                             ['alert', 'true', 'fieldWrong', '90'])
            field, tip = box('#bs-angle'), box('#fieldWrong')
            self.assertTrue(0 < tip[1] - field[3] <= 12 or 0 < field[1] - tip[3] <= 12, [field, tip])                 # right under it, or over it
            self.assertTrue(tip[0] >= 0 and tip[2] <= 1440 and tip[1] >= 0 and tip[3] <= 900, tip)
            self.assertEqual(last_said(page).inner_text(), 'Enter an angle between −360° and 360°.')
            expect(hint).to_have_text(rest)
            page.fill('#bs-angle', '45')                                                   # typing puts it right: the mark goes
            expect(note).to_have_count(0); self.assertIsNone(page.get_attribute('#bs-angle', 'aria-invalid'))
            page.press('#bs-angle', 'Enter'); expect(words).to_have_text(piece['name'] + ' at 45°')
            # a length that is no length is said at its field too, and something done takes an old mark away
            page.select_option('#rulerUnits', 'ft')
            page.fill('#x', 'wide'); page.press('#x', 'Enter')
            expect(note).to_contain_text('That is not a length'); self.assertEqual(page.get_attribute('#x', 'aria-invalid'), 'true')
            value("sayDone('Done')"); expect(note).to_have_count(0); self.assertIsNone(page.get_attribute('#x', 'aria-invalid'))
            page.select_option('#rulerUnits', 'mm')
            # what went wrong where there is no field: a notice that says so with a mark, not with its colour alone, and stays twice as long
            value("sayWrong('Not saved · The folder cannot be written to')")
            expect(notice).to_be_visible()
            self.assertEqual([notice.get_attribute('data-kind'), words.get_attribute('aria-live'), value("getComputedStyle(noticeMark,':before').content"), value('noticeLeft')],
                             ['wrong', 'assertive', '"!"', 8160])
            value('hideNotice()')

            # a tool in hand: the line under the plan says what it does, and no notice
            page.focus('#stage'); page.keyboard.press('w')
            expect(hint).to_have_text('Tap where the wall starts'); expect(notice).to_be_hidden()
            page.keyboard.press('Escape'); expect(hint).to_have_text(rest)

            # the list of keys: behind the ? under the plan, and the ? key
            page.click('#showKeys'); expect(page.locator('#keysDialog')).to_be_visible()
            self.assertGreaterEqual(page.locator('#keysDialog kbd').count(), 40)
            expect(page.locator('#keysDialog')).to_contain_text('Paste under the pointer')
            page.keyboard.press('w'); self.assertIsNone(value('directTool'))               # the keys are for the list while it is open
            page.click('#keysClose'); expect(page.locator('#keysDialog')).to_be_hidden()
            page.focus('#stage'); page.keyboard.press('?'); expect(page.locator('#keysDialog')).to_be_visible()
            page.keyboard.press('Escape'); expect(page.locator('#keysDialog')).to_be_hidden()
            page.select_option('#objects', piece['id'])
            page.focus('#bs-angle'); page.keyboard.press('?'); expect(page.locator('#keysDialog')).to_be_hidden()      # typed into a field, it is a character

            # a question before something is lost: the editor's own dialog. The safe answer has the keyboard, and Escape is no
            floors = lambda: value('all.floors.length')
            page.click('#browseLevels'); page.select_option('#floor', index=1)
            page.click('#removeLevel')
            ask = page.locator('#askDialog'); expect(ask).to_be_visible()
            expect(page.locator('#askText')).to_have_text('Remove this floor and the stairs leading to it? Lifts then stop one floor lower.')
            self.assertEqual([value('document.activeElement.id'), page.inner_text('#askYes'), ask.get_attribute('role'), 'danger' in page.get_attribute('#askYes', 'class')],
                             ['askNo', 'Remove the floor', 'alertdialog', True])
            page.keyboard.press('Escape'); expect(ask).to_be_hidden(); self.assertEqual(floors(), 2)
            page.click('#removeLevel'); page.click('#askNo'); expect(ask).to_be_hidden(); self.assertEqual(floors(), 2)
            page.click('#removeLevel'); page.click('#askYes'); expect(ask).to_be_hidden()
            page.wait_for_function('!all.floors||all.floors.length===1')
            self.assertEqual([boxes, errors], [[], []])
            page.close()

            # a phone: the notice keeps inside the plan, the note inside the window, and there is no list of keys where there are no keys
            phone = browser.new_page(viewport=dict(width=390, height=844), has_touch=True, is_mobile=True)
            phone.on('pageerror', lambda e: errors.append(str(e)))
            phone.goto(html.as_uri())
            page, value = phone, phone.evaluate
            expect(page.locator('#showKeys')).to_be_hidden()
            value("sayDone('Updated from ground-floor.dxf · 3 walls moved · 2 doors added · rooms changed: Kitchen, Hall · Check doors, windows and room names by eye')")
            stage, at = box('#stage'), box('#notice')
            self.assertTrue(stage[0] <= at[0] and at[2] <= stage[2] and stage[1] <= at[1] and at[3] <= stage[3], [stage, at])
            self.assertGreaterEqual(value("document.querySelector('#noticeClose').getBoundingClientRect().height"), 44)
            page.select_option('#objects', piece['id'])
            page.fill('#bs-angle', '999'); page.press('#bs-angle', 'Enter')
            tip = box('#fieldWrong'); self.assertTrue(tip[0] >= 0 and tip[2] <= 390 and tip[1] >= 0 and tip[3] <= 844, tip)
            self.assertEqual(value('document.documentElement.scrollWidth<=innerWidth'), True)
            self.assertEqual(errors, [])
            browser.close()

    def test_walk_has_the_stage_and_the_plan_is_a_map(self):
        """Walk fills the stage. The plan is a small map in a corner, and a click on it is a place to stand. The plan comes beside the walk when that is chosen,
        or when a tool of the plan is taken. On a phone Walk has the room of the inspector as well."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html, errors = Path(folder) / 'editor.html', []
            editor.write(model.load(root / 'tests/projects/reef-house/plan.yaml'), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1440, height=900))
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(html.as_uri())
            value = page.evaluate
            box = lambda s: value("s=>{const b=document.querySelector(s).getBoundingClientRect();return [b.left,b.top,b.width,b.height].map(Math.round)}", s)
            classes = lambda: sorted(value("[...stage.classList].filter(c=>['split','mapPlan','noPlan'].includes(c))"))
            spot = lambda x, y: value("([x,y])=>{const p=new DOMPoint(x,y).matrixTransform(drawing.getScreenCTM());return [p.x,p.y]}", [x, y])
            in_walk = lambda: page.wait_for_function("walking&&!!view&&!document.querySelector('#model').hidden")
            value('magnify(2)')                                # the plan is zoomed in, as someone at work on it has it
            zoomed = page.get_attribute('#drawing', 'viewBox')
            page.click('#walk'); in_walk()
            stage, walk, plan = box('#stage'), box('#model'), box('#drawing')
            self.assertEqual([classes(), walk, box('#walkUI')], [['mapPlan', 'split'], stage, stage])
            self.assertTrue(150 <= plan[2] <= 320 and abs(plan[2] * 3 / 4 - plan[3]) <= 1, plan)
            gaps = [stage[0] + stage[2] - plan[0] - plan[2], stage[1] + stage[3] - plan[1] - plan[3]]
            self.assertTrue(all(abs(gap - 12) <= 1 for gap in gaps), gaps)            # in the corner at the bottom right
            self.assertEqual([box('#walkMap'), page.is_visible('#walkMap'), page.is_visible('#placeView'), page.input_value('#walkPlan')], [plan, True, False, 'map'])
            self.assertEqual(value("(([x,y,w,h])=>document.elementFromPoint(x+w/2,y+h/2).id)", plan), 'walkMap')   # the map is over the walk, and takes the click
            # the map is the whole floor without its words, and the place of the view is on it
            x, y, w, h = map(float, page.get_attribute('#drawing', 'viewBox').split())
            self.assertTrue(x < 0 and y < 0 and x + w > value('X') and y + h > value('Y'), [x, y, w, h])
            self.assertEqual([value("getComputedStyle(drawing.querySelector('text')).display"), page.get_attribute('#walker', 'visibility')], ['none', 'visible'])
            # a click on the map is a place to stand: in the room that was clicked, on the free floor nearest to the click
            rooms = {r['name']: r for r in value('plan.rooms.map(r=>({name:r.name,at:tourStand(r)}))')}
            page.mouse.click(*spot(*rooms['Study']['at']))
            expect(page.locator('#location')).to_have_text('Study')
            self.assertEqual(value('document.activeElement.id'), 'model')          # the keys walk on from there
            taken = value("(()=>{const p=plan.items.map(a=>[a.at[0]+a.at[2]/2,a.at[1]+a.at[3]/2]).find(p=>roomAtView(...p)&&roomAtView(...p).name!=='Study'&&!canStand(...p));return {p,room:roomAtView(...p).name}})()")
            page.mouse.click(*spot(*taken['p']))               # the middle of a piece of furniture
            expect(page.locator('#location')).to_have_text(taken['room'])
            self.assertTrue(value('canStand(view.x,view.y)'))
            # off the floor, in a garden, the map is the floor and the way to where the view is. It is the floor again when the walk is back on it
            floor, home = page.get_attribute('#drawing', 'viewBox'), value('[view.x,view.y]')
            value('view.x=-6000;view.y=Y+9000;markView()')
            x, y, w, h = map(float, page.get_attribute('#drawing', 'viewBox').split())
            self.assertTrue(x < -7000 and y < 0 and x + w > value('X') and y + h > value('Y') + 10000, [x, y, w, h])
            self.assertEqual(page.get_attribute('#walker', 'visibility'), 'visible')
            value('([x,y])=>{view.x=x;view.y=y;markView()}', home)
            self.assertEqual(page.get_attribute('#drawing', 'viewBox'), floor)
            # the plan beside the walk, at the size and the zoom it had: the plan to work on. The choice is kept
            page.select_option('#walkPlan', 'beside')
            plan, walk = box('#drawing'), box('#model')
            self.assertEqual([classes(), plan[0], plan[1], plan[3], walk[0] + walk[2]], [['split'], stage[0], stage[1], stage[3], stage[0] + stage[2]])
            self.assertTrue(abs(plan[2] - stage[2] * .46) <= 1 and abs(walk[2] - stage[2] * .54) <= 1, [plan, walk])
            self.assertEqual([page.get_attribute('#drawing', 'viewBox'), page.is_visible('#walkMap'), page.is_visible('#placeView'), value("localStorage.getItem('drafttour-walk-plan')")],
                             [zoomed, False, True, 'beside'])
            self.assertEqual(value("getComputedStyle(drawing.querySelector('text')).display"), 'block')
            # no plan at all
            page.select_option('#walkPlan', 'none')
            self.assertEqual([classes(), box('#model'), value("getComputedStyle(drawing).visibility"), page.is_visible('#placeView')], [['noPlan', 'split'], stage, 'hidden', False])
            # a tool of the plan needs the plan: it comes beside the walk, and the choice that was made stays the choice
            for tool in ('#layer-rooms', '#direct-wall', '#measureNow'):
                page.select_option('#walkPlan', 'map')
                page.click(tool)
                self.assertEqual([classes(), page.input_value('#walkPlan'), value("localStorage.getItem('drafttour-walk-plan')"), value('walking')], [['split'], 'beside', 'map', True], tool)
                page.keyboard.press('Escape')
            page.click('#layer-objects')
            # out of Walk the plan has the stage again, as it was
            page.click('#plan')
            self.assertEqual([classes(), box('#drawing'), page.get_attribute('#drawing', 'viewBox'), page.is_visible('#walkMap')], [[], stage, zoomed, False])
            page.click('#walk'); in_walk()
            self.assertEqual(classes(), ['mapPlan', 'split'])                       # the choice that was kept
            page.select_option('#walkPlan', 'none')
            kept = lambda: value("localStorage.getItem('drafttour-walk-plan')")
            before = kept()
            page.wait_for_timeout(1000)                         # time for the browser to write the choice: on a busy computer the old one came back
            page.reload(); after = kept()
            page.click('#walk'); in_walk()
            self.assertEqual([classes(), page.input_value('#walkPlan')], [['noPlan', 'split'], 'none'], f'kept before the reload: {before}, after it: {after}')
            # while a video is made nothing lies over the picture
            page.select_option('#walkPlan', 'map')
            value("document.querySelector('#walkUI').classList.add('filming')")
            self.assertEqual([page.is_visible('#walkMap'), value("getComputedStyle(drawing).visibility")], [False, 'hidden'])
            value("document.querySelector('#walkUI').classList.remove('filming')")
            self.assertEqual([page.is_visible('#walkMap'), value("getComputedStyle(drawing).visibility")], [True, 'visible'])
            # changing the interiors in Walk has neither the map nor the choice
            page.select_option('#walkPlan', 'map')
            page.click('#walkEdit')
            self.assertEqual([page.is_visible('#walkMap'), page.is_visible('#walkPlan'), box('#model')], [False, False, box('#stage')])
            page.click('#insideClose')
            self.assertEqual([page.is_visible('#walkMap'), page.is_visible('#walkPlan'), classes()], [True, True, ['mapPlan', 'split']])
            page.close()

            # a phone: Walk has the room of the inspector, the map is at the left as the arrows are at the right, and the inspector comes back with the plan
            phone = browser.new_page(viewport=dict(width=390, height=844), has_touch=True, is_mobile=True)
            phone.on('pageerror', lambda e: errors.append(str(e)))
            phone.goto(html.as_uri())
            page, before = phone, phone.evaluate("document.querySelector('#stage').clientHeight")
            value = page.evaluate
            folded = lambda: value("dock.classList.contains('folded')")
            self.assertFalse(folded())
            page.tap('#walk'); in_walk()
            stage, plan, pad = box('#stage'), box('#drawing'), box('.pad')
            self.assertTrue(folded() and stage[3] > before + 200 and box('#model') == stage, [before, stage])
            self.assertTrue(plan[0] == 5 and plan[2] >= 116 and pad[0] > plan[0] + plan[2] and abs(stage[1] + stage[3] - plan[1] - plan[3] - 5) <= 1, [plan, pad])
            self.assertEqual(value('document.documentElement.scrollWidth<=innerWidth'), True)
            page.touchscreen.tap(*spot(*rooms['Study']['at']))
            expect(page.locator('#location')).to_have_text('Study')
            page.tap('#layer-rooms')
            self.assertEqual([folded(), page.input_value('#walkPlan'), box('#stage')[3] < stage[3]], [False, 'beside', True])
            page.select_option('#walkPlan', 'map')
            self.assertTrue(folded())
            page.tap('#plan')
            self.assertEqual([folded(), classes()], [False, []])
            self.assertLessEqual(abs(value("document.querySelector('#stage').clientHeight") - before), 15)      # but for a line more or less of the hint under it: a line is 15 high
            page.tap('#dockToggle')                            # folded by hand: Walk leaves that alone
            page.tap('#walk'); in_walk(); page.tap('#plan')
            self.assertTrue(folded())
            self.assertEqual(errors, [])
            browser.close()

    def test_the_panel_is_away_and_its_groups_are_menus(self):
        """In a wide window the plan has the room of the panel. The groups of the panel are menus in the bar at the top: each flies out under its name and
        goes when something is chosen. A list still opens as a column, and the button beside the views keeps the panel open."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(root / 'tests/projects/reef-house/plan.yaml'), html)
            browser, errors = launch(runtime), []
            def opened(width, height):
                page = browser.new_page(viewport=dict(width=width, height=height))
                page.add_init_script("window.draftTourPanel=''")                    # as a first visit
                page.on('pageerror', lambda error: errors.append(str(error))); page.set_default_timeout(8000); page.goto(html.as_uri()); return page
            page = opened(1440, 900)
            value, shown, away = page.evaluate, lambda at: expect(page.locator(at)).to_be_visible(), lambda at: expect(page.locator(at)).to_be_hidden()
            focus, room = lambda: value('document.activeElement.id'), lambda: value('stage.clientWidth')
            away('#panel'); shown('#panelMenus'); away('#menuTrace')
            whole = room()
            self.assertEqual(whole, 1440 - 74 - 272)                                   # the rail and the inspector, and the plan has the rest
            self.assertEqual(page.get_attribute('#panelToggle', 'aria-expanded'), 'false')
            self.assertEqual(len({round(page.locator(at).bounding_box()['y'] / 10) for at in ('#menuBuild', '#importFile', '#generateTour')}), 1)
            # a menu shows its group alone, over the plan, with the keyboard in it
            page.click('#menuBuild')
            shown('#browseLevels'); shown('#drawWalls'); away('#browseFurniture'); away('#openDesigns'); away('#groupBuild')
            self.assertEqual([page.get_attribute('#menuBuild', 'aria-expanded'), focus(), room()], ['true', 'browseLevels', whole])
            box, menu = page.locator('#panel').bounding_box(), page.locator('#menuBuild').bounding_box()
            self.assertEqual([round(box['x']), round(box['y'])], [round(menu['x']), round(page.locator('header').bounding_box()['height'])])
            self.assertLessEqual(box['y'] + box['height'], 900)
            # the next one opens under the pointer, and a click on it leaves it open
            page.click('#menuFurnish')
            shown('#browseFurniture'); away('#browseLevels')
            self.assertEqual([page.get_attribute(at, 'aria-expanded') for at in ('#menuBuild', '#menuFurnish')], ['false', 'true'])
            page.click('#menuFurnish'); away('#panel')                                  # and the click after that closes it
            # arrows move in a menu and from menu to menu, and Escape gives the keyboard back to the name of the menu
            page.focus('#menuFurnish'); page.keyboard.press('Enter')
            self.assertEqual(focus(), 'browseFurniture')
            page.keyboard.press('ArrowDown'); self.assertEqual(focus(), 'pfNew')
            page.keyboard.press('ArrowUp'); page.keyboard.press('ArrowUp'); self.assertEqual(focus(), 'add')
            page.keyboard.press('ArrowUp'); self.assertEqual(focus(), 'library')
            page.keyboard.press('ArrowDown'); self.assertEqual(focus(), 'library')      # in a list to choose from, the arrows choose
            page.focus('#tvNew'); page.keyboard.press('ArrowRight')
            shown('#browseMaterials'); self.assertEqual(focus(), 'browseMaterials')
            page.keyboard.press('ArrowLeft'); self.assertEqual(focus(), 'browseFurniture')
            page.keyboard.press('Escape')
            away('#panel'); self.assertEqual([focus(), page.get_attribute('#menuFurnish', 'aria-expanded')], ['menuFurnish', 'false'])
            # what is chosen closes the menu: a window opens over the whole plan
            page.click('#menuFurnish'); page.click('#pfNew')
            shown('#pfDialog'); away('#panel')
            page.keyboard.press('Escape'); away('#pfDialog')
            # a thing to add is chosen in the menu, which stays for that, and added with its button
            count = value('plan.items.length')
            page.click('#menuFurnish'); page.select_option('#library', index=1); shown('#add'); page.click('#add')
            away('#panel'); self.assertEqual(value('plan.items.length+plan.walls.length+plan.doors.length+plan.windows.length>' + str(count)), True)
            # a click on the plan closes it as well
            page.click('#menuProject'); shown('#openDesigns')
            page.mouse.click(700, 500); away('#panel')
            # a list is a column beside the plan while it is open, and the plan has its room again after
            page.click('#menuFurnish'); page.click('#browseFurniture')
            shown('#catalog'); away('#properties'); self.assertLess(room(), whole - 200)
            self.assertEqual(page.get_attribute('#panelToggle', 'aria-expanded'), 'true')
            page.click('#closeCatalog')
            away('#panel'); self.assertEqual([room(), focus()], [whole, 'menuFurnish'])
            # another menu takes the place of a list that is open
            page.click('#menuStyle'); page.click('#browseLighting'); shown('#lightingPanel')
            page.click('#menuProject'); away('#lightingPanel'); shown('#openCosts'); self.assertEqual([value('lightingOpen'), room()], [False, whole])
            page.keyboard.press('Escape')
            # the image to trace has its tools in a menu of its own, which is there with the image
            value("plan.reference={image:'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',mm_per_px:10,origin_px:[0,0]};refresh()")
            shown('#menuTrace'); page.click('#menuTrace')
            shown('#opacity'); shown('#trace'); away('#browseLevels')
            page.fill('#opacity', '30'); shown('#trace')                                 # a slider is worked in the menu
            page.click('#trace'); away('#panel'); self.assertTrue(value('tracing'))
            page.keyboard.press('Escape'); self.assertFalse(value('tracing'))
            page.click('#menuTrace'); value("plan.reference=null;refresh()"); away('#panel'); away('#menuTrace')
            # what waits in the Project menu shows on its name
            dot = "getComputedStyle(menuProject,'::after').width"
            self.assertEqual([value(dot), value("menuProject.dataset.note||''")], ['auto', ''])            # nothing waits
            value("$('layoutBadge').textContent='2 problems';menuNotes()")
            self.assertEqual([value(dot), page.get_attribute('#menuProject', 'title'), page.get_attribute('#menuProject', 'aria-label')], ['7px', '2 problems', 'Project · 2 problems'])
            value("$('layoutBadge').textContent='';menuNotes()")
            self.assertEqual([value(dot), page.get_attribute('#menuProject', 'aria-label')], ['auto', 'Project'])
            # the button beside the views keeps the panel open, as a column with every group, and that is remembered
            page.click('#panelToggle')
            shown('#browseLevels'); shown('#openDesigns'); shown('#groupBuild'); away('#panelMenus'); self.assertLess(room(), whole - 200)
            self.assertEqual([value("localStorage.getItem('drafttour-panel')"), value('document.documentElement.dataset.panel')], ['kept', 'kept'])
            page.click('#browseFurniture'); page.click('#closeCatalog'); shown('#browseLevels'); self.assertEqual(focus(), 'browseFurniture')
            page.click('#panelToggle')
            away('#panel'); shown('#panelMenus'); self.assertEqual([value("localStorage.getItem('drafttour-panel')"), room()], [None, whole])
            # put away with a list open, the list is closed
            page.click('#menuFurnish'); page.click('#browseFurniture'); page.click('#panelToggle')
            away('#panel'); self.assertEqual(value('libraryOpen'), False)
            # a narrower window has the panel in the column it shares with the inspector, and no menus. Made wide again, they are back
            page.click('#menuBuild'); page.set_viewport_size(dict(width=1024, height=768))
            away('#panelMenus'); shown('#browseLevels'); shown('#openDesigns'); shown('#groupBuild')
            self.assertEqual(value("getComputedStyle(panel).position"), 'static')
            self.assertFalse(value('document.documentElement.scrollWidth > innerWidth'))
            page.set_viewport_size(dict(width=1280, height=720))
            shown('#panelMenus'); away('#panel'); self.assertEqual(room(), 1280 - 74 - 272)
            page.click('#menuProject'); box = page.locator('#panel').bounding_box()
            self.assertLessEqual(box['y'] + box['height'], 720)                           # the longest menu fits a small laptop
            self.assertEqual(errors, [])
            browser.close()

    def test_light_and_dark(self):
        """The editor is close to black and white in a light and a dark mode. It follows the computer until the button on the rail is used, and remembers the choice."""
        root = Path(__file__).resolve().parents[1]
        starter = root / 'projects' / '_starter' / 'plan.yaml'
        light = """sel => { const c = getComputedStyle(document.querySelector(sel)).backgroundColor.match(/[\\d.]+/g).map(Number); return (c[0] + c[1] + c[2]) / 3; }"""
        ratio = """sel => { const e = document.querySelector(sel), lum = s => { const c = s.match(/[\\d.]+/g).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
            return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]; };
            let back = e; while (getComputedStyle(back).backgroundColor.endsWith(', 0)')) back = back.parentElement;
            const a = lum(getComputedStyle(e).color), b = lum(getComputedStyle(back).backgroundColor); return (Math.max(a, b) + .05) / (Math.min(a, b) + .05); }"""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(starter), html)
            browser = launch(runtime)
            for scheme in ('light', 'dark'):
                with self.subTest(scheme=scheme):
                    other = 'dark' if scheme == 'light' else 'light'
                    context = browser.new_context(viewport=dict(width=1280, height=800), color_scheme=scheme)
                    page = context.new_page()
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.goto(html.as_uri())
                    page.set_default_timeout(5000)
                    dark = lambda: [page.evaluate(light, sel) < 90 for sel in ('#panel', '#inspector', '#rail', 'nav', 'footer')]
                    def readable(sel):                                           # waited for: a tool's colours take a moment to change
                        try: page.wait_for_function(f'sel => ({ratio})(sel) >= 4.5', arg=sel, timeout=2000)
                        except Exception: self.fail(f'{sel}: {page.evaluate(ratio, sel):.2f} to 1')
                    self.assertEqual(dark(), [scheme == 'dark'] * 5)
                    # the bar at the top is black and the drawing board is paper in both
                    self.assertLess(page.evaluate(light, 'header'), 60)
                    paper = page.evaluate("getComputedStyle(document.querySelector('#stage')).backgroundImage.match(/rgb\\(([^)]+)\\)/)[1].split(',').map(Number)")
                    self.assertGreater(min(paper), 200)
                    # words can be read: names of tools, a launcher, a heading, small print, a field and the hint
                    page.evaluate("selected='items-0';refresh()")
                    for sel in ('#layer-objects', '#layer-rooms', '#browseFurniture', '#heading', '#groupBuild', '#holds small', '#x', '#hint', '#plan', '#walk', '#theme', '#export', '#title'):
                        readable(sel)
                    # the ring that shows where the keyboard is can be seen on paper and on a button filled with ink
                    ring = """() => { const e = document.activeElement, st = getComputedStyle(e), lum = s => { const c = s.match(/[\\d.]+/g).slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
                        return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]; };
                        let back = e; while (getComputedStyle(back).backgroundColor.endsWith(', 0)')) back = back.parentElement;
                        const a = lum(st.outlineColor), b = lum(getComputedStyle(back).backgroundColor); return [e.id, st.outlineStyle, parseFloat(st.outlineWidth), (Math.max(a, b) + .05) / (Math.min(a, b) + .05)]; }"""
                    page.keyboard.press('Tab')
                    for name in (None, 'add', 'x', 'layer-objects'):
                        if name: page.locator('#' + name).focus()
                        at, style, width, seen = page.evaluate(ring)
                        self.assertEqual((style, width >= 2), ('solid', True), at)
                        self.assertGreaterEqual(seen, 3, at)
                    expect(page.locator('#themeName')).to_have_text(other.capitalize())
                    page.click('#theme')
                    expect(page.locator('html')).to_have_attribute('data-theme', other)
                    expect(page.locator('#themeName')).to_have_text(scheme.capitalize())
                    self.assertEqual(dark(), [other == 'dark'] * 5)
                    for sel in ('#layer-objects', '#browseFurniture', '#heading', '#x', '#hint'):
                        readable(sel)
                    kept = page.evaluate("(() => { try { return localStorage.getItem('drafttour-theme'); } catch (e) { return 'no store'; } })()")
                    if kept != 'no store':
                        self.assertEqual(kept, other)
                        page.reload()                                           # the choice of last time, before anything is drawn
                        expect(page.locator('html')).to_have_attribute('data-theme', other)
                        self.assertEqual(dark(), [other == 'dark'] * 5)
                    # choosing what the computer has anyway goes back to following it
                    page.click('#theme')
                    self.assertIsNone(page.evaluate("document.documentElement.getAttribute('data-theme')"))
                    self.assertEqual(dark(), [scheme == 'dark'] * 5)
                    if kept != 'no store': self.assertIsNone(page.evaluate("localStorage.getItem('drafttour-theme')"))
                    self.assertEqual(errors, [])
                    context.close()
            # the other screens of Studio: the logo in the bar, the choice of light or dark, and words that can be read
            pages = dict(home=(root / 'drafttour/editor/home.html').read_text(encoding='utf-8'), library=(root / 'drafttour/editor/library.html').read_text(encoding='utf-8'), login=team.Team.page('/', 'Wrong', 'Sam').decode())
            for name, text in pages.items():
                (Path(folder) / f'{name}.html').write_text(brand.studio(text), encoding='utf-8')
                for scheme in ('light', 'dark'):
                    with self.subTest(page=name, scheme=scheme):
                        page = browser.new_page(viewport=dict(width=1000, height=700), color_scheme=scheme)
                        page.goto((Path(folder) / f'{name}.html').as_uri())
                        expect(page.get_by_role('img', name='DraftTour')).to_be_visible()
                        self.assertEqual(page.evaluate(light, 'body') < 90, scheme == 'dark')
                        for sel in dict(home=('h1', '#chosen', '#create', '#choose', 'header nav a'), library=('h1', '#choose', '#chooseFolder', 'header nav a'), login=('label', 'button', 'p', 'input[name=name]'))[name]:
                            self.assertGreaterEqual(page.evaluate(ratio, sel), 4.5, sel)
                        if name != 'login': self.assertLess(page.evaluate(light, 'header'), 60)
                        page.close()
            browser.close()

    def test_draw_on_the_plan(self):
        """Walls, partitions, doors and windows are drawn straight on the plan with a tool that stays in the hand."""
        root = Path(__file__).resolve().parents[1]
        starter = root / 'projects' / '_starter' / 'plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            errors = []
            editor.write(model.load(starter), base / 'editor.html')
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            page.on('pageerror', errors.append)
            page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
            page.set_default_timeout(5000)
            at = lambda x, y: page.evaluate('([x,y])=>{const p=new DOMPoint(x,y).matrixTransform(drawing.getScreenCTM());return [p.x,p.y]}', [x, y])
            def over(x, y):
                page.mouse.move(*at(x, y))
            def tap(x, y, **how):
                over(x, y)
                if how.get('shift'): page.keyboard.down('Shift')
                page.mouse.click(*at(x, y))
                if how.get('shift'): page.keyboard.up('Shift')
            hint = lambda text: told(page, text)
            state = lambda: page.evaluate('[directTool&&directTool.kind,directTool?directTool.points:null,past.length]')
            walls = lambda n=None: page.evaluate('n=>plan.walls.slice(n).map(w=>Array.isArray(w)?w:(({id,...o})=>o)(w))', -n if n else 6)
            def built():
                return model.parse(yaml.safe_load(page.evaluate('planYaml()')), starter)
            before = page.evaluate('planYaml()')
            # ---- the wall tool, by its key: corners are tapped, straight up or across from the one before
            page.focus('#stage')
            page.keyboard.press('w')
            hint('Tap where the wall starts')
            self.assertEqual([state(), page.get_attribute('#direct-wall', 'aria-pressed'), page.is_visible('#directOptions'), page.input_value('#directSize'), page.text_content('#directSizeText')],
                             [['wall', [], 0], 'true', True, '150', 'Thickness (mm)'])
            tap(1012, 4390)                                 # on the grid
            hint('Tap the next corner · Enter, or a second tap on the last corner, ends the wall')
            over(2500, 4440)
            hint('1500 mm · Tap the next corner · Enter, or a second tap on the last corner, ends the wall')
            self.assertEqual(page.locator('#directInk polyline').count(), 2)
            tap(2500, 4440)                                 # nearly across: it is drawn across
            tap(2540, 5400)
            self.assertEqual(state(), ['wall', [[1000, 4400], [2500, 4400], [2500, 5400]], 0])
            page.keyboard.press('Backspace')                # the last corner is taken back
            self.assertEqual(state()[1], [[1000, 4400], [2500, 4400]])
            tap(2540, 5400)
            page.keyboard.press('Enter')
            hint('2 walls added · Tap to start more, or Escape to finish')
            # boxes as the other walls of a plan, each running on by half its thickness where the line turns: the corner is whole
            self.assertEqual([walls(2), state(), page.evaluate('selected')], [[[1000, 4325, 2575, 4475], [2425, 4325, 2575, 5400]], ['wall', [], 1], 'walls-7'])
            self.assertTrue(built().wall_shape.contains(Point(2560, 4340)))
            page.click('#undo')                             # one step for the whole line, and the tool stays in the hand
            self.assertEqual([len(walls(0)) if False else page.evaluate('plan.walls.length'), state()[0]], [6, 'wall'])
            page.click('#redo')
            # a wall that starts on the end of another runs on to fill that corner too; a second tap on the last corner ends it
            over(1000, 4400)
            hint('Joins a wall · Tap where the wall starts')
            tap(1000, 4400)
            tap(1000, 5400)
            tap(1000, 5400)
            hint('Wall added · Tap to start another, or Escape to finish')
            self.assertEqual(walls(1), [[925, 4325, 1075, 5400]])
            # a right-click ends the wall as Enter does, and no menu opens while drawing
            tap(3000, 3000)
            tap(3600, 3000)
            page.mouse.click(*at(3800, 3300), button='right')
            hint('Wall added · Tap to start another, or Escape to finish')
            self.assertEqual([walls(1), page.evaluate('$("planMenu").hidden')], [[[3000, 2925, 3600, 3075]], True])
            page.click('#undo')
            # a start near a wall takes the middle of that wall, so the two are joined
            over(120, 2000)
            hint('Joins a wall · Tap where the wall starts')
            tap(120, 2000)
            self.assertEqual(state()[1], [[75, 2000]])
            page.keyboard.press('Escape')                   # one corner alone is dropped; the tool stays
            self.assertEqual(state(), ['wall', [], 2])
            # four corners and back to the first: the walls close and end by themselves
            for x, y in ((3000, 3000), (4000, 3000), (4000, 3800), (3000, 3800)):
                tap(x, y)
            over(3020, 3030)
            hint('Closes the walls · 800 mm · Tap the next corner · Enter, or a second tap on the last corner, ends the wall')
            tap(3020, 3030)
            hint('4 walls added · Tap to start more, or Escape to finish')
            self.assertEqual(walls(4), [[2925, 2925, 4075, 3075], [3925, 2925, 4075, 3875], [2925, 3725, 4075, 3875], [2925, 2925, 3075, 3875]])
            page.click('#undo')
            # the thickness is set beside the tools; a wrong one is refused
            page.fill('#directSize', '100')
            page.press('#directSize', 'Enter')
            page.fill('#directSize', '5')
            page.press('#directSize', 'Enter')
            hint('Use a size from 20 to 2000 mm')
            self.assertEqual(page.input_value('#directSize'), '100')
            tap(3000, 3000)
            tap(4000, 3000)
            page.keyboard.press('Enter')
            self.assertEqual(walls(1), [[3000, 2950, 4000, 3050]])
            page.click('#undo')
            # at an angle, with Straight up or across switched off: walls that follow each other are one wall with a bend
            page.uncheck('#directStraight')
            for x, y in ((3000, 3000), (3600, 3400), (4200, 3000)):
                tap(x, y)
            page.keyboard.press('Enter')
            self.assertEqual(walls(1), [dict(path=[[3000, 3000], [3600, 3400], [4200, 3000]], thickness=100)])
            page.click('#undo')
            tap(3000, 3000)
            tap(4000, 3040, shift=True)                     # Shift holds it straight for one corner
            self.assertEqual(state()[1], [[3000, 3000], [4000, 3000]])
            page.keyboard.press('Backspace')
            page.keyboard.press('Backspace')
            page.check('#directStraight')
            # what cannot be a wall is said, and nothing is added
            tap(3000, 3000)
            tap(3050, 3000)
            hint('Keep wall ends at least 100 mm apart.')
            tap(3000, -500)                                 # past the outside wall
            hint('Keep wall centrelines inside the footprint.')
            self.assertEqual(state(), ['wall', [[3000, 3000]], 2])
            page.keyboard.press('Escape')
            # ---- a door goes into the wall that is pointed at, and opens to the side the pointer is on
            page.keyboard.press('d')
            self.assertEqual([state()[0], page.input_value('#directSize'), page.text_content('#directSizeText')], ['door', '900', 'Width (mm)'])
            over(1750, 4430)
            hint('Tap to put the door here · It opens to the side the pointer is on')
            self.assertEqual(page.locator('#directInk rect[fill="#ffb04799"]').count(), 1)   # where the door will be
            tap(1750, 4430)
            hint('Door added · Tap for another, or Escape to finish')
            self.assertEqual([page.evaluate('(({id,...o})=>o)(plan.doors.at(-1))'), page.evaluate('selected'), state()[0]], [dict(at=[1300, 4325, 2200, 4475], swing='down', hinge='left'), 'doors-3', 'door'])
            page.click('#undo')
            tap(1750, 4370)                                 # from the other side of the wall
            self.assertEqual(page.evaluate('plan.doors.at(-1).swing'), 'up')
            tap(2460, 4950)                                 # in a wall that runs down the plan
            self.assertEqual(page.evaluate('(({id,...o})=>o)(plan.doors.at(-1))'), dict(at=[2425, 4500, 2575, 5400], swing='left', hinge='bottom'))
            count = page.evaluate('plan.doors.length')
            tap(3400, 2000)                                 # open floor
            hint('No wall here that the door fits in · Point at a wall or partition')
            self.assertEqual(page.evaluate('plan.doors.length'), count)
            # ---- a window, with its width from the field; it takes the thickness of its wall
            page.keyboard.press('n')
            page.fill('#directSize', '1500')
            page.press('#directSize', 'Enter')
            tap(4000, 100)
            hint('Window added · Tap for another, or Escape to finish')
            self.assertEqual(page.evaluate('(({id,...o})=>o)(plan.windows.at(-1))'), dict(at=[3250, 0, 4750, 150]))
            # ---- a partition, glass or solid, between two taps
            page.keyboard.press('p')
            self.assertEqual([page.is_visible('#directScreen'), page.is_visible('#directSize'), page.is_visible('#directStraightLabel')], [True, False, False])
            tap(3000, 4600)
            hint('Tap where the partition ends')
            tap(4200, 4600)
            hint('Partition added · Tap to start another, or Escape to finish')
            page.select_option('#directScreen', '100')
            tap(3000, 5000)
            tap(4200, 5000)
            self.assertEqual(bare(page.evaluate('plan.partitions.slice(-2)')), [dict(line=[3000, 4600, 4200, 4600]), dict(line=[3000, 5000, 4200, 5000], thickness=100)])
            # ---- the tool is put down by Escape, by its own button, by Done drawing and by leaving the layer
            page.keyboard.press('Escape')
            hint('Drag an object to move · Shift-click to select several · Drag empty space to pan')
            self.assertEqual([state()[0], page.is_visible('#directOptions'), page.get_attribute('#direct-partition', 'aria-pressed')], [None, False, 'false'])
            page.click('#direct-wall')
            page.click('#direct-wall')
            self.assertIsNone(state()[0])
            page.click('#direct-door')
            page.click('#directDone')
            self.assertIsNone(state()[0])
            page.click('#direct-window')
            page.click('#layer-rooms')
            self.assertEqual([state()[0], page.is_visible('#directOptions')], [None, False])
            # from another layer the tool goes to Objects, and walls that were hidden or locked show again for drawing
            page.click('#layer-objects')
            page.click('#hide-structure')
            page.click('#layer-rooms')
            page.click('#direct-wall')
            self.assertEqual(page.evaluate('[layer,directTool.kind,isHidden("walls"),isLocked("walls")]'), ['objects', 'wall', False, False])
            page.keyboard.press('Escape')
            # what was drawn is a plan that builds, and a plain click selects again
            plan = built()
            self.assertEqual([len(plan.walls) + len(plan.slants) >= 9, len(plan.doors) >= 5], [True, True])
            tap(1500, 4400)
            self.assertTrue(page.evaluate('selected').startswith('walls-') or page.evaluate('selected').startswith('doors-'))
            self.assertEqual(errors, [])
            browser.close()

    def test_comments_follow(self):
        """A comment that says which object it is about stays with it: moved, turned, undone and deleted."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            browser = launch(runtime)
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            errors = []
            page.on('pageerror', errors.append)
            def opened(raw, path):
                (Path(folder) / 'plan.yaml').write_text(yaml.safe_dump(raw, sort_keys=False), encoding='utf-8')
                editor.write(model.load(Path(folder) / 'plan.yaml'), Path(folder) / 'e.html')
                page.goto((Path(folder) / 'e.html').as_uri())
            # the review page and the editor find the same middle for everything
            for path in ('tests/projects/reef-house/plan.yaml', 'projects/_starter/plan.yaml', 'examples/curved-wall.yaml'):
                raw = named(yaml.safe_load((root / path).read_text(encoding='utf-8')))
                opened(raw, root / path)
                things = [t for f in web.things(model.parse(raw, root / path))['things'] for t in f]
                got = page.evaluate('names=>names.map(n=>{const o=withId(n);return [o.key,o.i,middleOf(o.key,o.obj)]})', [t['id'] for t in things])
                for t, (key, i, at) in zip(things, got):
                    self.assertEqual([key, i], [t['kind'], t['i']])
                    self.assertLessEqual(max(abs(a - b) for a, b in zip(at, t['at'])), .1, t)
            path = root / 'projects/_starter/plan.yaml'
            raw = named(yaml.safe_load(path.read_text(encoding='utf-8')))
            opened(raw, path)
            kinds = {t['id']: t for t in web.things(model.parse(raw, path))['things'][0]}
            sofa = next(i for i, o in enumerate(raw['items']) if o['type'] == 'sofa')
            def about(name, text, off=(0, 0), **more):
                x, d = kinds[name]['at']
                return dict(floor=0, x=x + off[0], d=d + off[1], y=0, room='', wall=False, text=text, id=name, **{'from': [x, d]}, **more)
            wall = next(i for i, w in enumerate(raw['walls']) if w['at'][3] - w['at'][1] > 3000 and 1000 < w['at'][0] < 7000)
            (Path(folder) / 'r.json').write_text(json.dumps(dict(plan=raw['name'], comments=[
                about(f'item-0-{sofa}', 'Softer', (100, 200), thing='sofa'), about('door-0-0', 'Wider', thing='door'), about(f'wall-0-{wall}', 'Paint it', (0, 700), thing='wall'), about('room-0-0', 'Too dark'),
                dict(about('item-0-0', 'Bad id'), id='<b>'), dict(about('item-0-0', 'Never there'), id='item-zz', thing='<b>rug</b>')])), encoding='utf-8')
            page.set_input_files('#commentsFile', str(Path(folder) / 'r.json'))
            expect(last_said(page)).to_have_text('6 comments pinned on the plan · Tap a pin to read it')
            spots = lambda: page.evaluate('review.comments.map(c=>{const s=commentSpot(c);return [s.x,s.d,s.gone]})')
            pin = lambda i: page.evaluate('i=>{const c=document.querySelector(`#drawing [data-comment="${i}"] circle`);return [+c.getAttribute("cx"),+c.getAttribute("cy"),c.hasAttribute("stroke-dasharray")]}', i)
            rows = lambda: page.locator('#commentsList small').all_text_contents()
            was = spots()
            self.assertEqual([s[2] for s in was], [False] * 5 + [True])
            self.assertEqual(rows(), ['Plan, sofa', 'Plan, door', 'Plan, wall', 'Plan', 'Plan', 'Plan, <b>rug</b> · no longer in the plan'])
            self.assertNotIn('id', page.evaluate('review.comments[4]'))
            # moved: the pin of the sofa goes along, and the others stay
            before = page.evaluate('yaml()')
            page.evaluate('i=>edit(()=>{const o=plan.items[i];o.at=o.at.map((v,k)=>v+(k%2?300:400));})', sofa)
            self.assertEqual(spots(), [[was[0][0] + 400, was[0][1] + 300, False], *was[1:]])
            self.assertEqual(pin(0), [was[0][0] + 400, was[0][1] + 300, False])
            page.click('#undo')
            self.assertEqual([pin(0), page.evaluate('yaml()')], [was[0], before])
            # a wall that is moved aside takes its pin; one that only gets longer does not
            page.evaluate('i=>edit(()=>{plan.walls[i][3]-=100;})', wall)
            self.assertEqual(spots(), was)
            page.evaluate('i=>edit(()=>{plan.walls[i][0]+=400;plan.walls[i][2]+=400;})', wall)
            self.assertEqual([spots()[2][0], spots()[2][2]], [was[2][0] + 400, False])
            page.click('#undo'); page.click('#undo')
            # deleted: the pin stays where it was, and says so, until that is undone
            page.evaluate('i=>edit(()=>{plan.items.splice(i,1);})', sofa)
            self.assertEqual([pin(0), rows()[0]], [[*was[0][:2], True], 'Plan, sofa · no longer in the plan'])
            page.click('#undo')
            self.assertEqual([pin(0), rows()[0]], [was[0], 'Plan, sofa'])
            # from the list, the object is selected to work on
            page.locator('#commentsList button').first.click()
            self.assertEqual(page.evaluate('[selected,cx,cy]'), [f'items-{sofa}', *was[0][:2]])
            expect(page.locator('#hint')).to_have_text('Comment 1 · Plan, sofa · Softer')
            self.assertEqual(errors, [])
            browser.close()

    def test_client_comments(self):
        """The review file a client sends back is loaded in the editor: its comments are pinned on the plan and ticked off there."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            context = browser.new_context(viewport={'width': 1440, 'height': 900})
            errors = []
            def opened(name):                               # from an address, so that the browser keeps what the page stores
                editor.write(model.load(plans.of(name)), base / f'{name}.html')
                page = context.new_page()
                page.on('pageerror', errors.append)
                page.route(f'http://{name}.test/', lambda r: r.fulfill(body=(base / f'{name}.html').read_text(encoding='utf-8'), content_type='text/html'))
                page.goto(f'http://{name}.test/')
                page.set_default_timeout(5000)
                return page
            def sent(page, review, name='review.json'):
                (base / name).write_text(review if isinstance(review, str) else json.dumps(review), encoding='utf-8')
                page.set_input_files('#commentsFile', str(base / name))
            at = lambda page, x, y: page.evaluate('([x,y])=>{const p=new DOMPoint(x,y).matrixTransform(drawing.getScreenCTM());return [p.x,p.y]}', [x, y])
            hint = lambda page, text: told(page, text)
            pins = lambda page: page.locator('#drawing [data-comment]').count()
            rows = lambda page: page.locator('#commentsList li').all_text_contents()
            page = opened('_starter')
            name = page.evaluate('all.name')
            before = page.evaluate('yaml()')
            note = lambda text, x, d, **more: dict(dict(floor=0, x=x, d=d, y=0, room='', wall=False, text=text), **more)
            review = dict(plan=name, sign=dict(name=' Aisha ', decision='changes', at='2026-12-20', version='0123456789ab'), comments=[
                note('Can the sofa face the window?', 2400.4, 3000, room='Living room'),
                note('Tiles <b>up to the ceiling</b> on this wall', 4950, 1200, y=1400, room='Bathroom', wall=True),
                note('A wardrobe here', 6400, 4500, room='Bedroom'),
                note('', 1000, 1000), note('On a floor that is not there', 1000, 1000, floor=3), note('Far outside', 90000, 1000), 'not a comment'])
            self.assertEqual([page.evaluate('$("commentsPanel").open'), page.text_content('#commentsBadge'), pins(page), page.is_hidden('#clearComments')], [False, '', 0, True])
            page.click('#commentsPanel summary')
            expect(page.locator('#commentsState')).to_have_text('Load the review file your client sent back to see the comments on the plan.')
            # what the file holds that cannot be a comment is left out and counted
            sent(page, review)
            hint(page, '3 comments pinned on the plan · Tap a pin to read it · 4 could not be read')
            expect(page.locator('#commentsState')).to_have_text('Changes requested by Aisha on 2026-12-20 · 3 comments · 4 could not be read')
            self.assertEqual([page.text_content('#commentsBadge'), pins(page), page.text_content('#loadComments'), page.is_visible('#clearComments')], ['3 to do', 3, 'Load another', True])
            # the name of the Project menu says that they wait, for when the panel is away
            self.assertEqual([page.get_attribute('#menuProject', a) for a in ('data-note', 'title', 'aria-label')], ['yes', '3 to do', 'Project · 3 to do'])
            self.assertEqual(rows(page), ['1. Can the sofa face the window?Living room', '2. Tiles <b>up to the ceiling</b> on this wallBathroom, wall', '3. A wardrobe hereBedroom'])
            self.assertEqual(page.locator('#commentsList b').count(), 0)       # words of a client are text, never a part of the page
            self.assertEqual(page.evaluate('review.comments[0]'), dict(floor=0, x=2400, d=3000, y=0, room='Living room', wall=False, text='Can the sofa face the window?', done=False))
            # a tap on a pin reads it out, and selects nothing on the plan
            page.mouse.click(*at(page, 4950, 1200))
            hint(page, 'Comment 2 · Bathroom, wall · Tiles <b>up to the ceiling</b> on this wall')
            self.assertEqual([page.evaluate('selected'), page.locator('#commentsList li[aria-current]').text_content()[:8], page.evaluate('past.length')], ['', '2. Tiles', 0])
            # from the list the plan is centred on the comment
            page.locator('#commentsList button').nth(2).click()
            hint(page, 'Comment 3 · Bedroom · A wardrobe here')
            self.assertEqual(page.evaluate('[cx,cy,reviewShown]'), [6400, 4500, 2])
            page.click('#fit')
            # a comment that is dealt with is ticked off: its pin turns grey and it is no longer counted
            page.locator('#commentsList input').nth(2).check()
            self.assertEqual([page.text_content('#commentsBadge'), page.locator('#commentsList li.done').count(), page.locator('#drawing [data-comment="2"] circle').get_attribute('fill')], ['2 to do', 1, '#6b7f8a'])
            # pins show on every layer, and working on the plan goes on under them
            page.click('#layer-rooms')
            self.assertEqual(pins(page), 3)
            page.click('#layer-objects')
            page.evaluate('selected="items-0";refresh()')
            page.keyboard.press('ArrowRight')
            self.assertEqual([page.evaluate('past.length'), pins(page)], [1, 3])
            page.click('#undo')
            self.assertEqual(page.evaluate('yaml()'), before)                  # nothing of the review is in the plan
            # the page opened again has the comments, with what was ticked off
            page.close()
            page = opened('_starter')
            self.assertEqual([pins(page), page.text_content('#commentsBadge'), page.evaluate('review.comments.map(c=>c.done)')], [3, '2 to do', [False, False, True]])
            # the same review loaded again keeps the ticks; files that are no review, or for another plan, change nothing
            sent(page, review)
            hint(page, '3 comments pinned on the plan · Tap a pin to read it · 4 could not be read')
            self.assertEqual(page.evaluate('review.comments.map(c=>c.done)'), [False, False, True])
            for text, said in ((dict(review, plan='Another house'), 'This review is for another plan: Another house.'), ('{not json', 'This file is not a review.'),
                               (dict(plan=name), 'This file is not a review.'), (json.dumps(dict(review, pad='x' * 2_100_000)), 'This file is too large to be a review.')):
                sent(page, text, 'other.json')
                hint(page, said)
                expect(page.locator('#commentsState')).to_have_text(said)
                self.assertEqual([pins(page), page.evaluate('review.comments.length')], [3, 3])
            # an approval says so; a review without comments has none to do
            sent(page, dict(plan=name, comments=[], sign=dict(name='Aisha', decision='approved', at='2026-12-21', version='x')))
            expect(page.locator('#commentsState')).to_have_text('Approved by Aisha on 2026-12-21 · 0 comments')
            self.assertEqual([page.text_content('#commentsBadge'), pins(page)], ['None', 0])
            self.assertEqual([page.get_attribute('#menuProject', a) for a in ('data-note', 'title', 'aria-label')], ['', '', 'Project'])
            # Clear takes them off, here and for the next time
            sent(page, review)
            page.click('#clearComments'); page.click('#askNo')
            self.assertEqual(pins(page), 3)
            page.click('#clearComments'); page.click('#askYes')
            hint(page, 'Comments cleared')
            self.assertEqual([pins(page), page.text_content('#commentsBadge'), page.evaluate('review'), page.evaluate('localStorage.getItem(reviewStore())')], [0, '', None, None])
            page.close()
            # several floors: a pin shows on its own floor, and its comment in the list brings that floor on screen
            page = opened('reef-house')
            name = page.evaluate('all.name')
            page.click('#commentsPanel summary')
            sent(page, dict(plan=name, comments=[note('Wider stairs', 3000, 3000, room='Hall'), note('A balcony door', 4000, 2500, floor=1, room='Bedroom', wall=True)]))
            hint(page, '2 comments pinned on the plan · Tap a pin to read it')
            upper = page.evaluate('models[1].title||"floor 2"')
            self.assertEqual([page.evaluate('floor'), pins(page), page.locator('#drawing [data-comment="0"]').count(), rows(page)[1]], [0, 1, 1, f'2. A balcony doorBedroom, wall, {upper}'])
            page.locator('#commentsList button').nth(1).click()
            self.assertEqual([page.evaluate('floor'), pins(page), page.locator('#drawing [data-comment="1"]').count(), page.evaluate('[cx,cy]')], [1, 1, 1, [4000, 2500]])
            self.assertEqual(errors, [])
            browser.close()

    def test_round_corners_of_a_finish(self):
        """Corners, their radius and the edge are set in the panel, undone in one step each, and are the ones that the build draws."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'; editor.write(model.load(root / 'examples/rounded-panels.yaml'), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850)); errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(html.as_uri())
            before, own = page.evaluate('yaml()'), lambda: page.evaluate('plan.wall_finishes[1]')
            self.assertEqual(page.evaluate('JSON.stringify(wallFinishData().map(f=>f.board))'), page.evaluate('JSON.stringify(M.wallFinishes.map(f=>f.board))'))
            page.click('#layer-wallfinish'); page.select_option('#objects', 'wf-1')
            self.assertTrue(page.is_checked('[data-corner=top_right]')); self.assertEqual(page.input_value('#wfRadius'), '200')
            page.check('[data-corner=bottom_right]'); self.assertEqual(own()['corners'], ['top_right', 'bottom_right'])
            page.fill('#wfRadius', '350'); page.press('#wfRadius', 'Tab'); self.assertEqual(own()['radius'], 350)
            page.fill('#wfRadius', '5'); page.press('#wfRadius', 'Tab'); expect(last_said(page)).to_contain_text('radius from 20'); self.assertEqual(own()['radius'], 350)
            page.select_option('#wfEdge', 'black'); self.assertEqual(own()['edge'], 'black')
            page.select_option('#wfKind', 'panels')              # its frames are square
            self.assertFalse(page.query_selector('#wfCorners')); self.assertNotIn('corners', own()); self.assertNotIn('radius', own())
            for _ in range(4): page.click('#undo')
            self.assertEqual(page.evaluate('yaml()'), before)
            page.uncheck('[data-corner=top_right]'); self.assertNotIn('corners', own()); self.assertFalse(page.query_selector('#wfRadius'))
            page.evaluate('mode(true)'); page.wait_for_function('scene')
            self.assertEqual(errors, [])
            browser.close()

    def test_right_click_actions(self):
        """What a right-click offers on a room, a wall, a door, a window and a lamp, and that each command does it there."""
        root = Path(__file__).resolve().parents[1]; start = root / 'projects/_starter/plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder); html = base / 'editor.html'; raw = model.read_yaml(start.read_text(encoding='utf-8'))
            raw['fittings'] = [dict(type='downlight', at=[2000, 2000]), dict(type='pendant', at=[3000, 3000])]
            plan = base / 'plan.yaml'; plan.write_text(yaml.safe_dump(raw), encoding='utf-8'); editor.write(model.load(plan), html)
            browser = launch(runtime, drawn=True); page = browser.new_page(viewport=dict(width=1440, height=900)); errors = []
            page.on('pageerror', lambda error: errors.append(str(error))); page.set_default_timeout(20000); page.goto(html.as_uri())
            menu = lambda: page.evaluate('$("planMenu").hidden?null:[...$("planMenu").querySelectorAll("button")].map(b=>b.dataset.do+(b.disabled?" off":""))')
            def right(x, y):
                page.mouse.click(*page.evaluate('([x,y])=>{const m=drawing.getScreenCTM();return [m.a*x+m.e,m.d*y+m.f];}', [x, y]), button='right'); return menu()
            do = lambda what: page.click(f'#planMenu [data-do="{what}"]')
            value = page.evaluate; before = value('planYaml()'); saved = lambda: model.parse(yaml.safe_load(value('planYaml()')), plan)
            room = value('String(plan.rooms.find(r=>inRoom(r,[2400,4300])).name)')
            # a room, from the layer of objects
            self.assertEqual(right(2400, 4300)[:5], ['roomName', 'roomFloor', 'roomSkirting', 'roomCeiling', 'walkHere']); self.assertEqual(page.text_content('#planMenu strong'), room)
            do('roomName'); expect(page.locator('#r-name')).to_be_focused(); self.assertEqual([value('layer'), page.input_value('#r-name')], ['rooms', room])
            # and from the layer of rooms, where Delete is there too
            self.assertEqual(right(2400, 4300)[-1], 'r-delete'); do('roomCeiling'); expect(page.locator('#c-kind')).to_be_focused()
            self.assertEqual(right(2400, -400), ['addRoom', 'findRooms', 'fit']); page.keyboard.press('Escape')
            page.click('#layer-objects'); right(2400, 4300); do('roomFloor'); self.assertEqual(value('[materialsOpen,surface,floorRoom]'), [True, 'floor', room])
            page.click('#plan'); right(2400, 4300); do('roomSkirting'); expect(page.locator('#skirtingStyle')).to_be_focused(); self.assertEqual(page.input_value('#skirtingRoom'), room)
            page.select_option('#skirtingStyle', 'plain'); self.assertEqual([r.name for r in saved().rooms if r.skirting], [room]); page.click('#undo')
            value('showMaterials(false)'); page.click('#plan'); right(2400, 4300); do('walkHere'); self.assertEqual(value('walking'), True)
            self.assertTrue(value('Math.hypot(view.x-2400,view.y-4300)<60')); page.click('#plan')
            # a wall: a door and a window go in where the pointer was
            wall = value('plan.walls.findIndex(w=>w[1]===0&&w[2]-w[0]>4000)'); x, y = value('i=>middle(plan.walls[i])', wall)
            spot = value("([x,y])=>{for(let u=700;u<9000;u+=100)if(directFit('window',[u,y],1200)&&directFit('door',[u,y],900)&&Math.abs(middle(directFit('window',[u,y],1200).obj.at)[0]-u)<60)return u;}", [x, y])
            self.assertEqual(right(spot, y)[:4], ['doorHere', 'windowHere', 'wallFinish', 'front']); count = value('plan.windows.length'); do('windowHere')
            self.assertEqual(value('[plan.windows.length,selected]'), [count + 1, f'windows-{count}']); self.assertAlmostEqual(value('middle(plan.windows.at(-1).at)[0]'), spot, delta=60); saved()
            # a window and a door
            self.assertEqual(right(spot, y)[:2], ['look', 'front']); do('front'); self.assertTrue(value('!!wallView&&wallThings(wallState().w).some(t=>t.o?.id===selected||t.id===selected)')); page.click('#plan')
            page.click('#undo'); self.assertEqual(value('planYaml()'), before)
            door = value('plan.doors.findIndex(d=>d.swing&&!d.passage&&!d.slide)'); swing = value('i=>plan.doors[i].swing', door); dx, dy = value('i=>middle(plan.doors[i].at)', door)
            self.assertEqual(right(dx, dy)[:5], ['side', 'end', 'doorType', 'look', 'front']); do('side'); self.assertNotEqual(value('i=>plan.doors[i].swing', door), swing)
            right(dx, dy); do('doorType'); expect(page.locator('#opens')).to_be_focused(); page.click('#undo')
            # the finish of a wall: a new one, and the same again the second time
            right(spot, y); do('wallFinish'); self.assertEqual(value('[layer,plan.wall_finishes.length,selected]'), ['wallfinish', 1, 'wf-0']); saved()
            page.click('#layer-objects'); right(spot, y); do('wallFinish'); self.assertEqual(value('[plan.wall_finishes.length,selected]'), [1, 'wf-0']); page.click('#undo')
            self.assertEqual(value('planYaml()'), before)
            # lamps
            page.click('#layer-services'); self.assertEqual(right(2000, 2000), ['lightPattern', 'serviceCopy', 'remove']); do('lightPattern'); expect(page.locator('#lightFile')).to_be_focused()
            self.assertEqual(right(3000, 3000), ['lightPattern', 'svcTurn', 'serviceCopy', 'remove']); do('svcTurn'); self.assertEqual(value('plan.fittings[1].along'), 'down')
            right(3000, 3000); do('serviceCopy'); self.assertEqual(value('[plan.fittings.length,plan.fittings[2].at,plan.fittings[2].along,selected]'), [3, [3300, 3300], 'down', 'fittings-2']); saved()
            self.assertEqual(value('new Set(plan.fittings.map(f=>f.id).filter(Boolean)).size'), value('plan.fittings.filter(f=>f.id).length'))
            right(2400, 4300); do('downlightHere'); self.assertEqual(value('plan.fittings.at(-1).type'), 'downlight'); right(2400, 4300); do('remove'); self.assertEqual(value('plan.fittings.length'), 3)
            page.click('#serviceButtons button'); self.assertTrue(value('!!serviceTool')); right(2400, 4300); self.assertEqual([value('serviceTool'), menu()], [None, None])      # it puts the tool down
            for _ in range(4): page.click('#undo')
            self.assertEqual([value('planYaml()'), errors], [before, []]); browser.close()

    def test_a_finger_held_still_opens_the_menu(self):
        """A finger held still for half a second opens the menu of a right-click, on the plan and in the 3D view: an iPhone or an iPad sends nothing of its own for such a press.
        A finger that moves drags as before, two fingers are a pinch, and a tool that draws is left alone."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'; editor.write(model.load(root / 'projects/_starter/plan.yaml'), html)
            browser = launch(runtime, drawn=True); page = browser.new_page(viewport=dict(width=820, height=1180), has_touch=True, is_mobile=True); errors = []
            page.on('pageerror', lambda error: errors.append(str(error))); page.set_default_timeout(20000); page.goto(html.as_uri())
            press, slide, lift = finger(page); value = page.evaluate; wait = page.wait_for_timeout
            at = lambda x, y: value('([x,y])=>{const p=new DOMPoint(x,y).matrixTransform(drawing.getScreenCTM());return [p.x,p.y]}', [x, y])
            middle = lambda ident: value('id=>{const o=records().find(o=>o.id===id);return [o.x+o.w/2,o.y+o.h/2]}', ident)
            menu = lambda: value('$("planMenu").hidden?null:[...$("planMenu").querySelectorAll("button")].map(b=>b.dataset.do)')
            shown = lambda: page.wait_for_function('!$("planMenu").hidden', timeout=3000)
            before = value('planYaml()'); sofa = at(*middle('items-1')); floor = at(2400, 4300)
            told(page, 'Drag an object to move · Hold a finger still for its menu · Drag empty space to pan')      # where a finger is the pointer, the line under the plan says so
            # A long press is half a second. On a busy computer this test's own fingers can be slower than that from one touch to the next, and then the page rightly
            # sees a finger held still. So a step that has to fall inside the half second is timed in the page, and done once more when it came too late
            value("()=>{window.stamps=[];for(const type of ['pointerdown','pointermove'])addEventListener(type,()=>stamps.push([type,performance.now()]),true)}")
            took = lambda then: value("then=>(then?stamps.slice(1).find(s=>s[0]===then)?.[1]??1e9:performance.now())-stamps[0][1]", then)
            def inside(step, then=None):
                for _ in range(10):
                    value('stamps.length=0'); found = step()
                    if took(then) < 400: return found
                    lift(); wait(300); value('closePlanMenu(false);picked=[];selected="";refresh()')
                self.fail('this computer is too busy to time a long press')
            # ---- on a piece: nothing at once, then its menu. The piece is selected and has not moved, and the finger that stays down moves nothing
            own = lambda spot: value("([x,y])=>{const e=new PointerEvent('contextmenu',{pointerType:'touch',clientX:x,clientY:y,bubbles:true,cancelable:true});document.elementFromPoint(x,y).dispatchEvent(e);return e.defaultPrevented}", spot)
            found = inside(lambda: (press(sofa), wait(100), [own(sofa), menu()])[-1])
            self.assertEqual(found, [True, None])                   # the long press that an Android phone sends of its own is left out: the menu comes once, from the press timed here
            shown()
            self.assertEqual([value('selected'), value('!!drag'), menu()[:4], menu()[-1]], ['items-1', False, ['duplicate', 'copy', 'cut', 'rotate'], 'remove'])
            slide([sofa[0] + 70, sofa[1] + 40]); lift(); wait(200)
            self.assertEqual([value('planYaml()'), value('!!drag'), menu()[0]], [before, False, 'duplicate'])      # lifting the finger presses no row and closes nothing
            count = value('plan.items.length')
            page.tap('#planMenu [data-do="duplicate"]')
            self.assertEqual([value('plan.items.length'), menu()], [count + 1, None])
            page.click('#undo')
            self.assertEqual(value('planYaml()'), before)
            # ---- on open floor: the menu of the room there, and a tap elsewhere closes it
            press(floor); shown(); lift(); wait(200)
            self.assertLessEqual({'paste', 'all', 'fit'}, set(menu()))
            page.touchscreen.tap(floor[0], floor[1] - 160)      # above the menu, which opens down and to the right of the finger
            self.assertEqual([menu(), value('layer')], [None, 'objects'])
            value('picked=[];selected="";refresh()')
            # ---- a finger that moves drags the piece, and no menu comes however long it stays down
            was = middle('items-1')
            def drags(spot):
                press(spot)
                for step in (20, 40, 60): slide([spot[0] + step, spot[1]])
            inside(lambda: drags(sofa), 'pointermove'); wait(700)
            self.assertIsNone(menu())
            lift()
            self.assertNotEqual(middle('items-1'), was)
            page.click('#undo')
            self.assertEqual(value('planYaml()'), before)
            # ---- two fingers are a pinch
            inside(lambda: (press(floor), wait(100), press(floor, [floor[0] + 120, floor[1] + 60])), 'pointerdown'); wait(700)
            self.assertIsNone(menu())
            lift()
            # ---- a lone finger that the browser calls the second one still has its menu: an iPhone has said so of every finger, after a touch that began while the page was loading
            value("""spot => { for (const name of ['setPointerCapture', 'releasePointerCapture']) { const real = Element.prototype[name]; Element.prototype[name] = function (id) { try { real.call(this, id); } catch (error) { if (id < 40) throw error; } }; }
                window.lone = type => (type === 'pointerdown' ? document.elementFromPoint(...spot) : drawing).dispatchEvent(new PointerEvent(type, { pointerId: 77, pointerType: 'touch', isPrimary: false, button: 0,
                    buttons: type === 'pointerup' ? 0 : 1, clientX: spot[0], clientY: spot[1], bubbles: true, cancelable: true, composed: true })); lone('pointerdown'); }""", sofa)
            shown(); value("lone('pointerup');lone('lostpointercapture')"); wait(200)
            self.assertEqual([value('selected'), value('!!drag'), menu()[0]], ['items-1', False, 'duplicate'])
            page.keyboard.press('Escape'); value('picked=[];selected="";refresh()')
            self.assertEqual([menu(), value('planYaml()')], [None, before])
            # ---- a wall being drawn keeps its first corner: a long press there is not the right-click that ends the wall
            value('$("direct-wall").click()'); press(floor); wait(800)
            self.assertEqual([own(floor), menu(), value('directTool.points.length')], [True, None, 1])
            lift(); page.keyboard.press('Escape'); page.keyboard.press('Escape')
            self.assertEqual([value('!!directTool'), value('planYaml()')], [False, before])
            # ---- the rooms have their menu too
            value('$("layer-rooms").click()'); press(floor); shown(); lift()
            self.assertEqual(menu()[-1], 'r-delete')
            expect(page.locator('#planMenu button').first).to_be_focused()       # the keyboard stays with the menu when the finger lifts
            page.keyboard.press('Escape'); value('$("layer-objects").click()')
            self.assertEqual([menu(), value('layer')], [None, 'objects'])
            # ---- in the 3D model: held still on a floor it is the menu of the view, and the finger turns nothing; a finger that moves turns the model
            wait(200); page.tap('#preview'); page.wait_for_function('scene&&renderer&&!canvas.hidden&&!walkTimer&&!viewWait', timeout=30000)   # no finger taps again at once
            spot = value("""() => { const room = plan.rooms.find(r => freeSpot(roomCentre(r), r)), [x, y] = freeSpot(roomCentre(room), room), r = canvas.getBoundingClientRect(), eye = cutawayCamera(r.width / r.height);
                eye.updateMatrixWorld(); const v = new THREE.Vector3(x / 1000, 0, y / 1000).project(eye); return [r.left + (1 + v.x) * r.width / 2, r.top + (1 - v.y) * r.height / 2]; }""")
            turn = value('angle'); press(spot); shown()
            self.assertLessEqual({'standHere', 'zoomHere', 'fitView', 'showPlan'}, set(menu()))
            slide([spot[0] + 90, spot[1]]); lift(); wait(150)
            self.assertEqual([value('angle'), value('orbit'), menu() is None], [turn, None, False])
            page.keyboard.press('Escape')
            inside(lambda: drags(spot), 'pointermove'); wait(700)
            self.assertEqual([menu(), value('angle') != turn], [None, True])
            press([spot[0] + 60, spot[1]], [spot[0] + 200, spot[1] + 120]); wait(700); lift()       # and a second finger, come to pinch while the first turns the model, opens nothing however still it is
            self.assertIsNone(menu())
            self.assertEqual(errors, [])
            browser.close()

    def test_under_a_finger_every_control_is_large_enough(self):
        """Where the pointer is a finger, everything that can be pressed is at least 44 px high and wide: on the plan's screen in each layer, with a menu open, in the furniture browser,
        in the 3D and wall views and in every dialog, on a phone and on a tablet. A tick box counts with its line of text. With a mouse the three heights of a control stay.
        One exception, on a phone with a single floor: Walk and Wall share one line with the other views, Undo and Redo, and are 44 high but only as wide as that line leaves them."""
        root = Path(__file__).resolve().parents[1]
        small = r"""() => { const root = document.querySelector('dialog[open]') || document.body;
            const shown = e => { if (!e.getClientRects().length) return false; const s = getComputedStyle(e), r = e.getBoundingClientRect(); return s.visibility === 'visible' && +s.opacity > 0 && r.width > 0 && r.height > 0; };
            const cut = e => { const r = e.getBoundingClientRect();       // what a box that hides its overflow cuts away is not there to be pressed
                for (let p = e.parentElement; p && p !== document.documentElement; p = p.parentElement) { const s = getComputedStyle(p), b = p.getBoundingClientRect();
                    if (/hidden|clip/.test(s.overflowY) && (r.bottom <= b.top + 1 || r.top >= b.bottom - 1)) return true;
                    if (/hidden|clip/.test(s.overflowX) && (r.right <= b.left + 1 || r.left >= b.right - 1)) return true; } return false; };
            const out = new Set(); let all = 0;
            for (const e of root.querySelectorAll('button,a[href],select,textarea,summary,input:not([type=hidden]),[role=button],[role=tab],[role=menuitem],[role=option],[role=switch]')) {
                if (!shown(e) || cut(e)) continue;
                const r = e.getBoundingClientRect(); let box = [r.left, r.top, r.right, r.bottom];
                if (e.matches('input[type=checkbox],input[type=radio]')) { const l = e.closest('label') || (e.id && document.querySelector(`label[for="${e.id}"]`));
                    if (l && shown(l)) { const q = l.getBoundingClientRect(); box = [Math.min(box[0], q.left), Math.min(box[1], q.top), Math.max(box[2], q.right), Math.max(box[3], q.bottom)]; } }
                const w = box[2] - box[0], h = box[3] - box[1]; all++;
                if (w < 43.5 || h < 43.5) out.add(`${e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + e.className} ${Math.round(w)}x${Math.round(h)}`); }
            return [all, [...out], document.documentElement.scrollWidth > innerWidth + 1]; }"""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'; editor.write(model.load(root / 'projects/_starter/plan.yaml'), html)
            browser = launch(runtime, drawn=True); errors = []
            for name, width, height in (('phone', 390, 844), ('tablet', 820, 1180), ('tablet on its side', 1180, 820)):
                page = browser.new_page(viewport=dict(width=width, height=height), has_touch=True, is_mobile=True); page.set_default_timeout(20000)
                page.on('pageerror', lambda error: errors.append(str(error))); page.goto(html.as_uri())
                value = page.evaluate; press = lambda ident: value('id=>document.getElementById(id).click()', ident); counted = 0
                def check(where):
                    nonlocal counted
                    page.wait_for_timeout(120); count, found, wide = value(small); counted += count
                    if name == 'phone':                                    # Walk and Wall, in the line they share: at least 36 wide on a phone of 390, and 44 high
                        narrow = [q for q in found if q.split()[0] in ('#walk', '#elevation')]; found = [q for q in found if q not in narrow]
                        for q in narrow: w, h = map(int, q.split()[1].split('x')); self.assertGreaterEqual(w, 36, (where, q)); self.assertGreaterEqual(h, 44, (where, q))
                    self.assertEqual(found, [], (name, where)); self.assertFalse(wide, (name, where))
                    squeezed = value("[...document.querySelectorAll('input[type=checkbox],input[type=radio]')].filter(e=>e.getClientRects().length&&e.getBoundingClientRect().width<12).map(e=>e.id||e.name)")
                    self.assertEqual(squeezed, [], (name, where))          # and the taller line of a tick box has not squeezed the box itself
                self.assertEqual(value("[matchMedia('(pointer:coarse)').matches, getComputedStyle(document.documentElement).getPropertyValue('--ctl-s').trim()]"), [True, '44px'])
                check('start')
                self.assertEqual(value("[hint.textContent.includes('Hold a finger still'),hint.scrollHeight<=hint.clientHeight+1&&hint.scrollWidth<=hint.clientWidth+1]"), [True, True], name)      # and what a finger does is said in full
                value("selected='items-1';refresh()"); check('a piece')
                for layer in ('rooms', 'dimensions', 'outline', 'services', 'wallfinish', 'railings', 'structure'): press('layer-' + layer); check(layer)
                press('layer-rooms'); spot = value("(()=>{const r=drawing.getBoundingClientRect();return [r.left+r.width*.45,r.top+r.height*.5]})()")
                value("([x,y])=>document.elementFromPoint(x,y).dispatchEvent(new MouseEvent('contextmenu',{clientX:x,clientY:y,bubbles:true,cancelable:true}))", spot)
                expect(page.locator('#planMenu')).to_be_visible(); check('the menu of a room'); page.keyboard.press('Escape'); press('layer-objects')
                press('browseFurniture'); expect(page.locator('#catalog')).to_be_visible(); page.wait_for_function("document.querySelectorAll('#catalog .catalogStar').length>3"); check('the furniture browser'); press('closeCatalog')
                if name == 'phone':
                    for view in ('preview', 'elevation'):
                        press(view); page.wait_for_function("document.getElementById('viewBusy').hidden", timeout=90000); check(view)
                    told(page, 'Drag things up, down or along the wall · Drag the wall to move the view'); press('preview'); page.wait_for_function("document.getElementById('viewBusy').hidden", timeout=90000)
                    told(page, 'Click a thing or a wall to select it · Drag to orbit · Two fingers to zoom and slide · Doors shown as openings')      # no right button under a finger
                    press('plan')
                for dialog in value("[...document.querySelectorAll('dialog')].map(d=>d.id)"):
                    value("id=>{for(const d of document.querySelectorAll('dialog[open]'))d.close();document.getElementById(id).showModal();}", dialog); check(dialog)
                    value("id=>{const d=document.getElementById(id);if(d.open)d.close();}", dialog)
                self.assertGreater(counted, 900, name)
                if name == 'phone':                                        # narrower phones: no name of a view is cut, Undo and Redo are whole and on the screen, and nothing is less than 30 wide
                    for narrow in (412, 375, 360, 355, 320):
                        page.set_viewport_size(dict(width=narrow, height=800)); page.wait_for_timeout(200)
                        sizes = value("[...document.querySelectorAll('nav .seg button, #undo, #redo')].map(b=>[b.id, Math.round(b.getBoundingClientRect().width), Math.round(b.getBoundingClientRect().height), b.scrollWidth>b.clientWidth+1])")
                        self.assertEqual([q[0] for q in sizes if q[3]], [], narrow)
                        self.assertEqual([q for q in sizes if q[2] < 44 or q[1] < (30 if q[0] in ('walk', 'elevation') and 355 < narrow < 412 else 44)], [], narrow)
                        self.assertLessEqual(value('redo.getBoundingClientRect().right'), narrow, narrow); self.assertLessEqual(value('document.documentElement.scrollWidth'), narrow, narrow)
                page.close()
            page = browser.new_page(viewport=dict(width=1440, height=900)); page.goto(html.as_uri())              # with a mouse nothing grows
            self.assertEqual(page.evaluate("[matchMedia('(pointer:coarse)').matches, ...['--ctl-s','--ctl','--ctl-l'].map(n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim()), Math.round(undo.getBoundingClientRect().height)]"),
                             [False, '32px', '36px', '44px', 36])
            self.assertEqual(errors, [])
            browser.close()

    def test_the_panel_has_three_heights_on_a_phone(self):
        """On a phone held upright the panel under the plan is folded away, half the screen, or tall with a strip of the plan above it. Its top edge is a handle: a tap makes the panel
        tall and half again, a drag takes it to any of the three, and the height stays for the next time. Units and Language are with the plan's settings, so the hint is whole.
        On a tablet the panel is at the side and has no handle, and the floors have a line of their own above the views."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'; editor.write(model.load(root / 'tests/projects/reef-house/plan.yaml'), html)
            browser = launch(runtime); context = browser.new_context(viewport=dict(width=390, height=844), has_touch=True, is_mobile=True)
            page = context.new_page(); errors = []; page.on('pageerror', lambda error: errors.append(str(error))); page.set_default_timeout(20000); page.goto(html.as_uri())
            value = page.evaluate; wait = page.wait_for_timeout
            state = lambda: value("""(() => { const h = e => Math.round(e.getBoundingClientRect().height), folded = dock.classList.contains('folded');
                return { plan: h(document.querySelector('main>article')), panel: folded ? 0 : h(dock), tall: dock.classList.contains('tall'), folded, pressed: dockHeight.getAttribute('aria-pressed'),
                         open: dockToggle.getAttribute('aria-expanded'), foot: document.querySelector('main>article>footer').getClientRects().length > 0 }; })()""")
            half = state()
            self.assertEqual((half['tall'], half['folded'], half['pressed'], half['open'], half['foot']), (False, False, 'false', 'true', True))
            handle = page.locator('#dockHeight'); expect(handle).to_be_visible()
            self.assertGreaterEqual(handle.bounding_box()['height'], 44); self.assertGreaterEqual(handle.bounding_box()['width'], 380)
            self.assertEqual(handle.get_attribute('aria-label'), 'Tall panel')
            # a tap: tall, with the plan still there above it, and half again
            handle.tap(position=dict(x=195, y=12)); tall = state()
            self.assertEqual((tall['tall'], tall['pressed'], tall['foot']), (True, 'true', False))
            self.assertGreater(tall['panel'], half['panel'] * 1.5); self.assertGreater(tall['plan'], 200)
            self.assertGreater(page.locator('#stage').bounding_box()['height'], 100)
            handle.tap(position=dict(x=195, y=12)); self.assertEqual(state(), half)
            handle.focus(); page.keyboard.press('Enter'); self.assertEqual(state(), tall)                           # and with a key
            page.keyboard.press('Enter'); self.assertEqual(state(), half)
            # a drag: the panel follows the finger and stays at the nearest of the three
            press, slide, lift = finger(page)
            def drag(to):
                box = handle.bounding_box(); y = box['y'] + 12
                press((195, y))
                for step in range(1, 9): slide((195, y + (to - y) * step / 8)); wait(25)
                following = value("document.querySelector('main').style.gridTemplateRows"); lift(); wait(450)      # the click a lifted finger may bring is not a tap
                self.assertIn('px', following); self.assertEqual(value("document.querySelector('main').style.gridTemplateRows"), '')
                return state()
            self.assertEqual(drag(210), tall)
            self.assertEqual(drag(540), half)
            folded = drag(800)
            self.assertEqual((folded['folded'], folded['open'], folded['tall'], folded['panel']), (True, 'false', False, 0)); self.assertGreater(folded['plan'], half['plan'] + 200)
            expect(handle).to_be_hidden()
            page.tap('#dockToggle'); self.assertEqual(state(), half)                                               # the Panel button brings it back
            # the height is kept
            self.assertEqual(drag(180), tall)
            where = "[rulerUnits.closest('footer, #footChoices').id, snap.closest('label').nextElementSibling.id].join()"
            if value("(()=>{try{return localStorage.getItem('drafttour-dock')}catch{return null}})()") == 'tall':
                page.reload(); page.wait_for_function("typeof dockHeight==='object'&&dock.classList.contains('tall')"); self.assertEqual(state(), tall)
                page.wait_for_function(where + "==='footChoices,footChoices'")                                     # also when the page opens with the panel tall, and no line under the plan
                handle.tap(position=dict(x=195, y=12)); self.assertEqual(state(), half); self.assertIsNone(value("localStorage.getItem('drafttour-dock')"))
            else: handle.tap(position=dict(x=195, y=12)); self.assertEqual(state(), half)
            # the line under the plan is for the hint and the zoom: the units are with the plan's settings
            page.wait_for_function(where + "==='footChoices,footChoices'")
            self.assertTrue(value("hint.scrollHeight <= hint.clientHeight + 1"))
            value("rulerUnits.scrollIntoView({block:'center'})"); page.select_option('#rulerUnits', 'ft'); self.assertEqual(value('rulerUnits.value'), 'ft'); page.select_option('#rulerUnits', 'mm')
            # with several floors the views have a line of their own at every width of a phone: each is 44 wide, its name whole, and Undo and Redo are on the screen
            for width in (390, 360, 320):
                page.set_viewport_size(dict(width=width, height=780)); wait(200)
                self.assertEqual(value("[...document.querySelectorAll('nav .seg button')].filter(b=>b.scrollWidth>b.clientWidth+1).map(b=>b.textContent)"), [], width)
                self.assertLessEqual(value("redo.getBoundingClientRect().right"), width, width)
                self.assertGreaterEqual(value("Math.min(...[...document.querySelectorAll('nav .seg button, #undo, #redo')].map(b=>b.getBoundingClientRect().width))"), 44, width)
                self.assertLessEqual(value('document.documentElement.scrollWidth'), width, width)
            context.close()
            # a tablet held upright: the panel is at the side, so no handle; the floors have their line, and Undo and Redo stay over the plan
            page = browser.new_page(viewport=dict(width=820, height=1180), has_touch=True, is_mobile=True); page.on('pageerror', lambda error: errors.append(str(error))); page.goto(html.as_uri())
            expect(page.locator('#dockHeight')).to_be_hidden()
            lines = page.evaluate("(()=>{const q=id=>document.getElementById(id).getBoundingClientRect(),a=document.querySelector('main>article').getBoundingClientRect();return [q('floor').width,Math.abs(q('floor').top-q('undo').top),q('redo').right<=a.right,q('plan').top>q('floor').bottom,rulerUnits.closest('footer, #footChoices').id]})()")
            self.assertGreater(lines[0], 200); self.assertLess(lines[1], 12); self.assertEqual(lines[2:], [True, True, 'footChoices'])
            page.set_viewport_size(dict(width=1366, height=1024)); page.wait_for_function("rulerUnits.closest('footer, #footChoices').id===''")     # on a wide screen the line under the plan is long, and they are back in it
            if ENGINE == 'webkit':                                         # Safari's engine gives a dropdown list the height that is asked for (it has its own mind about lists that keep their look)
                self.assertEqual(page.evaluate("[...document.querySelectorAll('select')].filter(s=>s.getClientRects().length&&s.getBoundingClientRect().height<43.5).map(s=>s.id)"), [])
            self.assertEqual(errors, [])
            browser.close()

    def test_the_furniture_list_has_room(self):
        """The furniture browser shows more models at a time. Beside the plan its list can be wide: three columns or more where it had two, which is kept for the next visit, and the plan
        keeps its room. The search stays at the top while the list goes by. On a phone the panel is short, so the models come first: the search, Done, and one button that opens the shelves,
        the two lists and the count. On the Decorate screen a window that is wider than high has the furniture in a column at the side, and an upright one has a row under the room."""
        root = Path(__file__).resolve().parents[1]
        look = """() => { const el = id => document.getElementById(id), box = e => e.getBoundingClientRect(), tiles = [...el('catalogList').children].filter(t => !t.hidden), first = box(tiles[0]);
            const pane = getComputedStyle(el('dock')).display === 'contents' ? el('panel') : el('dock'), p = box(pane), top = Math.max(0, p.top), bottom = Math.min(innerHeight, p.bottom);
            return { columns: tiles.filter(t => Math.abs(box(t).top - first.top) < 2).length, whole: tiles.filter(t => box(t).top >= top - 1 && box(t).bottom <= bottom + 1).length,
                     card: Math.round(first.width), panel: Math.round(p.width), plan: Math.round(box(el('stage')).width), floor: Math.round(box(el('floor')).width), fits: document.documentElement.scrollWidth <= innerWidth,
                     wide: document.documentElement.dataset.furniture || '', pressed: el('catalogWide').getAttribute('aria-pressed') }; }"""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'; editor.write(model.load(root / 'tests/projects/reef-house/plan.yaml'), html)
            browser = launch(runtime, drawn=True); errors = []
            def opened(width, height, touch=False):
                context = browser.new_context(viewport=dict(width=width, height=height), **(dict(has_touch=True, is_mobile=True) if touch else {}))
                page = context.new_page(); page.on('pageerror', lambda error: errors.append(str(error))); page.set_default_timeout(20000); page.goto(html.as_uri())
                return page
            # a wide window: two columns, then four, and the plan keeps 560 px
            page = opened(1440, 900); page.click('#browseFurniture'); expect(page.locator('#catalogList .catalogTile').first).to_be_visible()
            self.assertTrue(page.evaluate("(()=>{const h=document.getElementById('catalogHead');return document.getElementById('catalogSearch').parentElement===h&&getComputedStyle(h).position==='sticky'})()"))
            expect(page.locator('#catalogMore')).to_be_hidden()
            narrow = page.evaluate(look); self.assertEqual((narrow['columns'], narrow['wide'], narrow['pressed'], narrow['fits']), (2, '', 'false', True))
            page.click('#catalogWide'); wide = page.evaluate(look)
            self.assertEqual((wide['wide'], wide['pressed'], wide['fits']), ('wide', 'true', True)); self.assertGreaterEqual(wide['columns'], 4)
            self.assertGreaterEqual(wide['whole'], 2 * narrow['whole']); self.assertGreaterEqual(wide['plan'], 559); self.assertGreaterEqual(wide['card'], 100)
            self.assertGreaterEqual(wide['floor'], 110)                                            # the list of floors has a line with Undo and Redo, and can be read
            page.evaluate("document.getElementById('panel').scrollTop=900"); page.wait_for_timeout(100)                        # the search stays while the list goes by
            self.assertLess(page.evaluate("document.getElementById('catalogSearch').getBoundingClientRect().top-document.getElementById('panel').getBoundingClientRect().top"), 60)
            page.click('#closeCatalog'); self.assertGreater(page.evaluate("document.getElementById('stage').getBoundingClientRect().width"), wide['plan'] + 200)    # the width is the list's alone
            page.reload(); page.click('#browseFurniture'); expect(page.locator('#catalogList .catalogTile').first).to_be_visible()
            self.assertEqual(page.evaluate(look), wide)                                            # kept
            page.click('#catalogWide'); self.assertEqual(page.evaluate(look), narrow)
            self.assertIsNone(page.evaluate("localStorage.getItem('drafttour.furniture.wide')"))
            page.click('#catalogWide'); page.set_viewport_size(dict(width=1180, height=820)); page.wait_for_timeout(100); small = page.evaluate(look)
            self.assertEqual((small['columns'], small['fits']), (3, True)); self.assertGreaterEqual(small['plan'], 460)      # a smaller window: three, and the plan keeps its room
            page.context.close()
            # a tablet held upright, where the list is in the column at the right
            page = opened(820, 1180, touch=True); page.tap('#mobileFurniture') if page.locator('#mobileFurniture').is_visible() else page.tap('#browseFurniture')
            expect(page.locator('#catalogList .catalogTile').first).to_be_visible(); before = page.evaluate(look)
            page.tap('#catalogWide'); after = page.evaluate(look)
            self.assertEqual((before['columns'], after['columns'], after['fits']), (2, 3, True)); self.assertGreaterEqual(after['plan'], 380)
            self.assertGreaterEqual(page.locator('#catalogWide').bounding_box()['height'], 44)
            page.context.close()
            # a phone: the search, the button and Done in one line, then the models. The shelves and the lists are behind the button, which has a dot while one of them narrows the list
            page = opened(390, 844, touch=True); page.tap('#mobileFurniture'); expect(page.locator('#catalogList .catalogTile').first).to_be_visible()
            for hidden in ('#catalogTitle', '#catalogWide', '#catalogShelves', '#catalogMenus', '#catalogSummary', '#importModel'): expect(page.locator(hidden)).to_be_hidden()
            line = page.evaluate("['catalogSearch','catalogMore','closeCatalog'].map(i=>{const r=document.getElementById(i).getBoundingClientRect();return [Math.round(r.top),Math.round(r.height),Math.round(r.width)]})")
            self.assertEqual(len({top for top, _, _ in line}), 1, line); self.assertTrue(all(high >= 44 and wide >= 44 for _, high, wide in line), line)
            first = page.evaluate(look); self.assertEqual((first['columns'], first['fits']), (3, True))
            self.assertEqual(first['whole'], 3, first)                                              # a row of models is whole at once: there was none
            more = page.locator('#catalogMore'); self.assertEqual(more.get_attribute('aria-expanded'), 'false')
            more.tap(); self.assertEqual(more.get_attribute('aria-expanded'), 'true')
            for shown in ('#catalogShelves', '#catalogMenus', '#catalogSummary', '#importModel'): expect(page.locator(shown)).to_be_visible()
            page.select_option('#catalogFilters', 'Bedroom'); self.assertTrue(page.evaluate("document.getElementById('catalogMore').classList.contains('on')"))
            more.tap(); expect(page.locator('#catalogMenus')).to_be_hidden()
            self.assertEqual(page.evaluate("getComputedStyle(document.getElementById('catalogMore'),':after').content"), '""')    # the dot says that the list is narrowed
            self.assertEqual(page.evaluate("[...document.getElementById('catalogList').children].filter(t=>!t.hidden).every(t=>DATA.catalog[t.children[0].dataset.model].group==='Bedroom')"), True)
            more.tap(); page.tap('#catalogReset'); self.assertFalse(page.evaluate("document.getElementById('catalogMore').classList.contains('on')"))
            page.context.close()
            # the same phone on its side: still one line
            page = opened(844, 390, touch=True); page.tap('#mobileFurniture'); expect(page.locator('#catalogList .catalogTile').first).to_be_visible()
            line = page.evaluate("['catalogSearch','catalogMore','closeCatalog'].map(i=>Math.round(document.getElementById(i).getBoundingClientRect().top))")
            self.assertEqual(len(set(line)), 1, line); self.assertTrue(page.evaluate(look)['fits']); self.assertEqual(page.evaluate(look)['whole'], 2)
            page.context.close()
            # Decorate: the furniture beside the room in a window that is wider than high, under it in one that is upright
            placed = """() => { const el = id => document.getElementById(id), box = e => e.getBoundingClientRect(), tray = box(el('decorTray')), room = box(el('decorScene')), tiles = [...el('catalogList').children].filter(t => !t.hidden), first = box(tiles[0]);
                return { beside: tray.left >= room.right - 1 && Math.abs(tray.height - room.height) < 2, under: tray.top >= room.bottom - 1 && Math.abs(tray.width - room.width) < 2,
                         columns: tiles.filter(t => Math.abs(box(t).top - first.top) < 2 && box(t).left < innerWidth).length, rows: new Set(tiles.map(t => Math.round(box(t).top))).size,
                         fits: el('decorDialog').scrollWidth <= innerWidth, room: [Math.round(room.width), Math.round(room.height)] }; }"""
            page = opened(1440, 900); page.click('#decorate'); page.wait_for_function('scene&&renderer&&decorating&&canvas.clientHeight>180', timeout=30000)
            side = page.evaluate(placed); self.assertEqual((side['beside'], side['under'], side['fits']), (True, False, True), side)
            self.assertGreaterEqual(side['columns'], 2); self.assertGreater(side['rows'], 3); self.assertGreater(side['room'][1], 800)     # the room has the whole height
            page.evaluate("document.getElementById('decorTray').scrollTop=400"); page.fill('#decorSearch', 'chair'); self.assertEqual(page.evaluate("document.getElementById('decorTray').scrollTop"), 0)      # a new list starts at its top
            page.click('#decorEdit'); expect(page.locator('#insideDock')).to_be_visible()             # while the room is edited, it has the whole width, and the panel for it is under the room
            self.assertTrue(page.evaluate("(()=>{const room=document.getElementById('decorScene').getBoundingClientRect();return room.width>innerWidth-2&&document.getElementById('insideDock').getBoundingClientRect().top>=room.bottom-1})()"))
            page.context.close()
            page = opened(820, 1180, touch=True); page.tap('#decorate'); page.wait_for_function('scene&&renderer&&decorating&&canvas.clientHeight>180', timeout=30000)
            upright = page.evaluate(placed); self.assertEqual((upright['beside'], upright['under'], upright['rows'], upright['fits']), (False, True, 1, True), upright)
            self.assertEqual(errors, [])
            browser.close()

    def test_right_click_colours(self):
        """Colour and material in the menu leads to the settings of a sofa, of two together, of a door and of a window."""
        root = Path(__file__).resolve().parents[1]; start = root / 'projects/_starter/plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder); html = base / 'editor.html'; raw = model.read_yaml(start.read_text(encoding='utf-8')); n = len(raw['items'])
            raw['windows'][0].update(columns=2, frame='#222222')
            raw['items'] += [dict(type='sofa', at=[2300, 3900, 3300, 4500]), dict(type='sofa', at=[2300, 4700, 3300, 5300])]
            plan = base / 'plan.yaml'; plan.write_text(yaml.safe_dump(raw), encoding='utf-8'); editor.write(model.load(plan), html)
            browser = launch(runtime, drawn=True); page = browser.new_page(viewport=dict(width=1440, height=900)); errors = []
            page.on('pageerror', lambda error: errors.append(str(error))); page.set_default_timeout(20000); page.goto(html.as_uri()); value = page.evaluate
            def look(ident):
                spot = value('id=>{const o=records().find(o=>o.id===id),m=drawing.getScreenCTM();return [m.a*(o.x+o.w/2)+m.e,m.d*(o.y+o.h/2)+m.f];}', ident)
                page.mouse.click(*spot, button='right'); page.click('#planMenu [data-do="look"]'); return value('document.activeElement.id')
            def colour(ident, now): value('([id,c])=>{$(id).value=c;$(id).dispatchEvent(new Event("change"));}', [ident, now])
            saved = lambda: model.parse(yaml.safe_load(value('planYaml()')), plan)
            before = value('planYaml()')
            # one sofa, also with the panel closed
            page.click('#panelToggle'); field = look(f'items-{n}'); self.assertRegex(field, '^p[cm]-'); self.assertEqual(page.get_attribute('#panelToggle', 'aria-expanded'), 'false')
            expect(page.locator('#' + field)).to_be_visible()                       # in the inspector, which is there without the panel
            colour(field, '#336655'); self.assertEqual(value('i=>Object.values(plan.items[i].colors)', n), ['#336655']); saved()
            # two of them together
            value('n=>{pick(["items-"+n,"items-"+(n+1)],"items-"+n);refresh();}', n); field = look(f'items-{n}'); colour(field, '#884422')
            self.assertEqual(value('n=>[n,n+1].map(i=>Object.values(plan.items[i].colors)[0])', n), ['#884422'] * 2); saved()
            # a door, a window with a design of its own, and one without
            door = value('plan.doors.findIndex(d=>d.swing&&!d.passage&&!d.slide)'); self.assertEqual(look(f'doors-{door}'), 'doorGlass')
            page.select_option('#doorGlass', 'walnut_veneer'); self.assertEqual(value('i=>plan.doors[i].finish', door), 'walnut_veneer'); saved()
            self.assertEqual(look('windows-0'), 'winFrame'); colour('winFrame', '#aa5533'); self.assertEqual(value('plan.windows[0].frame'), '#aa5533'); saved()
            self.assertEqual(look('windows-1'), 'winDesign'); expect(last_said(page)).to_contain_text('My own design')
            for _ in range(4): page.click('#undo')
            self.assertEqual([value('planYaml()'), errors], [before, []]); browser.close()

    def test_light_files(self):
        """The file of a lamp's maker, loaded for one lamp and chosen for another, turned, copied and mirrored. What Studio draws is what the build makes."""
        from test_light_files import FILES
        root = Path(__file__).resolve().parents[1]; start = root / 'projects/_starter/plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder); html = base / 'editor.html'; raw = model.read_yaml(start.read_text(encoding='utf-8'))
            raw['fittings'] = [dict(type='downlight', at=[2000, 2000], beam='narrow'), dict(type='pendant', at=[3000, 3000])]
            raw['items'].append(dict(type='wall_light', at=[1000, 150, 1060, 260]))
            plan = base / 'plan.yaml'; plan.write_text(yaml.safe_dump(raw), encoding='utf-8'); editor.write(model.load(plan), html)
            for name, text in (('Leans.ies', FILES['leans']), ('same again.IES', FILES['leans']), ('broken.ies', FILES['cut']), ('round.ldt', FILES['ldt round'])): (base / name).write_bytes(text.encode())
            browser = launch(runtime, drawn=True); page = browser.new_page(viewport=dict(width=1440, height=900)); errors = []
            page.on('pageerror', lambda error: errors.append(str(error))); page.set_default_timeout(20000)
            page.goto(html.as_uri()); before = page.evaluate('yaml()')
            choose = lambda name: page.evaluate("id=>{layer=id.startsWith('items')?'objects':'services';selected=id;refresh();}", name)
            def same():
                m = model.parse(yaml.safe_load(page.evaluate('planYaml()')), plan); made = json.loads(json.dumps(web.data(m, m.floors)))
                got = page.evaluate('({files:lightFileData()||null,hung:hangFittings().map(f=>[f.type,f.light_file,f.light_turn||0,f.beam].map(v=>v??null))})')
                self.assertEqual(got['hung'], [[f['type'], f.get('light_file'), f.get('light_turn', 0), f.get('beam')] for f in m.fittings])
                self.assertEqual(got['files'], made.get('lightFiles'))
            choose('fittings-0'); page.set_input_files('#lightFilePick', base / 'broken.ies'); expect(last_said(page)).to_contain_text('it stops too early')
            self.assertEqual(page.evaluate('yaml()'), before)
            page.set_input_files('#lightFilePick', base / 'Leans.ies'); expect(page.locator('#lightFileNote')).to_contain_text('188 lumens')
            self.assertEqual(page.evaluate('(({id,...f})=>f)(plan.fittings[0])'), dict(type='downlight', at=[2000, 2000], light_file='Leans')); self.assertEqual(page.locator('#svcBeam').count(), 0)
            page.fill('#lightTurn', '30'); page.press('#lightTurn', 'Tab'); self.assertEqual(page.evaluate('plan.fittings[0].light_turn'), 30)
            page.fill('#lightTurn', '400'); page.press('#lightTurn', 'Tab'); self.assertEqual(page.evaluate('plan.fittings[0].light_turn'), 30)
            choose('fittings-1'); page.set_input_files('#lightFilePick', base / 'same again.IES'); expect(page.locator('#lightFile')).to_have_value('Leans')      # not kept twice
            wall = page.evaluate("'items-'+(plan.items.length-1)"); choose(wall); page.set_input_files('#lightFilePick', base / 'round.ldt'); expect(page.locator('#lightFile')).to_have_value('round')
            self.assertEqual(page.locator('#lightTurn').count(), 0); page.select_option('#lightFile', 'Leans'); page.fill('#lightTurn', '20'); page.press('#lightTurn', 'Tab')
            self.assertEqual(page.evaluate('Object.keys(all.light_files)'), ['Leans', 'round']); same()
            self.assertEqual(page.evaluate("buildScene(THREE,{...M,items:[],lightFiles:lightFileData(),fittings:hangFittings()}).lights.filter(l=>l.file).map(l=>l.file)"), ['Leans', 'Leans'])
            page.evaluate("edit(()=>{const had=all.light_files;picked=['"+wall+"'];selected='"+wall+"';copyChosen();all.light_files={round:had.round};plan.items.pop();plan.fittings=plan.fittings.map(({light_file,light_turn,...f})=>f);pasteCopied();})")
            self.assertEqual(page.evaluate('[Object.keys(all.light_files),plan.items.at(-1).light_file]'), [['round', 'Leans'], 'Leans'])      # as in another project
            page.evaluate("edit(()=>{plan.fittings[0]={type:'downlight',at:[2000,2000],light_file:'Leans',light_turn:30};})")
            turn = "[plan.fittings[0].light_turn,plan.items.at(-1).light_turn]"
            page.evaluate('mirrorFloor(0)'); page.wait_for_function('plan.fittings[0].light_turn===150'); self.assertEqual(page.evaluate(turn), [150, 340]); same()
            page.evaluate('mirrorFloor(1)'); page.wait_for_function('plan.fittings[0].light_turn===210'); self.assertEqual(page.evaluate(turn), [210, 20])
            choose('fittings-0'); self.assertNotIn('up and down', page.locator('#lightFile option').evaluate_all('q=>q.map(o=>o.value)'))
            had = page.evaluate('Object.keys(all.light_files)'); page.select_option('#lightFile', 'wall washer'); self.assertEqual(page.input_value('#lightTurn'), '0'); same()
            page.evaluate("()=>{picked=[];selected='fittings-0';}"); self.assertEqual(page.evaluate('Object.keys(all.light_files)'), had)      # its name is enough
            self.assertEqual(page.evaluate("keepLight('wall washer',lightFile('wall washer'))"), 'wall washer'); self.assertEqual(page.evaluate("keepLight('scallop',{...lightFile('round'),cd:[[1]]})"), 'scallop 2'); page.evaluate("()=>{delete all.light_files['scallop 2'];}")
            choose('fittings-0'); page.select_option('#lightFile', ''); self.assertNotIn('light_file', page.evaluate('plan.fittings[0]')); same()
            self.assertEqual(errors, []); browser.close()

    def test_skirting(self):
        """Skirting for the home and for one room, set in the panel. What Studio draws is what the build makes, also past the end of a curved wall."""
        root = Path(__file__).resolve().parents[1]; start = root / 'projects/_starter/plan.yaml'
        flat = lambda data: sorted((q['style'], q['color'], q['deep'], *(round(v) for v in r)) for q in data or [] for r in q['runs'])
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'; editor.write(model.load(start), html)
            browser = launch(runtime, drawn=True); page = browser.new_page(viewport=dict(width=1440, height=900)); errors = []
            page.on('pageerror', lambda error: errors.append(str(error))); page.set_default_timeout(5000)
            page.goto(html.as_uri()); before = page.evaluate('yaml()')
            def same(source=start):
                m = model.parse(yaml.safe_load(page.evaluate('planYaml()')), source)
                got, made = flat(page.evaluate('skirtingData()')), flat(web.data(m, m.floors).get('skirting'))
                self.assertEqual(len(got), len(made)); self.assertTrue(got)
                for a, b in zip(got, made): self.assertEqual(a[:3], b[:3]); self.assertTrue(all(abs(u - v) <= 1 for u, v in zip(a[3:], b[3:])), (a, b))
            page.click('#browseMaterials', timeout=30000); page.set_default_timeout(20000); page.click('#skirting summary')      # each change draws the 3D view again, without a graphics card
            self.assertEqual(page.input_value('#skirtingStyle'), 'none'); self.assertFalse(page.is_visible('#skirtingHeight'))
            page.select_option('#skirtingStyle', 'classic'); self.assertEqual(page.evaluate('all.skirting'), dict(height=100, style='classic', color='#f4f2ee', depth=15))
            page.fill('#skirtingHeight', '150'); page.press('#skirtingHeight', 'Tab'); self.assertEqual(page.evaluate('all.skirting.height'), 150)
            page.fill('#skirtingHeight', '10'); page.press('#skirtingHeight', 'Tab'); expect(page.locator('#skirtingNote')).to_contain_text('40 to 400'); self.assertEqual(page.evaluate('all.skirting.height'), 150)
            same()
            page.select_option('#skirtingRoom', 'Bathroom'); self.assertEqual(page.input_value('#skirtingStyle'), 'home')
            page.select_option('#skirtingStyle', 'none'); page.select_option('#skirtingRoom', 'Bedroom'); page.select_option('#skirtingStyle', 'rounded')
            self.assertEqual(page.evaluate("plan.rooms.map(r=>[r.name,r.skirting?.style??r.skirting??null])"), [['Living room', None], ['Bathroom', False], ['Bedroom', 'rounded']])
            same()
            page.evaluate('mode(true)'); page.wait_for_function('scene'); self.assertTrue(page.evaluate("makeModel(true).children.length>0"))
            page.evaluate('mode(false)')
            for _ in range(4): page.click('#undo')
            self.assertEqual(page.evaluate('yaml()'), before)
            curved = root / 'examples/curved-wall.yaml'; raw = model.read_yaml(curved.read_text(encoding='utf-8'))
            editor.write(model.load(curved), html); page.goto(html.as_uri()); page.evaluate('()=>{all.skirting=true;}')
            made = flat(web.data(model.parse(dict(raw, skirting=True), curved), None)['skirting']); got = flat(page.evaluate('skirtingData()'))
            self.assertEqual(len(got), len(made)); self.assertTrue(all(abs(u - v) <= 50 for a, b in zip(got, made) for u, v in zip(a[3:], b[3:])))
            self.assertEqual(errors, []); browser.close()

    def test_wall_finishes_layer(self):
        """A finish is put on one wall and on a whole room, changed, cut to part of the wall, and it goes where its wall goes."""
        root = Path(__file__).resolve().parents[1]
        start = root / 'projects/_starter/plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(start), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            errors = []
            page.on('pageerror', errors.append)
            page.set_content(html.read_text(encoding='utf-8'))
            page.set_default_timeout(5000)
            at = lambda x, y: page.evaluate('([x,y])=>{const m=drawing.getScreenCTM();return [m.a*x+m.e,m.d*y+m.f];}', [x, y])
            finishes = lambda: bare(page.evaluate('plan.wall_finishes'))
            def drag(a, b):
                page.mouse.move(*a); page.mouse.down(); page.mouse.move((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, steps=3); page.mouse.move(*b, steps=3); page.mouse.up()
            def built():
                draft = yaml.safe_load(page.evaluate('planYaml()'))
                return model.parse(copy.deepcopy(draft), start)

            page.click('#layer-wallfinish')
            expect(page.locator('#heading')).to_have_text('Wall finishes')
            expect(page.locator('#wfCount')).to_have_text('No wall finishes on this floor')
            page.click('#wf-wall')
            page.mouse.click(*at(6500, 4200))                # the middle of the bedroom: no wall is near
            expect(page.locator('#wfPrompt')).to_have_text('Tap closer to a wall of a room.')
            page.mouse.click(*at(6500, 2700))                # beside the wall to the bathroom
            self.assertEqual(finishes(), [dict(room='Bedroom', line=[5000, 2500, 7850, 2500])])
            expect(page.locator('#selection')).to_have_text('2850 mm of wall · 7.70 m²')
            expect(page.locator('#objects option:checked')).to_have_text('WF1 · Paint · Bedroom')

            inset = page.evaluate('Math.max(40,5/drawing.getScreenCTM().a)*.8')       # the band is drawn this far into the room
            drag(at(7850, 2500 + inset), at(6650, 2900))                               # an end goes along the wall only
            self.assertEqual(finishes()[0]['line'], [5000, 2500, 6650, 2500])
            drag(at(5800, 2500 + inset), at(6300, 2500))                               # the whole of it slides
            self.assertEqual(finishes()[0]['line'], [5500, 2500, 7150, 2500])
            drag(at(6300, 2500 + inset), at(9300, 2500))                               # and stops at the end of the wall
            self.assertEqual(finishes()[0]['line'], [6200, 2500, 7850, 2500])
            self.assertEqual(page.evaluate('past.length'), 4)

            page.select_option('#wfKind', 'slats')
            expect(last_said(page)).to_have_text('WF1 is slats')
            page.fill('#wfTo', '2000'); page.press('#wfTo', 'Enter')
            page.fill('#wfFrom', '2500'); page.press('#wfFrom', 'Enter')
            expect(last_said(page)).to_have_text('Heights are above the floor, from 0 to the ceiling at 2700 mm, with the first below the second')
            expect(page.locator('#wfFrom')).to_have_value('0')
            page.check('#wfGlow')
            page.click('#wfWhole')
            self.assertEqual(finishes(), [dict(room='Bedroom', line=[5000, 2500, 7850, 2500], kind='slats', to=2000, glow=True)])

            page.click('#wf-room')
            page.mouse.click(*at(2000, 2000))
            expect(last_said(page)).to_have_text('Every wall of Living room has slats · Choose another finish in the panel')     # the kind that was chosen last
            page.select_option('#wfKind', 'wallpaper')
            page.select_option('#wfPattern', 'leaves')
            page.evaluate("$('wfColor').value='#9fb8a0';$('wfColor').onchange()")
            self.assertEqual(finishes()[1], dict(room='Living room', kind='wallpaper', pattern='leaves', color='#9fb8a0'))
            page.select_option('#wfKind', 'petal_tiles')
            page.evaluate("$('wfSecond').value='#224466';$('wfSecond').onchange()")
            self.assertEqual(finishes()[1], dict(room='Living room', kind='petal_tiles', color='#9fb8a0', second='#224466'))
            self.assertEqual(page.evaluate('wallFinishData()[1].finish.kind'), 'petal_tiles #9fb8a0 #224466')
            page.click('#undo'); page.click('#undo')
            expect(page.locator('#wfTop')).to_be_disabled()   # it is the last one: it shows where finishes meet
            expect(page.locator('#wfCount')).to_have_text('2 finishes · 47.5 m²')
            m = built()
            self.assertEqual(m.warnings, [])
            self.assertEqual(page.evaluate('wallFinishRuns().map(q=>Math.round(q.area*100)/100)'), [round(f.area, 2) for f in m.wall_finishes])
            self.assertEqual(page.locator('#drawing [data-id^="wf-"]').count(), 2)

            page.select_option('#objects', 'wf-0')
            page.click('#wfTop')
            self.assertEqual([f['room'] for f in finishes()], ['Living room', 'Bedroom'])
            expect(page.locator('#objects option:checked')).to_have_text('WF2 · Slats · Bedroom')
            page.click('#undo')
            self.assertEqual([f['room'] for f in finishes()], ['Bedroom', 'Living room'])
            page.click('#redo')

            walls = page.evaluate('plan.walls')
            i = next(n for n, w in enumerate(walls) if w == [5000, 2400, 7850, 2500])
            page.click('#layer-objects')
            page.select_option('#objects', f'walls-{i}')
            page.fill('#y', '2700'); page.press('#y', 'Enter')                         # the wall moves, and the room and the finish with it
            self.assertEqual(page.evaluate('[plan.rooms[2].rects[0],plan.wall_finishes[1].line]'), [[5000, 2800, 7850, 5850], [5000, 2800, 7850, 2800]])
            self.assertEqual(built().warnings, [])
            page.click('#undo')
            self.assertEqual(finishes()[1]['line'], [5000, 2500, 7850, 2500])
            self.assertEqual(page.evaluate('wallFinishRuns().map(q=>q.note)'), ['', ''])

            page.evaluate('plan.wall_finishes[1]={...plan.wall_finishes[1],line:[6000,4000,7000,4000]};refresh()')    # a finish that is on no wall says so
            page.click('#layer-wallfinish')
            expect(page.locator('#wfCount')).to_have_text('2 finishes · 41.8 m² · 1 not on a wall')
            page.select_option('#objects', 'wf-1')
            expect(page.locator('#selection')).to_have_text('It is not on a wall of Bedroom · It is left out of the tour')
            page.keyboard.press('Delete')
            self.assertEqual(len(finishes()), 1)

            page.set_default_timeout(30000)                    # Walk takes a while to start on a computer without a graphics card
            page.click('#walk')
            page.wait_for_function('walking && !walkTimer && !!scene')
            self.assertEqual(page.evaluate('scene.userData.materials.filter(m=>m.userData.patterned).map(m=>!!m.map)'), [True])     # the leaves are on the walls
            page.click('#layer-wallfinish')                    # and Walk follows a finish that is changed meanwhile
            page.evaluate("edit(()=>{plan.wall_finishes[0]={...plan.wall_finishes[0],color:'#ff0000'};})")
            page.wait_for_function("!walkTimer && scene.userData.materials.some(m=>m.color.getHexString()==='ff0000')")
            self.assertEqual(errors, [])
            browser.close()

    def test_balconies_layer(self):
        """A room becomes a balcony with a railing on its open sides, its railing and its sky are chosen, and a railing is drawn by hand."""
        raw = dict(name='Balconies', ceiling=2700, outline=[[0, 0], [12000, 0], [12000, 6000], [9000, 9000], [0, 9000]],
                   walls=[[0, 0, 12000, 150], [0, 0, 150, 6000], [11850, 0, 12000, 6000], [0, 5850, 12000, 6000], [2950, 6000, 3050, 9000], [8000, 150, 8100, 5850]],
                   doors=[dict(at=[5000, 0, 5900, 150], hinge='left', swing='down', outside=True), dict(at=[1000, 5850, 1900, 6000], hinge='left', swing='up'),
                          dict(at=[7000, 5850, 7900, 6000], hinge='left', swing='up'), dict(at=[8000, 2500, 8100, 3400], hinge='top', swing='left')],
                   rooms=[dict(name='Living', rects=[[150, 150, 8000, 5850]]), dict(name='Front', rects=[[100, 6000, 2950, 8900]]),
                          dict(name='Loggia', shape=[[3050, 6000], [11850, 6000], [9000, 8850], [3050, 8850]]), dict(name='Nook', rects=[[8100, 150, 11850, 5850]])])
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            start, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            start.write_text(yaml.safe_dump(raw, sort_keys=False), encoding='utf-8')
            editor.write(model.load(start), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            errors = []
            page.on('pageerror', errors.append)
            page.set_content(html.read_text(encoding='utf-8'))
            page.set_default_timeout(5000)
            at = lambda x, y: page.evaluate('([x,y])=>{const m=drawing.getScreenCTM();return [m.a*x+m.e,m.d*y+m.f];}', [x, y])
            room = lambda i: bare(page.evaluate('i=>plan.rooms[i]', i))
            def drag(a, b):
                page.mouse.move(*a); page.mouse.down(); page.mouse.move((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, steps=3); page.mouse.move(*b, steps=3); page.mouse.up()
            def built():
                m = model.parse(copy.deepcopy(yaml.safe_load(page.evaluate('planYaml()'))), start)
                return m, [(r.type, r.height, [[round(v) for v in p] for p in r.path]) for r in m.railings]

            page.click('#layer-railings')
            expect(page.locator('#heading')).to_have_text('Balconies and railings')
            expect(page.locator('#rlCount')).to_have_text('No balconies or railings on this floor')
            page.click('#rl-deck')
            page.mouse.click(*at(1500, 7500))
            self.assertEqual(room(1), dict(name='Front', rects=[[100, 6000, 2950, 8900]], balcony='glass'))
            expect(last_said(page)).to_have_text('Front is a balcony · Choose its railing in the panel')
            expect(page.locator('#selection')).to_have_text('5830 mm of railing along its open sides')      # it stops 100 mm short of the edge, and its railing turns the corner
            expect(page.locator('#objects option:checked')).to_have_text('Front · Glass')
            self.assertEqual(page.evaluate('railingData()'), [dict(type='glass', height=1100, path=[[2950, 8940], [60, 8940], [60, 6000]])])

            page.select_option('#rlType', 'bars')
            expect(last_said(page)).to_have_text('Front has a railing of upright bars')
            page.fill('#rlHeight', '2000'); page.press('#rlHeight', 'Enter')
            expect(last_said(page)).to_have_text('A railing is from 300 to 1500 mm high')
            page.fill('#rlHeight', '1000'); page.press('#rlHeight', 'Enter')
            page.check('#rlSky')
            expect(last_said(page)).to_have_text('Front is open to the sky')
            self.assertEqual(room(1), dict(name='Front', rects=[[100, 6000, 2950, 8900]], balcony='bars', railing_height=1000, ceiling='sky'))
            self.assertLess(page.evaluate('M.roof.flat().reduce((n,ring)=>n+ringArea(ring),0)'), page.evaluate('ringArea(M.outline)') - 8)       # the roof is open over it, out to the edge
            page.click('#undo')
            self.assertNotIn('ceiling', room(1))
            self.assertAlmostEqual(page.evaluate('M.roof.flat().reduce((n,ring)=>n+ringArea(ring),0)'), page.evaluate('ringArea(M.outline)'), places=3)
            page.click('#redo')

            page.click('#rl-deck')
            page.mouse.click(*at(10000, 3000))               # the nook has walls all around
            expect(last_said(page)).to_have_text('Nook is a balcony, but none of its sides is open at the edge of the building · Draw a railing along it')
            expect(page.locator('#selection')).to_have_text('None of its sides is open at the edge of the building · Draw a railing along it')
            self.assertEqual(room(3)['balcony'], 'bars')      # the railing that was chosen last
            page.click('#remove')
            expect(last_said(page)).to_have_text('Nook is a room indoors again')
            self.assertEqual(room(3), dict(name='Nook', rects=[[8100, 150, 11850, 5850]]))
            page.click('#rl-deck')
            page.mouse.click(*at(6000, 7500))
            page.select_option('#rlType', 'parapet_glass')
            expect(page.locator('#rlCount')).to_have_text('2 balconies · 15.9 m of railing')

            page.click('#rl-draw')
            page.mouse.click(*at(1000, 3000))
            expect(page.locator('#rlPrompt')).to_have_text('Tap the other end of the railing')
            page.mouse.click(*at(1100, 3050))
            expect(page.locator('#rlPrompt')).to_have_text('Tap the other end further away.')
            page.mouse.click(*at(4000, 3100))                # nearly straight is straight
            self.assertEqual(bare(page.evaluate('plan.railings')), [dict(line=[1000, 3000, 4000, 3000], type='parapet_glass')])
            expect(page.locator('#objects option:checked')).to_have_text('Railing 1 · Low wall with glass · 3000 mm')
            drag(at(4000, 3000), at(4000, 4000))             # an end
            self.assertEqual(page.evaluate('plan.railings[0].line'), [1000, 3000, 4000, 4000])
            drag(at(2500, 3500), at(2500, 3000))             # the whole of it
            self.assertEqual(page.evaluate('plan.railings[0].line'), [1000, 2500, 4000, 3500])
            drag(at(1000, 2500), at(-900, 2500))             # not out of the building
            self.assertTrue(0 <= page.evaluate('plan.railings[0].line[0]') < 1000)
            page.fill('#rl0', '1000'); page.press('#rl0', 'Enter')
            page.fill('#rl3', '2500'); page.press('#rl3', 'Enter')
            page.fill('#rl2', '20000'); page.press('#rl2', 'Enter')
            expect(last_said(page)).to_have_text('Keep the railing inside the building')
            page.select_option('#rlType', 'rails')
            page.fill('#rlHeight', '900'); page.press('#rlHeight', 'Enter')
            self.assertEqual(bare(page.evaluate('plan.railings')), [dict(line=[1000, 2500, 4000, 2500], type='rails', height=900)])

            m, made = built()
            self.assertEqual(m.warnings, [])
            self.assertEqual(made, [('bars', 1000, [[2950, 8940], [60, 8940], [60, 6000]]), ('parapet_glass', 1100, [[11915, 6000], [8975, 8940], [3050, 8940]]), ('rails', 900, [[1000, 2500], [4000, 2500]])])
            self.assertEqual([[r['type'], r['height'], [[round(v) for v in p] for p in r['path']]] for r in page.evaluate('railingData()')], [list(r) for r in made])       # the draft shows what the build makes
            self.assertEqual(page.evaluate('obstacles=walkObstacles(),[canStand(2500,2550),canStand(2500,3100),canStand(300,7500),canStand(60,7500)]'), [False, True, True, False])
            self.assertEqual([r['tile'] for r in page.evaluate('tourData().floors[0].rooms')], [False, True, True, False])

            page.click('#layer-rooms')                        # the ceiling of the room says so too
            page.select_option('#objects', 'room-1-0')
            expect(page.locator('#c-kind')).to_have_value('sky')
            page.click('#layer-railings')
            page.select_option('#objects', 'rail-0')
            page.keyboard.press('Delete')
            self.assertEqual(page.evaluate('plan.railings'), [])
            expect(last_said(page)).to_have_text('Railing 1 is deleted')
            page.set_default_timeout(30000)                    # the first picture of Walk takes a slow machine more than five seconds
            page.click('#walk')
            page.wait_for_function('walking && !walkTimer && !!scene')
            self.assertEqual(errors, [])
            browser.close()

    def test_opening_sets(self):
        """A window is glass from floor to ceiling and a door a pair of leaves with a tick. Several windows or doors change together. With a door chosen, the usual door height of the floor and open doors in the tour are set."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            errors = []
            def opened(name):
                editor.write(model.load(plans.of(name)), base / 'editor.html')
                page = browser.new_page(viewport={'width': 1440, 'height': 900})
                page.on('pageerror', errors.append)
                page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
                page.set_default_timeout(5000)
                return page
            def typed(field, text):
                page.fill(field, text)
                page.press(field, 'Tab')
            def chose(*ids):                                # one object, or several together
                page.evaluate('ids=>{pick(ids,ids.at(-1));selected=ids.at(-1);refresh();}', list(ids))
            def built(name):
                text = page.evaluate('planYaml()')
                return text, model.parse(copy.deepcopy(yaml.safe_load(text)), plans.of(name))  # it still builds
            page = opened('_starter')
            hint, first = last_said(page), [800, 0, 2000, 150]
            # one window: its heights have their fields already, and glass from floor to ceiling is a tick
            chose('windows-0')
            self.assertEqual(page.evaluate('[$("winSill").value,$("winHead").value,$("o-glazed").checked,!!$("o-sill"),!!$("o-double"),!!$("o-doorHeight")]'), ['900', '2100', False, False, False, False])
            typed('#winSill', '300')
            page.check('#o-glazed')                         # it has its own heights: what was typed goes
            expect(hint).to_have_text('Window 1 · glass from 100 to 2500 mm above the floor')
            self.assertEqual(page.evaluate('[(({id,...o})=>o)(plan.windows[0]),$("winSill").value,$("winHead").value,sceneObjects(false).windows[0].z1]'), [dict(at=first, glazed=True), '100', '2500', 2500])
            page.uncheck('#o-glazed')
            expect(hint).to_have_text('Window 1 · a window from 900 to 2100 mm above the floor')
            self.assertEqual(page.evaluate('(({id,...o})=>o)(plan.windows[0])'), dict(at=first))
            # several windows: a plain one, the glass one and another plain one
            chose('windows-0', 'windows-1', 'windows-2')
            expect(page.locator('#selection')).to_have_text('3 objects selected')
            self.assertEqual(page.evaluate('[$("o-sill").value,$("o-sill").placeholder,$("o-head").value,$("o-glazed").indeterminate,!!$("line-left"),!!$("winSill")]'), ['', 'differs', '', True, True, False])
            typed('#o-head', '2300')
            expect(hint).to_have_text('3 windows · top at 2300 mm')
            self.assertEqual(page.evaluate('[plan.windows.map(w=>w.head),$("o-head").value,$("o-sill").value,picked.length]'), [[2300, 2300, 2300, None], '2300', '', 3])
            steps = page.evaluate('past.length')
            for field, text, said in (('#o-sill', '2300', 'Window 1: The sill has to be below the top at 2300 mm'), ('#o-head', '2800', 'Window 1: The top cannot be above the ceiling at 2700 mm'),
                                      ('#o-sill', '-10', 'Window 1: The sill cannot be below the floor'), ('#o-head', '', 'Use a number')):
                typed(field, text)                          # one of them cannot take it, so none does
                expect(hint).to_have_text(said)
                self.assertEqual(page.evaluate('[plan.windows.map(w=>w.sill),plan.windows.map(w=>w.head),past.length]'), [[None, None, None, 1500], [2300, 2300, 2300, None], steps])
            page.check('#o-glazed')
            expect(hint).to_have_text('3 windows · glass from 100 to 2500 mm above the floor')
            self.assertEqual(page.evaluate('plan.windows.slice(0,3).map(w=>[w.glazed,w.sill,w.head])'), [[True, None, None]] * 3)
            page.click('#undo')
            # one door: a pair of leaves
            chose('doors-0')
            door = dict(at=[4900, 1200, 5000, 2000], swing='right')
            state = '[(({id,...o})=>o)(plan.doors[0]),$("o-double").checked,!!$("end"),$("doorGlass").value]'
            self.assertEqual(page.evaluate(state), [dict(door, hinge='top'), False, True, 'wood'])
            self.assertEqual(page.evaluate('[!!$("o-high"),$("o-doorHeight").value,$("o-doorHeight").labels[0].textContent,$("o-doorsOpen").checked]'), [False, '2100', 'Usual height', False])
            page.check('#o-double')                         # a pair has no end to hang on, and stays of wood
            expect(hint).to_have_text('Door 1 · two leaves')
            self.assertEqual(page.evaluate(state), [dict(door, double=True, glass=False), True, False, 'wood'])
            page.select_option('#doorGlass', 'clear')       # glass is what a pair is of anyway: the plan need not say it
            page.uncheck('#o-double')
            expect(hint).to_have_text('Door 1 · one leaf')
            self.assertEqual(page.evaluate(state), [dict(door, hinge='top', glass=True), False, True, 'clear'])
            page.select_option('#doorGlass', 'frosted')     # a kind of glass stays as written
            page.check('#o-double')
            self.assertEqual(page.evaluate(state), [dict(door, double=True, glass='frosted'), True, False, 'frosted'])
            page.uncheck('#o-double')
            page.select_option('#doorGlass', 'wood')
            self.assertEqual(page.evaluate(state), [dict(door, hinge='top'), False, True, 'wood'])
            page.select_option('#opens', 'panel')           # sliding panels are counted for one side or for both
            page.select_option('#doorPanels', '3')
            self.assertEqual(page.evaluate('plan.doors[0].panels'), 3)
            page.check('#o-double')
            expect(hint).to_have_text('Door 1 · two leaves · with the usual number of panels')
            self.assertEqual(page.evaluate('[plan.doors[0].double,"panels" in plan.doors[0],"hinge" in plan.doors[0]]'), [True, False, False])
            self.assertEqual(len(built('_starter')[1].doors[0].leaves), 4)
            page.uncheck('#o-double')
            page.select_option('#opens', '')
            self.assertEqual(page.evaluate('(({id,...o})=>o)(plan.doors[0])'), dict(door, hinge='top'))
            page.check('#doorPassage')                      # an opening without a door has no leaves to count
            self.assertEqual(page.evaluate('[!!$("o-double"),!!$("o-doorHeight")]'), [False, True])
            page.uncheck('#doorPassage')
            # several doors: one leaf and the pair at the front
            chose('doors-0', 'doors-2')
            self.assertEqual(page.evaluate('[$("o-double").indeterminate,$("o-high").value,!!$("o-doorHeight"),!!$("doorHigh")]'), [True, '2100', False, False])
            typed('#o-high', '2300')
            expect(hint).to_have_text('2 doors · 2300 mm high')
            self.assertEqual(page.evaluate('plan.doors.map(d=>d.height)'), [2300, None, 2300])
            typed('#o-high', '1700')
            expect(hint).to_have_text('The height must be from 1800 mm to the ceiling at 2700 mm')
            typed('#o-high', '2100')                        # the usual height need not be written
            self.assertEqual(page.evaluate('plan.doors.map(d=>"height" in d)'), [False, False, False])
            page.check('#o-double')
            expect(hint).to_have_text('2 doors · two leaves')
            self.assertEqual(page.evaluate('plan.doors.map(d=>[!!d.double,d.hinge])'), [[True, None], [False, 'top'], [True, None]])
            page.click('#undo')
            # what they are made of: several together, then one by itself
            look = '[...plan.doors.map(d=>[d.finish,d.color,d.glass]),$("o-made")?.value]'
            page.select_option('#o-made', 'walnut_veneer')
            expect(hint).to_have_text('2 doors · walnut veneer')
            self.assertEqual(page.evaluate(look), [['walnut_veneer', None, None], [None, None, None], ['walnut_veneer', None, None], 'walnut_veneer'])
            page.locator('#o-tint').evaluate("el=>{el.value='#7a5538';el.dispatchEvent(new Event('change',{bubbles:true}))}")
            self.assertEqual(page.evaluate('plan.doors.map(d=>d.color)'), ['#7a5538', None, '#7a5538'])
            m = built('_starter')[1]
            self.assertEqual([d.get('cloth') for d in web.data(m, m.floors)['doors']], page.evaluate('JSON.parse(JSON.stringify(sceneObjects(true).doors.map(d=>d.cloth??null)))'))
            self.assertEqual([[q['glass'] for q in d.leaves] for d in m.doors], page.evaluate('sceneObjects(true).doors.map(d=>d.leaves.map(q=>!!q.glass))'))
            chose('doors-1', 'doors-2')
            self.assertEqual(page.evaluate('$("o-made").selectedOptions[0].textContent'), 'Mixed')
            chose('doors-2')
            self.assertEqual(page.evaluate('[$("doorGlass").value,$("doorTint").value,$("o-double").checked]'), ['walnut_veneer', '#7a5538', True])
            page.click('#doorTintOff'); page.select_option('#doorGlass', 'wood')
            self.assertEqual(page.evaluate(look)[2], [None, None, False])     # a pair of wood
            page.locator('#doorTint').evaluate("el=>{el.value='#59645d';el.dispatchEvent(new Event('change',{bubbles:true}))}")
            page.select_option('#doorRelief', 'arch')
            self.assertEqual(page.evaluate('[plan.doors[2].relief,sceneObjects(true).doors[2].relief]'), ['arch', 'arch'])
            page.select_option('#doorRelief', ''); self.assertEqual(page.evaluate('"relief" in plan.doors[2]'), False)
            page.select_option('#doorRelief', 'panels')
            page.select_option('#doorGlass', 'clear')         # glass is not carved
            self.assertEqual(page.evaluate('[plan.doors[2].color,!!$("doorTint"),plan.doors[2].relief,!!$("doorRelief")]'), [None, False, None, False])
            page.select_option('#doorGlass', 'green_marble'); page.select_option('#opens', 'panel')      # panels are of glass
            self.assertEqual(page.evaluate(look)[2], [None, None, None])
            page.evaluate("for(let i=0;i<11;i++) $('undo').click()")
            self.assertEqual(page.evaluate(look)[:3], [[None, None, None]] * 3)
            # with one door chosen: the usual height of the doors on its floor, and whether they start open
            chose('doors-2')
            typed('#doorHigh', '2250')                      # this door has a height of its own
            for text, said in (('1700', 'The usual door height must be from 1800 mm to the ceiling at 2700 mm'), ('3000', 'The usual door height must be from 1800 mm to the ceiling at 2700 mm'), ('', 'Use a number')):
                typed('#o-doorHeight', text)
                expect(hint).to_have_text(said)
                self.assertEqual(page.evaluate('[plan.door_height,M.doorH,$("o-doorHeight").value]'), [2100, 2100, '2100'])
            page.evaluate('edit(()=>{plan.windows[3].sill=1900;})')
            chose('doors-2')
            typed('#o-doorHeight', '1850')                  # a window without a top height reaches as high as the doors
            expect(hint).to_have_text('Window 4 has its sill at 1900 mm and no top height. Give it one first')
            page.click('#undo')
            chose('doors-2')
            steps = page.evaluate('past.length')
            typed('#o-doorHeight', '2400')
            expect(hint).to_have_text('The doors are now 2400 mm high, but for 1 with a height of its own · 1 window reaches as high')
            self.assertEqual(page.evaluate('[plan.door_height,M.doorH,sceneObjects(false).windows[3].z1,$("doorHigh").value,past.length]'), [2400, 2400, 2400, '2250', steps + 1])
            chose('doors-0')
            self.assertEqual(page.evaluate('$("doorHigh").value'), '2400')
            page.click('#undo')                             # the floor in 3D follows the plan back
            self.assertEqual(page.evaluate('[plan.door_height,M.doorH,sceneObjects(false).windows[3].z1]'), [2100, 2100, 2100])
            page.click('#redo')
            self.assertEqual(page.evaluate('[plan.door_height,M.doorH]'), [2400, 2400])
            chose('doors-2')
            page.check('#o-doorsOpen')
            expect(hint).to_have_text('In the tour the doors start open')
            self.assertEqual(page.evaluate('[all.doors_open,M.doorsOpen,$("o-doorsOpen").checked]'), [True, True, True])
            self.assertEqual(page.evaluate('[tourData().floors[0].doorH,tourData().floors[0].doorsOpen]'), [2400, True])    # the tour made here has both
            text, made = built('_starter')
            self.assertIn('doors_open: true\n', text)
            self.assertIn('ceiling: 2700\n\ndoor_height: 2400\n', text)    # in the place it had
            self.assertEqual([made.door_height, made.doors_open, [(w.sill, w.head) for w in made.windows]], [2400, True, [(900, 2300), (100, 2300), (900, 2300), (1500, 2400)]])
            page.uncheck('#o-doorsOpen')
            expect(hint).to_have_text('In the tour the doors start closed')
            self.assertEqual(page.evaluate('["doors_open" in all,"doorsOpen" in M]'), [False, False])
            self.assertNotIn('doors_open', page.evaluate('planYaml()'))
            page.select_option('#rulerUnits', 'ft')          # lengths are shown and typed in feet and inches, and kept in mm
            chose('doors-0', 'doors-2')
            typed('#o-high', "7' 6\"")
            expect(hint).to_have_text('2 doors · 7\' 6" high')
            self.assertEqual(page.evaluate('[plan.doors[0].height,plan.doors[2].height,$("o-high").value]'), [2286, 2286, '2286'])
            page.close()

            page = opened('reef-house')                     # two floors: the usual height is that of the doors on one of them
            hint = last_said(page)
            chose('windows-0')                              # glass on a wall at an angle
            self.assertEqual(page.evaluate('[$("winSill").value,$("winHead").value,$("o-glazed").checked]'), ['100', '2500', True])
            chose('doors-1')
            self.assertEqual(page.evaluate('[$("o-doorHeight").labels[0].textContent,$("o-doorsOpen").labels[0].textContent.trim()]'),
                             ['Usual height on this floor', 'Start open in the tour, on every floor'])
            typed('#o-doorHeight', '2300')
            expect(hint).to_have_text('The doors on this floor are now 2300 mm high · 4 windows reach as high')
            self.assertEqual(page.evaluate('[all.door_height,all.floors.map(f=>f.door_height),models.map(m=>m.doorH)]'), [None, [2300, None], [2300, 2100]])
            text, made = built('reef-house')
            self.assertEqual([f.door_height for f in made.floors], [2300, 2100])
            self.assertIn('    door_height: 2300\n', text)
            self.assertEqual(errors, [])
            browser.close()

    def test_floor_of_one_room(self):
        """A room gets a floor of its own from the Rooms panel, from Where in Materials and by a drop. The rest of the level keeps its floor."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), html)
            browser = launch(runtime)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', errors.append)
            page.set_content(html.read_text(encoding='utf-8'))
            floors = 'plan.rooms.map(r=>r.floor?.kind||r.floor||null).concat(plan.finishes?.floor?.kind||null)'
            drawn = "scene.children.map(o=>o.material?.userData).filter(u=>u?.surface==='floor').map(u=>u.room||'').sort()"
            page.click('#layer-rooms', timeout=30000)
            page.select_option('#objects', label='Bedroom')
            page.click('#r-finish', timeout=30000)          # opens Materials on the floor of this room
            expect(page.locator('#finishRoom')).to_have_value('Bedroom')
            expect(page.locator('#finishHint')).to_contain_text('Floor of Bedroom')
            page.click('#swatches [title="Marble"]')
            self.assertEqual(page.evaluate(floors), [None, 'tile', 'marble', None])
            self.assertEqual(page.evaluate(drawn), ['', 'Bedroom'])
            expect(page.locator('#finishRoom option:checked')).to_have_text('Bedroom · Marble')
            page.locator('#finishRotation').press('ArrowRight')                  # a slider changes this floor alone, on the model that is there
            self.assertEqual(page.evaluate("[plan.rooms[2].floor.rotation,scene.children.filter(o=>o.material?.userData.surface==='floor').map(o=>+(o.material.map?.rotation||0).toFixed(3)).sort()]"), [1, [0, .017]])
            page.select_option('#finishRoom', '')
            page.click('#swatches [title="Oak"]')           # the level: the room keeps its own
            self.assertEqual(page.evaluate(floors), [None, 'tile', 'marble', 'wood'])
            page.select_option('#finishRoom', 'Bathroom')
            page.click('#swatches [title="Concrete"]')
            page.click('#resetFinish')                      # a bathroom has its tiles again
            self.assertEqual(page.evaluate(floors), [None, 'tile', 'marble', 'wood'])
            # dropped on the model: on the room under the pointer while a room is chosen, otherwise on the level, or on a room with its own floor
            spot = """([x,d])=>{const r=canvas.getBoundingClientRect(),c=cutawayCamera(r.width/r.height);c.updateMatrixWorld();c.updateProjectionMatrix();
              const p=new THREE.Vector3(x/1000,0,d/1000).project(c);return surfaceAt({clientX:r.left+(p.x+1)/2*r.width,clientY:r.top+(1-p.y)/2*r.height})}"""
            self.assertEqual(page.evaluate(spot, [3600, 3000]), {'surface': 'floor', 'room': 'Living room'})
            page.select_option('#finishRoom', '')
            self.assertEqual(page.evaluate(spot, [3600, 3000]), {'surface': 'floor', 'room': ''})
            page.click('#closeMaterials')
            page.click('#layer-rooms')
            page.select_option('#objects', label='Bedroom')
            self.assertEqual(page.evaluate('$("r-floor").selectedOptions[0].text'), 'Its own: Marble')
            draft = yaml.safe_load(page.evaluate('planYaml()'))
            made = model.parse(draft, root / 'projects/_starter/plan.yaml')
            self.assertEqual([(r.finish or {}).get('kind') for r in made.rooms], [None, None, 'marble'])
            self.assertEqual(page.evaluate("[tourData().floors[0].rooms[2].finish.kind,mirroredPlan(plan,mirrorOf(8000,0)).rooms[2].floor.rotation]"), ['marble', 359])
            page.select_option('#r-floor', '')              # as the rest of this floor
            self.assertEqual(page.evaluate(floors), [None, 'tile', None, 'wood'])
            while page.evaluate('past.length'):
                page.click('#undo')
            self.assertTrue(page.evaluate('yaml()===saved'))
            self.assertEqual(errors, [])
            browser.close()

    def test_colours_of_a_piece(self):
        """One sofa gets a colour of its own, then three alike at once. The rest keep the colours of the plan, and a swap takes the colour along."""
        sofa = lambda x, **o: dict(type='sofa', model='sofa_2', at=[x, 3000], **o)
        raw = dict(name='Room', date='2026', outline=[[0, 0], [9000, 0], [9000, 5000], [0, 5000]], walls=[[0, 0, 9000, 150]], rooms=[dict(name='Room', rects=[[150, 150, 8850, 4850]])],
                   items=[sofa(1500), sofa(4500), sofa(7500), dict(type='sofa', at=[1000, 600, 3000, 1500]), dict(type='coffee_table', at=[4000, 600, 5000, 1200])])
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html, src = Path(folder) / 'editor.html', Path(folder) / 'plan.yaml'
            src.write_text(yaml.safe_dump(raw, sort_keys=False), encoding='utf-8')
            editor.write(model.load(src), html)
            browser = launch(runtime, drawn=True)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', errors.append)
            page.set_content(html.read_text(encoding='utf-8'))
            page.wait_for_function('typeof pick==="function"', timeout=30000)
            choose = lambda *ids: page.evaluate('ids=>{pick(ids,ids.at(-1));refresh()}', list(ids))
            keys = lambda: page.locator('#pieceColours input').evaluate_all('l=>l.map(i=>i.id.slice(3))')
            def paint(key, colour): page.locator('#pc-' + key).evaluate('(i,c)=>{i.value=c;i.dispatchEvent(new Event("change"))}', colour)
            colours = lambda: page.evaluate('plan.items.map(i=>i.colors||null)')
            choose('items-3')                               # drawn by the scene
            self.assertIn('fabric', keys())
            paint('fabric', '#8a3b2f')
            self.assertEqual(colours(), [None, None, None, {'fabric': '#8a3b2f'}, None])
            expect(page.locator('#pc-fabric')).to_have_value('#8a3b2f')
            choose('items-0')
            self.assertEqual(keys()[:2], ['fabric', 'leather'])
            expect(page.locator('#pieceColoursOff')).to_have_count(0)
            choose('items-0', 'items-1', 'items-2')
            expect(page.locator('#pieceColours')).to_contain_text('Colours of all 3')
            paint('fabric', '#2f6b4f')
            self.assertEqual(colours()[:3], [{'fabric': '#2f6b4f'}] * 3)
            # what they are covered with: it brings its colour unless the piece has one, and goes into the tour
            fabrics = lambda: page.evaluate('plan.items.map(i=>i.finishes||null)')
            page.select_option('#pm-fabric', 'boucle')
            self.assertEqual(fabrics(), [{'fabric': 'boucle'}] * 3 + [None, None])
            expect(page.locator('#pieceColours')).to_contain_text('Colours of all 3')      # still chosen
            expect(page.locator('#pc-fabric')).to_have_value('#2f6b4f')
            page.select_option('#pm-leather', 'saddle_leather')
            expect(page.locator('#pc-leather')).to_have_value(page.evaluate('DATA.photos.saddle_leather.color'))
            expect(page.locator('#pm-part1')).to_have_count(0)      # its legs
            self.assertEqual(page.evaluate('Object.keys(photosOf(tourData().floors)).sort()'), ['boucle', 'saddle_leather'])
            self.assertEqual(page.evaluate("(()=>{const m=makeModel(true).userData.materials.filter(m=>m.userData.cloth);return [m.length,m.every(q=>q.map&&q.normalMap)];})()"), [2, True])
            page.select_option('#pm-leather', '')
            self.assertEqual(fabrics()[:3], [{'fabric': 'boucle'}] * 3)
            choose('items-3')
            page.select_option('#pm-fabric', 'woven_linen')
            choose('items-4')                               # a table: wood and stone too, while a sofa's cloth is only offered cloth
            groups = lambda key: page.locator(f'#pm-{key} optgroup').evaluate_all('l=>l.map(g=>g.label)')
            self.assertEqual(groups('oak'), ['Fabric', 'Wood', 'Stone'])
            page.select_option('#pm-oak', 'walnut_veneer')
            self.assertEqual(page.evaluate("(()=>{const m=makeModel(true),q=m.children.filter(c=>c.material?.userData.cloth&&c.material.map&&!c.material.normalMap);return [q.length,q.every(c=>c.geometry.attributes.uv)];})()"), [1, True])
            page.select_option('#pm-oak', 'terrazzo')
            page.select_option('#pm-oak', '')
            choose('items-3')
            self.assertEqual(groups('fabric'), ['Fabric'])
            choose('items-0', 'items-4')                    # not alike
            expect(page.locator('#pieceColours')).to_have_count(0)
            choose('items-1')
            page.click('#pieceColoursOff')
            self.assertEqual(colours()[:3], [{'fabric': '#2f6b4f'}, None, {'fabric': '#2f6b4f'}])
            self.assertEqual(fabrics(), [{'fabric': 'boucle'}, None, {'fabric': 'boucle'}, {'fabric': 'woven_linen'}, None])
            self.assertEqual(page.evaluate("keptColours({fabric:'boucle',part2:'wicker'},'sofa_2','finishes')"), {'finishes': {'fabric': 'boucle'}})
            self.assertEqual(page.evaluate("[keptColours({fabric:'#112233',part2:'#445566'},'sofa_2'),keptColours({part2:'#445566'},'sofa_2')]"), [{'colors': {'fabric': '#112233'}}, {}])
            made = model.parse(yaml.safe_load(page.evaluate('planYaml()')), src)
            self.assertEqual([i.opts.get('colors') for i in made.items], colours())
            self.assertEqual([i.opts.get('finishes') for i in made.items], fabrics())
            while page.evaluate('past.length'):
                page.click('#undo')
            self.assertTrue(page.evaluate('yaml()===saved'))
            self.assertEqual(errors, [])
            browser.close()

    def test_settings_of_basic_furniture(self):
        """Seats, chairs, heights, a headboard and an angle, for one piece or several alike. What a piece is anyway is not written, and undo brings the file back."""
        piece = lambda kind, x, d, w, l, **o: dict(type=kind, at=[x, d, x + w, d + l], **o)
        raw = dict(name='Room', date='2026', outline=[[0, 0], [9000, 0], [9000, 6000], [0, 6000]], walls=[[0, 0, 9000, 150]], rooms=[dict(name='Room', rects=[[150, 150, 8850, 5850]])],
                   items=[piece('desk', 400, 400, 1400, 700), piece('desk', 2400, 400, 1400, 700), piece('table', 5000, 1000, 1700, 800), piece('bed', 400, 3000, 1600, 2000),
                          piece('sofa', 3000, 3000, 2200, 900), dict(type='plant', at=[8000, 5000]), dict(type='chair', model='dining_chair', at=[7500, 3000])])
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html, src = Path(folder) / 'editor.html', Path(folder) / 'plan.yaml'
            src.write_text(yaml.safe_dump(raw, sort_keys=False), encoding='utf-8')
            editor.write(model.load(src), html)
            browser = launch(runtime)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', errors.append)
            page.set_content(html.read_text(encoding='utf-8'))
            page.wait_for_function('typeof pick==="function"', timeout=30000)
            choose = lambda *ids: page.evaluate('ids=>{pick(ids,ids.at(-1));refresh()}', list(ids))
            item = lambda i: {k: v for k, v in page.evaluate('i=>plan.items[i]', i).items() if k not in ('type', 'at', 'id')}
            drawn = lambda i: len(page.locator(f'#drawing [data-id="items-{i}"]').first.inner_html())
            fill = lambda key, value: (page.fill('#bs-' + key, str(value)), page.press('#bs-' + key, 'Enter'))
            start = page.evaluate('JSON.stringify(plan)')
            choose('items-2')
            before = drawn(2)
            fill('seats', 4)
            self.assertEqual(item(2), dict(seats=4))
            self.assertGreater(drawn(2), before)            # the plan shows the chairs at once
            fill('seats', '')
            self.assertEqual((item(2), drawn(2)), ({}, before))
            page.select_option('#bs-chairs', 'dining')
            page.check('#bs-ends')
            fill('height', 900)
            fill('height', 2000)                            # refused
            expect(last_said(page)).to_contain_text('must be from 500 mm to 950 mm')
            expect(page.locator('#bs-height')).to_have_value('900')
            self.assertEqual(item(2), dict(chairs='dining', ends=True, height=900))
            page.uncheck('#bs-ends')
            fill('height', 750)
            self.assertEqual(item(2), dict(chairs='dining'))
            choose('items-0', 'items-1')                    # two desks together
            expect(page.locator('#basicSettings')).to_contain_text('Settings of all 2')
            page.select_option('#bs-chairs', 'none')
            self.assertEqual([item(0), item(1)], [dict(chairs='none')] * 2)
            choose('items-0', 'items-2')                    # not alike
            expect(page.locator('#basicSettings')).to_have_count(0)
            choose('items-3')
            fill('headboard', 0)
            page.select_option('#bs-pillows', '0')
            self.assertEqual(item(3), dict(headboard=0, pillows=0))
            page.select_option('#bs-pillows', '')
            self.assertEqual(item(3), dict(headboard=0))
            choose('items-4')
            fill('angle', 200)
            self.assertEqual(item(4), dict(angle=-160))
            page.evaluate('document.activeElement.blur()')
            page.keyboard.press('Shift+R')
            self.assertEqual(item(4), dict(angle=-145))
            fill('angle', 0)
            self.assertEqual(item(4), {})
            choose('items-5')
            fill('size', 960)
            self.assertEqual(item(5), dict(size=2))
            expect(page.locator('#bs-angle')).to_have_count(0)
            choose('items-6')                               # a model has only its angle here
            self.assertEqual(page.locator('#basicSettings input,#basicSettings select').evaluate_all('l=>l.map(i=>i.id)'), ['bs-angle'])
            made = model.parse(json.loads(page.evaluate('JSON.stringify(plan)')), src)
            self.assertEqual(made.items[0].opts, dict(chairs='none'))
            while page.locator('#undo').is_enabled():
                page.click('#undo')
            self.assertEqual(page.evaluate('JSON.stringify(plan)'), start)
            self.assertEqual(errors, [])
            browser.close()

    def test_room_details(self):
        """A room is renamed, given a short name and given tiles in the Rooms panel."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            errors = []
            def opened(name):
                editor.write(model.load(plans.of(name)), base / 'editor.html')
                page = browser.new_page(viewport={'width': 1440, 'height': 900})
                page.on('pageerror', errors.append)
                page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
                page.set_default_timeout(5000)
                page.click('#layer-rooms')
                return page
            def named(page, text, key='Enter'):
                page.fill('#r-name', text)
                page.press('#r-name', key)
            def saved(page, name):
                draft = yaml.safe_load(page.evaluate('planYaml()'))
                model.parse(copy.deepcopy(draft), plans.of(name))  # it still builds
                return ids.plain(draft)
            page = opened('_starter')
            expect(page.locator('#r-name')).to_have_count(0)
            page.select_option('#objects', label='Bedroom')
            self.assertEqual(page.evaluate('[$("r-name").value,$("r-short").value,$("r-floor").value]'), ['Bedroom', 'Bed', ''])
            named(page, '  Guest   room ')                  # spaces tidied; the short name was for the old one
            expect(last_said(page)).to_have_text('Renamed to Guest room · Its short name for the old name is removed')
            self.assertEqual(page.evaluate('[plan.rooms[2].name,"short" in plan.rooms[2],plan.rooms[2].brightness,all.tour,past.length]'),
                             ['Guest room', False, 1.35, ['Living room', 'Bathroom', 'Guest room'], 1])
            expect(page.locator('#objects option:checked')).to_have_text('Guest room')
            self.assertIn('Guest room', page.locator('#drawing').text_content())
            for text, said in (('Bathroom', 'Another room is called Bathroom · Each room needs its own name'), ('', 'Give the room a name')):
                named(page, text, 'Tab')
                expect(last_said(page)).to_have_text(said)
                self.assertEqual(page.evaluate('[plan.rooms[2].name,$("r-name").value,past.length]'), ['Guest room', 'Guest room', 1])
            named(page, 'Guest room')                       # the same name is no step to undo
            self.assertEqual(page.evaluate('past.length'), 1)
            page.fill('#r-short', 'Guest')
            page.press('#r-short', 'Tab')
            expect(last_said(page)).to_have_text('Guest room is Guest where space is tight')
            page.select_option('#r-floor', 'tile')
            expect(last_said(page)).to_have_text('Guest room has tiles')
            page.click('#r-name')                           # typing a name leaves the plan alone
            for key in ('End', 'Backspace', 'r', 'f', 'Delete'):
                page.keyboard.press(key)
            self.assertEqual(page.evaluate('[$("r-name").value,plan.rooms.length,past.length]'), ['Guest roorf', 3, 3])
            page.keyboard.press('Enter')
            expect(last_said(page)).to_have_text('Renamed to Guest roorf · Its short name for the old name is removed')
            named(page, "Director's office: 2")
            expect(last_said(page)).to_have_text("Renamed to Director's office: 2")
            draft = saved(page, '_starter')
            self.assertEqual([(r['name'], r.get('short'), r.get('floor')) for r in draft['rooms']],
                             [('Living room', None, None), ('Bathroom', None, 'tile'), ("Director's office: 2", None, 'tile')])
            self.assertEqual(draft['tour'], ['Living room', 'Bathroom', "Director's office: 2"])
            page.select_option('#objects', label='Bathroom')
            page.select_option('#r-floor', '')
            expect(last_said(page)).to_have_text('Bathroom has the floor of the rest')
            self.assertNotIn('floor', saved(page, '_starter')['rooms'][1])
            for _ in range(6):
                page.click('#undo')
            expect(page.locator('#undo')).to_be_disabled()
            self.assertEqual(page.evaluate('[plan.rooms.map(r=>[r.name,r.short||"",r.floor||""]),all.tour]'),
                             [[['Living room', '', ''], ['Bathroom', '', 'tile'], ['Bedroom', 'Bed', '']], ['Living room', 'Bathroom', 'Bedroom']])
            page.close()
            page = opened('reef-house')                     # a name on another floor is taken too, and the visiting order follows
            page.select_option('#objects', label='Living room')
            named(page, 'Landing')
            expect(last_said(page)).to_have_text('Another room is called Landing · Each room needs its own name')
            at = page.evaluate('roomCentre(plan.rooms[0])')
            named(page, 'Great room')
            self.assertEqual(page.evaluate('[all.tour.indexOf("Great room"),all.tour.includes("Living room"),roomCentre(plan.rooms[0])]'), [1, False, at])
            page.evaluate("()=>{edit(()=>{plan.rooms[0]={...plan.rooms[0],label:'GREAT ROOM',short:'Great'};plan.rooms[1]={...plan.rooms[1],label:''};});}")
            page.select_option('#objects', label='Great room')
            named(page, 'Lounge')                           # a label written for the old name goes with it
            expect(last_said(page)).to_have_text('Renamed to Lounge · Its short name and drawing label for the old name are removed')
            page.select_option('#objects', label='Kitchen and dining')
            named(page, 'Kitchen')                          # an empty one keeps the name off the drawing
            expect(last_said(page)).to_have_text('Renamed to Kitchen · Its short name for the old name is removed')
            draft = saved(page, 'reef-house')
            self.assertEqual([(r['name'], r.get('label'), r.get('short')) for r in draft['floors'][0]['rooms'][:2]], [('Lounge', None, None), ('Kitchen', '', None)])
            self.assertEqual(draft['tour'][1], 'Lounge')
            self.assertEqual(errors, [])
            browser.close()

    def test_room_views(self):
        """The name of a room on the drawing, its stop in the tour and the camera of its picture are set on the Rooms layer and from Walk. A room is added and deleted."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            errors = []
            def opened(name):
                editor.write(model.load(plans.of(name)), base / 'editor.html')
                page = browser.new_page(viewport={'width': 1440, 'height': 900})
                page.on('pageerror', errors.append)
                page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
                page.set_default_timeout(5000)
                page.click('#layer-rooms')
                return page
            def typed(field, text):
                page.fill(field, text)
                page.press(field, 'Tab')
            def said(text):
                told(page, text)
            def held(handle):                               # the middle of a mark on the plan, pressed
                box = page.locator(f'[data-handle={handle}]').bounding_box()
                x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
                page.mouse.move(x, y)
                page.mouse.down()
                return x, y
            def dragged(handle, dx, dy):
                x, y = held(handle)
                page.mouse.move(x + dx, y + dy, steps=4)
                page.mouse.up()
            def built(name):
                text = page.evaluate('planYaml()')
                return text, model.parse(copy.deepcopy(yaml.safe_load(text)), plans.of(name))  # it still builds
            room = lambda i, key: page.evaluate(f'plan.rooms[{i}].{key}')
            page = opened('_starter')
            expect(page.locator('#ra-shape')).to_have_count(0)                # nothing of a room without one selected
            page.select_option('#objects', label='Living room')
            self.assertEqual(page.evaluate('["shape","label","tour","picture"].map(k=>$("ra-"+k).getAttribute("aria-pressed"))'), ['true', 'false', 'false', 'false'])
            # the name on the drawing: how it is written, how tall, and where
            page.click('#ra-label')
            said('Drag the name to where the drawing should write it')
            expect(page.locator('#r-name')).to_have_count(0)
            self.assertEqual(page.evaluate('[$("r-labelOn").checked,$("r-label").value,$("r-label").placeholder,$("r-letters").value,$("r-letters").placeholder]'), [True, '', 'LIVING ROOM', '', '220'])
            for name in ('LIVING ROOM', 'BATHROOM', 'BEDROOM'):                # every name as large as the sheet draws it
                self.assertIn(name, page.locator('#drawing').text_content())
            typed('#r-label', '  Lounge ')
            said('The drawing writes Lounge')
            self.assertEqual(page.evaluate('[plan.rooms[0].label,past.length]'), ['Lounge', 1])
            typed('#r-letters', '300')
            said('Letters 4 mm tall on the sheet')
            typed('#r-letters', '20')
            said('Use a letter height from 50 to 2000 mm')
            self.assertEqual(page.evaluate('[plan.rooms[0].label_height,$("r-letters").value,past.length]'), [300, '300', 2])
            dragged('pin', 60, -80)
            said('The drawing writes the name here')
            pin = room(0, 'pin')
            self.assertTrue(pin[0] > 2300 and pin[1] < 2900 and page.evaluate('past.length') == 3, pin)
            x, y = held('pin')
            page.mouse.move(x + 900, y)                     # out of the room: it stays
            said('The name stays inside its room')
            page.mouse.up()
            self.assertEqual(page.evaluate('[plan.rooms[0].pin,past.length]'), [pin, 3])
            page.click('#r-pinBack')
            said('The name is in the middle of Living room again')
            self.assertEqual(page.evaluate('["pin" in plan.rooms[0],roomCentre(plan.rooms[0])]'), [False, [2525, 3000]])
            expect(page.locator('#r-pinBack')).to_have_count(0)
            page.uncheck('#r-labelOn')
            said('Living room has no name on the drawing')
            self.assertEqual(page.evaluate('[plan.rooms[0].label,plan.rooms[0].label_height]'), ['', 300])
            expect(page.locator('#r-label')).to_have_count(0)
            self.assertNotIn('Lounge', page.locator('#drawing').text_content())
            page.check('#r-labelOn')
            said('The drawing writes LIVING ROOM')
            self.assertEqual(page.evaluate('"label" in plan.rooms[0]'), False)
            typed('#r-letters', '')
            self.assertEqual(page.evaluate('"label_height" in plan.rooms[0]'), False)
            # the tour: which stop the room is, how bright, where it stands and what it faces
            page.click('#ra-tour')
            said('Drag the dot to where the tour stops, and the ring to what it faces')
            self.assertEqual(page.evaluate('[$("r-stop").value,[...$("r-stop").options].map(o=>o.text),$("r-bright").value]'), ['0', ['1 of 3', '2 of 3', '3 of 3', 'Not a stop'], ''])
            self.assertIn('The tour goes: Living room, Bathroom, Bedroom.', page.locator('#fields').text_content())
            page.select_option('#r-stop', '2')
            said('Living room is stop 3 of 3')
            self.assertEqual(page.evaluate('all.tour'), ['Bathroom', 'Bedroom', 'Living room'])
            page.select_option('#r-stop', '-1')
            said('The tour passes Living room by')
            self.assertEqual(page.evaluate('[all.tour,$("r-stop").value,$("r-stop").options.length,tourData().tour]'), [['Bathroom', 'Bedroom'], '-1', 4, ['Bathroom', 'Bedroom']])
            for name in ('Bathroom', 'Bedroom'):
                page.select_option('#objects', label=name)
                page.select_option('#r-stop', '-1')
            said('The tour needs a room to stop in')        # the last stop stays
            self.assertEqual(page.evaluate('[all.tour,$("r-stop").value]'), [['Bedroom'], '0'])
            page.click('#undo')
            page.select_option('#objects', label='Living room')
            page.select_option('#r-stop', '0')
            self.assertEqual(page.evaluate('all.tour'), ['Living room', 'Bathroom', 'Bedroom'])
            typed('#r-bright', '1.4')
            said('Living room is shown brighter · Walk shows it')
            typed('#r-bright', '5')
            said('Use a brightness from 0.3 to 3 · 1 is that of the other rooms')
            self.assertEqual(page.evaluate('[plan.rooms[0].brightness,$("r-bright").value]'), [1.4, '1.4'])
            typed('#r-bright', '1')
            said('Living room is as bright as the other rooms')
            self.assertEqual(page.evaluate('"brightness" in plan.rooms[0]'), False)
            typed('#r-bright', '0.8')
            said('Living room is shown darker · Walk shows it')
            before = page.evaluate('past.length')
            dragged('stand', -50, -40)
            said('The tour stops here in Living room')
            stand = room(0, 'stand')
            self.assertTrue(stand[0] < 2600 and stand[1] < 4800 and room(0, 'look') == [1500, 500] and page.evaluate('past.length') == before + 1, stand)
            dragged('look', 120, 30)
            said('The tour faces this point in Living room')
            look = room(0, 'look')
            self.assertTrue(look[0] > 1500 and look[1] > 500 and room(0, 'stand') == stand, look)
            self.assertEqual(page.evaluate('[tourData().floors[0].rooms[0].spot,tourData().floors[0].rooms[0].look,tourData().floors[0].rooms[0].bright]'), [stand, look, .8])
            page.click('#undo')
            self.assertEqual(room(0, 'look'), [1500, 500])
            page.click('#redo')
            page.click('#r-stopBack')
            said('The tour stops in the middle of Living room, facing its far corner')
            self.assertEqual(page.evaluate('["stand" in plan.rooms[0],"look" in plan.rooms[0],tourData().floors[0].rooms[0].look]'), [False, False, [150, 150]])
            expect(page.locator('#r-stopBack')).to_have_count(0)
            # the camera of the picture: chosen for the room, or placed by hand
            page.click('#ra-picture')
            said('The camera of each picture is placed for you · Tick the box to place this one yourself')
            self.assertEqual(page.evaluate('[$("r-camOwn").checked,$("r-camHeight").placeholder,$("r-lens").placeholder,document.querySelectorAll("[data-handle=cam],[data-handle=aim]").length]'), [False, '1250', '24', 0])
            page.check('#r-camOwn')
            said('The camera stands where the tour stops · Drag it and the point it faces')
            self.assertEqual(page.evaluate('[plan.rooms[0].camera,document.querySelectorAll("[data-handle=cam],[data-handle=aim]").length]'), [{'at': [2525, 3000], 'look': [150, 150]}, 2])
            typed('#r-lens', '28')
            said('A 28 mm lens')
            typed('#r-lens', '60')
            said('Use a lens from 12 to 50 mm · A small number shows more of the room')
            typed('#r-camHeight', '100')
            said('Use a camera height from 300 to 3000 mm above the floor')
            typed('#r-camHeight', '1100')
            said('The camera is 1100 mm above the floor')
            dragged('cam', 80, 60)
            said('The picture of Living room is taken from here')
            camera = room(0, 'camera')
            self.assertTrue(camera['at'][0] > 2525 and camera['at'][1] > 3000, camera)
            self.assertEqual({**camera, 'at': 0}, {'at': 0, 'look': [150, 150], 'lens': 28, 'height': 1100})
            dragged('aim', 40, 40)
            said('The camera of Living room faces this point')
            page.uncheck('#r-camOwn')                       # the height and the lens stay
            said('The camera of Living room is placed for you')
            self.assertEqual(room(0, 'camera'), {'lens': 28, 'height': 1100})
            # a room that moves takes its marks along
            page.select_option('#objects', label='Bedroom')
            page.check('#r-camOwn')
            self.assertEqual(room(2, 'camera'), {'at': [5400, 5000], 'look': [7600, 3300]})
            page.click('#ra-shape')
            typed('#m-top', '2600')
            self.assertEqual(page.evaluate('[plan.rooms[2].stand,plan.rooms[2].look,plan.rooms[2].camera]'), [[5400, 5100], [7600, 3400], {'at': [5400, 5100], 'look': [7600, 3400]}])
            self.assertEqual(page.evaluate('[movedCamera({camera:{at:[1,2],look:[3,4],lens:20}},p=>[p[0]+10,p[1]+10]),movedCamera({camera:{lens:20}},p=>p)]'),
                             [{'camera': {'at': [11, 12], 'look': [13, 14], 'lens': 20}}, {}])    # and so when the whole plan moves
            # in Walk, what is on screen is kept
            page.click('#walk', timeout=30000)
            page.wait_for_function('!!view', timeout=30000)
            page.select_option('#jump', label='Bathroom')
            at, ahead = page.evaluate('[[Math.round(view.x),Math.round(view.y)],aheadOf(view)]')
            self.assertEqual(page.evaluate('[...$("viewFor").options].map(o=>o.text)'), ['Use this view…', 'As the tour’s stop in this room', 'For the picture of this room', 'As the start of the tour'])
            page.select_option('#viewFor', 'stand')
            said('The tour stops here in Bathroom, facing this way')
            page.select_option('#viewFor', 'camera')
            said('The picture of Bathroom is taken from here')
            page.select_option('#viewFor', 'start')
            said('The tour starts here, facing this way')
            self.assertEqual(page.evaluate('[plan.rooms[1].stand,plan.rooms[1].look,plan.rooms[1].camera,all.start,startOf(0),tourData().start,$("viewFor").value]'),
                             [at, ahead, {'at': at, 'look': ahead}, {'at': at, 'look': ahead}, {'at': at, 'look': ahead}, {'at': at, 'look': ahead}, ''])
            page.click('#undo')                             # the start as the plan had it
            self.assertEqual(page.evaluate('[all.start,startOf(0)]'), [{'at': [2000, 5300], 'look': [2000, 500]}] * 2)
            page.click('#redo')
            text, made = built('_starter')
            self.assertEqual(text.count('\nstart: '), 1)
            self.assertEqual([made.start, made.tour], [{'at': at, 'look': ahead}, ['Living room', 'Bathroom', 'Bedroom']])
            first, second, third = made.rooms
            self.assertEqual([first.label, first.label_height, first.brightness, first.camera, first.pin], ['LIVING ROOM', 220, .8, {'lens': 28, 'height': 1100}, [2525, 3000]])
            self.assertEqual([second.stand, second.look, second.camera], [at, ahead, {'at': at, 'look': ahead}])
            self.assertEqual([third.stand, third.look, third.camera], [[5400, 5100], [7600, 3400], {'at': [5400, 5100], 'look': [7600, 3400]}])
            # a room added by hand, and rooms deleted
            page.click('#plan')
            page.click('#addRoom')
            said('Drag Room 4 into place, size it with the handles and give it its name')
            self.assertEqual(page.evaluate('[plan.rooms.length,plan.rooms[3].name,all.tour.at(-1),selected,$("r-name").value,withinOutline(plan.rooms[3].rects[0])]'), [4, 'Room 4', 'Room 4', 'room-3-0', 'Room 4', True])
            self.assertEqual([r.name for r in built('_starter')[1].rooms], ['Living room', 'Bathroom', 'Bedroom', 'Room 4'])
            page.click('#undo')
            self.assertEqual(page.evaluate('[plan.rooms.length,all.tour.length]'), [3, 3])
            page.click('#redo')
            page.click('#r-delete')
            said('Room 4 is removed · What stands in it stays')
            self.assertEqual(page.evaluate('[plan.rooms.length,all.tour,selected]'), [3, ['Living room', 'Bathroom', 'Bedroom'], ''])
            page.evaluate('edit(()=>{plan.wall_finishes=[{room:"Bathroom",kind:"wallpaper",pattern:"leaves",color:"#b9c4b0"},{room:"Bedroom",kind:"slats",line:[5400,5950,7400,5950]}];})')
            page.select_option('#objects', label='Bathroom')
            page.click('#r-delete')
            said('Bathroom is removed with 1 wall finish · What stands in it stays')
            self.assertEqual(page.evaluate('[plan.rooms.map(r=>r.name),all.tour,plan.wall_finishes.map(f=>f.room),plan.items.length>0]'), [['Living room', 'Bedroom'], ['Living room', 'Bedroom'], ['Bedroom'], True])
            self.assertEqual([[r.name for r in built('_starter')[1].rooms], built('_starter')[1].tour], [['Living room', 'Bedroom']] * 2)
            page.select_option('#objects', label='Bedroom')
            page.click('#r-delete')
            page.select_option('#objects', label='Living room')
            page.click('#r-delete')
            said('A floor keeps one room · Change this one, or add another first')
            self.assertEqual(page.evaluate('[plan.rooms.map(r=>r.name),all.tour,plan.wall_finishes]'), [['Living room'], ['Living room'], []])
            self.assertEqual([r.name for r in built('_starter')[1].rooms], ['Living room'])
            page.close()
            # two floors: one tour through both, and it starts downstairs
            page = opened('reef-house')
            page.select_option('#objects', 'room-2-1')        # a room of three parts, chosen by its second: its marks are there to drag
            page.click('#ra-tour')
            self.assertEqual(page.evaluate('["stand","look"].map(k=>document.querySelectorAll("[data-handle="+k+"]").length)'), [1, 1])
            dragged('stand', -30, -20)
            said('The tour stops here in Hall')
            self.assertTrue(room(2, 'stand')[0] < 9900 and room(2, 'stand')[1] < 4300, room(2, 'stand'))
            page.keyboard.press('Escape')
            self.assertEqual(page.evaluate('[selected,layerHint()]'), ['', 'Select a room to set its stop in the tour'])
            page.click('#layer-objects')                      # the layer opens on the shape again
            page.click('#layer-rooms')
            page.select_option('#objects', label='Study')    # walls at an angle: all of it moves, and what it faces with it
            self.assertEqual(page.evaluate('$("ra-shape").getAttribute("aria-pressed")'), 'true')
            was = page.evaluate('["pin","stand","look"].map(k=>plan.rooms[4][k])')
            typed('#m-left', '300')
            self.assertEqual(page.evaluate('["pin","stand","look"].map(k=>plan.rooms[4][k])'), [[x + 100, y] for x, y in was])
            page.select_option('#floor', '1')
            page.select_option('#objects', label='Landing')
            page.click('#ra-tour')
            self.assertEqual(page.evaluate('[$("r-stop").value,$("r-stop").options.length]'), ['4', 10])
            page.select_option('#r-stop', '0')
            said('Landing is stop 1 of 9')
            self.assertEqual(page.evaluate('(()=>{view={x:5000,y:5000,yaw:0};const said=keepView("start");view=null;return [said,all.start,past.length];})()'),
                             ['The tour starts on Ground floor · Go there first', {'at': [9900, 4300], 'look': [6500, 5600]}, 3])
            page.select_option('#floor', '0')
            page.click('#walk', timeout=30000)                # a whole house takes a moment to draw
            page.wait_for_function('!!view', timeout=30000)
            page.select_option('#viewFor', 'start')
            said('The tour starts here, facing this way')
            start = page.evaluate('all.start')
            text, made = built('reef-house')
            self.assertEqual([text.count('\nstart: '), text.count('\ntour: '), made.start, made.tour[:3]], [1, 1, start, ['Landing', 'Hall', 'Living room']])
            self.assertEqual(errors, [])
            browser.close()

    def test_find_rooms_again(self):
        """Find rooms fits the rooms to walls that changed, and keeps their names and settings."""
        root = Path(__file__).resolve().parents[1]
        starter = root / 'projects/_starter/plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            def opened(path):
                editor.write(model.load(path), base / 'editor.html')
                page = browser.new_page(viewport={'width': 1440, 'height': 900})
                page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
                page.set_default_timeout(5000)
                expect(page.locator('#findRooms')).to_be_hidden()
                page.click('#layer-rooms')
                return page
            def rooms(page, change):
                page.evaluate('()=>{edit(()=>{' + change + '});}')
                page.click('#findRooms')
                page.click('#useRooms')
                draft = yaml.safe_load(page.evaluate('planYaml()'))
                model.parse(copy.deepcopy(draft), starter)  # it still builds
                return {r['name']: r for r in draft['rooms']}, draft
            page = opened(starter)
            before = page.evaluate('plan.rooms')
            page.click('#findRooms')
            page.click('#useRooms')                        # nothing to do, and nothing to undo
            expect(last_said(page)).to_have_text('The rooms already match the walls')
            self.assertEqual(page.evaluate('[plan.rooms,past.length]'), [before, 0])

            # The wall between the bathroom and the bedroom moves, and a closet with a door is built.
            closet = ("plan.walls[5]=[5000,2700,7850,2800];plan.walls.push([6500,2800,6600,4000],[6500,4000,7850,4100]);"
                      "plan.doors.push({at:[6500,3000,6600,3800],swing:'left',hinge:'top'});plan.items=[];plan.dimensions=[];")
            page.evaluate('()=>{edit(()=>{' + closet + '});}')
            original = page.evaluate('[planYaml(),past.length]')
            page.click('#findRooms')
            expect(page.locator('#roomMap text')).to_have_count(4)
            expect(page.locator('#roomCount')).to_contain_text('4 rooms')
            page.fill('#roomMinimum', '2')
            expect(page.locator('#roomMap text')).to_have_count(3)
            page.fill('#roomMinimum', '0')
            expect(page.locator('#useRooms')).to_be_disabled()
            page.fill('#roomMinimum', '1')
            page.fill('[aria-label="Room 4 name"]', 'Bedroom')
            expect(page.locator('#useRooms')).to_be_disabled()
            page.fill('[aria-label="Room 4 name"]', 'Closet')
            page.uncheck('[aria-label="Keep room 2"]')
            expect(page.locator('#roomNotice')).to_contain_text('Bathroom')
            page.click('#cancelRooms')
            self.assertEqual(page.evaluate('[planYaml(),past.length]'), original)
            page.click('#findRooms')
            page.fill('[aria-label="Room 4 name"]', 'Closet')
            page.uncheck('[aria-label="Keep room 2"]')
            page.fill('[aria-label="Room 3 name"]', 'Guest room')
            ids = page.evaluate('plan.rooms.map(r=>r.id)')
            page.click('#useRooms')
            self.assertEqual(page.evaluate('all.tour'), ['Living room', 'Guest room', 'Closet'])
            kept = page.evaluate('plan.rooms.map(r=>r.id)')
            self.assertEqual([kept[:2], kept[2] in ids], [[ids[0], ids[2]], False])       # with another name and shape, the same room
            page.click('#undo')
            self.assertEqual(page.evaluate('[planYaml(),past.length]'), original)
            page = opened(starter)
            found, draft = rooms(page, closet)
            expect(last_said(page)).to_have_text('Changed: Bathroom, Bedroom · New: Room 1')
            self.assertEqual(bare(found['Living room']), bare(before[0]))
            bath = found['Bathroom']
            self.assertEqual((bath['rects'], bath['size'], bath['floor']), ([[5000, 150, 7850, 2700]], [2850, '~2550'], 'tile'))
            self.assertEqual(sorted(map(tuple, found['Bedroom']['shape'])), [(5000, 2800), (5000, 5850), (6500, 2800), (6500, 4100), (7850, 4100), (7850, 5850)])
            self.assertEqual(found['Bedroom']['brightness'], 1.35)
            self.assertEqual(sorted(map(tuple, found['Room 1']['shape'])), [(6600, 2800), (6600, 4000), (7850, 2800), (7850, 4000)])
            self.assertEqual(draft['tour'], ['Living room', 'Bathroom', 'Bedroom', 'Room 1'])
            page.click('#undo')
            self.assertEqual(bare(page.evaluate('plan.rooms')), bare(before))

            page = opened(starter)                          # without the wall they still meet where it was
            found, _ = rooms(page, 'plan.walls.splice(5,1);plan.items=[];')
            self.assertEqual(found['Bathroom']['rects'], [[5000, 150, 7850, 2450]])
            self.assertEqual(found['Bedroom']['rects'], [[5000, 2450, 7850, 5850]])
            page = opened(starter)                          # glass without a door does not make a room
            page.evaluate("()=>{edit(()=>plan.partitions.push({line:[7000,150,7000,2400]}));}")
            page.click('#findRooms')
            expect(page.locator('#roomMap text')).to_have_count(3)
            page.select_option('#roomPartitions', 'include')
            expect(page.locator('#roomMap text')).to_have_count(4)
            page.select_option('#roomPartitions', 'ignore')
            expect(page.locator('#roomMap text')).to_have_count(3)
            page.click('#useRooms')
            expect(last_said(page)).to_have_text('The rooms already match the walls')

            page = opened(root / 'tests/projects/reef-house/plan.yaml')       # slanted walls, stairs and two floors
            page.click('#findRooms')
            page.click('#useRooms')
            expect(last_said(page)).to_have_text('The rooms already match the walls')
            page.evaluate("()=>{edit(()=>{const w=plan.walls.find(w=>w.path&&w.thickness===200);w.path=w.path.map(p=>p.map(v=>v-212));});}")
            page.click('#findRooms')
            page.click('#useRooms')
            expect(last_said(page)).to_have_text('Changed: Living room, Hall')
            living = page.evaluate("plan.rooms[0].shape")
            slope = [(p, q) for p, q in zip(living, living[1:] + living[:1]) if abs(p[0] - q[0]) > 2000 and abs(p[1] - q[1]) > 2000]
            self.assertEqual(len(slope), 1)                 # one straight side along the wall, not steps
            for x, y in slope[0]: self.assertAlmostEqual(x + y, 15434 - 141, delta=60)
            browser.close()

    def test_crooked_scan(self):
        root = Path(__file__).resolve().parents[1]
        sheet = Image.new('RGB', (1200, 1000), (250, 246, 236))            # yellowed paper, 10 mm to a pixel
        pen = ImageDraw.Draw(sheet)
        for wall in [(200, 300, 219, 799), (880, 300, 899, 799), (200, 300, 899, 319), (200, 780, 899, 799), (500, 300, 509, 549), (500, 640, 509, 799)]:
            pen.rectangle(wall, fill='black')
        pen.line((510, 550, 599, 550), fill='black', width=2)
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            editor.write(model.load(plans.of('lagoon-apartment')), base / 'editor.html')
            for tilt, kind in ((0, 'png'), (2, 'png'), (-3.5, 'jpg')):
                with self.subTest(tilt=tilt):
                    scan = sheet.rotate(-tilt, expand=True, fillcolor=(250, 246, 236), resample=Image.BICUBIC)
                    scan.save(base / f'scan.{kind}')
                    page = browser.new_page()
                    page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
                    page.set_default_timeout(5000)
                    page.click('#importFile')
                    page.set_input_files('#file', base / f'scan.{kind}')
                    expect(page.locator('#paper image')).to_be_visible()
                    page.fill('#known', str(scan.width * 10))
                    page.click('#detect')
                    expect(page.locator('#matchCount')).to_contain_text('5 walls · 1 door')
                    if tilt: expect(page.locator('#summary')).to_contain_text(f'turned by {abs(tilt):.1f}°')
                    else: expect(page.locator('#summary')).not_to_contain_text('turned')
                    page.click('#importNow')
                    with page.expect_download() as download:
                        page.click('#export')
                    draft = yaml.safe_load(download.value.path().read_text(encoding='utf-8'))
                    m = model.parse(draft, base / 'draft.yaml')
                    self.assertAlmostEqual(m.width, 7000, delta=40)
                    self.assertAlmostEqual(m.depth, 5000, delta=40)
                    self.assertTrue(all(isinstance(w, list) for w in ids.plain(draft)['walls']), draft['walls'])
                    self.assertAlmostEqual(draft['reference']['mm_per_px'], 10, delta=.05)
                    page.close()
            browser.close()

    def test_crooked_scan_keeps_its_scale(self):
        root = Path(__file__).resolve().parents[1]
        sheet = Image.new('RGB', (4400, 3300), 'white')                    # 2 mm to a pixel, close to the largest size allowed
        pen = ImageDraw.Draw(sheet)
        for wall in [(400, 400, 3999, 499), (400, 2800, 3999, 2899), (400, 400, 499, 2899), (3900, 400, 3999, 2899)]:
            pen.rectangle(wall, fill='black')
        scan = sheet.rotate(-2, fillcolor='white', resample=Image.BICUBIC).resize((4600, 3450))
        mm = 2 * 4400 / 4600
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            scan.save(base / 'scan.png')
            browser = launch(runtime)
            editor.write(model.load(plans.of('lagoon-apartment')), base / 'editor.html')
            for points in (False, True):
                with self.subTest(points=points):
                    page = browser.new_page()
                    page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
                    page.click('#importFile')
                    page.set_input_files('#file', base / 'scan.png')
                    expect(page.locator('#paper image')).to_be_visible()
                    if points:
                        page.evaluate('calibration=[[1000,1000],[2000,1000]];previewImport()')
                    page.fill('#known', str(mm * (1000 if points else 4600)))
                    page.click('#detect')
                    expect(page.locator('#matchCount')).to_contain_text('4 walls')
                    expect(page.locator('#summary')).to_contain_text('turned by 2.0°')
                    expect(page.locator('#detect')).to_be_enabled()
                    page.click('#importNow')
                    with page.expect_download() as download:
                        page.click('#export')
                    m = model.parse(yaml.safe_load(download.value.path().read_text(encoding='utf-8')), base / 'draft.yaml')
                    self.assertAlmostEqual(m.width, 7200, delta=25)
                    self.assertAlmostEqual(m.depth, 5000, delta=25)
                    page.close()
            browser.close()

    def test_image_becomes_a_building(self):
        root = Path(__file__).resolve().parents[1]
        light = Image.new('RGB', (1200, 1000), 'white')    # 10 mm to a pixel: a house of 7 x 5 m with a wide margin
        pen = ImageDraw.Draw(light)
        for wall in [(200, 300, 219, 799), (880, 300, 899, 799), (200, 300, 899, 319), (200, 780, 899, 799), (500, 300, 509, 549), (500, 640, 509, 799)]:
            pen.rectangle(wall, fill='black')
        pen.line((510, 550, 599, 550), fill='black', width=2)
        pen.line((950, 100, 1150, 100), fill='black')
        dark = ImageOps.invert(light).point(lambda v: 35 + v * 200 // 255)
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            light.save(base / 'light.png')
            dark.save(base / 'dark.png')
            browser = launch(runtime)

            def opened(project):
                editor.write(model.load(plans.of(project)), base / 'editor.html')
                page = browser.new_page()
                page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
                page.set_default_timeout(5000)
                return page

            def choose(page, image):
                page.click('#importFile')
                page.set_input_files('#file', base / image)
                expect(page.locator('#paper image')).to_be_visible()
                page.fill('#known', '12000')

            def export(page):
                with page.expect_download() as download:
                    page.click('#export')
                return ids.plain(yaml.safe_load(download.value.path().read_text(encoding='utf-8')))   # each import makes its own ids

            found = []
            for image in ('light.png', 'dark.png'):
                with self.subTest(image=image):
                    page = opened('lagoon-apartment')
                    choose(page, image)
                    page.click('#detect')
                    expect(page.locator('#matchCount')).to_contain_text('5 walls · 1 door')
                    expect(page.locator('#summary')).to_contain_text('7000 × 5000 mm')
                    page.click('#importNow')
                    draft = export(page)
                    self.assertEqual(draft['outline'], [[0, 0], [7000, 0], [7000, 5000], [0, 5000]])
                    self.assertEqual(draft['reference']['origin_px'], [200, 300])
                    self.assertAlmostEqual(model.parse(draft, base / 'draft.yaml').gross, 35)
                    found.append([draft['walls'], draft['doors']])
                    page.close()
            self.assertEqual(*found)

            page = opened('lagoon-apartment')              # onto a floor it fits on, then onto one that is too small
            before = export(page)
            choose(page, 'light.png')
            page.click('#detect')
            page.select_option('#destination', 'current')
            expect(page.locator('#offsetX')).to_have_value('-2000')
            page.click('#importNow')
            expect(page.locator('#importDialog')).to_be_hidden()
            after = export(page)
            self.assertEqual(len(after['walls']), len(before['walls']) + 5)
            self.assertEqual(after['reference']['origin_px'], [200, 300])
            page.click('#undo')
            self.assertEqual(export(page), before)
            choose(page, 'light.png')
            page.click('#detect')
            page.select_option('#destination', 'current')
            page.fill('#offsetX', '7000')
            page.click('#importNow')
            expect(page.locator('#importError')).to_contain_text('extend 1000 mm past this floor')
            expect(page.locator('#offsetX')).to_have_value('7000')
            page.click('#cancelImport')

            choose(page, 'light.png')                      # traced by hand, then cut to the walls
            page.click('#importNow')
            expect(page.locator('#fitPlan')).to_be_hidden()
            page.evaluate('''() => edit(() => {
                plan.walls.push([2000, 3000, 9000, 3200], [2000, 3000, 2200, 8000], {path: [[8900, 3100], [5000, 7900]], thickness: 200});
                plan.windows = [{at: [2000, 4000, 2200, 5000]}];
                plan.doors = [{line: [7600, 4700, 7000, 5438], swing: 'left', hinge: 'top'}];
                plan.items = [{type: 'plant', at: [3000, 4000]}];
                plan.dimensions = [{across: [2000, 9000], line: 2500, mm: 7000}, {down: [3000, 8000], line: 1500, mm: 5000}, {between: [2000, 3000, 5000, 7000], mm: 5000}];
            })''')
            whole = export(page)
            page.click('#fitPlan')
            draft = export(page)
            self.assertEqual(draft['outline'], [[0, 0], [7000, 0], [7000, 5000], [0, 5000]])
            self.assertEqual(draft['walls'], [[0, 0, 7000, 200], [0, 0, 200, 5000], dict(path=[[6900, 100], [3000, 4900]], thickness=200)])
            self.assertEqual([draft['windows'][0]['at'], draft['doors'][0]['line'], draft['items'][0]['at']], [[0, 1000, 200, 2000], [5600, 1700, 5000, 2438], [1000, 1000]])
            self.assertEqual([draft['dimensions'][0]['across'], draft['dimensions'][0]['line'], draft['dimensions'][1]['down'], draft['dimensions'][1]['line'], draft['dimensions'][2]['between']],
                             [[0, 7000], -500, [0, 5000], -500, [0, 0, 3000, 4000]])
            self.assertEqual(draft['rooms'][0]['rects'], [[0, 0, 7000, 5000]])
            self.assertEqual(draft['reference']['origin_px'], [200, 300])
            model.parse(draft, base / 'draft.yaml')
            page.click('#undo')
            self.assertEqual(export(page), whole)
            browser.close()

    def test_editor(self):
        root = Path(__file__).resolve().parents[1]
        src = root / 'projects/_starter/plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(src), html)
            browser = launch(runtime, drawn=True)
            for width, height in [(1280, 800), (390, 844), (844, 390), (320, 568)]:
                with self.subTest(width=width):
                    phone = width < 1000
                    page = browser.new_page(viewport=dict(width=width, height=height),
                                            has_touch=phone, is_mobile=phone)
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.set_content(html.read_text(encoding='utf-8'))
                    click = page.tap if phone else page.click
                    page.set_default_timeout(5000)
                    sofa = page.locator('[data-id="items-0"] path').first
                    expect(sofa).to_be_visible()
                    box = sofa.bounding_box()
                    x, y = box['x'] + box['width']/2, box['y'] + box['height']/2
                    if phone:
                        page.touchscreen.tap(x, y)
                    else:
                        page.mouse.move(x, y)
                        page.mouse.down()
                        page.mouse.move(x+30, y, steps=4)
                        expect(page.locator('#x')).not_to_have_value('300')
                        page.keyboard.press('Escape')
                        page.mouse.up()
                    expect(page.locator('#x')).to_have_value('300')
                    self.assertTrue(page.evaluate('''() => document.documentElement.scrollWidth <= innerWidth
                        && document.documentElement.scrollHeight <= innerHeight
                        && document.querySelector('aside').scrollWidth <= document.querySelector('aside').clientWidth
                        && document.querySelector('#stage').clientHeight > 120'''))
                    page.fill('#x', '350')
                    click('#rotate')
                    expect(page.locator('#w')).to_have_value('2000')
                    click('#undo')
                    expect(page.locator('#x')).to_have_value('350')
                    click('#redo')
                    expect(page.locator('#w')).to_have_value('2000')
                    click('#undo')
                    click('#preview', timeout=30000)       # the first 3D view takes seconds without a graphics card
                    expect(page.locator('#model')).to_be_visible()
                    click('#walk')
                    expect(page.locator('#model')).to_be_visible()
                    expect(page.locator('#drawing')).to_be_visible()
                    expect(page.locator('#walker')).to_have_attribute('visibility', 'visible')
                    page.select_option('#jump', '1')
                    expect(page.locator('#location')).to_have_text('Bathroom')
                    click('#layer-rooms')
                    expect(page.locator('#walk')).to_have_attribute('aria-pressed', 'true')
                    page.select_option('#objects', 'room-0-0')
                    page.fill('#m-width', '4650')
                    page.locator('#m-width').blur()
                    expect(page.locator('#selection')).to_contain_text('4650')
                    click('#layer-dimensions')
                    page.select_option('#objects', 'dim-1')
                    page.fill('#m-length', '4650')
                    page.locator('#m-length').blur()
                    expect(page.locator('#m-end')).to_have_value('4800')
                    expect(page.locator('#model')).to_be_visible()
                    click('#plan')
                    expect(page.locator('#model')).to_be_hidden()
                    with page.expect_download() as download:
                        export(page, click)
                    draft = yaml.safe_load(download.value.path().read_text(encoding='utf-8'))
                    self.assertEqual(draft['items'][0]['at'], [350, 600, 1250, 2600])
                    self.assertEqual(draft['rooms'][0]['size'], [4650, '~5700'])
                    self.assertEqual(draft['dimensions'][1]['mm'], 4650)
                    model.parse(draft, src)
                    self.assertEqual(errors, [])
                    page.close()
            browser.close()

    def test_auto_furnish(self):
        root = Path(__file__).resolve().parents[1]
        src = root / 'tests/projects/reef-house/plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(src), html)
            browser = launch(runtime, drawn=True)
            for width, height in [(1280, 800), (390, 844), (844, 390)]:
                with self.subTest(width=width):
                    page = browser.new_page(viewport=dict(width=width, height=height), has_touch=width < 1000, is_mobile=width < 1000)
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.set_content(html.read_text(encoding='utf-8'))
                    page.set_default_timeout(8000)
                    page.evaluate('plan.items=[]')
                    page.click('#browseFurniture') if not page.locator('#autoFurnish').is_visible() else None
                    page.click('#autoFurnish')
                    dialog = page.locator('#furnishDialog')
                    box = dialog.bounding_box()
                    self.assertTrue(box['x'] >= 0 and box['y'] >= 0 and box['x'] + box['width'] <= width and box['y'] + box['height'] <= height)
                    self.assertTrue(dialog.evaluate('d=>d.scrollWidth<=d.clientWidth'))
                    page.select_option('#furnishRoom', label=page.evaluate('plan.rooms[0].name'))
                    page.select_option('#furnishUse', 'Lounge')
                    expect(page.locator('#furnishSummary')).to_contain_text('Option 1 of')
                    first = page.locator('#furnishPlan').inner_html()
                    page.click('#nextLayout')
                    self.assertNotEqual(page.locator('#furnishPlan').inner_html(), first)
                    page.click('#applyLayout')
                    expect(dialog).to_be_hidden()
                    count = page.evaluate('plan.items.length')
                    self.assertGreater(count, 0)
                    page.click('#undo')
                    self.assertEqual(page.evaluate('(plan.items||[]).length'), 0)
                    page.click('#redo')
                    self.assertEqual(page.evaluate('plan.items.length'), count)
                    self.assertEqual(errors, [])
                    page.close()
            browser.close()

    def test_nothing_is_lost_with_the_last_note_a_moved_wall_or_another_floor(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            browser = launch(runtime)

            def opened(raw):
                source, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
                source.write_text(yaml.safe_dump(raw, sort_keys=False), encoding='utf-8')
                editor.write(model.load(source), html)
                page = browser.new_page(viewport=dict(width=1300, height=900))
                page.on('dialog', lambda dialog: dialog.accept())
                page.set_content(html.read_text(encoding='utf-8'))
                page.set_default_timeout(8000)
                return page

            built = lambda page: model.parse(yaml.safe_load(page.evaluate('yaml()')), Path(folder) / 'plan.yaml')
            read = lambda name: yaml.safe_load((root / name).read_text(encoding='utf-8'))
            finishes = lambda m: [round(sum(math.dist(r[:2], r[2:4]) for r in f.runs)) for f in m.wall_finishes]

            # the last note goes from the text that is saved, on a plan and on one of its floors
            starter = read('projects/_starter/plan.yaml')
            note, house = [dict(at=[1000, 1000], text='A note')], read('tests/projects/reef-house/plan.yaml')
            house['floors'][0]['labels'] = note
            for raw in (dict(starter, labels=note), house):
                page = opened(raw)
                self.assertIn('A note', page.evaluate('yaml()'))
                page.click('#layer-dimensions')
                page.evaluate("selected=entries().find(o=>o.note).id;refresh()")
                page.click('#remove')
                self.assertTrue(page.evaluate('unsaved()'))
                self.assertNotIn('A note', page.evaluate('yaml()'))
                built(page)
                page.click('#undo')
                self.assertIn('A note', page.evaluate('yaml()'))
                page.close()

            # finishes go with their walls: every edge out and in, a corner, the whole plan moved and scaled
            raw = read('examples/wall-finishes.yaml')
            page = opened(raw)
            before = finishes(built(page))
            page.click('#layer-outline')
            for edge in range(4):
                for by in (500, -300):
                    with self.subTest(edge=edge, by=by):
                        page.evaluate("""([i,by])=>{selected='edge-'+i;const o=current(),v=o.edge[0][0]===o.edge[1][0];editOutline(()=>shiftOutline(o,v?by:0,v?0:by));}""", [edge, by])
                        m = built(page)
                        self.assertEqual((len(finishes(m)), min(finishes(m)) > 0, [w for w in m.warnings if 'finish' in w]), (8, True, []))
                        page.click('#undo')
                        self.assertEqual(finishes(built(page)), before)
            page.evaluate("selected='corner-1';editOutline(()=>shiftOutline(current(),600,0))")
            self.assertEqual([w for w in built(page).warnings if 'finish' in w], [])
            page.click('#undo')
            line = page.evaluate('plan.wall_finishes[0].line')
            self.assertEqual(page.evaluate('movedPlan(plan,500,200).wall_finishes[0].line'), [line[0] + 500, line[1] + 200, line[2] + 500, line[3] + 200])
            self.assertEqual(page.evaluate('scaledPlan(plan,2).wall_finishes[0].line'), [v * 2 for v in line])

            # a copy of the floor has them in its own rooms
            page.evaluate('addLevel(true)')
            top = built(page).floors[1]
            self.assertEqual((finishes(top), [w for w in top.warnings if 'finish' in w]), (before, []))
            page.close()

            # a wall that is deleted does not pass its finish on to the next one in the list
            page = opened(dict(name='Walls', outline=[[0, 0], [8200, 0], [8200, 5000], [0, 5000]], rooms=[dict(name='Lounge', rects=[[100, 100, 8100, 4900]])],
                               walls=[[2000, 1500, 2100, 3000], [0, 0, 100, 5000], [100, 0, 4100, 100], [4100, 0, 8100, 100], [8100, 0, 8200, 5000], [0, 4900, 8200, 5000]],
                               wall_finishes=[dict(room='Lounge', line=[500, 100, 3500, 100], kind='paint', color='#884422')]))
            page.select_option('#objects', 'walls-0')
            page.click('#remove')
            self.assertEqual(page.evaluate('[plan.walls.length,plan.wall_finishes[0].line]'), [5, [500, 100, 3500, 100]])
            page.evaluate("edit(()=>{plan.walls[1]=keepWallId(plan.walls[1],[100,0,4100,200]);})")                      # a thicker wall still takes it along
            self.assertEqual(page.evaluate('plan.wall_finishes[0].line'), [500, 200, 3500, 200])
            page.close()

            # a floor over a room with no space for it is refused, and without the floor above a room is not open to it
            page = opened(starter)
            page.evaluate('showLevels(true)')
            for ceiling, said in (('sky', 'open to the sky'), (4500, 'reach into the new floor')):
                page.evaluate('c=>edit(()=>{plan.rooms[0].ceiling=c;})', ceiling)
                page.click('#addLevel')
                expect(page.locator('#floorNote')).to_contain_text(said)
                self.assertEqual(page.evaluate('models.length'), 1)
                built(page)
                page.click('#undo')
            page.click('#addLevel')
            page.evaluate("floor=0;show();edit(()=>{plan.rooms[0].ceiling='open';});floor=1;show()")
            page.click('#removeLevel'); page.click('#askYes')
            self.assertEqual(page.evaluate('models.length'), 1)
            built(page)
            browser.close()

    def test_a_corner_of_a_room_is_undone_and_saved_like_any_change(self):
        # Its left and top stay, so only the shape tells that something moved
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(Path(__file__).resolve().parents[1] / 'tests/projects/reef-house/plan.yaml'), html)
            browser = launch(runtime)
            page = browser.new_page(viewport=dict(width=1300, height=900))
            page.set_content(html.read_text(encoding='utf-8'))
            page.set_default_timeout(8000)
            page.click('#layer-rooms')
            page.select_option('#objects', 'room-0-0')
            shape = page.evaluate('plan.rooms[0].shape')
            box = page.locator('[data-handle="c1"]').bounding_box()
            x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x - 20, y)
            page.mouse.move(x - 40, y)
            page.mouse.up()
            moved = page.evaluate('plan.rooms[0].shape')
            self.assertEqual(moved[:1] + moved[2:], shape[:1] + shape[2:])
            self.assertLess(moved[1][0], shape[1][0])
            self.assertTrue(page.evaluate('unsaved()'))
            page.click('#undo')
            self.assertEqual(page.evaluate('plan.rooms[0].shape'), shape)
            self.assertFalse(page.evaluate('unsaved()'))
            page.click('#redo')
            self.assertEqual(page.evaluate('plan.rooms[0].shape'), moved)
            browser.close()

    def test_floors_and_angles(self):
        root = Path(__file__).resolve().parents[1]
        src = root / 'tests/projects/reef-house/plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(src), html)
            browser = launch(runtime, drawn=True)
            for width, height in [(1280, 800), (390, 844), (844, 390), (320, 568)]:
                with self.subTest(width=width):
                    page = browser.new_page(viewport=dict(width=width, height=height), has_touch=width < 1000, is_mobile=width < 1000)
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.set_content(html.read_text(encoding='utf-8'))
                    page.set_default_timeout(8000)
                    fits = '''() => document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight
                        && document.querySelector('#stage').clientHeight > 120'''
                    self.assertTrue(page.evaluate(fits))
                    page.select_option('#floor', '1')
                    page.click('#walk')
                    page.select_option('#jump', label='Main bedroom')
                    expect(page.locator('#location')).to_have_text('Main bedroom')
                    self.assertTrue(page.evaluate(fits))
                    page.select_option('#floor', '0')
                    expect(page.locator('#walker')).to_have_attribute('visibility', 'visible')
                    page.select_option('#jump', label='Study')
                    expect(page.locator('#location')).to_have_text('Study')
                    page.click('#layer-rooms')
                    page.select_option('#objects', label='Study')
                    expect(page.locator('[data-handle="c4"]')).to_have_count(1)
                    page.fill('#m-left', '210')
                    page.locator('#m-left').blur()
                    page.click('#plan')
                    with page.expect_download() as download:
                        export(page)
                    draft = yaml.safe_load(download.value.path().read_text(encoding='utf-8'))
                    self.assertEqual(draft['floors'][0]['rooms'][4]['shape'][0], [210, 5600])
                    page.select_option('#floor', '1')
                    page.click('#layer-objects')
                    page.select_option('#objects', 'doors-0')
                    page.select_option('#opens', 'wall')
                    page.click('#side')
                    page.click('#end')
                    page.click('#walk')
                    with page.expect_download() as download:
                        export(page)
                    draft = yaml.safe_load(download.value.path().read_text(encoding='utf-8'))
                    self.assertEqual({k: draft['floors'][1]['doors'][0][k] for k in ('swing', 'hinge', 'slide')}, dict(swing='down', hinge='left', slide='wall'))
                    model.parse(draft, src)
                    self.assertEqual(errors, [])
                    page.close()
            browser.close()

    def test_ids_of_furniture_and_rooms(self):
        """The tools that put new furniture in the place of old, or change a room, leave the ids where they were. Neither tour knows of them."""
        root = Path(__file__).resolve().parents[1]
        raw = model.read_yaml((root / 'examples/tv-wall.yaml').read_text(encoding='utf-8'))
        for k in ('wall_finishes', 'fittings'): raw.pop(k)
        raw['items'] = [dict(type='sofa', at=[1900, 3100, 4100, 4000], face='up'), dict(type='chair', model='dining_chair', at=[3000, 2300], face='down')]
        raw['partitions'] = [dict(line=[400, 4200, 1400, 4200])]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            source, html = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            source.write_text(json.dumps(raw), encoding='utf-8')
            editor.write(model.load(source), html)
            page, errors = launch(runtime).new_page(viewport=dict(width=1280, height=1000)), []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_default_timeout(15000)
            page.set_content(html.read_text(encoding='utf-8'))
            pieces = lambda: page.evaluate("plan.items.map(o=>[o.id,o.type])")
            choose = lambda i: page.evaluate("i=>{selected='items-'+i;picked=[];refresh();}", i)
            (sofa, _), (chair, _) = pieces()

            page.click('#tvNew'); page.click('#tvApply')                 # seven pieces, the five new ones with ids of their own
            wall = pieces()[2:]
            self.assertEqual([t for _, t in wall], ['cabinet', 'box', 'wall_light', 'wall_light', 'decor', 'decor'])
            self.assertEqual(len({n for n, _ in pieces()}), 8)
            page.click('#tvNew'); page.fill('#tv-width', '5000'); page.click('#tvApply')
            self.assertEqual(pieces()[2:], wall)                         # made anew in another size: the same pieces
            page.click('#tvNew'); page.uncheck('#tv-lights'); page.click('#tvApply')
            self.assertEqual(pieces()[2:], [q for q in wall if q[1] != 'wall_light'])

            page.evaluate("()=>{selected='items-1';picked=[];refresh();}"); page.click('#swapPiece')
            other = page.evaluate("[...$('catalogList').children].filter(t=>!t.hidden).map(t=>t.children[0].dataset.model).find(n=>library[n]&&furnitureTypes[n]==='chair'&&n!=='dining_chair')")
            page.evaluate('n=>swapTo(n)', other)
            self.assertEqual(page.evaluate('[plan.items[1].model,plan.items[1].id]'), [other, chair])
            page.keyboard.press('Escape')

            choose(0); page.locator('#stage').focus(); page.keyboard.press('Control+d')
            self.assertEqual(pieces()[0][0], sofa); self.assertNotIn(pieces()[-1][0], [n for n, _ in pieces()[:-1]])
            page.keyboard.press('r'); self.assertEqual(len({n for n, _ in pieces()}), len(pieces()))
            page.keyboard.press('Control+z')

            text = page.evaluate('yaml()'); source.write_text(text, encoding='utf-8')
            built, saved = model.load(source), yaml.safe_load(text)
            self.assertEqual([w for w in built.warnings if 'id of' in w], [])
            names = [o['id'] for kind in ids.KINDS for o in saved.get(kind) or []]
            web.write(built, Path(folder) / 'tour.html')
            for tour in ((Path(folder) / 'tour.html').read_text(encoding='utf-8'), page.evaluate('offlineTour()')):
                self.assertEqual([n for n in names if n in tour], [])
            self.assertEqual(errors, [])

    def test_ids_stay(self):
        """A plan without ids gets them as it opens. Each stays with its wall, door or window through reordering, moving, undo and redo, saving and opening again, and a copy gets its own."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            def opened(source):
                editor.write(model.load(source), base / 'editor.html')
                page = browser.new_page(viewport={'width': 1440, 'height': 900})
                page.errors = []
                page.on('pageerror', lambda e: page.errors.append(str(e)))
                page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
                page.set_default_timeout(5000)
                return page
            page = opened(root / 'projects/_starter/plan.yaml')    # an older plan: no ids, no schema
            spot = lambda x, y: page.evaluate('([x,y])=>{const p=new DOMPoint(x,y).matrixTransform(drawing.getScreenCTM());return [p.x,p.y]}', [x, y])
            names = lambda: page.evaluate('Object.fromEntries(ID_KINDS.map(kind=>[kind,(plan[kind]||[]).map(o=>o.id)]))')
            where = lambda name: page.evaluate('id=>(o=>o&&[o.key+"-"+o.i,[...(Array.isArray(o.obj)?o.obj:o.obj.at)]])(withId(id))', name)
            def pull(a, b):
                page.mouse.move(*spot(*a))
                page.mouse.down()
                for k in range(1, 6): page.mouse.move(*spot(a[0] + (b[0] - a[0]) * k / 5, a[1] + (b[1] - a[1]) * k / 5))
                page.mouse.up()
            first = names()
            everything = sum(first.values(), [])
            self.assertEqual([len(first[kind]) for kind in ids.KINDS[:3]], [6, 3, 4])
            self.assertEqual(set(first), set(ids.KINDS)); self.assertEqual([kind for kind in first if first[kind]], ['walls', 'doors', 'windows', 'partitions', 'items', 'rooms', 'columns', 'dimensions'])     # what this plan has; the tour places its lights itself
            self.assertEqual(len(set(everything)), len(everything))
            for name in everything: self.assertRegex(name, r'^(wall|door|window|partition|item|room|column|dimension)-[a-z0-9]{6}$')
            self.assertFalse(page.evaluate('unsavedWork()'))          # nothing to save yet: the file is touched when the user saves
            wall, door, other = first['walls'][4], first['doors'][0], first['doors'][1]

            page.evaluate('edit(()=>{plan.walls.reverse();})')        # the list in another order: the handle of the wall changes, its id does not
            turned = names()
            self.assertEqual(turned['walls'], first['walls'][::-1])
            self.assertEqual(where(wall), ['walls-1', [4900, 150, 5000, 5850]])

            pull((4950, 5000), (4650, 5000))                          # the wall goes left, and takes its two doors along
            self.assertEqual(where(wall), ['walls-1', [4600, 150, 4700, 5850]])
            self.assertEqual(where(door), ['doors-0', [4600, 1200, 4700, 2000]])
            pull((4650, 1550), (4650, 1950))                          # the door goes down the wall
            self.assertEqual(where(door), ['doors-0', [4600, 1600, 4700, 2400]])
            self.assertEqual(names(), turned)
            steps = page.evaluate('past.length')
            self.assertEqual(steps, 3)
            for _ in range(steps): page.keyboard.press('Control+z')
            self.assertEqual(names(), first)
            self.assertEqual([where(wall), where(door)], [['walls-4', [4900, 150, 5000, 5850]], ['doors-0', [4900, 1200, 5000, 2000]]])
            for _ in range(steps): page.keyboard.press('Control+Shift+z')
            self.assertEqual(names(), turned)
            self.assertEqual([where(wall), where(door)], [['walls-1', [4600, 150, 4700, 5850]], ['doors-0', [4600, 1600, 4700, 2400]]])

            page.evaluate('id=>{selected=`doors-${withId(id).i}`;refresh();}', other)
            page.keyboard.press('Control+d')                           # a copy is another door
            copied = names()
            self.assertEqual(copied['doors'][:3], turned['doors'])
            self.assertRegex(copied['doors'][3], r'^door-[a-z0-9]{6}$')
            self.assertNotIn(copied['doors'][3], everything)
            page.keyboard.press('Control+z')
            page.evaluate('selected="walls-0";refresh()')
            page.keyboard.press('Delete')                              # the first wall of the list goes: each of the others moves up a place
            left = names()
            self.assertEqual(left['walls'], turned['walls'][1:])
            self.assertEqual(where(wall)[0], 'walls-0')
            self.assertIsNone(where(turned['walls'][0]))

            text = page.evaluate('yaml()')
            saved = yaml.safe_load(text)
            self.assertEqual(saved['schema'], ids.SCHEMA)
            self.assertEqual({kind: [o['id'] for o in saved.get(kind, [])] for kind in ids.KINDS}, left)
            self.assertEqual(saved['walls'][0], dict(at=[4600, 150, 4700, 5850], id=wall))
            self.assertEqual(page.errors, [])
            page.close()

            (base / 'plan.yaml').write_text(text, encoding='utf-8')
            page = opened(base / 'plan.yaml')                          # saved and opened again: who they were, and nothing to save
            self.assertEqual(names(), left)
            self.assertFalse(page.evaluate('unsavedWork()'))
            self.assertEqual(yaml.safe_load(page.evaluate('yaml()')), saved)
            page.evaluate('id=>{selected=`doors-${withId(id).i}`;refresh();}', door)
            page.keyboard.press('ArrowDown')
            self.assertTrue(page.evaluate('unsavedWork()'))
            self.assertEqual(names(), left)
            later = yaml.safe_load(page.evaluate('yaml()'))
            self.assertEqual([o['id'] for o in later['doors']], left['doors'])
            self.assertEqual(page.errors, [])

            built = model.parse(later, base / 'plan.yaml')              # and the tour is made of it as of any plan
            self.assertEqual([w for w in built.warnings if 'id' in w.split()], [])
            web.write(built, base / 'tour.html')
            self.assertNotIn(wall, (base / 'tour.html').read_text(encoding='utf-8'))
            browser.close()

    def model_page(self, runtime, folder, plan):
        """The editor in its 3D model, with functions that find a place of the model on the screen and drag there."""
        html, errors = Path(folder) / 'editor.html', []
        editor.write(model.load(plan), html)
        page = launch(runtime).new_page(viewport=dict(width=1440, height=900))
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.set_content(html.read_text(encoding='utf-8'))
        page.set_default_timeout(15000)
        page.click('#preview')
        spot = lambda *p: page.evaluate("""([x,y,z=0])=>{const r=canvas.getBoundingClientRect(),c=cutawayCamera(r.width/r.height);c.updateMatrixWorld();
            const q=new THREE.Vector3(x/1000,z/1000,y/1000).project(c);return [r.left+(1+q.x)*r.width/2,r.top+(1-q.y)*r.height/2];}""", list(p))

        def drag(a, b, up=True):
            page.mouse.move(*a); page.mouse.down()
            page.mouse.move((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); page.mouse.move(*b)
            if up: page.mouse.up()
        return page, spot, drag, errors

    WALLS_3D = '''name: Walls
ceiling: 2700
outline: [[0,0],[8000,0],[8000,6000],[0,6000]]
walls:
  - [0,0,8000,150]
  - [4000,150,4100,3000]
  - {path: [[1000,3500],[2500,3500],[2500,5000]], thickness: 100}
  - {path: [[5000,4500],[7000,4500]], thickness: 100, bow: 500}
doors: [{at: [4000,1000,4100,1900], swing: right, hinge: top}]
partitions: [{line: [5000,3200,7000,3200], gaps: [[5600,6400]]}]
rooms: [{name: Hall, rects: [[0,150,4000,6000]]}]
items: [{type: rug, at: [500,500,1500,1500]}]
'''

    def test_walls_in_3d(self):
        """In the 3D model a wall and a partition are selected, moved with their doors, and changed by their handles."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            plan = Path(folder) / 'plan.yaml'; plan.write_text(self.WALLS_3D, encoding='utf-8')
            page, spot, drag, errors = self.model_page(runtime, folder, plan)
            text, chosen = lambda: page.evaluate('yaml()'), lambda: page.evaluate('selected')
            handle = lambda key: page.evaluate("k=>{const r=document.querySelector(`#modelInk [data-handle=${k}]`).getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];}", key)
            keys = lambda: page.locator('#modelInk [data-handle]').evaluate_all('q=>q.map(c=>c.dataset.handle)')
            by = lambda key, dx, dy: (lambda a, o, p: (a, [a[0] + p[0] - o[0], a[1] + p[1] - o[1]]))(handle(key), spot(0, 0), spot(dx, dy))
            first = text()
            for id, place, has in [('walls-1', (4050, 2500, 1050), ['n', 's']), ('walls-2', (1700, 3500, 1050), ['p0', 'p1', 'p2']), ('walls-3', (6000, 5000, 1050), ['p0', 'p1', 'bow']),
                                   ('partitions-0', (5300, 3200, 1500), ['g0a', 'g0b', 'p0', 'p1']), ('doors-0', (4050, 1450, 3), []), ('', (1000, 5500, 0), [])]:
                with self.subTest(id=id):
                    page.mouse.click(*spot(*place)); self.assertEqual((chosen(), keys()), (id, has))
            self.assertEqual(text(), first)

            page.uncheck('#magnet')
            turned = page.evaluate('angle')
            drag(spot(4050, 2500, 1050), spot(4550, 2500, 1050))         # not selected yet: the model turns
            self.assertNotEqual(page.evaluate('angle'), turned); self.assertEqual(text(), first)
            page.evaluate('v=>{angle=v;paint();}', turned)
            page.mouse.click(*spot(4050, 2500, 1050))
            expect(page.locator('#hint')).to_contain_text('drag a handle to change its shape')
            drag(spot(4050, 2500, 1050), spot(4350, 2500, 1050))         # the door in it goes along
            self.assertEqual(page.evaluate('[[...plan.walls[1]],plan.doors[0].at]'), [[4300, 150, 4400, 3000], [4300, 1000, 4400, 1900]])
            page.click('#undo'); self.assertEqual(text(), first); self.assertTrue(page.evaluate('modelView()'))
            drag(*by('s', 0, -500)); self.assertEqual(page.evaluate('[...plan.walls[1]]'), [4000, 150, 4100, 2500])
            expect(page.locator('#hint')).to_be_visible(); page.click('#undo'); self.assertEqual(text(), first)
            a, b = by('s', 0, -500); drag(a, b, up=False)
            expect(page.locator('#hint')).to_contain_text('2350 mm long')
            page.keyboard.press('Escape'); page.mouse.up(); self.assertEqual(text(), first)
            page.mouse.click(*spot(1700, 3500, 1050)); drag(*by('p1', 300, 200))
            self.assertEqual(page.evaluate('plan.walls[2].path'), [[1000, 3500], [2800, 3700], [2500, 5000]]); page.click('#undo')
            page.mouse.click(*spot(6000, 5000, 1050)); drag(*by('bow', 0, 200))
            self.assertEqual(page.evaluate('plan.walls[3].bow'), 700); page.click('#undo')
            page.mouse.click(*spot(5300, 3200, 1500)); drag(*by('g0b', 300, 0))
            self.assertEqual(page.evaluate('plan.partitions[0].gaps'), [[5600, 6700]]); page.click('#undo')
            self.assertEqual(text(), first)

            page.check('#magnet')                                        # the end joins the wall it comes near
            page.mouse.click(*spot(1700, 3500, 1050)); drag(*by('p0', 900, -3400))
            expect(page.locator('#hint')).to_contain_text('Drag'); self.assertEqual(page.evaluate('plan.walls[2].path[0][1]'), 75); page.click('#undo')
            page.evaluate("setHold('structure','lock')")                     # clicks pass over what is locked
            page.mouse.click(*spot(4050, 2500, 1050)); self.assertEqual(chosen(), '')
            self.assertEqual(text(), first); self.assertEqual(errors, [])

    def test_draw_in_3d(self):
        """Walls, partitions, doors and windows are drawn in the 3D model, and a drag turns it in between."""
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            plan = Path(folder) / 'plan.yaml'; plan.write_text(self.WALLS_3D, encoding='utf-8')
            page, spot, drag, errors = self.model_page(runtime, folder, plan)
            count = lambda: page.evaluate("['walls','partitions','doors','windows'].map(k=>(plan[k]||[]).length)")
            tap = lambda *p: page.mouse.click(*spot(*p))
            page.keyboard.press('w')
            self.assertEqual(page.evaluate('[modelView(),directTool.kind]'), [True, 'wall'])
            tap(500, 2000)
            page.mouse.move(*spot(2000, 2000))
            expect(page.locator('#modelDirect text')).to_have_text('1500'); expect(page.locator('#modelInk [data-handle]')).to_have_count(0)
            turned = page.evaluate('angle')
            drag(spot(3000, 5500), [v + d for v, d in zip(spot(3000, 5500), (80, 0))])
            self.assertNotEqual(page.evaluate('angle'), turned); self.assertEqual(page.evaluate('directTool.points'), [[500, 2000]])
            tap(2000, 2000); tap(4050, 2000, 1050)                       # on the top of a wall: it joins that wall
            self.assertEqual(page.evaluate('directTool.points'), [[500, 2000], [2000, 2000], [4050, 2000]])
            page.keyboard.press('Enter')
            self.assertEqual(count(), [6, 1, 1, 0]); self.assertEqual(page.evaluate('past.length'), 1)
            page.keyboard.press('d')
            page.mouse.move(*spot(6000, 150, 700))                       # the face of a wall, not the floor behind it
            expect(page.locator('#modelDirectTop rect')).to_have_count(1)
            tap(6000, 150, 700); self.assertEqual(page.evaluate('plan.doors[1]'), {'at': [5550, 0, 6450, 150], 'swing': 'down', 'hinge': 'left', 'id': page.evaluate('plan.doors[1].id')})
            page.keyboard.press('n'); tap(2500, 150, 700)
            self.assertEqual(page.evaluate('plan.windows[0].at'), [1900, 0, 3100, 150])
            page.keyboard.press('p'); tap(5000, 5500); tap(7000, 5500)
            self.assertEqual(page.evaluate('plan.partitions[1].line'), [5000, 5500, 7000, 5500])
            page.keyboard.press('Escape'); self.assertEqual(page.evaluate('directTool'), None)
            self.assertTrue(page.evaluate('modelView()')); expect(page.locator('#hint')).to_contain_text('Click a thing or a wall')
            for _ in range(4): page.click('#undo')
            self.assertEqual(count(), [4, 1, 1, 0]); self.assertEqual(errors, [])

    def test_edit_in_3d(self):
        """In the 3D model a click selects, a drag of the selected thing moves it, its arrow lifts it, and any other drag turns the model."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html, errors = Path(folder) / 'editor.html', []
            editor.write(model.load(root / 'examples/tv-wall.yaml'), html)
            browser = launch(runtime)
            page = browser.new_page(viewport=dict(width=1440, height=900))
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_content(html.read_text(encoding='utf-8'))
            page.set_default_timeout(15000)                              # it draws the model without a graphics card
            text = lambda: page.evaluate('yaml()')
            page.click('#preview')
            # Where a place of the model is on the screen: x and y on the plan, z above the floor.
            spot = lambda x, y, z: page.evaluate("""([x,y,z])=>{const r=canvas.getBoundingClientRect(),c=cutawayCamera(r.width/r.height);c.updateMatrixWorld();
                const q=new THREE.Vector3(x/1000,z/1000,y/1000).project(c);return [r.left+(1+q.x)*r.width/2,r.top+(1-q.y)*r.height/2];}""", [x, y, z])

            def drag(a, b):
                page.mouse.move(*a); page.mouse.down()
                page.mouse.move((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); page.mouse.move(*b); page.mouse.up()
            first = text()
            sofa = page.evaluate("records().filter(o=>o.key==='items').map(o=>({id:o.id,x:o.x,y:o.y,w:o.w,h:o.h,z:thingBox(o).z1,up:thingBox(o).up})).find(o=>o.id==='items-0')")
            top = spot(sofa['x'] + sofa['w'] / 2, sofa['y'] + sofa['h'] / 2, sofa['z'])
            turned = page.evaluate('angle')
            drag(top, (top[0] + 60, top[1]))                             # not selected yet: the model turns
            self.assertNotEqual(page.evaluate('angle'), turned); self.assertEqual(page.evaluate('selected'), ''); self.assertEqual(text(), first)
            page.evaluate('v=>{angle=v;paint();}', turned)
            page.mouse.click(*top)
            self.assertEqual(page.evaluate('selected'), 'items-0')
            expect(page.locator('#modelInk')).to_be_visible(); expect(page.locator('#x')).to_have_value(str(sofa['x']))
            self.assertEqual(text(), first)
            page.uncheck('#magnet')
            drag(top, spot(sofa['x'] + sofa['w'] / 2 + 300, sofa['y'] + sofa['h'] / 2 + 200, sofa['z']))
            self.assertEqual(page.evaluate('[current().x,current().y]'), [sofa['x'] + 300, sofa['y'] + 200])
            self.assertEqual(page.evaluate('angle'), turned)
            page.click('#undo'); self.assertEqual(text(), first)
            self.assertTrue(page.evaluate('modelView()'))                # undo stays in the model
            page.evaluate("selected='items-1';refresh()")                # the television: up by its arrow
            lift = page.locator('#modelInk [data-lift] circle').bounding_box(); a = [lift['x'] + lift['width'] / 2, lift['y'] + lift['height'] / 2]
            up = page.evaluate('(()=>{const s=modelScale();return 200*s.up/s.px;})()')
            drag(a, (a[0], a[1] - up))
            self.assertEqual(page.evaluate('[plan.items[1].above_floor,plan.items[1].at]'), [900, page.evaluate('n=>planIn(past.at(-1)).items[1].at', 0)])
            page.click('#undo'); self.assertEqual(text(), first)
            page.evaluate("angle=Math.PI/2;selected='items-0';refresh()")   # seen from the right, a step to the right is up on the plan
            page.locator('#stage').focus(); page.keyboard.press('ArrowRight')
            self.assertEqual(page.evaluate('[current().x,current().y]'), [sofa['x'], sofa['y'] - 50])
            page.click('#undo'); self.assertEqual(text(), first)
            page.click('#plan'); self.assertFalse(page.locator('#modelInk').is_visible())
            self.assertEqual(errors, [])
            browser.close()

    def test_several_things_and_window_glass_in_3d(self):
        """In the 3D model a window is selected by its glass, and things selected together move together."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html, errors = Path(folder) / 'editor.html', []
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), html)
            browser = launch(runtime)
            page = browser.new_page(viewport=dict(width=1440, height=900))
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_content(html.read_text(encoding='utf-8'))
            page.set_default_timeout(15000)
            text = lambda: page.evaluate('yaml()')
            at = lambda *n: page.evaluate('n=>n.map(i=>plan.items[i].at)', list(n))
            state = lambda: page.evaluate('[selected,picked]')
            spot = lambda p: page.evaluate("""([x,y,z])=>{const r=canvas.getBoundingClientRect(),c=cutawayCamera(r.width/r.height);c.updateMatrixWorld();
                const q=new THREE.Vector3(x/1000,z/1000,y/1000).project(c);return [r.left+(1+q.x)*r.width/2,r.top+(1-q.y)*r.height/2];}""", p)

            def drag(a, b):
                page.mouse.move(*a); page.mouse.down()
                page.mouse.move((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); page.mouse.move(*b); page.mouse.up()
            page.click('#preview')
            first = text()
            # A place in the middle of a pane, off the frame, with nothing but floor, wall or air behind it.
            panes = page.evaluate("""records().filter(o=>o.key==='windows').map(o=>{const b=thingBox(o),m=[0,1].map(k=>(b.ring[0][k]+b.ring[2][k])/2);
                return {id:o.id,at:[...m,b.z0+(b.z1-b.z0)*.6]};})""")
            self.assertTrue(panes)
            chosen = []
            for pane in panes:
                page.mouse.click(*spot(pane['at'])); chosen.append(state()[0])
                page.evaluate("selected='';refresh()")
            self.assertEqual(chosen, [p['id'] for p in panes])
            page.evaluate("setHold('openings','lock')")                  # clicks pass over what is locked
            page.mouse.click(*spot(panes[0]['at'])); self.assertEqual(state()[0], '')
            page.evaluate("setHold('openings','lock')")
            # What is seen through the glass is taken itself: a point of the sofa, looked at through a pane put in the way.
            seen = page.evaluate("""()=>{const o=records().find(o=>o.id==='items-0'),z=thingBox(o).z1,p=[o.x+o.w/2,o.y+o.h/2,z],r=canvas.getBoundingClientRect(),c=cutawayCamera(r.width/r.height);
                c.updateMatrixWorld();const q=new THREE.Vector3(p[0]/1000,z/1000,p[1]/1000).project(c),e={clientX:r.left+(1+q.x)*r.width/2,clientY:r.top+(1-q.y)*r.height/2},ray=modelRay(e).ray;
                const k=(1.5-ray.origin.y)/ray.direction.y,m=ray.origin.clone().addScaledVector(ray.direction,k),x=m.x*1000,y=m.z*1000,kept=plan.windows;
                plan.windows=[{at:[x-600,y-50,x+600,y+50],sill:900,head:2100}];
                const through=paneAt(ray,Infinity)?.o.id,got=modelAt(e)?.o.id;plan.windows=kept;return [through,got];}""")
            self.assertEqual(seen, ['windows-0', 'items-0'])
            self.assertEqual(text(), first)

            page.uncheck('#magnet')
            page.evaluate("pick(['items-0','items-2'],'items-2');refresh()")
            expect(page.locator('#modelInk path[fill="#c97f4e"]')).to_have_count(2); expect(page.locator('#modelInk [data-lift]')).to_have_count(0)
            middle = lambda i: page.evaluate("i=>{const o=records().find(o=>o.id==='items-'+i);return [o.x+o.w/2,o.y+o.h/2,thingBox(o).z1];}", i)
            sofa, was = middle(0), at(0, 2)
            drag(spot(sofa), spot([sofa[0] + 200, sofa[1] + 100, sofa[2]]))
            self.assertEqual(at(0, 2), [[a + 200, b + 100, c + 200, d + 100] for a, b, c, d in was])
            self.assertEqual(state(), ['items-0', ['items-0', 'items-2']])
            page.click('#undo'); self.assertEqual(text(), first); self.assertEqual(state()[1], ['items-0', 'items-2'])
            page.mouse.move(*spot(sofa)); page.mouse.down(); page.mouse.move(*spot([sofa[0] + 300, sofa[1], sofa[2]]))
            self.assertNotEqual(text(), first)
            page.evaluate("canvas.dispatchEvent(new PointerEvent('pointercancel',{pointerId:drag.id}))"); page.mouse.up()
            self.assertEqual(text(), first)                              # let go of by the system: both go back
            page.mouse.click(*spot(sofa))                                # a plain click on one of them selects it alone
            self.assertEqual(state(), ['items-0', []])
            expect(page.locator('#hint')).to_contain_text('Drag it to move it')
            self.assertEqual(text(), first); self.assertEqual(errors, [])
            browser.close()

    def test_wall_drawings(self):
        """Walls go from the Wall view to a PDF and a DXF: what is hidden is left out, doors are closed, and the draft need not be saved."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            for name in ('tv-wall', 'styled-home', 'joined-kitchen', 'curved-wall'):
                (base / 'projects' / name).mkdir(parents=True, exist_ok=True)
                shutil.copy(root / f'examples/{name}.yaml', base / 'projects' / name / 'plan.yaml')
            server = ThreadingHTTPServer(('127.0.0.1', 0), studio.Handler)
            self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
            server.desk = studio.Desk(places.Shelf(base / 'projects', None, library=base / 'library'), None)
            self.addCleanup(setattr, models, 'SHARED', models.SHARED)
            server.host = f'127.0.0.1:{server.server_port}'
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser, errors = launch(runtime), []

            def opened(name):
                page = browser.new_page(viewport=dict(width=1440, height=900), accept_downloads=True)
                page.set_default_timeout(30000); page.on('pageerror', lambda e: errors.append(str(e)))
                page.goto(f'http://{server.host}/p/{name}/'); page.click('#elevation')
                return page
            wall = 'name=>{const s=wallState(),w=s.sides.find(w=>w.name===name)||s.w;return wallDrawing(s.room,w);}'
            upright = lambda lines, u, off=2: sum(abs(b - d) for a, b, c, d in lines if abs(a - u) < off and abs(c - u) < off)

            page = opened('tv-wall'); got = page.evaluate(wall, 'Top wall')
            self.assertEqual((got['title'], got['long'], got['high']), ('Living room · Top wall', 5700, 2700))
            screen = next(t for t in got['things'] if t['name'] == 'Box'); lines = got['outline'] + got['detail']
            self.assertEqual((screen['u0'], screen['z0'], screen['deep'] > 0), (2020, 690, True))
            self.assertGreaterEqual(upright(lines, screen['u0']), screen['z1'] - screen['z0'] - 8)          # its side is there
            self.assertFalse([1 for a, b, c, d in lines if 700 < min(a, c) and max(a, c) < 900 and 250 < min(b, d) and max(b, d) < 500 and abs(d - b) > 20])      # no reeds behind the cabinet
            self.assertEqual(sorted(t['name'] for t in got['things'] if t['kind'] == 'finish'), ['Fluted panel', 'Fluted panel', 'Paint'])
            page.evaluate("edit(()=>{plan.items[1].above_floor=900;})")                       # not saved
            page.click('#wallPrint'); expect(page.locator('#wallList input:checked')).to_have_count(1)
            page.click('#wallRoomAll'); expect(page.locator('#wallMake')).to_have_text('Draw 4 walls'); page.select_option('#wallScale', '50'); page.click('#wallMake')
            expect(page.locator('#wallReady')).to_be_visible(); expect(page.locator('#wallStatus')).to_contain_text('at 1:50')
            for button, end in (('#wallPdf', 'tv-wall-walls.pdf'), ('#wallDxf', 'tv-wall-walls.dxf')):
                with page.expect_download() as saved: page.click(button)
                self.assertEqual(saved.value.suggested_filename, end); saved.value.save_as(base / end)
            self.assertTrue((base / 'tv-wall-walls.pdf').read_bytes().startswith(b'%PDF'))
            doc = ezdxf.readfile(base / 'tv-wall-walls.dxf')
            said = [t.dxf.text for n in doc.layout_names() for t in doc.layout(n).query('TEXT')]
            self.assertIn('900', said); self.assertIn('Living room · Left wall', said)
            page.click('#wallClose'); expect(page.locator('#wallDialog')).to_be_hidden(); page.close()

            page = opened('styled-home'); page.select_option('#wallRoom', 'Living room'); got = page.evaluate(wall, 'Right wall')
            doors = [t for t in got['things'] if t['kind'] == 'door']; self.assertEqual(len(doors), 2)
            for door in doors:                                       # closed, so its handle and its frame are seen, and the wall goes on above it
                self.assertEqual(len(door['hinges']), 1)
                self.assertFalse(upright([q for q in got['outline'] + got['detail'] if min(q[1], q[3]) > door['z1'] + 80], door['u0'], 60))
            page.close()

            page = opened('joined-kitchen'); page.select_option('#wallRoom', 'Kitchen'); got = page.evaluate(wall, 'Top wall')
            gaps = {round(a) for a, b, c, d in got['detail'] if abs(a - c) < 1 and min(b, d) > 1500 and abs(d - b) > 600}
            self.assertGreaterEqual(len(gaps), 7)                    # the gaps of 3 mm between the doors of the wall units
            page.close()

            # a curved wall is laid flat: as long as its face, and with what is on it where it is along the curve
            page = opened('curved-wall')
            got = page.evaluate('plan.rooms.map(r=>curvedSides(r).map(w=>wallDrawing(r,w)))')
            self.assertEqual([[w['title'] for w in room] for room in got], [['Living room · Curved wall, laid flat'], ['Study · Curved wall, laid flat']])
            m = model.load(root / 'examples/curved-wall.yaml'); curve = m.curved[0][0]
            arc = lambda r: 2 * r * curve.half
            sizes = [got[0][0]['long'], got[1][0]['long']]
            self.assertTrue(arc(curve.r - curve.t / 2) - 120 < min(sizes) and max(sizes) < arc(curve.r + curve.t / 2) + 120, sizes)
            self.assertEqual([[t['name'] for t in w[0]['things']] for w in got], [['Fluted panel'], ['Paint']])
            self.assertGreater(len(got[0][0]['detail']), 200)
            self.assertFalse([w for w in page.evaluate('plan.rooms.flatMap(r=>wallSides(r).map(w=>w.name))') if 'angle' in w])      # its short pieces are no walls of their own
            page.click('#wallPrint'); self.assertIn('Curved wall, laid flat', page.inner_text('#wallList'))
            page.close(); browser.close()
            self.assertEqual(errors, [])

    def test_room_names_clear_of_furniture(self):
        """The editor writes the names where the drawing does, clear of the furniture, and they hold still while something is dragged."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            browser = launch(runtime); page = browser.new_page(viewport=dict(width=1440, height=900)); errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            for name in ('tests/projects/reef-house/plan.yaml', 'projects/_starter/plan.yaml', 'examples/styled-home.yaml'):
                m = model.load(root / name); editor.write(m, Path(folder) / 'e.html'); page.goto((Path(folder) / 'e.html').as_uri())
                for i, f in enumerate(m.floors):
                    got = page.evaluate('i=>{if(all.floors){floor=i;selected="";show();}return plan.rooms.map(r=>drawnLabel(r).at)}', i)
                    for r, a, b in zip(f.rooms, got, roomnames.places(f)):
                        self.assertLess(math.dist(a, b), 1, (name, r.name))
            page.evaluate('plan.items=[];refresh()')
            at = page.evaluate('nameSpot(plan.rooms[0],plan.rooms[0].name,200,true)')
            page.evaluate("p=>{drag={};plan.items=[{type:'box',at:[p[0]-300,p[1]-300,p[0]+300,p[1]+300]}];}", at)
            self.assertEqual(page.evaluate('nameSpot(plan.rooms[0],plan.rooms[0].name,200,true)'), at)
            page.evaluate('drag=null')
            self.assertGreater(math.dist(page.evaluate('nameSpot(plan.rooms[0],plan.rooms[0].name,200,true)'), at), 300)
            self.assertEqual(errors, [])
            browser.close()

    def test_switches_and_their_lights(self):
        """A switch gets its lights by tapping them on the plan, from the wall view too."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html, errors, browser = Path(folder) / 'editor.html', [], launch(runtime)
            editor.write(model.load(root / 'examples/switches.yaml'), html)
            page = browser.new_page(viewport=dict(width=1440, height=900))
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_content(html.read_text(encoding='utf-8')); page.set_default_timeout(15000)

            def tap(x, y):
                page.mouse.click(*page.evaluate('([x,y])=>{const p=new DOMPoint(x,y).matrixTransform(drawing.getScreenCTM());return [p.x,p.y];}', [x, y]))
            page.click('#layer-services'); tap(1700, 4350)
            self.assertEqual(page.evaluate('selected'), 'services-0')
            self.assertEqual(page.inner_text('#swPick0'), 'Choose its lights (4 lights)')
            page.click('#swPick1'); self.assertEqual(page.inner_text('#swPick1'), 'Done')
            tap(3600, 3100)                                                     # from button 1 to button 2
            self.assertEqual(page.inner_text('#hint'), 'Switch b works 3 lights')
            tap(205, 2930)
            self.assertEqual(page.evaluate('[plan.fittings.map(f=>f.switch).join(),plan.items.map(f=>f.switch??"").join()]'), ['a,a,a,b,c', 'b,'])
            self.assertIn('1 light without a switch', page.inner_text('#serviceCount'))
            page.keyboard.press('Escape'); self.assertIsNone(page.evaluate('linking'))
            tap(6450, 2000); page.select_option('#lampSwitch', 'a')             # from the side of the light
            self.assertEqual(page.evaluate('plan.fittings[4].switch'), 'a')
            page.click('#undo'); self.assertEqual(page.evaluate('plan.fittings[4].switch'), 'c')
            page.click('#elevation'); page.evaluate("selected='services-0';layer='services';refresh()")
            page.click('#swPick0'); self.assertTrue(page.evaluate('!wallView&&!!linking&&!!drawing.querySelector("[data-lamp]")'))
            self.assertEqual(errors, [])
            browser.close()

    def test_wall_view(self):
        """One wall from the front: things go to their height with the mouse, what stands on them goes along, and undo brings it back."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base, errors = Path(folder), []
            browser = launch(runtime)

            def opened(source):
                editor.write(model.load(source), base / 'editor.html')
                page = browser.new_page(viewport=dict(width=1440, height=900))
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
                page.set_default_timeout(15000)                          # it draws the model without a graphics card
                return page

            def drag(what, dx, dz, edge='', grab=(.5, .5)):
                """Take something at a part of its outline, from its lower left corner, and move it by mm."""
                x, y, px = page.evaluate("""([id,edge,gu,gz])=>{const t=wallThings(wallState().w).find(t=>t.id===id),r=$('wallDrawing').getBoundingClientRect(),b=wallView.box;
                    const u=t.u0+(t.u1-t.u0)*gu,z=edge==='top'?t.z1:edge==='bottom'?t.z0:t.z0+(t.z1-t.z0)*gz;return [r.left+(u-b.u)/b.px,r.top+(b.z-z)/b.px,b.px];}""", [what, edge, *grab])
                page.mouse.move(x, y); page.mouse.down()
                page.mouse.move(x + dx / px / 2, y - dz / px / 2); page.mouse.move(x + dx / px, y - dz / px); page.mouse.up()
            text = lambda: page.evaluate('yaml()')
            thing = lambda what: page.evaluate('id=>{const {o,obj,...t}=wallThings(wallState().w).find(t=>t.id===id);return t}', what)

            page = opened(root / 'examples/tv-wall.yaml')
            page.click('#elevation')
            expect(page.locator('#elevation')).to_have_attribute('aria-pressed', 'true')
            self.assertEqual(page.evaluate("[$('wallRoom').value,wallState().w.name,wallState().w.long]"), ['Living room', 'Top wall', 5700])
            first = text()
            self.assertEqual([thing(f'items-{i}')['z0'] for i in range(6)], [180, 690, 1250, 1250, 600, 600])
            page.uncheck('#magnet')
            drag('items-1', 0, 200)                                      # the television, by itself, to a step of 50 above the floor
            self.assertEqual(page.evaluate('[plan.items[1].above_floor,plan.items[0].above_floor]'), [900, 180])
            expect(page.locator('#aboveFloor')).to_have_value('900')
            page.click('#undo'); self.assertEqual(text(), first)
            drag('items-0', 0, 100, grab=(.5, .4))                       # the cabinet, with the vase and the bowl on it
            self.assertEqual(page.evaluate('[0,4,5].map(i=>plan.items[i].above_floor)'), [300, 720, 720])
            page.click('#undo'); self.assertEqual(text(), first)
            page.check('#magnet')
            was = thing('items-2')
            drag('items-2', 6, -640)                                     # a wall light straight down, until it is level with the top of the cabinet
            self.assertEqual((thing('items-2')['z0'], thing('items-2')['u0']), (600, was['u0']))
            page.keyboard.press('ArrowUp'); self.assertEqual(thing('items-2')['z0'], 650)
            page.keyboard.press('Shift+ArrowDown'); self.assertEqual(thing('items-2')['z0'], 649)
            for _ in range(3): page.click('#undo')
            self.assertEqual(text(), first)
            page.click('#wallAfter'); self.assertEqual(page.evaluate('wallState().w.name'), 'Right wall')
            page.close()

            page = opened(root / 'tests/projects/reef-house/plan.yaml')
            page.click('#elevation')
            page.select_option('#wallRoom', 'Kitchen and dining')
            page.evaluate("""()=>{const w=wallState().w,at=u=>[0,1].map(k=>Math.round(w.a[k]+w.along[k]*u+w.into[k]*w.off));
                edit(()=>{plan.services=[{type:'outlet',at:at(900),height:1100,count:2},{type:'switch',at:at(1800)}];});}""")
            first = text()
            window = page.evaluate("+wallThings(wallState().w).find(t=>t.key==='windows').i")
            heights = lambda: page.evaluate('i=>windowHeights(plan.windows[i])', window)
            page.uncheck('#magnet')
            drag(f'windows-{window}', 0, 0, grab=(.9, .9))                # a click selects it, and its handles are there
            self.assertEqual(text(), first)
            drag(f'windows-{window}', 0, -100, 'bottom')
            self.assertEqual(heights(), [1000, 2100])
            drag(f'windows-{window}', 0, 1000, 'top')                     # not through the ceiling
            self.assertEqual(heights()[0], 1000); self.assertLessEqual(heights()[1], page.evaluate('M.ceil'))
            page.check('#magnet')
            self.assertTrue(thing('services-1')['open'])                 # a switch whose height nobody gave
            drag('services-1', 300, 0)
            self.assertNotIn('height', page.evaluate('plan.services[1]'))
            drag('services-1', 0, -400)
            self.assertEqual(page.evaluate("[layer,selected,$('svcHeight').value]"), ['services', 'services-1', '700'])
            page.click('[data-tool="outlet"]')                           # another one put on the wall where it is clicked
            page.mouse.click(*page.evaluate("(()=>{const r=$('wallDrawing').getBoundingClientRect(),b=wallView.box;return [r.left+(2400-b.u)/b.px,r.top+(b.z-300)/b.px];})()"))
            self.assertEqual(page.evaluate('[plan.services.length,plan.services[2].type,plan.services[2].height,selected]'), [3, 'outlet', 300, 'services-2'])
            self.assertAlmostEqual(page.evaluate("wallThings(wallState().w).find(t=>t.id==='services-2').u0+43"), 2400, delta=1)
            model.parse(yaml.safe_load(text()), root / 'tests/projects/reef-house/plan.yaml')
            for _ in range(12):
                if text() != first: page.click('#undo')
            self.assertEqual(text(), first)
            self.assertTrue(page.evaluate('!!wallView'))                 # undo stays with the wall
            box = page.locator('#wallDrawing').bounding_box(); x, y = box['x'] + 60, box['y'] + box['height'] - 30
            page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x + 80, y - 40); page.mouse.up()             # a drag of the paper moves the view and nothing else
            self.assertEqual(text(), first); self.assertNotEqual(page.evaluate('wallView.pan'), [0, 0])
            page.click('#fit'); self.assertEqual(page.evaluate('wallView.pan'), [0, 0])
            wide = page.evaluate('wallView.box.px'); page.click('#plus'); self.assertAlmostEqual(page.evaluate('wallView.box.px') * page.evaluate('zoom'), wide, delta=.01); page.click('#fit')   # nearer: fewer mm in a pixel
            # A piece at an angle is as wide on the wall as its corners reach.
            self.assertEqual(page.evaluate("wallReach({a:[0,0],along:[1,0],into:[0,1],off:0},pieceRing({x:0,y:0,w:1000,h:200,obj:{angle:90}})).map(Math.round)"), [400, 600, -400, 600])
            page.select_option('#floor', '1')                            # a floor without that room: one of its own walls
            self.assertTrue(page.evaluate('plan.rooms.some(r=>String(r.name)===wallView.room)&&!!wallState()'))
            page.click('#plan'); self.assertFalse(page.evaluate('!!wallView')); self.assertFalse(page.locator('#wallDrawing').is_visible())
            self.assertEqual(errors, [])
            browser.close()

    def test_wall_view_of_a_curved_wall(self):
        """It is laid flat, from inside and outside the curve. What is moved along it stays as far from the wall and turns with it."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base, errors = Path(folder), []; browser = launch(runtime)
            editor.write(model.load(root / 'examples/curved-wall.yaml'), base / 'editor.html')
            page = browser.new_page(viewport=dict(width=1440, height=900)); page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_content((base / 'editor.html').read_text(encoding='utf-8')); page.set_default_timeout(15000)
            for room in ('Living room', 'Study'):
                with self.subTest(room=room):
                    page.evaluate("""room=>edit(()=>{const r=plan.rooms.find(r=>r.name===room),w=curvedSides(r)[0],u=w.long*.35,[x,y]=w.place(u,230),face=w.place(u,1230),turn=Math.atan2(face[1]-y,face[0]-x)*180/Math.PI;
                        plan.items.push({type:'cabinet',at:[x-450,y-200,x+450,y+200].map(tenth),face:'down',angle:tenth(turn-90)});selected='items-'+(plan.items.length-1);})""", room)
                    page.click('#elevation'); page.wait_for_function("wallState()?.w.flat")
                    self.assertEqual(page.evaluate("[$('wallRoom').value,wallState().w.name]"), [room, 'Curved wall, laid flat'])
                    see = """()=>{const {w}=wallState(),id=selected,t=wallThings(w).find(t=>t.id===id),o=current(),mid=[o.x+o.w/2,o.y+o.h/2],[u,v]=w.flat(...mid),face=w.flat(...[0,1].map(k=>mid[k]+100*[-Math.sin((o.obj.angle||0)*Math.PI/180),Math.cos((o.obj.angle||0)*Math.PI/180)][k]));
                        return {u,v,lean:face[0]-u,seen:!!t,u0:t?.u0,at:w.place(...w.flat(...mid)).map((n,k)=>n-mid[k])};}"""
                    was = page.evaluate(see); self.assertTrue(was['seen']); self.assertLess(abs(was['v'] - 230) + abs(was['lean']) + sum(map(abs, was['at'])), 1.5)
                    x, y, px = page.evaluate("""()=>{const t=wallThings(wallState().w).find(t=>t.id===selected),r=$('wallDrawing').getBoundingClientRect(),b=wallView.box;return [r.left+((t.u0+t.u1)/2-b.u)/b.px,r.top+(b.z-(t.z0+t.z1)/2)/b.px,b.px];}""")
                    page.keyboard.down('Alt'); page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x + 500 / px, y); page.mouse.move(x + 1000 / px, y); page.mouse.up(); page.keyboard.up('Alt')
                    now = page.evaluate(see); self.assertLess(abs(now['u'] - was['u'] - 1000), 30); self.assertLess(abs(now['v'] - 230), 1.5); self.assertLess(abs(now['lean']), 1)
                    page.keyboard.press('ArrowLeft'); self.assertLess(page.evaluate(see)['u'], now['u'])
                    page.wait_for_function('!wallTimer'); page.wait_for_timeout(400)
                    page.evaluate("()=>{serviceTool={type:'outlet'};layer='services';}"); page.mouse.click(x - 700 / px, y - 500 / px)
                    v = page.evaluate("()=>wallState().w.flat(...plan.services.at(-1).at)"); self.assertLess(abs(v[1]), 2)      # on the face of the wall
                    page.evaluate("()=>{layer='objects';selected='';}"); page.evaluate('mode(false)')
            made = base / 'plan.yaml'; made.write_text(page.evaluate('yaml()'), encoding='utf-8'); self.assertEqual(len(model.load(made).items), 5)
            browser.close(); self.assertEqual(errors, [])

    def test_what_is_held_in_the_wall_view_is_not_saved_and_stays_buildable(self):
        """Keys, saving and undo wait while a thing is held, a height that the build refuses is not taken, and a lost graphics device ends a move."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base, errors = Path(folder), []
            browser = launch(runtime)

            def opened(raw):
                source = base / 'plan.yaml'
                source.write_text(yaml.safe_dump(raw, sort_keys=False), encoding='utf-8')
                editor.write(model.load(source), base / 'editor.html')
                page = browser.new_page(viewport=dict(width=1440, height=900))
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
                page.set_default_timeout(15000)
                page.evaluate('showWall()')
                return page

            built = lambda page: model.parse(yaml.safe_load(page.evaluate('yaml()')), base / 'plan.yaml')
            wall = lambda page, what: page.evaluate("id=>{const n=wallState().sides.length;for(let s=0;s<n;s++){wallView.side=s;if(wallThings(wallState().w).some(t=>t.id===id)){refresh();return true;}}return false;}", what)
            spot = lambda page, what, edge='': page.evaluate("""([id,edge])=>{const t=wallThings(wallState().w).find(t=>t.id===id),r=$('wallDrawing').getBoundingClientRect(),b=wallView.box;
                const z=edge==='top'?t.z1:edge==='bottom'?t.z0:(t.z0+t.z1)/2;return [r.left+((t.u0+t.u1)/2-b.u)/b.px,r.top+(b.z-z)/b.px,b.px];}""", [what, edge])

            def hold(page, what, dx, dz, edge=''):
                x, y, px = spot(page, what, edge)
                page.mouse.move(x, y); page.mouse.down()
                page.mouse.move(x + dx / px / 2, y - dz / px / 2); page.mouse.move(x + dx / px, y - dz / px)

            tv = yaml.safe_load((root / 'examples/tv-wall.yaml').read_text(encoding='utf-8'))
            page = opened(tv)
            page.uncheck('#magnet')
            text = lambda: page.evaluate('yaml()')
            first = text()
            hold(page, 'items-1', 0, 100); page.mouse.up()
            one = text()
            self.assertNotEqual(one, first)
            hold(page, 'items-1', 0, 200)
            self.assertNotEqual(text(), one)
            self.assertTrue(page.evaluate('!!(drag||wallDrag)'))
            half = text()
            for key in ('Delete', 'ControlOrMeta+z', 'ArrowUp'): page.keyboard.press(key)
            page.evaluate('restore(past,future)')                         # a second finger on Undo
            self.assertEqual(text(), half)
            page.evaluate("()=>{DATA.studio={token:'t'};window.asked=0;window.fetch=async()=>{asked++;throw Error('no');};}")
            page.evaluate('()=>{savePlan({auto:true});}')
            self.assertEqual(page.evaluate('asked'), 0)                  # nothing goes to the file while it is held
            page.evaluate('()=>{delete DATA.studio;}')
            page.keyboard.press('Escape')
            self.assertEqual((text(), page.evaluate('!!(drag||wallDrag)')), (one, False))
            page.mouse.up()
            hold(page, 'items-1', 0, 200)
            page.evaluate('mode(false)')                                  # another view while it is held
            self.assertEqual((text(), page.evaluate('past.length')), (one, 1))
            page.mouse.up()
            page.evaluate("mode(false);selected='items-0';refresh();mode(true)")   # the graphics device is lost in the middle of a move
            page.evaluate("modelDrag={id:1,from:[0,0],hit:'items-0',mine:true,moved:true};drag={id:1,o:current(),before:snapshot(),hint:'',cx,cy,size:[X,Y],moved:true};plan.items[0]={...plan.items[0],above_floor:500};recoverPreview(renderer,{});0")
            self.assertEqual((page.evaluate('[drag??null,modelDrag??null]'), text()), ([None, None], one))
            page.close()

            shell = dict(name='Heights', ceiling=2500, outline=[[0, 0], [9000, 0], [9000, 4000], [0, 4000]],
                         walls=[[0, 0, 9000, 100], [0, 3900, 9000, 4000], [0, 100, 100, 3900], [8900, 100, 9000, 3900], [4000, 100, 4100, 3900]],
                         rooms=[dict(name='Tall', rects=[[100, 100, 4000, 3900]], ceiling=4000), dict(name='Low', rects=[[4100, 100, 8900, 3900]])],
                         doors=[dict(at=[4000, 1500, 4100, 2400], hinge='top', swing='left'), dict(at=[1000, 3900, 1900, 4000], hinge='left', swing='up', outside=True)],
                         windows=[dict(at=[1500, 0, 2700, 100], sill=900, head=2100)],
                         items=[dict(type='wall_light', at=[600, 100, 760, 280], face='down'),
                                dict(type='cabinet', at=[4300, 100, 6700, 550], face='down', height=420, above_floor=180, parametric=dict(fronts=4, radius=180, top=30, light=True))])
            page = opened(shell)
            page.evaluate("wallView.room='Tall';refresh()")
            page.uncheck('#magnet')
            for what, dz, edge in (('doors-1', -600, 'top'), ('doors-1', 1200, 'top'), ('windows-0', 900, 'top'), ('items-0', 1700, ''), ('items-0', -1700, '')):
                with self.subTest(what=what, dz=dz):
                    self.assertTrue(wall(page, what))
                    hold(page, what, 0, dz, edge); page.mouse.up()
                    built(page)
            page.evaluate("wallView.room='Low';wallView.side=0;refresh()")
            self.assertTrue(wall(page, 'items-1'))
            hold(page, 'items-1', 0, -900); page.mouse.up()
            self.assertEqual(page.evaluate('plan.items[1].above_floor'), 40)
            page.keyboard.press('ArrowDown')
            self.assertEqual(page.evaluate('plan.items[1].above_floor'), 40)
            built(page)

            # each wall has its own length in the list, also after a room whose walls have the same names
            lengths = lambda: page.evaluate("[[...$('wallSide').options].map(o=>o.textContent),wallState().sides.map(s=>s.name+' · '+lengthText(Math.round(s.long)))]")
            for room in ('Tall', 'Low'):
                page.select_option('#wallRoom', room)
                shown, true = lengths()
                self.assertEqual(shown, true)

            # what reaches past the end of a wall can be brought back with the arrow keys, and not taken further out
            page.evaluate("edit(()=>{plan.items[1]={...plan.items[1],at:plan.items[1].at.map((v,k)=>k%2?v:v-300)};});selected='items-1';refresh()")
            left = page.evaluate('plan.items[1].at[0]')
            page.locator('#stage').focus()
            page.keyboard.press('ArrowLeft'); self.assertEqual(page.evaluate('plan.items[1].at[0]'), left)
            page.keyboard.press('ArrowRight'); self.assertGreater(page.evaluate('plan.items[1].at[0]'), left)
            page.evaluate("mode(false);showLevels(true);showWall()")
            self.assertFalse(page.evaluate('floorsOpen'))
            self.assertEqual(errors, [])
            browser.close()

    def test_header_buttons_are_readable(self):
        """Every button in the bar at the top has words that stand out from it, in the light and the dark mode, at rest and under the pointer."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), html)
            browser = launch(runtime)
            page = browser.new_page(viewport=dict(width=1440, height=900))
            page.evaluate("window.draftTourPanel=''")                                  # as a first visit, with the menus of the panel in the bar
            page.set_content(html.read_text(encoding='utf-8'))
            page.add_style_tag(content='*{transition:none!important}')
            contrast = """b=>{const c=document.createElement('canvas').getContext('2d',{willReadFrequently:true});
                const light=(...colours)=>{c.fillStyle='#1d1b19';c.fillRect(0,0,1,1);for(const v of colours){c.fillStyle=v;c.fillRect(0,0,1,1);}
                    const [r,g,l]=[...c.getImageData(0,0,1,1).data].slice(0,3).map(v=>(v/=255)<=.04045?v/12.92:((v+.055)/1.055)**2.4);return .2126*r+.7152*g+.0722*l;};
                const s=getComputedStyle(b),back=light(s.backgroundColor),ink=light(s.backgroundColor,s.color);return (Math.max(back,ink)+.05)/(Math.min(back,ink)+.05);}"""
            for mode in ('first', 'other'):
                buttons = [b for b in page.locator('header button').all() if b.is_visible()]
                self.assertGreaterEqual(len(buttons), 8)
                for button in buttons:
                    name = button.inner_text()
                    page.mouse.move(700, 500)
                    self.assertGreater(button.evaluate(contrast), 4.5, f'{name}, {mode} mode')
                    button.hover()
                    self.assertGreater(button.evaluate(contrast), 4.5, f'{name} under the pointer, {mode} mode')
                # a menu that is open, and what the Export menu holds with Studio
                page.click('#menuStyle')
                self.assertGreater(page.locator('#menuStyle').evaluate(contrast), 4.5, f'an open menu, {mode} mode')
                page.keyboard.press('Escape')
                page.evaluate("exportMenu.hidden=false;exportActions.append($('export'))")
                page.click('#exportMenu')
                for button in [page.locator('#exportMenu'), *page.locator('#exportActions button').all()]:
                    if not button.is_visible(): continue
                    page.mouse.move(700, 500)
                    self.assertGreater(button.evaluate(contrast), 4.5, f'{button.inner_text()} of the Export menu, {mode} mode')
                    button.hover()
                    self.assertGreater(button.evaluate(contrast), 4.5, f'{button.inner_text()} of the Export menu under the pointer, {mode} mode')
                page.keyboard.press('Escape')
                page.evaluate("exportMenu.hidden=true;exportMenu.before($('export'))")
                page.click('#theme')
            browser.close()

    def test_export_3d(self):
        """Export 3D saves the finished model as a GLB file: the objects that build.py --glb writes, with pictures that every 3D program reads."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            m = model.load(root / 'examples/curved-wall.yaml')
            editor.write(m, html)
            browser = launch(runtime)
            page = browser.new_page(viewport=dict(width=1280, height=850))
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text(encoding='utf-8'))
            page.evaluate("plan.finishes={floor:{kind:'wood',color:'#cb9b68',scale:2,rotation:0}};refresh()")
            with page.expect_download(timeout=60000) as download:
                page.click('#exportModel')
            expect(last_said(page)).to_contain_text('3D model exported')
            expect(page.locator('#exportModel')).to_be_enabled()
            self.assertEqual(download.value.suggested_filename, 'rooms-with-a-curved-wall-model.glb')
            doc, body = glb.read(download.value.path().read_bytes())
            names = lambda d: [(n['name'], [d['nodes'][c]['name'] for c in n.get('children', [])]) for n in d['nodes']]
            there, _ = glb.read(glb.write(m, Path(folder) / 'model.glb').read_bytes())
            self.assertEqual(names(doc), names(there))
            self.assertEqual(names(doc)[1], ('Level 1', ['Walls', 'Glass', 'Floor', 'Ceiling', 'Furniture']))
            self.assertEqual(doc['buffers'], [dict(byteLength=len(body))])
            for i in doc['images']:
                v = doc['bufferViews'][i['bufferView']]; picture = Image.open(io.BytesIO(body[v['byteOffset']:v['byteOffset'] + v['byteLength']])); picture.load()
                self.assertEqual(i['mimeType'], dict(PNG='image/png', JPEG='image/jpeg')[picture.format])       # the models have theirs as WebP
            self.assertEqual(len(doc['images']), len(there['images']) + 1)                                        # and the boards of the floor, drawn here
            floor = next(q for q in doc['materials'] if q['name'] == 'floor')
            boards = doc['images'][doc['textures'][floor['pbrMetallicRoughness']['baseColorTexture']['index']]['source']]; v = doc['bufferViews'][boards['bufferView']]
            drawn = Image.open(io.BytesIO(body[v['byteOffset']:v['byteOffset'] + v['byteLength']])).convert('RGB'); mean = drawn.resize((1, 1)).getpixel((0, 0))
            self.assertEqual((drawn.size, floor['pbrMetallicRoughness']['baseColorFactor']), ((512, 512), [1, 1, 1, 1]))
            self.assertTrue(all(abs(a - b) < 40 for a, b in zip(mean, (0xcb, 0x9b, 0x68))), mean)                 # in the colour of the finish
            self.assertEqual(errors, [])
            browser.close()

    def test_pictures_for_an_assistant(self):
        """What an AI assistant sees over build.py --mcp: the tour without its buttons, by day and by night."""
        from drafttour import mcp
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            tools = mcp.Tools(places.Shelf(Path(folder), root / 'projects'))
            try:
                see = lambda *views, **how: [Image.open(io.BytesIO(base64.b64decode(q['data']))) for q in tools.picture('reef-house', list(views), **how) if q['type'] == 'image']
                over, out, room, stand = see('overview', 'outside', model.load(root / 'projects/reef-house/plan.yaml').floors[1].rooms[0].name, dict(stand=[3000, 3000], look=[6000, 3000], floor=2))
                night, = see('outside', night=True)
                light = lambda im: sum(im.convert('L').resize((1, 1)).getpixel((0, 0)) for _ in range(1))
                for im in (over, out, room, stand, night): self.assertGreater(im.width, 900); self.assertGreater(len(im.convert('RGB').resize((90, 60)).getcolors(5400)), 300)
                self.assertLess(light(night), light(out) - 50)
                with self.assertRaisesRegex(mcp.Problem, 'no view "Cellar"'): see('Cellar')
            finally: tools.folder.cleanup()

    def test_mirror(self):
        """A selection and a whole building turned around: the doors go along, a corner kitchen and a corner sofa change hands, and undo brings all of it back."""
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            base = Path(folder)
            browser = launch(runtime)
            errors = []
            def opened(source):
                editor.write(model.load(source), base / 'editor.html')
                page = browser.new_page(viewport={'width': 1440, 'height': 900})
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.set_content((base / 'editor.html').read_text(encoding='utf-8'))
                page.set_default_timeout(5000)
                return page
            page = opened(root / 'projects/_starter/plan.yaml')
            text = lambda: page.evaluate('yaml()')
            first = text()
            page.evaluate('selected="walls-4";refresh()')              # a wall about its own middle: only what is in it turns around
            page.click('#mirrorDown')
            self.assertEqual(page.evaluate('[...plan.walls[4]]'), [4900, 150, 5000, 5850])
            self.assertEqual(page.evaluate('[plan.doors[0].at,plan.doors[0].swing,plan.doors[0].hinge]'), [[4900, 4000, 5000, 4800], 'right', 'bottom'])
            page.keyboard.press('Shift+V')
            self.assertEqual(page.evaluate('[plan.doors[0].at,plan.doors[0].hinge]'), [[4900, 1200, 5000, 2000], 'top'])
            page.keyboard.press('Control+z')
            page.keyboard.press('Control+z')
            self.assertEqual(text(), first)

            page.evaluate("""edit(()=>{plan.items=[{type:'sofa',model:'corner_sofa',at:[1000,1000,3000,2600]},{type:'chair',model:'dining_chair',at:[3200,1200,3700,1700],face:'left',angle:10},
                {type:'kitchen',at:[1000,3700,3400,5500],face:'up',model:['oven_unit','sink_unit','base_unit'],left:{model:['base_unit','drawer_unit']}}];picked=['items-0','items-1'];selected='items-0';refresh();})""")
            before = page.evaluate('structuredClone(plan.items)')
            page.keyboard.press('Shift+H')
            sofa, chair, kitchen = page.evaluate('plan.items')
            self.assertEqual((sofa['at'], sofa['flipped']), ([1700, 1000, 3700, 2600], True))
            self.assertEqual((chair['at'], chair['face'], chair['angle']), ([1000, 1200, 1500, 1700], 'right', -10))
            self.assertNotIn('flipped', chair)
            self.assertEqual(kitchen, before[2])
            self.assertEqual(page.evaluate('chosen().length'), 2)       # they are still chosen
            page.keyboard.press('Shift+H')
            self.assertEqual(page.evaluate('plan.items'), before)
            page.evaluate("picked=[];selected='items-2';refresh()")
            page.click('#mirrorAcross')
            kitchen = page.evaluate('plan.items[2]')
            self.assertEqual((kitchen['at'], kitchen['face'], kitchen['model'], kitchen['right']), ([1000, 3700, 3400, 5500], 'up', ['base_unit', 'sink_unit', 'oven_unit'], {'model': ['drawer_unit', 'base_unit']}))
            self.assertNotIn('left', kitchen)
            model.parse(yaml.safe_load(text()), root / 'projects/_starter/plan.yaml')

            # A corner sofa is an L on the plan, and shows its hand at once. The spots of a track change sides with a tick.
            shape = lambda: page.evaluate("(o=>symbol(o))(records().find(o=>o.id==='items-0'))")
            page.evaluate("selected='items-0';refresh()")
            was = shape()
            page.click('#mirrorAcross')
            self.assertNotEqual(shape(), was)
            page.click('#mirrorAcross')
            self.assertEqual(shape(), was)
            page.evaluate("edit(()=>{plan.fittings=[{type:'track',line:[500,2000,4500,2000]}];});layer='services';selected='fittings-0';refresh()")
            name = page.evaluate('plan.fittings[0].id')
            page.check('#svcFlipped')
            self.assertEqual(page.evaluate('plan.fittings'), [{'type': 'track', 'line': [500, 2000, 4500, 2000], 'id': name, 'flipped': True}])
            page.uncheck('#svcFlipped')
            self.assertEqual(page.evaluate('plan.fittings'), [{'type': 'track', 'line': [500, 2000, 4500, 2000], 'id': name}])
            page.evaluate("layer='objects';selected='';refresh()")

            # The tracing image turns around with the floor.
            page.evaluate("""()=>{const c=document.createElement('canvas');c.width=300;c.height=200;const g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,300,200);g.fillStyle='#f00';g.fillRect(0,0,100,200);
                edit(()=>{plan.reference={image:c.toDataURL('image/png'),mm_per_px:50,origin_px:[20,10]};});}""")
            traced = text()
            page.evaluate('mirrorFloor(0)')
            page.wait_for_function('!mirroring')
            reds = page.evaluate("""async()=>{const i=new Image();i.src=plan.reference.image;await i.decode();const c=document.createElement('canvas');c.width=300;c.height=200;const g=c.getContext('2d');g.drawImage(i,0,0);
                return [[...g.getImageData(20,50,1,1).data],[...g.getImageData(280,50,1,1).data],plan.reference.origin_px,M.X];}""")
            self.assertEqual(reds[:2], [[255, 255, 255, 255], [255, 0, 0, 255]])
            self.assertEqual(reds[2], [300 - 20 - reds[3] / 50, 10])   # the corner of the plan is on the same line of the drawing
            page.keyboard.press('Control+z')
            self.assertEqual(text(), traced)
            page.close()

            page = opened(root / 'tests/projects/reef-house/plan.yaml')      # two floors and a staircase
            first = text()
            page.click('#browseLevels')
            self.assertTrue(page.is_visible('#mirrorEveryRow'))
            page.click('#mirrorFloorAcross')
            page.wait_for_function('!mirroring')
            self.assertIn('All floors mirrored left to right', last_said(page).inner_text())
            stairs = page.evaluate('all.floors[0].stairs[0]')
            self.assertEqual((stairs['at'], stairs['up'], stairs.get('turn', 'right')), ([200, 200, 2300, 3400], 'up', 'left'))
            self.assertEqual(len(model.parse(yaml.safe_load(text()), root / 'tests/projects/reef-house/plan.yaml').floors), 2)
            page.keyboard.press('Control+z')
            self.assertEqual(text(), first)
            page.uncheck('#mirrorEvery')                               # one floor by itself, and a word about its stairs
            other = page.evaluate('JSON.stringify(all.floors[1])')
            self.assertEqual(page.evaluate('floor'), 0)
            page.click('#mirrorFloorDown')
            page.wait_for_function('!mirroring')
            self.assertIn('Check that stairs and lifts still meet', last_said(page).inner_text())
            self.assertEqual(page.evaluate('JSON.stringify(all.floors[1])'), other)
            self.assertEqual(errors, [])
            browser.close()

"""Run with python -m unittest discover -s tests -p editor_browser.py."""
from pathlib import Path
import tempfile
import unittest

from playwright.sync_api import expect, sync_playwright
from PIL import Image, ImageDraw
import yaml

from plan2tour import cad, editor, model


class EditorBrowser(unittest.TestCase):
    def test_materials(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(root / 'projects/_starter/plan.yaml'), html)
            browser = runtime.chromium.launch(args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
            page = browser.new_page(viewport=dict(width=1280, height=850))
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(html.read_text())
            page.click('#browseMaterials')
            expect(page.locator('#model')).to_be_visible()
            page.locator('[data-kind="wood"]').drag_to(page.locator('#targetWalls'))
            expect(page.locator('#finishHint')).to_contain_text('Oak')
            page.locator('#finishRotation').press('ArrowRight')
            page.click('#targetCeiling')
            page.click('[data-kind="marble"]')
            page.click('#targetFloor')
            texture = Path(folder) / 'sample.png'
            Image.new('RGB', (100, 100), '#bfd7af').save(texture)
            page.set_input_files('#textureFile', texture)
            expect(page.locator('#finishHint')).to_contain_text('Uploaded texture')
            page.click('#resetFinish')
            page.click('#undo')
            with page.expect_download() as download:
                page.click('#export')
            finishes = yaml.safe_load(download.value.path().read_text())['finishes']
            self.assertTrue(finishes['floor']['image'].startswith('data:image/jpeg;base64,'))
            self.assertEqual(finishes['wall']['rotation'], 1)
            self.assertEqual(finishes['ceil']['kind'], 'marble')
            tour = page.evaluate('offlineTour()')
            page.goto('about:blank')
            page.set_content(tour)
            self.assertEqual(errors, [])
            browser.close()

    def test_furniture_library(self):
        root = Path(__file__).resolve().parents[1]
        plan = model.load(root / 'projects/_starter/plan.yaml')
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(plan, html)
            browser = runtime.chromium.launch(args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
            page = browser.new_page(viewport=dict(width=1280, height=850))
            page.set_default_timeout(10000)
            page.set_content(html.read_text())
            page.click('#browseFurniture')
            chair = page.locator('[data-model="armchair"]')
            expect(chair.locator('img')).to_be_visible()
            page.fill('#catalogSearch', 'armchair')
            expect(page.locator('#catalogList button:visible')).to_have_count(1)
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
            page.click('#undo')
            page.click('#redo')
            with page.expect_download() as download:
                page.click('#export')
            item = yaml.safe_load(download.value.path().read_text())['items'][-1]
            self.assertEqual(item, dict(type='chair', model='armchair', at=[3300, 1900], face='right'))
            browser.close()

    def test_tour_buttons(self):
        root = Path(__file__).resolve().parents[1]
        plan = model.load(root / 'projects/_starter/plan.yaml')
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(plan, html)
            browser = runtime.chromium.launch()
            page = browser.new_page()
            page.set_default_timeout(8000)
            page.set_content(html.read_text())
            page.click('#generateTour')
            expect(page.locator('#previewTour')).to_be_visible()
            page.click('#closeTour')
            with page.expect_download() as download:
                page.click('#downloadTour')
            self.assertIn('const PLAN=', download.value.path().read_text())
            page.click('#closeTour')
            page.click('#publishTour')
            expect(page.locator('#offlineShare')).to_be_visible()
            expect(page.locator('#confirmPublish')).to_be_hidden()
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
            browser = runtime.chromium.launch()
            page = browser.new_page()
            page.set_content((base / 'editor.html').read_text())
            page.set_default_timeout(5000)
            page.evaluate("""text=>{
              const files=new DataTransfer();
              files.items.add(new File([text],'studio.dxf'));
              window.dispatchEvent(new DragEvent('drop',{dataTransfer:files}));
            }""", (base / 'studio.dxf').read_text())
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
            draft = yaml.safe_load(download.value.path().read_text())
            self.assertEqual(len(draft['walls']), 1)
            self.assertEqual(draft['reference']['mm_per_px'], 10)
            model.parse(draft, base / 'draft.yaml')
            browser.close()

    def test_editor(self):
        root = Path(__file__).resolve().parents[1]
        src = root / 'projects/_starter/plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(src), html)
            browser = runtime.chromium.launch(args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
            for width, height in [(1280, 800), (390, 844), (844, 390), (320, 568)]:
                with self.subTest(width=width):
                    phone = width < 1000
                    page = browser.new_page(viewport=dict(width=width, height=height),
                                            has_touch=phone, is_mobile=phone)
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.set_content(html.read_text())
                    click = page.tap if phone else page.click
                    page.set_default_timeout(5000)
                    sofa = page.locator('[data-id="items-0"] rect').first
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
                    click('#preview')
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
                        click('#export')
                    draft = yaml.safe_load(download.value.path().read_text())
                    self.assertEqual(draft['items'][0]['at'], [350, 600, 1250, 2600])
                    self.assertEqual(draft['rooms'][0]['size'], [4650, '~5700'])
                    self.assertEqual(draft['dimensions'][1]['mm'], 4650)
                    model.parse(draft, src)
                    self.assertEqual(errors, [])
                    page.close()
            browser.close()

    def test_floors_and_angles(self):
        root = Path(__file__).resolve().parents[1]
        src = root / 'projects/reef-house/plan.yaml'
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as runtime:
            html = Path(folder) / 'editor.html'
            editor.write(model.load(src), html)
            browser = runtime.chromium.launch(args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
            for width, height in [(1280, 800), (390, 844), (844, 390), (320, 568)]:
                with self.subTest(width=width):
                    page = browser.new_page(viewport=dict(width=width, height=height), has_touch=width < 1000, is_mobile=width < 1000)
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.set_content(html.read_text())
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
                        page.click('#export')
                    draft = yaml.safe_load(download.value.path().read_text())
                    self.assertEqual(draft['floors'][0]['rooms'][4]['shape'][0], [210, 5600])
                    page.select_option('#floor', '1')
                    page.click('#layer-objects')
                    page.select_option('#objects', 'doors-0')
                    page.select_option('#opens', 'wall')
                    page.click('#side')
                    page.click('#end')
                    page.click('#walk')
                    with page.expect_download() as download:
                        page.click('#export')
                    draft = yaml.safe_load(download.value.path().read_text())
                    self.assertEqual({k: draft['floors'][1]['doors'][0][k] for k in ('swing', 'hinge', 'slide')}, dict(swing='down', hinge='left', slide='wall'))
                    model.parse(draft, src)
                    self.assertEqual(errors, [])
                    page.close()
            browser.close()

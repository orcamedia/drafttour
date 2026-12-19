"""Run with python -m unittest discover -s tests -p editor_browser.py."""
from pathlib import Path
import tempfile
import unittest

from playwright.sync_api import expect, sync_playwright
import yaml

from plan2tour import editor, model


class EditorBrowser(unittest.TestCase):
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
                    model.parse(draft, src)
                    self.assertEqual(errors, [])
                    page.close()
            browser.close()

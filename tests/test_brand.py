"""Firm name, logo and disclaimer on the sheets and the tour."""
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree
from PIL import Image
import ezdxf
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from drafttour import brand, cad, model, packet, schedule, web

STARTER = ROOT / 'projects/_starter/plan.yaml'


def logo(path):
    Image.new('RGB', (80, 40), '#8a5622').save(path)


class Brand(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name)
        self.raw = yaml.safe_load(STARTER.read_text(encoding='utf-8'))
        (self.home / 'mark.png').write_bytes(b'')
        logo(self.home / 'mark.png')

    def load(self, **brand):
        raw = dict(self.raw, brand=brand)
        path = self.home / 'plan.yaml'
        path.write_text(yaml.safe_dump(raw), encoding='utf-8')
        return model.load(path, self.home)

    def test_brand_reaches_the_tour_and_sheets(self):
        m = self.load(firm='Acme <Architects>', logo='mark.png', disclaimer='Check sizes on site.')
        self.assertEqual(m.brand['firm'], 'Acme <Architects>')
        tour = self.home / 'tour.html'
        web.write(m, tour)
        page = tour.read_text(encoding='utf-8')
        self.assertIn('Acme &lt;Architects&gt;', page)
        self.assertIn('Check sizes on site.', page)
        self.assertIn('data:image/png;base64,', page)
        self.assertNotIn('{{BRAND}}', page)
        self.assertNotIn('{{DISCLAIMER}}', page)
        cad.draw(m, self.home, 'sheet')
        texts = [e.dxf.text for e in ezdxf.readfile(self.home / 'sheet.dxf').paperspace('A3 Sheet') if e.dxftype() == 'TEXT']
        self.assertIn('Acme <Architects>', texts)
        self.assertTrue(any('Check sizes on site.' in t for t in texts))
        self.assertGreater((self.home / 'sheet.png').stat().st_size, 1000)
        fig = schedule.sheet(m, schedule.rows(m), schedule.rows(m), False, 1, 1)
        shown = [t.get_text() for t in fig.axes[0].texts]
        self.assertTrue(any('Acme <Architects>' in t for t in shown))
        self.assertIn('Check sizes on site.', shown)

    def test_long_disclaimer_is_not_cut(self):
        note = ('All sizes must be checked on site before any work starts. ' * 5)[:280].strip()
        m = self.load(disclaimer=note)
        cad.draw(m, self.home, 'sheet')
        texts = [e for e in ezdxf.readfile(self.home / 'sheet.dxf').paperspace('A3 Sheet') if e.dxftype() == 'TEXT']
        self.assertIn(note, ' '.join(e.dxf.text for e in texts))
        self.assertGreater(min(e.dxf.insert.y for e in texts), 12)     # above the frame
        shown = schedule.sheet(m, schedule.rows(m), schedule.rows(m), False, 1, 1).axes[0].texts
        self.assertIn(note, ' '.join(t.get_text() for t in shown))
        self.assertGreater(min(t.get_position()[1] for t in shown), 12)

    def test_logo_stays_in_the_project(self):
        outside = self.home.parent / 'secret.png'
        logo(outside)
        self.addCleanup(outside.unlink)
        (self.home / 'link.png').symlink_to(outside)
        for name in ('../secret.png', str(outside), 'link.png', 'missing.png'):
            with self.assertRaisesRegex(model.PlanError, 'brand.logo|inside the project'):
                self.load(logo=name)

    def test_logo_fits_its_place(self):
        Image.new('RGB', (600, 100)).save(self.home / 'wide.png')
        Image.new('RGB', (100, 300)).save(self.home / 'tall.png')
        self.assertEqual([round(v, 1) for v in brand.fit(self.load(logo='wide.png'), 11, 30)], [30, 5])
        self.assertEqual([round(v, 1) for v in brand.fit(self.load(logo='tall.png'), 11, 30)], [3.7, 11])
        m = self.load(logo='wide.png', firm='Acme\n  Architects')
        self.assertEqual(m.brand['firm'], 'Acme Architects')
        cad.draw(m, self.home, 'wide')
        text = next(e for e in ezdxf.readfile(self.home / 'wide.dxf').paperspace('A3 Sheet') if e.dxftype() == 'TEXT' and e.dxf.text == 'Acme Architects')
        self.assertGreater(text.dxf.insert.x, 324 + 30)

    def test_brand_reaches_the_client_packet(self):
        page = packet.studio_page(self.load(firm='Acme </script>', logo='mark.png', disclaimer='Check sizes on site.')).decode()
        data = json.loads(page.split('<script id="payload" type="application/json">')[1].split('</script>')[0])
        self.assertEqual((data['brand']['firm'], data['brand']['disclaimer']), ('Acme </script>', 'Check sizes on site.'))
        self.assertTrue(data['brand']['logo'].startswith('data:image/png;base64,'))

    def test_unknown_brand_setting(self):
        with self.assertRaisesRegex(model.PlanError, 'unknown setting'):
            self.load(firm='Acme', colour='red')

    def test_studio_has_one_logo_and_one_walnut(self):
        sys.path.insert(0, str(ROOT / 'tools'))
        self.addCleanup(sys.path.remove, str(ROOT / 'tools'))
        import retone
        icons = set()
        for name in ('index', 'home', 'library', 'login', 'closed'):
            page = (ROOT / f'drafttour/editor/{name}.html').read_text(encoding='utf-8')
            icons.add(re.search(r'<link rel="icon" href="([^"]+)">', page)[1])
            for step, light, dark in re.findall(r'--walnut-(\d+):light-dark\((#\w+),(#\w+)\)', page):
                self.assertEqual((light, dark), retone.pair('walnut', int(step)), f'{name}: walnut {step}')
            self.assertIn('aria-label="DraftTour"', brand.studio(page))
        self.assertEqual(len(icons), 1)
        ElementTree.fromstring(unquote(icons.pop().split(',', 1)[1]))
        # the app icon has the walnut of the page's icon, and a drawing of its own for the small sizes
        for name in ('icon', 'icon-small'):
            with Image.open(ROOT / f'mac/{name}.png') as picture:
                self.assertEqual(picture.size, (1024, 1024))
                self.assertIn((0xc9, 0x7f, 0x4e, 255), [c for _, c in picture.convert('RGBA').getcolors(1 << 20)])

    def test_plain_plan_has_no_brand_mark(self):
        m = model.load(STARTER)
        self.assertEqual(m.brand, {})
        tour = self.home / 'plain.html'
        web.write(m, tour)
        page = tour.read_text(encoding='utf-8')
        self.assertNotIn('class="brand"', page)
        self.assertNotIn('class="disclaimer"', page)

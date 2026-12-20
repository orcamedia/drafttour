"""Firm name, logo and disclaimer on the sheets and the tour."""
import io
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image
import ezdxf
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plan2tour import cad, model, schedule, web

STARTER = ROOT / 'projects/_starter/plan.yaml'


def logo(path):
    Image.new('RGB', (80, 40), '#8a5622').save(path)


class Brand(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name)
        self.raw = yaml.safe_load(STARTER.read_text())
        (self.home / 'mark.png').write_bytes(b'')
        logo(self.home / 'mark.png')

    def load(self, **brand):
        raw = dict(self.raw, brand=brand)
        path = self.home / 'plan.yaml'
        path.write_text(yaml.safe_dump(raw))
        return model.load(path, self.home)

    def test_brand_reaches_the_tour_and_sheets(self):
        m = self.load(firm='Acme <Architects>', logo='mark.png', disclaimer='Check sizes on site.')
        self.assertEqual(m.brand['firm'], 'Acme <Architects>')
        tour = self.home / 'tour.html'
        web.write(m, tour)
        page = tour.read_text()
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

    def test_unknown_brand_setting(self):
        with self.assertRaisesRegex(model.PlanError, 'unknown setting'):
            self.load(firm='Acme', colour='red')

    def test_plain_plan_has_no_brand_mark(self):
        m = model.load(STARTER)
        self.assertEqual(m.brand, {})
        tour = self.home / 'plain.html'
        web.write(m, tour)
        page = tour.read_text()
        self.assertNotIn('class="brand"', page)
        self.assertNotIn('class="disclaimer"', page)

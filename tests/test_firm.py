import base64
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import ezdxf
from PIL import Image

from drafttour import brand, cad, firm, model, output, places, schedule, studio, workspace

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / 'projects/_starter/plan.yaml'


def data_logo(color='#105e57'):
    out = io.BytesIO()
    Image.new('RGB', (80, 40), color).save(out, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode()


class Firm(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name)
        self.folder = self.top / 'firm'

    def plan(self, extra=''):
        home = self.top / 'projects/flat'
        home.mkdir(parents=True, exist_ok=True)
        (home / 'plan.yaml').write_text(STARTER.read_text(encoding='utf-8') + extra)
        return home

    def lines(self, m):
        cad.draw(m, self.top, 'sheet')
        cad_text = [e for e in ezdxf.readfile(self.top / 'sheet.dxf').paperspace('A3 Sheet') if e.dxftype() == 'TEXT']
        table = schedule.sheet(m, schedule.rows(m), schedule.rows(m), False, 1, 1).axes[0].texts
        self.assertGreater(min(e.dxf.insert.y for e in cad_text), 12)
        self.assertGreater(min(t.get_position()[1] for t in table), 12)
        return [e.dxf.text for e in cad_text], [t.get_text() for t in table]

    def test_saving_and_changing(self):
        self.assertEqual(firm.load(self.folder), {})
        firm.save(self.folder, dict(firm=' Acme\n Architects ', disclaimer='', site_check=True, logo=data_logo()))
        mine = firm.load(self.folder)
        self.assertEqual(mine['firm'], 'Acme Architects')
        self.assertTrue(brand.data_uri(type('M', (), dict(brand=mine))).startswith('data:image/png'))
        firm.save(self.folder, dict(firm='Acme', site_check=False))                      # the logo stays
        self.assertEqual((firm.load(self.folder)['logo'], firm.load(self.folder)['site_check']), (mine['logo'], False))
        firm.save(self.folder, dict(firm='Acme', logo=data_logo('#aa3311')))
        self.assertEqual(len(list(self.folder.glob('logo-*'))), 1)
        before = (self.folder / 'firm.yaml').read_text(encoding='utf-8')
        for wrong in (dict(firm='x' * 81), dict(logo='data:image/png;base64,YWJj'), dict(logo='../secret.png'), dict(logo='data:text/html;base64,YWJj')):
            with self.assertRaises(ValueError):
                firm.save(self.folder, wrong)
        self.assertEqual((self.folder / 'firm.yaml').read_text(encoding='utf-8'), before)
        firm.save(self.folder, dict(firm='', logo=''))
        self.assertEqual(firm.load(self.folder), {})
        self.assertEqual([p.name for p in self.folder.iterdir()], ['firm.yaml'])

    def test_a_project_never_mixes_two_firms(self):
        firm.save(self.folder, dict(firm='Acme', disclaimer='Ours.', logo=data_logo()))
        profile = firm.load(self.folder)
        m = firm.use(model.load(STARTER), profile)
        self.assertEqual(m.brand['firm'], 'Acme')
        self.assertEqual(firm.use(m, dict(firm='Later')).brand['firm'], 'Later')
        home = self.plan('\nbrand: {firm: Other}\n')
        m = firm.use(model.load(home / 'plan.yaml'), profile)
        self.assertEqual(m.brand, dict(firm='Other'))
        m = firm.use(model.load(ROOT / 'tests/projects/reef-house/plan.yaml'), profile)
        self.assertEqual({f.brand['firm'] for f in m.floors}, {'Acme'})

    def test_the_line_about_sizes(self):
        m = model.load(STARTER)
        note = ('Every drawing here is for planning only, not for work. ' * 6)[:280].strip()
        for mark, shown in [({}, 1), (dict(disclaimer=note), 1), (dict(disclaimer=note, site_check=False), 0), (dict(site_check=False), 0), (dict(disclaimer='Note: ' + brand.SITE), 0)]:
            m.brand = mark
            for texts in self.lines(m):
                self.assertEqual(sum(t == brand.SITE for t in texts), shown, mark)
                self.assertIn(mark.get('disclaimer', ''), ' '.join(texts))
        m.brand = dict(site_check=False)
        self.assertIn('turned off', output.write(m, STARTER.parent, self.top / 'out', 'x').warnings[-1])
        with self.assertRaisesRegex(model.PlanError, 'true or false'):
            model.load(self.plan('\nbrand: {site_check: maybe}\n') / 'plan.yaml')

    def test_a_logo_chosen_in_the_editor_becomes_a_file(self):
        home = self.plan()
        seen = workspace.version(home / 'plan.yaml')
        workspace.save(home, (home / 'plan.yaml').read_text(encoding='utf-8') + '\nbrand: ' + json.dumps(dict(firm='Other', logo=data_logo())) + '\n', seen)
        self.assertNotIn('data:', (home / 'plan.yaml').read_text(encoding='utf-8'))
        mark = model.load(home / 'plan.yaml').brand
        self.assertEqual(mark['path'].parent.name, 'brand')
        copy = workspace.create(self.top / 'projects', 'Copy', (home / 'plan.yaml').read_text(encoding='utf-8'), home)
        self.assertEqual(model.load(self.top / 'projects' / copy / 'plan.yaml').brand['logo'], mark['logo'])

    def test_studio_uses_it_and_reports_a_broken_one(self):
        home = self.plan()
        desk = studio.Desk(places.Shelf(home.parent, firm=self.folder), None)
        desk.save_firm(json.dumps(dict(firm='Acme </script>')))
        session = desk.studio('flat')
        self.assertIn(b'Acme &lt;/script&gt;', session.build(STARTER.read_text(encoding='utf-8'))[0])
        self.assertNotIn(b'Acme </script>', session.editor())
        self.assertNotIn(b'Acme </script>', desk.home())
        (self.folder / 'firm.yaml').write_text('colour: red', encoding='utf-8')
        self.assertIn(b'cannot be used', desk.home())
        self.assertTrue(session.editor())                  # still possible to edit
        job = json.dumps(dict(version=workspace.version(home / 'plan.yaml')))
        with self.assertRaisesRegex(studio.StudioError, 'firm profile'):
            session.build_files(job)
        desk.save_firm(json.dumps(dict(firm='Acme')))      # saving the form again repairs it
        self.assertIn('flat-tour.html', session.build_files(job)['files'][-1]['name'])

    def test_command_line(self):
        firm.save(self.top / 'data/firm', dict(firm='Acme'))
        run = lambda *a: subprocess.run([sys.executable, ROOT / 'build.py', *a], capture_output=True, text=True, encoding='utf-8', env={**os.environ, 'DRAFTTOUR_HOME': str(self.top / 'data')})
        self.assertEqual(run('--new', 'Flat').returncode, 0)
        self.assertEqual(run('flat').returncode, 0)
        self.assertIn('<span>Acme</span>', (self.top / 'data/projects/flat/output/flat-tour.html').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from drafttour import editor, model, web

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'


class Parametric(unittest.TestCase):
    def test_invalid_parameters(self):
        plan = model.read_yaml(START.read_text(encoding='utf-8'))
        spec = dict(panel=22, rows=3, columns=3, doors=2, drawers=1, feet=0)
        item = dict(type='cabinet', at=[200, 200, 1400, 600], height=1200, parametric=spec)
        invalid = [dict(parametric=dict(spec, **change)) for change in (
            dict(rows=True), dict(columns=2.3), dict(doors=9), dict(drawers=-1), dict(panel=10),
            dict(feet=400), dict(unknown=1), dict(columns=9))]
        invalid += [dict(height=2900), dict(height='1000'), dict(material=[]), dict(model='desk'),
                    dict(parametric=None), dict(at=[100, 200, 400, 500]), dict(type='box'),
                    dict(type='table', parametric=dict(panel=30, leg=80, inset=120))]
        for change in invalid:
            with self.subTest(change=change), self.assertRaisesRegex(model.PlanError, 'parametric|item 1[.]height'):
                model.parse(dict(plan, items=[item | change]), START)

    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(START), page)
            draft = subprocess.check_output(['node', ROOT/'tests/editor.cjs', page, 'parametric'],
                                            text=True, timeout=45)
            path = page.with_suffix('.yaml')
            path.write_text(draft, encoding='utf-8')
            m = model.load(path)
            cabinet, table = web.data(m, m.floors)['items'][-2:]
            self.assertEqual((cabinet['w'], cabinet['l'], cabinet['height']), (1500, 420, 800))
            self.assertEqual(cabinet['parametric']['drawers'], 2)
            self.assertTrue(cabinet['detail'])
            self.assertEqual(table['parametric']['inset'], 70)
            self.assertEqual(table['seats'], 0)
            self.assertFalse(table['detail'])
            editor.write(m, page)

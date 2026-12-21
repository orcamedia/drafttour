import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

import yaml

from plan2tour import editor, model, packet

ROOT = Path(__file__).resolve().parents[1]


class Pricing(unittest.TestCase):
    def test_validation(self):
        path = ROOT / 'projects/_starter/plan.yaml'
        raw = yaml.safe_load(path.read_text(encoding='utf-8'))
        for settings in [None, {'currency': 'usd'}, {'tax': 101}, {'installation': -1},
                         {'other': float('inf')}, {'prices': {'type:bed': 1.001}},
                         {'prices': {'sofa': 5}}, {'share': 'yes'}, {'budget': True}, {'unknown': 5}]:
            with self.subTest(settings=settings), self.assertRaisesRegex(model.PlanError, 'pricing'):
                model.parse(dict(raw, pricing=settings), path)

    @unittest.skipUnless(shutil.which('node'), 'requires Node')
    def test_editor(self):
        for name in ['_starter', 'reef-house']:
            path = ROOT / 'projects' / name / 'plan.yaml'
            with self.subTest(project=name), tempfile.TemporaryDirectory() as folder:
                page = Path(folder) / 'editor.html'
                editor.write(model.load(path), page)
                draft = subprocess.check_output(['node', ROOT/'tests/editor.cjs', page, 'pricing'], text=True, encoding='utf-8', timeout=45)
                m = model.parse(model.read_yaml(draft), path)
                self.assertEqual(m.pricing['budget'], 123456.78)
                self.assertEqual(m.pricing['currency'], 'MVR')
                self.assertTrue(m.pricing['share'])

    def test_packet_opt_in(self):
        m = model.load(ROOT/'projects/_starter/plan.yaml')
        m.pricing = dict(currency='MVR', budget=123456.78, prices={'type:sofa': 100, 'model:unused': 123})
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            (out/'plan.png').write_bytes(b'png')
            (out/'plan.pdf').write_bytes(b'pdf')
            (out/'tour.html').write_text('tour', encoding='utf-8')
            dest = out/'client.html'

            def build():
                packet.write(m, dest, out/'tour.html', [(out, 'plan')])
                return json.loads(re.search(r'<script id="payload" type="application/json">(.*?)</script>', dest.read_text(encoding='utf-8'))[1])

            self.assertNotIn('pricing', build())
            m.pricing['share'] = True
            report = build()['pricing']
            self.assertEqual(report, {'currency': 'MVR', 'prices': {'type:sofa': 100}})
            if shutil.which('node'):
                subprocess.run(['node', ROOT/'tests/packet.cjs', dest], check=True, timeout=20)

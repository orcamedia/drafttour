from pathlib import Path
import json
import xml.etree.ElementTree as ET
import shutil
import subprocess
import tempfile
import unittest

import ezdxf
from drafttour import cad, editor, model, web

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'


class Services(unittest.TestCase):
    def test_validation(self):
        raw = model.read_yaml(START.read_text())
        for entry in [dict(type='switch', line=[0, 0, 0, 1]), dict(type='wrong', at=[0, 1]),
                      dict(type='cold', line=[1, 1, 1, 1]), dict(type='tap', at=[1, 2], label=3),
                      dict(type='outlet', at=[1, 2], line=[1, 2, 3, 4]), dict(type='wire', line=[2, 'x', 0, 1])]:
            with self.subTest(entry=entry), self.assertRaisesRegex(model.PlanError, 'service 1'):
                model.parse(dict(raw, services=[entry]), START)

    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_editor_to_cad(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            page = out / 'editor.html'
            editor.write(model.load(START), page)
            draft = subprocess.check_output(['node', ROOT/'tests/editor.cjs', page, 'services'], text=True, timeout=45)
            data = json.loads(draft)
            self.assertEqual(ET.fromstring(data['sheet']).tag, '{http://www.w3.org/2000/svg}svg')
            m = model.parse(model.read_yaml(data['saved']), out/'plan.yaml')
            self.assertEqual(m.services[0]['label'], 'C1 <test>'); self.assertEqual([m.services[0].get(k) for k in ('height', 'count', 'amps')], [450, 2, None])
            self.assertEqual(m.services[1]['line'], [500, 600, 1500, 800])
            hung = web.data(m, m.floors)['fittings']
            self.assertEqual(next(f for f in hung if f['type'] == 'pendant' and f.get('height') == 2150)['v'], 1)
            self.assertEqual(hung[-6:], [dict(type='duct', line=[1000, 2500, 3400, 2500], width=300, drop=150), dict(type='aircon', at=[2500, 3000], drop=60),
                                         dict(type='tray', line=[1000, 3200, 1000, 4400], width=300, drop=250),
                                         dict(type='beam', line=[1000, 3600, 3000, 3600], width=200, drop=0, depth=300),
                                         dict(type='track', line=[1200, 4000, 3200, 4000], drop=300), dict(type='downlight', at=[3600, 4000], surface=90)])
            cad.draw(m, out, 'services')
            doc = ezdxf.readfile(out/'services.dxf')
            for name in ('E-POWER', 'P-PIPE', 'E-LIGHT', 'M-HVAC', 'S-BEAM'):
                self.assertTrue(doc.layers.get(name).is_off())
                self.assertTrue(any(e.dxf.layer == name for e in doc.modelspace()))

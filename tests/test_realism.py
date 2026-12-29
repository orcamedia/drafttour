import base64
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from drafttour import editor, model, web

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'projects/_starter/plan.yaml'


def panorama():
    header = b'#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 8 +X 16\n'
    rows = [bytes([2, 2, 0, 16, 144, 128, 144, 64, 144, 32, 144, 129])] * 7
    rows.append(rows[0][:-1] + bytes([130]))
    return 'data:image/vnd.radiance;base64,' + base64.b64encode(header + b''.join(rows)).decode()


class Realism(unittest.TestCase):
    def test_validation(self):
        raw = model.read_yaml(PLAN.read_text())
        for env in [dict(preset="bogus"), dict(preset="coast", image=panorama()), dict(rotation=-1), dict(occlusion=2), dict(contact=True), dict(image='https://example.org'), dict(unknown=1)]:
            with self.subTest(env=env), self.assertRaisesRegex(model.PlanError, 'environment'):
                model.parse(dict(raw, environment=env), PLAN)
        for key, value in [('roughness', 1.2), ('metalness', -1), ('relief', 4), ('normal', 'url'), ('roughness_map', False)]:
            finish = dict(kind='paint', color='#ffffff', scale=1, rotation=0)
            finish[key] = value
            with self.subTest(key=key), self.assertRaisesRegex(model.PlanError, key):
                model.parse(dict(raw, finishes=dict(floor=finish)), PLAN)

    @unittest.skipUnless(shutil.which('node'), 'Node needed for editor')
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            path = page.with_suffix('.yaml')
            path.write_text(PLAN.read_text() + '\nenvironment: {rotation: 90, intensity: 0.75, image: "' + panorama() + '"}\n')
            editor.write(model.load(path), page)
            draft = subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'realism'], text=True)
            data = web.whole(model.parse(model.read_yaml(draft), path))
            self.assertEqual(data['environment']['image'], panorama())
            self.assertEqual(data['environment']['rotation'], 180)
            self.assertEqual(data['environment']['contact'], .68)
            floor = data['floors'][0]['finishes']['floor']
            self.assertEqual(floor['metalness'], .42)
            self.assertEqual(floor['relief'], 1.25)

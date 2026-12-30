import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile

from PIL import Image

from drafttour import editor, model, pwa

ROOT = Path(__file__).resolve().parents[1]


class MobileEditor(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Capture tests use Node')
    def test_capture(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'photos.zip'
            subprocess.run(['node', ROOT/'tests/capture.cjs', output], check=True, timeout=30)
            with zipfile.ZipFile(output) as archive:
                self.assertIsNone(archive.testzip())
                data = json.loads(archive.read('capture.json'))
                self.assertEqual(data['name'], 'Suite à deux')
                self.assertEqual(data['reference'], {'feature': 'Door', 'mm': 900})
                self.assertEqual(data['room'], 'Bedroom')
                self.assertEqual([p['pass'] for p in data['photos']], ['Eye level', 'Low'])
                self.assertEqual([archive.read(p['file']) for p in data['photos']], [b'retake', b'keep'])
                self.assertNotIn('thumb', data['photos'][0])

    def test_bundle(self):
        m = model.load(ROOT/'projects/_starter/plan.yaml')
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)/'app'
            pwa.write(m, out)
            manifest = json.loads((out/'manifest.webmanifest').read_text(encoding='utf-8'))
            self.assertEqual(manifest['scope'], './')
            self.assertEqual(manifest['display'], 'standalone')
            page = (out/manifest['start_url']).read_text(encoding='utf-8')
            self.assertIn('rel="manifest"', page)
            self.assertNotIn('"studio": {"token"', page)
            self.assertIn('id="deviceProjects"', page)
            self.assertIn('id="mobileFurniture"', page)
            self.assertEqual(page.count('id="openCapture"'), 1)
            self.assertIn('setupCapture();', page)
            self.assertEqual(page.count('id="exportModel"'), 1)
            for icon in manifest['icons']:
                with Image.open(out/icon['src']) as image:
                    self.assertEqual(icon['sizes'], '%dx%d' % image.size)
            if shutil.which('node'):
                subprocess.run(['node', ROOT/'tests/pwa.cjs', out], check=True, timeout=30)
                subprocess.run(['node', ROOT/'tests/editor.cjs', out/'index.html', 'mobile'], check=True, timeout=30)
            old = (out/'sw.js').read_bytes()
            m.name = 'Updated project'
            pwa.write(m, out)
            self.assertNotEqual(old, (out/'sw.js').read_bytes())
            editor.write(m, out/'standalone.html')
            self.assertNotIn('rel="manifest"', (out/'standalone.html').read_text(encoding='utf-8'))
            with self.assertRaises(ValueError):
                editor.write(m, out/'unsafe.html', studio={'token': 'private'}, pwa=True)

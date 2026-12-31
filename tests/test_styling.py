"""Room styling in the standalone editor, including saved plan validation."""
import shutil
import subprocess
import tempfile
import unittest

import yaml

from drafttour import model
from tests.test_decorate import ROOT, empty_editor


class Styling(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node needed for Studio')
    def test_makeover(self):
        with tempfile.TemporaryDirectory() as folder:
            page = empty_editor(folder)
            draft = subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'styling'],
                                            text=True, encoding='utf-8', timeout=60)
            raw = yaml.safe_load(draft)
            src = page.with_suffix('.yaml')
            model.parse(raw, src)
            original = yaml.safe_load(src.read_text(encoding='utf-8'))
            self.assertEqual([item['model'] for item in raw['items']],
                             ['reed_loveseat', 'reed_coffee_table', 'reed_floor_lamp', 'reed_potted_palm'])
            self.assertEqual([w['room'] for w in raw['wall_finishes']], ['Living room'])
            self.assertEqual(raw['rooms'][0]['floor']['kind'], 'wood')
            for before, after in zip(original['rooms'][1:], raw['rooms'][1:]):
                self.assertEqual(before.get('floor'), after.get('floor'))
            for key in ('palette', 'lighting', 'finishes'):
                self.assertEqual(original.get(key), raw.get(key))

    @unittest.skipUnless(shutil.which('node'), 'Node needed for Studio')
    def test_photo_makeover(self):
        with tempfile.TemporaryDirectory() as folder:
            page = empty_editor(folder)
            draft = subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'reference'],
                                            text=True, encoding='utf-8', timeout=60)
            self.assertNotIn('data:image', draft)
            self.assertNotIn('private.jpg', draft)
            raw = yaml.safe_load(draft)
            model.parse(raw, page.with_suffix('.yaml'))
            self.assertEqual(raw['rooms'][0]['floor']['kind'], 'tile')
            self.assertEqual(raw['rooms'][0]['floor']['color'], '#b18c62')
            self.assertEqual(raw['wall_finishes'][0]['color'], '#d2eee7')
            self.assertEqual(raw['items'][0]['colors']['fabric'], '#478259')
            self.assertEqual(raw['items'][1]['colors']['oak'], '#927452')

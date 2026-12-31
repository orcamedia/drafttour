"""Feet and inches in Studio: what is typed and shown, and that no new number field is forgotten."""
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Number fields that hold no length: counts, angles, scales, a lens. A new field with a length gets data-mm in its place.
PLAIN = {'sunLat', 'sunLon', 'sunZone', 'modelAngle', 'pf-rows', 'pf-columns', 'pf-doors', 'pf-drawers', 'pf-fronts', 'draftAngle', 'pdfScale', 'spNorth', 'roomMinimum', 'ouPitch', 'ouStepsAlong'}
DECIDES = {'services.js': 1, 'lightfile.js': 1, 'shape.js': 1, 'roomview.js': 1, 'cabinetry.js': 1, 'structure.js': 1, 'basics.js': 2, 'niches.js': 1, 'ceilingcurves.js': 1}     # helpers that choose, seats and degrees, the number of doors in a cabinet, of shelves in a niche and of waves in a ceiling


class Units(unittest.TestCase):
    def test_lengths(self):
        run = subprocess.run(['node', ROOT / 'tests/units.cjs', ROOT / 'drafttour/editor/units.js'], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_every_number_field_says_whether_it_is_a_length(self):
        for file in ('index.html', 'library.html'):
            for field in re.findall(r'<input[^>]*type="number"[^>]*>', (ROOT / 'drafttour/editor' / file).read_text(encoding='utf-8')):
                name = re.search(r'id="([^"]+)"', field)[1]
                self.assertEqual('data-mm' in field, name not in PLAIN, f'{name} in {file}: add data-mm when it is a length, or name it in PLAIN')
        for file in sorted((ROOT / 'drafttour/editor').glob('*.js')):
            text = file.read_text(encoding='utf-8')
            without = len(re.findall(r'type="number"(?! data-mm)', text))
            self.assertEqual(without, DECIDES.get(file.name, 0), f'{file.name}: a number field needs data-mm when it is a length')


if __name__ == '__main__':
    unittest.main()

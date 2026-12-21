"""The import skill: its helper, the PDF import it uses, and its links."""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from drafttour import cad, dxf, model

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / '.agents/skills/drafttour-import'


class ImportSkill(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.base = Path(temp.name)
        cad.draw(model.load(ROOT / 'projects/lagoon-apartment/plan.yaml'), cls.base, 'flat', 75)
        Image.effect_noise((1400, 1000), 60).convert('RGB').save(cls.base / 'scan.pdf')

    def run_it(self, script, *args, fails=False):
        made = subprocess.run([sys.executable, script, *map(str, args)], capture_output=True, text=True, encoding='utf-8', timeout=180)
        self.assertEqual(bool(made.returncode), fails, made.stdout + made.stderr)
        self.assertNotIn('Traceback', made.stderr)
        return made.stdout + made.stderr

    def look(self, *args, **more):
        return self.run_it(SKILL / 'scripts/look.py', *args, '--out', self.base / 'look', **more)

    def test_look(self):
        said = self.look(self.base / 'flat.pdf', '--scale', 75)
        self.assertIn('420 x 297 mm', said)
        self.assertIn('lines, so it can be imported', said)
        self.assertRegex(said, r'Grey filled +wall')
        self.assertTrue((self.base / 'look/layers.png').is_file())
        per = float(re.search(r'([\d.]+) at 1:75', said)[1])
        with Image.open(self.base / 'look/view.png') as view:
            self.assertAlmostEqual(per * max(view.size), 420 * 75, delta=20)
        self.assertRegex(self.look(self.base / 'flat.dxf'), r'A-WALL +wall')
        self.assertIn('has to be traced', self.look(self.base / 'scan.pdf'))
        self.assertIn('starts at pixel 1654, 0', self.look(self.base / 'flat.png', '--crop', '50,0,100,50'))
        with Image.open(self.base / 'look/view.png') as view:                          # the enlarged part did not replace the page
            self.assertGreater(view.width, view.height)
        said = self.look(self.base / 'flat.png', '--row', 50, '--mm-per-px', 6.35)
        walls = [tuple(map(float, r)) for r in re.findall(r'\( *\d+\) +(\d+) - (\d+)', said)]
        self.assertTrue(any(abs(d - a - 15000) < 30 for a, _ in walls for _, d in walls), said)
        self.look(self.base / 'flat.png', '--row', 50, '--column', 20, fails=True)
        self.assertIn('exact positions', self.look(self.base / 'flat.dxf', '--row', 50, fails=True))
        (self.base / 'bad.pdf').write_bytes(b'%PDF-1.4 cut off')
        self.assertIn('cannot be read', self.look(self.base / 'bad.pdf', fails=True))
        self.look(self.base / 'flat.pdf', '--crop', '50,0,20,50', fails=True)

    def test_pdf_on_the_command_line(self):
        build = lambda *args, **more: self.run_it(ROOT / 'build.py', '--projects', self.base / 'p', *args, **more)
        before = dict(scale=('--scale', 75), crop=('--crop', '0,0,75,100'))
        said = build('--new', 'From PDF', '--pdf', self.base / 'flat.pdf', *before['scale'], *before['crop'])
        self.assertIn('15000 x 10200 mm', said)
        home = self.base / 'p/from-pdf'
        m, want = model.load(home / 'plan.yaml'), dxf.read(self.base / 'flat.dxf')
        self.assertEqual((len(m.doors), len(m.windows)), (len(want.doors), len(want.windows)))
        picture = Image.open(home / m.reference['image']).convert('L')       # the page lies under the plan
        at = lambda x, d: picture.getpixel(tuple(round(o + v / m.reference['mm_per_px']) for o, v in zip(m.reference['origin_px'], (x, d))))
        self.assertTrue(at(100, 100) < 200 and at(-300, -300) > 200)
        self.assertTrue((home / 'output/check-against-original.png').is_file())
        said = build('--new', 'No glass', '--pdf', self.base / 'flat.pdf', *before['scale'], *before['crop'], '--layer', 'Blue lines 0.5=ignore')
        self.assertIn('0 windows', said)
        self.assertIn('it is a scan', build('--new', 'Scan', '--pdf', self.base / 'scan.pdf', '--scale', 100, fails=True))
        self.assertFalse((self.base / 'p/scan').exists())
        for wrong in (('--pdf', self.base / 'flat.pdf'), ('--pdf', self.base / 'flat.pdf', '--scale', 0), ('--pdf', self.base / 'flat.pdf', '--scale', 75, '--crop', '1,2,3'),
                      ('--pdf', self.base / 'flat.pdf', '--scale', 75, '--page', 4), ('--pdf', self.base / 'gone.pdf', '--scale', 75)):
            build('--new', 'Wrong', *wrong, fails=True)
        self.assertFalse((self.base / 'p/wrong').exists())

    def test_the_guide(self):
        text = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
        self.assertRegex(text, r'\A---\nname: drafttour-import\ndescription: .{40,1024}\n---\n')
        for link in re.findall(r'\]\(([^)#]+)', text):
            self.assertTrue((SKILL / link).exists(), link)
        options = self.run_it(ROOT / 'build.py', '--help') + self.run_it(SKILL / 'scripts/look.py', '--help')
        for option in set(re.findall(r'(--[a-z][a-z-]+)', text)):
            self.assertIn(option, options)
        for kind in re.findall(r'--layer "NAME=(\w+)"', text):
            self.assertIn(kind, dxf.KINDS)


if __name__ == '__main__':
    unittest.main()

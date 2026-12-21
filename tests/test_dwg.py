"""DWG import, with stand-ins for the two converters."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from drafttour import cad, dwg, dxf, model

ROOT = Path(__file__).resolve().parents[1]
# Both take the arguments of the real program, check them and hand out a drawing made earlier.
ODA = '''a = sys.argv[1:]
assert a[2:] == ['ACAD2018', 'DXF', '0', '1', 'drawing.dwg'] and (Path(a[0]) / a[6]).read_bytes()[:4] == b'AC10'
to = Path(a[1]) / 'drawing.dxf'
'''
LIBRE = '''a = sys.argv[1:]
assert a[:2] == ['-y', '-o'] and Path(a[3]).read_bytes()[:4] == b'AC10'
to = Path(a[2])
'''


@unittest.skipIf(os.name == 'nt', 'the stand-ins are shell programs')
class Dwg(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.file = self.base / "client's plan; v2.DWG"
        self.file.write_bytes(b'AC1032 a closed drawing')
        dwg.to_dxf.cache_clear()
        self.addCleanup(dwg.to_dxf.cache_clear)

    def program(self, name, body, end='to.write_bytes((Path(__file__).parent / "made.dxf").read_bytes())\n'):
        path = self.base / name
        path.write_text(f'#!{sys.executable}\nimport sys, time\nfrom pathlib import Path\nwith open(Path(__file__).parent / "runs", "a") as f: f.write("x")\n{body}{end}', encoding='utf-8')
        path.chmod(0o755)
        return str(path)

    def test_both_converters(self):
        cad.draw(model.load(ROOT / 'projects/lagoon-apartment/plan.yaml'), self.base, 'made')
        want = dxf.read(self.base / 'made.dxf')
        for kind, name, body in (('oda', 'ODAFileConverter', ODA), ('libredwg', 'dwg2dxf', LIBRE)):
            with self.subTest(kind), patch('drafttour.dwg.converter', return_value=(kind, self.program(name, body))):
                dwg.to_dxf.cache_clear()
                got = dxf.read(self.file)
                self.assertEqual((got.walls, len(got.doors), len(got.windows), got.name), (want.walls, len(want.doors), len(want.windows), self.file.name))
                self.assertTrue(dxf.all_layers(self.file))
        self.assertEqual((self.base / 'runs').read_text(encoding='utf-8'), 'xx')     # read twice, converted once each

    def test_what_can_go_wrong(self):
        def says(words, found, file=self.file):
            dwg.to_dxf.cache_clear()
            with patch('drafttour.dwg.converter', return_value=found), self.assertRaisesRegex(dxf.ImportProblem, words):
                dxf.read(file)
            with patch('drafttour.dwg.converter', return_value=found):
                self.assertEqual(dxf.all_layers(file), [])
        says('install the free ODA File Converter', None)
        says('damaged or locked', ('libredwg', self.program('nothing', LIBRE, 'sys.exit(1)\n')))
        says('damaged or locked', ('libredwg', self.program('empty', LIBRE, 'to.touch()\n')))
        says('damaged or not a DXF', ('libredwg', self.program('junk', LIBRE, 'to.write_text("junk")\n')))
        says('could not be started', ('oda', str(self.base)))
        with patch('drafttour.dwg.WAIT', .5):
            says('did not finish', ('oda', self.program('slow', ODA, 'time.sleep(30)\n')))
        other = self.base / 'photo.dwg'
        other.write_bytes(b'\x89PNG')
        says('is not a DWG', None, other)

    def test_finding_one(self):
        names = {}
        with patch('drafttour.dwg.shutil.which', names.get), patch('drafttour.dwg.sys.platform', 'linux'):
            self.assertIsNone(dwg.converter())
            names['dwg2dxf'] = self.program('dwg2dxf', LIBRE)
            self.assertEqual(dwg.converter()[0], 'libredwg')
            names['ODAFileConverter'] = self.program('ODAFileConverter', ODA)
            self.assertEqual(dwg.converter(), ('oda', names['ODAFileConverter']))

    def test_command_line(self):
        cad.draw(model.load(ROOT / 'projects/_starter/plan.yaml'), self.base, 'made')
        self.program('ODAFileConverter', ODA)
        run = subprocess.run([sys.executable, ROOT / 'build.py', '--projects', self.base / 'p', '--new', 'From DWG', '--dxf', self.file],
                             env=dict(os.environ, PATH=f'{self.base}:{os.environ["PATH"]}'), capture_output=True, text=True, encoding='utf-8', timeout=120)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn(f'Read {self.file.name}', run.stdout)
        self.assertTrue((self.base / 'p/from-dwg/output/from-dwg-tour.html').is_file())


if __name__ == '__main__':
    unittest.main()

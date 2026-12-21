import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipIf(os.name == 'nt', 'a shell script')
class Launcher(unittest.TestCase):
    """Open Studio.command with a stand-in for uv, so that nothing is downloaded."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app, tools = Path(folder.name) / 'my app', Path(folder.name) / 'tools'
        self.app.mkdir(); tools.mkdir()
        self.log = tools / 'log'
        script = (ROOT / 'Open Studio.command').read_text(encoding='utf-8')
        script, n = re.subn(r'^export PATH=.*$', f'export PATH="{tools}:/usr/bin:/bin"', script, flags=re.M)
        self.assertEqual(n, 1)
        (self.app / 'Open Studio.command').write_text(script, encoding='utf-8')
        (self.app / 'build.py').write_text('import sys\nprint("started", sys.argv[1:])\n', encoding='utf-8')
        shutil.copy(ROOT / 'requirements.txt', self.app)
        uv = tools / 'uv'
        uv.write_text(f'''#!/bin/bash
echo "$*" >> "{self.log}"
if [[ "$1" == venv ]]; then mkdir -p .venv/bin; printf '#!/bin/bash\\nexec "{sys.executable}" "$@"\\n' > .venv/bin/python; chmod +x .venv/bin/python; fi
''', encoding='utf-8')
        uv.chmod(0o755)

    def start(self, *args, **env):
        self.log.write_text('', encoding='utf-8')
        done = subprocess.run(['bash', self.app / 'Open Studio.command', *args], capture_output=True, text=True, encoding='utf-8', env={**os.environ, 'DRAFTTOUR_PYTHON': '', **env})
        return done, [q.split(' -')[0] for q in self.log.read_text(encoding='utf-8').splitlines()]

    def test_first_and_later_starts(self):
        done, calls = self.start('reef-house')
        self.assertEqual((done.returncode, calls), (0, ['venv', 'pip install']), done.stderr)
        self.assertIn("started ['--studio', 'reef-house']", done.stdout)
        done, calls = self.start()
        self.assertEqual((done.stdout, calls), ("started ['--studio']\n", []))

    def test_an_update_needs_another_package(self):
        self.start()
        with (self.app / 'requirements.txt').open('a', encoding='utf-8') as f:
            f.write('not-there==1.0\n')
        done, calls = self.start()
        self.assertEqual((done.returncode, calls), (1, ['pip install', 'pip install']))      # the second one puts everything back
        self.assertIn('still missing', done.stdout)
        self.assertNotIn('started', done.stdout)

    def test_python_is_gone(self):
        self.start()
        python = self.app / '.venv/bin/python'
        python.unlink()
        python.symlink_to(self.app / 'nowhere')
        done, calls = self.start()
        self.assertEqual((done.returncode, calls), (0, ['venv', 'pip install']), done.stderr)

    def test_own_python(self):
        done, calls = self.start(DRAFTTOUR_PYTHON=sys.executable)
        self.assertEqual((done.returncode, calls), (0, []))
        self.assertFalse((self.app / '.venv').exists())

    def test_requirements_are_exact(self):                 # the launcher compares them with what is installed
        for line in (ROOT / 'requirements.txt').read_text(encoding='utf-8').split():
            self.assertRegex(line, r'^[A-Za-z0-9_.-]+==[0-9][0-9A-Za-z.]*$')


if __name__ == '__main__':
    unittest.main()

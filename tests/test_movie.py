"""Studio camera paths and recording with a simulated browser encoder."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from drafttour import editor, model

ROOT = Path(__file__).resolve().parents[1]


class Movie(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node needed for editor')
    def test_recording(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(ROOT / 'examples/curtains.yaml'), page)
            output = subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'movie'],
                                             text=True, timeout=60)
            self.assertEqual(output, 'ok')

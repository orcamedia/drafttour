"""Exercise touch, motion look and headset controllers without physical devices."""
import shutil
import subprocess
import unittest
from pathlib import Path


class Walkthrough(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is needed for presentation controls')
    def test_presentation(self):
        subprocess.run(['node', Path(__file__).with_name('presentation.cjs')], check=True, timeout=30)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed for Three.js')
    def test_phone_and_headset(self):
        subprocess.run(['node', Path(__file__).with_name('walkthrough.cjs')], check=True, timeout=30)

    @unittest.skipUnless(shutil.which('node'), 'Node is needed for Three.js')
    def test_renderer_startup_and_fallback(self):
        subprocess.run(['node', Path(__file__).with_name('renderer.cjs')], check=True, timeout=30)

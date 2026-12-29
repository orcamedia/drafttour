"""The package for the Microsoft Store: its manifest and its pictures. Only Windows can pack it: see windows/store.ps1."""
import re
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'windows'))
import store_pictures  # noqa: E402

NS = {'m': 'http://schemas.microsoft.com/appx/manifest/foundation/windows10', 'uap': 'http://schemas.microsoft.com/appx/manifest/uap/windows10'}


class StorePackage(unittest.TestCase):
    def setUp(self):
        self.manifest = ElementTree.parse(ROOT / 'windows/AppxManifest.xml').getroot()

    def test_the_store_knows_the_app_by_these_words(self):
        who = self.manifest.find('m:Identity', NS)
        self.assertEqual((who.get('Name'), who.get('Publisher')), ('OrcaMediaGroup.DraftTour', 'CN=1E76E2ED-D54B-4CA8-B10F-E6E2CED946CE'))
        self.assertEqual(self.manifest.findtext('m:Properties/m:PublisherDisplayName', namespaces=NS), 'Orca Media Group')

    def test_the_trial_can_write_down_that_it_worked(self):
        """In a command file, echo 0> file sends nothing: a digit before > names a channel. The file stands before the number instead."""
        for script in (ROOT / 'windows').glob('*.ps1'):
            self.assertNotRegex(script.read_text(encoding='utf-8'), r'(?i)%errorlevel%\s?>', script.name)

    def test_every_picture_of_the_manifest_is_made(self):
        look = self.manifest.find('.//uap:VisualElements', NS)
        wanted = {self.manifest.findtext('m:Properties/m:Logo', namespaces=NS): (50, 50), look.get('Square44x44Logo'): (44, 44), look.get('Square150x150Logo'): (150, 150),
                  look.find('uap:DefaultTile', NS).get('Wide310x150Logo'): (310, 150)}
        with tempfile.TemporaryDirectory() as folder:
            store_pictures.write(ROOT / 'mac/icon.png', ROOT / 'mac/icon-small.png', Path(folder) / 'Assets')
            for name, (width, height) in wanted.items():
                for scale in (100, 200, 400):
                    with Image.open(Path(folder) / name.replace('\\', '/').replace('.png', f'.scale-{scale}.png')) as picture:
                        self.assertEqual(picture.size, (width * scale // 100, height * scale // 100))
            kind = self.manifest.find('.//uap:FileTypeAssociation', NS)                                # and a project file has its own
            self.assertEqual(kind.findtext('uap:SupportedFileTypes/uap:FileType', namespaces=NS), '.drafttour')
            self.assertTrue((Path(folder) / kind.findtext('uap:Logo', namespaces=NS).replace('\\', '/')).is_file())
            for path in (Path(folder) / 'Assets').glob('*targetsize*'):
                with Image.open(path) as picture:
                    self.assertEqual(picture.width, int(re.search(r'targetsize-(\d+)', path.name)[1]))
            with Image.open(Path(folder) / 'Assets/Square150x150Logo.scale-400.png') as picture:       # no corner of the rounded icon shows on the tile
                self.assertEqual({picture.getpixel((x, y)) for x in (70, 529) for y in (70, 529)}, {store_pictures.INK})


if __name__ == '__main__':
    unittest.main()

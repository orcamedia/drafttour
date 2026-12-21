import base64
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from plan2tour import model, output, photos, studio, web

PROJECTS = Path(__file__).resolve().parents[1] / 'projects'


def jpeg(size=(400, 300), place=False):
    out, im = io.BytesIO(), Image.new('RGB', size, '#336699')
    exif = Image.Exif()
    if place:
        exif[0x0112] = 6                                   # stored on its side, as phones do
        exif[0x010F] = 'PhoneMaker'
    im.save(out, 'JPEG', exif=exif)
    return out.getvalue()


class Photos(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name) / 'flat'
        shutil.copytree(PROJECTS / '_starter', self.project, ignore=shutil.ignore_patterns('output'))
        self.plan = self.project / 'plan.yaml'

    def name(self, photo, room='Bedroom'):
        text = self.plan.read_text(encoding='utf-8').replace(f'  - {{name: {room},', f'  - {{name: {room}, photo: {json.dumps(photo)},')
        self.plan.write_text(text, encoding='utf-8')
        return model.load(self.plan, self.project)

    def images(self, m, **options):
        made = output.write(m, self.project, self.project / 'output', 'flat', client_packet=True, **options)
        page = (self.project / 'output/flat-packet.html').read_text(encoding='utf-8')
        return json.loads(page.split('<script id="payload" type="application/json">')[1].split('</script>')[0])['images'], made.warnings

    def test_kept_without_private_details(self):
        name = photos.add(self.project, jpeg((2600, 1300), place=True))
        with Image.open(self.project / name) as im:
            self.assertEqual((im.size, dict(im.getexif())), ((960, 1920), {}))
        self.assertNotIn(b'PhoneMaker', (self.project / name).read_bytes())
        with self.assertRaises(ValueError):
            photos.add(self.project, b'not a picture')
        with self.assertRaisesRegex(ValueError, 'examples'):
            photos.add(PROJECTS / 'reef-house', jpeg())

    def test_only_in_the_client_packet(self):
        m = self.name(photos.add(self.project, jpeg()))
        images, warnings = self.images(m)
        self.assertEqual((list(images), warnings), ([str([r.name for r in m.rooms].index('Bedroom'))], []))
        self.assertNotIn('photos/photo-', (self.project / 'output/flat-tour.html').read_text(encoding='utf-8'))
        self.assertNotIn('photo', json.dumps(web.whole(m)['floors'][0]['rooms']))
        other = self.project / 'other.png'
        Image.new('RGB', (30, 20)).save(other)
        chosen, _ = self.images(m, photos=[('Bedroom', other)])                          # --packet-photo goes first
        self.assertNotEqual(chosen, images)

    def test_a_missing_or_outside_photo_is_a_warning(self):
        outside = self.project.parent / 'secret.jpg'
        outside.write_bytes(jpeg())
        (self.project / 'link.jpg').symlink_to(outside)
        before = self.plan.read_text(encoding='utf-8')
        for photo, says in [('photos/gone.jpg', 'not found'), ('../secret.jpg', 'inside the project'), ('link.jpg', 'inside the project'), ('plan.yaml', 'has to be a PNG')]:
            self.plan.write_text(before, encoding='utf-8')
            images, warnings = self.images(self.name(photo))
            self.assertEqual(images, {})
            self.assertIn(says, warnings[-1])
        self.plan.write_text(before, encoding='utf-8')
        with self.assertRaisesRegex(model.PlanError, 'photo has to be'):
            self.name(5)

    def test_studio(self):
        desk = studio.Desk(self.project.parent, None)
        session = desk.studio('flat')
        name = session.add_photo(json.dumps(dict(data=base64.b64encode(jpeg()).decode())))['name']
        m = self.name(name)
        self.assertEqual(m.rooms[-1].photo, name)
        copy = desk.create('Copy', self.plan.read_text(encoding='utf-8'), self.project)
        self.assertTrue((self.project.parent / copy / name).is_file())
        with self.assertRaises(studio.StudioError):
            session.add_photo('{"data":"YWJj"}')


if __name__ == '__main__':
    unittest.main()

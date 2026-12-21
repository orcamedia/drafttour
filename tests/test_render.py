"""Run the real CPU renderer at small resolution, without a GPU or browser."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageStat

from drafttour import model, render

ROOT = Path(__file__).resolve().parents[1]


class RoomViews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.house = model.load(ROOT/'projects/reef-house/plan.yaml')

    def test_camera_choices(self):
        shots = render.cameras(self.house, ['Main bedroom'], True, True, 640, 4)
        self.assertEqual([s['height'] for s in shots], [360, 320])
        self.assertEqual(shots[0]['position'][1], 4.5)
        self.assertEqual(shots[0]['direction'], shots[1]['direction'])
        self.assertEqual(shots[0]['floor'], self.house.floors[1].title)
        for room, width, samples in [('missing', 640, 4), ('Hall', 641, 4), ('Hall', 640, 0)]:
            with self.assertRaises(render.RenderError):
                render.cameras(self.house, [room], True, True, width, samples)

    @unittest.skipUnless(shutil.which('node') and shutil.which('c++'), 'Needs Node and C++17')
    def test_no_sky_through_the_ceiling(self):
        shell = [[0, 0], [8000, 0], [8000, 6000], [0, 6000]]
        walls = [[0, 0, 8000, 200], [0, 5800, 8000, 6000], [0, 0, 200, 6000], [7800, 0, 8000, 6000]]
        floor = lambda name, *rooms: dict(name=name, outline=shell, walls=walls, windows=[dict(at=[0, 2000, 200, 3000], sill=600, head=1800)], rooms=list(rooms))
        room = lambda name, a, b, **more: dict(name=name, rects=[[a, 200, b, 5800]], **more)
        plan = dict(name='Shapes', floors=[
            floor('Low', room('Open', 200, 4000, ceiling='open'), room('Lowered', 4000, 7800, ceiling=2400)),
            floor('High', room('Ridge', 200, 7800, stand=[6000, 3000], ceiling=dict(low=1200, high=3800, ridge='across')))])
        plan['floors'][0]['stairs'] = [dict(at=[6000, 300, 7700, 2000], up='down', shape='spiral')]
        m = model.parse(plan, ROOT/'plan.yaml')
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            for shot in render.run(m, out, [], False, True, 192, 8):
                with self.subTest(room=shot['name']), Image.open(out/shot['filename']) as image:
                    r, _, b = ImageStat.Stat(image.convert('RGB').crop((0, 0, 192, 24))).mean       # straight up, where the sky would be blue
                    self.assertGreater(r, b)

    @unittest.skipUnless(shutil.which('node') and shutil.which('c++'), 'Needs Node and C++17')
    def test_render_and_viewer(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            shots = render.run(self.house, out, ['Living room', 'Main bedroom'], True, True, 192, 3)
            self.assertEqual(len(shots), 4)
            for shot in shots:
                with Image.open(out/shot['filename']) as image:
                    self.assertEqual(image.size, (192, 96 if shot['pano'] else 108))
                    self.assertGreater(ImageStat.Stat(image.convert('L')).stddev[0], 8)
                    if shot['pano']:
                        self.assertIn(b'equirectangular', image.info['xmp'])
            render.gallery('A </script> test', out, shots)
            html = (out/'gallery.html').read_text(encoding='utf-8')
            self.assertNotIn('A </script>', html)
            self.assertNotIn('<script src=', html)
            self.assertIn('data:image/jpeg;base64,', html)
            self.assertIn('data:image/png;base64,', html)
            subprocess.run(['node', '-e', """
const vm=require('node:vm'),fs=require('node:fs');
for (const [,script] of fs.readFileSync(process.argv[1],'utf8').matchAll(/<script>([\\s\\S]*?)<\\/script>/g))
  new vm.Script(script);
""", out/'gallery.html'], check=True)

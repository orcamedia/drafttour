"""Room pictures: where the camera stands, and both renderers at a small size. The one in Blender runs where Blender is installed."""
import json
import math
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageStat

from drafttour import model, render
from drafttour.render import view

ROOT = Path(__file__).resolve().parents[1]
QUICK = unittest.skipUnless(shutil.which('node') and shutil.which('c++'), 'Needs Node and C++17')
PHOTO = unittest.skipUnless(render.blender(), 'Needs Blender and Node')


def flat(room=None, **more):
    """A bedroom of 5 by 4 m. Window in the top wall, a door at the bottom right that opens into the room, and a small entry outside that door."""
    walls = [[0, 0, 5400, 200], [0, 4200, 5400, 4400], [0, 0, 200, 4400], [5200, 0, 5400, 4400], [0, 5200, 5400, 5400], [0, 4400, 200, 5200], [5200, 4400, 5400, 5200], [3500, 4400, 3600, 5200]]
    plan = dict(name='Made up', outline=[[0, 0], [5400, 0], [5400, 5400], [0, 5400]], walls=walls,
                windows=[dict(at=[1500, 0, 3900, 200], sill=900, head=2100)],
                doors=[dict(at=[4100, 4200, 5000, 4400], swing='up', hinge='left'), dict(at=[3600, 5200, 4500, 5400], swing='up', hinge='left', outside=True)],
                items=[dict(type='bed', at=[300, 1200, 2300, 2900], face='right'), dict(type='cupboard', at=[250, 3550, 2000, 4150], face='up')],
                rooms=[dict(name='Bedroom', rects=[[200, 200, 5200, 4200]], **(room or {})), dict(name='Entry', rects=[[3600, 4400, 5200, 5200]]),
                       dict(name='Store', rects=[[200, 4400, 3500, 5200]])],
                start=dict(at=[4500, 4800], look=[4500, 3000]), **more)
    return model.parse(plan, ROOT/'plan.yaml')


def shot_of(m, name, **how):
    return next(s for s in render.cameras(m, [name], True, False, 640, 4) if not s['pano'])


class RoomViews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.house = model.load(ROOT/'projects/reef-house/plan.yaml')

    def test_camera_choices(self):
        still, pano = render.cameras(self.house, ['Main bedroom'], True, True, 640, 4)
        self.assertEqual([still['height'], pano['height']], [360, 320])
        floor = self.house.floors[1]
        room = next(r for r in floor.rooms if r.name == 'Main bedroom')
        # the panorama is taken where a visitor of the tour stands, at the height of the eye
        self.assertEqual(pano['position'], [room.stand[0]/1000, 4.5, room.stand[1]/1000])
        self.assertEqual(pano['shift'], 0)
        # the picture from lower, with a lens that suits the room, moved down instead of tilted
        self.assertEqual(still['position'][1], 3 + view.EYE/1000)
        self.assertEqual(still['direction'][1], 0)
        self.assertEqual(still['shift'], view.SHIFT)
        self.assertTrue(17 <= still['lens'] <= 24)
        self.assertEqual(still['floor'], floor.title)
        for room, width, samples in [('missing', 640, 4), ('Hall', 641, 4), ('Hall', 640, 0), ('Hall', 640, 5000)]:
            with self.assertRaises(render.RenderError):
                render.cameras(self.house, [room], True, True, width, samples)
        # Studio asks this before the work begins. It must not go looking for the best corner of every room: that takes seconds on a slow computer
        with patch.object(view, 'compose', side_effect=AssertionError('no camera is needed yet')):
            render.check(self.house, ['Hall'], True, True, 640, 4)
            with self.assertRaisesRegex(render.RenderError, "Unknown room 'missing'"):
                render.check(self.house, ['missing'], True, True, 640, 4)

    def test_the_camera_backs_into_a_corner(self):
        m = flat()
        floor, room = m.floors[0], m.floors[0].rooms[0]
        spot, look = view.compose(floor, room)
        self.assertTrue(room.U.contains(view.LineString([spot, spot]).centroid))
        a, b, c, d = room.U.bounds
        self.assertLess(min(spot[0] - a, c - spot[0]), 800)             # near a side wall
        self.assertLess(min(spot[1] - b, d - spot[1]), 800)             # and near the top or the bottom one
        middle = room.U.centroid
        towards = (look[0] - spot[0]) * (middle.x - spot[0]) + (look[1] - spot[1]) * (middle.y - spot[1])
        self.assertGreater(towards / 1000 / math.dist(spot, (middle.x, middle.y)), .7)     # it looks across the room, not at the wall beside it
        self.assertFalse(any(i.area.buffer(150).contains(view.LineString([spot, spot]).centroid) for i in floor.items))
        # a wide lens in a small room, a longer one in a large room
        self.assertLess(view.lens_for(floor.rooms[1]), 18)
        self.assertEqual(view.lens_for(self.house.floors[0].rooms[0]), 24)

    def test_an_open_door_is_not_across_the_picture(self):
        m = flat()
        floor, room = m.floors[0], m.floors[0].rooms[0]
        leaf = view.leaves(floor)[0]                                    # it stands open into the bedroom, 900 mm long
        self.assertEqual([list(p) for p in leaf.coords], [[4100, 4200], [4100, 3300]])
        spot, look = view.compose(floor, room)
        half = math.atan(view.SENSOR / 2 / view.lens_for(room))
        turn = math.atan2(look[1] - spot[1], look[0] - spot[0])
        for x, d in (leaf.interpolate(k).coords[0] for k in range(0, 901, 100)):
            off = abs((math.atan2(d - spot[1], x - spot[0]) - turn + math.pi) % (2 * math.pi) - math.pi)
            self.assertTrue(off > half or math.dist(spot, (x, d)) > 1500, (spot, look))

    def test_an_entry_looks_into_the_home(self):
        m = flat()
        floor = m.floors[0]
        spot, look = view.compose(floor, floor.rooms[1])                # 1.6 by 0.8 m: nothing of its own to show
        self.assertTrue(floor.rooms[1].U.buffer(1).contains(view.LineString([spot, spot]).centroid))
        self.assertLess(look[1], spot[1] - 400)                         # up the plan, through the door, into the bedroom

    def test_the_camera_of_the_plan(self):
        m = flat(dict(camera=dict(at=[4800, 600], look=[1000, 3500], height=1500, lens=30)))
        shot = shot_of(m, 'Bedroom')
        self.assertEqual(shot['position'], [4.8, 1.5, .6])
        self.assertEqual(shot['lens'], 30)
        far = math.dist([4800, 600], [1000, 3500])
        self.assertAlmostEqual(shot['direction'][0], -3800 / far)
        self.assertAlmostEqual(shot['direction'][2], 2900 / far)
        # one of them given: the rest is still chosen
        only = shot_of(flat(dict(camera=dict(lens=35))), 'Bedroom')
        self.assertEqual(only['lens'], 35)
        self.assertEqual(only['position'][1], view.EYE / 1000)
        stands = shot_of(flat(dict(camera=dict(at=[2700, 3900]))), 'Bedroom')
        self.assertEqual(stands['position'][::2], [2.7, 3.9])
        self.assertLess(stands['direction'][2], -.5)                    # from the bottom wall it looks up the plan, at the bed and the window
        looks = shot_of(flat(dict(camera=dict(look=[1300, 2050]))), 'Bedroom')
        x, _, z = looks['position']
        self.assertAlmostEqual(looks['direction'][0], (1.3 - x) / math.dist([x, z], [1.3, 2.05]))
        for camera, says in ((dict(lens=8), r'camera\.lens: expected 12 to 50 mm'), (dict(height=100), r'camera\.height: expected 300 to 3000 mm above the floor'),
                             (dict(at=[9000, 0]), r'camera\.at: point must be within the plan bounds'), (dict(zoom=2), 'camera: unknown setting "zoom"'), ('corner', 'camera: expected')):
            with self.assertRaisesRegex(model.PlanError, says):
                flat(dict(camera=camera))

    def test_which_renderer(self):
        with patch.object(render, 'blender', return_value=None):
            self.assertEqual(render.engine_for(), render.QUICK)
            self.assertEqual(render.engine_for(render.QUICK), render.QUICK)
            with self.assertRaisesRegex(render.RenderError, 'need Blender 5'):
                render.engine_for(render.PHOTO)
        with patch.object(render, 'blender', return_value=('blender', 'node')):
            self.assertEqual(render.engine_for(), render.PHOTO)
            self.assertEqual(render.engine_for(render.QUICK), render.QUICK)
            self.assertEqual(render.missing(), '')                      # Blender needs no compiler
            with self.assertRaisesRegex(render.RenderError, 'Unknown renderer'):
                render.engine_for('best')
        with patch.object(render, 'blender', return_value=None), patch.object(render, 'tools', return_value=('c++', 'node')), patch.object(render.jobs.Job, 'run', return_value=(1, '', 'stop here')):
            with self.assertRaisesRegex(render.RenderError, 'Without Blender, use 1 to 512 samples'):
                render.run(flat(), Path('nowhere'), samples=600)

    @unittest.skipUnless(shutil.which('node'), 'Needs Node')
    def test_what_blender_is_told(self):
        m = flat()
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder/'scene.json').write_text(json.dumps(dict(floors=[render.web.data(f, m.floors) for f in m.floors], models=render.models.used(m.floors))), encoding='utf-8')
            subprocess.run(['node', str(render.HERE/'export.js')], cwd=folder, check=True)
            shots = render.cameras(m, ['Bedroom'], True, True, 320, 8)
            render.write_photo(folder, m, shots, 8)
            told = json.loads((folder/'photo.json').read_text(encoding='utf-8'))
            kinds = {o['kind'] for o in told['materials']}
            self.assertLessEqual({'plaster', 'wood', 'grain', 'glass'}, kinds)     # walls, floorboards, the timber of the door, the window
            for i, o in enumerate(told['materials']):
                self.assertEqual((folder/f'{i}.rgba').exists(), o['size'] != [0, 0])
                if o['size'] != [0, 0]: self.assertEqual((folder/f'{i}.rgba').stat().st_size, o['size'][0] * o['size'][1] * 4)
            self.assertEqual([(s['file'], s['pano'], s['width'], s['height']) for s in told['shots']], [('shot-0.png', False, 320, 180), ('shot-1.png', True, 320, 160)])
            self.assertEqual(told['shots'][0]['shift'], view.SHIFT)
            self.assertEqual((told['samples'], told['sun'], told['lighting']['lamps']), (8, list(m.sun), 1))
            # the same scene for the renderer that comes along, with the lens in its last line
            render.write_job(folder, m)
            self.assertEqual(int((folder/'job.txt').read_text(encoding='utf-8').split('\n')[0].split()[-1]), len(told['materials']))

    def test_patterns(self):
        plain = lambda kind: ImageStat.Stat(render.pattern(kind).convert('L')).stddev[0]
        self.assertLess(plain('plaster'), 4)                            # a painted wall is even
        self.assertGreater(plain('concrete'), 1.5 * plain('plaster'))
        grain = render.pattern('grain').convert('L')
        along, across = (ImageStat.Stat(grain.resize(size, Image.BOX)).stddev[0] for size in ((512, 1), (1, 512)))
        self.assertGreater(along, 2 * across)                           # lines along the piece, and no joints across it
        self.assertIsNone(render.pattern('plain'))

    @PHOTO
    def test_blender_draws_the_rooms(self):
        m = flat()
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            shots = render.run(m, out, ['Bedroom'], True, True, 256, 12, engine=render.PHOTO)
            self.assertEqual([(s['engine'], s['pano']) for s in shots], [(render.PHOTO, False), (render.PHOTO, True)])
            with Image.open(out/shots[0]['filename']) as image:
                image = image.convert('RGB')
                self.assertEqual(image.size, (256, 144))
                self.assertGreater(ImageStat.Stat(image.convert('L')).stddev[0], 12)
                self.assertGreater(min(ImageStat.Stat(image.crop((64, 120, 192, 144))).mean), 35)      # the floor at the bottom is lit, not black
            with Image.open(out/shots[1]['filename']) as image:
                self.assertEqual(image.size, (256, 128))
                self.assertIn(b'equirectangular', image.info['xmp'])
                image = image.convert('RGB')
                r, _, b = ImageStat.Stat(image.crop((0, 0, 256, 12))).mean                             # straight up is the ceiling, not the sky
                self.assertGreater(r, b)
                self.assertGreater(min(ImageStat.Stat(image.crop((0, 116, 256, 128))).mean), 35)       # straight down the floor
                # the window is in the top wall: seen from inside, the sky in it is the bluest thing of the room
                x, z = shots[1]['position'][0], shots[1]['position'][2]
                bearing = math.atan2(2.7 - x, -(.1 - z)) - math.atan2(shots[1]['direction'][0], -shots[1]['direction'][2])
                column = round((bearing / (2 * math.pi) + .5) % 1 * 256)
                r, _, b = ImageStat.Stat(image.crop((column - 8, 54, column + 8, 62))).mean
                self.assertGreater(b, r)
            self.assertIn('data:image/png;base64,', (out/'gallery.html').read_text(encoding='utf-8'))

    @PHOTO
    def test_blender_keeps_the_sky_out(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            for shot in render.run(self.shapes(), out, [], False, True, 192, 8, engine=render.PHOTO):
                with self.subTest(room=shot['name']), Image.open(out/shot['filename']) as image:
                    r, _, b = ImageStat.Stat(image.convert('RGB').crop((0, 0, 192, 24))).mean
                    self.assertGreater(r, b)

    @staticmethod
    def shapes():
        """Rooms with an open, a lowered and a sloped ceiling, and a stair opening."""
        shell = [[0, 0], [8000, 0], [8000, 6000], [0, 6000]]
        walls = [[0, 0, 8000, 200], [0, 5800, 8000, 6000], [0, 0, 200, 6000], [7800, 0, 8000, 6000]]
        floor = lambda name, *rooms: dict(name=name, outline=shell, walls=walls, windows=[dict(at=[0, 2000, 200, 3000], sill=600, head=1800)], rooms=list(rooms))
        room = lambda name, a, b, **more: dict(name=name, rects=[[a, 200, b, 5800]], **more)
        plan = dict(name='Shapes', floors=[
            floor('Low', room('Open', 200, 4000, ceiling='open'), room('Lowered', 4000, 7800, ceiling=2400)),
            floor('High', room('Ridge', 200, 7800, stand=[6000, 3000], ceiling=dict(low=1200, high=3800, ridge='across')))])
        plan['floors'][0]['stairs'] = [dict(at=[6000, 300, 7700, 2000], up='down', shape='spiral')]
        return model.parse(plan, ROOT/'plan.yaml')

    @QUICK
    def test_no_sky_through_the_ceiling(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            for shot in render.run(self.shapes(), out, [], False, True, 192, 8, engine=render.QUICK):
                with self.subTest(room=shot['name']), Image.open(out/shot['filename']) as image:
                    r, _, b = ImageStat.Stat(image.convert('RGB').crop((0, 0, 192, 24))).mean       # straight up, where the sky would be blue
                    self.assertGreater(r, b)

    @QUICK
    def test_render_and_viewer(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            shots = render.run(self.house, out, ['Living room', 'Main bedroom'], True, True, 192, 3, engine=render.QUICK)
            self.assertEqual(len(shots), 4)
            self.assertEqual({s['engine'] for s in shots}, {render.QUICK})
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

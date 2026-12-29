"""Room pictures: where the camera stands, and both renderers at a small size. The one in Blender runs where Blender is installed."""
import base64
import copy
import io
import json
import math
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageStat
from shapely.geometry import Point, Polygon

import outside_shapes
from drafttour import model, models, render
from drafttour.render import looks, view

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


def slab(lean=(128, 128), size=8):
    """A model of our own making: a red slab of 1.2 by 1.2 m, 400 mm high, with the three pictures a model can bring along.
    lean: the red and green of its normal map, which say how far its top leans to either side. 128 is not at all."""
    def png(colour):
        b = io.BytesIO(); Image.new('RGB', (size, size), colour).save(b, 'PNG')
        return b.getvalue()
    corners = [(-.6, -.6), (.6, -.6), (.6, .6), (-.6, .6)]
    parts = [struct.pack('<24f', *(v for y in (.4, 0) for x, z in corners for v in (x, y, z))), struct.pack('<24f', *(v for y in (1, -1) for _ in corners for v in (0, y, 0))),
             struct.pack('<16f', *(v for _ in range(2) for u in ((0, 0), (1, 0), (1, 1), (0, 1)) for v in u)), struct.pack('<12H', 0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7),
             png((255, 40, 40)), png((*lean, 200)), png((0, 150, 0))]      # its colour, which way it faces, and: half rough, not a metal
    views, at = [], 0
    for part in parts:
        views.append(dict(buffer=0, byteOffset=at, byteLength=len(part))); at += len(part)
    g = dict(asset=dict(version='2.0'), scenes=[dict(nodes=[0])], nodes=[dict(mesh=0)], buffers=[dict(byteLength=at)], bufferViews=views,
             meshes=[dict(primitives=[dict(attributes=dict(POSITION=0, NORMAL=1, TEXCOORD_0=2), indices=3, material=0)])],
             accessors=[dict(bufferView=0, componentType=5126, type='VEC3', count=8), dict(bufferView=1, componentType=5126, type='VEC3', count=8),
                        dict(bufferView=2, componentType=5126, type='VEC2', count=8), dict(bufferView=3, componentType=5123, type='SCALAR', count=12)],
             materials=[dict(pbrMetallicRoughness=dict(baseColorTexture=dict(index=0), metallicRoughnessTexture=dict(index=2)), normalTexture=dict(index=1))],
             textures=[dict(source=i) for i in range(3)], images=[dict(bufferView=i) for i in (4, 5, 6)])
    j = json.dumps(g).encode(); j += b' ' * (-len(j) % 4); data = b''.join(parts)
    body = struct.pack('<I4s', len(j), b'JSON') + j + struct.pack('<I4s', len(data), b'BIN\0') + data
    return struct.pack('<4sII', b'glTF', 2, 12 + len(body)) + body


def told(m, shots=None):
    """What Blender is told about the plan: the folder is gone afterwards, so the sizes of its pictures come along."""
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        (folder/'scene.json').write_text(json.dumps(dict(floors=[render.web.data(f, m.floors) for f in m.floors], models=models.used(m.floors, fine=True), outside=m.outside.data if m.outside else None)), encoding='utf-8')
        subprocess.run(['node', str(render.HERE/'export.js')], cwd=folder, check=True)
        render.write_photo(folder, m, shots or render.cameras(m, [], True, False, 320, 8), 8)
        said = json.loads((folder/'photo.json').read_text(encoding='utf-8'))
        sizes = {}
        for file in {f for o in said['materials'] for f in o['maps'].values()}:
            with Image.open(folder/file) as image: sizes[file] = (image.size, image.mode)
        render.write_job(folder, m)
        rows = (folder/'job.txt').read_text(encoding='utf-8').split('\n')
        quick = [(folder/f'{i}.rgba').stat().st_size if (folder/f'{i}.rgba').exists() else 0 for i in range(len(said['materials']))]
    return said, sizes, rows, quick


class RoomViews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.house = model.load(ROOT/'tests/projects/reef-house/plan.yaml')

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

    def test_cameras_outside(self):
        """The whole house from the garden and from above, and what one sees in each place there. A tall house is taken from further away."""
        for m in (model.load(ROOT/'examples/garden-house.yaml'), model.parse(copy.deepcopy(outside_shapes.TERRACE), ROOT/'plan.yaml')):
            with self.subTest(m.title):
                every = render.cameras(m, [], True, True, 640, 4); inside = sum(len(f.rooms) for f in m.floors)
                places = [p['name'] for p in m.outside.places]
                self.assertEqual([s['name'] for s in every if not s['pano']][inside:], [render.HOUSE]*2 + places)
                self.assertEqual([s['name'] for s in every if s['pano']][inside:], places)
                self.assertEqual(len({s['filename'] for s in every}), len(every))
                front, top = render.cameras(m, [render.HOUSE], True, False, 640, 4)
                building = Polygon(m.floors[0].shell.exterior); high = max(m.outside.data['top'], m.outside.data['roof']['top'])/1000
                for shot in (front, top):
                    x, y, z = shot['position']
                    self.assertFalse(building.contains(Point(x*1000, z*1000)))
                    self.assertGreater(y, -m.outside.data['drop']/1000 + 1.5)
                    side = max(abs(math.atan2(*self.turned(shot, px/1000 - x, pz/1000 - z))) for px, pz in building.exterior.coords)
                    self.assertLess(side, math.atan(view.SENSOR/2/shot['lens']) + .02)             # both ends of the house are in the picture
                x, y, z = front['position']; far = building.distance(Point(x*1000, z*1000))/1000
                self.assertLess((high - y)/far*front['lens']/view.SENSOR, 9/32 + front['shift'] + .06)     # and its roof
                self.assertLess(top['direction'][1], -.4)
        with self.assertRaisesRegex(render.RenderError, 'no 360° picture of the house itself'): render.check(m, [render.HOUSE], False, True, 640, 4)
        with self.assertRaisesRegex(render.RenderError, 'Unknown room'): render.check(self.house, [render.HOUSE], True, False, 640, 4)

    @QUICK
    def test_the_sea_beside_the_plot(self):
        """The sea on one side goes into a picture with its water, its own colour under it, and green land that leaves the water free."""
        m = model.parse(outside_shapes.shore('right'), ROOT/'plan.yaml'); said = told(m, render.cameras(m, [render.HOUSE], True, False, 320, 8))[0]; kinds = [o['kind'] for o in said['materials']]
        self.assertIn('water', kinds); self.assertIn('land', kinds)
        self.assertTrue(any(o['color'][2] > o['color'][0] * 1.3 for o in said['materials'] if o['kind'] == 'sand'), 'the bottom of the sea has the colour of the water in it')

    def test_a_picture_from_outside(self):
        """Sky above, the red roof under it and grass below."""
        m = model.parse(copy.deepcopy(outside_shapes.TERRACE), ROOT/'plan.yaml')
        with tempfile.TemporaryDirectory() as d:
            render.run(m, Path(d), [render.HOUSE], True, False, 320, 16, engine=render.QUICK)
            files = sorted(p.name for p in Path(d).glob('*.png'))
            self.assertEqual([f.split('-', 1)[1] for f in files], ['house-from-outside-from-above.png', 'house-from-outside.png'][::-1])
            p = np.asarray(Image.open(Path(d)/files[0]).convert('RGB')).astype(int)
        r, g, b = p[..., 0], p[..., 1], p[..., 2]
        self.assertGreater((b > r + 15)[:20].mean(), .9)
        self.assertGreater(((r > g + 40) & (r > b + 40))[:110].mean(), .01)
        self.assertGreater(((g > b + 30) & (g > r))[120:].mean(), .1)

    @staticmethod
    def turned(shot, dx, dz):                              # how far to the side of the camera, and how far in front of it
        a, _, b = shot['direction']; n = math.hypot(a, b)
        return (dz*a - dx*b)/n, (dx*a + dz*b)/n

    def test_the_outside_is_in_the_scene(self):
        """The roof, the walls, the water and the ground go to both renderers. A plan without a garden sends none of them."""
        m = model.parse(copy.deepcopy(outside_shapes.TERRACE), ROOT/'plan.yaml')
        shots = render.cameras(m, [render.HOUSE], True, False, 320, 8)
        said, _, rows, quick = told(m, shots)
        kinds = [o['kind'] for o in said['materials']]
        for kind in ('water', 'land', 'plaster'): self.assertIn(kind, kinds)
        self.assertEqual([s.get('lift') for s in said['shots']], [.6, .6])
        grass, i = next((o, i) for i, o in enumerate(said['materials']) if o['kind'] == 'grass'); photo = render.web.ground({'grass'})['grass']       # from its photo, by the metre, with its bumps
        self.assertEqual((set(grass['maps']), grass['scale'], quick[i]), ({'colour', 'normal'}, photo['size'], 4 * 1024**2))
        own = int(m.outside.data['ground']['color'][3:5], 16) / 255; self.assertAlmostEqual(grass['color'][1], own**2.2 * photo['gain'] * .68, places=4)
        for kind in ('water', 'land'): self.assertNotIn(kind, [o['kind'] for o in told(flat())[0]['materials']])

    def test_a_house_plant_has_leaves_without_a_picture(self):
        """Its colour is called leaf, as are the leaves that are cut out of a photo. Blender stopped at the first plan with one."""
        plan = dict(name='Made up', outline=[[0, 0], [4400, 0], [4400, 4400], [0, 4400]], walls=[[0, 0, 4400, 200], [0, 4200, 4400, 4400], [0, 0, 200, 4400], [4200, 0, 4400, 4400]],
                    items=[dict(type='plant', at=[3400, 500, 3900, 1000])], rooms=[dict(name='Room', rects=[[200, 200, 4200, 4200]])])
        said = told(model.parse(plan, ROOT/'plan.yaml'))[0]
        green = [o for o in said['materials'] if o['color'][1] > 1.3 * max(o['color'][0], o['color'][2])]
        self.assertTrue(green)
        self.assertEqual({(o['kind'], *o['maps']) for o in green}, {('plain',), ('leaf2',)})      # its second green has a name of its own

    def test_realistic_plants_are_in_the_scene(self):
        """Their leaves, in a few shades that share one picture, for both renderers. The other plan has the drawn ones."""
        raw = copy.deepcopy(outside_shapes.TERRACE); raw['outside'] |= dict(plants=[dict(type=t, at=[-3000, y]) for t, y in (('tree', 1000), ('pine', 4000), ('palm', 7000))], plot=[-6000, -6000, 20000, 20000], fence=dict(type='hedge'))
        seen = {}
        for how in ('simple', 'realistic'):
            raw['outside']['planting'] = how; m = model.parse(raw, ROOT/'plan.yaml')
            said, sizes, rows, quick = told(m, render.cameras(m, [render.HOUSE], True, False, 320, 8)); seen[how] = [o['kind'] for o in said['materials']]
            leaves = [i for i, o in enumerate(said['materials']) if o['kind'] == 'leaf']
        self.assertEqual((seen['simple'].count('leaf'), seen['simple'].count('leafy') > 1, seen['realistic'].count('leafy')), (0, True, 0))
        self.assertTrue(5 < len(leaves) < 150, len(leaves))
        self.assertEqual({(said['materials'][i]['holes'], *said['materials'][i]['maps']) for i in leaves}, {(.4, 'colour')})
        picture, = {said['materials'][i]['maps']['colour'] for i in leaves}; self.assertEqual(sizes[picture], ((1024, 1024), 'RGBA'))
        self.assertEqual([quick[i] for i in leaves], [4 * 1024**2] + [0] * (len(leaves) - 1))
        self.assertEqual({rows[1 + i].split()[-1] for i in leaves}, {str(leaves[0])})                # the others use the picture of the first

    @QUICK
    def test_leaves_are_green_in_a_picture(self):
        """The small renderer draws them from the picture, without white specks, and one sees between them."""
        raw = copy.deepcopy(outside_shapes.TERRACE); raw['outside'] |= dict(planting='realistic', plants=[dict(type='tree', at=[x, 17000], height=7000) for x in (0, 5000, 10000)], plot=[-6000, -6000, 20000, 20000])
        m = model.parse(raw, ROOT/'plan.yaml'); x, d = 5000, 17000
        shot = render.cameras(m, [render.HOUSE], True, False, 320, 16)[0] | dict(position=[x/1000, 3.5, d/1000 + 12], direction=[0, 0, -1], lens=50, shift=0, filename='tree.png')
        with tempfile.TemporaryDirectory() as folder, patch.object(render, 'cameras', return_value=[shot]):
            render.run(m, Path(folder), [render.HOUSE], True, False, 320, 16, engine=render.QUICK)
            p = np.asarray(Image.open(Path(folder)/'tree.png').convert('RGB')).astype(int)[30:110, 110:210]
        r, g, b = p[..., 0], p[..., 1], p[..., 2]
        self.assertGreater(((g > b + 15) & (g > r)).mean(), .35)
        self.assertLess(((r > 200) & (g > 200) & (b > 200)).mean(), .1)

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
        with patch.object(render, 'photographer', return_value=None):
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
        with patch.object(render, 'photographer', return_value=None), patch.object(render, 'tools', return_value=('c++', 'node')), patch.object(render.jobs.Job, 'run', return_value=(1, '', 'stop here')):
            with self.assertRaisesRegex(render.RenderError, 'The small renderer takes 1 to 512 samples'):
                render.run(flat(), Path('nowhere'), samples=600)

    @unittest.skipUnless(shutil.which('node'), 'Needs Node')
    def test_what_blender_is_told(self):
        m = flat()
        shots = render.cameras(m, ['Bedroom'], True, True, 320, 8)
        said, sizes, rows, quick = told(m, shots)
        by = {}
        for o in said['materials']: by.setdefault((o['kind'], o['box']), o)
        self.assertLessEqual({('plaster', False), ('wood', False), ('glass', False), ('grain', True)}, set(by))     # walls, floorboards, the window, the timber of the door
        # a finish has its colour, its relief and how its shine varies, each one repeat of 1024 pixels
        wood = by['wood', False]
        self.assertEqual(set(wood['maps']), {'colour', 'height', 'rough'})
        self.assertEqual([sizes[wood['maps'][k]] for k in ('colour', 'height', 'rough')], [((1024, 1024), 'RGB'), ((1024, 1024), 'I;16'), ((1024, 1024), 'L')])
        self.assertEqual((wood['scale'], wood['relief'], wood['rough']), (2, .0005, .48))
        self.assertEqual(by['glass', False]['maps'], {})
        # the bed and the cupboard are drawn, not models: their cloth and timber are laid on from six sides, and cloth has its sheen
        cloth = by['fabric', True]
        self.assertTrue(cloth['sheen'] > 0 and 'height' in cloth['maps'] and not cloth['model'])
        self.assertEqual(by['plaster', False]['sheen'], 0)
        # every picture is written once, however many materials use it
        named = [f for o in said['materials'] for f in o['maps'].values()]
        self.assertLess(len(set(named)), len(named))
        self.assertEqual(len({o['maps']['colour'] for o in said['materials'] if o['kind'] == 'grain'}), 1)
        self.assertEqual([(s['file'], s['pano'], s['width'], s['height']) for s in said['shots']], [('shot-0.png', False, 320, 180), ('shot-1.png', True, 320, 160)])
        self.assertEqual(said['shots'][0]['shift'], view.SHIFT)
        self.assertEqual((said['samples'], said['sun'], said['lighting']['lamps']), (8, list(m.sun), 1))
        # the same scene for the renderer that comes along: the colour of each, 512 pixels a side, and the lens in its last line
        self.assertEqual(int(rows[0].split()[-1]), len(said['materials']))
        for o, row, size in zip(said['materials'], rows[1:], quick, strict=False):
            self.assertEqual(row.split()[-3:-1], ['512', '512'] if size else ['0', '0'])
            self.assertEqual(size, 512 * 512 * 4 if o['maps'] else 0)

    @unittest.skipUnless(shutil.which('node'), 'Needs Node')
    def test_walls_and_models_bring_their_materials(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            (home/'slab.glb').write_bytes(slab())
            b = io.BytesIO(); Image.new('RGB', (200, 100), (180, 150, 120)).save(b, 'JPEG')
            wide = 'data:image/jpeg;base64,' + base64.b64encode(b.getvalue()).decode()
            finishes = [dict(room='Bedroom', line=[200, 200, 200, 4200], kind='marble'), dict(room='Bedroom', line=[5200, 200, 5200, 2000], kind='wallpaper', pattern='leaves'),
                        dict(room='Bedroom', line=[5200, 2000, 5200, 3800], kind='slats'), dict(room='Bedroom', line=[2500, 4200, 3900, 4200], color='#2f3b3a'),
                        dict(room='Bedroom', line=[300, 4200, 2400, 4200], kind='wallpaper', image=wide, scale=1.2),
                        dict(room='Bedroom', line=[4000, 4200, 5100, 4200], kind='fluted', color='#8b7a6b'), dict(room='Bedroom', line=[300, 200, 1400, 200], kind='panels', color='#c8c2b6')]
            plan = dict(name='Made up', outline=[[0, 0], [5400, 0], [5400, 4400], [0, 4400]], walls=[[0, 0, 5400, 200], [0, 4200, 5400, 4400], [0, 0, 200, 4400], [5200, 0, 5400, 4400]],
                        windows=[dict(at=[1500, 0, 3900, 200], sill=900, head=2100)], rooms=[dict(name='Bedroom', rects=[[200, 200, 5200, 4200]])], wall_finishes=finishes,
                        finishes=dict(floor=dict(kind='carpet', color='#8795a4', scale=.45, rotation=0)),
                        items=[dict(type='box', at=[1500, 2500], model='slab.glb'), dict(type='chair', at=[3600, 2500], model='arc_lounge_chair')])
            m = model.parse(plan, home/'plan.yaml')
            said, sizes, rows, quick = told(m)
        kinds = [(o['kind'], o['box']) for o in said['materials']]
        # each finish of a wall is what the plan calls it. Paint is plaster in another colour, and battens are timber, as reeds are
        for kind in (('marble', False), ('leaves', False), ('grain', True), ('carpet', False)):
            self.assertIn(kind, kinds)
        self.assertEqual(sum(k == ('plaster', False) for k in kinds), 3)            # the walls, the ceiling and the painted stretch
        timber = [o['color'] for o in said['materials'] if o['kind'] == 'grain' and o['box'] and not o['model']]
        self.assertEqual(len(timber), len(set(map(tuple, timber))))
        self.assertGreaterEqual(len(timber), 2)                                      # the battens and the reeds, each in its own colour: the mouldings of panels are painted
        self.assertEqual({o['kind'] for o in said['materials'] if o['sheen']}, {'carpet', 'fabric'})
        marble = next(o for o in said['materials'] if o['kind'] == 'marble')
        self.assertEqual((set(marble['maps']), marble['scale'], marble['rough']), ({'colour', 'rough'}, 1.5, .25))        # polished: no relief
        # the slab brings its own three pictures, as large as its file has them, and what its file says of metal counts through its picture
        own = next(o for o in said['materials'] if o['own'] and o['model'])
        self.assertEqual(set(own['maps']), {'colour', 'normal', 'shine'})
        self.assertNotIn('tall', own)
        # a wallpaper of one's own, twice as wide as high, keeps that shape: 1.2 m wide and 0.6 m high
        paper = next(o for o in said['materials'] if o['own'] and not o['model'])
        self.assertEqual((paper['scale'], paper['tall'], set(paper['maps']), sizes[paper['maps']['colour']][0]), (1.2, .5, {'colour'}, (200, 100)))
        self.assertEqual({sizes[f] for f in own['maps'].values()}, {((8, 8), 'RGBA'), ((8, 8), 'RGB')})
        self.assertEqual((own['metal'], own['rough'], own['box'], own['kind']), (1, 1, False, 'plain'))
        # a chair of the library has no pictures: its parts are cloth and timber by the colour of the plan they take
        self.assertIn(('fabric', True), kinds)
        fabric = next(o for o in said['materials'] if o['kind'] == 'fabric')
        self.assertEqual((set(fabric['maps']), fabric['scale']), ({'colour', 'height'}, .1))
        # the renderer that comes along shows the finishes of the walls too, and leaves the parts of a model plain
        for o, size in zip(said['materials'], quick, strict=True):
            self.assertEqual(bool(size), o['own'] or bool(o['maps']) and not o['model'], o)
        self.assertEqual({o['kind'] for o in said['materials'] if o['model']}, {'plain', 'fabric', 'grain'})

    def test_a_model_for_a_picture_keeps_its_pictures_large(self):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d)/'slab.glb'
            file.write_bytes(slab(size=1500))
            small, large = models.read(file)['prims'][0], models.read(file, fine=True)['prims'][0]
            size = lambda text: Image.open(io.BytesIO(base64.b64decode(text.split(',', 1)[1]))).size[0]
            self.assertEqual([size(small[k]) for k in ('map', 'bump', 'rough')], [768, 384, 256])
            self.assertEqual([size(large[k]) for k in ('map', 'bump', 'rough')], [1500, 1500, 1500])
            self.assertEqual({k: v for k, v in small.items() if k not in ('map', 'bump', 'rough')}, {k: v for k, v in large.items() if k not in ('map', 'bump', 'rough')})

    def test_patterns(self):
        plain = lambda kind: ImageStat.Stat(render.pattern(kind).convert('L')).stddev[0]
        self.assertLess(plain('plaster'), 4)                            # a painted wall is even
        self.assertGreater(plain('concrete'), 1.5 * plain('plaster'))
        grain = render.pattern('grain').convert('L')
        along, across = (ImageStat.Stat(grain.resize(size, Image.BOX)).stddev[0] for size in ((512, 1), (1, 512)))
        self.assertGreater(along, 2 * across)                           # lines along the piece, and no joints across it
        self.assertIsNone(render.pattern('plain'))
        self.assertEqual(render.pattern('paint').tobytes(), render.pattern('plaster').tobytes())

    def test_what_finishes_are_made_of(self):
        for kind in looks.SPEC:
            with self.subTest(kind=kind):
                colour, height, rough = looks.look(kind)
                again = looks.look.__wrapped__(kind)
                self.assertTrue(all(a is b is None or np.array_equal(a, b) for a, b in zip((colour, height, rough), again)))      # the same every time
                self.assertEqual((colour.shape, colour.dtype), ((1024, 1024, 3), np.uint8))
                self.assertGreater(colour.mean(), 190)                  # it only shades the colour of the finish
                repeat, relief, roughness, sheen, wander = looks.spec(kind)
                self.assertEqual(height is None, relief == 0)
                for a in (height, rough):
                    if a is not None: self.assertEqual(a.shape, (1024, 1024))
                # one repeat runs into the next without a step: its last row and its first are as alike as some two neighbours inside it,
                # and so are its last and first column
                grey = colour.astype(float).mean(2)
                for axis in (0, 1):
                    inside = np.abs(np.diff(grey, axis=axis)).mean(axis=1 - axis).max()
                    edge = np.abs(np.take(grey, 0, axis) - np.take(grey, -1, axis)).mean()
                    self.assertLessEqual(edge, 1.2 * inside + 1, axis)
        colour, height, rough = looks.look('tile')
        self.assertLess(height[0, 512], .3 * height[512, 512])          # the joint lies lower than the tile, and it is dull
        self.assertGreater(rough[0, 512], 1.5 * rough[512, 512])
        colour, height, rough = looks.look('wood')
        self.assertEqual(height[::64].max(), 0)                         # a joint between every two boards, 16 boards to a repeat
        self.assertGreater(np.median(height), 50000)
        self.assertGreater(len(np.unique(colour[::64][:, :, 0].mean(1).round())), 1)
        colour, height, rough = looks.look('fabric')
        unlike = lambda a, b: np.abs(height[:16, :16].astype(int) - height[a:a + 16, b:b + 16]).mean()
        self.assertGreater(unlike(16, 0), 2 * unlike(32, 32))           # where a thread goes over, the next one goes under, and the one after is like the first
        self.assertIsNone(looks.look('plain'))
        self.assertEqual(looks.spec('plain'), (1, 0, .8, 0, 0))
        self.assertEqual(looks.spec('paint'), looks.spec('plaster'))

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
    def test_blender_follows_the_pictures_of_a_model(self):
        def top(lean):
            """How much of the light of the window the top of the slab throws back at the camera, when its normal map leans its surface this way.
            The slab is red, so what is green in a picture of it is the shine on it."""
            with tempfile.TemporaryDirectory() as d:
                home = Path(d)
                (home/'slab.glb').write_bytes(slab(lean))
                plan = dict(name='Made up', outline=[[0, 0], [5400, 0], [5400, 4400], [0, 4400]], walls=[[0, 0, 5400, 200], [0, 4200, 5400, 4400], [0, 0, 200, 4400], [5200, 0, 5400, 4400]],
                            windows=[dict(at=[1500, 0, 3900, 200], sill=900, head=2100)], items=[dict(type='box', at=[2700, 2000], model='slab.glb')],
                            rooms=[dict(name='Room', rects=[[200, 200, 5200, 4200]], camera=dict(at=[2700, 3900], look=[2700, 1800], height=1600))])
                shot, = render.run(model.parse(plan, home/'plan.yaml'), home/'out', ['Room'], True, False, 256, 16, engine=render.PHOTO)
                with Image.open(home/'out'/shot['filename']) as image:
                    a = np.asarray(image.convert('RGB'), float)
            red = (a[..., 0] > 1.6 * a[..., 1]) & (a[..., 0] > 40)     # nothing else in the room is red
            self.assertGreater(red.sum(), 150)
            return a[..., 1][red].mean()
        level, one, other = top((128, 128)), top((235, 235)), top((20, 20))
        # level, it mirrors the window. Leant one way it mirrors less of it, and leant the other way next to nothing
        for a, b in ((level, one), (one, other), (level, other)):
            self.assertGreater(abs(a - b), .2 * max(a, b), (level, one, other))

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

    def test_the_usual_ceiling_lights_can_be_others(self):
        """Words among the light settings are not numbers for a renderer."""
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'surfaces.json').write_text(json.dumps(dict(lights=[], materials=[])), encoding='utf-8')
            render.write_photo(Path(d), flat(lighting=dict(ceiling='tracks', beam='wide', lamps=.5)), [], 16)
            said = json.loads((Path(d)/'photo.json').read_text(encoding='utf-8'))['lighting']
        self.assertEqual(said, dict(direct=1, sky=1, warmth=.4, softness=.35, lamps=.5, exposure=1))

    def beams(self, engine):
        """How much brighter the floor under one downlight is than the floor well beside it, for each beam. And that a narrow beam leaves the wall above it dark."""
        out = {}
        with tempfile.TemporaryDirectory() as d:
            for beam in ('even', 'wide', 'narrow'):
                plan = dict(name='Made up', outline=[[0, 0], [5400, 0], [5400, 4400], [0, 4400]], walls=[[0, 0, 5400, 200], [0, 4200, 5400, 4400], [0, 0, 200, 4400], [5200, 0, 5400, 4400]],
                            lighting=dict(direct=0, sky=0, beam=beam), fittings=[dict(type='downlight', at=[2700, 1500])],
                            rooms=[dict(name='Room', rects=[[200, 200, 5200, 4200]], camera=dict(at=[2700, 4000], look=[2700, 400], height=1500, lens=16))])
                shot, = render.run(model.parse(plan, ROOT/'plan.yaml'), Path(d)/beam, ['Room'], True, False, 192, 24, engine=engine)
                with Image.open(Path(d)/beam/shot['filename']) as image:
                    a = (np.asarray(image.convert('L'), float)/255)**2.2
                floor = a[-22:-6].mean(0)
                out[beam] = floor[88:104].mean() / np.r_[floor[8:28], floor[-28:-8]].mean()
        self.assertGreater(out['wide'], 1.15*out['even'], out)
        self.assertGreater(out['narrow'], 1.5*out['wide'], out)

    @QUICK
    def test_beams_of_the_small_renderer(self):
        self.beams(render.QUICK)

    @unittest.skipUnless(render.photographer(), 'Needs Blender or Cycles, and Node')
    def test_beams_in_a_photo(self):
        self.beams(render.PHOTO)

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

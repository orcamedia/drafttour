"""Pictures by Cycles without Blender: the colours, the sky, the scene it is given, and when it is used. What needs the program itself
runs where mac/cycles.sh or windows/cycles.ps1 has made it, and is compared with Blender where that is installed too."""
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as xml
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from drafttour import model, render
from drafttour.render import cycles, sky
from test_render import flat

ROOT = Path(__file__).resolve().parents[1]
SHOT = dict(file='shot-0.png', pano=False, position=[1, 1.25, 2], direction=[0, 0, -1], lens=24, shift=.1, lift=0, width=320, height=180)
ALONE = unittest.skipUnless(cycles.program() and render.photographer(), 'Needs the program that mac/cycles.sh or windows/cycles.ps1 makes, and Node')


def surface(kind, **more):
    return dict(dict(kind=kind, color=[.5, .4, .3], rough=.5, metal=0, sheen=0, box=False, scale=1, cos=1, sin=0, relief=.002, wander=0, holes=0, own=False, model=False, maps={}), **more)


def job(materials):
    return dict(materials=materials, lights=[dict(p=[2, 2.6, 2], dir=[0, -1, 0], ax=[1, 0, 0], w=.2, l=.4, c=[1, .9, .8], e=30)], sun=[-6, 8, 5], samples=16,
                lighting=dict(sky=1, lamps=1, direct=1, warmth=.2, softness=.2, exposure=1), shots=[SHOT])


def triangles(*materials):
    """One triangle of each material, lying on the floor and looking up. Every other one is drawn the wrong way round."""
    rows = []
    for i in materials:
        corners = [[0, 0, 0], [0, 0, 1], [1, 0, 0]]
        rows += [[*p, 0, 1, 0, p[0], p[2], i] for p in (corners[::-1] if i % 2 else corners)]
    return np.array(rows, '<f4')


class Cycles(unittest.TestCase):
    def test_colours_of_a_photo(self):
        """What the AgX of Blender makes of the same light, with its look Medium High Contrast."""
        for light, seen in (([.1803] * 3, [.4617] * 3), ([.02] * 3, [.0896] * 3), ([1, 1, 1], [.8138] * 3), ([1.9207, 1.6452, .686], [.8975, .8674, .7807]),
                            # strong colours, which Blender turns a little: this orange has no blue left
                            ([.2657, .0698, .0033], [.5356, .2556, 0]), ([.0509, .2954, .5452], [.2904, .5881, .732]), ([.0209, .2744, .0414], [.0801, .5461, .1505]),
                            ([.6089, .0259, .0182], [.7896, .1182, .0014])):
            with self.subTest(light=light):
                np.testing.assert_allclose(cycles.film(np.array(light)), seen, atol=.022)
        np.testing.assert_allclose(cycles.film(np.array([[0, 0, 0], [1e4, 1e4, 1e4]])), [[0, 0, 0], [1, 1, 1]], atol=.001)
        steps = cycles.film(np.repeat(np.geomspace(1e-3, 50, 200)[:, None], 3, 1))
        self.assertTrue((np.diff(steps[:, 0]) > -.01).all())    # more light is never clearly darker
        self.assertLess(np.ptp(steps, 1).max(), .002)       # and grey stays grey

    def test_exposure_is_set_by_the_room(self):
        room = np.full((10, 10, 3), .1)
        window = room.copy(); window[:3] = 40
        self.assertAlmostEqual(cycles.exposure(room), 2, 5)
        self.assertAlmostEqual(cycles.exposure(window), 2, 5)   # a bright sky in a third of the picture does not make the room dark

    def test_sky(self):
        a = sky.picture([10, 8, 0], 128)                    # the sun to the right of the plan
        self.assertEqual(a.shape, (64, 128, 3))
        top, low = a[2].mean(0), a[31].mean(0)
        self.assertGreater(top[2] / top[0], 2)              # deep blue overhead, pale at the horizon
        self.assertLess(low[2] / low[0], top[2] / top[0])
        for sun, column in (([10, 8, 0], 64), ([0, 8, -10], 32), ([0, 8, 10], 96)):      # the middle looks to the right, the top of the plan is a quarter to the left of it
            with self.subTest(sun=sun):
                self.assertAlmostEqual(np.argmax(sky.picture(sun, 128)[:32].sum((0, 2))), column, delta=1)
        # as bright as the sky of Blender at the same height of the sun, which the strengths are fitted to
        np.testing.assert_allclose(sky.picture([-15.8, 15, 13.4])[:128].mean((0, 1)), [2.94, 4.69, 7.53], rtol=.08)

    def test_sky_file(self):
        with tempfile.TemporaryDirectory() as d:
            sky.write(Path(d) / 'sky.hdr', [3, 4, 5], 64)
            head, data = (Path(d) / 'sky.hdr').read_bytes().split(b'-Y 32 +X 64\n')
            self.assertTrue(head.startswith(b'#?RADIANCE\n'))
            rows = np.frombuffer(data, 'u1').reshape(32, 64, 4).astype(float)
            np.testing.assert_allclose(rows[..., :3] * 2. ** (rows[..., 3:] - 136), sky.picture([3, 4, 5], 64), atol=.07)

    def test_scene(self):
        """Every node, shader, picture and mesh that the scene names is in it."""
        maps = dict(colour='a.png', height='b.png', rough='c.png')
        materials = [surface(kind) for kind in ('lamp', 'glass', 'tinted', 'water', 'sheer', 'paint')] + [
            surface('oak', maps=maps, box=True, wander=.1, holes=.5), surface('leaf', maps=dict(colour='a.png'), holes=.4), surface('sofa', maps=dict(colour='a.png', normal='d.png', shine='e.png'), sheen=.3, metal=1, tall=2)]
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            triangles(*range(len(materials))).tofile(folder / 'vertices.bin')
            cycles.write_scene(folder, job(materials))
            tree = xml.parse(folder / 'scene.xml').getroot()
            shaders = {s.get('name'): s for s in tree.iter('shader')}
            for s in [*shaders.values(), tree.find('background')]:
                names = {n.get('name') for n in s if n.tag != 'connect'} | {'output'}
                ends = [(c.get('from'), c.get('to')) for c in s.iter('connect')]
                self.assertTrue(any(to == 'output surface' for _, to in ends), s.get('name'))
                self.assertEqual({e.split()[0] for pair in ends for e in pair} - names, set())
                self.assertEqual(len({to for _, to in ends}), len(ends))       # nothing gets two values
            self.assertLessEqual({s.get('shader') for s in tree.iter('state')}, set(shaders))
            self.assertIn('ground', [s.get('shader') for s in tree.iter('state')])
            self.assertEqual(len(list(shaders['m7'].iter('translucent_bsdf'))), 1)  # light shines through a leaf
            self.assertTrue((folder / tree.find('background/environment_texture').get('filename')).is_file())
            self.assertEqual({t.get('filename') for t in tree.iter('image_texture')}, {'a.png', 'b.png', 'c.png', 'd.png', 'e.png'})
            self.assertEqual({t.get('light_type') for t in tree.iter('light')}, {'area', 'sun'})
            meshes = [m.get('corners') for m in tree.iter('mesh') if m.get('corners')]
            self.assertEqual(len(meshes), len(materials))
            for name in meshes:                             # every surface is turned to the side its normals look to
                a = np.fromfile(folder / name, '<f4').reshape(3, 8)
                self.assertGreater(np.cross(a[1, :3] - a[0, :3], a[2, :3] - a[0, :3]) @ a[0, 3:6], 0)
            triangles(0).tofile(folder / 'vertices.bin')
            cycles.write_scene(folder, job([surface('land')]))                  # the ground of a garden takes the place of the endless one
            self.assertNotIn('ground', [s.get('shader') for s in xml.parse(folder / 'scene.xml').getroot().iter('state')])

    def test_beam(self):
        """A lamp with a cone says how wide it is, and the others shine to all sides."""
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            triangles(0).tofile(folder / 'vertices.bin')
            J = job([surface('paint')]); J['lights'].append(J['lights'][0] | dict(spread=.9))
            cycles.write_scene(folder, J)
            self.assertEqual([round(float(q.get('spread')), 4) for q in xml.parse(folder / 'scene.xml').getroot().iter('light') if q.get('light_type') == 'area'], [3.1416, .9])

    def test_camera(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'view.xml'
            self.assertAlmostEqual(cycles.write_view(path, SHOT), .1 * 2 * 320 / 180)
            tree = xml.parse(path).getroot()
            turn = np.array(tree.find('transform').get('matrix').split(), float).reshape(4, 4)
            np.testing.assert_allclose(turn[2, :3], [0, 1, 0], atol=1e-6)       # up the plan is +y there
            np.testing.assert_allclose(turn[1, :3], [0, 0, 1], atol=1e-6)
            np.testing.assert_allclose(turn[3, :3], [1, -2, 1.25], atol=1e-6)
            self.assertAlmostEqual(float(tree.find('transform/camera').get('fov')), 2 * math.atan(18 / 24 / (320 / 180)), 6)
            self.assertEqual(tree.find('include').get('src'), 'scene.xml')
            self.assertEqual(cycles.write_view(path, SHOT | dict(pano=True)), 0)
            self.assertEqual(xml.parse(path).getroot().find('transform/camera').get('camera_type'), 'panorama')

    def test_when_it_draws(self):
        """Blender first, then Cycles alone, then the small renderer."""
        with patch.object(render, 'blender', return_value=None), patch.object(render.bake, 'program', return_value='node'):
            with patch.object(cycles, 'program', return_value=Path('cycles')):
                self.assertEqual(render.photographer(), (Path('cycles'), 'node', True))
                self.assertEqual((render.engine_for(), render.engine_for(render.QUICK), render.missing()), (render.PHOTO, render.QUICK, ''))
            with patch.object(cycles, 'program', return_value=None):
                self.assertEqual(render.engine_for(), render.QUICK)
        with patch.object(render, 'blender', return_value=('blender', 'node')), patch.object(cycles, 'program', return_value=Path('cycles')):
            self.assertEqual(render.photographer(), ('blender', 'node', False))
        with patch.dict(os.environ, BLENDER='/not/there', NODE=sys.executable):
            self.assertIsNone(render.blender())
        with patch.object(sys, 'platform', 'darwin'):
            with patch.dict(os.environ, DRAFTTOUR_CYCLES=sys.executable):
                self.assertEqual(cycles.program(), Path(sys.executable))
            with patch.dict(os.environ, DRAFTTOUR_CYCLES='/not/there'):        # an app for Intel names one that it does not have
                self.assertIsNone(cycles.program())
        with patch.object(sys, 'platform', 'linux'), patch.dict(os.environ, DRAFTTOUR_CYCLES=sys.executable):
            self.assertIsNone(cycles.program())
        with patch.object(sys, 'platform', 'win32'), patch.dict(os.environ, DRAFTTOUR_CYCLES=sys.executable, LOCALAPPDATA='/here'):
            self.assertEqual(cycles.program(), Path(sys.executable))
            with patch.dict(os.environ): os.environ.pop('XDG_CACHE_HOME', None); self.assertEqual(cycles.kept(), dict(XDG_CACHE_HOME=str(Path('/here/DraftTour'))))

    def drawn(self, listed, fails=()):
        """The calls that draw() makes of a program that leaves an even grey, and what it tells about its progress."""
        calls, told = [], []
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            triangles(0).tofile(folder / 'vertices.bin')
            (folder / 'photo.json').write_text(json.dumps(job([surface('paint')])), encoding='utf-8')

            def invoke(program, *args, line=None, env=None):
                if args == ('--list-devices',): return listed
                said = dict(zip(args[::1], args[1:]))
                calls.append((said['--device'], int(said['--samples']), int(said['--width']), int(said['--height'])))
                if said['--device'] in fails: raise render.RenderError('no')
                if line: line('Progress 00.00   4 / 80 render kernels loaded (may take a few minutes the first time)'); line('Progress 50.00   Sample 8/16')
                np.full((int(said['--height']), int(said['--width']), 4), .05, 'f4').tofile(said['--output'])
                self.assertIn('XDG_CACHE_HOME', env)
                return ''
            render.draw(folder, 'cycles', invoke, told.append)
            with Image.open(folder / 'shot-0.png') as image:
                self.assertEqual(image.size, (320, 180))
                self.assertAlmostEqual(image.getpixel((9, 9))[0], round(float(cycles.film(np.array([.2] * 3))[0]) * 255), delta=1)
        return calls, told

    def test_which_chip(self):
        """What the program lists, as it writes it."""
        line = '    {:10}{}{}'.format
        cpu, card, old, mac = line('CPU', 'Some processor', ''), line('CUDA', 'NVIDIA GeForce RTX 3060', ' (display)'), line('CUDA', 'NVIDIA GeForce RTX 3060', ' (display) (driver outdated)'), line('METAL', 'Apple M1', '')
        for some, chip in (([cpu], 'CPU'), ([cpu, card], 'CUDA'), ([cpu, old], 'CPU'), ([cpu, mac], 'METAL'), ([line('CPU', 'CUDA METAL', '')], 'CPU')):
            self.assertEqual(cycles.chip('\n'.join(['Devices:', *some])), chip, some)

    def test_slow_without_a_card(self):
        """Studio asks this before each job: the program is only asked where the driver of NVIDIA is, and once."""
        asked, says = [], ['    CUDA      A card\n']

        def run(args, **_):
            asked.append(args)
            if not says: raise subprocess.TimeoutExpired(args, 20)
            return subprocess.CompletedProcess(args, 0, '    CPU       A processor\n' + says[0], '')
        with tempfile.TemporaryDirectory() as d, patch.object(sys, 'platform', 'win32'), patch.dict(os.environ, SystemRoot=d), patch.object(cycles, 'program', lambda: Path('cycles')), patch.object(subprocess, 'run', run):
            self.addCleanup(cycles._chip.cache_clear)
            cycles._chip.cache_clear()
            self.assertEqual((cycles.slow(), asked), (True, []))
            (Path(d) / 'System32').mkdir(); (Path(d) / 'System32/nvcuda.dll').write_bytes(b'')
            self.assertEqual((cycles.slow(), cycles.slow(), len(asked)), (False, False, 1))
            says.clear(); cycles._chip.cache_clear()
            self.assertTrue(cycles.slow())                 # it does not answer

    def test_drawing(self):
        self.assertEqual([c[0] for c in self.drawn('CPU\nCUDA\n')[0]], ['CUDA', 'CUDA'])
        calls, told = self.drawn('CPU\nMETAL\n')
        self.assertEqual(calls, [('METAL', 24, 256, 144), ('METAL', 16, 320, 180)])
        self.assertEqual(told[:3], ['PHOTO shot 0', 'PHOTO compiling', 'PHOTO exposed'])       # the rays of the small picture are no progress
        self.assertTrue(re.search('Sample 8/16', told[-1]))

    def test_drawing_without_a_graphics_chip(self):
        with patch('builtins.print') as said:
            self.assertEqual([c[0] for c in self.drawn('CPU\n')[0]], ['CPU', 'CPU'])
            self.assertEqual([c[0] for c in self.drawn('CPU\nMETAL\n', ['METAL'])[0]], ['METAL', 'CPU', 'CPU'])
            self.assertEqual(said.call_count, 2)
            with self.assertRaises(render.RenderError): self.drawn('CPU\n', ['CPU'])

    @ALONE
    def test_it_draws_as_blender_does(self):
        m = flat()
        pictures = {}
        with tempfile.TemporaryDirectory() as d:
            for name, found in [('alone', None)] + ([('blender', render.blender())] if render.blender() else []):
                with patch.object(render, 'blender', return_value=found):
                    shots = render.run(m, Path(d) / name, ['Bedroom'], True, True, 256, 32, engine=render.PHOTO)
                pictures[name] = []
                for shot in shots:
                    with Image.open(Path(d) / name / shot['filename']) as image: pictures[name].append(np.asarray(image.convert('RGB'), float))
        still, pano = pictures['alone']
        self.assertEqual((still.shape, pano.shape), ((144, 256, 3), (128, 256, 3)))
        self.assertGreater(still.mean(-1).std(), 12)
        self.assertGreater(still[120:, 64:192].mean((0, 1)).min(), 35)
        if len(pictures) > 1:
            for a, b in zip(*pictures.values()):
                self.assertLess(np.abs(a - b).mean(), 5)
                self.assertLess(np.abs((a - b).mean((0, 1))).max(), 4)


if __name__ == '__main__':
    unittest.main()

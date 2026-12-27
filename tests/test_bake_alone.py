"""Realistic light by Cycles without Blender: the scene both get, which point each pixel of a light picture shows, and when it is used.
What needs the program itself runs where mac/cycles.sh or windows/cycles.ps1 has made it, and is compared with Blender where that is installed too."""
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as xml
from pathlib import Path
from unittest.mock import patch

import numpy as np
from shapely.geometry import Polygon

from drafttour import bake, jobs, model, render
from drafttour.bake import cycles_bake, shapes
from drafttour.render import cycles
from test_ceilings import HERE, attic

NODE = shutil.which('node') or next((p for p in bake.NODE if Path(p).exists()), None)
ALONE = unittest.skipUnless(cycles.program() and NODE, 'Needs the program that mac/cycles.sh or windows/cycles.ps1 makes, and Node')
BLENDER = next((p for p in bake.BLENDER if Path(p).exists()), None)


def prepared(raw, night=False):
    """What run() gives to the renderer: (the plan as text, the models)."""
    m, asked = model.parse(copy.deepcopy(raw), HERE), []
    with tempfile.TemporaryDirectory() as d, patch.object(bake, 'run', lambda plan, *rest: asked.append(plan) or 'const LIGHT={"key":"0123456789abcdef"};\n'):
        bake.floor_light(m, [m], Path(d), True, 1, night=night)
    return asked[0]


def point(q, where, pixel):
    """The place on the mesh that a pixel shows."""
    u, v = pixel[:2]
    corners, points = cycles_bake.fans(q.faces)
    a, b, c = q.at[points][corners[pixel[2:3].view('<u4')[0]]]
    return u * a + v * b + (1 - u - v) * c


class Alone(unittest.TestCase):
    def test_polygons(self):
        outer, hole = [[0, 0], [9000, 0], [9000, 4000], [4000, 4000], [4000, 8000], [0, 8000]], [[1000, 1000], [2000, 1000], [2000, 3000], [1000, 3000]]
        for rings in ([outer], [outer, hole]):
            points, made = np.array([p for r in rings for p in r], float), cycles_bake.ears(rings)
            self.assertAlmostEqual(sum(Polygon(points[f]).area for f in made), Polygon(rings[0], rings[1:]).area)

    def test_what_each_pixel_shows(self):
        """Two patches of a picture of 32 pixels, one of them turned: every pixel knows its place, and so do the two around each patch."""
        at = np.array([[0, 0, 0], [2, 0, 0], [2, 1, 0], [0, 1, 0], [5, 0, 0], [5, 0, 1], [5, 3, 1], [5, 3, 0]], float)
        uv = np.array([[4, 4], [14, 4], [14, 10], [4, 10], [20, 16], [20, 20], [30, 20], [30, 16]]) / 32
        q = shapes.Mesh('m', at, [[0, 1, 2, 3], [4, 5, 6, 7]], (1, 1, 1), uv=uv)
        a = cycles_bake.pixels(q, 32)
        which = a.view('<u4')[..., 2]
        np.testing.assert_allclose(point(q, a, a[6, 9]), [2 * 5.5 / 10, 2.5 / 6, 0], atol=1e-5)
        np.testing.assert_allclose(point(q, a, a[17, 27]), [5, 3 * 7.5 / 10, 1.5 / 4], atol=1e-5)
        self.assertEqual({int(which[y, x]) for y, x in ((4, 4), (9, 13), (16, 20), (19, 29))} - {0, 1, 2, 3}, set())
        self.assertEqual(int((which != 0xffffffff)[4:10, 4:14].sum()), 60)
        self.assertNotEqual(which[2, 8], 0xffffffff); self.assertEqual(which[1, 8], 0xffffffff)
        one, right, up = a[6, 9], a[6, 10], a[7, 9]         # a step to the next pixel, where that is in the same triangle
        if which[6, 9] == which[6, 10]: np.testing.assert_allclose(right[:2] - one[:2], one[[3, 5]], atol=1e-6)
        if which[6, 9] == which[7, 9]: np.testing.assert_allclose(up[:2] - one[:2], one[[4, 6]], atol=1e-6)

    def test_corners(self):
        a = cycles_bake.corners(12)
        self.assertEqual(a.shape, (3, 4, 7))
        a = a.reshape(-1, 7)
        self.assertEqual(a.view('<u4')[:, 2].tolist(), [0] * 3 + [1] * 3 + [2] * 3 + [3] * 3)
        self.assertEqual(a[:3, :2].tolist(), [[1, 0], [0, 1], [0, 0]])
        self.assertEqual(cycles_bake.corners(9).reshape(-1, 7).view('<u4')[-1, 2], 2)
        self.assertEqual(cycles_bake.corners(15).reshape(-1, 7).view('<u4')[-1, 2], 0xffffffff)      # an empty place at the end

    @unittest.skipUnless(NODE, 'Needs Node')
    def test_scene(self):
        """Every colour, mesh and lamp is in the file, the furniture that was added only in the first of the two."""
        raw = attic(ridge='across'); raw['lighting'] = dict(night=True); raw['outside']['lights'] = [dict(type='path', at=[1000, -600])]
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / 'plan.json').write_text(prepared(raw, True), encoding='utf-8')
            (folder / 'models.json').write_text('{}', encoding='utf-8')
            self.assertEqual(jobs.Job().run([NODE, str(bake.HERE / 'export.js'), str(folder / 'plan.json'), str(folder)])[0], 0)
            scene = shapes.Scene(folder, cycles_bake.ears)
            scene.solid.append(shapes.Mesh('added', np.eye(3), [[0, 1, 2]], (.1, .2, .3), style=True))
            scene.lamps.append(scene.lamps[0] | dict(g='style', w=.123))
            cycles_bake.write(folder, scene, 'all'); cycles_bake.write(folder, scene, 'plain', style=False)
            whole, plain = (xml.parse(folder / f'{n}.xml').getroot() for n in ('all', 'plain'))
            colours = lambda tree: len(list(tree.iter('diffuse_bsdf')))
            self.assertEqual(colours(whole), colours(plain) + 1)
            self.assertEqual([m.get('measured') for m in whole.iter('mesh') if m.get('measured')], ['atlas', 'floor', 'ceil', 'small'])
            kinds = [q.get('light_type') for q in whole.iter('light')]
            self.assertEqual((kinds.count('point'), kinds.count('sun'), kinds.count('area')), (1, 1, len(scene.lamps)))
            self.assertEqual(len(list(plain.iter('light'))), len(kinds) - 1)       # the lamp that was added is gone as well
            self.assertNotIn('0.123', [q.get('sizeu') for q in plain.iter('light')])
            numbers = lambda q, name: [float(v) for v in q.get(name).split()]
            for q in whole.iter('light'):
                if q.get('light_type') == 'point': np.testing.assert_allclose(numbers(q, 'strength'), [14, 10.92, 7], rtol=1e-6)
            scene.plan['lighting'] |= dict(sky=.5, direct=2, warmth=.4, softness=.3, night=0); scene.plan['sun'] = [3, 4, 5]
            cycles_bake.write(folder, scene, 'day')
            day = xml.parse(folder / 'day.xml').getroot()  # the sun and the sky as Blender gets them
            self.assertAlmostEqual(float(day.find('background/background').get('strength')), 1.1)
            np.testing.assert_allclose(numbers(day.find('background/background'), 'color'), [.78, .88, 1])
            sun = next(q for q in day.iter('light') if q.get('light_type') == 'sun')
            np.testing.assert_allclose(numbers(sun, 'strength'), np.array([1, .82, .68]) * 26)
            self.assertAlmostEqual(float(sun.get('angle')), .016)
            turn = next(q for q in day.iter('transform') if sun in list(q)).get('matrix').split()
            np.testing.assert_allclose([float(v) for v in turn[8:11]], np.array([3, -5, 4]) / 50 ** .5, atol=1e-6)
            for m in whole.iter('mesh'):
                a = np.fromfile(folder / m.get('corners'), '<f4').reshape(-1, 3, 8)
                self.assertGreater(len(a), 0)
                self.assertTrue(np.isfinite(a).all())
            for q in (scene.atlas, scene.floor, scene.ceil):   # what is measured looks into the room, the floor up and the ceiling down
                a = cycles_bake.solid(q).reshape(-1, 3, 8)
                flat = np.cross(a[:, 1, :3] - a[:, 0, :3], a[:, 2, :3] - a[:, 0, :3])
                self.assertTrue(((flat * a[:, 0, 3:6]).sum(1) >= 0).all())
                if q is not scene.atlas: self.assertTrue((flat[:, 2] * (1 if q is scene.floor else -1) > 0).all())

    def test_progress(self):
        """The bar moves within a step too, for on a processor each takes minutes."""
        job, seen = jobs.Job(), []

        def make(folder, program, samples, finer, invoke, line):
            for text in ('steps 4', 'sample 1 2', 'sample 2 2', 'atlas', 'sample 1 2', 'floor', 'ceil', 'small'): line('BAKE ' + text); seen.append(round(job.part, 3))
            return ''
        with patch.object(bake, 'maker', lambda: ('cycles', True)), patch.object(bake, 'program', lambda *a: 'node'), patch.object(jobs.Job, 'run', lambda *a, **k: (0, '', '')), \
                patch.object(cycles_bake, 'make', make), patch.object(bake, 'pack', lambda *a: 'light'):
            self.assertEqual(bake.run('{"lighting": {}}', 'key', 4, {}, job), 'light')
        self.assertEqual(seen, [.05, .157, .264, .275, .382, .5, .725, .95])

    def test_when_it_is_used(self):
        """Blender first, then Cycles alone. Without either Studio says what to install."""
        found = lambda name, *rest: '/here/' + name
        def none(name, *rest):
            if name == 'blender': raise bake.BakeError('no')
            return '/here/' + name
        with patch.object(shutil, 'which', lambda p: p), patch.object(bake, 'program', found), patch.object(cycles, 'program', lambda: Path('cycles')):
            self.assertEqual(bake.maker(), ('/here/blender', False))
            with patch.object(sys, 'platform', 'win32'): self.assertFalse(bake.slow())
        with patch.object(shutil, 'which', lambda p: None), patch.object(bake, 'program', found), patch.object(cycles, 'program', lambda: Path('cycles')):
            self.assertEqual(bake.maker(), ('cycles', True))   # BLENDER names one that is gone
            for system, slow in (('darwin', False), ('win32', True)):         # Studio says before how long it takes
                with patch.object(sys, 'platform', system): self.assertEqual((bake.slow(), render.slow()), (slow, slow))
        with patch.object(bake, 'program', none):
            with patch.object(cycles, 'program', lambda: Path('cycles')): self.assertEqual((bake.maker(), bake.missing()), (('cycles', True), ''))
            with patch.object(cycles, 'program', lambda: None):
                self.assertIsNone(bake.maker()); self.assertIn('needs Blender 5', bake.missing())
                with self.assertRaisesRegex(bake.BakeError, 'needs Blender 5'): bake.run('{}', 'key', 1, {})

    @unittest.skipUnless(NODE, 'Needs Node')
    def test_a_chip_that_cannot(self):
        """A graphics chip that is listed and fails gives way to the processor, and an error of that one is told."""
        for broken, chips in ((['METAL'], ['METAL', 'CPU']), (['METAL', 'CPU'], ['METAL', 'CPU'])):
            with self.subTest(broken=broken), tempfile.TemporaryDirectory() as d:
                folder, used, said = Path(d), [], []
                (folder / 'plan.json').write_text(prepared(attic(ridge='across')), encoding='utf-8')
                (folder / 'models.json').write_text('{}', encoding='utf-8')
                jobs.Job().run([NODE, str(bake.HERE / 'export.js'), str(folder / 'plan.json'), str(folder)])

                def invoke(args, line, env):
                    if '--list-devices' in args: line('METAL  a chip'); return ''
                    used.append(args[2])
                    if args[2] in broken: return 'broken'
                    for row in Path(args[5]).read_text(encoding='utf-8').splitlines():
                        _, wide, high, _, _, light, _ = row.split()
                        np.ones((int(high) * int(wide), 3), '<f4').tofile(folder / light); line('LIGHT ' + light)
                    return ''
                error = cycles_bake.make(folder, 'cycles', 1, 2, invoke, said.append)
                self.assertEqual((used, error), (chips, 'broken' if 'CPU' in broken else ''))
                if not error:
                    self.assertEqual(said, ['BAKE steps 4', 'BAKE atlas', 'BAKE floor', 'BAKE ceil', 'BAKE small', 'BAKE device CPU'])
                    self.assertEqual(np.load(folder / 'ceil.npy').shape, (1024, 1024, 3))

    @ALONE
    def test_the_same_light_as_blender(self):
        """In a room under a roof, by day, and by night with lamps in the garden."""
        for night in (False, True):
            with self.subTest(night=night): self.compare(night)

    def compare(self, night):
        raw = attic(ridge='across'); raw['lighting'] = dict(night=True); raw['outside']['lights'] = [dict(type='path', at=[1000, -600])]
        plan, made = prepared(raw, night), {}
        with tempfile.TemporaryDirectory() as d:
            for name, env in [('alone', '/not/there')] + ([('blender', BLENDER)] if BLENDER else []):
                with patch.dict(os.environ, BLENDER=env, BAKE_KEEP=str(Path(d) / name)):
                    self.assertEqual(json.loads(bake.run(plan, '0123456789abcdef', 32, {}).removeprefix('const LIGHT=').rstrip(';\n'))['key'], '0123456789abcdef')
                made[name] = {n: np.load(Path(d) / name / f'{n}.npy') for n in ('atlas', 'floor', 'ceil', 'small')}
        for n, a in made['alone'].items():
            self.assertGreater(a.mean(), .01, n)
            if BLENDER:
                b = made['blender'][n]
                self.assertEqual(a.shape, b.shape)
                np.testing.assert_allclose(a.mean((0, 1)) if a.ndim == 3 else a.mean(0), b.mean((0, 1)) if b.ndim == 3 else b.mean(0), rtol=.04, err_msg=n)
                if n != 'small':                           # and in the same places
                    lit = (a.mean(-1) > .01) & (b.mean(-1) > .01)
                    self.assertLess(np.median(np.abs(a - b).mean(-1)[lit] / b.mean(-1)[lit]), .06, n)

    @ALONE
    def test_wrong_orders(self):
        """The program says what is wrong and ends with an error, so that no half light is kept."""
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / 's.xml').write_text('<cycles><shader name="s"><diffuse_bsdf name="n1"/><connect from="n1 BSDF" to="output surface"/></shader><state shader="s"><mesh P="0 0 0 1 0 0 0 1 0" verts="0 1 2" nverts="3"/></state></cycles>', encoding='utf-8')
            np.zeros(7 * 4, '<f4').tofile(folder / 'p')
            for text, says in (('no 2 2 1 p l -', 'no mesh'), ('no 2 2 1 q l -', 'Cannot read'), ('no 2 3 1 p l -', 'Cannot read'), ('no 0 2 1 p l -', 'wrong size')):
                with self.subTest(text):
                    (folder / 'jobs.txt').write_text(text + '\n', encoding='utf-8')
                    code, _, errors = jobs.Job().run([str(cycles.program()), '--device', 'CPU', '--background', '--light', str(folder / 'jobs.txt'), str(folder / 's.xml')])
                    self.assertNotEqual(code, 0); self.assertIn(says, errors)


if __name__ == '__main__':
    unittest.main()

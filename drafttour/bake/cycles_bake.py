"""The light of a plan by Cycles alone, the renderer of Blender as a small program of its own (mac/cycles.sh or windows/cycles.ps1 makes it).

It does what blender_bake.py does: the same scene, from shapes.py, the same number of rays, and the same files with the result.
tests/test_bake_alone.py compares the two. mac/cycles/light.h says what the program is given.
"""
import math
import re
from pathlib import Path

import numpy as np
import shapely
from scipy.ndimage import distance_transform_edt
from scipy.spatial import cKDTree

from ..render.cycles import Graph, facing, kept, lamp_shaders, placed, tag, unit
from .blender_lighting import daylight
from .shapes import GARDEN, W, Scene

MARGIN = 2                                                 # pixels around each patch that get the light of its edge, for the tour reads between pixels
CEILING = 1024


def ears(rings):
    """Triangles of a polygon, as numbers of its points. The rings after the first are holes."""
    points = np.array([p for r in rings for p in r], float)
    shape = shapely.Polygon(rings[0], rings[1:])
    if not shape.is_valid: shape = shapely.make_valid(shape)
    made = [t.exterior.coords[:3] for p in shapely.get_parts(shape) if p.geom_type in ('Polygon', 'MultiPolygon') for t in shapely.constrained_delaunay_triangles(p).geoms]
    return cKDTree(points).query(np.array(made))[1].tolist() if made else []


def fans(faces):
    """Each face as triangles: which corners, counted along all the faces, and which points."""
    at, corners = 0, []
    for f in faces:
        corners += [(at, at + i, at + i + 1) for i in range(1, len(f) - 1)]
        at += len(f)
    return np.array(corners, int), np.array([i for f in faces for i in f], int)


def solid(q):
    """A mesh as the program reads it: for every corner its place, its normal and an unused place on a picture."""
    corners, points = fans(q.faces)
    at = q.at[points][corners]
    if q.normals is not None: normal = np.asarray(q.normals)[corners]
    else:
        flat = np.cross(at[:, 1] - at[:, 0], at[:, 2] - at[:, 0])
        long = np.linalg.norm(flat, axis=1, keepdims=True)
        normal = np.repeat((flat / np.where(long, long, 1))[:, None], 3, 1)
    return np.concatenate([at, normal, np.zeros((*at.shape[:2], 2))], -1).reshape(-1, 8).astype('<f4')


def nowhere(high, wide):
    a = np.zeros((high, wide, 7), '<f4')
    a.view('<u4')[..., 2] = 0xffffffff
    return a


def pixels(q, n):
    """Which point of a mesh each pixel of its picture shows, from the bottom row up."""
    corners, _ = fans(q.faces)
    out = nowhere(n, n)
    which, free = out.view('<u4')[..., 2], np.ones((n, n), bool)
    for k, (a, b, c) in enumerate(np.asarray(q.uv)[corners] * n):
        (x0, y0), (x1, y1) = np.maximum(np.floor(np.min((a, b, c), 0) - .5), 0).astype(int), np.minimum(np.ceil(np.max((a, b, c), 0) + .5), n).astype(int)
        double = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if x1 <= x0 or y1 <= y0 or abs(double) < 1e-9: continue
        first, second = np.array([b[1] - c[1], c[0] - b[0]]) / double, np.array([c[1] - a[1], a[0] - c[0]]) / double      # what a step to the right and up adds to each
        x, y = np.arange(x0, x1) + .5 - c[0], (np.arange(y0, y1) + .5 - c[1])[:, None]
        u, v = first[0] * x + first[1] * y, second[0] * x + second[1] * y
        part = np.s_[y0:y1, x0:x1]
        here = (u > -1e-6) & (v > -1e-6) & (u + v < 1 + 1e-6) & free[part]
        for i, value in ((0, u), (1, v), (3, first[0]), (4, first[1]), (5, second[0]), (6, second[1])): out[..., i][part][here] = np.broadcast_to(value, here.shape)[here]
        which[part][here] = k
        free[part][here] = False
    far, near = distance_transform_edt(free, return_indices=True)
    edge = free & (far < MARGIN + .5)
    out[edge] = out[near[0][edge], near[1][edge]]
    return out


def corners(count):
    """The corners of a mesh made of loose triangles, in a picture as square as it can be."""
    side = math.ceil(count ** .5)
    a = nowhere(math.ceil(count / side), side)
    flat, i = a.reshape(-1, 7), np.arange(count)
    flat[:count, 0], flat[:count, 1] = i % 3 == 0, i % 3 == 1
    flat.view('<u4')[:count, 2] = i // 3
    return a


def write(folder, scene, name, style=True):
    """name.xml, the scene with or without the added furniture."""
    lighting, sun = scene.plan['lighting'], daylight(scene.plan)
    parts = [tag('integrator', max_bounce='8', max_diffuse_bounce='8', max_glossy_bounce='4', max_transmission_bounce='12', max_volume_bounce='0', transparent_max_bounce='8',
                 sample_clamp_indirect=6, use_adaptive_sampling=False, use_denoise=False, light_sampling_threshold=.01, sampling_pattern='tabulated_sobol')]
    g = Graph()
    g.link(g.new('background', color=sun['blue'], strength=sun['sky']) + ' background', 'output surface')
    parts.append(tag('background', g))

    def shader(name, kind, way, **values):
        g = Graph()
        g.link(f'{g.new(kind, **values)} {way}', 'output surface')
        parts.append(tag('shader', g, name=name))
    colours = {}
    for q in scene.solid:
        if style or not q.style: colours.setdefault(q.color, []).append(q)
    for i, (colour, meshes) in enumerate(colours.items()):
        shader(f'm{i}', 'diffuse_bsdf', 'BSDF', color=colour)
        np.concatenate([solid(q) for q in meshes]).tofile(folder / f'{name}-{i}.bin')
        parts.append(tag('state', tag('mesh', corners=f'{name}-{i}.bin'), shader=f'm{i}', interpolation='smooth'))
    shader('measured', 'diffuse_bsdf', 'BSDF', color=(.8,) * 3)
    for q in (scene.atlas, scene.floor, scene.ceil, scene.small):
        solid(q).tofile(folder / f'at-{q.name}.bin')
        parts.append(tag('state', tag('mesh', corners=f'at-{q.name}.bin', measured=q.name), shader='measured', interpolation='smooth'))
    shader('light', 'emission', 'emission', color=[1, 1, 1], strength=1)
    lamps, names = [], lamp_shaders(scene.lamps, W, parts)
    for l, look in zip(scene.lamps, names):
        if not style and l['g'] == 'style': continue
        z, a = -unit(W(np.array(l['dir'], float))), W(np.array(l['ax'], float))
        a = unit(a - z * (a @ z))
        made = placed(a, np.cross(z, a), z, W(np.array(l['p'], float)), tag('light', light_type='area', sizeu=l['w'], sizev=l['l'], strength=np.array(l['c']) * l['e'] * lighting['lamps'], spread=l.get('spread', math.pi), use_mis=True))
        parts.append(tag('state', made, shader=look)) if look != 'light' else lamps.append(made)
    for at in scene.points:                                # the lamps of the garden
        lamps.append(placed([1, 0, 0], [0, 1, 0], [0, 0, 1], at, tag('light', light_type='point', radius=GARDEN['radius'], is_sphere=True, strength=np.array(GARDEN['color']) * GARDEN['watts'] * lighting['lamps'], use_mis=True)))
    lamps.append(placed(*facing(np.array(sun['toward'], float)), [0, 0, 0], tag('light', light_type='sun', angle=sun['angle'], strength=np.array(sun['sunlight']) * sun['sun'], use_mis=True)))
    parts.append(tag('state', '\n'.join(lamps), shader='light'))
    (folder / f'{name}.xml').write_text(tag('cycles', '\n'.join(parts)), encoding='utf-8')


def make(folder, program, samples, finer, invoke, line):
    """Leave atlas.npy, floor.npy and the others in folder. invoke(arguments, line, env) runs the program and says whether that went well."""
    scene = Scene(folder, ears)
    added = any(q.style for q in scene.solid)              # then the walls and the floor are measured again without it
    line(f'BAKE steps {6 if added else 4}')
    for q, n in ((scene.atlas, scene.size), (scene.floor, scene.size), (scene.ceil, CEILING)): pixels(q, n).tofile(folder / f'{q.name}.points')
    count = len(scene.small.at)
    corners(count).tofile(folder / 'small.points')
    high, wide = corners(count).shape[:2]
    scene.directions().astype('<f4').tofile(folder / 'atlas.directions')
    np.zeros((scene.size, scene.size, 3), '<f4').tofile(folder / 'none.directions')
    np.zeros((CEILING, CEILING, 3), '<f4').tofile(folder / 'ceil.directions')
    write(folder, scene, 'all')
    n = scene.size
    jobs = dict(all=[f'atlas {n} {n} {samples} atlas.points atlas.light atlas.directions', f'floor {n} {n} {samples} floor.points floor.light none.directions',
                     f'ceil {CEILING} {CEILING} {samples} ceil.points ceil.light ceil.directions', f'small {wide} {high} {finer} small.points small.light -'])
    if added:
        write(folder, scene, 'plain', style=False)
        jobs['plain'] = [f'atlas {n} {n} {samples} atlas.points atlas0.light atlas.directions', f'floor {n} {n} {samples} floor.points floor0.light none.directions']

    told, at = [], ['']

    def heard(text):
        if text.startswith('LIGHT '): line('BAKE ' + text.split()[1].removesuffix('.light'))
        elif found := re.search(r'Sample (\d+)/(\d+)', text):
            if found[0] != at[0]: line(f'BAKE sample {found[1]} {found[2]}')       # it says each several times
            at[0] = found[0]
        elif 'kernels loaded' in text and chip != 'CPU' and not told: told.append(line('BAKE compiling'))      # the graphics chip is prepared, which takes most of a minute the first time
    listed = []
    invoke([program, '--list-devices'], listed.append, None)
    chip = 'METAL' if any('METAL' in text for text in listed) else 'CPU'
    for name, wanted in jobs.items():
        (folder / f'{name}.txt').write_text('\n'.join(wanted) + '\n', encoding='utf-8')
        run = lambda chip: invoke([program, '--device', chip, '--background', '--light', str(folder / f'{name}.txt'), str(folder / f'{name}.xml')], heard, kept())
        error = run(chip)
        if error and chip != 'CPU':                        # a graphics chip that is listed and cannot be used, as in a virtual Mac
            chip = 'CPU'
            error = run(chip)
        if error: return error
    line(f'BAKE device {"GPU" if chip != "CPU" else "CPU"}')
    for p in folder.glob('*.light'):
        a = np.fromfile(p, '<f4').reshape(-1, 3)
        if p.stem == 'small':
            a = a[:count].reshape(-1, 3, 3)
            a[scene.flip] = a[scene.flip][:, [0, 2, 1]]
            a = a.reshape(-1, 3)
        else:
            side = math.isqrt(len(a))
            a = a.reshape(side, side, 3)
        np.save(folder / f'{p.stem}.npy', np.maximum(np.nan_to_num(a), 0))
    return ''

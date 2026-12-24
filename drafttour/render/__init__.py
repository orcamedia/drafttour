"""Offline room photographs and latitude/longitude panoramas from the tour scene."""
import base64
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from .. import jobs, models, web
from ..model import LIGHT_DEFAULTS

HERE = Path(__file__).resolve().parent


class RenderError(Exception):
    pass


def cameras(m, rooms, still, panorama, width, samples):
    if not still and not panorama:
        raise RenderError('Choose a still, a panorama or both.')
    if not 160 <= width <= 4096 or width % 2 or not 1 <= samples <= 512:
        raise RenderError('Use an even width from 160 to 4096 and 1 to 512 samples.')
    names = {r.name for floor in m.floors for r in floor.rooms}
    missing = set(rooms) - names
    if missing:
        raise RenderError(f'Unknown room {sorted(missing)[0]!r}. Available rooms: {", ".join(sorted(names))}')
    shots = []
    index = 0
    for floor in m.floors:
        for room in floor.rooms:
            index += 1
            if rooms and room.name not in rooms:
                continue
            x, z = room.stand
            y = floor.elevation + min(1500, floor.ceiling - 150)
            position = [x/1000, y/1000, z/1000]
            dx, dz = room.look[0]-x, room.look[1]-z
            length = math.hypot(dx, dz)
            direction = [dx/length, 0, dz/length] if length else [0, 0, -1]
            slug = re.sub('[^a-z0-9]+', '-', room.name.lower()).strip('-') or 'room'
            for pano in [False, True]:
                if not (panorama if pano else still):
                    continue
                filename = f'{index:02}-{slug}' + ('-360.jpg' if pano else '.png')
                shots.append(dict(name=room.name, floor=floor.title, filename=filename, pano=pano, position=position,
                                  direction=direction, width=width, height=width//2 if pano else round(width*9/16)))
    return shots


def pattern(kind):
    """Seamless finish textures repeating in world units."""
    rng = np.random.default_rng(173)
    y, x = np.indices((512, 512))
    def noise(scale):
        a = gaussian_filter(rng.normal(size=x.shape), scale, mode='wrap')
        return a / a.std()
    a = 238 + 3*noise(.5)
    if kind == 'wood':
        board = y//32
        joint = (x + rng.integers(0, 256, 16)[board]) % 256
        a += rng.normal(0, 9, 16)[board] + 6*noise((1, 32)) + 4*noise((.5, 10))
        a -= 52*((y % 32 == 0) | (joint == 0))
    elif kind == 'tile':
        a -= 68*((x < 3) | (y < 3))
    elif kind == 'handmade':                               # glazed tiles, 16 across and 4 up
        a = a - 3 + rng.normal(0, 9, (4, 16))[y//128, x//32] - 5
        a[(x % 32 == 0) | (y % 128 == 0)] = 255
    elif kind == 'marble':
        a -= 60*np.exp(-18*np.abs(noise(40)+.12*noise(6)))
    elif kind in ('concrete', 'plaster', 'carpet', 'weave'):
        a += 5*noise(14) + (12 if kind in ('weave', 'carpet') else 2)*noise(1)
    else:
        return None
    return Image.fromarray(a.clip(0, 255).astype('uint8')).convert('RGBA')


def write_job(folder, m):
    scene = json.loads((folder/'surfaces.json').read_text(encoding='utf-8'))
    settings = LIGHT_DEFAULTS | m.lighting
    warmth = settings['warmth']
    solar = np.array([1, 1-.45*warmth, 1-.8*warmth]) * settings['direct'] * 13/math.pi
    sky = np.array([.78, .88, 1]) * 2.2 * settings['sky']
    with (folder/'job.txt').open('w', encoding='utf-8') as file:
        def row(*fields):
            print(*fields, file=file)
        row(*m.sun, *solar, *sky, .002+.02*settings['softness'], 6*settings['lamps'], len(scene['materials']))
        patterns = {}
        for i, material in enumerate(scene['materials']):
            kind = material.get('kind')
            if material.get('image'):
                image = models.open_image(io.BytesIO(base64.b64decode(material['image'].split(',', 1)[1]))).convert('RGBA')
                image.thumbnail((2048, 2048))
            else:
                if kind not in patterns:
                    patterns[kind] = pattern(kind)
                image = patterns[kind]
            if image:
                (folder/f'{i}.rgba').write_bytes(image.tobytes())
            rgb = np.array(list(bytes.fromhex(material['color'][1:]))) / 255
            if kind == 'lamp':
                if settings['lamps']:
                    rgb = np.array([1., .82, .5])
                else:
                    kind, rgb = 'plain', np.ones(3)
            angle = math.radians(material.get('rotation', 0))
            scale = material.get('scale', {'wood': 2, 'tile': .6}.get(kind, 1))
            rough = material.get('r', {'tile': .28, 'handmade': .16, 'wood': .48, 'marble': .2}.get(kind, .8))
            row(*rgb**2.2, rough, material.get('m', 0), material.get('holes', 0), scale,
                math.cos(angle), math.sin(angle), {'glass': 1, 'lamp': 2}.get(kind, 0), *(image.size if image else (0, 0)))
        row(len(scene['lights']))
        for lamp in scene['lights']:
            direction = np.array(lamp['dir'], float)
            direction /= np.linalg.norm(direction)
            side = np.cross(direction, lamp['ax'])
            side /= np.linalg.norm(side)
            power = np.array(lamp['c']) * lamp['e'] * settings['lamps'] / math.pi**2
            row(*lamp['p'], *np.cross(side, direction)*lamp['w'], *side*lamp['l'], *direction, *power)


def develop(path, shot, exposure):
    """Filter irradiance over similar surfaces, retaining texture and silhouette edges."""
    w, h = shot['width'], shot['height']
    data = np.memmap(path, dtype='f4', mode='r', shape=(h, w, 10))
    # Each pass reads at most its radius beyond the previous one. Overlap
    # strips by the sum of those radii so there are no horizontal joins.
    steps = (1, 2, 4, 8)
    margin = sum(steps)
    pixels = np.empty((h, w, 3), dtype='uint8')
    for y in range(0, h, 160):
        end = min(h, y+160)
        start = max(0, y-margin)
        strip = filter_strip(data[start:end+margin], shot['pano'], exposure, steps)
        pixels[y:end] = strip[y-start:end-start]
    return Image.fromarray(pixels)


def filter_strip(data, wrap, exposure, steps):
    h, w = data.shape[:2]
    albedo = data[:, :, 3:6] + .08
    color = data[:, :, :3] / albedo
    for step in steps:
        for axis in (0, 1):
            total = color * 2
            weights = np.full((h, w), 2, dtype='f4')
            for delta in (-step, step):
                indices = np.arange(data.shape[axis]) + delta
                if axis == 1 and wrap:
                    indices %= w
                else:
                    indices = indices.clip(0, data.shape[axis]-1)
                neighbor = np.take(data, indices, axis=axis)
                diff = data[:, :, 3:9] - neighbor[:, :, 3:9]
                dist = (data[:, :, 9]-neighbor[:, :, 9]) / (.04 + .05*data[:, :, 9])
                k = np.exp(-np.sum(diff*diff, axis=2)*16 - dist*dist)
                total += np.take(color, indices, axis=axis) * k[:, :, None]
                weights += k
            color = total / weights[:, :, None]
    x = color * albedo * exposure
    mapped = x*(2.51*x+.03)/(x*(2.43*x+.59)+.14)
    return (255*mapped.clip(0, 1)**(1/2.2)).astype('uint8')


def tracer():
    """The renderer made ready beforehand, as in the Mac app, or None. Otherwise it is compiled for every batch."""
    ready = os.getenv('DRAFTTOUR_TRACE')
    return ready if ready and Path(ready).is_file() else None


def tools():
    compiler = shutil.which(os.environ['CXX']) if os.getenv('CXX') else shutil.which('c++') or shutil.which('clang++')
    return compiler, shutil.which(os.getenv('NODE') or 'node')


def missing():
    """What has to be installed before rooms can be rendered, or ''."""
    compiler, node = tools()
    if not node:
        return 'Rendering needs Node.js. Install it from nodejs.org, then try again.'
    if tracer():
        return ''
    # A new Mac has a stand-in for the compiler, which only offers to install the real one.
    if not compiler or sys.platform == 'darwin' and compiler == '/usr/bin/c++' and subprocess.run(['/usr/bin/xcode-select', '-p'], capture_output=True).returncode:
        return 'Rendering needs Apple’s Command Line Tools. Run xcode-select --install in Terminal, then try again.' if sys.platform == 'darwin' else 'Rendering needs a C++17 compiler.'
    return ''


def run(m, out, rooms=(), still=True, panorama=False, width=1280, samples=16, job=None):
    job = job or jobs.Job()
    shots = cameras(m, rooms, still, panorama, width, samples)
    compiler, node = tools()
    if not (compiler or tracer()) or not node:
        raise RenderError('Rendering requires Node.js and a C++17 compiler. Set NODE and CXX to their executable paths.')
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        def invoke(*args, line=None):
            code, _, errors = job.run(args, line, folder)
            if code:
                raise RenderError(f'{args[0]} exited with {code}. {errors[-1000:]}')
        job.at(0, 'Preparing the model')
        binary = tracer() or folder/('trace.exe' if os.name == 'nt' else 'trace')
        if not tracer():
            invoke(Path(compiler).absolute(), '-O3', '-std=c++17', '-pthread', HERE/'trace.cpp', '-o', binary)
        scene = dict(floors=[web.data(f, m.floors) for f in m.floors], models=models.used(m.floors))
        (folder/'scene.json').write_text(json.dumps(scene, allow_nan=False), encoding='utf-8')
        invoke(Path(node).absolute(), HERE/'export.js')
        write_job(folder, m)
        out.mkdir(parents=True, exist_ok=True)
        # Reuse one scratch image even for a full building at 4K.
        for i, shot in enumerate(shots):
            job.stretch(.04 + .96*i/len(shots), .04 + .96*(i+1)/len(shots))
            job.at(0, shot['name'] + (' · 360°' if shot['pano'] else '') + (f' · picture {i+1} of {len(shots)}' if len(shots) > 1 else ''))
            rows = lambda text, height=shot['height']: job.at(.92*int(text.split()[1])/height) if text.startswith('ROW ') else None
            with (folder/'camera.txt').open('w', encoding='utf-8') as file:
                print(shot['width'], shot['height'], samples, int(shot['pano']), *shot['position'], *shot['direction'], file=file)
            invoke(binary, line=rows)
            job.at(.92)
            image = develop(folder/'frame.raw', shot, m.lighting.get('exposure', 1))
            if shot['pano']:
                image.save(out/shot['filename'], quality=95, subsampling=0, xmp=panorama_xmp(*image.size))
            else:
                image.save(out/shot['filename'])
        gallery(m.name, out, shots)
    return shots


def gallery(name, folder, shots):
    """One offline page with the original images and an interactive panorama viewer."""
    views = []
    for shot in shots:
        data = base64.b64encode((folder/shot['filename']).read_bytes()).decode()
        mime = 'jpeg' if shot['pano'] else 'png'
        views.append(dict(shot, url=f'data:image/{mime};base64,{data}'))
    payload = json.dumps(dict(name=name, views=views)).replace('<', r'\u003c')
    from ..web import three_script
    three = three_script() if any(s['pano'] for s in shots) else ''
    page = (HERE/'gallery.html').read_text(encoding='utf-8').replace('/* three */', three).replace('/* data */', payload)
    (folder/'gallery.html').write_text(page, encoding='utf-8')


def panorama_xmp(width, height):
    return f"""<x:xmpmeta xmlns:x="adobe:ns:meta/">
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description rdf:about="" xmlns:GPano="http://ns.google.com/photos/1.0/panorama/"
 GPano:ProjectionType="equirectangular" GPano:UsePanoramaViewer="True"
 GPano:FullPanoWidthPixels="{width}" GPano:FullPanoHeightPixels="{height}"
 GPano:CroppedAreaImageWidthPixels="{width}" GPano:CroppedAreaImageHeightPixels="{height}"
 GPano:CroppedAreaLeftPixels="0" GPano:CroppedAreaTopPixels="0"/>
</rdf:RDF></x:xmpmeta>""".encode()

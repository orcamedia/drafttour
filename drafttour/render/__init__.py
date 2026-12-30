"""Room pictures and 360° panoramas of the tour's model.

Blender draws them when it is installed: its renderer, Cycles, gives the quality of a photo in seconds. Without Blender, Cycles
alone draws the same pictures where it is there: in the app for Macs with Apple silicon (cycles.py). Otherwise the small renderer in
trace.cpp does, which needs a compiler only. All get the same scene, the same light and the same cameras.
"""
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
from shapely.geometry import Polygon

from .. import bake, jobs, lightfiles, models, photofinish, web
from ..model import LIGHT_DEFAULTS
from . import cycles, looks, view

HERE = Path(__file__).resolve().parent
PHOTO, QUICK = 'photo', 'quick'                            # drawn by Cycles, with or without Blender, or by the small renderer
HOUSE = 'House from outside'                               # its pictures: from the garden, and from above
SAMPLES = {PHOTO: 128, QUICK: 16}                          # rays for each pixel when none are asked for


class RenderError(Exception):
    pass


def check(m, rooms, still, panorama, width, samples):
    """Refuse what cannot be drawn: no kind of picture, a wrong size, a room the plan does not have. It takes no time, so it can be asked before the work begins."""
    if not still and not panorama:
        raise RenderError('Choose a still, a panorama or both.')
    if not 160 <= width <= 4096 or width % 2 or not 1 <= samples <= 4096:
        raise RenderError('Use an even width from 160 to 4096 and 1 to 4096 samples.')
    names = {r.name for floor in m.floors for r in floor.rooms} | {*outdoors(m)}
    missing = set(rooms) - names
    if missing:
        raise RenderError(f'Unknown room {sorted(missing)[0]!r}. Available rooms: {", ".join(sorted(names))}')
    if rooms and not still and HOUSE in outdoors(m) and set(rooms) == {HOUSE}:
        raise RenderError(f'There is no 360° picture of the house itself. Choose a place to stand in: {", ".join(outdoors(m)[1:])}.')


def outdoors(m):
    """What there is to show outside: the house itself, then the garden, the pools and the areas with a name."""
    return [HOUSE, *(q['name'] for q in m.outside.places)] if getattr(m, 'outside', None) else []


NIGHT = 2                                                  # how much of the exposure of a room the small renderer gives a night outside
DAYLIGHT = .42                                             # how much of the exposure of a room a picture in the open needs
in_the_open = lambda m: NIGHT if getattr(m, 'night', False) else DAYLIGHT


def around(m, rooms, still, panorama, width, index):
    """The pictures of the outside: the house from the garden and from above, and what a visitor sees in each place there."""
    o, building = m.outside.data, Polygon(m.floors[0].shell.exterior)
    ground, high = -o['drop'], max(o['top'], (o['roof'] or {}).get('top', 0))
    size = dict(width=width, height=round(width*9/16), pano=False, bright=in_the_open(m))

    def shot(name, at, look, lens, tilt=0, shift=0, end='', **how):
        nonlocal index
        index += 1
        dx, dz = look[0]-at[0], look[1]-at[1]
        length = math.hypot(dx, dz) or 1
        slug = re.sub('[^a-z0-9]+', '-', name.lower()).strip('-') or 'garden'
        pano = how.get('pano')
        return size | how | dict(name=name, floor='', filename=f'{index:02}-{slug}{end}' + ('-360.jpg' if pano else '.png'), position=[at[0]/1000, at[2]/1000, at[1]/1000],
                                 direction=[dx/length*math.cos(tilt), math.sin(tilt), dz/length*math.cos(tilt)], lens=round(lens, 2), shift=shift)
    shots = []
    if still and (not rooms or HOUSE in rooms):
        shots += [shot(HOUSE, *(f := view.house(m, building, ground, high))[:2], lens=24, shift=f[2]), shot(HOUSE, *(b := view.above(m, building, ground, high))[:2], lens=35, tilt=b[2], end='-from-above')]
    for q in m.outside.places:
        if rooms and q['name'] not in rooms: continue
        at = [*q['spot'], ground + q.get('up', 0) + 1500]
        if still: shots.append(shot(q['name'], at, q['look'], lens=20, tilt=-.04))
        if panorama: shots.append(shot(q['name'], at, q['look'], lens=view.SENSOR/2, pano=True, height=width//2))
    return shots


def cameras(m, rooms, still, panorama, width, samples):
    """Where the camera of each picture stands and looks. Finding the best corner of a room takes a moment, more so with many rooms."""
    check(m, rooms, still, panorama, width, samples)
    shots = []
    index = 0
    for floor in m.floors:
        for room in floor.rooms:
            index += 1
            if rooms and room.name not in rooms:
                continue
            slug = re.sub('[^a-z0-9]+', '-', room.name.lower()).strip('-') or 'room'
            for pano in [False, True]:
                if not (panorama if pano else still):
                    continue
                if pano:                                   # where a visitor of the tour stands, at the height of the eye
                    spot, look, lens, eye = room.stand, room.look, view.SENSOR / 2, 1500
                else:                                      # where a photographer would: see view.py. The room's camera setting goes first
                    own = room.camera
                    lens = own.get('lens') or view.lens_for(room)
                    spot, look = view.compose(floor, room, lens, own.get('at'), own.get('look'))
                    eye = own.get('height', view.EYE)
                x, z = spot
                y = floor.elevation + min(eye, floor.ceiling - 150)
                dx, dz = look[0]-x, look[1]-z
                length = math.hypot(dx, dz)
                direction = [dx/length, 0, dz/length] if length else [0, 0, -1]
                filename = f'{index:02}-{slug}' + ('-360.jpg' if pano else '.png')
                shots.append(dict(name=room.name, floor=floor.title, filename=filename, pano=pano, position=[x/1000, y/1000, z/1000],
                                  direction=direction, lens=round(lens, 2), shift=0 if pano else view.SHIFT, width=width, height=width//2 if pano else round(width*9/16), **({'bright': in_the_open(m)} if room.sky else {})))      # a terrace open to the sky is as bright as the garden
    return shots + (around(m, rooms, still, panorama, width, index) if getattr(m, 'outside', None) else [])


def pattern(kind):
    """The colour of a finish as a seamless picture of one repeat, or None for a plain one. looks.py has all of it."""
    return looks.pattern(kind)


def _opened(text, mode):
    image = models.open_image(io.BytesIO(base64.b64decode(text.split(',', 1)[1]))).convert(mode)
    image.thumbnail((2048, 2048))
    return image


def surfaces(folder, m):
    """(the lamps, the light settings, every material as numbers, the same as export.js described them)."""
    scene = json.loads((folder/'surfaces.json').read_text(encoding='utf-8'))
    settings = LIGHT_DEFAULTS | m.lighting
    materials = []
    photos = web.ground({q['photo'] for q in scene['materials'] if q.get('photo')})
    for material in scene['materials']:
        kind = material.get('kind')
        if kind == 'leaf' and not material.get('photo'): kind = 'plain'      # of a house plant drawn by us: a shape, with no picture to be cut out of
        rgb = np.array(list(bytes.fromhex(material['color'][1:]))) / 255
        if photo := photos.get(material.get('photo')):      # it says how much lighter or darker each spot is than the colour, as in the tour
            material |= dict(image=photo['map'], scale=photo['size'], gain=[float(c) * photo['gain'] * material.get('dim', 1) for c in material.get('gain') or rgb**2.2], **({'normal': photo['bumps']} if 'bumps' in photo else {}))
        if kind == 'lamp':
            if settings['lamps']:
                rgb = np.array([1., .82, .5])
            else:
                kind, rgb = 'plain', np.ones(3)
        repeat, relief, rough, sheen, wander = looks.spec(kind)
        if photo := photofinish.pictures([kind]).get(kind):     # its colour is taken as light, not as rgb ** 2.2, so that its average comes out right
            light = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4) * photo['gain']
            material |= dict(image=photo['map'], r=photo['rough'], gain=[float(c) for c in light], **({'normal': photo['bumps']} if 'bumps' in photo else {}))
            repeat, sheen, wander = photo['size'], photofinish.KINDS.get(kind, {}).get('sheen', 0), .02
        angle = math.radians(material.get('rotation', 0))
        materials.append(dict(
            color=material.get('gain') or [float(c) for c in rgb**2.2], rough=material.get('r', rough), metal=material.get('m', 0), holes=material.get('holes', 0),
            scale=material.get('scale', repeat), cos=math.cos(angle), sin=math.sin(angle), kind=kind or 'plain', own=bool(material.get('image')),
            relief=relief, sheen=sheen or (looks.spec('fabric')[3] if material.get('cloth') else 0), wander=wander, box=bool(material.get('box')), model=bool(material.get('model'))))
    files = {k: q for f in m.floors for k, q in lightfiles.data(f.light_files, f.lights_used).items()}
    lightfiles.prepare(folder, scene['lights'], files)
    return scene['lights'], settings, materials, scene['materials']


def write_job(folder, m):
    """The scene for trace.cpp, as plain numbers, with the colour of every material that has a picture in <number>.rgba,
    or in that of the first one with the same picture."""
    lights, settings, materials, described = surfaces(folder, m)
    warmth = settings['warmth']
    solar = np.array([1, 1-.45*warmth, 1-.8*warmth]) * settings['direct'] * 13/math.pi
    sky = np.array([.78, .88, 1]) * 2.2 * settings['sky']
    with (folder/'job.txt').open('w', encoding='utf-8') as file:
        def row(*fields):
            print(*fields, file=file)
        first = {}
        row(*m.sun, *solar, *sky, .002+.02*settings['softness'], 6*settings['lamps'], len(materials))
        for i, (o, said) in enumerate(zip(materials, described)):
            # a part of a model has no measure for a pattern here: it keeps its plain colour, or its own picture
            key = said['image'] if o['own'] else i
            if key not in first:
                first[key] = i, _opened(said['image'], 'RGBA') if o['own'] else None if said.get('model') else pattern(o['kind'])
            there, image = first[key]
            if image and there == i:
                (folder/f'{i}.rgba').write_bytes(image.tobytes())
            row(*o['color'], o['rough'], o['metal'], o['holes'], o['scale'], o['cos'], o['sin'], {'glass': 1, 'lamp': 2, 'sheer': 3, 'ribbed': 3, 'tinted': 4, 'water': 4, 'leaf': 5, 'tint': 6}.get(o['kind'], 0), *(image.size if image else (0, 0)), there)
        row(len(lights)); tables, files = {}, {k: q for f in m.floors for k, q in lightfiles.data(f.light_files, f.lights_used).items()}
        for lamp in lights:
            direction = np.array(lamp['dir'], float)
            direction /= np.linalg.norm(direction)
            side = np.cross(direction, lamp['ax'])
            side /= np.linalg.norm(side)
            power = np.array(lamp['c']) * lamp['e'] * settings['lamps'] / math.pi**2
            half = lamp.get('spread', math.pi)/2           # a cone fades to nothing at this angle. The lamp gives as much light as without one
            row(*lamp['p'], *np.cross(side, direction)*lamp['w'], *side*lamp['l'], *direction, *power, *((math.tan(half), 1/(math.tan(half) - half)) if half < 1.57 else (0, 0)), tables.setdefault(lamp['ies'], len(tables)) if lamp.get('ies') else -1, *lamp.get('a0', (0, 0, 0)))
        row(len(tables))                                   # how much brighter than an even lamp each measured one is, for every degree away from its axis and every direction around
        for name in tables:
            given = lightfiles.gain(*next((files[l['file']], l['up']) for l in lights if l.get('ies') == name))
            row(len(given), len(given[0]), *(f'{x:.6g}' for r in given for x in r))


def write_photo(folder, m, shots, samples):
    """The scene for blender_render.py. Every material names its pictures in maps: colour, and where it has them height and
    rough (of a finish, from looks.py), or normal and shine (a model's own). A picture that several use is written once."""
    lights, settings, materials, described = surfaces(folder, m)
    files, tall = {}, {}

    def kept(key, make):
        if key not in files:
            files[key] = f'map-{len(files)}.png'
            image = make()
            image.save(folder/files[key], compress_level=1)
            tall[files[key]] = image.height / image.width
        return files[key]
    for o, said in zip(materials, described):
        maps = o['maps'] = {}
        if o['own']:
            maps['colour'] = kept(said['image'], lambda: _opened(said['image'], 'RGBA'))
            if not o['model']:                             # a picture of a finish keeps its shape: its width is one repeat
                o['tall'] = tall[maps['colour']]
        elif look := looks.look(o['kind']):
            for name, a in zip(('colour', 'height', 'rough'), look):
                if a is not None and (name != 'height' or o['relief']):
                    maps[name] = kept((o['kind'], name), lambda a=a: Image.fromarray(a))
        for name, key in (('normal', 'normal'), ('shine', 'shine')):
            if said.get(key):
                maps[name] = kept(said[key], lambda key=key: _opened(said[key], 'RGB'))
    (folder/'photo.json').write_text(json.dumps(dict(
        materials=materials, lights=lights, sun=list(m.sun), lighting={k: float(settings[k]) for k in LIGHT_DEFAULTS}, samples=samples,
        shots=[dict(file=f'shot-{i}.png', pano=s['pano'], position=s['position'], direction=s['direction'], lens=s['lens'], shift=s['shift'], lift=(-2.4 if getattr(m, 'night', False) else .6) if 'bright' in s else 0, width=s['width'], height=s['height'])
               for i, s in enumerate(shots)])), encoding='utf-8')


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


def blender():
    """(Blender, Node) when both are there for pictures of photo quality, or None."""
    try:
        found = bake.program('blender', 'BLENDER', *bake.BLENDER), bake.program('node', 'NODE', *bake.NODE)
    except bake.BakeError:
        return None
    return found if shutil.which(found[0]) else None       # BLENDER can name one that is no longer there


def photographer():
    """(what draws pictures of photo quality, Node, whether it is Cycles without Blender), or None. Blender goes first."""
    if found := blender():
        return *found, False
    try:
        return (cycles.program(), bake.program('node', 'NODE', *bake.NODE), True) if cycles.program() else None
    except bake.BakeError:
        return None


def slow():
    """Whether pictures of photo quality are drawn on the processor here, so that Studio can say so before."""
    found = photographer()
    return bool(found and found[2] and cycles.slow())


def engine_for(asked=None):
    """Which renderer draws: the one asked for, or the best this computer has."""
    if asked not in (None, PHOTO, QUICK):
        raise RenderError(f'Unknown renderer {asked!r}. Use {PHOTO} or {QUICK}.')
    if asked == PHOTO and not photographer():
        raise RenderError('Pictures of photo quality need Blender 5, which is free, and Node.js. Install Blender from blender.org, then try again.')
    return asked or (PHOTO if photographer() else QUICK)


def missing():
    """What has to be installed before rooms can be rendered, or ''."""
    if photographer():
        return ''
    compiler, node = tools()
    if not node:
        return 'Rendering needs Node.js. Install it from nodejs.org, then try again.'
    if tracer():
        return ''
    # A new Mac has a stand-in for the compiler, which only offers to install the real one.
    if not compiler or sys.platform == 'darwin' and compiler == '/usr/bin/c++' and subprocess.run(['/usr/bin/xcode-select', '-p'], capture_output=True).returncode:
        return 'Rendering needs Apple’s Command Line Tools. Run xcode-select --install in Terminal, then try again.' if sys.platform == 'darwin' else 'Rendering needs a C++17 compiler.'
    return ''


def run(m, out, rooms=(), still=True, panorama=False, width=1280, samples=None, job=None, engine=None, page=True):
    """Draw the rooms into out. engine: PHOTO, QUICK, or None for the best one this computer has. page: with a page that shows them. Every shot tells which drew it."""
    job = job or jobs.Job()
    by = engine_for(engine)
    shots = cameras(m, rooms, still, panorama, width, samples or SAMPLES[by])
    samples = samples or SAMPLES[by]
    if by == QUICK and samples > 512:
        raise RenderError('The small renderer takes 1 to 512 samples.')
    compiler, node = tools()
    if by == PHOTO:
        program, node, alone = photographer()
    elif not (compiler or tracer()) or not node:
        raise RenderError('Rendering requires Node.js and a C++17 compiler. Set NODE and CXX to their executable paths.')
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        def invoke(*args, line=None, env=None):
            code, said, errors = job.run(args, line, folder, env)
            if code:
                raise RenderError(f'{Path(args[0]).name} exited with {code}. {(errors or said)[-1000:]}')
            return said
        job.at(0, 'Preparing the model')
        scene = dict(floors=[web.data(f, m.floors) for f in m.floors], models=models.used(m.floors, fine=by == PHOTO), outside=m.outside.data if getattr(m, 'outside', None) else None)
        (folder/'scene.json').write_text(json.dumps(scene, allow_nan=False), encoding='utf-8')
        invoke(Path(node).absolute(), HERE/'export.js')
        out.mkdir(parents=True, exist_ok=True)
        title = lambda i, shot: shot['name'] + (' · 360°' if shot['pano'] else '') + (f' · picture {i+1} of {len(shots)}' if len(shots) > 1 else '')
        if by == PHOTO:
            write_photo(folder, m, shots, samples)
            at = [0]

            def line(text):                                # PHOTO shot 2, PHOTO exposed after its small first picture, then Sample 12/128 from a Blender that says so
                if text.startswith('PHOTO shot '):
                    at[0] = int(text.split()[2])
                    job.stretch(.04 + .96*at[0]/len(shots), .04 + .96*(at[0]+1)/len(shots))
                    job.at(0, title(at[0], shots[at[0]]))
                elif text == 'PHOTO compiling':            # only Cycles alone says this, and only once on a computer
                    job.at(0, 'Preparing the graphics chip. Only the first pictures wait for this, about half a minute')
                elif text == 'PHOTO exposed':
                    job.at(.1, title(at[0], shots[at[0]]))
                elif found := re.search(r'Sample (\d+)/(\d+)', text):
                    job.at(.1 + .87*int(found[1])/int(found[2]))
            if alone:
                draw(folder, program, invoke, line)
            else:
                said = invoke(program, '-b', '--factory-startup', '--python-exit-code', '1', '-P', HERE/'blender_render.py', '--', folder, line=line)
                if 'PHOTO done' not in said:
                    raise RenderError('Blender stopped before the pictures were made. ' + said[-1000:])
                if 'PHOTO device CPU' in said: print('  no graphics chip found for Blender, so the pictures were made on the processor')
            for i, shot in enumerate(shots):
                with Image.open(folder/f'shot-{i}.png') as image:
                    image = image.convert('RGB')
                    if shot['pano']:
                        image.save(out/shot['filename'], quality=95, subsampling=0, xmp=panorama_xmp(*image.size))
                    else:
                        image.save(out/shot['filename'])
        else:
            binary = tracer() or folder/('trace.exe' if os.name == 'nt' else 'trace')
            if not tracer():
                invoke(Path(compiler).absolute(), '-O3', '-std=c++17', '-pthread', HERE/'trace.cpp', '-o', binary)
            write_job(folder, m)
            # Reuse one scratch image even for a full building at 4K.
            for i, shot in enumerate(shots):
                job.stretch(.04 + .96*i/len(shots), .04 + .96*(i+1)/len(shots))
                job.at(0, title(i, shot))
                rows = lambda text, height=shot['height']: job.at(.92*int(text.split()[1])/height) if text.startswith('ROW ') else None
                with (folder/'camera.txt').open('w', encoding='utf-8') as file:
                    print(shot['width'], shot['height'], samples, int(shot['pano']), *shot['position'], *shot['direction'], view.SENSOR/shot['lens'], shot['shift'], file=file)
                invoke(binary, line=rows)
                job.at(.92)
                image = develop(folder/'frame.raw', shot, m.lighting.get('exposure', 1)*shot.get('bright', 1))
                if shot['pano']:
                    image.save(out/shot['filename'], quality=95, subsampling=0, xmp=panorama_xmp(*image.size))
                else:
                    image.save(out/shot['filename'])
        for shot in shots: shot['engine'] = by
        if page: gallery(m.name, out, shots)
    return shots


def draw(folder, program, invoke, line):
    """What blender_render.py does, with Cycles alone: every picture of photo.json, after a small one that shows how bright it has to be."""
    job = json.loads((folder/'photo.json').read_text(encoding='utf-8'))
    chip = 'METAL' if 'METAL' in invoke(program, '--list-devices') else 'CPU'
    if chip == 'CPU': print('  no graphics chip found for Cycles, so the pictures were made on the processor')
    cycles.write_scene(folder, job)
    for i, shot in enumerate(job['shots']):
        line(f'PHOTO shot {i}')
        lift = cycles.write_view(folder/'view.xml', shot)

        def light(width, samples, line=None):
            height = round(shot['height']*width/shot['width'])
            invoke(program, '--device', chip, '--background', '--samples', str(samples), '--width', str(width), '--height', str(height), '--lift', f'{lift:.6f}', '--output', folder/'light.raw', folder/'view.xml',
                   line=line, env=cycles.kept())
            try:
                return cycles.read(folder/'light.raw', width, height)
            except (OSError, ValueError):
                raise RenderError('Cycles stopped before the pictures were made.') from None
        width, samples = cycles.SMALL
        small = lambda: light(min(width, shot['width']), samples, lambda text: line('PHOTO compiling') if 'kernels loaded' in text else None)
        try:
            first = small()
        except RenderError:
            if chip == 'CPU': raise
            chip = 'CPU'                                   # a graphics chip that is listed and cannot draw, as in a virtual Mac
            print('  the graphics chip could not draw, so the pictures were made on the processor')
            first = small()
        gain = cycles.exposure(first) * 2**shot['lift'] * job['lighting']['exposure']
        line('PHOTO exposed')
        pixels = cycles.film(light(shot['width'], job['samples'], line) * gain)
        Image.fromarray((pixels*255 + .5).astype('u1')).save(folder/shot['file'], compress_level=1)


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

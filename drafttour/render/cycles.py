"""Room pictures by Cycles alone, the renderer of Blender as a small program of its own (mac/cycles.sh or windows/cycles.ps1 makes it).

It gets what blender_render.py gets from render.write_photo, photo.json, vertices.bin and the pictures of the materials, and
draws the same: the same materials, light, camera and number of rays. When something changes there it has to change here as
well: tests/test_cycles.py compares the two. The sky comes from sky.py, and the colours of a photo from film() below.
"""
import math
import os
import sys
from pathlib import Path
from xml.sax.saxutils import quoteattr

import numpy as np

from . import sky

HERE = Path(__file__).resolve().parent
MADE = HERE.parents[1] / 'dist/cycles'                     # where those put it in a copy of the repository
SMALL = 256, 24                                            # width and rays of the small first picture, which the exposure is set by
SUN_AND_SKY = 13, 2.2, .25                                 # how strong the sun is, the even sky that lights the rooms, and the sky one sees


def program():
    """The renderer, or None where it is not."""
    asked = os.getenv('DRAFTTOUR_CYCLES')
    place = Path(asked) if asked else MADE / ('cycles.exe' if sys.platform == 'win32' else 'cycles')
    return place if sys.platform in ('darwin', 'win32') and place.is_file() and os.access(place, os.X_OK) else None


def slow():
    """Whether the program can only use the processor, which takes many times as long as a graphics chip. The one for Windows is made so."""
    return sys.platform != 'darwin'


def kept():
    """What the program finds in its surroundings: where it keeps what it compiles for the graphics chip on its first use, which takes a while."""
    usual = Path(os.environ['LOCALAPPDATA']) / 'DraftTour' if sys.platform == 'win32' and os.getenv('LOCALAPPDATA') else Path.home() / 'Library/Caches/DraftTour'
    return dict(XDG_CACHE_HOME=os.getenv('XDG_CACHE_HOME') or str(usual))


# ---------- the colours of a photo
IN = np.array([[0.53736, 0.3687, 0.09395], [0.13726, 0.76148, 0.10126], [0.10194, 0.17222, 0.72583]])
OUT = np.array([[2.0092, -0.79621, -0.21296], [-0.30424, 1.2938, 0.01048], [-0.21223, -0.21378, 1.426]])
CURVE = np.array([0, 0.00205, 0.00208, 0.00432, 0.00836, 0.01533, 0.02655, 0.04531, 0.06908, 0.09743, 0.13239, 0.17431, 0.22757, 0.29055, 0.36656, 0.45575, 0.54591,
                  0.62806, 0.69929, 0.76121, 0.81378, 0.85864, 0.89702, 0.92934, 0.95721, 0.98124, 1.00046, 1.01876, 1, 1, 1, 1, 1, 1])
WIDE, HUE = np.array([[.6274, .3293, .0433], [.0691, .9195, .0114], [.0164, .088, .8956]]), 0.659      # light as the colours of Rec. 2020 name it


def film(light):
    """Light as the numbers of a picture, from 0 to 1, as film would show it: bright colours run into white instead of being cut off.

    The three layers of a film each see a little of the other two colours. That is the first table. The curve is how dark each gets, for
    every half stop from 2^-10. That shifts the hue of strong colours, and HUE says how much of the shift stays. The second table takes the
    mixing back. The numbers are fitted to the AgX of Blender, with its look Medium High Contrast, which blender_render.py uses.
    """
    seen = np.interp(np.log2(np.maximum(light @ IN.T, 1e-9)), np.arange(len(CURVE)) / 2 - 10, CURVE)
    seen = np.where(seen < .04045, seen / 12.92, ((np.maximum(seen, 0) + .055) / 1.055) ** 2.4)
    low, high, was = seen.min(-1, keepdims=True), seen.max(-1, keepdims=True), light @ WIDE.T
    least = was.min(-1, keepdims=True)
    part = (was - least) / np.maximum(was.max(-1, keepdims=True) - least, 1e-9)      # where the middle one of the three colours lies between the others
    seen = (seen + (low + part * (high - low) - seen) * HUE) @ OUT.T
    return np.clip(np.where(seen < .0031308, seen * 12.92, 1.055 * np.maximum(seen, 1e-9) ** (1 / 2.4) - .055), 0, 1)


def exposure(light):
    """What to multiply the light by, so that the room, not the sky in its windows, comes out as bright as a photographer would set it."""
    grey = np.sort((light @ np.array([.2126, .7152, .0722])).ravel())
    return .2 / max(float(grey[int(len(grey) * .4)]), 1e-4)


def read(path, width, height):
    """The light that the program left: four numbers for each pixel, from the bottom row up."""
    return np.fromfile(path, 'f4').reshape(height, width, 4)[::-1, :, :3]


# ---------- the scene, in the program's own words
def turned(a):
    """y up -> z up."""
    a = np.asarray(a, float)
    return np.stack([a[..., 0], -a[..., 2], a[..., 1]], -1)


def said(value):
    if isinstance(value, str): return value
    if isinstance(value, bool): return 'true' if value else 'false'
    return ' '.join(f'{v:.9g}' for v in np.ravel(value))


def tag(kind, inside=None, /, **values):
    begin = f'<{kind}' + ''.join(f' {k}={quoteattr(said(v))}' for k, v in values.items())
    return begin + '/>' if inside is None else f'{begin}>\n{inside}\n</{kind}>'


def unit(v):
    return v / np.linalg.norm(v)


def facing(z):
    """The axes x, y and z of something that looks along z, with y as far up as it can be."""
    z = unit(z)
    x = np.cross([0, 0, 1.], z)
    x = unit(x) if np.linalg.norm(x) > 1e-6 else np.array([1., 0, 0])
    return x, np.cross(z, x), z


def placed(x, y, z, at, inside):
    return tag('transform', inside, matrix=[*x, 0, *y, 0, *z, 0, *at, 1])


class Graph:
    """The nodes of one material and the lines between them."""
    def __init__(self):
        self.lines, self.links, self.count = [], [], 0

    def new(self, kind, **values):
        self.count += 1
        self.lines.append(tag(kind, name=f'n{self.count}', **values))
        return f'n{self.count}'

    def link(self, a, b):
        self.links.append(tag('connect', **{'from': a, 'to': b}))

    def math(self, how, a, b, **more):
        """A sum of a, the way out of another node, and b, a number or another such way out. Returns its own way out."""
        n = self.new('math', math_type=how, **({} if isinstance(b, str) else {'value2': b}), **more)
        self.link(a, f'{n} value1')
        if isinstance(b, str): self.link(b, f'{n} value2')
        return f'{n} value'

    def mix(self, part, a, b):
        n = self.new('mix_closure', **({} if isinstance(part, str) else {'fac': part}))
        if isinstance(part, str): self.link(part, f'{n} fac')
        self.link(a, f'{n} closure1')
        self.link(b, f'{n} closure2')
        return f'{n} closure'

    def seen(self):
        """1 for the eye and for what mirrors show, 0 for light that goes on to light the room."""
        n = self.new('light_path')
        return self.math('maximum', f'{n} is_camera_ray', f'{n} is_glossy_ray')

    def __str__(self):
        return '\n'.join(self.lines + self.links)


def lamp(l, to):
    """The shader of a lamp with a light file: how strong it is in the direction that the ray leaves in. to: turns a direction from y up to z up."""
    g = Graph()
    way, vector, ies, glow = g.new('geometry'), g.new('combine_xyz'), g.new('ies_light', filename=l['ies']), g.new('emission', color=[1, 1, 1])
    for k, a in zip('xyz', (l['a90'], l['a0'], l['dir'])):
        n = g.new('vector_math', math_type='dot_product', vector2=-unit(to(np.array(a, float))))
        g.link(f'{way} incoming', f'{n} vector1')
        g.link(f'{n} value', f'{vector} {k}')
    g.link(f'{vector} vector', f'{ies} vector')
    g.link(f'{ies} fac', f'{glow} strength')
    g.link(f'{glow} emission', 'output surface')
    return g


def lamp_shaders(lamps, to, parts):
    """Put the shaders of lamps with a light file into parts. Returns the name of the one for each lamp."""
    names = []
    for i, l in enumerate(lamps):
        names.append(f'light{i}' if l.get('ies') else 'light')
        if l.get('ies'): parts.append(tag('shader', lamp(l, to), name=names[-1]))
    return names


def land(near):
    """The ground around the building, fading into the haze far away."""
    g = Graph()
    far, fade = g.new('camera_info'), g.new('map_range', from_min=20, from_max=600, to_min=0, to_max=1, clamp=True)
    haze, p = g.new('mix_color', blend_type='mix', a=near, b=[.62, .7, .78]), g.new('principled_bsdf', roughness=.9)
    g.link(f'{far} view_distance', f'{fade} value')
    g.link(f'{fade} result', f'{haze} fac')
    g.link(f'{haze} result', f'{p} base_color')
    g.link(f'{p} BSDF', 'output surface')
    return g


def material(o, lamps):
    if o['kind'] == 'land': return land(o['color'])
    g, kind, colour = Graph(), o['kind'], o['color']
    if kind == 'lamp':                                     # it glows for the eye. The light itself comes from the lamps
        glow = g.new('emission', color=colour)
        g.link(g.math('multiply', g.seen(), 6 * lamps), f'{glow} strength')
        g.link(f'{glow} emission', 'output surface')
    elif kind in ('glass', 'tinted', 'tint'):                      # a thin pane: light goes straight through, the eye sees a little shine on it
        clear = g.new('transparent_bsdf', color=[.4 + .6 * c for c in colour] if kind == 'tinted' else [.58 + .42 * c for c in colour] if kind == 'tint' else [.965, .98, .99])
        shine, fresnel = g.new('glossy_bsdf', roughness=.02, color=[.8, .8, .8]), g.new('fresnel', IOR=1.45)
        g.link(g.mix(g.math('multiply', g.math('multiply', f'{fresnel} fac', .6), g.seen()), f'{clear} BSDF', f'{shine} BSDF'), 'output surface')
    elif kind == 'ribbed':                                 # its ribs bend what the eye sees. Light on its way to the room goes straight through, as through any pane
        ray, bent = g.new('light_path'), g.new('glass_bsdf', color=[.6 + .4 * c for c in colour], roughness=.03, IOR=1.45)
        clear = g.new('transparent_bsdf', color=[.7 + .3 * c for c in colour])
        g.link(g.mix(g.math('maximum', g.seen(), f'{ray} is_transmission_ray'), f'{clear} BSDF', f'{bent} BSDF'), 'output surface')
    elif kind == 'water':                                  # its colour deepens what lies under it, and small waves break what it mirrors
        clear, shine, fresnel = g.new('transparent_bsdf', color=[.78 + .22 * c for c in colour]), g.new('glossy_bsdf', roughness=.03, color=[.8, .8, .8]), g.new('fresnel', IOR=1.33)
        at, wave = g.new('texture_coordinate'), g.new('noise_texture', scale=2.6, detail=3, roughness=.5, lacunarity=2, use_normalize=True)
        bump = g.new('bump', strength=.35, distance=.03, filter_width=.1)
        g.link(f'{at} object', f'{wave} vector')
        g.link(f'{wave} fac', f'{bump} height')
        for n in (shine, fresnel): g.link(f'{bump} normal', f'{n} normal')
        g.link(g.mix(f'{fresnel} fac', f'{clear} BSDF', f'{shine} BSDF'), 'output surface')
    elif kind == 'sheer':                                  # thin curtains: some light goes straight through, the rest is spread to both sides
        clear, front, back = g.new('transparent_bsdf', color=[1, 1, 1]), g.new('diffuse_bsdf', color=colour), g.new('translucent_bsdf', color=colour)
        g.link(g.mix(.55, f'{clear} BSDF', g.mix(.5, f'{front} BSDF', f'{back} BSDF')), 'output surface')
    else:
        solid(g, o)
    return g


def solid(g, o):
    """Everything one cannot look through, with its pictures. looks.py says what they are."""
    maps, here = o['maps'], None
    sheen = dict(sheen_weight=o['sheen'], sheen_roughness=.5) if o['sheen'] else {}      # cloth is lighter where the eye skims it
    p = g.new('principled_bsdf', base_color=o['color'], roughness=o['rough'], metallic=o['metal'], **sheen)
    if o['box'] and maps:                                  # laid on from the six sides, by the metre
        at, here = g.new('texture_coordinate'), g.new('mapping', mapping_type='point', scale=[1 / o['scale']] * 3)
        g.link(f'{at} object', f'{here} vector')

    def picture(name, colour=False, smooth=False):
        n = g.new('image_texture', filename=maps[name], colorspace='__builtin_srgb' if colour else 'data', interpolation='cubic' if smooth else 'linear',
                  **(dict(projection='box', projection_blend=.2) if here else {}))
        if here: g.link(f'{here} vector', f'{n} vector')
        return n
    if 'colour' in maps:
        shown = picture('colour', True)
        tint = g.new('mix_color', blend_type='multiply', fac=1, a=o['color'], use_clamp=False)
        g.link(f'{shown} color', f'{tint} b')
        tone = f'{tint} result'
        if o['wander']:                                    # a little lighter here and darker there, so that no repeat can be counted
            at, cloud = g.new('texture_coordinate'), g.new('noise_texture', scale=1.4, detail=3, roughness=.5, lacunarity=2, use_normalize=True)
            span, shade = g.new('map_range', from_min=.3, from_max=.7, to_min=1 - o['wander'], to_max=1 + o['wander'], clamp=True), g.new('hsv', hue=.5, saturation=1, fac=1)
            g.link(f'{at} object', f'{cloud} vector')
            g.link(f'{cloud} fac', f'{span} value')
            g.link(f'{span} result', f'{shade} value')
            g.link(tone, f'{shade} color')
            tone = f'{shade} color'
        g.link(tone, f'{p} base_color')
        if o['kind'] == 'leaf':                            # light shines through to its other side. Where the picture has nothing, it has nothing either
            clear, through = g.new('transparent_bsdf', color=[1, 1, 1]), g.new('translucent_bsdf')
            g.link(tone, f'{through} color')
            g.link(g.mix(g.math('greater_than', f'{shown} alpha', o['holes']), f'{clear} BSDF', g.mix(.4, f'{p} BSDF', f'{through} BSDF')), 'output surface')
            return
        if o['holes'] > 0: g.link(g.math('greater_than', f'{shown} alpha', o['holes']), f'{p} alpha')
    if 'rough' in maps: g.link(g.math('multiply', picture('rough') + ' color', 2 * o['rough'], use_clamp=True), f'{p} roughness')
    if 'shine' in maps:                                    # green is how rough, blue how much of a metal
        parts = g.new('separate_color')
        g.link(picture('shine') + ' color', f'{parts} color')
        g.link(g.math('multiply', f'{parts} g', o['rough'], use_clamp=True), f'{p} roughness')
        g.link(g.math('multiply', f'{parts} b', o['metal'], use_clamp=True), f'{p} metallic')
    if 'normal' in maps:                                   # which way every point of the surface faces
        turn = g.new('normal_map', space='tangent', strength=1)
        g.link(picture('normal') + ' color', f'{turn} color')
        g.link(f'{turn} normal', f'{p} normal')
    elif 'height' in maps:                                 # joints, threads and pores, as deep as they are
        bump = g.new('bump', strength=1, distance=o['relief'], filter_width=.1)
        g.link(picture('height', smooth=True) + ' color', f'{bump} height')
        g.link(f'{bump} normal', f'{p} normal')
    g.link(f'{p} BSDF', 'output surface')


def shapes(folder, materials):
    """One mesh for each material, in a file of its own: for every corner its place, its normal and where it is on its picture. And the ground."""
    v = np.fromfile(folder / 'vertices.bin', np.float32).reshape(-1, 9)
    corners = v.reshape(-1, 3, 9).copy()
    face = np.cross(corners[:, 1, :3] - corners[:, 0, :3], corners[:, 2, :3] - corners[:, 0, :3])
    back = (face * corners[:, :, 3:6].sum(1)).sum(1) < 0   # drawn the other way round than its normals say: it would be black
    corners[back] = corners[back][:, [0, 2, 1]]
    ids = corners[:, 0, 8].astype(int)
    for i in np.unique(ids):
        a, o = corners[ids == i].reshape(-1, 9), materials[i]
        x, y = (a[:, 6] * o['cos'] - a[:, 7] * o['sin']) / o['scale'], (a[:, 7] * o['cos'] + a[:, 6] * o['sin']) / o['scale'] / o.get('tall', 1)
        normal = turned(a[:, 3:6])
        long = np.linalg.norm(normal, axis=1, keepdims=True)
        np.concatenate([turned(a[:, :3]), normal / np.where(long, long, 1), np.stack([x, 1 - y], -1)], 1).astype('<f4').tofile(folder / f'mesh-{i}.bin')
        yield tag('state', tag('mesh', corners=f'mesh-{i}.bin'), shader=f'm{i}', interpolation='smooth')
    if not any(o['kind'] == 'land' for o in materials):    # a plan with a garden brings its own
        k, low = 2000, float(v[:, 1].min()) - .05
        yield tag('state', tag('mesh', P=[-k, -k, low, k, -k, low, k, k, low, -k, k, low], verts='0 1 2 3', nverts='4'), shader='ground')


def write_scene(folder, J):
    """scene.xml: all but the camera."""
    lighting, (x, up, depth) = J['lighting'], J['sun']
    sun, even, shown = SUN_AND_SKY
    parts = [tag('film', filter_type='blackman_harris', filter_width=1.5)]
    sky.write(folder / 'sky.hdr', J['sun'])
    g = Graph()
    light, eye, picture = g.new('background', color=[.78, .88, 1], strength=even * lighting['sky']), g.new('background', strength=shown * lighting['sky']), g.new('environment_texture', filename='sky.hdr', colorspace='scene_linear')
    g.link(f'{picture} color', f'{eye} color')
    g.link(g.mix(g.seen(), f'{light} background', f'{eye} background'), 'output surface')
    parts.append(tag('background', g))
    parts += [tag('shader', material(o, lighting['lamps']), name=f'm{i}') for i, o in enumerate(J['materials'])]
    parts.append(tag('shader', land([.3, .32, .28]), name='ground'))
    g = Graph()
    g.link(g.new('emission', color=[1, 1, 1], strength=1) + ' emission', 'output surface')
    parts.append(tag('shader', g, name='light'))
    parts += shapes(folder, J['materials'])
    lamps, names = [], lamp_shaders(J['lights'], turned, parts)
    for l, look in zip(J['lights'], names):
        z, a = -unit(turned(l['dir'])), turned(l['ax'])
        a = unit(a - z * (a @ z))
        made = placed(a, np.cross(z, a), z, turned(l['p']), tag('light', light_type='area', sizeu=l['w'], sizev=l['l'], strength=np.array(l['c']) * l['e'] * lighting['lamps'], spread=l.get('spread', math.pi), use_mis=True))
        parts.append(tag('state', made, shader=look)) if look != 'light' else lamps.append(made)
    warm = lighting['warmth']
    lamps.append(placed(*facing(np.array([x, -depth, up], float)), [0, 0, 0],
                        tag('light', light_type='sun', angle=.004 + .04 * lighting['softness'], strength=np.array([1, 1 - .45 * warm, 1 - .8 * warm]) * sun * lighting['direct'], use_mis=True)))
    parts.append(tag('state', '\n'.join(lamps), shader='light'))
    (folder / 'scene.xml').write_text(tag('cycles', '\n'.join(parts)), encoding='utf-8')


def write_view(path, shot):
    """The camera of one picture, with how carefully it is drawn. Returns how far the camera is shifted up."""
    x, y, z = facing(-turned(shot['direction']))
    wide = shot['width'] / shot['height']
    if shot['pano']:                                       # its middle is where the camera looks
        (x, y, z), eye = (-z, -x, y), dict(camera_type='panorama', panorama_type='equirectangular')
    else:
        z, eye = -z, dict(camera_type='perspective', fov=2 * math.atan(18 / shot['lens'] / wide))
    camera = placed(x, y, z, turned(shot['position']), tag('camera', width=str(shot['width']), height=str(shot['height']), nearclip=.03, farclip=5000, **eye))
    how = tag('integrator', max_bounce='8', max_diffuse_bounce='6', max_glossy_bounce='4', max_transmission_bounce='8', max_volume_bounce='0', transparent_max_bounce='32',
              sample_clamp_indirect=8, caustics_reflective=False, caustics_refractive=False, use_adaptive_sampling=True, adaptive_threshold=.015, adaptive_min_samples='16',
              use_denoise=True, denoiser_type='openimagedenoise', denoiser_prefilter='accurate', light_sampling_threshold=.01, filter_glossy=1, sampling_pattern='blue_noise_round')
    path.write_text(tag('cycles', f'{how}\n{camera}\n<include src="scene.xml"/>'), encoding='utf-8')
    return 0 if shot['pano'] else 2 * wide * shot['shift']

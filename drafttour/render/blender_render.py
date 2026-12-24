"""Runs inside Blender: blender -b --factory-startup -P blender_render.py -- <folder>

Draws the pictures listed in photo.json with Cycles. The folder holds what export.js and render.write_photo left there:
vertices.bin with every triangle of the scene, and one <number>.rgba for each material that has a picture.
The light is the plan's, as in the bake: a sun, an even sky and the lamps. What the eye sees outside is a real sky.
"""
import json
import math
import sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Matrix, Vector

folder = Path(sys.argv[-1])
J = json.loads((folder / 'photo.json').read_text(encoding='utf-8'))
lighting = J['lighting']
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
W = lambda a: np.stack([a[..., 0], -a[..., 2], a[..., 1]], -1)        # y up -> z up
RELIEF = dict(wood=.25, tile=.35, grain=.1, weave=.5, carpet=.5)      # how strongly the joints and threads of a pattern stand out


def nodes(owner):
    if owner.node_tree is None: owner.use_nodes = True
    t = owner.node_tree; t.nodes.clear()
    def new(kind, **values):
        n = t.nodes.new(kind)
        for k, value in values.items(): setattr(n, k, value)
        return n
    return t, new, t.links.new


def seen_only(t, new, link):
    """1 for the eye and for what mirrors show, 0 for light that goes on to light the room."""
    path, both = new('ShaderNodeLightPath'), new('ShaderNodeMath', operation='MAXIMUM')
    link(path.outputs['Is Camera Ray'], both.inputs[0]); link(path.outputs['Is Glossy Ray'], both.inputs[1])
    return both.outputs[0]


def material(i, o):
    m = bpy.data.materials.new(f'm{i}')
    t, new, link = nodes(m)
    out, kind, colour = new('ShaderNodeOutputMaterial'), o['kind'], (*o['color'], 1)
    if kind == 'lamp':                                                # it glows for the eye. The light itself comes from the lamps below
        glow = new('ShaderNodeEmission'); glow.inputs[0].default_value = colour
        gain = new('ShaderNodeMath', operation='MULTIPLY'); gain.inputs[1].default_value = 6 * lighting['lamps']
        link(seen_only(t, new, link), gain.inputs[0]); link(gain.outputs[0], glow.inputs[1]); link(glow.outputs[0], out.inputs[0])
        return m
    if kind == 'glass':                                               # a thin pane: light goes straight through, the eye sees a little shine on it
        clear, shine, mix, fresnel, some = new('ShaderNodeBsdfTransparent'), new('ShaderNodeBsdfGlossy'), new('ShaderNodeMixShader'), new('ShaderNodeFresnel'), new('ShaderNodeMath', operation='MULTIPLY')
        clear.inputs[0].default_value = (.965, .98, .99, 1); shine.inputs['Roughness'].default_value = .02; fresnel.inputs[0].default_value = 1.45
        part = new('ShaderNodeMath', operation='MULTIPLY'); part.inputs[1].default_value = .6
        link(fresnel.outputs[0], part.inputs[0]); link(part.outputs[0], some.inputs[0]); link(seen_only(t, new, link), some.inputs[1])
        link(some.outputs[0], mix.inputs[0]); link(clear.outputs[0], mix.inputs[1]); link(shine.outputs[0], mix.inputs[2]); link(mix.outputs[0], out.inputs[0])
        return m
    p = new('ShaderNodeBsdfPrincipled')
    p.inputs['Base Color'].default_value = colour; p.inputs['Roughness'].default_value = o['rough']; p.inputs['Metallic'].default_value = o['metal']
    w, h = o['size']
    if w:
        a = np.frombuffer((folder / f'{i}.rgba').read_bytes(), np.uint8).reshape(h, w, 4)[::-1].astype(np.float32) / 255
        im = bpy.data.images.new(f't{i}', w, h, alpha=True); im.pixels.foreach_set(a.ravel()); im.update(); im.pack()
        tex = new('ShaderNodeTexImage'); tex.image = im
        tint = new('ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); tint.inputs[0].default_value = 1; tint.inputs[6].default_value = colour
        link(tex.outputs[0], tint.inputs[7]); link(tint.outputs[2], p.inputs['Base Color'])
        if o['holes'] > 0:
            cut = new('ShaderNodeMath', operation='GREATER_THAN'); cut.inputs[1].default_value = o['holes']
            link(tex.outputs['Alpha'], cut.inputs[0]); link(cut.outputs[0], p.inputs['Alpha'])
        if not o['own'] and kind in RELIEF:
            bump = new('ShaderNodeBump'); bump.inputs['Strength'].default_value = RELIEF[kind]; bump.inputs['Distance'].default_value = .002
            link(tex.outputs[0], bump.inputs['Height']); link(bump.outputs[0], p.inputs['Normal'])
    link(p.outputs[0], out.inputs[0])
    return m


# ---------- the scene: one mesh for each material
made = [material(i, o) for i, o in enumerate(J['materials'])]
v = np.fromfile(folder / 'vertices.bin', np.float32).reshape(-1, 9).copy()
tri = v.reshape(-1, 3, 9)
face = np.cross(tri[:, 1, :3] - tri[:, 0, :3], tri[:, 2, :3] - tri[:, 0, :3])
back = (face * tri[:, :, 3:6].sum(1)).sum(1) < 0                       # drawn the other way round than its normals say: Cycles would shade it black
tri[back] = tri[back][:, [0, 2, 1]]
ids = v[::3, 8].astype(int)
for i in np.unique(ids):
    a, o = v[np.repeat(ids == i, 3)], J['materials'][i]
    n = len(a)
    me = bpy.data.meshes.new(f'g{i}')
    me.vertices.add(n); me.vertices.foreach_set('co', W(a[:, 0:3]).astype(np.float32).ravel())
    me.loops.add(n); me.loops.foreach_set('vertex_index', np.arange(n, dtype=np.int32))
    me.polygons.add(n // 3); me.polygons.foreach_set('loop_start', np.arange(0, n, 3, dtype=np.int32)); me.polygons.foreach_set('loop_total', np.full(n // 3, 3, np.int32))
    x, y = (a[:, 6] * o['cos'] - a[:, 7] * o['sin']) / o['scale'], (a[:, 7] * o['cos'] + a[:, 6] * o['sin']) / o['scale']
    me.uv_layers.new(name='uv').data.foreach_set('uv', np.stack([x, 1 - y], -1).astype(np.float32).ravel())
    me.update(calc_edges=True)
    me.polygons.foreach_set('use_smooth', np.ones(n // 3, bool))
    me.normals_split_custom_set_from_vertices(W(a[:, 3:6]).tolist())
    me.materials.append(made[i])
    sc.collection.objects.link(bpy.data.objects.new(me.name, me))

# ---------- the ground, fading into the haze far away
g = bpy.data.meshes.new('ground'); k, low = 2000, float(v[:, 1].min()) - .05
g.from_pydata([(-k, -k, low), (k, -k, low), (k, k, low), (-k, k, low)], [], [[0, 1, 2, 3]])
gm = bpy.data.materials.new('ground')
t, new, link = nodes(gm)
out, p, far, fade, haze = new('ShaderNodeOutputMaterial'), new('ShaderNodeBsdfPrincipled'), new('ShaderNodeCameraData'), new('ShaderNodeMapRange'), new('ShaderNodeMix', data_type='RGBA')
fade.inputs['From Min'].default_value = 20; fade.inputs['From Max'].default_value = 600
haze.inputs[6].default_value = (.3, .32, .28, 1); haze.inputs[7].default_value = (.62, .7, .78, 1); p.inputs['Roughness'].default_value = .9
link(far.outputs['View Distance'], fade.inputs['Value']); link(fade.outputs[0], haze.inputs[0]); link(haze.outputs[2], p.inputs['Base Color']); link(p.outputs[0], out.inputs[0])
g.materials.append(gm); sc.collection.objects.link(bpy.data.objects.new('ground', g))

# ---------- light: the lamps, the sun and an even sky, as bright as the plan says
for n, l in enumerate(J['lights']):
    d = bpy.data.lights.new(f'lamp{n}', 'AREA'); d.shape = 'RECTANGLE'; d.size, d.size_y = l['w'], l['l']; d.energy = l['e'] * lighting['lamps']; d.color = l['c']
    ob = bpy.data.objects.new(d.name, d); sc.collection.objects.link(ob)
    z = -Vector(W(np.array(l['dir']))).normalized(); x = Vector(W(np.array(l['ax']))); x = (x - z * x.dot(z)).normalized(); y = z.cross(x)
    ob.matrix_world = Matrix.Translation(W(np.array(l['p']))) @ Matrix((x, y, z)).transposed().to_4x4()
    ob.visible_camera = ob.visible_glossy = False                     # the fitting itself is what shows
sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); sc.collection.objects.link(sun)
warmth = lighting['warmth']
sun.data.energy = 13 * lighting['direct']; sun.data.angle = .004 + .04 * lighting['softness']; sun.data.color = (1, 1 - .45 * warmth, 1 - .8 * warmth)
sx, up, depth = J['sun']
sun.rotation_euler = Vector((sx, -depth, up)).to_track_quat('Z', 'Y').to_euler()
world = bpy.data.worlds.new('sky'); sc.world = world
t, new, link = nodes(world)
out, even, shown, mix, sky = new('ShaderNodeOutputWorld'), new('ShaderNodeBackground'), new('ShaderNodeBackground'), new('ShaderNodeMixShader'), new('ShaderNodeTexSky')
even.inputs[0].default_value = (.78, .88, 1, 1); even.inputs[1].default_value = 2.2 * lighting['sky']
for name, value in (('sky_type', 'MULTIPLE_SCATTERING'), ('sun_elevation', math.atan2(up, math.hypot(sx, depth))), ('sun_rotation', math.atan2(sx, -depth)), ('sun_disc', False)):
    try: setattr(sky, name, value)
    except (AttributeError, TypeError): pass                          # another Blender names its skies differently: its own first choice will do
shown.inputs[1].default_value = .25 * lighting['sky']
link(sky.outputs[0], shown.inputs[0]); link(seen_only(t, new, link), mix.inputs[0]); link(even.outputs[0], mix.inputs[1]); link(shown.outputs[0], mix.inputs[2]); link(mix.outputs[0], out.inputs[0])

# ---------- how it is drawn
sc.render.engine = 'CYCLES'
c = sc.cycles
pr = bpy.context.preferences.addons['cycles'].preferences
for kind in ('METAL', 'OPTIX', 'CUDA', 'HIP', 'ONEAPI'):
    try: pr.compute_device_type = kind
    except TypeError: continue
    pr.get_devices()
    if [x for x in pr.devices if x.type == kind]:
        for x in pr.devices: x.use = x.type == kind
        c.device = 'GPU'; break
print('PHOTO device', c.device, flush=True)
c.use_adaptive_sampling = True; c.adaptive_threshold = .015; c.adaptive_min_samples = 16
c.max_bounces = 8; c.diffuse_bounces = 6; c.glossy_bounces = 4; c.transmission_bounces = 8; c.transparent_max_bounces = 32
c.sample_clamp_indirect = 8; c.caustics_reflective = c.caustics_refractive = False; c.use_denoising = True
try: c.denoiser = 'OPENIMAGEDENOISE'
except TypeError: pass
sc.view_settings.view_transform = 'AgX'
try: sc.view_settings.look = 'AgX - Medium High Contrast'
except TypeError: pass
cam = bpy.data.cameras.new('camera'); eye = bpy.data.objects.new('camera', cam); sc.collection.objects.link(eye); sc.camera = eye
cam.sensor_fit = 'HORIZONTAL'; cam.sensor_width = 36; cam.clip_start = .03; cam.clip_end = 5000
form = sc.render.image_settings


def exposure(path):
    """Stops to add so that the room, not the sky in its windows, comes out as bright as a photographer would set it."""
    i = bpy.data.images.load(str(path))
    a = np.empty(i.size[0] * i.size[1] * 4, np.float32); i.pixels.foreach_get(a)
    bpy.data.images.remove(i)
    light = np.sort(a.reshape(-1, 4)[:, :3] @ np.array([.2126, .7152, .0722], np.float32))
    return math.log2(.2 / max(float(light[int(len(light) * .4)]), 1e-4))


for n, shot in enumerate(J['shots']):
    print('PHOTO shot', n, flush=True)
    f = Vector(W(np.array(shot['direction'], float))).normalized()
    eye.matrix_world = Matrix.Translation(W(np.array(shot['position'], float))) @ (-f).to_track_quat('Z', 'Y').to_matrix().to_4x4()
    if shot['pano']:
        cam.type = 'PANO'; cam.panorama_type = 'EQUIRECTANGULAR'; cam.shift_y = 0
    else:
        cam.type = 'PERSP'; cam.lens = shot['lens']; cam.shift_y = shot['shift']
    sc.render.resolution_x, sc.render.resolution_y = shot['width'], shot['height']
    # a small picture first, to set the exposure by
    sc.render.resolution_percentage = max(8, min(100, round(100 * 256 / shot['width']))); c.samples = 24; sc.view_settings.exposure = 0
    form.file_format = 'OPEN_EXR'; form.color_depth = '32'; sc.render.filepath = str(folder / 'probe.exr')
    bpy.ops.render.render(write_still=True)
    sc.view_settings.exposure = exposure(sc.render.filepath) + math.log2(lighting['exposure'])
    print('PHOTO exposed', flush=True)
    sc.render.resolution_percentage = 100; c.samples = J['samples']
    form.file_format = 'PNG'; form.color_depth = '8'; form.color_mode = 'RGB'; sc.render.filepath = str(folder / shot['file'])
    bpy.ops.render.render(write_still=True)
print('PHOTO done', flush=True)

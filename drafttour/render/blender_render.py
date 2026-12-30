"""Runs inside Blender: blender -b --factory-startup -P blender_render.py -- <folder>

Draws the pictures listed in photo.json with Cycles. The folder holds what export.js and render.write_photo left there:
vertices.bin with every triangle of the scene, and the pictures that the materials name: their colour, their relief and
how their shine varies (looks.py), or the pictures a model brought along.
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
PICTURES = {}


def nodes(owner):
    if owner.node_tree is None: owner.use_nodes = True
    t = owner.node_tree; t.nodes.clear()
    def new(kind, **values):
        n = t.nodes.new(kind)
        for k, value in values.items(): setattr(n, k, value)
        return n
    return t, new, t.links.new


def picture(name, colour):
    """A picture of the folder, read once however many materials use it. Not a colour: numbers, which no colour space may change."""
    if name not in PICTURES:
        PICTURES[name] = bpy.data.images.load(str(folder / name))
        if not colour: PICTURES[name].colorspace_settings.name = 'Non-Color'
    return PICTURES[name]


def seen_only(t, new, link):
    """1 for the eye and for what mirrors show, 0 for light that goes on to light the room."""
    path, both = new('ShaderNodeLightPath'), new('ShaderNodeMath', operation='MAXIMUM')
    link(path.outputs['Is Camera Ray'], both.inputs[0]); link(path.outputs['Is Glossy Ray'], both.inputs[1])
    return both.outputs[0]


def land(m, near):
    """The ground around the building, fading into the haze far away."""
    t, new, link = nodes(m)
    out, p, far, fade, haze = new('ShaderNodeOutputMaterial'), new('ShaderNodeBsdfPrincipled'), new('ShaderNodeCameraData'), new('ShaderNodeMapRange'), new('ShaderNodeMix', data_type='RGBA')
    fade.inputs['From Min'].default_value = 20; fade.inputs['From Max'].default_value = 600
    haze.inputs[6].default_value = near; haze.inputs[7].default_value = (.62, .7, .78, 1); p.inputs['Roughness'].default_value = .9
    link(far.outputs['View Distance'], fade.inputs['Value']); link(fade.outputs[0], haze.inputs[0]); link(haze.outputs[2], p.inputs['Base Color']); link(p.outputs[0], out.inputs[0])
    return m


def material(i, o):
    m = bpy.data.materials.new(f'm{i}')
    t, new, link = nodes(m)
    out, kind, colour = new('ShaderNodeOutputMaterial'), o['kind'], (*o['color'], 1)
    if kind == 'lamp':                                                # it glows for the eye. The light itself comes from the lamps below
        glow = new('ShaderNodeEmission'); glow.inputs[0].default_value = colour
        gain = new('ShaderNodeMath', operation='MULTIPLY'); gain.inputs[1].default_value = 6 * lighting['lamps']
        link(seen_only(t, new, link), gain.inputs[0]); link(gain.outputs[0], glow.inputs[1]); link(glow.outputs[0], out.inputs[0])
        return m
    if kind in ('glass', 'tinted', 'tint'):                                               # a thin pane: light goes straight through, the eye sees a little shine on it
        clear, shine, mix, fresnel, some = new('ShaderNodeBsdfTransparent'), new('ShaderNodeBsdfGlossy'), new('ShaderNodeMixShader'), new('ShaderNodeFresnel'), new('ShaderNodeMath', operation='MULTIPLY')
        clear.inputs[0].default_value = (*(.4 + .6 * c for c in o['color']), 1) if kind == 'tinted' else (*(.58 + .42 * c for c in o['color']), 1) if kind == 'tint' else (.965, .98, .99, 1); shine.inputs['Roughness'].default_value = .02; fresnel.inputs[0].default_value = 1.45
        part = new('ShaderNodeMath', operation='MULTIPLY'); part.inputs[1].default_value = .6
        link(fresnel.outputs[0], part.inputs[0]); link(part.outputs[0], some.inputs[0]); link(seen_only(t, new, link), some.inputs[1])
        link(some.outputs[0], mix.inputs[0]); link(clear.outputs[0], mix.inputs[1]); link(shine.outputs[0], mix.inputs[2]); link(mix.outputs[0], out.inputs[0])
        return m
    if kind == 'ribbed':                                              # its ribs bend what the eye sees. Light on its way to the room goes straight through, as through any pane
        clear, bent, mix, path, eye = new('ShaderNodeBsdfTransparent'), new('ShaderNodeBsdfGlass'), new('ShaderNodeMixShader'), new('ShaderNodeLightPath'), new('ShaderNodeMath', operation='MAXIMUM')
        clear.inputs[0].default_value = (*(.7 + .3 * c for c in o['color']), 1); bent.inputs['Color'].default_value = (*(.6 + .4 * c for c in o['color']), 1); bent.inputs['Roughness'].default_value = .03; bent.inputs['IOR'].default_value = 1.45
        link(seen_only(t, new, link), eye.inputs[0]); link(path.outputs['Is Transmission Ray'], eye.inputs[1])
        link(eye.outputs[0], mix.inputs[0]); link(clear.outputs[0], mix.inputs[1]); link(bent.outputs[0], mix.inputs[2]); link(mix.outputs[0], out.inputs[0])
        return m
    if kind == 'water':                                               # clear water: its colour deepens what lies under it, and small waves break what it mirrors
        clear, shine, mix, fresnel, wave, bump = new('ShaderNodeBsdfTransparent'), new('ShaderNodeBsdfGlossy'), new('ShaderNodeMixShader'), new('ShaderNodeFresnel'), new('ShaderNodeTexNoise'), new('ShaderNodeBump')
        clear.inputs[0].default_value = (*(.78 + .22 * c for c in o['color']), 1); shine.inputs['Roughness'].default_value = .03; fresnel.inputs[0].default_value = 1.33
        wave.inputs['Scale'].default_value = 2.6; wave.inputs['Detail'].default_value = 3; bump.inputs['Strength'].default_value = .35; bump.inputs['Distance'].default_value = .03
        link(new('ShaderNodeTexCoord').outputs['Object'], wave.inputs['Vector']); link(wave.outputs[0], bump.inputs['Height'])
        for n in (shine, fresnel): link(bump.outputs[0], n.inputs['Normal'])
        link(fresnel.outputs[0], mix.inputs[0]); link(clear.outputs[0], mix.inputs[1]); link(shine.outputs[0], mix.inputs[2]); link(mix.outputs[0], out.inputs[0])
        return m
    if kind == 'land': return land(m, colour)
    if kind == 'sheer':                                               # thin curtains: some light goes straight through, the rest is spread to both sides
        clear, front, back, spread, mix = new('ShaderNodeBsdfTransparent'), new('ShaderNodeBsdfDiffuse'), new('ShaderNodeBsdfTranslucent'), new('ShaderNodeMixShader'), new('ShaderNodeMixShader')
        front.inputs[0].default_value = back.inputs[0].default_value = colour; spread.inputs[0].default_value = .5; mix.inputs[0].default_value = .55
        link(front.outputs[0], spread.inputs[1]); link(back.outputs[0], spread.inputs[2]); link(clear.outputs[0], mix.inputs[1]); link(spread.outputs[0], mix.inputs[2]); link(mix.outputs[0], out.inputs[0])
        return m
    p = new('ShaderNodeBsdfPrincipled')
    maps = o['maps']
    p.inputs['Base Color'].default_value = colour; p.inputs['Roughness'].default_value = o['rough']; p.inputs['Metallic'].default_value = o['metal']
    if o['sheen']:                                                    # cloth and carpet are lighter where the eye skims them
        p.inputs['Sheen Weight'].default_value = o['sheen']; p.inputs['Sheen Roughness'].default_value = .5
    here = None
    if o['box'] and maps:                                             # laid on from the six sides, by the metre
        place = new('ShaderNodeMapping'); place.inputs['Scale'].default_value = (1 / o['scale'],) * 3
        link(new('ShaderNodeTexCoord').outputs['Object'], place.inputs['Vector']); here = place.outputs[0]

    def value(kind, k, **more):
        n = new('ShaderNodeMath', operation=kind, **more); n.inputs[1].default_value = k
        return n

    def tex(name, colour=False, smooth=False):
        n = new('ShaderNodeTexImage'); n.image = picture(maps[name], colour)
        if smooth: n.interpolation = 'Cubic'                          # a relief with straight steps between its pixels would show them
        if here: n.projection = 'BOX'; n.projection_blend = .2; link(here, n.inputs['Vector'])
        return n
    if 'colour' in maps:
        shown = tex('colour', True)
        tint = new('ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); tint.inputs[0].default_value = 1; tint.inputs[6].default_value = colour
        link(shown.outputs[0], tint.inputs[7]); tone = tint.outputs[2]
        if o['wander']:                                               # a little lighter here and darker there, so that no repeat can be counted
            cloud, span, shade = new('ShaderNodeTexNoise'), new('ShaderNodeMapRange'), new('ShaderNodeHueSaturation')
            cloud.inputs['Scale'].default_value = 1.4; cloud.inputs['Detail'].default_value = 3
            span.inputs['From Min'].default_value = .3; span.inputs['From Max'].default_value = .7
            span.inputs['To Min'].default_value = 1 - o['wander']; span.inputs['To Max'].default_value = 1 + o['wander']
            link(new('ShaderNodeTexCoord').outputs['Object'], cloud.inputs['Vector']); link(cloud.outputs[0], span.inputs['Value'])
            link(span.outputs[0], shade.inputs['Value']); link(tone, shade.inputs['Color']); tone = shade.outputs[0]
        link(tone, p.inputs['Base Color'])
        if o['holes'] > 0:
            cut = value('GREATER_THAN', o['holes'])
            link(shown.outputs['Alpha'], cut.inputs[0]); link(cut.outputs[0], p.inputs['Alpha'])
    if 'rough' in maps:                                               # of a finish: stored with a half for 1
        by = value('MULTIPLY', 2 * o['rough'], use_clamp=True)
        link(tex('rough').outputs[0], by.inputs[0]); link(by.outputs[0], p.inputs['Roughness'])
    if 'shine' in maps:                                               # of a model, as its file has it: green is how rough, blue how much of a metal
        parts = new('ShaderNodeSeparateColor'); link(tex('shine').outputs[0], parts.inputs[0])
        for channel, name, k in (('Green', 'Roughness', o['rough']), ('Blue', 'Metallic', o['metal'])):
            by = value('MULTIPLY', k, use_clamp=True)
            link(parts.outputs[channel], by.inputs[0]); link(by.outputs[0], p.inputs[name])
    if 'normal' in maps:                                              # of a model: which way every point of its surface faces
        turn = new('ShaderNodeNormalMap', uv_map='uv')
        link(tex('normal').outputs[0], turn.inputs['Color']); link(turn.outputs[0], p.inputs['Normal'])
    elif 'height' in maps:                                            # of a finish: its joints, threads and pores, as deep as they are
        bump = new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 1; bump.inputs['Distance'].default_value = o['relief']
        link(tex('height', smooth=True).outputs[0], bump.inputs['Height']); link(bump.outputs[0], p.inputs['Normal'])
    if kind == 'leaf':                                                # light shines through to its other side. Where the picture has nothing, it has nothing either
        clear, through, both, all_ = new('ShaderNodeBsdfTransparent'), new('ShaderNodeBsdfTranslucent'), new('ShaderNodeMixShader'), new('ShaderNodeMixShader')
        t.links.remove(p.inputs['Alpha'].links[0]); link(tone, through.inputs[0]); both.inputs[0].default_value = .4
        link(p.outputs[0], both.inputs[1]); link(through.outputs[0], both.inputs[2]); link(cut.outputs[0], all_.inputs[0]); link(clear.outputs[0], all_.inputs[1]); link(both.outputs[0], all_.inputs[2])
        link(all_.outputs[0], out.inputs[0])
        return m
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
    x, y = (a[:, 6] * o['cos'] - a[:, 7] * o['sin']) / o['scale'], (a[:, 7] * o['cos'] + a[:, 6] * o['sin']) / o['scale'] / o.get('tall', 1)
    me.uv_layers.new(name='uv').data.foreach_set('uv', np.stack([x, 1 - y], -1).astype(np.float32).ravel())
    me.update(calc_edges=True)
    me.polygons.foreach_set('use_smooth', np.ones(n // 3, bool))
    me.normals_split_custom_set_from_vertices(W(a[:, 3:6]).tolist())
    me.materials.append(made[i])
    sc.collection.objects.link(bpy.data.objects.new(me.name, me))

# ---------- the ground. A plan with a garden brings its own
g = bpy.data.meshes.new('ground'); k, low = 2000, float(v[:, 1].min()) - .05
g.from_pydata([(-k, -k, low), (k, -k, low), (k, k, low), (-k, k, low)], [], [[0, 1, 2, 3]])
g.materials.append(land(bpy.data.materials.new('ground'), (.3, .32, .28, 1)))
if not any(o['kind'] == 'land' for o in J['materials']): sc.collection.objects.link(bpy.data.objects.new('ground', g))

# ---------- light: the lamps, the sun and an even sky, as bright as the plan says
for n, l in enumerate(J['lights']):
    d = bpy.data.lights.new(f'lamp{n}', 'AREA'); d.shape = 'RECTANGLE'; d.size, d.size_y = l['w'], l['l']; d.energy = l['e'] * lighting['lamps']; d.color = l['c']; d.spread = l.get('spread', math.pi)
    if l.get('ies'):                                                  # the light its maker measured: how strong it is in the direction that the ray leaves in
        if d.node_tree is None: d.use_nodes = True
        t = d.node_tree; t.nodes.clear(); new = t.nodes.new
        way, to, ies, glow, out = new('ShaderNodeNewGeometry'), new('ShaderNodeCombineXYZ'), new('ShaderNodeTexIES'), new('ShaderNodeEmission'), new('ShaderNodeOutputLight')
        for k, a in enumerate((l['a90'], l['a0'], l['dir'])):
            s = new('ShaderNodeVectorMath'); s.operation = 'DOT_PRODUCT'; s.inputs[1].default_value = -Vector(W(np.array(a, float))).normalized()
            t.links.new(way.outputs['Incoming'], s.inputs[0]); t.links.new(s.outputs['Value'], to.inputs[k])
        ies.mode = 'EXTERNAL'; ies.filepath = str(folder / l['ies'])
        t.links.new(to.outputs[0], ies.inputs['Vector']); t.links.new(ies.outputs[0], glow.inputs['Strength']); t.links.new(glow.outputs[0], out.inputs[0])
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
    sc.view_settings.exposure = exposure(sc.render.filepath) + shot['lift'] + math.log2(lighting['exposure'])
    print('PHOTO exposed', flush=True)
    sc.render.resolution_percentage = 100; c.samples = J['samples']
    form.file_format = 'PNG'; form.color_depth = '8'; form.color_mode = 'RGB'; sc.render.filepath = str(folder / shot['file'])
    bpy.ops.render.render(write_still=True)
print('PHOTO done', flush=True)

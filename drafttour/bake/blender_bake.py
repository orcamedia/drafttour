"""Runs inside Blender: blender -b --factory-startup -P blender_bake.py -- <folder> <samples for surfaces> <samples for small parts>

shapes.py says what is in the scene. Results are plain float arrays.
"""
import sys
import time
from pathlib import Path
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.geometry import tessellate_polygon

# Blender runs this file as a standalone script, outside the drafttour package.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_lighting import set_daylight
from shapes import GARDEN, W, Scene

folder, samples, finer = Path(sys.argv[-3]), int(sys.argv[-2]), int(sys.argv[-1])
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
scene = Scene(folder, lambda rings: tessellate_polygon([[Vector((x, d, 0)) for x, d in r] for r in rings]))
S, plan, size, flip = scene.data, scene.plan, scene.size, scene.flip


def material(name, rgb, image=None):
    m = bpy.data.materials.new(name)
    if m.node_tree is None: m.use_nodes = True
    t = m.node_tree; t.nodes.clear()
    b, o = t.nodes.new('ShaderNodeBsdfDiffuse'), t.nodes.new('ShaderNodeOutputMaterial')
    b.inputs[0].default_value = (*rgb, 1); t.links.new(b.outputs[0], o.inputs[0])
    if image:
        i = t.nodes.new('ShaderNodeTexImage'); i.image = image; t.nodes.active = i
    return m


def mesh(q, mat):
    me = bpy.data.meshes.new(q.name)
    me.from_pydata(q.at.tolist(), [], q.faces)
    if q.uv is not None: me.uv_layers.new(name='light').data.foreach_set('uv', np.asarray(q.uv, np.float32).ravel())
    me.materials.append(mat)
    ob = bpy.data.objects.new(q.name, me); sc.collection.objects.link(ob)
    if q.normals is not None: me.normals_split_custom_set(q.normals.tolist())
    return ob


def measured(q, image=None):                                          # seen by the bake only. Hidden from every ray it would be skipped, so volume stays on
    ob = mesh(q, material('m-' + q.name, q.color, image and bpy.data.images.new(q.name, image, image, float_buffer=True, is_data=True)))
    for k in ('camera', 'diffuse', 'glossy', 'transmission', 'shadow'):
        setattr(ob, 'visible_' + k, False)
    return ob


mats, style = {}, []
for q in scene.solid:
    if q.color not in mats: mats[q.color] = material(f'colour{len(mats)}', q.color)
    ob = mesh(q, mats[q.color])
    if q.style: style.append(ob)
atlas, floor, ceil, small = measured(scene.atlas, size), measured(scene.floor, size), measured(scene.ceil, 1024), measured(scene.small)
small.data.color_attributes.active_color = small.data.color_attributes.new(name='light', type='FLOAT_COLOR', domain='CORNER')

# ---------- light: warm lamps, sky, low sun from the front left
lighting = plan['lighting']
for n, l in enumerate(scene.lamps):
    d = bpy.data.lights.new(f'lamp{n}', 'AREA'); d.shape = 'RECTANGLE'; d.size, d.size_y = l['w'], l['l']; d.energy = l['e'] * lighting['lamps']; d.color = l['c']; d.spread = l.get('spread', np.pi)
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
    if l['g'] == 'style': style.append(ob)
for n, at in enumerate(scene.points):
    q = bpy.data.lights.new(f'garden{n}', 'POINT'); q.energy = GARDEN['watts'] * lighting['lamps']; q.color = GARDEN['color']; q.shadow_soft_size = GARDEN['radius']
    ob = bpy.data.objects.new(q.name, q); sc.collection.objects.link(ob); ob.location = at
sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
sc.collection.objects.link(sun)
w = bpy.data.worlds.new('sky'); sc.world = w
if w.node_tree is None: w.use_nodes = True
background = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND')
set_daylight(sun, background, plan, Vector)

# ---------- bake
sc.render.engine = 'CYCLES'
c = sc.cycles
pr = bpy.context.preferences.addons['cycles'].preferences
for kind in ('METAL', 'OPTIX', 'CUDA', 'HIP', 'ONEAPI'):
    try: pr.compute_device_type = kind
    except TypeError: continue
    pr.get_devices()
    gpu = [x for x in pr.devices if x.type == kind]
    if gpu:
        for x in pr.devices: x.use = x.type == kind
        c.device = 'GPU'; break
print('BAKE device', c.device, flush=True)
c.use_adaptive_sampling = False; c.max_bounces = 8; c.diffuse_bounces = 8; c.sample_clamp_indirect = 6
bk = sc.render.bake; bk.use_pass_direct = bk.use_pass_indirect = True; bk.use_pass_color = False; bk.margin = 2; bk.use_clear = True


def denoise(a, patch=None):
    """Clean the grain with Blender's denoiser. Patches get their own made-up direction so light does not leak between them."""
    n = a.shape[0]
    d = bpy.data.scenes.new('clean'); d.render.resolution_x = d.render.resolution_y = n; d.render.resolution_percentage = 100
    d.view_settings.view_transform = 'Raw'
    t = bpy.data.node_groups.new('clean', 'CompositorNodeTree'); d.compositing_node_group = t
    t.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    dn, o = t.nodes.new('CompositorNodeDenoise'), t.nodes.new('NodeGroupOutput')

    def feed(arr, socket):
        i = bpy.data.images.new('feed', n, n, float_buffer=True, is_data=True)
        i.pixels.foreach_set(np.concatenate([arr, np.ones((n, n, 1), np.float32)], -1).astype(np.float32).ravel()); i.update(); i.pack()
        e = t.nodes.new('CompositorNodeImage'); e.image = i; t.links.new(e.outputs[0], dn.inputs[socket]); return i
    used = [feed(a, 'Image')]
    if patch is not None: used.append(feed(patch, 'Normal'))
    t.links.new(dn.outputs[0], o.inputs[0])
    f = d.render.image_settings; f.file_format = 'OPEN_EXR'; f.color_depth = '32'; f.color_mode = 'RGB'
    d.render.filepath = str(folder / 'clean.exr'); d.render.use_compositing = True
    bpy.ops.render.render(write_still=True, scene=d.name)
    i = bpy.data.images.load(d.render.filepath, check_existing=False); i.colorspace_settings.name = 'Non-Color'
    b = np.empty(n * n * 4, np.float32); i.pixels.foreach_get(b)
    for x in (*used, i): bpy.data.images.remove(x)
    bpy.data.scenes.remove(d)
    return np.maximum(b.reshape(n, n, 4)[..., :3], 0)


patches = scene.directions()


def bake(ob, name, target='IMAGE_TEXTURES'):
    bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    bk.target = target
    c.samples = finer if name == 'small' else samples
    t0 = time.time()
    bpy.ops.object.bake(type='DIFFUSE')
    if target == 'IMAGE_TEXTURES':
        i = next(n.image for n in ob.data.materials[0].node_tree.nodes if n.type == 'TEX_IMAGE')
        a = np.empty(i.size[0] * i.size[1] * 4, np.float32); i.pixels.foreach_get(a)
        a = a.reshape(i.size[1], i.size[0], 4)[..., :3]
        t1 = time.time()
        np.save(folder / f'{name}.npy', denoise(a, patches if ob is atlas else None))
        print('BAKE', name, f'{t1 - t0:.0f} s, cleaned in {time.time() - t1:.0f} s', flush=True)
    else:
        at = ob.data.color_attributes['light']
        a = np.empty(len(at.data) * 4, np.float32); at.data.foreach_get('color', a)
        a = a.reshape(-1, 3, 4)[..., :3]; a[flip] = a[flip][:, [0, 2, 1]]
        np.save(folder / f'{name}.npy', a.reshape(-1, 3))
        print('BAKE', name, f'{time.time() - t0:.0f} s', flush=True)


print('BAKE steps', 6 if style else 4, flush=True)
bake(atlas, 'atlas'); bake(floor, 'floor'); bake(ceil, 'ceil'); bake(small, 'small', 'VERTEX_COLORS')
if style:                                                             # again without the added furniture
    for ob in style: ob.hide_render = True
    bake(atlas, 'atlas0'); bake(floor, 'floor0')
print('BAKE done', flush=True)

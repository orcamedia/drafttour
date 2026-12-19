"""Runs inside Blender: blender -b --factory-startup -P blender_bake.py -- <folder> <samples>

The scene only blocks and bounces light. What is measured is a separate copy of each surface, held 2 mm off it and
pulled in from its edges, so that touching surfaces do not leave black lines. Results are plain float arrays.
"""
import json
import sys
import time
from pathlib import Path
import bpy
import numpy as np
from mathutils import Matrix, Vector

folder, samples = Path(sys.argv[-2]), int(sys.argv[-1])
S = json.loads((folder / 'scene.json').read_text())
plan = json.loads((folder / 'plan.json').read_text())
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
W = lambda a: np.stack([a[..., 0], -a[..., 2], a[..., 1]], -1)        # y up -> z up


def linear(h):
    c = np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) / 255
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def material(name, rgb, image=None):
    m = bpy.data.materials.new(name)
    if m.node_tree is None: m.use_nodes = True
    t = m.node_tree; t.nodes.clear()
    b, o = t.nodes.new('ShaderNodeBsdfDiffuse'), t.nodes.new('ShaderNodeOutputMaterial')
    b.inputs[0].default_value = (*rgb, 1); t.links.new(b.outputs[0], o.inputs[0])
    if image:
        i = t.nodes.new('ShaderNodeTexImage'); i.image = image; t.nodes.active = i
    return m


def mesh(name, verts, faces, mat, uv=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts.tolist(), [], faces)
    if uv is not None:
        me.uv_layers.new(name='light').data.foreach_set('uv', np.asarray(uv, np.float32).ravel())
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob)
    return ob


def measuring(ob):                                                    # seen by the bake only. Hidden from every ray it would be skipped, so volume stays on
    for k in ('camera', 'diffuse', 'glossy', 'transmission', 'shadow'):
        setattr(ob, 'visible_' + k, False)
    return ob


tris = lambda n: np.arange(n).reshape(-1, 3).tolist()
style = []
mats = {k: material(k, linear(c)) for k, c in S['mats'].items()}

# ---------- flat panels
P = S['panels']
o, u, v, nrm = (np.array([p[k] for p in P]) for k in 'ouvn')
for g in {p['g'] for p in P}:
    for mt in {p['mat'] for p in P if p['g'] == g}:
        i = [k for k, p in enumerate(P) if p['g'] == g and p['mat'] == mt]
        q = np.stack([o[i], o[i] + u[i], o[i] + u[i] + v[i], o[i] + v[i]], 1).reshape(-1, 3)
        ob = mesh(f'{g}-{mt}', W(q), np.arange(len(q)).reshape(-1, 4).tolist(), mats[mt])
        if g == 'style': style.append(ob)
size = S['size']
img = {k: bpy.data.images.new(k, n, n, float_buffer=True, is_data=True) for k, n in (('atlas', size), ('floor', size), ('ceil', 1024))}
q, t = [], []
for k, p in enumerate(P):
    x, y, w, h, turn = p['lm']
    nu, nv = (h, w) if turn else (w, h)                               # pixels along u and along v
    iu, iv = (min(.008, L * .2) / L for L in p['len'])
    f = lambda a, n, i: i + (a * n - .5) / (n - 1) * (1 - 2 * i)      # patch edge -> place on the panel
    for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)):
        q.append(o[k] + u[k] * f(a, nu, iu) + v[k] * f(b, nv, iv) + nrm[k] * .002)
        t.append(((x + (b if turn else a) * w) / size, (y + (a if turn else b) * h) / size))
atlas = measuring(mesh('atlas', W(np.array(q)), np.arange(len(q)).reshape(-1, 4).tolist(), material('m-atlas', (.8,) * 3, img['atlas']), t))

# ---------- small parts
pos = np.fromfile(folder / 'pos.f32', np.float32).reshape(-1, 3)
nor = np.fromfile(folder / 'nor.f32', np.float32).reshape(-1, 3)
bins, at = {}, 0
for p in S['parts']:
    bins.setdefault((p['g'], p['mat']), []).append((at, at + p['n'])); at += p['n']
for (g, mt), r in bins.items():
    a = np.concatenate([pos[i:j] for i, j in r])
    ob = mesh(f'{g}-{mt}-parts', W(a), tris(len(a)), mats[mt])
    if g == 'style': style.append(ob)
tri = pos.reshape(-1, 3, 3).astype(float)
tn = nor.reshape(-1, 3, 3).mean(1)
face = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
flip = (face * tn).sum(1) < 0                                         # leaves are measured on the side that faces up
mid = tri.mean(1, keepdims=True)
s = mid + (tri - mid) * .8 + tn[:, None] / np.maximum(np.linalg.norm(tn, axis=1), 1e-6)[:, None, None] * .002
s[flip] = s[flip][:, [0, 2, 1]]
small = measuring(mesh('small', W(s.reshape(-1, 3)), tris(len(pos)), material('m-small', (.8,) * 3)))
ca = small.data.color_attributes.new(name='light', type='FLOAT_COLOR', domain='CORNER')
small.data.color_attributes.active_color = ca

# ---------- floor and ceiling
from mathutils.geometry import tessellate_polygon
ring = np.array(plan['outline'], float) / 1000
H = plan['ceil'] / 1000


def ears(rings):                                                      # points and triangles of a polygon, the rings after the first are holes
    return np.array([p for r in rings for p in r], float) / 1000, [list(f) for f in tessellate_polygon([[Vector((x, d, 0)) for x, d in r] for r in rings])]


def sheet(name, y, up, mat, image=None, rings=None):
    ring, ear = ears(rings or [plan['outline']])
    vs = np.column_stack([ring[:, 0], np.full(len(ring), y), ring[:, 1]])
    fs = []
    for f in ear:
        a, b, c = (ring[i] for i in f)
        cw = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) > 0    # x right, d down
        fs.append(f if cw != up else f[::-1])
    uv = [((ring[i] + .1) / S['span']).tolist() for f in fs for i in f] if image else None
    return mesh(name, W(vs), fs, mat if not image else material('m-' + name, (.8,) * 3, image), uv)


gaps = {'floor': [v['ring'] for v in plan['voids']], 'roof': [q['hole'] for q in plan['stairs']]}
boards = material('floorboards', linear(S['mats']['floor']))
for rings in plan['floor']: sheet('slab', 0, True, boards, rings=rings)
for rings in plan['roof']: sheet('roof', H, False, mats['ceil'], rings=rings)
for r in gaps['floor']:                                               # close the stair openings, so that no daylight comes in from the next floor
    sheet('lid', -plan['slab']['drop'] / 1000 - .02, True, material('below', (.4,) * 3), rings=[r])
for q in plan['stairs']:
    r, top = np.array(q['hole'], float) / 1000, q['rise'] / 1000 + 2.3
    sheet('lid', top, False, mats['ceil'], rings=[q['hole']])
    for a, b in zip(r, np.roll(r, -1, 0)):
        mesh('shaft', W(np.array([(a[0], H, a[1]), (b[0], H, b[1]), (b[0], top, b[1]), (a[0], top, a[1])])), [[0, 1, 2, 3]], mats['wall'])
floor = measuring(sheet('floor', .002, True, None, img['floor']))
ceil = measuring(sheet('ceiling', H - .002, False, None, img['ceil']))
k, low = 60, -.05 - plan['y'] / 1000
mesh('ground', np.array([(-k, -k, low), (k, -k, low), (k, k, low), (-k, k, low)], float), [[0, 1, 2, 3]], material('ground', (.35,) * 3))

# ---------- light: warm lamps, sky, low sun from the front left
lighting = plan.get('lighting', {})
for n, l in enumerate(S['lights']):
    d = bpy.data.lights.new(f'lamp{n}', 'AREA'); d.shape = 'RECTANGLE'; d.size, d.size_y = l['w'], l['l']; d.energy = l['e'] * lighting.get('lamps', 1); d.color = l['c']
    ob = bpy.data.objects.new(d.name, d); sc.collection.objects.link(ob)
    z = -Vector(W(np.array(l['dir']))).normalized(); x = Vector(W(np.array(l['ax']))); x = (x - z * x.dot(z)).normalized(); y = z.cross(x)
    ob.matrix_world = Matrix.Translation(W(np.array(l['p']))) @ Matrix((x, y, z)).transposed().to_4x4()
    if l['g'] == 'style': style.append(ob)
d = bpy.data.lights.new('sun', 'SUN'); d.energy = 13 * lighting.get('direct', 1)
d.angle = .004 + .04 * lighting['softness'] if 'softness' in lighting else .012
warmth = lighting.get('warmth')
d.color = (1, 1 - .45 * warmth, 1 - .8 * warmth) if warmth is not None else (1, .9, .76)
ob = bpy.data.objects.new('sun', d); sc.collection.objects.link(ob)
ob.rotation_euler = Vector(W(np.array(plan['sun'], float))).to_track_quat('Z', 'Y').to_euler()
w = bpy.data.worlds.new('sky'); sc.world = w
if w.node_tree is None: w.use_nodes = True
b = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND'); b.inputs[0].default_value = (.78, .88, 1, 1); b.inputs[1].default_value = 2.2 * lighting.get('sky', 1)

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
c.samples = samples; c.use_adaptive_sampling = False; c.max_bounces = 8; c.diffuse_bounces = 8; c.sample_clamp_indirect = 6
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


rs = np.random.default_rng(1)
patches = np.zeros((size, size, 3), np.float32)
for p in P:
    x, y, w, h, _ = p['lm']; e = rs.normal(size=3); patches[max(y - 1, 0):y + h + 1, max(x - 1, 0):x + w + 1] = e / np.linalg.norm(e)


def bake(ob, name, target='IMAGE_TEXTURES'):
    bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    bk.target = target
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


bake(atlas, 'atlas'); bake(floor, 'floor'); bake(ceil, 'ceil'); bake(small, 'small', 'VERTEX_COLORS')
if style:                                                             # again without the added furniture
    for ob in style: ob.hide_render = True
    bake(atlas, 'atlas0'); bake(floor, 'floor0')
print('BAKE done', flush=True)

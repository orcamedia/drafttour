"""The modern furniture and kitchen units of the library, made from scratch. Runs inside Blender:

  blender -b --factory-startup -P drafttour/library/make.py -- out_folder [name ...]

Sizes are in metres. Every piece stands on the floor around its middle with its front towards -y, which is +z in the .glb.
A material called "palette fabric" takes its colour from fabric in the plan's palette.
"""
import math
import random
import sys
from pathlib import Path
import bmesh
import bpy
from mathutils import Matrix, Vector, noise

HERE = Path(__file__).resolve().parent / 'own'
out, *names = sys.argv[sys.argv.index('--') + 1:]
# colour, roughness, metal, pattern, size of the pattern in metres
LOOKS = {
    'palette fabric': ('#8d8880', .95, 0, 'weave', .27), 'palette linen': ('#e6dfd3', .95, 0, 'cotton', .26), 'palette white': ('#f3f1ec', .9, 0, 'cotton', .26),
    'palette leather': ('#9a6a43', .6, 0, 'weave', .27), 'palette oak': ('#c2a37d', .55, 0, 'grain', 1.2), 'palette char': ('#3b3a38', .5, 0, None, 1),
    'palette stone': ('#d3cabd', .3, 0, None, 1), 'steel': ('#b9bbbd', .32, .85, None, 1), 'black': ('#1b1b1c', .45, 0, None, 1), 'glass black': ('#0d0e10', .06, 0, None, 1),
    'bronze': ('#7c6751', .42, .3, None, 1), 'enamel': ('#eeeeec', .25, 0, None, 1), 'inside': ('#565452', .8, 0, None, 1), 'mark': ('#8f9296', .4, 0, None, 1), 'light': ('#dfe9ee', .3, 0, None, 1),
    'polished': ('#d6d8da', .14, 1, None, 1), 'water': ('#a9cde3', .1, 0, None, 1), 'cold': ('#2e6db4', .4, 0, None, 1), 'hot': ('#c23b2e', .4, 0, None, 1),
    'white': ('#f6f5f2', .22, 0, None, 1), 'clear': ('#c3d6d4', .05, 0, None, 1), 'clear base': ('#a9c2c0', .05, 0, None, 1)}
parts = []


def look(name):
    if name in bpy.data.materials: return bpy.data.materials[name]
    c, rough, metal, pattern, _ = LOOKS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True
    n, links, p = m.node_tree.nodes, m.node_tree.links, m.node_tree.nodes['Principled BSDF']
    rgb = [(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4) for v in (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))] + [1]
    p.inputs['Base Color'].default_value, p.inputs['Roughness'].default_value, p.inputs['Metallic'].default_value = rgb, rough, metal
    if pattern:
        t = n.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(str(HERE / f'{pattern}.jpg'), check_existing=True)
        x = n.new('ShaderNodeMix'); x.data_type, x.blend_type = 'RGBA', 'MULTIPLY'
        x.inputs[0].default_value = 1; x.inputs[7].default_value = rgb
        links.new(t.outputs['Color'], x.inputs[6]); links.new(x.outputs[2], p.inputs['Base Color'])
        if (HERE / f'{pattern}_bump.jpg').exists():
            b = n.new('ShaderNodeTexImage'); b.image = bpy.data.images.load(str(HERE / f'{pattern}_bump.jpg'), check_existing=True); b.image.colorspace_settings.name = 'Non-Color'
            k = n.new('ShaderNodeNormalMap'); links.new(b.outputs['Color'], k.inputs['Color']); links.new(k.outputs['Normal'], p.inputs['Normal'])
    return m


def add(mesh, mat, smooth=True, turn=None):
    """Put a mesh in the piece, with the pattern laid on at its real size."""
    if turn: mesh.transform(turn)
    ob = bpy.data.objects.new(mat, mesh); bpy.context.collection.objects.link(ob)
    mesh.materials.clear(); mesh.materials.append(look(mat))
    size, wood = LOOKS[mat][4], LOOKS[mat][3] == 'grain'
    far = [max(v.co[i] for v in mesh.vertices) - min(v.co[i] for v in mesh.vertices) for i in range(3)]
    long = far.index(max(far))                             # the grain of wood runs along a part
    uv = mesh.uv_layers.new(name='UV') if not mesh.uv_layers else mesh.uv_layers[0]
    for f in mesh.polygons:
        f.use_smooth = smooth
        a = max(range(3), key=lambda i: abs(f.normal[i]))
        for i in f.loop_indices:
            v = mesh.vertices[mesh.loops[i].vertex_index].co
            q = [1, 2] if a == 0 else [0, 2] if a == 1 else [0, 1]
            if wood and long == q[0]: q.reverse()
            uv.data[i].uv = (v[q[0]] / size, v[q[1]] / size / (2 if wood else 1))
    parts.append(ob)
    return ob


def done(bm, name='part'):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    return me


def box(mat, x0, x1, y0, y1, z0, z1, r=.002, seg=2, turn=None):
    """A box with soft edges."""
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts: v.co = Vector(((x0 + x1) / 2 + v.co.x * (x1 - x0), (y0 + y1) / 2 + v.co.y * (y1 - y0), (z0 + z1) / 2 + v.co.z * (z1 - z0)))
    r = min(r, .45 * min(x1 - x0, y1 - y0, z1 - z0))
    if r > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=r, segments=seg, profile=.5, affect='EDGES', clamp_overlap=True)
    sides = (x1 - x0, y1 - y0, z1 - z0)
    if sorted(sides)[1] > .25:                             # the light is kept at the corners, so a large panel needs some in the middle
        for a, (lo, n) in enumerate(zip((x0, y0, z0), (round(v / .2) for v in sides))):
            for i in range(1, n):
                co, no = Vector(), Vector(); co[a], no[a] = lo + sides[a] * i / n, 1
                bmesh.ops.bisect_plane(bm, geom=[*bm.verts, *bm.edges, *bm.faces], plane_co=co, plane_no=no)
    bm.normal_update()
    me = done(bm)
    ob = add(me, mat, r > 0, turn)
    if r <= 0: return ob
    m = ob.modifiers.new('n', 'WEIGHTED_NORMAL'); m.keep_sharp = True; m.weight = 100
    return ob


def rod(mat, a, b, r, seg=12, r2=None):
    a, b = Vector(a), Vector(b)
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=(b - a).length)
    bm.transform(Matrix.Translation((a + b) / 2) @ (b - a).to_track_quat('Z', 'Y').to_matrix().to_4x4())
    ob = add(done(bm), mat); sharp(ob); return ob


def sharp(ob, angle=40):
    ob.data.set_sharp_from_angle(angle=math.radians(angle))


def ring(mat, x, y, z, r, t, seg=24, sides=6):
    bm = bmesh.new(); rows = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        rows.append([bm.verts.new((x + (r + t * math.cos(b)) * math.cos(a), y + (r + t * math.cos(b)) * math.sin(a), z + t * math.sin(b))) for b in (2 * math.pi * j / sides for j in range(sides))])
    for i in range(seg):
        for j in range(sides): bm.faces.new((rows[i][j], rows[(i + 1) % seg][j], rows[(i + 1) % seg][(j + 1) % sides], rows[i][(j + 1) % sides]))
    return add(done(bm), mat)


def disc(mat, x, y, z, r, seg=24):
    bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=seg, radius=r)
    for v in bm.verts: v.co += Vector((x, y, z))
    return add(done(bm), mat, False)


def cushion(mat, x0, x1, y0, y1, z0, z1, puff=.18, q=7, n=12, seed=0, turn=None, piping=True, up=2, most=800):
    """A filled cushion: round corners, higher in the middle, small folds. up: the axis it is thin along."""
    size, mid = Vector((x1 - x0, y1 - y0, z1 - z0)) / 2, Vector(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=2)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=n, use_grid_fill=True)
    a, b = [i for i in range(3) if i != up]
    rnd = random.Random(seed); off = Vector((rnd.random() * 40, rnd.random() * 40, rnd.random() * 40))
    for v in bm.verts:
        c = Vector([math.sin(u * math.pi / 2) * .35 + u * .65 for u in v.co])       # more points near the edges
        k = sum(abs(u) ** q for u in c) ** (1 / q)
        p = c / k * max(abs(u) for u in c) if k else c
        bulge = (1 - abs(c[a]) ** 2.5) * (1 - abs(c[b]) ** 2.5)
        p[up] *= 1 - puff + puff * bulge * 1.9
        w = Vector([p[i] * size[i] for i in range(3)]) + mid
        fold = noise.noise(w * 7 + off) * .6 + noise.noise(w * 17 + off) * .25
        w[up] += fold * .012 * min(1, puff * 5) * (1 if p[up] > 0 else -1)
        v.co = w
    bm.normal_update()
    ob = add(done(bm), mat, True, turn)
    fewer(ob, most)
    if piping:
        bm = bmesh.new(); ringed, m = [], 44
        for i in range(m):
            t = 2 * math.pi * i / m; ca, sa = math.cos(t), math.sin(t)
            k = (abs(ca) ** q + abs(sa) ** q) ** (1 / q)
            ringed.append((ca / k * size[a], sa / k * size[b]))
        for h in (1,) if up == 2 else (0,):
            rows = []
            for i, (u, w) in enumerate(ringed):
                nx, ny = Vector((ringed[(i + 1) % m][1] - ringed[i - 1][1], ringed[i - 1][0] - ringed[(i + 1) % m][0])).normalized()
                row = []
                for j in range(4):
                    g = math.pi / 2 * j; p = [0, 0, 0]
                    p[a] = u * .99 + nx * math.cos(g) * .004; p[b] = w * .99 + ny * math.cos(g) * .004; p[up] = h * size[up] * (1 - puff) * .74 + math.sin(g) * .004
                    row.append(bm.verts.new(Vector(p) + mid))
                rows.append(row)
            for i in range(m):
                for j in range(4): bm.faces.new((rows[i][j], rows[(i + 1) % m][j], rows[(i + 1) % m][(j + 1) % 4], rows[i][(j + 1) % 4]))
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        add(done(bm), mat, True, turn)
    return ob


def fewer(ob, most):
    ob.data.calc_loop_triangles()
    had = len(ob.data.loop_triangles)
    if had > most:
        d = ob.modifiers.new('fewer', 'DECIMATE'); d.ratio = most / had


def duvet(mat, w, l, top, hang, start, thick=.05, most=3600):
    """A duvet that really falls over the mattress: w and l of the mattress, start: how far from the head it begins."""
    solid = []
    for q in ((-w / 2 - .045, w / 2 + .045, -l / 2 - .045, l / 2, .13, .305), (-w / 2, w / 2, -l / 2, l / 2, top - .24, top), (-w / 2 - .3, w / 2 + .3, -l / 2 - .3, l / 2 + .3, top - .46, top - .445)):
        bpy.ops.mesh.primitive_cube_add(size=1, location=[(q[i] + q[i + 1]) / 2 for i in (0, 2, 4)], scale=[q[i + 1] - q[i] for i in (0, 2, 4)])
        o = bpy.context.object; bpy.ops.object.transform_apply(scale=True, location=True)
        b = o.modifiers.new('b', 'BEVEL'); b.width, b.segments = .04 if len(solid) == 1 else .005, 3
        o.modifiers.new('c', 'COLLISION'); o.collision.thickness_outer = .012; o.collision.cloth_friction = 25; solid.append(o)
    W, L = w + 2 * hang, l - start + hang
    nx, ny = round(W / .04), round(L / .04)
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=nx, y_segments=ny, size=1)
    for v in bm.verts:
        x, y = v.co.x * W / 2, v.co.y * L / 2
        v.co = Vector((x, y - hang / 2 - start / 2, top + .05 + .012 * noise.noise(Vector((x * 3, y * 3, 4)))))
    ob = bpy.data.objects.new('duvet', done(bm)); bpy.context.collection.objects.link(ob)
    c = ob.modifiers.new('cloth', 'CLOTH'); s = c.settings
    s.quality, s.mass, s.tension_stiffness, s.compression_stiffness, s.shear_stiffness, s.bending_stiffness = 8, .5, 12, 12, 4, 1.6
    s.air_damping = 2
    c.collision_settings.use_self_collision = True; c.collision_settings.self_distance_min = .012; c.collision_settings.distance_min = .012
    c.point_cache.frame_end = 70
    for f in range(1, 71): bpy.context.scene.frame_set(f)
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    for o in [ob, *solid]: bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.scene.frame_set(1)
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    if sum(f.normal.z for f in bm.faces) < 0: bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    bm.normal_update()
    rim = {v for e in bm.edges if e.is_boundary for v in e.verts}
    for v in bm.verts:                                     # filling: soft squares between the stitching
        quilt = .012 + .016 * abs(math.sin(v.co.x * math.pi / .34) * math.sin(v.co.y * math.pi / .34)) ** .5
        v.co += v.normal * (0 if v in rim else quilt)
    edges = bmesh.ops.extrude_edge_only(bm, edges=[e for e in bm.edges if e.is_boundary])['geom']
    for v in [g for g in edges if isinstance(g, bmesh.types.BMVert)]: v.co += Vector((-v.co.x * .02, -.02 * (v.co.y > 0) + .02 * (v.co.y < 0), -.006))
    ob = add(done(bm), mat); s = ob.modifiers.new('s', 'SMOOTH'); s.iterations, s.factor = 2, .4
    fewer(ob, most)
    return ob


def pillow(mat, x, y, z, w, l, h, tilt=0, seed=0, yaw=0):
    """A pillow with pinched corners."""
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=2); bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=9, use_grid_fill=True)
    rnd = random.Random(seed); off = Vector((rnd.random() * 40,) * 3)
    for v in bm.verts:
        a, b, c = v.co
        e = (1 - a ** 2 * .995) * (1 - b ** 2 * .995)
        pull = 1 - .07 * (1 - abs(a * b)) * max(a * a, b * b)
        p = Vector((a * w / 2 * pull, b * l / 2 * pull, math.copysign(1, c) * abs(c) * h / 2 * max(e, 0) ** .42))
        p.z += .009 * noise.noise(p * 9 + off) * (c > 0) * min(1, e * 4)
        v.co = p
    m = Matrix.Translation((x, y, z)) @ Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Rotation(tilt, 4, 'X')
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=.0005)
    ob = add(done(bm), mat, True, m)
    fewer(ob, 600)
    return ob


# ---------- beds, seats, storage
def bed(w, pillows):
    l, W = 2.0, w + .08
    box('palette oak', -W / 2, W / 2, -1.04, 1.0, .14, .3, .006)
    box('palette fabric', -W / 2 - .02, W / 2 + .02, 1.0, 1.06, .1, 1.05, .02, 3)
    n = max(2, round(w / .4))                              # upholstered panels on the headboard
    for i in range(n): cushion('palette fabric', -W / 2 + W * i / n, -W / 2 + W * (i + 1) / n, .955, 1.02, .42, 1.04, .25, 9, 5, i, None, False, 1)
    for x in (-1, 1):
        for y in (-.9, .85): rod('black', (x * (W / 2 - .12), y, 0), (x * (W / 2 - .12), y, .15), .022)
    box('palette white', -w / 2, w / 2, -l / 2, .955, .28, .53, .05, 4)
    duvet('palette linen', w, l, .53, .3, .62)
    pw = min(.7, (w - .1) / pillows)
    for i in range(pillows):
        x = (i - (pillows - 1) / 2) * (pw + .03)
        pillow('palette white', x, .75, .67, pw, .46, .17, math.radians(28), i + 1, (.03, -.04)[i % 2])
    if pillows > 1:
        for s in (-1, 1): pillow('palette leather', s * .22, .53, .69, .46, .42, .15, math.radians(52), 7 + s, s * .08)


def sofa(w, seats, chaise=False):
    d, arm = .95, .17
    y0, y1 = -d / 2, d / 2
    if chaise: y0, y1 = -.8, .8
    front = y1 - d
    box('palette fabric', -w / 2 + .01, w / 2 - .01, front + .03, y1 - .02, .13, .3, .02, 3)
    box('palette fabric', -w / 2, w / 2, y1 - .2, y1, .13, .72, .045, 4)
    box('palette fabric', -w / 2 - .002, -w / 2 + arm, front, y1 - .004, .127, .6, .045, 4)
    step = (w - 2 * arm) / seats
    if chaise:
        box('palette fabric', w / 2 - arm - step + .01, w / 2 - .01, y0 + .02, front + .06, .13, .3, .02, 3)
        step = (w - arm) / seats
    else: box('palette fabric', w / 2 - arm, w / 2 + .002, front, y1 - .004, .127, .6, .045, 4)
    for i in range(seats):
        x = -w / 2 + arm + step * i
        long = chaise and i == seats - 1
        cushion('palette fabric', x + .003, x + step - .003, y0 + .01 if long else front + .01, y1 - .2, .29, .46, .16, 9, 13, 10 + i)
        cushion('palette fabric', x + .008, x + step - .008, -.1, .1, -.22, .22, .3, 6, 11, 20 + i, Matrix.Translation((0, y1 - .27, .66)) @ Matrix.Rotation(math.radians(-13), 4, 'X'), False, 1)
    for s in (-1, 1): pillow('palette leather', s * (w / 2 - arm - .24 if not (chaise and s > 0) else w / 2 - .3), y1 - .42, .66, .45, .45, .16, math.radians(66), 30 + s, s * -.25)
    for x in (-w / 2 + .1, w / 2 - .1):
        for y in (front + .1, y1 - .1) + ((y0 + .1,) if chaise and x > 0 else ()): rod('black', (x, y, 0), (x, y, .14), .014, 10, .02)


def nightstand():
    w, d, h = .5, .4, .5
    box('palette oak', -w / 2, w / 2, -d / 2, d / 2, h - .025, h, .004); box('palette oak', -w / 2, w / 2, -d / 2, d / 2, .14, .165, .004)
    for s in (-1, 1): box('palette oak', s * (w / 2 - .0125) - .0125, s * (w / 2 - .0125) + .0125, -d / 2, d / 2, .16, h - .02, .003)
    box('inside', -w / 2 + .02, w / 2 - .02, -d / 2 + .03, d / 2 - .002, .16, h - .02, 0)
    for z in (.17, .325): box('palette oak', -w / 2 + .028, w / 2 - .028, -d / 2 + .004, -d / 2 + .024, z, z + .148, .003)
    for z in (.306, .461): box('black', -.07, .07, -d / 2 - .001, -d / 2 + .02, z, z + .008, .002)
    for x in (-1, 1):
        for y in (-1, 1): rod('black', (x * .21, y * .16, 0), (x * .2, y * .15, .145), .009, 10, .013)


def wardrobe():
    w, d, h, n = .9, .6, 2.2, 2
    box('palette oak', -w / 2, w / 2, -d / 2 + .022, d / 2, .06, h, .003); box('black', -w / 2 + .03, w / 2 - .03, -d / 2 + .06, d / 2 - .02, 0, .07, 0)
    for i in range(n):
        x0 = -w / 2 + w * i / n
        box('palette oak', x0 + .0015, x0 + w / n - .0015, -d / 2 + .003, -d / 2 + .022, .065, h - .003, .002)
        x = x0 + (w / n - .035 if i % 2 == 0 else .035)
        box('black', x - .006, x + .006, -d / 2 - .02, -d / 2 - .008, .95, 1.35, .004)
        for z in (.98, 1.32): rod('black', (x, -d / 2 - .012, z), (x, -d / 2 + .01, z), .004, 8)


def bar_stool():
    cushion('palette leather', -.2, .2, -.19, .19, .64, .71, .2, 5, 9, 1)
    cushion('palette leather', -.2, .2, -.022, .022, -.1, .1, .25, 5, 8, 2, Matrix.Translation((0, .2, .88)) @ Matrix.Rotation(math.radians(-10), 4, 'X'), False, 1)
    box('black', -.17, .17, -.16, .16, .628, .645, .004)
    f = [(sx * .165, sy * .155) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]; g = [(sx * .205, sy * .2) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for a, b in zip(f, g): rod('black', (*a, .635), (*b, 0), .011, 10)
    k = .6; mid = [(a[0] * (1 - k) + b[0] * k, a[1] * (1 - k) + b[1] * k) for a, b in zip(f, g)]
    for i in range(4): rod('black', (*mid[i], .254), (*mid[(i + 1) % 4], .254), .008, 8)
    for s in (-1, 1): rod('black', (s * .13, .15, .64), (s * .13, .212, .9), .009, 8)


def round_stool():
    """A plain stool without a back, at bar height: a round seat on four splayed legs, held by a ring for the feet."""
    top, thick, r = .75, .036, .18
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=40, radius1=r, radius2=r, depth=thick)
    bmesh.ops.bevel(bm, geom=[e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-6], offset=.009, segments=3, profile=.5, affect='EDGES')
    sharp(add(done(bm), 'palette oak', turn=Matrix.Translation((0, 0, top - thick / 2))))
    add(disk(.13, .012, 24), 'black', turn=Matrix.Translation((0, 0, top - thick - .006)))
    under, a, b = top - thick - .01, .105, .165            # the legs start under the seat and reach the floor further out
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)): rod('black', (sx * a, sy * a, under), (sx * b, sy * b, 0), .014, 10, .011)
    z = .24; ring('black', 0, 0, z, (b - (b - a) * z / under) * math.sqrt(2), .008, 32)


def pedestal_stool():
    """A stool at bar height on one column: a round padded seat, a ring for the feet and a round plate on the floor."""
    top, thick, r, plate = .75, .058, .19, .016
    def puck(mat, radius, depth, z, round_off, both=True):     # a disc with its edges rounded off, its middle at z
        bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=40, radius1=radius, radius2=radius, depth=depth)
        rim = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-6 and (both or e.verts[0].co.z > 0)]
        bmesh.ops.bevel(bm, geom=rim, offset=round_off, segments=4, profile=.5, affect='EDGES')
        sharp(add(done(bm), mat, turn=Matrix.Translation((0, 0, z))))
    puck('palette leather', r, thick, top - thick / 2, .02)
    add(disk(.11, .012, 32), 'bronze', turn=Matrix.Translation((0, 0, top - thick - .006)))
    rod('bronze', (0, 0, plate - .002), (0, 0, top - thick - .01), .026, 20)
    puck('bronze', .21, plate, plate / 2, .008, False)
    z, out = .29, .152                                     # the ring, held by four spokes
    ring('bronze', 0, 0, z, out, .01, 36, 8)
    for i in range(4): rod('bronze', (0, 0, z), (out * math.cos(math.pi * (i / 2 + .25)), out * math.sin(math.pi * (i / 2 + .25)), z), .007, 8)


def wall_aircon():
    """The indoor unit of a split air conditioner, for high on a wall. Air leaves through the slot along the bottom of its front."""
    w, d, h = .8, .21, .3
    box('enamel', -w / 2, w / 2, -d / 2, d / 2, 0, h, .03, 4)
    box('glass black', -w / 2 + .04, w / 2 - .04, -d / 2 - .003, -d / 2 + .02, .012, .042, .002)       # the outlet
    box('mark', -w / 2 + .012, w / 2 - .012, -d / 2 - .001, -d / 2 + .01, .098, .101, 0)                # where the front panel opens
    box('light', w / 2 - .09, w / 2 - .06, -d / 2 - .001, -d / 2 + .01, .068, .074, 0)                  # its small display


# ---------- kitchen: units of 600 x 600 that stand in a row. Worktop at 900. Wall units hang at 1500 and end with the tall units
D, TOP, HIGH = .6, .9, 2.22


def carcass(w, z0=.1, z1=TOP - .03, back=.3, front=-.278):
    box('palette char', -w / 2, w / 2, front, back, z0, z1, .001, 1)


def plinth(w): box('black', -w / 2, w / 2, -.23, .28, 0, .1, 0)


def worktop(w, hole=None):
    if not hole: return box('palette stone', -w / 2, w / 2, -D / 2, D / 2, TOP - .03, TOP, 0)
    x0, x1, y0, y1 = hole
    for q in ((-w / 2, x0, -.3, .3), (x1, w / 2, -.3, .3), (x0, x1, -.3, y0), (x0, x1, y1, .3)): box('palette stone', *q, TOP - .03, TOP, 0)


def front(x0, x1, z0, z1, pull='top', mat='palette char'):
    """A door or drawer with a slim bar to pull it."""
    g = .0015
    box(mat, x0 + g, x1 - g, -.298, -.279, z0 + g, z1 - g, .002)
    if pull == 'top': box('black', x0 + .02, x1 - .02, -.3, -.28, z1 - .012, z1 - .0005, .002)
    if pull == 'bottom': box('black', x0 + .02, x1 - .02, -.3, -.28, z0 + .0005, z0 + .012, .002)
    if pull in ('left', 'right'):
        x = x0 + .012 if pull == 'left' else x1 - .012
        box('black', x - .006, x + .006, -.3, -.28, z0 + .02, z1 - .02, .002)


def base_unit():
    plinth(.6); carcass(.6); worktop(.6); front(-.3, 0, .105, .865, 'top'); front(0, .3, .105, .865, 'top')


def drawer_unit():
    plinth(.6); carcass(.6); worktop(.6)
    for a, b in ((.105, .4), (.4, .695), (.695, .865)): front(-.3, .3, a, b)


def sink_unit():
    plinth(.6); carcass(.6, .1, .66); worktop(.6, (-.24, .24, -.2, .17))
    for s in (-1, 1): box('palette char', s * .3 - (.018 if s > 0 else 0), s * .3 + (.018 if s < 0 else 0), -.278, .3, .66, .87, 0)
    box('palette char', -.282, .282, -.278, -.26, .66, .87, 0)
    front(-.3, 0, .105, .865, 'top'); front(0, .3, .105, .865, 'top')
    t, z, x0, x1, y0, y1 = .006, .7, -.25, .25, -.21, .18                  # the steel bowl
    box('steel', x0, x1, y0, y1, z, z + t, .002, 1)
    for q in ((x0, x0 + t, y0, y1), (x1 - t, x1, y0, y1), (x0, x1, y0, y0 + t), (x0, x1, y1 - t, y1)): box('steel', *q, z, TOP - .031, .001, 1)
    disc('black', 0, 0, z + t + .001, .04); ring('steel', 0, 0, z + t + .001, .04, .004)
    box('steel', -.025, .025, .205, .255, TOP, TOP + .006, .002)                # mixer tap
    rod('steel', (0, .23, TOP), (0, .23, TOP + .27), .013, 14)
    pts = [(0, .23 - .085 + .085 * math.cos(a), TOP + .27 + .085 * math.sin(a)) for a in (math.pi * i / 10 for i in range(11))]
    for a, b in zip(pts, pts[1:]): rod('steel', a, b, .011, 10)
    rod('steel', pts[-1], (0, .06, TOP + .2), .011, 12); rod('black', (0, .06, TOP + .2), (0, .06, TOP + .185), .012, 12)
    rod('steel', (.012, .23, TOP + .06), (.075, .23, TOP + .085), .006, 8)


def oven(z0, h, name='oven'):
    """A built-in oven front, 600 wide."""
    box('glass black', -.297, .297, -.298, -.279, z0 + .002, z0 + h - .002, .003)
    box('steel', -.297, .297, -.2992, -.28, z0 + h - .1, z0 + h - .003, .002)
    box('glass black', -.07, .07, -.2998, -.29, z0 + h - .075, z0 + h - .03, .001, 1)
    for s in (-1, 1):
        for x in (.14, .21): rod('black', (s * x, -.29, z0 + h - .052), (s * x, -.2999, z0 + h - .052), .019, 18)
    box('inside', -.22, .22, -.2986, -.29, z0 + .07, z0 + h - .18, .012, 3)      # the window
    for z in (.13, .2, .27):
        if z < h - .22: box('mark', -.2, .2, -.2989, -.295, z0 + z, z0 + z + .003, 0)
    box('steel', -.25, .25, -.2999, -.288, z0 + h - .145, z0 + h - .13, .004)


def oven_unit():
    plinth(.6); carcass(.6); worktop(.6); oven(.27, .595); front(-.3, .3, .105, .27)
    box('glass black', -.28, .28, -.25, .25, TOP, TOP + .006, .002)              # induction hob
    for x, y, r in ((-.14, -.11, .09), (.14, -.11, .075), (-.14, .12, .075), (.14, .12, .105)): ring('mark', x, y, TOP + .0056, r, .0012, 28, 4)
    for i in range(5): ring('mark', -.08 + .04 * i, -.225, TOP + .0056, .006, .0008, 10, 4)


def dishwasher():
    plinth(.6); carcass(.6); worktop(.6)
    box('steel', -.2985, .2985, -.298, -.279, .107, .863, .003)
    box('glass black', -.2985, .2985, -.2988, -.28, .8, .863, .002); box('mark', .17, .22, -.2992, -.29, .825, .838, 0)
    box('steel', -.24, .24, -.2999, -.288, .745, .762, .005, 3)


def washing_machine():
    box('enamel', -.298, .298, -.27, .3, .01, .85, .008); worktop(.6); box('black', -.28, .28, -.22, .28, 0, .02, 0)
    box('enamel', -.298, .298, -.282, -.26, .02, .72, .006); box('enamel', -.298, .298, -.284, -.26, .725, .85, .006)
    turn = lambda r, t, mat, y, seg=32: add(disk(r, t, seg), mat, True, Matrix.Translation((0, y, .39)) @ Matrix.Rotation(math.pi / 2, 4, 'X'))
    turn(.2, .022, 'steel', -.283); turn(.165, .028, 'glass black', -.285)
    box('glass black', .02, .2, -.2862, -.28, .76, .815, .002); rod('steel', (-.06, -.28, .787), (-.06, -.3, .787), .028, 24)
    box('mark', -.27, -.12, -.2852, -.28, .765, .81, .002); box('black', .16, .19, -.3, -.285, .33, .45, .005)


def disk(r, t, seg):
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r * .97, depth=t)
    me = done(bm); me.set_sharp_from_angle(angle=.6); return me


def tall_unit():
    """A larder, or a fridge behind kitchen doors."""
    plinth(.6); carcass(.6, .1, HIGH); front(-.3, .3, .105, 1.235, 'right'); front(-.3, .3, 1.235, HIGH - .003, 'right')


def tall_oven():
    plinth(.6); carcass(.6, .1, HIGH); front(-.3, .3, .105, .4); front(-.3, .3, .4, .695); oven(.7, .595)
    z = 1.3; box('glass black', -.297, .297, -.298, -.279, z, z + .38, .003)     # microwave
    box('inside', -.24, .12, -.2988, -.29, z + .06, z + .32, .01, 3); box('steel', -.297, .297, -.2992, -.28, z, z + .02, .002)
    box('mark', .19, .26, -.2992, -.29, z + .27, z + .3, 0); rod('steel', (.225, -.29, z + .16), (.225, -.2999, z + .16), .022, 20)
    front(-.3, .3, 1.685, HIGH - .003, 'bottom')


def fridge():
    """A free-standing steel fridge with two doors and a drawer below."""
    w, d, h = .9, .7, 1.8
    y = -d / 2
    box('black', -w / 2 + .01, w / 2 - .01, y + .07, d / 2, .02, h - .01, .004)
    for x in (-.4, .4):
        for v in (-.2, .28): rod('black', (x, v, 0), (x, v, .03), .02, 10)
    for s in (-1, 1): box('steel', min(s * .003, s * w / 2), max(s * .003, s * w / 2), y + .03, y + .085, .7, h, .012, 4)
    box('steel', -w / 2, w / 2, y + .03, y + .085, .05, .692, .012, 4)
    for s in (-1, 1):
        rod('steel', (s * .045, y + .01, .9), (s * .045, y + .01, 1.55), .009, 12)
        for z in (.93, 1.52): rod('steel', (s * .045, y + .01, z), (s * .045, y + .035, z), .006, 8)
    rod('steel', (-.34, y + .01, .62), (.34, y + .01, .62), .009, 12)
    for x in (-.3, .3): rod('steel', (x, y + .01, .62), (x, y + .035, .62), .006, 8)
    box('glass black', -.3, -.15, y + .027, y + .04, 1.12, 1.4, .004); box('inside', -.285, -.165, y + .0262, y + .035, 1.13, 1.28, .004); box('light', -.27, -.18, y + .0264, y + .03, 1.335, 1.365, 0)


def wall_unit():
    box('palette char', -.3, .3, -.153, .175, 0, .72, .001, 1)
    for a, b in ((-.3, 0), (0, .3)): box('palette char', a + .0015, b - .0015, -.174, -.155, .0015, .7185, .002); box('black', a + .02, b - .02, -.175, -.156, .001, .012, .002)
    box('light', -.27, .27, -.1, -.085, -.004, .002, 0)


def cooker_hood():
    box('steel', -.3, .3, -.25, .25, 0, .045, .003); box('steel', -.13, .13, -.02, .25, .04, .72, .003)
    box('black', -.27, .27, -.2, .2, -.003, .004, 0); box('glass black', -.06, .06, -.2512, -.24, .012, .034, .001, 1)
    for x in (-.2, .2): disc('light', x, -.215, -.0035, .022, 16)


# ---------- pantry: what stands on a worktop, and the water beside it
def turned(mat, profile, seg=32, at=(0, 0, 0), crease=35, turn=None):
    """A shape turned on a lathe around the upright axis. profile: (radius, height) from the bottom up, and back down inside for a hollow one. A radius of 0 closes it."""
    bm = bmesh.new(); rows = []
    for r, z in profile:
        around = [2 * math.pi * i / seg for i in range(seg)] if r > 0 else [0]
        rows.append([bm.verts.new((at[0] + r * math.cos(a), at[1] + r * math.sin(a), at[2] + z)) for a in around])
    for a, b in zip(rows, rows[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            if len(a) > 1 and len(b) > 1: bm.faces.new((a[i], a[j], b[j], b[i]))
            elif len(b) > 1: bm.faces.new((a[0], b[j], b[i]))
            elif len(a) > 1: bm.faces.new((a[i], a[j], b[0]))
    ob = add(done(bm), mat, True, turn); sharp(ob, crease); return ob


def tube(mat, points, r, seg=8, loop=False, turn=None):
    """A round bar that follows the points, such as a handle, a spout or a wire. r: its radius, or the radius at its start and at its end."""
    points = [Vector(p) for p in points]; n = len(points)
    first, last = r if isinstance(r, tuple) else (r, r)
    radii = [first + (last - first) * k / (n - 1) for k in range(n)]
    bm = bmesh.new(); rows = []; side = None
    for k, p in enumerate(points):
        before = points[k - 1] if k or loop else p
        after = points[(k + 1) % n] if k < n - 1 or loop else p
        along = (after - before).normalized()
        side = (along.orthogonal() if side is None else side - along * side.dot(along)).normalized()      # carried along, so the bar does not twist
        up = along.cross(side)
        rows.append([bm.verts.new(p + radii[k] * (math.cos(a) * side + math.sin(a) * up)) for a in (2 * math.pi * i / seg for i in range(seg))])
    for k in range(n if loop else n - 1):
        a, b = rows[k], rows[(k + 1) % n]
        for i in range(seg): bm.faces.new((a[i], a[(i + 1) % seg], b[(i + 1) % seg], b[i]))
    if not loop: bm.faces.new(rows[0][::-1]); bm.faces.new(rows[-1])
    ob = add(done(bm), mat, True, turn); sharp(ob, 50); return ob


def soft(points, times=2, loop=False):
    """The same path with its corners cut, each time closer to a curve. An open path keeps its two ends."""
    points = [Vector(p) for p in points]
    for _ in range(times):
        cut = []
        for a, b in zip(points, points[1:] + points[:1] if loop else points[1:]): cut += [a.lerp(b, .25), a.lerp(b, .75)]
        points = cut if loop else [points[0], *cut, points[-1]]
    return points


def bow(x, z, rx, rz, a0, a1, n=11, y=0):
    """Points on part of an oval that stands upright and faces the front, from one angle to the other in degrees."""
    return [(x + rx * math.cos(a), y, z + rz * math.sin(a)) for a in (math.radians(a0 + (a1 - a0) * i / (n - 1)) for i in range(n))]


def cup(mat, x, y, z, r, h, toward=0, upside=False):
    """A cup or a mug that stands at z, or lies upside down there to dry. toward: where its handle points, in degrees from the right."""
    place = Matrix.Translation((x, y, z + (h if upside else 0))) @ Matrix.Rotation(math.radians(toward), 4, 'Z') @ Matrix.Rotation(math.pi if upside else 0, 4, 'X')
    turned(mat, [(0, 0), (r * .86, 0), (r, r * .16), (r, h), (r - .003, h), (r - .003, r * .2), (0, r * .2)], 20, turn=place)
    tube(mat, bow(r - .002, h * .52, r * .62, h * .3, 90, -90, 9), r * .12, 6, turn=place)


def coffee_machine():
    """An espresso machine: the handle with the coffee under its head, the wand for steam on the right, a tray below, and cups kept warm on top."""
    w, d, h = .28, .36, .35
    f, b = -d / 2, d / 2
    box('black', -w / 2 + .004, w / 2 - .004, f, b - .1, 0, .05, .006)
    box('steel', -w / 2 + .014, w / 2 - .014, f + .012, b - .175, .048, .0535, .001, 1)                # the grate over the tray
    for i in range(8): box('inside', -w / 2 + .03, w / 2 - .03, f + .024 + i * .018, f + .03 + i * .018, .0535, .054, 0)
    box('steel', -w / 2, w / 2, b - .17, b, 0, h - .108, .01, 3)
    box('steel', -w / 2, w / 2, f + .03, b, h - .11, h, .01, 3)                                        # the head, over the cup
    box('glass black', -w / 2 + .018, w / 2 - .018, f + .0294, f + .04, h - .094, h - .018, .003)
    rod('steel', (-.075, f + .032, h - .056), (-.075, f + .02, h - .056), .027, 28)                    # how hard it presses
    rod('enamel', (-.075, f + .0196, h - .056), (-.075, f + .0206, h - .056), .0225, 28)
    box('black', -.0762, -.0738, f + .019, f + .0197, h - .056, h - .04, 0)
    for x in (.005, .045, .085): rod('steel', (x, f + .032, h - .056), (x, f + .0215, h - .056), .0115, 16)
    y = f + .105
    rod('steel', (0, y, h - .105), (0, y, h - .148), .034, 28)
    rod('black', (0, y, h - .147), (0, y, h - .172), .0375, 28)                                        # the coffee is in here
    rod('black', (0, y - .03, h - .16), (0, f - .055, h - .182), .0105, 12, .0135)
    for s in (-1, 1): rod('steel', (s * .011, y, h - .17), (s * .011, y, h - .188), .0045, 8)
    tube('steel', soft([(.105, y - .01, h - .105), (.105, y - .01, h - .15), (.112, y - .04, h - .2), (.116, y - .05, .115)]), .0042, 8)
    rod('black', (.116, y - .05, .118), (.1165, y - .0515, .098), .0058, 8)
    rod('black', (w / 2 - .002, y, h - .055), (w / 2 + .02, y, h - .055), .017, 18)                    # the tap for the steam
    x, y0, y1, z = w / 2 - .016, f + .05, b - .016, h + .02                                               # a low rail keeps the cups on top
    tube('steel', [(-x, y0, h - .002), (-x, y0, z), (-x, y1, z), (x, y1, z), (x, y0, z), (x, y0, h - .002)], .003, 6)
    for sx in (-1, 1): rod('steel', (sx * x, y1, h - .002), (sx * x, y1, z), .003, 6)
    cup('enamel', -.06, .05, h, .033, .055, 200); cup('enamel', .055, .085, h, .033, .055, -30)
    cup('enamel', 0, y, .054, .03, .05, 35)


def teapot():
    """A round teapot of white china: the spout on the left, the handle on the right."""
    turned('enamel', [(0, 0), (.044, 0), (.05, .004), (.068, .022), (.08, .048), (.08, .066), (.07, .09), (.052, .106), (.04, .11), (0, .11)], 36)
    turned('enamel', [(.041, .108), (.042, .113), (.036, .121), (.016, .128), (.008, .131), (.007, .137), (.013, .143), (.013, .149), (.007, .154), (0, .155)], 28)
    tube('enamel', soft([(-.06, 0, .04), (-.1, 0, .052), (-.118, 0, .088), (-.142, 0, .116)]), (.021, .008), 12)
    tube('enamel', bow(.07, .064, .052, .034, 100, -100, 13), .0065, 8)


def electric_kettle():
    """A steel kettle on its round base, which plugs in. The lip is on the left and the handle on the right."""
    turned('black', [(0, 0), (.082, 0), (.086, .005), (.086, .015), (.08, .02), (0, .02)], 36)
    turned('steel', [(0, .02), (.078, .02), (.081, .026), (.081, .034), (.07, .2), (.067, .214), (0, .214)], 36)
    turned('black', [(.068, .21), (.069, .217), (.06, .227), (.03, .234), (0, .235)], 36)
    turned('black', [(0, .233), (.011, .233), (.011, .24), (.015, .246), (.012, .252), (0, .253)], 16)
    tube('steel', [(-.05, 0, .19), (-.072, 0, .204), (-.088, 0, .217)], (.03, .017), 12)          # the lip it pours from
    tube('black', soft([(.062, 0, .21), (.105, 0, .222), (.132, 0, .2), (.132, 0, .1), (.118, 0, .045), (.078, 0, .04)], 3), .0105, 10)
    rod('light', (.128, -.0108, .075), (.128, -.0112, .1), .0035, 8)                                    # lit when it is on


def white_kettle():
    """An electric kettle in white, with a thin line of steel above its base. The lip is on the left and the handle on the right."""
    turned('white', [(0, 0), (.082, 0), (.086, .005), (.086, .015), (.08, .02), (0, .02)], 36)
    turned('steel', [(0, .02), (.0775, .02), (.0775, .027), (0, .027)], 36)
    turned('white', [(0, .026), (.079, .026), (.082, .032), (.081, .042), (.07, .2), (.067, .214), (0, .214)], 40)
    turned('white', [(.067, .213), (.066, .219), (.058, .228), (.03, .235), (0, .236)], 36)
    turned('black', [(0, .234), (.011, .234), (.011, .241), (.015, .247), (.012, .253), (0, .254)], 16)
    tube('white', [(-.05, 0, .19), (-.072, 0, .204), (-.088, 0, .217)], (.03, .017), 14)
    tube('white', soft([(.062, 0, .21), (.105, 0, .222), (.132, 0, .2), (.132, 0, .1), (.118, 0, .045), (.078, 0, .04)], 3), .011, 12)


def kettle():
    """A kettle for the hob, of polished steel: a wide body, a short spout that whistles and a handle over the lid."""
    turned('polished', [(0, 0), (.084, 0), (.1, .012), (.108, .045), (.1, .085), (.076, .114), (.05, .127), (0, .127)], 40)
    turned('polished', [(.046, .125), (.047, .131), (.036, .14), (0, .143)], 32)
    turned('black', [(0, .141), (.008, .141), (.008, .149), (.017, .155), (.017, .163), (.008, .169), (0, .169)], 20)
    tube('polished', soft([(-.082, 0, .082), (-.118, 0, .098), (-.142, 0, .128)]), (.023, .013), 12)
    rod('black', (-.139, 0, .124), (-.153, 0, .141), .0155, 14, .011)
    tube('black', bow(0, .118, .078, .108, 168, 12, 17), .009, 10)
    for s in (-1, 1): rod('polished', (s * .0765, 0, .112), (s * .0765, 0, .15), .0055, 10)             # what holds the handle


def dish_rack():
    """A rack of steel wire over a tray, with plates, two mugs and the cutlery left to dry."""
    w, d, low, high = .44, .3, .03, .105
    box('black', -w / 2, w / 2, -d / 2, d / 2, 0, .01, .004)
    for sy in (-1, 1): box('black', -w / 2, w / 2, sy * d / 2 - .004, sy * d / 2 + .004, .004, .018, .003)
    for sx in (-1, 1): box('black', sx * w / 2 - .004, sx * w / 2 + .004, -d / 2, d / 2, .004, .018, .003)
    corners = [(sx * (w / 2 - .018), sy * (d / 2 - .018)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for z in (low, high): tube('steel', soft([(x, y, z) for x, y in corners], 2, True), .003, 6, True)
    for x, y in corners:
        rod('steel', (x * .97, y * .97, .008), (x * .97, y * .97, high), .003, 6)
    slots = [-.19 + .03 * i for i in range(9)]
    for x in slots:
        rod('steel', (x, -d / 2 + .02, low), (x, d / 2 - .02, low), .0022, 6)
        for y in (-.07, .07): rod('steel', (x, y, low), (x, y, high - .012), .0022, 6)
    for y in (-.07, .07): rod('steel', (slots[0], y, high - .012), (slots[-1], y, high - .012), .0022, 6)
    for x in (.09, .15, .2): rod('steel', (x, -d / 2 + .02, low), (x, d / 2 - .02, low), .0022, 6)
    plate = [(0, 0), (.055, 0), (.105, .013), (.105, .016), (.055, .004), (0, .004)]
    for i in (1, 2, 3, 5, 6):                                                                           # a plate stands between two wires and leans on one
        lean = Matrix.Translation((slots[i] + .008, 0, low + .104)) @ Matrix.Rotation(math.radians(83), 4, 'Y')
        turned('enamel', plate, 28, turn=lean)
    turned('steel', [(0, 0), (.034, 0), (.036, .004), (.036, .1), (.034, .1), (.034, .006), (0, .006)], 20, (.15, -.075, low + .002))
    for i, (lean, turn) in enumerate(((10, 20), (-8, 130), (12, 250), (6, 320))):                       # knives, forks and spoons
        tip = Matrix.Rotation(math.radians(turn), 4, 'Z') @ Matrix.Rotation(math.radians(lean), 4, 'X') @ Vector((0, 0, .15 + .01 * i))
        rod('polished', (.15, -.075, low + .01), (.15 + tip.x, -.075 + tip.y, low + .01 + tip.z), .0035, 6, .006)
    cup('enamel', .12, .06, low + .003, .038, .085, 140, True); cup('palette stone', .185, .02, low + .003, .038, .085, 20, True)


def glass_holder():
    """Eight glasses upside down to dry, in a rack of steel wire over a tray. The tour has no see-through models, so they are pale and shiny."""
    w, d, z = .165, .31, .03
    box('black', -w / 2, w / 2, -d / 2, d / 2, 0, .01, .004)
    k = [(sx * (w / 2 - .006), sy * (d / 2 - .006)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for h in (z, .07): tube('steel', soft([(x, y, h) for x, y in k], 2, True), .003, 6, True)
    for x, y in k: rod('steel', (x * .97, y * .985, .008), (x * .97, y * .985, .07), .003, 6)
    for x in (-.055, -.022, .022, .055): rod('steel', (x, -d / 2 + .008, z), (x, d / 2 - .008, z), .0022, 6)
    for i in range(2):
        for j in range(4):                                 # tumblers upside down, to drip dry
            x, y, r, h = -.038 + i * .076, -.111 + j * .074, .0335, .115
            turned('clear', [(r - .003, 0), (r, 0), (r * .86, h - .004), (r * .82, h), (0, h)], 24, (x, y, z + .003))
            turned('clear base', [(0, h - .0005), (r * .62, h - .0005), (r * .62, h + .001), (0, h + .001)], 24, (x, y, z + .003))


def microwave():
    """A microwave oven for the worktop: the door with its window on the left, and the clock, the dial and the buttons on the right."""
    w, d, h = .48, .36, .28
    f = -d / 2
    for x in (-.2, .2):
        for y in (-.13, .14): rod('black', (x, y, 0), (x, y, .014), .014, 10)
    box('steel', -w / 2, w / 2, f + .012, d / 2, .01, h, .008, 3)
    door = w / 2 - .125                                                                                 # where the door ends
    box('glass black', -w / 2 + .003, door, f, f + .014, .013, h - .003, .004)
    box('inside', -w / 2 + .04, door - .05, f - .0006, f + .005, .055, h - .045, .01, 3)                # the window
    rod('steel', (door - .022, f - .017, .045), (door - .022, f - .017, h - .035), .007, 12)
    for z in (.06, h - .05): rod('steel', (door - .022, f - .017, z), (door - .022, f + .002, z), .005, 8)
    box('glass black', door + .004, w / 2 - .003, f, f + .014, .013, h - .003, .004)
    mid = (door + .004 + w / 2 - .003) / 2
    box('light', mid - .04, mid + .04, f - .0006, f + .005, h - .064, h - .032, 0)                      # the clock
    for i in range(6): box('mark', mid - .038 + (i % 2) * .042, mid - .004 + (i % 2) * .042, f - .0006, f + .005, h - .095 - (i // 2) * .024, h - .081 - (i // 2) * .024, 0)
    rod('steel', (mid, f + .002, .062), (mid, f - .014, .062), .026, 28)
    box('black', mid - .0015, mid + .0015, f - .0146, f - .013, .062, .084, 0)


def air_fryer():
    """An air fryer: a rounded black body, the basket that pulls out by its handle, and the buttons above it."""
    w, d, h = .27, .33, .32
    f = -d / 2 + .02
    for x in (-.09, .09):
        for y in (-.1, .12): rod('black', (x, y, 0), (x, y, .016), .016, 10)
    box('black', -w / 2, w / 2, f, d / 2, .012, h, .04, 5)
    box('black', -.1, .1, f - .02, f + .03, .036, .186, .025, 4)                                        # the front of the basket
    box('black', -.022, .022, f - .09, f - .01, .1, .134, .012, 3)
    box('steel', -.013, .013, f - .078, f - .026, .1336, .1352, .001, 1)
    box('glass black', -.085, .085, f - .0012, f + .01, .212, .27, .008, 3)
    box('light', -.03, .03, f - .0018, f + .005, .232, .252, 0)                                         # how hot and how long
    for s in (-1, 1): rod('mark', (s * .058, f - .0016, .242), (s * .058, f + .004, .242), .009, 16)
    for i in range(7): box('inside', -.06 + i * .02, -.052 + i * .02, d / 2 - .004, d / 2 + .0006, .2, .26, 0)     # where the hot air leaves, at the back


def toaster():
    """A toaster for two slices, of steel: the lever on its right end, the dial on its front."""
    w, d, h = .28, .17, .185
    box('black', -w / 2 + .008, w / 2 - .008, -d / 2 + .008, d / 2 - .008, 0, .016, .003)
    box('steel', -w / 2, w / 2, -d / 2, d / 2, .012, h, .03, 5)
    for y in (-.032, .032): box('inside', -.105, .105, y - .014, y + .014, h - .006, h + .0006, .002, 1)
    box('inside', w / 2 - .004, w / 2 + .0006, -.007, .007, .05, .14, 0)                                # the slot the lever runs in
    box('black', w / 2 - .002, w / 2 + .03, -.021, .021, .112, .13, .006, 3)
    rod('black', (.08, -d / 2 + .002, .06), (.08, -d / 2 - .012, .06), .017, 20)
    box('light', .0788, .0812, -d / 2 - .0126, -d / 2 - .011, .06, .074, 0)
    for x in (.02, .045): rod('mark', (x, -d / 2 + .002, .06), (x, -d / 2 - .003, .06), .007, 12)


def rice_cooker():
    """A rice cooker: a white pot with a domed lid that lets the steam out on top, and its switch on the front."""
    turned('black', [(0, 0), (.104, 0), (.11, .006), (.11, .012), (0, .012)], 36)
    turned('enamel', [(0, .01), (.108, .01), (.122, .022), (.13, .08), (.13, .16), (.126, .176), (0, .176)], 40)
    turned('steel', [(.1262, .172), (.1278, .175), (.1278, .185), (.1262, .188)], 40)
    turned('enamel', [(.1255, .186), (.124, .198), (.104, .222), (.06, .237), (0, .24)], 40)
    turned('black', [(0, .234), (.021, .234), (.021, .245), (.014, .25), (0, .25)], 20, (0, .055, 0))
    box('glass black', -.045, .045, -.139, -.115, .048, .132, .008, 3)
    box('light', -.02, .02, -.1396, -.134, .1, .113, 0)
    box('mark', -.018, .018, -.1396, -.134, .06, .08, .003, 1)
    box('steel', -.022, .022, -.134, -.108, .172, .19, .005, 2)                                         # press here to open the lid
    for s in (-1, 1): box('black', s * .126 - .012, s * .126 + .012, -.03, .03, .14, .156, .006, 2)     # to carry it by


def water_dispenser():
    """A water dispenser that stands on the floor: a large bottle upside down on top, a cold tap and a hot one over the tray, a cupboard below."""
    w, d, h = .31, .33, .98
    f = -d / 2
    box('black', -w / 2 + .012, w / 2 - .012, f + .012, d / 2 - .012, 0, .02, 0)
    box('enamel', -w / 2, w / 2, f, d / 2, .015, h, .014, 3)
    box('inside', -w / 2 + .03, w / 2 - .03, f - .0006, f + .01, .6, .87, .014, 3)                      # the taps stand back in here
    for x, mat in ((-.055, 'cold'), (.055, 'hot')):
        rod('enamel', (x, f + .004, .81), (x, f - .034, .81), .015, 14)
        rod('enamel', (x, f - .024, .806), (x, f - .024, .77), .008, 10)
        box(mat, x - .013, x + .013, f - .05, f - .022, .823, .834, .004, 2)
        rod(mat, (x, f - .0008, .9), (x, f + .003, .9), .006, 12)                                       # its little lamp, above
    box('mark', -w / 2 + .05, w / 2 - .05, f - .065, f + .008, .588, .604, .005, 2)                     # the tray for the drips
    for i in range(6): box('inside', -w / 2 + .065, w / 2 - .065, f - .056 + i * .01, f - .052 + i * .01, .604, .6046, 0)
    box('enamel', -w / 2 + .018, w / 2 - .018, f - .005, f + .01, .06, .545, .008, 2)                   # the door of the cupboard
    box('inside', -.05, .05, f - .0056, f, .5, .518, .003, 1)
    turned('mark', [(.06, h - .002), (.118, h - .002), (.118, h + .012), (.102, h + .02), (.06, h + .02)], 36)
    turned('water', [(0, h + .006), (.028, h + .006), (.028, h + .042), (.05, h + .056), (.128, h + .098), (.135, h + .118), (.135, h + .196), (.13, h + .203), (.135, h + .21),
                     (.135, h + .29), (.13, h + .297), (.135, h + .304), (.135, h + .366), (.12, h + .39), (0, h + .396)], 40, crease=50)


def mugs():
    """Four mugs on a wooden tray."""
    w, d = .34, .22
    box('palette oak', -w / 2, w / 2, -d / 2, d / 2, 0, .012, .004)
    for sy in (-1, 1): box('palette oak', -w / 2, w / 2, sy * d / 2 - .005, sy * d / 2 + .005, .006, .024, .003)
    for sx in (-1, 1): box('palette oak', sx * w / 2 - .005, sx * w / 2 + .005, -d / 2, d / 2, .006, .024, .003)
    for i, (x, y, toward) in enumerate(((-.085, -.048, 205), (.075, -.05, -25), (-.07, .05, 150), (.09, .046, 40))):
        cup('palette stone' if i in (1, 2) else 'enamel', x, y, .012, .04, .09, toward)


def canisters():
    """Three jars with wooden lids, for tea, coffee and sugar."""
    for x, r, h in ((-.125, .058, .2), (0, .052, .16), (.115, .046, .12)):
        turned('enamel', [(0, 0), (r - .005, 0), (r, .005), (r, h - .004), (r - .004, h), (0, h)], 32, (x, 0, 0))
        turned('palette oak', [(0, h - .001), (r + .003, h - .001), (r + .003, h + .014), (r, h + .018), (0, h + .018)], 32, (x, 0, 0))
        turned('palette oak', [(0, h + .017), (.011, h + .017), (.014, h + .027), (.009, h + .034), (0, h + .035)], 16, (x, 0, 0))


PIECES = dict(double_bed=lambda: bed(1.6, 2), single_bed=lambda: bed(.9, 1), small_double_bed=lambda: bed(1.2, 2), queen_bed=lambda: bed(1.5, 2), king_bed=lambda: bed(1.8, 2), sofa_2=lambda: sofa(1.75, 2), sofa_3=lambda: sofa(2.35, 3), corner_sofa=lambda: sofa(2.7, 3, True),
              nightstand=nightstand, wardrobe=wardrobe, bar_stool=bar_stool, round_stool=round_stool, pedestal_stool=pedestal_stool, wall_aircon=wall_aircon, base_unit=base_unit, drawer_unit=drawer_unit, sink_unit=sink_unit, oven_unit=oven_unit, dishwasher=dishwasher,
              washing_machine=washing_machine, tall_unit=tall_unit, tall_oven=tall_oven, fridge=fridge, wall_unit=wall_unit, cooker_hood=cooker_hood,
              coffee_machine=coffee_machine, teapot=teapot, electric_kettle=electric_kettle, white_kettle=white_kettle, kettle=kettle, dish_rack=dish_rack, glass_holder=glass_holder, microwave=microwave, air_fryer=air_fryer, toaster=toaster,
              rice_cooker=rice_cooker, water_dispenser=water_dispenser, mugs=mugs, canisters=canisters)
for name in names or PIECES:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    parts.clear()
    PIECES[name]()
    for o in bpy.data.objects: o.select_set(o in parts)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.convert(target='MESH')
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    ob.data.calc_loop_triangles()
    bpy.ops.export_scene.gltf(filepath=str(Path(out) / f'{name}.glb'), export_format='GLB', use_selection=True, export_image_format='JPEG', export_jpeg_quality=82, export_animations=False)
    print('MADE', name, len(ob.data.loop_triangles), 'triangles', [round(v, 3) for v in ob.dimensions])

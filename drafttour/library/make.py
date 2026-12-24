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
    'bronze': ('#7c6751', .42, .3, None, 1), 'enamel': ('#eeeeec', .25, 0, None, 1), 'inside': ('#565452', .8, 0, None, 1), 'mark': ('#8f9296', .4, 0, None, 1), 'light': ('#dfe9ee', .3, 0, None, 1)}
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


PIECES = dict(double_bed=lambda: bed(1.6, 2), single_bed=lambda: bed(.9, 1), small_double_bed=lambda: bed(1.2, 2), queen_bed=lambda: bed(1.5, 2), king_bed=lambda: bed(1.8, 2), sofa_2=lambda: sofa(1.75, 2), sofa_3=lambda: sofa(2.35, 3), corner_sofa=lambda: sofa(2.7, 3, True),
              nightstand=nightstand, wardrobe=wardrobe, bar_stool=bar_stool, round_stool=round_stool, pedestal_stool=pedestal_stool, wall_aircon=wall_aircon, base_unit=base_unit, drawer_unit=drawer_unit, sink_unit=sink_unit, oven_unit=oven_unit, dishwasher=dishwasher,
              washing_machine=washing_machine, tall_unit=tall_unit, tall_oven=tall_oven, fridge=fridge, wall_unit=wall_unit, cooker_hood=cooker_hood)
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

"""Turn a model in another format into a .glb that DraftTour reads. Runs inside Blender 5:

  blender -b --factory-startup --disable-autoexec -P drafttour/library/convert.py -- in.fbx out.glb [most triangles] [texture pixels]

Reads FBX, OBJ, STL, PLY and USD. What it found and did is printed in lines that start with CONVERT, for collection.py.
A file that says nothing about its units (OBJ, STL, PLY) is read as metres, centimetres or millimetres, whichever
gives a size that fits into a building.
"""
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

src, out, *more = sys.argv[sys.argv.index('--') + 1:]
most, pixels = [int(a) for a in more] + [200000, 2048][len(more):]
kind = Path(src).suffix.lower()


def stop(text):
    print('CONVERT error', text, flush=True)
    sys.exit(0)


bpy.ops.wm.read_factory_settings(use_empty=True)
READ = {'.fbx': lambda: bpy.ops.wm.fbx_import(filepath=src, use_anim=False) if hasattr(bpy.ops.wm, 'fbx_import') else bpy.ops.import_scene.fbx(filepath=src, use_anim=False),
        '.obj': lambda: bpy.ops.wm.obj_import(filepath=src),
        '.stl': lambda: bpy.ops.wm.stl_import(filepath=src),
        '.ply': lambda: bpy.ops.wm.ply_import(filepath=src),
        **{k: lambda: bpy.ops.wm.usd_import(filepath=src, import_cameras=False, import_lights=False) for k in ('.usd', '.usda', '.usdc', '.usdz')}}
if kind not in READ:
    stop(f'{kind} files are not read')
try:
    READ[kind]()
except Exception as error:                                 # the reason Blender gives, in one line and without the folder it worked in
    why = ' '.join(str(error).replace(str(Path(src).parent), '').split()).removeprefix('Error: ')
    stop(f'Blender could not read it ({why[:300].rstrip(".")})' if why else 'Blender could not read it')

shapes = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.data.polygons]
if not shapes:
    stop('there is nothing to show in it')
for o in list(bpy.context.scene.objects):                  # a file may bring its cameras, lights and bones
    if o.type != 'MESH' and not o.children_recursive:
        bpy.data.objects.remove(o)

corners = [o.matrix_world @ Vector(c) for o in shapes for c in o.bound_box]
longest = max(max(c[i] for c in corners) - min(c[i] for c in corners) for i in range(3))
if not longest > 0:
    stop('it has no size')
# 10 m is longer than nearly anything that stands in a room. A file with units is believed up to 50 m.
unit, k = 'm', 1
if longest > (10 if kind in ('.obj', '.stl', '.ply') else 50):
    unit, k = ('cm', .01) if longest <= 1000 else ('mm', .001)
    for o in bpy.context.scene.objects:
        if not o.parent:
            o.matrix_world = Matrix.Scale(k, 4) @ o.matrix_world
print('CONVERT unit', unit, flush=True)

graph = bpy.context.evaluated_depsgraph_get()


def triangles():
    graph.update()
    n = 0
    for o in shapes:
        mesh = o.evaluated_get(graph).to_mesh()
        mesh.calc_loop_triangles()
        n += len(mesh.loop_triangles)
        o.evaluated_get(graph).to_mesh_clear()
    return n


had = now = triangles()
if had > most:                                             # the export applies this, and the file stays as it was
    for o in shapes:
        o.modifiers.new('fewer', 'DECIMATE').ratio = most / had * .97
    now = triangles()
print('CONVERT triangles', had, now, flush=True)

beside = {p.name.lower(): p for p in Path(src).parent.iterdir()}
for image in bpy.data.images:
    if image.source != 'FILE':
        continue
    if not min(image.size):                                # asking for the size reads the picture: nothing means it is not there
        # A model names its pictures with the folder they were in on the computer it came from. Here they lie beside it.
        name = Path(image.filepath.replace('\\', '/')).name or image.name
        if name.lower() in beside:
            image.filepath = str(beside[name.lower()])
            image.reload()
        if not min(image.size):
            print('CONVERT missing', name, flush=True)
            continue
    scale = pixels / max(*image.size, 1)
    if scale < 1:
        image.scale(max(1, round(image.size[0] * scale)), max(1, round(image.size[1] * scale)))

bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_apply=True, export_animations=False, export_skins=False, export_morph=False,
                          export_cameras=False, export_lights=False, export_image_format='AUTO', export_draco_mesh_compression_enable=False)
print('CONVERT done', flush=True)

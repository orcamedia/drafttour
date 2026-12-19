"""Make a model light enough for a web page. Runs inside Blender:

  blender -b --factory-startup -P plan2tour/library/shrink.py -- in.gltf out.glb [triangles] [texture pixels] [degrees to turn] [percent of its size]

The front of the model has to face +z in the result, which is -y in Blender.
"""
import math
import sys
import bmesh
import bpy

src, out, *more = sys.argv[sys.argv.index('--') + 1:]
most, pixels, turn, percent = [int(a) for a in more] + [4000, 1024, 0, 100][len(more):]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
parts = [o for o in bpy.context.scene.objects if o.type == 'MESH']
for o in parts:
    o.select_set(True)
bpy.context.view_layer.objects.active = parts[0]
if len(parts) > 1:
    bpy.ops.object.join()
ob = bpy.context.view_layer.objects.active
bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
ob.matrix_world = __import__('mathutils').Matrix.Rotation(math.radians(turn), 4, 'Z') @ __import__('mathutils').Matrix.Scale(percent / 100, 4) @ ob.matrix_world
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
glass = {i for i, m in enumerate(ob.data.materials) if m and 'glass' in m.name.lower() and m.surface_render_method == 'BLENDED'}
bm = bmesh.new(); bm.from_mesh(ob.data)
if len(glass) < len(ob.data.materials):                    # the tour would show the pane of a picture as a dark sheet
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in glass], context='FACES')
bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-5)      # a glTF has loose edges along its seams, which would open as cracks
bm.to_mesh(ob.data); bm.free()
ob.data.calc_loop_triangles()
had = len(ob.data.loop_triangles)
if had > most:
    d = ob.modifiers.new('fewer', 'DECIMATE')
    d.ratio = most / had
    bpy.ops.object.modifier_apply(modifier='fewer')
colour = {n.image for m in ob.data.materials for n in m.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and n.image.colorspace_settings.name == 'sRGB'}
for i in bpy.data.images:
    k = (pixels if i in colour else pixels // 2) / max(*i.size, 1)
    if k < 1:
        i.scale(round(i.size[0] * k), round(i.size[1] * k))
bpy.ops.object.select_all(action='DESELECT')
ob.select_set(True)
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', use_selection=True, export_image_format='JPEG', export_jpeg_quality=80, export_animations=False)
ob.data.calc_loop_triangles()
print('SHRUNK', had, '->', len(ob.data.loop_triangles), 'triangles')

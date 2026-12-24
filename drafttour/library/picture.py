"""The picture of the starter models in the README, docs/library.webp. It is made in two steps:

  blender -b --factory-startup -P drafttour/library/picture.py -- tiles_folder name [name ...]
  python drafttour/library/picture.py tiles_folder

The first runs inside Blender and makes a tile of each named model of this folder. The second needs Pillow. It puts the
tiles into the picture: a tile of a model that the picture has takes its place, and a new one goes where models.json has it.
The models that come from Poly Haven are not in this folder, so their tiles stay as they are in the picture.
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PICTURE = HERE.parents[1] / 'docs/library.webp'
ACROSS, TILE, WIDE, HIGH, EDGE = 9, 192, 200, 234, 4          # tiles in a row, their size, and how far one is from the next


def tile(name, folder):
    """A model on a grey floor, seen from its front and right, lit from the left."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(HERE / f'{name}.glb'))
    scene = bpy.context.scene
    corners = [o.matrix_world @ Vector(c) for o in scene.objects if o.type == 'MESH' for c in o.bound_box]
    low, high = (Vector(f(c[k] for c in corners) for k in range(3)) for f in (min, max))
    mid, r = (low + high) / 2, (high - low).length / 2         # everything below is as large as the model, so every tile has the same light

    def at(turn, lift, far):                                   # a place around the model: turn is to the right of its front
        turn, lift = math.radians(turn), math.radians(lift)
        return mid + far * r * Vector((math.sin(turn) * math.cos(lift), -math.cos(turn) * math.cos(lift), math.sin(lift)))

    def aim(ob): ob.rotation_euler = (mid - ob.location).to_track_quat('-Z', 'Y').to_euler()

    bpy.ops.mesh.primitive_plane_add(size=400 * r, location=(mid.x, mid.y, low.z))
    grey = bpy.data.materials.new('floor'); grey.use_nodes = True
    shade = grey.node_tree.nodes['Principled BSDF']; shade.inputs['Base Color'].default_value = (.5, .5, .5, 1); shade.inputs['Roughness'].default_value = 1
    bpy.context.object.data.materials.append(grey)
    for turn, lift, far, size, watts in ((-50, 58, 4.2, 4, 340), (75, 30, 5, 4, 40)):     # the lamp, then a weak one that fills the shade
        lamp = bpy.data.lights.new('lamp', 'AREA'); lamp.size = size * r; lamp.energy = watts * r * r
        ob = bpy.data.objects.new('lamp', lamp); scene.collection.objects.link(ob); ob.location = at(turn, lift, far); aim(ob)
    world = bpy.data.worlds.new('world'); world.use_nodes = True; scene.world = world
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (.5, .5, .5, 1); world.node_tree.nodes['Background'].inputs['Strength'].default_value = 1.05
    lens = bpy.data.cameras.new('camera'); lens.lens = 44; lens.clip_end = 1000 * r
    camera = bpy.data.objects.new('camera', lens); scene.collection.objects.link(camera); scene.camera = camera
    camera.location = at(35, 24, .97 / math.sin(lens.angle / 2)); aim(camera)
    scene.render.engine = 'CYCLES'; scene.cycles.samples = 96; scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = 2 * TILE; scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = 'AgX'; scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = str(Path(folder) / f'{name}.png')
    bpy.ops.render.render(write_still=True)


def sheet(folder):
    """The picture with the tiles of the folder in it."""
    from PIL import Image, ImageDraw, ImageFont
    names = [n for n, m in json.loads((HERE / 'models.json').read_text(encoding='utf-8')).items() if m['source'] != 'originals.cjs']
    new = {p.stem: Image.open(p).convert('RGB').resize((TILE, TILE), Image.LANCZOS) for p in sorted(Path(folder).glob('*.png'))}
    if set(new) - set(names): raise SystemExit(f'not a starter model in models.json: {", ".join(sorted(set(new) - set(names)))}')
    old = Image.open(PICTURE).convert('RGB')
    cells = [old.crop((x, y, x + WIDE, y + HIGH)) for y in range(0, old.height - HIGH + 1, HIGH) for x in range(0, ACROSS * WIDE, WIDE)]
    while cells and min(low for low, _ in cells[-1].getextrema()) > 240: cells.pop()   # the last row may end in empty places
    had = names if len(cells) == len(names) else [n for n in names if n not in new]   # a tile either takes a place in the picture or is new in it
    if len(had) != len(cells): raise SystemExit(f'the picture has {len(cells)} models, which fits neither {len(names)} nor {len(had)} of models.json')
    cells = dict(zip(had, cells))
    font = next((ImageFont.truetype(f, 15) for f in ('Arial.ttf', 'arial.ttf', 'LiberationSans-Regular.ttf', 'DejaVuSans.ttf') if found(ImageFont, f)), None)
    out = Image.new('RGB', (ACROSS * WIDE, -(-len(names) // ACROSS) * HIGH), 'white'); pen = ImageDraw.Draw(out)
    for k, name in enumerate(names):
        x, y = k % ACROSS * WIDE, k // ACROSS * HIGH
        if name not in new: out.paste(cells[name], (x, y)); continue
        out.paste(new[name], (x + EDGE, y + EDGE))
        pen.text((x + WIDE / 2, y + EDGE + TILE + 14), name, fill='#262626', font=font or ImageFont.load_default(15), anchor='mm')
    out.save(PICTURE, quality=90, method=6)
    print(f'{PICTURE.name}: {len(names)} models, {len(new)} of them from {folder}')


def found(fonts, name):
    try: fonts.truetype(name, 15); return True
    except OSError: return False


if '--' in sys.argv:
    import bpy
    from mathutils import Vector
    folder, *models = sys.argv[sys.argv.index('--') + 1:]
    for model in models: tile(model, folder)
elif __name__ == '__main__':
    sheet(*sys.argv[1:])

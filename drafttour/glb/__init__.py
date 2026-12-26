"""The finished model as one GLB file, binary glTF 2.0: Blender, SketchUp and most 3D programs open it.

viewer/glb.js makes it from the scene of the tour, here through Node and in the editor in the page. What Node leaves to do is the
pictures: glTF takes PNG and JPEG only, and the pattern of a finish is drawn here, as looks.py has it for the room images."""
import io
import json
import struct
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from .. import bake, models, photofinish, web
from ..render import looks

HERE = Path(__file__).parent
SIDE = 512                                                 # pixels of one repeat of a pattern, each way


class GlbError(Exception):
    pass


def node():
    try:
        return bake.program('node', 'NODE', *bake.NODE)
    except bake.BakeError:
        raise GlbError('The 3D model file needs Node.js. Install it from nodejs.org, then try again. '
                       'Without it, the editor saves the same file: Export 3D') from None


def write(m, path):
    """The whole building as path, a .glb. Every level, with its furniture."""
    program = node()
    around = m.outside.data if getattr(m, 'outside', None) else None
    with tempfile.TemporaryDirectory() as tmp:
        scene, made = Path(tmp) / 'scene.json', Path(tmp) / 'model.glb'
        scene.write_text(json.dumps(dict(name=m.name, outside=around, ground=web.ground({'plants', 'bark', 'hedge'}) if around and around.get('planting') == 'realistic' else None, floors=(floors := [web.data(f, m.floors) for f in m.floors]), photos=photofinish.pictures(photofinish.used(floors)), models=models.used(m.floors))), encoding='utf-8')
        done = subprocess.run([program, HERE / 'export.js', scene, made], capture_output=True, text=True, encoding='utf-8')
        if done.returncode:
            raise GlbError('The 3D model file could not be made: ' + (done.stderr.strip().splitlines() or ['Node stopped'])[-1])
        path.write_bytes(finish(made.read_bytes()))
    return path


def read(raw):
    """(the description, the binary part) of a GLB file."""
    magic, version, total = struct.unpack_from('<III', raw)
    size, kind = struct.unpack_from('<II', raw, 12)
    if (magic, version, total, kind) != (0x46546C67, 2, len(raw), 0x4E4F534A):
        raise GlbError('This is not a GLB file')
    return json.loads(raw[20:20 + size]), raw[28 + size:]


def pack(doc, body):
    body += b'\0' * (-len(body) % 4)
    doc['buffers'] = [dict(byteLength=len(body))]
    text = json.dumps(doc, separators=(',', ':'), ensure_ascii=False).encode()
    text += b' ' * (-len(text) % 4)
    return (struct.pack('<IIIII', 0x46546C67, 2, 28 + len(text) + len(body), len(text), 0x4E4F534A) + text
            + struct.pack('<II', len(body), 0x004E4942) + body)


def pattern(kind, color):
    """One repeat of a finish in its colour, as a JPEG. The pattern is light and shade on the colour."""
    made = looks.look(kind)
    rgb = np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)]) / 255
    if not made:
        tone = np.ones((4, 4, 3))
    else:
        tone = np.asarray(Image.fromarray(made[0]).resize((SIDE, SIDE), Image.BOX), float) / 255 / looks.BASE
    light = lambda v: np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4)
    lit = (light(tone.clip(0, 1.2)) * light(rgb)).clip(0, 1)
    seen = np.where(lit <= .0031308, lit * 12.92, 1.055 * lit ** (1 / 2.4) - .055)
    out = io.BytesIO()
    Image.fromarray((seen * 255).round().astype(np.uint8)).save(out, 'JPEG', quality=88)
    return 'image/jpeg', out.getvalue()


def shifted(im, gain):
    """A picture with this much more red, green and blue light, for a piece in a colour lighter than its own."""
    im = im.convert('RGBA' if im.mode in ('RGBA', 'LA') or 'transparency' in im.info else 'RGB')
    v = np.arange(256) / 255
    light = np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4)
    table = [(np.minimum(1, light * g)) for g in gain]
    seen = [np.where(t <= .0031308, t * 12.92, 1.055 * t ** (1 / 2.4) - .055) for t in table]
    return im.point([round(float(x) * 255) for t in seen for x in t] + (list(range(256)) if im.mode == 'RGBA' else []))


def picture(raw, gain=None):
    """A picture as glTF takes it: PNG and JPEG stay as they are, another kind becomes one of the two."""
    im = Image.open(io.BytesIO(raw))
    if gain:
        im = shifted(im, gain)
    elif im.format in ('PNG', 'JPEG'):
        return f'image/{im.format.lower()}', raw
    out = io.BytesIO()
    if im.mode in ('RGBA', 'LA') or 'transparency' in im.info:
        im.convert('RGBA').save(out, 'PNG', optimize=True)
        return 'image/png', out.getvalue()
    im.convert('RGB').save(out, 'JPEG', quality=90)
    return 'image/jpeg', out.getvalue()


def finish(raw):
    """The file with its pictures ready. Node puts them last in the binary part, so all before them stays where it is."""
    doc, body = read(raw)
    images = doc.get('images', [])
    if not images:
        return raw
    views = doc['bufferViews']
    held = sorted(i['bufferView'] for i in images if 'bufferView' in i)
    keep = held[0] if held else len(views)
    end = views[keep]['byteOffset'] if held else len(body)
    out, body = bytearray(body[:end]), bytes(body)
    doc['bufferViews'] = views[:keep]
    for n, i in enumerate(images):
        if 'bufferView' in i:
            v = views[i['bufferView']]
            mime, data = picture(body[v['byteOffset']:v['byteOffset'] + v['byteLength']], i.get('extras', {}).get('gain'))
        else:
            mime, data = pattern(i['extras']['pattern'], i['extras']['color'])
        doc['bufferViews'].append(dict(buffer=0, byteOffset=len(out), byteLength=len(data)))
        images[n] = dict(mimeType=mime, bufferView=len(doc['bufferViews']) - 1)
        out += data + b'\0' * (-len(data) % 4)
    return pack(doc, bytes(out))

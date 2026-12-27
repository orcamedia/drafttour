"""Realistic 3D models for the furniture: the ones in library/, those of a collection that is kept once on this computer
(packs.py), or a .glb file of your own.

A model is read once, its pictures are made smaller, and it goes into the tour as packed numbers, so the page needs no
extra library and no internet connection.
"""
import base64
import functools
import hashlib
import io
import json
import re
import struct
import warnings
import zlib
from pathlib import Path
import numpy as np
from PIL import Image

from . import cabinets, packs

HERE = Path(__file__).parent / 'library'
LIBRARY = json.loads((HERE / 'models.json').read_text(encoding='utf-8'))  # hangs: mm above the floor, or ceiling. rests: stands on other furniture
# past: how far the covers of a bed reach past its place on the plan, at each side and at its foot. mattress: how wide that is
SHADES = ('fabric', 'cloth', 'shade', 'glass')              # in a lamp of the library, a part with one of these in its name is its shade
HEAVY, MOST = 20000, 200000                                # triangles: say something, refuse
PARTS, CORNERS, PIXELS = 20000, 10_000_000, 400_000_000    # in one file, each counted as often as it is used: a small file can use one part a million times
KIND = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDE = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4, MAT4=16)
KNOWN = {'KHR_materials_specular', 'KHR_materials_ior', 'KHR_materials_clearcoat', 'KHR_materials_sheen', 'KHR_materials_emissive_strength',
         'KHR_mesh_quantization'}                          # safe to ignore, or read below


FINE = 2048                                                # the most pixels across a picture of a model in a rendered picture
SHARED = None                                              # the folder of the studio's library while Studio runs, see collection.py


class ModelError(Exception):
    pass


def shared(name):
    """The file in the studio's library that a plan calls models/<id>.glb, or None."""
    found = SHARED and len(name) < 80 and re.fullmatch(r'models/([a-z0-9][a-z0-9_-]{0,63})\.glb', name)
    file = found and SHARED / 'models' / f'{found[1]}.glb'
    return file if file and file.is_file() else None


def open_image(file, most=80_000_000, also=()):
    """A PNG, JPEG or WebP, or one of the formats in also. The size is checked before the picture is unpacked, so a small file cannot fill the memory."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', Image.DecompressionBombWarning)        # our own limit is lower
            im = Image.open(file, formats=['PNG', 'JPEG', 'WEBP', *also])
    except Image.UnidentifiedImageError:
        raise ValueError('it has to be a PNG, JPEG or WebP picture')
    except Image.DecompressionBombError:
        raise ValueError(f'the picture is larger than {most // 1_000_000} megapixels')
    if im.width * im.height > most:
        im.close()
        raise ValueError(f'the picture is larger than {most // 1_000_000} megapixels')
    return im


def box(size):
    """A plain grey box of this width, height and depth in mm, as a .glb."""
    w, h, d = size[0] / 2000, size[1] / 1000, size[2] / 2000
    corner = lambda k: (w if k & 4 else -w, h if k & 2 else 0, d if k & 1 else -d)
    sides = (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)        # each seen from outside, anticlockwise
    pos = np.array([corner(k) for side in sides for k in side], '<f4')
    idx = np.array([[4 * k + c for c in (0, 1, 2, 0, 2, 3)] for k in range(6)], '<u2')
    data = pos.tobytes() + idx.tobytes()
    g = dict(asset=dict(version='2.0'), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0)],
             meshes=[dict(primitives=[dict(attributes=dict(POSITION=0), indices=1, material=0)])],
             materials=[dict(pbrMetallicRoughness=dict(baseColorFactor=[.45, .45, .45, 1], roughnessFactor=.9, metallicFactor=0))],
             accessors=[dict(bufferView=0, componentType=5126, count=24, type='VEC3'), dict(bufferView=1, componentType=5123, count=36, type='SCALAR')],
             bufferViews=[dict(buffer=0, byteOffset=0, byteLength=288), dict(buffer=0, byteOffset=288, byteLength=72)], buffers=[dict(byteLength=360)])
    text = json.dumps(g, separators=(',', ':')).encode()
    text += b' ' * (-len(text) % 4)
    return b'glTF' + struct.pack('<II', 2, 28 + len(text) + len(data)) + struct.pack('<I4s', len(text), b'JSON') + text + struct.pack('<I4s', len(data), b'BIN\0') + data


@functools.lru_cache(None)
def _stand_in(size, collection, unknown):
    return dict(unpack(box(list(size))), missing=collection, **({'unknown': True} if unknown else {}))


def stand_in(name, why=''):
    """What is shown for a model of a collection while it is not on this computer: a box of its size. missing: the collection.
    unknown: the address of the collections does not have it, so waiting does not bring it."""
    if name in packs.known():
        _, collection, _, known = packs.known()[name]
    else:
        collection, known = packs.title(packs.named(name)[0]), packs.entry(name) or dict(size=packs.SIZE)
    return _stand_in(tuple(known['size']), collection, why == 'unknown')


def entry(name):
    """What the catalogue says about a model, by the name a plan has for it: one that comes with DraftTour, or one of a
    collection that was downloaded."""
    return LIBRARY.get(name) or packs.entry(name) or {}


def find(name, home):
    """The file behind the name in plan.yaml: a library model, or a .glb inside the project's folder. A model of the
    studio's library that the project has no copy of yet is taken from there. A model of a collection is taken from where
    this computer keeps it (packs.py); while it cannot be had, the answer is a box that stands in for it."""
    if name in LIBRARY:
        file = HERE / f'{name}.glb'
        if name not in packs.known() or file.is_file():
            return file
        return packs.ready(name) or stand_in(name)
    if packs.named(name):                                  # collection/id: kept once on this computer, and only named here
        found = packs.linked(name)
        return found if isinstance(found, Path) else stand_in(name, found)
    if not name.lower().endswith('.glb'):
        raise ModelError(f'there is no model "{name}". Available: {", ".join(LIBRARY)}, a model of a downloaded collection as collection/id, or a .glb file in the project folder')
    p = (home / name).resolve()
    if home.resolve() not in p.parents:
        raise ModelError(f'{name} has to be inside the project folder')
    if not p.is_file():
        p = shared(name) or p
    if not p.is_file():
        raise ModelError(f'{name} was not found in {home}')
    return p


def read(path, fine=False):
    if isinstance(path, dict): return path  # validated embedded model
    s = path.stat()
    own = LIBRARY.get(path.stem, {}) if path.parent == HERE or packs.holds(path) else packs.about(path)
    return _read(path, s.st_mtime_ns, s.st_size, fine, bool(own.get('lampWatts')))


@functools.lru_cache(None)
def _read(path, changed, size, fine=False, fixture=False):
    try:
        return unpack(path.read_bytes(), fixture=fixture, fine=fine)
    except ModelError as e:
        raise ModelError(f'{path.name}: {e}')
    except (KeyError, IndexError, ValueError, TypeError, AttributeError, struct.error, OSError) as e:
        raise ModelError(f'{path.name} could not be read as a .glb model ({type(e).__name__}: {e})')


def unpack(raw, *, fixture=False, fine=False):
    """The size in mm and, for every material, the corners, triangles and pictures. fine: the pictures as large as the file has
    them, for a rendered picture. A web page gets them small."""
    if raw[:4] != b'glTF' or struct.unpack_from('<I', raw, 4)[0] != 2:
        raise ModelError('this is not a glTF 2 binary file')
    at, chunks = 12, {}
    while at + 8 <= len(raw):
        n, kind = struct.unpack_from('<I4s', raw, at)
        chunks.setdefault(kind, raw[at + 8:at + 8 + n]); at += 8 + n
    g, data = json.loads(chunks[b'JSON']), chunks.get(b'BIN\0', b'')
    odd = set(g.get('extensionsRequired') or []) - KNOWN
    if odd:
        raise ModelError(f'it is stored with {", ".join(sorted(odd))}, which is not supported. Export it from Blender as a plain .glb, without compression')

    def view(i):
        v = g['bufferViews'][i]
        if g['buffers'][v['buffer']].get('uri'): raise ModelError('its data is in another file. Export one .glb file with everything inside')
        a = v.get('byteOffset', 0)
        return data[a:a + v['byteLength']], v.get('byteStride')

    def numbers(i):
        a = g['accessors'][i]
        if 'sparse' in a or 'bufferView' not in a: raise ModelError('it uses sparse data, which is not supported')
        b, stride = view(a['bufferView'])
        t, w, n, off = np.dtype(KIND[a['componentType']]).newbyteorder('<'), WIDE[a['type']], a['count'], a.get('byteOffset', 0)
        q = np.ndarray((n, w), t, b, off, (stride or t.itemsize * w, t.itemsize))
        if a.get('normalized'): return np.maximum(q / np.iinfo(t).max, -1)
        return q.astype(np.int64 if t.kind in 'iu' else np.float64)

    seen, spent = {}, [0, 0, 0]                            # pictures that were made, and the parts, corners and pixels so far

    def spend(what, n):
        spent[what] += n
        if spent[what] > (PARTS, CORNERS, PIXELS)[what]:
            raise ModelError(f'it has too many {("parts", "corners", "or too large pictures")[what]} for a web page. Make it lighter with drafttour/library/shrink.py')

    def picture(o, size, quality):
        if not o: return None, None
        key = g['textures'][o['index']]['source'], size, quality
        if key not in seen: seen[key] = draw(key[0], size, quality)
        return seen[key]

    def draw(source, size, quality):
        """(the picture for the page, the average colour it shows). The colour is part of the key of the baked light, so
        it is measured at a fixed size: changing the size on the page leaves the light of every project valid."""
        q = g['images'][source]
        if 'bufferView' not in q: raise ModelError('its pictures are in other files. Export one .glb file with everything inside')
        im = open_image(io.BytesIO(view(q['bufferView'])[0]))
        spend(2, im.width * im.height)
        im = im.convert('RGBA' if 'A' in im.mode or 'transparency' in im.info else 'RGB')
        if fine:                                           # made quickly, and nothing is lost that the eye could find
            large = im.copy(); large.thumbnail((FINE, FINE)); b = io.BytesIO()
            if large.mode == 'RGB': large.save(b, 'JPEG', quality=94, subsampling=0)
            else: large.save(b, 'WEBP', quality=94, method=1)
        im.thumbnail((1024, 1024)); mean = np.asarray(im, float)[..., :3].reshape(-1, 3).mean(0) / 255
        if not fine:
            im.thumbnail((size, size))
            b = io.BytesIO(); im.save(b, 'WEBP', quality=quality, method=6)
        return f'data:image/{"jpeg" if b.getvalue()[:2] == bytes([255, 216]) else "webp"};base64,' + base64.b64encode(b.getvalue()).decode(), mean

    def place(n):
        if 'matrix' in n: return np.array(n['matrix'], float).reshape(4, 4).T
        x, y, z, w = n.get('rotation', (0, 0, 0, 1))
        r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        m = np.eye(4); m[:3, :3] = r * np.array(n.get('scale', (1, 1, 1)), float); m[:3, 3] = n.get('translation', (0, 0, 0))
        return m

    found, tris = [], 0                                    # every piece of every mesh, put where the file says

    def walk(i, m, deep=0):
        nonlocal tris
        spend(0, 1)
        if deep > 60: raise ModelError('its parts are nested without end')
        n = g['nodes'][i]; m = m @ place(n)
        for p in g['meshes'][n['mesh']]['primitives'] if 'mesh' in n else []:
            if p.get('mode', 4) != 4: continue
            spend(0, 1); spend(1, g['accessors'][p['attributes']['POSITION']]['count'])
            pos = numbers(p['attributes']['POSITION'])
            idx = numbers(p['indices']).ravel() if 'indices' in p else np.arange(len(pos))
            if len(idx) < 3: continue
            tris += len(idx) // 3
            if tris > MOST: raise ModelError(f'it has more than {MOST} triangles, far too many for a web page. Make it lighter with drafttour/library/shrink.py')
            if idx.max() >= len(pos): raise ModelError('it points to corners that do not exist')
            idx = idx[:len(idx) // 3 * 3]
            pos = pos @ m[:3, :3].T + m[:3, 3]
            if np.linalg.det(m[:3, :3]) < 0: idx = idx.reshape(-1, 3)[:, ::-1].ravel()
            if 'NORMAL' in p['attributes']: nor = numbers(p['attributes']['NORMAL']) @ np.linalg.inv(m[:3, :3])
            else:
                nor, t = np.zeros_like(pos), idx.reshape(-1, 3)
                f = np.cross(pos[t[:, 1]] - pos[t[:, 0]], pos[t[:, 2]] - pos[t[:, 0]])
                for c in range(3): np.add.at(nor, t[:, c], f)
            nor = nor / np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-12)
            uv = numbers(p['attributes']['TEXCOORD_0']).astype(float) if 'TEXCOORD_0' in p['attributes'] else None
            if not np.isfinite(pos).all(): raise ModelError('it has corners without a position')
            found.append((p.get('material'), pos, nor, uv, idx))
        for c in n.get('children', []): walk(c, m, deep + 1)
    for i in g['scenes'][g.get('scene', 0)]['nodes']: walk(i, np.eye(4))
    if not found: raise ModelError('there is nothing to show in it')

    every = np.concatenate([q[1] for q in found]); lo, hi = every.min(0), every.max(0)
    if (hi - lo).min() < 1e-4: raise ModelError('it is flat')
    move = np.array([(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2])      # it stands on the floor, around its middle
    code = lambda a, t: base64.b64encode(np.ascontiguousarray(a, np.dtype(t).newbyteorder('<')).tobytes()).decode()

    def small(a):                                          # 16 bits between the lowest and the highest value
        a0 = a.min(0); k = np.maximum(a.max(0) - a0, 1e-9) / 65535
        return dict(lo=[round(float(v), 7) for v in a0], k=[float(f'{v:.6g}') for v in k], d=code(np.round((a - a0) / k), np.uint16))
    if fixture:                                            # what the file of a lamp lets glow is its bulb, like a part named light
        for n, (mat, pos, nor, uv, idx) in enumerate(list(found)):
            M = g['materials'][mat] if mat is not None else {}
            glow = M.get('emissiveTexture')
            if M.get('name') == 'light' or not (glow or any(M.get('emissiveFactor') or ())): continue
            lit = np.ones(len(idx) // 3, bool)
            if glow and uv is not None:                    # only where its picture of the glow is bright
                q = g['images'][g['textures'][glow['index']]['source']]
                if 'bufferView' not in q: continue
                im = np.asarray(open_image(io.BytesIO(view(q['bufferView'])[0])).convert('RGB'), float).max(2) / 255
                c = uv[idx.reshape(-1, 3)].mean(1) % 1     # the middle of every triangle on that picture
                lit = im[np.minimum((c[:, 1] * im.shape[0]).astype(int), im.shape[0] - 1), np.minimum((c[:, 0] * im.shape[1]).astype(int), im.shape[1] - 1)] > .5
            tri = idx.reshape(-1, 3)
            if not lit.any(): continue
            own, at = np.unique(tri[lit], return_inverse=True)   # the bulb takes only its own corners along
            found[n] = (mat, pos, nor, uv, tri[~lit].ravel())
            found.append((('bulb', mat), pos[own], nor[own], None, at.ravel()))
        found = [q for q in found if len(q[4])]
    prims = []
    for mat in dict.fromkeys(q[0] for q in found):         # one piece for every material
        qs, at = [q for q in found if q[0] == mat], 0
        ix = []
        for q in qs: ix.append(q[4] + at); at += len(q[1])
        bulb = isinstance(mat, tuple)
        M = g['materials'][mat[1] if bulb else mat] if mat is not None else {}
        pbr = M.get('pbrMetallicRoughness', {})
        c = np.array(pbr.get('baseColorFactor', (1, 1, 1, 1)), float)
        uv = np.concatenate([q[3] for q in qs]) if all(q[3] is not None for q in qs) else None
        pic, mean = picture(pbr.get('baseColorTexture'), 768, 78) if uv is not None else (None, None)
        bump, _ = picture(M.get('normalTexture'), 384, 80) if uv is not None else (None, None)
        rough, _ = picture(pbr.get('metallicRoughnessTexture'), 256, 65) if uv is not None else (None, None)
        srgb = np.where(c[:3] <= .0031308, c[:3] * 12.92, 1.055 * np.maximum(c[:3], 0) ** (1 / 2.4) - .055).clip(0, 1)
        hexa = lambda v: '#' + ''.join(f'{int(round(x * 255)):02x}' for x in v)
        tone = round(float(mean.mean()), 3) if mean is not None else 1
        e = dict(n=at, pos=small(np.concatenate([q[1] for q in qs]) - move), nor=code(np.round(np.concatenate([q[2] for q in qs]) * 127), np.int8),
                 idx=code(np.concatenate(ix), np.uint16 if at < 65536 else np.uint32), c=hexa(srgb), mean=hexa(srgb * (mean if mean is not None else 1)),
                 r=pbr.get('roughnessFactor', 1), m=pbr.get('metallicFactor', 1))
        if fixture and (bulb or M.get('name') == 'light' or M.get('name', '').endswith('_bulb')):
            e.update(diffuser=True, c='#ffffff', mean='#ffffff')
        elif fixture and any(w in M.get('name', '') for w in SHADES): e['shade'] = 1      # lit from inside when the lamp is on
        if M.get('name', '').startswith('palette '):        # takes its colour from the plan, see things.js
            e['dye'], e['tone'] = M['name'].split()[1].split('.')[0], tone
        if uv is not None: e['uv'] = small(uv)
        for k, v in dict(map=pic, bump=bump, rough=rough).items():
            if v: e[k] = v
        if M.get('doubleSided'): e['two'] = 1
        if M.get('alphaMode', 'OPAQUE') != 'OPAQUE': e['holes'] = M.get('alphaCutoff', .5)
        prims.append(e)
    return dict(size=[round(float(v) * 1000, 1) for v in hi - lo], triangles=tris, prims=prims)


def plan_size(name, shape):
    """How wide, high and deep a model of the library is on the plan, in mm. The covers of a bed hang past that (past in models.json)."""
    w, h, l = shape['size']; side, foot = LIBRARY.get(name, {}).get('past', (0, 0))
    return [w - 2 * side, h, l - foot]


def better(name, wide):
    """The end of a note about a model that does not fit a place this wide: the bed whose mattress is nearer to it, or a wardrobe made to measure. Or nothing."""
    beds = {n: e['mattress'] for n, e in LIBRARY.items() if 'mattress' in e}
    if name in beds:
        best = min(beds, key=lambda n: abs(beds[n] - wide))
        return '' if best == name else f', or use {best}: its mattress is {beds[best]} wide'
    if name == 'wardrobe' and 300 <= wide <= 4000:
        return f', or make a wardrobe of this width in its place: height: 2200 and parametric: {{panel: 18, columns: {min(8, max(1, round(wide / 450)))}, feet: 70}}'
    return ''


def row(units, home):
    """Units that stand side by side: {name: file} and [[name or nothing for a gap, width], ...] in mm, from left to right."""
    if not isinstance(units, list) or not units: raise ModelError('a row has to be a list of names, such as [drawer_unit, sink_unit, oven_unit]')
    files, out = {}, []
    for u in units:
        if type(u) in (int, float) and 0 <= u < 1e5: out.append([None, u]); continue      # 0 at the end beside a corner keeps that corner open
        if isinstance(u, str) and u in cabinets.BOARDS: u = dict(unit=u)
        if isinstance(u, dict):                            # a unit with a size of its own
            name = u.get('unit'); file = find(name, home) if isinstance(name, str) and name not in cabinets.BOARDS else None
            try: out.append(cabinets.unit(u, read(file)['size'] if file else None))
            except cabinets.CabinetError as e: raise ModelError(e) from None
            if name not in cabinets.DRAWN and not (name == 'fridge' and 'with' in out[-1][2]): files[name] = file      # a cabinet is drawn to size and needs no model
            continue
        if not isinstance(u, str): raise ModelError(f'"{u}" in the row is not a name, or a gap in mm')
        files[u] = find(u, home); out.append([u, round(read(files[u])['size'][0])])
    if not any(u[0] for u in out): raise ModelError('a row needs at least one unit')
    return files, out


def used(floors, fine=False):
    """Every model the plan uses, by the name written in it. fine: with its pictures at full size, see unpack."""
    return {n: read(p, fine) for f in floors for i in f.items for n, p in i.files.items()}


def pack(text, t, w):
    """Numbers as the page stores them, less than half the size: the difference to the corner or triangle before, every
    column by itself, low bytes apart from high bytes, deflated. things.js opens them. Nothing is lost, and the order
    stays, because the baked light has one value for each corner."""
    a = np.frombuffer(base64.b64decode(text), np.dtype(t).newbyteorder('<')).reshape(-1, w).astype(np.int64)
    bits = np.dtype(t).itemsize * 8
    d = np.diff(a, axis=0, prepend=np.zeros((1, w), np.int64))
    d = (d + (1 << bits - 1)) % (1 << bits) - (1 << bits - 1)      # the short way round, so it fits the same bits
    d = np.where(d < 0, -2 * d - 1, 2 * d)                         # small differences of both signs become small numbers
    z = zlib.compressobj(9, zlib.DEFLATED, -15, 9)
    raw = b''.join((d[:, k] >> s & 255).astype(np.uint8).tobytes() for k in range(w) for s in range(0, bits, 8))
    return base64.b64encode(z.compress(raw) + z.flush()).decode()


def packed(p):
    few = dict(p, t=len(base64.b64decode(p['idx'])) // (6 if p['n'] < 65536 else 12), pos=dict(p['pos'], d=pack(p['pos']['d'], np.uint16, 3)),
               nor=pack(p['nor'], np.int8, 3), idx=pack(p['idx'], np.uint16 if p['n'] < 65536 else np.uint32, 3))
    if 'uv' in p: few['uv'] = dict(p['uv'], d=pack(p['uv']['d'], np.uint16, 2))
    return few


def script(shapes):
    """The models as JavaScript. A picture that several of them use is written once, and the shapes are packed."""
    pictures = {}
    once = lambda p: {k: f'@picture {pictures.setdefault(v, len(pictures))}@' if k in ('map', 'bump', 'rough') else v for k, v in p.items()}
    text = json.dumps({n: {**q, 'prims': [once(packed(p)) for p in q['prims']]} for n, q in shapes.items()}, separators=(',', ':'))
    return '(p=>(' + re.sub(r'"@picture (\d+)@"', r'p[\1]', text).replace('<', r'\u003c') + '))(' + json.dumps(list(pictures), separators=(',', ':')) + ')'


def mark(floors):
    """A fingerprint of the shapes and colours that block and bounce the light."""
    keep = lambda p: {k: v for k, v in p.items() if k not in ('map', 'bump', 'rough', 'shade')}
    return {n: hashlib.sha256(json.dumps([keep(p) for p in q['prims']], sort_keys=True).encode()).hexdigest()[:16] for n, q in used(floors).items()}


def validate_custom(custom):
    """Check editor meshes before they reach the viewer, Studio or the light bake."""
    def require(ok):
        if not ok:
            raise ModelError('custom_models: invalid embedded mesh or texture. Import the model again.')

    def numbers(values, width, low, high):
        require(isinstance(values, list) and len(values) == width)
        require(all(type(x) in (int, float) and low <= x <= high for x in values))

    def decode(text, limit):
        require(isinstance(text, str) and len(text) <= 4 * ((limit + 2) // 3))
        return base64.b64decode(text, validate=True)

    require(isinstance(custom, dict))
    try:
        for name, asset in custom.items():
            require(isinstance(name, str) and re.fullmatch(r'custom_[a-z0-9_]{1,64}', name) and name not in LIBRARY)
            require(isinstance(asset, dict) and set(asset) == {'size', 'triangles', 'prims'})
            numbers(asset['size'], 3, 1, 100000)
            require(isinstance(asset['prims'], list) and 1 <= len(asset['prims']) <= 512)
            vertices = triangles = texture_bytes = 0
            for p in asset['prims']:
                require(isinstance(p, dict) and set(p) <= set('n c mean r m pos idx nor uv map rough bump two holes'.split()))
                n = p['n']
                require(type(n) is int and 0 < n <= 600000 - vertices)
                vertices += n
                for field, width in [('pos', 3), ('uv', 2)]:
                    if field == 'uv' and field not in p: continue
                    q = p[field]
                    require(isinstance(q, dict) and set(q) == {'lo', 'k', 'd'})
                    numbers(q['lo'], width, -1e8, 1e8)
                    numbers(q['k'], width, 0, 1e8)
                    require(len(decode(q['d'], 2*n*width)) == 2*n*width)
                require(len(decode(p['nor'], 3*n)) == 3*n)
                size = 2 if n < 65536 else 4
                idx = np.frombuffer(decode(p['idx'], 3*size*(MOST-triangles)), dtype=f'<u{size}')
                require(len(idx) and len(idx) % 3 == 0 and idx.max() < n)
                triangles += len(idx) // 3
                require(all(re.fullmatch('#[a-fA-F0-9]{6}', p[k]) for k in ('mean', 'c')))
                numbers([p['r'], p['m'], p.get('holes', .5), p.get('two', 0)], 4, 0, 1)
                for key in ('map', 'rough', 'bump'):
                    if key not in p: continue
                    texture_bytes += len(p[key])
                    require(texture_bytes <= 24 * 1024**2)
                    prefix, data = p[key].split(',', 1)
                    require(prefix in ('data:image/webp;base64', 'data:image/png;base64'))
                    with open_image(io.BytesIO(decode(data, 3 * 1024**2)), most=768**2) as image:
                        image.verify()
            require(type(asset['triangles']) is int and asset['triangles'] == triangles)
    except (KeyError, ValueError, TypeError, AttributeError, OSError, SyntaxError) as e:
        raise ModelError('custom_models: invalid embedded data. Import the model again.') from e

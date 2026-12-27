"""A studio's own models: one folder that every project can take from, on this computer or on the team's server.

    library.json          what is known about each model: its name, group and size, and what the studio notes about it
    models/<id>.glb       the model as it was added, or as it was converted from another format
    pictures/<id>.webp    its small picture, made by the page that showed it first

A .glb is taken as it is, and a .gltf is packed with the files it names. OBJ, STL and PLY are read here (meshes.py). FBX
and USD are converted by Blender, when it is installed (library/convert.py).

A plan names such a model models/<id>.glb. Saving a project copies the file into the project's own folder (see
workspace.borrowed), so the project opens and builds without the library and keeps its model when the library changes.
The id is the name of the file and stays; the name that people see can change.
"""
import base64
import functools
import hashlib
import io
import json
import re
import struct
import subprocess
import tempfile
import math
import threading
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import unquote

from . import meshes, models, workspace

UNITS = dict(millimetres=1, centimetres=10, inches=25.4)     # in mm. What is drawn in metres is recognised by its size
MOST = 24 * 1024 * 1024                                    # bytes of one model, as for a model imported into a single plan
PLAIN = '.glb', '.gltf'                                    # read without help
CONVERTED = '.fbx', '.usd', '.usda', '.usdc', '.usdz'      # through Blender
WAIT = 180                                                 # seconds for Blender to convert one model
SCRIPT = Path(__file__).parent / 'library/convert.py'
ID = r'[a-z0-9][a-z0-9_-]{0,63}'
LOCK = threading.Lock()                                    # one change to library.json at a time
GONE = 'This model is not in the studio library any more.'
NOTED = 'tags', 'supplier', 'price', 'currency', 'licence'  # what a studio notes about a model. None of it changes a plan


class LibraryError(Exception):
    pass


def _listed(folder):
    file = folder / 'library.json'
    if not file.exists():
        return {}
    try:
        found = json.loads(file.read_text(encoding='utf-8'))['models']
        if not isinstance(found, dict) or not all(isinstance(v, dict) for v in found.values()):
            raise ValueError
        return found
    except (OSError, ValueError, KeyError, TypeError):
        raise LibraryError(f'The list of the studio library cannot be read: {file}. Put an earlier copy of it back, or remove it to start a new list.')


def _write(folder, listed):
    folder.mkdir(parents=True, exist_ok=True)
    workspace.put(folder / 'library.json', json.dumps(dict(format=1, models=listed), ensure_ascii=False, indent=1).encode())


def _text(value, most):
    return re.sub(r'[\x00-\x1f\x7f]', ' ', str(value)).strip()[:most].strip()


def blender():
    """The Blender that converts other formats, or None."""
    from . import bake
    try:
        return bake.program('blender', 'BLENDER', *bake.BLENDER)
    except bake.BakeError:
        return None


def formats():
    """The kinds of file that can be added now."""
    return PLAIN + meshes.KINDS + CONVERTED * bool(blender())


def _named(files, uri):
    """A file that a model names, found by its name alone: a browser hands over files without their folders."""
    name = unquote(str(uri)).replace('\\', '/').rsplit('/', 1)[-1].lower()
    return next((content for other, content in files.items() if other.lower() == name), None)


def pack(name, content, files):
    """A .gltf and the files it names, as one .glb."""
    try:
        g = json.loads(content.decode('utf-8-sig'))
        blob = bytearray()

        def take(uri):
            if str(uri).startswith('data:'):
                return base64.b64decode(str(uri).split(',', 1)[1])
            found = _named(files, uri)
            if found is None:
                raise LibraryError(f'{name} needs {unquote(str(uri)).rsplit("/", 1)[-1]}. Choose it together with the model.')
            return found

        def keep(raw):
            if len(blob) + len(raw) > MOST:                # a file can name one buffer a thousand times
                raise LibraryError(f'{name} is larger than {MOST // 1024 ** 2} MB as a .glb. Make its pictures smaller, then add it again.')
            blob.extend(bytes(-len(blob) % 4))
            blob.extend(raw)
            return len(blob) - len(raw)
        starts = [keep(take(b['uri'])) for b in g.get('buffers', [])]
        views = g.setdefault('bufferViews', [])
        for v in views:
            v['byteOffset'], v['buffer'] = v.get('byteOffset', 0) + starts[v['buffer']], 0
        for image in g.get('images', []):
            if 'uri' in image:
                raw = take(image.pop('uri'))
                kind = 'image/png' if raw[:4] == b'\x89PNG' else 'image/webp' if raw[8:12] == b'WEBP' else 'image/jpeg'
                views.append(dict(buffer=0, byteOffset=keep(raw), byteLength=len(raw)))
                image.update(bufferView=len(views) - 1, mimeType=image.get('mimeType', kind))
        g['buffers'] = [dict(byteLength=len(blob))]
    except LibraryError:
        raise
    except Exception:                                      # text that is not a glTF can fail anywhere
        raise LibraryError(f'{name} could not be read as a glTF model.')
    text = json.dumps(g, separators=(',', ':')).encode()
    text += b' ' * (-len(text) % 4)
    blob.extend(bytes(-len(blob) % 4))
    return (b'glTF' + struct.pack('<II', 2, 28 + len(text) + len(blob)) + struct.pack('<I4s', len(text), b'JSON') + text
            + struct.pack('<I4s', len(blob), b'BIN\0') + bytes(blob))


def convert(name, content, files, most=models.MOST):
    """Another format as a .glb, and what to tell about it."""
    kind = Path(name).suffix.lower()
    if kind in meshes.KINDS:
        try:
            mesh = meshes.read(name, content, files)
            for pixels in (2048, 1024, 512):               # smaller pictures, until it fits
                out, notes = meshes.glb(mesh, files, most, pixels)
                if len(out) <= MOST: break
        except meshes.MeshError as error:
            raise LibraryError(f'{name}: {error}.')
        return out, notes
    program = blender()
    if not program:
        raise LibraryError(f'{name}: FBX and USD files are converted with Blender, which is free. Install it from blender.org, then add the file again.')
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        (folder / 'in').mkdir()
        for other, raw in files.items():                   # its pictures, under the names the model uses
            if re.fullmatch(r'[^\\/:*?"<>|\x00-\x1f]{1,120}', other) and not other.startswith('.'):
                (folder / 'in' / other).write_bytes(raw)
        source = folder / 'in' / (Path(name).name if re.fullmatch(r'[\w .()+-]{1,120}', Path(name).name) else 'model' + kind)
        source.write_bytes(content)
        said, pixels = [], 2048
        while True:
            out = folder / f'out{pixels}.glb'
            try:
                done = subprocess.run([program, '-b', '--factory-startup', '--disable-autoexec', '-P', str(SCRIPT), '--', str(source), str(out), str(most), str(pixels)],
                                      stdin=subprocess.DEVNULL, capture_output=True, timeout=WAIT, cwd=folder)
            except subprocess.TimeoutExpired:
                raise LibraryError(f'{name} took Blender longer than {WAIT // 60} minutes to convert. Make it lighter, or export it as .glb.')
            except OSError as error:
                raise LibraryError(f'Blender could not be started ({error.strerror or error}).')
            said = [line.split()[1:] for line in done.stdout.decode('utf-8', 'replace').splitlines() if line.startswith('CONVERT ')]
            wrong = next((' '.join(words[1:]) for words in said if words[:1] == ['error']), None)
            if wrong or ['done'] not in said or not out.is_file():
                raise LibraryError(f'{name}: {wrong or "Blender could not convert it"}.')
            if out.stat().st_size <= MOST or pixels <= 512:
                break
            pixels //= 2                                   # smaller pictures, until it fits
        notes = []
        unit = next((words[1] for words in said if words[0] == 'unit'), 'm')
        if unit != 'm':
            notes.append(f'read as {dict(cm="centimetres", mm="millimetres")[unit]}')
        had, now = next(((int(words[1]), int(words[2])) for words in said if words[0] == 'triangles'), (0, 0))
        if now < had:
            notes.append(f'made lighter, from {had:,} to {now:,} triangles')
        missing = sorted({' '.join(words[1:]) for words in said if words[0] == 'missing'})
        if missing:
            notes.append(f'without {", ".join(missing[:4])}{" and more" * (len(missing) > 4)}: choose the pictures together with the model')
        return out.read_bytes(), notes


def units(entry, notes):
    """The units that a model without any may have been drawn in, when more than one gives a size from 10 cm to 10 m:
    [{unit, longest and width in mm, now}]. now: how it was read. Empty when there is nothing to ask."""
    now = next((unit for unit in UNITS if f'read as {unit}' in notes), None)
    if not now: return []
    ways = [(unit, k / UNITS[now]) for unit, k in UNITS.items()]
    ways = [dict(unit=unit, longest=max(entry['size']) * k, width=entry['size'][0] * k, now=unit == now) for unit, k in ways if 100 <= max(entry['size']) * k <= 10000 or unit == now]
    return ways if len(ways) > 1 and min(way['width'] for way in ways) >= 1 else []


def catalog(folder):
    """{id: name, group, size in mm, triangles, ...} for every model whose file is there. picture: whether it has one."""
    out = {}
    for key, entry in _listed(folder).items():
        size = entry.get('size')
        if (re.fullmatch(ID, key) and isinstance(size, list) and len(size) == 3 and all(type(v) in (int, float) and v > 0 for v in size)
                and isinstance(entry.get('name'), str) and (folder / 'models' / f'{key}.glb').is_file()):
            out[key] = dict(entry, group=str(entry.get('group') or 'Studio'), picture=(folder / 'pictures' / f'{key}.webp').is_file())
    return out


def _kind(name, content):
    kind = Path(name).suffix.lower()
    if kind not in PLAIN + meshes.KINDS + CONVERTED:
        raise LibraryError(f'{name}: the studio library takes GLB, glTF, FBX, OBJ, STL, PLY and USD files. Export the model as one of these.')
    if len(content) > MOST and kind == '.glb':
        raise LibraryError(f'{name} is larger than {MOST // 1024 ** 2} MB. Make it lighter with drafttour/library/shrink.py.')
    return kind


def _mark(kind, content, files):
    """The mark of what was chosen, so that choosing it again finds the model and does not convert it once more. The files
    beside it count: a model that was added without its pictures is converted again when they come with it."""
    mark = hashlib.sha256(content)
    for other in sorted(files, key=str.lower) if kind != '.glb' else ():
        mark.update(other.lower().encode() + hashlib.sha256(files[other]).digest())
    return mark.hexdigest()


def _made(name, kind, content, files, mark):
    """What was chosen as a .glb that the editor reads: the file, notes on how it was converted, where it came from, and its shape."""
    notes, origin = [], {}
    if kind != '.glb':
        content, notes = (pack(name, content, files), []) if kind == '.gltf' else convert(name, content, files)
        origin = {'from': mark, 'source': Path(name).name[:120]}
        if len(content) > MOST:
            raise LibraryError(f'{name} is larger than {MOST // 1024 ** 2} MB as a .glb. Make its pictures smaller, then add it again.')
    try:
        shape = models.unpack(content)
    except models.ModelError as error:
        raise LibraryError(f'{name}: {error}')
    except Exception as error:                             # a damaged file can fail anywhere in the reading
        raise LibraryError(f'{name} could not be read as a model ({type(error).__name__}).')
    return content, notes, origin, shape


def add(folder, name, content, files=None):
    """Take a model into the library: a .glb, or another format with the files it names. Returns its id, what the list
    says about it, and notes on how it was converted. The same file twice is one model."""
    name, files = str(name), files or {}
    kind = _kind(name, content)
    mark = _mark(kind, content, files)
    there = lambda listed, *marks: next((k for k, v in listed.items() if {v.get('sha256'), v.get('from')} & set(marks) and (folder / 'models' / f'{k}.glb').is_file()), None)
    same = there(_listed(folder), mark)
    if same:
        return same, catalog(folder)[same], []
    content, notes, origin, shape = _made(name, kind, content, files, mark)
    with LOCK:
        listed = _listed(folder)
        same = there(listed, hashlib.sha256(content).hexdigest())      # the same model from other files, or added by someone else meanwhile
        if same:
            return same, catalog(folder)[same], notes
        stem = re.sub(r'[^a-z0-9]+', '_', name[:-len(kind)].lower()).strip('_')[:48].strip('_') or 'model'
        key, n = stem, 2
        while key in listed or (folder / 'models' / f'{key}.glb').exists():
            key, n = f'{stem}_{n}', n + 1
        (folder / 'models').mkdir(parents=True, exist_ok=True)
        workspace.put(folder / 'models' / f'{key}.glb', content)
        label = _text(name[:-len(kind)].replace('_', ' ').replace('-', ' '), 80) or 'Model'
        listed[key] = dict(name=label[0].upper() + label[1:], group='Studio', type='box', size=shape['size'], triangles=shape['triangles'],
                           bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), added=date.today().isoformat(), **origin)
        _write(folder, listed)
    return key, catalog(folder)[key], notes


def replace(folder, key, name, content, files=None):
    """Put another file in the place of a model. Its id, its name and what the studio noted about it stay, so plans go
    on naming it. A project that saved the model keeps the copy it has (see renew). Returns what the list says now, and
    notes on how the file was converted."""
    name, files = str(name), files or {}
    kind = _kind(name, content)
    mark = _mark(kind, content, files)
    if key not in _listed(folder) or not file(folder, key):
        raise LibraryError(GONE)
    content, notes, origin, shape = _made(name, kind, content, files, mark)
    with LOCK:
        listed, found = _listed(folder), file(folder, key)
        if key not in listed or not found:
            raise LibraryError(GONE)
        now = hashlib.sha256(content).hexdigest()
        if listed[key].get('sha256') != now:               # the file that is there already changes nothing
            workspace.put(found, content)
            entry = {k: v for k, v in listed[key].items() if k not in ('from', 'source')}
            listed[key] = dict(entry, size=shape['size'], triangles=shape['triangles'], bytes=len(content), sha256=now, changed=date.today().isoformat(), **origin)
            _write(folder, listed)
            (folder / 'pictures' / f'{key}.webp').unlink(missing_ok=True)     # it showed the model that was there before
    return catalog(folder)[key], notes


def resize(folder, key, width):
    """Make a model as wide as it really is, in mm: for a file that was drawn in other units. It keeps its proportions.
    A project that saved the model before keeps the size it has."""
    try:
        width = float(width)
    except (TypeError, ValueError):
        width = 0
    if not 1 <= width <= 100000:
        raise LibraryError('Give the width in mm, between 1 and 100,000.')
    with LOCK:
        listed, found = _listed(folder), file(folder, key)
        if key not in listed or not found:
            raise LibraryError(GONE)
        raw = found.read_bytes()
        k = width / models.unpack(raw)['size'][0]
        size, kind = struct.unpack_from('<I4s', raw, 12)
        g, rest = json.loads(raw[20:20 + size]), raw[20 + size:]
        scene = g['scenes'][g.get('scene', 0)]
        mine = g['nodes'][scene['nodes'][0]] if len(scene['nodes']) == 1 else {}
        if mine.get('name') == 'DraftTour size' and set(mine) == {'name', 'scale', 'children'}:
            mine['scale'] = [v * k for v in mine['scale']]             # sized before: the one node is used again
        else:
            g['nodes'].append(dict(name='DraftTour size', scale=[k, k, k], children=scene['nodes']))
            scene['nodes'] = [len(g['nodes']) - 1]
        text = json.dumps(g, separators=(',', ':')).encode()
        text += b' ' * (-len(text) % 4)
        raw = b'glTF' + struct.pack('<II', 2, 20 + len(text) + len(rest)) + struct.pack('<I4s', len(text), b'JSON') + text + rest
        shape = models.unpack(raw)
        workspace.put(found, raw)
        listed[key].update(size=shape['size'], bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), changed=date.today().isoformat())
        _write(folder, listed)
    return catalog(folder)[key]


def picture(folder, key, content):
    """Keep the small picture that the editor made of a model."""
    if key not in catalog(folder) or len(content) > 2 * 1024 * 1024:
        raise LibraryError('This picture cannot be kept.')
    try:
        with models.open_image(io.BytesIO(content), most=1_000_000) as im:
            small = io.BytesIO()
            im.convert('RGBA').save(small, 'WEBP', quality=86, method=6)
    except (OSError, ValueError) as error:
        raise LibraryError(f'This picture cannot be kept: {error}')
    (folder / 'pictures').mkdir(parents=True, exist_ok=True)
    workspace.put(folder / 'pictures' / f'{key}.webp', small.getvalue())


def _noted(more):
    """What a studio notes about a model, as it is kept: {field: value}. An empty value takes the field away."""
    out = {}
    if not isinstance(more, dict) or set(more) - set(NOTED):
        raise LibraryError('Give the details as tags, supplier, price, currency and licence.')
    if 'tags' in more:
        words = more['tags'] if isinstance(more['tags'], list) else str(more['tags'] or '').split(',')
        tags = []
        for word in words:
            word = _text(word, 30)
            if word and word.lower() not in [t.lower() for t in tags]:
                tags.append(word)
        if len(tags) > 12:
            raise LibraryError('Give 12 tags at most.')
        out['tags'] = tags
    for field, most in ('supplier', 80), ('licence', 200):
        if field in more:
            out[field] = _text(more[field] or '', most)
    if 'price' in more:
        price = more['price']
        if price in ('', None):
            out['price'] = out['currency'] = ''
        else:
            if (type(price) not in (int, float) or not math.isfinite(price) or not 0 <= price <= 99999999.99
                    or Decimal(str(price)).normalize().as_tuple().exponent < -2):
                raise LibraryError('Give the price as a number with up to two decimals, such as 1250 or 89.50.')
            currency = str(more.get('currency') or '').strip().upper()
            if not re.fullmatch('[A-Z]{3}', currency):
                raise LibraryError('Give the currency of the price as three letters, such as USD or MVR.')
            out['price'], out['currency'] = price, currency
    return out


def edit(folder, key, name, group, more=None):
    """Change the name and the group that people see, and with more what the studio notes about the model (NOTED).
    The file and its id stay, so no plan is touched."""
    name, group = _text(name, 80), _text(group, 40) or 'Studio'
    if not name:
        raise LibraryError('Give the model a name.')
    noted = _noted(more) if more is not None else {}
    with LOCK:
        listed = _listed(folder)
        if key not in listed:
            raise LibraryError(GONE)
        listed[key].update(name=name, group=group, **noted)
        listed[key] = {k: v for k, v in listed[key].items() if k not in NOTED or v not in ('', [], None)}
        _write(folder, listed)
    return catalog(folder).get(key)


def remove(folder, key):
    """Take a model out of the library. Projects keep the copy they saved."""
    with LOCK:
        listed = _listed(folder)
        if not re.fullmatch(ID, key) or key not in listed:
            return
        del listed[key]
        _write(folder, listed)
        for file in (folder / 'models' / f'{key}.glb', folder / 'pictures' / f'{key}.webp'):
            file.unlink(missing_ok=True)


def file(folder, key):
    """The .glb of a model that is listed, or None."""
    found = folder / 'models' / f'{key}.glb'
    return found if re.fullmatch(ID, key) and found.is_file() else None


def mesh(folder, key):
    """A model as the editor draws it: the same packed numbers as the models that come inside the page."""
    found = file(folder, key)
    if not found:
        raise LibraryError(GONE)
    s = found.stat()
    return _mesh(found, s.st_mtime_ns, s.st_size)


@functools.lru_cache(16)                                   # the few that are being placed now, not the whole library
def _mesh(found, *_):
    shape = models.unpack(found.read_bytes())
    return json.dumps(dict(shape, prims=[models.packed(p) for p in shape['prims']]), separators=(',', ':')).encode()


@functools.lru_cache(256)
def _hash(found, *_):
    return hashlib.sha256(found.read_bytes()).hexdigest()


def used(folder, projects):
    """Which projects use each model: {id: [(project folder, whether it has the library's version)]}. projects: their
    folders. A plan that names a model and has no copy of its own yet takes the library's when it is saved or built."""
    listed, out = catalog(folder), {}
    for project in projects:
        try:
            text = (project / 'plan.yaml').read_text(encoding='utf-8')
        except (OSError, ValueError):
            continue
        for key in sorted({name[7:-4] for name in re.findall(rf'models/{ID}\.glb', text)} & set(listed)):
            mine, same = project / 'models' / f'{key}.glb', True
            try:
                s = mine.stat()
                same = s.st_size == listed[key].get('bytes') and _hash(mine, s.st_mtime_ns, s.st_size) == listed[key].get('sha256')
            except OSError:
                pass
            out.setdefault(key, []).append((project, same))
    return out


def renew(folder, key, project):
    """Give a project the library's version of a model, in the place of the copy it saved before."""
    found = file(folder, key)
    if not found or key not in catalog(folder):
        raise LibraryError(GONE)
    (project / 'models').mkdir(exist_ok=True)
    workspace.put(project / 'models' / f'{key}.glb', found.read_bytes())

"""A studio's own models: one folder that every project can take from, on this computer or on the team's server.

    library.json          what the furniture list shows for each model: its name, group and size
    models/<id>.glb       the model as it was added
    pictures/<id>.webp    its small picture, made by the editor

A plan names such a model models/<id>.glb. Saving a project copies the file into the project's own folder (see
workspace.borrowed), so the project opens and builds without the library and keeps its model when the library changes.
The id is the name of the file and stays; the name that people see can change.
"""
import functools
import hashlib
import io
import json
import re
import threading
from datetime import date

from . import models, workspace

MOST = 24 * 1024 * 1024                                    # bytes of one model, as for a model imported into a single plan
ID = r'[a-z0-9][a-z0-9_-]{0,63}'
LOCK = threading.Lock()                                    # one change to library.json at a time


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


def catalog(folder):
    """{id: name, group, size in mm, triangles, ...} for every model whose file is there. picture: whether it has one."""
    out = {}
    for key, entry in _listed(folder).items():
        size = entry.get('size')
        if (re.fullmatch(ID, key) and isinstance(size, list) and len(size) == 3 and all(type(v) in (int, float) and v > 0 for v in size)
                and isinstance(entry.get('name'), str) and (folder / 'models' / f'{key}.glb').is_file()):
            out[key] = dict(entry, group=str(entry.get('group') or 'Studio'), picture=(folder / 'pictures' / f'{key}.webp').is_file())
    return out


def add(folder, name, content):
    """Take a .glb into the library. Returns its id and what the list says about it. The same file twice is one model."""
    if not str(name).lower().endswith('.glb'):
        raise LibraryError('The studio library takes .glb files. Export one .glb file with everything inside.')
    if len(content) > MOST:
        raise LibraryError(f'{name} is larger than {MOST // 1024 ** 2} MB. Make it lighter with drafttour/library/shrink.py.')
    try:
        shape = models.unpack(content)
    except models.ModelError as error:
        raise LibraryError(f'{name}: {error}')
    except Exception as error:                             # a damaged file can fail anywhere in the reading
        raise LibraryError(f'{name} could not be read as a .glb model ({type(error).__name__}).')
    mark = hashlib.sha256(content).hexdigest()
    with LOCK:
        listed = _listed(folder)
        same = next((k for k, v in listed.items() if v.get('sha256') == mark and (folder / 'models' / f'{k}.glb').is_file()), None)
        if same:
            return same, catalog(folder)[same]
        stem = re.sub(r'[^a-z0-9]+', '_', str(name)[:-4].lower()).strip('_')[:48].strip('_') or 'model'
        key, n = stem, 2
        while key in listed or (folder / 'models' / f'{key}.glb').exists():
            key, n = f'{stem}_{n}', n + 1
        (folder / 'models').mkdir(parents=True, exist_ok=True)
        workspace.put(folder / 'models' / f'{key}.glb', content)
        label = _text(str(name)[:-4].replace('_', ' ').replace('-', ' '), 80) or 'Model'
        listed[key] = dict(name=label[0].upper() + label[1:], group='Studio', type='box', size=shape['size'], triangles=shape['triangles'],
                           bytes=len(content), sha256=mark, added=date.today().isoformat())
        _write(folder, listed)
    return key, catalog(folder)[key]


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


def edit(folder, key, name, group):
    """Change the name and the group that people see. The file and its id stay, so no plan is touched."""
    name, group = _text(name, 80), _text(group, 40) or 'Studio'
    if not name:
        raise LibraryError('Give the model a name.')
    with LOCK:
        listed = _listed(folder)
        if key not in listed:
            raise LibraryError('This model is not in the studio library any more.')
        listed[key].update(name=name, group=group)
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
        raise LibraryError('This model is not in the studio library any more.')
    s = found.stat()
    return _mesh(found, s.st_mtime_ns, s.st_size)


@functools.lru_cache(16)                                   # the few that are being placed now, not the whole library
def _mesh(found, *_):
    shape = models.unpack(found.read_bytes())
    return json.dumps(dict(shape, prims=[models.packed(p) for p in shape['prims']]), separators=(',', ':')).encode()

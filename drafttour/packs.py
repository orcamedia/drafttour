"""Collections of models that are kept once on this computer, and that a plan only names.

The models of a collection are not in the program's source. The program knows each of them by its size and its SHA-256
(library/collections.json), takes it from the collection's address the first time one is needed, and keeps it in

    <data folder>/collections/<collection>/models/<id>.glb

where every project on this computer finds it. For another place, set DRAFTTOUR_COLLECTIONS. Studio takes what is
missing when it starts. An installed app has the files inside it, in library/, and downloads nothing.

A file is kept and used only if it is exactly the file the program knows, so a changed or broken one is refused. Where a
model cannot be had, a plain box of its size stands in its place, in the tour and in the editor, and the plan says so
(models.find).

    .venv/bin/python -m drafttour.packs                  take what is missing now, for work without a connection later
    .venv/bin/python -m drafttour.packs --into FOLDER    put every model in this folder: how the apps are built with them inside

To never download, set DRAFTTOUR_OFF=download.
"""
import functools
import hashlib
import json
import os
import re
import ssl
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from pathlib import Path

HERE = Path(__file__).parent / 'library'                   # where an installed app has the files, and the source has those of its own
PINS = HERE / 'collections.json'
SECURE = ('https://',)                                     # what an address may start with
WAIT = 20                                                  # seconds for one answer
LOCK = threading.Lock()
TRIED = None                                               # what this run's one try to take the missing models ended with: '' if it worked


class Unreachable(Exception):
    pass


@functools.lru_cache(None)
def known():
    """Every model of a collection: {id: (collection, its name, its address, what is known of the file)}."""
    return {key: (folder, c['name'], c['from'], entry) for folder, c in json.loads(PINS.read_text(encoding='utf-8')).items()
            for key, entry in c['models'].items()}


def folder():
    """Where collections are kept on this computer."""
    from . import places                                   # here, because places needs the plans, and they need this
    chosen = os.environ.get('DRAFTTOUR_COLLECTIONS', '').strip()
    return Path(chosen).expanduser().resolve() if chosen else places.data_folder() / 'collections'


@functools.lru_cache(None)
def _same(path, sha, *_):
    return hashlib.sha256(path.read_bytes()).hexdigest() == sha


def _is(path, entry):
    """Whether this is the file the program knows. It is read once for each time it changes."""
    try:
        s = path.stat()
        return s.st_size == entry['bytes'] and _same(path, entry['sha256'], s.st_mtime_ns, s.st_size)
    except OSError:
        return False


def place(key):
    """Where the model is kept, whether it is there or not."""
    return folder() / known()[key][0] / 'models' / f'{key}.glb'


def file(key):
    """The kept file of a model, if it is on this computer and is the file the program knows."""
    return place(key) if key in known() and _is(place(key), known()[key][3]) else None


def holds(path):
    """Whether this is the kept file of a model of a collection."""
    return path.stem in known() and path == place(path.stem)


def off():
    return 'download' in re.split(r'[,\s]+', os.environ.get('DRAFTTOUR_OFF', '').lower())


@functools.lru_cache(None)
def _trusted():
    """Whose certificates count: those Python knows, and the computer's own list. Python from python.org comes without a list
    on a Mac, and would trust no address at all."""
    context = ssl.create_default_context()
    for listed in ('/etc/ssl/cert.pem', '/etc/ssl/certs/ca-certificates.crt'):
        try:
            context.load_verify_locations(listed)
        except (OSError, ssl.SSLError):
            pass
    return context


def _get(address, most):
    if off():
        raise Unreachable('downloading is switched off with DRAFTTOUR_OFF')
    if not address.startswith(SECURE):
        raise Unreachable(f'{address} is not a secure address')
    try:
        with urllib.request.urlopen(urllib.request.Request(address, headers={'User-Agent': 'DraftTour'}), timeout=WAIT, context=_trusted()) as answer:
            return answer.read(most + 1)
    except urllib.error.HTTPError as error:
        raise Unreachable(f'{address} answers {error.code}')
    except (OSError, HTTPException, ValueError) as error:  # no connection, a wrong name, an answer that stops halfway
        raise Unreachable(f'{getattr(error, "reason", None) or error or type(error).__name__}')


def _put(to, content):
    """Write beside the file first, so that a crash cannot leave half a model."""
    to.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=to.parent, prefix='.taking-')
    try:
        with os.fdopen(handle, 'wb') as out:
            out.write(content)
        os.chmod(name, 0o644)
        os.replace(name, to)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def _near(key, to):
    """A copy of the model that is on this computer already, in another place than the one it has to go to."""
    return next((p for p in (HERE / f'{key}.glb', place(key)) if p != to and _is(p, known()[key][3])), None)


def _take(key, to):
    """One model: from this computer if a copy is here, else from the address of its collection."""
    _, _, address, entry = known()[key]
    near = _near(key, to)
    content = near.read_bytes() if near else _get(f'{address}/models/{key}.glb', entry['bytes'])
    if len(content) != entry['bytes'] or hashlib.sha256(content).hexdigest() != entry['sha256']:
        raise Unreachable(f'{address}/models/{key}.glb is not the file that this version of DraftTour knows')
    _put(to, content)


def lacking():
    """The models of a collection that are not on this computer."""
    return [key for key, found in known().items() if not _is(place(key), found[3]) and not _is(HERE / f'{key}.glb', found[3])]


def _of(keys):
    return f'{len(keys)} models of ' + ' and '.join(sorted({known()[key][1] for key in keys}))


def fetch(into=None, say=lambda line: None):
    """Take every model of a collection that is not on this computer, and say what happens. into: the folder that gets all
    of them side by side, as an app has them. Returns how many it took."""
    into = into and Path(into).resolve()
    to = (lambda key: into / f'{key}.glb') if into else place
    missing = [key for key, found in known().items() if not _is(to(key), found[3])] if into else lacking()
    if not missing:
        return 0
    far = [key for key in missing if not _near(key, to(key))]
    if far and off():
        raise Unreachable('downloading is switched off with DRAFTTOUR_OFF')
    if far:
        say(f'Getting {_of(far)}, once ({sum(known()[key][3]["bytes"] for key in far) / 1e6:.0f} MB). They are kept in {into or folder()}')
    failed = threading.Event()                             # after the first that fails the others are not tried, so no connection costs one wait

    def one(key):
        if not failed.is_set():
            try:
                _take(key, to(key))
            except BaseException:
                failed.set()
                raise
    try:
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(one, missing))
    except OSError as error:
        raise Unreachable(f'cannot write to {into or folder()}: {error.strerror or error}')
    return len(missing)


def prepare():
    """Take everything that is missing, once in each run of the program, and say what happened. Studio runs this beside its
    start, so that it works without a connection later. A model that is asked for meanwhile waits until this is done."""
    global TRIED
    with LOCK:
        if TRIED is None:
            say = lambda line: print(line, file=sys.stderr, flush=True)
            try:
                fetch(say=say)
                TRIED = ''
            except Unreachable as error:
                TRIED = str(error)
                say(f'{_of(lacking())} are not on this computer, and could not be taken: {error}. A plain box stands in for each of them.'
                    + ('' if off() else ' DraftTour tries again when it starts the next time.'))


def ready(key):
    """The kept file of a model. If it is not here, everything that is missing is taken first."""
    if key in known() and not file(key):
        prepare()
    return file(key)


if __name__ == '__main__':
    into = sys.argv[2] if len(sys.argv) == 3 and sys.argv[1] == '--into' else None
    if len(sys.argv) > 1 and not into:
        sys.exit(__doc__)
    try:
        took = fetch(into, print)
    except Unreachable as error:
        sys.exit(f'The models could not be taken: {error}.')
    print(f'{took} models taken.' if took else f'All {len(known())} models of the collections are here already.')

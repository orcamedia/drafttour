"""Collections of models that are kept once on this computer, and that a plan only names.

The models of a collection are not in the program's source. The program knows each of them by its size and its SHA-256
(library/collections.json), takes it from the collection's address the first time one is needed, and keeps it in

    <data folder>/collections/<collection>/models/<id>.glb

where every project on this computer finds it. For another place, set DRAFTTOUR_COLLECTIONS. Studio takes what is
missing when it starts. An installed app has the files inside it, in library/, and downloads nothing.

A file is kept and used only if it is exactly the file the program knows, so a changed or broken one is refused. Where a
model cannot be had, a plain box of its size stands in its place, in the tour and in the editor, and the plan says so
(models.find).

More collections are offered at an address (ASSETS), which lists them in collections.json. One that is downloaded is kept
in the same place, with its own list beside its models:

    <data folder>/collections/<collection>/library.json, models/<id>.glb, pictures/<id>.webp

A plan names such a model collection/id, and nothing is copied into the project. A computer that opens the plan without
the collection takes the models the plan names. The collection's list says the size and SHA-256 of each file, and a model
that was taken once stays that file: a list that describes another one for the same name is refused. For another
address, or a folder that is laid out the same (a shared drive), set DRAFTTOUR_ASSETS.

    .venv/bin/python -m drafttour.packs                  take what is missing now, for work without a connection later
    .venv/bin/python -m drafttour.packs --into FOLDER    put every model in this folder: how the apps are built with them inside
    .venv/bin/python -m drafttour.packs --list           the collections that are offered, and what of them is here
    .venv/bin/python -m drafttour.packs --get NAME       download a whole collection

To never download, set DRAFTTOUR_OFF=download.
"""
import functools
import hashlib
import json
import math
import os
import re
import shutil
import ssl
import sys
import tempfile
import threading
import time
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
ASSETS = 'https://raw.githubusercontent.com/drafttour/drafttour-assets/main'      # where more collections are offered
ID = r'[a-z0-9][a-z0-9_-]{0,63}'
LINK = re.compile(rf'({ID})/({ID})')                       # how a plan names a model of a collection that was downloaded
LIST, PICTURE, MOST = 4 << 20, 2 << 20, 24 << 20           # the most bytes of a list, of a picture and of a model
AGAIN = 60                                                 # seconds before an address that did not help is asked again
SIZE = [600, 600, 600]                                     # the box for a model that nothing is known about
ASKED, MISSED, TAKING = {}, {}, {}                         # what an address offered; what could not be had, and when; what is being downloaded
LINKS = threading.Lock()                                   # one plan at a time takes the models it names
COUNT = threading.Lock()                                   # for what TAKING says


class Unreachable(Exception):
    pass


class Busy(Unreachable):
    """The address is there, and has no time now."""


class Missing(Unreachable):
    """The address answers, and does not have this."""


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


def _beside(address, most):
    """The same from a folder that is laid out as an address is: on this computer, or on a drive that it reaches."""
    file = Path(address)
    if '://' in address or not file.is_absolute():
        raise Unreachable(f'{address} is not a secure address')
    try:
        with open(file, 'rb') as found:
            return found.read(most + 1)
    except (FileNotFoundError, NotADirectoryError):
        raise (Missing if Path(source()).is_dir() else Unreachable)(f'{file} is not there')
    except OSError as error:
        raise Unreachable(f'{file}: {error.strerror or error}')


BUSY, PAUSES = (429, 500, 502, 503, 504), (2, 6)         # answers of a server that is busy, and the seconds before each new try


def _get(address, most):
    if not address.startswith(SECURE):
        return _beside(address, most)
    if off():
        raise Unreachable('downloading is switched off with DRAFTTOUR_OFF')
    pauses = list(PAUSES)
    while True:
        try:
            return _ask(address, most)
        except urllib.error.HTTPError as error:
            if error.code not in BUSY or not pauses: raise (Missing if error.code == 404 else Busy if error.code in BUSY else Unreachable)(f'{address} answers {error.code}')
            time.sleep(pauses.pop(0))
        except (OSError, HTTPException, ValueError) as error:  # no connection, a wrong name, an answer that stops halfway
            raise Unreachable(f'{getattr(error, "reason", None) or error or type(error).__name__}')


def _ask(address, most):
    with urllib.request.urlopen(urllib.request.Request(address, headers={'User-Agent': 'DraftTour'}), timeout=WAIT, context=_trusted()) as answer:
        if not answer.geturl().startswith(SECURE):         # sent on to an address that is not secure
            raise Unreachable(f'{address} sends on to {answer.geturl()}, which is not a secure address')
        return answer.read(most + 1)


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


def insist(into=None, say=lambda line: None):
    """fetch for the command, which builds and tests wait for: a busy server gets minutes. What was taken already stays."""
    for pause in 15, 30, 60, 120:
        try:
            return fetch(into, say)
        except Busy as error:
            say(f'{error}. Trying again in {pause} seconds')
            time.sleep(pause)
    return fetch(into, say)


# ---------- more collections: offered at an address, downloaded when somebody chooses one, and named collection/id in a plan

def source():
    """Where more collections are offered: an address, or a folder that is laid out the same."""
    chosen = os.environ.get('DRAFTTOUR_ASSETS', '').strip()
    return (chosen if '://' in chosen else os.path.expanduser(chosen)).rstrip('/\\') if chosen else ASSETS


def _said(value, most):
    return ' '.join(value.split())[:most] if isinstance(value, str) else ''


def _count(value):
    return value if type(value) is int and 0 <= value < 1 << 40 else 0


@functools.lru_cache(None)
def with_drafttour():
    """The collections whose models every version of DraftTour has, under their plain names."""
    return frozenset(json.loads(PINS.read_text(encoding='utf-8')))


def named(name):
    """(collection, id) when this name in a plan is a model of a collection: collection/id."""
    found = isinstance(name, str) and len(name) < 140 and LINK.fullmatch(name)
    return (found[1], found[2]) if found and found[1] != 'models' else None     # models/<id>.glb is the studio's own library


def offered(again=False):
    """What the address offers: {collection: its name, what it holds, its licence, how many models and bytes}. It is asked
    once in ten minutes."""
    at, now = source(), time.monotonic()
    since, found = ASKED.get(at, (0, None))
    if found is not None and not again and now - since < 600:
        return found
    since, why = MISSED.get(at, (0, ''))
    if why and not again and now - since < AGAIN:
        raise Unreachable(why)
    try:
        try:
            raw = _get(f'{at}/collections.json', LIST)
            read = json.loads(raw) if len(raw) <= LIST else None
            listed = read['collections']
            if read.get('format') != 1 or not isinstance(listed, dict):
                raise ValueError
        except Missing:
            raise Unreachable(f'{at} has no list of collections')
        except (ValueError, KeyError, TypeError, AttributeError):
            raise Unreachable(f'{at}/collections.json is not a list of collections that this version of DraftTour reads')
    except Unreachable as error:
        MISSED[at] = now, str(error)
        raise
    MISSED.pop(at, None)
    found = {key: dict(name=_said(c.get('name'), 80) or key, about=_said(c.get('about'), 200), licence=_said(c.get('licence'), 200), models=_count(c.get('models')), bytes=_count(c.get('bytes')))
             for key, c in listed.items() if isinstance(key, str) and re.fullmatch(ID, key) and key != 'models' and isinstance(c, dict)}
    ASKED[at] = time.monotonic(), found
    return found


@functools.lru_cache(1)
def _lit():
    """The light of the lamps that come with DraftTour, by the checksum of their files."""
    own, pins = (json.loads((HERE / f'{n}.json').read_text(encoding='utf-8')) for n in ('models', 'collections'))
    return {q['sha256']: {k: own[key][k] for k in ('lampWatts', 'lampAt') if k in own[key]} for c in pins.values() for key, q in c['models'].items() if own.get(key, {}).get('lampWatts')}


def _more(m):
    """What a list says of a lamp, and of a sofa with a long seat: its light in watts, how far above its foot the light leaves (mm),
    and the side of that seat, and where a parasol or a pergola stands on the ground, as [x, z, radius] from its middle (mm).
    As in library/models.json. What is not right is left out."""
    if 'lampWatts' not in m: m = m | _lit().get(m['sha256'], {})      # a list from before lamps said this, with a lamp that DraftTour knows itself
    number = lambda key, most: {key: m[key]} if type(m.get(key)) in (int, float) and 0 < m[key] <= most else {}
    lamp = number('lampWatts', 200)
    if lamp and not m.get('hangs'): lamp |= number('lampAt', m['size'][1]) or dict(lampAt=round(m['size'][1] * .6))       # one that stands, and does not say where its bulb is
    posts = m.get('posts')
    right = isinstance(posts, list) and 0 < len(posts) <= 12 and all(isinstance(p, list) and len(p) == 3 and all(type(v) in (int, float) and math.isfinite(v) for v in p) and
                                                                    abs(p[0]) <= m['size'][0] / 2 and abs(p[1]) <= m['size'][2] / 2 and 0 < p[2] <= max(m['size'][0], m['size'][2]) / 2 for p in posts)
    return dict(lamp, **({'posts': posts} if right else {}), **({'long': m['long']} if m.get('long') in ('left', 'right') else {}))


def _checked(raw):
    """The list of a collection as far as DraftTour reads it: {name, about, licence, models: {id: what is known of it}}. A model
    that it could not use is left out."""
    found = json.loads(raw)
    if not isinstance(found, dict) or found.get('format') != 1 or not isinstance(found.get('models'), dict):
        raise ValueError
    listed = {}
    for key, m in found['models'].items():
        size = m.get('size') if isinstance(m, dict) else None
        if (isinstance(key, str) and re.fullmatch(ID, key) and isinstance(size, list) and len(size) == 3 and all(type(v) in (int, float) and 0 < v < 1e5 for v in size)
                and type(m.get('bytes')) is int and 0 < m['bytes'] <= MOST and isinstance(m.get('sha256'), str) and re.fullmatch('[0-9a-f]{64}', m['sha256'])):
            hangs = m.get('hangs')
            listed[key] = dict(name=_said(m.get('name'), 80) or key, group=_said(m.get('group'), 40) or 'Collection', type=_said(m.get('type'), 30) or 'box', size=size,
                               triangles=_count(m.get('triangles')), bytes=m['bytes'], sha256=m['sha256'],
                               **({'hangs': hangs} if hangs == 'ceiling' or type(hangs) in (int, float) and 0 < hangs < 1e4 else {}), **({'rests': True} if m.get('rests') is True else {}), **_more(m))
    return dict(name=_said(found.get('name'), 80), about=_said(found.get('about'), 200), licence=_said(found.get('licence'), 200), models=listed)


@functools.lru_cache(32)
def _described(file, *_):
    try:
        return _checked(file.read_bytes())                 # an OSError goes on to described(), so that only an answer is remembered
    except ValueError:
        return None


def described(collection):
    """What this computer keeps about a collection: {name, about, licence, models: {id: what is known}}. None: it has no list of it."""
    file = folder() / collection / 'library.json'
    try:
        s = file.stat()
        return _described(file, s.st_mtime_ns, s.st_size)
    except OSError:                                        # not there, or another program such as a virus scanner has it open just now
        return None


def title(collection):
    """What a collection is called, as far as this computer knows."""
    return (described(collection) or {}).get('name') or (ASKED.get(source(), (0, None))[1] or {}).get(collection, {}).get('name') or collection


def entry(name):
    """What this computer knows about the model that a plan calls collection/id, or None."""
    found = named(name)
    return ((described(found[0]) or {}).get('models') or {}).get(found[1]) if found else None


def spot(collection, key):
    """Where a model of a collection is kept, whether it is there or not."""
    return folder() / collection / 'models' / f'{key}.glb'


def _there(collection, key, known):
    """Whether the file is there, by its size alone: quick enough for a whole list."""
    try:
        return spot(collection, key).stat().st_size == known['bytes']
    except OSError:
        return False


def _learn(collection):
    """Ask the address for the list of a collection, and keep it. A model that this computer knows stays the file it was."""
    at = f'{source()}/{collection}'
    try:
        raw = _get(f'{at}/library.json', LIST)
    except Missing:
        raise Missing(f'{source()} has no collection "{collection}"')
    try:
        new = _checked(raw) if len(raw) <= LIST else None
        whole = json.loads(raw)
        if not new:
            raise ValueError
    except ValueError:
        raise Unreachable(f'{at}/library.json is not a list of models that this version of DraftTour reads')
    old, file = described(collection), folder() / collection / 'library.json'
    for key, was in (old or {}).get('models', {}).items():
        if key in new['models'] and new['models'][key]['sha256'] != was['sha256']:
            raise Unreachable(f'{at} describes another file for "{key}" than the one this computer took. A model that was published has to stay as it is')
    if old:                                                # a model that the address no longer lists is still known here
        try:
            before = json.loads(file.read_bytes())['models']
            whole['models'] = {**{key: m for key, m in before.items() if key in old['models']}, **whole['models']}
        except (OSError, ValueError, KeyError, TypeError):
            pass
    try:
        _put(file, content := json.dumps(whole, ensure_ascii=False, indent=1).encode())
    except OSError as error:
        raise Unreachable(f'cannot write to {folder()}: {error.strerror or error}')
    return _checked(content)                               # not read again: Windows can keep a new file closed for a moment


def _bring(collection, key, known):
    """One model of a collection, to its place on this computer."""
    to, near = spot(collection, key), HERE / f'{key}.glb'
    if _is(to, known):
        return to
    content = near.read_bytes() if collection in with_drafttour() and _is(near, known) else _get(f'{source()}/{collection}/models/{key}.glb', known['bytes'])
    if len(content) != known['bytes'] or hashlib.sha256(content).hexdigest() != known['sha256']:
        raise Unreachable(f'{source()}/{collection}/models/{key}.glb is not the file that the list of the collection describes')
    try:
        _put(to, content)
    except OSError as error:
        raise Unreachable(f'cannot write to {folder()}: {error.strerror or error}')
    return to


def _reach(collection, some):
    """Take the models of one collection that a plan names and that are not here: {name: its file, or why there is none}."""
    at, now = (source(), collection), time.monotonic()
    since, why = MISSED.get(at, (0, ''))
    if why and now - since < AGAIN:                        # asked a moment ago: a plan without a connection waits once, not for each model
        return {name: why for name, _ in some}
    MISSED.pop(at, None)
    try:
        listed = (described(collection) or {}).get('models', {})
        if not listed or any(key not in listed for _, key in some) and now - ASKED.get(at, (-AGAIN,))[0] >= AGAIN:      # the list may have grown
            listed = _learn(collection)['models']
            ASKED[at] = now,

        def one(pair):
            try:
                return _bring(collection, pair[1], listed[pair[1]]) if pair[1] in listed else 'unknown'
            except Missing:
                return 'unknown'
        with ThreadPoolExecutor(6) as pool:
            return dict(zip((name for name, _ in some), pool.map(one, some)))
    except Missing:
        MISSED[at] = now, 'unknown'
    except Unreachable as error:
        MISSED[at] = now, 'later'
        print(f'{len(some)} {"model" if len(some) == 1 else "models"} of {title(collection)} {"is" if len(some) == 1 else "are"} not on this computer, and could not be taken: {error}. '
              f'A plain box stands in for {"it" if len(some) == 1 else "each of them"}.', file=sys.stderr, flush=True)
    return {name: MISSED[at][1] for name, _ in some}


def gather(names):
    """Where the models are that a plan calls collection/id: {name: its kept file, or why there is none}. What is not on this
    computer is taken first, all of it together. 'later': it could not be reached now. 'unknown': the address does not have it."""
    out, wanted = {}, {}
    for name in dict.fromkeys(names):
        collection, key = named(name)
        known = entry(name)
        if known and _is(spot(collection, key), known):
            out[name] = spot(collection, key)
        else:
            wanted.setdefault(collection, []).append((name, key))
    for collection, some in wanted.items():
        with LINKS:
            out.update(_reach(collection, some))
    return out


def linked(name):
    """The kept file of the model that a plan calls collection/id, taken first if it is not here. Or why there is none."""
    return gather([name])[name]


def _picture(collection, name):
    """A picture of a collection, kept beside its models. One that the address does not have is done without."""
    to = folder() / collection / name
    if to.is_file():
        return
    try:
        content = _get(f'{source()}/{collection}/{name}', PICTURE)
    except Missing:
        return
    if len(content) <= PICTURE and content[:4] == b'RIFF' and content[8:12] == b'WEBP':
        _put(to, content)


def download(collection, state=None):
    """Everything of a collection onto this computer: its list, its models and its pictures. state says how far it is."""
    state = state if state is not None else {}
    state.update(done=0, of=0, error='', over=False)
    try:
        if not re.fullmatch(ID, collection) or collection == 'models':
            raise Unreachable(f'"{collection}" is no name of a collection')
        listed = _learn(collection)['models']
        state.update(of=len(listed))
        failed = threading.Event()                         # after the first that fails the others are not tried

        def one(key):
            if not failed.is_set():
                try:
                    _bring(collection, key, listed[key])
                    _picture(collection, f'pictures/{key}.webp')
                    with COUNT:
                        state['done'] += 1
                except BaseException:
                    failed.set()
                    raise
        _picture(collection, 'preview.webp')
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(one, listed))
    except Unreachable as error:
        state['error'] = str(error)
    except OSError as error:
        state['error'] = f'cannot write to {folder()}: {error.strerror or error}'
    finally:
        state['over'] = True
    return state


def start(collection):
    """Begin to download a collection, beside everything else. While one is on its way, asking again changes nothing."""
    if not re.fullmatch(ID, collection) or collection == 'models' or collection in with_drafttour():
        raise Unreachable(f'"{collection}" is no collection to download')
    with COUNT:
        if TAKING.get(collection, {}).get('over', True):
            TAKING[collection] = dict(done=0, of=0, error='', over=False)
            threading.Thread(target=download, args=(collection, TAKING[collection]), daemon=True).start()


def forget(collection):
    """Take a collection off this computer. A plan that names its models takes them again the next time it is opened."""
    if not re.fullmatch(ID, collection) or collection in with_drafttour():
        raise Unreachable(f'"{collection}" is not a collection that was downloaded')
    if not TAKING.get(collection, {}).get('over', True):
        raise Unreachable(f'{title(collection)} is being downloaded now')
    try:
        shutil.rmtree(folder() / collection)
    except FileNotFoundError:
        pass
    except OSError as error:
        raise Unreachable(f'cannot change {folder()}: {error.strerror or error}')
    TAKING.pop(collection, None)


def _kept():
    """The collections that this computer has a list of."""
    try:
        return sorted(d.name for d in folder().iterdir() if d.is_dir() and re.fullmatch(ID, d.name) and described(d.name))
    except OSError:
        return []


def state(again=False):
    """Every collection, for the Library screen: what the address offers and what this computer has of it."""
    try:
        offer, wrong = offered(again), ''
    except Unreachable as error:
        offer, wrong = {}, str(error)
    out = []
    for collection in [*offer, *(c for c in _kept() if c not in offer)]:
        taking = dict(TAKING[collection]) if collection in TAKING else None      # before the files are counted: when it says over, all of them are there
        listed, o = (described(collection) or {}).get('models', {}), offer.get(collection, {})
        here = [m['bytes'] for key, m in listed.items() if _there(collection, key, m)]
        out.append(dict(id=collection, name=title(collection), about=o.get('about') or (described(collection) or {}).get('about', ''), licence=o.get('licence') or (described(collection) or {}).get('licence', ''),
                        models=max(o.get('models', 0), len(listed)), bytes=o.get('bytes') or sum(m['bytes'] for m in listed.values()), here=len(here), kept=sum(here),
                        comes=collection in with_drafttour(), offered=collection in offer, taking=taking))
    return dict(collections=out, error=wrong, source='' if source() == ASSETS else source())


def about(path):
    """What this computer knows about the model in this file, when it is one of a downloaded collection. Otherwise nothing."""
    home = path.parent.parent
    return entry(f'{home.name}/{path.stem}') or {} if path.parent.name == 'models' and home.parent == folder() else {}


def card(name):
    """What the editor's list of furniture says about the model that a plan calls collection/id. None: nothing is known of it."""
    from .symbols import SYMBOLS
    known = entry(name)
    if not known:
        return None
    collection, key = named(name)
    return dict({f: known[f] for f in ('name', 'group', 'size', 'triangles', 'hangs', 'rests', 'lampWatts', 'lampAt', 'long', 'posts') if f in known}, type=known['type'] if known['type'] in SYMBOLS else 'box',
                style=title(collection), collection=collection, picture=(folder() / collection / 'pictures' / f'{key}.webp').is_file())


def shown():
    """The models of downloaded collections that are on this computer, for the editor's list: {collection/id: its card}."""
    return {f'{collection}/{key}': card(f'{collection}/{key}') for collection in _kept() if collection not in with_drafttour()
            for key, m in (described(collection) or {}).get('models', {}).items() if _there(collection, key, m)}


def preview(collection):
    """The picture of a whole collection: from this computer, or from the address, which is asked once in each run."""
    kept = folder() / collection / 'preview.webp'
    if kept.is_file():
        return kept.read_bytes()
    if collection not in (ASKED.get(source(), (0, None))[1] or {}):       # only of a collection that the address offers
        return None
    at = f'{source()}/{collection}/preview.webp'
    if at not in ASKED:
        try:
            content = _get(at, PICTURE)
            ASKED[at] = content if len(content) <= PICTURE and content[:4] == b'RIFF' and content[8:12] == b'WEBP' else None
        except Missing:
            ASKED[at] = None
        except Unreachable:
            return None                                    # asked again the next time
    return ASKED[at]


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


def _told():
    """The collections as lines for a person."""
    told = state(True)
    rows = [f'{c["id"]:<24}{c["name"]}: {c["models"]} models, {f"""{c["bytes"] / 1e6:.0f} MB""" if c["bytes"] >= 1e6 else f"""{max(1, round(c["bytes"] / 1e3))} KB"""}. '
            + ('Comes with DraftTour.' if c['comes'] else 'All of it is on this computer.' if c['here'] and c['here'] >= c['models'] else
               f'{c["here"]} of them are on this computer.' if c['here'] else 'Not on this computer.') for c in told['collections']]
    return rows + ([f'The list of {source()} could not be read: {told["error"]}.'] if told['error'] else [])


if __name__ == '__main__':
    into = sys.argv[2] if len(sys.argv) == 3 and sys.argv[1] == '--into' else None
    if sys.argv[1:] == ['--list']:
        sys.exit(print('\n'.join(_told()) or 'No collection is offered.'))
    if len(sys.argv) == 3 and sys.argv[1] == '--get':
        print(f'Getting {sys.argv[2]} from {source()}. It is kept in {folder()}')
        done = download(sys.argv[2])
        sys.exit(f'{sys.argv[2]} could not be taken: {done["error"]}.' if done['error'] else print(f'{done["done"]} models of {title(sys.argv[2])} are on this computer.'))
    if len(sys.argv) > 1 and not into:
        sys.exit(__doc__)
    try:
        took = insist(into, lambda line: print(line, flush=True))
    except Unreachable as error:
        sys.exit(f'The models could not be taken: {error}.')
    print(f'{took} models taken.' if took else f'All {len(known())} models of the collections are here already.')

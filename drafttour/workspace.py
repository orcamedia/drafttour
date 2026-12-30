"""The projects folder behind Studio: list projects, start new ones and save plans without losing their comments."""
import base64
import binascii
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import zipfile
import zlib
from datetime import datetime
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageOps

from . import brand, ids, model, models

HOME = Path(__file__).resolve().parent.parent / 'projects'
EXAMPLES = ('_starter', 'lagoon-apartment', 'reef-house')   # shared with the program, so Studio never writes to them
BACKUPS = 20
STAMP = '%Y%m%d-%H%M%S-%f'                                 # the moment in the name of a file in backups/
EMPTY = '''# Every setting is explained in projects/_starter/plan.yaml.
name: Empty room
ceiling: 2700
door_height: 2100

outline: [[0, 0], [6000, 0], [6000, 5000], [0, 5000]]
walls:
  - [0, 0, 6000, 150]
  - [0, 4850, 6000, 5000]
  - [0, 150, 150, 4850]
  - [5850, 150, 6000, 4850]
doors:
  - {at: [2550, 4850, 3450, 5000], swing: up, hinge: left, outside: true}
rooms:
  - {name: Room 1, rects: [[150, 150, 5850, 4850]]}
'''


class Conflict(Exception):
    """plan.yaml was changed by something else since it was opened."""


def version(file):
    return hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() else ''


def is_example(folder):
    return folder.name.startswith('_') or folder.parent.resolve() == HOME and folder.name in EXAMPLES


def put(file, content):
    """Write beside the file first, so that a crash cannot leave half a plan."""
    handle, name = tempfile.mkstemp(dir=file.parent, prefix='.saving-')
    try:
        with os.fdopen(handle, 'wb') as out:
            out.write(content)
        os.chmod(name, file.stat().st_mode & 0o777 if file.exists() else 0o644)
        os.replace(name, file)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


# ---------- the text of a plan
def blocks(text):
    """Split a plan into its opening lines, its settings as [key, comments above, text], and closing comments. None if it is not laid out that way."""
    node = yaml.compose(text, yaml.SafeLoader)
    if not isinstance(node, yaml.MappingNode) or node.flow_style or any(k.start_mark.column for k, _ in node.value):
        return None
    lines = [q + '\n' for q in text.rstrip('\n').split('\n')]
    starts = [k.start_mark.line for k, _ in node.value]
    if not starts or any(b <= a for a, b in zip(starts, starts[1:])):
        return None
    loose = lambda q: not q.strip() or q.startswith('#')
    above, last = [], 0
    for s in starts + [len(lines)]:                        # comments belong to the setting below them
        a = s
        while a > last and loose(lines[a - 1]):
            a -= 1
        above.append(a)
        last = s + 1
    parts = [[k.value, ''.join(lines[a:s]), ''.join(lines[s:b])] for (k, _), a, s, b in zip(node.value, above, starts, above[1:])]
    return ''.join(lines[:above[0]]), parts, ''.join(lines[above[-1]:])


def named(body, was, want):
    """The text of a setting with the ids written into it, when they are all that is new. None if something else changed."""
    marks = []

    def walk(node, a, b):
        if json.dumps(a, default=str) == json.dumps(b, default=str): return True
        flow = getattr(node, 'flow_style', False)
        name = lambda: b['id'] if yaml.safe_load(b['id']) == b['id'] else json.dumps(b['id'])
        if isinstance(a, list) and isinstance(b, dict):    # a straight wall: [left, top, right, bottom]
            if not flow or set(b) != {'at', 'id'} or a != b['at']: return False
            marks.extend([(node.start_mark.index, '{at: '), (node.end_mark.index, f', id: {name()}}}')])
            return True
        if isinstance(a, list) and isinstance(b, list):
            return isinstance(node, yaml.SequenceNode) and len(a) == len(b) == len(node.value) and all(walk(*q) for q in zip(node.value, a, b))
        if not isinstance(a, dict) or not isinstance(b, dict) or not isinstance(node, yaml.MappingNode) or not node.value or set(b) - set(a) - {'id'} or set(a) - set(b):
            return False
        if 'id' not in a and 'id' in b:
            if not isinstance(b['id'], str): return False
            marks.append((node.end_mark.index - 1, f', id: {name()}') if flow else (node.start_mark.index, f'id: {name()}\n' + ' ' * node.start_mark.column))
        return all(k.value in a and walk(v, a[k.value], b[k.value]) for k, v in node.value)

    try:
        if not walk(yaml.compose(body, yaml.SafeLoader).value[0][1], was, want): return None
        for at, words in sorted(marks, reverse=True):
            body = body[:at] + words + body[at:]
        return body if list(yaml.safe_load(body).values()) == [want] else None
    except (yaml.YAMLError, AttributeError, IndexError, TypeError, ValueError):
        return None                                        # such as a name for something in another part of the plan


def merge(old, new):
    """The new plan, with the old text of every setting that did not change, or that only got ids."""
    want = model.read_yaml(new)
    try:
        was = model.read_yaml(old)
        a, b = blocks(old), blocks(new)
        if not a or not b:
            return new
        same = lambda k: json.dumps(was[k], default=str) == json.dumps(want[k], default=str)
        fresh = {k: body for k, _, body in b[1]}
        out, done = [a[0]], set()
        for key, lead, body in a[1]:
            if key in fresh:
                out += [lead, body if same(key) else named(body, was[key], want[key]) or fresh[key]]
                done.add(key)
        for key, _, body in b[1]:
            if key not in done:
                out += ['' if out[-1].endswith('\n\n') else '\n', body]
        out.append(b[2] or a[2])
        text = ''.join(out)
        return text if model.read_yaml(text) == want else new
    except UNREADABLE:
        return new


def rename(text, name):
    line = 'name: ' + json.dumps(name, ensure_ascii=False) + '\n'
    parts = blocks(text)
    if not parts:
        raise ValueError('Expected a plan document.')
    head, rows, tail = parts
    if not any(k == 'name' for k, _, _ in rows):
        rows.insert(0, ['name', '', line])
    return head + ''.join(lead + (line if k == 'name' else body) for k, lead, body in rows) + tail


# ---------- tracing images: files in the project, embedded while the plan is open in a browser
def references(raw):
    floors = raw.get('floors')
    return [p['reference'] for p in [raw, *(floors if isinstance(floors, list) else [])] if isinstance(p, dict) and isinstance(p.get('reference'), dict)]


def picture(image, home):
    """The bytes of a tracing image that is a file in the project, or None."""
    if not isinstance(image, str) or image.startswith('data:'):
        return None
    home = home.resolve()
    file = (home / image).resolve()
    return file.read_bytes() if home in file.parents and file.is_file() and file.stat().st_size <= 16 * 1024 * 1024 else None


def embed(raw, home):
    """Show tracing images in the editor, which cannot read files."""
    for ref in references(raw):
        try:
            content = picture(ref.get('image'), home)
            if content:
                with models.open_image(io.BytesIO(content), 16_000_000) as im:
                    kind = im.format.lower()
                ref['image'] = f'data:image/{kind};base64,' + base64.b64encode(content).decode()
        except (OSError, ValueError):
            pass                                           # the build reports a broken picture


def unembed(text, home, before):
    """Put embedded tracing images back into files. Returns the text and the new files to write."""
    doc, files, links = model.read_yaml(text), {}, {}
    known = {picture(ref.get('image'), home): ref['image'] for ref in references(before)}
    for ref in references(doc):
        found = re.fullmatch(r'data:image/(png|jpeg|webp);base64,(.+)', str(ref.get('image')), re.S)
        if not found:
            continue
        try:
            content = base64.b64decode(found[2], validate=True)
        except binascii.Error:
            continue
        name = known.get(content)
        if not name:
            name = f'source/reference-{hashlib.sha256(content).hexdigest()[:10]}.{found[1]}'
            files[name] = content
        links[ref['image']] = name
        ref['image'] = name
    mark = doc.get('brand') if isinstance(doc.get('brand'), dict) else {}
    content = brand.embedded(str(mark.get('logo') or ''))
    if content:
        name = 'brand/' + brand.file_name(mark['logo'], content)
        files[name], links[mark['logo']], mark['logo'] = content, name, name
    short = text
    for uri, name in links.items():
        short = short.replace(uri, name)
    try:
        if model.read_yaml(short) == doc:
            return short, files
    except (yaml.YAMLError, model.PlanError):
        pass
    return text, {}


# ---------- projects
def save(project, draft, seen, force=False, keep=True):
    """Replace plan.yaml with a checked draft. The earlier file goes into backups/, unless keep is off. Returns the new version and the backup's name."""
    file = project / 'plan.yaml'
    if is_example(project):
        raise ValueError('The examples are not changed. Save this as a new project.')
    if version(file) != seen and not force:
        raise Conflict('The plan was changed outside this window since you opened it.')
    model.parse(model.read_yaml(draft), file, project)
    old = file.read_text(encoding='utf-8') if file.is_file() else ''
    before = None
    try:
        before = model.read_yaml(old)
    except (yaml.YAMLError, model.PlanError):
        pass
    text, files = unembed(draft, project, before if isinstance(before, dict) else {})
    files.update(borrowed(text, project))
    text = merge(old, text) if old else text
    if text == old:
        return version(file), None
    for name, content in files.items():
        (project / name).parent.mkdir(exist_ok=True)
        if not (project / name).is_file():
            put(project / name, content)
    kept = None
    if old and keep:
        kept = back_up(project)
    put(file, text.encode())
    return version(file), kept


def back_up(project):
    """Copy plan.yaml into backups/, named after this moment. Returns the name."""
    folder = project / 'backups'
    folder.mkdir(exist_ok=True)
    kept = f'plan-{datetime.now():{STAMP}}.yaml'
    shutil.copyfile(project / 'plan.yaml', folder / kept)
    for extra in sorted(folder.glob('plan-*.yaml'))[1:-BACKUPS]:       # the first one is the plan as it was before Studio
        extra.unlink()
    return kept


UNREADABLE = (OSError, yaml.YAMLError, model.PlanError, LookupError, TypeError, ValueError, AttributeError, ArithmeticError, RecursionError)      # what a damaged plan can raise. A size can be .inf


def counts(raw):
    """How many of each thing a plan has, on all its floors."""
    levels = raw.get('floors') or [raw]
    return dict(floors=len(levels), **{k: sum(len(level.get(k) or []) for level in levels) for k in ('walls', 'partitions', 'doors', 'windows', 'rooms', 'items')})


def versions(project):
    """The plans in backups/, the newest first: when the plan was like that, a small picture, and how many things it had and has now."""
    try:
        now = model.read_yaml((project / 'plan.yaml').read_text(encoding='utf-8'))
        have = counts(now)
    except UNREADABLE:
        now, have = None, {}
    out = []
    for file in sorted((project / 'backups').glob('plan-*.yaml'), reverse=True):
        try:
            when = datetime.strptime(file.stem, 'plan-' + STAMP).timestamp()
            raw = model.read_yaml(file.read_text(encoding='utf-8'))
            level, had = raw['floors'][0] if raw.get('floors') else raw, counts(raw)
            items = [[round(float(v)) for v in i['at']] for i in (level.get('items') or [])[:400] if len(i['at']) == 4]
            out.append(dict(name=file.name, when=when, same=raw == now, sketch=dict(sketch(raw), items=items), counts={k: [n, have[k]] for k, n in had.items() if k in have and have[k] != n}))
        except UNREADABLE:
            pass                                           # not a plan that could be opened again
    return out


def restore(project, name, seen):
    """Make a plan of backups/ the project's plan again, word for word. The one it replaces goes into backups/ first. Returns the new version."""
    file, old = project / 'plan.yaml', project / 'backups' / name
    if is_example(project):
        raise ValueError('The examples are not changed.')
    if not re.fullmatch(r'plan-\d{8}-\d{6}-\d{6}\.yaml', name) or not old.is_file():
        raise model.PlanError('This version is not in the backups folder any more. Close the list and open it again.')
    if version(file) != seen:
        raise Conflict('The plan was changed outside this window since you opened it. Reload the page, then try again.')
    content = old.read_bytes()                             # before the oldest ones go
    model.parse(model.read_yaml(content.decode('utf-8')), file, project)
    if content != file.read_bytes():
        back_up(project)
        put(file, content)
    return version(file)


def borrowed(text, home):
    """The models a plan takes from the studio's library and the project has no copy of: {name: content}.
    With its own copy a project opens without the library, and keeps its model when the library's changes."""
    out = {}
    for name in set(re.findall(r'models/[a-z0-9][a-z0-9_-]{0,63}\.glb', text)):
        file = models.shared(name)
        if file and not (home and (home / name).is_file()):
            out[name] = file.read_bytes()
    return out


def belongings(doc, home):
    """The pictures and models in the project's folder that a plan names: {name: file}."""
    home, out, left = home.resolve(), {}, [doc]
    while left:
        one = left.pop()
        if isinstance(one, (dict, list)):
            left += one.values() if isinstance(one, dict) else one
        elif isinstance(one, str) and len(one) < 400 and one.lower().endswith(('.glb', '.png', '.jpg', '.jpeg', '.webp')):
            file = (home / one).resolve()
            if home in file.parents and file.is_file() and '..' not in Path(one).parts and not Path(one).is_absolute():
                out[one] = file
    return out


def create(root, name, draft=EMPTY, source=None, taken=lambda folder: False):
    """Start a project folder. source is the project it is a copy of: its pictures, models and realistic light come along. Returns its name."""
    name = re.sub(r'[\x00-\x1f\x7f]', ' ', str(name)).strip()
    if not name or len(name) > 80:
        raise ValueError('Give the project a name of up to 80 characters.')
    text = rename(draft, name)
    slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') or 'project'
    with tempfile.TemporaryDirectory() as empty:           # checked before there is a folder
        model.parse(model.read_yaml(text), Path(empty) / 'plan.yaml', source)
        text, files = unembed(text, Path(empty), {})
    files.update(borrowed(text, source))
    if source:
        files.update({k: file.read_bytes() for k, file in belongings(model.read_yaml(text), source).items()})
        files.update({f'light/{file.name}': file.read_bytes() for file in (source / 'light').glob('light*.js')})      # not used when the plan differs from the one it was made for
        files.update({name: (source / name).read_bytes() for name in (PICTURE, NO_PICTURE) if (source / name).is_file()})
    root.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:
        folder = root / (slug if n == 1 else f'{slug}-{n}')
        if taken(folder.name):
            n += 1
            continue
        try:
            folder.mkdir()
            break
        except FileExistsError:
            n += 1
    for file, content in files.items():
        (folder / file).parent.mkdir(parents=True, exist_ok=True)
        put(folder / file, content)
    put(folder / 'plan.yaml', text.encode())
    return folder.name


# ---------- a project as one file, to send or to keep: a zip with its plan and what the plan uses
ENDING = '.drafttour'
PACKED = 1024 ** 3, 3000                                   # the most bytes in such a file once it is unpacked, and the most files


class Unusable(ValueError):
    """A file that is no project, and why."""


PICTURE, NO_PICTURE = 'drafttour-preview.jpg', 'drafttour-preview.off'      # what the home looks like, for lists of projects and files. The second: its owner wants none
LOOK = 800, 600


def redrawn(content):
    """A picture for PICTURE from what a page or a file of somebody else has. Nothing of it is kept but its pixels."""
    try:
        with Image.open(io.BytesIO(content), formats=('JPEG', 'PNG', 'WEBP')) as image:
            if max(image.size) > 4096:
                raise ValueError('The picture is too large.')
            image = ImageOps.pad(image.convert('RGB'), LOOK, color='#f5f3f0')
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError('This is no picture.') from error
    out = io.BytesIO()
    image.save(out, 'JPEG', quality=84)
    return out.getvalue()


def keep_picture(project, content=None, wanted=True):
    """Keep the picture of a project, or no picture at all when its owner does not want one."""
    if is_example(project):
        return
    if wanted:
        (project / NO_PICTURE).unlink(missing_ok=True)
        if content:
            put(project / PICTURE, redrawn(content))
    else:
        put(project / NO_PICTURE, b'')
        (project / PICTURE).unlink(missing_ok=True)


def drawn(raw):
    """The walls of the lowest floor as such a picture, for a project that was never seen in 3D."""
    plan = sketch(raw)
    image = Image.new('RGB', LOOK, '#f5f3f0')
    pen = ImageDraw.Draw(image)
    xs, ys = zip(*plan['outline'])
    scale = min((LOOK[0] - 120) / (max(xs) - min(xs) or 1), (LOOK[1] - 120) / (max(ys) - min(ys) or 1))
    at = lambda p: ((p[0] - (min(xs) + max(xs)) / 2) * scale + LOOK[0] / 2, (p[1] - (min(ys) + max(ys)) / 2) * scale + LOOK[1] / 2)
    pen.polygon([at(p) for p in plan['outline']], fill='#ffffff')
    for w in plan['walls']:
        if isinstance(w, dict):
            pen.line([at(p) for p in w['path']], fill='#1d1b19', width=max(1, round(w['thick'] * scale)), joint='curve')
        else:
            (a, b), (c, d) = at(w[:2]), at(w[2:])
            pen.rectangle([min(a, c), min(b, d), max(a, c), max(b, d)], fill='#1d1b19')
    out = io.BytesIO()
    image.save(out, 'JPEG', quality=84)
    return out.getvalue()


def pack(project, draft=None, seen=None, plain=False):
    """The project as one file. draft: the plan as it is on screen. seen: its picture now. plain: without one. Backups and the files of a build stay behind."""
    text = draft if draft is not None else (project / 'plan.yaml').read_text(encoding='utf-8')
    out = io.BytesIO()
    with tempfile.TemporaryDirectory() as folder:
        raw = model.read_yaml(text)
        made = Path(folder) / create(Path(folder), str(raw.get('name') or project.name)[:80], text, project)
        if plain or (made / NO_PICTURE).exists():
            for file in (PICTURE, NO_PICTURE): (made / file).unlink(missing_ok=True)
        elif seen or not (made / PICTURE).exists():
            try:
                put(made / PICTURE, redrawn(seen) if seen else drawn(raw))
            except UNREADABLE:
                pass                                       # the file is as good without it
        with zipfile.ZipFile(out, 'w') as z:
            z.writestr('drafttour.json', json.dumps(dict(format=1)))
            for file in sorted(made.rglob('*')):
                if file.is_file():
                    z.write(file, file.relative_to(made).as_posix(), zipfile.ZIP_DEFLATED if file.suffix in ('.yaml', '.js') else zipfile.ZIP_STORED)
    return out.getvalue()


def unpack(content, folder):
    """Write the files of such a file into an empty folder. They come from somebody else, so nothing in it is trusted."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            rows = [r for r in z.infolist() if not r.is_dir()]
            if len(rows) > PACKED[1] or sum(r.file_size for r in rows) > PACKED[0]:
                raise Unusable('It is too large to be a project.')
            if 'plan.yaml' not in {r.filename for r in rows}:
                raise Unusable('There is no plan in it.')
            for row in rows:
                parts = row.filename.split('/')
                if not re.fullmatch(r'[^\\:*?"<>|\x00-\x1f]{1,300}', row.filename) or any(not p or p.startswith('.') for p in parts) or not re.search(r'\.(ya?ml|json|js|glb|png|jpe?g|webp)$', row.filename, re.I):
                    continue                               # nothing that a plan can use
                to = folder.joinpath(*parts)
                to.parent.mkdir(parents=True, exist_ok=True)
                to.write_bytes(z.read(row))
    except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError, UnicodeError) as error:      # damaged, or locked with a password
        raise Unusable('It is damaged, or no DraftTour project.') from error


def receive(name, content, make):
    """Start a project from a project file, or from a plan that was exported as YAML. make(name, text, source) starts it."""
    stem, source = Path(name).stem[:80] or 'Project', None
    try:
        with tempfile.TemporaryDirectory() as folder:
            if name.lower().endswith(ENDING):
                source = Path(folder)
                unpack(content, source)
                content = (source / 'plan.yaml').read_bytes()
            elif not name.lower().endswith(('.yaml', '.yml')):
                raise Unusable(f'Choose a project file ({ENDING}) or a plan (.yaml).')
            raw = model.read_yaml(content.decode('utf-8-sig'))
            if not isinstance(raw, dict):
                raise Unusable('There is no plan in it.')
            if source:
                its = source / PICTURE
                try:
                    if its.is_file(): put(its, redrawn(its.read_bytes()))
                except (ValueError, OSError):
                    its.unlink(missing_ok=True)
            return make(str(raw.get('name') or stem)[:80], content.decode('utf-8-sig'), source)
    except Unusable as error:
        raise Unusable(f'{name}: {error}') from error
    except model.PlanError as error:
        first, _, rest = str(error).partition('\n')         # the first line and some others name a folder that was only there for a moment
        rest = re.sub(r' in \S*' + re.escape(tempfile.gettempdir()) + r'.*', '', rest or first)
        lost = '\nA plan alone has no pictures and models with it. Ask for the project as one file, which has them.' if 'was not found' in rest and not source else ''
        raise Unusable(f'{name}: this plan cannot be opened.\n{rest}{lost}') from error
    except (OSError, UnicodeError, yaml.YAMLError) as error:
        raise Unusable(f'{name}: it could not be read as a plan.') from error


def look(name, content):
    """What a file from somebody else has in it, before it becomes a project: its name, floors, rooms, size and picture."""
    found = {}
    def tell(title, text, source):
        m = model.parse(model.read_yaml(text), Path('plan.yaml'), source)
        levels = getattr(m, 'floors', None) or [m]
        its = source / PICTURE if source else None
        found.update(name=title, floors=len(levels), rooms=sum(len(level.rooms) for level in levels), area=round(sum(level.gross for level in levels)),
                     picture='data:image/jpeg;base64,' + base64.b64encode(its.read_bytes() if its and its.is_file() else drawn(model.read_yaml(text))).decode())
    receive(name, content, tell)
    return found


def sketch(raw):
    """Walls of the lowest floor, as numbers for a small picture."""
    part = raw['floors'][0] if raw.get('floors') else raw
    point = lambda p: [round(float(p[0])), round(float(p[1]))]
    walls = []
    for w in map(ids.wall, part['walls'][:600]):
        if isinstance(w, dict):
            walls.append(dict(path=[point(p) for p in w['path']], thick=float(w.get('thickness') or 150)))
        else:
            walls.append([round(float(v)) for v in w[:4]])
    return dict(outline=[point(p) for p in part['outline']], walls=walls)


def row(home):
    """What the start screen shows of one project."""
    file = home / 'plan.yaml'
    out = dict(folder=home.name, name=home.name, example=is_example(home), changed=0, floors=1, sketch=None, seen=0)
    try:
        out['changed'] = file.stat().st_mtime
        raw = model.read_yaml(file.read_text(encoding='utf-8'))
        out.update(name=str(raw.get('name') or out['name']), floors=len(raw.get('floors') or [1]))
        out['sketch'] = sketch(raw)
        out['seen'] = int((home / PICTURE).stat().st_mtime) if (home / PICTURE).is_file() else 0
    except UNREADABLE:
        pass                                               # still listed: opening it says what is wrong
    return out


def projects(root):
    """What the start screen shows, the last changed first."""
    return sorted((row(file.parent) for file in root.glob('*/plan.yaml')), key=lambda r: -r['changed'])

"""Local editing session. Only a generated tour can be sent to GitHub Pages."""
import base64
import contextlib
import html
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

import yaml

from . import bake, brand, check, chooser, collection, design, dxf, editor, firm, guidelines, jobs, languages, layoutcheck, model, models, output, packs, pdf, pdf_lines, photos, places, render, serve, sizes, team, wallsheets, web, workspace
from .render import pano


class StudioError(Exception):
    pass


class Taken(Exception):
    """Someone else is editing the project."""


def github(path, payload=None):
    command = ['gh', 'api', '--hostname', 'github.com', path]
    if payload is not None:
        command.extend(['--method', 'PUT', '--input', '-'])
    try:
        response = subprocess.run(command, input=json.dumps(payload) if payload else None,
                                  text=True, encoding='utf-8', capture_output=True, timeout=90)
    except FileNotFoundError:
        raise StudioError('Install GitHub CLI and sign in with gh auth login.')
    except subprocess.TimeoutExpired:
        raise StudioError('GitHub timed out. Check your repository before retrying.')
    if response.returncode:
        raise StudioError('GitHub request failed. Check gh auth status, repository write access and Pages settings.')
    return json.loads(response.stdout)


def publish(repo, page, key):
    site = github(f'repos/{repo}/pages')
    source = site.get('source') or {}
    root = source.get('path')
    url = site.get('html_url', '')
    if (site.get('build_type') == 'workflow' or root not in ('/', '/docs') or
            not source.get('branch') or urlsplit(url).scheme != 'https' or not urlsplit(url).hostname):
        raise StudioError('Use a branch-based HTTPS Pages site served from /docs or the repository root.')
    user = github('user')
    login = user['login']
    identity = dict(name=login, email=f"{user['id']}+{login}@users.noreply.github.com")
    path = f'tours/{key}/index.html'
    # No sha is supplied, so the Contents API cannot overwrite an existing file.
    github(f"repos/{repo}/contents{root.rstrip('/')}/{path}", dict(
        message=f'Publish interactive tour {key}', branch=source['branch'],
        author=identity, committer=identity, content=base64.b64encode(page).decode('ascii')))
    return url.rstrip('/') + '/' + path.removesuffix('index.html')


def generate(draft, project, profile=None):
    raw = model.read_yaml(draft)
    if not isinstance(raw, dict):
        raise StudioError('Expected a plan document.')
    m = firm.use(model.parse(raw, Path('draft.yaml'), project), profile or {})
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'tour.html'
        web.write(m, path)
        return path.read_bytes()


def plain(text):
    """An importer message without its command line options."""
    text = text.split('\nLayers in this file')[0]
    for a, b in ((' with --layer "NAME=wall"', ' in the list below'), ('use --layer.', 'change it in the list of layers.'), ('; --units changes it.', ' and change the units here if it is wrong.'),
                 (' Give the unit yourself: --units mm, cm, m, in or ft', ' Choose the drawing units.'), ('are on layers taken for walls:', 'are on layers taken for walls.'),
                 ('so they are written as comments. Join the floors under floors: and take the # away.', 'so add a floor first, then find them under Floors, stairs & lifts.')):
        text = text.replace(a, b)
    return text.split('\n')[0] or 'No walls were found. Choose Wall for the layer that holds them.'


def read_drawing(body):
    """Read every layer of a DXF or DWG with the same importer as build.py --dxf. Nothing is saved in the project."""
    job = json.loads(body)
    kinds, units = job.get('layers') or {}, job.get('units') or None
    if not isinstance(kinds, dict) or set(kinds.values()) - set(dxf.KINDS) or units not in (None, *dxf.UNITS):
        raise StudioError('Choose a listed type for each layer and a listed unit.')
    name = re.sub(r'[\x00-\x1f\x7f/\\]', ' ', str(job['name'])).strip()[:80] or 'Untitled'
    data, page = base64.b64decode(job['data'], validate=True), job.get('page')
    with tempfile.TemporaryDirectory() as folder:
        home = Path(folder)
        file = home / 'drawing.dxf'
        try:
            if page:                                       # a PDF: its lines become a drawing first
                number, clip, scale = int(page['number']), [float(v) for v in page['clip']], float(page['scale'])
                if not 1 <= scale <= 5000 or len(clip) != 4:
                    raise StudioError('Enter a drawing scale from 1:1 to 1:5000.')
                found = pdf_lines.read(data, name + '.pdf', number, clip, scale, kinds)
                kinds = found.kinds
            else:
                file.write_bytes(data)
                found = dxf.read(file, units, kinds)
        except pdf.PdfError as error:
            raise StudioError(str(error))
        except dxf.ImportProblem as error:
            return dict(error=plain(str(error)), layers=getattr(error, 'layers', None) or ([] if page else dxf.all_layers(file, kinds)))
        except (ArithmeticError, LookupError, TypeError, ValueError, AttributeError):
            raise StudioError('This drawing could not be read. Open it in a CAD program, save it again as DXF and retry.')
        dxf.write(found, name, home)
        m = model.load(home / 'plan.yaml')
        doc = model.read_yaml((home / 'plan.yaml').read_text(encoding='utf-8'))
        picture = home / doc['reference']['image']
        doc['reference']['image'] = f'data:image/{picture.suffix[1:]};base64,' + base64.b64encode(picture.read_bytes()).decode()
    ox, oy = found.origin
    # A single floor cannot have stairs. The editor offers these once there is a floor above.
    stairs = [dict(at=[round(v - (oy if i % 2 else ox)) for i, v in enumerate(q.at)], up=q.up, shape=q.shape or 'straight', sure=q.sure, steps=q.n, note=q.note or '',
                   **({'turn': q.turn} if q.turn else {}), **({'winders': True} if getattr(q, 'winders', False) else {}), **({'leave': q.leave} if q.shape == 'spiral' else {}), **({'width': q.width} if q.width else {})) for q in found.stairs if not q.down]
    lifts = [dict(at=[round(v - (oy if i % 2 else ox)) for i, v in enumerate(l.at)], shape='lift', door=l.door, sure=l.sure) for l in found.lifts]
    checks = [plain(w) for w in found.warn]
    if len(stairs) < len(found.stairs):
        checks.append(f'{len(found.stairs) - len(stairs)} staircase(s) lead down, so they belong to the floor below. They were left out.')
    return dict(doc=doc, model=dict(web.data(m, m.floors), start=m.start, **({'found': stairs + lifts} if stairs or lifts else {})), unit=found.unit, layers=dxf.layers(found.raw, {k.lower(): v for k, v in kinds.items()}),
                unknown=len(found.unknown), checks=checks)


PORTS = 28473, 28474, 28475                                 # the address of Studio on this computer, the first that is free
MEASURING = threading.Lock()                               # for Check the layout
KEEP = 600                                                 # seconds: how often a version that autosave replaces goes into backups/
MIME = dict(html='text/html; charset=utf-8', pdf='application/pdf', png='image/png', csv='text/csv; charset=utf-8', dxf='image/vnd.dxf')
def read_page(body):
    """A page of a PDF, or a part of it, as a picture to trace."""
    job = json.loads(body)
    try:
        return pdf.page(base64.b64decode(job['data'], validate=True), int(job.get('page') or 1), job.get('clip') or (0, 0, 1, 1))
    except pdf.PdfError as error:
        raise StudioError(str(error))


FEATURES = 'light', 'render', 'check', 'headset'                             # what can be switched off with DRAFTTOUR_OFF, for example on a shared computer


def switched_off():
    return [f for f in FEATURES if f in re.split(r'[,\s]+', os.environ.get('DRAFTTOUR_OFF', '').lower())]


NO_REPO = 'To publish, start Studio again with --pages-repo OWNER/REPOSITORY.'


def stock(library, job, project=None):
    """Add a model to the studio's library, or change what is there. project: the one whose page asks, if it is one."""
    if not library:
        raise StudioError('This copy of Studio has no library folder.')
    try:
        files = lambda: {str(f['name']): base64.b64decode(f['data'], validate=True) for f in job.get('files') or []}    # what the model names, such as its pictures
        if job['do'] == 'add':
            key, entry, notes = collection.add(library, str(job['name']), base64.b64decode(job['data'], validate=True), files())
            return dict(id=key, entry=entry, notes=notes, units=collection.units(entry, notes))
        key = str(job['id'])
        if job['do'] == 'replace':                         # another file for the same model
            entry, notes = collection.replace(library, key, str(job['name']), base64.b64decode(job['data'], validate=True), files())
            return dict(entry=entry, notes=notes, units=collection.units(entry, notes))
        if job['do'] == 'picture':
            collection.picture(library, key, base64.b64decode(job['data'], validate=True))
        elif job['do'] == 'edit':
            entry = collection.edit(library, key, job['name'], job.get('group', ''), job.get('more'))
            if job.get('width'):                           # as wide as it really is, for a file drawn in other units
                entry = collection.resize(library, key, job['width'])
                mine = project and project / 'models' / f'{key}.glb'
                if mine and mine.is_file() and not workspace.is_example(project):       # the plan that is open shows the new size, so its copy has it too
                    workspace.put(mine, collection.file(library, key).read_bytes())
            return dict(entry=entry)
        elif job['do'] == 'remove':
            mine, kept = project and project / 'models' / f'{key}.glb', collection.file(library, key)
            if mine and job.get('placed') and kept and not mine.is_file():     # this plan uses it: its project keeps a copy first
                if workspace.is_example(project):
                    raise StudioError('This model is placed in this plan, and an example is not changed. Save the plan as a new project first, or delete the pieces.')
                mine.parent.mkdir(exist_ok=True)
                workspace.put(mine, kept.read_bytes())
            collection.remove(library, key)
        else:
            raise StudioError('Unknown library request.')
        return {}
    except collection.LibraryError as error:
        raise StudioError(str(error))
    except OSError as error:
        raise StudioError(f'Cannot write to {short(library)}: {error.strerror or error}.')


class Studio:
    def __init__(self, m, project, repo, firm_folder=None, queue=None, headset=None, library=None):
        if repo is not None and (not re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+', repo) or repo.split('/')[1] in ('.', '..')):
            raise StudioError('Use OWNER/REPOSITORY for the Pages repository.')
        self.lock = threading.Lock()
        self.jobs = queue or jobs.Jobs()
        self.headset = headset or Headset()
        self.off = switched_off()
        self.project, self.repo, self.firm_folder = project, repo, firm_folder
        self.name = project.name                           # in the address. A project in another folder can have a number behind it
        self.library = library                             # the folder of the studio's own models, see collection.py
        self.assistant = os.environ.get("DRAFTTOUR_MODEL", "").strip()
        self.token = secrets.token_urlsafe(32)
        self.page = self.key = self.url = None
        self.around = None                                 # the last 360° tour: its key, its page and where it was published
        self.draft = m if m and m.path.resolve() != (project / 'plan.yaml').resolve() else None   # opened with --draft
        self.seat = team.Seat()
        self.autosaved, self.kept = None, 0                # the version autosave wrote last, and when a version went into backups/
        self.files = []                                    # the names of the last build, all in the output folder
        self.drawing = None                                # chosen on the start screen: (ending, bytes)

    def profile(self):
        """The firm's details as they are now. A broken profile stops a build, so that nothing goes out without its brand."""
        try:
            return firm.load(self.firm_folder) if self.firm_folder else {}
        except ValueError as error:
            raise StudioError(str(error))

    def editor(self, name=''):
        """The editor with the plan as it is on disk now."""
        plan = self.project / 'plan.yaml'
        seen = workspace.version(plan)                     # before reading, so that a later change is noticed
        m = self.draft or model.load(plan, self.project)
        info = dict(picture=not (self.project / workspace.NO_PICTURE).exists(), assistant=bool(self.assistant), token=self.token, repo=self.repo, save=True, version=seen, folder=self.name, example=workspace.is_example(self.project), team=name, page=secrets.token_hex(8) if name else '',
                    off=self.off, photo=render.engine_for() == render.PHOTO, slow=render.slow(), job=self.job() if self.jobs.running() and self.jobs.of(self) else None, headset=self.headset.view(self), draft=bool(self.draft), drawing=self.drawing[0] if self.drawing else None)
        if self.library:
            info['libraryFolder'] = short(self.library)
            info['libraryTakes'] = [kind[1:] for kind in collection.formats()]           # FBX and the like only with Blender
            try:
                shown = 'name', 'group', 'type', 'size', 'triangles', 'picture'      # what the furniture list needs, for a library of any size
                info['library'] = {k: {f: v.get(f) for f in shown} for k, v in collection.catalog(self.library).items()}
            except collection.LibraryError as error:
                info['library'], info['libraryError'] = {}, str(error)
        info['collections'] = packs.shown()                # the models of downloaded collections. A plan only names them: collection/id
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'editor.html'
            try:
                profile = self.profile()
            except StudioError:
                profile = {}                               # the plan can still be edited
            editor.write(firm.use(m, profile), path, info, self.project, profile)
            return path.read_bytes()

    def sit(self, body, page, name):
        """Tell who edits this project. On a team's server each open page asks every few seconds."""
        job, version = json.loads(body), workspace.version(self.project / 'plan.yaml')
        if not page or workspace.is_example(self.project):
            return dict(mine=True, who='', version=version)
        return dict(self.seat.sit(page, name, job.get('version') == version, job.get('take') is True, str(job.get('was') or '')), version=version)

    def save(self, body, page='', name=''):
        job = json.loads(body)
        with self.lock:
            self.take(job['version'], page, name)
            auto, before = job.get('auto') is True, workspace.version(self.project / 'plan.yaml')
            # what a person saved, or another program wrote, is always kept. Of what autosave wrote, one version every few minutes
            keep = not auto or before != self.autosaved or time.monotonic() - self.kept >= KEEP
            try:
                seen, backup = workspace.save(self.project, job['draft'], job['version'], job.get('force') is True, keep)
            except OSError as error:                       # such as a disk that was taken out, or a folder that may only be read
                raise StudioError(f'Cannot write to {short(self.project)}: {error.strerror or error}. Choose Save as to keep your changes in another place.')
            if backup: self.kept = time.monotonic()
            if seen != before or not auto: self.autosaved = seen if auto else None
            self.draft = None
        return dict(version=seen, backup=backup)

    def show(self, body, page='', name=''):
        """The picture of the project that the editor made of it, or whether its owner wants one."""
        job = json.loads(body)
        with self.lock:
            self.take(workspace.version(self.project / 'plan.yaml'), page, name)
            try:
                workspace.keep_picture(self.project, pixels(job.get('picture')), job.get('wanted') is not False)
            except OSError as error:
                raise StudioError(f'Cannot write to {short(self.project)}: {error.strerror or error}.')
            except ValueError as error:
                raise StudioError(str(error))
        return {}

    def take(self, version, page, name):
        """On a team's server only the person who edits the project changes it."""
        if name:
            seat = self.sit(json.dumps(dict(version=version)), page, name)
            if not seat['mine'] and seat['who']:
                raise Taken(f'{seat["who"]} is editing this project now. Choose Save a copy to keep your changes, or take over.')

    def restore(self, body, page='', name=''):
        """Go back to an earlier version of the plan."""
        job = json.loads(body)
        with self.lock:
            self.take(job['version'], page, name)
            seen = workspace.restore(self.project, str(job['name']), job['version'])
            self.draft = self.autosaved = None
        return dict(version=seen)

    def walls(self, body):
        """The walls that the editor has drawn from the 3D model, on sheets with sizes. The draft gives the name, the date and the brand."""
        job = json.loads(body)
        m = firm.use(model.parse(model.read_yaml(job['draft']), Path('draft.yaml'), self.project), self.profile())
        with output.DRAWING:
            return wallsheets.studio(m, job)

    def layout(self, body):
        """How well the draft works: what is tight or in the way, for Check the layout. One at a time, as it takes the whole processor for a moment."""
        job = json.loads(body)
        m = model.parse(model.read_yaml(job['draft']), Path('draft.yaml'), self.project)
        visitors, judge = job.get('visitors'), job.get('judge')
        with MEASURING:
            try:
                return layoutcheck.view(m, [visitors] if isinstance(visitors, str) and visitors else None, {'home': True, 'work': False}.get(judge))
            except layoutcheck.TooLarge as error:
                raise StudioError(str(error))

    def guidelines(self, body):
        """The building guidelines on this computer, and how the draft stands against those it follows. add: the text of a new one, remove: the id of one, copy: the id of one whose file is asked for."""
        job, folder = json.loads(body), self.firm_folder and self.firm_folder.with_name('.guidelines' if self.firm_folder.name.startswith('.') else 'guidelines')
        if folder is None: raise StudioError('Building guidelines need a folder for projects.')
        added = None
        try:
            if job.get('copy') is not None: return guidelines.copy(folder, job['copy'])
            if job.get('add') is not None: added = guidelines.add(folder, str(job['add']))
            if job.get('remove') is not None: guidelines.remove(folder, job['remove'])
        except OSError as error: raise StudioError(f'Cannot write to {short(folder)}: {error.strerror or error}.')
        except ValueError as error: raise StudioError(str(error))
        m = model.parse(model.read_yaml(job['draft']), Path('draft.yaml'), self.project)
        with MEASURING:
            return dict(guidelines.view(m, folder), added=added)

    def stock(self, body):
        return stock(self.library, json.loads(body), self.project)

    def build_files(self, body):
        """Make every file from the saved plan, the same way as build.py."""
        seen = json.loads(body)['version']
        if workspace.is_example(self.project):
            raise StudioError('The examples are not changed. Save this as a new project, then build it.')
        with self.lock:
            plan = self.project / 'plan.yaml'
            if workspace.version(plan) != seen:
                raise workspace.Conflict('The plan was changed outside this window since you opened it. Reload the page, then build again.')
            out = self.project / 'output'
            try:
                made = output.write(firm.use(model.load(plan, self.project), self.profile()), self.project, out, self.project.name, client_packet=True, review=True)
            except output.BuildError as error:
                raise StudioError(str(error))
            except OSError as error:
                raise StudioError(f'Cannot write to {short(out)}: {error.strerror or error}. If one of its files is open in another program, close it and build again.')
            self.files = made.files
            return dict(files=[dict(name=n, size=(out / n).stat().st_size) for n in made.files], folder=short(out), scale=made.scale, baked=made.baked,
                        stale=not made.baked and (self.project / 'light').is_dir(), warnings=made.warnings)

    def built(self, name):
        """One file of the last build, or None. Nothing else in the project can be asked for."""
        return (self.project / 'output' / name).read_bytes() if name in self.files else None

    def add_photo(self, body):
        try:
            return dict(name=photos.add(self.project, base64.b64decode(json.loads(body)['data'], validate=True)))
        except OSError as error:
            raise StudioError(f'Cannot keep the photo in {short(self.project)}: {error.strerror or error}.')
        except ValueError as error:
            raise StudioError(str(error))

    def take_drawing(self):
        with self.lock:
            drawing, self.drawing = self.drawing, None     # once: reloading the page does not import again
        if not drawing:
            raise StudioError('The drawing was already opened.')
        return drawing[1]

    def build(self, draft):
        page = generate(draft, self.project, self.profile())
        with self.lock:
            self.page = page
            self.key = secrets.token_hex(12)
            self.url = None
            return page, self.key

    def allow(self, feature):
        if feature in self.off:
            raise StudioError('This is switched off in this copy of Studio.')

    def light_check(self):
        """What is missing to make light, and what light the saved plan has."""
        m = model.load(self.project / 'plan.yaml', self.project)
        state = bake.light(m, self.project, False, 1)[0]
        return dict(missing=bake.missing(), slow=bake.slow(), light='day' if bake.no_night(m, state) else 'ready' if state else 'old' if (self.project / 'light').is_dir() else 'none')

    def make_light(self, body):
        """Work out the realistic light of the saved plan."""
        self.allow('light')
        job = json.loads(body)
        samples = {'quick': 64, 'normal': 256}[job['quality']]
        if workspace.is_example(self.project):
            raise StudioError('The examples are not changed. Save this as a new project first.')
        with self.lock:
            plan, project = self.project / 'plan.yaml', self.project
            if workspace.version(plan) != job['version']:
                raise workspace.Conflict('The plan was changed outside this window since you opened it. Reload the page, then try again.')
            m = model.load(plan, project)
        if bake.missing():
            raise StudioError(bake.missing())
        return self.begin('light', 'Realistic light', lambda task: dict(light=bake.light(m, project, True, samples, task)[1]), bake.BakeError)

    def room_images(self, body):
        """Render one room, or all of them, of the draft."""
        self.allow('render')
        job = json.loads(body)
        room, kind = job['room'], job['kind']
        if not isinstance(room, str) or kind not in ('still', 'pano', 'both', 'tour'):
            raise StudioError('Choose a room and an image format.')
        by = render.engine_for()                           # Cycles, in Blender or alone, when it is there. It needs more rays for a pixel, and is still the faster one
        width, rays = {'draft': (640, (4, 32)), 'standard': (1280, (16, 128)), 'high': (2048, (48, 256))}[job['quality']]
        samples = rays[by == render.PHOTO]
        if kind == 'tour':
            return self.around_tour(job, {640: 1024, 1280: 2048, 2048: 4096}[width], min(samples, pano.SAMPLES[by]))      # one sees a third of it at a time
        m = model.parse(model.read_yaml(job['draft']), Path('draft.yaml'), self.project)
        rooms, project = [room] if room else [], self.project
        render.check(m, rooms, kind != 'pano', kind != 'still', width, samples)          # an unknown room is refused at once. Where each camera stands is found in the job: it takes a while
        if render.missing():
            raise StudioError(render.missing())

        def work(task):
            with tempfile.TemporaryDirectory() as folder:  # moved at the end, so that nothing half finished stays
                made = Path(folder)
                shots = render.run(m, made, rooms, kind != 'pano', kind != 'still', width, samples, job=task)
                task.data = (made / 'gallery.html').read_bytes()
                if workspace.is_example(project):
                    return dict(count=len(shots))
                kept = project / 'output/renders'
                kept.mkdir(parents=True, exist_ok=True)
                for file in made.iterdir():
                    shutil.copyfile(file, kept / file.name)
                return dict(count=len(shots), folder=short(kept))
        return self.begin('render', f'Pictures · {room or "Every room"}', work, render.RenderError)

    def around_tour(self, job, width, samples):
        """The 360° tour of the draft: every room, and the night as well when the plan has it."""
        m = firm.use(model.parse(model.read_yaml(job['draft']), Path('draft.yaml'), self.project), self.profile() or {})
        project = self.project
        render.check(m, [], False, True, width, samples)
        if render.missing():
            raise StudioError(render.missing())

        def work(task):
            with tempfile.TemporaryDirectory() as folder:
                made = Path(folder) / f"{project.name.strip('_')}-360.html"
                shots = pano.tour(m, made, width, samples, job=task)
                task.data, key = made.read_bytes(), secrets.token_hex(12)
                with self.lock:
                    self.around = dict(key=key, page=task.data, url=None)
                night = bool(m.lighting.get('night'))
                said = dict(count=len(shots) // (2 if night else 1), night=night, tour=key, file=made.name, size=len(task.data))
                if workspace.is_example(project):
                    return said
                kept = project / 'output'
                kept.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(made, kept / made.name)
                with self.lock:                            # offered with the files of the build, until the next one
                    self.files = [*(n for n in self.files if n != made.name), made.name]
                return said | dict(folder=short(kept))
        return self.begin('render', '360° tour', work, render.RenderError)

    def tour(self, body):
        """The tour to check or show: the generated one with this key, or the one of the last build."""
        key = json.loads(body)['key']
        with self.lock:
            if key:
                if key != self.key:
                    raise StudioError('This preview expired. Close this window and generate again.')
                return self.page
            name = next((n for n in self.files if n.endswith('-tour.html')), None)
            try:
                return (self.project / 'output' / name).read_bytes()
            except (OSError, TypeError):
                raise StudioError('The tour is not there any more. Choose Build files again.')

    def check_tour(self, body):
        """Go through every room of a tour in a hidden browser."""
        self.allow('check')
        page, project, kept = self.tour(body), self.project, not json.loads(body)['key']

        def work(task):
            with tempfile.TemporaryDirectory() as folder:
                tour, shots = Path(folder) / 'tour.html', Path(folder) / 'check'
                tour.write_bytes(page)
                found = check.run(tour, shots, task)
                task.data = (shots / 'check.html').read_bytes()
                result = dict(problems=found)
                if kept:                                   # the check of a built tour belongs to its files
                    to = project / 'output/check'
                    to.mkdir(parents=True, exist_ok=True)
                    for old in to.glob('*.png'):
                        old.unlink()
                    for file in shots.iterdir():
                        shutil.copyfile(file, to / file.name)
                    result['folder'] = short(to)
                return result
        return self.begin('check', 'Tour check', work, check.CheckError)

    def show_headset(self, body):
        self.allow('headset')
        try:
            return self.headset.show(self, self.tour(body))
        except serve.ServeError as error:
            raise StudioError(f'{error}.')

    def begin(self, kind, title, work, *known):
        try:
            return self.jobs.start(kind, title, self, work, known).view()
        except jobs.Busy as error:
            raise StudioError(str(error))

    def job(self):
        job = self.jobs.of(self)
        return job.view() if job else {}

    def stop(self):
        job = self.jobs.of(self)
        if job:
            job.cancel()
        return self.job()

    def gallery(self):
        job = self.jobs.of(self)
        if not job or job.kind not in ('render', 'check') or job.state != 'done':
            raise StudioError('There are no new pictures. Start again.')
        return job.data

    def share(self, key):
        if not self.repo:                                  # never guess where a client's plan becomes public
            raise StudioError(NO_REPO)
        with self.lock:
            if self.around and key == self.around['key']:
                self.around['url'] = self.around['url'] or publish(self.repo, self.around['page'], key)
                return self.around['url']
            if not self.key or key != self.key:
                raise StudioError('This preview expired. Close this window and generate again.')
            if not self.url:
                self.url = publish(self.repo, self.page, key)
            return self.url


class Headset:
    """The one tour that other devices in the Wi-Fi can open now."""

    def __init__(self):
        self.lock, self.shown, self.owner = threading.Lock(), None, None

    def show(self, owner, page):
        with self.lock:
            if self.shown and self.shown.ip != serve.address():     # another network since
                self.shown.stop()
                self.shown = None
            if self.shown:                                 # the same address, so the headset only has to reload
                self.shown.body, self.shown.visits = page, 0
            else:
                self.shown = serve.Show(page, range(8443, 8453))
                self.shown.start()
            self.owner = owner
        return self.view(owner)

    def view(self, owner):
        shown = self.shown
        return dict(url=shown.url, visits=shown.visits) if shown and self.owner is owner else {}

    def stop(self, owner=None):
        with self.lock:
            if self.shown and owner in (None, self.owner):
                self.shown.stop()
                self.shown = self.owner = None


SERVER = None                                              # the data folder of a team's server, whose full path means nothing to the team


def short(folder):
    if SERVER and folder.is_relative_to(SERVER):
        return folder.relative_to(SERVER).as_posix() + ' on the server'
    home = Path.home()
    return '~/' + folder.relative_to(home).as_posix() if os.name != 'nt' and folder.is_relative_to(home) else str(folder)


class Door:
    """Who may use the Studio of one person. Every account of a computer can reach its address, so an address alone shows nothing:
    a browser comes in with a link that holds a key, and is known by a cookie from then on. There are new keys each time Studio starts."""

    def __init__(self):
        self.key, self.mark, self.once, self.lock = secrets.token_urlsafe(32), secrets.token_urlsafe(32), set(), threading.Lock()

    def link(self, host, path='/', once=False):
        """once: for a link that goes to another program, where other accounts may be able to see it for a moment. The other one works as long as Studio runs."""
        key = secrets.token_urlsafe(32) if once else self.key
        if once:
            with self.lock: self.once.add(key)
        return f'http://{host}{path}?key={key}'

    def fits(self, key):
        with self.lock:
            if key in self.once:
                self.once.remove(key)
                return True
        return secrets.compare_digest(key.encode(), self.key.encode())

    @staticmethod
    def name(host):                                        # a browser sends the cookies of one Studio to another at the next port too
        return 'drafttour-' + host.rsplit(':', 1)[-1]

    def cookie(self, host):
        return f'{self.name(host)}={self.mark}; Path=/; HttpOnly; SameSite=Lax; Max-Age={team.DAYS * 86400}'

    def knows(self, host, header):
        pairs = (part.strip().partition('=') for part in (header or '').split(';'))
        return any(key == self.name(host) and secrets.compare_digest(value.encode(), self.mark.encode()) for key, _, value in pairs)

    @staticmethod
    def page():
        return brand.studio((Path(__file__).parent / 'editor/closed.html').read_text(encoding='utf-8')).encode()


def pixels(address):
    """The bytes of a picture that a page sends as a data address, or None."""
    if not address:
        return None
    head, _, data = str(address).partition(',')
    if not re.fullmatch(r'data:image/(jpeg|png|webp);base64', head) or len(data) > 8 << 20:
        raise StudioError('This is no picture.')
    try:
        return base64.b64decode(data, validate=True)
    except ValueError:
        raise StudioError('This is no picture.')


class Desk:
    """All projects on a shelf, each with its own Studio session."""

    def __init__(self, shelf, repo, off=(), members=None):
        self.off, self.team = list(off), members             # members: who may come in, if this serves a team
        self.door = None if members else Door()
        self.shelf, self.repo = shelf if isinstance(shelf, places.Shelf) else places.Shelf(shelf), repo
        self.token = members.sign('start screen') if members else secrets.token_urlsafe(32)
        self.shelf.elsewhere = not members                 # nobody reaches other folders of a server
        self.lock = threading.Lock()
        self.open = {}
        self.offered = None                                # a project file that was double-clicked: the start screen asks about it
        self.jobs, self.headset = jobs.Jobs(), Headset()
        models.SHARED = self.shelf.library                  # a plan may name a model of the studio's library before its project has a copy
        Studio(None, self.shelf.own, repo)                           # refuses a wrong repository name at the start

    def studio(self, name, m=None):
        if not name or '/' in name or '\\' in name or name.startswith('.'):
            return None
        with self.lock:
            folder = self.shelf.find(name)
            if not folder:
                return None
            if name not in self.open or m or self.open[name].project != folder:
                self.open[name] = Studio(m, folder, self.repo, self.shelf.firm, self.jobs, self.headset, self.shelf.library)
                self.open[name].name = name
                self.open[name].off += self.off
                if self.team:
                    self.open[name].token = self.page_key(name)
            return self.open[name]

    def page_key(self, name):
        """The token of a project's pages on a team's server. It stays the same, so that open pages can still save after an update."""
        return self.team.sign('project ' + name)

    def holder(self, token):
        with self.lock:
            found = next((s for s in self.open.values() if secrets.compare_digest(s.token, token)), None)
        if found or not self.team:
            return found
        return next((self.studio(r['folder']) for r in self.shelf.rows() if secrets.compare_digest(self.page_key(r['folder']), token)), None)

    def home(self, name=''):
        wrong = ''
        try:
            profile = firm.load(self.shelf.firm)
        except ValueError as error:
            profile, wrong = {}, str(error)
        with self.lock:
            busy = {k: s.seat.holder() for k, s in self.open.items()}
        rows = [dict(r, who=busy.get(r['folder'], '')) | (dict(at=short(Path(r['at']))) if 'at' in r else {}) for r in self.shelf.rows()]
        try:
            models_ = len(collection.catalog(self.shelf.library))
        except collection.LibraryError:
            models_ = None                                 # the Library screen says what is wrong
        data = json.dumps(dict(offered=self.offered.name if self.offered else '', team=name, firm=firm.public(profile), firmError=wrong, token=self.token, projects=rows, folder=short(self.shelf.own), left=len(self.shelf.left()), library=models_)).replace('<', r'\u003c')
        return languages.menu(brand.studio((Path(__file__).parent / 'editor/home.html').read_text(encoding='utf-8'))).replace('/*logo*/', (Path(__file__).parent / 'editor/logo.js').read_text(encoding='utf-8')).replace('/*data*/', data).encode()

    def mine(self):
        """The person's own projects, the last changed first: (what the start screen says of it, its folder)."""
        return [(r, self.shelf.find(r['folder'])) for r in self.shelf.rows() if not r['example'] and not r.get('gone')]

    def uses(self):
        """Which projects use each model of the library: {id: [folder, name, same: whether it has the library's version]}."""
        mine = self.mine()
        names = {folder: r for r, folder in mine}
        found = collection.used(self.shelf.library, [folder for _, folder in mine])
        return {key: [dict(folder=names[folder]['folder'], name=names[folder]['name'], same=same) for folder, same in users] for key, users in found.items()}

    def library_page(self, name=''):
        """The Library screen: every model of the studio, to add, describe, replace and remove."""
        shown = ('name', 'group', 'size', 'triangles', 'bytes', 'added', 'changed', 'source', 'picture') + collection.NOTED
        try:
            listed, uses, wrong = collection.catalog(self.shelf.library), self.uses(), ''
        except collection.LibraryError as error:
            listed, uses, wrong = {}, {}, str(error)
        data = json.dumps(dict(team=name, token=self.token, folder=short(self.shelf.library), collections=short(packs.folder()), takes=[kind[1:] for kind in collection.formats()], error=wrong, uses=uses,
                               models={key: {f: entry[f] for f in shown if f in entry} for key, entry in listed.items()})).replace('<', r'\u003c')
        base = Path(__file__).parent
        page = languages.menu(brand.studio((base / 'editor/library.html').read_text(encoding='utf-8')))
        for mark, text in ('/*three*/', (base / 'vendor/three.min.js').read_text(encoding='utf-8')), ('/*things*/', (base / 'viewer/things.js').read_text(encoding='utf-8')), ('/*units*/', (base / 'editor/units.js').read_text(encoding='utf-8')), ('/*data*/', data):
            page = page.replace(mark, text.replace('</script', r'<\/script'))
        return page.encode()

    def kept(self, job):
        """What the Library screen asks about collections: sets of models that are downloaded once and kept on this computer."""
        try:
            if job['do'] == 'download':
                packs.start(str(job.get('collection', '')))
            elif job['do'] == 'forget':
                packs.forget(str(job.get('collection', '')))
        except packs.Unreachable as error:
            raise StudioError(f'{str(error)[:1].upper()}{str(error)[1:]}.')
        return packs.state(bool(job.get('again')))

    def stock(self, body):
        """What the Library screen asks. No project is open there, so one is named when it is meant."""
        job, library = json.loads(body), self.shelf.library
        if job.get('do') in ('collections', 'download', 'forget'):
            return self.kept(job)
        key = str(job.get('id', ''))
        try:
            if job.get('do') == 'renew':                   # a project takes the library's version in the place of the copy it saved
                wanted = str(job['project'])
                folder = next((folder for r, folder in self.mine() if r['folder'] == wanted), None)
                if not folder or not collection.used(library, [folder]).get(key):
                    raise StudioError('This project does not use the model any more. Reload this page.')
                collection.renew(library, key, folder)
                return dict(uses=self.uses().get(key, []))
            if job.get('do') == 'remove':                  # a plan that names it and has no copy yet keeps one first
                for folder, _ in collection.used(library, [folder for _, folder in self.mine()]).get(key, []):
                    if not (folder / 'models' / f'{key}.glb').is_file():
                        collection.renew(library, key, folder)
        except collection.LibraryError as error:
            raise StudioError(str(error))
        except OSError as error:
            raise StudioError(f'Cannot write to a project: {error.strerror or error}.')
        result = stock(library, job)
        if job.get('do') == 'replace' or job.get('do') == 'edit' and job.get('width'):       # the copies in projects are now another version
            result['uses'] = self.uses().get(key, [])
        return result

    def new(self, body):
        job = json.loads(body)
        drawing = None
        if job.get('drawing'):
            ending = Path(str(job['drawing']['name'])).suffix.lower()
            if ending not in ('.dxf', '.dwg', '.pdf', '.png', '.jpg', '.jpeg', '.webp'):
                raise StudioError('Choose a DXF, DWG, PDF, PNG, JPEG or WebP drawing.')
            drawing = ending, base64.b64decode(job['drawing']['data'], validate=True)
        folder = self.create(job['name'])
        self.studio(folder).drawing = drawing
        return dict(folder=folder)

    def copy(self, body, project):
        job = json.loads(body)
        return dict(folder=self.create(job['name'], job['draft'], project))

    def saved(self, body):
        """A project of the start screen: its folder and its plan as it was saved last."""
        folder = self.shelf.find(str(body.get('folder', '')))
        if not folder:
            raise StudioError('This project is not there any more. Reload this page.')
        try:
            return folder, (folder / 'plan.yaml').read_text(encoding='utf-8')
        except (OSError, UnicodeError):
            raise StudioError(f'Cannot read {short(folder)}.')

    def duplicate(self, body):
        """A copy of a project, from the start screen."""
        job = json.loads(body)
        folder, text = self.saved(job)
        return dict(folder=self.create(job['name'], text, folder))

    def packed(self, body, project=None):
        """A project as one file: the saved one, or what is on screen in the editor."""
        job = json.loads(body)
        folder, text = (project, job['draft']) if project else self.saved(job)
        try:
            return workspace.pack(folder, text, pixels(job.get('picture')) if project else None, job.get('plain') is True)
        except OSError as error:
            raise StudioError(f'Cannot read the files of this project: {error.strerror or error}.')

    def listen(self, line, close):
        """What the Mac or Windows app says on Studio's input: files the person opened with it, and the end of the app."""
        for said in iter(line, b''):
            word, _, path = said.decode('utf-8', 'replace').rstrip('\r\n').partition(' ')
            if word == 'Open':
                self.offered = Path(path) if Path(path).is_absolute() else None
                print('Offered', flush=True)               # the app shows the start screen now
        close()

    def offer(self, body):
        """The start screen asks what is in that file, opens it, or leaves it."""
        job, file = json.loads(body), self.offered
        if job.get('do') == 'drop':
            self.offered = None
            return {}
        if not file:
            raise StudioError('Open the file again.')
        try:
            if file.stat().st_size > 200 * 1024 * 1024:
                raise StudioError('Choose a file smaller than 200 MB.')
            content = file.read_bytes()
        except OSError as error:
            raise StudioError(f'Cannot read {short(file)}: {error.strerror or error}.')
        if job.get('do') != 'open':
            return self.look(file.name, content)
        made = self.receive(file.name, content)
        self.offered = None
        return made

    def look(self, name, content):
        """What is in a file, before it becomes a project."""
        try:
            return workspace.look(name, content)
        except workspace.Unusable as error:
            raise StudioError(str(error))

    def receive(self, name, content):
        try:
            return dict(folder=workspace.receive(name, content, self.create))
        except workspace.Unusable as error:
            raise StudioError(str(error))

    def link(self, body):
        """Open a project that is in another folder of this computer, and stays there."""
        if self.team:
            raise StudioError('On a server, projects are opened from a project file.')
        job = json.loads(body)
        try:
            if job.get('drop'):
                with self.lock: self.shelf.unlink(str(job['drop']))
                return {}
            chosen = str(job['path']).strip() if job.get('path') else chooser.folder('Choose the folder of a DraftTour project')
            if not chosen:
                return {}
            with self.lock: return dict(folder=self.shelf.link(chosen))
        except chooser.NoWindow as error:
            raise StudioError(str(error))
        except ValueError as error:
            raise StudioError(str(error))
        except OSError as error:
            raise StudioError(f'Cannot open this folder: {error.strerror or error}.')

    def create(self, name, *draft):
        try:
            return self.shelf.create(name, *draft)
        except ValueError as error:
            raise StudioError(str(error))
        except OSError as error:
            raise StudioError(f'Cannot write to {short(self.shelf.own)}: {error.strerror}.')

    def save_firm(self, body):
        with self.lock:
            try:
                firm.save(self.shelf.firm, json.loads(body))
            except OSError as error:
                raise StudioError(f'Cannot write to {short(self.shelf.firm)}: {error.strerror or error}.')
            except ValueError as error:
                raise StudioError(str(error))
        return {}

    def bring(self):
        """Move projects out of the program's folder. Windows that have one open go on working."""
        moved = 0
        if self.jobs.running():
            raise StudioError('Studio is busy with “' + self.jobs.job.title + '”. Wait until it is ready.')
        with self.lock, contextlib.ExitStack() as held:
            for s in self.open.values(): held.enter_context(s.lock)       # to another disk it is a copy: a plan saved meanwhile would be lost with the original
            try:
                for old, new in self.shelf.bring():
                    moved += 1
                    session = self.open.get(old.name)
                    if session and session.project == old:
                        del self.open[old.name]
                        session.project, session.name = new, new.name
                        self.open[new.name] = session
            except OSError as error:
                raise StudioError(f'{moved} moved. The next one could not be: {error.strerror}. It is still in its old place.')
        return dict(moved=moved)


PLACE = r'/(p/[^/?\\\x00-\x20]+/)?'                         # the start screen, or a project


class Handler(BaseHTTPRequestHandler):
    timeout = 120                                          # seconds without a byte from the browser

    def log_message(self, form, *args):
        super().log_message('%s', re.sub(r'([?&]key=)[\w-]+', r'\1***', form % args))     # a log can be shown to others

    def respond(self, status, body, mime='text/plain; charset=utf-8', key=None, more=()):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'same-origin' if self.server.desk.team else 'no-referrer')   # neither tells other websites anything. The forms to sign in and out need the first
        for name, value in more:
            self.send_header(name, value)
        if key:
            self.send_header('X-Tour', key)
        self.end_headers()
        self.wfile.write(body)

    def own_page(self):
        """Does this request come from a page of this server? Other websites cannot set these headers."""
        if not self.server.desk.team:
            return self.headers.get('Host') == self.server.host and self.headers.get('Origin') == 'http://' + self.server.host
        origin = urlsplit(self.headers.get('Origin') or '')   # a team's server can have any name, also behind a proxy
        return origin.scheme in ('http', 'https') and bool(origin.netloc) and origin.netloc == self.headers.get('Host')

    def sign(self, team_):
        """Sign in or out."""
        length = int(self.headers.get('Content-Length') or 0)
        if not self.own_page() or not 0 <= length <= 4096:
            return self.respond(403, b'Open the sign-in page again.')
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode('utf-8', 'replace')).items()}
        if self.path == '/logout':
            return self.respond(303, b'', more=[('Location', '/'), ('Set-Cookie', f'{team.COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0')])
        to = form.get('to', '/')
        to = to if re.fullmatch(PLACE, to) else '/'
        name = team.person(form.get('name', ''))
        try:
            wrong = '' if name and team_.enter(form.get('password', '')) else 'This password is not right.' if name else 'Enter your name.'
        except team.TeamError as error:
            wrong = str(error)
        if wrong:
            return self.respond(401, team_.page(to, wrong, name), 'text/html; charset=utf-8')
        self.respond(303, b'', more=[('Location', to), ('Set-Cookie', team_.cookie(name, self.headers['Origin'].startswith('https:')))])

    def do_GET(self):
        desk, page, name = self.server.desk, 'text/html; charset=utf-8', ''
        words = re.fullmatch(r'/languages/([A-Za-z-]{2,8})\.json', self.path)
        words = words and words[1] in languages.CODES and (200, json.dumps(languages.studio(words[1]), ensure_ascii=False).encode(), 'application/json')
        if self.server.desk.team:
            if words:                                      # the page to sign in needs them too
                return self.respond(*words)
            if self.path == '/health':
                return self.respond(200, b'ok')
            name = self.server.desk.team.who(self.headers.get('Cookie'))
            if not name:
                return self.respond(401, self.server.desk.team.page(self.path), page)
        elif self.headers.get('Host') != self.server.host:
            return self.respond(404, b'Not found')
        else:
            path, _, query = self.path.partition('?')
            known, key = desk.door.knows(self.server.host, self.headers.get('Cookie')), parse_qs(query).get('key', [''])[0]
            if key and (desk.door.fits(key) or known):     # without the key in the address from here on
                return self.respond(303, b'', more=[('Location', path if re.fullmatch(PLACE, path) else '/'), ('Set-Cookie', desk.door.cookie(self.server.host))])
            if not known:
                return self.respond(403, desk.door.page(), page)
        if words:
            return self.respond(*words)
        if self.path == '/':
            return self.respond(200, desk.home(name), page)
        if self.path == '/library/':
            return self.respond(200, desk.library_page(name), page)
        found = re.fullmatch(r'/preview/([^/?]+)\.jpg(?:\?\d+)?', self.path)
        if found:                                          # the picture of a project, for the start screen
            folder = desk.shelf.find(unquote(found[1]))
            try:
                return self.respond(200, (folder / workspace.PICTURE).read_bytes(), 'image/jpeg') if folder else self.respond(404, b'Not found')
            except OSError:
                return self.respond(404, b'Not found')
        found = re.fullmatch(rf'/library/({collection.ID})\.(json|webp)', self.path)
        if found:                                          # a model of the studio's library as the editor draws it, or its small picture
            try:
                if found[2] == 'json':
                    return self.respond(200, collection.mesh(desk.shelf.library, found[1]), 'application/json')
                return self.respond(200, (desk.shelf.library / 'pictures' / f'{found[1]}.webp').read_bytes(), 'image/webp')
            except (OSError, collection.LibraryError, models.ModelError):
                return self.respond(404, b'This model is not in the studio library any more.')
        found = re.fullmatch(rf'/collections/({packs.ID})(?:/({packs.ID})\.(json|webp)|\.webp)', self.path)
        if found:                                          # a model of a downloaded collection as the editor draws it, its picture, or the picture of the collection
            try:
                if not found[2]:
                    picture = packs.preview(found[1])
                    return self.respond(200, picture, 'image/webp') if picture else self.respond(404, b'This collection has no picture.')
                if found[3] == 'webp':
                    return self.respond(200, (packs.folder() / found[1] / 'pictures' / f'{found[2]}.webp').read_bytes(), 'image/webp')
                if packs.named(f'{found[1]}/{found[2]}') and isinstance(packs.linked(f'{found[1]}/{found[2]}'), Path):
                    return self.respond(200, collection.mesh(packs.folder() / found[1], found[2]), 'application/json')
            except (OSError, collection.LibraryError, models.ModelError):
                pass
            return self.respond(404, b'This model is not on this computer.')
        found = re.fullmatch(r'/p/([^/?]+)/(?:(output|photo)/([^/?]+))?', self.path)
        studio = desk.studio(unquote(found[1])) if found else None
        if not studio:
            return self.respond(404, b'Not found')
        if found[2] == 'photo':                            # small, and only a picture that is inside the project
            try:
                return self.respond(200, photos.shrink(photos.find(unquote(found[3]), studio.project), 360), 'image/jpeg')
            except (OSError, ValueError):
                return self.respond(404, b'Not found')
        if found[2]:
            name = unquote(found[3])
            try:
                content = studio.built(name)
            except OSError:
                content = None
            if content is None:
                return self.respond(404, b'This file is not there any more. Choose Build files in Studio again.')
            return self.respond(200, content, MIME.get(name.rsplit('.', 1)[-1], 'application/octet-stream'))
        try:
            self.respond(200, studio.editor(name), page)
        except (OSError, ValueError, yaml.YAMLError, model.PlanError, models.ModelError) as error:
            self.respond(400, ('<!DOCTYPE html><meta charset="utf-8"><title>DraftTour</title><body style="font:16px/1.5 sans-serif;max-width:46em;margin:3em auto;padding:0 1em">'
                               f'<h1>This plan cannot be opened</h1><pre style="white-space:pre-wrap">{html.escape(str(error))}</pre><p>Correct plan.yaml in the project folder and reload. '
                               'Earlier versions saved by Studio are in its backups folder.</p><p><a href="/">Projects</a></p>').encode(), page)

    def do_POST(self):
        name = ''
        if self.server.desk.team:
            if self.path in ('/login', '/logout'):
                return self.sign(self.server.desk.team)
            name = self.server.desk.team.who(self.headers.get('Cookie'))
            if not name:
                return self.respond(403, b'You were signed out. Open this address in another tab and sign in, then try again here.')
        elif not self.server.desk.door.knows(self.server.host, self.headers.get('Cookie')):
            length = self.headers.get('Content-Length') or ''
            if length.isdecimal(): self.rfile.read(min(int(length), 1 << 20))      # Windows drops an answer to a request that was not read
            return self.respond(403, b'Reopen the editor from your local Studio session.')
        desk, token = self.server.desk, (self.headers.get('X-Studio') or '').encode('ascii', 'replace').decode()
        start = secrets.compare_digest(token, desk.token)   # the start screen and the Library screen: they start projects and keep the library
        studio = desk.holder(token)
        if not self.own_page() or not (start or studio):
            return self.respond(403, b'This page is out of date. Choose Export YAML to keep your changes, then reload it.' if name else b'Reopen the editor from your local Studio session.')
        if self.path not in (('/new', '/bring', '/firm', '/library', '/duplicate', '/pack', '/open', '/open-file', '/look-file', '/offered') if start else ('/pack', '/picture', '/generate', '/publish', '/render', '/import', '/page', '/sizes', '/design', '/save', '/layout', '/guidelines', '/walls', '/versions', '/restore', '/copy', '/drawing', '/build', '/photo', '/light', '/light-check', '/job', '/stop', '/gallery', '/check', '/headset', '/headset-state', '/headset-stop', '/seat', '/seat-leave', '/library')):
            return self.respond(404, b'Not found')
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length <= (64 if self.path == '/publish' else 200 * 1024 * 1024 if self.path in ('/open-file', '/look-file') else 48 * 1024 * 1024):
                return self.respond(413, b'Empty or oversized request.')
            if self.path == '/design' and (not studio.assistant or length > 65536):
                return self.respond(400, b'Enable a model in Studio and use a shorter request.')
            if self.path in ('/open-file', '/look-file'):
                return self.respond(200, json.dumps((desk.receive if self.path == '/open-file' else desk.look)(unquote(self.headers.get('X-Name') or '')[:200], self.rfile.read(length))).encode(), 'application/json')
            body = self.rfile.read(length).decode('utf-8')
            if self.path == '/offered':
                return self.respond(200, json.dumps(desk.offer(body)).encode(), 'application/json')
            if self.path in ('/duplicate', '/open'):
                return self.respond(200, json.dumps(desk.duplicate(body) if self.path == '/duplicate' else desk.link(body)).encode(), 'application/json')
            if self.path == '/pack':
                return self.respond(200, desk.packed(body, None if start else studio.project), 'application/zip')
            if self.path == '/design':
                try:
                    edits = design.suggest(body, studio.assistant)
                    return self.respond(200, json.dumps(edits, allow_nan=False).encode(), 'application/json')
                except (OSError, HTTPException, ValueError, TypeError, KeyError, IndexError):
                    return self.respond(400, b'Check your Ollama model or turn off Ollama to use offline commands.')
            if self.path in ('/new', '/copy', '/save', '/bring', '/firm'):
                result = desk.bring() if self.path == '/bring' else desk.save_firm(body) if self.path == '/firm' else desk.new(body) if start else desk.copy(body, studio.project) if self.path == '/copy' else studio.save(body, self.headers.get('X-Page') or '', name)
                return self.respond(200, json.dumps(result).encode(), 'application/json')
            if self.path == '/walls':
                return self.respond(200, json.dumps(studio.walls(body)).encode(), 'application/json')
            if self.path == '/guidelines':
                return self.respond(200, json.dumps(studio.guidelines(body), allow_nan=False).encode(), 'application/json')
            if self.path == '/layout':
                return self.respond(200, json.dumps(studio.layout(body), allow_nan=False).encode(), 'application/json')
            if self.path in ('/versions', '/restore'):
                result = dict(versions=workspace.versions(studio.project)) if self.path == '/versions' else studio.restore(body, self.headers.get('X-Page') or '', name)
                return self.respond(200, json.dumps(result).encode(), 'application/json')
            if self.path == '/picture':
                return self.respond(200, json.dumps(studio.show(body, self.headers.get('X-Page') or '', name)).encode(), 'application/json')
            if self.path in ('/seat', '/seat-leave'):
                seat = self.headers.get('X-Page') or ''
                result = studio.sit(body, seat, name) if self.path == '/seat' else studio.seat.leave(seat) or {}
                return self.respond(200, json.dumps(result).encode(), 'application/json')
            if self.path == '/photo':
                return self.respond(200, json.dumps(studio.add_photo(body)).encode(), 'application/json')
            if self.path == '/library':
                return self.respond(200, json.dumps(desk.stock(body) if start else studio.stock(body)).encode(), 'application/json')
            if self.path == '/build':
                return self.respond(200, json.dumps(studio.build_files(body)).encode(), 'application/json')
            if self.path == '/drawing':
                return self.respond(200, studio.take_drawing(), 'application/octet-stream')
            if self.path == '/render':
                return self.respond(200, json.dumps(studio.room_images(body)).encode(), 'application/json')
            if self.path == '/gallery':
                return self.respond(200, studio.gallery(), 'text/html; charset=utf-8')
            if self.path in ('/check', '/headset', '/headset-state', '/headset-stop'):
                if self.path == '/headset-stop':
                    studio.headset.stop(studio)
                result = studio.check_tour(body) if self.path == '/check' else studio.show_headset(body) if self.path == '/headset' else studio.headset.view(studio)
                return self.respond(200, json.dumps(result).encode(), 'application/json')
            if self.path in ('/light', '/light-check', '/job', '/stop'):
                result = studio.make_light(body) if self.path == '/light' else studio.light_check() if self.path == '/light-check' else studio.job() if self.path == '/job' else studio.stop()
                return self.respond(200, json.dumps(result).encode(), 'application/json')
            if self.path == '/import':
                return self.respond(200, json.dumps(read_drawing(body), default=str, allow_nan=False).encode(), 'application/json')
            if self.path == '/page':
                return self.respond(200, json.dumps(read_page(body)).encode(), 'application/json')
            if self.path == '/sizes':
                try:
                    return self.respond(200, json.dumps(sizes.read(body)).encode(), 'application/json')
                except sizes.SizesError as error:
                    return self.respond(400, str(error).encode())
            if self.path == '/generate':
                if self.headers.get('X-Client-Packet') == '1':
                    from .packet import studio_page
                    m = firm.use(model.parse(model.read_yaml(body), Path('draft.yaml'), studio.project), studio.profile())
                    with output.DRAWING:
                        page = studio_page(m, studio.project)
                    return self.respond(200, page, 'text/html; charset=utf-8')
                page, key = studio.build(body)
                return self.respond(200, page, 'text/html; charset=utf-8', key)
            url = studio.share(body)
            self.respond(200, json.dumps(dict(url=url)).encode(), 'application/json')
        except Taken as error:
            self.respond(423, str(error).encode())
        except workspace.Conflict as error:
            self.respond(409, str(error).encode())
        except (StudioError, model.PlanError, render.RenderError) as error:
            self.respond(400, str(error).encode())
        except (yaml.YAMLError, ValueError, KeyError, TypeError, AttributeError, IndexError):
            self.respond(400, b'Check your plan data and try again.')
        except Exception:
            self.respond(500, b'Unable to complete this action. Check your project and Studio setup.')


class Local(ThreadingHTTPServer):
    allow_reuse_address = os.name != 'nt'                  # on Windows this would let two Studios share one address


def local():
    """A server for this computer, at the same address each time. A browser keeps the theme, the units, saved materials and what is locked for an address."""
    for port in PORTS:
        try:
            return Local(('127.0.0.1', port), Handler)
        except OSError:                                    # another Studio is open, or another program has it
            pass
    return Local(('127.0.0.1', 0), Handler)


def run(shelf, repo, name=None, m=None, app=False):
    """Serve the start screen, and open one project if its name is given. app: the Mac or Windows app shows the page, hears which job runs, and closing our input stops Studio."""
    shelf.check()
    desk = Desk(shelf, repo)
    if name:
        desk.studio(name, m)
    with local() as server:
        server.desk = desk
        server.host = '127.0.0.1:' + str(server.server_port)
        path = f'/p/{quote(name)}/' if name else '/'
        url = desk.door.link(server.host, path)
        threading.Thread(target=packs.prepare, daemon=True).start()          # models that are kept once on this computer and are not here yet
        target = f'Publish target {repo}.' if repo else 'Publishing is off. Add --pages-repo OWNER/REPOSITORY to turn it on.'
        print(f'Open {url} to edit. The link is only for you, until Studio stops. {target} Press Ctrl+C to stop.\nProjects are kept in {shelf.own}', flush=True)
        if app:
            desk.jobs.tell = lambda title: print('Job: ' + title, flush=True)  # so the app can ask before it quits in the middle of one
            threading.Thread(target=desk.listen, args=(sys.stdin.buffer.readline, server.shutdown), daemon=True).start()
        else:
            webbrowser.open(desk.door.link(server.host, path, once=True))
        until_stopped(server)


def serve_team(shelf, password, port):
    """Studio for everyone who can reach this computer and knows the password. shelf.own is in the data folder."""
    global SERVER
    shelf.check()
    data = shelf.own.parent
    members = team.Team(password, data)
    SERVER = data
    with ThreadingHTTPServer(('0.0.0.0', port), Handler) as server:
        server.desk = Desk(shelf, None, ['headset'], members)   # a headset opens tours from the server's own address
        threading.Thread(target=packs.prepare, daemon=True).start()
        print(f'Studio for your team is ready on port {server.server_port}. Data folder: {data}', flush=True)
        until_stopped(server)


def until_stopped(server):
    def leave(*_):
        raise KeyboardInterrupt
    for name in ('SIGHUP', 'SIGTERM'):                     # the Terminal window was closed, or the container stops
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), leave)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.desk.jobs.close()
        server.desk.headset.stop()

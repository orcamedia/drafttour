"""Local editing session. Only a generated tour can be sent to GitHub Pages."""
import base64
import json
import re
import secrets
import subprocess
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from . import dxf, editor, model, render, web


class StudioError(Exception):
    pass


def github(path, payload=None):
    command = ['gh', 'api', '--hostname', 'github.com', path]
    if payload is not None:
        command.extend(['--method', 'PUT', '--input', '-'])
    try:
        response = subprocess.run(command, input=json.dumps(payload) if payload else None,
                                  text=True, capture_output=True, timeout=90)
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


def generate(draft, project):
    raw = model.read_yaml(draft)
    if not isinstance(raw, dict):
        raise StudioError('Expected a plan document.')
    m = model.parse(raw, Path('draft.yaml'), project)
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
    """Read every layer of a DXF with the same importer as build.py --dxf. Nothing is saved in the project."""
    job = json.loads(body)
    kinds, units = job.get('layers') or {}, job.get('units') or None
    if not isinstance(kinds, dict) or set(kinds.values()) - set(dxf.KINDS) or units not in (None, *dxf.UNITS):
        raise StudioError('Choose a listed type for each layer and a listed unit.')
    name = re.sub(r'[\x00-\x1f\x7f/\\]', ' ', str(job['name'])).strip()[:80] or 'Untitled'
    with tempfile.TemporaryDirectory() as folder:
        home = Path(folder)
        file = home / 'drawing.dxf'
        file.write_bytes(base64.b64decode(job['data'], validate=True))
        try:
            found = dxf.read(file, units, kinds)
        except dxf.ImportProblem as error:
            return dict(error=plain(str(error)), layers=dxf.all_layers(file, kinds))
        except (ArithmeticError, LookupError, TypeError, ValueError, AttributeError):
            raise StudioError('This drawing could not be read. Open it in a CAD program, save it again as DXF and retry.')
        dxf.write(found, name, home)
        m = model.load(home / 'plan.yaml')
        doc = model.read_yaml((home / 'plan.yaml').read_text())
        picture = base64.b64encode((home / 'source/drawing.png').read_bytes()).decode()
    doc['reference']['image'] = 'data:image/png;base64,' + picture
    ox, oy = found.origin
    # A single floor cannot have stairs. The editor offers these once there is a floor above.
    stairs = [dict(at=[round(v - (oy if i % 2 else ox)) for i, v in enumerate(q.at)], up=q.up, shape=q.shape or 'straight', sure=q.sure, steps=q.n, note=q.note or '',
                   **({'turn': q.turn} if q.turn else {}), **({'width': q.width} if q.width else {})) for q in found.stairs if not q.down]
    checks = [plain(w) for w in found.warn]
    if len(stairs) < len(found.stairs):
        checks.append(f'{len(found.stairs) - len(stairs)} staircase(s) lead down, so they belong to the floor below. They were left out.')
    return dict(doc=doc, model=dict(web.data(m, m.floors), start=m.start, **({'found': stairs} if stairs else {})), unit=found.unit, layers=dxf.layers(found.raw, {k.lower(): v for k, v in kinds.items()}),
                unknown=len(found.unknown), checks=checks)


NO_REPO = 'To publish, start Studio again with --pages-repo OWNER/REPOSITORY.'


class Studio:
    def __init__(self, m, project, repo):
        if repo is not None and (not re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+', repo) or repo.split('/')[1] in ('.', '..')):
            raise StudioError('Use OWNER/REPOSITORY for the Pages repository.')
        self.lock = threading.Lock()
        self.render_lock = threading.Lock()
        self.project, self.repo = project, repo
        self.token = secrets.token_urlsafe(32)
        self.page = self.key = self.url = None
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'editor.html'
            editor.write(m, path, dict(token=self.token, repo=repo))
            self.editor = path.read_bytes()

    def build(self, draft):
        page = generate(draft, self.project)
        with self.lock:
            self.page = page
            self.key = secrets.token_hex(12)
            self.url = None
            return page, self.key

    def room_images(self, body):
        job = json.loads(body)
        room, kind = job['room'], job['kind']
        if not isinstance(room, str) or not room or kind not in ('still', 'pano', 'both'):
            raise StudioError('Choose one room and an image format.')
        width, samples = {'draft': (640, 4), 'standard': (1280, 16), 'high': (2048, 48)}[job['quality']]
        if not self.render_lock.acquire(blocking=False):
            raise StudioError('Studio is rendering another image. Try again when it finishes.')
        try:
            m = model.parse(model.read_yaml(job['draft']), Path('draft.yaml'), self.project)
            with tempfile.TemporaryDirectory() as folder:
                out = Path(folder)
                render.run(m, out, [room], kind != 'pano', kind != 'still', width, samples)
                return (out/'gallery.html').read_bytes()
        finally:
            self.render_lock.release()

    def share(self, key):
        if not self.repo:                                  # never guess where a client's plan becomes public
            raise StudioError(NO_REPO)
        with self.lock:
            if not self.key or key != self.key:
                raise StudioError('This preview expired. Close this window and generate again.')
            if not self.url:
                self.url = publish(self.repo, self.page, key)
            return self.url


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, body, mime='text/plain; charset=utf-8', key=None):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        if key:
            self.send_header('X-Tour', key)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != '/' or self.headers.get('Host') != self.server.host:
            return self.respond(404, b'Not found')
        self.respond(200, self.server.studio.editor, 'text/html; charset=utf-8')

    def do_POST(self):
        studio = self.server.studio
        if (self.headers.get('Host') != self.server.host or
                self.headers.get('Origin') != 'http://' + self.server.host or
                self.headers.get('X-Studio') != studio.token):
            return self.respond(403, b'Reopen the editor from your local Studio session.')
        if self.path not in ('/generate', '/publish', '/render', '/import'):
            return self.respond(404, b'Not found')
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length <= (64 if self.path == '/publish' else 48 * 1024 * 1024):
                return self.respond(413, b'Empty or oversized request.')
            body = self.rfile.read(length).decode('utf-8')
            if self.path == '/render':
                return self.respond(200, studio.room_images(body), 'text/html; charset=utf-8')
            if self.path == '/import':
                return self.respond(200, json.dumps(read_drawing(body), default=str, allow_nan=False).encode(), 'application/json')
            if self.path == '/generate':
                if self.headers.get('X-Client-Packet') == '1':
                    from .packet import studio_page
                    m = model.parse(model.read_yaml(body), Path('draft.yaml'), studio.project)
                    with studio.lock:
                        page = studio_page(m)
                    return self.respond(200, page, 'text/html; charset=utf-8')
                page, key = studio.build(body)
                return self.respond(200, page, 'text/html; charset=utf-8', key)
            url = studio.share(body)
            self.respond(200, json.dumps(dict(url=url)).encode(), 'application/json')
        except (StudioError, model.PlanError, render.RenderError) as error:
            self.respond(400, str(error).encode())
        except (yaml.YAMLError, ValueError, KeyError, TypeError, AttributeError, IndexError):
            self.respond(400, b'Check your plan data and try again.')
        except Exception:
            self.respond(500, b'Unable to complete this action. Check your project and Studio setup.')


def run(m, project, repo):
    studio = Studio(m, project, repo)
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        server.studio = studio
        server.host = '127.0.0.1:' + str(server.server_port)
        url = 'http://' + server.host + '/'
        target = f'Publish target {repo}.' if repo else 'Publishing is off. Add --pages-repo OWNER/REPOSITORY to turn it on.'
        print(f'Open {url} to edit. {target} Press Ctrl+C to stop.', flush=True)
        webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

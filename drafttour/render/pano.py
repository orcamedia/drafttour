"""The 360° tour: a panorama of every room, joined where one can walk from one to the next, in one page that needs no internet.

Where one can walk is taken from the walking grid of the 3D tour, so a door, an arch and the open side of a kitchen all count.
Agents call the same thing a 720° tour: all around, and up and down as well.
"""
import base64
import copy
import io
import json
import math
import tempfile
from collections import deque
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from shapely.geometry import LineString
from shapely.ops import unary_union

from .. import bake, brand, jobs, languages, web
from ..model import CELL, LIGHT_DEFAULTS

HERE = Path(__file__).parent
EYE = 1500                                                 # the camera above the floor, mm
SIGN = 900                                                 # how high the button to the next room hangs in the picture
NEAR = 700                                                 # and never closer to the camera than this
DUSK = [0, .07, -.9975]                                    # where the sun has gone down: 4 degrees up, behind the top of the plan
SAMPLES = dict(photo=64, quick=16)                         # rays for each pixel. More cannot be told apart, and a tour has many pictures


class Grid:
    """The free cells of one floor, of the ground floor with its garden, and which stop of the tour each belongs to: the one that is nearest on foot."""

    def __init__(self, floor, stops, grid):
        self.nx, self.ny, self.x0, self.y0 = grid['nx'], grid['ny'], grid.get('x0', 0), grid.get('y0', 0)
        self.free = np.repeat(np.arange(len(grid['runs'])) % 2 == 1, grid['runs'])
        k = np.flatnonzero(self.free)
        self.x, self.y = self.x0 + (np.arange(self.nx * self.ny) % self.nx + .5) * CELL, self.y0 + (np.arange(self.nx * self.ny) // self.nx + .5) * CELL
        self.of = np.full(len(self.free), -1)
        indoors = shapely.contains_xy(floor.shell, self.x, self.y)
        own = {i: indoors != bool(stop.get('outside')) for i, stop in stops}
        first = []
        for i, stop in stops:
            inside = k[shapely.contains_xy(stop['region'], self.x[k], self.y[k])] if stop['region'] is not None else []
            if not len(inside):                            # a place in the garden, or a room without a free spot of its own: from where one stands
                cell = self.nearest(stop['at'])
                inside = [] if cell is None or math.dist((self.x[cell], self.y[cell]), stop['at']) > 2 * CELL else [cell]
            inside = [c for c in inside if self.of[c] < 0]
            self.of[inside] = i
            first.extend(inside)
        for within in (True, False):                       # the rooms share the floor and the places outside the garden. Then what is left, such as the way through an outer door
            line = deque(first if within else np.flatnonzero(self.of >= 0))
            while line:
                a = line.popleft()
                for b in self.beside(a):
                    if self.of[b] < 0 and (not within or own[self.of[a]][b]):
                        self.of[b] = self.of[a]
                        line.append(b)
        self.meet = {}
        for a in np.flatnonzero(self.of >= 0):
            for b in self.beside(a):
                if self.of[b] != self.of[a]: self.meet.setdefault((int(self.of[a]), int(self.of[b])), []).append((int(a), int(b)))

    def beside(self, u):
        u = int(u)
        return [v for v, there in ((u - 1, u % self.nx), (u + 1, u % self.nx < self.nx - 1), (u - self.nx, u >= self.nx), (u + self.nx, u < len(self.free) - self.nx)) if there and self.free[v]]

    def nearest(self, at):
        k = np.flatnonzero(self.free)
        return int(k[np.argmin((self.x[k] - at[0]) ** 2 + (self.y[k] - at[1]) ** 2)]) if len(k) else None

    def path(self, a, b, allowed):
        """The points one walks along from a to b, through the cells of these stops."""
        start, end = self.nearest(a), self.nearest(b)
        came, line = {start: None}, deque([start])
        while line:
            u = line.popleft()
            if u == end: break
            for v in self.beside(u):
                if v not in came and self.of[v] in allowed:
                    came[v] = u
                    line.append(v)
        if end not in came: return []
        way = []
        while end is not None:
            way.append((float(self.x[end]), float(self.y[end])))
            end = came[end]
        return [tuple(a), *way[::-1], tuple(b)]


def stops(m):
    """Where a panorama is taken, in the order of render.cameras: every room, then every place outside."""
    out = []
    for level, floor in enumerate(m.floors):
        for room in floor.rooms:
            out.append(dict(name=room.name, level=level, floor=floor.title, at=list(room.stand), look=list(room.look), region=room.U, eye=min(EYE, floor.ceiling - 150), up=floor.elevation))
    if getattr(m, 'outside', None):
        for q in m.outside.places:
            out.append(dict(name=q['name'], level=0, floor='', at=list(q['spot']), look=list(q['look']), region=None, eye=EYE, up=q.get('up', 0) - m.outside.data['drop'], outside=True))
    return out


def seen(floor):
    """What one can see through: not a wall, but its doorways."""
    ways = [d.pose.poly(d.at) if d.pose else shapely.box(*d.at) for d in floor.doors]
    solid = unary_union([floor.wall_shape.difference(unary_union(ways).buffer(1))] + [shapely.box(x - w / 2, d - l / 2, x + w / 2, d + l / 2) for x, d, w, l in floor.columns])
    shapely.prepare(solid)
    return solid


def neighbours(here, walls):
    """The places in the garden that see each other, with no third one between them. A sunbed on the only way there does not part them."""
    places = {i: s['at'] for i, s in here if s.get('outside')}
    far = {(i, j): math.dist(places[i], places[j]) for i in places for j in places if i != j}
    return [(i, j) for (i, j), d in far.items() if not any(max(far[i, k], far[k, j]) < d for k in places if k not in (i, j)) and not LineString([places[i], places[j]]).intersects(walls)]


def links(m):
    """For every stop the ways on: which stop, where to look for it (turn and tilt, as angles of the plan), and what kind of way it is."""
    all_ = stops(m)
    out = [[] for _ in all_]
    grids, walls = [], []

    def join(i, j, aim, kind=''):
        a = all_[i]
        far = max(NEAR, math.dist(a['at'], aim))
        same = a['level'] == all_[j]['level']
        high = SIGN + (all_[j]['up'] - a['up'] if same else 0)            # the terrace may lie lower than the room
        out[i].append(dict(to=j, turn=round(math.atan2(aim[1] - a['at'][1], aim[0] - a['at'][0]), 4), tilt=round(math.atan2(high - a['eye'], far), 4), far=round(far), **({'kind': kind} if kind else {})))

    def toward(level, i, goal, allowed):
        """The last point on the way there that one can see: the next room itself, or the door to it."""
        way = grids[level].path(all_[i]['at'], goal, allowed)
        clear = [p for p in way[1:] if not LineString([all_[i]['at'], p]).intersects(walls[level])]
        return (clear or [goal])[-1]
    for level, floor in enumerate(m.floors):
        here = [(i, s) for i, s in enumerate(all_) if s['level'] == level]
        garden = m.outside.data['grid'] if not level and getattr(m, 'outside', None) else None
        grids.append(Grid(floor, here, garden or dict(nx=floor.nx, ny=floor.ny, runs=floor.runs)))
        walls.append(seen(floor))
        for (i, j), cells in sorted(grids[level].meet.items()):
            join(i, j, toward(level, i, all_[j]['at'], (i, j)))
        for i, j in neighbours(here, walls[level]):
            if (i, j) not in grids[level].meet: join(i, j, all_[j]['at'])

    def whose(level, at):
        cell = grids[level].nearest(at)
        return int(grids[level].of[cell]) if cell is not None else -1
    for level, floor in enumerate(m.floors):
        for q in floor.stairs if level + 1 < len(m.floors) else []:
            low, high = whose(level, q.foot), whose(level + 1, q.head)
            if min(low, high) >= 0:
                join(low, high, toward(level, low, q.foot, (low,)), 'up')
                join(high, low, toward(level + 1, high, q.head, (high,)), 'down')
        for q in floor.lifts:
            if level + 1 < len(m.floors) and any(r.id == q.id for r in m.floors[level + 1].lifts):
                other = next(r for r in m.floors[level + 1].lifts if r.id == q.id)
                low, high = whose(level, q.front), whose(level + 1, other.front)
                if min(low, high) >= 0:
                    join(low, high, toward(level, low, q.front, (low,)), 'up')
                    join(high, low, toward(level + 1, high, other.front, (high,)), 'down')
    for some in out:                                       # two ways between the same two rooms: one button is enough
        kept = {}
        for q in sorted(some, key=lambda q: q['far']): kept.setdefault(q['to'], q)
        some[:] = kept.values()
    return all_, out


def dark(m):
    """The same plan at night: a dark sky with the last glow of the sun, which gives no light any more, and its lamps on."""
    light = LIGHT_DEFAULTS | m.lighting
    lighting = m.lighting | bake.NIGHT | dict(lamps=light['lamps'] or 1.)
    night = copy.copy(m)
    night.lighting, night.sun = lighting, DUSK
    night.floors = []
    for f in m.floors:
        f = copy.copy(f)
        f.lighting, f.sun = lighting, DUSK
        night.floors.append(f)
    night.night = True
    return night


def plans(m, all_):
    """The small plan of each floor, as paths in metres."""
    path = lambda g: ''.join('M' + 'L'.join(f'{x / 1000:.2f} {d / 1000:.2f}' for x, d in ring.coords[:-1]) + 'Z' for p in shapely.get_parts(g) if p.geom_type == 'Polygon' for ring in (p.exterior, *p.interiors))
    out = []
    for level, floor in enumerate(m.floors):
        spots = [s['at'] for s in all_ if s['level'] == level]
        a, b, c, d = floor.shell.bounds
        a, b, c, d = min(a, *(p[0] for p in spots)), min(b, *(p[1] for p in spots)), max(c, *(p[0] for p in spots)), max(d, *(p[1] for p in spots))
        out.append(dict(name=floor.title or 'Floor plan', box=[round(v / 1000, 2) for v in (a - 500, b - 500, c - a + 1000, d - b + 1000)], shell=path(floor.shell), walls=path(floor.wall_shape),
                        rooms=[dict(i=i, d=path(s['region'])) for i, s in enumerate(all_) if s['level'] == level and s['region'] is not None]))
    return out


def inline(file):
    """A picture as part of the page. Saved again, smaller: a tour of ten rooms has to open on a phone."""
    out = io.BytesIO()
    with Image.open(file) as image: image.save(out, 'JPEG', quality=84, optimize=True, progressive=True)
    return 'data:image/jpeg;base64,' + base64.b64encode(out.getvalue()).decode()


def page(m, folder, shots, night=None):
    """One page with every picture in it. shots: the panoramas in the order of stops(). night: the folder with those of the night."""
    all_, ways = links(m)
    if [s['name'] for s in all_] != [s['name'] for s in shots]: raise ValueError('every room needs its panorama')
    views = []
    for s, shot, on in zip(all_, shots, ways):
        views.append(dict(name=s['name'], floor=s['floor'], level=s['level'], at=[round(v / 1000, 3) for v in s['at']], turn=round(math.atan2(shot['direction'][2], shot['direction'][0]), 4), links=on,
                          day=inline(folder / shot['filename']), **({'night': inline(night / shot['filename'])} if night else {})))
    start = m.floors[0].start
    first = min((i for i, s in enumerate(all_) if s['level'] == 0 and not s.get('outside')), key=lambda i: math.dist(all_[i]['at'], start['at']))
    data = json.dumps(dict(name=m.name, first=first, views=views, plans=plans(m, all_)), ensure_ascii=False).replace('<', r'\u003c')
    text = (HERE / 'pano.html').read_text(encoding='utf-8')
    for mark, put in (('/* fonts */', web.fonts()), ('{{ACCENT}}', m.accent_dark), ('<!--brand-->', brand.header(m)), ('/* three */', web.three_script()), ('/* speech */', languages.script('pano')), ('/* data */null', data)): text = text.replace(mark, put, 1)
    return text


class Share:
    """A part of a job, for a function that thinks it is the whole."""

    def __init__(self, job, a, b, end=''):
        self.job, self.a, self.b, self.end, self.run = job, a, b, end, job.run

    def stretch(self, a, b):
        self.job.stretch(self.a + (self.b - self.a) * a, self.a + (self.b - self.a) * b)

    def at(self, part, text=None):
        self.job.at(part, text and text + self.end)


def tour(m, out, width=2048, samples=None, job=None, engine=None):
    """Draw every room and make the tour. Returns the pictures, as render.run does, those of the night last. The page is out, one file."""
    from . import RenderError, engine_for, run
    if any(f.rooms == [] for f in m.floors[:1]): raise RenderError('A 360° tour needs a room to stand in.')
    samples = samples or SAMPLES[engine_for(engine)]
    job, night = job or jobs.Job(), bool(m.lighting.get('night'))
    with tempfile.TemporaryDirectory() as tmp:
        made = []
        for i, plan in enumerate([m, dark(m)] if night else [m]):
            share = Share(job, i / 2, (i + 1) / 2, ' · at night' if i else '') if night else job
            share.stretch(0, .04)
            made.append(run(plan, Path(tmp) / str(i), (), False, True, width, samples, share, engine, False))
        job.stretch(.99, 1)
        job.at(0, 'Putting the tour together')
        text = page(m, Path(tmp) / '0', made[0], Path(tmp) / '1' if night else None)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding='utf-8')
    return [s for some in made for s in some]

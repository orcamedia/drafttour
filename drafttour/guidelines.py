"""Building guidelines: the rules of a place, as a small text file that anyone can write, checked against a plan.

The files are not in the program. A person adds them in Studio, which keeps them beside the projects, and a plan names the ones it
follows together with the answers that no drawing gives, such as the neighbourhood. A file holds only words and sizes, never code:
a rule names one of MEASURES and the limits for it, and a rule without a measure is one that people check themselves.
Nothing here is a permit. It says what the plan measures, beside what the file says.
"""
import math
import re
from types import SimpleNamespace as NS

import yaml
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, unary_union

from . import model, workspace

FORMAT, SQFT = 1, 92903.04
ID = re.compile(r'[a-z0-9]+(-[a-z0-9]+)*')
AREAS = {'sq ft': SQFT, 'sq m': 1e6}
OPPOSITE = dict(top='bottom', bottom='top', left='right', right='left')
TOP = 'format id name edition status country covers source language areas ask rules'.split()
RULE = 'id title article page text original question measure at floors height only except total when limits note'.split()
SOURCE = 'number title issued_by date link'.split()
# what no file has to ask for by itself. The first three are read from the drawing when it has them
FACTS = dict(
    plot_area=dict(text='Area of the plot in the registry', number=True),
    pavement=dict(text='Ground floor above the pavement', number=True, mm=True),
    front=dict(text='Front of the plot, as drawn', choices=['top', 'bottom', 'left', 'right']),
    windows_open=dict(text='How much of a window opens, where its panes do not say', choices=['all', 'half', 'none']))
COUNTED = 'building_height', 'floor_count'                # worked out, for the cases of a rule
number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


band = lambda v: isinstance(v, dict) and bool(v) and not set(v) - {'from', 'to'} and all(map(number, v.values()))
within = lambda v, b: b.get('from', -math.inf) <= round(v) <= b.get('to', math.inf)


class Ask(Exception):
    """A rule cannot be measured before this question has an answer."""


class NoPlot(Exception):
    pass


# ---- the file

def read(text):
    """A guideline from its text, checked. A ValueError says everything that is wrong with it."""
    try: g = model.read_yaml(text)
    except (yaml.YAMLError, model.PlanError) as e:
        at = getattr(e, 'problem_mark', None)
        raise ValueError(f'This is not a guideline file: {f"line {at.line + 1}: {e.problem}" if at else str(e).splitlines()[0]}') from e
    if not isinstance(g, dict) or not isinstance(g.get('rules'), list): raise ValueError('This is not a guideline file. It needs a format, an id, a name and rules')
    if g.get('format') != FORMAT: raise ValueError(f'This guideline is in format {g.get("format")}, and this DraftTour reads format {FORMAT}')
    bad = []
    words = lambda o, k, w, most=2000: k not in o or isinstance(o[k], str) and 0 < len(o[k]) <= most or bad.append(f'{w}: {k} has to be text, of at most {most} letters')
    if odd := [str(k) for k in g if k not in TOP]: bad.append(f'it has unknown settings: {", ".join(odd)}. Allowed: {", ".join(TOP)}')
    if not isinstance(g.get('id'), str) or len(g['id']) > 60 or not ID.fullmatch(g['id']): bad.append('id has to be small letters, numbers and hyphens, such as my-town-homes')
    if not isinstance(g.get('name'), str) or not g['name'].strip(): bad.append('name is missing')
    for k in ('name', 'status', 'country', 'covers', 'language'): words(g, k, 'the guideline', 300)
    g['edition'] = str(g.get('edition', ''))[:40]
    if g.get('areas', 'sq m') not in AREAS: bad.append(f'areas has to be {" or ".join(AREAS)}')
    source = g.get('source') or {}
    if not isinstance(source, dict) or set(source) - set(SOURCE): bad.append(f'source can have {", ".join(SOURCE)}')
    elif source.get('link') and not re.match(r'https?://', str(source['link'])): bad.append('source: link has to begin with https://')
    g['source'] = {k: str(v)[:500] for k, v in source.items()} if isinstance(source, dict) else {}
    ask = g.setdefault('ask', {})
    if not isinstance(ask, dict): bad.append('ask has to be a list of names with their question'); ask = {}
    for k, q in ask.items():
        if not isinstance(k, str) or not re.fullmatch(r'[a-z_]{1,40}', k) or k in COUNTED: bad.append(f'ask: {k} is not a name for a question. Use small letters and _'); continue
        if not isinstance(q, dict) or set(q) - {'text', 'choices', 'number'} or not isinstance(q.get('text'), str) or not q['text'].strip() or ('choices' in q) == ('number' in q):
            bad.append(f'ask: {k} needs a text, and either choices or number: true'); continue
        if 'choices' in q and not (isinstance(q['choices'], list) and 1 < len(q['choices']) <= 40 and all(isinstance(c, str) or number(c) for c in q['choices'])): bad.append(f'ask: {k}: choices has to be a list of 2 to 40 words or numbers')
    facts, seen = {**FACTS, **ask}, set()
    if len(g['rules']) > 500: raise ValueError('A guideline has at most 500 rules')

    def cases(c, w):
        if not isinstance(c, dict): bad.append(f'{w}: when has to name a question and its answer'); return
        for k, v in c.items():
            if k not in facts and k not in COUNTED: bad.append(f'{w}: when asks for {k}, which is not a question of this guideline')
            elif isinstance(v, dict):
                if not band(v): bad.append(f'{w}: {k} needs from, to or both, as numbers')
                elif 'choices' in facts.get(k, {}): bad.append(f'{w}: {k} has choices, so write one of them or a list')
            elif known := facts.get(k, {}).get('choices'):
                if lost := [str(x) for x in (v if isinstance(v, list) else [v]) if x not in known]: bad.append(f'{w}: {k} cannot be {lost[0]}. Its choices are {", ".join(map(str, known))}')
            else: bad.append(f'{w}: {k} is a number, so write from, to or both')

    for i, r in enumerate(g['rules'], 1):
        w = f'rule {i}'
        if not isinstance(r, dict): bad.append(f'{w} is not a rule'); continue
        if not isinstance(r.get('id'), str) or not ID.fullmatch(r['id']) or r['id'] in seen: bad.append(f'{w}: it needs an id of its own, in small letters, numbers and hyphens'); continue
        seen.add(r['id']); w = f'rule {r["id"]}'
        if odd := [str(k) for k in r if k not in RULE]: bad.append(f'{w}: unknown settings: {", ".join(odd)}')
        for k in ('title', 'text'):
            if not isinstance(r.get(k), str) or not r[k].strip(): bad.append(f'{w}: {k} is missing')
        for k in ('title', 'text', 'question', 'note'): words(r, k, w)
        words(r, 'original', w, 8000)
        r['article'], r['page'] = str(r.get('article', ''))[:60], str(r.get('page', ''))[:60]
        if 'when' in r: cases(r['when'], w)
        for k in ('only', 'except'):
            if k in r and not (isinstance(r[k], list) and r[k] and all(isinstance(x, str) and x.strip() for x in r[k])): bad.append(f'{w}: {k} has to be a list of words in the names of rooms')
        kind = r.get('measure')
        if kind is None:
            if extra := [k for k in ('limits', 'at', 'floors', 'height', 'only', 'except', 'total') if k in r]: bad.append(f'{w}: {extra[0]} goes with a measure')
            continue
        if kind not in MEASURES: bad.append(f'{w}: this DraftTour cannot measure {kind}. It knows {", ".join(MEASURES)}'); continue
        how = MEASURES[kind]
        for k in ('at', 'floors', 'height', 'total', 'only', 'except'):
            if k in r and k not in how.takes: bad.append(f'{w}: {k} does not go with {kind}')
            elif k in how.needs and k not in r: bad.append(f'{w}: {kind} needs {k}: {", ".join(CHOICES[k])}')
            elif k in CHOICES and k in r and r[k] not in CHOICES[k]: bad.append(f'{w}: {k} has to be {", ".join(map(str, CHOICES[k]))}')
        if 'height' in r and not band(r['height']): bad.append(f'{w}: height needs from, to or both, in mm above the pavement')
        rows = r.get('limits')
        if how.unit is None:
            if rows is not None: bad.append(f'{w}: {kind} has no limits')
            continue
        if isinstance(rows, dict): rows = r['limits'] = [rows]
        if not isinstance(rows, list) or not rows: bad.append(f'{w}: limits is missing, such as {{min: 1000}}'); continue
        for q in rows:
            if not isinstance(q, dict) or set(q) - {'min', 'max', 'when'} or not {'min', 'max'} & set(q) or not all(number(q[k]) and q[k] >= 0 for k in ('min', 'max') if k in q): bad.append(f'{w}: a limit has min, max or both as numbers, and can have when')
            elif 'when' in q: cases(q['when'], w)
    if bad: raise ValueError('This guideline cannot be used:\n' + '\n'.join('  - ' + b for b in bad[:20]) + (f'\n  and {len(bad) - 20} more' if len(bad) > 20 else ''))
    return g


def shelf(folder):
    """The guidelines kept on this computer: {id: guideline}, and what is wrong with the files that cannot be used."""
    found, wrong = {}, []
    for file in sorted(folder.glob('*.yaml')) if folder and folder.is_dir() else []:
        try: g = read(file.read_text(encoding='utf-8'))
        except (OSError, ValueError) as e: wrong.append(f'{file.name}: {str(e).splitlines()[0]}'); continue
        found[g['id']] = g
    return found, wrong


def add(folder, text):
    g = read(text); folder.mkdir(parents=True, exist_ok=True)
    workspace.put(folder / f'{g["id"]}.yaml', text.encode('utf-8'))      # as it was written, with its remarks
    return g['id']


def copy(folder, name):
    """The file of a guideline as it was added, or an example to begin with."""
    if name == '': return dict(name='my-guideline.yaml', text=EXAMPLE)
    if not isinstance(name, str) or not ID.fullmatch(name): raise ValueError('There is no such guideline')
    try: return dict(name=f'{name}.yaml', text=(folder / f'{name}.yaml').read_text(encoding='utf-8'))
    except OSError as e: raise ValueError('There is no such guideline') from e


def remove(folder, name):
    if not isinstance(name, str) or not ID.fullmatch(name): raise ValueError('There is no such guideline')
    (folder / f'{name}.yaml').unlink(missing_ok=True)


def chosen(raw, bad):
    """What a plan says under guidelines: [{id, edition, answers}]. Whether the file is on this computer is not its business."""
    if raw is None: return []
    if not isinstance(raw, list) or len(raw) > 10: bad.append('guidelines: write a list of at most ten, such as - {id: my-town-homes, answers: {front: bottom}}'); return []
    out = []
    for i, o in enumerate(raw, 1):
        w = f'guideline {i}'
        if not isinstance(o, dict) or set(o) - {'id', 'edition', 'answers', 'checked'} or not isinstance(o.get('id'), str) or not ID.fullmatch(o['id']): bad.append(f'{w}: it has an id, and can have edition, answers and checked'); continue
        answers = o.get('answers') or {}
        if not isinstance(answers, dict) or len(answers) > 60 or not all(isinstance(k, str) and (isinstance(v, str) and len(v) < 200 or number(v)) for k, v in answers.items()): bad.append(f'{w}: answers has to be names with a word or a number'); continue
        if not isinstance(o.get('checked') or [], list) or not all(isinstance(k, str) for k in o.get('checked') or []): bad.append(f'{w}: checked has to be a list of rules'); continue
        if o['id'] in [q['id'] for q in out]: bad.append(f'{w}: {o["id"]} is there twice'); continue
        out.append(dict(id=o['id'], edition=str(o.get('edition', '')), answers=answers))
    return out


EXAMPLE = """# An example of a building guideline for DraftTour. Change it, save it, and add it under Project, Building guidelines.
# Lengths are in mm. Areas are in the unit that areas says. Write every rule in your own words, with the article it comes from.
format: 1
id: my-town-homes            # small letters, numbers and hyphens
name: My town, homes
edition: 1                   # raise it when you change a rule
status: an example with made-up sizes
areas: sq m                  # or sq ft
source: {number: Regulation 1, link: "https://example.com/regulation"}

# What no drawing says. Plot area, ground floor height, the front of the plot and how windows open are asked when a rule needs them.
ask:
  zone: {text: Zone on the town map, choices: [centre, outskirts]}

rules:
  - id: front
    title: Front setback
    article: "4"
    text: The building stays 2 m back from the street.
    measure: setback
    at: front                # front, rear, one side or both sides
    limits: {min: 2000}

  - id: height
    title: Height
    article: "6"
    text: At most 15 m in the centre, and 9 m elsewhere.
    measure: building_height
    limits:                  # the first one that holds counts
      - {when: {zone: centre}, max: 15000}
      - {max: 9000}

  - id: bedroom
    title: Size of a bedroom
    text: A bedroom has at least 9 square metres.
    measure: room_area
    only: [bedroom]          # words in the names of the rooms
    limits: {min: 9}

  - id: trees
    title: Trees
    text: Old trees stay.    # without measure: people check it themselves
"""


# ---- the plan, as the rules see it

class Site:
    def __init__(self, m, g, answers):
        self.m, self.g, self.area_unit = m, g, AREAS[g.get('areas', 'sq m')]
        self.asks, self.drawn = {**FACTS, **g['ask']}, {}
        self.answers = {k: v for k, v in answers.items() if k in self.asks and (v in self.asks[k]['choices'] if 'choices' in self.asks[k] else number(v) and v >= 0)}
        out = m.outside
        self.plot = Polygon(out.data['plot']) if out and m.garden.get('plot') is not None else None      # without one, the garden is only a strip around the house
        if self.plot is not None: self.drawn['plot_area'] = round(self.plot.area / self.area_unit, 1)
        if out: self.drawn['pavement'] = out.data['drop']
        self.levels = [NS(story=i, f=f, base=f.elevation, outdoor=unary_union([r.U for r in f.rooms if r.outdoor]), sky=unary_union([r.U for r in f.rooms if r.sky]),
                          rooms=[r for r in f.rooms if not r.outdoor]) for i, f in enumerate(m.floors)]
        for q in self.levels:                              # what stands on the plot: a terrace on the ground is not a building, a balcony above it is
            q.body = q.f.shell.difference((q.outdoor if q.story == 0 else q.sky).buffer(.1)) if not q.f.shell.is_empty else q.f.shell

    def fact(self, k):
        if k == 'building_height': return self.height()[0]
        if k == 'floor_count': return self.height()[2]
        if k in self.answers: return self.answers[k]
        if k in self.drawn: return self.drawn[k]
        raise Ask(k)

    def holds(self, when):
        """Whether a case is this one. Every question of it is asked, also when another answer already rules it out, but not in vain."""
        missing = None
        for k, v in (when or {}).items():
            try: have = self.fact(k)
            except Ask as e: missing = missing or e; continue
            if isinstance(v, dict):
                if not within(have, v): return False
            elif have not in (v if isinstance(v, list) else [v]): return False
        if missing: raise missing
        return True

    def height(self):
        """(mm above the pavement, up to where, floors). The top of a building is its roof, or the floor of a roof terrace."""
        up, roof, top = self.fact('pavement'), self.m.outside and self.m.outside.data['roof'], self.levels[-1]
        if roof and roof['type'] != 'flat': return round(up + roof['top']), 'the top of the roof', len(self.levels)
        open_ = top.sky.area / max(top.f.shell.area, 1)
        if len(self.levels) > 1 and open_ >= .33: return round(up + top.base), f'the terrace, {top.f.title}', len(self.levels) - 1
        return round(up + top.base + top.f.ceiling + top.f.slab), 'the top of the roof slab', len(self.levels)

    def edge(self, side):
        """The edges of the plot on one side of it: front, rear, left or right as seen on the drawing."""
        if self.plot is None: raise NoPlot
        front = self.fact('front')
        side = {'front': front, 'rear': OPPOSITE[front]}.get(side, side)
        ring = list(orient(self.plot).exterior.coords); out = []
        for (a, b), (c, d) in zip(ring, ring[1:]):
            x, y = d - b, a - c                            # out of the plot
            if side == (('right' if x > 0 else 'left') if abs(x) >= abs(y) else 'bottom' if y > 0 else 'top'): out.append(LineString([(a, b), (c, d)]))
        return unary_union(out)

    def sides(self):
        front = self.fact('front')
        return ('left', 'right') if front in ('top', 'bottom') else ('top', 'bottom')

    def name(self, story, p):
        return next((r.name for r in self.levels[story].f.rooms if r.U.buffer(200).contains(Point(p))), self.levels[story].f.title or 'the plan')


got = lambda value, text, at=None, story=0, ids=(): NS(value=value, text=text, at=[round(v) for v in at] if at is not None else None, story=story, ids=list(ids))
middle = lambda o: ((o.at[0] + o.at[2]) / 2, (o.at[1] + o.at[3]) / 2)
named = lambda r, words: any(w.lower() in r.name.lower() for w in words)
fits = lambda q, rule: not (rule.get('only') and not named(q, rule['only'])) and not named(q, rule.get('except', []))


def levels(s, rule):
    return {'ground': s.levels[:1], 'upper': s.levels[1:]}.get(rule.get('floors', 'all'), s.levels)


def reach(shape, edge, plot):
    """How far a shape stays in from an edge of the plot, and where. Less than 0 is how far it goes over it."""
    over = shape.difference(plot.buffer(1)) if shape.intersects(edge.buffer(1)) else None
    if over is not None and over.area > 1000:
        far = max((Point(c) for g in getattr(over, 'geoms', [over]) for c in g.exterior.coords), key=edge.distance)
        return -far.distance(edge), far.coords[0]
    a, b = nearest_points(shape, edge)
    return a.distance(b), a.coords[0]


def setback(s, rule):
    def one(side, q):
        edge = s.edge(side)
        if edge.is_empty or q.body.is_empty: return None
        mm, at = reach(q.body, edge, s.plot)
        return got(mm, f'{q.f.title or "The building"} at the {side}', at, q.story)
    floors = [q for q in levels(s, rule) if 'height' not in rule or within(s.fact('pavement') + q.base, rule['height'])]
    sides = [[v for v in (one(side, q) for q in floors) if v] for side in ([rule['at']] if rule['at'] in ('front', 'rear') else s.sides())]
    if rule['at'] == 'one side': sides = sorted((v for v in sides if v), key=lambda v: -min(k.value for k in v))[:1]      # the same side on every floor
    return [v for side in sides for v in side]


def eaves(s, rule):
    """How much further out a roof goes than the building under it, towards an edge of the plot."""
    roof, out = s.m.outside and s.m.outside.data['roof'], []
    if s.plot is None: raise NoPlot
    if not roof: return out
    over = unary_union([Polygon(q[0][0], q[0][1:]) if isinstance(q[0][0][0], list) else Polygon(q[0], q[1:]) for f in roof['faces'] for q in f['polys']])
    body = unary_union([q.body for q in s.levels])
    for side in s.sides() if rule['at'] == 'both sides' else [rule['at']]:
        edge = s.edge(side)
        if edge.is_empty: continue
        (mm, at), (wall, _) = reach(over, edge, s.plot), reach(body, edge, s.plot)
        out.append(got(max(0, wall - mm), f'The roof at the {side}', at, len(s.levels) - 1))
    return out


def coverage(s, rule):
    plot = s.fact('plot_area') * s.area_unit
    if not plot: raise Ask('plot_area')
    return [got(round(100 * unary_union([q.body for q in s.levels]).area / plot, 1), 'The building, seen from above')]


def fence(s, rule):
    f = s.m.outside and s.m.outside.data['fence']
    return [got(f['height'], 'The fence around the plot', f['paths'][0][0] if f['paths'] else None)] if f else []


def building_height(s, rule):
    mm, where, _ = s.height()
    return [got(mm, f'The building, up to {where}')]


def floor_count(s, rule):
    return [got(s.height()[2], 'The building')]


def floor_ratio(s, rule):
    """All floors with a roof over them, without shafts of lifts and what is open to the floor below."""
    plot = s.fact('plot_area') * s.area_unit; total = 0
    if not plot: raise Ask('plot_area')
    for q in s.levels:
        gone = [box(*l.at) for l in q.f.lifts] + [Polygon(v['ring']) for v in q.f.voids if v.get('open')]
        total += q.f.shell.difference(unary_union([q.sky, *gone])).area
    unit = s.g.get('areas', 'sq m')
    return [got(round(total / plot, 2), f'{total / s.area_unit:,.0f} {unit} of floor on a plot of {plot / s.area_unit:,.0f} {unit}')]


def ceiling(s, rule):
    return [got(min(r.heights), r.name, r.pin, q.story) for q in levels(s, rule) for r in q.rooms if fits(r, rule)]


def railing(s, rule):
    return [got(r.height, f'Railing at {s.name(q.story, c)}', c, q.story) for q in levels(s, rule) for r in q.f.railings
            for c in [LineString(r.path).interpolate(.5, normalized=True).coords[0]]]


def door_width(s, rule):
    out = []
    for q in levels(s, rule):
        for i, d in enumerate(q.f.doors):
            if d.lift is not None: continue
            c = middle(d); wide = max(d.at[2] - d.at[0], d.at[3] - d.at[1]) if not d.pose else d.at[2] - d.at[0]
            near = [r for r in q.f.rooms if r.U.distance(Point(c)) < 300]
            if rule.get('only') or rule.get('except'):
                if not any(fits(r, rule) for r in near) or any(named(r, rule.get('except', [])) for r in near): continue
            out.append(got(wide, f'Door at {listed(near) or q.f.title}', c, q.story, [f'doors-{i}']))
    return out


def listed(rooms):
    names = [r.name for r in rooms]
    return names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' and ' + names[-1] if names else ''


def room_area(s, rule):
    found = [(q, r) for q in levels(s, rule) for r in q.rooms if fits(r, rule)]
    if rule.get('total'): return [got(round(sum(r.U.area for _, r in found) / s.area_unit, 1), listed([r for _, r in found]), found[0][1].pin, found[0][0].story)] if found else []
    return [got(round(r.U.area / s.area_unit, 1), r.name, r.pin, q.story) for q, r in found]


def room_width(s, rule):
    def narrow(g):                                         # the widest circle on its floor
        lo, hi = 0, min(g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1])
        while hi - lo > 2: lo, hi = ((lo + hi) / 2, hi) if not g.buffer(-(lo + hi) / 4).is_empty else (lo, (lo + hi) / 2)
        return round(hi)
    return [got(narrow(r.U), r.name, r.pin, q.story) for q in levels(s, rule) for r in q.rooms if fits(r, rule)]


def faces(q, o):
    """The places just beside a door or window, and whether each is open air."""
    a, b, c, d = o.at; x, y = middle(o)
    if o.pose: pair = [o.pose.out(x, b - 300), o.pose.out(x, d + 300)] if not o.v else [o.pose.out(a - 300, y), o.pose.out(c + 300, y)]
    else: pair = [(a - 300, y), (c + 300, y)] if o.v else [(x, b - 300), (x, d + 300)]
    return [(p, not q.f.shell.contains(Point(p)) or not q.outdoor.is_empty and q.outdoor.buffer(5).contains(Point(p))) for p in pair]


def opens(s, w):
    """The part of a window that opens, from 0 to 1."""
    if w.hatch: return 1                                   # no glass in it
    d = w.design
    if not d: return dict(all=1, half=.5, none=0)[s.fact('windows_open')]
    us, zs = d['us'], d['zs']; whole = abs(us[-1] - us[0]) * abs(zs[-1] - zs[0]); free = 0
    for j, row in enumerate(d['opens']):
        wide = [abs(us[i + 1] - us[i]) for i in range(len(row))]; high = abs(zs[j + 1] - zs[j])
        slides = sum(x for x, k in zip(wide, row) if k.startswith('slide')); still = sum(x for x, k in zip(wide, row) if k == 'fixed')
        free += high * (sum(x for x, k in zip(wide, row) if k != 'fixed' and not k.startswith('slide')) + min(slides, max(still, (slides + still) / 2)))
    return free / whole if whole else 0


def thin(p):
    """A partition as a shape, without its gaps."""
    a, b, c, d = p.line; t = max(p.thickness, 60) / 2
    at = lambda s, e: box(a - t, s, a + t, e) if p.v else box(s, b - t, e, b + t)
    g = at(*((b, d) if p.v else (a, c))).difference(unary_union([at(s, e).buffer(1) for s, e in p.gaps]))
    return unary_union([Polygon([p.pose.out(*q) for q in piece.exterior.coords]) for piece in getattr(g, 'geoms', [g]) if not piece.is_empty]) if p.pose else g


def joined(q):
    """Rooms that run into each other without a wall count as one space."""
    rooms, group = q.rooms, list(range(len(q.rooms)))
    shut = unary_union([q.f.wall_shape, *[w.pose.poly(w.at) if w.pose else box(*w.at) for w in [*q.f.windows, *q.f.doors]], *map(thin, q.f.partitions)]).buffer(45)
    for i, a in enumerate(rooms):
        for j, b in enumerate(rooms[:i]):
            if a.U.distance(b.U) < 60 and a.U.buffer(40).intersection(b.U.buffer(40)).difference(shut).area / 80 > 800: old, new = group[i], group[j]; group = [new if k == old else k for k in group]
    return [[r for r, k in zip(rooms, group) if k == n] for n in dict.fromkeys(group)]


def openings(s, rule):
    out = []
    for q in levels(s, rule):
        for rooms in joined(q):
            if not any(fits(r, rule) for r in rooms): continue
            space, air = unary_union([r.U for r in rooms]).buffer(20), 0
            for o in [*q.f.windows, *q.f.doors]:
                if getattr(o, 'lift', None) is not None or getattr(o, 'over', None) is not None: continue
                (p, free), (r, also) = faces(q, o)
                if free == also or not space.contains(Point(r if free else p)): continue
                wide = o.at[3] - o.at[1] if o.v else o.at[2] - o.at[0]
                air += wide * ((o.head - o.sill) * opens(s, o) if hasattr(o, 'sill') else o.high * (.5 if o.slide == 'panel' else 1))
            out.append(got(round(100 * air / sum(r.U.area for r in rooms), 1), listed(rooms), rooms[0].pin, q.story))
    return out


def sill(s, rule):
    """Windows that open to the air, but not those that give on a balcony or terrace. height: only those that start so far above the pavement."""
    out = []
    for q in levels(s, rule):
        for i, w in enumerate(q.f.windows):
            if w.over is not None or 'height' in rule and not within(s.fact('pavement') + q.base + w.sill, rule['height']): continue
            pair = faces(q, w)
            if not any(free and not q.f.shell.contains(Point(p)) for p, free in pair) or not opens(s, w): continue
            inside = next((p for p, free in pair if not free), middle(w))
            out.append(got(w.sill, f'Window at {s.name(q.story, inside)}', middle(w), q.story, [f'windows-{i}']))
    return out


def no_window_on_edge(s, rule):
    """Windows in a wall on the edge of another plot: on every side but the front."""
    edge, out = unary_union([s.edge(k) for k in ('rear', *s.sides())]), []
    for q in levels(s, rule):
        for i, w in enumerate(q.f.windows):
            if w.over is None and (w.pose.poly(w.at) if w.pose else box(*w.at)).distance(edge) < 100: out.append(got(None, f'Window at {s.name(q.story, middle(w))} stands on the edge of the plot', middle(w), q.story, [f'windows-{i}']))
    return out


def lift(s, rule):
    """The height of a building without a lift."""
    return [] if any(q.f.lifts for q in s.levels) else [got(s.height()[0], 'The building has no lift')]


CHOICES = dict(at=['front', 'rear', 'one side', 'both sides'], floors=['all', 'ground', 'upper'], total=[True, False])
how = lambda do, unit, takes='', needs='', asks='': NS(do=do, unit=unit, takes=takes.split(), needs=needs.split(), asks=asks.split())
MEASURES = dict(
    setback=how(setback, 'mm', 'at floors height', 'at', 'front'), eaves=how(eaves, 'mm', 'at', 'at', 'front'), coverage=how(coverage, '%', asks='plot_area'), floor_ratio=how(floor_ratio, 'times the plot', asks='plot_area'),
    building_height=how(building_height, 'mm', asks='pavement'), floor_count=how(floor_count, 'floors', asks='pavement'), fence=how(fence, 'mm'),
    ceiling=how(ceiling, 'mm', 'floors only except'), railing=how(railing, 'mm', 'floors'), door_width=how(door_width, 'mm', 'floors only except'),
    room_area=how(room_area, 'area', 'floors only except total'), room_width=how(room_width, 'mm', 'floors only except'), openings=how(openings, '%', 'floors only except', asks='windows_open'),
    sill=how(sill, 'mm', 'floors height', asks='windows_open'), lift=how(lift, 'mm', asks='pavement'), no_window_on_edge=how(no_window_on_edge, None, 'floors', asks='front'))


def asked(g):
    """Every question that a rule of this guideline can come to, so that a person answers them in one go."""
    out = set()
    for r in g['rules']:
        out |= set(MEASURES[r['measure']].asks if r.get('measure') else ()) | ({'pavement'} if 'height' in r else set())
        for c in (r.get('when'), *(q.get('when') for q in r.get('limits', []))): out |= {'pavement' if k in COUNTED else k for k in c or {}}
    return [k for k in {**FACTS, **g['ask']} if k in out]


def check(m, g, answers=None):
    """What a plan makes of each rule: state is fails, ask, self, fits or away (the rule is not about this plan), with the places that were measured."""
    s, rows = Site(m, g, answers or {}), []
    for r in g['rules']:
        kind, now = r.get('measure'), dict({k: r.get(k, '') for k in ('id', 'title', 'article', 'page', 'text', 'original', 'question', 'note')}, places=[], needs=[], why='', min=None, max=None, unit='')
        rows.append(now)
        try:
            if not s.holds(r.get('when')): now.update(state='away', why='This is for another case.'); continue
            if kind is None: now['state'] = 'self'; continue
            unit = MEASURES[kind].unit; now['unit'] = g.get('areas', 'sq m') if unit == 'area' else unit or ''
            limit = next((q for q in r['limits'] if s.holds(q.get('when'))), None) if unit else {}
            if limit is None: now.update(state='self', why='The guideline gives no size for this case.'); continue
            now.update(min=limit.get('min'), max=limit.get('max'))
            found = MEASURES[kind].do(s, r)
        except Ask as e: now.update(state='ask', needs=[e.args[0]]); continue
        except NoPlot: now.update(state='ask', needs=['plot']); continue
        if not found: now.update(state='fits' if kind in ('lift', 'no_window_on_edge') else 'away', why='' if kind in ('lift', 'no_window_on_edge') else 'There is nothing of this kind in the plan.'); continue
        slack = 1 if unit == 'mm' else .005
        for v in found: v.ok = unit is not None and limit.get('min', -math.inf) - slack <= v.value <= limit.get('max', math.inf) + slack
        now.update(state='fits' if all(v.ok for v in found) else 'fails',
                   places=[dict(text=v.text, value=v.value if unit != 'mm' else round(v.value), at=v.at, story=v.story, ids=v.ids, ok=v.ok) for v in sorted(found, key=lambda v: v.ok)])
    return dict(id=g['id'], name=g['name'], edition=g['edition'], status=g.get('status', ''), source=g['source'], covers=g.get('covers', ''), language=g.get('language', ''), areas=g.get('areas', 'sq m'), rules=rows, plot=s.plot is not None,
                questions=[dict(id=k, **{'text': q['text'], 'choices': q.get('choices'), 'mm': q.get('mm', False), 'value': s.answers.get(k), 'drawn': s.drawn.get(k)}) for k in asked(g) for q in [s.asks[k]]])


def view(m, folder):
    """What Studio shows: the guidelines on this computer, and the result for each that the plan follows."""
    found, wrong = shelf(folder)
    return dict(known=[dict(id=g['id'], name=g['name'], edition=g['edition'], status=g.get('status', ''), rules=len(g['rules'])) for g in found.values()], wrong=wrong, lost=[q['id'] for q in m.guidelines if q['id'] not in found],
                results=[dict(check(m, found[q['id']], q['answers']), chosen=q['edition']) for q in m.guidelines if q['id'] in found])

"""Read a project's plan.yaml, check it, and work out everything the drawing and the tour both need.

All plan coordinates are (x, d) in mm: x to the right and d down from the outer top-left corner.
"""
import math
import re
from collections import deque
from pathlib import Path
from types import SimpleNamespace as NS
import yaml
from shapely import prepare, contains_xy
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union
from .symbols import SYMBOLS

TURN = {'down': 0, 'right': 1, 'up': 2, 'left': 3}       # quarter turns; a symbol's front faces down at 0
DIR = {'down': (0, 1), 'right': (1, 0), 'up': (0, -1), 'left': (-1, 0), 'top': (0, -1), 'bottom': (0, 1)}
CELL, BODY = 100, 190                                     # walking grid, and half the width of a person
KEYS = dict(
    top='name area date accent accent_dark scale ceiling door_height reference outline walls columns doors windows hoods '
        'cladding partitions items rooms labels dimensions context tour start fittings palette sun notes',
    door='at hinge swing double inset outside glass', window='at sill head glazed joints', hood='at sill head',
    partition='line gaps gaps_on_plan thickness', item='type at face added seats size walk_through above_floor plants ends height material chairs', fitting='type at line length height along',
    room='name rects size floor label label_height pin stand look short brightness', dim='across down line from mm suffix tour_only', label='text at height',
    context='lines rects arcs', reference='image mm_per_px origin_px', start='at look')


FITTINGS = dict(track='line', cove='line', pendant='at', downlight='at', aircon='at', panel='at')   # what each ceiling fitting needs

MATERIALS = re.findall(r"(\w+): \{ c: '#", (Path(__file__).parent / 'viewer/scene.js').read_text())


class PlanError(Exception):
    pass


def ft_in(mm):
    """1750 -> 5' 8.9\" (decimal inches, 12.0 carries over to the next foot)."""
    feet, t = divmod(round(mm / 25.4 * 10), 120)
    return f"{feet}' {t / 10:.1f}\""


def load(path):
    try:
        raw = yaml.safe_load(path.read_text()) or {}
    except yaml.YAMLError as e:
        raise PlanError(f'{path} is not valid YAML: {e}')
    return parse(raw, path)


def parse(raw, path):
    bad, warn = [], []

    def number(x):
        return type(x) in (int, float) and abs(x) < 1e100 and math.isfinite(x)


    def keys(o, kind, where, need=()):
        if not isinstance(o, dict):
            bad.append(f'{where}: expected "key: value" settings, got {o!r}'); return False
        for k in set(o) - set(KEYS[kind].split()):
            bad.append(f'{where}: unknown setting "{k}". Allowed: {KEYS[kind]}')
        for k in ('inset', 'sill', 'head', 'thickness', 'height', 'above_floor', 'length', 'label_height'):
            if k in o and not number(o[k]):
                bad.append(f'{where}.{k}: expected a number')
                return False
        for k in need:
            if o.get(k) is None:
                bad.append(f'{where}: "{k}" is missing')
        return all(o.get(k) is not None for k in need)

    def nums(v, n, where):
        if isinstance(v, (list, tuple)) and len(v) in ((n,) if isinstance(n, int) else n) and all(number(a) for a in v):
            return True
        bad.append(f'{where}: expected {n} numbers, got {v!r}'); return False

    def rects(vs, where):
        if not isinstance(vs, list):
            bad.append(f'{where}: expected a list of rectangles')
            return []
        ok = [r for i, r in enumerate(vs or []) if nums(r, 4, f'{where} {i + 1}')]
        for r in ok:
            if r[2] <= r[0] or r[3] <= r[1]:
                bad.append(f'{where} {r}: write rectangles as [left, top, right, bottom]')
        return ok

    def stop():
        if bad:
            raise PlanError(f'{path} has {len(bad)} problem(s):\n' + '\n'.join('  - ' + b for b in bad))

    keys(raw, 'top', 'plan', ('name', 'outline', 'walls', 'rooms'))
    stop()
    for key in 'outline walls rooms columns doors windows hoods partitions items labels dimensions fittings tour notes'.split():
        if key in raw and not isinstance(raw[key], list) and (raw[key] is not None or key in ('outline', 'walls', 'rooms')):
            bad.append(f'{key}: expected a list')
    for key in 'start context reference palette'.split():
        if raw.get(key) is not None and not isinstance(raw[key], dict):
            bad.append(f'{key}: expected key: value settings')
    stop()
    if not raw['rooms']: bad.append('rooms: add at least one room')
    if len(raw['outline']) < 3: bad.append('outline: give at least three points')
    for key in ('ceiling', 'door_height'):
        if key in raw and (not number(raw[key]) or raw[key] <= 0):
            bad.append(f'{key}: expected a positive height in mm')
    stop()
    m = NS(name=str(raw['name']), area=raw.get('area'), date=str(raw.get('date') or ''), path=path, warnings=warn,
           accent=raw.get('accent', '#0a5fd0'), accent_dark=raw.get('accent_dark', '#7db4ff'), scale=raw.get('scale'),
           ceiling=raw.get('ceiling', 2700), door_height=raw.get('door_height', 2100), columns=[], doors=[], windows=[], hoods=[],
           partitions=[], items=[], rooms=[], dims=[], reference=raw.get('reference'))
    for c in ('accent', 'accent_dark'):
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', str(getattr(m, c))):
            bad.append(f'{c}: use a colour such as "#0a5fd0"')
    m.palette = raw.get('palette') or {}
    for k, v in m.palette.items() if isinstance(m.palette, dict) else [(m.palette, '')]:
        if k not in MATERIALS: bad.append(f'palette: unknown material "{k}". Available: {", ".join(MATERIALS)}')
        elif not re.fullmatch(r'#[0-9a-fA-F]{6}', str(v)): bad.append(f'palette: {k} needs a colour such as "#c2a37d"')
    m.sun = raw.get('sun') or [-15.8, 15, 13.4]
    if nums(m.sun, 3, 'sun') and m.sun[1] <= 0: bad.append('sun: the middle number is the height and must be above 0')
    m.outline = [p for i, p in enumerate(raw['outline']) if nums(p, 2, f'outline point {i + 1}')]
    stop()
    shell = Polygon(m.outline)
    if not shell.is_valid or len(m.outline) < 3:
        bad.append('outline: the points cross over each other'); stop()
    if shell.bounds[0] != 0 or shell.bounds[1] != 0:
        bad.append(f'outline: the left and top edges must be at 0, they are at {shell.bounds[:2]}')
    m.width, m.depth = shell.bounds[2:]

    def point(o, key, where, inside=False):
        if key in o and nums(o[key], 2, f'{where}.{key}') and inside:
            x, d = o[key]
            if not (0 <= x < m.width and 0 <= d < m.depth):
                bad.append(f'{where}.{key}: point must be within the plan bounds')

    m.gross = shell.area / 1e6
    m.area = str(m.area or f'{m.gross:.0f} Sqm / {m.gross * 10.7639:.0f} Sqft')
    m.walls = rects(raw['walls'], 'wall')
    for i, c in enumerate(raw.get('columns') or []):
        if nums(c, (3, 4), f'column {i + 1}'):
            m.columns.append([*c, c[2]] if len(c) == 3 else list(c))

    for i, o in enumerate(raw.get('doors') or []):
        w = f'door {i + 1}'
        if not keys(o, 'door', w, ('at', 'swing')) or not rects([o['at']], w):
            continue
        at, v = o['at'], o['swing'] in ('left', 'right')
        dbl, frame = bool(o.get('double')), 80 if o.get('double') else 50
        if o['swing'] not in tuple(TURN):
            bad.append(f'{w}: swing must be up, down, left or right'); continue
        sides = ('top', 'bottom') if v else ('left', 'right')
        if not dbl and o.get('hinge') not in sides:
            bad.append(f'{w}: a door that swings {o["swing"]} needs hinge: {sides[0]} or {sides[1]}'); continue
        s, inset = DIR[o['swing']], o.get('inset', 0)
        a, b = (at[1], at[3]) if v else (at[0], at[2])
        face = (at[2] if s[0] > 0 else at[0]) if v else (at[3] if s[1] > 0 else at[1])
        face -= sum(s) * inset
        leaves = []
        for h in (sides if dbl else (o['hinge'],)):
            first = h == sides[0]
            u, n = (a if first else b), 1 if first else -1
            leaves.append(dict(h=[face, u] if v else [u, face], open=list(s), shut=[0, n] if v else [n, 0],
                               w=(b - a) / (2 if dbl else 1), glass=bool(o.get('glass', dbl))))
        hole = [at[0], at[1] - frame, at[2], at[3] + frame] if v else [at[0] - frame, at[1], at[2] + frame, at[3]]
        m.doors.append(NS(at=at, hole=hole, v=v, frame=frame, leaves=leaves, double=dbl, outside=bool(o.get('outside'))))
    for i, o in enumerate(raw.get('windows') or []):
        w = f'window {i + 1}'
        if keys(o, 'window', w, ('at',)) and rects([o['at']], w):
            g = bool(o.get('glazed'))
            s, h = o.get('sill', 100 if g else 900), o.get('head', m.ceiling - 200 if g else m.door_height)
            if not 0 <= s < h <= m.ceiling:
                bad.append(f'{w}: sill {s} and head {h} must fit under the {m.ceiling} ceiling'); continue
            m.windows.append(NS(at=o['at'], sill=s, head=h, glazed=g, joints=o.get('joints') or [], v=o['at'][3] - o['at'][1] > o['at'][2] - o['at'][0]))
    for i, o in enumerate(raw.get('hoods') or []):
        if keys(o, 'hood', f'hood {i + 1}', ('at',)) and rects([o['at']], f'hood {i + 1}'):
            m.hoods.append(NS(at=o['at'], sill=o.get('sill', 250), head=o.get('head', 2400)))
    m.cladding = raw.get('cladding') or []
    for i, o in enumerate(raw.get('partitions') or []):
        w = f'partition {i + 1}'
        if keys(o, 'partition', w, ('line',)) and nums(o['line'], 4, w):
            L = o['line']
            if L[0] != L[2] and L[1] != L[3]:
                bad.append(f'{w}: must run straight across or straight down'); continue
            axis = int(L[0] == L[2])
            end = L[axis + 2]
            previous = L[axis]
            if previous >= end:
                bad.append(f'{w}: draw from left to right or top to bottom')
                continue
            gaps = o.get('gaps') or []
            if not isinstance(gaps, list):
                bad.append(f'{w}: gaps must be a list of pairs')
                continue
            if not all(nums(gap, 2, f'{w} gap') for gap in gaps): continue
            for a, b in sorted(gaps):
                if not previous <= a < b <= end:
                    bad.append(f'{w}: gaps must fit within the partition without overlapping')
                previous = b
            m.partitions.append(NS(line=L, v=bool(axis), gaps=sorted(gaps), drawn=o.get('gaps_on_plan', True), thickness=o.get('thickness', 0)))
    for i, o in enumerate(raw.get('items') or []):
        w = f'item {i + 1}'
        if not keys(o, 'item', w, ('type', 'at')):
            continue
        t, at = o['type'], o['at']
        if not isinstance(t, str) or t not in SYMBOLS:
            bad.append(f'{w}: unknown type "{t}". Available: {", ".join(sorted(SYMBOLS))}'); continue
        if not nums(at, (2, 4) if t == 'plant' else 4, w): continue
        if 'size' in o and (not number(o['size']) or o['size'] <= 0):
            bad.append(f'{w}: size must be a positive number')
            continue
        if 'seats' in o and (type(o['seats']) is not int or o['seats'] < 1):
            bad.append(f'{w}: seats must be a positive integer')
            continue
        if t == 'plant' and len(at) == 2:
            r = 240 * o.get('size', 1)
            at = [at[0] - r, at[1] - r, at[0] + r, at[1] + r]
        if not rects([at], f'{w} ({t})') or o.get('face', 'down') not in tuple(TURN):
            if o.get('face', 'down') not in tuple(TURN): bad.append(f'{w} ({t}): face must be up, down, left or right')
            continue
        r = TURN[o.get('face', 'down')]
        a, b = at[2] - at[0], at[3] - at[1]
        opts = {k: o[k] for k in ('seats', 'size', 'above_floor', 'plants', 'ends', 'height', 'material', 'chairs') if k in o}
        if opts.get('chairs', 'office') not in ('office', 'dining'): bad.append(f'{w} ({t}): chairs must be office or dining')
        if opts.get('material', 'oak') not in MATERIALS: bad.append(f'{w} ({t}): unknown material "{opts["material"]}". Available: {", ".join(MATERIALS)}')
        added = bool(o.get('added'))
        m.items.append(NS(type=t, at=at, x=(at[0] + at[2]) / 2, d=(at[1] + at[3]) / 2, w=b if r % 2 else a, l=a if r % 2 else b,
                          turn=r, opts=opts, added=added, solid=not (added or t == 'rug' or o.get('walk_through'))))

    solid_walls = unary_union([box(*r) for r in m.walls] + [box(*w.at) for w in m.windows])
    names = set()
    for i, o in enumerate(raw['rooms']):
        w = f'room {i + 1}'
        if not keys(o, 'room', w, ('name', 'rects')):
            continue
        w, rs = f'room "{o["name"]}"', rects(o['rects'], f'room "{o["name"]}" rect')
        if not rs:
            bad.append(f'{w}: give at least one rectangle')
            continue
        if not isinstance(o['name'], str) or not o['name'].strip():
            bad.append(f'{w}: give a non-empty text name')
            continue
        for key in ('stand', 'pin', 'look'):
            point(o, key, w, key == 'stand')
        if o['name'] in names: bad.append(f'{w}: name used twice')
        names.add(o['name'])
        size = None
        if o.get('size'):
            if not isinstance(o['size'], list) or len(o['size']) != 2:
                bad.append(f'{w}: size needs two values')
                continue
            size = []
            whole = [min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs)]
            for k, v in enumerate(o['size']):               # must match the main rect or the whole room
                q = re.fullmatch(r'(~?)(\d+)', str(v))
                if not q: bad.append(f'{w}: size must look like [5000, ~3900], where ~ means scaled from the image'); break
                real = [r[k + 2] - r[k] for r in (rs[0], whole)]
                if all(abs(int(q[2]) - n) > 5 for n in real): bad.append(f'{w}: size says {v} but its rects measure {real[0]:g}')
                size.append([int(q[2]), not q[1]])
        U = unary_union([box(*r) for r in rs])
        if U.difference(shell).area > 1e4: bad.append(f'{w}: part of it lies outside the outline')
        if U.intersection(solid_walls).area > 5e4: warn.append(f'{w}: overlaps a wall by {U.intersection(solid_walls).area / 1e6:.2f} sq m')
        c = [(rs[0][0] + rs[0][2]) / 2, (rs[0][1] + rs[0][3]) / 2]
        B = U.bounds
        if not isinstance(o.get('brightness', 1), (int, float)) or not .3 <= o.get('brightness', 1) <= 3: bad.append(f'{w}: brightness must be between 0.3 and 3 (1 is normal)'); continue
        m.rooms.append(NS(name=str(o['name']), rects=rs, size=size, box=[round(B[2] - B[0]), round(B[3] - B[1])], area=round(U.area / 1e6, 2),
                          tile=o.get('floor') == 'tile', label=o.get('label', str(o['name']).upper()), label_height=o.get('label_height', 220),
                          pin=o.get('pin', c), stand=o.get('stand', c), look=o.get('look'), U=U, short=str(o['short']) if o.get('short') else None, brightness=o.get('brightness', 1)))
    m.labels = [NS(text=str(o['text']), at=o['at'], height=o.get('height', 220)) for i, o in enumerate(raw.get('labels') or [])
                if keys(o, 'label', f'label {i + 1}', ('text', 'at'))]
    for i, o in enumerate(raw.get('dimensions') or []):
        w = f'dimension {i + 1}'
        if not keys(o, 'dim', w, ('line', 'mm')): continue
        if ('across' in o) == ('down' in o): bad.append(f'{w}: give either across: [x1, x2] or down: [d1, d2]'); continue
        v = 'down' in o
        span = o['down' if v else 'across']
        if not nums(span, 2, w) or not nums([o['line'], o['mm']], 2, f'{w} line and mm'): continue
        a, b = span
        if abs(abs(b - a) - o['mm']) > .01:
            bad.append(f'{w}: the plan says {o["mm"]} but {"down" if v else "across"} [{a}, {b}] measures {abs(b - a):g}. Fix the positions, not the number')
        f = o.get('from', 0); f = f if isinstance(f, list) else [f, f]
        if not nums(f, 2, f'{w} from'): continue
        m.dims.append(NS(v=v, a=a, b=b, line=o['line'], ext=f, mm=o['mm'], suffix=str(o.get('suffix', '')), tour_only=bool(o.get('tour_only'))))
    ctx = raw.get('context') or {}
    keys(ctx, 'context', 'context')
    m.context = NS(lines=ctx.get('lines') or [], rects=ctx.get('rects') or [], arcs=ctx.get('arcs') or [])
    m.tour = raw.get('tour') or [r.name for r in m.rooms]
    for t in m.tour:
        if not isinstance(t, str) or t not in names: bad.append(f'tour: there is no room called "{t}"')
    if m.reference is not None: keys(m.reference, 'reference', 'reference', ('image', 'mm_per_px', 'origin_px'))
    stop()

    # height bands: the solid wall shape between each pair of heights where something changes
    ops = [(d.hole, 0, m.door_height) for d in m.doors] + [(w.at, w.sill, w.head) for w in m.windows]
    cuts = sorted({0, 900, m.ceiling, *(z for o in ops for z in o[1:])})
    m.bands = []
    for z0, z1 in zip(cuts, cuts[1:]):
        g = solid_walls.difference(unary_union([box(*o[0]) for o in ops if o[1] <= z0 and o[2] >= z1]))
        m.bands.append((z0, z1, polys(g)))
    m.wall_shape = unary_union([box(*r) for r in m.walls]).difference(unary_union([box(*o[0]) for o in ops]))

    # where a person can stand: a grid of free cells
    doorways = [box(*d.at) for d in m.doors if not d.outside]
    stuff = [solid_walls.difference(unary_union(doorways))] + [box(x - w / 2, d - l / 2, x + w / 2, d + l / 2) for x, d, w, l in m.columns]
    stuff += [box(*i.at) for i in m.items if i.solid]
    for p in m.partitions:
        a, b = (p.line[1], p.line[3]) if p.v else (p.line[0], p.line[2])
        p.segs = []
        for g0, g1 in [*p.gaps, [b, b]]:
            if g0 - a > 1: p.segs.append([a, g0])
            a = g1
        stuff += [(LineString([(p.line[0], u), (p.line[0], v)] if p.v else [(u, p.line[1]), (v, p.line[1])])).buffer(1 + p.thickness / 2) for u, v in p.segs]
    free = shell.buffer(-BODY).difference(unary_union(stuff).buffer(BODY))
    prepare(free)
    m.nx, m.ny = int(m.width // CELL), int(m.depth // CELL)
    cells = [bool(contains_xy(free, (i + .5) * CELL, (j + .5) * CELL)) for j in range(m.ny) for i in range(m.nx)]
    if not any(cells): raise PlanError('There is no free floor to walk on. Check the walls and the outline.')
    near = lambda p: min((k for k in range(len(cells)) if cells[k]), key=lambda k: ((k % m.nx + .5) * CELL - p[0]) ** 2 + ((k // m.nx + .5) * CELL - p[1]) ** 2)
    st = raw.get('start') or {}
    keys(st, 'start', 'start')
    point(st, 'at', 'start', True)
    point(st, 'look', 'start')
    stop()
    first = next(r for r in m.rooms if r.name == m.tour[0])
    m.start = dict(at=st.get('at', first.stand), look=st.get('look', first.pin))
    def center(k):
        return [(k % m.nx + .5) * CELL, (k // m.nx + .5) * CELL]

    def cell_at(p):
        x, y = (int(v // CELL) for v in p)
        return y * m.nx + x if 0 <= x < m.nx and 0 <= y < m.ny else None

    s = cell_at(m.start['at'])
    if s is None or not cells[s]:
        s = near(m.start['at'])
        m.start['at'] = center(s)
        warn.append(f"start.at: moved to free floor at {m.start['at']}")
    seen, q = {s}, deque([s])
    while q:
        u = q.popleft()
        for v, ok in ((u - 1, u % m.nx), (u + 1, u % m.nx < m.nx - 1), (u - m.nx, u >= m.nx), (u + m.nx, u < len(cells) - m.nx)):
            if ok and cells[v] and v not in seen: seen.add(v); q.append(v)
    for r in m.rooms:
        c = cell_at(r.stand)
        if c not in seen or not contains_xy(r.U, *r.stand):
            # Prefer reachable floor inside this room, even if a hallway is nearer.
            prepare(r.U)
            candidates = [k for k, open_cell in enumerate(cells) if open_cell and contains_xy(r.U, *center(k))]
            if not candidates:
                raise PlanError(f'room "{r.name}": no free standing spot inside it. Check furniture and walls')
            c = min(candidates, key=lambda k: (k not in seen, math.dist(center(k), r.stand)))
            r.stand = center(c)
        if c not in seen:
            warn.append(f'room "{r.name}": cannot be reached on foot from the start. Add a door or gap, or check what blocks the way')
        if r.look is None:                                  # look at the far corner of the main rect
            q = r.rects[0]
            r.look = max(([q[0], q[1]], [q[2], q[1]], [q[0], q[3]], [q[2], q[3]]), key=lambda k: (k[0] - r.stand[0]) ** 2 + (k[1] - r.stand[1]) ** 2)
    m.runs, last = [], False                                # run lengths, blocked first
    for c in cells:
        if not m.runs or c != last:
            if not m.runs and c: m.runs.append(0)
            m.runs.append(0)
        m.runs[-1] += 1; last = c
    m.fittings = []
    for i, o in enumerate(raw.get('fittings') or []):
        w = f'fitting {i + 1}'
        if not keys(o, 'fitting', w, ('type',)): continue
        need = FITTINGS.get(str(o['type']))
        if not need: bad.append(f'{w}: unknown type "{o["type"]}". Available: {", ".join(FITTINGS)}'); continue
        if o.get(need) is None: bad.append(f'{w} ({o["type"]}): "{need}" is missing'); continue
        if not nums(o[need], 4 if need == 'line' or o['type'] == 'panel' else 2, f'{w} ({o["type"]})'): continue
        if need == 'line' and (o['line'][0] != o['line'][2] and o['line'][1] != o['line'][3] or o['line'][2] < o['line'][0] or o['line'][3] < o['line'][1]):
            bad.append(f'{w}: the line must run straight, from left to right or from top to bottom'); continue
        if o.get('along', 'across') not in ('across', 'down'): bad.append(f'{w}: along must be across or down'); continue
        m.fittings.append({**{k: o[k] for k in ('type', need, 'length', 'height') if k in o}, **({'v': 1} if o.get('along') == 'down' else {})})
    stop()
    if raw.get('fittings') is None:                         # none given: tracks in larger rooms, downlights in small ones
        for r in m.rooms:
            for a, b, c, e in r.rects:
                if (c - a) * (e - b) < 1.5e6: continue
                if (c - a) * (e - b) > 9e6:
                    v, long, short = e - b > c - a, max(c - a, e - b), min(c - a, e - b)
                    for j in range(n := max(1, round(short / 2800))):
                        u = (a if v else b) + short * (j + .5) / n
                        m.fittings.append(dict(type='track', line=[u, b + 400, u, e - 400] if v else [a + 400, u, c - 400, u]))
                else:
                    nx, ny = max(1, round((c - a) / 1800)), max(1, round((e - b) / 1800))
                    m.fittings += [dict(type='downlight', at=[a + (c - a) * (i + .5) / nx, b + (e - b) * (j + .5) / ny]) for i in range(nx) for j in range(ny)]
    # extents including dimension lines, for the sheet and the top view
    xs = [0, m.width] + [d.line for d in m.dims if d.v]
    ds = [0, m.depth] + [d.line for d in m.dims if not d.v]
    m.extent = [min(xs), min(ds), max(xs), max(ds)]
    m.notes = [re.sub(r'\{(\d+)\}', lambda q: f'{q[1]} mm ({ft_in(int(q[1]))})', str(n)) for n in raw.get('notes') or []]
    return m


def polys(g):
    return [[[[round(x, 1), round(d, 1)] for x, d in r.coords[:-1]] for r in (q.exterior, *q.interiors)]
            for q in getattr(g, 'geoms', [g]) if q.geom_type == 'Polygon' and not q.is_empty]

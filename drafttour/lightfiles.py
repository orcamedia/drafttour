"""Light files: how the light of a lamp spreads, as its maker measured it. IES (LM-63) and EULUMDAT (.ldt) files.

A plan names them under light_files, and a lamp takes one with light_file. editor/lightfile.js reads and measures them in the same way.
Kept in the plan as {lumens, v, h, cd}: v are angles up from straight down (0 to 180), h are angles around the lamp (0, or 24 of them), counted
against the clock as seen from above, and cd has the brightness in candela, one row for each h.
"""
import functools
import math
import re
from pathlib import Path

V = [*range(91), *range(95, 181, 5)]                       # degrees: fine below the lamp, where a narrow beam is
AROUND = 24                                                # directions around a lamp whose light is not the same all around
LUMENS = 800                                               # the light of a usual downlight, which viewer/scene.js draws with a strength of 14
MOST = 300_000                                             # lumens, and bytes of a file
TAKES = 'downlight', 'track', 'pendant', 'wall_light'
NAME = re.compile(r'[^\s/\\][^/\\\n]{0,59}')


class Wrong(ValueError): pass


def _numbers(text):
    try: out = [float(v) for v in re.split(r'[\s,]+', text.strip()) if v]
    except ValueError: raise Wrong('it has text where numbers belong') from None
    if not all(math.isfinite(v) for v in out): raise Wrong('it has text where numbers belong')
    return out


def _between(xs, ys, x):
    """The value at x, on straight lines between the points. Nothing outside them."""
    if x < xs[0] - 1e-6 or x > xs[-1] + 1e-6: return 0.
    for i in range(1, len(xs)):
        if x <= xs[i]:
            a, b = xs[i - 1], xs[i]
            return ys[i] if b <= a else max(0., ys[i - 1] + (ys[i] - ys[i - 1]) * max(0, x - a) / (b - a))
    return ys[-1]


def _whole(v, h, rows):
    """The same light at our own angles. h: from 0 up to 0, 90, 180 or 360, or from 90 to 270."""
    if any(b <= a for q in (v, h) for a, b in zip(q, q[1:])) or v[0] < 0 or v[-1] > 180 or h[0] < 0 or h[-1] > 360: raise Wrong('its angles are not in order')
    if not (len(h) == 1 or h[0] == 0 and h[-1] in (90, 180) or h[0] == 0 and h[-1] > 270 or (h[0], h[-1]) == (90, 270)): raise Wrong('its angles do not go around the lamp')
    if h[0] == 0 and 270 < h[-1] < 360: h, rows = [*h, 360], [*rows, rows[0]]
    if any(x < 0 for r in rows for x in r): raise Wrong('it has a brightness below zero')
    def at(a):
        if len(h) == 1: return 0
        if h[0] == 90: return a if 90 <= a <= 270 else (180 - a) % 360
        if h[-1] <= 180 and a > 180: a = 360 - a
        if h[-1] == 90 and a > 90: a = 180 - a
        return a
    even = [[_between(v, r, a) for a in V] for r in rows]
    around = [0] if len(h) == 1 else [i * 360 / AROUND for i in range(AROUND)]
    cd = [even[0] if len(h) == 1 else [_between(h, [r[k] for r in even], at(a)) for k in range(len(V))] for a in around]
    top = max(max(r) for r in cd)
    if top <= 0: raise Wrong('it gives no light')
    if all(max(q) - min(q) <= top * .02 for q in zip(*cd)): cd, around = [[sum(q) / len(q) for q in zip(*cd)]], [0]      # the same all around
    cd = [[int(x + .5) if x >= 100 else math.floor(x * 10 + .5) / 10 for x in r] for r in cd]
    out = dict(v=V, h=around, cd=cd)
    lumens = sum(light(out))
    if not 1 <= lumens <= MOST: raise Wrong(f'it gives {lumens:.0f} lumens. A lamp gives 1 to {MOST}')
    return dict(lumens=math.floor(lumens + .5), **out)


def _ies(text):
    found = re.search(r'^[ \t]*TILT[ \t]*=[ \t]*(\S+)[^\n]*\n', text, re.M | re.I)
    if not found: raise Wrong('it is not a light file: it has no TILT line')
    n = _numbers(text[found.end():])
    if found[1].upper() == 'INCLUDE':
        if len(n) < 2: raise Wrong('it stops too early')
        n = n[2 + 2 * int(n[1]):]
    elif found[1].upper() != 'NONE': raise Wrong('its TILT is in another file, which is not here')
    if len(n) < 13: raise Wrong('it stops too early')
    nv, nh, kind, scale = int(n[3]), int(n[4]), int(n[5]), n[2] * n[10]
    if kind != 1: raise Wrong('it is measured as a floodlight (type A or B). Ask the maker for a type C file')
    if not (2 <= nv <= 2000 and 1 <= nh <= 1000): raise Wrong('its angles are missing')
    n = n[13:]
    if len(n) < nv + nh + nv * nh: raise Wrong('it stops too early')
    cd = n[nv + nh:]
    return _whole(n[:nv], n[nv:nv + nh], [[x * scale for x in cd[i * nv:(i + 1) * nv]] for i in range(nh)])


def _ldt(text):
    lines = [q.strip().replace(',', '.') for q in text.splitlines()]
    def num(i):
        try: return float(lines[i])
        except (ValueError, IndexError): raise Wrong('it stops too early, or has text where numbers belong') from None
    same, mc, ng, sets = int(num(2)), int(num(3)), int(num(5)), int(num(25))
    if not (0 <= same <= 4 and 1 <= mc <= 1000 and 2 <= ng <= 2000 and 1 <= sets <= 20): raise Wrong('it is not a light file')
    first = 26 + 6 * sets + 10
    planes = {0: mc, 1: 1, 2: mc // 2 + 1, 3: mc // 2 + 1, 4: mc // 4 + 1}[same]
    c, g, at = [num(first + i) for i in range(mc)], [num(first + mc + i) for i in range(ng)], first + mc + ng
    if len(lines) < at + planes * ng: raise Wrong('it stops too early')
    rows, flux = [[num(at + i * ng + k) * num(23) for k in range(ng)] for i in range(planes)], num(28)
    if same == 1: h = [0]
    elif same == 3:                                        # written from C270 through C0 to C90, the mirror image of C270 through C180 to C90
        rows, h = rows[::-1], [90 + i * 180 / (planes - 1) for i in range(planes)]
    elif same in (2, 4): h = [i * (180 if same == 2 else 90) / (planes - 1) for i in range(planes)]
    else: h = c
    times = lambda k: [[x * k for x in r] for r in rows]
    if num(26) >= 0: return _whole(g, h, times(flux / 1000))      # candela for each 1000 lumens of the lamp in it
    if flux <= 0: return _whole(g, h, rows)
    plain = _whole(g, h, times(1000 / max(map(max, rows)) if max(map(max, rows)) > 0 else 1))      # less than no lamps: the lumens are those of the whole fitting. Some
    adds = sum(light(plain)) * max(map(max, rows)) / 1000                                          # programs write plain candela then, so what they add up to decides
    return _whole(g, h, times(1 if abs(math.log(adds / flux)) < abs(math.log(adds / 1000)) else flux / 1000))


def parse(text):
    """What is in a light file, or Wrong with the reason."""
    if len(text) > MOST: raise Wrong('it is too large for a light file')
    text = text.lstrip('\ufeff').replace('\r\n', '\n').replace('\r', '\n')
    return _ies(text) if re.search(r'^[ \t]*TILT[ \t]*=', text, re.M | re.I) or text.startswith('IES') else _ldt(text)


def light(q):
    """(lumens downwards, lumens upwards)."""
    v, out = q['v'], [0., 0.]
    for i in range(1, len(v)):
        band = 2 * math.pi * (math.cos(math.radians(v[i - 1])) - math.cos(math.radians(v[i])))
        out[v[i] > 90] += band * sum((r[i - 1] + r[i]) / 2 for r in q['cd']) / len(q['cd'])
    return out


def _shapes():
    """How strong each of our own patterns is: v degrees up from straight down and h degrees around the lamp."""
    rad, cos = math.radians, lambda a: math.cos(math.radians(a))
    spot = lambda v, half: math.exp(-math.log(2) * (v / half) ** 2)                      # half as strong at so many degrees
    edge = lambda v, at, soft: 1 / (1 + math.exp((v - at) / soft))
    def washer(v, h):                                                                     # as bright at every height of a wall: 1 / to³, where to is how much of a ray goes to the wall
        to, along = math.sin(rad(v)) * cos(h), math.sin(rad(v)) * math.sin(rad(h))
        low = max(0., min(1., to / .36)) ** 2                                             # nearly straight down, where the floor begins
        return (low / max(to, .36) ** 3 * math.exp(-(along / max(to, .36) / .9) ** 2) + .6 * cos(v)) * edge(v, 78, 2.5)
    return {
        'narrow spot': lambda v, h: spot(v, 7.5) + .008 * cos(v),
        'soft spot': lambda v, h: spot(v, 18) + .02 * cos(v),
        'scallop': lambda v, h: math.exp(-(v / 17) ** 2) + .17 * math.exp(-((v - 37) / 6) ** 2) + .013 * cos(v),      # a bright middle and a ring around it
        'even floor': lambda v, h: edge(v, 40, 2.5) / cos(min(v, 60)) ** 3,              # stronger to the sides, so that the floor is as bright there
        'wall washer': washer,
        'up and down': lambda v, h: spot(min(v, 180 - v), 13),
    }


@functools.cache
def patterns():
    """{name: light} of the patterns that come with DraftTour, each with the 800 lumens of an ordinary lamp. Plans name them, so one that has
    been in a release never changes: a better one gets a new name."""
    out = {}
    for name, f in _shapes().items():
        hs = [i * 360 / AROUND for i in range(AROUND)] if name == 'wall washer' else [0]
        cd = [[f(v, h) if v < 90 or name == 'up and down' else 0. for v in V] for h in hs]
        k = LUMENS / sum(light(dict(v=V, h=hs, cd=cd)))
        out[name] = _whole(V, hs, [[x * k for x in r] for r in cd])
    return out


def cone(q):
    """How wide the light below the lamp is where it is half as strong as at its strongest, in degrees: for the walking tour, which has cones only."""
    even = [sum(r[i] for r in q['cd']) / len(q['cd']) for i in range(91)]
    top = max(even)
    return min(120, max(8, 2 * max((i for i in range(91) if even[i] >= top / 2), default=60)))


def read(raw, home, bad):
    """{name: light}: our own patterns and what the plan has, which goes first where the names are the same. A file beside the plan is given by its name, one that came through Studio is in the plan itself."""
    if raw is None: return {**patterns()}
    if not isinstance(raw, dict): bad.append('light_files: expected name: file, such as spot: lamps/spot.ies'); return {}
    out = {**patterns()}
    for name, q in raw.items():
        w = f'light_files: {name}'
        if not isinstance(name, str) or not NAME.fullmatch(name): bad.append(f'{w}: give it a name of up to 60 letters'); continue
        if isinstance(q, str):
            path = (Path(home) / q).resolve()
            if Path(q).suffix.lower() not in ('.ies', '.ldt') or not path.is_relative_to(Path(home).resolve()): bad.append(f'{w}: give an .ies or .ldt file in the folder of the plan'); continue
            try: out[name] = parse(path.read_bytes()[:MOST + 1].decode('utf-8', 'replace'))
            except OSError: bad.append(f'{w}: there is no file {q}')
            except Wrong as e: bad.append(f'{w}: {q}: {e}')
            continue
        good = isinstance(q, dict) and set(q) == {'lumens', 'v', 'h', 'cd'} and q['v'] == V and q['h'] in ([0], [i * 360 / AROUND for i in range(AROUND)]) and isinstance(q['cd'], list) and len(q['cd']) == len(q['h']) \
            and all(isinstance(r, list) and len(r) == len(V) and all(type(x) in (int, float) and 0 <= x < 1e8 for x in r) for r in q['cd'])
        lumens = sum(light(q)) if good else 0
        if not 1 <= lumens <= MOST: bad.append(f'{w}: expected an .ies or .ldt file, or what Studio wrote'); continue
        out[name] = {**q, 'lumens': math.floor(lumens + .5)}
    return out


def problem(o, files):
    """What is wrong with the light_file and light_turn of a lamp."""
    if 'light_turn' in o and (type(o['light_turn']) not in (int, float) or not 0 <= o['light_turn'] < 360): return 'light_turn must be from 0 to 359 degrees, clockwise on the plan'
    if 'light_turn' in o and 'light_file' not in o: return 'light_turn goes with light_file'
    if 'light_file' in o and (not isinstance(o['light_file'], str) or o['light_file'] not in files): return f'there is no light file "{o["light_file"]}". ' + f'There are {", ".join(files)}. Add others under light_files'
    if 'light_file' in o and 'beam' in o: return 'give a beam or a light_file, not both'


def data(files, used):
    """What the tour and the renderers need of the files that lamps use."""
    out = {}
    for name in sorted(used & set(files)):
        down, up = light(files[name])
        out[name] = {**files[name], 'down': round(down, 1), 'up': round(up, 1), 'cone': cone(files[name])}
    return out


def gain(q, up):
    """How much brighter than an even lamp of the same light it is, for every degree away from its axis (0 to 90) and every direction around: rows as in cd."""
    lumens, out = q['up'] if up else q['down'], []
    for r in q['cd']:
        out.append([math.pi * _between(q['v'], r, 180 - a if up else a) / lumens / max(math.cos(math.radians(a)), .02) for a in range(91)])
    return out


def write(path, q, up):
    """An .ies file with gain(), for the reader of Cycles, which takes candela to watts by itself."""
    rows, scale = gain(q, up), 177.83 / (4 * math.pi)
    rows, h = (rows, [0]) if len(rows) == 1 else ([*rows, rows[0]], [*q['h'], 360])
    lines = ['IESNA:LM-63-2002', '[TEST] DraftTour', 'TILT=NONE', f'1 1 1 91 {len(h)} 1 2 0 0 0', '1 1 1', ' '.join(map(str, range(91))), ' '.join(f'{a:g}' for a in h)]
    Path(path).write_text('\n'.join(lines + [' '.join(f'{x * scale:.6g}' for x in r) for r in rows]) + '\n', encoding='ascii')


def prepare(folder, lamps, files):
    """Give each lamp that has a light file the .ies file to draw it with, and the directions its angles start from."""
    made = {}
    for l in lamps:
        if not l.get('file'): continue
        key = l['file'], l['up']
        if key not in made:
            made[key] = f'lamp-{len(made)}.ies'
            write(Path(folder) / made[key], files[key[0]], key[1])
        l['ies'], (l['a0'], l['a90']) = made[key], axes(l)


def axes(lamp):
    """The two directions that a renderer measures the angles from: that of h = 0, and that of h = 90."""
    x, z = lamp['c0']
    return (x, 0., z), (z, 0., -x)                         # against the clock as seen from above, with z down the plan

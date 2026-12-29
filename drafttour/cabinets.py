"""Units of a kitchen run with a size of their own: {unit: base_unit, width: 450}. In millimetres, shared with the
offline cabinetry designer. The cabinets are drawn to size (viewer/things.js); appliances come from the library."""
import json
import math
import re

from . import photofinish

DRAWN = dict(base_unit=600, drawer_unit=600, tall_unit=600, wall_unit=350, filler=600, side_panel=600, wall_filler=350)        # how deep they are
BOARDS = dict(filler=50, side_panel=18, wall_filler=50)  # plain boards between units, with the width they normally have. They are not in the library
SPLIT = dict(base_unit='doors', drawer_unit='drawers', tall_unit='doors', wall_unit='doors')      # what their front can be divided into
TOWERS = ('tall_oven', 'fridge')                         # built in when they get a height: cupboards fill what is above them
HOBS = 'gas_hob', 'induction_hob'
INSIDE = 'hanging', 'double_hanging', 'shelves', 'hanging_drawers'      # a wardrobe that shows what is in it: open, or behind glass when it gets doors
WITH = dict(base_unit=HOBS, drawer_unit=HOBS, wall_unit=('glass_doors', 'framed_glass', 'open_shelves', 'hood'), tall_unit=INSIDE, tall_oven=('black_oven',), oven_unit=('black_oven',), fridge=('black_doors', 'black_bottom_freezer'))      # what a unit can be made with
MARKS = dict(gas_hob='G', induction_hob='I', glass_doors='V', framed_glass='R', black_oven='K', open_shelves='O', hood='E', black_doors='B', black_bottom_freezer='F', hanging='H', double_hanging='D', shelves='S', hanging_drawers='L')      # the same in the name of a block
HOB = 500                                                # the least width under a hob
WALL = 1500                                              # where wall units start above the floor, unless the run has a wall_start or the unit a start
LIMITS = dict(width=(150, 1200), board=(10, 150), niche=(100, 600), top_drawers=(1, 2), doors=(1, 4), drawers=(1, 5), wall=(300, 1500), tall=(1800, 3600), start=(1000, 2400), stretch=(.65, 1.5))
COLOURS = 'base wall tall worktop splashback plinth'.split()
FILLER = 50                                              # the least board beside a corner, so that doors around it can open
JOINED = dict(depth=(350, 900), tall_depth=(350, 900), overhang=(20, 600), splashback=(50, 600), plinth=(60, 200), top_panel=(10, 400), hood=(500, 1500), bar=(1000, 1200), wall_start=(1000, 2400))
HANDLES = 'bar', 'channel', 'brass'                      # a slim black bar, a short brass one, or none: fronts end below a gap to put your fingers in
TALL = 'tall_unit', 'side_panel', *TOWERS
LOW = 'base_unit', 'drawer_unit', 'filler', 'sink_unit', 'oven_unit', 'dishwasher', 'washing_machine'      # what fits under the worktop of an island
ENDS = dict(panel=20, waterfall=30)                      # how thick the closed ends of an island are
HOOD, FLUE = 1650, 250                                   # where a hood above an island starts, and the least height it needs up to the ceiling
KNEES, UPSTAND = 150, 40                                 # the least overhang under a raised bar, and how thick the panel is that carries it
LOOK = 'handles', 'plinth', 'under_lights', 'top_panel', 'wood'        # how a whole run is finished


class CabinetError(Exception):
    pass


def unit(u, size):
    """[name, width, how it is made] of a unit written with settings. size: the real size of that model."""
    name = u.get('unit')
    if not isinstance(name, str): raise CabinetError('a unit with settings needs its name, such as {unit: base_unit, width: 450}')
    allowed = {'unit', 'width'} | ({SPLIT[name]} if name in SPLIT else set()) | ({'height'} if name in ('wall_unit', 'wall_filler', *TALL) else set()) | {'base_unit': {'drawers'}, 'wall_unit': {'niche'}}.get(name, set())
    if name in WITH: allowed.add('with')
    if name not in (*LOW, *TALL): allowed.add('start')
    if u.get('with') == 'open_shelves': allowed.discard('doors')
    if u.get('with') in ('open_shelves', 'hood'): allowed.discard('niche')
    if set(u) - allowed: raise CabinetError(f'{name} cannot have {", ".join(sorted(map(str, set(u) - allowed)))}. Allowed: {", ".join(sorted(allowed))}')

    def within(key, low, high, whole=False):
        v = u[key]
        if type(v) not in ((int,) if whole else (int, float)) or not low <= v <= high:
            raise CabinetError(f'{name}: {key} must be {"a whole number " if whole else ""}from {low:g} to {high:g}')
        return v
    wide, high = (BOARDS[name], 0) if name in BOARDS else (round(size[0]), round(size[1]))
    if 'width' in u: wide = within('width', *(LIMITS['board'] if name in BOARDS else LIMITS['width'] if name in DRAWN else (round(wide * v) for v in LIMITS['stretch'])))
    made = {}
    if 'with' in u:
        if u['with'] not in WITH[name]: raise CabinetError(f'{name}: with must be {" or ".join(WITH[name])}')
        if u['with'] in HOBS and wide < HOB: raise CabinetError(f'{name}: a hob needs a width of {HOB} or more')
        made['with'] = u['with']
    if name in SPLIT and SPLIT[name] in u: made['fronts'] = within(SPLIT[name], *LIMITS[SPLIT[name]], whole=True)
    if SPLIT.get(name) == 'doors' and made.get('fronts', 1) * 100 > wide: raise CabinetError(f'{name}: {made["fronts"]} doors need a width of {made["fronts"] * 100} or more')
    if 'height' in u: made['height'] = within('height', *(LIMITS['wall'] if name in ('wall_unit', 'wall_filler') else (max(high, LIMITS['tall'][0]) if name in TOWERS else LIMITS['tall'][0], LIMITS['tall'][1])))
    if 'start' in u: made['start'] = within('start', *LIMITS['start'])
    if name == 'base_unit' and 'drawers' in u:             # one row of drawers above the doors
        made['drawers'] = within('drawers', *LIMITS['top_drawers'], whole=True)
    if 'niche' in u:                                       # open, below the doors. It is a part of the height
        made['niche'] = within('niche', *LIMITS['niche'])
        if made.get('height', 720) - made['niche'] < 250: raise CabinetError(f'{name}: a niche of {made["niche"]:g} leaves less than 250 for the doors')
    return [name, wide, made]


def inside(kind, h, kick=100):
    """The heights in such a wardrobe: the underside of its shelves and rails, and its drawers from and to. As insideOf in viewer/things.js."""
    low, top = kick + 18, h - 18
    over = min(top - 300, 2100); middle = low + (over - low) / 2                  # the shelf above the clothes
    n = max(1, math.floor((top - over) / 400 + .5))
    shelves, rails, drawers = [over + (top - over) * i / n for i in range(n)], [over - 60], []
    if kind == 'double_hanging': shelves.append(middle); rails.append(middle - 60)
    if kind == 'hanging_drawers': drawers = [[low + 190 * i, low + 190 * (i + 1)] for i in range(3)]; shelves.append(low + 570)
    if kind == 'shelves':
        n = max(1, math.floor((over - low) / 350 + .5)); rails = []; shelves += [low + (over - low) * i / n for i in range(1, n)]
    return dict(shelves=shelves, rails=rails, drawers=drawers)


def misplaced(units, above=False):
    """A board that is in the wrong row, or a unit on the floor with a start, or nothing."""
    if not above and (lost := next((u[0] for u in units or [] if len(u) > 2 and 'start' in u[2]), None)): return f'{lost}: start is for a unit in above'
    return next((f'{u[0]} belongs in {"model" if above else "above"}' for u in units or [] if u[0] in BOARDS and (u[0] == 'wall_filler') != above), None)


def hung(units, start):
    """The upper units of a run with a wall_start: each gets it as its own start, unless it has one. As hungUnits in editor/cabinetry.js."""
    return [[*u[:2], {'start': start} | (u[2] if len(u) > 2 else {})] if u[0] else u for u in units] if units and start else units


def low(u):
    """Where an upper unit starts above the floor of its run."""
    return (u[2] if len(u) > 2 else {}).get('start', WALL)


def meeting(a, b):
    """(start, height) of the wall cabinet in a corner, from those of the units that reach it on both walls, each None without one: the part
    that both have. As in cabinetJoinery of viewer/things.js."""
    if not (a and b): return a or b
    start = max(a[0], b[0])
    return start, min(sum(a), sum(b)) - start


def closing(above, last, wide):
    """(start, height) of the wall cabinet at that end of a run when it is carried on into the corner, or None."""
    if not above or last and sum(u[1] for u in above) <= wide - 1: return None
    u = above[-1 if last else 0]; made = u[2] if len(u) > 2 else {}
    return (low(u), made.get('height', 720)) if u[0] in ('wall_unit', 'wall_filler') and made.get('with') != 'open_shelves' else None


def corner_gap(row, above, sides):
    """What is wrong with the wall cabinets that meet in a corner, or nothing. sides: {left or right: (units, above)}."""
    wide = lambda units: sum(u[1] for u in units)
    for k, (units, more) in sides.items():
        a, b = closing(above, k == 'right', wide(row)), closing(more, k == 'left', wide(units))
        if a and b and meeting(a, b)[1] < LIMITS['wall'][0]: return f'{k}: the wall cabinets that meet in its corner need {LIMITS["wall"][0]} of height in common. Give them the same start, or keep the corner open with a gap'


def tallest(units, above=False):
    """How high the units with a height of their own reach above the floor."""
    return max((u[2].get('height', 720 if u[0] in ('wall_unit', 'wall_filler') else 0) + (low(u) if above else 0) for u in units or [] if len(u) > 2 and ('height' in u[2] or above and 'start' in u[2])), default=0)


def colours(o):
    """What is wrong with the colours of a run, or nothing."""
    c = o['fronts']
    if not isinstance(c, dict) or set(c) - set(COLOURS): return f'fronts needs colours for {", ".join(COLOURS)}'
    if not isinstance(o.get('model'), list): return 'fronts is for a list of units in model'
    return next((f'fronts: {k} needs a colour such as "#d8cfb8"' for k, v in c.items() if not re.fullmatch('#[0-9a-fA-F]{6}', str(v))), None)


def finishes(o):
    """What is wrong with what the parts of a run are made of, or nothing. By the names that fronts has for its colours."""
    c = o['finishes']
    if not isinstance(c, dict) or not c or set(c) - set(COLOURS): return f'finishes of cabinets are for {", ".join(COLOURS)}, such as {{base: walnut_veneer}}'
    of = lambda k: photofinish.TOPS if k in photofinish.TILED else photofinish.CABINETS
    return next((f'finishes: {k} must be one of {", ".join(of(k))}' for k, v in c.items() if v not in of(k)), None)


def finished(opts):
    """The finishes and the colours of a run. A finish has the colour of its photo unless fronts gives one, and a splashback that says nothing goes with the worktop."""
    made, own = dict(opts['finishes']), opts.get('fronts') or {}
    if 'splashback' in opts and 'worktop' in made and 'splashback' not in made and 'splashback' not in own: made['splashback'] = made['worktop']
    return dict(finishes=made, fronts={k: photofinish.KINDS[v]['color'] for k, v in made.items()} | own)


def label(u):
    """A unit as part of a block's name in a drawing: BASE_UNIT, or BASE_UNIT_W450H2700N2."""
    if len(u) < 3: return u[0] or f'{u[1]:.0f}'
    return f'{u[0]}_W{u[1]:.0f}' + (f'H{u[2]["height"]:.0f}' if 'height' in u[2] else '') + (f'N{u[2]["fronts"]}' if 'fronts' in u[2] else '') + (f'T{u[2]["drawers"]}' if 'drawers' in u[2] else '') + (f'C{u[2]["niche"]:.0f}' if 'niche' in u[2] else '') + (f'S{u[2]["start"]:.0f}' if 'start' in u[2] else '') + (f'X{MARKS[u[2]["with"]]}' if 'with' in u[2] else '')


def written(text):
    """(name, how the plan writes it) of such a part."""
    q = re.fullmatch(r'(\w+?)_w(\d+)(?:h(\d+))?(?:n(\d+))?(?:t(\d+))?(?:c(\d+))?(?:s(\d+))?(?:x([a-z]))?', text)
    if not q: return text, text
    name, w, h, n, t, c, s, x = q.groups()
    extra = next((k for k in WITH.get(name, ()) if MARKS[k].lower() == x), None)
    return name, f'{{unit: {name}, width: {w}' + (f', height: {h}' if h else '') + (f', {SPLIT[name]}: {n}' if n and name in SPLIT else '') + (f', drawers: {t}' if t else '') + (f', niche: {c}' if c else '') + (f', start: {s}' if s else '') + (f', with: {extra}' if extra else '') + '}'


def settings(o):
    """What is wrong with the settings that join runs around a corner, or nothing. left and right are read as they stand in
    front of the main run: each has a model of its own, from left to right when you face it."""
    if not isinstance(o.get('model'), list) and (lost := next((k for k in ('splashback', 'wall_start', *LOOK) if k in o), None)): return f'{lost} is for a list of units in model'
    if 'island' in o and (wrong := island_settings(o)): return wrong
    if 'handles' in o and o['handles'] not in HANDLES: return f'handles must be one of {", ".join(HANDLES)}'
    if 'under_lights' in o and type(o['under_lights']) is not bool: return 'under_lights must be true or false'
    if 'wood' in o and type(o['wood']) is not bool: return 'wood must be true or false'
    sides = [k for k in ('left', 'right') if k in o]
    if sides and not isinstance(o.get('model'), list): return f'{sides[0]} needs a list of units in model for the run between the corners'
    if not sides and (lost := next((k for k in ('depth', 'tall_depth', 'corner') if k in o), None)): return f'{lost} is for a run with a left or right side'
    for k in sides:
        s = o[k]
        if not isinstance(s, dict) or set(s) - {'model', 'above', 'overhang', 'depth'} or not isinstance(s.get('model'), list): return f'{k} needs its own model, and can have above, overhang and depth'
        if 'overhang' in s and s.get('above') is not None: return f'{k}: a side with an overhang stands free of the wall, so it cannot have above'

    def wrong(q, key, low, high): return None if key not in q or type(q[key]) in (int, float) and low <= q[key] <= high else f'{key} must be from {low:g} to {high:g}'
    if error := next((e for q in (o, *(o[k] for k in sides)) for key, limit in JOINED.items() if (e := wrong(q, key, *limit))), None): return error
    return wrong(o, 'corner', max(depth(o), *(depth(o, k) for k in sides)) + FILLER, 1500) if sides else None


def island_settings(o):
    """What is wrong with the settings of an island, or nothing."""
    s, allowed = o['island'], {'model', 'overhang', 'depth', 'ends', 'hood', 'bar'}
    if not isinstance(o.get('model'), list): return 'island needs a list of units in model, for the side that face looks to'
    if lost := next((k for k in ('left', 'right', 'above', 'splashback', 'corner', 'tall_depth', 'under_lights', 'top_panel', 'wall_start') if o.get(k) is not None), None): return f'{lost} cannot be used with island, which stands free of the walls'
    if 'depth' in o: return 'an island is as deep as its at, so leave depth out. Cabinets at its back can have a depth, inside island'
    if not isinstance(s, dict) or set(s) - allowed: return 'island can have model, overhang, depth, ends, hood and bar, such as {overhang: 300}'
    if 'model' in s and not isinstance(s['model'], list): return 'island: model needs a list of units'
    if 'depth' in s and 'model' not in s: return 'island: depth is for the cabinets at its back, so it needs a model as well'
    if 'ends' in s and s['ends'] not in tuple(ENDS): return f'island: ends must be {" or ".join(ENDS)}'
    for key in ('overhang', 'depth', 'hood', 'bar'):
        low, high = JOINED[key]
        if key in s and (type(s[key]) not in (int, float) or not low <= s[key] <= high): return f'island: {key} must be from {low:g} to {high:g}'
    if 'bar' in s and s.get('overhang', 0) < KNEES: return f'island: a raised bar needs an overhang of {KNEES} or more, for the knees'
    return None


def island(l, opts):
    """(how thick its ends are, how far its worktop reaches past the back, how deep the cabinets at the back are, and at the front).
    l: how deep the whole island is. Mirrored by islandParts in viewer/things.js."""
    q = opts['island']; over = q.get('overhang', 0 if q.get('units') else 20)      # without cabinets at the back a panel of 20 closes it
    back = q.get('depth', (l - over) / 2) if q.get('units') else 0
    return ENDS.get(q.get('ends'), 0), over, back, l - over - back


def hob(u):
    """Whether you cook on this unit."""
    return u[0] == 'oven_unit' or len(u) > 2 and u[2].get('with') in HOBS


def raised(l, opts):
    """(how far from the back the worktop at 900 begins, how deep the raised bar is), or nothing. Mirrored by islandParts."""
    if not opts['island'].get('bar'): return None
    _, over, back, _ = island(l, opts); step = over - (0 if back else 20)      # it ends with the panel that closes the back
    return step, step + UPSTAND


def island_hood(w, l, opts):
    """(x, z, width, depth) of the hood above an island, over its first hob and from the middle of the island, or nothing. Mirrored by islandHood."""
    wide = opts['island'].get('hood')
    for q in legs(w, l, opts) if wide else ():
        x = -q['w'] / 2
        for u in q['units']:
            if hob(u):
                wide, deep = min(wide, w), min(600, l); a, b = turned(q, x + u[1] / 2, 0)
                return max(wide / 2 - w / 2, min(w / 2 - wide / 2, a)), max(deep / 2 - l / 2, min(l / 2 - deep / 2, b)), wide, deep
            x += u[1]
    return None


def island_problem(w, l, opts):
    """Why an island does not fit its place, or nothing."""
    end, over, back, deep = island(l, opts); low, high = JOINED['depth']
    if wrong := next((u[0] for q in (opts, opts['island']) for u in q.get('units') or [] if u[0] and u[0] not in LOW), None): return f'{wrong} does not fit under the worktop of an island. Use {", ".join(LOW)}'
    if opts['island'].get('hood') and not any(hob(u) for q in (opts, opts['island']) for u in q.get('units') or []): return 'island: hood needs a hob below it, such as {unit: drawer_unit, width: 900, with: induction_hob}'
    if opts['island'].get('bar') and any(hob(u) or u[0] == 'sink_unit' for u in opts['island'].get('units') or []): return 'island: a sink or a hob at the back would be under the raised bar. Put it in model, at the front'
    for word, v in (('its cabinets', deep), *([('the cabinets at its back', back)] if back else [])):
        if not low <= v <= high: return f'an island {l:g} deep leaves {v:g} for {word}, and that must be from {low:g} to {high:g}. Change at' + (', overhang or depth' if back else ' or overhang')
    return None if w - 2 * end >= 150 else 'the place is too small for an island'


def joined(opts):
    """Whether it is more than one straight run against a wall: with sides around a corner, or an island."""
    return 'left' in opts or 'right' in opts or 'island' in opts


def depth(opts, side='main'):
    """How deep the cabinets of a run are. A side is as deep as the main run, unless it has a depth of its own."""
    return opts.get(side, {}).get('depth', opts.get('depth', 600)) if side != 'main' else opts.get('depth', 600)


def corner(opts, side):
    """How far the corner at that side reaches along the main run, and along the side."""
    return opts.get('corner', depth(opts, side) + FILLER), opts.get('corner', depth(opts) + FILLER)


def legs(w, l, opts):
    """The runs of a joined kitchen that is w wide and l deep, as dict(side, units, w, l, tall, x, z, turn). l is how deep the
    run is, and tall how deep its tall cabinets are. x and z are from its middle,
    with the back at -l/2, and turn is in quarter turns. Mirrored by cabinetLegs in viewer/things.js."""
    if 'island' in opts:
        end, over, back, deep = island(l, opts)
        out = [dict(side='main', units=opts.get('units'), w=w - 2 * end, l=deep, tall=deep, x=0, z=(l - deep) / 2, turn=0)]
        return out + ([dict(side='back', units=opts['island']['units'], w=w - 2 * end, l=back, tall=back, x=0, z=over + (back - l) / 2, turn=2)] if back else [])
    left, right = opts.get('left'), opts.get('right')
    d = depth(opts); deep = lambda k: dict(l=(q := depth(opts, k)), tall=opts.get('tall_depth', q))
    x0, x1, z = -w / 2 + (left or {}).get('overhang', 0), w / 2 - (right or {}).get('overhang', 0), -l / 2
    a, b = x0 + (corner(opts, 'left')[0] if left else 0), x1 - (corner(opts, 'right')[0] if right else 0)
    out = [dict(side='main', units=opts.get('units'), w=b - a, **deep('main'), x=(a + b) / 2, z=z + d / 2, turn=0)]
    for side, q, x, turn in (('left', left, x0 + depth(opts, 'left') / 2, 1), ('right', right, x1 - depth(opts, 'right') / 2, -1)):
        if q:
            wide = sum(u[1] for u in q['units'])
            out.append(dict(side=side, units=q['units'], w=wide, **deep(side), x=x, z=z + corner(opts, side)[1] + wide / 2, turn=turn))
    return out


def fit(w, l, opts, sizes):
    """How much the units have to stretch: (along the main run, along the sides). sizes: how wide the units of each run are."""
    if 'island' in opts: return tuple((w - 2 * island(l, opts)[0]) / sizes.get(k, sizes['main']) for k in ('main', 'back'))
    c = opts.get('corner', depth(opts) + FILLER)
    free = w - sum(corner(opts, k)[0] + opts[k].get('overhang', 0) for k in ('left', 'right') if k in opts)
    return free / sizes['main'], (l - c) / max(sizes.get('left', 0), sizes.get('right', 0))


def front(q):
    """Where the front of a run is, as [x, z] from its middle, from left to right. Tall cabinets can be deeper than the rest."""
    x, back, out = -q['w'] / 2, -q['l'] / 2, []
    k = q['w'] / (sum(u[1] for u in q['units']) or 1)
    for name, wide, *_ in q['units']:
        z = back + (q['tall'] if name in TALL else q['l'])
        out += [[x, z], [x + wide * k, z]]; x += wide * k
    return out


def ring(w, l, opts):
    """The outline of a joined kitchen around its worktop, as [x, z] from its middle."""
    x, z = w / 2, -l / 2
    if 'island' in opts: return [[-x, z], [x, z], [x, -z], [-x, -z]]
    q = {k['side']: k for k in legs(w, l, opts)}
    d = z + depth(opts)
    around = lambda side: [turned(q[side], *p) for p in reversed(front(q[side]))]
    inner = lambda side, s: [s * (x - opts[side].get('overhang', 0) - depth(opts, side)), d]
    end = lambda side: q[side]['z'] + q[side]['w'] / 2
    out = [[-x, z], [x, z]]
    if 'right' in q: out += [[x, end('right')], *around('right'), inner('right', 1)]
    out += around('main')
    if 'left' in q: out += [inner('left', -1), *around('left'), [-x, end('left')]]
    return corners(out)


def corners(points):
    """The points of an outline without those that lie on a straight line."""
    out = []
    for p in points:
        if not out or math.dist(out[-1], p) > .1: out.append(list(p))
    flat = lambda a, b, c: abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) < .1 * math.dist(a, c)
    return [b for a, b, c in zip(out[-1:] + out[:-1], out, out[1:] + out[:1]) if not flat(a, b, c)]


def turned(q, x, z):
    """A point of a run as a point of the joined kitchen."""
    a = q['turn'] * math.pi / 2
    return q['x'] + x * math.cos(a) + z * math.sin(a), q['z'] - x * math.sin(a) + z * math.cos(a)


def note(opts):
    """A joined kitchen as the description of its block in a drawing, where a name would become too long."""
    row = lambda units: '-'.join(map(label, units))
    out = dict(model=row(opts['units'])) | ({'above': row(opts['above'])} if opts.get('above') else {}) | {k: opts[k] for k in ('depth', 'tall_depth', 'corner', 'splashback') if k in opts}
    for k in ('left', 'right'):
        if k in opts: out[k] = dict(model=row(opts[k]['units'])) | ({'above': row(opts[k]['above'])} if opts[k].get('above') else {}) | {q: opts[k][q] for q in ('overhang', 'depth') if q in opts[k]}
    if 'island' in opts: out['island'] = ({'model': row(opts['island']['units'])} if opts['island'].get('units') else {}) | {k: opts['island'][k] for k in ('overhang', 'depth', 'ends', 'hood', 'bar') if k in opts['island']}
    return 'DraftTour ' + json.dumps(out, separators=(',', ':'))


def noted(text, known):
    """The settings of such a description as the plan writes them, or '' when it holds anything else."""
    def row(v):
        parts = [written(u.lower()) for u in v.split('-')]
        if not all(n in known or n.isdigit() for n, _ in parts): raise ValueError
        return f'[{", ".join(u for _, u in parts)}]'

    def write(o, allowed):
        if not isinstance(o, dict) or set(o) - set(allowed): raise ValueError
        out = []
        for k, v in o.items():
            if k in ('model', 'above'): v = row(v)
            elif k in ('left', 'right'): v = '{' + write(v, ('model', 'above', 'overhang', 'depth')) + '}'
            elif k == 'island': v = '{' + write(v, ('model', 'overhang', 'depth', 'ends', 'hood', 'bar')) + '}'
            elif type(v) not in (int, float) and not (k == 'ends' and v in ENDS): raise ValueError
            out.append(f'{k}: {v}')
        return ', '.join(out)
    try: return ', ' + write(json.loads(text.removeprefix('DraftTour ')), ('model', 'above', 'left', 'right', 'island', 'depth', 'tall_depth', 'corner', 'splashback'))
    except (ValueError, AttributeError, TypeError, RecursionError): return ''

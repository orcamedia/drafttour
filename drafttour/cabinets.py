"""Units of a kitchen run with a size of their own: {unit: base_unit, width: 450}. In millimetres, shared with the
offline cabinetry designer. The cabinets are drawn to size (viewer/things.js); appliances come from the library."""
import json
import math
import re

DRAWN = dict(base_unit=600, drawer_unit=600, tall_unit=600, wall_unit=350)        # how deep they are
SPLIT = dict(base_unit='doors', drawer_unit='drawers', tall_unit='doors', wall_unit='doors')      # what their front can be divided into
TOWERS = ('tall_oven', 'fridge')                         # built in when they get a height: cupboards fill what is above them
HOBS = 'gas_hob', 'induction_hob'
WITH = dict(base_unit=HOBS, drawer_unit=HOBS, wall_unit=('glass_doors', 'open_shelves', 'hood'), fridge=('black_doors',))      # what a unit can be made with
MARKS = dict(gas_hob='G', induction_hob='I', glass_doors='V', open_shelves='O', hood='E', black_doors='B')      # the same in the name of a block
HOB = 500                                                # the least width under a hob
WALL = 1500                                              # where wall units start above the floor
LIMITS = dict(width=(150, 1200), doors=(1, 4), drawers=(1, 5), wall=(300, 1500), tall=(1800, 3600), stretch=(.65, 1.5))
COLOURS = 'base wall tall worktop splashback'.split()
FILLER = 50                                              # the least board beside a corner, so that doors around it can open
JOINED = dict(depth=(350, 900), overhang=(20, 600), splashback=(50, 600))


class CabinetError(Exception):
    pass


def unit(u, size):
    """[name, width, how it is made] of a unit written with settings. size: the real size of that model."""
    name = u.get('unit')
    if not isinstance(name, str): raise CabinetError('a unit with settings needs its name, such as {unit: base_unit, width: 450}')
    allowed = {'unit', 'width'} | ({SPLIT[name]} if name in SPLIT else set()) | ({'height'} if name in ('wall_unit', 'tall_unit', *TOWERS) else set())
    if name in WITH: allowed.add('with')
    if u.get('with') == 'open_shelves': allowed.discard('doors')
    if set(u) - allowed: raise CabinetError(f'{name} cannot have {", ".join(sorted(map(str, set(u) - allowed)))}. Allowed: {", ".join(sorted(allowed))}')

    def within(key, low, high, whole=False):
        v = u[key]
        if type(v) not in ((int,) if whole else (int, float)) or not low <= v <= high:
            raise CabinetError(f'{name}: {key} must be {"a whole number " if whole else ""}from {low:g} to {high:g}')
        return v
    wide, high = round(size[0]), round(size[1])
    if 'width' in u: wide = within('width', *(LIMITS['width'] if name in DRAWN else (round(wide * v) for v in LIMITS['stretch'])))
    made = {}
    if 'with' in u:
        if u['with'] not in WITH[name]: raise CabinetError(f'{name}: with must be {" or ".join(WITH[name])}')
        if u['with'] in HOBS and wide < HOB: raise CabinetError(f'{name}: a hob needs a width of {HOB} or more')
        made['with'] = u['with']
    if name in SPLIT and SPLIT[name] in u: made['fronts'] = within(SPLIT[name], *LIMITS[SPLIT[name]], whole=True)
    if SPLIT.get(name) == 'doors' and made.get('fronts', 1) * 100 > wide: raise CabinetError(f'{name}: {made["fronts"]} doors need a width of {made["fronts"] * 100} or more')
    if 'height' in u: made['height'] = within('height', *(LIMITS['wall'] if name == 'wall_unit' else (max(high, LIMITS['tall'][0]) if name in TOWERS else LIMITS['tall'][0], LIMITS['tall'][1])))
    return [name, wide, made]


def tallest(units, above=False):
    """How high the units with a height of their own reach above the floor."""
    return max((u[2]['height'] + (WALL if above else 0) for u in units or [] if len(u) > 2 and 'height' in u[2]), default=0)


def colours(o):
    """What is wrong with the colours of a run, or nothing."""
    c = o['fronts']
    if not isinstance(c, dict) or set(c) - set(COLOURS): return f'fronts needs colours for {", ".join(COLOURS)}'
    if not isinstance(o.get('model'), list): return 'fronts is for a list of units in model'
    return next((f'fronts: {k} needs a colour such as "#d8cfb8"' for k, v in c.items() if not re.fullmatch('#[0-9a-fA-F]{6}', str(v))), None)


def label(u):
    """A unit as part of a block's name in a drawing: BASE_UNIT, or BASE_UNIT_W450H2700N2."""
    if len(u) < 3: return u[0] or f'{u[1]:.0f}'
    return f'{u[0]}_W{u[1]:.0f}' + (f'H{u[2]["height"]:.0f}' if 'height' in u[2] else '') + (f'N{u[2]["fronts"]}' if 'fronts' in u[2] else '') + (f'X{MARKS[u[2]["with"]]}' if 'with' in u[2] else '')


def written(text):
    """(name, how the plan writes it) of such a part."""
    q = re.fullmatch(r'(\w+?)_w(\d+)(?:h(\d+))?(?:n(\d+))?(?:x([a-z]))?', text)
    if not q: return text, text
    name, w, h, n, x = q.groups()
    extra = next((k for k in WITH.get(name, ()) if MARKS[k].lower() == x), None)
    return name, f'{{unit: {name}, width: {w}' + (f', height: {h}' if h else '') + (f', {SPLIT[name]}: {n}' if n and name in SPLIT else '') + (f', with: {extra}' if extra else '') + '}'


def settings(o):
    """What is wrong with the settings that join runs around a corner, or nothing. left and right are read as they stand in
    front of the main run: each has a model of its own, from left to right when you face it."""
    if 'splashback' in o and not isinstance(o.get('model'), list): return 'splashback is for a list of units in model'
    sides = [k for k in ('left', 'right') if k in o]
    if sides and not isinstance(o.get('model'), list): return f'{sides[0]} needs a list of units in model for the run between the corners'
    if not sides and (lost := next((k for k in ('depth', 'corner') if k in o), None)): return f'{lost} is for a run with a left or right side'
    for k in sides:
        s = o[k]
        if not isinstance(s, dict) or set(s) - {'model', 'above', 'overhang'} or not isinstance(s.get('model'), list): return f'{k} needs its own model, and can have above and overhang'
        if 'overhang' in s and s.get('above') is not None: return f'{k}: a side with an overhang stands free of the wall, so it cannot have above'

    def wrong(q, key, low, high): return None if key not in q or type(q[key]) in (int, float) and low <= q[key] <= high else f'{key} must be from {low:g} to {high:g}'
    if error := next((e for q in (o, *(o[k] for k in sides)) for key, limit in JOINED.items() if (e := wrong(q, key, *limit))), None): return error
    return wrong(o, 'corner', o.get('depth', 600) + FILLER, 1500)


def joined(opts):
    return 'left' in opts or 'right' in opts


def legs(w, l, opts):
    """The runs of a joined kitchen that is w wide and l deep, as dict(side, units, w, l, x, z, turn). x and z are from its middle,
    with the back at -l/2, and turn is in quarter turns. Mirrored by cabinetLegs in viewer/things.js."""
    left, right = opts.get('left'), opts.get('right')
    d = opts.get('depth', 600); c = opts.get('corner', d + FILLER)
    x0, x1, z = -w / 2 + (left or {}).get('overhang', 0), w / 2 - (right or {}).get('overhang', 0), -l / 2
    a, b = x0 + (c if left else 0), x1 - (c if right else 0)
    out = [dict(side='main', units=opts.get('units'), w=b - a, l=d, x=(a + b) / 2, z=z + d / 2, turn=0)]
    for side, q, x, turn in (('left', left, x0 + d / 2, 1), ('right', right, x1 - d / 2, -1)):
        if q:
            wide = sum(u[1] for u in q['units'])
            out.append(dict(side=side, units=q['units'], w=wide, l=d, x=x, z=z + c + wide / 2, turn=turn))
    return out


def fit(w, l, opts, sizes):
    """How much the units have to stretch: (along the main run, along the sides). sizes: how wide the units of each run are."""
    d = opts.get('depth', 600); c = opts.get('corner', d + FILLER)
    free = w - sum(c + opts[k].get('overhang', 0) for k in ('left', 'right') if k in opts)
    return free / sizes['main'], (l - c) / max(sizes.get('left', 0), sizes.get('right', 0))


def ring(w, l, opts):
    """The outline of a joined kitchen around its worktop, as [x, z] from its middle."""
    q = {k['side']: k for k in legs(w, l, opts)}
    d, x, z = opts.get('depth', 600), w / 2, -l / 2
    out = [[-x, z], [x, z]]
    for side, s in (('right', 1), ('left', -1)):
        if side in q:
            end, inner = q[side]['z'] + q[side]['w'] / 2, s * (x - opts[side].get('overhang', 0) - d)
            out += [[s * x, end], [inner, end], [inner, z + d]][::s]
        else: out.append([s * x, z + d])
    return out


def turned(q, x, z):
    """A point of a run as a point of the joined kitchen."""
    a = q['turn'] * math.pi / 2
    return q['x'] + x * math.cos(a) + z * math.sin(a), q['z'] - x * math.sin(a) + z * math.cos(a)


def note(opts):
    """A joined kitchen as the description of its block in a drawing, where a name would become too long."""
    row = lambda units: '-'.join(map(label, units))
    out = dict(model=row(opts['units'])) | ({'above': row(opts['above'])} if opts.get('above') else {}) | {k: opts[k] for k in ('depth', 'corner', 'splashback') if k in opts}
    for k in ('left', 'right'):
        if k in opts: out[k] = dict(model=row(opts[k]['units'])) | ({'above': row(opts[k]['above'])} if opts[k].get('above') else {}) | ({'overhang': opts[k]['overhang']} if 'overhang' in opts[k] else {})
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
            elif k in ('left', 'right'): v = '{' + write(v, ('model', 'above', 'overhang')) + '}'
            elif type(v) not in (int, float): raise ValueError
            out.append(f'{k}: {v}')
        return ', '.join(out)
    try: return ', ' + write(json.loads(text.removeprefix('DraftTour ')), ('model', 'above', 'left', 'right', 'depth', 'corner', 'splashback'))
    except (ValueError, AttributeError, TypeError, RecursionError): return ''

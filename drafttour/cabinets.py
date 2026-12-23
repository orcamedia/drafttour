"""Units of a kitchen run with a size of their own: {unit: base_unit, width: 450}. In millimetres, shared with the
offline cabinetry designer. The cabinets are drawn to size (viewer/things.js); appliances come from the library."""
import re

DRAWN = dict(base_unit=600, drawer_unit=600, tall_unit=600, wall_unit=350)        # how deep they are
SPLIT = dict(base_unit='doors', drawer_unit='drawers', tall_unit='doors', wall_unit='doors')      # what their front can be divided into
TOWERS = ('tall_oven', 'fridge')                         # built in when they get a height: cupboards fill what is above them
WALL = 1500                                              # where wall units start above the floor
LIMITS = dict(width=(150, 1200), doors=(1, 4), drawers=(1, 5), wall=(300, 1500), tall=(1800, 3600), stretch=(.65, 1.5))
COLOURS = 'base wall tall worktop'.split()


class CabinetError(Exception):
    pass


def unit(u, size):
    """[name, width, how it is made] of a unit written with settings. size: the real size of that model."""
    name = u.get('unit')
    if not isinstance(name, str): raise CabinetError('a unit with settings needs its name, such as {unit: base_unit, width: 450}')
    allowed = {'unit', 'width'} | ({SPLIT[name]} if name in SPLIT else set()) | ({'height'} if name in ('wall_unit', 'tall_unit', *TOWERS) else set())
    if set(u) - allowed: raise CabinetError(f'{name} cannot have {", ".join(sorted(map(str, set(u) - allowed)))}. Allowed: {", ".join(sorted(allowed))}')

    def within(key, low, high, whole=False):
        v = u[key]
        if type(v) not in ((int,) if whole else (int, float)) or not low <= v <= high:
            raise CabinetError(f'{name}: {key} must be {"a whole number " if whole else ""}from {low:g} to {high:g}')
        return v
    wide, high = round(size[0]), round(size[1])
    if 'width' in u: wide = within('width', *(LIMITS['width'] if name in DRAWN else (round(wide * v) for v in LIMITS['stretch'])))
    made = {}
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
    return f'{u[0]}_W{u[1]:.0f}' + (f'H{u[2]["height"]:.0f}' if 'height' in u[2] else '') + (f'N{u[2]["fronts"]}' if 'fronts' in u[2] else '')


def written(text):
    """(name, how the plan writes it) of such a part."""
    q = re.fullmatch(r'(\w+?)_w(\d+)(?:h(\d+))?(?:n(\d+))?', text)
    if not q: return text, text
    name, w, h, n = q.groups()
    return name, f'{{unit: {name}, width: {w}' + (f', height: {h}' if h else '') + (f', {SPLIT[name]}: {n}' if n and name in SPLIT else '') + '}'

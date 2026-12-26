"""Bounds in millimetres, shared with the offline furniture editor."""
import re

from . import photofinish

FINISHES = dict(oak='Oak', oakD='Dark oak', white='Porcelain', char='Charcoal')
LIMITS = dict(width=(300, 4000), depth=(200, 1500), height=(200, 3000), panel=(12, 60))
DOOR = 250, 750                                          # how wide a door of a wardrobe may be
FAMILIES = dict(
    cabinet=dict(rows=(1, 8), columns=(1, 8), doors=(0, 64), drawers=(0, 64), feet=(0, 300)),
    cupboard=dict(columns=(1, 8), feet=(0, 300)),      # a wardrobe: a door in each column, on a plinth as high as feet
    table=dict(leg=(25, 120), inset=(0, 400)),
    sideboard=dict(fronts=(1, 10), radius=(0, 600), top=(10, 80)),            # a cabinet with round ends: radius is that of its two front corners, top how thick its top is
)
SIZES = dict(sideboard=dict(width=(600, 6000), height=(200, 1200)))            # where a family has its own
STRIPS = 'brass', 'black', 'none'                        # the band that stands back between the fronts and the top
LOOK = dict(color='#e3d3bd', top_color='#eeeae3', strip='brass', light=False)      # what a sideboard has when the plan says nothing

MADE = dict(finish=('body', 'color'), top_finish=('top', 'top_color'))              # wood or stone for its fronts and its top, with the colour that goes with each


def family(item):
    """A cabinet with fronts is a sideboard with round ends."""
    return 'sideboard' if item['type'] == 'cabinet' and isinstance(item['parametric'], dict) and 'fronts' in item['parametric'] else item['type']


def settings(item):
    """What the tour draws, with the usual look filled in."""
    spec = item['parametric']; numbers = {k: int(v) for k, v in spec.items() if k not in LOOK and k not in MADE}
    usual = LOOK | {color: photofinish.KINDS[spec[k]]['color'] for k, (_, color) in MADE.items() if k in spec}      # a finish has the colour of its photo
    return numbers | ({k: spec.get(k, v) for k, v in usual.items()} if family(item) == 'sideboard' else {})


def finishes(item):
    """What the parts of a sideboard are made of, as finishes of a piece of furniture says it: {'body': 'walnut_veneer'}."""
    return {part: item['parametric'][k] for k, (part, _) in MADE.items() if k in item['parametric']}


def problem(item, width, depth, ceiling):
    kind, spec = family(item), item['parametric']
    if item['type'] == 'sideboard' or kind not in FAMILIES or not isinstance(spec, dict):
        return 'expected a cabinet, cupboard or table with a parametric mapping'
    extra = item.keys() - ({'colors', 'finishes'} if kind != 'sideboard' else set()) - {'type', 'at', 'height', 'material', 'parametric', 'face', 'angle',
                           'above_floor', 'added', 'walk_through'}
    if extra:
        return 'remove incompatible fields: ' + ', '.join(sorted(map(str, extra)))
    finish = item.get('material', 'oak')
    if not isinstance(finish, str) or finish not in FINISHES:
        return 'material must be one of ' + ', '.join(FINISHES)
    side = kind == 'sideboard'
    if side:
        if (spec.keys() - LOOK.keys() - MADE.keys()) != FAMILIES[kind].keys(): return 'expected fronts, radius and top, and if you like ' + ', '.join([*LOOK, *MADE])
        for k in ('color', 'top_color'):
            if not re.fullmatch(r'#[0-9a-fA-F]{6}', str(spec.get(k, '#000000'))): return f'{k} needs to be written like "#e3d3bd"'
        for k in MADE:
            if k in spec and spec[k] not in photofinish.CABINETS: return f'{k} must be one of ' + ', '.join(photofinish.CABINETS)
        if spec.get('strip', 'none') not in STRIPS: return 'strip must be one of ' + ', '.join(STRIPS)
        if not isinstance(spec.get('light', False), bool): return 'light is true or false'
        if 'material' in item: return 'a cabinet with round ends has a color in place of a material'
    elif spec.keys() != {'panel', *FAMILIES[kind]}:
        return 'expected exactly: panel, ' + ', '.join(FAMILIES[kind])
    height = item.get('height')
    values = dict(spec, width=width, depth=depth, height=height)
    for key, (low, high) in (LIMITS | SIZES.get(kind, {}) | FAMILIES[kind]).items():
        if side and key == 'panel': continue
        value = values[key]
        if type(value) not in (int, float) or not low <= value <= high:
            return f'{key} must be between {low} and {high}'
        if key in spec and int(value) != value:
            return f'{key} must be a whole number'
    lift = item.get('above_floor', 0)
    if type(lift) not in (int, float) or not 0 <= lift <= ceiling - height:
        return 'piece must fit between floor and ceiling'
    if side:
        if spec['radius'] > depth - 20: return f'radius must be at most {depth - 20:g}, less than the depth'
        if width / spec['fronts'] < max(200, spec['radius'] + 20): return f'each front must be at least {max(200, spec["radius"] + 20):g} mm wide, so use fewer of them'
        if height - spec['top'] < 150: return 'the fronts need at least 150 mm of height'
        if spec.get('light') and lift < 40: return 'light needs a gap below: set above_floor to 40 or more'
    elif kind == 'table':
        if 2 * (spec['inset'] + spec['leg']) + 40 > min(width, depth):
            return 'table legs need at least 40 mm between them'
    elif kind == 'cupboard':
        if not DOOR[0] <= width / spec['columns'] <= DOOR[1]:
            return f'each door must be {DOOR[0]} to {DOOR[1]} mm wide, so change their number'
        if height - spec['feet'] < 600:
            return 'the doors need at least 600 mm above the plinth'
    else:
        rows, cols, panel = spec['rows'], spec['columns'], spec['panel']
        if spec['doors'] + spec['drawers'] > rows * cols:
            return 'more inserts than compartments'
        if width < cols * 100 + (cols + 1) * panel or height - spec['feet'] < rows * 100 + (rows + 1) * panel:
            return 'each opening needs at least 100 mm of clear width and height'

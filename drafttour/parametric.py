"""Bounds in millimetres, shared with the offline furniture editor."""

FINISHES = dict(oak='Oak', oakD='Dark oak', white='Porcelain', char='Charcoal')
LIMITS = dict(width=(300, 4000), depth=(200, 1500), height=(200, 3000), panel=(12, 60))
DOOR = 250, 750                                          # how wide a door of a wardrobe may be
FAMILIES = dict(
    cabinet=dict(rows=(1, 8), columns=(1, 8), doors=(0, 64), drawers=(0, 64), feet=(0, 300)),
    cupboard=dict(columns=(1, 8), feet=(0, 300)),      # a wardrobe: a door in each column, on a plinth as high as feet
    table=dict(leg=(25, 120), inset=(0, 400)),
)


def problem(item, width, depth, ceiling):
    kind, spec = item['type'], item['parametric']
    if kind not in FAMILIES or not isinstance(spec, dict):
        return 'expected a cabinet, cupboard or table with a parametric mapping'
    extra = item.keys() - {'type', 'at', 'height', 'material', 'parametric', 'face', 'angle',
                           'above_floor', 'added', 'walk_through'}
    if extra:
        return 'remove incompatible fields: ' + ', '.join(sorted(map(str, extra)))
    finish = item.get('material', 'oak')
    if not isinstance(finish, str) or finish not in FINISHES:
        return 'material must be one of ' + ', '.join(FINISHES)
    if spec.keys() != {'panel', *FAMILIES[kind]}:
        return 'expected exactly: panel, ' + ', '.join(FAMILIES[kind])
    height = item.get('height')
    values = dict(spec, width=width, depth=depth, height=height)
    for key, (low, high) in (LIMITS | FAMILIES[kind]).items():
        value = values[key]
        if type(value) not in (int, float) or not low <= value <= high:
            return f'{key} must be between {low} and {high}'
        if key in spec and int(value) != value:
            return f'{key} must be a whole number'
    lift = item.get('above_floor', 0)
    if type(lift) not in (int, float) or not 0 <= lift <= ceiling - height:
        return 'piece must fit between floor and ceiling'
    if kind == 'table':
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

"""Read a project's plan.yaml, check it, and work out everything the drawing and the tour both need.

All plan coordinates are (x, d) in mm: x to the right and d down from the outer top-left corner.
"""
import math
import re
from collections import deque
from pathlib import Path
from types import SimpleNamespace as NS
import numpy as np
import yaml
from shapely import prepare, contains_xy
from shapely.affinity import rotate
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from . import arches, basics, brand, cabinets, ceilingholes, ceilings, curtains, curves, doors, floorlevels, ids, languages, lifts, lightfiles, lights, models, niches, openings, openingstyles, outside, packs, parametric, photofinish, pricing, railings, skirting, shapes, shopfront, showers, stairs, switches, tilings, tubs, wall_finishes, walllights
from .symbols import SYMBOLS

TURN = {'down': 0, 'right': 1, 'up': 2, 'left': 3}       # quarter turns; a symbol's front faces down at 0
DIR = {'down': (0, 1), 'right': (1, 0), 'up': (0, -1), 'left': (-1, 0), 'top': (0, -1), 'bottom': (0, 1)}
CELL, BODY = 100, 190                                     # walking grid, and half the width of a person
LARGEST = 40_000                                          # sq m of one floor, measured as the rectangle around it: every cell of its walking grid is looked at
SEATS = 100                                               # at one table, desk, sofa or bar
# This order also defines the six values in the editor's lighting presets.
SALES_UNITS = ('both', 'metric', 'imperial')              # what the sales plan writes sizes and areas in
LIGHT_DEFAULTS = dict(direct=1, sky=1, warmth=.4, softness=.35, lamps=1, exposure=1)
KEYS = dict(
    top='name language area date accent accent_dark scale ceiling door_height doors_open window_style door_style reference outline walls columns doors windows hoods canopies signs niches '
        'cladding partitions railings ceiling_openings items rooms labels dimensions context tour start services fittings palette finishes wall_finishes sun lighting environment notes stairs lifts levels level_steps floors custom_models brand pricing north sales_plan outside skirting light_files sections guidelines schema',
    floor='id name height ceiling door_height reference outline walls columns doors windows hoods canopies signs niches cladding partitions railings items rooms labels dimensions '
          'context services fittings finishes wall_finishes stairs lifts ceiling_openings levels level_steps', ceiling_opening='at shape glass columns rows frame frame_width up id', level='at shape level id', level_step='at up id', wall='at path thickness height bow id', stairs='at up shape turn winders width leave id color',
    door='at line thickness hinge swing slide fold double inset outside glass curtains panels tracks height arch rise passage finish color relief frame frame_width bars solid_below handle metal id', window='at line thickness sill head arch rise shape over glazed joints curtains style columns rows opens frame frame_width glass opens_in inside id', hood='at sill head id', canopy='at face height kind thickness drop color stripe id', niche='at face sill head arch rise shelves shelf shelf_color lining light id', niche_lining='kind color second pattern image scale rotation', sign='text at face height size depth weight color board lit id',
    partition='line gaps gaps_on_plan thickness id', item='id type at parametric face added seats headboard pillows size walk_through above_floor plants ends height material chairs computer drawers lamp design mirror wall_lights glass opening metal tint shine tone beam light_file light_turn flipped angle model above fronts left right island depth tall_depth corner splashback wall_start handles plinth under_lights top_panel wood colors finishes switch', fitting='type at line length height along width depth drop surface material form shine tone beam light_file light_turn flipped switch id', service='type at line label height count amps lights id',
    room='name rects shape size floor ceiling label label_height pin stand look short brightness photo balcony railing_height camera level skirting id', camera='at look height lens', railing='line path type height id', dim='across down between offset line from mm suffix tour_only id', label='text at height to id',
    sales_plan='subtitle units key_plan', key_plan='floor unit parts', section='name at look',
    context='lines rects arcs', reference='image mm_per_px origin_px', start='at look', wall_finish='room line kind color second from to pattern image scale rotation glow face corners radius edge id')


# Editor name, drawing layer, geometry, plan abbreviation.
SERVICES = {
    'outlet': ('Outlet', 'Electrical', 'at', 'SO'),
    'switch': ('Switch', 'Electrical', 'at', 'S'),
    'board': ('Distribution board', 'Electrical', 'at', 'DB'),
    'data': ('Data point', 'Electrical', 'at', 'D'),
    'wire': ('Cable route', 'Electrical', 'line', 'W'),
    'tap': ('Water point', 'Plumbing', 'at', 'WP'),
    'drain': ('Drain', 'Plumbing', 'at', 'FD'),
    'valve': ('Valve', 'Plumbing', 'at', 'V'),
    'cold': ('Cold water', 'Plumbing', 'line', 'CW'),
    'hot': ('Hot water', 'Plumbing', 'line', 'HW'),
    'waste': ('Waste pipe', 'Plumbing', 'line', 'DW'),
}
# A point on a wall can have more: the least, the most, and which points take it
POINTS = {'height': (0, 6000, ('outlet', 'switch', 'board', 'data', 'tap', 'drain', 'valve')), 'count': (1, 6, ('outlet', 'switch', 'data')), 'amps': (1, 125, ('outlet',))}
# Services in the open under a ceiling without tiles, and beams: name, group on the drawings, code, then width and drop in mm when the plan gives none
EXPOSED = {'duct': ('Air duct', 'Mechanical', 'AD', 300, 100), 'pipe': ('Pipe', 'Plumbing', 'PP', 60, 60), 'tray': ('Cable tray', 'Electrical', 'CT', 300, 250),
           'beam': ('Beam', 'Structure', 'BM', 200, 0), 'floating': ('Floating light', 'Lighting', 'FL', 200, 400)}
# A lowered ceiling with light behind its edge: around the room, or a panel that floats in the middle. Then the light of a strip, its first the usual one
LED = dict(name='LED ceiling', code='LC', width=500, drop=150, forms=('border', 'panel'), middle=400, least=600)
SHINES, TONES = ('up', 'down', 'both'), ('warm', 'neutral', 'cool')
FITTINGS = dict(track='line', cove='line', pendant='at', downlight='at', aircon='at', panel='at', led_ceiling='at', **dict.fromkeys(EXPOSED, 'line'))   # what each ceiling fitting needs
LIGHTS = ('track', 'cove', 'pendant', 'downlight', 'panel', 'floating', 'led_ceiling')

MATERIALS = re.findall(r"(\w+): \{ c: '#", (Path(__file__).parent / 'viewer/scene.js').read_text(encoding='utf-8'))


class PlanError(Exception):
    pass


def linked(items):
    """The models that these items name as collection/id: those of a collection that was downloaded."""
    runs = [q for o in items if isinstance(o, dict) for q in (o, o.get('left'), o.get('right'), o.get('island')) if isinstance(q, dict)]
    named = [n for o in runs for k in ('model', 'above') for n in (o.get(k) if isinstance(o.get(k), list) else [o.get(k)])]
    named = [n.get('unit') if isinstance(n, dict) else n for n in named]
    return {n for n in named if isinstance(n, str) and packs.named(n)}


def away(absent):
    """What a plan says about the models of a collection that are not on this computer. absent: {name: (its collection,
    whether the address of the collections does not have it)}."""
    said = []
    for unknown in False, True:
        some = {name: collection for name, (collection, gone) in absent.items() if gone == unknown}
        if some:
            one, of = len(some) == 1, ' and '.join(sorted(set(some.values())))
            said.append(f'{", ".join(sorted(some))} {"is" if one else "are"} ' + (
                f'named as part of {of}, but {packs.source()} does not have {"it" if one else "them"}, so a plain box stands in {"its" if one else "their"} place. Check the {"name" if one else "names"}, or the address the collection comes from' if unknown else
                f'not on this computer yet, so a plain box stands in {"its" if one else "their"} place. {"It belongs" if one else "They belong"} to {of}, which DraftTour downloads once, the next time it has a connection'))
    return '. '.join(said)


def ft_in(mm):
    """1750 -> 5' 8.9\" (decimal inches, 12.0 carries over to the next foot)."""
    feet, t = divmod(round(abs(mm) / 25.4 * 10), 120)
    return f"{'-' if mm < 0 and feet + t else ''}{feet}' {t / 10:.1f}\""


class Pose:
    """Where something at an angle stands: a start point and a direction. Inside it, x runs along and d across."""

    def __init__(self, x, d, angle):
        self.x, self.d, self.angle = x, d, angle
        self.c, self.s = math.cos(math.radians(angle)), math.sin(math.radians(angle))

    def out(self, x, d):
        return self.x + x * self.c - d * self.s, self.d + x * self.s + d * self.c

    def poly(self, r):
        return Polygon([self.out(*p) for p in ((r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3]))])

    def data(self):
        return [round(self.x, 2), round(self.d, 2), round(self.angle, 4)]


def along(line):
    """A pose in the middle of a line, and the line's length."""
    x0, d0, x1, d1 = line
    return Pose((x0 + x1) / 2, (d0 + d1) / 2, math.degrees(math.atan2(d1 - d0, x1 - x0))), math.hypot(x1 - x0, d1 - d0)


def posts(i):
    """Where a piece that one walks under stands on the ground, such as the poles of a pergola or the trunk of a tree, as its list says. Otherwise nothing."""
    meta = models.entry(i.model) if i.model else {}
    if not meta.get('posts') or (i.opts.get('above_floor') or 0) > 0 or i.through: return []
    kx, kz = i.w / meta['size'][0], i.l / meta['size'][2]; c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[i.turn]
    return [rotate(Point(i.x + x * kx * c + z * kz * s, i.d - x * kx * s + z * kz * c).buffer(r * max(kx, kz)), i.angle, (i.x, i.d)) for x, z, r in meta['posts']]


def keeps_out(i):
    """What of a solid piece keeps a person out. One walks into a shower beside its glass, unless that has a door."""
    if i.type != 'shower' or i.model or (q := showers.parts(i.w, i.opts))['door']: return i.area
    a, b = i.w / 2, i.l / 2; c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[i.turn]
    front = [x + math.copysign(100, q['head']) * (abs(x) < a) for x in q['panel'] or []]      # shorter at the way in, so that it is easy to find
    lines = ([[(x, b) for x in front]] if front else []) + [[(k * a, -b), (k * a, b)] for name, k in (('left', -1), ('right', 1)) if name in q['glass']]
    return unary_union([rotate(LineString([(i.x + x * c + z * s, i.d - x * s + z * c) for x, z in line]).buffer(10), i.angle, (i.x, i.d)) for line in lines])


def shape_of(o):
    """The place an opening, wall or item takes on the plan."""
    return o.pose.poly(o.at) if getattr(o, 'pose', None) else box(*o.at)


def read_yaml(text, most=1_000_000):
    """The plan in a YAML text. A few lines of aliases to aliases can stand for billions of values, so they are counted first."""
    loader = yaml.SafeLoader(text)
    try:
        top, sizes = loader.get_single_node(), {}

        def count(n):
            if id(n) in sizes:
                if sizes[id(n)] is None: raise PlanError('The plan has an alias that contains itself')
                return sizes[id(n)]
            sizes[id(n)] = None
            parts = [] if isinstance(n, yaml.ScalarNode) else [q for pair in n.value for q in pair] if isinstance(n, yaml.MappingNode) else n.value
            sizes[id(n)] = 1 + sum(map(count, parts))
            if sizes[id(n)] > most: raise PlanError(f'The plan has more than {most} values. Check its YAML aliases (& and *)')
            return sizes[id(n)]
        if top is None: return None
        count(top)
        return loader.construct_document(top)
    except RecursionError:
        raise PlanError('The plan is nested too deeply')
    finally:
        loader.dispose()


def load(path, home=None):
    """home is the project's folder, for a draft that lies somewhere else."""
    try:
        raw = read_yaml(path.read_text(encoding='utf-8')) or {}
    except yaml.YAMLError as e:
        raise PlanError(f'{path} is not valid YAML: {e}')
    return parse(raw, path, home)


def parse(raw, path, home=None):
    """Validate the active plan and each independent editor alternative."""
    if wrong := ids.schema(raw):
        raise PlanError(f'{path}: {wrong}')
    if not isinstance(raw, dict) or 'design_options' not in raw:
        return parse_design(raw, path, home)
    active = dict(raw)
    options = active.pop('design_options')
    if not isinstance(options, dict) or set(options) != {'active', 'alternatives'}:
        raise PlanError('design_options needs active and alternatives')
    others = options['alternatives']
    if not isinstance(others, list) or len(others) > 7:
        raise PlanError('design_options.alternatives must be a list of up to seven plans')
    names = set()

    def check_name(name):
        if not isinstance(name, str) or not name.strip() or len(name) > 48 or not name.isprintable():
            raise PlanError('Design option names need 1 to 48 printable characters')
        if name.strip().lower() in names:
            raise PlanError(f'Duplicate design option name: {name}')
        names.add(name.strip().lower())

    check_name(options['active'])
    result = parse_design(active, path, home)
    result.alternatives = []
    for entry in others:
        if not isinstance(entry, dict) or set(entry) != {'label', 'plan'} or not isinstance(entry['plan'], dict):
            raise PlanError('Each design option needs a label and a plan')
        check_name(entry['label'])
        doc = entry['plan']
        if 'design_options' in doc or 'custom_models' in doc or 'schema' in doc:
            raise PlanError('Keep design_options, custom_models and schema at the project level')
        try:
            if 'custom_models' in active:
                doc = dict(doc, custom_models=active['custom_models'])
            result.alternatives.append(parse_design(doc, path, home))
        except PlanError as exc:
            raise PlanError(f"Design option {entry['label']}: {exc}") from exc
    return result


def parse_design(raw, path, home=None):
    wrong, copies = ids.problems(raw) if isinstance(raw, dict) else ([], [])
    if wrong:
        raise PlanError(f'{path} has {len(wrong)} problem(s):\n' + '\n'.join('  - ' + w for w in wrong))
    around, stops = outside.names(raw), raw.get('tour') if isinstance(raw, dict) else None
    if around and isinstance(stops, list):                 # places in the garden are stops of the tour too. The floors know only their rooms
        raw = {**raw, 'tour': [t for t in stops if t not in around]}
    m = _parse_design(raw, path, home)
    m.warnings += copies
    from . import guidelines, sections                     # they need this module
    m.outside, m.garden = None, {}
    if raw.get('outside') is not None:
        if twice := sorted({r.name for f in m.floors for r in f.rooms} & {*around}):
            raise PlanError(f'{path}: outside: a room is called {twice[0]} too. Give the garden, the pool or the area another name')
        try:
            m.outside, m.garden = outside.read(raw['outside'], m), raw['outside']
        except outside.Wrong as e:
            raise PlanError(f'{path} has {len(str(e).splitlines())} problem(s):\n{e}') from e
        m.warnings += m.outside.warnings
        there = {p['name']: p for p in m.outside.places}
        if isinstance(stops, list) and stops: m.tour = [t for t in stops if t not in around or t in there and there[t]['reached']] or m.tour
        else: m.tour = m.tour + [p['name'] for p in m.outside.places if p['reached']]
    if any(f.ceiling_holes for f in m.floors):             # cut out of the ceilings, and of the roof if there is one
        wrong, over = [], outside.roofed(m.garden, len(m.floors)) if m.outside and m.outside.data['roof'] else None
        for i, (f, above) in enumerate(zip(m.floors, [*m.floors[1:], None])): ceilingholes.build(f, m.outside.data['roof'] if i == over else None, above, wrong)
        if wrong: raise PlanError(f'{path} has {len(wrong)} problem(s):\n' + '\n'.join('  - ' + w for w in wrong))
    m.guidelines = guidelines.chosen(raw.get('guidelines'), wrong := [])
    if wrong: raise PlanError(f'{path} has {len(wrong)} problem(s):\n' + '\n'.join('  - ' + w for w in wrong))
    m.sections = []
    if raw.get('sections') is not None:
        wrong = []; m.sections = sections.read(raw, m.floors, wrong, m.warnings)
        if wrong: raise PlanError(f'{path} has {len(wrong)} problem(s):\n' + '\n'.join('  - ' + w for w in wrong))
        for f in m.floors: f.sections = m.sections
    # A library fixture starts off unless the plan already specifies an intensity.
    # All floors share the switch. Older plans keep their existing lighting.
    if 'lamps' not in m.lighting and any(models.entry(i.model).get('lampWatts')
                                         for f in m.floors for i in f.items):
        for floor in m.floors:
            floor.lighting = dict(floor.lighting, lamps=0)
    return m


def _parse_design(raw, path, home=None):
    """Check one floor, or a list of floors."""
    if isinstance(raw, dict) and 'custom_models' in raw:
        try:
            models.validate_custom(raw['custom_models'])
        except models.ModelError as e:
            raise PlanError(f'{path}: {e}') from e
    if not isinstance(raw, dict) or not raw.get('floors'):
        m = load_floor(raw, path, home=home)
        if raw.get('lifts') if isinstance(raw, dict) else None: raise PlanError(f'{path}: lifts need several floors. Write the plan as floors: (see projects/_starter/plan.yaml)')
        if m.stairs:
            raise PlanError(f'{path}: stairs need a floor to lead to. Write the plan as floors: (see projects/_starter/plan.yaml)')
        m.floors, m.level, m.elevation, m.title = [m], 0, 0, ''
        m.warnings += [*low_hung(m), *switches.warnings([m])]
        return m
    own = set(KEYS['floor'].split()) - {'name', 'ceiling', 'door_height'}
    lost = sorted(own & set(raw))
    wrong = [k for f in raw['floors'] for k in (set(f) - set(KEYS['floor'].split()) if isinstance(f, dict) else ['?'])] if isinstance(raw['floors'], list) else ['?']
    if lost or wrong:
        raise PlanError(f'{path}: ' + (f'with floors, write {", ".join(lost)} inside each floor' if lost else f'unknown setting in a floor: {", ".join(map(str, wrong))}. Allowed: {KEYS["floor"]}'))
    names = [str(r.get('name')) for f in raw['floors'] if isinstance(f.get('rooms'), list) for r in f['rooms'] if isinstance(r, dict)]
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        raise PlanError(f'{path}: every room needs its own name, also on different floors. Used twice: {", ".join(twice)}')
    top = {k: v for k, v in raw.items() if k not in ('floors', 'tour', 'start', 'notes')}
    floors, below, up = [], None, 0
    shafts = []
    for i, f in enumerate(raw['floors']):
        if not isinstance(f.get('lifts') or [], list): raise PlanError(f'{path}: {f.get("name") or f"Floor {i + 1}"}: lifts must be a list')
        for j, o in enumerate(f.get('lifts') or []):
            try: l = lifts.read(o, i, len(raw['floors']))
            except ValueError as e: raise PlanError(f'{path}: {f.get("name") or f"Floor {i + 1}"}: lift {j + 1}: {e}')
            l.id = len(shafts)
            shafts.append(l)
    for i, f in enumerate(raw['floors']):
        one = {k: v for k, v in {**top, **f, 'name': raw.get('name')}.items() if k not in ('height', 'id')}
        if i == 0 and raw.get('start'):
            one['start'] = raw['start']
        title = str(f.get('name') or f'Floor {i + 1}')
        if 'height' in f and (type(f['height']) not in (int, float) or not 0 < f['height'] < 1e5):
            raise PlanError(f'{path}: {title}: height must be a number of mm, from this floor to the next')
        try:
            m = load_floor(one, path, title, below, i == len(raw['floors']) - 1, f.get('height'), home, [lifts.on(l, i) for l in shafts if l.lo <= i <= l.hi], i == outside.roofed(raw.get('outside'), len(raw['floors'])))
        except PlanError as e:
            raise PlanError(f'{title}: {e}')
        m.level, m.elevation, m.title = i, up, title
        m.warnings[:] = [f'{title}: {w}' for w in m.warnings]
        up += m.height
        below = m
        floors.append(m)
    a, b = min(m.shell.bounds[0] for m in floors), min(m.shell.bounds[1] for m in floors)
    if abs(a) > .5 or abs(b) > .5:
        raise PlanError(f'{path}: the left and top edges of the whole building must be at 0, they are at {a:g}, {b:g}')
    for i, m in enumerate(floors[1:], 1):
        if not floors[i - 1].stairs and not any(l.lo < i <= l.hi for l in shafts):
            m.warnings.append(f'{m.title}: no stairs lead here and no lift stops here, so visitors cannot get here. Add stairs to {floors[i - 1].title}')
    for f in floors: f.warnings += [f'{f.title}: {w}' for w in low_hung(f)]
    m = floors[0]
    m.floors = floors
    if not isinstance(raw.get('tour') or [], list): raise PlanError(f'{path}: tour: expected a list of rooms, such as [{names[0]}]')
    if not isinstance(raw.get('notes') or [], list): raise PlanError(f'{path}: notes: expected a list of notes')
    m.tour = raw.get('tour') or names
    for t in m.tour:
        if t not in names:
            raise PlanError(f'{path}: tour: there is no room called "{t}"')
    m.warnings = [w for f in floors for w in f.warnings] + switches.warnings(floors)
    m.area = str(raw.get('area') or f'{sum(f.gross for f in floors):.0f} Sqm / {sum(f.gross for f in floors) * 10.7639:.0f} Sqft')
    m.notes = notes_of(raw)
    return m


def under_led(m, warn):
    """What hangs from the lowered part of an LED ceiling starts there. As underLed in editor/ceilings.js."""
    for q in (f for f in m.fittings if f['type'] == 'led_ceiling'):
        x0, y0, x1, y1 = q['at']; k = q.get('width', 0)
        whole = box(*q['at']); low = whole.difference(box(x0 + k, y0 + k, x1 - k, y1 - k)) if q['form'] == 'border' else whole
        heights = {round(ceilings.high(m, *p)) for p in ((x0 + 5, y0 + 5), (x1 - 5, y0 + 5), (x1 - 5, y1 - 5), (x0 + 5, y1 - 5), ((x0 + x1) / 2, (y0 + y1) / 2))}
        if len(heights) > 1: warn.append(f'LED ceiling at {x0:g}, {y0:g}: the ceiling above it is not level, so it is drawn under its lowest part')
        top = q.get('top', m.ceiling)
        for word, high, o in [('door', d.base + d.high, d) for d in m.doors] + [('window', w.head, w) for w in m.windows]:
            if top - q['drop'] < high - 1 and shape_of(o).buffer(100).intersection(low).area > 20000: warn.append(f'LED ceiling at {x0:g}, {y0:g}: its underside is {top - q["drop"]:g} high and covers the top of a {word}, which is {high:g} high')
        for f in m.fittings:
            if f['type'] in ('led_ceiling', 'cove', 'beam', 'duct', 'pipe', 'tray') or f.get('top', m.ceiling) != top: continue
            spots = [f['at'][:2]] if len(f.get('at', ())) == 2 else [f['line'][:2], f['line'][2:]] if 'line' in f else [f['at'][:2], f['at'][2:]]
            if all(low.covers(Point(p)) for p in spots):
                f['top'] = round(top - q['drop'], 1)
                if f['type'] == 'pendant': f['height'] = min(f.get('height', 1950), f['top'] - 150)


def low_hung(m):
    """Warnings for what hangs in the open too low to walk under. Asked once every floor is read: a room open to the floor above has its ceiling up there."""
    for f in m.fittings:
        if 'drop' not in f: continue
        thick = {'tray': 70, 'aircon': 210, 'track': 170, 'led_ceiling': 0}.get(f['type'])      # a track with its spots
        if thick is None: thick = f.get('depth', f.get('width'))
        low = f.get('top', m.ceiling) - f['drop'] - thick
        if low < 2000:
            yield (f'{EXPOSED[f["type"]][0].lower() if f["type"] in EXPOSED else "track light" if f["type"] == "track" else "LED ceiling" if f["type"] == "led_ceiling" else "air conditioner"} at {", ".join(f"{v:g}" for v in (f.get("line") or f["at"])[:2])}: '
                   f'its underside is {low:g} mm above the floor. People need 2000 mm to walk under it')


def notes_of(raw):
    return [re.sub(r'\{(\d+)\}', lambda q: f'{q[1]} mm ({ft_in(int(q[1]))})', str(n)) for n in raw.get('notes') or []]


def hood_top(f, i, up=0):
    """Let the hood above an island reach the ceiling of floor f. Returns how high that is above the island's floor, or None."""
    if 'island' not in i.opts or not (hood := cabinets.island_hood(i.w, i.l, i.opts)): return None
    c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[i.turn]; x, z = hood[:2]
    spots = [rotate(Point(i.x + u * c + w * s, i.d - u * s + w * c), i.angle, (i.x, i.d)) for u in (x - 150, x + 150) for w in (z - 150, z + 150)]
    i.opts['island']['top'] = round(up + min(ceilings.high(f, p.x, p.y) for p in spots) - (i.opts.get('above_floor') or 0), 1)
    return i.opts['island']['top']


def load_floor(raw, path, title='', below=None, last=True, height=None, home=None, shafts=(), roofed=True):
    bad, warn = [], []

    def number(x):
        return type(x) in (int, float) and abs(x) < 1e100 and math.isfinite(x)

    def keys(o, kind, where, need=()):
        if not isinstance(o, dict):
            bad.append(f'{where}: expected "key: value" settings, got {o!r}'); return False
        for k in set(o) - set(KEYS[kind].split()):
            bad.append(f'{where}: unknown setting "{k}". Allowed: {KEYS[kind]}')
        for k in ('inset', 'sill', 'head', 'thickness', 'height', 'above_floor', 'length', 'label_height', 'angle', 'offset', 'width'):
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
    for key in 'outline walls rooms columns doors windows hoods canopies signs niches partitions railings items labels dimensions services fittings tour notes stairs wall_finishes levels level_steps'.split():
        if key in raw and not isinstance(raw[key], list) and (raw[key] is not None or key in ('outline', 'walls', 'rooms')):
            bad.append(f'{key}: expected a list')
    for key in 'start context reference palette finishes lighting environment brand sales_plan'.split():
        if raw.get(key) is not None and not isinstance(raw[key], dict):
            bad.append(f'{key}: expected key: value settings')
    stop()
    for i, w in enumerate(raw['walls']):                   # a wall with an id is written {at: [left, top, right, bottom], id: ...}
        if isinstance(w, dict) and 'at' in w and (extra := sorted(set(w) - {'at', 'id'})):
            bad.append(f'wall {i + 1}: ' + ('write a wall with at, a rectangle, or with path, not with both' if 'path' in w else
                                         f'{", ".join(extra)} {"goes" if len(extra) == 1 else "go"} with path. A wall written with at is a rectangle and nothing else'))
    stop()
    named = ids.named(raw)
    raw = ids.nameless({**raw, 'walls': [ids.wall(w) for w in raw['walls']]})
    try:
        mark = brand.read(raw, path, home)
    except ValueError as e:
        bad.append(str(e))
        mark = {}
    stop()
    light_files = lightfiles.read(raw.get('light_files'), home or path.parent, bad)
    if not raw['rooms']: bad.append('rooms: add at least one room')
    if len(raw['outline']) < 3: bad.append('outline: give at least three points')
    for key in ('ceiling', 'door_height'):
        if key in raw and (not number(raw[key]) or raw[key] <= 0):
            bad.append(f'{key}: expected a positive height in mm')
    stop()
    if raw.get('language', 'en') not in ('en', *languages.CODES):
        bad.append(f'language: there are no drawings in "{raw["language"]}". It can be en, ' + ', '.join(languages.CODES))
    if type(raw.get('doors_open', False)) is not bool:
        bad.append('doors_open: write true or false')
    window_look, door_look = openingstyles.read(raw.get('window_style'), bad), openingstyles.read_doors(raw.get('door_style'), bad)
    north = raw.get('north')                               # which way is north, for the arrow on the sales plan
    if north is not None and (not number(north) or not 0 <= north < 360):
        bad.append('north: write how many degrees north lies from the top of the plan, clockwise, from 0 to below 360')
    sale, sold = NS(subtitle='', units='both', key=None), raw.get('sales_plan') or {}
    if keys(sold, 'sales_plan', 'sales_plan'):
        if not isinstance(sold.get('subtitle', ''), str): bad.append('sales_plan: subtitle must be text')
        elif sold.get('units', 'both') not in SALES_UNITS: bad.append(f'sales_plan: units must be one of {", ".join(SALES_UNITS)}')
        else: sale.subtitle, sale.units = sold.get('subtitle', '').strip(), sold.get('units', 'both')
        k = sold.get('key_plan')
        ring = lambda q: isinstance(q, list) and len(q) >= 3 and all(isinstance(p, list) and len(p) == 2 and all(number(v) for v in p) for p in q) and Polygon(q).area > 0
        if k is not None and keys(k, 'key_plan', 'sales_plan.key_plan', ('floor', 'unit')):
            if not ring(k['floor']) or not ring(k['unit']) or not isinstance(k.get('parts') or [], list) or not all(ring(q) for q in k.get('parts') or []):
                bad.append('sales_plan.key_plan: floor, unit and each of parts are outlines of three or more [x, d] points')
            else:
                sale.key = NS(floor=k['floor'], unit=k['unit'], parts=k.get('parts') or [])
    stop()
    m = NS(name=str(raw['name']), language=raw.get('language', 'en'), doors_open=raw.get('doors_open', False), area=raw.get('area'), date=str(raw.get('date') or ''), path=path, warnings=warn,
           accent=raw.get('accent', '#6f4a37'), accent_dark=raw.get('accent_dark', '#cfa587'), scale=raw.get('scale'),
           ceiling=raw.get('ceiling', 2700), door_height=raw.get('door_height', min(2100, raw.get('ceiling', 2700))), columns=[], doors=[], windows=[], hoods=[],
           partitions=[], items=[], rooms=[], dims=[], reference=raw.get('reference'), brand=mark, north=north, sales=sale, area_given=str(raw['area']) if raw.get('area') else '', named=named)
    for c in ('accent', 'accent_dark'):
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', str(getattr(m, c))):
            bad.append(f'{c}: use a colour such as "#0a5fd0"')
    m.pricing = raw.get('pricing', {})
    try:
        pricing.validate(m.pricing)
    except ValueError as e:
        bad.append(f'pricing: {e}')
    m.finishes = raw.get('finishes') or {}
    def finish_of(spec, w):                                # the finish of a surface: of the whole level, or the floor of one room
        if spec.get('kind') not in ('wood', 'tile', 'marble', 'carpet', 'concrete', 'paint', 'custom', *photofinish.KINDS, *tilings.KINDS):
            bad.append(f'{w}: unknown texture. Use wood, tile, marble, carpet, concrete, paint, {", ".join([*photofinish.KINDS, *tilings.KINDS])} or custom')
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', str(spec.get('color'))):
            bad.append(f'{w} needs a colour such as "#c2a37d"')
        for key, low, high in [('scale', .1, 10), ('rotation', 0, 360)]:
            if not number(spec.get(key)) or not low <= spec[key] <= high:
                bad.append(f'{w}: {key} must be between {low} and {high}')
        if 'second' in spec and spec.get('kind') not in tilings.KINDS: bad.append(f'{w}: only tiles in two colours have a second one: {", ".join(tilings.KINDS)}')
        elif 'second' in spec and not re.fullmatch(r'#[0-9a-fA-F]{6}', str(spec['second'])): bad.append(f'{w}: second needs a colour such as "#2b2a28"')
        for key, high in [('roughness', 1), ('metalness', 1), ('relief', 2)]:
            if key in spec and (not number(spec[key]) or not 0 <= spec[key] <= high):
                bad.append(f'{w}: {key} must be between 0 and {high}')
        for key in ('normal', 'roughness_map'):
            if key in spec and (not isinstance(spec[key], str) or len(spec[key]) > 2_000_000 or
                                not re.fullmatch(r'data:image/jpeg;base64,[A-Za-z0-9+/]+={0,2}', spec[key])):
                bad.append(f'{w}: {key} needs an embedded JPEG texture')
        if set(spec) - {'kind', 'color', 'second', 'scale', 'rotation', 'image', 'roughness', 'metalness', 'relief', 'normal', 'roughness_map'}:
            bad.append(f'{w}: unexpected setting')
        if spec.get('kind') == 'custom':
            image = spec.get('image')
            if not isinstance(image, str) or len(image) > 2_000_000 or not re.fullmatch(r'data:image/jpeg;base64,[A-Za-z0-9+/]+={0,2}', image):
                bad.append(f'{w} needs an embedded JPEG texture')
        elif 'image' in spec:
            bad.append(f'{w}: images require a custom texture')
    for surface, spec in m.finishes.items():
        if surface not in ('floor', 'wall', 'ceil') or not isinstance(spec, dict): bad.append('finishes: expected floor, wall or ceil settings')
        else: finish_of(spec, f'finishes: {surface}')
    m.palette = raw.get('palette') or {}
    for k, v in m.palette.items() if isinstance(m.palette, dict) else [(m.palette, '')]:
        if k not in MATERIALS: bad.append(f'palette: unknown material "{k}". Available: {", ".join(MATERIALS)}')
        elif not re.fullmatch(r'#[0-9a-fA-F]{6}', str(v)): bad.append(f'palette: {k} needs a colour such as "#c2a37d"')
    m.environment = raw.get('environment') or {}
    limits = dict(rotation=360, intensity=3, brightness=3, contact=1, occlusion=1, rays=1, haze=1, breeze=1, ripples=1, bounce=1)
    optics = dict(fov=(40, 90), ior=(1, 2.4), thickness=(1, 50))
    choices = dict(glass=('clear', 'smoke', 'frosted'), tone=('aces', 'agx', 'neutral'),
                   textile=('linen', 'velvet'), casing=('simple', 'classic'))
    for key, value in m.environment.items():
        if key in ('reflections', 'auto_exposure'):
            if not isinstance(value, bool): bad.append(f'environment: {key} must be true or false')
            continue
        if key in choices:
            if value not in choices[key]: bad.append(f'environment: {key} must be one of {", ".join(choices[key])}')
            continue
        if key in optics:
            low, high = optics[key]
            if not number(value) or not low <= value <= high:
                bad.append(f'environment: {key} must be between {low} and {high}')
            continue
        if key == 'preset':
            if value not in ('coast', 'hills') or 'image' in m.environment:
                bad.append('environment: use coast or hills as the preset, or provide an image')
        elif key == 'image':
            if not isinstance(value, str) or len(value) > 24_000_000 or not re.fullmatch(
                    r'data:image/(?:jpeg|vnd\.radiance);base64,[A-Za-z0-9+/]+={0,2}', value):
                bad.append('environment: use an embedded Radiance HDR or JPEG panorama')
        elif key not in limits:
            bad.append(f'environment: unknown setting "{key}". Allowed: preset, image, reflections, auto_exposure, {", ".join([*limits, *optics, *choices])}')
        elif not number(value) or not 0 <= value <= limits[key]:
            bad.append(f'environment: {key} must be between 0 and {limits[key]}')
    m.lighting = raw.get('lighting') or {}
    limits = dict(direct=(0, 2), sky=(0, 2), warmth=(0, 1), softness=(0, 1), lamps=(0, 2), exposure=(.5, 2))
    for key, value in m.lighting.items():
        if key == 'night':                                 # baked light for the evening as well, see bake
            if not isinstance(value, bool): bad.append('lighting: night must be true or false')
        elif key == 'ceiling':                             # the lights of floors without fittings
            if str(value) not in lights.STYLES: bad.append(f'lighting: ceiling must be {", ".join(list(lights.STYLES)[:-1])} or {list(lights.STYLES)[-1]}')
        elif key == 'beam':                                # of the downlights and tracks that say nothing themselves
            if str(value) not in lights.BEAMS: bad.append(f'lighting: beam must be {", ".join(lights.BEAMS[:-1])} or {lights.BEAMS[-1]}')
        elif key not in limits:
            bad.append(f'lighting: unknown setting "{key}". Allowed: {", ".join(limits)}, night, ceiling, beam')
        else:
            low, high = limits[key]
            if not number(value) or not low <= value <= high:
                bad.append(f'lighting: {key} must be between {low} and {high}')
    if m.scale is not None and (not number(m.scale) or not 1 <= m.scale <= 5000):
        bad.append('scale: the scale of the sheets, from 1 to 5000. Write 50 for 1:50')
    m.sun = raw.get('sun') or [-15.8, 15, 13.4]
    if nums(m.sun, 3, 'sun') and m.sun[1] <= 0: bad.append('sun: the middle number is the height and must be above 0')
    m.outline = [p for i, p in enumerate(raw['outline']) if nums(p, 2, f'outline point {i + 1}')]
    stop()
    shell = Polygon(m.outline)
    if not shell.is_valid or len(m.outline) < 3:
        bad.append('outline: the points cross over each other'); stop()
    if not title and (shell.bounds[0] != 0 or shell.bounds[1] != 0):
        bad.append(f'outline: the left and top edges must be at 0, they are at {shell.bounds[:2]}')
    m.shell = shell
    m.width, m.depth = shell.bounds[2:]
    if m.width * m.depth > LARGEST * 1e6:
        bad.append(f'outline: the floor is {m.width / 1000:,.0f} by {m.depth / 1000:,.0f} m. The largest is {LARGEST:,} sq m, measured as a rectangle. Sizes are in mm'); stop()

    def point(o, key, where, inside=False):
        if key in o and nums(o[key], 2, f'{where}.{key}') and inside:
            x, d = o[key]
            if not (0 <= x < m.width and 0 <= d < m.depth):
                bad.append(f'{where}.{key}: point must be within the plan bounds')

    m.gross = shell.area / 1e6
    m.area = str(m.area or f'{m.gross:.0f} Sqm / {m.gross * 10.7639:.0f} Sqft')
    m.walls = rects([w for w in raw['walls'] if not isinstance(w, dict)], 'wall')
    m.lifts = list(shafts)
    m.walls = m.walls + [q for l in m.lifts for q in l.walls]
    m.slants = []                                          # walls along a path, one shape per straight piece, and their thickness
    slanted, wall_heights, m.curved = [], [], []
    for i, o in enumerate(w for w in raw['walls'] if isinstance(w, dict)):
        w = f'wall with a path {i + 1}'
        if not keys(o, 'wall', w, ('path',)): continue
        if not isinstance(o['path'], list) or len(o['path']) < 2: bad.append(f'{w}: give two or more [x, d] points'); continue
        if not all(nums(p, 2, w) for p in o['path']): continue
        t, closed = o.get('thickness', 100), o['path'][0] == o['path'][-1] and len(o['path']) > 3
        top = o.get('height', m.ceiling)
        if not 100 <= top <= m.ceiling:
            bad.append(f'{w}: height must be between 100 and {m.ceiling} mm')
            continue
        if t <= 0:
            bad.append(f'{w}: thickness must be positive')
            continue
        if 'bow' in o:                                     # part of a circle, from here on a path with many points
            if wrong := curves.problem(o): bad.append(f'{w}: {wrong}'); continue
            bent = curves.Curve(o); o = {**o, 'path': bent.points}
            m.curved.append([bent, len(slanted), top])
        wall_heights.append(top)
        line = Polygon(o['path']).exterior if closed else LineString(o['path'])
        slanted.append(line.buffer(t / 2, cap_style='flat', join_style='mitre').intersection(shell))
        for p, q in zip(o['path'], o['path'][1:]):
            m.slants.append(([*p, *q], t))
        if 'bow' in o and LineString(o['path']).difference(shell).length > 10: bad.append(f'{w}: its curve leaves the building. The outer walls are straight')
    if m.curved:                                           # close the corners where a curve meets the end of another wall
        ends = [(p, q, o.get('thickness', 100), o.get('height', m.ceiling)) for o in raw['walls'] if isinstance(o, dict) and isinstance(o.get('path'), list) and 'bow' not in o and len(o['path']) > 1
                for p, q in ((o['path'][0], o['path'][1]), (o['path'][-1], o['path'][-2]))]
        ends += [(c.points[k], c.points[n], c.t, top) for c, _, top in m.curved for k, n in ((0, 1), (-1, -2))]
        for a, b, c, e in m.walls:
            v = e - b > c - a; one, two = ([(a + c) / 2, b], [(a + c) / 2, e]) if v else ([a, (b + e) / 2], [c, (b + e) / 2])
            ends += [(one, two, min(c - a, e - b), m.ceiling), (two, one, min(c - a, e - b), m.ceiling)]
        for k, (c, i, top) in enumerate(m.curved):
            slanted[i] = unary_union([slanted[i], *curves.joints(c, [q[:3] for q in ends if q[3] == top])]).intersection(shell)
            m.curved[k] = (c, slanted[i])
    m.wall_boxes = [box(*q) for q in m.walls]

    def leaning(o, w):
        """An opening given as a line along a wall. The thickness comes from the wall it sits in."""
        if not nums(o['line'], 4, w): return None
        pose, long = along(o['line'])
        t = o.get('thickness')
        if not t:
            mid = Point(pose.x, pose.d)
            near = [(LineString([q[:2], q[2:]]).distance(mid), k) for q, k in m.slants]
            near += [(box(*q).distance(mid), min(q[2] - q[0], q[3] - q[1])) for q in m.walls]
            for q in raw.get('partitions') or []:
                if isinstance(q, dict) and isinstance(q.get('line'), list) and len(q['line']) == 4 and all(number(a) for a in q['line']):
                    near.append((LineString([q['line'][:2], q['line'][2:]]).distance(mid), max(40, q['thickness'] if number(q.get('thickness')) else 0)))
            off, t = min(near, key=lambda q: q[0]) if near else (1e9, 0)
            if off > 250: bad.append(f'{w}: its line does not follow a wall'); return None
        return pose, [-long / 2, -t / 2, long / 2, t / 2]
    for i, c in enumerate(raw.get('columns') or []):
        if nums(c, (3, 4), f'column {i + 1}'):
            m.columns.append([*c, c[2]] if len(c) == 3 else list(c))

    own = raw.get('doors') or []
    for i, o in enumerate([*own, *(q for l in m.lifts for q in l.entries)] if isinstance(own, list) else own):
        w = f'door {i + 1}'
        if not keys(o, 'door', w, ('swing',)) or o.get('swing') not in tuple(TURN):
            if isinstance(o, dict) and o.get('swing') not in tuple(TURN): bad.append(f'{w}: swing must be up, down, left or right')
            continue
        if i < len(own): o, took = openingstyles.door(o, door_look, openingstyles.trim(window_look))
        else: took = ()                                    # the doors of a lift are of steel
        pose = None
        if o.get('line'):
            got = leaning(o, w)
            if not got: continue
            pose, at = got
            q = DIR[o['swing']]
            if abs(q[0] * -pose.s + q[1] * pose.c) < .2: bad.append(f'{w}: it cannot swing {o["swing"]}, that is along the wall'); continue
            o = {**o, 'at': at, 'swing': 'down' if q[0] * -pose.s + q[1] * pose.c > 0 else 'up'}
            if not o.get('double'):
                if o.get('hinge') not in tuple(DIR): bad.append(f'{w}: hinge must be left, right, top or bottom'); continue
                q = DIR[o['hinge']]
                o['hinge'] = 'right' if q[0] * pose.c + q[1] * pose.s > 0 else 'left'
        elif not o.get('at'): bad.append(f'{w}: give at (or line, for a wall at an angle)'); continue
        elif not rects([o['at']], w): continue
        at, v = o['at'], o['swing'] in ('left', 'right')
        kind = o.get('slide')
        folded = bool(o.get('fold'))
        if kind is not None and (not isinstance(kind, str) or kind not in doors.KINDS):
            bad.append(f'{w}: slide must be ' + ' or '.join(f'{k} ({t})' for k, t in doors.KINDS.items())); continue
        if kind and o.get('inset'): bad.append(f'{w}: inset is only for doors that swing'); continue
        if folded and kind: bad.append(f'{w}: a door cannot both slide and fold'); continue
        if folded and o.get('inset'): bad.append(f'{w}: inset is only for doors that swing'); continue
        dbl = bool(o.get('double'))
        look = o.get('glass') if isinstance(o.get('glass'), str) else None      # what its glass is like
        if look is not None and look not in openings.GLASS: bad.append(f'{w}: glass must be true, false, ' + ' or '.join(openings.GLASS)); continue
        if 'finish' in o and o['finish'] not in photofinish.CABINETS: bad.append(f'{w}: finish must be one of ' + ', '.join(photofinish.CABINETS)); continue
        if 'color' in o and not re.fullmatch(r'#[0-9a-fA-F]{6}', str(o['color'])): bad.append(f'{w}: color needs a colour such as "#59645d"'); continue
        solid = 'finish' in o or 'color' in o             # so it is not glass, unless it slides in panels
        halves, tall = 2 if dbl else 1, o.get('height')
        count, tracks = o.get('panels', 2 * halves), o.get('tracks')
        if ('panels' in o or 'tracks' in o) and kind != 'panel': bad.append(f'{w}: panels and tracks are for slide: panel'); continue
        if not isinstance(count, int) or isinstance(count, bool) or not 2 * halves <= count <= 6 * halves or count % halves: bad.append(f'{w}: panels must be ' + ('an even number from 4 to 12, as it opens to both sides' if dbl else 'from 2 to 6')); continue
        each = count // halves
        if tracks is None: tracks = min(each, max(2, min(3, int((at[2] - at[0] if v else at[3] - at[1]) // 44))))      # as many as the wall has room for
        if not isinstance(tracks, int) or isinstance(tracks, bool) or not 2 <= tracks <= min(each, 4): bad.append(f'{w}: tracks must be from 2 to {min(each, 4)}, with {each} panels{" on each side" if dbl else ""}'); continue
        if tall is not None and (not number(tall) or not 1800 <= tall <= m.ceiling): bad.append(f'{w}: height must be from 1800 to the ceiling at {m.ceiling:g}'); continue
        empty = o.get('passage', False)                    # an opening to walk through, with no door in it
        if not isinstance(empty, bool): bad.append(f'{w}: passage must be true or false'); continue
        if empty and (kind or folded or 'glass' in o or 'curtains' in o or o.get('inset') or 'finish' in o or 'color' in o or any(k in o for k in ('handle', 'metal', 'bars', 'solid_below'))): bad.append(f'{w}: a passage has no door. Leave out slide, fold, glass, inset, curtains, finish, color, handle, metal, bars and solid_below, or passage'); continue
        frame = 0 if empty else 80 if dbl or kind == 'panel' or folded else 50
        if o['swing'] not in tuple(TURN):
            bad.append(f'{w}: swing must be up, down, left or right'); continue
        sides = ('top', 'bottom') if v else ('left', 'right')
        if not dbl and o.get('hinge') not in sides:
            bad.append(f'{w}: a door that {"slides on the side" if kind else "folds" if folded else "swings"} {o["swing"]} needs hinge: {sides[0]} or {sides[1]}'); continue
        hung = curtains.read(o['curtains'], w, bad) if 'curtains' in o else None
        s, inset = DIR[o['swing']], o.get('inset', 0)
        a, b = (at[1], at[3]) if v else (at[0], at[2])
        face = (at[2] if s[0] > 0 else at[0]) if v else (at[3] if s[1] > 0 else at[1])
        face -= sum(s) * inset
        leaves = []
        extra = {}
        firsts = [h == sides[0] for h in (sides if dbl else (o['hinge'],))]
        for h in (sides if dbl else (o['hinge'],)) if not kind and not folded else ():
            first = h == sides[0]
            u, n = (a if first else b), 1 if first else -1
            leaves.append(dict(h=[face, u] if v else [u, face], open=list(s), shut=[0, n] if v else [n, 0],
                               w=(b - a) / (2 if dbl else 1), glass=bool(o.get('glass', dbl and not solid))))
        if kind:
            thick = at[2] - at[0] if v else at[3] - at[1]
            if kind != 'wall' and thick < 90: bad.append(f'{w}: the wall is {thick:.0f} mm thick. slide: {kind} needs 90'); continue
            if kind == 'panel' and thick < 44 * tracks: bad.append(f'{w}: the wall is {thick:.0f} mm thick. {tracks} tracks need {44 * tracks}'); continue
            extra = doors.slide(kind, at, v, s, firsts, dbl, bool(o.get('glass', dbl and not solid or kind == 'panel')), each, tracks)
            leaves = extra.pop('leaves')
        if folded:
            extra = doors.fold(at, v, s, firsts, bool(o.get('glass', False)))
            leaves = extra.pop('leaves')
        if empty: leaves = []
        if 'arch' in o and (kind == 'panel' or folded): bad.append(f'{w}: a door that {"folds" if folded else "slides in panels"} needs a flat top. An arch is for a door that swings, slides along the wall or into it, and for a passage'); continue
        if o.get('relief') == doors.FLAT: o = {k: q for k, q in o.items() if k != 'relief'}
        if 'relief' in o and (not isinstance(o['relief'], str) or o['relief'] not in doors.RELIEFS): bad.append(f'{w}: relief must be ' + ', '.join(doors.RELIEFS) + f' or {doors.FLAT}'); continue
        if 'relief' in o and (empty or folded or kind == 'panel' or any(q.get('glass') for q in leaves)): bad.append(f'{w}: relief is carved on a solid leaf that swings or slides. This door is of glass, folds or has no leaf'); continue
        if ('frame' in o or 'frame_width' in o) and (not leaves or not all(q.get('glass') for q in leaves)): warn.append(f'{w}: frame and frame_width are for a door of glass, so they do nothing here. A solid door has a color')
        if 'frame' in o and not re.fullmatch(r'#[0-9a-fA-F]{6}', str(o['frame'])): bad.append(f'{w}: frame must be a colour like "#ffffff"'); continue
        if 'frame_width' in o and (not number(o['frame_width']) or not 20 <= o['frame_width'] <= 150): bad.append(f'{w}: frame_width must be from 20 to 150 mm'); continue
        if doors.wrong(o, w, bad): continue
        curve = arches.read(o, b - a + 2 * frame, tall or m.door_height, True, w, bad)
        hole = [at[0], at[1] - frame, at[2], at[3] + frame] if v else [at[0] - frame, at[1], at[2] + frame, at[3]]
        m.doors.append(NS(took=took, at=at, hole=hole, v=v, frame=frame, leaves=leaves, double=(dbl or kind == 'panel') and not empty, arch=curve, passage=empty, lift=None, screen=False, outside=bool(o.get('outside')), pose=pose, hung=hung, swing=s, tall=tall, high=tall or m.door_height, look=look if look != 'clear' else None, finish=o.get('finish'), color=o.get('color'), relief=o.get('relief'), parts=doors.parts(o), trim={a: o[b] for a, b in (('c', 'frame'), ('w', 'frame_width')) if b in o},
                          slide=kind, fold=folded, **{'arrow': [], 'park': [], 'back': [], 'block': [], 'rail': None, **extra}))
    if m.door_height > m.ceiling and any(d.tall is None for d in m.doors):
        bad.append(f'door_height: the doors are {m.door_height:g} mm high and the ceiling is at {m.ceiling:g}. Give a door_height that fits under it')
    for l, d in zip([l for l in m.lifts for _ in l.entries][::-1], m.doors[::-1] if not bad else ()): d.lift = l
    m.ceiling_holes, m.pierced, m.sky_data = ceilingholes.read(raw.get('ceiling_openings'), keys, bad), [], []
    for i, o in enumerate(raw.get('windows') or []):
        w = f'window {i + 1}'
        pose = None
        if keys(o, 'window', w) and o.get('line'):
            got = leaning(o, w)
            if not got: continue
            pose, o = got[0], {**o, 'at': got[1]}
        if keys(o, 'window', w, ('at',)) and rects([o['at']], w):
            g = bool(o.get('glazed'))
            over = o.get('over')                           # its glass goes on this far into the ceiling
            s, h = o.get('sill', 100 if g else 900), o.get('head', m.ceiling if over is not None else m.ceiling - 200 if g else m.door_height)
            if over is not None:
                if not number(over) or not ceilingholes.OVER[0] <= over <= ceilingholes.OVER[1]: bad.append(f'{w}: over must be from {ceilingholes.OVER[0]} to {ceilingholes.OVER[1]} mm'); continue
                if h != m.ceiling: bad.append(f'{w}: with over its glass goes on into the ceiling, so its head is the ceiling at {m.ceiling:g}. Leave out head'); continue
                if odd := [k for k in ('arch', 'shape') if k in o] + (['glass: none'] if o.get('glass') == openings.NONE else []): bad.append(f'{w}: over does not go with {" or ".join(odd)}'); continue
            if not 0 <= s < h <= m.ceiling:
                bad.append(f'{w}: sill {s} and head {h} must fit under the {m.ceiling} ceiling'); continue
            size = max(o['at'][2] - o['at'][0], o['at'][3] - o['at'][1])
            o = openingstyles.window(o, window_look, size, h - s, w, bad)
            if not isinstance(o.get('joints') or [], list) or not all(number(v) for v in o.get('joints') or []): bad.append(f'{w}: joints must be a list of places along the wall in mm'); continue
            m.windows.append(NS(over=over, facing=1, corner=None, hatch=openings.hatch(o, w, bad), arch=arches.read(o, max(o['at'][2] - o['at'][0], o['at'][3] - o['at'][1]), h - s, False, w, bad), shape=o.get('shape'), outline=shapes.read(o, max(o['at'][2] - o['at'][0], o['at'][3] - o['at'][1]), h - s, w, bad), form=None, own=openings.read(o, w, bad), design=None, at=o['at'], hung=curtains.read(o['curtains'], w, bad) if 'curtains' in o else None, sill=s, head=h, glazed=g, joints=o.get('joints') or [], v=not pose and o['at'][3] - o['at'][1] > o['at'][2] - o['at'][0], pose=pose))
    for i, o in enumerate(raw.get('hoods') or []):
        if keys(o, 'hood', f'hood {i + 1}', ('at',)) and rects([o['at']], f'hood {i + 1}'):
            sill, head = o.get('sill', 250), o.get('head', 2400)
            if not 0 <= sill < head: bad.append(f'hood {i + 1}: head {head} must be above sill {sill}, and sill cannot be below the floor'); continue
            m.hoods.append(NS(at=o['at'], sill=sill, head=head))
    shopfront.read(raw, m, keys, nums, bad)
    m.cladding = raw.get('cladding') or []
    if not isinstance(m.cladding, list): bad.append('cladding: expected a list of shapes'); m.cladding = []
    for i, points in enumerate(m.cladding):
        w = f'cladding {i + 1}'
        if not isinstance(points, list) or len(points) < 3: bad.append(f'{w}: expected three or more points, such as [[0, 0], [600, 0], [600, 40]]')
        else: [nums(p, 2, f'{w} point {k + 1}') for k, p in enumerate(points)]
    for i, o in enumerate(raw.get('partitions') or []):
        w = f'partition {i + 1}'
        if keys(o, 'partition', w, ('line',)) and nums(o['line'], 4, w):
            L = o['line']
            pose = None
            if L[0] != L[2] and L[1] != L[3]:              # at an angle: gaps are measured from the start of the line
                pose, long = along(L)
                pose = Pose(L[0], L[1], pose.angle)
                L = [0, 0, long, 0]
            elif L[0] > L[2] or L[1] > L[3]: bad.append(f'{w}: write the line from left to right or from top to bottom'); continue
            v = not pose and L[0] == L[2]
            previous, end = (L[1], L[3]) if v else (L[0], L[2])
            if previous >= end: bad.append(f'{w}: its two ends are the same point'); continue
            gaps = o.get('gaps') or []
            if not isinstance(gaps, list):
                bad.append(f'{w}: gaps must be a list of pairs')
                continue
            if not all(nums(gap, 2, f'{w} gap') for gap in gaps): continue
            for a, b in sorted(gaps):
                if not previous <= a < b <= end:
                    bad.append(f'{w}: gaps must fit within the partition without overlapping')
                previous = b
            m.partitions.append(NS(pose=pose, line=L, v=v, gaps=sorted(gaps), drawn=o.get('gaps_on_plan', True), thickness=o.get('thickness', 0)))
    absent = {}                                            # models of a collection that are not on this computer: {name: (its collection, whether it is unknown)}
    gone = lambda found: (found['missing'], bool(found.get('unknown')))
    packs.gather(linked(raw.get('items') or []))           # those of a downloaded collection that are not here are taken together
    for i, o in enumerate(raw.get('items') or []):
        w = f'item {i + 1}'
        if not keys(o, 'item', w, ('type', 'at')):
            continue
        t, at = o['type'], o['at']
        if not isinstance(t, str) or t not in SYMBOLS:
            bad.append(f'{w}: unknown type "{t}". Available: {", ".join(sorted(SYMBOLS))}'); continue
        if 'parametric' in o and ('model' in o or 'above' in o):
            bad.append(f'{w}: parametric furniture cannot include model or above'); continue
        got, files, row, above = None, {}, None, None
        if 'fronts' in o and (wrong := cabinets.colours(o)): bad.append(f'{w} ({t}): {wrong}'); continue
        if wrong := cabinets.settings(o): bad.append(f'{w} ({t}): {wrong}'); continue
        sides = {}                                         # the runs around a corner: {left or right: (units, above)}
        if isinstance(o.get('model'), list) or o.get('above') is not None:      # units side by side, and more on the wall above
            try:
                if not isinstance(o.get('model'), list): raise models.ModelError('above needs a list of units in model')
                files, row = models.row(o['model'], home or path.parent)
                if o.get('above') is not None:
                    more, above = models.row(o['above'], home or path.parent); files |= more
                for k in ('left', 'right'):
                    if k not in o: continue
                    more, side_row = models.row(o[k]['model'], home or path.parent); files |= more
                    side_above = None
                    if o[k].get('above') is not None:
                        more, side_above = models.row(o[k]['above'], home or path.parent); files |= more
                    sides[k] = side_row, side_above
                if 'island' in o and 'model' in o['island']:
                    more, side_row = models.row(o['island']['model'], home or path.parent); files |= more
                    sides['back'] = side_row, None
                above = cabinets.hung(above, o.get('wall_start')); sides = {k: (a, cabinets.hung(b, o.get('wall_start'))) for k, (a, b) in sides.items()}
            except models.ModelError as e:
                bad.append(f'{w} ({t}): model: {e}'); continue
            if wrong := next((e for a, b in ((row, above), *sides.values()) if (e := cabinets.misplaced(a) or cabinets.misplaced(b, True))), None): bad.append(f'{w} ({t}): {wrong}'); continue
            high = max(max(cabinets.tallest(a), cabinets.tallest(b, True)) for a, b in ((row, above), *sides.values()))
            if wrong := cabinets.corner_gap(row, above, {k: v for k, v in sides.items() if k != 'back'}): bad.append(f'{w} ({t}): {wrong}'); continue
            if 'top_panel' in o: high = max(high, 2220) + o['top_panel']
            if high and high + (o.get('above_floor') or 0) > m.ceiling + 1: bad.append(f'{w} ({t}): its units reach {high + (o.get("above_floor") or 0):g}, higher than the ceiling at {m.ceiling:g}'); continue
            if 'height' in o: bad.append(f'{w} ({t}): units in a row keep their own height, so leave height out'); continue
            absent |= {n: gone(f) for n, f in files.items() if isinstance(f, dict) and f.get('missing')}
        elif o.get('model') is not None:
            try:
                file = raw.get('custom_models', {}).get(str(o['model']))
                if file is None:
                    file = models.find(str(o['model']), home or path.parent)
                got = models.read(file); files = {str(o['model']): file}
            except models.ModelError as e:
                bad.append(f'{w} ({t}): model: {e}'); continue
            size = models.plan_size(str(o['model']), got)   # a newer bed of the library is its mattress on the plan, and its covers hang past it
            if 'height' in o and o['height'] <= 0: bad.append(f'{w} ({t}): height must be more than 0'); continue
            if got.get('missing'): absent[str(o['model'])] = gone(got)
        elif t in ('chair', 'decor'): bad.append(f'{w}: a {t} needs a model, such as {dict(chair="dining_chair", decor="slim_vase")[t]}'); continue
        if not nums(at, (2, 4) if t == 'plant' or got else 4, w): continue
        if 'size' in o and (not number(o['size']) or o['size'] <= 0):
            bad.append(f'{w}: size must be a positive number')
            continue
        if 'seats' in o and (type(o['seats']) is not int or not (0 if t in ('bar', 'table') else 1) <= o['seats'] <= SEATS):
            bad.append(f'{w}: seats must be a whole number, from 1 to {SEATS} (0 only for a bar or a table without seats)')
            continue
        if got and len(at) == 2:                          # a place: the model keeps its real size
            side = o.get('face', 'down') in ('left', 'right')
            a, b = (round(v) / 2 for v in (size[2 if side else 0], size[0 if side else 2]))
            at = [round(at[0] - a, 1), round(at[1] - b, 1), round(at[0] + a, 1), round(at[1] + b, 1)]
        if t == 'plant' and len(at) == 2:
            r = 240 * o.get('size', 1)
            at = [at[0] - r, at[1] - r, at[0] + r, at[1] + r]
        if not rects([at], f'{w} ({t})') or o.get('face', 'down') not in tuple(TURN):
            if o.get('face', 'down') not in tuple(TURN): bad.append(f'{w} ({t}): face must be up, down, left or right')
            continue
        r = TURN[o.get('face', 'down')]
        a, b = at[2] - at[0], at[3] - at[1]
        opts = {k: o[k] for k in ('seats', 'headboard', 'pillows', 'size', 'above_floor', 'plants', 'ends', 'height', 'material', 'chairs', 'computer', 'drawers', 'lamp', 'design', 'mirror', 'wall_lights', 'glass', 'opening', 'metal', 'tint') if k in o}
        if 'parametric' in o:
            error = parametric.problem(o, b if r % 2 else a, a if r % 2 else b, m.ceiling)
            if error:
                bad.append(f'{w}: parametric: {error}'); continue
            opts['parametric'] = parametric.settings(o)
            if made := parametric.finishes(o): opts['finishes'] = made
            if t == 'table':
                opts['seats'] = 0
        if 'colors' in o:                                  # the colours of this piece alone: by the material that a part is made of, or part1, part2 ... of a model
            c = o['colors']
            if row or 'fronts' in (o.get('parametric') or {}): bad.append(f'{w} ({t}): colors is not for cabinets' + (': give a list of units fronts' if row else ' with round ends, which have colours in parametric')); continue
            if not isinstance(c, dict) or not c: bad.append(f'{w} ({t}): colors needs a colour for each material, such as {{fabric: "#8a3b2f"}}'); continue
            if wrong := [k for k in c if k not in MATERIALS and not (got and re.fullmatch(r'part[1-9]\d?', str(k)))]:
                bad.append(f'{w} ({t}): colors: unknown material "{wrong[0]}". Available: {", ".join(MATERIALS)}' + (', or part1, part2 and so on for the parts of a model' if got else '')); continue
            if wrong := [k for k, v in c.items() if not re.fullmatch(r'#[0-9a-fA-F]{6}', str(v))]: bad.append(f'{w} ({t}): colors: {wrong[0]} needs a colour such as "#8a3b2f"'); continue
            opts['colors'] = dict(c)
        if 'finishes' in o:                                 # what the parts of this piece are covered with, by the same names
            c = o['finishes']
            if 'fronts' in (o.get('parametric') or {}): bad.append(f'{w} ({t}): finishes is not for cabinets with round ends'); continue
            if row and (wrong := cabinets.finishes(o)): bad.append(f'{w} ({t}): {wrong}'); continue
            if not isinstance(c, dict) or not c: bad.append(f'{w} ({t}): finishes needs one for each material, such as {{fabric: boucle}}'); continue
            if wrong := [k for k in c if not row and k not in MATERIALS and not (got and re.fullmatch(r'part[1-9]\d?', str(k)))]:
                bad.append(f'{w} ({t}): finishes: unknown material "{wrong[0]}". Available: {", ".join(MATERIALS)}' + (', or part1, part2 and so on for the parts of a model' if got else '')); continue
            if wrong := [k for k, v in c.items() if not row and v not in photofinish.COVERS]: bad.append(f'{w} ({t}): finishes: {wrong[0]} must be one of {", ".join(photofinish.COVERS)}'); continue
            opts['finishes'] = dict(c)
        if wrong := basics.problem(o, t, not got and not row and 'parametric' not in o, m.ceiling): bad.append(f'{w} ({t}): {wrong}'); continue
        if not got and not row and 'parametric' not in o: basics.settle(opts, t)
        if 'computer' in o and (t != 'desk' or got or o['computer'] not in ('monitor', 'laptop')): bad.append(f'{w} ({t}): computer must be monitor or laptop, on a desk without a model')
        if opts.get('computer') == 'monitor': del opts['computer']          # what a desk has anyway, so the plan keeps its light
        if 'drawers' in o and (t != 'desk' or got or o['drawers'] not in ('left', 'right')): bad.append(f'{w} ({t}): drawers must be left or right, as the person at the desk sees it, on a desk without a model')
        if 'lamp' in o and (t != 'desk' or got or not isinstance(o['lamp'], bool)): bad.append(f'{w} ({t}): lamp must be true or false, on a desk without a model')
        if opts.get('lamp') is True: del opts['lamp']                       # what a desk has anyway
        for k, known in dict(design=('washbasin', 'vanity'), mirror=('arched', 'square', 'none'), wall_lights=(True, False)).items():
            if k in o and (t != 'basin' or got or not any(o[k] is v or isinstance(v, str) and o[k] == v for v in known)): bad.append(f'{w} ({t}): {k} must be {" or ".join(str(v).lower() for v in known)}, on a basin without a model')
        if 'wall_lights' in o and o.get('design') != 'vanity': bad.append(f'{w} ({t}): wall_lights needs design: vanity')
        if 'switch' in o and (t != 'wall_light' or not switches.good(o['switch'])): bad.append(f'{w} ({t}): switch is for a wall_light, the name of the switch that works it: {switches.WORDS}'); continue
        if t == 'wall_light':
            if got: bad.append(f'{w} ({t}): leave model out. The lamps of the library are type: decor'); continue
            if extra := o.keys() - {'type', 'at', 'face', 'angle', 'added', 'switch', *walllights.USUAL, 'light_file', 'light_turn'}: bad.append(f'{w} ({t}): remove {", ".join(sorted(extra))}'); continue
            if error := walllights.problem(o, b if r % 2 else a, a if r % 2 else b, m.ceiling): bad.append(f'{w} ({t}): {error}'); continue
            if error := lightfiles.problem(o, light_files): bad.append(f'{w} ({t}): {error}'); continue
            opts = walllights.settings(o) | {k: o[k] for k in ('light_file', 'light_turn') if o.get(k)}
        elif lost := [k for k in ('shine', 'tone', 'beam', 'light_file', 'light_turn') if k in o]: bad.append(f'{w} ({t}): {lost[0]} is for a wall_light'); continue
        elif (lost := [k for k in ('glass', 'opening', 'metal') if k in o and not (k == 'metal' and t == 'tub')]) and (t != 'shower' or got): bad.append(f'{w} ({t}): {lost[0]} is for a shower without a model'); continue
        if wrong := tubs.problem(o, t, b if r % 2 else a, a if r % 2 else b, not got): bad.append(f'{w} ({t}): {wrong}'); continue
        if t == 'tub' and opts.get('metal') == 'chrome': del opts['metal']      # what its tap is anyway
        if t == 'shower' and not got:
            panes = o.get('glass', 'front'); panes = [] if panes == 'none' else panes if isinstance(panes, list) else [panes]
            if any(s not in showers.SIDES for s in panes): bad.append(f'{w} ({t}): glass must be front, left, right or a list of them, or none'); continue
            for k, known in dict(opening=('left', 'right'), metal=tuple(showers.METALS)).items():
                if k in o and (not isinstance(o[k], str) or o[k] not in known): bad.append(f'{w} ({t}): {k} must be {" or ".join(known)}')
            if 'opening' in o and 'front' not in panes: bad.append(f'{w} ({t}): opening needs glass at the front')
            if min(a, b) < 700: bad.append(f'{w} ({t}): a shower needs 700 mm or more each way'); continue
            opts |= dict(glass=[s for s in showers.SIDES if s in panes])
            for k, usual in dict(glass=['front'], opening='right', metal='chrome').items():
                if opts.get(k) == usual: del opts[k]             # what a shower is anyway
        if 'flipped' in o:                                 # its mirror image: a corner sofa with its long side on the other hand
            if not got or type(o['flipped']) is not bool: bad.append(f'{w} ({t}): flipped must be true or false, on an item with one model'); continue
            if o['flipped']: opts['flipped'] = True
        if opts.get('design') == 'washbasin': del opts['design']            # what a basin is anyway
        if opts.get('wall_lights') is True: del opts['wall_lights']
        if opts.get('material', 'oak') not in MATERIALS: bad.append(f'{w} ({t}): unknown material "{opts["material"]}". Available: {", ".join(MATERIALS)}')
        added, angle = bool(o.get('added')), o.get('angle', 0)
        mid = ((at[0] + at[2]) / 2, (at[1] + at[3]) / 2)
        if got:
            real = [round(v) for v in size]
            sx, sz = (b if r % 2 else a) / size[0], (a if r % 2 else b) / size[2]
            if size != got['size']: opts['past'] = models.LIBRARY[str(o['model'])]['past']
            wide = b if r % 2 else a
            if max(sx, sz) / min(sx, sz) > 1.15 or not .75 < sx < 1.33: warn.append(f'{w} ({t}): {o["model"]} is really {real[0]} wide and {real[2]} deep, so it looks stretched or resized here. Write at: [x, d] of its middle to keep the real size' + models.better(str(o['model']), wide))
            elif sx < .9 and 'mattress' in models.LIBRARY.get(str(o['model']), {}) and 'past' not in opts: warn.append(f'{w} ({t}): {o["model"]} is {real[0]} wide with its covers, so it is made smaller to fit a place {wide:g} wide. Write at: [x, d] of its middle to keep the real size' + models.better(str(o['model']), wide))
            hangs = models.entry(str(o['model'])).get('hangs')
            if hangs and 'above_floor' not in o: opts['above_floor'] = hangs if hangs != 'ceiling' else round(m.ceiling - (tall := o.get('height') or got['size'][1] * (sx * sz) ** .5), 1)
            stands = models.entry(str(o['model'])).get('lampAt')      # a lamp that stands: its light leaves under its bulb, this far above its foot
            if stands: opts['lampAt'] = round(stands * (o['height'] / got['size'][1] if o.get('height') else (sx * sz) ** .5), 1)
            if got['triangles'] > models.HEAVY: warn.append(f'{w} ({t}): {o["model"]} has {got["triangles"]} triangles, which is slow on phones and headsets. Make it lighter with drafttour/library/shrink.py')
        if row:
            total, wide, k2 = sum(u[1] for u in row), b if r % 2 else a, 1
            for k in ('depth', 'tall_depth', 'corner', 'splashback', *cabinets.LOOK):
                if k in o: opts[k] = o[k]
            if 'island' in o:
                back = sides.pop('back', None)
                opts['island'] = {q: v for q, v in o['island'].items() if q != 'model'} | ({'units': back[0]} if back else {})
                if wrong := cabinets.island_problem(wide, a if r % 2 else b, opts | dict(units=row)): bad.append(f'{w} ({t}): {wrong}'); continue
                k1, k2 = cabinets.fit(wide, a if r % 2 else b, opts, dict(main=total) | ({'back': sum(u[1] for u in back[0])} if back else {}))
                if back:
                    opts['island']['units'] = [[n, round(v * k2, 1), *made] for n, v, *made in back[0]]
                    if not .87 < k2 < 1.15: warn.append(f'{w} ({t}): the units at the back of the island are stretched to {k2:.0%} of their width. Both sides are as wide as the island')
                wide = k1 * total
            if sides:
                opts |= {k: {q: o[k][q] for q in ('overhang', 'depth') if q in o[k]} for k in sides}
                k1, k2 = cabinets.fit(wide, a if r % 2 else b, opts, dict(main=total, **{k: sum(u[1] for u in q[0]) for k, q in sides.items()}))
                if min(k1, k2) < .3: bad.append(f'{w} ({t}): the place is too small for its corners and units'); continue
                if not .87 < k2 < 1.15: warn.append(f'{w} ({t}): the units along its sides are stretched to {k2:.0%} of their width. Change the depth of the place')
                wide = k1 * total
            if not .87 < wide / total < 1.15: warn.append(f'{w} ({t}): the units are {total:g} wide together, but the place is {wide:g} wide, so they look stretched or squeezed' + (models.better('wardrobe', wide) if {u[0] for u in row} == {'wardrobe'} else '. A cabinet can have a width of its own, such as {unit: base_unit, width: 450}' if any(u[0] in cabinets.DRAWN for u in row) else ''))
            if above and sum(u[1] for u in above) > total + 1: bad.append(f'{w} ({t}): above is {sum(u[1] for u in above):g} wide, more than the {total:g} of the units below it'); continue
            if long := next((k for k, (units, more) in sides.items() if more and sum(u[1] for u in more) > sum(u[1] for u in units) + 1), None): bad.append(f'{w} ({t}): {long}: above is wider than the units below it'); continue
            opts['units'] = [[n, round(v * wide / total, 1), *made] for n, v, *made in row]
            for k, (units, more) in sides.items():
                opts[k] = dict(units=[[n, round(v * k2, 1), *made] for n, v, *made in units]) | ({'above': [[n, round(v * k2, 1), *made] for n, v, *made in more]} if more else {}) | opts[k]
            if above: opts['above'] = [[n, round(v * wide / total, 1), *made] for n, v, *made in above]
            if o.get('fronts'): opts['fronts'] = o['fronts']
            if 'finishes' in opts: opts |= cabinets.finished(opts)
        if got and t == 'kitchen': opts['units'] = [[str(o['model']), b if r % 2 else a]]      # for its symbol
        area = box(*at)
        if sides:                                          # not a rectangle: the floor inside an L or a U is free
            c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[r]
            area = Polygon([(mid[0] + x * c + z * s, mid[1] - x * s + z * c) for x, z in cabinets.ring(b if r % 2 else a, a if r % 2 else b, opts)])
        if row and 'splashback' in opts:
            back = {0: (at[0], at[1], at[2], at[1]), 1: (at[0], at[1], at[0], at[3]), 2: (at[0], at[3], at[2], at[3]), 3: (at[2], at[1], at[2], at[3])}[r]
            behind = rotate(LineString([back[:2], back[2:]]), angle, mid).buffer(60)
            if any(win.sill < 900 + opts['splashback'] and shape_of(win).intersection(behind).length > 100 for win in m.windows): warn.append(f'{w} ({t}): its splashback covers part of a window. Give splashback a lower height')
        m.items.append(NS(type=t, at=at, x=(at[0] + at[2]) / 2, d=(at[1] + at[3]) / 2, w=b if r % 2 else a, l=a if r % 2 else b,
                          turn=r, angle=angle, through=bool(o.get('walk_through')), hang=tall if got and hangs == 'ceiling' and 'above_floor' not in o else None, model=str(o['model']) if got else None, files=files, area=rotate(area, angle, mid), opts=opts, added=added, solid=not (added or t in ('rug', 'decor', 'wall_light') or got and (hangs or t == 'plant' and models.entry(str(o['model'])).get('posts')) or o.get('walk_through'))))

    if bad: stop()
    doors.in_partitions(m, raw.get('doors') or [], unary_union(m.wall_boxes + slanted))
    if absent: warn.append(away(absent))
    for word, them in ('door', m.doors), ('window', m.windows):
        for i, o in enumerate(them):
            if any((o.pose.poly(o.hole) if o.pose else box(*o.hole)).intersection(s).area > 5e3 if word == 'door' else shape_of(o).intersection(s).area > 5e3 for _, s in m.curved):
                bad.append(f'{word} {i + 1}: it is in a curved wall. Doors and windows go in the straight parts')
    solid_walls = unary_union(m.wall_boxes + slanted + [shape_of(w) for w in m.windows])
    m.slab = 300
    m.height = height or m.ceiling + m.slab
    if m.height < m.ceiling + 50: bad.append(f'height {m.height} is from floor to floor, so it must be more than the ceiling, {m.ceiling}')
    m.slab = m.height - m.ceiling
    m.stairs = []
    for i, o in enumerate(raw.get('stairs') or []):
        w = f'stairs {i + 1}'
        if not keys(o, 'stairs', w, ('at', 'up')) or not rects([o['at']], w): continue
        if o['up'] not in tuple(TURN): bad.append(f'{w}: up is the way you walk on the first steps: up, down, left or right (on the page)'); continue
        if o.get('shape', 'straight') not in ('straight', 'l', 'u', 'three', 'spiral'): bad.append(f'{w}: shape must be straight, l, u, three or spiral'); continue
        if o.get('turn', 'right') not in ('left', 'right'): bad.append(f'{w}: turn must be left or right'); continue
        if last: bad.append(f'{w}: there is no floor above to lead to'); continue
        if 'leave' in o and (o.get('shape') != 'spiral' or o['leave'] not in tuple(TURN)): bad.append(f'{w}: leave is for spiral stairs, the way you walk off at the top: up, down, left or right'); continue
        if 'winders' in o and (type(o['winders']) is not bool or o['winders'] and o.get('shape') not in ('l', 'u', 'three')): bad.append(f'{w}: winders is true or false, for stairs that turn: l, u and three'); continue
        if o.get('shape') == 'spiral' and 'width' in o: bad.append(f'{w}: a spiral takes its width from at, so leave width out'); continue
        if o.get('shape') == 'spiral' and min(o['at'][2] - o['at'][0], o['at'][3] - o['at'][1]) < 1200: bad.append(f'{w}: spiral stairs need at least 1200 by 1200 mm'); continue
        if 'color' in o and (o.get('shape') == 'spiral' or not re.fullmatch(r'#[0-9a-fA-F]{6}', str(o['color']))): bad.append(f'{w}: color is that of timber stairs, such as "#8a4a2b", for straight, l, u and three'); continue
        try: st = stairs.build(o['at'], o['up'], o.get('shape', 'straight'), o.get('turn', 'right'), o.get('width'), m.height, o.get('leave'), bool(o.get('winders')))
        except ValueError as e: bad.append(f'{w}: {e}'); continue
        if st.width < (500 if st.spiral else 600) or st.going < 120: bad.append(f'{w}: {o["at"]} is too small for {st.steps} steps up {m.height} mm'); continue
        if st.winders and st.width < 700: bad.append(f'{w}: stairs with winders must be at least 700 mm wide, and these are {st.width:.0f}. Make them wider, or leave winders out'); continue
        if st.going < (170 if st.spiral else 220): warn.append(f'{w}: the steps are only {st.going:.0f} mm deep. That is steep: {"190 mm or more where you walk" if st.spiral else "220 mm or more"} is usual{". Make it wider, or try the other turn or leave" if st.spiral else ""}')
        stairs.rails(st, solid_walls); st.color = o.get('color')
        m.stairs.append(st)
    m.below = below.stairs if below else []                # stairs that arrive here, through an opening in this floor
    m.voids = [dict(ring=[[round(x), round(d)] for x, d in st.hole.exterior.coords[:-1]], rails=stairs.edge(st, solid_walls), **({'color': st.color} if st.color else {})) for st in m.below]
    m.drop = below.slab if below else 0
    for i, l in enumerate(m.lifts):
        at, where = box(*l.at), f'the lift near {l.inside[0]:.0f}, {l.inside[1]:.0f}'
        if at.difference(shell).area > 1e4: bad.append(f'{where}: part of the shaft lies outside the outline of this floor')
        if any(at.intersection(st.hole).area > 1 for st in m.stairs + m.below): bad.append(f'{where}: the shaft overlaps the stairs')
        if any(at.intersection(box(*o.at)).area > 1 for o in m.lifts[:i]): bad.append(f'{where}: the shaft overlaps another lift')
    home_skirt, wrong = skirting.read(raw.get('skirting'), 'plan')
    if wrong: bad.append(wrong)
    names = set()
    for i, o in enumerate(raw['rooms']):
        w = f'room {i + 1}'
        if not keys(o, 'room', w, ('name',)):
            continue
        w, free_form = f'room "{o["name"]}"', None
        if not isinstance(o['name'], str) or not o['name'].strip():
            bad.append(f'{w}: give a non-empty text name')
            continue
        for key in ('stand', 'pin', 'look'):
            point(o, key, w, key == 'stand')
        if o.get('photo') is not None and (not isinstance(o['photo'], str) or not o['photo'].strip()):
            bad.append(f'{w}: photo has to be the name of a picture in the project folder')
        shot = o.get('camera')                              # for the picture of the room: where the camera stands, where it looks, how high, which lens
        if shot is not None and keys(shot, 'camera', f'{w}.camera'):
            for key in ('at', 'look'):
                point(shot, key, f'{w}.camera', key == 'at')
            for key, low, high in (('height', 300, 3000), ('lens', 12, 50)):
                if key in shot and not (number(shot[key]) and low <= shot[key] <= high):
                    bad.append(f'{w}.camera.{key}: expected {low} to {high}{" mm above the floor" if key == "height" else " mm, as on a full-frame camera"}')
        if o.get('shape'):                                 # any outline, for rooms with walls at an angle
            if not isinstance(o['shape'], list) or len(o['shape']) < 3 or not all(nums(p, 2, w) for p in o['shape']): bad.append(f'{w}: shape needs three or more [x, d] points'); continue
            free_form = Polygon(o['shape'])
            if not free_form.is_valid: bad.append(f'{w}: the points of its shape cross over each other'); continue
            rs = [[*free_form.bounds]]
        elif not o.get('rects'): bad.append(f'{w}: give rects, or shape for a room with walls at an angle'); continue
        else: rs = rects(o['rects'], f'{w} rect')
        if not rs:
            bad.append(f'{w}: give at least one rectangle')
            continue
        deck = 'glass' if o.get('balcony') is True else o.get('balcony') or None      # a balcony or terrace, and the railing on its open sides
        if deck not in (None, 'none', *railings.TYPES):
            bad.append(f'{w}: balcony must be one of {", ".join(railings.TYPES)}, or none for a balcony without a railing'); continue
        if 'railing_height' in o and (not number(o['railing_height']) or not railings.LOWEST <= o['railing_height'] <= railings.HIGHEST or not deck):
            bad.append(f'{w}: railing_height goes with balcony, and must be from {railings.LOWEST} to {railings.HIGHEST}'); continue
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
                if free_form: real += [math.dist(p, n) for p, n in zip(o['shape'], o['shape'][1:] + o['shape'][:1])]
                if all(abs(int(q[2]) - n) > 5 for n in real): bad.append(f'{w}: size says {v} but its rects measure {real[0]:g}')
                size.append([int(q[2]), not q[1]])
        if m.curved:                                       # its edge follows a curved wall
            rings = [[list(p) for p in o['shape']]] if free_form else [[[a, b], [c, b], [c, e], [a, e]] for a, b, c, e in rs]
            was = free_form or unary_union([box(*r) for r in rs]); bent = curves.bend(was, rings, m.curved)
            if bent is not was and bent.symmetric_difference(was).area > 1e3:
                if bent.geom_type != 'Polygon' or bent.interiors: bad.append(f'{w}: a curved wall cuts it into pieces. Give the wall less bow, draw the room on one side of it, or give the room a shape that follows the wall'); continue
                free_form = bent; o = {**o, 'shape': [list(p) for p in bent.exterior.coords[:-1]]}; rs = [[*bent.bounds]]
        U = free_form or unary_union([box(*r) for r in rs])
        if m.lifts: U = U.difference(unary_union([box(*l.at) for l in m.lifts]))
        if U.is_empty: bad.append(f'{w}: a lift takes all of it'); continue
        if U.difference(shell).area > 1e4: bad.append(f'{w}: part of it lies outside the outline')
        if U.intersection(solid_walls).area > 5e4: warn.append(f'{w}: overlaps a wall by {U.intersection(solid_walls).area / 1e6:.2f} sq m')
        c = [(rs[0][0] + rs[0][2]) / 2, (rs[0][1] + rs[0][3]) / 2]
        if free_form and not free_form.buffer(-200).contains(Point(c)): c = [*free_form.buffer(-200).representative_point().coords[0]] if not free_form.buffer(-200).is_empty else [*free_form.representative_point().coords[0]]
        if 'pin' not in o and any(box(*l.at).contains(Point(c)) for l in m.lifts): c = [round(v) for v in U.representative_point().coords[0]]
        B = U.bounds
        sky = o.get('ceiling') == 'sky'                    # a terrace or a yard: nothing over it
        try: over = ceilings.read(o['ceiling'], B) if 'ceiling' in o and not sky else None
        except ValueError as e: bad.append(f'{w}: {e}'); continue
        if getattr(over, 'roof', False) and not roofed: bad.append(f'{w}: ceiling: roof is for the floor under the roof, the top floor unless roof says floor. Give the height, or write ceiling: open'); continue
        if over and over.open and last: bad.append(f'{w}: ceiling: open needs a floor above. Without one, give the height'); continue
        if not isinstance(o.get('brightness', 1), (int, float)) or not .3 <= o.get('brightness', 1) <= 3: bad.append(f'{w}: brightness must be between 0.3 and 3 (1 is normal)'); continue
        if not isinstance(o.get('label'), (str, int, float, type(None))): bad.append(f'{w}: label must be text'); continue
        if wrong := floorlevels.height(o.get('level', 0)): bad.append(f'{w}: {wrong}'); continue
        skirt, wrong = skirting.read(o.get('skirting'), w, home_skirt)
        if wrong: bad.append(wrong); continue
        own = o.get('floor')                               # tile, or a finish that this room has for itself
        if isinstance(own, dict):
            own = dict(scale=tilings.KINDS.get(str(own.get('kind')), {}).get('size', 1), rotation=0) | own; finish_of(own, f'{w}: floor')
        elif own is not None and not isinstance(own, str): bad.append(f'{w}: floor is tile, or a finish such as {{kind: marble, color: "#eeeae3"}}'); continue
        m.rooms.append(NS(name=str(o['name']), rects=rs, free_form=free_form, polys=[[list(p) for p in o['shape']]] if free_form else [[[a, b], [c1, b], [c1, e], [a, e]] for a, b, c1, e in rs], size=size, box=[round(B[2] - B[0]), round(B[3] - B[1])], area=round(U.area / 1e6, 2),
                          tile=o.get('floor', 'tile' if deck or sky else None) == 'tile', finish=own if isinstance(own, dict) else None, outdoor=bool(deck) or sky, sky=sky, railing=(deck, o.get('railing_height', railings.HEIGHT)) if deck in railings.TYPES else None, label='' if (label := o.get('label', str(o['name']).upper())) is None else str(label), label_height=o.get('label_height', 220),
                          pin=o.get('pin', c), pinned='pin' in o, stand=o.get('stand', c), look=o.get('look'), U=U, over=over, heights=(m.ceiling, m.ceiling), short=str(o['short']) if o.get('short') else None, brightness=o.get('brightness', 1), photo=o.get('photo'), camera=o.get('camera') or {}, level=o.get('level', 0), skirt=skirt))
    # railings: on the open sides of balconies, then the ones the plan draws
    m.railings = []
    stands = [[[a, b], [c, b], [c, e], [a, e]] for a, b, c, e in m.walls + [[x - cw / 2, d - cl / 2, x + cw / 2, d + cl / 2] for x, d, cw, cl in m.columns]] + [railings.band(q[:2], q[2:], t) for q, t in m.slants]
    stands += [[list(p) for p in g.exterior.coords[:-1]] for g in [shape_of(w) for w in m.windows] + [d.pose.poly(d.hole) if d.pose else box(*d.hole) for d in m.doors]]     # a window or a door in an open side stands in its place
    if below and below.under: stands += outside.gable_walls(below)
    open_sides = lambda rooms: railings.open_sides([list(p) for p in raw['outline']], [(p, q) for r in rooms for ring in r.polys for p, q in zip(ring, ring[1:] + ring[:1])], stands)
    for kind in sorted({r.railing for r in m.rooms if r.railing}):
        alike = [r for r in m.rooms if r.railing == kind]  # together, so that the railing of two balconies side by side is one
        m.railings += [NS(type=kind[0], height=kind[1], path=p) for p in open_sides(alike)]
        for r in alike:
            if not open_sides([r]):
                warn.append(f'room "{r.name}": none of its sides is open at the edge of the building, so it has no railing. Draw one under railings, or write balcony: none')
    for i, o in enumerate(raw.get('railings') or []):
        w = f'railing {i + 1}'
        if not keys(o, 'railing', w): continue
        if ('line' in o) == ('path' in o): bad.append(f'{w}: give either line: [x1, d1, x2, d2] or path: [[x, d], ...]'); continue
        if 'line' in o and not nums(o['line'], 4, w): continue
        way = [o['line'][:2], o['line'][2:]] if 'line' in o else o['path']
        if not isinstance(way, list) or len(way) < 2 or not all(nums(q, 2, w) for q in way): bad.append(f'{w}: a path needs two or more [x, d] points'); continue
        if any(math.dist(p, q) < 1 for p, q in zip(way, way[1:])): bad.append(f'{w}: two of its points are in the same place'); continue
        if o.get('type', 'glass') not in tuple(railings.TYPES): bad.append(f'{w}: type must be one of {", ".join(railings.TYPES)}'); continue
        if not railings.LOWEST <= o.get('height', railings.HEIGHT) <= railings.HIGHEST: bad.append(f'{w}: height must be from {railings.LOWEST} to {railings.HIGHEST}'); continue
        if LineString(way).difference(shell.buffer(1)).length > 10: bad.append(f'{w}: part of it lies outside the outline'); continue
        m.railings.append(NS(type=o.get('type', 'glass'), height=o.get('height', railings.HEIGHT), path=[[float(x), float(d)] for x, d in way]))
    m.labels = [NS(text=str(o['text']), at=o['at'], height=o.get('height', 220), to=o.get('to')) for i, o in enumerate(raw.get('labels') or [])
                if keys(o, 'label', f'label {i + 1}', ('text', 'at')) and nums(o['at'], 2, f'label {i + 1}.at') and (o.get('to') is None or nums(o['to'], 2, f'label {i + 1}.to'))]
    for i, o in enumerate(raw.get('dimensions') or []):
        w = f'dimension {i + 1}'
        if not keys(o, 'dim', w, ('mm',)): continue
        if o.get('between'):                               # at any angle, between two points
            if not nums(o['between'], 4, w): continue
            x0, d0, x1, d1 = o['between']
            if abs(math.hypot(x1 - x0, d1 - d0) - o['mm']) > 1:
                bad.append(f'{w}: the plan says {o["mm"]} but the two points are {math.hypot(x1 - x0, d1 - d0):.0f} apart. Fix the points, not the number')
            q, k = Pose(x0, d0, math.degrees(math.atan2(d1 - d0, x1 - x0))), o.get('offset', -750)
            m.dims.append(NS(free=(q.out(0, k), q.out(math.hypot(x1 - x0, d1 - d0), k)), ends=((x0, d0), (x1, d1)), offset=k, v=False, mm=o['mm'], suffix=str(o.get('suffix', '')), tour_only=bool(o.get('tour_only'))))
            continue
        if o.get('line') is None: bad.append(f'{w}: "line" is missing'); continue
        if ('across' in o) == ('down' in o): bad.append(f'{w}: give either across: [x1, x2] or down: [d1, d2]'); continue
        v = 'down' in o
        span = o['down' if v else 'across']
        if not nums(span, 2, w) or not nums([o['line'], o['mm']], 2, f'{w} line and mm'): continue
        a, b = span
        if abs(abs(b - a) - o['mm']) > .01:
            bad.append(f'{w}: the plan says {o["mm"]} but {"down" if v else "across"} [{a}, {b}] measures {abs(b - a):g}. Fix the positions, not the number')
        near, far = (shell.bounds[0], shell.bounds[2]) if v else (shell.bounds[1], shell.bounds[3])
        f = o.get('from', far if o['line'] > far else near); f = f if isinstance(f, list) else [f, f]
        if not nums(f, 2, f'{w} from'): continue
        m.dims.append(NS(free=None, v=v, a=a, b=b, line=o['line'], ext=f, mm=o['mm'], suffix=str(o.get('suffix', '')), tour_only=bool(o.get('tour_only'))))
    ctx = raw.get('context') or {}
    if keys(ctx, 'context', 'context'):
        for key, n in (('lines', 4), ('rects', 4), ('arcs', 5)):
            if not isinstance(ctx.get(key) or [], list): bad.append(f'context.{key}: expected a list')
            else: [nums(v, n, f'context.{key} {i + 1}') for i, v in enumerate(ctx.get(key) or [])]
    else: ctx = {}
    m.context = NS(lines=ctx.get('lines') or [], rects=ctx.get('rects') or [], arcs=ctx.get('arcs') or [])
    m.tour = (raw.get('tour') if not title else None) or [r.name for r in m.rooms]
    for t in m.tour:
        if not isinstance(t, str) or t not in names: bad.append(f'tour: there is no room called "{t}"')
    if m.reference is not None and keys(m.reference, 'reference', 'reference', ('image', 'mm_per_px', 'origin_px')):
        ref = m.reference
        if not isinstance(ref['image'], str) or not ref['image']:
            bad.append('reference.image: expected an image path or embedded drawing')
        elif ref['image'].startswith('data:') and not re.fullmatch(r'data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/]+=*', ref['image']):
            bad.append('reference.image: invalid embedded drawing')
        if not number(ref['mm_per_px']) or ref['mm_per_px'] <= 0:
            bad.append('reference.mm_per_px: expected a positive scale')
        nums(ref['origin_px'], 2, 'reference.origin_px')
    stop()

    # height bands: the solid wall shape between each pair of heights where something changes
    for d in m.doors: d.cut = d.pose.poly(d.hole) if d.pose else box(*d.hole)
    floorlevels.read(m, raw, shell, solid_walls, m.drop if below else None, keys, bad, warn)
    ops = [(d.cut, d.base, d.base + d.high) for d in m.doors] + [(shape_of(w).buffer(1, join_style='mitre') if w.pose else shape_of(w), w.sill, w.head) for w in m.windows]
    niches.read(raw, m, ops, keys, nums, number, bad, warn)
    through, ops = ops, ops + niches.ops(m)                # a niche leaves the wall behind it
    # Keep the entire footprint for navigation and the plan. Only the extrusion
    # and horizontal sections change when a wall stops below the ceiling.
    low = [(g, h) for g, h in zip(slanted, wall_heights) if h < m.ceiling]
    m.low_walls = []
    if low:
        full = unary_union(m.wall_boxes + [g for g, h in zip(slanted, wall_heights) if h == m.ceiling])
        m.full_walls = full.difference(unary_union([o[0] for o in ops]))
        covered = full
        for h in sorted({h for _, h in low}, reverse=True):
            shape = unary_union([g for g, top in low if top == h]).difference(covered)
            if any(shape.contains(shape_of(o).centroid) for o in m.doors + m.windows):
                bad.append('Use full height for walls with openings')
            m.low_walls.append((shape, h))
            covered = covered.union(shape)
    cuts = sorted({0, 900, m.ceiling, *wall_heights, *(z for o in ops for z in o[1:])})
    m.bands, solid_bands = [], []
    for z0, z1 in zip(cuts, cuts[1:]):
        g = solid_walls.difference(unary_union([o[0] for o in ops if o[1] <= z0 and o[2] >= z1]))
        if low:
            g = g.difference(unary_union([s for s, h in m.low_walls if h <= z0]))
        m.bands.append((z0, z1, polys(g)))
        solid_bands.append((z0, z1, g))
    m.wall_shape = unary_union(m.wall_boxes + slanted).difference(unary_union([o[0] for o in through]))
    m.wall_cut = m.wall_shape.difference(unary_union([o[0] for o in niches.ops(m)])) if m.niches else m.wall_shape      # as the tour draws them
    m.solid_walls = solid_walls
    for i in m.items:
        if i.type == 'wall_light' and not i.added:         # the middle of its back
            c, s = ((0, -1), (-1, 0), (0, 1), (1, 0))[i.turn]
            if solid_walls.distance(rotate(Point(i.x + c * i.l / 2, i.d + s * i.l / 2), i.angle, (i.x, i.d))) > 60: warn.append(f'wall_light at {i.x:g}, {i.d:g}: no wall behind it. Its back is across from face')
    indoors = unary_union([r.U for r in m.rooms if not r.outdoor]).difference(solid_walls)
    prepare(indoors)
    roomy = lambda x, d: bool(contains_xy(indoors, x, d))
    corners = openings.corners(m.windows)
    for i, w in enumerate(m.windows):
        w.corner = corners.get(i)
        if w.own: w.design = openings.place(w, w.own, roomy, w.corner)
        if isinstance(w.design, str): bad.append(f'window {i + 1}: {w.design}'); continue
        if w.over is not None:
            w.facing = w.design['k'] if w.design else openings.facing(w, None, roomy)
            m.ceiling_holes.append(ceilingholes.of_window(w, w.over, f'window {i + 1}'))
        if w.outline:                                      # it is given from inside, and drawn along the wall
            k, long = w.design['k'] if w.design else openings.facing(w, None, roomy), max(w.at[2] - w.at[0], w.at[3] - w.at[1])
            w.form = shapes.placed(w.outline, long, (k == 1) != bool(w.v))
            if w.design and shapes.panes(w.form, w.design)[1]: bad.append(f'window {i + 1}: a pane that opens has to be a whole rectangle, and its shape cuts one. Let that pane be fixed, or change columns and rows')
    m.wall_finishes = wall_finishes.read(raw.get('wall_finishes'), m.rooms, m.ceiling, keys, nums, number, bad, warn)
    curved = [(o.cut if hasattr(o, 'cut') else shape_of(o), o.arch, top) for them in ([(d, d.base + d.high) for d in m.doors], [(w, w.head) for w in m.windows]) for o, top in them if o.arch] + [(box(*q.at), q.arch, q.head) for q in m.niches if q.arch]
    onto = lambda them: wall_finishes.resolve(m, them, [(f, 0, solid_walls) for f in [min([0, *(h for h, _ in m.uneven)])] if f] + solid_bands, curved, [c for c, _ in m.curved], [(shape_of(w), w) for w in m.windows if w.form])
    warn += onto(m.wall_finishes)
    skirting.place(m, raw, onto)
    m.skies = []                                           # what is open to the sky: the room, and on to the edge of the building where it stops short of it
    for r in m.rooms:
        if not r.sky: continue
        wide = r.U.union(r.U.buffer(railings.NEAR, join_style='mitre').intersection(shell.exterior.buffer(railings.NEAR))).intersection(shell)
        m.skies += ceilings.flat(wide.difference(unary_union([solid_walls] + [q.U for q in m.rooms if q is not r])).union(r.U.difference(solid_walls)))
    yards, inside = unary_union([r.U for r in m.rooms if r.sky]), unary_union([r.U for r in m.rooms if not r.sky])
    for g, _ in low if m.skies else []:                    # and the low wall around a yard, which carries no roof. One beside a room indoors does
        wide = g.buffer(30, join_style='mitre')
        if wide.intersection(yards).area > 1e4 > wide.intersection(inside).area: m.skies += ceilings.flat(wide.intersection(shell).difference(full.union(inside)))
    m.under, m.lets, wrong = None, [], None                # the roof over this floor, with its dormers and windows
    try:
        if roofed: m.under, m.lets = outside.slopes_over(raw.get('outside'), m)
    except outside.Wrong as e: wrong = str(e)              # outside.read says so too, once the floors are right
    if wrong and any(getattr(r.over, 'roof', False) for r in m.rooms): bad.append(wrong)
    for r in m.rooms:
        if getattr(r.over, 'roof', False) and not m.under and not wrong: bad.append(f'room "{r.name}": ceiling: roof needs a sloped roof over this floor. Give outside: a roof of the type gable, hip or shed')
    stop()
    ceilings.build(m, solid_walls, [d.cut for d in m.doors], m.under, m.lets)
    for q in m.lets:
        if not q.open and any(getattr(r.over, 'roof', False) and r.U.intersection(q.hole).area > 1e4 for r in m.rooms): warn.append(f'{q.name}: it lies partly over a wall or another room, so it does not open into the room below. Move it, or make it smaller')
    for r in m.rooms:                                      # a roof that starts lower than the walls
        if not r.sky and not getattr(r.over, 'roof', False) and (low := ceilings.dips(m, r.U.difference(solid_walls))) is not None and low < (min(r.heights) if r in [q.room for q in m.tall] else m.ceiling) - 1:
            bad.append(f'room "{r.name}": the roof comes down to {low:.0f} here, lower than its ceiling. Write ceiling: roof, or raise the eaves')
    for word, top, o in [('door', d.base + d.high, d) for d in m.doors] + [('window', w.head, w) for w in m.windows]:
        low = ceilings.dips(m, shape_of(o))
        if low is not None and low < top - 1: bad.append(f'the {word} near {shape_of(o).centroid.x:.0f}, {shape_of(o).centroid.y:.0f} is {top:g} high and the roof comes down to {low:.0f} there. Make it lower, or move it to where the roof is higher')
    if below:
        for r in below.rooms:
            if r.sky and r.U.intersection(shell).area > 1e4: bad.append(f'room "{r.name}" on the floor below is open to the sky, but this floor lies over it. Give it a ceiling, or draw this floor around it')
    above_below = ceilings.join(below, m, solid_walls) if below else ([], [])
    bad += above_below[0]
    stop()
    m.over = above_below[1]                                # rooms of the floor below that reach up through this one
    holes = [st.hole for st in m.below] + [r.hole for r in m.over]
    for r in m.over:
        r.top = round(below.height + ceilings.tallest(m, r.hole))
        r.room.heights = (r.top, r.top)
        rails = ceilings.guard(r.hole, [h for h in holes if h is not r.hole], solid_walls)
        m.voids += [dict(ring=[[round(x), round(d)] for x, d in g.exterior.coords[:-1]], rails=rails if i == 0 else [], open=1) for i, g in enumerate(ceilings.flat(r.hole))]
        for f, p in below.hung:
            if r.region.distance(Point(p)) < 1: f['top'] = round(below.height + ceilings.high(m, *p), 1)
        for i in below.items:
            if i.hang and r.region.distance(Point(i.x, i.d)) < 1: i.opts['above_floor'] = round(below.height + ceilings.high(m, i.x, i.d) - i.hang, 1)
            elif r.region.distance(Point(i.x, i.d)) < 1: hood_top(m, i, below.height)
    if m.over:                                             # no railing in the air where stairs come up beside the open part
        for v, st in zip(m.voids, m.below):
            v['rails'] = stairs.edge(st, solid_walls, unary_union([r.hole for r in m.over]))
        for r in m.rooms: r.area = round(r.U.difference(unary_union([q.hole for q in m.over])).area / 1e6, 2)
    for st in m.stairs: st.inside = any(r.region.buffer(5).contains(st.hole) for r in m.opens)
    for i in m.items:
        if i.hang: i.opts['above_floor'] = round(ceilings.high(m, i.x, i.d) - i.hang, 1)
        if (low := hood_top(m, i)) is not None and low < cabinets.HOOD + cabinets.FLUE: bad.append(f'{i.type} near {i.x:.0f}, {i.d:.0f}: the ceiling is {low:.0f} high above the hood of its island, and that must be {cabinets.HOOD + cabinets.FLUE} or more')
    stop()
    for r in m.tall:                                       # doors and windows have to fit under it
        for word, top, o in [('door', d.base + d.high, d) for d in m.doors] + [('window', w.head, w) for w in m.windows]:
            low = ceilings.lowest(r, shape_of(o).buffer(30))
            if low is not None and low < top - 1: warn.append(f'room "{r.room.name}": the ceiling is {low:.0f} high at the {word} near {shape_of(o).centroid.x:.0f}, {shape_of(o).centroid.y:.0f}, which is {top:g} high')

    for i, d in enumerate(m.doors):
        if d.tall and d.screen: bad.append(f'door {i + 1}: a door in a glass partition is as high as the doors of its floor. Leave out height')
        if (d.finish or d.color) and all(q['glass'] for q in d.leaves): bad.append(f'door {i + 1}: finish and color are for a door that is not glass. The frame of a glass door has the palette colour frame')
        if ('bars' in d.parts or 'below' in d.parts) and not all(q['glass'] for q in d.leaves): bad.append(f'door {i + 1}: bars and solid_below are for a door of glass')
        if d.screen and (d.arch or d.passage): bad.append(f'door {i + 1}: an arch or a passage goes in a wall. In a glass partition, use gaps for an opening')
    stop()
    m.curtains = []                                        # in a room, on the wall over a window or a glass door
    if any(o.hung for o in m.windows + m.doors):
        for word, them in (('window', m.windows), ('door', m.doors)):
            for i, o in enumerate(them):
                if not o.hung: continue
                where = f'{word} {i + 1}'
                got = curtains.place(o, o.hung, *((o.sill, o.head) if word == 'window' else (o.base, o.base + o.high)), roomy, lambda x, d: ceilings.high(m, x, d), lambda x, d: floorlevels.at(m, x, d))
                if isinstance(got, str): bad.append(f'{where}: {got}'); continue
                if word == 'door':
                    if not all(q['glass'] for q in o.leaves): bad.append(f'{where}: curtains are for a glass door'); continue
                    if o.slide not in ('panel', 'pocket') and sum(o.swing) == got['k']: bad.append(f'{where}: it opens into its curtains. Let it open to the other side, or slide'); continue
                m.curtains.append((got, o.pose))
    stop()

    # an opening belongs in a wall: something solid has to stand at both of its ends
    others = m.wall_boxes + slanted + [box(x - w / 2, d - l / 2, x + w / 2, d + l / 2) for x, d, w, l in m.columns]
    others += [LineString([p.pose.out(*p.line[:2]), p.pose.out(*p.line[2:])] if p.pose else [p.line[:2], p.line[2:]]) for p in m.partitions]
    for kind, them in (('door', m.doors), ('window', m.windows)):
        for i, o in enumerate(them):
            g, put = shape_of(o), o.pose.out if o.pose else lambda x, d: (x, d)
            a, b, c, e = o.at
            ends = [put(*p) for p in (((a + c) / 2, b), ((a + c) / 2, e))] if o.v else [put(*p) for p in ((a, (b + e) / 2), (c, (b + e) / 2))]
            solid = unary_union(others + [shape_of(q) for q in m.windows if q is not o])
            where = f'{kind} {i + 1} near {g.centroid.x:.0f}, {g.centroid.y:.0f}'
            if g.difference(shell).area > g.area / 2: warn.append(f'{where} lies outside the building')
            elif any(solid.distance(Point(p)) > 150 for p in ends): warn.append(f'{where} is not in a wall. Move it into one, or add the wall beside it')

    # a sliding door needs plain wall beside it, and nothing in its way
    for i, d in enumerate(m.doors):
        place = lambda q: d.pose.poly(q) if d.pose else box(*q)
        where = f'door {i + 1} near {shape_of(d).centroid.x:.0f}, {shape_of(d).centroid.y:.0f}'
        plain = unary_union([m.wall_shape, d.cut] + [LineString(q).buffer(100, cap_style='flat') for p in m.partitions if d.screen or p.thickness for q in p.lines]).buffer(1)
        for q in d.back:
            g = place(q)
            if g.difference(plain).area > .03 * g.area:
                warn.append(f'{where}: it needs about {max(q[2] - q[0], q[3] - q[1]):.0f} mm of plain wall to slide {"into" if d.slide == "pocket" else "along"}. Slide it to the other end, or move it')
                break
        else:
            stands = unary_union(others + [k.area for k in m.items if k.solid] + [o.cut for o in m.doors if o is not d]) if d.park else None
            if any(stands.intersection(place(q)).area > 1000 for q in d.park): warn.append(f'{where}: something stands where it slides open')

    # where a person can stand: a grid of free cells
    def way(d):
        g = shape_of(d).buffer(1, join_style='mitre') if d.pose else shape_of(d)
        return g.difference(unary_union([shape_of(NS(at=q, pose=d.pose)) for q in d.block])) if d.block else g
    doorways = [way(d) for d in m.doors if not d.outside]
    stuff = [solid_walls.difference(unary_union(doorways))] + [box(x - w / 2, d - l / 2, x + w / 2, d + l / 2) for x, d, w, l in m.columns]
    stuff += [q for i in m.items if not i.solid for q in posts(i)] + [keeps_out(i) for i in m.items if i.solid] + [st.hole for st in m.stairs + m.below] + [r.hole for r in m.over] + ceilings.low_places(m)
    for p in m.partitions:
        stuff += [LineString(q).buffer(1 + p.thickness / 2) for q in p.lines]
    stuff += [railings.footprint(r.path, r.type) for r in m.railings] + [q.buffer(1) for q in m.brinks]
    stuff += outside.standing(raw, below.level + 1 if below else 0)
    if below and below.under: stuff += [g for s, p in below.under for g in [ceilings.under(s, p, below.height + ceilings.HEAD)] if not g.is_empty]      # a deck beside a roof that comes down to it
    m.blocks = unary_union(stuff)
    free = shell.buffer(-BODY).difference(m.blocks.buffer(BODY))
    prepare(free)
    m.nx, m.ny = int(m.width // CELL), int(m.depth // CELL)
    X, D = np.tile((np.arange(m.nx) + .5) * CELL, m.ny), np.repeat((np.arange(m.ny) + .5) * CELL, m.nx)      # the middles of the cells, row by row
    open_, cells = np.flatnonzero(grid := contains_xy(free, X, D)), grid.tolist()
    if not len(open_): raise PlanError('There is no free floor to walk on. Check the walls and the outline.')
    nearest = lambda some, p: int(some[np.argmin((X[some] - p[0]) ** 2 + (D[some] - p[1]) ** 2)])
    near = lambda p: nearest(open_, p)
    st = raw.get('start') or {}
    keys(st, 'start', 'start')
    point(st, 'at', 'start', True)
    point(st, 'look', 'start')
    stop()
    first = next(r for r in m.rooms if r.name == m.tour[0])
    m.start = dict(at=st.get('at', first.stand if not m.below else m.below[0].head), look=st.get('look', first.pin))

    def center(k):
        return [(k % m.nx + .5) * CELL, (k // m.nx + .5) * CELL]

    def cell_at(p):
        x, y = (int(v // CELL) for v in p)
        return y * m.nx + x if 0 <= x < m.nx and 0 <= y < m.ny else None

    s = cell_at(m.start['at'])
    if s is None or not cells[s]:
        s = near(m.start['at'])
        m.start['at'] = center(s)
        if 'at' in st: warn.append(f"start.at: moved to free floor at {m.start['at']}")
    ways = [(q.head, 'the top') for q in m.below] + [(q.foot, 'the foot') for q in m.stairs]
    arrive = [(l.inside, 'lift') for l in m.lifts if below and l.lo < below.level + 1]      # people can also come from a lift
    for front in [s.front for l in m.lifts for s in l.used]:
        c = near(front)
        if math.dist(((c % m.nx + .5) * CELL, (c // m.nx + .5) * CELL), front) > 250: warn.append(f'the front of the lift near {front[0]:.0f}, {front[1]:.0f} is blocked. Leave about 800 mm free there')
    m.feet_outside = [] if below or raw.get('outside') is None else [q.foot for q in m.stairs if not shell.contains(Point(q.foot))]      # outside.read() looks whether these are free
    for p, where in ways:
        if p in m.feet_outside: continue
        c = near(p)
        if math.dist(((c % m.nx + .5) * CELL, (c // m.nx + .5) * CELL), p) > 250: warn.append(f'{where} of the stairs near {p[0]:.0f}, {p[1]:.0f} is blocked. Leave about 600 mm free there')
    seen = {s, *(near(p) for p, _ in [*(ways if m.below else []), *arrive])}
    q = deque(seen)
    while q:
        u = q.popleft()
        for v, ok in ((u - 1, u % m.nx), (u + 1, u % m.nx < m.nx - 1), (u - m.nx, u >= m.nx), (u + m.nx, u < len(cells) - m.nx)):
            if ok and cells[v] and v not in seen: seen.add(v); q.append(v)
    for r in m.rooms:
        c = cell_at(r.stand)
        if c not in seen or not contains_xy(r.U, *r.stand):
            # Prefer reachable floor inside this room, even if a hallway is nearer.
            prepare(r.U)
            candidates = open_[contains_xy(r.U, X[open_], D[open_])].tolist()
            if not candidates:
                raise PlanError(f'room "{r.name}": no free standing spot inside it. Check furniture and walls')
            c = min(candidates, key=lambda k: (k not in seen, math.dist(center(k), r.stand)))
            r.stand = center(c)
        if c not in seen:
            warn.append(f'room "{r.name}": cannot be reached on foot from the start. Add a door or gap, or check what blocks the way')
        if r.look is None:                                  # look at the far corner of the main rect
            r.look = max(r.polys[0], key=lambda k: (k[0] - r.stand[0]) ** 2 + (k[1] - r.stand[1]) ** 2)
    # in the tour doors stand open while you pass, so leaves must not close off the way
    leaves = [LineString([put(*q['h']), put(*(h + v * q['w'] for h, v in zip(q['h'], q['open'])))]) for o in m.doors for put in (o.pose.out if o.pose else lambda x, d: (x, d),) for q in o.leaves]
    if leaves or m.stairs:
        shut = unary_union(leaves).buffer(BODY + 20)
        prepare(shut)
        clear = open_[~contains_xy(shut, X[open_], D[open_])]
        if len(clear):
            close = lambda p: nearest(clear, p)
            left, q = set(clear.tolist()), deque({close(m.start['at']), *(close(p) for p, _ in [*(ways if m.below else []), *arrive])})
            left -= set(q)
            while q:
                u = q.popleft()
                for v, ok in ((u - 1, u % m.nx), (u + 1, u % m.nx < m.nx - 1), (u - m.nx, True), (u + m.nx, True)):
                    if ok and v in left: left.remove(v); q.append(v)
            for st in m.stairs:
                if close(st.foot) in left:
                    warn.append(f'the foot of the stairs near {st.foot[0]:.0f}, {st.foot[1]:.0f} cannot be reached on foot from the start, with the doors standing open')
            for r in m.rooms:
                if cell_at(r.stand) in seen and close(r.stand) in left:
                    warn.append(f'room "{r.name}": an open door closes off the way from the start. Turn the door to open the other way, or leave more room beside it')
    if m.uneven:
        warn += [f'{i.type} near {i.x:.0f}, {i.d:.0f}: it stands on two heights of the floor. Move it to one of them' for i in m.items if i.type not in ('rug', 'decor') and not posts(i) and not i.hang and not i.opts.get('above_floor') and floorlevels.lift(m, i)[1]]
        warn += [f'the floor drops {h} mm near {x}, {d}, and no railing stands there' for h, x, d in floorlevels.falls(m)]
    m.runs, last = [], False                                # run lengths, blocked first
    for c in cells:
        if not m.runs or c != last:
            if not m.runs and c: m.runs.append(0)
            m.runs.append(0)
        m.runs[-1] += 1; last = c
    m.services = []
    for i, o in enumerate(raw.get('services') or []):
        w = f'service {i + 1}'
        if not keys(o, 'service', w, ('type',)): continue
        spec = SERVICES.get(str(o['type']))
        if not spec:
            bad.append(f'{w}: unknown type. Available: {", ".join(SERVICES)}')
            continue
        need = spec[2]
        if ('at' if need == 'line' else 'line') in o or need not in o:
            bad.append(f'{w}: {o["type"]} needs only "{need}" for its position')
            continue
        if not nums(o[need], 4 if need == 'line' else 2, w): continue
        if need == 'line' and o[need][:2] == o[need][2:]:
            bad.append(f'{w}: route endpoints must be distinct')
        label = o.get('label', '')
        if not isinstance(label, str) or len(label) > 48 or (label and not label.isprintable()):
            bad.append(f'{w}: label must be a single line of up to 48 printable characters')
        for k, (low, most, takes) in POINTS.items():
            if k not in o: continue
            if o['type'] not in takes: bad.append(f'{w}: "{k}" is for {", ".join(takes)}')
            elif not number(o[k]) or not low <= o[k] <= most or k == 'count' and o[k] != int(o[k]): bad.append(f'{w}: {k} must be {"a whole number" if k == "count" else "a number"} from {low} to {most}')
        if 'lights' in o and (wrong := switches.problem(o)): bad.append(f'{w}: {wrong}')
        m.services.append(o)
    m.explicit_lights = raw.get('fittings') is not None
    m.fittings = []
    for i, o in enumerate(raw.get('fittings') or []):
        w = f'fitting {i + 1}'
        if not keys(o, 'fitting', w, ('type',)): continue
        need = FITTINGS.get(str(o['type']))
        if not need: bad.append(f'{w}: unknown type "{o["type"]}". Available: {", ".join(FITTINGS)}'); continue
        if o.get(need) is None: bad.append(f'{w} ({o["type"]}): "{need}" is missing'); continue
        if not nums(o[need], 4 if need == 'line' or o['type'] in ('panel', 'led_ceiling') else 2, f'{w} ({o["type"]})'): continue
        if need == 'line' and (o['line'][0] != o['line'][2] and o['line'][1] != o['line'][3] or o['line'][2] < o['line'][0] or o['line'][3] < o['line'][1]):
            bad.append(f'{w}: the line must run straight, from left to right or from top to bottom'); continue
        if 'switch' in o and (o['type'] not in LIGHTS or not switches.good(o['switch'])): bad.append(f'{w} ({o["type"]}): switch is for a light, the name of the switch that works it: {switches.WORDS}'); continue
        if o.get('along', 'across') not in ('across', 'down'): bad.append(f'{w}: along must be across or down'); continue
        t, hangs = o['type'], {}                           # sizes of what hangs in the open
        for k, most, fits in (('width', 3000, t in EXPOSED or t == 'led_ceiling'), ('depth', 2000, t in ('duct', 'beam', 'floating')), ('drop', 3000, t in EXPOSED or t in ('aircon', 'track', 'led_ceiling')), ('material', 0, t in EXPOSED or t == 'led_ceiling')):
            if k not in o: continue
            if not fits: bad.append(f'{w} ({t}): {k} is for {"a duct, a beam or a floating light" if k == "depth" else "a duct, pipe, tray or beam, a floating light or an LED ceiling" + (", and a track or an air conditioner that hangs down" if k == "drop" else "")}')
            elif k == 'material':
                if o[k] not in MATERIALS: bad.append(f'{w} ({t}): unknown material "{o[k]}". Available: {", ".join(MATERIALS)}')
            elif not number(o[k]) or not (0 if k == 'drop' else 10) <= o[k] <= most: bad.append(f'{w} ({t}): {k} must be between {0 if k == "drop" else 10} and {most} mm')
            hangs[k] = o[k]
        if t in EXPOSED: hangs = dict(width=EXPOSED[t][3], drop=EXPOSED[t][4]) | hangs
        for k, words, fits in (('form', LED['forms'], ('led_ceiling',)), ('shine', SHINES, ('floating',)), ('tone', TONES, ('floating', 'led_ceiling'))):
            if k not in o: continue
            if t not in fits: bad.append(f'{w} ({t}): {k} is for {" or ".join(fits)}')
            elif o[k] not in words: bad.append(f'{w} ({t}): {k} must be {", ".join(words[:-1])} or {words[-1]}')
            hangs[k] = o[k]
        if t == 'floating':
            hangs.setdefault('depth', 100)
            if number(hangs['width']) and number(hangs['depth']) and number(hangs['drop']) and not (hangs['width'] >= 60 and hangs['depth'] >= 30 and hangs['drop'] >= 50): bad.append(f'{w} ({t}): width must be 60 or more, depth 30 or more, and drop 50 or more')
        if t == 'led_ceiling':
            hangs = dict(drop=LED['drop'], form='border') | hangs; border = hangs['form'] == 'border'
            if border: hangs.setdefault('width', LED['width'])
            elif 'width' in o: bad.append(f'{w} ({t}): width is for a border. A panel is as large as its at')
            x0, y0, x1, y1 = o['at']; need_ = 2 * hangs['width'] + LED['middle'] if border and number(hangs['width']) else LED['least']
            if min(x1 - x0, y1 - y0) < need_: bad.append(f'{w} ({t}): at must be left, top, right, bottom and at least {need_:g} each way' + (', so that a raised middle of 400 is left between its borders' if border else ''))
            if number(hangs['drop']) and not 80 <= hangs['drop'] <= 1000: bad.append(f'{w} ({t}): drop must be from 80 to 1000 mm')
            if border and number(hangs['width']) and hangs['width'] < 200: bad.append(f'{w} ({t}): width must be 200 or more, for the strip behind its edge')
        if 'flipped' in o:                                 # the spots of a track on the other side of their lights
            if t != 'track' or type(o['flipped']) is not bool: bad.append(f'{w} ({t}): flipped must be true or false, on a track'); continue
            if o['flipped']: hangs['flipped'] = True
        if 'beam' in o:
            if t not in lights.AIMED: bad.append(f'{w} ({t}): beam is for a downlight or a track')
            elif o['beam'] not in lights.BEAMS: bad.append(f'{w} ({t}): beam must be {", ".join(lights.BEAMS[:-1])} or {lights.BEAMS[-1]}')
            hangs['beam'] = o['beam']
        if 'light_file' in o or 'light_turn' in o:
            if t not in lightfiles.TAKES: bad.append(f'{w} ({t}): light_file is for {", ".join(lightfiles.TAKES[:-1])} and {lightfiles.TAKES[-1]}'); continue
            if error := lightfiles.problem(o, light_files): bad.append(f'{w} ({t}): {error}'); continue
            hangs |= {k: o[k] for k in ('light_file', 'light_turn') if o.get(k)}
        if 'surface' in o:                                 # a downlight that sits on the ceiling, as under a slab: the height of its can
            if t != 'downlight' or not number(o['surface']) or not 20 <= o['surface'] <= 300: bad.append(f'{w} ({t}): surface is for a downlight, the height of its can from 20 to 300 mm')
            hangs['surface'] = o['surface']
        m.fittings.append({**{k: o[k] for k in ('type', need, 'length', 'height') if k in o}, **({'v': 1} if o.get('along') == 'down' else {}), **hangs})
    stop()
    m.lamps = switches.lamps(raw, LIGHTS)
    if m.fittings and not any(f['type'] in LIGHTS for f in m.fittings):
        warn.append('fittings: no lights are listed, so the ceilings have none. Lights are placed automatically only while the plan has no fittings')
    if raw.get('fittings') is None:                         # none given
        m.fittings = lights.automatic(m, m.lighting.get('ceiling', 'downlights'))
        if holes := [q.hole.buffer(80) for q in m.lets if q.open]: m.fittings = [f for f in m.fittings if f['type'] != 'downlight' or not any(h.contains(Point(f['at'])) for h in holes)]
    if m.ceiling_holes:                                    # no light hangs in an opening of the ceiling
        at_of = lambda f: Point(f['at']) if len(f.get('at', ())) == 2 else box(*f['at']) if 'at' in f else LineString([f['line'][:2], f['line'][2:]])
        holes = unary_union([q.hole.buffer(80) for q in m.ceiling_holes])
        if raw.get('fittings') is None: m.fittings = [f for f in m.fittings if not at_of(f).intersects(holes)]
        else: warn += [f'fitting {i + 1}: it hangs in an opening of the ceiling' for i, f in enumerate(m.fittings) if f['type'] != 'aircon' and at_of(f).intersects(holes)]
    for f in m.fittings:
        if f['type'] not in lights.AIMED or 'light_file' in f: continue
        beam = f.pop('beam', m.lighting.get('beam', 'even'))
        if beam != 'even': f['beam'] = beam
    # extents including dimension lines, for the sheet and the top view
    over = unary_union([q.hole for q in m.stairs] + [box(*l.at) for l in m.lifts])     # nothing hangs from the opening above the stairs, or in a lift
    if m.stairs or m.lifts:
        at_of = lambda f: Point(f['at']) if len(f.get('at', ())) == 2 else box(*f['at']) if 'at' in f else LineString([f['line'][:2], f['line'][2:]])
        m.fittings = [f for f in m.fittings if not at_of(f).intersects(over)]
    m.hung = []                                            # fittings follow the ceiling of their room
    for f in m.fittings if m.tall or m.opens else ():
        spots = [f['at'][:2]] if len(f.get('at', ())) == 2 else [f['line'][:2], f['line'][2:]] if 'line' in f else [f['at'][:2], f['at'][2:]]
        mid = [sum(p[k] for p in spots) / len(spots) for k in (0, 1)]
        top = round(min(ceilings.high(m, *p) for p in spots), 1)
        if top != m.ceiling: f['top'] = top
        if f['type'] == 'pendant' and f.get('height', 1950) > top - 150: f['height'] = top - 150
        m.hung.append((f, mid))
    under_led(m, warn)
    if raw.get('fittings') is None: m.fittings = [f for f in m.fittings if f['type'] == 'pendant' or f.get('top', m.ceiling) > 2000]
    tilted = [p for d in m.dims if d.free for p in d.free]
    written = [p for t in m.labels for p in (t.at, t.to) if p]   # notes outside the building are on the sheet too
    xs = [0, m.width] + [d.line for d in m.dims if d.v] + [p[0] for p in tilted + written]
    ds = [0, m.depth] + [d.line for d in m.dims if not d.v and not d.free] + [p[1] for p in tilted + written]
    m.extent = [min(xs), min(ds), max(xs), max(ds)]
    m.light_files, m.lights_used = light_files, {q for q in [*(f.get('light_file') for f in m.fittings), *((i.opts or {}).get('light_file') for i in m.items if i.type == 'wall_light')] if q}
    m.notes = notes_of(raw)
    return m


def polys(g):
    return [[[[round(x, 1), round(d, 1)] for x, d in r.coords[:-1]] for r in (q.exterior, *q.interiors)]
            for q in getattr(g, 'geoms', [g]) if q.geom_type == 'Polygon' and not q.is_empty]

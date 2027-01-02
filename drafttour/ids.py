"""Ids that stay with an object, such as a wall, a door or a sofa, for as long as it is in the plan, and the version of the plan's format.

A plan may give each of these an id, such as `id: door-4k9x2m`. It is the object's name for anything that needs to point at
it later: a comment, a hotspot, the same object in another design option. Where it stands in its list says nothing: lists
get reordered and shortened. Studio writes ids when it saves; a plan written by hand may leave them out or choose its own.

`schema` at the top of a plan says which format it is written in. A plan without it is version 1. Each new setting, or new value
of one, needs a new version here and in editor/ids.js, so that an older DraftTour asks for an update when it meets
such a plan. tools/format.py keeps a record of what a plan may say, and the tests compare it.
"""
import re

VERSIONS = {
    1: 'plans without a version',
    2: 'ids for walls, doors and windows',
    3: 'ids for partitions, furniture and rooms',
    4: 'outside: the roof, the garden and pools',
    5: 'ids for stairs, ceiling lights, floors and pools',
    6: 'ids for lifts, columns, window surrounds, cladding, railings, wall finishes, services, dimensions and notes, and in the garden for areas, plants and gates',
    7: 'dormers and windows in a sloped roof, with ids, and pools that stand on a floor',
    8: 'the beam of lamps',
    9: 'realistic plants in the garden',
    10: 'finishes from photos',
    11: 'the finishes of a piece of furniture',
    12: 'wood and stone for furniture',
    13: 'lights in the garden and in a pool',
    14: 'wood and stone for cabinets and worktops',
    15: 'the names of plants',
    16: 'wood and stone for cabinets with round ends',
    17: 'wood, stone and colours for doors',
    18: 'rooms under a sloped roof',
    19: 'levels in the garden: raised ground, steps and low walls',
    20: 'what grows in a hedge and a flowerbed, and how far apart',
    21: 'sunken ground in the garden',
    22: 'curved steps in the garden',
    23: 'more forms of pools, with steps, a ladder, a bench and a shelf in them',
    24: 'a building and its decks over water, and a thatched roof',
    25: 'the sea along one side of the plot, a roof over a lower floor with longer ends, timber railings, and low walls up to 3 m',
    26: 'bathtubs, tubs and bowls of clear coloured glass, a round platform at the steps of a pool, climbing plants, and carved doors',
    27: 'a gable that comes to a point, low walls with boards, and trees beyond the plot',
    28: 'posts in the garden, and a timber frame under a floor that reaches over the one below',
    29: 'floors that lie higher or lower, in a room or a part of it, and the steps between them',
    30: 'windows and openings with a shape of their own, frames for glass doors, openings in ceilings and roofs, and glass that goes on into the ceiling or around a corner, and stairs of timber',
    31: 'the language of the drawings and lists',
    32: 'a fence along the top of a beach, and gates with leaves',
    33: 'skirting along the foot of the walls',
    34: 'light files, with the light of a lamp as its maker measured it',
    35: 'light patterns that come with DraftTour',
    36: 'stairs with winders or with three flights, and lifts with a door on two sides',
    37: 'zellige tiles',
    38: 'canopies, awnings and fold-up shutters, and signs in letters',
    39: 'tiles in two colours, and ribbed glass',
    40: 'surroundings behind the windows, shadows on the floor, and how rough or shiny a finish is',
    41: 'room reflections, walkthrough cameras and glass',
    42: 'sections: the building cut along a line',
    43: 'sun shafts, atmospheric haze, wind and moving water',
    44: 'indirect light, woven fabrics and window casings',
    45: 'niches in walls',
    46: 'curved ceilings',
    47: 'one style for all windows and one for all doors, and handles and more looks for doors',
    48: 'the building guidelines that the plan follows',
    49: 'coral stone, and finishes from photos on the outer walls',
}
SCHEMA = max(VERSIONS)
NAMES = dict(walls='wall', doors='door', windows='window', partitions='partition', items='item', rooms='room', stairs='stair', fittings='fitting', lifts='lift', columns='column', hoods='hood', canopies='canopy', signs='sign', cladding='cladding',
             railings='railing', wall_finishes='wall finish', services='service', ceiling_openings='ceiling opening', dimensions='dimension', labels='label', levels='level', level_steps='steps', niches='niche', floors='floor', pools='pool', areas='area', plants='plant', lights='garden light', posts='post', gates='gate',
             dormers='dormer', skylights='roof window', steps='garden steps', low_walls='low wall')
KINDS = tuple(NAMES)[:-11]                                  # the lists of a floor whose entries can have an id. The floors themselves can too, and those of the garden and the roof
OUTSIDE = dict(pools=('', 'pools'), areas=('', 'areas'), plants=('', 'plants'), lights=('', 'lights'), posts=('', 'posts'), gates=('fence', 'gates'), dormers=('roof', 'dormers'), skylights=('roof', 'windows'), steps=('', 'steps'), low_walls=('', 'low_walls'))    # where these are under outside
LISTS = dict(walls='at', columns='at', cladding='shape')   # entries that are a list of numbers or points. With an id, the list goes under this word
ID = re.compile(r'[a-z0-9][a-z0-9_-]{0,39}')


def schema(raw):
    """What is wrong with the plan's format version, or ''."""
    n = raw.get('schema', 1) if isinstance(raw, dict) else 1
    if type(n) is not int or n < 1:
        return f'schema must be a whole number from 1 to {SCHEMA}, the version of the plan\'s format'
    if n > SCHEMA:
        return (f'this plan was saved by a newer DraftTour: its format is schema {n}, and this one reads up to schema {SCHEMA}. '
                'Update DraftTour to open it')
    return ''


def wall(w):
    """A wall as the rest of the model reads it. One written as {at: [left, top, right, bottom], id: ...} is the rectangle."""
    return w['at'] if isinstance(w, dict) and 'at' in w and 'path' not in w else w


def bare(kind, o):
    """An object without its id, written as it would be then: a column and a piece of cladding as the list alone."""
    if not isinstance(o, dict): return o
    if kind in ('columns', 'cladding') and set(o) == {LISTS[kind], 'id'}: return o[LISTS[kind]]
    return {k: v for k, v in o.items() if k != 'id'}


def garden(raw):
    """The lists of the garden and the roof whose entries can have an id: (kind, what holds the list, its name there)."""
    o = raw.get('outside') if isinstance(raw, dict) else None
    held = [(kind, o.get(part) if part and isinstance(o, dict) else o, key) for kind, (part, key) in OUTSIDE.items()]
    return [q for q in held if isinstance(q[1], dict) and isinstance(q[1].get(q[2]), list)]


def lists(raw):
    """Every list whose entries can have an id, as (kind, list, name of its floor)."""
    floors = raw.get('floors') if isinstance(raw.get('floors'), list) else None
    out = []
    for f, level in enumerate([raw] if floors is None else floors):
        if isinstance(level, dict): out += [(kind, level.get(kind), level.get('name') or f'floor {f + 1}' if floors else '') for kind in KINDS]
    out += [('floors', floors, ''), *((kind, o[key], '') for kind, o, key in garden(raw))]
    return [q for q in out if isinstance(q[1], list)]


def nameless(raw):
    """One floor without the ids of all but its walls, doors and windows: nothing that is built may depend on them."""
    return {**raw, **{kind: [bare(kind, o) for o in raw[kind]]
                      for kind in KINDS[3:] if isinstance(raw.get(kind), list)}}


def named(raw):
    """What has an id on one floor, as (kind, place in its list, id, settings), for the review page: a client's comment says which it is about."""
    return [(kind, i, o['id'], o) for kind in KINDS for i, o in enumerate(raw.get(kind) or []) if isinstance(o, dict) and 'id' in o]


def middle(kind, o):
    """The middle of the rectangle around an object, from its settings alone. drafttour/editor/comments.js works it out in the same way."""
    if kind in ('columns', 'plants', 'lights', 'posts'): return [round(v, 1) for v in o['at'][:2]]
    if kind in ('rooms', 'pools', 'areas', 'low_walls', 'levels') and 'at' not in o: points = o.get('shape') or [q[k:k + 2] for q in o['rects'] for k in (0, 2)]
    elif o.get('path'): points = o['path']
    else:
        at = o.get('line') or o['at']
        points = [at[:2], at[-2:]]
    return [round((min(p[k] for p in points) + max(p[k] for p in points)) / 2, 1) for k in (0, 1)]


def problems(raw):
    """What is wrong with the ids of one design, and what is only worth saying: (mistakes, notes). An id is a short
    lower-case name. Two objects with the same id, on any floor, are an original and its copy, as when a line of the plan
    was copied by hand: the later one counts as having no id yet, which is also how Studio reads it."""
    wrong, copies, seen = [], [], {}
    several = isinstance(raw.get('floors'), list) and len(raw['floors']) > 1
    for kind, entries, level in lists(raw):
        for i, o in enumerate(entries):
            if not isinstance(o, dict) or 'id' not in o: continue
            where = f'{NAMES[kind]} {i + 1}' + (f' of {level}' if level and several else '')
            if not isinstance(o['id'], str) or not ID.fullmatch(o['id']):
                wrong.append(f'{where}: id must be 1 to 40 lower-case letters, digits, - or _, starting with a letter or a digit, got {o["id"]!r}')
            elif o['id'] in seen:
                copies.append(f'{where} has the id of {seen[o["id"]]}, {o["id"]}, so it counts as a copy without an id of its own. '
                              'Studio gives it one when it saves the plan. In a plan written by hand, change the id or leave it out')
            else:
                seen[o['id']] = where
    return wrong, copies


def plain(raw):
    """A copy of the plan as it was written before objects had ids: no schema, no ids, and a straight wall as a list of
    four numbers. For comparing two plans that should differ in nothing but the ids."""
    def level(part):
        out = dict(part)
        for kind in KINDS:
            if isinstance(part.get(kind), list):
                out[kind] = [wall(o) if kind == 'walls' else o for o in (bare(kind, o) for o in part[kind])]
        return out
    out = level({k: v for k, v in raw.items() if k != 'schema'})
    if isinstance(raw.get('floors'), list):
        out['floors'] = [level({k: v for k, v in f.items() if k != 'id'}) if isinstance(f, dict) else f for f in raw['floors']]
    for kind, holder, key in garden(raw):
        part, them = OUTSIDE[kind][0], {key: [bare(kind, o) for o in holder[key]]}
        out['outside'] = {**out['outside'], **({part: {**out['outside'][part], **them}} if part else them)}
    if isinstance(raw.get('design_options'), dict):
        options = dict(raw['design_options'])
        if isinstance(options.get('alternatives'), list):
            options['alternatives'] = [{**a, 'plan': plain(a['plan'])} if isinstance(a, dict) and isinstance(a.get('plan'), dict) else a for a in options['alternatives']]
        out['design_options'] = options
    return out


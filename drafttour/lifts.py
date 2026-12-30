"""Lifts: a shaft that stands on the same place on several floors, with a cabin and a sliding door on one side, or on two.

Each floor gets the walls of the shaft and the door, so the drawing, the light and the walk treat them like any other.
"""
from types import SimpleNamespace as NS

WALL, LEAST, DOOR = 100, (1300, 1200), (750, 900)          # thickness, smallest shaft along and away from the door, door width
KEYS = 'at', 'door', 'second_door', 'opens', 'width', 'floors', 'id'
OUT = {'up': (0, -1), 'down': (0, 1), 'left': (-1, 0), 'right': (1, 0)}


def read(o, level, count):
    """Check one lift of floor level (from 0) in a building with count floors. Raises ValueError with what is wrong."""
    number = lambda v: type(v) in (int, float) and abs(v) < 1e6
    if not isinstance(o, dict): raise ValueError('expected "key: value" settings')
    lost = set(o) - set(KEYS)
    if lost: raise ValueError(f'unknown setting {", ".join(map(str, lost))}. Allowed: {" ".join(KEYS)}')
    at = o.get('at')
    if not isinstance(at, (list, tuple)) or len(at) != 4 or not all(map(number, at)) or at[0] >= at[2] or at[1] >= at[3]: raise ValueError('at must be [left, top, right, bottom], the outside of the shaft')
    if o.get('door') not in tuple(OUT): raise ValueError('door is the side it opens on: up, down, left or right')
    if 'second_door' in o and (o['second_door'] not in tuple(OUT) or o['second_door'] == o['door']): raise ValueError('second_door is another side than door: up, down, left or right')
    main = side_of(at, o['door'], o)
    n = o.get('floors', count - level)
    if type(n) is not int or n < 2 or level + n > count: raise ValueError(f'floors is the number of floors it serves, this one included, from 2 to {count - level}' if count - level > 1 else 'there is no floor above to lead to')
    sides, opens = [o['door'], *([o['second_door']] if 'second_door' in o else [])], o.get('opens', [])
    if 'opens' in o and (len(sides) < 2 or not isinstance(opens, list) or len(opens) > n or any(q not in (*sides, 'both') for q in opens)):
        raise ValueError('opens needs a second_door. It says for each floor, the lowest first, which door opens there: ' + (', '.join(sides) + ' or both' if len(sides) > 1 else 'the side, or both'))
    x0, d0, x1, d1 = at
    walls = [[x0, d0, x1, d0 + WALL], [x0, d1 - WALL, x1, d1], [x0, d0 + WALL, x0 + WALL, d1 - WALL], [x1 - WALL, d0 + WALL, x1, d1 - WALL]]
    l = NS(at=list(at), lo=level, hi=level + n - 1, walls=walls, inner=[x0 + WALL, d0 + WALL, x1 - WALL, d1 - WALL], inside=[(x0 + x1) / 2, (d0 + d1) / 2],
           sides=[main, *(side_of(at, q, o) for q in sides[1:])], opens=[*opens, *['both'] * (n - len(opens))])
    return on(l, level)


def on(l, level):
    """The lift as it is on one floor: with the doors that open there. door, width, hole and front are those of the first of them."""
    used = [s for s in l.sides if l.opens[level - l.lo] in ('both', s.door)]
    return NS(**{**vars(l), **vars(used[0]), 'used': used, 'entries': [s.entry for s in used]})


def side_of(at, door, o):
    """One door of a shaft: its opening, its width and where people stand before it."""
    number = lambda v: type(v) in (int, float) and abs(v) < 1e6
    v = door in ('left', 'right')
    along, deep = (at[3] - at[1], at[2] - at[0]) if v else (at[2] - at[0], at[3] - at[1])
    if along < LEAST[0] or deep < LEAST[1]: raise ValueError(f'the shaft must be at least {LEAST[0]} along the door and {LEAST[1]} deep, outside')
    most = along / 2 + 100                                 # each half of the door slides into the wall beside it
    width = o.get('width', min(DOOR[1], most // 50 * 50))
    if not number(width) or not DOOR[0] <= width <= most: raise ValueError(f'width of the door must be from {DOOR[0]} to {most:.0f} here')
    x0, d0, x1, d1 = at
    c = ((x0 + x1) / 2, (d0 + d1) / 2)
    k, side = (1 if v else 0), OUT[door]
    a, b = c[k] - width / 2, c[k] + width / 2
    face = {'up': d0, 'down': d1 - WALL, 'left': x0, 'right': x1 - WALL}[door]
    hole = [face, a, face + WALL, b] if v else [a, face, b, face + WALL]
    front = [c[0] + side[0] * ((x1 - x0) / 2 + 500), c[1] + side[1] * ((d1 - d0) / 2 + 500)]
    return NS(door=door, width=width, front=front, entry=dict(at=hole, swing=door, slide='pocket', double=True, glass=False))


def data(l):
    return dict(id=l.id, at=l.at, door=l.door, hole=l.entry['at'], inner=l.inner, inside=l.inside, front=l.front, lo=l.lo, hi=l.hi,
                **({'also': dict(door=l.used[1].door, hole=l.used[1].entry['at'], front=l.used[1].front)} if len(l.used) > 1 else {}))


def symbol(l):
    """A cross in the shaft, for the drawing."""
    a, b, c, e = l.inner
    return [[a, b, c, b], [c, b, c, e], [c, e, a, e], [a, e, a, b], [a, b, c, e], [a, e, c, b]]

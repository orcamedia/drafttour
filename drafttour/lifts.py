"""Lifts: a shaft that stands on the same place on several floors, with a cabin and a sliding door on one side.

Each floor gets the walls of the shaft and the door, so the drawing, the light and the walk treat them like any other.
"""
from types import SimpleNamespace as NS

WALL, LEAST, DOOR = 100, (1300, 1200), (750, 900)          # thickness, smallest shaft along and away from the door, door width
KEYS = 'at', 'door', 'width', 'floors', 'id'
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
    v = o['door'] in ('left', 'right')
    along, deep = (at[3] - at[1], at[2] - at[0]) if v else (at[2] - at[0], at[3] - at[1])
    if along < LEAST[0] or deep < LEAST[1]: raise ValueError(f'the shaft must be at least {LEAST[0]} along the door and {LEAST[1]} deep, outside')
    most = along / 2 + 100                                 # each half of the door slides into the wall beside it
    width = o.get('width', min(DOOR[1], most // 50 * 50))
    if not number(width) or not DOOR[0] <= width <= most: raise ValueError(f'width of the door must be from {DOOR[0]} to {most:.0f} here')
    n = o.get('floors', count - level)
    if type(n) is not int or n < 2 or level + n > count: raise ValueError(f'floors is the number of floors it serves, this one included, from 2 to {count - level}' if count - level > 1 else 'there is no floor above to lead to')
    x0, d0, x1, d1 = at
    c = ((x0 + x1) / 2, (d0 + d1) / 2)
    k, side = (1 if v else 0), OUT[o['door']]
    a, b = c[k] - width / 2, c[k] + width / 2
    face = {'up': d0, 'down': d1 - WALL, 'left': x0, 'right': x1 - WALL}[o['door']]
    hole = [face, a, face + WALL, b] if v else [a, face, b, face + WALL]
    walls = [[x0, d0, x1, d0 + WALL], [x0, d1 - WALL, x1, d1], [x0, d0 + WALL, x0 + WALL, d1 - WALL], [x1 - WALL, d0 + WALL, x1, d1 - WALL]]
    front = [c[0] + side[0] * ((x1 - x0) / 2 + 500), c[1] + side[1] * ((d1 - d0) / 2 + 500)]
    return NS(at=list(at), door=o['door'], width=width, lo=level, hi=level + n - 1, walls=walls, inner=[x0 + WALL, d0 + WALL, x1 - WALL, d1 - WALL], inside=list(c), front=front,
              entry=dict(at=hole, swing=o['door'], slide='pocket', double=True, glass=False))


def data(l):
    return dict(id=l.id, at=l.at, door=l.door, hole=l.entry['at'], inner=l.inner, inside=l.inside, front=l.front, lo=l.lo, hi=l.hi)


def symbol(l):
    """A cross in the shaft, for the drawing."""
    a, b, c, e = l.inner
    return [[a, b, c, b], [c, b, c, e], [c, e, a, e], [a, e, a, b], [a, b, c, e], [a, e, c, b]]

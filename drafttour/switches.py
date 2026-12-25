"""Which switch works which lights. A switch lists letters and a light carries one, as on an electrician's drawing.
editor/switches.js does the same in the editor."""
import math
import re

NAME = r'[A-Za-z][A-Za-z0-9]{0,2}'
WORDS = 'one to three letters or digits that start with a letter, such as a or b2'


def good(name):
    return isinstance(name, str) and re.fullmatch(NAME, name) is not None


def problem(service):
    """What is wrong with the lights of a point, or nothing."""
    names = service.get('lights')
    if service['type'] != 'switch': return 'lights is for a switch'
    if not isinstance(names, list) or not names or not all(map(good, names)): return f'lights must be a list with a name for each button, such as [a, b]. A name has {WORDS}'
    if len(set(names)) < len(names): return 'lights has the same name twice'
    if type(service.get('count', 1)) in (int, float) and len(names) > service.get('count', 1): return f'lights has {len(names)} names, so count must be {len(names)} or more: each button works one'


def middle(at):
    return tuple(at) if len(at) == 2 else ((at[0] + at[2]) / 2, (at[1] + at[3]) / 2)


def lamps(raw, kinds):
    """The lights a plan lists, with their place and the name each carries: those of the ceiling, then those on a wall."""
    listed = [(o.get('at') or o['line'], o) for o in raw.get('fittings') or [] if o['type'] in kinds] + [(o['at'], o) for o in raw.get('items') or [] if o.get('type') == 'wall_light']
    return [dict(at=middle(at), type=o['type'], name=o.get('switch')) for at, o in listed]


def names_of(m):
    return {n for o in m.services for n in o.get('lights', ())}


def chain(starts, ends):
    """Lines from the first switch to its nearest light and on to the next, and from every other switch to the light nearest to it."""
    left, at, out = list(ends), starts[0], []
    while left:
        near = min(left, key=lambda p: math.dist(at, p)); left.remove(near)
        out.append((at, near)); at = near
    return out + [(p, min(ends, key=lambda q: math.dist(p, q))) for p in starts[1:]]


def routes(m):
    """[name, lines] for each switch of a floor that works lights on that floor."""
    out = []
    for name in sorted(names_of(m)):
        ends = [q['at'] for q in m.lamps if q['name'] == name]
        if ends: out.append((name, chain([tuple(o['at']) for o in m.services if name in o.get('lights', ())], ends)))
    return out


def curve(a, b, steps=16):
    """A line that bends a little to one side, so that it is not taken for a wall."""
    dx, dy = b[0] - a[0], b[1] - a[1]; long = math.hypot(dx, dy) or 1; k = min(.24, 600 / long)
    x, y = (a[0] + b[0]) / 2 - dy * k, (a[1] + b[1]) / 2 + dx * k
    return [((1 - t) ** 2 * a[0] + 2 * t * (1 - t) * x + t * t * b[0], (1 - t) ** 2 * a[1] + 2 * t * (1 - t) * y + t * t * b[1]) for t in (i / steps for i in range(steps + 1))]


def warnings(floors):
    """Switches without lights and lights without a switch. A name is looked for on its own floor, then on the others."""
    out = []
    worked, lit = set().union(*map(names_of, floors)), {q['name'] for m in floors for q in m.lamps}
    for m in floors:
        where = f'{m.title}: ' if m.title else ''
        for n in sorted(names_of(m) - lit): out.append(f'{where}switch {n} works no light. Give its lights switch: {n}')
        for n in sorted({q['name'] for q in m.lamps if q['name']} - worked): out.append(f'{where}the lights {n} have no switch. Give a switch lights: [{n}]')
        if names_of(m) and (n := sum(not q['name'] for q in m.lamps)): out.append(f'{where}{n} light{"s have" if n > 1 else " has"} no switch, while others on this floor have one')
    return out

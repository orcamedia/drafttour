"""The kitchens and fitted furniture of a plan as a joiner reads them: every cabinet with a mark, its size and its fronts, and the
lengths of worktop, plinth and boards. The cabinet list, the elevations and the estimate all use what is worked out here.

The sizes are those of viewer/things.js, in mm. A wall is seen from the front, x from its left end and y from the floor."""
import math
from types import SimpleNamespace as NS

from shapely.affinity import rotate
from shapely.geometry import LineString, Point

from . import cabinets, models

CARCASE, TOP, HIGH, GAP = 870, 900, 2220, 24              # below the worktop, above it, a tall cabinet, and the gap above a front without a bar
NAMES = dict(base_unit='Base cabinet', drawer_unit='Drawer cabinet', sink_unit='Sink cabinet', tall_unit='Tall cabinet', wall_unit='Wall cabinet', filler='Filler', side_panel='Side panel',
             wall_filler='Wall filler', oven_unit='Oven and hob', tall_oven='Oven tower', fridge='Fridge', dishwasher='Dishwasher', washing_machine='Washing machine', cooker_hood='Cooker hood',
             arched_mirror='Mirror', island_hood='Island hood', corner_base='Corner base cabinet', corner_wall='Corner wall cabinet')
MADE = dict(gas_hob='gas hob', induction_hob='induction hob', glass_doors='glass doors', framed_glass='framed glass doors', black_oven='black', open_shelves='open shelves', hood='slim hood',
            black_doors='black, two doors', black_bottom_freezer='black, freezer below',
            hanging='hanging rail', double_hanging='two hanging rails', shelves='shelves', hanging_drawers='hanging rail over drawers')
VIEWS = dict(left='Left side', main='Back wall', right='Right side', back='Back')
ISLAND = dict(main='Front', back='Back')
WORK = 'base_unit', 'drawer_unit', 'filler', 'sink_unit', 'oven_unit', 'dishwasher', 'washing_machine', 'corner'      # what a worktop lies on
FREE = 'fridge', 'dishwasher', 'washing_machine', 'cooker_hood', 'arched_mirror', 'island_hood'      # bought as they are
OVEN = [('drawer', 105, 400, 'top'), ('drawer', 400, 695, 'top'), ('appliance', 700, 1290, ''), ('appliance', 1300, 1680, ''), ('door', 1685, 2217, 'bottom')]
COLOUR = dict(char='#3b3a38', stone='#d3cabd')
PAST = 2000                                               # how far past the end of the cabinets a point still belongs to their wall


def half_up(v):
    """Rounded as JavaScript does it, so that the editor finds the same sizes."""
    return math.floor(v + .5)


def look(opts):
    """How a run is finished, or None. As runLook in viewer/things.js."""
    if not (opts.get('handles') in ('channel', 'brass') or opts.get('wood') or opts.get('plinth') or opts.get('under_lights') or opts.get('top_panel') or (opts.get('fronts') or {}).get('plinth')): return None
    return dict(bare=opts.get('handles') == 'channel', plinth=opts.get('plinth') or 100, top=opts.get('top_panel') or 0)


def leaves(w, h, n, c, d, pull, bare, kind='door', x=0):
    """n fronts side by side: [kind, x0, x1, y0, y1, hinge]."""
    d -= GAP if bare and pull == 'top' else 0
    return [[kind, x + w * i / n + 1.5, x + w * (i + 1) / n - 1.5, c + 1.5, d - 1.5, '' if kind == 'drawer' else 'right' if n > 1 and i == n - 1 else 'left'] for i in range(n)]


def faces(name, w, h, made, finish):
    """What you see of a unit from the front, in mm from its lower left corner. h: how high the unit itself is."""
    bare, kick = (finish['bare'], finish['plinth']) if finish else (False, 100)
    low, extra = kick + 5, made.get('with')
    n = made.get('fronts') or (3 if name == 'drawer_unit' else 2 if w > 500 or name == 'sink_unit' and not finish else 1)
    if niche := made.get('niche'):
        up = faces(name, w, h - niche, {k: v for k, v in made.items() if k != 'niche'}, finish)
        return [[k, a, b, c + niche, d + niche, *more] for k, a, b, c, d, *more in up] + [['open', 18, w - 18, 18, niche, '']]
    if name == 'wall_unit':
        if extra == 'open_shelves': return [['open', 18, w - 18, 18, h - 18, '']]
        if extra == 'hood': return [['appliance', 0, w, 0, 40, ''], *leaves(w, h, n, 42, h, 'bottom', bare)]
        return leaves(w, h, n, 0, h, 'bottom', bare, 'glass' if extra else 'door')
    if name == 'cupboard': return leaves(w, h, 1, 0, h, '', bare, 'board') if h < 200 else leaves(w, h, 2 if w > 500 else 1, 0, h, 'bottom', bare)
    if extra in cabinets.INSIDE:                           # what is in it, with glass doors in front when it has doors
        q = cabinets.inside(extra, h, kick); cuts = sorted([kick, *(y for y in q['shelves']), h - 18])
        return ([['bay', 18, w - 18, a + 18, b, ''] for a, b in zip(cuts, cuts[1:]) if not q['drawers'] or a != kick] + [['rail', 18, w - 18, y, y + 25, ''] for y in q['rails']]
                + [['drawer', 20, w - 20, a + 2, b - 22, ''] for a, b in q['drawers']] + (leaves(w, h, made['fronts'], low, h - 3, 'side', bare, 'glass') if made.get('fronts') else []))
    if name == 'tall_unit':
        cuts = [low, 1235, *([HIGH] if h - HIGH >= 200 else []), h - 3]
        return [q for i in range(1, len(cuts)) for q in leaves(w, h, n, cuts[i - 1], cuts[i], 'bottom' if i == 3 else 'side', bare)]
    if name == 'base_unit':
        over = made.get('drawers', 0)
        return leaves(w, h, n, low, 695 if over else 865, 'top', bare) + (leaves(w, h, over, 695, 865, 'top', bare, 'drawer') if over else [])
    if name == 'drawer_unit':
        full = 865 - low; small = min(170, full / n) if n > 1 else full; each = (full - small) / max(1, n - 1)
        return [q for i in range(n) for q in leaves(w, h, 1, low + i * each if i < n - 1 else 865 - small, low + (i + 1) * each if i < n - 1 else 865, 'top', bare, 'drawer')]
    if name == 'sink_unit': return leaves(w, h, n, low, 865, 'top', bare)
    if name == 'oven_unit': return leaves(w, h, 1, low, 270, 'top', bare, 'drawer') + [['appliance', 1.5, w - 1.5, 275, 865, '']]
    if name == 'tall_oven': return [q for kind, c, d, pull in OVEN for q in leaves(w, h, 1, max(low, c) if pull else c, d, pull, bare, kind)]
    if name == 'fridge': return [['appliance', 1, w - 1, 45, 700, ''], ['appliance', 1, w - 1, 716, h, '']] if extra == 'black_bottom_freezer' else [['appliance', 1, w / 2 - 2, 45, h, ''], ['appliance', w / 2 + 2, w - 1, 45, h, '']]
    if name in cabinets.BOARDS: return []
    return [['appliance', 0, w, *((45, 865) if name in WORK else (0, h)), '']]      # a dishwasher under the worktop, or any other model


def key(name, w, made=None, deep=600):
    """What a cabinet is called in the price book. Mirrored by unitKey in editor/cabinetlist.js."""
    made = made or {}; w = half_up(w)
    out = f'{name} {w}' + (f'x{half_up(made["height"])}' if made.get('height') and made['height'] != dict(wall_unit=720, wall_filler=720, tall_unit=HIGH, side_panel=HIGH, tall_oven=HIGH).get(name) else '')
    usual = 0 if made.get('with') in cabinets.INSIDE else 3 if name == 'drawer_unit' else 2 if w > 500 else 1
    if made.get('fronts', usual) != usual: out += f' {cabinets.SPLIT[name]} {made["fronts"]}'
    if made.get('drawers'): out += f' over {made["drawers"]}'
    if made.get('niche'): out += f' niche {half_up(made["niche"])}'
    if made.get('with'): out += f' {made["with"]}'
    return 'unit:' + out + (f' {half_up(deep)} deep' if half_up(deep) != 600 else '')


def closes(above, last, wide):
    """How high the wall cabinet at that end of a run is when it is carried on into the corner, or 0."""
    if not above or last and sum(u[1] for u in above) <= wide - 1: return 0
    u = above[-1 if last else 0]
    return (u[2] if len(u) > 2 else {}).get('height', 720) if u[0] in ('wall_unit', 'wall_filler') and (u[2] if len(u) > 2 else {}).get('with') != 'open_shelves' else 0


def spans(parts, use):
    """[start, end] of what lies side by side, of the parts whose name is of use."""
    out = []
    for name, a, b in parts:
        if not use(name) or b - a < .1: continue
        if out and abs(out[-1][1] - a) < .1: out[-1][1] = b
        else: out.append([a, b])
    return out


def run(i, home, palette=None):
    """One item with a list of units: views (left, main, right), each with its cabinets, and the lengths of what is made in one piece."""
    o, finish, joined = i.opts, look(i.opts), cabinets.joined(i.opts)
    sizes = {n: (models.read(i.files[n])['size'] if n in i.files else models.read(models.find(n, home))['size']) for q in (o, *(o.get(k, {}) for k in ('left', 'right', 'island'))) for u in (q.get('units') or []) + (q.get('above') or []) if (n := u[0]) and n not in cabinets.BOARDS}
    legs = {q['side']: q for q in (cabinets.legs(i.w, i.l, o) if joined else [dict(side='main', units=o['units'], w=i.w, l=i.l, tall=i.l, x=0, z=0, turn=0)])}
    D = legs['main']['l']; hue = lambda k: (o.get('fronts') or {}).get(k) or (palette or {}).get('stone' if k in ('worktop', 'splashback') else 'char') or COLOUR['stone' if k in ('worktop', 'splashback') else 'char']
    splash_hue = hue('splashback' if 'splashback' in (o.get('fronts') or {}) else 'worktop')

    def own(name, made):
        deep = cabinets.DRAWN.get(name) if made is not None or (finish and name in cabinets.DRAWN) else None
        deep = deep or (600 if made and made.get('height') else 699 if name == 'fridge' and made and made.get('with') else sizes[name][2])
        return min(600, deep) if joined else deep
    most = 600 if joined else max((own(u[0], u[2] if len(u) > 2 else None) for u in o['units'] if u[0]), default=600)
    lift, views, lengths = o.get('above_floor') or 0, [], []
    W = 350 * D / most
    island = cabinets.island(i.l, o) if 'island' in o else None      # (how thick its ends are, the overhang, how deep the cabinets at its back are, and at the front)
    order = [s for s in ('left', 'main', 'right', 'back') if s in legs]
    corner = {s: cabinets.corner(o, s) for s in order if s in ('left', 'right')}     # along the main run, along the side
    above = lambda s: (o if s == 'main' else o.get(s, {})).get('above') or []
    shut = {s: (closes(above('main'), s == 'right', legs['main']['w']), closes(above(s), s == 'left', legs[s]['w'])) for s in corner}
    for side in order:
        q = legs[side]
        before = corner['left'][0] if side == 'main' and 'left' in corner else corner['right'][1] if side == 'right' else 0
        after = corner['right'][0] if side == 'main' and 'right' in corner else corner['left'][1] if side == 'left' else 0
        v = NS(side=side, title=(ISLAND if island else VIEWS)[side] if joined else '', wide=before + q['w'] + after, start=before, end=before + q['w'], units=[], cuts=[], tops=[], over=[0, 0], free=0, deep=q['l'], corners=[], pair=[], boards=[], points=[], hood=None, bar=0)
        for row in ('base', 'above'):
            x = before
            for u in q['units'] if row == 'base' else above(side):
                name, w, made = u[0], u[1], (u[2] if len(u) > 2 else {})
                x += w
                if not name: continue
                y = cabinets.WALL if row == 'above' else 0
                h = made.get('height') or (720 if name in ('wall_unit', 'wall_filler') else HIGH if name in ('tall_unit', 'side_panel') else CARCASE if name in ('base_unit', 'drawer_unit', 'filler', 'oven_unit', 'sink_unit') else sizes[name][1])
                body = min(h, sizes[name][1]) if name in cabinets.TOWERS else h
                front = faces(name, w, body, made, finish)
                if name in cabinets.TOWERS and h > body + 1: front += [[k, a, b, c + body, d + body, *more] for k, a, b, c, d, *more in faces('cupboard', w, h - body, {}, finish)]
                deep = own(name, made if len(u) > 2 else None) * (q['tall'] if name in cabinets.TALL else D if row == 'above' else q['l']) / most
                tall = name in cabinets.TALL
                v.units.append(NS(kind='P' if name in cabinets.BOARDS else 'T' if tall and (name != 'fridge' or made.get('height')) or name not in NAMES and h > 1500 else 'A' if name in FREE or name not in NAMES else 'W' if row == 'above' else 'B', name=name, side=side, x=x - w, y=y, w=w, h=h, deep=deep, made=made, faces=front, along=0,
                                  colour='' if name not in NAMES or name in FREE and not made.get('height') else hue('wall' if row == 'above' else 'tall' if tall else 'base'), key=key(name, w, made, q['tall'] if tall else D if row == 'above' else q['l'])))
        views.append(v)
    by = {v.side: v for v in views}
    for s, (Cx, C) in corner.items():
        S, side, main = legs[s]['l'], by[s], by['main']; m, n = shut[s]; h = min(m, n) if m and n else m or n
        at = lambda v, a, b: (a, b) if (v is main) == (s == 'left') else (v.wide - b, v.wide - a)      # from the corner, as x in that view
        bare, low = bool(finish and finish['bare']), (finish['plinth'] if finish else 100) + 5
        def add(name, y, high, deep, made, parts, k):
            unit = NS(kind='W' if name == 'corner_wall' else 'B', name=name, side=s, x=0, y=y, w=Cx, h=high, deep=deep, made=made, faces=[], colour=hue('wall' if name == 'corner_wall' else 'base'), key=k, along=C)
            for v, a, b, c, d, doors in parts:
                p, r = at(v, a, b); count = (2 if b - a > 500 else 1) if name == 'corner_wall' else 1
                v.corners.append(NS(unit=unit, x=p, y=y, w=r - p, h=high, faces=leaves(r - p, high, count, c, d, 'top' if doors and name == 'corner_base' else 'bottom' if doors else '', bare, 'door' if doors else 'board')))
            return unit
        base = add('corner_base', 0, CARCASE, S, {}, [(main, S, Cx, low, 865, Cx - S >= 200), (side, D, C, low, 865, C - D >= 200)], f'unit:corner_base {half_up(Cx)}x{half_up(C)}')
        wall = add('corner_wall', cabinets.WALL, h, W, dict(height=h), [(main, W, Cx, 0, h, 1), (side, W, C, 0, h, 1)] if m and n else [(main, 0, Cx, 0, h, 1)] if m else [(side, 0, C, 0, h, 1)],
                   f'unit:corner_wall {half_up(Cx)}x{half_up(C)} {half_up(h)} high' if m and n else f'unit:corner_wall {half_up(Cx if m else C)} {half_up(h)} high') if h else None
        if wall and not (m and n): wall.w, wall.along = (Cx if m else C), 0
        side.pair = [base] + ([wall] if wall else [])
        main.cuts.append((*at(main, 0, S), 0, TOP)); side.cuts.append((*at(side, 0, D), 0, TOP))      # the cabinets of the other wall, cut through
        if n and m: main.cuts.append((*at(main, 0, W), cabinets.WALL, cabinets.WALL + h)); side.cuts.append((*at(side, 0, W), cabinets.WALL, cabinets.WALL + h))
        elif n: main.cuts.append((*at(main, 0, W), cabinets.WALL, cabinets.WALL + h))
        elif m: side.cuts.append((*at(side, 0, W), cabinets.WALL, cabinets.WALL + h))
        free = o[s].get('overhang', 0); side.free = free
        if free: main.over[0 if s == 'left' else 1] = free; lengths.append(NS(what='Back panel', side=s, long=C + legs[s]['w'], size=f'{CARCASE} high', colour=hue('base'), key=None))
    if island: around_island(o['island'], island, i, views, lengths, hue)
    listed = [u for v in views for u in (v.units + v.pair if v.side == 'left' else v.pair + v.units if v.side == 'right' else v.units + v.pair)]      # as you walk along them
    for v in [] if island else views:
        on = [(u.name, u.x, u.x + u.w) for u in v.units if u.y == 0]
        first, last = [('corner', 0, v.start)] if v.start else [], [('corner', v.end, v.wide)] if v.end < v.wide - .1 else []
        for a, b in spans([*first, *on, *last], lambda n: n in WORK):
            v.tops.append((a - (v.over[0] if a < .1 else 0), b + (v.over[1] if b > v.wide - .1 else 0)))
            if v.side == 'left': b = min(b, v.wide - D)     # the corner itself belongs to the back wall
            if v.side == 'right': a = max(a, D)
            c, d = a - (v.over[0] if a < .1 and v.side == 'main' else 0), b + (v.over[1] if b > v.wide - .1 and v.side == 'main' else 0)
            if d - c > .1:
                deep = v.deep + v.free; lengths.append(NS(what='Worktop', side=v.side, long=d - c, size=f'{half_up(deep)} deep, 30 thick', colour=hue('worktop'), key=f'unit:worktop {half_up(deep)} deep'))
        v.splash = spans([*first, *on, *last], lambda n: n not in cabinets.TALL) if o.get('splashback') and not v.free else []
        for a, b in v.splash: lengths.append(NS(what='Splashback', side=v.side, long=b - a, size=f'{o["splashback"]:g} high', colour=splash_hue, key=f'unit:splashback {half_up(o["splashback"])} high'))
    kick = finish['plinth'] if finish else 100
    plinth = sum(u.w for v in views for u in v.units if u.y == 0 and u.name in ('tall_unit', 'tall_oven', *WORK) and u.name != 'washing_machine') + sum(max(0, Cx - legs[s]['l']) + max(0, C - D) for s, (Cx, C) in corner.items())
    if plinth: lengths.append(NS(what='Plinth', side='', long=plinth, size=f'{kick:g} high', colour=(o.get('fronts') or {}).get('plinth') or '#1b1b1c', key=None))
    if finish and finish['top']:
        long = sum(u.w for v in views for u in v.units if u.name in ('wall_unit', 'wall_filler', 'tall_unit', 'side_panel', 'tall_oven') or u.name == 'fridge' and u.made.get('height')) + sum(c.w for v in views for c in v.corners if c.unit.name == 'corner_wall')
        if long: lengths.append(NS(what='Board above', side='', long=long, size=f'{finish["top"]:g} high', colour=hue('wall'), key=None))
    if o.get('under_lights'):
        long = sum(u.w for v in views for u in v.units if u.name == 'wall_unit') + sum(c.w for v in views for c in v.corners if c.unit.name == 'corner_wall')
        if long: lengths.append(NS(what='Strip light', side='', long=long, size='under the wall cabinets', colour='', key=None))
    return NS(item=i, views=views, units=listed, lengths=lengths, joined=joined, island=bool(island), titles=ISLAND if island else VIEWS, lift=lift, finish=finish, colour=hue, worktop=hue('worktop'), wall_deep=W)


def around_island(q, sizes, i, views, lengths, hue):
    """What an island has besides its cabinets: the worktop over all of it, closed ends, and a panel at the back. A view's boards are
    [x0, x1, whether it is worktop, how high]. bar: the top of a raised bar."""
    end, over, back, deep = sizes; long = i.w - 2 * end; fall = q.get('ends') == 'waterfall'; bar = q.get('bar') or 0; step, wide = cabinets.raised(i.l, i.opts) or (0, 0)
    if not back:
        views.append(NS(side='back', title=ISLAND['back'], wide=long, start=0, end=long, units=[], cuts=[], tops=[], over=[0, 0], free=over, deep=0, corners=[], pair=[], boards=[[0, long, False, CARCASE]], points=[], hood=None, bar=0))
        lengths.append(NS(what='Back panel', side='', long=long, size=f'{CARCASE} high', colour=hue('base'), key=None))
    for v in views:
        v.over, v.splash = [end, end], []
        high = bar - 30 if bar and fall and v.side == 'back' else CARCASE      # at the back its ends go up to the bar
        v.bar, v.tops = bar, [(-end, long + end) if high == CARCASE else (0, long)]
        if end: v.boards += [[-end, 0, fall, high], [long, long + end, fall, high]]
    lengths.append(NS(what='Worktop', side='', long=i.w, size=f'{half_up(i.l - step)} deep, 30 thick', colour=hue('worktop'), key=f'unit:worktop {half_up(i.l - step)} deep'))
    if bar:
        lengths.append(NS(what='Raised bar', side='', long=i.w, size=f'{half_up(wide)} deep, 30 thick', colour=hue('worktop'), key=f'unit:worktop {half_up(wide)} deep'))
        lengths.append(NS(what='Panel under the bar', side='', long=i.w, size=f'{bar - TOP - 30:g} high, {cabinets.UPSTAND} thick', colour=hue('base'), key=None))
    if hood := cabinets.island_hood(i.w, i.l, i.opts):
        x, _, w, l = hood; high = q.get('top', 2600) - cabinets.HOOD
        unit = NS(kind='A', name='island_hood', side='main', x=0, y=cabinets.HOOD, w=w, h=high, deep=l, made={}, along=0, faces=[['appliance', 0, w, 0, 60, ''], ['appliance', w / 2 - 150, w / 2 + 150, 60, high, '']], colour='', key=key('island_hood', w))
        for v in views: v.hood = NS(unit=unit, x=v.wide / 2 + (x if v.side == 'main' else -x) - w / 2, w=w)
        next(v for v in views if v.side == 'main').pair = [unit]
    if fall: lengths.extend(NS(what=f'{what}, down to the floor', side='', long=long, size=f'{half_up(d)} deep, 30 thick', colour=hue('worktop'), key=f'unit:worktop {half_up(d)} deep') for what, long, d in (('Worktop', CARCASE, i.l - step), *([('Raised bar', bar - 30, step)] if bar else [])) for _ in range(2))
    elif end: lengths.extend(NS(what='End panel', side='', long=deep + (back or 20), size=f'{CARCASE} high, {end} thick', colour=hue('base'), key=None) for _ in range(2))


def runs(m):
    """Every run of units in the plan, floor by floor. The marks go on from one kitchen to the next, so that each is used once."""
    count, out = dict.fromkeys('BWTPA', 0), []
    for f in m.floors:
        for i in f.items:
            if not i.opts.get('units') or i.model: continue
            r = run(i, m.path.parent, f.palette)
            room = next((q for q in f.rooms if q.U.covers(Point(i.x, i.d))), None)
            r.floor, r.room, r.ceiling = f.title if len(m.floors) > 1 else '', room.name if room else '', room.heights[0] if room and room.heights[0] == room.heights[1] else None
            r.name = (room.name + ' · ' if room and room.name.lower() != i.type else '') + i.type.capitalize() + (' island' if r.island else '') + (' (suggested)' if i.added else '')
            if r.island and not r.views[0].hood: r.ceiling = None      # it is far below it
            for u in r.units: count[u.kind] += 1; u.mark = f'{u.kind}{count[u.kind]}'
            r.inside = room; out.append(r)
        points(f, [r for r in out if r.item in f.items])
    n = 0
    for r in out:
        for v in r.views:
            v.points.sort(key=lambda p: (p.x, p.y))
            for p in v.points: n += 1; p.mark = str(n)
    return out


def spot(r, x, d):
    """Where a point of the plan is on the walls of a run: [(how far from the wall, how far past the end of the cabinets, view, x in that
    view, the way there along the wall), ...]."""
    i = r.item; p = rotate(Point(x, d), -i.angle, (i.x, i.d)); u, w = p.x - i.x, p.y - i.d
    c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[i.turn % 4]; x, z = u * c - w * s, u * s + w * c
    by, out = {v.side: v for v in r.views}, []
    if r.island:                                           # nothing but the cabinets themselves: the front ones, or what is behind them
        if abs(z) > i.l / 2 or abs(x) > i.w / 2: return []
        v = by['main'] if z >= i.l / 2 - by['main'].deep else by['back']
        return [(0, 0, v, v.wide / 2 + (x if v.side == 'main' else -x), None)]
    for q in cabinets.legs(i.w, i.l, i.opts) if r.joined else [dict(side='main', w=i.w, l=i.l, x=0, z=0, turn=0)]:
        a = q['turn'] * math.pi / 2; e, g = x - q['x'], z - q['z']; v = by[q['side']]
        along, far = e * math.cos(a) - g * math.sin(a) + q['w'] / 2 + v.start, e * math.sin(a) + g * math.cos(a) + q['l'] / 2
        first, last = -v.over[0], v.wide + v.over[1]
        if first <= along <= last:
            if -100 <= far <= q['l']: out.append((abs(far), 0, v, along, None))
        elif abs(far) <= 100 and (past := max(first - along, along - last)) <= PAST and not v.free:      # further along the same wall
            way = []
            for t in (max(first, min(last, along)), along):      # just in front of the wall, back on the plan
                X, Z = t - v.start - q['w'] / 2, 60 - q['l'] / 2; e, g = q['x'] + X * math.cos(a) + Z * math.sin(a), q['z'] - X * math.sin(a) + Z * math.cos(a)
                way.append(rotate(Point(i.x + e * c + g * s, i.d - e * s + g * c), i.angle, (i.x, i.d)))
            out.append((abs(far), past, v, along, LineString(way)))
    return out


def points(f, runs):
    """Give every socket and water point with a height to the wall it is on. One in the next room, or behind a corner, belongs to nothing here."""
    for o in f.services:
        if 'height' not in o: continue
        at = Point(o['at']); rooms = [q for q in f.rooms if q.U.covers(at)]
        near = [(*q, r) for r in runs if not rooms or r.inside is None or r.inside in rooms for q in spot(r, *o['at']) if q[4] is None or r.inside and r.inside.U.covers(q[4])]
        if near:
            _, _, v, x, *_ = min(near, key=lambda q: (round(q[0]), q[1]))
            v.points.append(NS(type=o['type'], x=x, y=o['height'], count=int(o.get('count', 1)), amps=o.get('amps'), label=' · '.join(filter(None, [o.get('label', ''), 'Lights ' + ', '.join(o['lights']) if 'lights' in o else '']))))


def prices(i, home, palette=None):
    """[key, quantity] for the estimate: cabinets by the piece, worktops and splashbacks by the metre."""
    r = run(i, home, palette)
    return [[u.key, 1] for u in r.units] + [[q.key, half_up(q.long / 10) / 100] for q in r.lengths if q.key]

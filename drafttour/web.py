"""Write the web tour: the shared viewer plus this project's data."""
import base64
import hashlib
import io
import html
import json
import re
from pathlib import Path
from PIL import ImageDraw, ImageOps
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union
from . import brand, ceilings, curtains, curves, floorlevels, ids, languages, lifts, lightfiles, model, models, niches, openings, outside, photofinish, pools, railings, shopfront, skirting, stairs, symbols, tilings, wall_finishes, walllights
from .model import LIGHT_DEFAULTS, ft_in, polys, shape_of
from .symbols import svg

VIEWER = Path(__file__).parent / 'viewer'
FONT = VIEWER.parent / 'vendor/instrument-sans'


def daylight():
    return 'const lightDefaults=' + json.dumps(LIGHT_DEFAULTS) + ';\n' + (VIEWER / 'daylight.js').read_text(encoding='utf-8') + '\n' + (VIEWER / 'realism.js').read_text(encoding='utf-8') + '\n' + (VIEWER / 'optics.js').read_text(encoding='utf-8') + '\n' + (VIEWER / 'nature.js').read_text(encoding='utf-8') + '\n' + (VIEWER / 'interiors.js').read_text(encoding='utf-8')


def three_script():
    return (VIEWER.parent / 'vendor/three.min.js').read_text(encoding='utf-8') + '\n' + (VIEWER / 'renderer.js').read_text(encoding='utf-8')


def viewer_scripts():
    files = ('scene.js', 'finishes.js', 'things.js', 'doors.js', 'mobile.js', 'vr.js', 'quality.js', 'mirrors.js', 'sight.js', 'reflections.js', 'person.js', 'plants.js', 'outside.js', 'app.js', 'review.js')
    return {'three.min.js': three_script(), 'languages.js': languages.script('tour'), 'daylight.js': daylight(),
            **{f: (VIEWER / f).read_text(encoding='utf-8') for f in files}}


def says(text, **put):
    """A sentence of the page that the tour can say in another language. What goes into it: a text, or a list of names and of [sentence, what goes into it]."""
    plain = lambda v: ', '.join(q if isinstance(q, str) else q[0].format(**{k: plain(w) for k, w in q[1].items()}) for q in v) if isinstance(v, list) else str(v)
    return f'<span data-say="{html.escape(text)}" data-put="{html.escape(json.dumps(put, ensure_ascii=False))}">{html.escape(text.format(**{k: plain(v) for k, v in put.items()}))}</span>'


def fonts():
    """The font of a tour as styles with the font inside, so that opening a tour asks no other website for anything."""
    face = lambda file, letters: ('@font-face{font-family:"Instrument Sans";font-weight:400 700;font-display:swap;src:url(data:font/woff2;base64,'
                                  + base64.b64encode((FONT / file).read_bytes()).decode() + f') format("woff2");unicode-range:{letters}}}')
    return face('latin-ext.woff2', 'U+100-2BA,U+2BD-2C5,U+2C7-2CC,U+2CE-2D7,U+2DD-2FF,U+304,U+308,U+329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF') \
        + face('latin.woff2', 'U+0-FF,U+131,U+152-153,U+2BB-2BC,U+2C6,U+2DA,U+2DC,U+304,U+308,U+329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD')


def template():
    """The viewer's page with its font inside."""
    page = (VIEWER / 'index.html').read_text(encoding='utf-8')
    assert '/* fonts */' in page
    return page.replace('/* fonts */', fonts())


def whole(m):
    """Everything the page needs: what the floors share, then each floor."""
    e = [f.extent for f in m.floors]
    around = {'outside': m.outside.data} if getattr(m, 'outside', None) else {}      # only in plans that have it, so that other pages stay as they are
    if m.environment: around["environment"] = m.environment
    return dict(**around, name=m.name, accent=m.accent, sun=m.sun, lighting=m.lighting, tour=m.tour, start=m.start, X=max(f.width for f in m.floors), Y=max(f.depth for f in m.floors),
                extent=[min(q[0] for q in e), min(q[1] for q in e), max(q[2] for q in e), max(q[3] for q in e)], floors=[data(f, m.floors) for f in m.floors])


def ground(kinds=None):
    """The photo textures of the ground by kind, as outsideLook in viewer/outside.js takes them. They lie in viewer/ground, where tools/ground.py made them."""
    folder = VIEWER / 'ground'
    picture = lambda file: 'data:image/webp;base64,' + base64.b64encode(file.read_bytes()).decode()
    return {kind: dict(size=q['size'], gain=q['gain'], map=picture(folder / f'{kind}.webp'), **({'bumps': picture(file)} if (file := folder / f'{kind}-bumps.webp').exists() else {}))
            for kind, q in json.loads((folder / 'ground.json').read_text(encoding='utf-8')).items() if kinds is None or kind in kinds}


def grounds(outside):
    """The kinds of ground that a garden shows, and the plants when they are realistic and there are any: only their pictures go into its tour."""
    hedge = (outside['fence'] or {}).get('type') == 'hedge'; lush = outside.get('planting') == 'realistic' and (hedge or outside['plants'] or outside.get('flowers') or outside.get('beyond'))
    return {outside['ground']['type'], *(q['type'] for q in outside['areas']), *(['gravel'] if any(q.get('over') for q in outside['pools']) else []), *(['paving'] if outside['pools'] or outside.get('levels') or outside.get('low_walls') else []), *(['gravel'] if (outside['roof'] or {}).get('type') == 'flat' else []),
            *(['plants', 'bark', *(['hedge'] if hedge else [])] if lush else [])}


def data(m, floors=()):
    """One floor."""
    pose = lambda o: o.pose.data() if o.pose else None
    holes = [q.hole for q in m.below] + [r.hole for r in m.over]
    ring = lambda g: [[round(x, 1), round(d, 1)] for x, d in g.exterior.coords[:-1]]

    def laid(r):
        """Its own floor by the height it lies at, open where stairs or a high room below are. Nothing where it is level and whole."""
        if not (r.finish or r.tile) or not (holes or m.uneven): return {}
        own, gone = unary_union([Polygon(q) for q in r.polys]), unary_union(holes)
        cut = own.intersection(gone).area > 1
        return dict(laid=[dict(h=h, polys=polys(g)) for h, g in floorlevels.split(m, own.difference(gone) if cut else own)]) if cut or m.uneven else {}

    def steps(st):
        return dict(flights=[vars(f) for f in st.flights], landings=[vars(g) for g in st.landings], rails=st.rails, line=st.line, foot=st.foot, head=st.head,
                    rise=st.rise, width=st.width, at=st.at, hole=ring(st.hole), symbol=stairs.symbol(st), **({'inside': 1} if st.inside else {}), **({'color': st.color} if st.color else {}), **({'spiral': st.spiral} if st.spiral else {}), **({'winders': [vars(g) for g in st.winders]} if st.winders else {}))

    def slab():                                            # between this floor and the one below. Where that floor is larger it is a flat roof
        if not m.below and not m.level: return None
        low, gone = floors[m.level - 1].shell, unary_union(holes + [r.region.buffer(2) for r in floors[m.level - 1].tall if r.room.heights[1] > floors[m.level - 1].ceiling and r.region.intersection(m.shell).area < 1e4] + floors[m.level - 1].skies)
        if getattr(floors[0], 'outside', None) and floors[0].outside.data['roof'] and outside.roofed(floors[0].garden, len(floors)) < m.level: gone = unary_union([unary_union([gone, *(f.shell for f in floors[:m.level])]).difference(m.shell), *holes])      # the roof lies there
        return dict(drop=m.drop, polys=polys(m.shell.union(low).difference(gone)), over=polys(m.shell.difference(unary_union([low, *holes]))))

    def window(w):
        return dict(pose=pose(w), at=w.at, z0=w.sill, z1=w.head, glazed=w.glazed, v=w.v, **({'hatch': 1} if w.hatch else {}), **({'wall': w.corner[1]} if w.corner else {}), **({'arch': w.arch} if w.arch else {}), **({'form': w.form} if w.form else {}), **({'design': w.design | dict(moves=[[[round(q, 1) for q in p] for p in l] for l in openings.lines(w)[1]])} if w.design else {}))

    def raised(o):                                         # only where the floor has a level of its own
        return {'lift': floorlevels.lift(m, o)[0]} if m.uneven and floorlevels.lift(m, o)[0] else {}

    def item(i):
        _, outline, detail = symbols.drawn(i)
        watts = models.entry(i.model).get('lampWatts')
        return dict(**({'lampWatts': watts} if watts else {}), type=i.type, x=i.x, d=i.d, w=i.w, l=i.l, turn=i.turn, angle=i.angle, added=i.added, svg=svg(outline), detail=svg(detail), **({'model': i.model} if i.model else {}), **{k: v for k, v in i.opts.items() if k != 'finishes'}, **({'cloth': photofinish.cloth(i.opts)} if 'finishes' in i.opts else {}), **raised(i))

    def hung(i):                                           # a picture goes in front of the panels of its wall
        q, foot = item(i), models.entry(i.model).get('hangs')
        if i.type == 'wall_light' or isinstance(foot, (int, float)):
            far, x, y = wall_finishes.in_front(dict(above_floor=foot or walllights.USUAL['above_floor']) | q, finished)
            if far: q |= dict(x=round(i.x + x * far, 1), d=round(i.d + y * far, 1))
        return q
    special = {}                                           # only in plans that have them, so that other plans keep their light
    if m.low_walls:
        special.update(fullWalls=polys(m.full_walls), lowWalls=[dict(height=h, polys=polys(g)) for g, h in m.low_walls])
    if m.railings: special['railings'] = [dict(type=r.type, height=r.height, path=r.path, **({'base': b} if m.uneven and (b := floorlevels.under(m, r.path)) else {})) for r in m.railings]
    if m.uneven: special |= floorlevels.data(m)
    if m.tall: special |= dict(tops=[dict(polys=polys(s), plane=p, **({'bend': p.bend} if getattr(p, 'bend', None) else {})) for s, p in m.tops], caps=[dict(polys=polys(s), plane=p) for s, p in m.caps], rises=m.rises)
    if m.sky_data: special |= dict(skyholes=m.sky_data, rises=m.rises)
    if ceilings.dips(m, m.shell) is not None:
        special['under'] = [dict(polys=polys(s), plane=[round(p[0], 2), round(p[1], 7), round(p[2], 7)]) for s, p in m.under]      # the walls end there
        special['wallTops'] = [dict(polys=polys(s), plane=[round(p[0], 2), round(p[1], 7), round(p[2], 7)]) for s, p in ceilings.wall_tops(m)]
    if m.curtains: special['curtains'] = [dict(pose=c.data() if c else None, **q, lines=[[[round(x), round(d)] for x, d in l] for l in curtains.lines(q, c)]) for q, c in m.curtains]
    if m.curved: special['curves'] = [c.data() for c, _ in m.curved]
    if m.lifts: special['lifts'] = [lifts.data(l) for l in m.lifts]
    if m.opens: special['open'] = [dict(polys=polys(r.hole), rise=m.height, top=r.top) for r in m.opens]
    if m.doors_open: special['doorsOpen'] = True
    if m.niches: special['niches'] = niches.data(m)
    if finished := wall_finishes.data(m.wall_finishes + [q.lining for q in m.niches if q.lining]): special['wallFinishes'] = finished
    if m.lights_used: special['lightFiles'] = lightfiles.data(m.light_files, m.lights_used)
    if skirts := skirting.data(m): special['skirting'] = skirts
    special |= shopfront.data(m)
    return dict(
        **special,
        title=m.title, level=m.level, y=m.elevation, floor=polys(m.shell.difference(unary_union(holes + [g for _, g in m.uneven]))), roof=polys(m.shell.difference(unary_union([q.hole for q in m.stairs] + [r.region for r in m.tall] + [r.hole for r in m.opens] + m.skies + m.pierced + (ceilings.lower(m) if 'under' in special else [])))),
        stairs=[steps(q) for q in m.stairs], voids=m.voids, slab=slab(), leans=[ring(LineString([q[:2], q[2:]]).buffer(t / 2 + 20, cap_style='square')) for q, t in m.slants],
        X=m.width, Y=m.depth, extent=m.extent, ceil=m.ceiling, doorH=m.door_height, outline=m.outline,
        bands=[dict(z0=a, z1=b, polys=p) for a, b, p in m.bands], plan=polys(m.wall_cut), columns=m.columns,
        windows=[window(w) for w in m.windows], hoods=[vars(h) for h in m.hoods],
        doors=[dict(pose=pose(d), hole=d.hole, v=d.v, frame=d.frame, leaves=d.leaves, double=d.double, at=d.at, fold=d.fold, **(dict(slide=d.slide, arrow=d.arrow, rail=d.rail) if d.slide else {}), **({'lift': d.lift.id} if d.lift else {}), **({'screen': 1} if d.screen else {}), **({'height': d.tall} if d.tall else {}), **({'look': d.look} if d.look else {}), **({'relief': d.relief} if getattr(d, 'relief', None) else {}), **({'parts': d.parts} if getattr(d, 'parts', None) else {}), **photofinish.door(d), **({'trim': d.trim} if d.trim else {}), **({'arch': d.arch} if d.arch else {}), **({'base': d.base} if d.base else {})) for d in m.doors],
        partitions=[dict(pose=pose(p), line=p.line, v=p.v, segs=p.segs, gaps=p.gaps, thick=p.thickness, **({'shown': p.shown} if p.doors else {}), **({'base': b} if m.uneven and (b := floorlevels.under(m, [p.pose.out(*p.line[:2]), p.pose.out(*p.line[2:])] if p.pose else [p.line[:2], p.line[2:]])) else {})) for p in m.partitions],
        items=[hung(i) for i in m.items], fittings=m.fittings, solid=m.walls + [w.at for w in m.windows if not w.pose] + [[x - w / 2, d - l / 2, x + w / 2, d + l / 2] for x, d, w, l in m.columns],
        dims=[([round(v, 1) for p in q.free for v in p] if q.free else [q.line, q.a, q.line, q.b] if q.v else [q.a, q.line, q.b, q.line]) + [f'{q.mm}{q.suffix}', ft_in(q.mm), int(q.tour_only)] for q in m.dims],
        palette=m.palette, finishes={k: tilings.laid(s) for k, s in m.finishes.items()}, sun=m.sun,
        rooms=[dict(name=r.name, rects=r.rects, poly=r.polys[0] if r.free_form else None, size=r.size, box=r.box, area=r.area, tile=r.tile, pin=r.pin, spot=r.stand, look=r.look, short=r.short, bright=r.brightness, **(dict(finish=tilings.laid(r.finish)) if r.finish else {}), **laid(r)) for r in m.rooms],
        grid=dict(cell=100, nx=m.nx, ny=m.ny, runs=m.runs))


LIGHTS = dict(downlight='downlight', pendant='pendant light', track='track light', cove='cove light', panel='light panel', aircon='air conditioner', led_ceiling='LED ceiling')   # what a comment calls them


def hung(f, o):
    """Where a light, or something else under the ceiling, stands on the plan, and from which height to which."""
    t, top = f['type'], f.get('top', o.ceiling)
    if len(f.get('at', ())) == 4: shape = box(*f['at'])
    elif 'line' in f: shape = LineString([f['line'][:2], f['line'][2:]]).buffer(max(60, f.get('width', 0) / 2), cap_style='flat')
    else:
        (x, d), long, wide = f['at'], *dict(pendant=(f.get('length', 1200) / 2, 150), aircon=(400, 400)).get(t, (80, 80))
        shape = box(x - wide, d - long, x + wide, d + long) if f.get('v') else box(x - long, d - wide, x + long, d + wide)
    thick = f.get('depth', f.get('width', 0)) if t in model.EXPOSED else dict(track=170, aircon=210).get(t, 0)
    return shape, f.get('height', 1950) - 100 if t == 'pendant' else top - f.get('drop', 0) - thick - 100, top + 60


def things(m):
    """What a client can point at on each floor of the review page: its id, what it is, the middle of it and where it stands. Not a
    dimension, a socket or cladding, which the tour does not show, nor the finish of a wall: that is a comment about the wall. The
    normal tour has none of this. Of two objects with one id the first counts, as everywhere."""
    seen, out = set(), []
    for f in m.floors:
        out.append([])
        for kind, i, name, o in f.named:
            if name in seen: continue
            seen.add(name)
            if kind in ('hoods', 'canopies', 'signs', 'niches', 'cladding', 'wall_finishes', 'services', 'dimensions', 'labels'): continue
            thing = dict(id=name, kind=kind, i=i, at=ids.middle(kind, o))
            if kind == 'items': shape, thing['name'] = f.items[i].area, models.entry(f.items[i].model).get('name') or f.items[i].type.replace('_', ' ')
            elif kind == 'rooms': shape = []
            elif kind in ('stairs', 'lifts'): shape = box(*o['at'])
            elif kind == 'columns':
                x, d, w, l = f.columns[i]
                shape = box(x - w / 2, d - l / 2, x + w / 2, d + l / 2)
            elif kind == 'railings':
                t, way = o.get('type', 'glass'), o.get('path') or [o['line'][:2], o['line'][2:]]
                shape = [LineString(q).buffer(railings.WIDTH[t] / 2, cap_style='flat') for q in zip(way, way[1:])]
                thing.update(z0=0, z1=o.get('height', railings.HEIGHT), **({'glass': True} if 'glass' in t else {}))
            elif kind == 'fittings':
                shape, thing['z0'], thing['z1'] = hung(f.fittings[i], f)
                thing['name'] = LIGHTS.get(o['type']) or model.EXPOSED[o['type']][0].lower()
            elif kind == 'walls':
                path = curves.Curve(o).points if 'bow' in o else o.get('path', ())
                shape = [LineString(q).buffer(o.get('thickness', 100) / 2, cap_style='square') for q in zip(path, path[1:])] or box(*o['at'])
            elif kind == 'partitions': shape = LineString([o['line'][:2], o['line'][2:]]).buffer(max(50, o.get('thickness', 0)) / 2, cap_style='flat')
            elif kind == 'ceiling_openings':
                shape = next(q.hole for q in f.ceiling_holes if q.name == f'ceiling opening {i + 1}'); thing.update(z0=f.ceiling - 100, z1=f.ceiling + 300)
            else:
                q = (f.doors if kind == 'doors' else f.windows)[i]
                shape = q.pose.poly(q.at) if q.pose else box(*q.at)
                thing.update(z0=q.base if kind == 'doors' else q.sill, z1=q.base + q.high if kind == 'doors' else q.head)
            thing['rings'] = [[[round(x, 1), round(d, 1)] for x, d in q.exterior.coords[:-1]] for q in (shape if isinstance(shape, list) else [shape])]
            out[-1].append(thing)
    drawn, own = m.outside.data['pools'] if m.outside else [], m.garden.get('pools') or []      # those in the ground come first there, then those on a floor
    water = {i: p['water'][0][0] for i, p in zip(sorted(range(len(own)), key=lambda i: 'floor' in own[i]), drawn)}
    for kind in ('pools', 'areas', 'steps', 'low_walls', 'plants', 'lights', 'posts'):              # the garden belongs to the ground floor
        for i, o in enumerate(m.garden.get(kind) or []):
            if 'id' not in o or o['id'] in seen: continue
            seen.add(o['id'])
            thing = dict(id=o['id'], kind=kind, i=i, at=ids.middle(kind, o))
            if kind == 'pools': thing.update(edge=pools.edge(o), rings=[water[i]])
            elif kind in ('steps', 'low_walls'): thing.update(name=ids.NAMES[kind], rings=[o.get('shape') or [[x, d] for x, d in box(*o['at']).exterior.coords[:-1]]])
            elif kind == 'areas':
                thing['rings'] = [o.get('shape') or [[x, d] for x, d in box(*o['at']).exterior.coords[:-1]]]
                thing['name'] = o.get('name') or outside.GROUNDS[o['type']][0].lower()
            elif kind == 'posts':
                (x, d), r = o['at'], o.get('width', outside.POST['width']) / 2; thing.update(name='post', rings=[[[x - r, d - r], [x + r, d - r], [x + r, d + r], [x - r, d + r]]])
            elif kind == 'lights':
                x, d = o['at']; thing.update(name=outside.LIGHTS[o['type']][0].lower(), rings=[[[x - 150, d - 150], [x + 150, d - 150], [x + 150, d + 150], [x - 150, d + 150]]])
            else:                                          # as wide as its leaves, so that a tap on them is on the plant
                (x, d), (name, usual, _) = o['at'], outside.PLANTS[o['type']]
                r = o.get('height', usual) * outside.SPREAD[o['type']]
                thing.update(name=name.lower(), rings=[[[x - r, d - r], [x + r, d - r], [x + r, d + r], [x - r, d + r]]])
            out[o.get('floor', 1) - 1 if kind == 'pools' else 0].append(thing)
    return dict(things=out) if seen else {}


def plain_cloth(pieces):
    """Whether a model has bedding or cushions that the tour shows as linen: see plainCloth in things.js."""
    return any(p.get('dye') in ('linen', 'white') and p.get('map') and not p.get('bump') and not p.get('shade') and not p.get('diffuser') for q in pieces.values() for p in q['prims'])


def write(m, out, light=None, review=False):
    """One page with everything inside it: data, light, the 3D library and the viewer. With review, clients can comment on it."""
    page = template()
    area = m.area.replace('Sqm', 'sq m').replace('Sqft', 'sq ft')
    size = lambda v: f'{v} mm ({ft_in(v)})'
    high = lambda f: dict(ceiling=size(f.ceiling), doors=size(f.door_height))
    h = [says('This model uses a {ceiling} ceiling and {doors} doors.', **high(m))] if len({(f.ceiling, f.door_height) for f in m.floors}) == 1 else \
        [says('This model uses a {list}.', list=[['{ceiling} ceiling and {doors} doors on {floor}', dict(high(f), floor=f.title)] for f in m.floors])]
    other = [['{room} {size}', dict(room=r.name, size=f'{r.heights[0]} mm')] if r.heights[0] == r.heights[1] else ['{room} {low} to {high} mm', dict(room=r.name, low=r.heights[0], high=r.heights[1])] for f in m.floors for r in f.rooms if r.over]
    if other: h.append(says('Other ceilings: {list}.', list=other))
    sky = [r.name for f in m.floors for r in f.rooms if r.sky]
    if sky: h.append(says('Open to the sky: {list}.', list=sky))
    if getattr(m, 'outside', None) and m.outside.data['roof']: h.append(says('The roof reaches {size} above the ground.', size=size(m.outside.data['roof']['top'] + m.outside.data['drop'])))
    notes = [says('Dimension lines show the sizes written on the floor plan. Sizes marked ~ were scaled from its image.'),
             ' '.join((*h, says('Heights, colours, finishes and sunlight are assumed unless the plan gives them.'))), *map(html.escape, m.notes)]
    words = dict(NAME=html.escape(m.name), AREA=says('{area}, to scale from the floor plan', area=area), ACCENT=m.accent, ACCENT_DARK=m.accent_dark,
                 BRAND=brand.header(m), DISCLAIMER=brand.note(m), NOTES='\n'.join(f'<li>{n}</li>' for n in notes))
    for k, v in words.items():
        page = page.replace('{{' + k + '}}', v)
    said = whole(m)
    pieces = models.used(m.floors)
    plan, shown = json.dumps(said, separators=(',', ':')), photofinish.pictures(photofinish.used(said['floors'], said.get('outside')) | ({'woven_linen'} if plain_cloth(pieces) else set()))
    shapes = models.script(pieces)
    plain = {k: re.sub(r'<span data-say="[^"]*" data-put="[^"]*">(.*?)</span>', r'\1', v).replace(' translate="no"', '') for k, v in words.items()} | {'AREA': html.escape(area)}     # as these were before the tour had languages, so that an approval given then still counts
    version = hashlib.sha256(json.dumps([plan, plain, shapes]).encode()).hexdigest()[:12]   # an approval belongs to exactly this plan, with its notes, the firm's name and the models
    code = {'plan-data.js': f'const PLAN={plan};const REVIEW=' + (json.dumps(dict(version=version, **things(m))) if review else 'null') + ';' + (f'const GROUND={json.dumps(ground(grounds(m.outside.data)))};' if getattr(m, 'outside', None) else '')
                            + (f'const PHOTOS={json.dumps(shown)};' if shown else ''),
            'light.js': light if light else 'const LIGHT=null;',
            'models.js': 'const MODELS=' + shapes + ';',
            **viewer_scripts()}
    for name, js in code.items():
        tag = f'<script src="{name}"></script>'
        assert tag in page, name
        page = page.replace(tag, '<script>' + js.replace('</', '<\\/').replace('<!--', '<\\!--') + '</script>')     # a name with <!--<script> would swallow the rest
    out.write_text(page, encoding='utf-8')


def overlay(m, out):
    """Our walls, doors and furniture in red over the client's image, to spot tracing mistakes."""
    r = m.reference
    image = r['image']
    if image.startswith('data:image/'):
        payload = image.split(',', 1)[1]
        if len(payload) > 23_000_000:
            raise ValueError('Embedded drawing exceeds 16 MB')
        file, most = io.BytesIO(base64.b64decode(payload, validate=True)), 16_000_000
    else:
        home = m.path.parent.resolve()
        file, most = (home / image).resolve(), 80_000_000
        if home not in file.parents:
            raise ValueError(f'{image} has to be inside the project folder. Copy it there first')
    with models.open_image(file, most) as source:
        im = ImageOps.exif_transpose(source).convert('RGB')    # a phone photo can be stored on its side
    s = 2 if im.width * im.height <= 16_000_000 else 1         # thin lines need the room on a small image
    im = im.resize((im.width * s, im.height * s))
    g, (ox, oy), k = ImageDraw.Draw(im), r['origin_px'], r['mm_per_px']
    P = lambda x, d: ((ox + x / k) * s, (oy + d / k) * s)
    for rings in polys(m.wall_shape):
        for q in rings:
            g.line([P(*p) for p in q + q[:1]], fill=(255, 30, 60), width=2)
    for x, d, w, l in m.columns:
        g.rectangle([*P(x - w / 2, d - l / 2), *P(x + w / 2, d + l / 2)], outline=(0, 190, 255), width=2)
    for q in [shape_of(w) for w in m.windows] + [i.area for i in m.items if not i.added]:
        g.line([P(*p) for p in q.exterior.coords], fill=(0, 190, 255), width=2)
    for st in m.stairs + m.below:
        for q in stairs.symbol(st):
            g.line([P(*q[:2]), P(*q[2:])], fill=(0, 190, 255), width=2)
    same = lambda x, d: (x, d)
    for p in m.partitions:
        put = p.pose.out if p.pose else same
        g.line([P(*put(*p.line[:2])), P(*put(*p.line[2:]))], fill=(255, 30, 60), width=2)
    for r in m.railings:
        g.line([P(*q) for q in r.path], fill=(255, 30, 60), width=2)
    for o in m.doors:
        put = o.pose.out if o.pose else same
        for f in o.leaves:
            (x, d), (a, b), w = f['h'], f['open'], f['w']
            g.line([P(*put(x, d)), P(*put(x + a * w, d + b * w))], fill=(60, 230, 60), width=3)
    im.save(out)

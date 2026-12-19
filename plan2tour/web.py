"""Write the web tour: the shared viewer plus this project's data."""
import base64
import io
import html
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps
from shapely.geometry import LineString
from shapely.ops import unary_union
from . import models, stairs
from .model import ft_in, polys, shape_of
from .symbols import SYMBOLS, svg

VIEWER = Path(__file__).parent / 'viewer'


def whole(m):
    """Everything the page needs: what the floors share, then each floor."""
    e = [f.extent for f in m.floors]
    return dict(name=m.name, accent=m.accent, sun=m.sun, tour=m.tour, start=m.start, X=max(f.width for f in m.floors), Y=max(f.depth for f in m.floors),
                extent=[min(q[0] for q in e), min(q[1] for q in e), max(q[2] for q in e), max(q[3] for q in e)], floors=[data(f, m.floors) for f in m.floors])


def data(m, floors=()):
    """One floor."""
    pose = lambda o: o.pose.data() if o.pose else None
    ring = lambda g: [[round(x, 1), round(d, 1)] for x, d in g.exterior.coords[:-1]]

    def steps(st):
        return dict(flights=[vars(f) for f in st.flights], landings=[vars(g) for g in st.landings], rails=st.rails, line=st.line, foot=st.foot, head=st.head,
                    rise=st.rise, width=st.width, at=st.at, hole=ring(st.hole), symbol=stairs.symbol(st))

    def slab():                                            # between this floor and the one below. Where that floor is larger it is a flat roof
        if not m.below and not m.level: return None
        low, gone = floors[m.level - 1].shell, unary_union([q.hole for q in m.below])
        return dict(drop=m.drop, polys=polys(m.shell.union(low).difference(gone)), over=polys(m.shell.difference(low)))

    def window(w):
        return dict(pose=pose(w), at=w.at, z0=w.sill, z1=w.head, glazed=w.glazed, v=w.v)

    def item(i):
        _, outline, detail = SYMBOLS[i.type](i.w, i.l, i.opts)
        return dict(type=i.type, x=i.x, d=i.d, w=i.w, l=i.l, turn=i.turn, angle=i.angle, added=i.added, svg=svg(outline), detail=svg(detail), **({'model': i.model} if i.model else {}), **i.opts)
    return dict(
        title=m.title, level=m.level, y=m.elevation, floor=polys(m.shell.difference(unary_union([q.hole for q in m.below]))), roof=polys(m.shell.difference(unary_union([q.hole for q in m.stairs]))),
        stairs=[steps(q) for q in m.stairs], voids=m.voids, slab=slab(), leans=[ring(LineString([q[:2], q[2:]]).buffer(t / 2 + 20, cap_style='square')) for q, t in m.slants],
        X=m.width, Y=m.depth, extent=m.extent, ceil=m.ceiling, doorH=m.door_height, outline=m.outline,
        bands=[dict(z0=a, z1=b, polys=p) for a, b, p in m.bands], plan=polys(m.wall_shape), columns=m.columns,
        windows=[window(w) for w in m.windows], hoods=[vars(h) for h in m.hoods],
        doors=[dict(pose=pose(d), hole=d.hole, v=d.v, frame=d.frame, leaves=d.leaves, double=d.double, **(dict(slide=d.slide, arrow=d.arrow, rail=d.rail) if d.slide else {})) for d in m.doors],
        partitions=[dict(pose=pose(p), line=p.line, v=p.v, segs=p.segs, gaps=p.gaps, thick=p.thickness) for p in m.partitions],
        items=[item(i) for i in m.items], fittings=m.fittings, solid=m.walls + [w.at for w in m.windows if not w.pose] + [[x - w / 2, d - l / 2, x + w / 2, d + l / 2] for x, d, w, l in m.columns],
        dims=[([round(v, 1) for p in q.free for v in p] if q.free else [q.line, q.a, q.line, q.b] if q.v else [q.a, q.line, q.b, q.line]) + [f'{q.mm}{q.suffix}', ft_in(q.mm), int(q.tour_only)] for q in m.dims],
        palette=m.palette, finishes=m.finishes, sun=m.sun,
        rooms=[dict(name=r.name, rects=r.rects, poly=r.polys[0] if r.free_form else None, size=r.size, box=r.box, area=r.area, tile=r.tile, pin=r.pin, spot=r.stand, look=r.look, short=r.short, bright=r.brightness) for r in m.rooms],
        grid=dict(cell=100, nx=m.nx, ny=m.ny, runs=m.runs))


def write(m, out, light=None):
    """One page with everything inside it: data, light, the 3D library and the viewer."""
    page = (VIEWER / 'index.html').read_text()
    area = m.area.replace('Sqm', 'sq m').replace('Sqft', 'sq ft')
    high = lambda f: f'{f.ceiling} mm ({ft_in(f.ceiling)}) ceiling and {f.door_height} mm ({ft_in(f.door_height)}) doors'
    h = high(m) if len({(f.ceiling, f.door_height) for f in m.floors}) == 1 else ', '.join(f'{high(f)} on {f.title}' for f in m.floors)
    notes = ['Dimension lines show the sizes written on the floor plan. Sizes marked ~ were scaled from its image.',
             f'This model uses a {h}. Heights, colours, finishes and sunlight are assumed unless the plan gives them.', *m.notes]
    for k, v in dict(NAME=html.escape(m.name), AREA=html.escape(area), ACCENT=m.accent, ACCENT_DARK=m.accent_dark,
                     NOTES='\n'.join(f'<li>{html.escape(n)}</li>' for n in notes)).items():
        page = page.replace('{{' + k + '}}', v)
    code = {'plan-data.js': 'const PLAN=' + json.dumps(whole(m), separators=(',', ':')) + ';', 'light.js': light if light else 'const LIGHT=null;',
            'models.js': 'const MODELS=' + json.dumps(models.used(m.floors), separators=(',', ':')) + ';',
            'three.min.js': (VIEWER.parent / 'vendor/three.min.js').read_text(), **{f: (VIEWER / f).read_text() for f in ('scene.js', 'finishes.js', 'things.js', 'vr.js', 'app.js')}}
    for name, js in code.items():
        tag = f'<script src="{name}"></script>'
        assert tag in page, name
        page = page.replace(tag, '<script>' + js.replace('</', '<\\/') + '</script>')
    out.write_text(page)


def overlay(m, out):
    """Our walls, doors and furniture in red over the client's image, to spot tracing mistakes."""
    r = m.reference
    image = r['image']
    if image.startswith('data:image/'):
        payload = image.split(',', 1)[1]
        if len(payload) > 23_000_000:
            raise ValueError('Embedded drawing exceeds 16 MB')
        with Image.open(io.BytesIO(base64.b64decode(payload, validate=True)), formats=['PNG', 'JPEG', 'WEBP']) as source:
            if source.width * source.height > 16_000_000:
                raise ValueError('Embedded drawing exceeds 16 megapixels')
            im = ImageOps.exif_transpose(source).convert('RGB')
    else:
        im = Image.open(m.path.parent / image).convert('RGB')
    s = 2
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
    for o in m.doors:
        put = o.pose.out if o.pose else same
        for f in o.leaves:
            (x, d), (a, b), w = f['h'], f['open'], f['w']
            g.line([P(*put(x, d)), P(*put(x + a * w, d + b * w))], fill=(60, 230, 60), width=3)
    im.save(out)

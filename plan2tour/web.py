"""Write the web tour: the shared viewer plus this project's data."""
import html
import json
from pathlib import Path
from PIL import Image, ImageDraw
from .model import ft_in, polys
from .symbols import SYMBOLS, svg

VIEWER = Path(__file__).parent / 'viewer'


def data(m):
    def window(w):
        return dict(at=w.at, z0=w.sill, z1=w.head, glazed=w.glazed, v=w.v)

    def item(i):
        _, outline, detail = SYMBOLS[i.type](i.w, i.l, i.opts)
        return dict(type=i.type, x=i.x, d=i.d, w=i.w, l=i.l, turn=i.turn, added=i.added, svg=svg(outline), detail=svg(detail), **i.opts)
    return dict(
        name=m.name, accent=m.accent, X=m.width, Y=m.depth, extent=m.extent, ceil=m.ceiling, doorH=m.door_height, outline=m.outline,
        bands=[dict(z0=a, z1=b, polys=p) for a, b, p in m.bands], plan=polys(m.wall_shape), columns=m.columns,
        windows=[window(w) for w in m.windows], hoods=[vars(h) for h in m.hoods],
        doors=[dict(hole=d.hole, v=d.v, frame=d.frame, leaves=d.leaves, double=d.double) for d in m.doors],
        partitions=[dict(line=p.line, v=p.v, segs=p.segs, gaps=p.gaps, thick=p.thickness) for p in m.partitions],
        items=[item(i) for i in m.items], fittings=m.fittings, solid=m.walls + [w.at for w in m.windows] + [[x - w / 2, d - l / 2, x + w / 2, d + l / 2] for x, d, w, l in m.columns],
        dims=[([q.line, q.a, q.line, q.b] if q.v else [q.a, q.line, q.b, q.line]) + [f'{q.mm}{q.suffix}', ft_in(q.mm), int(q.tour_only)] for q in m.dims],
        palette=m.palette, sun=m.sun,
        rooms=[dict(name=r.name, rects=r.rects, size=r.size, box=r.box, area=r.area, tile=r.tile, pin=r.pin, spot=r.stand, look=r.look, short=r.short, bright=r.brightness) for r in m.rooms],
        tour=m.tour, start=m.start, grid=dict(cell=100, nx=m.nx, ny=m.ny, runs=m.runs))


def write(m, out, light=None):
    """One page with everything inside it: data, light, the 3D library and the viewer."""
    page = (VIEWER / 'index.html').read_text()
    area = m.area.replace('Sqm', 'sq m').replace('Sqft', 'sq ft')
    h = f'{m.ceiling} mm ({ft_in(m.ceiling)}) ceiling and {m.door_height} mm ({ft_in(m.door_height)}) doors'
    notes = ['Dimension lines show the sizes written on the floor plan. Sizes marked ~ were scaled from its image.',
             f'This model uses a {h}. Heights, colours, finishes and sunlight are assumed unless the plan gives them.', *m.notes]
    for k, v in dict(NAME=html.escape(m.name), AREA=html.escape(area), ACCENT=m.accent, ACCENT_DARK=m.accent_dark,
                     NOTES='\n'.join(f'<li>{html.escape(n)}</li>' for n in notes)).items():
        page = page.replace('{{' + k + '}}', v)
    code = {'plan-data.js': 'const PLAN=' + json.dumps(data(m), separators=(',', ':')) + ';', 'light.js': light.read_text() if light else 'const LIGHT=null;',
            'three.min.js': (VIEWER.parent / 'vendor/three.min.js').read_text(), **{f: (VIEWER / f).read_text() for f in ('scene.js', 'vr.js', 'app.js')}}
    for name, js in code.items():
        tag = f'<script src="{name}"></script>'
        assert tag in page, name
        page = page.replace(tag, '<script>' + js.replace('</', '<\\/') + '</script>')
    out.write_text(page)


def overlay(m, out):
    """Our walls, doors and furniture in red over the client's image, to spot tracing mistakes."""
    r = m.reference
    im = Image.open(m.path.parent / r['image']).convert('RGB')
    s = 2
    im = im.resize((im.width * s, im.height * s))
    g, (ox, oy), k = ImageDraw.Draw(im), r['origin_px'], r['mm_per_px']
    P = lambda x, d: ((ox + x / k) * s, (oy + d / k) * s)
    for rings in polys(m.wall_shape):
        for q in rings:
            g.line([P(*p) for p in q + q[:1]], fill=(255, 30, 60), width=2)
    boxes = [w.at for w in m.windows] + [i.at for i in m.items if not i.added] + [[x - w / 2, d - l / 2, x + w / 2, d + l / 2] for x, d, w, l in m.columns]
    for a, b, c, e in boxes:
        g.rectangle([*P(a, b), *P(c, e)], outline=(0, 190, 255), width=2)
    for p in m.partitions:
        g.line([P(*p.line[:2]), P(*p.line[2:])], fill=(255, 30, 60), width=2)
    for o in m.doors:
        for f in o.leaves:
            (x, d), (a, b), w = f['h'], f['open'], f['w']
            g.line([P(x, d), P(x + a * w, d + b * w)], fill=(60, 230, 60), width=3)
    im.save(out)

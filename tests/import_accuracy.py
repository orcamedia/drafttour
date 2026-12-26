"""How much of a drawing from another office is read right?

Made-up buildings, of which every size is known, are drawn the way other people draw: one habit is changed at a time, so that
a mistake shows its cause. Nothing here uses DraftTour's own drawing code. Each drawing goes through the whole import, as with
build.py --dxf or --pdf, and the plan that comes out is compared with the building.

    .venv/bin/python tests/import_accuracy.py                  all of them, a few seconds
    .venv/bin/python tests/import_accuracy.py mtext block      the habits with these words in their name
    .venv/bin/python tests/import_accuracy.py --keep FOLDER    also keep the drawings and what was read from them
"""
import argparse
import io
import math
import os
import random
import sys
import tempfile
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace as NS

import ezdxf
from ezdxf.enums import TextEntityAlignment
from shapely.affinity import translate
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from drafttour import dxf, model, pdf, pdf_lines

# ---------- the buildings: mm, x to the right and y down, 0,0 at the outer top left corner
# out: the outside of the building, and the thickness of its walls. walls: the middle lines of the inner walls, and their thickness.
# A door is x, y at its hinge, then x, y at the other end of its leaf, and the side it opens to. A window goes from x, y to x, y.
BUILDINGS = {
    'flat': dict(
        out=[(0, 0), (9000, 0), (9000, 7000), (0, 7000)], thick=200,
        walls=[(5050, 100, 5050, 6900, 100), (5050, 3050, 8900, 3050, 100), (5050, 4550, 8900, 4550, 100), (7050, 4550, 7050, 6900, 100)],
        doors=[((8900, 3300), (8900, 4200), (-1, 0)), ((5050, 4300), (5050, 3400), (-1, 0)), ((5400, 3050), (6250, 3050), (0, -1)),
               ((6700, 4550), (5950, 4550), (0, 1)), ((7300, 4550), (8100, 4550), (0, 1))],
        windows=[((100, 1500), (100, 3900)), ((1200, 6900), (3600, 6900)), ((6000, 100), (7800, 100)), ((5700, 6900), (6300, 6900)), ((7600, 6900), (8400, 6900))],
        rooms={'Living Room': (2500, 3500), 'Bedroom': (7000, 1500), 'Hall': (7000, 3800), 'Bathroom': (6000, 5700), 'Kitchen': (7950, 5700)}),
    'house': dict(                                         # L-shaped, thick outer walls, a double door
        out=[(0, 0), (14000, 0), (14000, 7500), (8500, 7500), (8500, 11500), (0, 11500)], thick=300,
        walls=[(4560, 150, 4560, 4360, 120), (9060, 150, 9060, 4360, 120), (150, 4360, 13850, 4360, 120), (150, 7360, 5000, 7360, 120), (5000, 4360, 5000, 11350, 120), (150, 5700, 5000, 5700, 120),
               (11000, 4360, 11000, 7350, 120)],
        doors=[((8350, 8300), (8350, 9300), (-1, 0)), ((3400, 4360), (4300, 4360), (0, -1)), ((5000, 4360), (5900, 4360), (0, -1)), ((9400, 4360), (10300, 4360), (0, -1)),
               ((5000, 5500), (5000, 4700), (-1, 0)), ((5000, 6100), (5000, 6900), (-1, 0)), ((5000, 8700), (5000, 7800), (-1, 0)), ((11000, 5000), (11000, 5900), (1, 0))],
        pairs=[((6000, 11350), (7600, 11350), (0, 1))],
        windows=[((900, 150), (2700, 150)), ((5700, 150), (7900, 150)), ((10300, 150), (12700, 150)), ((150, 6200), (150, 6800)), ((150, 8300), (150, 10300)), ((13850, 5200), (13850, 6600)), ((9200, 7350), (10400, 7350))],
        rooms={'Bedroom 1': (2300, 2200), 'Bedroom 2': (6800, 2200), 'Master Bedroom': (11500, 2200), 'Store': (2500, 5030), 'Bathroom': (2500, 6530), 'Study': (2500, 9300), 'Living and Dining': (6800, 8000), 'Utility': (12400, 6600)}),
    'office': dict(                                        # many rooms of one size along a corridor
        out=[(0, 0), (21000, 0), (21000, 12200), (0, 12200)], thick=250,
        walls=[(125, 5000, 20875, 5000, 150), (125, 7000, 20875, 7000, 150), *[(x, 125, x, 5000, 150) for x in (4200, 8400, 12600, 16800)], *[(x, 7000, x, 12075, 150) for x in (7000, 14000)]],
        doors=[*[((x, 5000), (x + 950, 5000), (0, -1)) for x in (500, 4700, 8900, 13100, 17300)], ((1500, 7000), (550, 7000), (0, 1)), ((15500, 7000), (14550, 7000), (0, 1))],
        pairs=[((9500, 7000), (11300, 7000), (0, 1)), ((125, 5200), (125, 6800), (1, 0))],
        windows=[*[((x + 1000, 125), (x + 3200, 125)) for x in (0, 4200, 8400, 12600, 16800)], *[((x + 2000, 12075), (x + 5000, 12075)) for x in (0, 7000, 14000)], ((20875, 5400), (20875, 6600))],
        rooms={'Office 101': (2200, 2500), 'Office 102': (6300, 2500), 'Office 103': (10500, 2500), 'Office 104': (14700, 2500), 'Office 105': (18900, 2500), 'Corridor': (10500, 6000), 'Meeting': (3500, 9500),
               'Open Space': (10500, 9500), 'Archive': (17500, 9500)}),
    'corner': dict(                                        # one outer wall and one inner wall at an angle
        out=[(0, 0), (8000, 0), (12000, 4000), (12000, 9000), (0, 9000)], thick=250,
        walls=[(4500, 125, 4500, 8875, 120), (125, 4500, 4500, 4500, 120), (4500, 6000, 7375, 8875, 120)],
        doors=[((4500, 3900), (4500, 3000), (-1, 0)), ((4500, 5500), (4500, 4700), (-1, 0)), ((11875, 6000), (11875, 7000), (-1, 0)), ((5207, 6707), (5843, 7343), (-.7071, .7071))],
        windows=[((125, 1300), (125, 3100)), ((125, 5800), (125, 7600)), ((5400, 125), (7200, 125)), ((9325, 1502), (10739, 2916)), ((8800, 8875), (10800, 8875))],
        rooms={'Bedroom': (2300, 2300), 'Study': (2300, 6700), 'Living Room': (8300, 4500), 'Store': (5300, 8100)}),
}


def truth(b):
    out = Polygon(b['out'])
    ring = out.difference(out.buffer(-b['thick'], join_style='mitre'))
    inner = [LineString([w[:2], w[2:4]]).buffer(w[4] / 2, cap_style='flat') for w in b['walls']]
    solid = unary_union([ring, *(w.intersection(out) for w in inner)])
    free = [p for p in getattr(out.difference(solid.buffer(.5, join_style='mitre')), 'geoms', [])]
    rooms = {n: next(p for p in free if p.contains(Point(at))) for n, at in b['rooms'].items()}
    doors = [(h, e, n, 1) for h, e, n in b['doors']] + [(h, e, n, 2) for h, e, n in b.get('pairs', ())]
    return dict(out=out, solid=solid, rooms=rooms, doors=doors, windows=b['windows'], ring=ring, inner=inner)


def thickness(b, p, q):
    """Of the wall that a door or window sits in."""
    mid = Point((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
    return next((w[4] for w in b['walls'] if LineString([w[:2], w[2:4]]).distance(mid) < 2), b['thick'])


def thinner(b, thick=100):
    """The same building with walls of 100, as walls drawn as one line are read."""
    old, new = (Polygon(b['out']).buffer(-t / 2, join_style='mitre') for t in (b['thick'], thick))

    def move(p):                                           # from the middle of the old outer wall to that of the new
        if old.exterior.distance(Point(p)) > 5: return p
        q = new.exterior.interpolate(new.exterior.project(Point(p)))
        return q.x, q.y

    def reach(w):                                          # an inner wall still ends on the middle of the outer one
        p, q = w[:2], w[2:4]
        n, u = along(p, q)
        far = [at(c, (400 * k, u)) if old.exterior.distance(Point(c)) < 5 else c for c, k in ((p, -1), (q, 1))]
        g = LineString(far).intersection(new)
        return (*g.coords[0], *g.coords[-1], thick)
    return b | dict(thick=thick, walls=[reach(w) for w in b['walls']], windows=[(move(p), move(q)) for p, q in b['windows']], **{k: [(move(h), move(e), n) for h, e, n in b.get(k, ())] for k in ('doors', 'pairs')})


# ---------- drawing it. A habit sets a few of these words. The first of each is the usual way
HOW = dict(walls='outline', doors='line and arc', windows='four lines', names='text', units='mm', layers='aia', extra=(), turn=0, shift=(0, 0), frame=0, says=4, weights='colour', ocg=False, scale=100, off=1, tell={})
LAYERS = dict(aia=dict(wall='A-WALL', door='A-DOOR', window='A-GLAZ', text='A-ROOM-NAME', dim='A-DIMS', furniture='A-FURN', grid='A-GRID', title='A-TTLB', other='A-MISC', stair='A-STRS', floor='A-FLOR-PATT'),
              plain=dict(wall='WALLS', door='DOORS', window='WINDOWS', text='TEXT', dim='DIM', furniture='FURNITURE', grid='AXIS', title='BORDER', other='0', stair='STAIRS', floor='HATCH'),
              german=dict(wall='Wände', door='Türen', window='Fenster', text='Raumtexte', dim='Bemaßung', furniture='Möbel', grid='Achsen', title='Plankopf', other='0', stair='Treppe', floor='Schraffur'),
              french=dict(wall='MURS', door='PORTES', window='FENETRES', text='TEXTE', dim='COTATION', furniture='MOBILIER', grid='AXES', title='CARTOUCHE', other='0', stair='ESCALIER', floor='HACHURES'),
              spanish=dict(wall='MUROS', door='PUERTAS', window='VENTANAS', text='TEXTOS', dim='COTAS', furniture='MOBILIARIO', grid='EJES', title='CAJETIN', other='0', stair='ESCALERA', floor='SOMBREADO'),
              italian=dict(wall='MURI', door='PORTE', window='FINESTRE', text='TESTI', dim='QUOTE', furniture='ARREDI', grid='ASSI', title='CARTIGLIO', other='0', stair='SCALE', floor='RETINO'),
              dutch=dict(wall='WANDEN', door='DEUREN', window='RAMEN', text='TEKST', dim='MAATVOERING', furniture='MEUBILAIR', grid='STRAMIEN', title='KADER', other='0', stair='TRAPPEN', floor='ARCERING'),
              portuguese=dict(wall='PAREDES', door='PORTAS', window='JANELAS', text='TEXTO', dim='COTAS', furniture='MOBILIARIO', grid='EIXOS', title='CARIMBO', other='0', stair='ESCADA', floor='HACHURA'),
              reference=dict(wall='house$0$A-WALL', door='house$0$A-DOOR', window='house$0$A-GLAZ', text='house$0$A-TEXT', dim='house$0$A-DIMS', furniture='house$0$A-FURN', grid='house$0$A-GRID', title='A-TTLB', other='0', stair='house$0$A-STRS', floor='house$0$A-PATT'),
              material=dict(wall='A-WALL-BRICK', door='A-DOOR-WOOD', window='A-WIND-ALUM', text='A-ROOM-NAME', dim='A-DIMS', furniture='A-FURN', grid='A-GRID', title='A-TTLB', other='0', stair='A-STRS', floor='A-FLOR'),
              one={k: 'PLAN' for k in ('wall', 'door', 'window', 'text', 'dim', 'furniture', 'grid', 'title', 'other', 'stair', 'floor')})
HABITS = {
    'usual': {},
    # walls
    'walls as closed polylines': dict(walls='polyline'),
    'each wall a rectangle of its own': dict(walls='separate'),
    'walls filled, without lines': dict(walls='solid'),
    'walls filled, with lines': dict(walls='outline solid'),
    'walls hatched, with lines': dict(walls='outline pattern'),
    'wall lines run on past the windows': dict(walls='outline', extra=('through',)),
    'no lines across the ends at openings': dict(walls='outline open'),
    'outer walls in layers of brick and insulation': dict(walls='outline layers'),
    'plaster drawn on both faces': dict(walls='outline plaster'),
    'wall lines in many short pieces': dict(walls='outline broken'),
    'wall lines up to 0.5 mm off': dict(walls='outline sloppy', off=.5), 'wall lines up to 1 mm off': dict(walls='outline sloppy', off=1), 'wall lines up to 2 mm off': dict(walls='outline sloppy', off=2), 'wall lines up to 3 mm off': dict(walls='outline sloppy', off=3),
    'wall lines drawn twice': dict(walls='outline twice'),
    'walls as wide polylines': dict(walls='wide'),
    'walls as multilines': dict(walls='mline'),
    'walls as single lines': dict(walls='single'),
    # doors
    'doors as blocks': dict(doors='line and arc', extra=('door blocks',)),
    'doors as blocks without a name, on layer 0': dict(extra=('door blocks', 'nameless')),
    'doors with a frame': dict(doors='leaf and frame', frame=50),
    'door swings as polylines': dict(doors='bulge'),
    'door swings as short lines': dict(doors='pieces'),
    'doors half open': dict(doors='half'),
    'doors without a swing': dict(doors='leaf'),
    'doors open further than square': dict(doors='wide open'),
    'doors without a swing, with a thick leaf and a frame': dict(doors='thick leaf', frame=50),
    'door swings as short lines, on the wall layer': dict(doors='pieces', extra=('doors on walls',)),
    'doors on the wall layer': dict(extra=('doors on walls',)),
    'a line across at each door': dict(extra=('threshold',)),
    # windows
    'windows as blocks': dict(extra=('window blocks',)),
    'windows as one line': dict(windows='one line'),
    'windows as two lines': dict(windows='two lines'),
    'windows with a sill outside': dict(windows='sill'),
    'windows with posts': dict(windows='posts'),
    'windows on the wall layer': dict(extra=('windows on walls',)),
    'windows on the wall layer, with a sill': dict(windows='sill', extra=('windows on walls',)),
    'windows on the wall layer, as two lines': dict(windows='two lines', extra=('windows on walls',)),
    'windows on the wall layer, as one line': dict(windows='one line', extra=('windows on walls',)),
    'windows on the wall layer, walls in layers': dict(walls='outline layers', extra=('windows on walls',)),
    'windows on the wall layer, with posts': dict(windows='posts', extra=('windows on walls',)),
    # names
    'names from the left': dict(names='left'),
    'names as mtext, with the area below': dict(names='mtext'),
    'names as mtext, with the number above': dict(names='mtext number'),
    'names and areas as two texts': dict(names='two texts'),
    'names on two lines': dict(names='two lines'),
    'names in a room tag': dict(names='tag'),
    'no names': dict(names='none'),
    # sheet
    'in metres': dict(units='m', says=6),
    'in centimetres': dict(units='cm', says=5),
    'in inches': dict(units='in', says=1),
    'in metres, and the file says mm': dict(units='m', says=4),
    'in mm, and the file does not say': dict(says=0),
    'turned by 17 degrees': dict(turn=17),
    'far from the origin': dict(shift=(5.4e8, 4.1e8)),
    'grid lines and bubbles': dict(extra=('grid',)),
    'dimension lines, exploded': dict(extra=('dims',)),
    'furniture as lines': dict(extra=('furniture',)),
    'furniture on layer 0': dict(extra=('furniture 0',)),
    'tiles on the floors': dict(extra=('tiles',)),
    'a frame and title block': dict(extra=('title',)),
    'an elevation beside the plan': dict(extra=('elevation',)),
    'a boundary wall around the site': dict(extra=('site',)),
    'the plan is one block': dict(extra=('one block',)),
    # layers
    'plain layer names': dict(layers='plain'), 'German layers': dict(layers='german'), 'French layers': dict(layers='french'), 'Spanish layers': dict(layers='spanish'),
    'Italian layers': dict(layers='italian'), 'Dutch layers': dict(layers='dutch'), 'Portuguese layers': dict(layers='portuguese'), 'layers of a bound reference': dict(layers='reference'),
    'layers with the material': dict(layers='material'), 'all on one layer': dict(layers='one'),
    'German layers, the user names the walls': dict(layers='german', tell={'Wände': 'wall'}), 'Italian layers, the user names them': dict(layers='italian', tell={'MURI': 'wall', 'PORTE': 'door', 'FINESTRE': 'window'}),
    'Dutch layers, the user names the windows': dict(layers='dutch', tell={'RAMEN': 'window'}), 'all on one layer, the user names it wall': dict(layers='one', tell={'PLAN': 'wall'}),
    # habits together, as on a real sheet
    'whole sheet, a small office': dict(layers='plain', walls='outline pattern', doors='bulge', windows='two lines', names='two texts', extra=('dims', 'furniture', 'title')),
    'whole sheet, from Revit': dict(walls='separate', doors='leaf and frame', frame=50, windows='posts', names='tag', extra=('door blocks', 'window blocks', 'grid', 'title', 'furniture', 'threshold')),
    'whole sheet, from ArchiCAD': dict(layers='german', walls='outline solid layers', windows='sill', names='mtext', units='m', says=6, extra=('dims', 'furniture', 'tiles', 'title')),
    'whole sheet, a survey': dict(layers='plain', walls='outline open sloppy', windows='one line', names='left', says=0, turn=17, extra=('dims', 'furniture 0')),
    'whole sheet, on one layer': dict(layers='one', names='two lines', doors='half', extra=('dims', 'furniture')),
    'whole sheet, by hand': dict(layers='italian', walls='outline sloppy', doors='pieces', windows='two lines', names='two lines', units='cm', says=0, extra=('dims', 'site', 'furniture')),
    'whole sheet, a permit drawing': dict(layers='dutch', walls='outline solid', doors='thick leaf', frame=50, windows='posts', names='mtext number', extra=('site', 'title', 'dims', 'windows on walls')),
    # PDF
    'PDF, a colour for each layer': dict(pdf=True),
    'PDF with CAD layers': dict(pdf=True, ocg=True),
    'PDF at 1:50': dict(pdf=True, scale=50),
    'PDF, black, line weights differ': dict(pdf=True, weights='weight'),
    'PDF, all one black line': dict(pdf=True, weights='same'),
    'PDF, walls filled grey': dict(pdf=True, walls='outline solid'),
    'PDF, walls filled black, the rest black': dict(pdf=True, walls='solid', weights='same'),
    'PDF, a whole sheet': dict(pdf=True, walls='outline solid', doors='leaf and frame', frame=50, windows='posts', names='two texts', extra=('grid', 'dims', 'furniture', 'title')),
}
UNIT = dict(mm=1, cm=10, m=1000)
UNIT['in'] = 25.4


class Sheet:
    """What is drawn, before it becomes a DXF or a PDF. Places are in mm with y down."""
    def __init__(self):
        self.things = []

    def line(self, kind, *pts, close=False):
        pts = [tuple(p) for p in pts]
        for a, b in zip(pts, pts[1:] + (pts[:1] if close else [])):
            if math.dist(a, b) > .01: self.things.append(('line', kind, a, b))

    def poly(self, kind, pts, close=True, width=0): self.things.append(('poly', kind, [tuple(p) for p in pts], close, width))
    def arc(self, kind, c, a, b): self.things.append(('arc', kind, c, a, b))                       # from a to b around c, a quarter or less
    def fill(self, kind, shape, pattern=None): self.things.append(('fill', kind, shape, pattern))
    def text(self, kind, words, at, high=200, how='middle'): self.things.append(('text', kind, words, at, high, how))
    def block(self, kind, name, inner): self.things.append(('block', kind, name, inner))


def polygons(g): return [p for p in getattr(g, 'geoms', [g]) if p.geom_type == 'Polygon' and p.area > 1]


def along(p, q):
    n = math.dist(p, q)
    return n, ((q[0] - p[0]) / n, (q[1] - p[1]) / n)


def at(p, *steps):
    """p, moved by a length along each direction."""
    x, y = p
    for n, u in steps: x, y = x + n * u[0], y + n * u[1]
    return x, y


def draw(name, b, how):
    """The building on a sheet, drawn like that."""
    t, s, extra, walls = truth(b), Sheet(), how['extra'], how['walls'].split()
    rng = random.Random(name)
    cut = lambda p, q, more, wide: LineString([at(p, (-more, along(p, q)[1])), at(q, (more, along(p, q)[1]))]).buffer(wide / 2 + 1, cap_style='flat')
    door_cuts = unary_union([cut(h, e, how['frame'], thickness(b, h, e)) for h, e, _, _ in t['doors']])
    window_cuts = unary_union([cut(p, q, 0, thickness(b, p, q)) for p, q in t['windows']])
    holes = door_cuts if 'through' in extra else door_cuts.union(window_cuts)
    solid = t['solid'].difference(holes)

    # walls
    def edges(shape):
        for g in polygons(shape):
            for ring in (g.exterior, *g.interiors):
                pts = [(round(x, 3), round(y, 3)) for x, y in ring.simplify(.5).coords]
                yield from zip(pts, pts[1:])
    if 'outline' in walls:
        lines = list(edges(solid))
        if 'open' in walls: lines = [q for q in lines if not holes.buffer(1).contains(LineString(q))]
        if 'broken' in walls:
            cuts = []
            for p, q in lines:
                n, u = along(p, q)
                stops = sorted({0, n, *(rng.uniform(0, n) for _ in range(int(n / 700)))})
                cuts += [(at(p, (x, u)), at(p, (y, u))) for x, y in zip(stops, stops[1:])]
            lines = cuts
        if 'sloppy' in walls: lines = [tuple((x + rng.uniform(-how['off'], how['off']), y + rng.uniform(-how['off'], how['off'])) for x, y in q) for q in lines]
        for p, q in lines * (2 if 'twice' in walls else 1): s.line('wall', p, q)
        if 'layers' in walls:
            for deep in (.4, .6):                          # brick, insulation, block
                edge = t['out'].buffer(-b['thick'] * deep, join_style='mitre').exterior.difference(holes)
                for g in getattr(edge, 'geoms', [edge]):
                    s.line('wall', *g.coords)
        if 'plaster' in walls:
            for p, q in edges(solid.buffer(-15, join_style='mitre')): s.line('wall', p, q)
    if 'polyline' in walls:
        for g in polygons(solid):
            for ring in (g.exterior, *g.interiors): s.poly('wall', ring.coords[:-1])
    if 'separate' in walls:
        ring, k = t['ring'], b['thick']
        pts = b['out']
        for i, (p, q) in enumerate(zip(pts, pts[1:] + pts[:1])):
            _, u = along(p, q)
            inward = (-u[1], u[0])
            side = Polygon([at(p, (-k * 3, u)), at(q, (k * 3, u)), at(q, (k * 3, u), (k, inward)), at(p, (-k * 3, u), (k, inward))]).intersection(ring)
            piece = max(polygons(side), key=lambda g: g.area)
            for g in polygons(piece.difference(holes)): s.poly('wall', list(g.exterior.simplify(.5).coords)[:-1])
        for w in t['inner']:
            for g in polygons(w.intersection(t['out'].buffer(-k, join_style='mitre')).difference(holes)): s.poly('wall', list(g.exterior.coords)[:-1])
    if 'solid' in walls:
        for g in polygons(solid): s.fill('wall', g)
    if 'pattern' in walls:
        for g in polygons(solid): s.fill('wall', g, 'ANSI31')
    if {'wide', 'mline', 'single'} & set(walls):
        ring = list(t['out'].buffer(-b['thick'] / 2, join_style='mitre').exterior.coords)
        middle = [(*p, *q, b['thick']) for p, q in zip(ring, ring[1:])] + b['walls']
        for *q, thick in middle:
            rest = LineString([q[:2], q[2:]]).difference(holes)
            for g in getattr(rest, 'geoms', [rest]):
                if 'wide' in walls: s.poly('wall', g.coords, False, thick)
                elif 'mline' in walls: s.things.append(('mline', 'wall', g.coords[0], g.coords[-1], thick))
                else: s.line('wall', *g.coords)

    # doors
    kind = 'wall' if 'doors on walls' in extra else 'door'
    for h, e, side, leaves in t['doors']:
        thick, d = thickness(b, h, e), Sheet() if 'door blocks' in extra else s
        n, u = along(h, e)
        face = thick / 2 if 'single' not in walls else 0
        if how['frame']:
            for p, w in ((h, -1), (e, 1)):
                d.line(kind, at(p, (face, side)), at(p, (face, side), (w * 50, u)), at(p, (-face, side), (w * 50, u)), at(p, (-face, side)), close=True)
        if 'threshold' in extra:
            for k in (-1, 1): d.line(kind, at(h, (k * face, side)), at(e, (k * face, side)))
        for p, way in ((h, 1), (e, -1))[:leaves]:
            r, w = n / leaves, (way * u[0], way * u[1])
            hinge = at(p, (face, side))
            shut, far = at(hinge, (r, w)), at(hinge, (r, side))
            style = how['doors']
            if style == 'half': far = at(hinge, (r * .7071, side), (r * .7071, w))
            if style == 'wide open': far = at(hinge, (r * .866, side), (-r * .5, w))
            if style in ('leaf and frame', 'thick leaf'): d.line(kind, hinge, far, at(far, (40, w)), at(hinge, (40, w)), close=True)
            else: d.line(kind, hinge, far)
            if style in ('line and arc', 'leaf and frame', 'half', 'wide open'): d.arc(kind, hinge, shut, far)
            elif style == 'bulge': d.things.append(('bulge', kind, hinge, shut, far))
            elif style == 'pieces': d.line(kind, *(at(hinge, (r * math.cos(k * math.pi / 24), w), (r * math.sin(k * math.pi / 24), side)) for k in range(13)))
        if d is not s: s.block('other' if 'nameless' in extra else kind, None if 'nameless' in extra else f'Door {round(n)}', d)

    # windows
    kind = 'wall' if 'windows on walls' in extra else 'window'
    for i, (p, q) in enumerate(t['windows']):
        thick, d = thickness(b, p, q), Sheet() if 'window blocks' in extra else s
        n, u = along(p, q)
        side = (-u[1], u[0])
        if not t['out'].contains(Point(at(p, (thick, side), (n / 2, u)))): side = (-side[0], -side[1])       # to the inside
        across = lambda k: d.line(kind, at(p, (k * thick, side)), at(q, (k * thick, side)))
        for k in {'one line': (0,), 'two lines': (-.1, .1)}.get(how['windows'], (-.5, -.08, .08, .5)): across(k)
        if how['windows'] in ('four lines', 'sill', 'posts'):
            for x in (p, q): d.line(kind, at(x, (-thick / 2, side)), at(x, (thick / 2, side)))
        if how['windows'] == 'sill': d.line(kind, at(p, (-thick / 2, side), (-80, u)), at(p, (-thick / 2 - 60, side), (-80, u)), at(q, (-thick / 2 - 60, side), (80, u)), at(q, (-thick / 2, side), (80, u)))
        if how['windows'] == 'posts':
            for k in range(1, max(2, round(n / 800))):
                x = at(p, (n * k / max(2, round(n / 800)), u))
                d.line(kind, *(at(x, (a * 30, u), (c * 50, side)) for a, c in ((-1, -1), (1, -1), (1, 1), (-1, 1))), close=True)
        if d is not s: s.block(kind, f'Window {round(n)}', d)

    # names
    for i, (word, spot) in enumerate(b['rooms'].items()):
        area, up, style = f'{t["rooms"][word].area / 1e6:.1f} m²', word.upper(), how['names']
        if style == 'text': s.text('text', up, spot)
        elif style == 'left': s.text('text', up, (spot[0] - 60 * len(up), spot[1] + 100), how='left')
        elif style == 'mtext': s.text('text', f'{up}\n{area}', spot, how='mtext')
        elif style == 'mtext number': s.text('text', f'{i + 1:02}\n{up}\n{area}', spot, how='mtext')
        elif style == 'two texts': s.text('text', up, spot); s.text('text', area, (spot[0], spot[1] + 320), 150)
        elif style == 'two lines':
            first, _, rest = up.partition(' ')
            s.text('text', first, (spot[0], spot[1] - (150 if rest else 0)))
            if rest: s.text('text', rest, (spot[0], spot[1] + 150))
        elif style == 'tag': s.things.append(('tag', 'text', up, f'{i + 1:02}', area, spot))

    # what else is on the sheet
    x1, y1 = (max(p[i] for p in b['out']) for i in (0, 1))
    xs, ys = (sorted({p[i] for p in b['out']}) for i in (0, 1))
    if 'grid' in extra:
        for v, stops, end in ((0, [k * 3000 for k in range(x1 // 3000 + 1)], y1), (1, [k * 3000 for k in range(y1 // 3000 + 1)], x1)):
            for k, u in enumerate(stops):
                turn = (lambda a, c: (c, a)) if v else (lambda a, c: (a, c))
                s.line('grid', turn(u, -2500), turn(u, end + 1000))
                s.poly('grid', [at(turn(u, -2900), (400 * math.cos(j * math.pi / 8), (1, 0)), (400 * math.sin(j * math.pi / 8), (0, 1))) for j in range(16)])
                s.text('grid', 'ABCDEFGH'[k % 8] if v else str(k + 1), turn(u, -2900))
    if 'dims' in extra:
        for v, stops in ((0, xs), (1, ys)):
            for a, c in zip(stops, stops[1:]):
                turn = (lambda a, c: (c, a)) if v else (lambda a, c: (a, c))
                s.line('dim', turn(a, -900), turn(c, -900))
                for u in (a, c): s.line('dim', turn(u, -1050), turn(u, -200)); s.line('dim', turn(u - 80, -980), turn(u + 80, -820))
                s.text('dim', str(round(c - a)), turn((a + c) / 2, -1050), 150)
    if 'furniture' in extra or 'furniture 0' in extra:
        for word, spot in b['rooms'].items():
            x0, y0, x2, y2 = t['rooms'][word].bounds
            if x2 - x0 > 2500 and y2 - y0 > 2500:          # a bed or table against a wall, and a round one
                k = 'furniture' if 'furniture' in extra else 'other'
                s.line(k, (x0 + 50, y0 + 400), (x0 + 850, y0 + 400), (x0 + 850, y0 + 2200), (x0 + 50, y0 + 2200), close=True)
                s.line(k, (x0 + 100, y0 + 450), (x0 + 800, y0 + 450), (x0 + 800, y0 + 900), (x0 + 100, y0 + 900), close=True)
                s.poly(k, [at((x0 + 1500, y0 + 700), (300 * math.cos(j * math.pi / 8), (1, 0)), (300 * math.sin(j * math.pi / 8), (0, 1))) for j in range(16)])
    if 'tiles' in extra:
        for room in list(t['rooms'].values()):
            x0, y0, x2, y2 = room.bounds
            for v, a, c, lo, hi in ((0, x0, x2, y0, y2), (1, y0, y2, x0, x2)):
                for k in range(int(a) + 600, int(c), 600):
                    cutline = LineString([(k, lo), (k, hi)] if not v else [(lo, k), (hi, k)]).intersection(room)
                    for g in getattr(cutline, 'geoms', [cutline]):
                        if g.length > 1: s.line('floor', *g.coords)
    if 'title' in extra:
        s.line('title', (-4000, -4000), (x1 + 9000, -4000), (x1 + 9000, y1 + 3000), (-4000, y1 + 3000), close=True)
        s.line('title', (x1 + 4000, -4000), (x1 + 4000, y1 + 3000))
        for k, words in enumerate(('GROUND FLOOR PLAN', 'SCALE 1:100', 'DRAWN BY AB', 'DATE 12.03.2026')): s.text('title', words, (x1 + 6500, y1 - k * 700))
    if 'elevation' in extra:                               # on the layers of the plan, as is often done
        o = x1 + 6000
        for q in ((0, 0, 9000, 200), (0, 200, 200, 3000), (8800, 200, 9000, 3000), (0, 2800, 9000, 3000)): s.line('wall', *((o + x, y) for x, y in box(*q).exterior.coords[:-1]), close=True)
        for k in (1500, 5500): s.line('window', (o + k, 900), (o + k + 1800, 900), (o + k + 1800, 2100), (o + k, 2100), close=True)
        s.text('text', 'NORTH ELEVATION', (o + 4500, 3500))
    if 'site' in extra:
        for k in (3000, 3150): s.line('wall', (-k, -k), (x1 + k, -k), (x1 + k, y1 + k), (-k, y1 + k), close=True)
    return s


def flip(p): return p[0], -p[1]


def arc_of(c, a, b):
    """Radius, and the two angles anticlockwise, for points with y up."""
    s, e = (math.degrees(math.atan2(p[1] - c[1], p[0] - c[0])) for p in (a, b))
    if (e - s) % 360 > 180: s, e = e, s
    return math.dist(c, a), s % 360, e % 360


def to_dxf(sheet, how, path):
    names = LAYERS[how['layers']]
    doc = ezdxf.new('R2010', setup=True)
    doc.units = how['says']
    for i, n in enumerate(sorted(set(names.values()))):
        if n not in doc.layers: doc.layers.add(n, color=i % 7 + 1)
    space = doc.modelspace()
    target = doc.blocks.new('House') if 'one block' in how['extra'] else space
    blocks = [0]

    def put(things, to, inside=False):
        for what, kind, *a in things:
            look = dict(layer='0' if inside else names[kind])
            if what == 'line': to.add_line(flip(a[0]), flip(a[1]), dxfattribs=look)
            elif what == 'poly': to.add_lwpolyline([flip(p) for p in a[0]], close=a[1], dxfattribs=look | (dict(const_width=a[2]) if a[2] else {}))
            elif what == 'arc': c = flip(a[0]); r, s, e = arc_of(c, flip(a[1]), flip(a[2])); to.add_arc(c, r, s, e, dxfattribs=look)
            elif what == 'bulge':
                c, shut, far = map(flip, a)
                turn = (shut[0] - c[0]) * (far[1] - c[1]) - (shut[1] - c[1]) * (far[0] - c[0])
                to.add_lwpolyline([(*shut, math.tan(math.pi / 8) * (1 if turn > 0 else -1)), (*far, 0)], format='xyb', dxfattribs=look)
            elif what == 'mline': to.add_mline([flip(a[0]), flip(a[1])], dxfattribs=look | dict(scale_factor=a[2], justification=1))
            elif what == 'fill':
                h = to.add_hatch(color=8, dxfattribs=look)
                if a[1]: h.set_pattern_fill(a[1], scale=20)
                for ring in (a[0].exterior, *a[0].interiors): h.paths.add_polyline_path([flip(p) for p in ring.coords[:-1]], is_closed=True, flags=1 if ring is a[0].exterior else 16)
            elif what == 'text':
                words, spot, high, style = a
                if style == 'mtext': to.add_mtext('\\P'.join(words.split('\n')), dxfattribs=look | dict(char_height=high, attachment_point=5, insert=flip(spot)))
                else: to.add_text(words, height=high, dxfattribs=look).set_placement(flip(spot), align=TextEntityAlignment.LEFT if style == 'left' else TextEntityAlignment.MIDDLE_CENTER)
            elif what == 'tag':
                word, number, area, spot = a
                if 'Room Tag' not in doc.blocks:
                    tag = doc.blocks.new('Room Tag')
                    tag.add_lwpolyline([(-700, -450), (700, -450), (700, 350), (-700, 350)], close=True)
                    for key, y in (('NUMBER', 200), ('NAME', -50), ('AREA', -300)): tag.add_attdef(key, (0, y), height=150)
                ref = to.add_blockref('Room Tag', flip(spot), dxfattribs=look)
                for key, value, y in (('NUMBER', number, 200), ('NAME', word, -50), ('AREA', area, -300)):
                    ref.add_attrib(key, value, (0, 0), dxfattribs=dict(height=150)).set_placement((spot[0], -spot[1] + y), align=TextEntityAlignment.MIDDLE_CENTER)
            elif what == 'block':                          # drawn around its own corner, and put in its place
                blocks[0] += 1
                name, inner = a
                b = doc.blocks.new(f'{name} {blocks[0]}') if name else doc.blocks.new_anonymous_block()
                put(inner.things, b, True)
                corner = b.query('LINE')[0].dxf.start
                b.block.dxf.base_point = corner
                to.add_blockref(b.name, corner, dxfattribs=look)
    put(sheet.things, target)
    if target is not space: space.add_blockref('House', (0, 0), dxfattribs=dict(layer='0'))
    from ezdxf.math import Matrix44
    k = 1 / UNIT[how['units']]
    move = Matrix44.chain(Matrix44.scale(k), Matrix44.z_rotate(math.radians(how['turn'])), Matrix44.translate(how['shift'][0] * k, how['shift'][1] * k, 0))
    for e in space:
        if e.dxftype() == 'MLINE' or how['units'] != 'mm' or how['turn'] or any(how['shift']): e.transform(move)
    doc.saveas(path)


def to_pdf(sheet, how, path):
    """A page as a CAD program prints it: curves as Béziers, blocks taken apart, text as text."""
    names, k = LAYERS[how['layers']], 72 / 25.4 / how['scale']
    flat = []
    for t in sheet.things: flat += t[3].things if t[0] == 'block' else [t]
    spots = [p for t in flat for p in ([t[2], t[3]] if t[0] == 'line' else t[2] if t[0] == 'poly' else [])]
    x0, y0, x1, y1 = (f(p[i] for p in spots) for f, i in ((min, 0), (min, 1), (max, 0), (max, 1)))
    wide, high = (x1 - x0) * k + 80, (y1 - y0) * k + 80
    P = lambda p: f'{(p[0] - x0) * k + 40:.3f} {high - (p[1] - y0) * k - 40:.3f}'
    kinds = sorted({t[1] for t in flat})
    colours = dict(wall='0 0 0', door='0 .5 0', window='0 0 1', text='.2 .2 .2', dim='1 0 0', furniture='.6 .3 0', grid='.7 .7 .7', title='.4 0 .4', other='.5 .5 0', floor='.8 .8 .6', stair='0 .5 .5')
    weights = dict(wall=1.4, door=.5, window=.7, furniture=.35, grid=.2, dim=.25, title=1, other=.3, floor=.1, stair=.4, text=.3)
    body = []
    for kind in kinds:
        ink = colours[kind] if how['weights'] == 'colour' else '0 0 0'
        if how['ocg']: body.append(f'/OC /L{kinds.index(kind)} BDC')
        body.append(f'{ink} RG {ink} rg {weights[kind] if how["weights"] != "same" else .5} w')
        for what, own, *a in flat:
            if own != kind: continue
            if what == 'line': body.append(f'{P(a[0])} m {P(a[1])} l S')
            elif what == 'poly': body.append(f'{P(a[0][0])} m ' + ' '.join(f'{P(p)} l' for p in a[0][1:]) + (' s' if a[1] else ' S'))
            elif what == 'arc':
                c, p, q = a
                r = math.dist(c, p); swing = math.radians((arc_of(c, p, q)[2] - arc_of(c, p, q)[1]) % 360)
                t = 4 / 3 * math.tan(swing / 4)
                turn = 1 if (p[0] - c[0]) * (q[1] - c[1]) - (p[1] - c[1]) * (q[0] - c[0]) > 0 else -1
                one = (p[0] - turn * t * (p[1] - c[1]), p[1] + turn * t * (p[0] - c[0])); two = (q[0] + turn * t * (q[1] - c[1]), q[1] - turn * t * (q[0] - c[0]))
                body.append(f'{P(p)} m {P(one)} {P(two)} {P(q)} c S')
            elif what == 'fill':
                grey = '0 0 0' if 'outline' not in how['walls'] else '.6 .6 .6'
                rings = ' '.join(f'{P(r.coords[0])} m ' + ' '.join(f'{P(p)} l' for p in r.coords[1:-1]) + ' h' for r in (a[0].exterior, *a[0].interiors))
                body.append(f'q {grey} rg {rings} f* Q')
            elif what == 'text':
                words, spot, tall, _ = a
                x, y = P(spot).split()
                size = tall * k * 1.4
                body.append(f'BT /F {size:.2f} Tf {float(x) - len(words) * size * .32:.2f} {float(y) - size * .35:.2f} Td ({words.replace("²", "2")}) Tj ET')
        if how['ocg']: body.append('EMC')
    content = zlib.compress('\n'.join(body).encode('latin-1', 'replace'))
    groups = [f'<< /Type /OCG /Name ({names[n]}) >>'.encode() for n in kinds] if how['ocg'] else []
    use = ' '.join(f'/L{i} {6 + i} 0 R' for i in range(len(groups)))
    all_ = ' '.join(f'{6 + i} 0 R' for i in range(len(groups)))
    things = [f'<< /Type /Catalog /Pages 2 0 R /OCProperties << /OCGs [{all_}] /D << >> >> >>'.encode(), b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
              f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {wide:.2f} {high:.2f}] /Resources << /Font << /F 5 0 R >> /Properties << {use} >> >> /Contents 4 0 R >>'.encode(),
              f'<< /Length {len(content)} /Filter /FlateDecode >>\nstream\n'.encode() + content + b'\nendstream', b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>', *groups]
    out, places = b'%PDF-1.5\n', []
    for i, t in enumerate(things):
        places.append(len(out)); out += f'{i + 1} 0 obj\n'.encode() + t + b'\nendobj\n'
    table = len(out)
    path.write_bytes(out + (f'xref\n0 {len(things) + 1}\n0000000000 65535 f \n' + ''.join(f'{n:010} 00000 n \n' for n in places) + f'trailer << /Size {len(things) + 1} /Root 1 0 R >>\nstartxref\n{table}\n%%EOF').encode())


# ---------- comparing
NEAR = 60                                                  # mm that an end of a door or window, or a face of a wall, may be off


def compare(b, m):
    """What of the building is in the plan that was read. Every number is (right, of so many, too many)."""
    t = truth(b)
    f = m.floors[0]
    x0, y0, x1, y1 = t['out'].bounds
    wide, deep = max(p[0] for p in f.outline) - min(p[0] for p in f.outline), max(p[1] for p in f.outline) - min(p[1] for p in f.outline)
    # A plan starts at its outer corner. When an outer wall is lost, or something is taken for one, everything else moves: that is one mistake
    dx, dy = max(((x, y) for x in {0, x1 - wide, (x1 - wide) / 2} for y in {0, y1 - deep, (y1 - deep) / 2}), key=lambda q: (round(translate(f.wall_shape, *q).intersection(t['solid']).area / 1e5), -abs(q[0]) - abs(q[1])))
    got, moved = translate(f.wall_shape, dx, dy), lambda p: (p[0] + dx, p[1] + dy)
    # Openings are counted on their own, so the walls are compared beside them
    holes = unary_union([LineString([o[0], o[1]]).buffer(thickness(b, o[0], o[1]) / 2 + 60, cap_style='square') for o in (*t['doors'], *t['windows'])])
    lost, more = t['solid'].difference(got.buffer(15)).difference(holes), got.difference(t['solid'].buffer(15)).difference(holes)
    res = dict(size=max(abs(wide - x1), abs(deep - y1)), missing=lost.area / t['solid'].area, extra=more.area / t['solid'].area)

    def ends(o):                                           # the two ends on the middle line of its wall
        if o.pose:
            a, c = (o.at[0], (o.at[1] + o.at[3]) / 2), (o.at[2], (o.at[1] + o.at[3]) / 2)
            return moved(o.pose.out(*a)), moved(o.pose.out(*c))
        x, y, c, d = o.at
        return (moved(((x + c) / 2, y)), moved(((x + c) / 2, d))) if d - y > c - x else (moved((x, (y + d) / 2)), moved((c, (y + d) / 2)))
    fits = lambda p, q, o: min(max(math.dist(p, u), math.dist(q, v)) for u, v in (ends(o), ends(o)[::-1])) <= NEAR
    where = lambda p, q: f'{(p[0] + q[0]) / 2:.0f}, {(p[1] + q[1]) / 2:.0f}'
    left, miss = [d for d in f.doors if not d.lift], []
    found = right = 0
    for h, e, side, leaves in t['doors']:
        d = next((d for d in left if fits(h, e, d)), None)
        if not d:
            miss.append('no door at ' + where(h, e)); continue
        left.remove(d); found += 1
        turn = (lambda v: (v[0] * d.pose.c - v[1] * d.pose.s, v[0] * d.pose.s + v[1] * d.pose.c)) if d.pose else (lambda v: v)
        opens = turn(d.leaves[0]['open']) if d.leaves else (0, 0)
        hinges = [moved(d.pose.out(*k['h']) if d.pose else k['h']) for k in d.leaves]
        good = len(d.leaves) == leaves and opens[0] * side[0] + opens[1] * side[1] > .9 and not d.slide and not d.fold
        if good and (leaves == 2 or math.dist(hinges[0], h) < math.dist(hinges[0], e)): right += 1
        else: miss.append('a door that opens another way at ' + where(h, e))
    miss += ['too many: a door at ' + where(*ends(d)) for d in left]
    res['doors'], res['swings'] = (found, len(t['doors']), len(left)), (right, len(t['doors']), 0)
    left, found = list(f.windows), 0
    for p, q in t['windows']:
        w = next((w for w in left if fits(p, q, w)), None)
        if w: left.remove(w); found += 1
        else: miss.append('no window at ' + where(p, q))
    miss += ['too many: a window at ' + where(*ends(w)) for w in left]
    res['windows'] = (found, len(t['windows']), len(left))
    left, found, named = [NS(name=r.name, U=translate(r.U, dx, dy)) for r in f.rooms], 0, 0
    for word, shape in t['rooms'].items():
        r = max(left, key=lambda r: r.U.intersection(shape).area, default=None)
        if r is None or r.U.intersection(shape).area < .93 * r.U.union(shape).area:
            miss.append(f'not the shape of {word}'); continue
        left.remove(r); found += 1
        if r.name.lower() == word.lower(): named += 1
        else: miss.append(f'{word} is called {r.name}')
    res['rooms'], res['names'] = (found, len(t['rooms']), len(left)), (named, len(t['rooms']), 0)
    return res | dict(miss=miss)


def one(job):
    """Draw, import and compare. Returns what was right, or why nothing was read."""
    building, habit, keep = job
    b, how = BUILDINGS[building], HOW | HABITS[habit]
    if 'single' in how['walls']: b = thinner(b)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(keep) / f'{habit} - {building}'.replace(':', ' to ') if keep else Path(tmp)
        folder.mkdir(parents=True, exist_ok=True)
        sheet = draw(building, b, how)
        try:
            if how.get('pdf'):
                to_pdf(sheet, how, folder / 'plan.pdf')
                m = pdf_lines.read((folder / 'plan.pdf').read_bytes(), 'plan.pdf', 1, (0, 0, 1, 1), how['scale'], how['tell'])
            else:
                to_dxf(sheet, how, folder / 'plan.dxf')
                m = dxf.read(folder / 'plan.dxf', override=how['tell'])
        except (dxf.ImportProblem, pdf.PdfError) as e:
            return building, habit, None, 'refused: ' + (str(e).strip().splitlines() or ['no walls'])[0], []
        except Exception as e:
            return building, habit, None, f'CRASH {type(e).__name__}: {e}', []
        dxf.write(m, building, folder)
        try:
            plan = model.load(folder / 'plan.yaml')
        except model.PlanError as e:
            return building, habit, None, 'the draft is not a plan: ' + ' '.join(str(e).split())[:200], m.warn
        except Exception as e:
            return building, habit, None, f'CRASH in the draft {type(e).__name__}: {e}', m.warn
        return building, habit, compare(b, plan), '', m.warn


def perfect(r):
    return r and r['size'] <= 15 and r['missing'] < .02 and r['extra'] < .02 and all(r[k][0] == r[k][1] and not r[k][2] for k in COUNTS)


COUNTS = ('doors', 'swings', 'windows', 'rooms', 'names')


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('words', nargs='*')
    ap.add_argument('--keep', metavar='FOLDER', type=Path)
    ap.add_argument('--building', choices=list(BUILDINGS))
    ap.add_argument('--warnings', action='store_true', help='also print what is wrong with each, and what the importer says about it')
    a = ap.parse_args()
    habits = [h for h in HABITS if not a.words or any(w.lower() in h.lower() for w in a.words)]
    jobs = [(b, h, str(a.keep.resolve()) if a.keep else None) for h in habits for b in BUILDINGS if a.building in (None, b)]
    with ProcessPoolExecutor(max(1, min(6, (os.cpu_count() or 2) - 2))) as pool:
        got = list(pool.map(one, jobs))
    show = lambda rs, k: f'{sum(r[k][0] for r in rs)}/{sum(r[k][1] for r in rs)}' + (f'+{n}' if (n := sum(r[k][2] for r in rs)) else '')
    print(f'{"":46}{"size":>7}{"lost":>6}{"extra":>6}' + ''.join(f'{k:>10}' for k in COUNTS) + '   silent')
    for h in habits:
        rows = [g for g in got if g[1] == h]
        rs = [r for _, _, r, _, _ in rows if r]
        silent = [b for b, _, r, _, warn in rows if r and not perfect(r) and not warn]
        line = f'{h:46}'
        if rs: line += f'{max(r["size"] for r in rs):>7.0f}{max(r["missing"] for r in rs):>6.0%}{max(r["extra"] for r in rs):>6.0%}' + ''.join(f'{show(rs, k):>10}' for k in COUNTS) + (f'   {", ".join(silent)}' if silent else '')
        print(line)
        for b, _, r, why, warn in rows:
            if why: print(f'    {b}: {why}')
            if a.warnings:
                for w in r['miss'] if r else []: print(f'    {b}: {w}')
                for w in warn: print(f'    {b} says: {w}')
    rs = [r for _, _, r, _, _ in got if r]
    good = sum(bool(perfect(r)) for r in rs)
    print(f'\n{len(got)} drawings: {good} read without a mistake, {len(rs) - good} with some, {len(got) - len(rs)} not read')
    if rs: print('Of what was read: ' + ', '.join(f'{k} {show(rs, k)}' for k in COUNTS))


if __name__ == '__main__':
    main()

"""The garden schedule: what to order for the garden, as A3 sheets and as a spreadsheet. The plants and the lights with their number and
height, how many plants a hedge and a flowerbed take, how much there is of each ground, the walls that hold raised ground with the steps up to it, the fence with
its gates, the pools with their water, and the furniture.

Plants of the same name, kind and height share a mark, P1, P2 and so on, and so do lights, L1, L2. The site plan has the same marks.
"""
import csv
import math
import re

from matplotlib.patches import Rectangle
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from . import models, outside, schedule
from .model import ft_in
from .sheetwords import own
from .schedule import BAND, IMP, INK, MUTED, RULE, SQFT, plain

STEP, HEAD, TOP, LOW = 9, 21, 246, 44                       # how high a row is and the head of a list, and where a sheet starts and ends, in mm
HEADS = {'plants': 'PLANTS', 'planting': 'HEDGE AND FLOWERBEDS', 'lights': 'LIGHTS', 'ground': 'GROUND', 'stone': 'RETAINING WALLS, STEPS AND LOW WALLS', 'fence': 'FENCE AND GATES', 'pools': 'POOLS', 'furniture': 'FURNITURE'}
# key, x, align, heading. Those that end in _ft are in blue, as on the other sheets
COLUMNS = {
    'plants': [('mark', 20, 'left', 'MARK'), ('name', 40, 'left', 'PLANT'), ('botanical', 142, 'left', 'BOTANICAL NAME'), ('kind', 246, 'left', 'KIND'), ('height', 316, 'right', 'HEIGHT, MM'), ('height_ft', 352, 'right', 'FT  IN'), ('count', 400, 'right', 'NUMBER')],
    'planting': [('color', 20, 'left', ''), ('name', 40, 'left', 'PLANT'), ('botanical', 142, 'left', 'BOTANICAL NAME'), ('kind', 226, 'left', 'WHERE'), ('length', 300, 'right', 'LENGTH, M'), ('area', 330, 'right', 'AREA, SQ M'), ('apart', 366, 'right', 'APART, MM'), ('count', 400, 'right', 'NUMBER')],
    'lights': [('mark', 20, 'left', 'MARK'), ('name', 40, 'left', 'LIGHT'), ('height', 316, 'right', 'HEIGHT, MM'), ('height_ft', 352, 'right', 'FT  IN'), ('count', 400, 'right', 'NUMBER')],
    'ground': [('color', 20, 'left', ''), ('name', 40, 'left', 'GROUND'), ('place', 142, 'left', 'PLACE'), ('area', 352, 'right', 'AREA, SQ M'), ('area_ft', 400, 'right', 'SQ FT')],
    'fence': [('name', 40, 'left', 'FENCE'), ('height', 246, 'right', 'HEIGHT, MM'), ('width', 282, 'right', 'WIDTH, MM'), ('length', 316, 'right', 'LENGTH, M'), ('length_ft', 352, 'right', 'FT  IN'), ('count', 400, 'right', 'NUMBER')],
    'stone': [('color', 20, 'left', ''), ('name', 40, 'left', 'WHAT'), ('height', 246, 'right', 'HEIGHT, MM'), ('width', 282, 'right', 'WIDTH, MM'), ('length', 316, 'right', 'LENGTH, M'), ('length_ft', 352, 'right', 'FT  IN'), ('count', 400, 'right', 'NUMBER')],
    'pools': [('name', 40, 'left', 'POOL'), ('size', 142, 'left', 'SIZE, M'), ('depth', 226, 'right', 'DEPTH, MM'), ('area', 262, 'right', 'WATER, SQ M'), ('area_ft', 286, 'right', 'SQ FT'), ('volume', 322, 'right', 'WATER, CU M'), ('edge', 364, 'right', 'STONE EDGE, SQ M'), ('count', 400, 'right', 'LIGHT')],
    'furniture': [('name', 40, 'left', 'PIECE'), ('width', 246, 'right', 'WIDTH, MM'), ('long', 282, 'right', 'DEPTH, MM'), ('height', 316, 'right', 'HEIGHT, MM'), ('height_ft', 352, 'right', 'FT  IN'), ('count', 400, 'right', 'NUMBER')]}


def called(name, kind):
    """The everyday name of a plant and its botanical one, which stands behind it in brackets."""
    if not name: return kind, ''                           # a name of its own stays as it is: the botanical one is the same everywhere
    got = re.fullmatch(r'\s*(.*?\S)\s*\(([^()]+)\)\s*', name)
    return (got[1], got[2].strip()) if got else (name.strip(), '')


def groups(m):
    """The plants and the lights that are the same thing to order: (mark, what it is, where each one stands in its list)."""
    out, o = [], m.outside
    for letter, key, words, names in (('P', 'plants', outside.PLANTS, o.lists['plants']), ('L', 'lights', outside.LIGHTS, [None] * len(o.data['lights']))):
        same = {}
        for i, (q, name) in enumerate(zip(o.data[key], names)): same.setdefault((q['type'], (name or '').strip().casefold(), q['h']), []).append(i)
        for n, ((kind, _, high), each) in enumerate(same.items(), 1):
            first, second = map(own, called(names[each[0]], words[kind][0])) if names[each[0]] else called('', words[kind][0])
            out.append((f'{letter}{n}', dict(list=key, name=first, botanical=second, kind=words[kind][0], height=high), each))
    return out


def marks(m):
    """{('plants' or 'lights', place in the list): mark}, for the site plan."""
    return {(q['list'], i): mark for mark, q, each in groups(m) for i in each}


def plants_for(q):
    """How many plants a hedge takes in one row, or a flowerbed in rows as far apart as the plants in them."""
    if q['kind'] == 'hedge': return sum(max(1, math.ceil(run / q['spacing'] - 1e-6)) for run in q['runs'])
    return math.ceil(q['area'] / q['spacing'] ** 2 - 1e-6)


def rows(m):
    """{list: its rows}, without the lists that have nothing. Lengths are in mm, areas in sq m."""
    o, out = m.outside.data, {k: [] for k in HEADS}
    for mark, q, each in groups(m): out[q['list']].append(dict(q, mark=mark, count=len(each)))
    beds, pieces = {}, {}
    for q in m.outside.lists['planted']:
        if q['kind'] == 'flowerbed' and q['area'] < 5000: continue
        first, second = map(own, called(q['plant'], '')) if q['plant'] else ({'hedge': 'Hedge plant', 'flowerbed': 'Flowers'}[q['kind']], '')
        one = beds.setdefault((q['kind'], first.casefold(), second.casefold(), q['spacing'], q['color'].lower(), q['place']), dict(name=first, botanical=second, kind={'hedge': 'Hedge', 'flowerbed': 'Flowerbed'}[q['kind']], place=q['place'], color=q['color'], spacing=q['spacing'], count=0,
                                                                                                                 **{'length' if q['kind'] == 'hedge' else 'area': 0}))
        one['count'] += plants_for(q)
        if q['kind'] == 'hedge': one['length'] += sum(q['runs'])
        else: one['area'] += q['area'] / 1e6
    out['planting'] = list(beds.values())
    for k in m.outside.lists['pieces']:
        about = models.entry(k.model) if isinstance(k.model, str) else {}
        name = about.get('name') or k.type.replace('_', ' ').capitalize(); high = k.opts.get('height') or (about.get('size') or [0, 0])[1] or None
        pieces.setdefault((name, round(k.w), round(k.l), high and round(high)), []).append(k)
    out['furniture'] = [dict(name=name, width=wide, long=long, height=high, count=len(each)) for (name, wide, long, high), each in pieces.items()]
    ground = {}
    for q in [*o['areas'], *([] if o.get('sea') else [o['ground']]), *([dict(type='sand', color=o['shore']['sand'], polys=o['shore']['polys'], name='Beach')] if o.get('shore') else [])]:
        area = sum(Polygon(r[0], r[1:]).area for r in q['polys']) / 1e6
        if area < .005: continue
        key = q['type'], q['color'].lower(), q.get('name')
        ground.setdefault(key, dict(name=outside.GROUNDS[q['type']][0], color=q['color'], place=q.get('name') or '', area=0))['area'] += area
    lists = m.outside.lists; steps = {}; walls = {}
    out['ground'] = list(ground.values())
    if lists['steps']: out['ground'].append(dict(name='Garden steps', color='#c9c2b4', place='', area=sum(g.area for q in lists['steps'] for _, g in q['treads']) / 1e6))
    for (high, colour), long in sorted(lists['held'].items(), key=lambda q: -q[0][0]): out['stone'].append(dict(name='Retaining wall', color=colour, height=high, width=None, length=long, count=None))
    for q in lists['steps']: steps.setdefault((q['count'], q['rise'], q['wide'], q['long'], q['color'] or '#c9c2b4', bool(q.get('curved'))), []).append(q)
    for (n, rise, wide, long, colour, curved), each in steps.items(): out['stone'].append(dict(name=f'{n} curved steps up' if curved else f'{n} steps up', color=colour, height=rise, width=wide, length=long, count=len(each)))
    for q in lists['low_walls']:
        a, b, c = list(q['shape'].minimum_rotated_rectangle.exterior.coords)[:3]; thick, long = sorted((math.dist(a, b), math.dist(b, c)))
        walls.setdefault((round(q['height'] + q['foot']), round(thick), round(long), q['color'], q['finish']), []).append(q)
    for (high, thick, long, colour, finish), each in walls.items(): out['stone'].append(dict(name='Low wall with boards' if finish == 'boards' else 'Low wall', color=colour, height=high, width=thick, length=long, count=len(each)))
    if f := o['fence']:
        highs = f.get('highs', [f['height']] * len(f['paths']))
        for high in sorted({*highs}, reverse=True): out['fence'].append(dict(name=outside.FENCES[f['type']][0], height=high, length=sum(LineString(p).length for p, h in zip(f['paths'], highs) if h == high), width=None, count=None))
        gates = m.outside.lists['gates']
        for wide in sorted({*gates}): out['fence'].append(dict(name='Gate', height=None, length=None, width=wide, count=gates.count(wide)))
    for q in o['pools']:
        g = max((Polygon(r[0], r[1:]) for r in q['water']), key=lambda g: g.area); a, b, c, d = g.bounds; x, y = g.centroid.coords[0]
        deep = -(q['plane'][0] + q['plane'][1] * x + q['plane'][2] * y)      # the floor is flat, so its middle has the usual depth
        low, high = q['depth']; full, over = g.area / 1e6 * max(0, deep - (top := q.get('fall', outside.WATER))) / 1e3, Polygon()
        for t in q.get('treads', ()):                       # where a step or a bench stands there is no water
            k = unary_union([Polygon(r[0], r[1:]).buffer(0) for r in t['polys']]).difference(over); over = over.union(k)
            if not k.is_empty: full -= k.area / 1e9 * max(0, -(q['plane'][0] + q['plane'][1] * k.centroid.x + q['plane'][2] * k.centroid.y) - max(t['z'], top))
        out['pools'].append(dict(name=q['name'] or f'Pool on {m.floors[q["level"]].title or "the floor"}', across=c - a, down=d - b, shallow=low, deep=high, area=g.area / 1e6, volume=full, edge=sum(Polygon(r[0], r[1:]).area for r in q['edge']) / 1e6, lit=bool(q.get('lit'))))
    return {k: v for k, v in out.items() if v}


def wanted(m):
    """Whether there is anything to order. A roof alone, on a lawn, needs no list."""
    o = m.outside and m.outside.data
    return bool(o and (o['areas'] or o['pools'] or o['plants'] or o['lights'] or o['fence'] or o.get('low_walls') or m.outside.lists['steps'] or m.outside.lists['pieces']))


def said(key, q):
    """The words of a row on the sheet."""
    n = lambda v, f='{:.0f}': '' if v is None else f.format(v)
    out = {k: v for k, v in q.items() if isinstance(v, str)} | {k: n(q[k]) for k in ('height', 'width', 'long', 'count') if k in q}
    if q.get('height') is not None: out['height_ft'] = ft_in(q['height'])
    if q.get('length') is not None: out |= dict(length=f'{q["length"] / 1000:,.1f}', length_ft=ft_in(q['length']))
    if 'area' in q: out |= dict(area=f'{q["area"]:,.2f}', area_ft=f'{q["area"] * SQFT:,.0f}')
    if key == 'planting': out |= dict(kind=q['place'] or q['kind'], apart=f'{q["spacing"]:.0f}')
    if key == 'pools':
        out |= dict(size=f'{q["across"] / 1000:.2f} × {q["down"] / 1000:.2f}', depth=f'{q["shallow"]:.0f}' + (f' to {q["deep"]:.0f}' if q['deep'] != q['shallow'] else ''), volume=f'{q["volume"]:,.1f}', edge=f'{q["edge"]:,.2f}' if q['edge'] else '–', count='Yes' if q['lit'] else '–')
    return out


def sheets(lists):
    """The rows on each sheet, as [(list, whether it goes on from the sheet before, rows)]. A head never stands without a row under it."""
    pages, y = [[]], TOP
    for key, all_ in lists.items():
        more = False
        while all_:
            fits = int((y - LOW - HEAD) // STEP)
            if fits < min(2, len(all_)): pages.append([]); y = TOP; continue
            pages[-1].append((key, more, all_[:fits])); y -= HEAD + STEP * len(all_[:fits]); all_, more = all_[fits:], True
    return pages


def sheet(m, page, n, pages, total):
    fig, ax, text, line, mark = schedule.frame(m, 'Garden schedule', n, pages, area=False)
    y = TOP
    for key, more, all_ in page:
        text(HEADS[key] + ('  ·  continued' if more else ''), 20, y - 4, 9, weight='bold')
        if not more and key in total: text(total[key], 400, y - 4, 8, MUTED, ha='right')
        ax.add_patch(Rectangle((18, y - 15.5), 384, 7, facecolor=BAND, edgecolor='none'))
        for _, x, ha, label in COLUMNS[key]: text(label, x, y - 12, 6.5, MUTED, ha=ha, weight='bold')
        y -= 16
        for q in all_:
            words = said(key, q)
            for col, x, ha, _ in COLUMNS[key]:
                if col == 'color': ax.add_patch(Rectangle((x, y - 6.7), 12, 4.6, facecolor=q['color'], edgecolor=RULE, lw=.4)); continue
                t = text(schedule.clip(words.get(col, ''), 46), x, y - STEP / 2, 8, IMP if col.endswith('_ft') else INK, ha=ha, weight='bold' if col == 'mark' else 'normal')
                if col == 'botanical': t.set_fontstyle('italic')
            y -= STEP; line(18, y, 402, y, RULE, .4)
        y -= HEAD - 16
    line(18, 36, 402, 36, RULE, .4)
    schedule.foot(text, mark, ['The marks are on the site plan. Heights are those of the drawing: agree the size to plant with the nursery. A hedge is counted as one row, a flowerbed as a grid, with the plants as far apart as it says.',
                               'Areas are what shows, without the building and what lies on top. The height of a wall is from the lowest ground beside it, without its footing. Water is measured 100 mm under the edge of a pool, or 20 mm where it runs over. Add for cutting and waste.'])
    return fig


def write(m, out, stem):
    """PDF, PNG and CSV, for a garden that has something to order."""
    if not wanted(m): return None
    lists = rows(m); pages = sheets(lists)
    total = {k: f'{sum(q["count"] for q in lists[k])} in all' for k in ('plants', 'planting', 'lights', 'furniture') if k in lists}
    if 'ground' in lists: total['ground'] = f'{sum(q["area"] for q in lists["ground"]):,.1f} sq m in all'
    pdf = schedule.book((sheet(m, page, i, len(pages), total) for i, page in enumerate(pages, 1)), out, stem)
    r = lambda v, n: '' if v is None else f'{v:.{n}f}'
    with (out / f'{stem}.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['list', 'mark', 'name', 'botanical_name', 'kind', 'place', 'colour', 'number', 'height_mm', 'width_mm', 'length_m', 'area_sqm', 'area_sqft', 'depth_mm', 'deepest_mm', 'water_m3', 'edge_sqm', 'lit', 'spacing_mm'])
        for key, all_ in lists.items():
            for q in all_:
                pool = key == 'pools'
                w.writerow([key, q.get('mark', ''), plain(q['name']), plain(q.get('botanical', '')), q.get('kind', ''), plain(q.get('place', '')), q.get('color', ''), 1 if pool else r(q.get('count'), 0),
                            r(q.get('height'), 0), r(q.get('width'), 0), r(q['length'] / 1000, 2) if q.get('length') is not None else '', r(q.get('area'), 2), r(q['area'] * SQFT, 1) if 'area' in q else '',
                            r(q.get('shallow', q.get('long')), 0), r(q.get('deep'), 0), r(q.get('volume'), 1), r(q.get('edge'), 2), ('yes' if q['lit'] else 'no') if pool else '', r(q.get('spacing'), 0)])
    return pdf

"""The cabinet list: every cabinet of the kitchens and fitted furniture with its mark and size, as an A3 sheet and as a spreadsheet."""
import csv

from matplotlib.patches import Rectangle

from . import cabinets, joinery, schedule
from .schedule import BAND, INK, MUTED, RULE, plain

STEP, FIRST, LAST = 7.2, 232, 42                           # from line to line, the first line and the lowest one, in mm on the sheet
COLUMNS = [('mark', 20, 'left', 'NO.'), ('cabinet', 38, 'left', 'CABINET'), ('made', 100, 'left', 'MADE WITH'), ('width', 196, 'right', 'WIDTH'), ('height', 222, 'right', 'HEIGHT'),
           ('depth', 248, 'right', 'DEPTH'), ('doors', 274, 'right', 'DOORS'), ('drawers', 302, 'right', 'DRAWERS'), ('colour', 324, 'left', 'COLOUR')]


def named(colour):
    """The colour for the spreadsheet, after the wood or stone that has it."""
    return f'{colour.made} {colour}' if getattr(colour, 'made', '') else colour


def cabinet(u, r):
    """One cabinet as the words and numbers of the list."""
    seen = [f for c in {id(c): c for v in r.views for c in v.corners if c.unit is u}.values() for f in c.faces] or u.faces
    count = lambda *kinds: sum(f[0] in kinds for f in seen)
    made = [joinery.MADE[u.made['with']]] if 'with' in u.made else []
    if u.made.get('niche'): made.append(f'open niche {u.made["niche"]:g} high')
    if u.name in cabinets.TOWERS and any(f[0] in ('door', 'board') and f[4] > 2220 for f in u.faces): made.append('cupboard above')
    if u.along: made.append(f'{joinery.half_up(u.along)} along the other wall')
    if u.name == 'corner_base' and not count('door'): made.append('closed')
    name = joinery.NAMES.get(u.name) or u.name.rsplit('/', 1)[-1].replace('_', ' ').capitalize()
    return dict(mark=u.mark, cabinet=name, made=', '.join(made), width=joinery.half_up(u.w), height=joinery.half_up(u.h), depth=joinery.half_up(u.deep), doors=count('door', 'glass'), drawers=count('drawer'), colour=u.colour)


def rows(r):
    """The list of one run: ('head', text), ('cabinet', dict) and ('length', dict) lines."""
    out, side = [('head', ' · '.join(filter(None, (r.floor, r.name))) + (f' · hung {r.lift:g} above the floor' if r.lift else ''))], None
    for u in r.units:
        if r.joined and u.side != side: side = u.side; out.append(('side', r.titles[side]))
        out.append(('cabinet', cabinet(u, r)))
    out.append(('side', 'Made to length'))
    for q in r.lengths: out.append(('length', dict(cabinet=q.what, made=q.size + (f' · {r.titles[q.side].lower()}' if r.joined and q.side else ''), width=joinery.half_up(q.long), colour=q.colour)))
    return out if r.lengths else out[:-1]


def split(lines):
    """The lines of each sheet. A heading stays with the line below it."""
    fit, pages, page, side = int((FIRST - LAST) / STEP), [], [], None
    for k, line in enumerate(lines):
        follow = next((n for n, (kind, _) in enumerate(lines[k:]) if kind not in ('head', 'side')), 0)
        if page and len(page) + 1 + follow > fit:
            pages.append(page); page = []
            if line[0] not in ('head', 'side') and side: page = [('side', side + ', continued')]
        page.append(line)
        side = line[1] if line[0] == 'side' else None if line[0] == 'head' else side
    return [*pages, page]


def write(m, out, stem, runs):
    """PDF and PNG of the list, and a CSV with one line for each cabinet."""
    pages = split([line for r in runs for line in rows(r)])
    pdf = schedule.book((sheet(m, page, i, len(pages)) for i, page in enumerate(pages, 1)), out, stem)
    with (out / f'{stem}.csv').open('w', newline='', encoding='utf-8-sig') as f:    # the mark tells Excel that accents are UTF-8
        w = csv.writer(f)
        w.writerow(['floor', 'room', 'for', 'side', 'no', 'item', 'made_with', 'width_mm', 'height_mm', 'depth_mm', 'length_mm', 'doors', 'drawers', 'colour', 'quantity'])
        for r in runs:
            where = [plain(r.floor), plain(r.room), r.item.type + (' island' if r.island else '') + (' (suggested)' if r.item.added else '')]
            for u in r.units:
                c = cabinet(u, r); w.writerow([*where, r.titles[u.side] if r.joined else '', c['mark'], plain(c['cabinet']), c['made'], c['width'], c['height'], c['depth'], '', c['doors'], c['drawers'], named(c['colour']), 1])
            for q in r.lengths: w.writerow([*where, r.titles[q.side] if r.joined and q.side else '', '', q.what, q.size, '', '', '', joinery.half_up(q.long), '', '', named(q.colour), 1])
    return pdf


def sheet(m, page, n, pages):
    fig, ax, text, line, mark = schedule.frame(m, 'Cabinet list', n, pages, area=False)
    ax.add_patch(Rectangle((18, 240), 384, 10, facecolor=BAND, edgecolor='none'))
    for key, x, ha, label in COLUMNS: text(label, x, 245, 7, MUTED, ha=ha, weight='bold')
    y = FIRST
    for kind, v in page:
        if kind == 'head': text(schedule.clip(v, 110), 20, y - .6, 10, weight='bold'); line(18, y - STEP / 2, 402, y - STEP / 2, INK, .6)
        elif kind == 'side': text(v.upper(), 20, y - .6, 6.5, MUTED, weight='bold'); v.startswith('Made to length') and text('LENGTH', 196, y - .6, 6.5, MUTED, ha='right', weight='bold'); line(18, y - STEP / 2, 402, y - STEP / 2, RULE, .4)
        else:
            for key, x, ha, _ in COLUMNS:
                s = v.get(key, '')
                if key == 'colour' and s: ax.add_patch(Rectangle((x, y - 2), 7, 4, facecolor=s, edgecolor=RULE, lw=.4)); x += 10; s = getattr(s, 'made', '') or s
                if key in ('doors', 'drawers') and s == 0: s = '–'
                text(schedule.clip(s, 46), x, y, 8, INK, ha=ha, weight='bold' if key == 'mark' else 'normal')
            line(18, y - STEP / 2, 402, y - STEP / 2, RULE, .3)
        y -= STEP
    line(18, 36, 402, 36, RULE, .4)
    schedule.foot(text, mark, ['Sizes in mm. Heights are without the 30 mm worktop, with the plinth.', 'B base, W wall, T tall, P board, A appliance. The marks are the same on the elevations.'])
    return fig

"""Write a room schedule beside the drawings: names, sizes, areas, finishes and ceiling heights."""
import csv
import matplotlib
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from . import brand, photofinish, railings, sheetwords, wall_finishes
from .model import ft_in
from .sheetwords import own, say

SQFT = 10.7639
INK, MUTED, RULE, BAND, IMP = '#1a1a1a', '#5c5c5c', '#b0b0b0', '#f3f1ec', '#2a6f97'
ROWS, LAST = 13, 12                                      # rooms that fit on one A3 sheet, and on the last one above the totals


def rows(m):
    """One line per room, lowest floor first. A missing room size uses the overall extent and is marked approximate."""
    many, out = len(m.floors) > 1, []
    for f in m.floors:
        for r in f.rooms:
            if r.size:
                (across, ae), (down, de) = r.size
                aa, da = not ae, not de
            else:
                across, down, aa, da = r.box[0], r.box[1], True, True
            # as in the tour: a room's own finish, then that of the whole floor, which also covers the tiled rooms
            kind = str((r.finish or f.finishes.get('floor') or {}).get('kind') or '')
            finish = photofinish.called(kind) or kind.title() or ('Tile' if r.tile else '—')
            if r.level: finish = (finish + ' · ' if finish != '—' else '') + f'{abs(r.level):g} mm ' + ('higher' if r.level > 0 else 'lower')
            if r.railing: finish = (finish + ' · ' if finish != '—' else '') + railings.WORDS[r.railing[0]]      # what guards a balcony
            out.append(dict(floor=f.title if many else '', room=r.name, across=across, down=down, across_approx=aa, down_approx=da, outdoor=r.outdoor,
                            area=r.area, finish=finish, skirting=r.skirting.length if r.skirting else 0, ceiling='sky' if r.sky else tuple(h - r.level for h in r.heights) if r.heights[0] != r.heights[1] else r.heights[0] - r.level))
    return out


def high(heights):
    """2700, or 2200-3600 under a slope, in mm and in feet."""
    if heights == 'sky': return 'open sky', 'open sky'
    a, b = heights if isinstance(heights, tuple) else (heights, heights)
    return (f'{a:g}', ft_in(a)) if a == b else (f'{a:g}-{b:g}', f'{ft_in(a)} - {ft_in(b)}')


def parts(lines):
    """With a balcony or terrace: the areas indoors and outdoors, which come before the total."""
    out = sum(r['area'] for r in lines if r['outdoor'])
    return [('Indoor rooms', sum(r['area'] for r in lines) - out), ('Balconies and terraces', out)] if out else []


def split(lines, last=LAST):
    """The rooms of each sheet. The totals need some room of their own on the last one."""
    pages = [lines[i:i + ROWS] for i in range(0, len(lines), ROWS)] or [[]]
    if len(pages[-1]) > last:
        pages[-1:] = [pages[-1][:last], pages[-1][last:]]
    return pages


def write(m, out, stem):
    """PDF and PNG of the schedule, plus a CSV of the same numbers. Extra sheets are numbered from 2."""
    lines, many = rows(m), len(m.floors) > 1
    boards = sum(r['skirting'] for r in lines)
    pages = split(lines, LAST - bool(parts(lines)) - bool(boards))      # the areas indoors and outdoors take a row more, and so does skirting
    figures = (sheet(m, page, lines, many, i, len(pages)) for i, page in enumerate(pages, 1))
    pdf = book(figures, out, stem)
    with (out / f'{stem}.csv').open('w', newline='', encoding='utf-8-sig') as f:    # the mark tells Excel that accents are UTF-8
        w = csv.writer(f)
        w.writerow(['floor', 'room', 'across_mm', 'down_mm', 'across_approx', 'down_approx', 'across_ft', 'down_ft',
                    'area_sqm', 'area_sqft', 'floor_finish', 'ceiling_mm', 'ceiling_ft', *(['skirting_m'] if boards else [])])
        for r in lines:
            w.writerow([plain(r['floor']), plain(r['room']), r['across'], r['down'], int(r['across_approx']), int(r['down_approx']),
                        mark(r['across'], r['across_approx']), mark(r['down'], r['down_approx']),
                        f"{r['area']:.2f}", f"{r['area'] * SQFT:.1f}", plain(r['finish']), *high(r['ceiling']), *([f"{r['skirting']:.2f}"] if boards else [])])
        rooms = sum(r['area'] for r in lines)
        for name, area in parts(lines):
            w.writerow(['', name, '', '', '', '', '', '', f'{area:.2f}', f'{area * SQFT:.1f}', '', '', ''])
        w.writerow(['', 'Rooms total', '', '', '', '', '', '', f'{rooms:.2f}', f'{rooms * SQFT:.1f}', '', '', ''])
        if boards: w.writerow(['', 'Skirting', *[''] * 11, f'{boards:.2f}'])
        gross = sum(f.gross for f in m.floors)
        w.writerow(['', 'Outline', '', '', '', '', '', '', f'{gross:.2f}', f'{gross * SQFT:.1f}', '', '', ''])
    return pdf


def book(figures, out, stem):
    """All sheets in one PDF, and a picture of each. Extra pictures are numbered from 2."""
    pdf, i = out / f'{stem}.pdf', 0
    with matplotlib.rc_context({'text.parse_math': False, 'pdf.fonttype': 42, **sheetwords.fonts()}):
        with PdfPages(pdf, metadata={'Creator': 'DraftTour'}) as pages:
            for i, fig in enumerate(figures, 1):
                sheetwords.settle(fig)
                pages.savefig(fig)
                fig.savefig(out / (f'{stem}.png' if i == 1 else f'{stem}-{i}.png'))
    while (out / f'{stem}-{i + 1}.png').exists():          # sheets of an earlier, longer one
        (out / f'{stem}-{i + 1}.png').unlink()
        i += 1
    return pdf


def plain(s):
    """A name from the plan that a spreadsheet does not take for a formula."""
    return "'" + s if s.lstrip()[:1] in ('=', '+', '-', '@') else s


def mark(mm, approx):
    return ('~' if approx else '') + ft_in(mm)


def mm_pair(r):
    return f"{'~' if r['across_approx'] else ''}{r['across']}  ×  {'~' if r['down_approx'] else ''}{r['down']}"


def ft_pair(r):
    return f"{mark(r['across'], r['across_approx'])}  ×  {mark(r['down'], r['down_approx'])}"


def frame(m, what, n, pages, area=True):
    """An A3 sheet with its border, name and logo: (fig, ax, text, line, the firm's details)."""
    fig = Figure(figsize=(420 / 25.4, 297 / 25.4), dpi=200, facecolor='white')
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 420), ylim=(0, 297), aspect='auto')
    ax.axis('off')

    def text(s, x, y, size=8, color=INK, ha='left', va='center', weight='normal'):
        return ax.text(x, y, say(s), fontsize=size, color=color, ha=ha, va=va, fontweight=weight, clip_on=False)

    def line(x0, y0, x1, y1, color=INK, lw=.6):
        ax.plot([x0, x1], [y0, y1], color=color, lw=lw, solid_capstyle='butt')

    ax.add_patch(Rectangle((10, 10), 400, 277, fill=False, lw=1.1, edgecolor=INK))
    mark = getattr(m, 'brand', None) or {}
    left = 18 + (brand.stamp(ax, m, 18, 266, 14) + 4 if mark.get('path') else 0)
    title = text(own(m.name.upper()), left, 274, 16, weight='bold')
    wide = title.get_window_extent(fig.canvas.get_renderer()).width / fig.bbox.width * 420
    title.set_fontsize(16 * min(1, (340 - (left - 18)) / max(wide, 1)))    # a long name gets smaller only when it would reach the date
    firm = mark.get('firm')
    text((what + (f'  ·  {firm}' if firm else '')) + (f'  ·  sheet {n} of {pages}' if pages > 1 else ''), left, 262, 9, MUTED)
    if m.date:
        text(own(m.date), 402, 274, 8, MUTED, ha='right')
    gross = sum(f.gross for f in m.floors)
    if area: text(f'Outline  {gross:.0f} sq m  /  {gross * SQFT:.0f} sq ft', 402, 262, 8, MUTED, ha='right')
    line(18, 254, 402, 254, lw=.9)
    return fig, ax, text, line, mark


def sheet(m, page, lines, many, n, pages):
    fig, ax, text, line, mark = frame(m, 'Room schedule', n, pages)
    gross = sum(f.gross for f in m.floors)
    cols = columns(many)
    y = 244
    ax.add_patch(Rectangle((18, y - 10), 384, 16, facecolor=BAND, edgecolor='none'))
    for key, x, ha, label, sub in cols:
        text(label, x, y + 1.5, 7, MUTED, ha=ha, weight='bold')
        if sub:
            text(sub, x, y - 5.5, 6.5, MUTED, ha=ha)
    y = 226
    for i, r in enumerate(page):
        if i % 2:
            ax.add_patch(Rectangle((18, y - 7), 384, 14, facecolor='#fafafa', edgecolor='none'))
        values = {
            'floor': r['floor'], 'room': r['room'],
            'size_mm': mm_pair(r), 'size_ft': ft_pair(r),
            'area_m': f"{r['area']:.2f}", 'area_f': f"{r['area'] * SQFT:.1f}",
            'finish': r['finish'],
            'ceil_mm': high(r['ceiling'])[0], 'ceil_ft': high(r['ceiling'])[1],
        }
        for key, x, ha, *_ in cols:
            color = IMP if key.endswith('_ft') or key == 'size_ft' or key == 'area_f' else INK
            text(clip(values[key], 28 if key == 'room' else 22 if key == 'floor' else 36), x, y, 8, color, ha=ha,
                 weight='bold' if key == 'room' else 'normal')
        line(18, y - 7, 402, y - 7, RULE, .4)
        y -= 14

    if n == pages:
        rooms = sum(r['area'] for r in lines)
        y -= 2
        area_m = next(c for c in cols if c[0] == 'area_m')
        area_f = next(c for c in cols if c[0] == 'area_f')
        for name, area in parts(lines):
            text(name, cols[1][1] if many else cols[0][1], y, 8)
            text(f'{area:.2f}', area_m[1], y, 8, ha=area_m[2])
            text(f'{area * SQFT:.1f}', area_f[1], y, 8, IMP, ha=area_f[2])
            y -= 8
        text('Rooms total', cols[1][1] if many else cols[0][1], y, 8, weight='bold')
        text(f'{rooms:.2f}', area_m[1], y, 8, ha=area_m[2], weight='bold')
        text(f'{rooms * SQFT:.1f}', area_f[1], y, 8, IMP, ha=area_f[2], weight='bold')
        y -= 8
        text('Outline', cols[1][1] if many else cols[0][1], y, 8, MUTED)
        text(f'{gross:.2f}', area_m[1], y, 8, MUTED, ha=area_m[2])
        text(f'{gross * SQFT:.1f}', area_f[1], y, 8, IMP, ha=area_f[2])
        if boards := sum(r['skirting'] for r in lines):
            y -= 8
            text('Skirting', cols[1][1] if many else cols[0][1], y, 8)
            text(f'{boards:.1f} m', area_m[1], y, 8, ha=area_m[2])
            text(f'{boards * 3.28084:.0f} ft', area_f[1], y, 8, IMP, ha=area_f[2])

    line(18, 36, 402, 36, RULE, .4)
    notes = ['Sizes marked ~ were scaled from the image, or are the overall extent of a room with no written size.',
             'Room areas are measured inside the walls. The outline is the outside of the building.']
    foot(text, mark, notes)
    return fig


def foot(text, mark, notes):
    notes = notes + brand.site_note(mark) + list(map(own, brand.wrap(mark.get('disclaimer', ''), 240)))
    step = 5.5 if len(notes) < 4 else min(4.5, 15.5 / (len(notes) - 1))
    for i, s in enumerate(notes):
        text(s, 18, 28 - step * i, 7, MUTED)


def wall_rows(m):
    """One line per finish on a wall, lowest floor first. The mark is the one on the floor plan."""
    many = len(m.floors) > 1
    return [dict(floor=f.title if many else '', mark=f'WF{w.n}', room=w.room.name, finish=wall_finishes.words(w), colors=[c for c in (w.color, w.second) if c],
                 low=w.low, high=w.high, area=w.area) for f in m.floors for w in f.wall_finishes if w.runs] + \
           [dict(floor=f.title if many else '', mark=f'N{q.n}', room=q.room.name if q.room else '', finish=wall_finishes.words(q.lining), colors=[c for c in (q.lining.color, q.lining.second) if c],
                 low=q.sill, high=q.head, area=q.lining.area) for f in m.floors for q in f.niches if q.lining]      # the lining of a niche


def walls(m, out, stem):
    """PDF, PNG and CSV of the finishes on walls, for a plan that has any."""
    lines, many = wall_rows(m), len(m.floors) > 1
    if not lines:
        return None
    pages = split(lines)
    pdf = out / f'{stem}.pdf'
    with matplotlib.rc_context({'text.parse_math': False, 'pdf.fonttype': 42, **sheetwords.fonts()}):
        with PdfPages(pdf, metadata={'Creator': 'DraftTour'}) as book:
            for i, page in enumerate(pages, 1):
                fig = wall_sheet(m, page, lines, many, i, len(pages)); sheetwords.settle(fig)
                book.savefig(fig)
                fig.savefig(out / (f'{stem}.png' if i == 1 else f'{stem}-{i}.png'))
    with (out / f'{stem}.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['floor', 'mark', 'room', 'finish', 'colour', 'from_mm', 'to_mm', 'area_sqm', 'area_sqft'])
        for r in lines:
            w.writerow([plain(r['floor']), r['mark'], plain(r['room']), plain(r['finish']), ' / '.join(r['colors']), f"{r['low']:g}", f"{r['high']:g}", f"{r['area']:.2f}", f"{r['area'] * SQFT:.1f}"])
        total = sum(r['area'] for r in lines)
        w.writerow(['', '', 'Total', '', '', '', '', f'{total:.2f}', f'{total * SQFT:.1f}'])
    return pdf


def wall_sheet(m, page, lines, many, n, pages):
    fig, ax, text, line, mark = frame(m, 'Wall finishes', n, pages)
    shift = 34 if many else 0
    cols = [('mark', 20, 'left', 'MARK', ''), *([('floor', 40, 'left', 'FLOOR', '')] if many else []), ('room', 44 + shift, 'left', 'ROOM', ''),
            ('finish', 124 + shift, 'left', 'FINISH', ''), ('colors', 236, 'left', 'COLOUR', ''), ('height', 296, 'left', 'HEIGHT', 'mm above the floor'),
            ('area_m', 372, 'right', 'AREA', 'sq m'), ('area_f', 400, 'right', '', 'sq ft')]
    y = 244
    ax.add_patch(Rectangle((18, y - 10), 384, 16, facecolor=BAND, edgecolor='none'))
    for key, x, ha, label, sub in cols:
        text(label, x, y + 1.5, 7, MUTED, ha=ha, weight='bold')
        if sub:
            text(sub, x, y - 5.5, 6.5, MUTED, ha=ha)
    y = 226
    for i, r in enumerate(page):
        if i % 2:
            ax.add_patch(Rectangle((18, y - 7), 384, 14, facecolor='#fafafa', edgecolor='none'))
        values = dict(r, colors=' / '.join(r['colors']), height=f"{r['low']:g}  –  {r['high']:g}", area_m=f"{r['area']:.2f}", area_f=f"{r['area'] * SQFT:.1f}")
        for key, x, ha, *_ in cols:
            if key == 'colors':
                wide = 9 / len(r['colors'])
                for k, c in enumerate(r['colors']): ax.add_patch(Rectangle((x + k * wide, y - 3), wide, 6, facecolor=c, edgecolor=RULE, lw=.4))
                x += 12
            text(clip(values[key], 26 if key == 'room' else 22 if key == 'floor' else 38), x, y, 8, IMP if key == 'area_f' else INK, ha=ha,
                 weight='bold' if key == 'mark' else 'normal')
        line(18, y - 7, 402, y - 7, RULE, .4)
        y -= 14
    if n == pages:
        total = sum(r['area'] for r in lines)
        text('Total', cols[1][1], y - 2, 8, weight='bold')
        text(f'{total:.2f}', 372, y - 2, 8, ha='right', weight='bold')
        text(f'{total * SQFT:.1f}', 400, y - 2, 8, IMP, ha='right', weight='bold')
    line(18, 36, 402, 36, RULE, .4)
    foot(text, mark, ['Areas are of the finish itself, without doors and windows. Each mark is on the floor plan, beside the wall.',
                         'Colours are a guide to the tone, not a paint reference.'])
    return fig


def columns(many):
    """key, x, align, heading, subheading. Feet sit under the millimetre figures, as on the CAD sheet."""
    if many:
        return [('floor', 20, 'left', 'FLOOR', ''), ('room', 62, 'left', 'ROOM', ''),
                ('size_mm', 128, 'left', 'SIZE', 'mm'), ('size_ft', 188, 'left', '', 'ft  in'),
                ('area_m', 268, 'right', 'AREA', 'sq m'), ('area_f', 292, 'right', '', 'sq ft'),
                ('finish', 304, 'left', 'FINISH', ''),
                ('ceil_mm', 368, 'right', 'CEILING', 'mm'), ('ceil_ft', 400, 'right', '', 'ft  in')]
    return [('room', 20, 'left', 'ROOM', ''),
            ('size_mm', 92, 'left', 'SIZE', 'mm'), ('size_ft', 168, 'left', '', 'ft  in'),
            ('area_m', 268, 'right', 'AREA', 'sq m'), ('area_f', 294, 'right', '', 'sq ft'),
            ('finish', 308, 'left', 'FINISH', ''),
            ('ceil_mm', 368, 'right', 'CEILING', 'mm'), ('ceil_ft', 400, 'right', '', 'ft  in')]


def clip(s, n):
    s = say(s if isinstance(s, str) else str(s))
    return own(s) if sheetwords.foreign() else s if len(s) <= n else s[:n - 1] + '…'

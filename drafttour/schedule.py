"""Write a room schedule beside the drawings: names, sizes, areas, finishes and ceiling heights."""
import csv
import matplotlib
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from . import brand, railings
from .model import ft_in

SQFT = 10.7639
INK, MUTED, RULE, BAND, IMP = '#1a1a1a', '#5c5c5c', '#b0b0b0', '#f3f1ec', '#2a6f97'
ROWS, LAST = 13, 12                                      # rooms that fit on one A3 sheet, and on the last one above the totals


def rows(m):
    """One line per room, lowest floor first. A missing room size uses the overall extent and is marked approximate."""
    many, out = len(m.floors) > 1, []
    for f in m.floors:
        # as in the tour, where a finish for the whole floor also covers the tiled rooms
        kind = str((f.finishes.get('floor') or {}).get('kind') or '')
        for r in f.rooms:
            if r.size:
                (across, ae), (down, de) = r.size
                aa, da = not ae, not de
            else:
                across, down, aa, da = r.box[0], r.box[1], True, True
            finish = kind.title() or ('Tile' if r.tile else '—')
            if r.railing: finish = (finish + ' · ' if finish != '—' else '') + railings.WORDS[r.railing[0]]      # what guards a balcony
            out.append(dict(floor=f.title if many else '', room=r.name, across=across, down=down, across_approx=aa, down_approx=da, outdoor=r.outdoor,
                            area=r.area, finish=finish, ceiling='sky' if r.sky else r.heights if r.heights[0] != r.heights[1] else r.heights[0]))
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


def split(lines):
    """The rooms of each sheet. The totals need some room of their own on the last one."""
    pages = [lines[i:i + ROWS] for i in range(0, len(lines), ROWS)] or [[]]
    last = LAST - 1 if parts(lines) else LAST
    if len(pages[-1]) > last:
        pages[-1:] = [pages[-1][:last], pages[-1][last:]]
    return pages


def write(m, out, stem):
    """PDF and PNG of the schedule, plus a CSV of the same numbers. Extra sheets are numbered from 2."""
    lines, many = rows(m), len(m.floors) > 1
    pages = split(lines)
    pdf = out / f'{stem}.pdf'
    with matplotlib.rc_context({'pdf.fonttype': 42, 'font.family': 'sans-serif', 'font.sans-serif': ['Arial', 'Helvetica', 'DejaVu Sans']}):
        with PdfPages(pdf, metadata={'Creator': 'DraftTour'}) as book:
            for i, page in enumerate(pages, 1):
                fig = sheet(m, page, lines, many, i, len(pages))
                book.savefig(fig)
                fig.savefig(out / (f'{stem}.png' if i == 1 else f'{stem}-{i}.png'))
    old = len(pages) + 1
    while (out / f'{stem}-{old}.png').exists():            # sheets of an earlier, longer schedule
        (out / f'{stem}-{old}.png').unlink()
        old += 1
    with (out / f'{stem}.csv').open('w', newline='', encoding='utf-8-sig') as f:    # the mark tells Excel that accents are UTF-8
        w = csv.writer(f)
        w.writerow(['floor', 'room', 'across_mm', 'down_mm', 'across_approx', 'down_approx', 'across_ft', 'down_ft',
                    'area_sqm', 'area_sqft', 'floor_finish', 'ceiling_mm', 'ceiling_ft'])
        for r in lines:
            w.writerow([r['floor'], r['room'], r['across'], r['down'], int(r['across_approx']), int(r['down_approx']),
                        mark(r['across'], r['across_approx']), mark(r['down'], r['down_approx']),
                        f"{r['area']:.2f}", f"{r['area'] * SQFT:.1f}", r['finish'], *high(r['ceiling'])])
        rooms = sum(r['area'] for r in lines)
        for name, area in parts(lines):
            w.writerow(['', name, '', '', '', '', '', '', f'{area:.2f}', f'{area * SQFT:.1f}', '', '', ''])
        w.writerow(['', 'Rooms total', '', '', '', '', '', '', f'{rooms:.2f}', f'{rooms * SQFT:.1f}', '', '', ''])
        gross = sum(f.gross for f in m.floors)
        w.writerow(['', 'Outline', '', '', '', '', '', '', f'{gross:.2f}', f'{gross * SQFT:.1f}', '', '', ''])
    return pdf


def mark(mm, approx):
    return ('~' if approx else '') + ft_in(mm)


def mm_pair(r):
    return f"{'~' if r['across_approx'] else ''}{r['across']}  ×  {'~' if r['down_approx'] else ''}{r['down']}"


def ft_pair(r):
    return f"{mark(r['across'], r['across_approx'])}  ×  {mark(r['down'], r['down_approx'])}"


def sheet(m, page, lines, many, n, pages):
    fig = Figure(figsize=(420 / 25.4, 297 / 25.4), dpi=200, facecolor='white')
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 420), ylim=(0, 297), aspect='auto')
    ax.axis('off')

    def text(s, x, y, size=8, color=INK, ha='left', va='center', weight='normal'):
        return ax.text(x, y, s, fontsize=size, color=color, ha=ha, va=va, fontweight=weight, clip_on=False)

    def line(x0, y0, x1, y1, color=INK, lw=.6):
        ax.plot([x0, x1], [y0, y1], color=color, lw=lw, solid_capstyle='butt')

    ax.add_patch(Rectangle((10, 10), 400, 277, fill=False, lw=1.1, edgecolor=INK))
    mark = getattr(m, 'brand', None) or {}
    left = 18 + (brand.stamp(ax, m, 18, 266, 14) + 4 if mark.get('path') else 0)
    title = text(m.name.upper(), left, 274, 16, weight='bold')
    wide = title.get_window_extent(fig.canvas.get_renderer()).width / fig.bbox.width * 420
    title.set_fontsize(16 * min(1, (340 - (left - 18)) / max(wide, 1)))    # a long name gets smaller only when it would reach the date
    firm = mark.get('firm')
    text(('Room schedule' + (f'  ·  {firm}' if firm else '')) + (f'  ·  sheet {n} of {pages}' if pages > 1 else ''), left, 262, 9, MUTED)
    if m.date:
        text(m.date, 402, 274, 8, MUTED, ha='right')
    gross = sum(f.gross for f in m.floors)
    text(f'Outline  {gross:.0f} sq m  /  {gross * SQFT:.0f} sq ft', 402, 262, 8, MUTED, ha='right')
    line(18, 254, 402, 254, lw=.9)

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

    line(18, 36, 402, 36, RULE, .4)
    notes = ['Sizes marked ~ were scaled from the image, or are the overall extent of a room with no written size.',
             'Room areas are measured inside the walls. The outline is the outside of the building.']
    notes += brand.site_note(mark) + brand.wrap(mark.get('disclaimer', ''), 240)
    step = 5.5 if len(notes) < 4 else min(4.5, 15.5 / (len(notes) - 1))
    for i, s in enumerate(notes):
        text(s, 18, 28 - step * i, 7, MUTED)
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
    s = str(s)
    return s if len(s) <= n else s[:n - 1] + '…'

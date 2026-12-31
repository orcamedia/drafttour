"""One look for all the windows of a plan, and one for all its doors. What a window or a door says itself goes first.

`window_style` is a word of STYLES, or that word as `style` with a frame, frame_width or glass. A style works out the panes from the size of
each window, so the same word fits a small bathroom window and a wide one in the living room. A window can have a `style` of its own.
`door_style` has what a door can say about its look. The editor has the same sums in editor/openingstyles.js: keep the two alike.
"""
import math
import re

from . import doors, openings, photofinish

# pane: about how wide a pane is. tall: about how high, for the styles with more rows. turn: how the panes open
STYLES = dict(
    grid=dict(name='Black grid', frame='#1d1d1e'),
    picture=dict(name='Large fixed panes', pane=1800, frame='#1d1d1e'),
    casement=dict(name='White casements', pane=750, turn='sides', frame='#f4f3ef', frame_width=55),
    awning=dict(name='Top-hung over fixed glass', pane=1000, turn='top', frame='#f4f3ef', frame_width=50),
    sliding=dict(name='Sliding panes', pane=1200, turn='slide', frame='#3b3d3f', frame_width=50),
    cottage=dict(name='Small white panes', pane=380, tall=420, frame='#f4f3ef', frame_width=35),
    steel=dict(name='Slim black steel', pane=480, tall=620, frame='#1d1d1e', frame_width=25),
    louvre=dict(name='Louvres', pane=700, turn='louvre', frame='#f4f3ef', frame_width=45),
    timber=dict(name='Timber casements', pane=850, turn='sides', frame='#6f4a37', frame_width=80))
VENT = 1300, 650                                           # a top-hung window higher than the first has fixed glass below a light of the second
OWN = 'columns', 'rows', 'opens'                           # with one of these a window has panes of its own
ON_TOP = 'frame', 'frame_width', 'glass'                   # what goes with a style
DOOR = 'finish', 'color', 'relief', 'frame', 'frame_width', 'bars', 'solid_below', 'handle', 'metal'      # what door_style can say
colour = lambda v: isinstance(v, str) and bool(re.fullmatch(r'#[0-9a-fA-F]{6}', v))
near = lambda v: math.floor(v + .5)


def read(v, bad):
    """window_style of a plan: a dict with style, and what goes on top of it, or None."""
    if v is None: return None
    if isinstance(v, str): v = dict(style=v)
    if not isinstance(v, dict) or 'style' not in v or set(v) - {'style', *ON_TOP}:
        bad.append('window_style: write a style, or style with ' + ', '.join(ON_TOP)); return None
    if not isinstance(v['style'], str) or v['style'] not in STYLES: bad.append('window_style: style must be one of ' + ', '.join(STYLES)); return None
    before = len(bad); trimmed(v, 'window_style', bad)
    if not isinstance(v.get('glass', 'clear'), str) or v.get('glass', 'clear') not in openings.GLASS: bad.append('window_style: glass must be ' + ', '.join(openings.GLASS))
    return dict(v) if len(bad) == before else None


def trimmed(v, where, bad):
    if 'frame' in v and not colour(v['frame']): bad.append(f'{where}: frame must be a colour like "#ffffff"')
    wide = v.get('frame_width', 45)
    if not openings.number(wide) or not 20 <= wide <= 150: bad.append(f'{where}: frame_width must be from 20 to 150 mm')


def read_doors(v, bad):
    """door_style of a plan, or {}."""
    if v is None: return {}
    if not isinstance(v, dict) or set(v) - set(DOOR): bad.append('door_style: it can have ' + ', '.join(DOOR)); return {}
    before = len(bad); trimmed(v, 'door_style', bad)
    if 'finish' in v and (not isinstance(v['finish'], str) or v['finish'] not in photofinish.CABINETS): bad.append('door_style: finish must be one of ' + ', '.join(photofinish.CABINETS))
    if 'color' in v and not colour(v['color']): bad.append('door_style: color needs a colour such as "#59645d"')
    if 'relief' in v and (not isinstance(v['relief'], str) or v['relief'] not in doors.RELIEFS): bad.append('door_style: relief must be ' + ', '.join(doors.RELIEFS))
    doors.wrong(v, 'door_style', bad)
    return dict(v) if len(bad) == before else {}


def panes(name, wide, high, frame, still=False):
    """columns, rows and opens of a window of this size. still: nothing in it can open, as under a curved top. None: too small for a frame."""
    q = STYLES[name]
    fits = lambda size, n: size - frame * (n + 1) >= 100 * n
    if not fits(wide, 1) or not fits(high, 1): return None

    def many(size, each):
        n = max(1, min(openings.MOST, near(size / each)))
        while not fits(size, n): n -= 1
        return n
    if name == 'grid':                                     # as a window without a design has them
        cols, rows = max(many(wide, 550 if high > 1800 else 400), 2 if fits(wide, 2) else 1), 4 if high > 1900 else 3 if high > 1000 else 1
        while not fits(high, rows): rows -= 1
        return dict(columns=cols, rows=rows)
    cols, turn = many(wide, q['pane']), None if still else q.get('turn')
    out = dict(columns=cols)
    if 'tall' in q: out['rows'] = many(high, q['tall'])
    if turn == 'sides': out['opens'] = ['left' if i == 0 else 'right' if i == cols - 1 else 'fixed' for i in range(cols)]
    if turn == 'louvre': out['opens'] = ['louvre'] * cols
    if turn == 'slide':                                    # two that pass each other, or four with the middle two sliding to the sides
        cols = out['columns'] = 4 if cols > 2 and fits(wide, 4) else 2 if fits(wide, 2) else 1
        out['opens'] = ['fixed', 'slide_left', 'slide_right', 'fixed'] if cols == 4 else ['slide_right', 'slide_left'] if cols == 2 else ['top']
    if turn == 'top':
        out['opens'] = [['top'] * cols]
        if high > VENT[0]: out['rows'] = [VENT[1], high - VENT[1]]; out['opens'].append(['fixed'] * cols)
    return out


def window(o, plan, wide, high, where='', bad=None):
    """The window with its style worked out into the settings of a design. plan: window_style, as read() gives it. A window of its own
    design, with glass that has joints, or with no glass stays as it is."""
    mine = o.get('style')
    if mine is not None and bad is not None:
        if not isinstance(mine, str) or mine not in STYLES: bad.append(f'{where}: style must be one of ' + ', '.join(STYLES)); mine = None
        elif odd := [k for k in (*OWN, 'joints') if k in o] + (['glass: none'] if o.get('glass') == openings.NONE else []): bad.append(f'{where}: style says what the panes are. Leave out {" and ".join(odd)}')
    out = {k: v for k, v in o.items() if k != 'style'}
    if any(k in o for k in (*OWN, 'joints')) or o.get('glass') == openings.NONE or not (mine or plan): return out
    name = mine or plan['style']
    said = {**({k: v for k, v in plan.items() if k in ON_TOP} if plan and not mine else {}), **{k: o[k] for k in ON_TOP if k in o}}
    if name == 'grid' and not said: return out             # the usual window
    look = {k: STYLES[name][k] for k in ('frame', 'frame_width') if k in STYLES[name]} | said
    frame = look.get('frame_width', openings.WIDE)
    made = panes(name, wide, high, frame, 'arch' in o or 'shape' in o or 'over' in o) if openings.number(frame) else None
    return {**out, **made, **look} if made else out


def door(o, plan, trim=None):
    """The door with what door_style says and the door does not. trim: the frame colour of the windows, which a glass door takes too.
    Returns it with the names of what it took over."""
    if o.get('passage') or not (plan or trim): return o, ()
    glass = o.get('glass', o.get('slide') == 'panel' or bool(o.get('double')) and not o.get('fold') and not ('finish' in o or 'color' in o))
    if glass:
        more = {k: plan[k] for k in ('frame', 'frame_width', 'bars', 'solid_below') if k in plan and k not in o}
        if trim and 'frame' not in more and 'frame' not in o: more['frame'] = trim
    else:
        more = {} if 'finish' in o or 'color' in o else {k: plan[k] for k in ('finish', 'color') if k in plan}
        if 'relief' in plan and 'relief' not in o and not o.get('fold') and o.get('slide') != 'panel': more['relief'] = plan['relief']
    more |= {k: plan[k] for k in ('handle', 'metal') if k in plan and k not in o}
    return ({**o, **more}, tuple(more)) if more else (o, ())


def trim(plan):
    """The frame colour that glass doors take from the windows, or None."""
    return None if not plan or plan['style'] == 'grid' and 'frame' not in plan else plan.get('frame', STYLES[plan['style']]['frame'])

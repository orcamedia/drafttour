"""What can be set on furniture that DraftTour draws itself, without a model: its height, seats, chairs, headboard and pillows."""
from . import tubs

# lowest, highest and usual height in mm. A shelf, a locker and a box have always taken any height
HEIGHTS = dict(desk=(600, 1300, 745), table=(500, 950, 750), coffee_table=(200, 700, 400), cupboard=(600, 6000, 2100), divider=(600, 6000, 1300),
               shelf=(600, 6000, 2100), locker=(600, 6000, 1800), box=(10, 6000, 750), tub=tubs.HEIGHT)
CHECKED = ('desk', 'table', 'coffee_table', 'cupboard', 'divider', 'tub')
HEADBOARD = (300, 1600, 1050)
CHAIRS = dict(desk=('office', 'dining', 'none'), bench=('office', 'dining', 'none'), table=('office', 'dining'))
SEATS = dict(sofa=(1, 10), table=(0, 20), bench=(1, 20), bar=(0, 20))     # what the editor offers


def usual_seats(kind, w):
    """How many seats a piece this wide gets by itself: the cushions of a sofa, the chairs along one side, the places or the stools."""
    return max(1, round((w - 400) / 560 if kind == 'sofa' else w / dict(table=850, bench=1200, bar=480)[kind]))


def problem(o, kind, plain, ceiling):
    """What is wrong with these settings, or nothing. plain: drawn here, with no model and no compartments."""
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    if kind in CHECKED and plain and 'height' in o:
        low, high, _ = HEIGHTS[kind]
        high = min(high, ceiling)
        if not number(o['height']) or not low <= o['height'] <= high: return f'height must be from {low} to {high:g} mm'
    for key in ('headboard', 'pillows'):
        if key in o and (kind != 'bed' or not plain): return f'{key} is for a bed without a model'
    if 'headboard' in o and (not number(o['headboard']) or o['headboard'] != 0 and not HEADBOARD[0] <= o['headboard'] <= HEADBOARD[1]):
        return f'headboard must be a height from {HEADBOARD[0]} to {HEADBOARD[1]} mm, or 0 for none'
    if 'pillows' in o and (type(o['pillows']) is not int or not 0 <= o['pillows'] <= 2): return 'pillows must be 0, 1 or 2'
    if o.get('chairs', 'office') not in ('office', 'dining', 'none'): return 'chairs must be office or dining, or none at a desk or a bench'
    if o.get('chairs') == 'none' and (kind not in ('desk', 'bench') or not plain): return 'chairs: none is for a desk or a bench. A table without chairs has seats: 0'


def settle(opts, kind):
    """Leave out what a piece is anyway, so that the plan keeps the light it has."""
    if opts.get('headboard') == HEADBOARD[2]: del opts['headboard']
    if kind in CHECKED and opts.get('height') == HEIGHTS[kind][2]: del opts['height']


def drawn(item):
    """Does the 3D model draw this item other than it always did?"""
    if item.get('model') or item.get('units') or item.get('parametric'): return False
    kind = item['type']
    return 'headboard' in item or 'pillows' in item or kind in CHECKED and 'height' in item or kind == 'sofa' and 'seats' in item \
        or kind in ('desk', 'bench') and item.get('chairs', 'office') != 'office'

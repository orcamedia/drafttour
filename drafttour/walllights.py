"""A light on a wall: a metal tube with a thinner piece at its foot. It lights the wall above it, below it and behind it."""

from . import lights

USUAL = dict(height=650, above_floor=1250, metal='brass', shine='around', tone='warm', beam='even')      # above_floor is its lower end
METALS = 'brass', 'black', 'chrome'
SHINES = 'around', 'both', 'up', 'down'                  # around: up, down and softly at the wall behind it
TONES = 'warm', 'neutral', 'cool'
BEAMS = lights.BEAMS
LIMITS = dict(width=(30, 200), depth=(60, 400), height=(150, 2400))
GAP = 15                                                 # at least this between the tube and the wall
PLACE = 60, 110                                          # as Studio adds one


def problem(item, width, depth, ceiling):
    sizes = dict(width=width, depth=depth, height=item.get('height', USUAL['height']))
    for key, (low, high) in LIMITS.items():
        if type(sizes[key]) not in (int, float) or not low <= sizes[key] <= high: return f'{key} must be between {low} and {high} mm'
    if depth < width + GAP: return f'its depth must be {width + GAP:g} or more: the tube is {width:g} thick and stands off the wall'
    for key, known in dict(metal=METALS, shine=SHINES, tone=TONES, beam=BEAMS).items():
        if key in item and item[key] not in known: return f'{key} must be {", ".join(known[:-1])} or {known[-1]}'
    low = item.get('above_floor', USUAL['above_floor'])
    if type(low) not in (int, float) or not 0 <= low <= ceiling - sizes['height']: return f'it is {sizes["height"]:g} high, so above_floor must be between 0 and {ceiling - sizes["height"]:g}'


def settings(item):
    """What the tour draws, with the usual look filled in. Without a cone nothing is said about one, so that light made before there were any stays."""
    return {k: item.get(k, v) for k, v in USUAL.items() if k != 'beam' or item.get(k, v) != v}


def parts(w, l):
    """On the plan: the tube at the front, and the arm that holds it. In mm from the middle, y up, the wall at the top."""
    r = w / 2; y = r - l / 2; return dict(tube=(0, y, r), arm=(-w * .2, y + r, w * .2, l / 2))

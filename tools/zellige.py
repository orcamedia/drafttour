"""Draws the tiles of the finish zellige for tools/photofinish.py: small square tiles, glazed and cut by hand.

What makes them look so: no tile lies quite level, so each one catches the light in another place. The glaze is thicker in some places
than in others, and a batch from the kiln has lighter and darker tiles. The edges are chipped by the hammer, and the joints are narrow.
Everything goes around the edges of the picture, so that it repeats. The same numbers always give the same tiles.
"""
import numpy as np

ACROSS = 10                                                 # tiles in one repeat, each way
JOINT = .009                                                # half the width of a joint, as a part of a tile: about 2 mm between tiles of 100 mm


def clouds(rng, n, waves, rough=1.):
    """Soft noise that repeats, from -1 to 1 or so: `waves` is the number of its largest waves across the picture."""
    f = np.hypot(np.fft.fftfreq(n)[:, None], np.fft.fftfreq(n)[None]) * n
    band = np.where(f > 0, np.exp(-(f / waves / 1.6) ** 2) + rough * .05 * np.exp(-(f / waves / 6) ** 2), 0)
    v = np.fft.ifft2(np.fft.fft2(rng.standard_normal((n, n))) * band).real
    return v / v.std() / 2


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def draw(n=2048, seed=11):
    """(colour, normal) as numbers from 0 to 1, n pixels each way. The normal has green up the picture, as three.js, Blender and glTF take it."""
    rng = np.random.default_rng(seed)
    at = (np.arange(n) + .5) / n * ACROSS
    x, y = np.meshgrid(at, at)
    i, j = x.astype(int), y.astype(int)
    # one number for each tile, all equally far apart: a tile that stands out would show where the picture repeats
    each = lambda spread: (rng.permutation(np.linspace(-1.6, 1.6, ACROSS ** 2)) * spread).reshape(ACROSS, ACROSS)[j, i]
    u, v = x - i - .5, y - j - .5                                                      # from the middle of the tile, -.5 to .5
    # its outline: each side a little in or out and askew, then nibbled
    ragged = clouds(rng, n, 60) * .005 + clouds(rng, n, 200) * .0015
    side = lambda along, away: .5 - JOINT - np.abs(each(.007)) + each(.012) * along - away + ragged
    inside = np.minimum.reduce([side(v, u), side(v, -u), side(u, v), side(u, -v)])     # how far this spot is from the edge, less than 0 in a joint
    chip = np.maximum(0, clouds(rng, n, 40, 0) - .82) * step(.075, .0, inside)            # a bite out of the glaze, only near an edge
    glazed = step(-.004, .008, inside - chip * .16)

    pool = clouds(rng, n, 24, .2)                                                           # the glaze ran thick here and thin there
    fine = clouds(rng, n, 80)
    tone = 1 + each(.1) + pool * (.04 + np.abs(each(.02))) + fine * .01 + (u * each(.13) + v * each(.13))
    tone *= 1 - .10 * step(.05, .0, inside)                                             # it is darker where it runs over the edge
    pits = step(1.42, 1.6, clouds(rng, n, 230, 0)) * .22                                # pinholes from the kiln
    tone *= 1 - pits
    warm = each(.018) + pool * .008                                                     # and one tile is a touch warmer than the next
    glaze = tone[..., None] * np.stack([1 + warm, np.ones_like(warm), 1 - warm], -1)
    joint = np.array([.60, .585, .56]) * (1 + clouds(rng, n, 260)[..., None] * .05)
    colour = joint + (glaze - joint) * glazed[..., None]

    # heights in tiles: a cushion with a fallen edge, a surface that waves, and the tile as a whole at a slant
    round_ = -.018 * np.exp(-np.maximum(inside, 0) / .028)
    high = round_ + pool * .005 + clouds(rng, n, 44, .1) * .0013 + u * each(.028) + v * each(.028) - pits * .004
    high = np.where(inside > 0, high, -.024) * glazed - .024 * (1 - glazed)
    per = n / ACROSS / 2
    dx, dy = ((np.roll(high, -1, a) - np.roll(high, 1, a)) * per for a in (1, 0))
    turn = np.stack([-dx, dy, np.ones_like(dx)], -1)                                    # y runs down the picture
    turn /= np.linalg.norm(turn, axis=-1, keepdims=True)
    return np.clip(colour / 1.7, 0, 1), turn / 2 + .5

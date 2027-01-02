"""Draws the stones of the finish coral for tools/photofinish.py: a wall of coral stone in lime, as houses in the Maldives have.

What makes it look so: rough lumps of about one size, laid in courses that are never quite straight. Each was broken, so its face is a few
flat planes at a slant. The lime lies deep between them, and here and there it is missing and leaves a dark hole.
Everything goes around the edges of the picture, so that it repeats. The same numbers always give the same stones.
"""
import numpy as np

from zellige import clouds, step

ACROSS, COURSES = 16, 20                                    # stones in one repeat of 1.6 m: 100 mm wide and 80 mm high


def draw(n=2048, seed=5):
    """(colour, normal) as numbers from 0 to 1, n pixels each way, as zellige.draw gives them."""
    rng = np.random.default_rng(seed)
    at = (np.arange(n) + .5) / n
    sway = clouds(rng, n, 5, 0) * .1 + clouds(rng, n, 26, 0) * .07                           # the courses rise and fall, and no edge is straight
    x = at[None] * ACROSS + clouds(rng, n, 26, 0) * .09 + clouds(rng, n, 90, 0) * .02
    y = at[:, None] * COURSES + sway + clouds(rng, n, 90, 0) * .025
    spread = lambda a: (rng.permutation(np.linspace(-1, 1, ACROSS * COURSES)) * a).reshape(COURSES, ACROSS)
    px, py, big = spread(.27), spread(.15), spread(.13)
    row = (np.arange(COURSES) % 2 * .5 + rng.uniform(-.12, .12, COURSES))[:, None]
    # the nearest stone and the next one: how much nearer says how far this spot is from the edge
    first, second, which = np.full((n, n), 9.), np.full((n, n), 9.), np.zeros((n, n), int)
    for dj in (-1, 0, 1):
        j = np.floor(y).astype(int) + dj; J = j % COURSES
        for di in (-1, 0, 1, 2):
            i = np.floor(x - row[J, 0]).astype(int) + di; I = i % ACROSS
            u, v = x - (i + .5 + row[J, 0] + px[J, I]), y - (j + .5 + py[J, I])
            far = (np.abs(u) ** 2.8 + np.abs(v * 1.12) ** 2.8) ** (1 / 2.8) - big[J, I]
            near = far < first
            second = np.where(near, first, np.minimum(second, far)); which = np.where(near, J * ACROSS + I, which); first = np.where(near, far, first)
    each = lambda a: spread(a).ravel()[which]
    inside = (second - first) / 2
    J, I = which // ACROSS, which % ACROSS
    u = (x - (I + .5 + row[J, 0] + px[J, I]) + ACROSS / 2) % ACROSS - ACROSS / 2
    v = (y - (J + .5 + py[J, I]) + COURSES / 2) % COURSES - COURSES / 2

    lump, grain, pores = clouds(rng, n, 40), clouds(rng, n, 170), clouds(rng, n, 260, 0)
    # three planes that each stone was broken along: the lowest of them is its face
    planes = [u * each(.34) + v * each(.34) + each(.07) + .03 * k for k in range(3)]
    face = np.minimum.reduce(planes)
    stone = step(.015, .1, inside + lump * .03)
    lime = .0 + clouds(rng, n, 12) * .05 + grain * .01                                     # how high the lime stands in the joint
    hole = step(.12, .6, clouds(rng, n, 30, .2)) * step(.09, .02, inside + lump * .02)
    pits = step(1.1, 1.6, pores) * stone
    high = (.2 + face * .55 + lump * .022 + grain * .008 - pits * .02) * stone + lime * (1 - stone) * .5 - hole * .26

    tone = (1 + each(.07) + lump * .035 + grain * .03 - pits * .14)[..., None] * (np.array([1, .98, .93]) + each(.013)[..., None] * np.array([1, 0, -1]))
    mortar = np.array([.9, .885, .85]) * (1 + grain[..., None] * .05)
    colour = mortar + (tone - mortar) * stone[..., None]
    colour *= (1 - .3 * step(.075, .0, inside) - .6 * hole)[..., None]                     # little light gets into the joints

    per = n / ACROSS / 2
    dx, dy = ((np.roll(high, -1, a) - np.roll(high, 1, a)) * per for a in (1, 0))
    turn = np.stack([-dx, dy, np.ones_like(dx)], -1)                                        # y runs down the picture
    turn /= np.linalg.norm(turn, axis=-1, keepdims=True)
    # calculated light does not see the relief, so the picture has some of it: light from above, and shade under each stone
    shade = np.clip(1 + .34 * turn[..., 1] - .12 * turn[..., 0], .45, 1.4) * (1 - .3 * step(.16, .02, inside))
    colour *= shade[..., None]
    return np.clip(colour / 1.5, 0, 1), turn / 2 + .5

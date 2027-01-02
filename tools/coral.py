"""Draws the stones of the finish coral for tools/photofinish.py: a wall of coral stone in lime, as houses in the Maldives have.

What makes it look so: broken lumps of about one size, laid in courses. Each course stands on a bed of lime that runs on and on, comes as far out
as the stones and is smeared over their feet. Between two neighbours there is hardly any lime: the gap is a V, open at the top, deep and dark.
Everything goes around the edges of the picture, so that it repeats. The same numbers always give the same stones. Lengths are in mm.
"""
import numpy as np

from zellige import clouds, step

SIZE, COURSES, DEEP = 2400, 23, 50                          # one repeat, the courses in it, and how far the deepest gap is behind the stones


def draw(n=4096, seed=5):
    """(colour, normal, height) as numbers from 0 to 1, n pixels each way, the first two as zellige.draw gives them. A height of 0 is DEEP mm behind 1."""
    rng = np.random.default_rng(seed)
    mm, tall = SIZE / n, SIZE / COURSES
    soft = lambda size, rough=1.: clouds(rng, n, SIZE / size, rough).astype('f4')            # noise with lumps of about this size
    at = ((np.arange(n) + .5) * mm).astype('f4')
    rag, grain = soft(28), soft(7)
    x, y = at[None] + soft(70, 0) * 7 + rag * 3.5 + grain * .8, at[:, None] + soft(420, 0) * 15 + soft(120, 0) * 7 + rag * 2.4 + grain * .6      # no line is straight; y runs down

    inside, face, tone, warm, kind, lean = (np.full((n, n), v, 'f4') for v in (-99, 0, 1, 0, 0, 0))
    for course in range(COURSES):
        wide = []
        while sum(wide) < SIZE - 60: wide.append(rng.choice([rng.uniform(62, 88), rng.uniform(85, 122), rng.uniform(118, 158)], p=[.27, .55, .18]))
        wide = np.array(wide) * SIZE / sum(wide); left = rng.uniform(0, SIZE) + np.cumsum(wide) - wide
        for w, x0 in zip(wide, left):
            h = tall - rng.uniform(13, 21); foot = (course + 1) * tall - rng.uniform(1, 9); mid = np.array([x0 + w / 2, foot - h / 2])
            a, b = w / 2 - rng.uniform(0, 3.5), h / 2
            slope = [rng.choice([rng.uniform(-.06, .1), rng.uniform(.14, .48)], p=[.5, .5]) for _ in (0, 1)]         # each side leans in towards the top, half of them a lot
            sides = [(-1, -slope[0], a - slope[0] * b * .8), (1, -slope[1], a - slope[1] * b * .8), (rng.uniform(-.16, .16), -1, b - rng.choice([0, rng.uniform(4, 15)], p=[.6, .4])), (rng.uniform(-.06, .06), 1, b)]
            for s in (-1, 1):                                                                # broken corners
                if rng.random() < .75: t = rng.uniform(.5, 1.25); sides.append((s, -t, (a + t * b) * rng.uniform(.7, .88)))
                if rng.random() < .4: t = rng.uniform(.6, 1.3); sides.append((s, t, (a + t * b) * rng.uniform(.8, .93)))
            r = int(110 / mm); ix, iy = (np.arange(-r, r) + int(c / mm) for c in mid)
            at_ = np.ix_(iy % n, ix % n)
            u, v = ((q[at_] - c + SIZE / 2) % SIZE - SIZE / 2 for q, c in zip((x, y), mid))
            far = [(p * u + q * v - d) / np.hypot(p, q) for p, q, d in sides]
            k = 5.; deep = -k * np.log(sum(np.exp(np.clip(f / k, -60, 12)) for f in far))                         # how far inside the stone, with rounded corners
            own = deep > inside[at_]
            tilt = rng.normal(0, .1, 2); out = rng.normal(0, 4)
            facets = np.minimum.reduce([rng.normal(0, .26) * u + rng.normal(0, .26) * v + rng.uniform(1, 9) for _ in range(4)])   # the flat planes along which it broke
            f = out + tilt[0] * u + tilt[1] * v + np.clip(facets, -16, 6)
            for whole, new in ((inside, deep), (face, f), (tone, rng.normal(0, .055)), (warm, np.clip(rng.normal(.15, .9), -.7, 2.4)), (kind, rng.random()), (lean, v / b)):
                whole[at_] = np.where(own, new, whole[at_])

    # the skin of the coral: pores everywhere, and in some stones the winding valleys or the rows of little cups that the animals left
    pores, pits = soft(3.6, 0), soft(11, 0)
    maze = np.abs(soft(13, 0)); cups = soft(6.5, 0)
    skin = -1. * step(.8, 1.3, pores) - 3.5 * step(1., 1.5, pits) + np.where(kind < .22, -2.2 * step(.16, .03, maze), np.where(kind > .72, -2. * step(.25, .8, cups), 0))
    pillow = 15 * np.sqrt(np.clip(1 - (1 - np.clip(inside / 26, 0, 1)) ** 2, 0, 1))          # its edge turns back into the wall
    stone = np.where(inside > 0, -12 + pillow + face + rag * 2.6 + grain * .9 + skin, -60)

    line = (y + tall / 2) % tall - tall / 2 + 1                                                # from the middle of the bed of lime
    thick = 8 + soft(190, 0) * 6 + soft(60, 0) * 3 + rag * 1.5
    edge = np.abs(line) - thick
    bed = -2 + soft(110, 0) * 6 + rag * 1.8 + grain * .9 + soft(3) * .4 - 16 * step(-7, 5, edge) - 45 * step(3, 12, edge)
    above = tall / 2 - line - tall / 2                                                         # mm over the bed
    above = np.where(above < -tall / 4, above + tall, above)
    fill = -9 + soft(85, 0) * 15 - np.clip(above - 12, 0, None) * .42 + rag * 3 + grain * 1.2  # lime in the gaps lies at the bottom, seldom up to the top
    lime = np.maximum(bed, np.minimum(fill, -7 + rag * 3 + grain))
    wash = 2.2 * soft(24)                                                                        # lime lies over the edges of some stones
    soften = np.clip(4 - np.abs(stone - lime), 0, None)                                          # no seam where lime meets stone
    high = np.maximum(stone, lime) + soften ** 2 / 16; is_lime = step(-2, 2, lime - stone + wash)
    high = np.maximum(high, -36)

    def blurred(a, size):
        f = np.hypot(np.fft.rfftfreq(n)[None], np.fft.fftfreq(n)[:, None]) / mm
        return np.fft.irfft2(np.fft.rfft2(a) * np.exp(-2 * (np.pi * f * size) ** 2), (n, n)).astype('f4')
    hidden = sum(np.clip((blurred(high, s) - high) / (s * k), 0, 1) for s, k in ((3, 2.1), (9, 1.3), (22, 1.1)))      # how much of the sky each spot misses
    colour = (1 + tone + soft(60) * .035 + grain * .025 + skin * .014)[..., None] * (np.array([1, .975, .925], 'f4') + (warm * .011)[..., None] * np.array([1, .1, -1.3], 'f4'))
    mortar = np.array([1.0, .985, .955], 'f4') * (1 + soft(40) * .03 + soft(3.5) * .035)[..., None]
    colour += (mortar - colour) * is_lime[..., None]
    colour *= (1 + soft(700, 0) * .03)[..., None]                                                # weather
    shut = np.clip(hidden, 0, 1.6)[..., None]
    shut = shut + .35 * step(-22, -34, high)[..., None]
    colour *= np.exp(-shut * np.array([.98, 1.08, 1.22], 'f4'))                                 # light that comes out of a gap has bounced off the lime, so it is warm
    dx, dy = ((np.roll(high, -1, a) - np.roll(high, 1, a)) / 2 / mm for a in (1, 0))
    turn = np.stack([-dx, dy, np.ones_like(dx)], -1)
    turn /= np.linalg.norm(turn, axis=-1, keepdims=True)
    return np.clip(colour / 1.3, 0, 1), turn / 2 + .5, np.clip(1 + (high - 14) / DEEP, 0, 1)

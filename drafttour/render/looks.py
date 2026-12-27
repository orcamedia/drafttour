"""What surfaces are made of, for the pictures of rooms.

For every kind of finish there are three seamless pictures of one repeat: its colour, its relief, and how its shine varies
over it. That is what a renderer needs to show boards with joints, tiles with grout, cloth with threads and stone with veins
in the light of the room. They are worked out here from numbers, always the same ones, so they need no files and no licence.

    tone      what the colour of the finish is multiplied by, around 1
    height    0 at the deepest point to 1 at the highest, or nothing for a flat surface
    rough     what its roughness is multiplied by, around 1, or nothing where it is even

Blender uses all three (blender_render.py). The renderer that comes along uses the colour.
"""
import functools
import zlib

import numpy as np
from PIL import Image

N = 1024                                                   # pixels of one repeat, each way
BASE = 238 / 255                                           # a tone of 1 as it is stored, so that a little lighter fits too

# kind: metres of one repeat, depth of the relief in mm, how rough it is from 0 (a mirror) to 1 (chalk), how much it shines at a
# flat angle as cloth does, and how much its colour wanders over a large surface, so that the repeats do not show
SPEC = dict(
    wood=(2, .5, .48, 0, .03), grain=(1, .06, .5, 0, .02), tile=(.6, 1.2, .28, 0, 0), handmade=(1, .8, .16, 0, 0), marble=(1.5, 0, .2, 0, .02), stone=(.5, 0, .3, 0, .02),
    plaster=(1, .1, .8, 0, 0), concrete=(2, .7, .9, 0, .03), carpet=(.45, 3, 1, .5, .03), weave=(.32, 1.5, .95, .3, .03), fabric=(.1, .45, .95, .4, .03),
    linen=(.064, .25, .95, .3, .03), leather=(.2, .25, .5, 0, .03), stripes=(.24, 0, .85, 0, 0), lattice=(.3, 0, .85, 0, 0), grasscloth=(.6, .3, .9, .15, .02),
    leaves=(.9, 0, .85, 0, 0),
    # what lies around the building
    grass=(2.4, 22, 1, .1, .06), paving=(1.6, 4, .85, 0, .02), decking=(1.4, 5, .7, 0, .02), gravel=(1.2, 12, .95, 0, .03), sand=(2, 5, 1, 0, .03), flowerbed=(1.2, 20, 1, 0, .04),
    rooftile=(1.2, 28, .75, 0, .03), thatch=(1.6, 26, .95, 0, .04), pooltile=(1.2, 1.5, .25, 0, 0), leafy=(1, 30, .8, 0, .06))
SAME = dict(paint='plaster')                               # other names for one of them


def known(kind):
    return SAME.get(kind, kind) if SAME.get(kind, kind) in SPEC else None


def spec(kind):
    """(metres of one repeat, depth of the relief in metres, roughness, sheen, how much the colour wanders), also for a kind without a pattern."""
    repeat, relief, rough, sheen, wander = SPEC.get(known(kind), (1, 0, .8, 0, 0))
    return repeat, relief / 1000, rough, sheen, wander


def _noise(rng):
    fy, fx = np.fft.fftfreq(N)[:, None], np.fft.rfftfreq(N)[None, :]

    def noise(down, across=None, turn=0):
        """Clouds that repeat without a seam, as soft as that many pixels down and across the picture. turn: degrees that their long side leans."""
        across = down if across is None else across
        c, k = np.cos(np.radians(turn)), np.sin(np.radians(turn))
        a = np.fft.irfft2(np.fft.rfft2(rng.normal(size=(N, N))) * np.exp(-2 * np.pi ** 2 * ((down * (fy * c - fx * k)) ** 2 + (across * (fx * c + fy * k)) ** 2)), s=(N, N))
        return a / a.std()
    return noise


def _wood(noise, rng):
    """Floor boards along the picture, 16 side by side and two end to end in a repeat."""
    rows, long = 16, N // 2
    y, x = np.indices((N, N)); wide = N // rows
    row = y // wide
    along = (x + rng.integers(0, N, rows)[row]) % N
    plank = row * 2 + along // long
    light, warm, shift = (np.clip(rng.normal(size=rows * 2), -1.6, 1.6)[plank] for _ in range(3))
    lines = .65 * noise(1.6, 90) + .35 * noise(.8, 24)
    g = lines[y, (x + (shift * 4000).astype(int)) % N]     # every plank is cut from another part of the tree
    joint = np.clip(1 - np.minimum(y % wide, along % long) / 1.5, 0, 1)
    tone = ((.99 + .035 * light + .025 * g) * (1 - .32 * joint))[..., None] * (1 + warm[..., None] * np.array([.005, 0, -.012]))
    return tone, (.86 + .04 * warm + .05 * g) * (1 - joint), 1 + .1 * g + .08 * light + .7 * joint


def _grain(noise, rng):
    """The timber of furniture and doors: fine lines down the piece, and no joints."""
    g = .65 * noise(44, 1.2) + .35 * noise(120, 5)
    pores = np.clip(noise(7, .6), 0, 3)
    return 1 + .03 * g - .008 * pores, .55 + .2 * g - .1 * pores, 1 + .08 * g + .05 * pores


def _tile(noise, rng):
    """One tile with half a joint around it: the grout lies lower and is dull, the tile is a little uneven as fired clay is."""
    y, x = np.indices((N, N))
    d = np.minimum(np.minimum(x, N - 1 - x), np.minimum(y, N - 1 - y))
    grout = np.clip(1 - (d - 1.5) / 2, 0, 1)
    edge = np.clip(1 - (d - 3.5) / 7, 0, 1) ** 2           # the rounded edge of the tile
    tone = (1 - .3 * grout) * (1 + .012 * noise(60) + .008 * noise(1))
    height = (1 - grout) * (.92 - .2 * edge + .05 * noise(120)) + grout * (.12 + .05 * noise(1.5))
    return tone, height, 1 + .06 * noise(80) + 1.6 * grout


def _handmade(noise, rng):
    """Glazed tiles made by hand, 16 across and 4 up: no two have the same tone, the glaze lies thicker at one end, and each sits a little askew in pale grout."""
    y, x = np.indices((N, N))
    w, h = N // 16, N // 4
    u, v = x % w, y % h
    d = np.minimum(np.minimum(u, w - 1 - u), np.minimum(v, h - 1 - v))       # pixels to the edge of the tile
    grout = np.clip(1 - (d - .5) / 1.5, 0, 1)
    edge = np.clip(1 - (d - 2) / 6, 0, 1) ** 2

    def each(spread):                                      # a number for every tile
        return rng.normal(0, spread, (4, 16))[y // h, x // w]
    across, up = (u + .5) / w - .5, (v + .5) / h - .5
    glaze = .96 + each(.035) + each(.03) * up + .012 * noise(40)
    height = (1 - grout) * (.78 - .22 * edge + each(.07) * across + each(.07) * up + .05 * noise(50)) + grout * .1
    return glaze * (1 - grout) + 1.06 * grout, height, 1 + .1 * noise(60) + 4 * grout


def _marble(noise, rng):
    """Veins that run one way across the slab, come and go, and now and then branch. Polished, so it has no relief."""
    lean = 28
    run = lambda long, thin, bend: noise(thin, long, lean) + bend * noise(thin * .35, long * .2, lean + 20)
    here = lambda: np.clip(.55 + .6 * noise(170), 0, 1)     # where a vein is strong, and where it fades out
    wide = np.exp(-11 * np.abs(run(330, 44, .35))) * here()
    fine = np.exp(-26 * np.abs(run(200, 22, .4))) * here()
    cross = np.exp(-30 * np.abs(run(150, 26, .4).T)) * here() * .5       # a few thin ones the other way
    vein, cloud = np.clip(wide + .45 * fine + .3 * cross, 0, 1.2), noise(60, 240, lean)
    tone = (1 + .03 * cloud + .006 * noise(1))[..., None] - vein[..., None] * np.array([.2, .21, .23])
    return tone, None, 1 + .25 * vein + .08 * cloud


def _stone(noise, rng):
    """A worktop of polished stone: fine flecks, lighter and darker."""
    a, b = noise(2.4), noise(1.6)
    light, dark = np.clip((a - 1.2) / .5, 0, 1), np.clip((b - 1.5) / .5, 0, 1)
    return 1 + .05 * light - .14 * dark + .02 * noise(60) + .01 * noise(1), None, 1 + .12 * dark - .05 * light


def _plaster(noise, rng):
    """A painted wall. Its colour is even, as clouds on it read as dirt. What the roller left shows only where light grazes it."""
    stipple = noise(2.2) - noise(5.5)
    return 1 + .005 * noise(28) + .0063 * noise(2) + .0126 * noise(1), .5 + .2 * stipple / stipple.std(), 1 + .03 * noise(16)


def _concrete(noise, rng):
    cloud, mid, fine = noise(100), noise(24), noise(1.4)
    pit = np.clip((noise(1.6) - 2.3) / .6, 0, 1)            # the holes that air leaves
    tone = (1 + .035 * cloud + .02 * mid + .015 * fine) * (1 - .16 * pit)
    return tone, .8 + .06 * mid + .04 * fine - .8 * pit, 1 - .08 * cloud + .05 * mid + .3 * pit


def _carpet(noise, rng):
    fibre, tuft = noise(1.2), noise(4)
    return 1 + .07 * fibre + .04 * tuft + .02 * noise(50), .5 + .22 * fibre + .16 * tuft, None


def _woven(noise, rng, threads, uneven, streak):
    """A plain weave: every thread goes over one and under the next."""
    y, x = np.indices((N, N)); p = N // threads
    cx, cy = x // p, y // p
    fx, fy = (x % p + .5) / p, (y % p + .5) / p
    over = (cx + cy) % 2 == 0
    thick = lambda n: 1 + uneven * np.clip(rng.normal(size=threads), -2, 2)[n]      # a thread of linen is thicker in places
    up = lambda f: .55 + .45 * np.sin(np.pi * f)
    down = lambda f: .28 * (1 - np.sin(np.pi * f))
    warp = np.sin(np.pi * fx) ** .7 * thick(cx) * np.where(over, up(fy), down(fy))
    weft = np.sin(np.pi * fy) ** .7 * thick(cy) * np.where(over, down(fx), up(fx))
    height = np.maximum(warp, weft)
    height /= height.max()
    shade = np.where(warp >= weft, rng.normal(size=threads)[cx], rng.normal(size=threads)[cy] - .6)
    tone = (1 + .03 * shade + streak * (noise(80, 1) + noise(1, 80)) + .015 * noise(.8)) * (.84 + .16 * np.sqrt(height))
    return tone, height, None


def _leather(noise, rng):
    crease = np.exp(-9 * np.abs(noise(5) + .5 * noise(2.2)))  # a net of fine folds
    pebble = noise(3)
    return 1 - .1 * crease + .02 * noise(40) + .01 * noise(1), .75 - .6 * crease + .1 * pebble, 1 + .25 * crease - .05 * pebble


def _stripes(noise, rng):
    x = np.indices((N, N))[1]
    return np.where(x < N // 2, .84, 1) * (1 + .012 * noise(1, 3)), None, None


def _lattice(noise, rng):
    """A trellis of diamonds, with a knot where the lines cross."""
    y, x = np.indices((N, N))
    near = lambda v: np.abs((v + N / 2) % N - N / 2)
    line = np.minimum(near(x - y), near(x + y)) / np.sqrt(2) < 9
    knot = np.minimum(np.hypot(near(x), near(y)), np.hypot(x - N / 2, y - N / 2)) < 30
    return np.where(knot, .66, np.where(line, .74, 1)) * (1 + .008 * noise(1)), None, None


def _grasscloth(noise, rng):
    """Reeds laid side by side: thin lines across the wall, some darker than their neighbours, held by a thread every few centimetres."""
    y, x = np.indices((N, N))
    reed = .6 * noise(1.1, 140) + .4 * noise(.6, 40)
    thread = np.clip(1 - np.abs((x + 8 * noise(60, 4)) % (N // 8) - 3) / 2, 0, 1)
    return .93 + .06 * reed + .02 * noise(8, 400) - .05 * thread, .5 + .25 * reed + .2 * thread, None


def _leaves(noise, rng):
    y, x = np.indices((N, N))
    tone = np.ones((N, N))
    for _ in range(34):
        cx, cy, s, turn, shade = rng.uniform(0, N), rng.uniform(0, N), rng.uniform(52, 96), rng.uniform(0, 2 * np.pi), rng.choice([.76, .85])
        dx, dy = (x - cx + N / 2) % N - N / 2, (y - cy + N / 2) % N - N / 2
        u, v = dx * np.cos(turn) + dy * np.sin(turn), dy * np.cos(turn) - dx * np.sin(turn)
        leaf = (np.abs(v) < s) & (np.abs(u) < .31 * s * (1 - (v / s) ** 2))
        tone = np.where(leaf, np.where(np.abs(u) < 1.5, 1, shade), tone)        # with its rib down the middle
    return tone * (1 + .006 * noise(1)), None, None


def _stamps(rng, count, long, wide, plain):
    """Many small ovals over each other, as leaves, stones and crumbs lie: (which one shows at each point, from -1 to 1, and how high it is there)."""
    shade, height = np.full((N, N), plain), np.zeros((N, N))
    for _ in range(count):
        cx, cy, a, b, turn = rng.integers(0, N), rng.integers(0, N), rng.uniform(*long), rng.uniform(*wide), rng.uniform(0, np.pi)
        r = int(a) + 1
        dy, dx = np.mgrid[-r:r + 1, -r:r + 1]
        u, v = dx * np.cos(turn) + dy * np.sin(turn), dy * np.cos(turn) - dx * np.sin(turn)
        up = 1 - (u / a) ** 2 - (v / b) ** 2
        at = np.ix_((cy + dy[:, 0]) % N, (cx + dx[0]) % N)
        shade[at] = np.where(up > 0, rng.uniform(-1, 1), shade[at])
        height[at] = np.where(up > 0, .35 + .65 * np.sqrt(up.clip(0, 1)) * rng.uniform(.6, 1), height[at])
    return shade, height


def _grass(noise, rng):
    blades = .5 * noise(6, .9, 12) + .5 * noise(6, .9, -20)
    patch = noise(70)
    tone = (1 + .09 * blades + .025 * patch + .03 * noise(14))[..., None] * (1 + patch[..., None] * np.array([.02, 0, -.01]))
    return tone, .5 + .17 * blades, None


def _paving(noise, rng):
    """Slabs of 400 mm, every other row moved by half a slab."""
    y, x = np.indices((N, N)); p = N // 4
    row = y // p
    along = (x + row % 2 * p // 2) % N
    d = np.minimum(np.minimum(along % p, p - 1 - along % p), np.minimum(y % p, p - 1 - y % p))
    joint, edge = np.clip(1 - (d - 2) / 2, 0, 1), np.clip(1 - (d - 3) / 6, 0, 1)
    slab = rng.normal(0, .025, (4, 4))[row, along // p]
    return (1 + slab + .02 * noise(30) + .025 * noise(1.5)) * (1 - .32 * joint), (1 - joint) * (.9 - .12 * edge + .03 * noise(3)) + joint * .15, 1 + .06 * noise(20) + .1 * joint


def _decking(noise, rng):
    """Boards of 140 mm along the picture, with a gap between them that is dark."""
    y, x = np.indices((N, N)); rows = 10
    at = y * rows / N; row = at.astype(int); d = np.minimum(at % 1, 1 - at % 1) * N / rows
    gap = np.clip(1 - (d - 2.2) / 1.2, 0, 1)
    lines = .65 * noise(1.4, 90) + .35 * noise(.8, 30)
    return (1 + rng.normal(0, .04, rows)[row] + .035 * lines) * (1 - .72 * gap), (.85 + .05 * lines) * (1 - gap), 1 + .08 * lines + .2 * gap


def _gravel(noise, rng):
    shade, height = _stamps(rng, 9000, (6, 14), (5, 10), -1.6)
    return 1 + .1 * shade + .02 * noise(1), .1 + .85 * height, None


def _sand(noise, rng):
    ripple = noise(9, 60, 8)
    return 1 + .02 * ripple + .035 * noise(1) + .015 * noise(50), .5 + .14 * ripple + .03 * noise(1.5), None


def _flowerbed(noise, rng):
    shade, height = _stamps(rng, 5000, (4, 16), (4, 11), -1.4)
    return 1 + .12 * shade + .04 * noise(1.2), .15 + .5 * height + .12 * noise(40), None


def _rooftile(noise, rng):
    """Pantiles, 5 side by side and 4 rows in a repeat. Each row lies over the one below it: down the picture is down the roof."""
    y, x = np.indices((N, N))
    row, col = y * 4 // N, x * 5 // N
    down, across = y * 4 / N % 1, x * 5 / N % 1
    lap, wave = np.clip(1 - down / .05, 0, 1), .5 + .5 * np.cos(2 * np.pi * across)
    tone = (1 + rng.normal(0, .045, (4, 5))[row, col] + .02 * noise(30) + .02 * noise(1.2)) * (.84 + .16 * wave) * (1 - .42 * lap)
    return tone, .1 + .5 * wave + .38 * down, 1 + .08 * noise(12)


def _thatch(noise, rng):
    """Reed in 4 rows over each other, which lie down the roof. Each row is thicker at its lower end."""
    y, _ = np.indices((N, N)); down = y * 4 / N % 1
    reed = .7 * noise(26, .9) + .3 * noise(60, 1.6)
    lap = np.clip(1 - down / (.12 + .05 * np.clip(noise(6, 1), -1, 1)), 0, 1)
    return (1 + .1 * reed + .03 * noise(40)) * (1 - .38 * lap), .3 + .12 * reed + .4 * down, None


def _pooltile(noise, rng):
    y, x = np.indices((N, N)); p = N // 8
    d = np.minimum(np.minimum(x % p, p - 1 - x % p), np.minimum(y % p, p - 1 - y % p))
    grout = np.clip(1 - (d - 2) / 2, 0, 1)
    return (.94 + rng.normal(0, .035, (8, 8))[y // p, x // p]) * (1 - grout) + 1.06 * grout, (1 - grout) * .9 + .1, 1 + 1.5 * grout


def _leafy(noise, rng):
    """Hedges and trees: small leaves over each other, dark between them."""
    shade, height = _stamps(rng, 7000, (9, 20), (4, 9), -2.4)
    return (.97 + .1 * shade)[..., None] * (1 + shade[..., None] * np.array([.03, 0, -.03])), height, None


MADE = dict(wood=_wood, grain=_grain, tile=_tile, handmade=_handmade, marble=_marble, stone=_stone, plaster=_plaster, concrete=_concrete, carpet=_carpet,
            weave=lambda n, r: _woven(n, r, 64, 0, 0), fabric=lambda n, r: _woven(n, r, 64, .06, .012), linen=lambda n, r: _woven(n, r, 64, .3, .03),
            leather=_leather, stripes=_stripes, lattice=_lattice, grasscloth=_grasscloth, leaves=_leaves,
            grass=_grass, paving=_paving, decking=_decking, gravel=_gravel, sand=_sand, flowerbed=_flowerbed, rooftile=_rooftile, thatch=_thatch, pooltile=_pooltile, leafy=_leafy)


@functools.lru_cache(None)
def look(kind):
    """(colour as RGB bytes, relief as 16 bits or None, roughness as bytes with 128 for 1 or None), each N by N. Or None for a kind without a pattern."""
    kind = known(kind)
    if not kind:
        return None
    rng = np.random.default_rng(zlib.crc32(kind.encode()))
    tone, height, rough = MADE[kind](_noise(rng), rng)
    if tone.ndim == 2:
        tone = np.repeat(tone[..., None], 3, 2)
    colour = (255 * BASE * tone).clip(0, 255).astype(np.uint8)
    return (colour, None if height is None else (65535 * height.clip(0, 1)).astype(np.uint16),
            None if rough is None else (127.5 * rough).clip(0, 255).astype(np.uint8))


@functools.lru_cache(None)
def pattern(kind, size=512):
    """The colour alone, as a picture: what the renderer that comes along shows."""
    made = look(kind)
    return made and Image.fromarray(made[0]).resize((size, size), Image.BOX).convert('RGBA')

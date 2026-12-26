"""A picture of the clear sky for the renderer Cycles: how blue it is overhead, how pale at the horizon, how bright near the sun.

Sunlight on its way through the air is scattered by the air itself (Rayleigh) and by haze (Mie), and ozone takes out some of
it. The light is added up along each line of sight. What is scattered more than once is worked out as in "A Scalable and
Production Ready Sky and Atmosphere Rendering Technique" (Sébastien Hillaire, 2020): as light that comes evenly from all sides.
"""
import math

import numpy as np

GROUND, TOP = 6360e3, 6460e3                                # metres from the middle of the earth
EYE = 100.                                                  # metres above the sea
# The strengths start from those of Bruneton and Neyret (2008). They are fitted to the sky that Blender shows at nine heights of the sun, so
# that a picture looks the same whichever of the two programs draws it.
AIR = np.array([5.49, 13.13, 30.05]) * 1e-6                 # what a metre of air at the sea scatters of red, green and blue
OZONE = np.array([.811, 2.35, .106]) * 1e-6                 # what the thickest ozone takes away
HAZE, FORWARD = np.array([11.1, 13.1, 16.6]) * 1e-6, .786   # what a metre of haze scatters, and how much of it goes on ahead
SUN = np.array([192.8, 191., 177.6])                        # how bright the sun is outside the air


def _air(high):
    """(how thick the air is, the haze, the ozone) at a height."""
    return np.exp(-high / 8000), np.exp(-high / 1200), np.maximum(0, 1 - np.abs(high - 25e3) / 15e3)


def _taken(high):
    air, haze, ozone = _air(high)
    return air[..., None] * AIR + haze[..., None] * HAZE + ozone[..., None] * OZONE


def _reach(r, up):
    """How far it is from r, looking up by the cosine up, to the end of the air, or to the ground if that is in the way. And whether it is."""
    b, under = r * up, r * r * (up * up - 1)
    out = -b + np.sqrt(np.maximum(under + TOP * TOP, 0))
    hits = (b < 0) & (under + GROUND * GROUND > 0)
    return np.where(hits, -b - np.sqrt(np.maximum(under + GROUND * GROUND, 0)), out), hits


def _steps(r, up, n):
    """Points along lines of sight, closer together near the eye: (radius, distance, length of the step)."""
    far, hits = _reach(r, up)
    t = np.linspace(0, 1, n + 1) ** 2
    middle, wide = (t[1:] + t[:-1]) / 2 * far[..., None], (t[1:] - t[:-1]) * far[..., None]
    return np.sqrt(np.maximum(r[..., None] ** 2 + middle ** 2 + 2 * r[..., None] * up[..., None] * middle, GROUND ** 2)), middle, wide, hits


class Table:
    """A value for each height and height of the sun, worked out once and then read between its points."""
    def __init__(self, make, rows, columns):
        self.high, self.up = np.linspace(0, 1, rows) ** 2 * (TOP - GROUND), np.linspace(-1, 1, columns)
        self.values = make(*np.meshgrid(GROUND + self.high, self.up, indexing='ij'))

    def __call__(self, r, up):
        y = np.sqrt(np.clip((r - GROUND) / (TOP - GROUND), 0, 1)) * (len(self.high) - 1); x = (np.clip(up, -1, 1) + 1) / 2 * (len(self.up) - 1)
        i, j = np.minimum(y.astype(int), len(self.high) - 2), np.minimum(x.astype(int), len(self.up) - 2)
        v, w, t = (y - i)[..., None], (x - j)[..., None], self.values
        return (t[i, j] * (1 - w) + t[i, j + 1] * w) * (1 - v) + (t[i + 1, j] * (1 - w) + t[i + 1, j + 1] * w) * v


def _through(r, up):
    """How much light comes through the air from outside, straight at a point. None through the ground."""
    at, _, wide, hits = _steps(r, up, 40)
    return np.exp(-(_taken(at - GROUND) * wide[..., None]).sum(-2)) * ~hits[..., None]


def _again(through):
    """A table maker: the light at a point that was scattered more than once, for a sun of brightness 1."""
    def make(r, sun):
        turn = np.arccos(1 - 2 * (np.arange(8) + .5) / 8)
        around = np.pi * (np.arange(8) + .5) / 8
        total, back = np.zeros((*r.shape, 3)), np.zeros((*r.shape, 3))
        side = np.sqrt(np.maximum(1 - sun ** 2, 0))
        for a in turn:
            up = np.full(r.shape, math.cos(a))
            at, along, wide, hits = _steps(r, up, 20)
            air, haze, _ = _air(at - GROUND)
            spread = air[..., None] * AIR + haze[..., None] * HAZE
            deep = np.cumsum(_taken(at - GROUND) * wide[..., None], -2)
            seen = np.exp(-(deep - _taken(at - GROUND) * wide[..., None] / 2)) * spread * wide[..., None]
            back += seen.sum(-2) / 8
            for b in around:
                toward = math.cos(a) * sun + math.sin(a) * math.cos(b) * side
                there = (r[..., None] * sun[..., None] + along * toward[..., None]) / at
                total += (seen * through(at, there)).sum(-2) / (4 * np.pi) / 64
                foot = (r * sun + _reach(r, up)[0] * toward) / GROUND      # the ground gives a third of its light back
                total += np.where(hits[..., None], np.exp(-deep[..., -1, :]) * through(np.full(r.shape, GROUND), foot) * np.maximum(foot, 0)[..., None] * .3 / np.pi, 0) / 64
        return total / (1 - np.minimum(back, .95))
    return make


_TABLES = []


def light(height, up, beside):
    """The light of the sky, as red, green and blue. height: of the sun, as an angle. up: the sine of how high one looks. beside: the cosine of the angle to the sun, on the compass."""
    if not _TABLES:
        through = Table(_through, 48, 128)
        _TABLES.extend((through, Table(_again(through), 16, 48)))
    through, again = _TABLES
    sun = math.sin(height)
    r = np.full(up.shape, GROUND + EYE)
    toward = up * sun + np.sqrt(np.maximum(1 - up ** 2, 0)) * math.cos(height) * beside
    at, along, wide, _ = _steps(r, up, 32)
    air, haze, _ = _air(at - GROUND)
    there = (r[..., None] * sun + along * toward[..., None]) / at
    thin = _taken(at - GROUND) * wide[..., None]
    seen = np.exp(-(np.cumsum(thin, -2) - thin / 2)) * wide[..., None]
    by_air = 3 / (16 * np.pi) * (1 + toward ** 2)
    g = FORWARD
    by_haze = 3 / (8 * np.pi) * (1 - g * g) * (1 + toward ** 2) / ((2 + g * g) * (1 + g * g - 2 * g * toward) ** 1.5)
    spread = (air * by_air[..., None])[..., None] * AIR + (haze * by_haze[..., None])[..., None] * HAZE
    more = air[..., None] * AIR + haze[..., None] * HAZE
    return ((through(at, there) * spread + again(at, there) * more) * seen).sum(-2) * SUN


def picture(sun, wide=512):
    """The whole sky as a picture of the world all around, for a sun that stands at (x to the right, up, towards the viewer) in the plan."""
    x, up, depth = sun
    high = wide // 2
    v = np.pi / 2 - (np.arange(high) + .5) / high * np.pi
    # the middle of the picture looks to the right of the plan, and what lies to the right of that is towards the viewer
    around = np.pi - (np.arange(wide) + .5) / wide * 2 * np.pi - math.atan2(-depth, x)
    ups, beside = np.meshgrid(np.sin(v), np.cos(around), indexing='ij')
    return light(math.atan2(up, math.hypot(x, depth)), ups, beside).astype('f4')


def write(path, sun, wide=512):
    """The picture as a Radiance .hdr file, which holds light that is brighter than white."""
    a = np.maximum(picture(sun, wide), 1e-9)
    top = a.max(-1)
    part, power = np.frexp(top)
    data = np.empty((*top.shape, 4), 'u1')
    data[..., :3] = np.clip(a * (part * 256 / top)[..., None] + .5, 0, 255)
    data[..., 3] = np.clip(power + 128, 0, 255)
    path.write_bytes(b'#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y %d +X %d\n' % top.shape + data.tobytes())

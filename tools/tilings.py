"""Makes drafttour/viewer/tilings.json, the tiles in two colours: python tools/tilings.py. All of them are drawn here, as shapes in a square of one repeat.

    name     what people call it, and like, the finish it is a kind of
    color    its first colour, which is also what lies under every shape, and second, the other one, when the plan gives none
    size     metres of one repeat, and rough, how rough it is
    shapes   painted one after the other: [how much of the second colour, or -1 for a joint, a ring around 0, 0, where it stands]
    share    how much of the picture is the first colour, the second one and joint, so that its average is known without the picture
"""
import json
import math
from pathlib import Path

from shapely.affinity import translate
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

OUT = Path(__file__).resolve().parent.parent / 'drafttour/viewer/tilings.json'
ALL = box(0, 0, 1, 1)
rect = lambda w, h: [[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]]
disc = lambda r, n=48: [[r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n)] for k in range(n)]


def joints(tiles, wide):
    """The joints between so many tiles each way. A repeat begins and ends in the middle of one."""
    at = [k / tiles for k in range(tiles + 1)]
    return [[-1, rect(wide, 1), [[u, .5] for u in at]], [-1, rect(1, wide), [[.5, u] for u in at]]]


def lens(a, b, bulge):
    """A leaf from a to b: two arcs that meet in a point at both ends."""
    n, (dx, dy) = 14, (b[0] - a[0], b[1] - a[1])
    side = lambda s: [[a[0] + dx * t - dy * s * bulge * 4 * t * (1 - t), a[1] + dy * t + dx * s * bulge * 4 * t * (1 - t)] for t in (k / n for k in range(n))]
    return side(1) + [[a[0] + dx * (1 - t) + dy * bulge * 4 * t * (1 - t), a[1] + dy * (1 - t) - dx * bulge * 4 * t * (1 - t)] for t in (k / n for k in range(n))]


def star(r, points=8):
    """Two squares over each other, one of them turned."""
    inner = r * math.cos(math.pi / 4) / math.cos(math.pi / 8)
    return [[q * math.cos(math.pi * k / points), q * math.sin(math.pi * k / points)] for k in range(2 * points) for q in [inner if k % 2 else r]]


def scallops():
    """Rows of round tiles that overlap like the scales of a fish, light and dark by turns."""
    out = []
    for row in range(-1, 5):                               # each row lies over the one before it
        at = [[x + (.5 if row % 2 else 0), 1.25 - row * .5] for x in (-1, 0, 1)]
        out += [[-1, disc(.5), at], [row % 2, disc(.488), at]]
    return out


def hexagons(across=12, down=14):
    """Small six-sided tiles, every third one in the second colour. 12 across are as wide as 14 rows are high, to one part in a hundred."""
    w, h = 1 / across, 1 / down
    ring = [[0, -h * 2 / 3], [w / 2, -h / 3], [w / 2, h / 3], [0, h * 2 / 3], [-w / 2, h / 3], [-w / 2, -h / 3]]
    ring = [[x * .95, y * .95] for x, y in ring]
    spots = {0: [], 1: []}
    for r in range(down + 1):
        for q in range(-r // 2 - 1, across + 1):
            x = (q + r / 2) * w
            if -w < x < 1 + w: spots[int((q - r) % 3 == 0)].append([x, r * h])
    return [[-1, rect(1, 1), [[.5, .5]]], [0, ring, spots[0]], [1, ring, spots[1]]]


CORNERS = [[0, 0], [1, 0], [1, 1], [0, 1]]
KINDS = dict(
    checkerboard=('Checkerboard', '#ece7dc', '#2b2a28', .6, .22, [[1, rect(.5, .5), [[.25, .25], [.75, .75]]], *joints(2, .004)]),
    petal_tiles=('Petal tiles', '#ece6d8', '#3f6b62', .2, .6, [[1, lens([.5, .5], c, .2), [[0, 0]]] for c in CORNERS] + joints(1, .008)),
    star_tiles=('Star tiles', '#ebe4d6', '#2f4f6d', .2, .6, [[.45, disc(.29), CORNERS], [1, star(.44), [[.5, .5]]], [0, star(.24), [[.5, .5]]], [1, disc(.07, 24), [[.5, .5], *CORNERS]], *joints(1, .008)]),
    scallop_tiles=('Scallop tiles', '#e9e2d3', '#b4644a', .24, .3, scallops()),
    triangle_tiles=('Triangle tiles', '#ece7db', '#c08a3e', .2, .6, [[1, [[-.5, 0], [.5, 0], [0, .5]], [[.5, 0]]], [1, [[-.5, 0], [.5, 0], [0, -.5]], [[.5, 1]]], *joints(1, .008)]),
    hexagon_tiles=('Hexagon tiles', '#efece4', '#2d2d2c', .6, .35, hexagons()))


def share(shapes):
    left, out = ALL, [0, 0, 0]
    for tone, ring, at in reversed(shapes):                # the last one lies on top
        there = unary_union([translate(Polygon(ring), *q) for q in at]).intersection(left)
        for k, part in ((2, 1),) if tone < 0 else ((0, 1 - tone), (1, tone)): out[k] += there.area * part
        left = left.difference(there)
    out[0] += left.area
    return [round(v, 5) for v in out]


def main():
    short = lambda q: [[round(x, 4) + 0 for x in p] for p in q]
    out = {}
    for kind, (name, first, second, size, rough, shapes) in KINDS.items():
        out[kind] = dict(name=name, like='tile', color=first, second=second, size=size, rough=rough, share=share(shapes), shapes=[[tone, short(ring), short(at)] for tone, ring, at in shapes])
    OUT.write_text('{\n' + ',\n'.join(f' "{kind}": {json.dumps(q, separators=(",", ":"))}' for kind, q in out.items()) + '\n}\n', encoding='utf-8', newline='\n')
    print(OUT.stat().st_size, 'bytes')


if __name__ == '__main__':
    main()

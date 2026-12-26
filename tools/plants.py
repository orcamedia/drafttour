"""Makes the pictures of the realistic plants in drafttour/viewer/ground: python tools/plants.py FOLDER, with FOLDER/<model>/textures/*_1k.jpg of Poly Haven.
plants.webp holds what is cut out, on one sheet: a spray of leaves of a tree and one of a shrub, a branch of a pine, the frond of a palm and two flowers. SHEET in
viewer/plants.js says where each lies. bark.webp and hedge.webp repeat. They say only how much lighter or darker a spot is than the whole, as the grounds do."""
import json
import math
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parents[1] / 'drafttour/viewer/ground'
BY = dict(tree='Rob Tuytel, Rico Cilliers', bark='Rob Tuytel, Rico Cilliers', shrub='James Ray Cock, Jenelle van Heerden', flower='Amal Kumar', daisy='James Ray Cock, Jenelle van Heerden')
SOURCES = dict(tree='island_tree_02/textures/island_tree_02_leaves_diff_1k.jpg', bark='island_tree_02/textures/island_tree_02_branches_diff_1k.jpg',
               shrub='searsia_lucida/textures/searsia_lucida_diff_1k.jpg', flower='periwinkle_plant/textures/periwinkle_plant_diff_1k.jpg', daisy='flower_gazania/textures/flower_gazania_diff_1k.jpg')


def cut(picture, box, close=1):
    """What lies on black in a part of a photo, with its outline. close: fills dark spots up to this size."""
    part = picture.crop(box); seen = np.asarray(part).max(2) > 26
    if close > 1: seen = np.asarray(Image.fromarray((seen * 255).astype('uint8')).filter(ImageFilter.MaxFilter(close)).filter(ImageFilter.MinFilter(close))) > 0
    seen = largest(seen)                                   # without bits of the leaves beside it
    seen = np.asarray(Image.fromarray((seen * 255).astype('uint8')).filter(ImageFilter.MinFilter(3))) > 0; y, x = np.where(seen); edge = (x.min(), y.min(), x.max() + 1, y.max() + 1)
    part.putalpha(Image.fromarray((seen * 255).astype('uint8')))
    return part.crop(edge)


def largest(seen):
    """The largest of the shapes in a mask. It is looked for on a small copy, where the dust of a photo is gone."""
    full = Image.fromarray((seen * 255).astype('uint8')); k = max(1, max(full.size) // 60); there = np.asarray(full.resize((max(1, full.width // k), max(1, full.height // k)), Image.BOX)) > 127
    name = np.pad(np.where(there, np.arange(1, there.size + 1).reshape(there.shape), 0), 1); on = name > 0
    for _ in range(there.size):                            # neighbours take the highest name around them, until each shape has one
        new = np.where(on, np.max([np.roll(name, (y, x), (0, 1)) for y in (-1, 0, 1) for x in (-1, 0, 1)], 0), 0)
        if (new == name).all(): break
        name = new
    near = Image.fromarray(((name == np.bincount(name[on]).argmax())[1:-1] * 255).astype('uint8')).filter(ImageFilter.MaxFilter(3)).resize(full.size, Image.NEAREST)
    return seen & (np.asarray(near) > 0)


def leaf(sheet, image, at, turn, length, shade):
    """Lays a leaf with its stem at a point. turn: where its tip points, in degrees, 0 up."""
    w, h = image.size; k = length / h; small = image.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
    a = np.asarray(small).astype(float); a[..., :3] *= shade; small = Image.fromarray(a.clip(0, 255).astype('uint8'), 'RGBA')
    side = 2 * max(small.size); room = Image.new('RGBA', (side, side)); room.paste(small, (side // 2 - small.width // 2, side // 2 - small.height))
    room = room.rotate(-turn, Image.BICUBIC); sheet.alpha_composite(room, (max(0, round(at[0] - side / 2)), max(0, round(at[1] - side / 2)))) if at[0] >= side / 2 and at[1] >= side / 2 else sheet.paste(Image.alpha_composite(sheet.crop((round(at[0] - side / 2), round(at[1] - side / 2), round(at[0] - side / 2) + side, round(at[1] - side / 2) + side)), room), (round(at[0] - side / 2), round(at[1] - side / 2)))


def spray(leaves, rnd, size, long, many, wide, twig=(92, 74, 48)):
    """A twig from the middle of the lower edge, with side twigs and leaves."""
    sheet = Image.new('RGBA', (size, size)); draw = ImageDraw.Draw(sheet); foot, top = (size / 2, size * .97), (size * .5, size * .27); put = []
    for i in range(many):
        t = .18 + .82 * i / (many - 1); s = -1 if i % 2 else 1; x = foot[0] + (top[0] - foot[0]) * t; y = foot[1] + (top[1] - foot[1]) * t; reach = size * wide * math.sin(math.pi * min(.9, .22 + t * .62)) * (.75 + .4 * rnd.random()); a = math.radians(58 - 34 * t)
        end = (x + s * reach * math.sin(a), y - reach * math.cos(a)); draw.line([(x, y), end], fill=(*twig, 255), width=max(2, size // 170))
        for k in (.45, .78, 1): put.append(((x + (end[0] - x) * k, y + (end[1] - y) * k), s * (math.degrees(a) + rnd.uniform(-34, 34) + (22 if k < 1 else 0)), size * long * rnd.uniform(.75, 1.1), rnd.uniform(.72, 1.12)))
    draw.line([foot, top], fill=(*twig, 255), width=max(3, size // 110)); put.append((top, rnd.uniform(-12, 12), size * long, 1.05)); rnd.shuffle(put)
    for at, turn, length, shade in put: leaf(sheet, rnd.choice(leaves), at, turn, length, shade)
    return sheet


def pine(rnd, size):
    """A branch of a pine or a fir from above: twigs with needles on both sides."""
    n = size * 2; sheet = Image.new('RGBA', (n, n)); draw = ImageDraw.Draw(sheet)
    def twig(a, b, needle):
        l = math.dist(a, b); way = math.atan2(b[1] - a[1], b[0] - a[0]); draw.line([a, b], fill=(98, 76, 50, 255), width=max(3, n // 170))
        for i in range(int(l / (n / 190))):
            t = i / (l / (n / 190)); p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            for s in (-1, 1):
                w = way + s * rnd.uniform(.55, 1.05); r = needle * rnd.uniform(.75, 1.1) * (1 - .35 * t); v = rnd.uniform(.62, 1.15); draw.line([p, (p[0] + math.cos(w) * r, p[1] + math.sin(w) * r)], fill=(round(74 * v), round(104 * v), round(62 * v), 255), width=max(2, n // 300))
    foot, top = (n / 2, n * .97), (n / 2, n * .1)
    for i in range(9):
        t = .1 + .8 * i / 8; y = foot[1] + (top[1] - foot[1]) * t; reach = n * .4 * (1 - t * .8)
        for s in (-1, 1): twig((n / 2, y), (n / 2 + s * reach * .8, y - reach * .62 - n * .02), n * .055)
    twig(foot, top, n * .06)
    return sheet.resize((size, size), Image.LANCZOS)


def frond(rnd, w, h):
    """The frond of a palm, with its stalk in the middle and its foot below."""
    k = 3; W, H = w * k, h * k; sheet = Image.new('RGBA', (W, H)); draw = ImageDraw.Draw(sheet); n = 46
    for i in range(n):
        t = i / (n - 1); y = H * (.97 - .86 * t); reach = W * .47 * math.sin(math.pi * min(.93, .2 + .62 * t)) ** .7 * rnd.uniform(.9, 1.03)
        for s in (-1, 1):
            tip = (W / 2 + s * reach, y - H * (.055 + .03 * t) - abs(rnd.gauss(0, H * .004))); half = H * .0085 * (1 - .3 * t); mid = (W / 2 + s * reach * .45, (y + tip[1]) / 2 - H * .004); v = rnd.uniform(.78, 1.15)
            for d, c in ((half, .82), (half * .45, 1.12)): draw.polygon([(W / 2, y - d), (mid[0], mid[1] - d * 1.25), tip, (mid[0], mid[1] + d * 1.25), (W / 2, y + d)], fill=(round(96 * v * c), round(130 * v * c), round(62 * v * c), 255))
    draw.line([(W / 2, H * .995), (W / 2, H * .08)], fill=(150, 148, 88, 255), width=W // 42)
    return sheet.resize((w, h), Image.LANCZOS)


def spread(sheet):
    """What is cut away takes the colour beside it, or the edges of leaves show dark from afar."""
    a = np.asarray(sheet).astype(float); k = a[..., 3] > 127; near = a[..., :3] * k[..., None]; many = k.astype(float)
    for step in (1, 1, 2, 2, 4, 8, 16, 32, 64):
        around = [(y, x) for y in (-step, 0, step) for x in (-step, 0, step)]; n = sum(np.roll(near, r, (0, 1)) for r in around); c = sum(np.roll(many, r, (0, 1)) for r in around); f = (many == 0) & (c > 0)
        near[f] = (n / np.maximum(c, 1)[..., None])[f]; many[f] = 1
    a[..., :3] = np.where(k[..., None], a[..., :3], near)
    return Image.fromarray(a.round().astype('uint8'), 'RGBA')


def even(picture, name, size, rough=1.0):
    """A picture that repeats, in shades of itself around the middle: gain is what brings its average back to the colour that is asked for."""
    a = np.asarray(picture.convert('RGB')).astype(float) / 255; a = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4); grey = a @ [.2126, .7152, .0722]; tone = a / a.mean((0, 1)) / (grey / grey.mean())[..., None]
    a = ((grey / grey.mean()) ** rough)[..., None] * (1 + (np.clip(tone, .5, 2) - 1) * .25); a /= a.mean((0, 1)); top = min(2.2, np.percentile(a, 99.5)); a = (a / top).clip(0, 1)
    light = np.where(a <= .0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - .055); Image.fromarray((light * 255).round().astype('uint8')).save(OUT / f'{name}.webp', quality=80, method=6)
    return dict(size=size, gain=round(float(1 / a.mean()), 3))


def main(folder):
    rnd = random.Random(7); photo = {k: Image.open(folder / v).convert('RGB') for k, v in SOURCES.items()}; t = photo['tree']; s = photo['shrub']
    tree = [cut(t, b) for b in ((10, 10, 160, 415), (165, 15, 355, 405), (520, 40, 675, 375), (700, 15, 845, 425), (215, 590, 370, 1010), (425, 610, 580, 1000))]
    small = [cut(s, b).rotate(r, Image.BICUBIC, expand=True) for b, r in (((25, 60, 200, 215), 38), ((285, 135, 450, 250), -70), ((525, 25, 610, 210), -14), ((190, 230, 330, 400), 36), ((365, 225, 510, 395), -36))]; small = [k.crop(k.getbbox()) for k in small]
    sheet = Image.new('RGBA', (1024, 1024))
    sheet.paste(spray(tree, rnd, 496, .19, 15, .36), (8, 8)); sheet.paste(spray(small, rnd, 496, .125, 17, .36, (66, 82, 40)), (520, 8)); sheet.paste(pine(rnd, 496), (8, 520)); sheet.paste(frond(rnd, 240, 496), (520, 520))
    f = photo['flower']; bloom = cut(f, (280, 235, 545, 500)).resize((228, 228), Image.LANCZOS); a = np.asarray(bloom).astype(float); grey = a[..., :3].max(2, keepdims=True); a[..., :3] = np.where((a[..., 1:2] > a[..., 2:3]) & (grey > 150), a[..., :3], grey * 1.12).clip(0, 255); bloom = Image.fromarray(a.astype('uint8'), 'RGBA')
    daisy = cut(photo['daisy'], (20, 670, 350, 1010), 13).resize((228, 228), Image.LANCZOS); sheet.paste(bloom, (782, 526)); sheet.paste(daisy, (782, 782)); spread(sheet).save(OUT / 'plants.webp', quality=82, alpha_quality=80, method=6, exact=True)
    b = photo['bark'].resize((512, 512), Image.LANCZOS)
    many = Image.new('RGBA', (1536, 1536), (26, 34, 16, 255))                                            # a wall of leaves, the lower ones darker. Each is laid nine times, so it repeats
    for i in range(1500):
        at = (rnd.uniform(0, 512), rnd.uniform(0, 512)); q = rnd.choice(small + tree[:3]), rnd.uniform(0, 360), rnd.uniform(38, 58), .34 + .72 * i / 1500 * rnd.uniform(.8, 1.1)
        for dx in (0, 512, 1024):
            for dy in (0, 512, 1024): leaf(many, q[0], (at[0] + dx, at[1] + dy), *q[1:]) if 70 < at[0] + dx < 1466 and 70 < at[1] + dy < 1466 and 400 < at[0] + dx < 1136 and 400 < at[1] + dy < 1136 else None
    link = lambda k: dict(source='https://polyhaven.com/a/' + SOURCES[k].split('/')[0], by=BY[k], licence='CC0')
    made = dict(plants=dict(size=1, gain=1, source=', '.join(link(k)['source'] for k in ('tree', 'shrub', 'flower', 'daisy')), by=', '.join(dict.fromkeys(q for k in ('tree', 'shrub', 'flower', 'daisy') for q in BY[k].split(', '))), licence='CC0'), bark={**even(b, 'bark', 1.1), **link('bark')}, hedge={**even(many.crop((512, 512, 1024, 1024)), 'hedge', .9), 'size': .75, **link('shrub')})
    file = OUT / 'ground.json'; known = json.loads(file.read_text(encoding='utf-8')); known.update(made); file.write_text(json.dumps(known, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__': main(Path(sys.argv[1]))

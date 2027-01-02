"""Makes the photo finishes of drafttour/viewer/photos: python tools/photofinish.py FOLDER, with FOLDER/<kind>/colour, normal and rough as JPEG or PNG.
Without a folder it makes only those that we draw ourselves, such as zellige, and leaves the photos as they are.
A finish has a colour in the plan. So a picture says only how much lighter, darker or of another hue each spot is, and its average is exactly that colour."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

import coral
import zellige

OUT = Path(__file__).resolve().parent.parent / 'drafttour/viewer/photos'
HAVEN, TEXTURES = 'https://polyhaven.com/a/', 'https://3dtextures.me/'
# kind: its name, which finish it is a kind of, its colour when the plan gives none (nothing: as in the photo), metres of one repeat, how rough it is, how much it shines at a flat angle as cloth
# does, pixels each way, quality, where it is from, who made it. All are CC0. 3dtextures.me states no sizes: those repeats were chosen by eye
KINDS = dict(
    herringbone=('Parquet', 'wood', None, 3.4, .35, 0, 1024, 66, HAVEN + 'herringbone_parquet', 'Jenelle van Heerden, Sergej Majboroda'),
    oak_planks=('Oak planks', 'wood', None, 1.2, .45, 0, 1024, 66, HAVEN + 'oak_wood_planks', 'Dimitrios Savva'),
    walnut_veneer=('Walnut veneer', 'wood', '#8f6a4c', 1, .5, 0, 1024, 66, HAVEN + 'smoked_walnut_veneer', 'Jenelle van Heerden'),
    limewash=('Limewash', 'concrete', '#d6cbbb', 2, .92, 0, 1024, 60, HAVEN + 'painted_plaster_wall', 'Amal Kumar'),
    woven_linen=('Linen', 'carpet', '#d8cdb9', .27, .9, .3, 512, 60, HAVEN + 'rough_linen', 'colormass, Rico Cilliers'),
    boucle=('Bouclé', 'carpet', '#e4dacb', .335, .95, .4, 512, 66, HAVEN + 'curly_teddy_natural', 'colormass, Rico Cilliers'),
    saddle_leather=('Leather', 'carpet', '#6c4b38', .4, .55, 0, 512, 66, HAVEN + 'brown_leather', 'Rob Tuytel'),
    white_marble=('White marble', 'marble', None, 1.5, .12, 0, 1024, 72, TEXTURES + '2021/10/04/marble-white-007/', 'Katsukagi'),
    green_marble=('Green marble', 'marble', None, 1.5, .15, 0, 1024, 70, TEXTURES + '2026/09/02/green-marble-gold-encrusted-001/', 'Katsukagi'),
    terrazzo=('Terrazzo', 'marble', '#d9d6d0', 1, .2, 0, 1024, 72, TEXTURES + '2019/07/03/terrazzo-001/', 'Katsukagi'),
    wicker=('Rattan', 'carpet', '#ab9070', .5, .6, 0, 1024, 58, TEXTURES + '2025/10/30/wood-wicker-012/', 'Katsukagi'),
    loop_rug=('Loop wool', 'carpet', '#a39c90', .4, 1, .4, 1024, 58, TEXTURES + '2019/08/22/rug-005/', 'Katsukagi'),
    zellige=('Zellige', 'tile', '#e6dfd0', 1, .1, 0, 1024, 72, 'tools/zellige.py', 'DraftTour'),
    coral_stone=('Coral stone', 'concrete', '#e9e2d3', 2.4, .95, 0, 1536, 56, 'tools/coral.py', 'DraftTour'))
DEEP = dict(coral_stone=coral.DEEP)                     # stand out so far, in mm, that they shade and hide each other: see reliefLight in viewer/finishes.js
DRAWN = dict(zellige=zellige.draw, coral_stone=coral.draw)


def light(v): return np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4)
def seen(v): return np.where(v <= .0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055)


def main(folder):
    said, OUT_KB = json.loads((OUT / 'photos.json').read_text(encoding='utf-8')) if not folder else {}, 0
    OUT.mkdir(exist_ok=True)
    for kind, (name, like, color, size, rough, sheen, px, quality, source, author) in KINDS.items():
        if not folder and kind not in DRAWN: continue
        for old in (OUT / f'{kind}{part}.webp' for part in ('', '-bumps', '-height')): old.unlink(missing_ok=True)
        if kind in DRAWN: c, bumps, *height = DRAWN[kind](); bumps = bumps * 255
        else:
            photo, bumps = (Image.open(next(Path(folder, kind).glob(n + '.*'))).convert('RGB') for n in ('colour', 'normal'))
            c = light(np.asarray(photo, float) / 255)
        mean = c.mean((0, 1))
        q = c / mean                                       # 1 on average in each of red, green and blue
        if px < c.shape[1]: q = np.stack([np.asarray(Image.fromarray(q[..., k].astype('f4')).resize((px, px), Image.BOX)) for k in range(3)], -1)
        top = float(np.percentile(q, 99.7)); q = np.clip(q / top, 0, 1); gain = float(1 / q.mean())      # the colour is multiplied by gain, so the average comes out right
        q *= 1 / gain / q.mean((0, 1))
        for _ in range(4):                                 # squeezing it small shifts the average a little, most of all in a dark stone with bright veins
            Image.fromarray((seen(np.clip(q, 0, 1)) * 255).round().astype('uint8')).save(OUT / f'{kind}.webp', quality=quality, method=6)
            with Image.open(OUT / f'{kind}.webp') as image: q *= 1 / gain / light(np.asarray(image.convert('RGB'), float) / 255).mean((0, 1))
        n = np.asarray(bumps, float) / 127.5 - 1
        files = [f'{kind}.webp']
        if n[..., :2].std() > .02:                         # a polished stone and planed wood are flat
            Image.fromarray(((n + 1) * 127.5).round().clip(0, 255).astype('uint8')).resize((max(px // 2, 512),) * 2, Image.LANCZOS).save(OUT / f'{kind}-bumps.webp', quality={'zellige': 92, 'coral_stone': 62}.get(kind, 86), method=6)          # in a glaze every flaw of the relief shows
            files.append(f'{kind}-bumps.webp')
        if kind in DEEP:
            Image.fromarray((height[0] * 255).round().astype('uint8')).resize((px // 2,) * 2, Image.LANCZOS).save(OUT / f'{kind}-height.webp', quality=45, method=6)
            files.append(f'{kind}-height.webp')
        said[kind] = dict(name=name, like=like, color=color or '#%02x%02x%02x' % tuple((seen(mean) * 255).round().astype(int)), size=size, gain=round(gain, 3), rough=rough, sheen=sheen, source=source, by=author, licence='CC0', **({'deep': DEEP[kind]} if kind in DEEP else {}))
        sizes = [(OUT / f).stat().st_size // 1024 for f in files]; OUT_KB += sum(sizes)
        print(kind, said[kind]['color'], *sizes, 'KB, gain', round(gain, 2))
    print(OUT_KB, 'KB')
    (OUT / 'photos.json').write_text(json.dumps(said, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main(sys.argv[1] if sys.argv[1:] else None)

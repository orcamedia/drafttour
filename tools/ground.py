"""Makes the ground textures of drafttour/viewer/ground from photo textures: python tools/ground.py FOLDER, with FOLDER/<id>/Diffuse.jpg and nor_gl.jpg.
A plan gives each ground a colour. So a texture says only how much lighter or darker each spot is than the whole, and its average is exactly that colour."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / 'drafttour/viewer/ground'
# ground: the texture at polyhaven.com (all CC0), metres of one repeat, how much of its own hues stays, how strong its light and dark, quality, a quarter turn, who made it
KINDS = dict(grass=('leafy_grass', 2, .05, .8, 62, 0, 'Charlotte Baglioni'), paving=('patio_tiles', 2.15, .1, 1, 72, 0, 'Dario Barresi'), decking=('plank_flooring_04', 2, .35, .8, 72, 1, 'Dimitrios Savva'),
             gravel=('gravel_floor_02', 2, .5, 1, 60, 0, 'Dimitrios Savva, Jenelle van Heerden'), flowerbed=('coast_sand_01', 3, .3, 1.1, 60, 0, 'Rob Tuytel'))


def main(folder):
    file = OUT / 'ground.json'; said = json.loads(file.read_text(encoding='utf-8'))      # with the plants of tools/plants.py
    for kind, (name, size, hue, force, quality, turn, author) in KINDS.items():
        photo = Image.open(Path(folder) / name / 'Diffuse.jpg').convert('RGB'); bumps = Image.open(Path(folder) / name / 'nor_gl.jpg').convert('RGB')
        c = np.asarray(photo, float) / 255; c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
        grey = c @ [.2126, .7152, .0722]
        wide = np.asarray(Image.fromarray((np.tile(grey, (3, 3)) * 65535).astype('uint16').astype('int32'), 'I').convert('F').resize((96, 96), Image.BOX).resize((3072, 3072), Image.BICUBIC))[1024:2048, 1024:2048] / 65535
        even = (grey / np.maximum(wide, 1e-4) if kind in ('grass', 'gravel', 'flowerbed') else grey / grey.mean()) ** force       # without large patches, which show as a grid where it repeats
        tone = (c / c.mean((0, 1))) / (grey / grey.mean())[..., None]; q = even[..., None] * (1 + (np.clip(tone, .5, 2) - 1) * hue); q /= q.mean((0, 1))
        top = float(np.percentile(q, 99.5)); q = np.clip(q / top, 0, 1); gain = 1 / q.mean()                # the colour is multiplied by gain, so the average comes out right
        q = np.where(q <= .0031308, q * 12.92, 1.055 * q ** (1 / 2.4) - .055)
        picture = Image.fromarray((q * 255).round().astype('uint8'))
        n = np.asarray(bumps, float) / 127.5 - 1
        if turn: picture = picture.transpose(Image.ROTATE_90); n = np.rot90(n); n = np.stack([-n[..., 1], n[..., 0], n[..., 2]], -1)
        bumpy = n[..., :2].std() > .05                              # paving and boards are as good as flat
        picture.save(OUT / f'{kind}.webp', quality=quality, method=6)
        if bumpy: Image.fromarray(((n + 1) * 127.5).round().clip(0, 255).astype('uint8')).resize((512, 512), Image.LANCZOS).save(OUT / f'{kind}-bumps.webp', quality=60, method=6)
        said[kind] = dict(size=size, gain=round(gain, 3), source=f'https://polyhaven.com/a/{name}', by=author, licence='CC0')
        print(kind, *((OUT / f'{kind}{e}.webp').stat().st_size // 1024 for e in ('', *(['-bumps'] if bumpy else []))), 'KB, gain', round(gain, 2))
    file.write_text(json.dumps(said, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main(sys.argv[1])

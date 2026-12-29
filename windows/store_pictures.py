"""The pictures of the Store package, from the app icon: store_pictures.py <icon.png> <icon-small.png> <folder>

Windows finds the right one by its name: how large the screen shows things (scale), or the exact size (targetsize), with or without a tile behind it.
"""
import sys
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent.parent / 'mac'
INK = (0x1d, 0x1b, 0x19, 255)
SCALES = (100, 125, 150, 200, 400)
TILE = (100, 100, 924, 924)                                # the rounded tile in the icon's picture, which has a margin for the Mac
FLAT = (156, 156, 868, 868)                                # inside the tile's round corners: the mark on nothing but ink


def write(big, small, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with Image.open(big) as one, Image.open(small) as two:
        big, small = one.convert('RGBA'), two.convert('RGBA')

    def rounded(size):
        return (small if size <= 32 else big).crop(TILE).resize((size, size), Image.LANCZOS)

    def tile(width, height):
        """The mark in the middle of a plain tile: the whole tile is ink, so only the mark is seen."""
        side = round(height * .76)
        picture = Image.new('RGBA', (width, height), INK)
        picture.paste(big.crop(FLAT).resize((side, side), Image.LANCZOS), ((width - side) // 2, (height - side) // 2))
        return picture

    with Image.open(HERE / 'project.png') as one, Image.open(HERE / 'project-small.png') as two:       # of a project file
        page, little = one.convert('RGBA'), two.convert('RGBA')
    page.resize((44, 44), Image.LANCZOS).save(out / 'ProjectFile.png')
    for size in (16, 24, 32, 48, 256):
        (little if size <= 32 else page).resize((size, size), Image.LANCZOS).save(out / f'ProjectFile.targetsize-{size}.png')

    grow = lambda size, scale: int(size * scale / 100 + .5)
    for scale in SCALES:
        rounded(grow(50, scale)).save(out / f'StoreLogo.scale-{scale}.png')
        rounded(grow(44, scale)).save(out / f'Square44x44Logo.scale-{scale}.png')
        tile(grow(150, scale), grow(150, scale)).save(out / f'Square150x150Logo.scale-{scale}.png')
        tile(grow(310, scale), grow(150, scale)).save(out / f'Wide310x150Logo.scale-{scale}.png')
    for size in (16, 24, 32, 48, 256):
        for form in ('', '_altform-unplated', '_altform-lightunplated'):
            rounded(size).save(out / f'Square44x44Logo.targetsize-{size}{form}.png')


if __name__ == '__main__':
    write(*sys.argv[1:4])

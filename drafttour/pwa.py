"""Build a project-scoped static editor app, independent of Studio and its token."""
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

from . import editor


def icon(path, size):
    logo = Path(__file__).resolve().parents[1] / 'mac/icon.png'
    if logo.is_file():
        with Image.open(logo) as source:
            image = Image.new('RGB', (1024, 1024), '#29221e')
            mark = source.convert('RGBA').resize((800, 800), Image.Resampling.LANCZOS)
            image.paste(mark, (112, 112), mark)
            image.resize((size, size), Image.Resampling.LANCZOS).save(path)
        return
    # Floor plan with a doorway and a route marker, inside the maskable safe area.
    image = Image.new('RGB', (1024, 1024), '#29221e')
    pen = ImageDraw.Draw(image)
    pen.line([(584, 788), (236, 788), (236, 236), (788, 236), (788, 788), (710, 788)],
             fill='white', width=48, joint='curve')
    pen.line([(462, 236), (462, 454), (788, 454)], fill='white', width=48)
    pen.line([(462, 454), (462, 536)], fill='white', width=48)
    pen.polygon([(610, 536), (718, 700), (610, 656), (502, 700)], fill='#e7b285')
    image.resize((size, size), Image.Resampling.LANCZOS).save(path)


def write(m, out, profile=None):
    out.mkdir(parents=True, exist_ok=True)
    icons = []
    for size in (180, 192, 512):
        file = f'icon-{size}.png'
        icon(out / file, size)
        icons.append(dict(src=file, sizes=f'{size}x{size}', type='image/png', purpose='any maskable'))
    manifest = dict(name=f'DraftTour · {m.name}', short_name='DraftTour', id='./', start_url='./index.html',
                    scope='./', display='standalone', background_color='#f8f7f4', theme_color='#29221e', icons=icons)
    (out / 'manifest.webmanifest').write_text(json.dumps(manifest, indent=2))
    editor.write(m, out / 'index.html', pwa=True, profile=profile)
    files = ['index.html', 'manifest.webmanifest', *(i['src'] for i in icons)]
    worker = Path(__file__).with_name('pwa-worker.js').read_text(encoding='utf-8')
    version = hashlib.sha256(worker.encode())
    for file in files:
        version.update((out / file).read_bytes())
    (out / 'sw.js').write_text(worker.replace('ASSET_FILES', json.dumps(files)).replace('/*VERSION*/', version.hexdigest()[:20]))

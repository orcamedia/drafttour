"""A portable client packet. Only include sheets and images selected for this build."""
import base64
import hashlib
import io
import json
import tempfile
from pathlib import Path

from PIL import Image, ImageOps
from shapely.geometry import Point

from . import cad, schedule, web

HERE = Path(__file__).with_name('packet')


def picture(path):
    with Image.open(path) as image:
        image.thumbnail((1920, 1920))
        image = ImageOps.exif_transpose(image).convert('RGB')
        data = io.BytesIO()
        image.save(data, 'JPEG', quality=88)
    return 'data:image/jpeg;base64,' + base64.b64encode(data.getvalue()).decode()


def attachment(path, mime):
    return 'data:' + mime + ';base64,' + base64.b64encode(path.read_bytes()).decode()


def inventory(floor):
    for item in floor.items:
        centre = Point(item.x, item.d)
        room = next((r.name for r in floor.rooms if r.U.covers(centre)), '')
        name = (item.model or item.type).replace('_', ' ')
        yield dict(room=room, name=name[:1].upper()+name[1:], width=round(item.w),
                   depth=round(item.l), suggested=item.added)


def write(m, dest, tour, sheets, photos=()):
    """sheets is a list of (directory, stem) pairs in floor order."""
    rooms = schedule.rows(m)
    for row in rooms:
        row['size'] = schedule.mm_pair(row)
        row['height'] = schedule.high(row['ceiling'])[0]
    images = {}
    for name, path in photos:
        if name not in {r['room'] for r in rooms}:
            raise ValueError(f'Unknown photo room: {name}')
        if name in images:
            raise ValueError(f'Duplicate photo for {name}')
        images[name] = picture(path)
    pages = []
    for i, (floor, (folder, stem)) in enumerate(zip(m.floors, sheets, strict=True)):
        pages.append(dict(title=floor.title or f'Floor {i+1}', gross=round(floor.gross, 2),
                          items=list(inventory(floor)),
                          image=attachment(folder / (stem+'.png'), 'image/png'),
                          pdf=attachment(folder / (stem+'.pdf'), 'application/pdf')))
    payload = dict(name=m.name, floors=pages, rooms=rooms, images=images, tour=tour.read_text())
    # Keep client decisions scoped to this particular packet, including supplied photos.
    payload['version'] = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]
    page = (HERE / 'index.html').read_text().replace('/*PACKET_JS*/', (HERE / 'app.js').read_text())
    data = json.dumps(payload, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c')
    dest.write_text(page.replace('PACKET_DATA', data))


def studio_page(m):
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder)
        sheets = []
        for i, floor in enumerate(m.floors):
            stem = f'floor-{i+1}'
            cad.draw(floor, out, stem)
            sheets.append((out, stem))
        web.write(m, out/'tour.html')
        write(m, out/'packet.html', out/'tour.html', sheets)
        return (out/'packet.html').read_bytes()

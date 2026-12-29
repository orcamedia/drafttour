"""A portable client packet. Only include sheets and images selected for this build."""
import base64
import hashlib
import json
import tempfile
from pathlib import Path

from shapely.geometry import Point

from . import brand, cad, languages, photos, pricing, schedule, web

HERE = Path(__file__).with_name('packet')


def picture(path):
    return 'data:image/jpeg;base64,' + base64.b64encode(photos.shrink(path)).decode()


def attachment(path, mime):
    return 'data:' + mime + ';base64,' + base64.b64encode(path.read_bytes()).decode()


def inventory(floor):
    for item in floor.items:
        centre = Point(item.x, item.d)
        room = next((r.name for r in floor.rooms if r.U.covers(centre)), '')
        name = (item.model or item.type).replace('_', ' ')
        yield dict(room=room, name=name[:1].upper()+name[1:], width=round(item.w),
                   depth=round(item.l), suggested=item.added)


def write(m, dest, tour, sheets, chosen=(), home=None):
    """sheets is a list of (directory, stem) pairs in floor order. chosen photos go before those named in the plan,
    which are looked up in home, the project folder. Returns the problems with those."""
    rooms = schedule.rows(m)
    for row in rooms:
        row['size'] = schedule.mm_pair(row)
        row['height'] = schedule.high(row['ceiling'])[0]
    images = {}
    for name, path in chosen:
        full = [f"{r['floor']} / {r['room']}" for r in rooms]
        found = [i for i, r in enumerate(rooms) if name in (r['room'], full[i])]
        if not found:
            raise ValueError(f'Unknown photo room: {name}')
        if len(found) > 1:
            raise ValueError(f'Several rooms are called {name}. ' + (
                'Add the floor, for example "' + full[found[0]] + '"' if len({full[i] for i in found}) > 1 else 'Give them different names in the plan'))
        if found[0] in images:
            raise ValueError(f'Duplicate photo for {name}')
        images[found[0]] = picture(path)
    problems = []
    for i, room in enumerate(r for f in m.floors for r in f.rooms):
        if home and room.photo and i not in images:
            try:
                images[i] = picture(photos.find(room.photo, home))
            except (OSError, ValueError) as e:
                problems.append(f'The photo of {room.name} is not in the client packet: {e}')
    pages = []
    for i, (floor, (folder, stem)) in enumerate(zip(m.floors, sheets, strict=True)):
        pages.append(dict(title=floor.title or f'Floor {i+1}', gross=round(floor.gross, 2),
                          items=list(inventory(floor)),
                          image=attachment(folder / (stem+'.png'), 'image/png'),
                          pdf=attachment(folder / (stem+'.pdf'), 'application/pdf')))
    payload = dict(name=m.name, floors=pages, rooms=rooms, images=images, brand=dict(firm=m.brand.get('firm', ''), logo=brand.data_uri(m), disclaimer=m.brand.get('disclaimer', '')), tour=tour.read_text(encoding='utf-8'))
    estimate = pricing.public(m.pricing, m.floors)
    if estimate is not None:
        payload['pricing'] = estimate
        for page, floor in zip(pages, m.floors):
            for row, item in zip(page['items'], floor.items):
                row['parts'] = pricing.parts(m.pricing, floor, item)
    # Keep client decisions scoped to this particular packet, including supplied photos.
    payload['version'] = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]
    script = (HERE / 'app.js').read_text(encoding='utf-8')
    if estimate is not None:
        script = "'use strict';\n" + (HERE.parent / 'estimate.js').read_text(encoding='utf-8') + script
    page = (HERE / 'index.html').read_text(encoding='utf-8').replace('/*SPEECH_JS*/', languages.script('packet')).replace('/*PACKET_JS*/', script)
    data = json.dumps(payload, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c')
    dest.write_text(page.replace('PACKET_DATA', data), encoding='utf-8')
    return problems


def studio_page(m, home=None):
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder)
        sheets = []
        scale = None if len(m.floors) == 1 else max(f.scale or cad.fit(f) for f in m.floors)  # all floors at the same scale
        for i, floor in enumerate(m.floors):
            stem = f'floor-{i+1}'
            cad.draw(floor, out, stem, scale)
            sheets.append((out, stem))
        web.write(m, out/'tour.html')
        write(m, out/'packet.html', out/'tour.html', sheets, home=home)
        return (out/'packet.html').read_bytes()

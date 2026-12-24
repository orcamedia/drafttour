"""List free-standing models or turn a room-by-room proposal into a fresh draft."""
import argparse
from copy import deepcopy
from pathlib import Path
import sys

import yaml
from shapely.geometry import LineString, box

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from drafttour import ceilings, model, models


def catalog():
    for name, info in models.LIBRARY.items():
        if not (info.get('rests') or info.get('hangs')):
            yield name, info['type'], models.read(models.find(name, Path.cwd()))['size']


def small():
    """What the helper does not place: lamps, pictures and things on top. Written as items by hand."""
    for name, info in models.LIBRARY.items():
        if info.get('rests') or info.get('hangs'):
            where = 'on something: above_floor is its height' if info.get('rests') else 'from the ceiling' if info['hangs'] == 'ceiling' else f'on the wall, from {info["hangs"]} up'
            yield name, info['type'], models.read(models.find(name, Path.cwd()))['size'], where


def obstacles(floor):
    yield 'wall or window', floor.solid_walls
    for x, y, w, d in floor.columns:
        yield 'column', box(x-w/2, y-d/2, x+w/2, y+d/2)
    for p in floor.partitions:
        for line in p.lines:
            yield 'partition', LineString(line).buffer(1 + p.thickness / 2)
    for stair in floor.stairs + floor.below:
        yield 'stair', stair.hole
    for void in floor.over:
        yield 'opening above another floor', void.hole
    for lift in floor.lifts:
        yield 'lift', box(*lift.at)
    for door in floor.doors:
        x, y, b, d = door.at
        reach = max(800, 0 if door.slide else (d-y if door.v else b-x)/(2 if door.double else 1))
        approach = [x-reach, y, b+reach, d] if door.v else [x, y-reach, b, d+reach]
        yield 'door approach', door.pose.poly(approach) if door.pose else box(*approach)


def propose(source, proposal, home):
    raw = model.read_yaml(source.read_text(encoding='utf-8'))
    levels = raw.get('floors') or [raw]
    rooms = {str(r['name']): i for i, level in enumerate(levels) for r in level['rooms']}
    if not isinstance(proposal, dict) or not proposal:
        raise ValueError('Provide a mapping from room names to lists of placements.')
    library = {name: (kind, size) for name, kind, size in catalog()}
    pending = []
    for room, placements in proposal.items():
        if room not in rooms or not isinstance(placements, list) or not placements:
            raise ValueError(f'Expected a list of placements for one of {list(rooms)}. Got {room!r}.')
        i = rooms[room]
        items = levels[i].setdefault('items', [])
        for placement in placements:
            if not isinstance(placement, list) or len(placement) != 4:
                raise ValueError('Use [model, x, y, face] for each placement.')
            name, x, y, face = placement
            if not isinstance(name, str) or name not in library:
                raise ValueError(f'Unknown free-standing model {name!r}. Run with --catalog.')
            kind, size = library[name]
            pending.append((i, len(items), room, size[1]))
            items.append(dict(type=kind, model=name, at=[x, y], face=face))
    built = model.parse(deepcopy(raw), source, home)
    for i, index, room, height in pending:
        f = built.floors[i]
        item = f.items[index]
        target = next(r for r in f.rooms if r.name == room)
        label = f'{room}, {item.model} at {item.at}'
        if not target.U.covers(item.area) or not f.shell.covers(item.area):
            raise ValueError(f'{label} extends outside the room')
        if min(ceilings.high(f, x, y) for x, y in item.area.exterior.coords) < height:
            raise ValueError(f'{label} exceeds ceiling height')
        for what, area in obstacles(f):
            if item.area.intersection(area).area > 1:
                raise ValueError(f'{label} overlaps {what}')
        for other in f.items[:index]:
            if other.type in ('rug', 'decor') or other.hang or other.opts.get('above_floor'):
                continue
            if item.area.intersection(other.area).area > 1:
                raise ValueError(f'{label} overlaps {other.model or other.type} at {other.at}')
    for warning in built.warnings:
        print('check:', warning)
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog', action='store_true')
    parser.add_argument('--small', action='store_true', help='Lamps, pictures and things on top, which you write as items yourself')
    parser.add_argument('--home', type=Path, help='Project directory when using an exported draft')
    parser.add_argument('paths', nargs='*', type=Path, help='source.yaml placements.yaml new-draft.yaml')
    args = parser.parse_args()
    if args.small:
        print('model type width depth height (mm) where')
        for name, kind, (w, h, d), where in small():
            print(name, kind, round(w), round(d), round(h), where)
        return
    if args.catalog:
        print('model type width depth height (mm)')
        for name, kind, (w, h, d) in catalog():
            print(name, kind, round(w), round(d), round(h))
        return
    if len(args.paths) != 3:
        parser.error('Provide source.yaml placements.yaml new-draft.yaml or --catalog')
    src, placements, dest = args.paths
    try:
        draft = propose(src, model.read_yaml(placements.read_text(encoding='utf-8')), args.home or src.parent)
        text = yaml.safe_dump(draft, allow_unicode=True, sort_keys=False)
        with dest.open('x') as out:
            out.write(text)
        print(dest)
    except (OSError, ValueError, model.PlanError, yaml.YAMLError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()

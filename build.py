#!/usr/bin/env python3
"""Build a floor plan project.

  .venv/bin/python build.py acme-house           build the plan.yaml of the project acme-house
  .venv/bin/python build.py acme-house --bake    also work out the realistic light in Blender (a few minutes)
  .venv/bin/python build.py acme-house --check   also test the finished tour in a browser
  .venv/bin/python build.py acme-house --vr      show the built tour on a VR headset in the same Wi-Fi
  .venv/bin/python build.py --studio             choose, start and edit projects in the browser
  .venv/bin/python build.py --new "Acme House"   start the project acme-house from the example
  .venv/bin/python build.py --new "Acme House" --dxf plan.dxf    start from a client's CAD drawing

Projects are kept in Documents/Plan2tour/projects. For another place, set PLAN2TOUR_HOME, or add --projects some/folder to any of these.
"""
import argparse
import re
import shutil
import sys
from pathlib import Path
from plan2tour import bake, cad, check, dxf, model, places, schedule, serve, web
from plan2tour.workspace import HOME


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('project', nargs='?', help='folder name of the project')
    ap.add_argument('--new', metavar='NAME', help='start a new project')
    ap.add_argument('--dxf', '--dwg', dest='dxf', metavar='FILE', type=Path, help='with --new: read walls, doors, windows, rooms and furniture from a DXF drawing, or from a DWG if a converter is installed')
    ap.add_argument('--units', choices=list(dxf.UNITS), help='with --dxf: the unit it was drawn in, if it is guessed wrong')
    ap.add_argument('--layer', metavar='NAME=KIND', action='append', default=[], help='with --dxf: what a layer or block holds: ' + ', '.join(dxf.KINDS) + '. Can be repeated')
    ap.add_argument('--bake', action='store_true', help='work out the realistic light in Blender')
    ap.add_argument('--samples', type=int, default=256, help='bake quality: 64 is a quick look, 256 is normal')
    ap.add_argument('--render', action='store_true', help='render perspective PNGs from room viewpoints')
    ap.add_argument('--panorama', action='store_true', help='render full 360 degree JPEGs and an offline viewer')
    ap.add_argument('--room', action='append', default=[], help='render only this room, repeat to select several')
    ap.add_argument('--render-width', type=int, default=1280, help='even image width in pixels, 160 to 4096')
    ap.add_argument('--render-samples', type=int, default=16, help='rays per pixel for room images, 1 to 512')
    ap.add_argument('--check', action='store_true', help='open the finished tour and test every room, the walk and the phone layout')
    ap.add_argument('--edit', action='store_true', help='generate an offline visual editor beside the tour')
    ap.add_argument('--packet', action='store_true', help='also write a single client HTML with plans, room views, inventory, live tour and sign-off')
    ap.add_argument('--packet-photo', nargs=2, action='append', metavar=('ROOM', 'IMAGE'), help='embed a room render in the packet (repeat for other rooms)')
    ap.add_argument('--review', action='store_true', help='also write a second tour on which a client can pin comments and sign off')
    ap.add_argument('--draft', type=Path, help='build an exported YAML draft into output/draft without replacing plan.yaml')
    ap.add_argument('--studio', action='store_true', help='open the local editor. Without a project it shows all of them')
    ap.add_argument('--pages-repo', metavar='OWNER/REPOSITORY', help='with --studio: the GitHub Pages repository that tours may be published to. Without it, publishing is off')
    ap.add_argument('--vr', action='store_true', help='show the built tour to a headset in the same Wi-Fi')
    ap.add_argument('--projects', metavar='DIR', type=Path, help='folder that holds the projects, instead of the usual one')
    a = ap.parse_args()
    if a.room and not (a.render or a.panorama):
        ap.error('--room needs --render or --panorama')
    if (a.render or a.panorama) and (a.vr or a.new or a.studio):
        ap.error('Run --render or --panorama separately from --vr, --new and --studio.')
    shelf = places.Shelf(a.projects.expanduser().resolve()) if a.projects else places.Shelf.usual()
    try:
        shelf.check()
    except places.NoAccess as error:
        sys.exit(str(error))
    if a.dxf and not a.new:
        ap.error('--dxf starts a new project: add --new "Name"')
    if a.new:
        slug = re.sub(r'[^a-z0-9]+', '-', a.new.lower()).strip('-')
        if not slug:
            sys.exit('Use a name with letters or numbers in it')
        to = shelf.own / slug
        if shelf.taken(slug):
            sys.exit(f'{next(r / slug for r in shelf.roots() if (r / slug).exists())} already exists')
        if a.dxf:
            kinds = dict(q.rsplit('=', 1) for q in a.layer if '=' in q)
            if len(kinds) < len(a.layer) or set(kinds.values()) - set(dxf.KINDS):
                ap.error('write --layer "NAME=KIND", with one of: ' + ', '.join(dxf.KINDS))
            try:
                m = dxf.read(a.dxf.expanduser(), a.units, kinds)
            except dxf.ImportProblem as e:
                sys.exit(str(e))
            dxf.write(m, a.new, to)
            dxf.report(m)
            print(f'Created {to}/plan.yaml\n')
            a.project = slug
        else:
            to.mkdir(parents=True)
        if not a.dxf:
            src = (HOME / '_starter' / 'plan.yaml').read_text()
            quoted = '"' + a.new.replace('\\', '\\\\').replace('"', '\\"') + '"'
            (to / 'plan.yaml').write_text(re.sub(r'^name:.*$', lambda _: 'name: ' + quoted, src, count=1, flags=re.M))
            print(f'Created {to}/plan.yaml. Edit it, then run: build.py {slug}')
            return
    if a.studio and not a.project:
        if a.draft:
            ap.error('--draft needs the project it belongs to')
        from plan2tour import studio
        try:
            return studio.run(shelf, a.pages_repo)
        except (studio.StudioError, OSError) as error:
            sys.exit(str(error))
    if not a.project:
        ap.error('give a project name, or --new "Name"')
    project = shelf.find(a.project) or shelf.own / a.project
    src = project / 'plan.yaml'
    out = project / 'output'
    if a.draft:
        src = a.draft.expanduser().resolve()
        out /= 'draft'
        if a.bake:
            ap.error('save the draft as plan.yaml before baking')
    built = out / (a.project.strip('_') + '-tour.html')
    if a.vr:
        if not built.exists():
            sys.exit(f'{built} not found. Build the project first, without --vr')
        return serve.run(built)
    if not src.exists():
        sys.exit(f'{src} not found. Projects: ' + ', '.join(sorted(r['folder'] for r in shelf.rows())))
    try:
        m = model.load(src, project)
    except model.PlanError as e:
        sys.exit(str(e))
    if a.studio:
        from plan2tour import studio
        try:
            return studio.run(shelf if project.parent in shelf.roots() else places.Shelf(project.parent), a.pages_repo, project.name, m)
        except (studio.StudioError, OSError) as error:
            sys.exit(str(error))
    out.mkdir(parents=True, exist_ok=True)
    if a.render or a.panorama:
        from plan2tour import render
        try:
            shots = render.run(m, out/'renders', a.room, a.render, a.panorama, a.render_width, a.render_samples)
        except (render.RenderError, OSError) as error:
            sys.exit(f'Render failed: {error}')
        print(f'  {len(shots)} room images: {out / "renders/gallery.html"}')
    if a.edit:
        from plan2tour import editor
        editor.write(m, out / 'editor.html')
    stem = a.project.strip('_') + '-floor-plan'
    scales, sheets = [], []
    for f in m.floors:                                     # one sheet for each floor, all at the same scale
        name = stem + ('-' + (re.sub(r'[^a-z0-9]+', '-', f.title.lower()).strip('-') or str(f.level + 1)) if f.title else '')
        sheets.append((out, name))
        scales.append(cad.draw(f, out, name, None if len(m.floors) == 1 else max(q.scale or cad.fit(q) for q in m.floors)))
    schedule.write(m, out, a.project.strip('_') + '-room-schedule')
    try:
        light, state = bake.light(m, project, a.bake, a.samples)
    except bake.BakeError as e:
        sys.exit(f'Light bake failed: {e}')
    tour = out / (a.project.strip('_') + '-tour.html')
    web.write(m, tour, light)
    if a.packet or a.packet_photo:
        from plan2tour import packet
        try:
            packet.write(m, out / (a.project.strip('_') + '-packet.html'), tour, sheets, a.packet_photo or [])
        except (ValueError, OSError) as error:
            sys.exit(f'Cannot build client packet: {error}')
    if a.review:
        web.write(m, out / (a.project.strip('_') + '-review.html'), light, review=True)
    for f in m.floors:
        f.path = project / 'plan.yaml'                     # the reference image lives in the project, also for a draft
        if f.reference:
            try:
                web.overlay(f, out / f'check-against-original{f"-{f.level + 1}" if f.title else ""}.png')
            except (OSError, ValueError) as e:
                sys.exit(f'Cannot open reference image: {e}')
    print(f'{m.name}: {sum(not q.tour_only for f in m.floors for q in f.dims)} dimensions match the drawing, outline {sum(f.gross for f in m.floors):.1f} sq m' + (f' on {len(m.floors)} floors' if len(m.floors) > 1 else '') + f', sheet 1:{scales[0]}')
    print('  light:', state)
    for w in m.warnings:
        print('  check:', w)
    problems = check.run(tour, out / 'check') if a.check else []
    for f in sorted(p for p in out.rglob('*') if p.is_file() and not p.name.startswith('.')):
        if f.parent == out:
            print('  ', f)
    if a.review:
        print('  Send the -review.html to the client, or host it. Anyone who has it can see the plan and comment')
    if a.check:
        print('\n'.join(['Tour check found:'] + ['  - ' + p for p in problems]) if problems else 'Tour check passed')
        print(f'  pictures of every view: {out / "check"}')
        sys.exit(bool(problems))


if __name__ == '__main__':
    main()

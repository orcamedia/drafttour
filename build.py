#!/usr/bin/env python3
"""Build a floor plan project.

  .venv/bin/python build.py acme-house           build the plan.yaml of the project acme-house
  .venv/bin/python build.py acme-house --bake    also work out the realistic light (a few minutes)
  .venv/bin/python build.py acme-house --check   also test the finished tour in a browser
  .venv/bin/python build.py acme-house --vr      show the built tour on a VR headset in the same Wi-Fi
  .venv/bin/python build.py --studio             choose, start and edit projects in the browser
  .venv/bin/python build.py --new "Acme House"   start the project acme-house from the example
  .venv/bin/python build.py --new "Acme House" --dxf plan.dxf    start from a client's CAD drawing
  .venv/bin/python build.py --new "Acme House" --pdf plan.pdf --scale 100    the same from a PDF made by a CAD program

Projects are kept in Documents/DraftTour/projects. For another place, set DRAFTTOUR_HOME, or add --projects some/folder to any of these.
"""
import argparse
import os
import re
import shutil
import sys
from pathlib import Path
from drafttour import check, dxf, firm, model, output, pdf, pdf_lines, places, serve
from drafttour.workspace import HOME


def main():
    for out in (sys.stdout, sys.stderr):
        out.reconfigure(encoding='utf-8')                  # on Windows it is something else when another program reads it
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('project', nargs='?', help='folder name of the project')
    ap.add_argument('--new', metavar='NAME', help='start a new project')
    ap.add_argument('--dxf', '--dwg', dest='dxf', metavar='FILE', type=Path, help='with --new: read walls, doors, windows, rooms and furniture from a DXF drawing, or from a DWG if a converter is installed')
    ap.add_argument('--pdf', metavar='FILE', type=Path, help='with --new: read the lines of a PDF that comes from a CAD program. Needs --scale')
    ap.add_argument('--scale', type=float, metavar='N', help='with --pdf: the scale of the drawing, 100 for 1:100')
    ap.add_argument('--page', type=int, default=1, help='with --pdf: which page')
    ap.add_argument('--crop', metavar='L,T,R,B', help='with --pdf: read only this part, in percent of the page from its top left corner, such as 5,5,70,95')
    ap.add_argument('--units', choices=list(dxf.UNITS), help='with --dxf: the unit it was drawn in, if it is guessed wrong')
    ap.add_argument('--layer', metavar='NAME=KIND', action='append', default=[], help='with --dxf or --pdf: what a layer or block holds: ' + ', '.join(dxf.KINDS) + '. Can be repeated')
    ap.add_argument('--bake', action='store_true', help='work out the realistic light, in Blender or with its renderer Cycles alone where that is there')
    ap.add_argument('--samples', type=int, default=256, help='bake quality: 64 is a quick look, 256 is normal. Walls, floors and ceilings take a quarter of it, furniture twice as many')
    ap.add_argument('--render', action='store_true', help='render perspective PNGs from room viewpoints')
    ap.add_argument('--panorama', action='store_true', help='render full 360 degree JPEGs and an offline viewer')
    ap.add_argument('--pano-tour', action='store_true', help='make a 360 degree tour, also called a 720 degree tour: a panorama of every room, joined at the doors, in one offline page')
    ap.add_argument('--room', action='append', default=[], help='render only this room, repeat to select several')
    ap.add_argument('--render-width', type=int, help='even image width in pixels, 160 to 4096: 1280 unless given, and 2048 for --pano-tour')
    ap.add_argument('--render-samples', type=int, help='rays per pixel for room images. photo: 128 unless given, up to 4096. quick: 16, up to 512')
    ap.add_argument('--render-with', choices=['photo', 'quick'], help='photo: Blender draws the room images, or its renderer Cycles alone where that is there. The usual choice. quick: the small renderer')
    ap.add_argument('--glb', action='store_true', help='also write the finished 3D model as one GLB file, which Blender, SketchUp and other 3D programs open')
    ap.add_argument('--check', action='store_true', help='open the finished tour and test every room, the walk and the phone layout')
    ap.add_argument('--pwa', action='store_true', help='build an installable offline editor in output/pwa')
    ap.add_argument('--edit', action='store_true', help='generate an offline visual editor beside the tour')
    ap.add_argument('--packet', action='store_true', help='also write a single client HTML with plans, room views, inventory, live tour and sign-off')
    ap.add_argument('--packet-photo', nargs=2, action='append', metavar=('ROOM', 'IMAGE'), help='embed a room render in the packet (repeat for other rooms)')
    ap.add_argument('--review', action='store_true', help='also write a second tour on which a client can pin comments and sign off')
    ap.add_argument('--draft', type=Path, help='build an exported YAML draft into output/draft without replacing plan.yaml')
    ap.add_argument('--studio', action='store_true', help='open the local editor. Without a project it shows all of them')
    ap.add_argument('--pages-repo', metavar='OWNER/REPOSITORY', help='with --studio: the GitHub Pages repository that tours may be published to. Without it, publishing is off')
    ap.add_argument('--vr', action='store_true', help='show the built tour to a headset in the same Wi-Fi')
    ap.add_argument('--projects', metavar='DIR', type=Path, help='folder that holds the projects, instead of the usual one')
    ap.add_argument('--serve', metavar='PORT', type=int, nargs='?', const=8080, help='run Studio for a team on this port of a server. The password comes from DRAFTTOUR_PASSWORD')
    ap.add_argument('--mcp', action='store_true', help='let an AI assistant work on the projects. Its app runs this by itself: see "Connect an AI assistant" in the README')
    ap.add_argument('--app', action='store_true', help=argparse.SUPPRESS)      # used by the Mac app with --studio
    a = ap.parse_args()
    if a.pwa and (a.studio or a.serve or a.vr):
        ap.error('Build --pwa separately from --studio, --serve and --vr.')
    if a.room and not (a.render or a.panorama) or a.render_with and not (a.render or a.panorama or a.pano_tour):
        ap.error('--room and --render-with need --render or --panorama')
    if (a.render or a.panorama or a.pano_tour) and (a.vr or a.new or a.studio):
        ap.error('Run --render, --panorama or --pano-tour separately from --vr, --new and --studio.')
    shelf = places.Shelf(a.projects.expanduser().resolve()) if a.projects else places.Shelf.usual()
    try:
        shelf.check()
    except places.NoAccess as error:
        sys.exit(str(error))
    if a.mcp:
        from drafttour import mcp
        return mcp.run(shelf)
    if a.serve:
        from drafttour import studio, team
        try:
            return studio.serve_team(shelf, os.environ.get('DRAFTTOUR_PASSWORD', ''), a.serve)
        except (team.TeamError, studio.StudioError, OSError) as error:
            sys.exit(str(error))
    if (a.dxf or a.pdf) and not a.new:
        ap.error('--dxf and --pdf start a new project: add --new "Name"')
    if a.dxf and a.pdf:
        ap.error('give one drawing, --dxf or --pdf')
    if a.pdf and not (a.scale and 1 <= a.scale <= 5000):
        ap.error('--pdf needs the scale of the drawing, such as --scale 100 for 1:100')
    crop = (0, 0, 1, 1)
    if a.crop:
        try:
            crop = tuple(float(v) / 100 for v in a.crop.split(','))
        except ValueError:
            crop = ()
        if len(crop) != 4 or not (0 <= crop[0] < crop[2] <= 1 and 0 <= crop[1] < crop[3] <= 1):
            ap.error('write --crop as left,top,right,bottom in percent, such as 5,5,70,95')
    if a.new:
        slug = re.sub(r'[^a-z0-9]+', '-', a.new.lower()).strip('-')
        if not slug:
            sys.exit('Use a name with letters or numbers in it')
        to = shelf.own / slug
        if shelf.taken(slug):
            sys.exit(f'{next(r / slug for r in shelf.roots() if (r / slug).exists())} already exists')
        if a.dxf or a.pdf:
            kinds = dict(q.rsplit('=', 1) for q in a.layer if '=' in q)
            if len(kinds) < len(a.layer) or set(kinds.values()) - set(dxf.KINDS):
                ap.error('write --layer "NAME=KIND", with one of: ' + ', '.join(dxf.KINDS))
            try:
                if a.pdf:
                    data = a.pdf.expanduser().read_bytes()
                    if not pdf.page(data, a.page)['lines']:
                        sys.exit('This page has no lines to read: it is a scan or a photo. Use Import in Studio, or trace it. Agents: see "Remake" in .agents/skills/drafttour-import/SKILL.md')
                    m = pdf_lines.read(data, a.pdf.name, a.page, crop, a.scale, kinds)
                else:
                    m = dxf.read(a.dxf.expanduser(), a.units, kinds)
            except (dxf.ImportProblem, pdf.PdfError, OSError) as e:
                sys.exit(str(e))
            dxf.write(m, a.new, to)
            dxf.report(m)
            print(f'Created {to}/plan.yaml\n')
            a.project = slug
        else:
            to.mkdir(parents=True)
        if not (a.dxf or a.pdf):
            src = (HOME / '_starter' / 'plan.yaml').read_text(encoding='utf-8')
            quoted = '"' + a.new.replace('\\', '\\\\').replace('"', '\\"') + '"'
            (to / 'plan.yaml').write_text(re.sub(r'^name:.*$', lambda _: 'name: ' + quoted, src, count=1, flags=re.M), encoding='utf-8')
            print(f'Created {to}/plan.yaml. Edit it, then run: build.py {slug}')
            return
    if a.studio and not a.project:
        if a.draft:
            ap.error('--draft needs the project it belongs to')
        from drafttour import studio
        try:
            return studio.run(shelf, a.pages_repo, app=a.app)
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
        from drafttour import studio
        try:
            return studio.run(shelf if project.parent in shelf.roots() else places.Shelf(project.parent, firm=shelf.firm, library=shelf.library), a.pages_repo, project.name, m)
        except (studio.StudioError, OSError) as error:
            sys.exit(str(error))
    try:
        profile = firm.load(shelf.firm)
    except ValueError as e:
        sys.exit(str(e))
    firm.use(m, profile)
    out.mkdir(parents=True, exist_ok=True)
    if a.render or a.panorama:
        from drafttour import render
        try:
            shots = render.run(m, out/'renders', a.room, a.render, a.panorama, a.render_width or 1280, a.render_samples, engine=a.render_with)
        except (render.RenderError, OSError) as error:
            sys.exit(f'Render failed: {error}')
        print(f'  {len(shots)} room images: {out / "renders/gallery.html"}')
        if shots[0]['engine'] == render.QUICK and not a.render_with:
            print('  made by the small renderer. With Blender 5 installed, which is free, they have the quality of a photo')
    if a.pano_tour:
        from drafttour import render
        from drafttour.render import pano
        page = out / f"{a.project.strip('_')}-360.html"
        try:
            shots = pano.tour(m, page, a.render_width or 2048, a.render_samples, engine=a.render_with)
        except (render.RenderError, OSError) as error:
            sys.exit(f'Render failed: {error}')
        print(f'  360° tour with {len(shots)} panoramas: {page}')
    if a.pwa:
        from drafttour import pwa
        pwa.write(m, out / 'pwa', profile=profile)
        print(f'  Installable editor: {out / "pwa/index.html"}')
    if a.edit:
        from drafttour import editor
        editor.write(m, out / 'editor.html', profile=profile)
    stem = a.project.strip('_')
    try:
        made = output.write(m, project, out, stem, bake_light=a.bake, samples=a.samples, client_packet=a.packet, photos=a.packet_photo or [], review=a.review)
    except output.BuildError as e:
        sys.exit(str(e))
    print(f'{m.name}: {sum(not q.tour_only for f in m.floors for q in f.dims)} dimensions match the drawing, outline {sum(f.gross for f in m.floors):.1f} sq m' + (f' on {len(m.floors)} floors' if len(m.floors) > 1 else '') + f', sheet 1:{made.scale}')
    print('  light:', made.light)
    for w in made.warnings:
        print('  check:', w)
    if a.glb:
        from drafttour import glb
        try:
            glb.write(m, out / f'{stem}-model.glb')
        except (glb.GlbError, OSError) as error:
            sys.exit(str(error))
    try:
        problems = check.run(built, out / 'check') if a.check else []
    except check.CheckError as e:
        sys.exit(str(e))
    for f in sorted(p for p in out.rglob('*') if p.is_file() and not p.name.startswith('.')):
        if f.parent == out:
            print('  ', f)
    if a.review:
        print('  Send the -review.html to the client, or host it. Anyone who has it can see the plan and comment')
    if a.check:
        print('\n'.join(['Tour check found:'] + ['  - ' + p for p in problems]) if problems else 'Tour check passed')
        print(f'  pictures of every view: {out / "check/check.html"}')
        sys.exit(bool(problems))


if __name__ == '__main__':
    main()

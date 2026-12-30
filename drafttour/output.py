"""Make every file of a project. build.py and Studio both build through here, so they cannot differ."""
import os
import re
import tempfile
import threading
from types import SimpleNamespace as NS

from . import bake, brand, cabinetlist, cad, elevations, gardenlist, joinery, openinglist, packet, salesplan, schedule, sections, sheetwords, siteplan, web

DRAWING = threading.Lock()                                 # matplotlib keeps settings for the whole program, so Studio draws one project at a time


class BuildError(Exception):
    pass


def sheet_names(m, stem):
    """The file name of each floor's sheet, without its ending."""
    return [f'{stem}-floor-plan{end}' for end in salesplan.endings(m)]


def write(m, project, out, stem, *, bake_light=False, samples=256, client_packet=False, photos=(), review=False):
    """Build into out. The files there are replaced together at the end, so a failed build leaves the earlier ones alone.

    Returns the file names, the sheet scale, the light of the tour and what to look at."""
    try:
        light, state = bake.light(m, project, bake_light, samples)
    except bake.BakeError as e:
        raise BuildError(f'Light bake failed: {e}') from e
    out.mkdir(parents=True, exist_ok=True)
    warnings = list(m.warnings)
    if bake.no_night(m, light):
        warnings.append('The tour has realistic light by day only, so it has no Day and Night buttons. Make the realistic light again for the night')
    if not m.brand.get('disclaimer') and not brand.site_note(m.brand):
        warnings.append('The sheets have no disclaimer, and their line about checking sizes on site is turned off')
    if sheetwords.lacks(m.language):
        warnings.append('The drawings and lists are in English, because this computer has no font for their language: ' + sheetwords.FONTS.get(m.language, sheetwords.PLAIN)[0] + ' or one like it')
    with DRAWING, tempfile.TemporaryDirectory(dir=out, prefix='.building-') as folder:
        new = type(out)(folder)
        names = sheet_names(m, stem)
        with sheetwords.use('en' if sheetwords.lacks(m.language) else m.language):
            common = None if len(m.floors) == 1 else max(f.scale or cad.fit(f) for f in m.floors)   # every floor at the same scale
            scales = [cad.draw(f, new, name, common) for f, name in zip(m.floors, names)]
            schedule.write(m, new, f'{stem}-room-schedule')
            salesplan.write(m, new, stem)
            if getattr(m, 'outside', None): siteplan.write(m, new, f'{stem}-site-plan'); gardenlist.write(m, new, f'{stem}-garden-schedule')
            if getattr(m, 'sections', None): sections.write(m, new, f'{stem}-sections')
            if kitchens := joinery.runs(m):
                cabinetlist.write(m, new, f'{stem}-cabinet-list', kitchens)
                elevations.write(m, new, f'{stem}-elevations', kitchens)
                if any(v.points for r in kitchens for v in r.views): elevations.write(m, new, f'{stem}-services', kitchens, points=True)
            openinglist.write(m, new, f'{stem}-door-window-schedule')
            schedule.walls(m, new, f'{stem}-wall-finishes')
        tour = new / f'{stem}-tour.html'
        web.write(m, tour, light)
        if client_packet or photos:
            try:
                warnings += packet.write(m, new / f'{stem}-packet.html', tour, [(new, name) for name in names], photos, project)
            except (ValueError, OSError) as e:
                raise BuildError(f'Cannot build client packet: {e}') from e
        if review:
            web.write(m, new / f'{stem}-review.html', light, review=True)
        for f in m.floors:
            f.path = project / 'plan.yaml'                 # the reference image lives in the project, also for a draft
            if f.reference:
                try:
                    web.overlay(f, new / f'check-against-original{f"-{f.level + 1}" if f.title else ""}.png')
                except (OSError, ValueError) as e:
                    warnings.append(f'Cannot open reference image, so there is no picture to check the tracing: {e}')
        files = sorted(p.name for p in new.iterdir())
        for name in files:
            os.replace(new / name, out / name)
    for old in out.glob(f'{stem}-room-schedule-*.png'):    # sheets of an earlier, longer schedule
        if old.name not in files and re.fullmatch(r'\d+', old.stem.rsplit('-', 1)[1]):
            old.unlink()
    for what in (f'{stem}-cabinet-list', f'{stem}-elevations', f'{stem}-services', f'{stem}-door-window-schedule', f'{stem}-site-plan', f'{stem}-garden-schedule', f'{stem}-sections'):     # the same, and those of a kitchen, or doors, no longer in the plan
        for old in out.glob(f'{what}*'):
            if old.name not in files and re.fullmatch(r'(-\d+)?\.png|\.pdf|\.csv|\.dxf', old.name.removeprefix(what)): old.unlink()
    for old in out.glob(f'{stem}-wall-finishes*'):         # and of finishes that the plan no longer has
        if old.name not in files and re.fullmatch(r'(-\d+)?\.(pdf|png|csv)', old.name[len(f'{stem}-wall-finishes'):]):
            old.unlink()
    for what in (f'{stem}-floor-plan', f'{stem}-sales-plan'):       # and the sheets of a floor that has another name now
        for old in out.glob(f'{what}*'):
            if old.name not in files and re.fullmatch(r'(-[a-z0-9-]+)?\.(dxf|pdf|png)', old.name.removeprefix(what)): old.unlink()
    return NS(files=files, scale=scales[0], baked=bool(light), light=state, warnings=warnings)

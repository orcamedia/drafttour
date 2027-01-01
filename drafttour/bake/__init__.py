"""Realistic light for the tour. Blender, or its renderer Cycles alone, works out how light spreads through the model once, and the tour shows the result.

The result is kept in projects/<name>/light/. It belongs to one exact layout: after a change to walls, furniture or
ceiling fittings the tour goes back to simple live light until it is baked again.

A plan with `lighting: {night: true}` is baked twice, by day and with only its lamps on. The tour then has Day and Night.
"""
import base64
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import binary_dilation, distance_transform_edt, gaussian_filter, minimum_filter
from scipy.spatial import cKDTree
from .. import basics, cabinets, floorlevels, jobs, lightfiles, models, web, workspace
from ..model import LIGHT_DEFAULTS

HERE = Path(__file__).parent
TOP = 3.2                                                  # brightest light that can be stored
FLOOR = dict(day=.78, night=.5)                            # how bright the middle of the floor is shown
PICTURES = 'floor', 'floor0', 'ceil', 'atlas', 'atlas0', 'small', 'things'      # what a light file holds, see pack
NIGHT = dict(direct=0., sky=.02, warmth=0., softness=0.)   # no sun and a dark blue sky. The lamps are those of the plan
GEOMETRY = 'X Y y ceil doorH outline floor roof plan fullWalls lowWalls columns solid leans windows hoods doors partitions items fittings palette sun stairs voids slab floorLevels wells treads tops caps rises open lifts wallFinishes skirting lightFiles under railings curtains curves skyholes canopies signs letters niches'.split()


# The bar that steadies a shower's glass, as scene.js drew it before January 2027. It is too thin for the light to change with it.
STEADY_BEFORE = 'if (!c) { const e = Math.abs(a) > Math.abs(b) - .001 && a < 0 && b < W - .001 ? b : a, s = e === b ? -1 : 1; bar(m, Math.min(e + s * .06, e + s * .076), Math.max(e + s * .06, e + s * .076), H - .02, H, k, z); } } // the bar at the top holds the free edge to the wall'
# The basin and the toilet as scene.js drew them before December 2026. The light of a plan without either was baked with these lines in the file.
VANITY_BEFORE = '', "mixer('brass', c + rx + .05, .835, k + .07, .24, .13)", 'Math.min(.38, W - .06 - (lit ? .13 : 0))', '2.2'
PLAIN_BATHROOM = r'''  basin: (w, l) => { const q = Math.min(w, l); pan('oak', -w / 2, w / 2, .5, .74, -l / 2, l / 2); box('white', 0, .805, .02, Math.min(.46, w * .86), .13, Math.min(.36, l * .76), { r: .04 }); box('black', 0, .89, -l / 2 + .045, .025, .3, .025); box('black', 0, 1.03, -l / 2 + .11, .025, .02, .14); if (!byWindow(Math.min(.6, w + .04), -l / 2)) { box('mirror', 0, 1.5, -l / 2 + .012, Math.min(.6, w + .04), .8, .016); box('black', 0, 1.5, -l / 2 + .006, Math.min(.62, w + .06), .82, .012); } },
  wc: (w, l) => { box('white', 0, .62, -l / 2 + .1, w, .4, .18, { r: .03 }); const z = l / 2 - .26; box('white', 0, .2, z, w - .02, .4, 0, { cyl: 1, b: .26, sz: 1.3, seg: 24 }); box('white', 0, .42, z, w, .04, 0, { cyl: 1, sz: 1.32, seg: 24 }); box('white', 0, .2, -l / 2 + .16, .24, .4, .3); },
'''


class BakeError(Exception):
    pass


def light(m, project, bake, samples, job=None):
    """Return (the script with the light of every floor or None, one line saying which light the tour has)."""
    views = [(f, night) for night in ([False, True] if m.lighting.get('night') else [False]) for f in m.floors]
    had = [floor_light(f, m.floors, project, False, samples, night=night) for f, night in views]
    if bake:                                               # floors that did not change keep their light
        again = [t is None for t, _ in had]
        job = job or jobs.Job()
        old = [t is not None and '"m":' in t and '"fine":' not in t for t, _ in had]
        for i, n in enumerate(again):                      # day and night share their shapes, so light from before cloth was cut up goes with the other
            if any(again[k] or n for k in range(len(views)) if views[k][0] is views[i][0]) and old[i]: again[i] = True
        todo = [i for i, a in enumerate(again) if a or not any(again)]
        for n, i in enumerate(todo):
            f, night = views[i]
            job.stretch(n / len(todo), (n + 1) / len(todo))
            job.at(0, name(f, night) or 'Preparing the model')
            had[i] = floor_light(f, m.floors, project, True, samples, job, night)
    count = len(m.floors)
    missing = next((s for t, s in had[:count] if t is None), None)
    if missing:                                            # one floor without light would look out of place, so then all use the simple light
        return None, missing
    whole = lambda had: '[' + ','.join(t.removeprefix('const LIGHT=').rstrip().rstrip(';') for t, _ in had) + '];'
    had[count:] = [(t, s if t else 'not worked out for this layout yet. Add --bake for it') for t, s in had[count:]]
    said = '; '.join((f'{name(f, night)}: ' if name(f, night) else '') + s for (f, night), (_, s) in zip(views, had))
    after = had[count:]
    return 'const LIGHT=' + whole(had[:count]) + ('const NIGHT=' + whole(after) if after and all(t for t, _ in after) else ''), said


def name(f, night):
    return ' '.join(filter(None, [f.title, 'at night' if f.title else 'Night'])) if night else f.title


def no_night(m, light):
    """True for a tour with baked light by day whose plan asks for the night, which is not baked yet or too old."""
    return bool(light and m.lighting.get('night') and 'const NIGHT=' not in light)


def clean(text):
    """A kept light file as (its key, its text written again), or (None, None). The file can come with a project from somebody else and goes
    into the tour as a script, so nothing passes but numbers and pictures under the names that the tour knows."""
    try:
        light = json.loads(text.strip().removeprefix('const LIGHT=').removesuffix(';'))
        for name, value in light.items():
            if name == 'key': good = isinstance(value, str) and re.fullmatch(r'[0-9a-f]{16}', value)
            elif name in ('top', 'n', 'm', 'fine'): good = type(value) in (int, float) and 0 <= value < 1e9
            else: good = name in PICTURES and isinstance(value, str) and re.fullmatch(r'data:image/(?:webp|png);base64,[A-Za-z0-9+/]+={0,2}', value)
            if not good: return None, None
    except (ValueError, AttributeError, RecursionError):
        return None, None
    return light.get('key'), 'const LIGHT=' + json.dumps(light, separators=(',', ':')) + ';\n'


def steady(v):
    """The same values without their last decimals. Those of a sloped ceiling or an angled wall come from angles, and differ between a Mac and Windows."""
    if isinstance(v, float): return round(v, 6) + 0. if v % 1 else v
    if isinstance(v, dict): return {k: steady(x) for k, x in v.items()}
    return [steady(x) for x in v] if isinstance(v, (list, tuple)) else v


def floor_light(m, floors, project, bake, samples, job=None, night=False):
    plan = {k: v for k, v in web.data(m, floors).items() if k in GEOMETRY} | dict(sun=m.sun)
    # Hash effective values so a partial edit and explicit defaults share one bake.
    # Exposure is applied by the viewer and never reaches Blender.
    plan['lighting'] = {k: float(m.lighting.get(k, v)) for k, v in LIGHT_DEFAULTS.items() if k != 'exposure'}
    garden = None if m.level else getattr(m, 'outside', None)             # the floors above have none
    if night:                                              # the sun plays no part, so moving it keeps the light of the night
        plan['sun'] = [0, 1, 0]
        plan['lighting'] |= NIGHT | dict(night=1., lamps=plan['lighting']['lamps'] or 1.)
        low = [q for q in garden.data['lights'] if q['type'] == 'path'] if garden else []
        if low: plan['gardenLights'] = [[q['x'], q['d'], q['h'] + q.get('up', 0) - garden.data['drop']] for q in low]      # they light the outer walls and the furniture around them. The ground and the plants get theirs in the tour
    high = garden.data.get('levels') if garden else None
    if high: plan['gardenLevels'] = [[round(q['level'] - garden.data['drop'], 1), q['polys']] for q in high]      # raised and sunken ground, over the floor of the house
    if high and garden.data.get('pits'): plan['gardenPits'] = [[round(q['lo'] - garden.data['drop'], 1), round(q['hi'] - garden.data['drop'], 1), q['polys']] for q in garden.data['pits']]
    plan['items'] = [{k: v for k, v in i.items() if k not in ('svg', 'detail')} for i in plan['items']]
    if any(i.files for i in m.items): plan['models'] = models.mark([m])
    if plan.get('floorLevels'): plan['bare'] = floorlevels.bare(plan)
    text = json.dumps(plan, sort_keys=True)
    drawn = (HERE.parent / 'viewer/scene.js').read_text(encoding='utf-8')
    # Keep existing light maps for plans without library lights or generated furniture.
    drawn = re.sub(r'/\*whole\*/.*?/\*endWhole\*/', '', drawn, flags=re.S)          # what keeps its height under Low walls: the light is the same
    drawn = re.sub(r'/\*taskLamp\*/.*?/\*endTaskLamp\*/\n?', '', drawn, flags=re.S)      # the bulb of a desk's lamp only glows: no bake sees it
    if not any(item.get('lampAt') for item in plan['items']):     # no lamp that stands on the floor or on a table
        drawn = re.sub(r'/\*stands\*/.*?/\*endStands\*/\n?', '', drawn, flags=re.S)
    if not any(item.get('lampWatts') for item in plan['items']):
        drawn = re.sub(r'/\*fixture\*/.*?/\*endFixture\*/', '', drawn, flags=re.S)
    if not any('parametric' in item for item in plan['items']):
        drawn = re.sub(r'/\*parametric\*/.*?/\*endParametric\*/\n?', '', drawn, flags=re.S)
    if not any('parametric' in item and item['type'] == 'cupboard' for item in plan['items']):     # no wardrobe made to measure
        drawn = re.sub(r'  /\*robe\*/.*?/\*endRobe\*/\n', '', drawn, flags=re.S)
    if not any('fronts' in item.get('parametric', {}) for item in plan['items']):     # no cabinet with round ends
        drawn = re.sub(r'/\*round\*/.*?/\*endRound\*/\n?', '', drawn, flags=re.S)
    if any({'left', 'right', 'island', 'splashback', *cabinets.LOOK} & set(i) or any(len(u) > 2 for k in ('units', 'above') for u in i.get(k) or []) for i in plan['items']):     # cabinets drawn to size
        cabinetry = re.search(r'/\*cabinets\*/.*?/\*endCabinets\*/', (HERE.parent / 'viewer/things.js').read_text(encoding='utf-8'), re.S)[0]
        if not any(i.get('wood') or i.get('handles') == 'brass' for i in plan['items']): cabinetry = re.sub(r'/\*wood\*/.*?/\*endWood\*/\n?', '', cabinetry, flags=re.S)
        if not any(len(u) > 2 and u[2].get('with') in cabinets.INSIDE for i in plan['items'] for q in (i, i.get('left'), i.get('right')) if q for u in q.get('units') or []): cabinetry = re.sub(r'/\*inside\*/.*?/\*endInside\*/', '', cabinetry, flags=re.S)     # no open wardrobe
        if not any('start' in u[2] for i in plan['items'] for q in (i, i.get('left'), i.get('right')) if q for u in q.get('above') or [] if len(u) > 2): cabinetry = re.sub(r'/\*start\*/.*?/\*endStart\*/', '', cabinetry)     # every wall unit at its usual height
        drawn += cabinetry
    # What was added to scene.js for doors in glass, between these marks, does nothing in other plans. Those keep the light they have.
    if not any(d.get('screen') for d in plan['doors']): drawn = re.sub(r'/\*\+\*/.*?/\*-\*/', '', drawn)
    if not any('design' in w for w in plan['windows']) and not any('height' in d or 'look' in d for d in plan['doors']): drawn = re.sub(r'/\*design\*/.*?/\*endDesign\*/', '', drawn, flags=re.S)
    if '"ribbed"' not in json.dumps([plan['windows'], plan['doors'], plan.get('skyholes')]): drawn = re.sub(r'/\*rib\*/.*?/\*endRib\*/\n?', '', drawn, flags=re.S)      # no ribbed glass
    if not any('cloth' in d or 'paint' in d for d in plan['doors']): drawn = re.sub(r'/\*doorLook\*/.*?/\*endDoorLook\*/', '', drawn, flags=re.S)      # no door with a look of its own
    if not any(d.get('relief') not in (None, 'panels', 'arch') for d in plan['doors']): drawn = re.sub(r'/\*carve\*/.*?/\*endCarve\*/', '', drawn, flags=re.S)      # only the carving that was there first
    if not any('parts' in d for d in plan['doors']): drawn = re.sub(r'/\*doorParts\*/.*?/\*endDoorParts\*/\n?', '', drawn, flags=re.S)      # the usual handles, and glass in one pane
    if not any('relief' in d for d in plan['doors']): drawn = re.sub(r'/\*relief\*/.*?/\*endRelief\*/\n?', '', drawn, flags=re.S)      # no carved door
    if not any('hatch' in w for w in plan['windows']): drawn = re.sub(r'/\*hatch\*/.*?/\*endHatch\*/', '', drawn, flags=re.S)      # no opening without glass
    if not any('form' in w for w in plan['windows']): drawn = re.sub(r'/\*form\*/.*?/\*endForm\*/', '', drawn, flags=re.S)      # no window with an outline of its own
    if not any(w.get('wall') for w in plan['windows']): drawn = re.sub(r'/\*corner\*/.*?/\*endCorner\*/', '', drawn, flags=re.S)      # no glass around a corner
    if not any('bend' in q for q in plan.get('tops', [])): drawn = re.sub(r'/\*vault\*/.*?/\*endVault\*/\n?', '', drawn, flags=re.S)      # no curved ceiling
    if not plan.get('skyholes'): drawn = re.sub(r'/\*skyhole\*/.*?/\*endSkyhole\*/', '', drawn, flags=re.S)      # no opening in a ceiling
    if not any(q.get('color') for q in [*plan['stairs'], *plan['voids']]): drawn = re.sub(r'/\*woodStair\*/.*?/\*endWoodStair\*/', '', drawn, flags=re.S)      # no stairs of timber
    if not any(q.get('winders') for q in plan['stairs']): drawn = re.sub(r'/\*winder\*/.*?/\*endWinder\*/', '', drawn, flags=re.S)      # no steps that turn
    if not any('also' in q for q in plan.get('lifts') or []): drawn = re.sub(r'/\*through\*/.*?/\*endThrough\*/', '', drawn, flags=re.S)      # every lift has one door here
    if not any('trim' in d for d in plan['doors']): drawn = re.sub(r'/\*trim\*/.*?/\*endTrim\*/', '', drawn, flags=re.S)      # no glass door with a frame of its own
    if not any('arch' in o or 'form' in o for o in plan['windows'] + plan['doors'] + (plan.get('niches') or [])): drawn = re.sub(r'/\*arch\*/.*?/\*endArch\*/', '', drawn, flags=re.S)
    if not any('board' in f for f in plan.get('wallFinishes') or []): drawn = re.sub(r'/\*board\*/.*?/\*endBoard\*/', '', drawn, flags=re.S)     # no round corners
    if not any(f['kind'] in ('slats', 'fluted') and 'board' not in f for f in plan.get('wallFinishes') or []): drawn = re.sub(r'\n        /\*cut\*/.*?/\*endCut\*/', '', drawn, flags=re.S)     # no battens for a door or a window to cut through
    if not plan.get('curves'): drawn = re.sub(r'/\*curve\*/.*?/\*endCurve\*/', '', drawn, flags=re.S)
    if not plan.get('curtains'): drawn = re.sub(r'/\*curtains\*/.*?/\*endCurtains\*/\n?', '', drawn, flags=re.S)
    if not any(r['type'] == 'timber' for r in plan.get('railings') or []): drawn = re.sub(r'/\*timber\*/.*?/\*endTimber\*/', '', drawn, flags=re.S)
    if not plan.get('railings'): drawn = re.sub(r'/\*rail\*/.*?/\*endRail\*/\n', '', drawn, flags=re.S)     # no balcony and no railing
    if not plan.get('floorLevels'): drawn = re.sub(r'/\*level\*/.*?/\*endLevel\*/', '', drawn, flags=re.S)      # a floor that is level everywhere
    if not plan.get('lowWalls'):
        drawn = re.sub(r'/\*low\*/.*?/\*endLow\*/', '', drawn, flags=re.S)
    if not plan.get('lightFiles'): drawn = re.sub(r'/\*lightFile\*/.*?/\*endLightFile\*/', '', drawn, flags=re.S)      # no lamp with a light file
    if not plan.get('skirting'): drawn = re.sub(r'/\*skirting\*/.*?/\*endSkirting\*/\n', '', drawn, flags=re.S)      # no board along the foot of the walls
    if not plan.get('canopies'): drawn = re.sub(r'/\*canopy\*/.*?/\*endCanopy\*/\n', '', drawn, flags=re.S)      # nothing hangs over the front
    if not plan.get('niches'): drawn = re.sub(r'/\*niche\*/.*?/\*endNiche\*/\n', '', drawn, flags=re.S)
    if not plan.get('signs'): drawn = re.sub(r'/\*sign\*/.*?/\*endSign\*/\n', '', drawn, flags=re.S)
    if not plan.get('wallFinishes'):                       # no finish on a wall of its own
        drawn = re.sub(r'/\*wallFinish\*/.*?/\*endWallFinish\*/\n', '', drawn, flags=re.S)
    if not any(item.get('computer') == 'laptop' for item in plan['items']):
        drawn = re.sub(r'/\*laptop\*/.*?/\*endLaptop\*/', '', drawn, flags=re.S)
    if not any('drawers' in item or item.get('lamp') is False for item in plan['items']):     # no desk with drawers or without its lamp
        drawn = re.sub(r'/\*desk\*/.*?/\*endDesk\*/\n?', '', drawn, flags=re.S)
    if not any(basics.drawn(item) for item in plan['items']):     # basic furniture in its usual sizes
        drawn = re.sub(r'/\*basics\*/.*?/\*endBasics\*/', '', drawn)
    if 'frame' not in (plan.get('palette') or {}):          # frames keep their black
        drawn = re.sub(r'/\*frame\*/.*?/\*endFrame\*/\n?', '', drawn, flags=re.S)
    if not any('colors' in item for item in plan['items']):     # no piece in a colour of its own
        drawn = re.sub(r'/\*own\*/.*?/\*endOwn\*/', '', drawn, flags=re.S)
    if 'under' not in plan: drawn = re.sub(r'/\*attic\*/.*?/\*endAttic\*/\n', '', drawn, flags=re.S)      # no roof lower than the walls
    if not any('cloth' in item for item in plan['items']):      # no piece covered with a cloth of its own
        drawn = re.sub(r'/\*cloth\*/.*?/\*endCloth\*/', '', drawn, flags=re.S)
    used = {item['type'] for item in plan['items']}
    if not used & {'basin', 'wc', 'shower', 'tub'} and not re.search(r'"(china|brass|amber|lamp)"', text):     # no bathroom: as scene.js was before it had these
        drawn = re.sub(r'(/\*bath\*/  basin: .*?/\*endBath\*/\n)', lambda _: PLAIN_BATHROOM, drawn, flags=re.S)
        drawn = re.sub(r'/\*bath\*/.*?/\*endBath\*/', '', drawn, flags=re.S)
    if not any(item.get('design') == 'vanity' for item in plan['items']):     # as scene.js was before the tap of a vanity turned to its bowl
        before = iter(VANITY_BEFORE)
        drawn = re.sub(r'/\*vanity\*/.*?/\*endVanity\*/', lambda _: next(before), drawn, flags=re.S)
    if not any('tint' in item for item in plan['items']): drawn = re.sub(r'/\*tint\*/.*?/\*endTint\*/\n?', '', drawn, flags=re.S)      # no coloured glass
    if 'tub' not in used: drawn = re.sub(r'/\*tub\*/.*?/\*endTub\*/\n?', '', drawn, flags=re.S)
    drawn = re.sub(r'/\*steady\*/.*', lambda _: STEADY_BEFORE, drawn)      # to the end of its line
    if 'shower' not in used: drawn = re.sub(r'/\*shower\*/.*?/\*endShower\*/', '', drawn, flags=re.S)
    if 'locker' not in used: drawn = re.sub(r'/\*locker\*/.*?/\*endLocker\*/', '', drawn, flags=re.S)
    if not any(item['type'] == 'shelf' and 'height' in item for item in plan['items']):     # every rack is as tall as racks were
        drawn = re.sub(r'/\*rack\*/.*?/\*endRack\*/', '', drawn, flags=re.S)
    hangs = plan['fittings']
    if not any(f['type'] == 'track' and 'drop' in f or 'surface' in f for f in hangs):     # no track on wires and no downlight on the surface
        drawn = re.sub(r'/\*hung\*/.*?/\*endHung\*/', '', drawn, flags=re.S)
    if not any('flipped' in f for f in hangs): drawn = re.sub(r'/\*otherEnd\*/.*?/\*endOtherEnd\*/', '', drawn, flags=re.S)     # the spots of every track are on their usual side
    if 'wall_light' not in used: drawn = re.sub(r'/\*sconce\*/.*?/\*endSconce\*/\n?', '', drawn, flags=re.S)
    if 'wall_light' not in used and not any(f['type'] in ('floating', 'led_ceiling') for f in hangs): drawn = re.sub(r'/\*led\*/.*?/\*endLed\*/', '', drawn, flags=re.S)
    if not any(f['type'] == 'beam' for f in hangs): drawn = re.sub(r'/\*beam\*/.*?/\*endBeam\*/\n?', '', drawn, flags=re.S)
    if not any('beam' in q for q in [*hangs, *plan['items']]):     # no lamp throws a cone
        drawn = re.sub(r'/\*cone\*/.*?/\*endCone\*/', '', drawn, flags=re.S)
    ends = [tuple(f['line'][k:k + 2]) for f in hangs if f['type'] in ('duct', 'pipe') for k in (0, 2)]
    if len(ends) == len(set(ends)): drawn = re.sub(r'/\*bends\*/.*?/\*endBends\*/', '', drawn, flags=re.S)     # no two ducts or pipes meet at their ends
    if not any('drop' in f for f in plan['fittings']):     # no duct, pipe or tray, and no air conditioner that hangs down
        drawn = re.sub(r'/\*exposed\*/.*?/\*endExposed\*/', '', drawn, flags=re.S)
    mark = lambda t: hashlib.sha256((t + drawn).encode()).hexdigest()[:16]
    key = mark(json.dumps(steady(plan), sort_keys=True))
    kept = project / 'light' / ('light' + (f'-{m.level + 1}' if m.level else '') + ('-night' if night else '') + '.js')
    if bake:
        kept.parent.mkdir(exist_ok=True)
        t = time.time()
        workspace.put(kept, run(text, key, samples, models.used([m]), job, name(m, night)).encode())
        return clean(kept.read_text(encoding='utf-8'))[1], f'baked in {time.time() - t:.0f} s, {kept.stat().st_size / 1e6:.1f} MB'
    if not kept.exists():
        return None, 'simple live light. Add --bake for realistic light'
    try:
        had, light = clean(kept.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError):
        had = light = None
    if not light:
        return None, 'simple live light, because the saved light could not be read. Run again with --bake'
    if had != key and had != mark(text):                   # light from before January 2027 has every decimal in its key
        return None, 'simple live light, because the layout or lighting changed since the last bake. Run again with --bake'
    return light, 'baked'


def program(name, env, *places):
    p = os.environ.get(env) or shutil.which(name) or next((p for p in places if Path(p).exists()), None)
    if not p:
        raise BakeError(f'{name} was not found. Install it, or set {env} to its full path')
    return p


def missing():
    """What has to be installed before light can be made, or ''."""
    try:
        program('node', 'NODE', *NODE)
    except BakeError:
        return 'Realistic light needs Node.js. Install it from nodejs.org, then try again.'
    return '' if maker() else 'Realistic light needs Blender 5, which is free. Install it from blender.org, then try again.'


def maker():
    """(what works out the light, whether it is Cycles without Blender), or None. Blender goes first, as for the pictures of rooms."""
    from ..render import cycles                            # not at the top: render needs this file
    try:
        blender = program('blender', 'BLENDER', *BLENDER)
        if shutil.which(blender) or not cycles.program(): return blender, False      # BLENDER can name one that is no longer there
    except BakeError:
        pass
    return (str(cycles.program()), True) if cycles.program() else None


def slow():
    """Whether light is worked out on the processor here, so that Studio can say so before."""
    from ..render import cycles
    return bool((found := maker()) and found[1] and cycles.slow())


NODE = '/usr/local/bin/node', '/opt/homebrew/bin/node'
# On Windows the installer puts each version in a folder of its own, such as Blender 5.2: the newest one is taken.
BLENDER = ('/Applications/Blender.app/Contents/MacOS/Blender', r'C:\Program Files\Blender Foundation\Blender\blender.exe',
           *sorted(map(str, Path(r'C:\Program Files\Blender Foundation').glob('Blender*/blender.exe')), reverse=True))
STEPS = dict(atlas='walls and furniture', floor='floor', ceil='ceiling', small='small parts', atlas0='walls without the added furniture', floor0='floor without the added furniture')


def shares(samples):
    """How many samples go to the walls, floors and ceilings, and how many to furniture and small parts. The first are pictures, which the
    denoiser cleans, and they take most of the time. The others are measured at single points, which nothing cleans, and are quick."""
    return max(1, samples // 4), samples * 2


def run(plan, key, samples, shapes, job=None, title=''):
    job, done = job or jobs.Job(), [0, 6]
    say = lambda part, text: job.at(part, f'{title} · {text}' if title else text[0].upper() + text[1:])

    def line(text):
        words = text.split()
        if words[:2] == ['BAKE', 'steps']:
            done[1] = int(words[2])
            say(.05, 'light on the ' + STEPS['atlas'])
        elif words == ['BAKE', 'compiling']: say(.05, 'preparing the graphics chip, which takes a minute the first time')
        elif words[:2] == ['BAKE', 'sample']:              # within a step, which can take minutes on a processor
            job.at(.05 + .9 * (done[0] + .95 * int(words[2]) / int(words[3])) / done[1])
        elif words[:1] == ['BAKE'] and len(words) > 1 and words[1] in STEPS:
            done[0] += 1
            left = list(STEPS.values())[done[0]:done[1]]
            say(.05 + .9 * done[0] / done[1], 'light on the ' + left[0] if left else 'putting it together')
    node = program('node', 'NODE', *NODE)
    if not maker(): raise BakeError(missing())
    renderer, alone = maker()
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / 'plan.json').write_text(plan, encoding='utf-8')
        (d / 'models.json').write_text(json.dumps(shapes), encoding='utf-8')
        code, _, errors = job.run([node, str(HERE / 'export.js'), str(d / 'plan.json'), str(d)])
        if code: raise BakeError(errors[-1500:])
        if files := json.loads(plan).get('lightFiles'):
            made = json.loads((d / 'scene.json').read_text(encoding='utf-8')); lightfiles.prepare(d, made['lights'], files)
            (d / 'scene.json').write_text(json.dumps(made), encoding='utf-8')
        if alone:
            from . import cycles_bake
            told = []

            def invoke(args, heard, env):
                code, said, errors = job.run(args, heard, d, env)
                return (errors or said)[-1500:] or 'Cycles stopped' if code else ''
            wrong = cycles_bake.make(d, renderer, *shares(samples), invoke, lambda text: (told.append(text), line(text)))
            if wrong: raise BakeError(wrong)
            said = '\n'.join(told)
        else:
            code, said, errors = job.run([renderer, '-b', '--factory-startup', '--python-exit-code', '1', '-P', str(HERE / 'blender_bake.py'), '--', str(d), *map(str, shares(samples))], line)
            if code or 'BAKE done' not in said: raise BakeError((said + errors)[-2500:])
        if 'BAKE device CPU' in said: print('  no graphics chip found, so the light was worked out on the processor')
        if os.environ.get('BAKE_KEEP'): shutil.copytree(d, os.environ['BAKE_KEEP'], dirs_exist_ok=True)
        return pack(d, key, FLOOR['night' if json.loads(plan)['lighting'].get('night') else 'day'])


def pack(d, key, bright=FLOOR['day']):
    S = json.loads((d / 'scene.json').read_text(encoding='utf-8'))
    raw = {p.stem: np.maximum(np.nan_to_num(np.load(p)), 0) for p in d.glob('*.npy')}
    lit = raw['floor'].mean(2)
    on = lit > lit.max() * 1e-4
    tint = np.maximum(np.median(raw['floor'][on], axis=0), 1e-6) if on.any() else np.ones(3)
    k = bright / np.median(lit[on]) * (tint.mean() / tint) ** .45 if on.any() else 1   # same brightness for every project, and part of the yellow taken out
    smooth = lambda a, s: np.stack([gaussian_filter(a[..., c], s, mode='nearest') for c in range(3)], -1)
    done, strips = set(), [t for t in json.loads((d / 'plan.json').read_text(encoding='utf-8')).get('tops', []) if t.get('bend')] if (d / 'plan.json').exists() else []
    for n in ('atlas', 'atlas0'):
        if n in raw:
            if strips:
                for p in {tuple(p.get('patch', p['lm'])): p.get('wallFace', p) for p in S['panels']}.values(): above(raw[n], p, strips)
            for p in S['panels']:
                x, y, w, h, _ = p.get('patch', p['lm'])
                if 'patch' in p:                           # shared by the pieces of a wall under a curved ceiling: filled up to its edges, and smoothed once
                    if (n, x, y) in done: continue
                    done.add((n, x, y)); part = raw[n][y:y + h, x:x + w]; dark = part.max(2) <= 0
                    fill(part, dark)
                elif strips: fill(raw[n][y:y + h, x:x + w], raw[n][y:y + h, x:x + w].max(2) <= 0)
                raw[n][y:y + h, x:x + w] = smooth(raw[n][y:y + h, x:x + w], .6)
            free = np.ones(raw[n].shape[:2], bool)
            for p in S['panels']: x, y, w, h, _ = p.get('patch', p['lm']); free[y:y + h, x:x + w] = False
            fill(raw[n], free)
    if 'ceil' in raw:                                      # the ceiling goes on over the walls, where it is black
        lit = raw['ceil'].max(2)
        fill(raw['ceil'], binary_dilation(lit <= lit.max() * 1e-4, iterations=3))
    out = dict(key=key, top=TOP, n=S['total'])
    small = glaze(weld(raw.pop('small'), d), d, S['parts'])
    raw['small'] = small[:S['total']]
    if S['corners']:                                       # a model has one value for each of its corners
        i = np.fromfile(d / 'index.u32', np.uint32)
        n = np.bincount(i, minlength=S['corners'])
        raw['things'] = np.stack([np.bincount(i, small[S['total']:, c], S['corners']) / np.maximum(n, 1) for c in range(3)], -1)
        out['m'], out['fine'] = S['corners'], 1            # fine: with cloth cut up, see finerCloth in things.js
    for n, a in raw.items():
        if n in ('small', 'things'):
            side = int(np.ceil(len(a) ** .5))
            a = np.concatenate([a, np.zeros((side * side - len(a), 3))]).reshape(side, side, 3)
            im, fmt, o = np.sqrt(np.clip(a * k / TOP, 0, 1)), 'PNG', dict(optimize=True)
        else:
            c = np.clip(a * k / TOP, 0, 1)
            im, fmt, o = np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055), 'WEBP', dict(quality=96, method=6)
        b = io.BytesIO()
        Image.fromarray((im * 255 + .5).astype(np.uint8)).save(b, fmt, **o)
        out[n] = f'data:image/{fmt.lower()};base64,' + base64.b64encode(b.getvalue()).decode()
    return 'const LIGHT=' + json.dumps(out, separators=(',', ':')) + ';\n'


def above(a, p, strips):
    """Blackens what was measured of a wall above the curved ceiling in front of it, where the sun comes in. It is filled again from below."""
    if p['v'][0] or p['v'][2] or p['v'][1] <= 0: return
    x, y, w, h, turn = p['lm']; nu, nv = (h, w) if turn else (w, h)
    edge = min(.005 / max(np.hypot(p['u'][0], p['u'][2]), .01), .5); along, up = np.clip(np.arange(round(nu)) / max(nu - 1, 1), edge, 1 - edge), np.arange(round(nv)) / max(nv - 1, 1)
    at = np.array([p['o'][i] + p['u'][i] * along + p['n'][i] * .003 for i in (0, 2)]) * 1000        # just in front of the wall
    top = np.full(len(along), np.inf)
    for t in strips:
        for rings in t['polys']:
            inside = np.zeros(len(along), bool)
            for r in rings:
                for (x0, d0), (x1, d1) in zip(r, r[1:] + r[:1]):
                    if d0 != d1: inside ^= ((d0 > at[1]) != (d1 > at[1])) & (at[0] < (x1 - x0) * (at[1] - d0) / (d1 - d0) + x0)
            height, right, down = t['plane']
            top[inside] = np.minimum(top[inside], (height / 1000 + right * at[0] / 1000 + down * at[1] / 1000)[inside])
    top = minimum_filter(top, 3, mode='nearest')           # where it is steep, the lower of its neighbours
    hidden = p['o'][1] + p['v'][1] * up[:, None] > top - .025
    if turn: hidden = hidden.T
    r, c = round(y), round(x); part = a[r:r + hidden.shape[0], c:c + hidden.shape[1]]; part[hidden[:part.shape[0], :part.shape[1]]] = 0


def fill(a, dark):
    """Gives the dark pixels of a picture the light of the nearest others. A hard edge to black would show as a line beside it, also after the picture is made smaller."""
    if dark.any() and not dark.all(): a[:] = a[tuple(distance_transform_edt(dark, return_distances=False, return_indices=True))]


def glaze(a, d, parts):
    """China is white, smooth and measured at many points close together, so the grain of the bake would show as smudges:
    every point takes the mean of those within a few centimetres that face its way. Cloth too, where the edge of a shadow would show the triangles as teeth."""
    pos = np.fromfile(d / 'pos.f32', np.float32).reshape(-1, 3)
    nor = np.fromfile(d / 'nor.f32', np.float32).reshape(-1, 3)
    a, first = a.copy(), 0
    for p in parts:
        part = slice(first, first + p['n'])
        first += p['n']
        if p['mat'] != 'china' and not p.get('soft'): continue
        wide = .065 if p.get('soft') else .03
        _, at, back = np.unique(np.column_stack([np.round(pos[part] * 1000), np.round(nor[part] * 8)]).astype(np.int32), axis=0, return_index=True, return_inverse=True)
        x, n, light = pos[part][at], nor[part][at], a[part][at]
        far, near = cKDTree(x).query(x, k=min(64, len(x)))
        w = np.exp(-(far / wide) ** 2) * np.clip((n[near] * n[:, None]).sum(2), 0, 1) ** 4
        a[part] = ((light[near] * w[..., None]).sum(1) / w.sum(1)[:, None])[back.ravel()]
    return a


def weld(a, d):
    """Average the corners that meet at one point and face the same way, so small parts shade smoothly."""
    pos = np.fromfile(d / 'pos.f32', np.float32).reshape(-1, 3)
    nor = np.fromfile(d / 'nor.f32', np.float32).reshape(-1, 3)
    _, i, n = np.unique(np.column_stack([np.round(pos * 1000), np.round(nor * 8)]).astype(np.int32), axis=0, return_inverse=True, return_counts=True)
    i = i.ravel()
    return np.stack([np.bincount(i, a[:, c]) / n for c in range(3)], -1)[i]

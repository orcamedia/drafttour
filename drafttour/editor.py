"""Package an offline editor with this project's plan and CAD symbols."""
import hashlib
import json
from pathlib import Path

import yaml

from . import basics, brand, cabinets, doors, firm, languages, levels, lightfiles, lights, model, models, niches, openingstyles, outside, packs, parametric, photofinish, pools, railings, shopfront, skirting, tilings, wall_finishes, walllights, web, workspace
from .symbols import SYMBOLS, svg

HERE = Path(__file__).parent
EDITOR = HERE / 'editor'
# The editor's scripts that others build on, in the order they load. A new tool is a new file in editor/ and is named nowhere:
# every script that is not named here loads after these, by name, and app.js loads last. Name a script here only when another
# one needs it earlier.
ORDER = '''
    speech angles snap shape measure services ruler outline ceilings lights walk dxf level slants steps glass footprint detect scan pick sizes fit
    rooms import revise tour save build logo details options photos jobs seat gltf furniture configure cabinetry parametric furnish
    materials themes assistant generate estimate pricing lighting stairs lifts floors drafting sketch group hold'''.split()


def scripts():
    """The editor's own scripts in the order they load, as (name, file). estimate.js is beside this file: the client packet uses it too."""
    rest = sorted(p.stem for p in EDITOR.glob('*.js') if p.stem not in ORDER and p.stem != 'app')
    return [(name, HERE / 'estimate.js' if name == 'estimate' else EDITOR / f'{name}.js') for name in [*ORDER, *rest, 'app']]


def write(m, out, studio=None, home=None, profile=None, *, pwa=False):
    if pwa and studio is not None:
        raise ValueError("Installable editors must be independent of Studio.")
    raw = yaml.safe_load(m.path.read_text(encoding='utf-8'))
    if studio:
        workspace.embed(raw, home or m.path.parent)
    options = raw.pop('design_options', None)
    custom = raw.pop('custom_models', {})
    # Keep the unedited fields (including dates) in their YAML form, for the plan and for each floor.
    pieces = lambda part: {key: yaml.safe_dump({key: value}, allow_unicode=True, sort_keys=False) for key, value in part.items()}
    source = dict(plan=pieces(raw), floors=[pieces(f) for f in raw.get('floors') or []])
    shapes = {}
    for name, symbol in SYMBOLS.items():
        _, outline, detail = symbol(1000, 1000, {})
        shapes[name] = svg(outline + detail or [('c', 0, 0, 350)])
    library = {key: models.read(models.find(key, m.path.parent)) for key in models.LIBRARY}
    library.update({k: v for k, v in models.used(m.floors).items() if k not in custom})
    def scene(design):
        rows = [web.data(f, design.floors) for f in design.floors]
        for i, f in enumerate(design.floors):
            rows[i]['start'] = f.start
            if i:
                rows[i]['shellUnion'] = model.polys(design.floors[i-1].shell.union(f.shell))
        return rows

    data = dict(serviceTypes=model.SERVICES, exposed=model.EXPOSED, led=dict(model.LED, shines=model.SHINES, tones=model.TONES), wallPoints=model.POINTS, raw=raw, source=source, models=scene(m), name=m.name, tour=m.tour, starts=[f.start for f in m.floors], shapes=shapes,
                custom=custom, catalog={**models.LIBRARY, **{k: dict(type='box', group='Imported') for k in custom}},
                brand=firm.public(m.brand), firm=firm.public(profile or {}), languages=languages.names(), speech=dict(names=languages.names()) if studio else languages.alone(m.language))
    data['cabinetRules'] = dict(inside=cabinets.INSIDE, limits=cabinets.LIMITS, split=cabinets.SPLIT, towers=cabinets.TOWERS, colours=cabinets.COLOURS, filler=cabinets.FILLER, boards=cabinets.BOARDS, hob=cabinets.HOB, joined=cabinets.JOINED, low=cabinets.LOW, ends=cabinets.ENDS, flue=cabinets.FLUE, knees=cabinets.KNEES)
    data['furnitureRules'] = dict(limits=parametric.LIMITS, families=parametric.FAMILIES, finishes=parametric.FINISHES, door=parametric.DOOR, sizes=parametric.SIZES, look=parametric.LOOK, strips=parametric.STRIPS)
    data['wallLights'] = dict(usual=walllights.USUAL, metals=walllights.METALS, shines=walllights.SHINES, tones=walllights.TONES, limits=walllights.LIMITS, gap=walllights.GAP, place=walllights.PLACE)
    data['doorReliefs'], data['doorHandles'] = doors.RELIEFS, dict(kinds=doors.HANDLES, metals=doors.METALS, bars=doors.BARS, below=doors.BELOW)
    data['openingStyles'] = dict(styles=openingstyles.STYLES, vent=openingstyles.VENT, own=openingstyles.OWN, on_top=openingstyles.ON_TOP)
    data['basics'] = dict(heights=basics.HEIGHTS, headboard=basics.HEADBOARD, chairs=basics.CHAIRS, seats=basics.SEATS)
    data['ceilingLights'] = lights.STYLES
    data['beams'], data['aimed'] = lights.BEAMS, lights.AIMED
    data['outsideRules'] = dict(roofs=outside.ROOFS, beyond=outside.BEYOND, covers=outside.COVERS, wade=outside.WADE, grounds=outside.GROUNDS, forms=pools.FORMS, corners=pools.CORNERS, entries=pools.ENTRIES, fences=outside.FENCES, leaves=outside.LEAVES, gate=outside.GATE, dormers=outside.DORMERS, plants=outside.PLANTS, climb=outside.CLIMB, bloom=outside.BLOOM, species=outside.SPECIES, lights=outside.LIGHTS, planting=outside.PLANTING, spread=outside.SPREAD, margin=outside.MARGIN, limits=outside.LIMITS, steps=outside.STEPS, spacing=outside.SPACING, walls=outside.WALLS, wall_sizes=outside.WALL_SIZES, timber=outside.TIMBER, post=outside.POST, frame=outside.FRAME, along=outside.ALONG, low_wall=levels.LOW_WALL, stone=levels.STONE)
    data['ground'], data['photos'] = web.ground(), photofinish.pictures()
    data['tilings'] = tilings.KINDS
    data['floorKeys'] = model.KEYS['floor'].split()
    data['railings'] = dict(types=railings.TYPES, words=railings.WORDS, width=railings.WIDTH, height=railings.HEIGHT, lowest=railings.LOWEST, highest=railings.HIGHEST, inset=railings.INSET, near=railings.NEAR, short=railings.SHORT)
    data['wallFinishes'] = dict(kinds=wall_finishes.KINDS, flat=list(wall_finishes.FLAT), patterns=wall_finishes.PATTERNS, tiles=wall_finishes.TILES, glow=wall_finishes.GLOW, board=wall_finishes.BOARD, corners=wall_finishes.CORNERS, radius=wall_finishes.ROUND, edges=wall_finishes.EDGES, out=wall_finishes.OUT, tall=wall_finishes.TALL, near=wall_finishes.NEAR, inside=wall_finishes.INSIDE)
    own = lightfiles.patterns()
    data['lightFiles'], data['lightPatterns'], data['lightRules'] = {k: q for k, q in m.light_files.items() if q is not own.get(k)}, own, dict(v=lightfiles.V, around=lightfiles.AROUND, most=lightfiles.MOST, takes=lightfiles.TAKES)
    data['shopfront'] = dict(kinds=shopfront.KINDS, lit=shopfront.LIT, weights=shopfront.WEIGHTS, sign=shopfront.SIGN, limits=shopfront.LIMITS, longest=shopfront.LONGEST, head=shopfront.HEAD, letters=shopfront.letters())
    data['niches'] = dict(usual=niches.USUAL, limits=niches.LIMITS, shelf=niches.SHELF, lit=niches.LIT, thick=niches.THICK, left=niches.LEFT, apart=niches.APART)
    data['skirting'] = dict(styles=skirting.STYLES, usual=skirting.USUAL, limits=skirting.LIMITS, over=skirting.OVER, formed=list(wall_finishes.FORMED), fitted=skirting.FITTED, reach=skirting.REACH)
    if options:
        data['designs'] = options
        for entry, design in zip(options['alternatives'], m.alternatives, strict=True):
            library.update({k: v for k, v in models.used(design.floors).items() if k not in custom})
            entry['models'] = scene(design)
            if studio:
                workspace.embed(entry['plan'], home or m.path.parent)
    # A model of a downloaded collection that the plan uses, named collection/id: what is known of it, or a box while nothing is.
    data['catalog'].update({name: packs.card(name) or dict(type='box', group='Collection', collection=packs.named(name)[0]) for name in library if packs.named(name)})
    if studio:
        data['studio'] = studio
    else:
        data['viewer'] = dict(page=web.template(), scripts=web.viewer_scripts())
    if pwa:
        data['pwa'] = hashlib.sha256(m.path.read_bytes()).hexdigest()[:20]
    parts = [web.three_script(), (HERE / 'viewer/scene.js').read_text(encoding='utf-8'), web.daylight(), (HERE / 'viewer/mirrors.js').read_text(encoding='utf-8'),
             (HERE / 'viewer/quality.js').read_text(encoding='utf-8'),
             (HERE / 'viewer/finishes.js').read_text(encoding='utf-8'), (HERE / 'viewer/things.js').read_text(encoding='utf-8'), (HERE / 'viewer/glb.js').read_text(encoding='utf-8'), (HERE / 'viewer/plants.js').read_text(encoding='utf-8'), (HERE / 'viewer/outside.js').read_text(encoding='utf-8'),
             'const DATA=' + json.dumps(data, default=str, allow_nan=False).replace('<', r'\u003c')[:-1] + ',"library":' + models.script(library) + '};',
             *(file.read_text(encoding='utf-8') for _, file in scripts())]
    page = brand.studio((EDITOR / 'index.html').read_text(encoding='utf-8'))
    if pwa:
        page = page.replace('<!--install-->', '<link rel="manifest" href="./manifest.webmanifest">'
                            '<link rel="apple-touch-icon" href="./icon-180.png">'
                            '<meta name="theme-color" content="#29221e">'
                            '<meta name="apple-mobile-web-app-capable" content="yes">')
    page = page.replace('<!--scripts-->', ''.join('<script>' + part.replace('</script', r'<\/script') + '</script>' for part in parts))
    out.write_text(page, encoding='utf-8')

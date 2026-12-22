"""Package an offline editor with this project's plan and CAD symbols."""
import json
from pathlib import Path

import yaml

from . import firm, model, models, parametric, web, workspace
from .symbols import SYMBOLS, svg


def write(m, out, studio=None, home=None, profile=None):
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

    data = dict(serviceTypes=model.SERVICES, raw=raw, source=source, models=scene(m), name=m.name, tour=m.tour, starts=[f.start for f in m.floors], shapes=shapes,
                custom=custom, catalog={**models.LIBRARY, **{k: dict(type='box', group='Imported') for k in custom}},
                brand=firm.public(m.brand), firm=firm.public(profile or {}))
    data['furnitureRules'] = dict(limits=parametric.LIMITS, families=parametric.FAMILIES, finishes=parametric.FINISHES)
    data['floorKeys'] = model.KEYS['floor'].split()
    if options:
        data['designs'] = options
        for entry, design in zip(options['alternatives'], m.alternatives, strict=True):
            library.update({k: v for k, v in models.used(design.floors).items() if k not in custom})
            entry['models'] = scene(design)
            if studio:
                workspace.embed(entry['plan'], home or m.path.parent)
    base = Path(__file__).parent
    if studio:
        data['studio'] = studio
    else:
        data['viewer'] = dict(page=web.template(), scripts=web.viewer_scripts())
    page = (base / 'editor/index.html').read_text(encoding='utf-8')
    for name, value in [('three', (base / 'vendor/three.min.js').read_text(encoding='utf-8')),
                        ('scene', (base / 'viewer/scene.js').read_text(encoding='utf-8')),
                        ('daylight', web.daylight()),
                        ('estimate', (base / 'estimate.js').read_text(encoding='utf-8')),
                        ('finishes', (base / 'viewer/finishes.js').read_text(encoding='utf-8')),
                        ('things', (base / 'viewer/things.js').read_text(encoding='utf-8')),
                        ('data', 'const DATA=' + json.dumps(data, default=str, allow_nan=False).replace('<', r'\u003c')[:-1] + ',"library":' + models.script(library) + '};'),
                        *((f, (base / f'editor/{f}.js').read_text(encoding='utf-8')) for f in ('angles', 'snap', 'shape', 'measure', 'services', 'ruler', 'notes', 'outline', 'ceilings', 'walk', 'dxf', 'level', 'slants', 'steps', 'glass', 'footprint', 'detect', 'scan', 'pick', 'sizes', 'fit', 'rooms', 'import', 'revise', 'tour', 'save', 'build', 'logo', 'details', 'options', 'photos', 'jobs', 'seat', 'gltf', 'furniture', 'configure', 'cabinetry', 'parametric', 'furnish', 'materials', 'themes', 'assistant', 'generate', 'pricing', 'comments', 'lighting', 'stairs', 'lifts', 'floors', 'drafting', 'sketch', 'direct', 'group', 'hold')),
                        ('app', (base / 'editor/app.js').read_text(encoding='utf-8'))]:
        page = page.replace(f'<!--{name}-->', '<script>' + value.replace('</script', r'<\/script') + '</script>')
    out.write_text(page, encoding='utf-8')

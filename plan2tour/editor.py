"""Package an offline editor with this project's plan and CAD symbols."""
import json
from pathlib import Path

import yaml

from . import firm, model, models, web, workspace
from .symbols import SYMBOLS, svg


def write(m, out, studio=None, home=None, profile=None):
    raw = yaml.safe_load(m.path.read_text(encoding='utf-8'))
    if studio:
        workspace.embed(raw, home or m.path.parent)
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
    data = dict(serviceTypes=model.SERVICES, raw=raw, source=source, models=[web.data(f, m.floors) for f in m.floors], name=m.name, tour=m.tour, starts=[f.start for f in m.floors], shapes=shapes,
                custom=custom, catalog={**models.LIBRARY, **{k: dict(type='box', group='Imported') for k in custom}},
                brand=firm.public(m.brand), firm=firm.public(profile or {}))
    data['floorKeys'] = model.KEYS['floor'].split()
    for i in range(1, len(m.floors)):
        data['models'][i]['shellUnion'] = model.polys(m.floors[i-1].shell.union(m.floors[i].shell))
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
                        *((f, (base / f'editor/{f}.js').read_text(encoding='utf-8')) for f in ('angles', 'snap', 'shape', 'measure', 'services', 'ruler', 'outline', 'ceilings', 'walk', 'dxf', 'level', 'slants', 'steps', 'glass', 'footprint', 'detect', 'scan', 'pick', 'import', 'tour', 'save', 'build', 'logo', 'details', 'photos', 'jobs', 'seat', 'gltf', 'furniture', 'cabinetry', 'furnish', 'materials', 'themes', 'assistant', 'pricing', 'lighting', 'stairs', 'lifts', 'floors', 'drafting', 'sketch')),
                        ('app', (base / 'editor/app.js').read_text(encoding='utf-8'))]:
        page = page.replace(f'<!--{name}-->', '<script>' + value.replace('</script', r'<\/script') + '</script>')
    out.write_text(page, encoding='utf-8')

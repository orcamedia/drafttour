"""Package an offline editor with this project's plan and CAD symbols."""
import json
from pathlib import Path

import yaml

from . import models, web
from .symbols import SYMBOLS, svg


def write(m, out, studio=None):
    raw = yaml.safe_load(m.path.read_text())
    # Keep the unedited fields (including dates) in their YAML form, for the plan and for each floor.
    pieces = lambda part: {key: yaml.safe_dump({key: value}, allow_unicode=True, sort_keys=False) for key, value in part.items()}
    source = dict(plan=pieces(raw), floors=[pieces(f) for f in raw.get('floors') or []])
    shapes = {}
    for name, symbol in SYMBOLS.items():
        _, outline, detail = symbol(1000, 1000, {})
        shapes[name] = svg(outline + detail or [('c', 0, 0, 350)])
    library = {key: models.read(models.find(key, m.path.parent)) for key in models.LIBRARY}
    library.update(models.used(m.floors))
    data = dict(raw=raw, source=source, models=[web.data(f, m.floors) for f in m.floors], name=m.name, tour=m.tour, starts=[f.start for f in m.floors], shapes=shapes,
                catalog=models.LIBRARY)
    base = Path(__file__).parent
    if studio:
        data['studio'] = studio
    else:
        scripts = {f: (base / 'viewer' / f).read_text() for f in ('scene.js', 'daylight.js', 'finishes.js', 'things.js', 'vr.js', 'app.js', 'review.js')}
        scripts['three.min.js'] = (base / 'vendor/three.min.js').read_text()
        data['viewer'] = dict(page=web.template(), scripts=scripts)
    page = (base / 'editor/index.html').read_text()
    for name, value in [('three', (base / 'vendor/three.min.js').read_text()),
                        ('scene', (base / 'viewer/scene.js').read_text()),
                        ('daylight', (base / 'viewer/daylight.js').read_text()),
                        ('finishes', (base / 'viewer/finishes.js').read_text()),
                        ('things', (base / 'viewer/things.js').read_text()),
                        ('data', 'const DATA=' + json.dumps(data, default=str, allow_nan=False).replace('<', r'\u003c')[:-1] + ',"library":' + models.script(library) + '};'),
                        *((f, (base / f'editor/{f}.js').read_text()) for f in ('angles', 'snap', 'measure', 'walk', 'dxf', 'detect', 'import', 'tour', 'furniture', 'materials', 'lighting')),
                        ('app', (base / 'editor/app.js').read_text())]:
        page = page.replace(f'<!--{name}-->', '<script>' + value.replace('</script', r'<\/script') + '</script>')
    out.write_text(page)

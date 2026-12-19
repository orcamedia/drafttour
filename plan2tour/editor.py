"""Package an offline editor with this project's plan and CAD symbols."""
import json
from pathlib import Path

import yaml

from . import web
from .symbols import SYMBOLS, svg


def write(m, out):
    raw = yaml.safe_load(m.path.read_text())
    # Keep the unedited top-level fields (including dates) in their YAML form.
    source = {key: yaml.safe_dump({key: value}, allow_unicode=True, sort_keys=False)
              for key, value in raw.items()}
    shapes = {}
    for name, symbol in SYMBOLS.items():
        _, outline, detail = symbol(1000, 1000, {})
        shapes[name] = svg(outline + detail)
    data = dict(raw=raw, source=source, model=web.data(m), shapes=shapes)
    base = Path(__file__).parent
    page = (base / 'editor/index.html').read_text()
    for name, value in [('three', (base / 'vendor/three.min.js').read_text()),
                        ('scene', (base / 'viewer/scene.js').read_text()),
                        ('data', 'const DATA=' + json.dumps(data, default=str, allow_nan=False).replace('<', r'\u003c') + ';'),
                        ('snap', (base / 'editor/snap.js').read_text()),
                        ('measure', (base / 'editor/measure.js').read_text()),
                        ('walk', (base / 'editor/walk.js').read_text()),
                        ('app', (base / 'editor/app.js').read_text())]:
        page = page.replace(f'<!--{name}-->', '<script>' + value.replace('</script', r'<\/script') + '</script>')
    out.write_text(page)

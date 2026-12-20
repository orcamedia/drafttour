"""A parked sliding door must not keep the baked light off the wall behind it."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from plan2tour import bake, model, web

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node') or next((p for p in bake.NODE if Path(p).exists()), None)


@unittest.skipUnless(NODE, 'needs Node.js')
class BakeDoors(unittest.TestCase):
    def free(self, **door):
        path = ROOT / 'projects/_starter/plan.yaml'
        raw = yaml.safe_load(path.read_text(encoding='utf-8'))
        raw['doors'][0].update(door)
        m = model.parse(raw, path)
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / 'plan.json').write_text(json.dumps(web.data(m, m.floors)), encoding='utf-8')
            (home / 'models.json').write_text('{}', encoding='utf-8')
            subprocess.run([NODE, ROOT / 'plan2tour/bake/export.js', home / 'plan.json', home], check=True, timeout=60)
            scene = json.loads((home / 'scene.json').read_text(encoding='utf-8'))
        leaves = sum(bool(p.get('leaf')) for p in scene['panels'])
        return [sum(bool(p.get('free')) for p in scene[k]) for k in ('panels', 'parts')], leaves

    def test_only_doors_on_a_rail_let_light_pass(self):
        (panels, parts), leaves = self.free(slide='wall')
        self.assertTrue(0 < panels < leaves and parts > 0)
        self.assertEqual(self.free()[0], [0, 0])


if __name__ == '__main__':
    unittest.main()

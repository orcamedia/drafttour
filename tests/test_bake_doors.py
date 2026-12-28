"""What the bake gets: an open door must not keep the light off the wall beside it, nor the ground off what stands in a garden."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
import yaml

from drafttour import bake, model, models, web

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node') or next((p for p in bake.NODE if Path(p).exists()), None)


@unittest.skipUnless(NODE, 'needs Node.js')
class BakeDoors(unittest.TestCase):
    def scene(self, m, f=None):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / 'plan.json').write_text(json.dumps(web.data(f or m, m.floors)), encoding='utf-8')
            (home / 'models.json').write_text(json.dumps(models.used([f or m])), encoding='utf-8')
            subprocess.run([NODE, ROOT / 'drafttour/bake/export.js', home / 'plan.json', home], check=True, timeout=60)
            return json.loads((home / 'scene.json').read_text(encoding='utf-8')), np.fromfile(home / 'pos.f32', np.float32).reshape(-1, 3)

    def free(self, **door):
        path = ROOT / 'projects/_starter/plan.yaml'
        raw = yaml.safe_load(path.read_text(encoding='utf-8'))
        raw['doors'][0].update(door)
        scene, _ = self.scene(model.parse(raw, path))
        leaves = sum(bool(p.get('leaf')) for p in scene['panels'])
        return [sum(bool(p.get('free')) for p in scene[k]) for k in ('panels', 'parts')], leaves

    def test_doors_let_light_pass(self):
        """They can be closed in the tour, where the shadow of an open leaf would stay behind."""
        for door in ({}, dict(slide='wall')):
            (panels, parts), leaves = self.free(**door)
            self.assertTrue(0 < panels == leaves and parts > 0, door)

    def test_someone_on_a_rug_has_light(self):
        """The floor under a rug is black in the picture of its light. The light for a person there comes from the floor around it."""
        code = re.search(r'const uncovered = .*?return p; };\n', (ROOT / 'drafttour/viewer/app.js').read_text(encoding='utf-8'), re.S)[0]
        js = code + '''const n=20,p=new Uint8ClampedArray(n*n*4).fill(120),at=(x,y)=>p[(y*n+x)*4];for(let y=5;y<14;y++)for(let x=6;x<16;x++)p.fill(0,(y*n+x)*4,(y*n+x)*4+3);p.fill(200,0,3);
          uncovered(p,n);const none=uncovered(new Uint8ClampedArray(n*n*4),n);console.log(JSON.stringify([at(10,9),at(6,5),at(0,0),Math.max(...none)]))'''
        self.assertEqual(json.loads(subprocess.run([NODE, '-e', js], check=True, capture_output=True, text=True, timeout=60).stdout), [120, 120, 200, 0])

    def test_the_ground_lies_under_what_stands_in_the_garden(self):
        starter = model.load(ROOT / 'projects/_starter/plan.yaml'); self.assertAlmostEqual(self.scene(starter)[0]['ground'], -.05)
        scene, at = self.scene(model.load(ROOT / 'examples/garden-house.yaml'))      # its garden lies 450 mm lower
        self.assertAlmostEqual(scene['ground'], -.455); self.assertLess(at[:, 1].min(), -.4); self.assertGreater(at[:, 1].min(), scene['ground'])

    def test_every_floor_by_day_and_by_night(self):
        """Only the ground floor has the garden. The floors above are baked without it."""
        raw = yaml.safe_load((ROOT / 'examples/garden-house.yaml').read_text(encoding='utf-8')); keys = {*raw} - {'outline', 'walls', 'rooms', 'windows', 'doors', 'items', 'partitions'}
        level = {k: raw[k] for k in ('outline', 'walls')} | dict(rooms=[q | dict(name='Upper ' + q['name']) for q in raw['rooms']])
        many = {k: raw[k] for k in keys if k in raw} | dict(floors=[{k: v for k, v in raw.items() if k not in keys} | dict(name='Ground'), level | dict(name='First')])
        many['outside'] = {k: v for k, v in many['outside'].items() if k != 'roof'}
        m = model.parse(many, ROOT / 'examples/garden-house.yaml'); self.assertEqual(len(m.floors), 2)
        for f in m.floors:
            for night in (False, True): self.assertIn('Add --bake', bake.floor_light(f, m.floors, Path('/none'), False, 8, night=night)[1])


if __name__ == '__main__':
    unittest.main()

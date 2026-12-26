"""The mirror image of a plan, from the editor: every sample plan both ways, built again by the kit."""
import json
import os
import re
import subprocess
import tempfile
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace as NS

import yaml
from shapely.geometry import Polygon

from drafttour import cad, dxf, editor, model, models, symbols, web

ROOT = Path(__file__).resolve().parents[1]
PLANS = [ROOT / 'projects' / n / 'plan.yaml' for n in ('_starter', 'reef-house', 'lagoon-apartment')] + [p for p in sorted((ROOT / 'examples').glob('*.yaml')) if p.stem != 'furniture-pricing']
USUAL = dict(face='down', turn='right')                    # what a plan means when it says nothing


def said(v):
    """The plan without the settings that say what is usual anyway."""
    if isinstance(v, dict): return {k: said(q) for k, q in v.items() if USUAL.get(k) != q}
    return [said(q) for q in v] if isinstance(v, list) else round(v, 1) if isinstance(v, float) else v


class Mirror(unittest.TestCase):
    maxDiff = 2000

    def test_every_sample(self):
        """Twice gives the plan back. Once builds with the same areas and no new notes, and its 3D is the mirror image of the 3D."""
        with tempfile.TemporaryDirectory() as folder:
            def turned(n):
                page = Path(folder) / f'{n}.html'
                editor.write(model.load(PLANS[n]), page)
                ran = subprocess.run(['node', ROOT / 'tests/editor.cjs', page, 'mirror'], capture_output=True, text=True, encoding='utf-8', timeout=180)
                return json.loads(ran.stdout) if not ran.returncode and ran.stdout else ran.stderr[:1500]
            with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool: results = list(pool.map(turned, range(len(PLANS))))
        for name, flipped, w, l, made in results[0]['sofas']:                 # the editor draws a corner sofa as the kit does
            _, outline, detail = symbols.drawn(NS(type='sofa', model=name, w=w, l=l, opts=dict(flipped=flipped)))
            numbers = lambda path: [round(float(n), 1) for n in re.findall(r'-?[\d.]+', path)]
            for mine, his in ((made['svg'], symbols.svg(outline)), (made['detail'], symbols.svg(detail))):
                self.assertEqual(re.sub(r'[-\d. Z]', '', mine), re.sub(r'[-\d. Z]', '', his))
                for u, v in zip(numbers(mine), numbers(his), strict=True): self.assertAlmostEqual(u, v, delta=.11)
        for path, got in zip(PLANS, results, strict=True):
            with self.subTest(plan=path.parent.name if path.stem == 'plan' else path.stem):
                self.assertIsInstance(got, dict, got)
                was = model.parse(got['plan'], path)
                for name, off in [(q[2], q[3]) for q in got['off']]:       # fans and the bottles of a shower are not turned around, and lights that the kit places itself have their spots on the usual side
                    if name != 'decor ceiling_fan' and not name.startswith('shower') and (not name.startswith('decor') or models.LIBRARY.get(name[6:], {}).get('group') == 'Lighting'): self.assertLess(off, .12 if name.startswith('decor') else .06, name)
                for k in (0, 1):
                    self.assertEqual(said(got['twice'][k]), said(got['plan']))
                    now = model.parse(got['mirrored'][k], path)
                    self.assertEqual(len(now.warnings), len(was.warnings), now.warnings)
                    self.assertEqual([got['mirrored'][k].get(q) for q in ('north', 'sun')], [got['plan'].get(q) for q in ('north', 'sun')])
                    rails = lambda sides: sorted(sorted([[round(v) for v in r[:len(r) // 2]], [round(v) for v in r[len(r) // 2:]]]) for q in sides for r in q)
                    for f, (stairs, voids) in zip(now.floors, got['rails'][k], strict=True):       # the editor leaves out a rail along a wall, as the kit does
                        fresh = web.data(f, now.floors)
                        self.assertEqual(rails(stairs), rails([s['rails'] for s in fresh['stairs']]))
                        mine, his = rails(voids), rails([v['rails'] for v in fresh['voids']])
                        self.assertEqual(len(mine), len(his))
                        for u, v in zip(sum(sum(mine, []), []), sum(sum(his, []), []), strict=True): self.assertAlmostEqual(u, v, delta=10)      # the kit leaves 10 mm more beside the way off
                    for a, b, kept in zip(was.floors, now.floors, got['models'][k], strict=True):
                        self.assertAlmostEqual(a.solid_walls.area, b.solid_walls.area, delta=100)
                        self.assertEqual(Counter(d.swing for d in a.doors).total(), Counter(d.swing for d in b.doors).total())
                        for r, s in zip(a.rooms, b.rooms, strict=True):
                            self.assertEqual(r.name, s.name)
                            self.assertAlmostEqual(sum(Polygon(p).area for p in r.polys), sum(Polygon(p).area for p in s.polys), delta=100)
                        fresh = json.loads(json.dumps(web.data(b, now.floors), default=float))      # the editor keeps what a build would give it
                        for key in ('X', 'Y', 'outline', 'columns', 'hoods'): self.assertEqual(said(kept[key]), said(fresh[key]), key)

    def test_flipped(self):
        """A model on the other hand: checked, and still so after a trip through a DXF file."""
        raw = yaml.safe_load((ROOT / 'projects/_starter/plan.yaml').read_text(encoding='utf-8'))
        def plan(**more):
            return model.parse(raw | dict(items=[dict(type='sofa', at=[1000, 1000, 3000, 2600], model='corner_sofa') | more]), PLANS[0])
        self.assertTrue(plan(flipped=True).floors[0].items[0].opts['flipped'])
        self.assertNotIn('flipped', plan(flipped=False).floors[0].items[0].opts)
        with tempfile.TemporaryDirectory() as folder:
            for other in (True, False):
                cad.draw(plan(flipped=other).floors[0], Path(folder), 'sofa')
                dxf.write(dxf.read(Path(folder) / 'sofa.dxf'), 'Back', Path(folder) / 'back')
                back = next(i for i in model.load(Path(folder) / 'back/plan.yaml').floors[0].items if i.type == 'sofa')
                self.assertEqual((back.model, back.opts.get('flipped', False)), ('corner_sofa', other))
        for bad in (dict(flipped='yes'), dict(flipped=1), dict(flipped=True, model=None)):
            with self.subTest(bad=bad), self.assertRaises(model.PlanError) as failed: plan(**bad)
            self.assertIn('flipped must be true or false', str(failed.exception))

    def test_track(self):
        """The spots of a track on the other side of their lights."""
        raw = yaml.safe_load((ROOT / 'projects/_starter/plan.yaml').read_text(encoding='utf-8'))
        plan = lambda **more: model.parse(raw | dict(fittings=[dict(type='track', line=[500, 2000, 4500, 2000]) | more]), PLANS[0]).floors[0].fittings[0]
        self.assertTrue(plan(flipped=True)['flipped'])
        self.assertNotIn('flipped', plan(flipped=False))
        for bad in (dict(flipped=1), dict(type='cove', flipped=True)):
            with self.subTest(bad=bad), self.assertRaises(model.PlanError) as failed: plan(**bad)
            self.assertIn('flipped must be true or false, on a track', str(failed.exception))

    def test_names(self):
        """The editor's page loads some of the tour's scripts too, so a function of one must not take the name of another's."""
        names = Counter()
        for file in (ROOT / 'drafttour/viewer/things.js', ROOT / 'drafttour/viewer/finishes.js', ROOT / 'drafttour/viewer/scene.js', *(ROOT / 'drafttour/editor').glob('*.js')):
            names.update(set(re.findall(r'^(?:/\*\w+\*/)*(?:async )?function (\w+)', file.read_text(encoding='utf-8'), re.M)))
        self.assertEqual([n for n, times in names.items() if times > 1], [])


if __name__ == '__main__':
    unittest.main()

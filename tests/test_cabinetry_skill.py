"""The skill for kitchens and furniture made to size: its examples build, and its helper agrees with what DraftTour draws."""
import json
import re
import runpy
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from shapely.geometry import box

from drafttour import cabinets, model, web

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / '.agents/skills/drafttour-cabinetry'
TEXT = (SKILL / 'SKILL.md').read_text(encoding='utf-8')


def plan(*items):
    return dict(name='Test', ceiling=2500, outline=[[0, 0], [9000, 0], [9000, 9000], [0, 9000]], walls=[[0, 0, 9000, 150], [0, 8850, 9000, 9000], [0, 150, 150, 8850], [8850, 150, 9000, 8850]],
                rooms=[dict(name='Room', rects=[[150, 150, 8850, 8850]])], doors=[dict(at=[7000, 8850, 7900, 9000], swing='up', hinge='left', outside=True)], items=list(items))


class CabinetrySkill(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(sys, 'path', sys.path.copy()):
            cls.helper = runpy.run_path(str(SKILL / 'scripts/fit.py'))

    def test_examples_in_the_skill(self):
        kitchen, second, island, pieces = (model.read_yaml(t) for t in re.findall(r'```yaml\n(.*?)```', TEXT, re.S))
        for items in (kitchen, second, island, pieces):
            m = model.parse(plan(*items), ROOT / 'plan.yaml')
            self.assertEqual([w for w in m.warnings if 'wide' in w or 'stretched' in w], [])
        for items in (kitchen, second, island):
            lines = []; self.helper['report']('kitchen', items[0], ROOT, lines.append)
            self.assertTrue(any('as in the plan' in q for q in lines)); self.assertNotIn('WRONG', str(lines))

    def test_corner_and_row_above(self):
        """A gap of 0 keeps a corner open, in the drawing and in what the helper says. A row above that is too wide is told."""
        o = model.read_yaml(re.findall(r'```yaml\n(.*?)```', TEXT, re.S)[1])[0]; said = lambda q: (lines := [], self.helper['report']('x', q, ROOT, lines.append))[0]
        closed = o | dict(left=o['left'] | dict(above=o['left']['above'][:-1])); wide = o | dict(left=o['left'] | dict(above=o['left']['above'][:-1] + [50]))
        self.assertNotIn('carried on', str(said(o))); self.assertIn('left corner is carried on', str(said(closed))); self.assertIn('50 wider', str(said(wide)))
        with self.assertRaisesRegex(model.PlanError, 'above is wider'): model.parse(plan(wide), ROOT / 'plan.yaml')
        if not shutil.which('node'): self.skipTest('Node is needed to draw the cabinets')
        js = "const {cabinetJoinery}=require('./drafttour/viewer/things.js');console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(i=>cabinetJoinery(i).some(q=>q.front==='wall'))))"
        items = [web.data(model.parse(plan(q), ROOT / 'plan.yaml'))['items'][0] for q in (o, closed)]
        r = subprocess.run(['node', '-e', js], input=json.dumps(items), capture_output=True, text=True, encoding='utf-8', cwd=ROOT)
        self.assertEqual(json.loads(r.stdout or '[]'), [False, True], r.stderr[-500:])

    def test_names_in_the_skill(self):
        """Every `with` and unit it names exists, and it links to files that exist."""
        for name in re.findall(r'with: (\w+)', TEXT): self.assertIn(name, {k for v in cabinets.WITH.values() for k in v})
        for path in (SKILL / 'SKILL.md', ROOT / 'SKILL.md', ROOT / '.agents/skills/drafttour-layout/SKILL.md', ROOT / '.agents/skills/drafttour-import/SKILL.md'):
            for link in re.findall(r'\]\(([^)#]+)\)', path.read_text(encoding='utf-8')):
                if '://' not in link: self.assertTrue((path.parent / link).exists(), f'{path}: {link}')

    def test_same_as_drawn(self):
        """The place it asks for needs no stretching, keeps its corner, and puts the units where DraftTour puts them."""
        base = dict(type='kitchen', depth=580, tall_depth=650, model=[dict(unit='sink_unit', width=700), 'dishwasher'],
                    left=dict(model=[dict(unit='fridge', width=700, height=2400), dict(unit='base_unit', width=450)]), right=dict(model=['base_unit'], depth=420, overhang=250))
        first = dict(down='left', up='right', right='bottom', left='top')
        for face, end in first.items():
            with self.subTest(face=face):
                o = base | dict(face=face, at=[2000, 2000, 6000, 6000]); opts = self.helper['read'](o, ROOT)
                want = self.helper['needs'](opts, 4000); self.assertEqual(want, (1300 + 630 + 470 + 250, 630 + 1150))
                at = self.helper['place'](o['at'], face, *want); i = model.parse(plan(o | dict(at=at)), ROOT / 'plan.yaml').items[0]
                self.assertEqual([round(u[1]) for u in i.opts['units'] + i.opts['left']['units'] + i.opts['right']['units']], [700, 600, 700, 450, 600])
                stands = list(self.helper['standing'](at, face, *want, opts))
                for q in stands: self.assertTrue(i.area.buffer(2).contains(box(*q[3:7])), q)
                fridge = next(q for q in stands if q[2] == 'fridge'); self.assertEqual({fridge[5] - fridge[3], fridge[6] - fridge[4]}, {700, 650})
                sink, washer = stands[0], stands[1]
                self.assertEqual(end, {(True, False): 'left', (False, False): 'right', (False, True): 'bottom', (True, True): 'top'}[(sink[3] < washer[3] if sink[4] == washer[4] else sink[4] < washer[4], sink[4] != washer[4])])
                back = dict(down=(at[1], 2000), up=(at[3], 6000), right=(at[0], 2000), left=(at[2], 6000))[face]; self.assertEqual(*back)

    def test_wrong_input(self):
        with self.assertRaisesRegex(ValueError, 'handles must be'): self.helper['read'](dict(model=['base_unit'], handles='knob'), ROOT)


if __name__ == '__main__':
    unittest.main()

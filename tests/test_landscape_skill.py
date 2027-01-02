"""The landscape skill: what its helper says about gardens whose sizes are known, and whether its examples work."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import re
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

from drafttour import model

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / '.agents/skills/drafttour-landscape'
PAGES = [SKILL / 'SKILL.md', *sorted((SKILL / 'references').glob('*.md'))]
TREE = 'Frangipani (Plumeria rubra)'


def garden(items=(), **outside):
    """A house of 6 x 5 m with a door to the terrace and one to the street, in a garden."""
    return dict(name='Home', ceiling=2700, outline=[[0, 0], [6300, 0], [6300, 5300], [0, 5300]],
                walls=[[0, 0, 6300, 150], [0, 5150, 6300, 5300], [0, 150, 150, 5150], [6150, 150, 6300, 5150]],
                doors=[dict(at=[1000, 5150, 1900, 5300], swing='up', hinge='left', outside=True), dict(at=[1000, 0, 1900, 150], swing='down', hinge='left', outside=True)],
                windows=[dict(at=[3500, 5150, 5500, 5300], sill=900)], rooms=[dict(name='Living room', rects=[[150, 150, 6150, 5150]])],
                items=list(items), outside=dict(plot=[-8000, -8000, 14000, 20000]) | outside)


def paving(*at, **more):
    return dict(type='paving', at=list(at)) | more


def plant(kind, x, d, **more):
    return dict(type=kind, at=[x, d], name=TREE) | more


STREET, BACK = paving(700, -8000, 2200, 0), paving(0, 5300, 6300, 11000)
LAMPS = [dict(type='path', at=[6000, 8000]), dict(type='path', at=[300, 8000])]
table = lambda x, d: dict(type='table', at=[x - 800, d - 450, x + 800, d + 450], chairs="dining")


class LandscapeSkill(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(sys, 'path', sys.path.copy()):
            cls.tool = runpy.run_path(str(SKILL / 'scripts/check.py'))

    def check(self, *items, **outside):
        return self.tool['check'](model.parse(garden(items, **outside), ROOT / 'plan.yaml'))

    def told(self, words, *items, **outside):
        return [o['level'] for o in self.check(*items, **outside)[0] if words in o['text']]

    def test_a_good_garden(self):
        found, facts = self.check(table(3000, 8000), areas=[STREET, BACK], plants=[plant('tree', 3000, 14000)], lights=LAMPS, fence=dict(type='hedge', gates=[dict(at=[1450, -8000], width=1500)]))
        self.assertEqual(found, [])
        self.assertEqual((facts['plants'], facts['lights'], facts['garden, sq m']), (1, 2, 582.6))

    def test_no_outside(self):
        plan = garden(); del plan['outside']
        self.assertEqual([o['level'] for o in self.tool['check'](model.parse(plan, ROOT / 'plan.yaml'))[0]], ['problem'])

    def test_the_way_in(self):
        gate = dict(fence=dict(type='hedge', gates=[dict(at=[1450, -8000], width=1000)])); way = lambda wide: [paving(1450 - wide / 2, -8000, 1450 + wide / 2, 0), BACK]
        self.assertEqual(self.told('no paved way', areas=[BACK], **gate), ['problem'])
        self.assertEqual((self.told('no paved way', areas=way(800), **gate), self.told('narrower than', areas=way(800), **gate)), (['problem'], []))
        self.assertEqual((self.told('no paved way', areas=way(1000), **gate), self.told('narrower than', areas=way(1000), **gate)), ([], ['better']))
        self.assertEqual(self.told('narrower than', areas=way(1300), **gate), [])
        self.assertEqual(len(self.told('soft ground. Put', areas=[BACK])), 1)
        self.assertEqual(self.told('soft ground. Put', areas=[BACK, STREET]), [])

    def test_space_around_a_table(self):
        for d, level in ((6250, ['problem']), (6450, ['better']), (6700, [])): self.assertEqual(self.told('free on one side', table(3000, d), areas=[STREET, BACK]), level, d)
        self.assertEqual(self.told('partly on soft ground', table(3000, 10300), areas=[STREET, BACK]), ['better'])

    def test_trees_near_the_house(self):
        for kind, high, d, level in (('tree', 5000, 6400, ['problem']), ('tree', 5000, 7000, ['better']), ('tree', 5000, 7900, []), ('tree', 9000, 7900, ['better']), ('tree', 9000, 9900, []), ('tree', 14000, 9900, ['better']), ('palm', 9000, 7900, []), ('shrub', 900, 6000, [])):
            self.assertEqual(self.told('from the building', plants=[plant(kind, 10000 if kind == 'none' else 1000, d, height=high)]), level, (kind, high, d))

    def test_coconuts(self):
        palm = lambda x, **more: [plant('palm', x, 8000, name='Coconut palm (Cocos nucifera)') | more]
        self.assertEqual(self.told('drops coconuts', table(3000, 8000), plants=palm(5000)), ['problem'])
        self.assertEqual(self.told('drops coconuts', table(3000, 8000), plants=palm(5600)), [])
        self.assertEqual(self.told('drops coconuts', table(3000, 8000), plants=palm(5000, name='Date palm (Phoenix dactylifera)')), [])

    def test_plants_together(self):
        two = lambda gap: [plant('tree', 1000, 14000, height=5000), plant('tree', 1000 + gap, 14000, height=5000)]
        self.assertEqual((self.told('grow into each other', plants=two(2000)), self.told('grow into each other', plants=two(3000))), (['better'], []))
        shrub = lambda high, x: [plant('shrub', x, 6200, height=high)]
        self.assertEqual((self.told('is covered by', plants=shrub(1800, 4500)), self.told('is covered by', plants=shrub(900, 4500)), self.told('is covered by', plants=shrub(1800, -3000))), (['better'], [], []))
        self.assertEqual(self.told('have no name', plants=[dict(type='tree', at=[1000, 14000])]), ['better'])
        kinds = [plant('tree', 1000, 14000), *[plant('shrub', -7000 + 2000 * n, 18000, name=f'Shrub {n}') for n in range(5)]]
        self.assertEqual(self.told('every one is different', plants=kinds), ['better'])

    def test_pool_and_light(self):
        pool = dict(at=[0, 13000, 7000, 16000], form='rectangle'); deck = paving(-1500, 11000, 8500, 13000)
        self.assertEqual((self.told('dry, paved ground', areas=[BACK], pools=[pool]), self.told('dry, paved ground', areas=[BACK, deck], pools=[pool])), (['better'], []))
        self.assertEqual(self.told('hangs over the pool', plants=[plant('tree', 3000, 12500)], pools=[pool]), ['better'])
        self.assertEqual((self.told('has no lights', areas=[BACK]), self.told('has no lights', areas=[BACK], lights=LAMPS)), (['better'], []))
        bench = dict(type='bench', at=[3000, 16500, 4500, 17000], face='up')
        self.assertEqual((self.told('in the shade', bench), self.told('in the shade', bench, plants=[plant('tree', 3700, 17700)])), (['better'], []))
        self.assertEqual((len(self.told('no garden light', bench, lights=LAMPS)), len(self.told('no garden light', bench, lights=[*LAMPS, dict(type='path', at=[5000, 17500])]))), (1, 0))

    def test_steps_need_light(self):
        high = dict(drop=450, areas=[paving(0, 5300, 6300, 11000, level=450)], steps=[dict(at=[1000, 11000, 3000, 11600], up='up')])
        self.assertEqual((self.told('have no light within', lights=[dict(type='path', at=[6000, 6000])], **high), self.told('have no light within', lights=[dict(type='path', at=[3400, 11800])], **high)), (['better'], []))

    def test_the_examples_of_the_pages(self):
        """Every piece of YAML in the skill is a part of a plan that DraftTour accepts, and a garden its own helper has no problem with."""
        n = 0
        for page in PAGES:
            for text in re.findall(r'```yaml\n(.*?)```', page.read_text(encoding='utf-8'), re.S):
                n += 1
                with self.subTest(page.name, n=n):
                    m = model.parse(garden() | yaml.safe_load(text), ROOT / 'plan.yaml')
                    self.assertEqual([*m.outside.warnings, *[o for o in self.tool['check'](m)[0] if o['level'] == 'problem']], [])
        self.assertEqual(n, 4)

    def test_the_pages_name_what_exists(self):
        text = '\n'.join(p.read_text(encoding='utf-8') for p in PAGES)
        self.assertTrue(text.startswith('---\nname: drafttour-landscape\n'))
        for page in PAGES:
            for link in re.findall(r'\]\((?!http)([^)#]+)\)', page.read_text(encoding='utf-8')): self.assertTrue((page.parent / link).resolve().exists(), f'{page.name}: {link}')
        for path in re.findall(r'`((?:examples|drafttour)/[\w-]+\.\w+)`', text): self.assertTrue((ROOT / path).exists(), path)
        for path in ('SKILL.md', 'README.md', 'AGENTS.md', '.agents/skills/drafttour-design/SKILL.md', '.agents/skills/drafttour-layout/SKILL.md'):
            self.assertIn('drafttour-landscape/SKILL.md', (ROOT / path).read_text(encoding='utf-8'))

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as folder:
            plan = Path(folder) / 'plan.yaml'; plan.write_text(yaml.safe_dump(garden(areas=[BACK])), encoding='utf-8')
            before, out = plan.read_bytes(), io.StringIO()
            with patch.object(sys, 'argv', ['check.py', str(plan), '--json', folder + '/out.json']), redirect_stdout(out): self.tool['main']()
            self.assertIn('has no lights', out.getvalue()); self.assertIn('Not measured', out.getvalue()); self.assertEqual(plan.read_bytes(), before)
            self.assertTrue(json.loads(Path(folder, 'out.json').read_text(encoding='utf-8'))['findings'])
            with patch.object(sys, 'argv', ['check.py', folder + '/none.yaml']), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit): self.tool['main']()


if __name__ == '__main__':
    unittest.main()

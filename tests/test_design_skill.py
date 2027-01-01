"""The design skill: what its helper says about rooms whose sizes are known, and whether its examples work."""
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
SKILL = ROOT / '.agents/skills/drafttour-design'
PAGES = [SKILL / 'SKILL.md', *sorted((SKILL / 'references').glob('*.md'))]


def room(name, items=(), **more):
    """One room of 6 x 5 m with a door and a window."""
    return dict(name='Home', ceiling=2700, outline=[[0, 0], [6300, 0], [6300, 5300], [0, 5300]],
                walls=[[0, 0, 6300, 150], [0, 5150, 6300, 5300], [0, 150, 150, 5150], [6150, 150, 6300, 5150]],
                doors=[dict(at=[5000, 5150, 5900, 5300], swing='up', hinge='left')], windows=[dict(at=[6150, 1500, 6300, 3500], sill=900)],
                rooms=[dict(name=name, rects=[[150, 150, 6150, 5150]])], start=dict(at=[5400, 4600], look=[2000, 1000]), items=list(items), **more)


def kitchen(*units, **more):
    return dict(type='kitchen', at=[150, 150, 150 + sum(u['width'] if isinstance(u, dict) else 600 for u in units), 750], face='down', model=list(units), **more)


wide = lambda unit, width, **more: dict(unit=unit, width=width, **more)
HOB = wide('drawer_unit', 900, **{'with': 'induction_hob'})


class DesignSkill(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(sys, 'path', sys.path.copy()):
            cls.tool = runpy.run_path(str(SKILL / 'scripts/check.py'))

    def check(self, plan, only=None):
        return self.tool['check'](model.parse(plan, ROOT / 'plan.yaml'), only)

    def told(self, plan, words):
        return [(o['level'], o['text']) for o in self.check(plan)[0] if words in o['text']]

    def test_a_good_row(self):
        row = kitchen('fridge', wide('base_unit', 600), wide('sink_unit', 800), 'dishwasher', wide('drawer_unit', 900), HOB, wide('drawer_unit', 400),
                      above=[2000, wide('wall_unit', 600), wide('wall_unit', 900), wide('wall_unit', 900, **{'with': 'hood'}), wide('wall_unit', 400)], under_lights=True)
        plan = room('Kitchen', [row])
        plan['items'][0]['model'][0] = wide('fridge', 600)
        self.assertEqual(self.check(plan)[0], [])
        q = self.check(plan)[1][0]['Kitchen: triangle']
        self.assertEqual((q['hob to sink'], q['sink to fridge'], q['fridge to hob']), (2350, 1300, 3650))

    def test_worktop_beside_the_hob_and_the_sink(self):
        plan = room('Kitchen', [kitchen(wide('tall_unit', 600), 'oven_unit', wide('sink_unit', 800), wide('base_unit', 500), wide('fridge', 700))])
        self.assertEqual([k for k, _ in self.told(plan, 'side of the hob')], ['problem', 'problem'])
        self.assertIn(': 5 mm', self.told(plan, 'short side of the hob')[0][1])
        self.assertIn('580 mm', self.told(plan, 'long side of the sink')[0][1])
        self.assertEqual(self.told(plan, 'prepare food')[0][0], 'problem')
        self.assertTrue(self.told(plan, 'No hood'))

    def test_the_worktop_goes_around_a_corner(self):
        side = dict(model=[wide('base_unit', 600), HOB, wide('base_unit', 600)])
        plan = room('Kitchen', [dict(type='kitchen', at=[150, 150, 2200, 2900], face='down', model=[wide('sink_unit', 800), wide('base_unit', 600)], right=side)])
        run = self.tool['runs'](model.parse(plan, ROOT / 'plan.yaml').floors[0].items[0])[0]
        self.assertEqual([u['name'] for u in run], ['sink_unit', 'base_unit', 'corner', 'base_unit', 'drawer_unit', 'base_unit'])
        self.assertEqual(self.tool['beside'](run, 0), [0, 600 + 650 + 600])
        x, y = run[4]['at']                                     # the hob, at the front of the run on the right wall
        self.assertAlmostEqual(x, 1600, delta=60); self.assertAlmostEqual(y, 150 + 650 + 600 + 450, delta=2)

    def test_sofa_table_rug_and_screen(self):
        sofa = dict(type='sofa', at=[1800, 3800, 4200, 4750], face='up')
        table = lambda gap, w=1200: dict(type='coffee_table', at=[3000 - w / 2, 3800 - gap - 600, 3000 + w / 2, 3800 - gap])
        rug = dict(type='rug', at=[1600, 2000, 4400, 4100]); screen = lambda x: dict(type='screen', at=[x - 610, 150, x + 610, 210])
        lamp = dict(type='box', model='birch_floor_lamp', at=[800, 4300])
        good = [rug, sofa, table(400), screen(3000), lamp]
        self.assertEqual(self.check(room('Living room', good))[0], [])
        for items, words in (([rug, sofa, table(700), lamp], 'Sofa to low table: 700'), ([rug, sofa, table(400, 600), lamp], '25% of the length'), ([sofa, lamp], 'without a low table'),
                             ([dict(type='rug', at=[2400, 2600, 3600, 3700]), sofa, table(400), lamp], 'rug does not reach'), ([rug, sofa, table(400), dict(type='screen', at=[150, 3900, 210, 5100], face='right'), lamp], 'does not face'),
                             ([rug, sofa, table(400)], 'Only light from the ceiling')):
            with self.subTest(words): self.assertTrue(self.told(room('Living room', items, fittings=[dict(type='downlight', at=[3000, 2000])]), words))

    def test_a_lamp_over_the_table(self):
        table = dict(type='table', at=[2000, 2000, 3800, 2900], seats=3)
        lamp = lambda x, height: [dict(type='pendant', at=[x, 2450], height=height, length=900)]
        self.assertEqual(self.check(room('Dining', [table], fittings=lamp(2900, 1550)))[0], [])
        for fittings, words in ((lamp(2900, 2000), 'hangs 1250 mm'), (lamp(3500, 1550), 'middle of the table'), ([], 'No lamp hangs')):
            with self.subTest(words): self.assertTrue(self.told(room('Dining', [table], fittings=fittings), words))
        self.assertTrue(self.told(room('Dining', [dict(table, seats=5)]), 'room for 8'))
        self.assertEqual(self.check(room('Meeting room', [table]))[0], [])

    def test_beds_and_wardrobes(self):
        stands = [dict(type='box', model='nightstand', at=[x, 350]) for x in (2000, 4300)]
        bed = lambda x: dict(type='bed', at=[x, 150, x + 1800, 2150])
        wall = dict(type='cabinet', at=[150, 4550, 2150, 5150], face='up', model=[wide('tall_unit', 1000, height=2600)] * 2)
        lamps = [dict(type='decor', model='birch_wall_sconce', at=[x, 240]) for x in (2000, 4300)]
        self.assertEqual(self.check(room('Bedroom', [bed(2250), *stands, wall, *lamps]))[0], [])
        self.assertEqual(self.told(room('Bedroom', [bed(400)]), 'narrow side')[0][0], 'problem')
        self.assertTrue(self.told(room('Bedroom', [bed(2250)]), 'No wardrobe'))
        self.assertTrue(self.told(room('Bedroom', [bed(2250), dict(wall, at=[150, 4650, 1150, 5150], model=[wide('tall_unit', 1000)])]), '500 mm deep'))

    def test_a_toilet_too_close_to_the_wall(self):
        wc = lambda x: dict(type='wc', at=[x, 150, x + 380, 850], face='down')
        self.assertEqual(self.told(room('Bathroom', [wc(2000)]), 'Middle of the toilet'), [])
        self.assertEqual([k for k, _ in self.told(room('Bathroom', [wc(200)]), 'Middle of the toilet')], ['problem'])

    def test_the_distance_to_the_wall_is_exact(self):
        self.assertIn(': 435 mm', self.told(room('Bathroom', [dict(type='wc', at=[395, 150, 775, 850], face='down')]), 'Middle of the toilet')[0][1])
        self.assertEqual(self.told(room('Bathroom', [dict(type='wc', at=[410, 150, 790, 850], face='down')]), 'Middle of the toilet'), [])

    def test_what_a_bathroom_lacks(self):
        texts = lambda *items, name='Bathroom': [o['text'][:20] for o in self.check(room(name, items))[0]]
        self.assertEqual(texts(), ['No washbasin', 'No bath or shower th'])
        self.assertEqual(texts(dict(type='basin', at=[2000, 150, 2600, 600])), ['No light at the mirr', 'No bath or shower th'])
        self.assertEqual(texts(dict(type='basin', at=[2000, 150, 3200, 650], design='vanity'), dict(type='box', model='birch_soaking_tub', at=[4500, 900])), [])
        self.assertEqual(texts(dict(type='basin', at=[2000, 150, 3200, 650], design='vanity'), name='Guest toilet'), [])

    def test_an_island_leaves_a_row_as_it_is(self):
        row = kitchen(wide('fridge', 700), wide('base_unit', 900), wide('sink_unit', 800), wide('base_unit', 900), HOB, wide('base_unit', 600))
        island = dict(type='kitchen', at=[1500, 1900, 3340, 2800], face='up', model=[wide('drawer_unit', 900)] * 2, island=dict(overhang=300, ends='panel'))
        for items in ([row], [row, island]): self.assertEqual(self.told(room('Kitchen', items), 'fridge to hob'), [])

    def test_a_long_lamp_and_one_with_a_height(self):
        table = dict(type='table', at=[2000, 2000, 3800, 2900], seats=3)
        lamp = lambda **more: dict(type='decor', model='birch_woven_pendant', at=[2900, 2450], **more)
        self.assertEqual(self.told(room('Dining', [table, lamp(above_floor=1500)]), 'lamp'), [])
        self.assertTrue(self.told(room('Dining', [table, dict(lamp(above_floor=1500), model='birch_chandelier')]), 'Keep it at least 300 smaller'))

    def test_too_many_styles(self):
        chairs = [dict(type='chair', model=s + '_lounge_chair', at=[1200 + 1200 * n, 2500]) for n, s in enumerate(('arc', 'birch', 'forge'))]
        self.assertTrue(self.told(room('Den', chairs), '3 library styles'))
        self.assertFalse(self.told(room('Den', chairs[:2]), 'library styles'))

    def test_what_hangs_on_a_wall_is_in_front_of_its_finish(self):
        """A picture between battens is a problem, and one in front of them is not. Nor is a wall lamp on plaster, or a picture beside the finish or above it."""
        def told(d=165, kind='slats', item=None, **more):
            plan = room('Bedroom', [item or dict(type='decor', at=[3000, d], face='down', model='wall_picture')], wall_finishes=[dict(room='Bedroom', line=[1500, 150, 4500, 150], kind=kind, **more)])
            return [k for k, _ in self.told(plan, 'inside the finish')]
        self.assertEqual(told(), ['problem']); self.assertEqual(told(d=220), []); self.assertEqual(told(kind='paint'), []); self.assertEqual(told(glow=True), ['problem']); self.assertEqual(told(to=600), [])
        self.assertEqual(told(kind='limewash', item=dict(type='wall_light', at=[2970, 150, 3030, 260], face='down')), [])

    def test_shower_stands_against_a_wall(self):
        shower = lambda y: room('Bathroom', [dict(type='shower', at=[2000, y, 3400, y + 900], face='down')])
        self.assertEqual(self.told(shower(150), 'no wall behind'), [])
        self.assertEqual([k for k, _ in self.told(shower(1000), 'no wall behind')], ['problem'])

    def test_the_examples_of_the_pages(self):
        """Every piece of YAML in the skill is a part of a plan that DraftTour accepts."""
        n = 0
        for page in PAGES:
            for text in re.findall(r'```yaml\n(.*?)```', page.read_text(encoding='utf-8'), re.S):
                part = yaml.safe_load(text); n += 1
                plan = room('Bedroom', part) if isinstance(part, list) else room('Bedroom') | part
                if 'wall_finishes' in plan: plan['rooms'][0]['name'] = 'Bedroom'
                with self.subTest(page.name): model.parse(plan, ROOT / 'plan.yaml')
        self.assertEqual(n, 6)

    def test_the_pages_name_what_exists(self):
        text = '\n'.join(p.read_text(encoding='utf-8') for p in PAGES)
        self.assertTrue(text.startswith('---\nname: drafttour-design\n'))
        for page in PAGES:
            for link in re.findall(r'\]\((?!http)([^)#]+)\)', page.read_text(encoding='utf-8')): self.assertTrue((page.parent / link).resolve().exists(), f'{page.name}: {link}')
        for path in re.findall(r'`(examples/[\w-]+\.yaml)`', text): self.assertTrue((ROOT / path).exists(), path)
        for style in self.tool['STYLES']: self.assertIn(f'`{style}_`', text)
        for path in ('SKILL.md', 'README.md', '.agents/skills/drafttour-layout/SKILL.md', '.agents/skills/drafttour-cabinetry/SKILL.md'):
            self.assertIn('drafttour-design/SKILL.md', (ROOT / path).read_text(encoding='utf-8'))

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as folder:
            plan = Path(folder) / 'plan.yaml'; plan.write_text(yaml.safe_dump(room('Bedroom', [dict(type='bed', at=[400, 150, 2200, 2150])])), encoding='utf-8')
            before, out = plan.read_bytes(), io.StringIO()
            with patch.object(sys, 'argv', ['check.py', str(plan), '--json', folder + '/out.json']), redirect_stdout(out): self.tool['main']()
            self.assertIn('problem', out.getvalue()); self.assertEqual(plan.read_bytes(), before)
            self.assertTrue(json.loads(Path(folder, 'out.json').read_text(encoding='utf-8'))['findings'])
            out = io.StringIO()
            with patch.object(sys, 'argv', ['check.py', str(plan), '--room', 'kitchen']), redirect_stdout(out): self.tool['main']()
            self.assertIn('Nothing to correct', out.getvalue()); self.assertIn('Not measured', out.getvalue())
            with patch.object(sys, 'argv', ['check.py', folder + '/none.yaml']), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit): self.tool['main']()


if __name__ == '__main__':
    unittest.main()

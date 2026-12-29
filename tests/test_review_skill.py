"""The review skill: what it measures in rooms whose sizes are known."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

import plans

from drafttour import model

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / '.agents/skills/drafttour-review'
SCRIPT = SKILL / 'scripts/review.py'


def office(hall=1500, items=(), door=900, column=(), name='Meeting room', **more):
    """A workroom of 6 x 6 m, a hall and a room at its end. The way out is at the left of the workroom."""
    x = 6200 + hall
    return dict(name='Office', ceiling=2700, outline=[[0, 0], [x + 100, 0], [x + 100, 10000], [0, 10000]],
                walls=[[0, 0, x + 100, 100], [0, 100, 100, 9900], [x, 100, x + 100, 9900], [0, 9900, x + 100, 10000], [6100, 1200, 6200, 6200], [100, 6100, x, 6200]],
                doors=[dict(at=[0, 2000, 100, 3000], swing='right', hinge='top'), dict(at=[x - 200 - door, 6100, x - 200, 6200], swing='down', hinge='left')],
                windows=[dict(at=[1000, 0, 3000, 100], sill=900, head=2100)], columns=list(column),
                rooms=[dict(name='Work', rects=[[100, 100, 6100, 6100]]), dict(name='Hall', rects=[[6200, 1200, x, 6100]]), dict(name=name, rects=[[100, 6200, x, 9900]])],
                start=dict(at=[800, 2500], look=[5000, 2500]), items=list(items), **more)


class ReviewSkill(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(sys, 'path', sys.path.copy()):
            cls.tool = runpy.run_path(str(SCRIPT))

    def review(self, plan, **how):
        facts, found = self.tool['review'](model.parse(plan, ROOT / 'plan.yaml'), **how)
        return facts['floors'][0], found

    def kinds(self, found, kind, level=None):
        return [o for o in found if o['kind'] == kind and level in (None, o['level'])]

    def test_corridor(self):
        for hall, level in ((1500, None), (1000, 'better'), (850, 'problem')):
            with self.subTest(hall=hall):
                _, found = self.review(office(hall, door=700))
                told = self.kinds(found, 'corridor')
                self.assertEqual([(o['level'], o['mm']) for o in told], [(level, hall)] if level else [])

    def test_doors(self):
        for door, level in ((900, None), (800, 'better'), (700, 'problem')):       # 40 is taken off for the leaf
            with self.subTest(door=door):
                facts, found = self.review(office(door=door))
                self.assertEqual(facts['doors'][1]['clear'], door - 40)
                self.assertEqual([o['level'] for o in self.kinds(found, 'door')], [level] if level else [])

    def test_space_behind_a_desk(self):
        for gap, level in ((1100, None), (900, 'better'), (700, 'problem')):
            with self.subTest(gap=gap):
                facts, found = self.review(office(items=[dict(type='desk', at=[100 + gap, 3500, 700 + gap, 4700], face='left')]))
                self.assertAlmostEqual(facts['seats'][0]['behind'], gap, delta=2)
                self.assertEqual([o['level'] for o in self.kinds(found, 'behind')], [level] if level else [])
        # two people back to back share the space
        facts, _ = self.review(office(items=[dict(type='desk', at=[1500, 3500, 2100, 4700], face='right'), dict(type='desk', at=[3900, 3500, 4500, 4700], face='left')]))
        self.assertEqual([s['behind'] for s in facts['seats']], [900, 900])

    def test_each_seat_of_a_table_is_measured(self):
        facts, _ = self.review(office(items=[dict(type='table', at=[1500, 7600, 3900, 8400], seats=3)]))
        self.assertEqual(sorted(s['behind'] for s in facts['seats']), [1400] * 3 + [1500] * 3)
        self.assertEqual(len({tuple(s['at']) for s in facts['seats']}), 6)

    def test_seats_behind_others(self):
        row = lambda gap: [dict(type='desk', at=[100 + 1200 * k, 6100 - gap - 600, 1300 + 1200 * k, 6100 - gap], face='down') for k in range(3)]
        _, found = self.review(office(items=row(900)))              # 300 is left behind people who sit
        told, = self.kinds(found, 'pass')
        self.assertEqual(told['level'], 'problem')
        self.assertIn('2 of 3 seats', told['text'])
        self.assertEqual(self.kinds(self.review(office(items=row(1500)))[1], 'pass'), [])

    def test_guests_daylight_and_the_way_out(self):
        desks = [dict(type='desk', at=[1500 + 1200 * k, 3200, 2700 + 1200 * k, 3800], face='down') for k in range(3)] + [dict(type='desk', at=[4000, 500, 5200, 1100], face='down')]
        facts, found = self.review(office(items=desks))
        self.assertGreater(facts['rooms']['Meeting room']['desks_passed'], 3)
        self.assertTrue(self.kinds(found, 'privacy'))
        self.assertEqual(facts['exits'], 1)
        self.assertAlmostEqual(facts['exit_walk'], 19000, delta=700)      # by hand: 7.3 m in the far room, 5 in the hall, 6.3 to the door
        self.assertEqual([o['level'] for o in self.kinds(found, 'exit')], ['problem'])
        self.assertEqual([o['level'] for o in self.kinds(self.review(office(items=desks), targets=dict(exit_one_way=dict(good=25000)))[1], 'exit')], ['note'])
        self.assertTrue(all(s['window'] for s in facts['seats']))
        far = [dict(type='desk', at=[1500, 8000, 2700, 8600], face='down')]
        self.assertTrue(self.kinds(self.review(office(items=far))[1], 'daylight'))      # no window in that room
        self.assertFalse(self.kinds(self.review(office(items=desks), visitors=['work'])[1], 'privacy'))

    def test_a_desk_in_a_column(self):
        desk = [dict(type='desk', at=[2000, 3000, 3200, 3600], face='down')]
        self.assertEqual(len(self.kinds(self.review(office(items=desk, column=[[2100, 2900, 300]]))[1], 'clash')), 1)
        self.assertEqual(self.kinds(self.review(office(items=desk))[1], 'clash'), [])

    def test_a_home_has_other_targets(self):
        bed = [dict(type='bed', at=[500, 7500, 2100, 9500], face='up')]
        _, found = self.review(office(1000, items=bed))
        self.assertEqual(self.kinds(found, 'corridor') + self.kinds(found, 'exit'), [])

    def test_what_belongs_together_is_not_in_the_way(self):
        stool = [dict(type='kitchen', at=[1500, 8000, 3300, 8900], face='down', model=['base_unit'] * 3), dict(type='chair', model='birch_counter_stool', at=[2300, 8950], face='up')]
        self.assertEqual(self.kinds(self.review(office(items=stool))[1], 'clash'), [])
        self.assertEqual(self.review(office(items=[dict(type='bench', model='birch_window_bench', at=[3000, 8000])]))[0]['seats'], [])
        living = [dict(type='sofa', at=[1000, 3000, 3000, 3900], face='down'), dict(type='coffee_table', at=[1500, 4300, 2500, 4800])]
        sofa = lambda items: [o for o in self.kinds(self.review(office(items=items))[1], 'front') if 'sofa' in o['text']]
        self.assertTrue(sofa(living))                                               # an office
        self.assertEqual(sofa(living + [dict(type='bed', at=[500, 7500, 2100, 9500], face='up')]), [])

    def test_narrow_gaps(self):
        """Between two things that people squeeze through to save a walk, or because there is no other way."""
        row = lambda gap, end: [dict(type='cupboard', at=[100, 3800, 2600, 4200], face='up'), dict(type='cupboard', at=[2600 + gap, 3800, end, 4200], face='up')]
        gaps = lambda items: self.kinds(self.review(office(items=items))[1], 'gap')
        one, = gaps(row(450, 5400)); self.assertEqual((one['level'], one['mm'], one['good'], one['ids']), ('better', 450, 800, ['items-0', 'items-1'])); self.assertLess(abs(one['at'][0] - 2825), 60)
        self.assertIn('two cupboards in Work', one['text']); self.assertIn('Leave 350 mm more, or close it', one['fix'])
        only, = gaps(row(450, 6100)); self.assertEqual(only['level'], 'problem'); self.assertIn('Part of Work can only be reached', only['text'])
        self.assertEqual(gaps(row(700, 5400)), []); self.assertEqual(gaps(row(150, 5400)), [])      # wide enough, and too narrow for anyone to try
        self.assertEqual(gaps(row(450, 3700)), [])                                              # the way around it is as short
        self.assertEqual(gaps([dict(type='cupboard', at=[500, 4500, 3000, 6100], face='up')]), [])      # it leads nowhere
        self.assertEqual(gaps(row(450, 5400)[:1] + [dict(type='box', model='ottoman', at=[3300, 4000], face='up'), dict(type='cupboard', at=[3600, 3800, 5400, 4200], face='up')]), [])      # an ottoman is moved aside
        beside, = gaps([dict(type='cupboard', at=[550, 3600, 5400, 4100], face='up')]); self.assertIn('the cupboard and the wall', beside['text'])

    def test_a_home_or_a_workplace(self):
        judge = lambda plan, **how: self.tool['review'](model.parse(plan, ROOT / 'plan.yaml'), **how)[0]['home']
        self.assertFalse(judge(office()))
        self.assertTrue(judge(office(name='Kitchen')))
        desks = [dict(type='desk', at=[1500 + 1200 * k, 3200, 2700 + 1200 * k, 3800], face='down') for k in range(3)]
        self.assertFalse(judge(office(name='Kitchen', items=desks)))
        self.assertTrue(judge(office(items=desks), home=True))

    def test_what_helps_and_what_is_in_order(self):
        facts, found = self.tool['review'](model.parse(office(850, door=700, items=[dict(type='desk', at=[800, 3500, 1400, 4700], face='left')]), ROOT / 'plan.yaml'))
        door, = self.kinds(found, 'door')
        self.assertEqual((door['text'], door['fix'], door['ids'], door['group']), ('D2 from Hall to Meeting room is narrow', 'Make its opening 140 mm wider.', ['doors-1'], 'access'))
        behind, = self.kinds(found, 'behind')
        self.assertEqual((behind['mm'], behind['fix'], behind['ids']), (700, 'Move the desk or table, or what is behind the chair, 350 mm.', ['items-0']))
        self.assertIn('Nothing stands in a wall or in something else', facts['fine'])
        self.assertFalse(any('doorway' in t or 'behind' in t for t in facts['fine']))

    def test_findings_keep_their_key(self):
        def keys(gap, door):
            desks = [dict(type='desk', at=[100 + gap, 1200 + 1300 * k, 700 + gap, 2400 + 1300 * k], face='left') for k in (1, 2)]
            both = [dict(type='cabinet', at=[4000, 7000 + k, 5000, 7500 + k]) for k in (0, 100, 1500, 1600)]
            return [o['key'] for o in self.review(office(door=door, items=desks + both))[1]]
        same = lambda found: sorted(k for k in found if not k.startswith('route'))    # another door may move the narrowest place
        self.assertEqual(same(keys(700, 700)), same(keys(700, 720)))
        self.assertTrue(any(k.startswith('door') for k in keys(700, 720)))
        self.assertIn('route|0|the way through Work', keys(700, 720))                  # by its place, not by the rooms it leads to
        self.assertEqual(len(keys(700, 700)), len(set(keys(700, 700))))
        self.assertEqual(sum('clash' in k for k in keys(700, 700)), 2)                 # two pairs in one room are two findings
        rooms = office(name='Toilet 2'); rooms['rooms'][1]['name'] = 'Toilet 1'
        self.assertEqual(len({o['key'] for o in self.review(rooms, targets=dict(turn=dict(low=9000, good=9000)))[1] if o['kind'] == 'turn'}), 2)

    def test_the_demo_house(self):
        found = self.tool['review'](model.load(ROOT / 'tests/projects/reef-house/plan.yaml'))[1]
        self.assertEqual([o['text'] for o in found if o['level'] == 'problem'], [])

    def test_the_samples(self):
        """Every plan that people start from, and the styled home in each of its eight styles."""
        text = {p.name: p.read_text(encoding='utf-8') for p in sorted((ROOT / 'examples').glob('*.yaml')) if p.name != 'furniture-pricing.yaml'}
        text |= {p.parent.name: p.read_text(encoding='utf-8') for p in (ROOT / 'projects').glob('*/plan.yaml')}
        home = text.pop('styled-home.yaml')
        text |= {style: home.replace('birch_', style) for style in ('arc_', 'line_', 'forge_', 'birch_', 'reed_', 'cove_', 'atoll_', 'lagoon_')}
        for name, plan in text.items():
            with self.subTest(name):
                found = self.tool['review'](model.parse(yaml.safe_load(plan), ROOT / 'plan.yaml'))[1]
                self.assertEqual([o['text'] for o in found if o['level'] == 'problem'], [])

    def test_the_chair_of_a_desk(self):
        """A desk of the library has no chair, so one stands at it. It is not in the way of who sits there, and one further back is."""
        desk = dict(type='desk', at=[2300, 1500, 3700, 2200], face='down')
        behind = lambda *chairs: [s['behind'] for s in self.review(office(items=[desk, *(dict(type='chair', model='dining_chair', at=at, face='up') for at in chairs)]))[0]['seats']]
        self.assertEqual(behind([3000, 2450]), behind())
        self.assertLess(behind([3000, 2450], [3000, 3300])[0], 900)

    def test_chairs_under_a_library_table(self):
        """A dining table of the library is a coffee table in the plan. Chairs go under it, but not into a low one."""
        clash = lambda table: [o['text'] for o in self.review(office(items=[dict(type='coffee_table', model=table, at=[3000, 3000]), dict(type='chair', model='dining_chair', at=[3000, 2700])]))[1] if o['kind'] == 'clash']
        self.assertEqual(clash('birch_dining_table'), [])
        self.assertEqual(len(clash('birch_coffee_table')), 1)

    def test_odd_plans(self):
        full = office(items=[dict(type='box', at=[100, 100, 6100, 6100])])
        layout = self.tool['review'].__globals__
        for plan in (full, office(items=[dict(type='box', at=[150, 1900, 1500, 3100])])):
            try: m = model.parse(plan, ROOT / 'plan.yaml')
            except model.PlanError: continue
            self.assertTrue(layout['view'](m)['findings'])
        m = model.parse(office(), ROOT / 'plan.yaml')
        with patch.dict(layout, MOST=1000), self.assertRaisesRegex(ValueError, 'too large'): self.tool['review'](m)

    def test_compare_and_files(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for name, hall in (('narrow', 850), ('wide', 1500)):
                p = Path(folder) / name / 'plan.yaml'
                p.parent.mkdir()
                p.write_text(yaml.safe_dump(office(hall, door=700) | dict(name=name)), encoding='utf-8')
                paths.append(str(p))
            out, before = io.StringIO(), [Path(p).read_bytes() for p in paths]
            with patch.object(sys, 'argv', [str(SCRIPT), *paths, '--out', folder + '/out']), redirect_stdout(out):
                self.tool['main']()
            self.assertIn('| | narrow | wide |', out.getvalue())
            self.assertEqual([Path(p).read_bytes() for p in paths], before)
            found = json.loads(Path(folder, 'out/narrow-review.json').read_text(encoding='utf-8'))['findings']
            self.assertIn('corridor', [o['kind'] for o in found])
            self.assertTrue(Path(folder, 'out/wide-review.png').stat().st_size > 1000)
            with patch.object(sys, 'argv', [str(SCRIPT), folder + '/none.yaml']), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.tool['main']()

    def test_the_examples_and_the_instructions(self):
        for name in ('_starter', 'lagoon-apartment', 'reef-house'):
            facts, found = self.tool['review'](model.load(plans.of(name)))
            self.assertTrue(facts['home'] and found)
        text = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
        self.assertTrue(text.startswith('---\nname: drafttour-review\n'))
        for path in (ROOT / 'SKILL.md', ROOT / 'README.md'):
            self.assertIn('.agents/skills/drafttour-review/SKILL.md', path.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()

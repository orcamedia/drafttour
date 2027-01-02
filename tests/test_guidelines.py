"""Building guidelines: what a file may say, and what each measure makes of a small house on a plot.

The ground floor is 10 x 8 m with its front at the bottom. The plot leaves 1.5 m left, nothing right, 1 m at the top and 2 m at the bottom.
"""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from drafttour import guidelines, model, studio

T = 200
W, D = 10000, 8000


def floor(name, **more):
    return dict(name=name, ceiling=2700, height=3000, outline=[[0, 0], [W, 0], [W, D], [0, D]],
                walls=[[0, 0, W, T], [0, D - T, W, D], [0, T, T, D - T], [W - T, T, W, D - T], [5000, T, 5200, D - T]],
                rooms=[dict(name=f'{name} living', rects=[[T, T, 5000, D - T]]), dict(name=f'{name} bedroom', rects=[[5200, T, W - T, D - T]])],
                doors=[dict(at=[5000, 3000, 5200, 3750], hinge='top', swing='right')],
                windows=[dict(at=[1000, D - T, 3000, D], sill=900, head=2100), dict(at=[6000, 0, 9000, T], sill=1000, head=2400)]) | more


def house(**more):
    first = floor('First')
    first['stairs'] = []
    ground = floor('Ground', stairs=[dict(at=[300, 300, 1300, 4500], up='down')])
    return dict(name='House', floors=[ground, first], outside=dict(drop=300, plot=[-1500, -1000, W, D + 2000]) | more)


def read(plan): return model.parse(copy.deepcopy(plan), Path('plan.yaml'))


def rules(*some, **more):
    return dict(format=1, id='town', name='Town', rules=[dict(id=f'r{i}', title='Rule', text='What it says') | r for i, r in enumerate(some)]) | more


def book(*some, **more): return guidelines.read(json.dumps(rules(*some, **more)))


def check(rule, plan=None, **answers):
    more = {k: answers.pop(k) for k in ('ask', 'areas') if k in answers}
    return guidelines.check(read(plan or house()), book(rule, **more), dict(front='bottom', windows_open='all') | answers)['rules'][0]


values = lambda r: [p['value'] for p in r['places']]


class File(unittest.TestCase):
    def test_the_example_can_be_used(self):
        self.assertEqual([r['id'] for r in guidelines.read(guidelines.EXAMPLE)['rules']], ['front', 'height', 'bedroom', 'trees'])

    def test_what_is_wrong_is_said(self):
        good = dict(measure='ceiling', limits=dict(min=2400))
        for some, more, words in (([dict(good, measure='magic')], {}, 'cannot measure magic'), ([dict(measure='ceiling')], {}, 'limits is missing'), ([dict(measure='setback', limits=dict(min=1))], {}, 'setback needs at'),
                                  ([dict(good, at='front')], {}, 'at does not go with ceiling'), ([dict(good, limits=dict(min='2'))], {}, 'min, max or both as numbers'), ([dict(good, limits=dict(min=True))], {}, 'min, max or both as numbers'),
                                  ([dict(good, when=dict(zone='a'))], {}, 'asks for zone'), ([dict(good, when=dict(zone='c'))], dict(ask=dict(zone=dict(text='Zone', choices=['a', 'b']))), 'zone cannot be c'),
                                  ([dict(good, when=dict(plot_area=5))], {}, 'plot_area is a number'), ([dict(limits=dict(min=1))], {}, 'limits goes with a measure'), ([dict(good, colour='red')], {}, 'unknown settings: colour'),
                                  ([good], dict(id='../../evil'), 'id has to be'), ([good], dict(source=dict(link='javascript:alert(1)')), 'link has to begin with https'), ([dict(good, id='a'), dict(good, id='a')], {}, 'an id of its own'),
                                  ([dict(good, height=dict(above=3))], {}, 'height'), ([good], dict(ask=dict(zone=dict(text='Zone'))), 'either choices or number')):
            with self.subTest(words), self.assertRaisesRegex(ValueError, words): book(*some, **more)
        with self.assertRaisesRegex(ValueError, 'format 2'): book(good, format=2)
        for text, words in (('a: [', 'line 1'), ('- a', 'not a guideline'), ('', 'not a guideline')):
            with self.assertRaisesRegex(ValueError, words): guidelines.read(text)

    def test_the_shelf(self):
        with tempfile.TemporaryDirectory() as folder:
            shelf = Path(folder) / 'guidelines'
            self.assertEqual(guidelines.shelf(shelf), ({}, []))
            self.assertEqual(guidelines.add(shelf, guidelines.EXAMPLE), 'my-town-homes')
            self.assertEqual(guidelines.copy(shelf, 'my-town-homes')['text'], guidelines.EXAMPLE)
            (shelf / 'bad.yaml').write_text('format: 9\nrules: []', encoding='utf-8')
            found, wrong = guidelines.shelf(shelf)
            self.assertEqual(list(found), ['my-town-homes']); self.assertIn('bad.yaml', wrong[0])
            with self.assertRaises(ValueError): guidelines.add(shelf, 'format: 1')
            for name in ('../plan', 7):
                with self.assertRaises(ValueError): guidelines.remove(shelf, name)
                with self.assertRaises(ValueError): guidelines.copy(shelf, name)
            guidelines.remove(shelf, 'my-town-homes'); self.assertEqual(guidelines.shelf(shelf)[0], {})


class Plan(unittest.TestCase):
    def test_the_setting(self):
        self.assertEqual(read(house()).guidelines, [])
        kept = read(house() | dict(guidelines=[dict(id='town', edition=2, answers=dict(front='top', zone=3), checked=['r1'])])).guidelines
        self.assertEqual(kept, [dict(id='town', edition='2', answers=dict(front='top', zone=3))])
        for wrong in ('town', [dict(id='A b')], [dict(id='a'), dict(id='a')], [dict(id='a', answers=[1])], [dict(id='a', answers=dict(x=[1]))], [dict(id='a', checked='r')], [dict(id='a', more=1)]):
            with self.subTest(wrong), self.assertRaisesRegex(model.PlanError, 'guideline'): read(house() | dict(guidelines=wrong))


class Measures(unittest.TestCase):
    def test_setbacks(self):
        back = lambda at, low, **more: check(dict(measure='setback', at=at, limits=dict(min=low)), **more)
        self.assertEqual((back('front', 2000)['state'], values(back('front', 2000))), ('fits', [2000, 2000])); self.assertEqual(back('front', 2100)['state'], 'fails')
        self.assertEqual(values(back('rear', 1000)), [1000, 1000]); self.assertEqual(values(back('front', 1, front='top')), [1000, 1000])
        self.assertEqual(values(back('one side', 1200)), [1500, 1500])
        both = back('both sides', 1200); self.assertEqual((both['state'], sorted(values(both))), ('fails', [0, 0, 1500, 1500]))
        self.assertEqual(back('front', 1, front=None)['needs'], ['front'])
        no_plot = house(); del no_plot['outside']['plot']
        self.assertEqual(back('front', 1, plan=no_plot)['needs'], ['plot'])

    def test_over_the_edge_of_the_plot(self):
        plan = house(); up = plan['floors'][1]; up['outline'] = [[0, 0], [W, 0], [W, D + 2500], [0, D + 2500]]
        up['walls'] = [[0, 0, W, T], [0, D + 2500 - T, W, D + 2500], [0, T, T, D + 2500 - T], [W - T, T, W, D + 2500 - T]]
        up.update(rooms=[dict(name='Hall', rects=[[T, T, W - T, D + 2500 - T]])], doors=[], windows=[])
        self.assertEqual(values(check(dict(measure='setback', at='front', limits=dict(min=0)), plan)), [-500, 2000])

    def test_a_height_band_picks_the_floors(self):
        rule = lambda **band: check(dict(measure='setback', at='front', height=band, limits=dict(min=1)))
        self.assertEqual([p['story'] for p in rule(**{'from': 3000})['places']], [1]); self.assertEqual([p['story'] for p in rule(to=2999)['places']], [0]); self.assertEqual(rule(to=100)['state'], 'away')

    def test_a_terrace_on_the_ground_is_not_building(self):
        plan = house(); low = plan['floors'][0]
        low['walls'] = [[0, 0, W, T], [0, 6000, W, 6200], [0, T, T, 6000], [W - T, T, W, 6000]]
        low.update(rooms=[dict(name='Living', rects=[[T, T, W - T, 6000]]), dict(name='Terrace', rects=[[0, 6200, W, D]], balcony='none')], windows=[], doors=[])
        self.assertEqual(sorted(values(check(dict(measure='setback', at='front', limits=dict(min=1)), plan))), [2000, 3800])

    def test_height_and_floors(self):
        self.assertEqual(values(check(dict(measure='building_height', limits=dict(max=9000)))), [300 + 3000 + 2700 + 300]); self.assertEqual(values(check(dict(measure='floor_count', limits=dict(max=2)))), [2])
        self.assertEqual(values(check(dict(measure='building_height', limits=dict(max=9000)), pavement=1000)), [7000])
        pitched = check(dict(measure='building_height', limits=dict(max=7000)), house(roof=dict(type='gable', pitch=45, ridge='across', overhang=0)))
        self.assertEqual(pitched['state'], 'fails'); self.assertGreater(values(pitched)[0], 300 + 5700 + D / 2)

    def test_a_lift(self):
        rule = dict(measure='lift', limits=dict(max=6000)); self.assertEqual(check(rule)['state'], 'fails')
        plan = house(); plan['floors'][0]['lifts'] = [dict(at=[3000, 300, 4800, 2100], door='down')]
        self.assertEqual(check(rule, plan)['state'], 'fits')

    def test_areas_on_the_plot(self):
        plot = 11.5 * 11
        self.assertEqual(values(check(dict(measure='coverage', limits=dict(max=60)))), [round(8000 / plot, 1)]); self.assertEqual(values(check(dict(measure='floor_ratio', limits=dict(max=2)))), [round(160 / plot, 2)])
        self.assertEqual(values(check(dict(measure='floor_ratio', limits=dict(max=2)), plot_area=100)), [1.6])

    def test_rooms(self):
        size = lambda **more: check(dict(measure='room_area', only=['BEDROOM'], limits=dict(min=30)) | more)
        self.assertEqual(values(size()), [35.0, 35.0]); self.assertEqual(values(size(total=True)), [69.9]); self.assertEqual(size(only=['attic'])['state'], 'away')
        self.assertEqual(values(check(dict(measure='room_area', only=['bedroom'], floors='upper', limits=dict(min=300)), areas='sq ft')), [376.3])
        wide = values(check(dict(measure='room_width', only=['bedroom'], limits=dict(min=2000)))); self.assertTrue(all(abs(v - 4600) < 5 for v in wide), wide)
        self.assertEqual(values(check(dict(measure='ceiling', **{'except': ['bedroom']}, limits=dict(min=2600)))), [2700, 2700]); self.assertEqual(values(check(dict(measure='door_width', limits=dict(min=800)))), [750, 750])

    def test_openings_count_what_opens(self):
        air = lambda plan=None, **more: sorted(values(check(dict(measure='openings', floors='upper', limits=dict(min=10)), plan, **more)))
        bed, live = 100 * 3000 * 1400 / (4600 * 7600), 100 * 2000 * 1200 / (4800 * 7600)
        self.assertEqual(air(), [round(live, 1), round(bed, 1)]); self.assertEqual(air(windows_open='half'), [round(live / 2, 1), round(bed / 2, 1)])
        self.assertEqual(check(dict(measure='openings', limits=dict(min=10)), windows_open=None)['needs'], ['windows_open'])
        plan = house(); plan['floors'][1]['windows'][1].update(columns=2, opens=[['fixed', 'left']])
        some = air(plan)[0]; self.assertTrue(bed * .45 < some < bed * .5, some)

    def test_rooms_without_a_wall_between_them_are_one_space(self):
        rule = dict(measure='openings', floors='upper', limits=dict(min=1)); plan = house(); up = plan['floors'][1]
        up['walls'].pop(); up['doors'] = []; up['rooms'] = [dict(name='Lounge', rects=[[T, T, 5000, D - T]]), dict(name='Dining', rects=[[5000, T, W - T, D - T]])]
        r = check(rule, plan); self.assertEqual([p['text'] for p in r['places']], ['Lounge and Dining'])
        up['partitions'] = [dict(line=[5000, T, 5000, D - T])]; self.assertEqual(len(check(rule, plan)['places']), 2)
        up['partitions'] = [dict(line=[5000, T, 5000, D - T], gaps=[[3000, 5000]])]; self.assertEqual(len(check(rule, plan)['places']), 1)

    def test_sills_only_where_one_can_fall(self):
        rule = dict(measure='sill', height={'from': 3000}, limits=dict(min=1000))
        r = check(rule); self.assertEqual((r['state'], values(r), r['places'][0]['ids'], r['places'][0]['story']), ('fails', [900, 1000], ['windows-0'], 1)); self.assertEqual(check(rule, windows_open='none')['state'], 'away')

    def test_windows_on_the_edge(self):
        rule = dict(measure='no_window_on_edge'); self.assertEqual(check(rule)['state'], 'fits')
        plan = house(); plan['floors'][0]['windows'].append(dict(at=[W - T, 1000, W, 2000], sill=900, head=2100))
        r = check(rule, plan); self.assertEqual((r['state'], [p['ids'] for p in r['places']]), ('fails', [['windows-2']]))
        plan['outside']['plot'][2] = W + 1500; self.assertEqual(check(rule, plan)['state'], 'fits')

    def test_railings_eaves_and_fence(self):
        plan = house(roof=dict(type='flat', overhang=600), fence=dict(type='wall', height=1800)); plan['floors'][1]['railings'] = [dict(line=[2000, 3000, 4000, 3000], height=1000)]
        r = check(dict(measure='railing', limits=dict(min=1200)), plan); self.assertEqual((r['state'], values(r), r['places'][0]['at']), ('fails', [1000], [3000, 3000]))
        self.assertEqual(values(check(dict(measure='eaves', at='front', limits=dict(max=450)), plan)), [600]); self.assertEqual(values(check(dict(measure='fence', limits=dict(max=2000)), plan)), [1800])

    def test_cases_and_questions(self):
        ask = dict(zone=dict(text='Zone', choices=[1, 2])); rule = dict(measure='building_height', limits=[dict(when=dict(zone=1), max=5000), dict(max=9000)])
        self.assertEqual(check(rule, ask=ask)['needs'], ['zone']); self.assertEqual(check(rule, ask=ask, zone=1)['state'], 'fails'); self.assertEqual(check(rule, ask=ask, zone=2)['state'], 'fits'); self.assertEqual(check(rule, ask=ask, zone=5)['needs'], ['zone'])
        self.assertEqual(check(dict(when=dict(zone=2)), ask=ask, zone=1)['state'], 'away'); self.assertEqual(check({})['state'], 'self')
        self.assertEqual(check(dict(measure='ceiling', limits=dict(when=dict(floor_count={'from': 5}), min=2)))['state'], 'self')
        whole = guidelines.check(read(house()), book(rule, dict(measure='setback', at='front', limits=dict(min=1)), ask=ask), {})
        self.assertEqual([(q['id'], q['drawn']) for q in whole['questions']], [('pavement', 300), ('front', None), ('zone', None)])


class InStudio(unittest.TestCase):
    def test_add_check_and_remove(self):
        with tempfile.TemporaryDirectory() as folder:
            one = studio.Studio(None, Path(folder), None, Path(folder) / 'data/firm'); ask = lambda plan, **job: one.guidelines(json.dumps(dict(draft=json.dumps(plan)) | job))
            self.assertEqual(ask(house())['known'], [])
            new = ask(house(), add=guidelines.EXAMPLE); self.assertEqual((new['added'], new['results']), ('my-town-homes', [])); self.assertTrue((Path(folder) / 'data/guidelines/my-town-homes.yaml').is_file())
            plan = house() | dict(guidelines=[dict(id='my-town-homes', answers=dict(front='bottom', zone='centre')), dict(id='other')]); seen = ask(plan)
            self.assertEqual(([r['state'] for r in seen['results'][0]['rules']], seen['lost']), (['fits', 'fits', 'fits', 'self'], ['other'])); json.dumps(seen, allow_nan=False)
            self.assertEqual(ask(plan, copy='my-town-homes')['text'], guidelines.EXAMPLE); self.assertEqual(ask(plan, remove='my-town-homes')['lost'], ['my-town-homes', 'other'])
            with self.assertRaisesRegex(studio.StudioError, 'not a guideline'): ask(plan, add='a: 1')


if __name__ == '__main__':
    unittest.main()

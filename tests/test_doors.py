"""Moving and folding doors. Run: .venv/bin/python -m unittest discover tests"""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import yaml
from drafttour import doors, model, web


def plan(door):
    return dict(name='Doors', outline=[[0, 0], [8000, 0], [8000, 8000], [0, 8000]],
                walls=[[0, 0, 8000, 200], [0, 7800, 8000, 8000], [0, 0, 200, 8000], [7800, 0, 8000, 8000], [3900, 200, 4100, 7800]],
                doors=[door], rooms=[dict(name='Left', rects=[[200, 200, 3900, 7800]]), dict(name='Right', rects=[[4100, 200, 7800, 7800]])])


def load(raw):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / 'plan.yaml'
        p.write_text(yaml.safe_dump(raw), encoding='utf-8')
        return model.load(p)


class Folding(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is needed for Three.js')
    def test_interactions(self):
        subprocess.run(['node', Path(__file__).with_name('doors.cjs')], check=True, timeout=30)

    def test_fold_makes_two_leaves_and_keeps_the_opening_walkable(self):
        m = load(plan(dict(at=[3900, 3600, 4100, 4500], swing='right', hinge='top', fold=True)))
        d = m.doors[0]
        self.assertTrue(d.fold)
        self.assertEqual(len(d.leaves), 2)
        self.assertEqual([q['fold'] for q in d.leaves], [1, -1])
        self.assertTrue(any(m.runs))

    def test_double_fold_stacks_to_both_ends(self):
        m = load(plan(dict(at=[3900, 3200, 4100, 5000], swing='right', double=True, fold=True)))
        self.assertEqual(len(m.doors[0].leaves), 4)

    def test_carved_leaves(self):
        door = dict(at=[3900, 3600, 4100, 4500], swing='right', hinge='top')
        for relief in doors.RELIEFS:
            m = load(plan({**door, 'relief': relief})); self.assertEqual(web.data(m, m.floors)['doors'][0]['relief'], relief)
        self.assertNotIn('relief', web.data(m := load(plan(door)), m.floors)['doors'][0])
        text = (Path(doors.__file__).parent / 'viewer/scene.js').read_text(encoding='utf-8')                         # what draws them is between marks, so other plans keep their baked light
        self.assertNotRegex(re.sub(r'/\*relief\*/.*?/\*endRelief\*/\n?', '', text, flags=re.S), 'relief')
        for wrong, words in ((dict(relief='waves'), 'relief must be'), (dict(relief=['arch']), 'relief must be'), (dict(relief='arch', fold=True), 'solid leaf'), (dict(relief='arch', glass=True), 'solid leaf'), (dict(relief='arch', slide='panel'), 'solid leaf')):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(model.PlanError, words): load(plan({**door, **wrong}))

    def test_fold_and_slide_cannot_be_combined(self):
        with self.assertRaisesRegex(model.PlanError, 'slide and fold'):
            load(plan(dict(at=[3900, 3600, 4100, 4500], swing='right', hinge='top', fold=True, slide='wall')))

    def test_tour_gets_closed_and_open_leaf_places(self):
        m = load(plan(dict(at=[3900, 3600, 4100, 4500], swing='right', hinge='top', slide='wall')))
        leaf = m.doors[0].leaves[0]
        self.assertIn('rest', leaf)
        self.assertNotEqual(leaf['rest'], leaf['h'])
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / 'tour.html'
            web.write(m, out)
            html = out.read_text(encoding='utf-8')
        self.assertIn('function setupDoors', html)
        self.assertIn('"rest":', html)
        self.assertIn('"slide":"wall"', html)


class SlideRest(unittest.TestCase):
    def test_open_and_closed_places_differ(self):
        got = doors.slide('pocket', [100, 1000, 250, 1900], True, [1, 0], [True], False, False)
        self.assertEqual(got['leaves'][0]['rest'][1], 1000)

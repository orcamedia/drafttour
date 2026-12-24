"""Sliding doors. Run: .venv/bin/python -m unittest discover tests"""
import itertools
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import yaml
from shapely.geometry import box

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from drafttour import cad, doors, dxf, model


def flat(x):
    """Round all numbers, so that 1 and 1.0 and tiny differences do not matter."""
    if isinstance(x, dict): return {k: flat(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)): return [flat(v) for v in x]
    return round(float(x), 3) if isinstance(x, (int, float)) and not isinstance(x, bool) else x


# two rooms side by side, with the door in the wall between them
def plan(door, **more):
    return dict(name='Slide', outline=[[0, 0], [8000, 0], [8000, 8000], [0, 8000]],
                walls=[[0, 0, 8000, 200], [0, 7800, 8000, 8000], [0, 0, 200, 8000], [7800, 0, 8000, 8000], [3900, 200, 4100, 7800]],
                doors=[door], rooms=[dict(name='Left', rects=[[200, 200, 3900, 7800]]), dict(name='Right', rects=[[4100, 200, 7800, 7800]])], **more)


def load(raw):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / 'plan.yaml'
        p.write_text(yaml.safe_dump(raw), encoding='utf-8')
        return model.load(p)


class Sliding(unittest.TestCase):
    def test_every_kind_is_clear_and_reads_back(self):
        for slide, double, swing, hinge in itertools.product(('wall', 'pocket', 'panel'), (False, True), ('left', 'right'), ('top', 'bottom')):
            if double and hinge == 'bottom': continue
            width = 2400 if double or slide == 'panel' else 900
            door = dict(at=[3900, 4000 - width // 2, 4100, 4000 + width // 2], swing=swing, slide=slide, **(dict(double=True) if double else dict(hinge=hinge)))
            with self.subTest(**door):
                m = load(plan(door))
                self.assertEqual(m.warnings, [])
                d = m.doors[0]
                self.assertEqual(len(d.leaves), (2 if slide == 'panel' else 1) * (2 if double else 1))
                clear = box(*d.at)
                for q in d.leaves:                         # the leaves stand open: they leave the middle or the far end free
                    (x, y), o, s, w = q['h'], q['open'], q['shut'], q['w']
                    leaf = box(min(x, x + o[0] * w + s[0] * 40), min(y, y + o[1] * w + s[1] * 40), max(x, x + o[0] * w + s[0] * 40), max(y, y + o[1] * w + s[1] * 40))
                    clear = clear.difference(leaf.buffer(45, join_style='mitre'))
                    if slide == 'wall': self.assertEqual(leaf.intersection(box(*d.at)).area, 0)
                free = max(g.bounds[3] - g.bounds[1] for g in getattr(clear, 'geoms', [clear]) if g.area > 1e4)
                self.assertGreater(free, width * .45 if slide == 'panel' else width - 210 if not double else width - 310)
                with tempfile.TemporaryDirectory() as t:
                    t = Path(t)
                    cad.draw(m, t, 'a')
                    dxf.write(dxf.read(t / 'a.dxf'), 'Back', t / 'b')
                    back = yaml.safe_load((t / 'b/plan.yaml').read_text(encoding='utf-8'))['doors'][0]
                if slide != 'wall': back['swing'] = swing if slide == 'pocket' else back['swing']    # a pocket has no side
                self.assertEqual({k: v for k, v in back.items() if k != 'outside'}, door)

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_editor_draws_the_same(self):
        text = (ROOT / 'drafttour/editor/walk.js').read_text(encoding='utf-8')
        code = text[text.index('function slideDoor'):text.index('function walkObstacles')]
        for slide, double, v, sign, first in itertools.product(doors.KINDS, (False, True), (False, True), (-1, 1), (False, True)):
            at, s = ([100, 1000, 250, 3400], [sign, 0]) if v else ([1000, 100, 3400, 250], [0, sign])
            firsts = [True, False] if double else [first]
            want = doors.slide(slide, at, v, s, firsts, double, double or slide == 'panel')
            call = f'JSON.stringify(slideDoor({json.dumps(dict(at=at, slide=slide, double=double))},{json.dumps(v)},{s},{json.dumps(firsts)}))'
            got = json.loads(subprocess.check_output(['node', '-e', f'{code}\nconsole.log({call})'], text=True, encoding='utf-8'))
            with self.subTest(slide=slide, double=double, v=v, sign=sign, first=first):
                self.assertEqual(flat(got), flat({k: want[k] for k in got}))

    def test_editor_draws_more_panels_the_same(self):
        text = (ROOT / 'drafttour/editor/walk.js').read_text(encoding='utf-8')
        code = text[text.index('function slideDoor'):text.index('function walkObstacles')]
        at = [1000, 100, 7000, 250]; cases = [(double, each, tracks) for double in (False, True) for each in range(2, 7) for tracks in range(2, min(each, 4) + 1)]
        calls = [f'slideDoor({json.dumps(dict(at=at, slide="panel", double=double, panels=each * (2 if double else 1), tracks=tracks))},false,[0,1],{json.dumps([True, False] if double else [True])})' for double, each, tracks in cases]
        got = json.loads(subprocess.check_output(['node', '-e', f'{code}\nconsole.log(JSON.stringify([{",".join(calls)}]))'], text=True, encoding='utf-8'))
        for (double, each, tracks), mine in zip(cases, got, strict=True):
            want = doors.slide('panel', at, False, [0, 1], [True, False] if double else [True], double, True, each, tracks)
            with self.subTest(double=double, each=each, tracks=tracks): self.assertEqual(flat(mine), flat({k: want[k] for k in mine}))

    def test_on_a_wall_at_an_angle(self):
        raw = plan(dict(line=[3500, 2500, 4500, 3500], swing='up', hinge='left', slide='wall'))
        raw['walls'][4] = dict(path=[[1100, 100], [7900, 6900]], thickness=100)
        raw['rooms'] = [dict(name='Right', shape=[[1300, 200], [7800, 200], [7800, 6700]]), dict(name='Left', shape=[[200, 200], [1100, 200], [7800, 6900], [7800, 7800], [200, 7800]])]
        for slide in ('wall', 'pocket'):
            raw['doors'][0]['slide'] = slide
            m = load(raw)
            self.assertEqual(m.warnings, [])
            with tempfile.TemporaryDirectory() as t:
                t = Path(t)
                cad.draw(m, t, 'a')
                dxf.write(dxf.read(t / 'a.dxf'), 'Back', t / 'b')
                back = model.load(t / 'b/plan.yaml').doors[0]
            self.assertEqual(back.slide, slide)
            a, b = (d.pose.out(*d.leaves[0]['h']) for d in (m.doors[0], back))
            self.assertLess(math.dist(a, b), 60 if slide == 'pocket' else 10)

    def test_mistakes_are_named(self):
        ok = dict(at=[3900, 3500, 4100, 4400], swing='left', hinge='top', slide='wall')
        for change, text in ((dict(slide='roll'), 'slide must be wall'), (dict(hinge='left'), 'needs hinge: top or bottom'), (dict(inset=20), 'inset is only')):
            with self.assertRaisesRegex(model.PlanError, text): load(plan({**ok, **change}))
        thin = plan({**ok, 'at': [3950, 3500, 4000, 4400], 'slide': 'pocket'})
        thin['walls'][4] = [3950, 200, 4000, 7800]
        with self.assertRaisesRegex(model.PlanError, '50 mm thick'): load(thin)

    def test_what_is_in_the_way(self):
        says = lambda door, text, **more: self.assertTrue(any(text in w for w in load(plan(door, **more)).warnings), text)
        for slide, text in (('wall', 'slide along'), ('pocket', 'slide into')):
            door = dict(at=[3900, 500, 4100, 1400], swing='left', hinge='top', slide=slide)
            says(door, text)
            self.assertEqual(load(plan({**door, 'hinge': 'bottom'})).warnings, [])
        says(dict(at=[3900, 3500, 4100, 4400], swing='left', hinge='top', slide='wall'), 'something stands', items=[dict(type='cupboard', at=[3300, 2700, 3900, 3300], face='left')])

    def test_closed_half_blocks_the_way(self):
        m = load(plan(dict(at=[3900, 3000, 4100, 5400], swing='left', hinge='top', slide='panel')))
        free = [bool(i % 2) for i, n in enumerate(m.runs) for _ in range(n)]
        walk = lambda d: free[int(d // model.CELL) * m.nx + 40]
        self.assertFalse(walk(3600))
        self.assertTrue(walk(4850))


if __name__ == '__main__':
    unittest.main()

"""The 360° tour: which rooms are joined and where one looks for the way, the plan at night, and the page. editor_browser.py walks through it."""
import copy
import json
import math
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from shapely.geometry import LineString

from drafttour import jobs, model, render
from drafttour.render import pano

ROOT = Path(__file__).resolve().parents[1]


def plan(**more):
    """Two rooms with a door between them, and a store that has none."""
    raw = dict(name='A <b> plan', outline=[[0, 0], [9000, 0], [9000, 4400], [0, 4400]],
               walls=[[0, 0, 9000, 200], [0, 4200, 9000, 4400], [0, 0, 200, 4400], [8800, 0, 9000, 4400], [4000, 200, 4200, 4200], [7000, 200, 7200, 4200]],
               doors=[dict(at=[4000, 3000, 4200, 3900], swing='right', hinge='top'), dict(at=[0, 3000, 200, 3900], swing='right', hinge='top', outside=True)],
               rooms=[dict(name='Hall', rects=[[200, 200, 4000, 4200]], stand=[1500, 1000]), dict(name='Study', rects=[[4200, 200, 7000, 4200]], stand=[6000, 1000]),
                      dict(name='Store', rects=[[7200, 200, 8800, 4200]])])
    return raw | more


def drawn(m, out, rooms, still, panorama, width, samples, job=None, engine=None, page=True):
    """In place of the renderer: every panorama in one colour, dark at night."""
    out.mkdir(parents=True, exist_ok=True)
    shots = render.cameras(m, rooms, still, panorama, width, samples or 8)
    for i, s in enumerate(shots):
        job.stretch(i / len(shots), (i + 1) / len(shots))
        job.at(0, s['name'])
        Image.new('RGB', (64, 32), (20, 20, 40) if getattr(m, 'night', False) else (200, 190, 180)).save(out / s['filename'])
        s['engine'] = 'photo'
    return shots


def told(page):
    return json.loads(re.search(r'^const TOUR=(.*);$', page, re.M)[1])


class PanoTest(unittest.TestCase):
    def ways(self, m):
        stops, links = pano.links(m)
        return {(s['level'], s['name']): {stops[q['to']]['name']: q for q in some} for s, some in zip(stops, links)}

    def test_a_door_joins_two_rooms(self):
        m = model.parse(plan(), ROOT / 'plan.yaml')
        ways = self.ways(m)
        self.assertEqual({k[1]: {*v} for k, v in ways.items()}, dict(Hall={'Study'}, Study={'Hall'}, Store=set()))
        # the button hangs in the doorway: the line to it meets the wall between the rooms where the door is
        for name, to in (('Hall', 'Study'), ('Study', 'Hall')):
            x, y = m.floors[0].rooms[['Hall', 'Study'].index(name)].stand
            q = ways[0, name][to]
            cut = y + (4100 - x) * math.tan(q['turn'])
            self.assertTrue(3000 < cut < 3900, (name, cut))
            self.assertGreater(math.cos(q['turn']) * (4100 - x), 0)
            self.assertAlmostEqual(q['tilt'], math.atan2(pano.SIGN - pano.EYE, q['far']), places=3)

    def test_the_way_is_never_behind_a_wall(self):
        for name in ('_starter', 'lagoon-apartment', 'reef-house'):
            m = model.load(ROOT / 'projects' / name / 'plan.yaml')
            stops, links = pano.links(m)
            solid = [pano.seen(f) for f in m.floors]
            self.assertTrue(all(links), name)              # one gets out of every room
            for s, some in zip(stops, links):
                for q in some:
                    end = [s['at'][0] + math.cos(q['turn']) * q['far'], s['at'][1] + math.sin(q['turn']) * q['far']]
                    if q['far'] > pano.NEAR: self.assertLess(LineString([s['at'], end]).intersection(solid[s['level']]).length, 5, (name, s['name'], stops[q['to']]['name']))

    def test_stairs_lead_up_and_down(self):
        ways = self.ways(model.load(ROOT / 'projects/reef-house/plan.yaml'))
        self.assertEqual((ways[0, 'Hall']['Landing']['kind'], ways[1, 'Landing']['Hall']['kind']), ('up', 'down'))
        self.assertNotIn('kind', ways[0, 'Hall']['Living room'])
        self.assertEqual({a for a, some in ways.items() for q in some.values() if 'kind' in q}, {(0, 'Hall'), (1, 'Landing')})

    def test_the_garden_is_joined_too(self):
        path = ROOT / 'examples/garden-house.yaml'
        for bare in (False, True):                         # what stands in the way does not change who is whose neighbour
            raw = model.read_yaml(path.read_text(encoding='utf-8'))
            if bare: raw['items'] = []; raw['outside'].pop('plants')
            m = model.parse(raw, path, path.parent)
            ways = {k[1]: {*v} for k, v in self.ways(m).items()}
            self.assertLessEqual({'Living room', 'Pool', 'Garden'}, ways['Terrace'])
            self.assertIn('Terrace', ways['Living room'])
            self.assertFalse({'Pool', 'Garden'} & ways['Living room'])         # one goes there by the terrace: the garden belongs to the places in it
            self.assertFalse({'Bedroom', 'Kitchen', 'Main bedroom'} & (ways['Pool'] | ways['Garden']))
        self.assertEqual([s['name'] for s in pano.stops(m)], [s['name'] for s in render.cameras(m, [], False, True, 320, 8)])

    def test_things_in_the_garden_do_not_part_its_places(self):
        """A sunbed may stand on the only way from the terrace to the pool, which one still sees."""
        path = ROOT / 'examples/garden-house.yaml'
        m = model.parse(model.read_yaml(path.read_text(encoding='utf-8')), path, path.parent)
        real, name = pano.Grid.__init__, {i: s['name'] for i, s in enumerate(pano.stops(m))}

        def parted(grid, *args):
            real(grid, *args)
            for pair in [p for p in grid.meet if {name[p[0]], name[p[1]]} == {'Terrace', 'Pool'}]: del grid.meet[pair]
        with patch.object(pano.Grid, '__init__', parted): ways = {k[1]: v for k, v in self.ways(m).items()}
        self.assertIn('Pool', ways['Terrace'])
        self.assertIn('Terrace', ways['Pool'])
        self.assertNotIn('Drive', ways['Garden'])          # the pool lies between

    def test_the_plan_at_night(self):
        path = ROOT / 'examples/garden-house.yaml'
        m = model.parse(model.read_yaml(path.read_text(encoding='utf-8')) | dict(lighting=dict(lamps=0, exposure=1.2, night=True)), path, path.parent)
        before, night = (copy.deepcopy(m.lighting), list(m.sun)), pano.dark(m)
        for f in (night, *night.floors):
            self.assertEqual((f.lighting['direct'], f.lighting['sky'], f.lighting['lamps'], f.lighting['exposure'], f.sun), (0, .02, 1, 1.2, pano.DUSK))
        self.assertEqual((m.lighting, list(m.sun), getattr(m, 'night', False)), (*before, False))
        self.assertEqual(m.floors[0].lighting['lamps'], 0)
        # the automatic exposure would make a night in the garden as bright as a day
        with tempfile.TemporaryDirectory() as d:
            folder, lift = Path(d), {}
            shots = [s for s in render.cameras(m, ['Terrace', 'Kitchen'], False, True, 320, 8)]
            with patch('drafttour.render.surfaces', return_value=([], dict(render.LIGHT_DEFAULTS), [], [])):
                for q in (m, night):
                    render.write_photo(folder, q, shots, 8)
                    lift[q is night] = {s['name']: j['lift'] for s, j in zip(shots, json.loads((folder / 'photo.json').read_text(encoding='utf-8'))['shots'])}
        self.assertEqual((lift[False]['Kitchen'], lift[True]['Kitchen']), (0, 0))
        self.assertLess(lift[True]['Terrace'], lift[False]['Terrace'] - 1.5)
        bright = [next(s for s in render.cameras(q, ['Terrace'], False, True, 320, 8))['bright'] for q in (m, night)]
        self.assertGreater(bright[1], 3 * bright[0])       # the small renderer has no automatic exposure: there it would be black

    def test_the_page(self):
        for night in (False, True):
            m = model.parse(plan(lighting=dict(night=night), start=dict(at=[6000, 1200], look=[4500, 3000])), ROOT / 'plan.yaml')
            job, parts = jobs.Job(), []
            job.at = lambda part, text=None: parts.append((round(job._from + (job._to - job._from) * part, 3), text))
            with tempfile.TemporaryDirectory() as d, patch('drafttour.render.run', side_effect=drawn):
                shots = pano.tour(m, Path(d) / 'new/plan-360.html', 320, 8, job)
                self.assertEqual([f.name for f in (Path(d) / 'new').iterdir()], ['plan-360.html'])
                page = (Path(d) / 'new/plan-360.html').read_text(encoding='utf-8')
            self.assertEqual(len(shots), 6 if night else 3)
            self.assertEqual(parts, sorted(parts, key=lambda q: q[0]))         # it never goes back
            self.assertEqual([t for _, t in parts][-2:], ['Store · at night' if night else 'Store', 'Putting the tour together'])
            said = told(page)
            self.assertEqual((said['name'], said['first'], [v['name'] for v in said['views']]), ('A <b> plan', 1, ['Hall', 'Study', 'Store']))
            self.assertNotIn('A <b>', page)
            style = page.split('</style>')[0]                                  # it looks like the 3D tour
            for part in (f'--on:{m.accent_dark}', '@font-face', 'Instrument Sans'): self.assertIn(part, style)
            for mark in ('{{', '/* fonts */'): self.assertNotIn(mark, style)
            self.assertNotRegex(page, r'<(script|img|link)[^>]+(src|href)=.?https?:')
            for v in said['views']:
                self.assertTrue(v['day'].startswith('data:image/jpeg;base64,'))
                self.assertEqual('night' in v, night)
                if night: self.assertNotEqual(v['day'], v['night'])
            self.assertEqual([len(p['rooms']) for p in said['plans']], [3])
            for r in said['plans'][0]['rooms']: self.assertRegex(r['d'], r'^M[\d.]+ [\d.]+L')

    def test_a_missing_picture_is_told(self):
        m = model.parse(plan(), ROOT / 'plan.yaml')
        with self.assertRaisesRegex(ValueError, 'every room'):
            pano.page(m, Path('.'), render.cameras(m, ['Hall'], False, True, 320, 8))


if __name__ == '__main__':
    unittest.main()

"""Ids of walls, doors, windows, partitions, furniture and rooms, and the version of a plan's format."""
import copy
import json
import runpy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from drafttour import editor, ids, model, web, workspace

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / 'projects/_starter/plan.yaml'


def named(raw):
    """The plan as Studio saves it: an id on every object that can have one, and the version of the format."""
    out = copy.deepcopy(raw)
    for f, level in enumerate(out.get('floors', [out])):
        level['walls'] = [dict(w, id=f'wall-{f}-{i}') if isinstance(w, dict) else dict(at=w, id=f'wall-{f}-{i}') for i, w in enumerate(level['walls'])]
        for kind in ids.KINDS[1:]:
            for i, o in enumerate(level.get(kind) or []): o['id'] = f'{kind[:-1]}-{f}-{i}'
        if 'floors' in out: level['id'] = f'floor-{f}'
    for i, o in enumerate((out.get('outside') or {}).get('pools') or []): o['id'] = f'pool-{i}'
    out['schema'] = ids.SCHEMA
    return out


def house():
    """Two floors with stairs, lights of their own and two pools."""
    raw = yaml.safe_load((ROOT / 'projects/reef-house/plan.yaml').read_text(encoding='utf-8'))
    raw['floors'][0]['fittings'] = [dict(type='downlight', at=[4000, 5000]), dict(type='floating', line=[3000, 4500, 5000, 4500]), dict(type='pendant', at=[5000, 5000], switch='a')]
    raw['outside'] = dict(plot=[-4000, -4000, 26000, 20000], pools=[dict(at=[15000, 2000, 21000, 6000], form='oval'), dict(at=[15000, 9000, 18000, 12000], edge=0)])
    return raw


class Ids(unittest.TestCase):
    def plan(self, change=lambda raw: None, source=STARTER, ided=True):
        raw = yaml.safe_load(source.read_text(encoding='utf-8'))
        if ided: raw = named(raw)
        raw = change(raw) or raw
        return model.parse(raw, source)

    def wrong(self, change, words, **more):
        with self.assertRaises(model.PlanError) as failed:
            self.plan(change, **more)
        self.assertIn(words, str(failed.exception))

    def test_the_same_plan_and_the_same_tour(self):
        """Ids change nothing in what is built: not the walls, and not one byte of the tour."""
        for name in ('projects/_starter/plan.yaml', 'projects/reef-house/plan.yaml', 'examples/curved-wall.yaml', 'examples/tv-wall.yaml', 'examples/wall-cabinets.yaml', 'examples/ceiling-lights.yaml', 'examples/garden-house.yaml'):   # one floor, two, a wall with a path, and furniture made to measure, lights, a pool
            with self.subTest(plan=name), tempfile.TemporaryDirectory() as folder:
                source = ROOT / name
                was, now = self.plan(source=source, ided=False), self.plan(source=source)
                self.assertEqual([f.walls for f in now.floors], [f.walls for f in was.floors])
                self.assertEqual(now.warnings, was.warnings)
                web.write(was, Path(folder) / 'was.html')
                web.write(now, Path(folder) / 'now.html')
                self.assertEqual((Path(folder) / 'now.html').read_bytes(), (Path(folder) / 'was.html').read_bytes())
                raw = yaml.safe_load(source.read_text(encoding='utf-8'))
                self.assertEqual(ids.plain(named(raw)), raw)
                self.assertEqual(workspace.sketch(named(raw)), workspace.sketch(raw))

    def test_schema(self):
        """A plan without a version is the first format. One from a newer DraftTour says so, in words that tell what to do."""
        for n in ids.VERSIONS:
            self.plan(lambda raw: raw.update(schema=n), ided=False)
        self.wrong(lambda raw: raw.update(schema=ids.SCHEMA + 1), 'saved by a newer DraftTour')
        self.wrong(lambda raw: raw.update(schema=ids.SCHEMA + 1), f'schema {ids.SCHEMA + 1}')
        for bad in (0, -1, '2', 2.0, True, None, [2]):
            with self.subTest(schema=bad):
                self.wrong(lambda raw: raw.update(schema=bad), 'schema must be a whole number')

    def test_a_new_setting_needs_a_new_version(self):
        """What a plan may say is on record for each version. An older DraftTour can only ask for an update when the number went up."""
        tool = runpy.run_path(str(ROOT / 'tools/format.py')); record = json.loads(tool['RECORD'].read_text(encoding='utf-8'))
        self.assertEqual(tool['problem'](record), '')
        self.assertEqual(list(ids.VERSIONS), list(range(1, ids.SCHEMA + 1)))
        self.assertIn(f'PLAN_SCHEMA={ids.SCHEMA};', (ROOT / 'drafttour/editor/ids.js').read_text(encoding='utf-8'))
        now = copy.deepcopy(record['known']); now['settings of outside roof'].append('dormers'); now['outside pools'].remove('oval')
        said = tool['problem'](record, now)
        for words in ('settings of outside roof: +dormers', 'outside pools: -oval', f'Add version {ids.SCHEMA + 1}'): self.assertIn(words, said)
        self.assertIn('--write', tool['problem'](record, now, ids.SCHEMA + 1)); self.assertNotIn('Add version', tool['problem'](record, now, ids.SCHEMA + 1))
        self.assertIn('is behind', tool['problem'](record, None, ids.SCHEMA + 1))

    def test_ids_by_hand(self):
        """A plan written by hand may name some objects and leave the rest, with or without a version."""
        def some(raw):
            raw['doors'][0]['id'] = 'front-door'
            raw['walls'][4] = dict(at=raw['walls'][4], id='spine_wall')
            raw['windows'][1]['id'] = '7'
            raw['items'][0]['id'], raw['rooms'][0]['id'], raw['partitions'][0]['id'] = 'sofa', 'living', 'screen'
        self.assertEqual(self.plan(some, ided=False).walls, self.plan(ided=False).walls)
        for bad in ('Front Door', 'door 1', '-door', '_door', '', 'd' * 41, 7, None, ['a'], 'dør'):
            with self.subTest(id=bad):
                self.wrong(lambda raw: raw['doors'][0].update(id=bad), 'door 1: id must be 1 to 40 lower-case letters')
        self.plan(lambda raw: raw['doors'][0].update(id='d' * 40))
        self.wrong(lambda raw: raw['items'][1].update(id='My sofa'), 'item 2: id must be 1 to 40 lower-case letters')
        self.wrong(lambda raw: raw.update(columns=[dict(at=[3000, 3000, 3300, 3300], id='post')]), 'column')     # the other kinds have none so far

    def test_stairs_lights_floors_and_pools(self):
        """They have ids too, which change nothing that is built."""
        def parse(raw): return model.parse(raw, ROOT / 'projects/reef-house/plan.yaml')
        raw = house(); own = named(raw)
        self.assertEqual([own['floors'][1]['id'], own['floors'][0]['stairs'][0]['id'], own['floors'][0]['fittings'][2]['id'], own['outside']['pools'][1]['id']], ['floor-1', 'stair-0-0', 'fitting-0-2', 'pool-1'])
        self.assertEqual(ids.plain(own), raw)
        was, now = parse(raw), parse(own)
        self.assertEqual(now.warnings, was.warnings)
        with tempfile.TemporaryDirectory() as folder:
            pages = [Path(folder) / name for name in ('was.html', 'now.html')]
            for m, page in zip((was, now), pages): web.write(m, page)
            self.assertEqual(pages[0].read_bytes(), pages[1].read_bytes())
        for change, words in ((lambda r: r['floors'][1].update(id='Up stairs'), 'floor 2: id must be'), (lambda r: r['floors'][0]['stairs'][0].update(id=3), 'stair 1 of'), (lambda r: r['floors'][0]['fittings'][1].update(id=''), 'fitting 2 of'),
                              (lambda r: r['outside']['pools'][0].update(id='a b'), 'pool 1: id must be'), (lambda r: r['outside'].update(id='garden'), 'unknown setting "id"'), (lambda r: r.update(id='house'), 'write id inside each floor')):
            bad = named(raw); change(bad)
            with self.subTest(words), self.assertRaisesRegex(model.PlanError, words): parse(bad)
        twice = named(raw); twice['outside']['pools'][1]['id'] = 'floor-1'; twice['floors'][0]['fittings'][0]['id'] = 'stair-0-0'
        said = [w for w in parse(twice).warnings if 'id of' in w]
        self.assertEqual(len(said), 2, said)
        self.assertIn('has the id of stair 1 of', said[0]); self.assertIn('pool 2 has the id of floor 2, floor-1', said[1])

        # what a client can point at
        there = web.things(now)['things']; got = {t['id']: t for f in there for t in f}
        self.assertEqual([got[n]['name'] for n in ('fitting-0-0', 'fitting-0-1', 'fitting-0-2')], ['downlight', 'floating light', 'pendant light'])
        self.assertEqual(got['pool-0']['at'], [18000, 4000]); self.assertEqual((got['pool-0']['edge'], got['pool-1']['edge']), (300, 0)); self.assertNotIn('floor-0', got)
        self.assertLess(got['fitting-0-1']['z0'], now.floors[0].ceiling - 500); self.assertGreater(got['fitting-0-0']['z1'], now.floors[0].ceiling)
        self.assertEqual({t['id'] for f in there for t in f if t['kind'] == 'pools'}, {t['id'] for t in there[0] if t['kind'] == 'pools'})

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to exercise the editor scripts')
    def test_stairs_lights_floors_and_pools_in_the_editor(self):
        with tempfile.TemporaryDirectory() as folder:
            plan, page = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            raw = house(); plan.write_text(yaml.safe_dump(raw, sort_keys=False), encoding='utf-8')
            editor.write(model.load(plan), page)
            out = json.loads(subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'ids_rest'], text=True, encoding='utf-8', timeout=60))
            saved = yaml.safe_load(out['opened'])
            self.assertEqual([[f['id'] for f in saved['floors']], [p['id'] for p in saved['outside']['pools']]], [out['first'][0], out['first'][3]])
            self.assertEqual(ids.plain(saved), raw)
            model.parse(saved, plan)

    def test_a_copied_line(self):
        """Two with the same id are an original and its copy. The plan builds, and says which one has no id of its own."""
        def copied(raw):
            raw['doors'].append(dict(raw['doors'][0], at=[3000, 0, 3800, 150], swing='down', hinge='left'))
            raw['windows'][2]['id'] = raw['walls'][0]['id']
        m = self.plan(copied)
        said = [w for w in m.warnings if 'id of' in w]
        self.assertEqual(len(said), 2, m.warnings)
        self.assertIn('door 4 has the id of door 1, door-0-0', said[0])
        self.assertIn('window 3 has the id of wall 1, wall-0-0', said[1])
        self.assertIn('Studio gives it one when it saves the plan', said[0])

    def test_a_wall_written_with_at(self):
        """A straight wall with an id is {at: rectangle, id}: the same wall as the bare rectangle, and nothing else goes in it."""
        self.wrong(lambda raw: raw['walls'][0].update(thickness=100), 'wall 1: thickness goes with path')
        self.wrong(lambda raw: raw['walls'][0].update(path=[[0, 75], [8000, 75]]), 'wall 1: write a wall with at, a rectangle, or with path, not with both')
        self.wrong(lambda raw: raw['walls'][1].update(at=[0, 5850, 8000]), 'expected 4 numbers')
        self.wrong(lambda raw: raw['walls'].__setitem__(0, dict(id='only-a-name')), 'wall')
        self.plan(lambda raw: raw['walls'].__setitem__(5, dict(path=[[5000, 2450], [7850, 2450]], thickness=100, height=1100, id='half-wall')))   # with a path, the id is one more setting

    def test_floors_and_design_options(self):
        """An id is one object's in the whole design, on whichever floor. Another design option has the same objects under the same ids."""
        house = ROOT / 'projects/reef-house/plan.yaml'
        def twice(raw): raw['floors'][1]['doors'][0]['id'] = raw['floors'][0]['doors'][0]['id']
        said = [w for w in self.plan(twice, source=house).warnings if 'id of' in w]
        self.assertEqual(len(said), 1)
        first, second = (f['name'] for f in yaml.safe_load(house.read_text(encoding='utf-8'))['floors'])
        self.assertIn(f'door 1 of {second} has the id of door 1 of {first}, door-0-0', said[0])

        def options(raw, **more):
            other = {k: v for k, v in copy.deepcopy(raw).items() if k != 'schema'}
            other.update(more)
            raw['design_options'] = dict(active='Option A', alternatives=[dict(label='Option B', plan=other)])
        m = self.plan(options)
        self.assertEqual(len(m.alternatives), 1)
        self.assertEqual([w for w in m.warnings + m.alternatives[0].warnings if 'id of' in w], [])
        self.wrong(lambda raw: options(raw, schema=2), 'Keep design_options, custom_models and schema at the project level')
        doc = named(yaml.safe_load(STARTER.read_text(encoding='utf-8')))
        options(doc)
        self.assertEqual(ids.plain(doc)['design_options']['alternatives'][0]['plan']['walls'][0], [0, 0, 8000, 150])

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to exercise the editor scripts')
    def test_editor(self):
        """The editor gives each object an id as the plan opens, keeps it through every change, and writes it."""
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            editor.write(model.load(STARTER), page)
            out = json.loads(subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'ids'], text=True, encoding='utf-8', timeout=60))
            saved = yaml.safe_load(out['opened'])
            self.assertEqual([o['id'] for kind in ids.KINDS for o in saved.get(kind) or []], out['ids'])
            self.assertEqual(saved['schema'], ids.SCHEMA)
            self.assertEqual(ids.plain(saved), yaml.safe_load(STARTER.read_text(encoding='utf-8')))
            self.assertEqual(model.parse(copy.deepcopy(saved), STARTER).warnings, model.load(STARTER).warnings)
            model.parse(yaml.safe_load(out['drawn']), STARTER)

            # Saved and opened again, each object is who it was: the editor makes no new ids, and has nothing to save.
            again = Path(folder) / 'plan.yaml'
            again.write_text(out['opened'], encoding='utf-8')
            editor.write(model.load(again), page)
            script = "(()=>JSON.stringify({ids:ID_KINDS.flatMap(kind=>(plan[kind]||[]).map(o=>o.id)),unsaved:window.unsavedWork(),text:yaml()}))()"
            (Path(folder) / 'again.js').write_text(script, encoding='utf-8')
            shutil.copy(ROOT / 'tests/editor.cjs', Path(folder) / 'editor.cjs')
            reopened = json.loads(subprocess.check_output(['node', Path(folder) / 'editor.cjs', page, 'again'], text=True, encoding='utf-8', timeout=60))
            self.assertEqual(reopened['ids'], out['ids'])
            self.assertFalse(reopened['unsaved'])
            self.assertEqual(yaml.safe_load(reopened['text']), saved)


if __name__ == '__main__':
    unittest.main()

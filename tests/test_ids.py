"""Ids of walls, doors, windows, partitions, furniture and rooms, and the version of a plan's format."""
import copy
import json
import runpy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import ezdxf
import yaml

from drafttour import cad, editor, ids, model, outside, web, workspace

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / 'projects/_starter/plan.yaml'


def named(raw):
    """The plan as Studio saves it: an id on every object that can have one, and the version of the format."""
    out = copy.deepcopy(raw)
    for f, level in enumerate(out.get('floors', [out])):
        for kind in ids.KINDS:                             # an entry that is a list goes under a word of its own
            if level.get(kind): level[kind] = [{**(o if isinstance(o, dict) else {ids.LISTS[kind]: o}), 'id': f'{ids.NAMES[kind].replace(" ", "-")}-{f}-{i}'} for i, o in enumerate(level[kind])]
        if 'floors' in out: level['id'] = f'floor-{f}'
    for kind, holder, key in ids.garden(out):
        for i, o in enumerate(holder[key]): o['id'] = f'{ids.NAMES[kind].replace(" ", "-")}-{i}'
    out['schema'] = ids.SCHEMA
    return out


def house():
    """Two floors with stairs, lights of their own and two pools."""
    raw = yaml.safe_load((ROOT / 'tests/projects/reef-house/plan.yaml').read_text(encoding='utf-8'))
    raw['floors'][0]['fittings'] = [dict(type='downlight', at=[4000, 5000]), dict(type='floating', line=[3000, 4500, 5000, 4500]), dict(type='pendant', at=[5000, 5000], switch='a')]
    raw['outside'] = dict(plot=[-4000, -4000, 26000, 20000], pools=[dict(at=[15000, 2000, 21000, 6000], form='oval'), dict(at=[15000, 9000, 18000, 12000], edge=0)])
    return raw


def full():
    """The same house with one or two of every other kind that has an id."""
    raw = house(); ground = raw['floors'][0]; raw['language'] = 'de'
    ground.update(lifts=[dict(at=[2600, 200, 4200, 1800], door='up')], columns=[[4000, 6000, 300], [6000, 6000, 300, 500]], hoods=[dict(at=[3240, -200, 5260, 200], sill=300)], canopies=[dict(at=[3000, -1000, 5500, 0], face='up', height=2600)], signs=[dict(text='Reef', at=[7000, 0], face='up', height=2300, size=200)], niches=[dict(at=[100, 3000, 200, 3600], face='right', shelves=2)],
                  cladding=[[[0, -40], [3000, -40], [3000, 0], [0, 0]]], railings=[dict(line=[4000, 7000, 6000, 7000]), dict(path=[[4000, 7400], [5000, 7400], [5000, 7800]], type='bars')],
                  wall_finishes=[dict(room='Living room', color='#c2a37d')], services=[dict(type='outlet', at=[300, 4500]), dict(type='switch', at=[8400, 4000], lights=['a'])], ceiling_openings=[dict(at=[1200, 1200, 2200, 2200], shape='oval')], labels=[dict(text='Quiet corner', at=[5000, 5200])], levels=[dict(at=[6200, 4300, 7400, 5600], level=300)], level_steps=[dict(at=[5900, 4600, 6200, 5300], up='right')])
    raw['outside'].update(areas=[dict(type='decking', at=[12000, 1000, 23000, 14000], level=300), dict(type='flowerbed', name='Roses', shape=[[17000, 15000], [21000, 15000], [21000, 18000]])],
                          plants=[dict(type='palm', at=[-2000, 8000]), dict(type='shrub', at=[14000, 17000], height=900)], lights=[dict(type='path', at=[12500, 16500])], posts=[dict(at=[12600, 15500])], steps=[dict(at=[11000, 5000, 12000, 6000], up='right')], low_walls=[dict(at=[9000, 16000, 10000, 16300])],
                          fence=dict(type='timber', gates=[dict(at=[-4000, 6000]), dict(at=[8000, 20000], width=3000)]),
                          roof=dict(type='hip', pitch=30, dormers=[dict(at=[2000, 4000], width=800, height=600)], windows=[dict(at=[6700, 1800])]))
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
        for name in ('projects/_starter/plan.yaml', 'tests/projects/reef-house/plan.yaml', 'examples/curved-wall.yaml', 'examples/tv-wall.yaml', 'examples/wall-cabinets.yaml', 'examples/ceiling-lights.yaml', 'examples/garden-house.yaml'):   # one floor, two, a wall with a path, and furniture made to measure, lights, a pool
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
        now = copy.deepcopy(record['known']); now['settings of outside roof'].append('turret'); now['outside pools'].remove('oval')
        said = tool['problem'](record, now)
        for words in ('settings of outside roof: +turret', 'outside pools: -oval', f'Add version {ids.SCHEMA + 1}'): self.assertIn(words, said)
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
        self.assertEqual(self.plan(lambda raw: raw.update(columns=[dict(at=[3000, 3000, 300], id='post'), [5000, 3000, 300]]), ided=False).columns, [[3000, 3000, 300, 300], [5000, 3000, 300, 300]])
        self.wrong(lambda raw: raw.update(columns=[dict(at=[3000, 3000, 300], height=2000, id='post')]), 'column 1')

    def test_stairs_lights_floors_and_pools(self):
        """They have ids too, which change nothing that is built."""
        def parse(raw): return model.parse(raw, ROOT / 'tests/projects/reef-house/plan.yaml')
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

    def test_a_pool_on_a_floor(self):
        """It belongs to its floor, and keeps its own id and outline whatever its place in the list."""
        raw = house(); raw['outside']['pools'].insert(0, dict(at=[3400, 5000, 4400, 6000], floor=2, edge=100))
        there = web.things(model.parse(named(raw), ROOT / 'tests/projects/reef-house/plan.yaml'))['things']
        self.assertEqual([{t['id']: t['at'] for t in f if t['kind'] == 'pools'} for f in there], [{'pool-1': [18000, 4000], 'pool-2': [16500, 10500]}, {'pool-0': [3900, 5500]}])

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

    def test_every_other_kind(self):
        """Lifts, columns, surrounds, cladding, railings, finishes, sockets, dimensions, notes and the garden: ids change nothing that is built."""
        source = ROOT / 'tests/projects/reef-house/plan.yaml'
        raw = full(); own = named(raw)
        there = {kind for kind, them, _ in ids.lists(own) if them}
        self.assertEqual(there, set(ids.NAMES))                                            # this house has every kind there is
        self.assertEqual(ids.plain(own), raw)
        was, now = model.parse(copy.deepcopy(raw), source), model.parse(copy.deepcopy(own), source)
        self.assertEqual(now.warnings, was.warnings)
        self.assertEqual([f.columns for f in now.floors], [f.columns for f in was.floors])
        with tempfile.TemporaryDirectory() as folder:
            pages = [Path(folder) / name for name in ('was.html', 'now.html')]
            for m, page in zip((was, now), pages): web.write(m, page)
            self.assertEqual(pages[0].read_bytes(), pages[1].read_bytes())
            for m, name in ((was, 'was'), (now, 'now')): cad.draw(m.floors[0], Path(folder), name)
            drawn = [[(e.dxftype(), e.dxf.layer) for e in ezdxf.readfile(next(Path(folder).glob(f'{name}*.dxf'))).modelspace()] for name in ('was', 'now')]
            self.assertEqual(drawn[0], drawn[1])
        for kind, them, _ in ids.lists(own):
            bad = copy.deepcopy(own); next(q for k, q, _ in ids.lists(bad) if k == kind)[0]['id'] = 'Not good'
            with self.subTest(kind=kind), self.assertRaisesRegex(model.PlanError, f'{ids.NAMES[kind]} 1.*: id must be'): model.parse(bad, source)

        # what a client can point at, and what it is called
        got = {t['id']: t for f in web.things(now)['things'] for t in f}
        self.assertEqual({t['kind'] for t in got.values()}, set(ids.NAMES) - {'hoods', 'canopies', 'signs', 'niches', 'cladding', 'wall_finishes', 'services', 'dimensions', 'labels', 'floors', 'gates', 'dormers', 'skylights'})
        self.assertEqual([got[n]['name'] for n in ('area-1', 'plant-0')], ['Roses', 'palm'])
        self.assertEqual(set(outside.SPREAD), set(outside.PLANTS))
        self.assertEqual([got[n]['at'] for n in ('column-0-1', 'lift-0-0', 'plant-1', 'area-0')], [[6000, 6000], [3400, 1000], [14000, 17000], [17500, 7500]])

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to exercise the editor scripts')
    def test_every_other_kind_in_the_editor(self):
        with tempfile.TemporaryDirectory() as folder:
            plan, page = Path(folder) / 'plan.yaml', Path(folder) / 'editor.html'
            raw = full(); plan.write_text(yaml.safe_dump(raw, sort_keys=False), encoding='utf-8')
            editor.write(model.load(plan), page)
            out = json.loads(subprocess.check_output(['node', ROOT / 'tests/editor.cjs', page, 'ids_every'], text=True, encoding='utf-8', timeout=60))
            saved = yaml.safe_load(out['opened'])
            self.assertEqual({kind: len(them) for kind, them, _ in ids.lists(saved)}, {kind: len(them) for kind, them, _ in ids.lists(raw)})
            self.assertEqual([o for _, them, _ in ids.lists(saved) for o in them if not (isinstance(o, dict) and o.get('id'))], [])
            self.assertEqual(ids.plain(saved), raw)
            self.assertEqual(model.parse(copy.deepcopy(saved), plan).warnings, model.load(plan).warnings)
            plan.write_text(out['opened'], encoding='utf-8'); editor.write(model.load(plan), page)      # opened again there is nothing new
            (Path(folder) / 'again.js').write_text('(()=>JSON.stringify({unsaved:window.unsavedWork(),text:yaml()}))()', encoding='utf-8')
            shutil.copy(ROOT / 'tests/editor.cjs', Path(folder) / 'editor.cjs')
            again = json.loads(subprocess.check_output(['node', Path(folder) / 'editor.cjs', page, 'again'], text=True, encoding='utf-8', timeout=60))
            self.assertFalse(again['unsaved']); self.assertEqual(yaml.safe_load(again['text']), saved)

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
        house = ROOT / 'tests/projects/reef-house/plan.yaml'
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

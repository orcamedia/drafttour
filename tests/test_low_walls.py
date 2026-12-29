"""Low walls in the tour: the building is lowered, and what stands or hangs in it keeps its height."""
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from drafttour import bake, model, web
from drafttour.bake import NODE, program

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / 'drafttour/viewer/scene.js'
ROOM = dict(name='Room to look into', ceiling=2700, outline=[[0, 0], [7000, 0], [7000, 5000], [0, 5000]],
            walls=[[0, 0, 7000, 150], [0, 4850, 7000, 5000], [0, 0, 150, 5000], [6850, 0, 7000, 5000]],
            windows=[dict(at=[900, 0, 3100, 150], sill=900, head=2300, curtains='drapes')],
            doors=[dict(at=[5600, 4850, 6500, 5000], swing='up', hinge='right')],
            partitions=[dict(line=[3600, 150, 3600, 3000])],
            rooms=[dict(name='Living room', rects=[[150, 150, 6850, 4850]])],
            wall_finishes=[dict(room='Living room', line=[150, 3200, 150, 4600], kind='slats', color='#a97f52')],
            items=[dict(type='cupboard', at=[5000, 160, 6800, 760], face='down'), dict(type='sofa', at=[400, 3000, 2400, 3850], face='up')])
# For each plan without some of its lists: how many pieces the scene has, how many of them keep their height, and how high those reach
COUNT = '''const T=require('./drafttour/vendor/three.min.js'),build=require('./drafttour/viewer/scene.js');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const {plan,drops}=JSON.parse(s);
  console.log(JSON.stringify(drops.map(keys=>{const p={...plan};for(const k of keys)p[k]=[];const r=build(T,p),all=[...r.panels,...r.parts,...r.glass,...r.lamps],kept=all.filter(q=>q.whole);
    const top=Math.max(0,...kept.map(q=>{if(!q.geo)return Math.max(q.o[1],q.o[1]+q.u[1],q.o[1]+q.v[1],q.o[1]+q.u[1]+q.v[1]);q.geo.computeBoundingBox();return q.geo.boundingBox.max.y;}));
    return [all.length,kept.length,Math.round(top*1000),kept.filter(q=>/^(wall|col|door|wf)/.test(q.mat||'')).length];})))})'''


def counts(data, *drops):
    done = subprocess.run([program('node', 'NODE', *NODE), '-e', COUNT], cwd=ROOT, input=json.dumps(dict(plan=data, drops=[[], *drops])), capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-800:]
    return json.loads(done.stdout)


class LowWalls(unittest.TestCase):
    def test_what_keeps_its_height(self):
        """The scene marks windows, curtains and furniture. Walls, doors, partitions and the finishes on walls are left to be lowered."""
        m = model.parse(ROOM, ROOT / 'examples/room.yaml'); data = web.data(m, m.floors)
        whole, no_items, no_curtains, no_windows, no_doors, no_partitions, no_finishes = counts(data, ['items'], ['curtains'], ['windows', 'curtains'], ['doors'], ['partitions'], ['wallFinishes'])
        self.assertGreater(whole[2], 2000)                                           # the cupboard, to its top
        self.assertEqual(whole[3], 0)                                                # nothing made of wall, door or wall finish among them
        for name, less in (('items', no_items), ('curtains', no_curtains)):
            with self.subTest(name=name):                                            # every piece of them keeps its height
                self.assertGreater(whole[0] - less[0], 0)
                self.assertEqual(whole[0] - less[0], whole[1] - less[1])
        for name, less in (('doors', no_doors), ('partitions', no_partitions), ('wall finishes', no_finishes)):
            with self.subTest(name=name):                                            # none of theirs does
                self.assertNotEqual(whole[0], less[0])
                self.assertEqual(whole[1], less[1])
        frame = no_curtains[1] - no_windows[1]                                       # a window: its frame and glass keep their height, the wall under and over it does not
        self.assertGreater(frame, 4)
        self.assertGreater(no_curtains[0] - no_windows[0], frame)

    def test_stairs_and_railings_keep_theirs(self):
        house = model.load(ROOT / 'tests/projects/reef-house/plan.yaml'); ground = dict(web.data(house.floors[0], house.floors), items=[])     # without the furniture, which is tested above
        whole, bare = counts(ground, ['stairs'])
        self.assertGreater(whole[0] - bare[0], 20)
        self.assertEqual(whole[0] - bare[0], whole[1] - bare[1])
        flat = model.load(ROOT / 'examples/balconies.yaml'); data = dict(web.data(flat, flat.floors), items=[])
        whole, bare = counts(data, ['railings'])
        self.assertGreater(whole[0] - bare[0], 20)
        self.assertEqual(whole[0] - bare[0], whole[1] - bare[1])

    def test_the_marks_change_no_light(self):
        """The marks say what the tour cuts and draw nothing. The key of a bake leaves them out, so every baked light stays as it is."""
        text = SCENE.read_text(encoding='utf-8')
        self.assertGreater(text.count('/*whole*/'), 10)
        self.assertEqual(text.count('/*whole*/'), text.count('/*endWhole*/'))
        rest = re.sub(r'/\*whole\*/.*?/\*endWhole\*/', '', text, flags=re.S)
        self.assertNotRegex(rest, r'\bwhole\(|\bmarks\(|\bsince\b')
        simulate = lambda plan, key, *rest: 'const LIGHT=' + json.dumps(dict(key=key)) + ';'
        m = model.parse(ROOM, ROOT / 'examples/room.yaml')
        with tempfile.TemporaryDirectory() as folder, patch.object(bake, 'run', simulate):
            project, before = Path(folder) / 'project', Path(folder) / 'before/bake'
            for p in (project, before, before.parent / 'viewer'): p.mkdir(parents=True)
            (before.parent / 'viewer/scene.js').write_text(rest, encoding='utf-8')
            kept = bake.light(m, project, True, 1)[0]
            self.assertIsNotNone(kept)
            with patch.object(bake, 'HERE', before):                                 # the file as it was before the marks
                self.assertEqual(bake.light(m, project, False, 1)[0], kept)


if __name__ == '__main__':
    unittest.main()

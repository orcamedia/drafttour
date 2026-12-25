"""Colours that one piece of furniture has for itself."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from drafttour import bake, model, models, web

ROOT = Path(__file__).resolve().parents[1]
ROOM = dict(name='Room', date='2026', outline=[[0, 0], [6000, 0], [6000, 4000], [0, 4000]], walls=[[0, 0, 6000, 150]], rooms=[dict(name='Room', rects=[[150, 150, 5850, 3850]])])
SOFA = dict(type='sofa', at=[1000, 1000, 3000, 1900])


def room(*items):
    return model.parse(dict(ROOM, items=list(items)), ROOT / 'examples/room.yaml')


class PieceColours(unittest.TestCase):
    def test_what_a_plan_may_say(self):
        self.assertEqual(room(dict(SOFA, colors=dict(fabric='#8a3b2f'))).items[0].opts['colors'], dict(fabric='#8a3b2f'))
        self.assertEqual(room(dict(type='sofa', model='sofa_2', at=[2000, 2000], colors=dict(part2='#8a3b2f'))).items[0].opts['colors'], dict(part2='#8a3b2f'))
        for item, said in ((dict(SOFA, colors=dict(velvet='#8a3b2f')), 'unknown material "velvet"'), (dict(SOFA, colors=dict(part1='#8a3b2f')), 'unknown material "part1"'),
                           (dict(SOFA, colors=dict(fabric='red')), 'fabric needs a colour'), (dict(SOFA, colors='#8a3b2f'), 'needs a colour for each material'), (dict(SOFA, colors={}), 'needs a colour for each'),
                           (dict(type='kitchen', at=[1000, 200, 2200, 800], model=['base_unit', 'base_unit'], colors=dict(char='#8a3b2f')), 'give a list of units fronts')):
            with self.subTest(item=item), self.assertRaisesRegex(model.PlanError, re.escape(said)):
                room(item)

    @unittest.skipUnless(shutil.which('node') or bake.NODE, 'Node is needed')
    def test_only_that_piece_changes(self):
        """A sofa that the scene draws, one of the library and one with a picture: each beside its twin in the colours of the plan."""
        library = dict(type='sofa', model='sofa_2', at=[2000, 3000])
        m = room(SOFA, dict(SOFA, at=[3200, 1000, 5200, 1900], colors=dict(fabric='#8a3b2f')), library, dict(library, at=[4500, 3000], colors=dict(fabric='#2f6b4f')))
        plan = json.loads(json.dumps(web.whole(m)))
        script = """const T=require('%s/vendor/three.min.js'),build=require('%s/viewer/scene.js'),{ownItems,buildThings,ownColour}=require('%s/viewer/things.js');
const {floor,models}=JSON.parse(require('fs').readFileSync(0,'utf8')), s=build(T,{...floor,items:ownItems(floor.items,floor.doors,floor.doorH,floor.palette)}),count={};
for(const p of [...s.parts,...s.panels]) if(p.mat.startsWith('fabric')) count[p.mat]=(count[p.mat]||0)+1;
const dyes=buildThings(T,floor,models).filter(t=>t.p.dye==='fabric').map(t=>[t.name,t.p.mean])   // what it looks like from afar: a picture is brought to that colour;
// a picture that is brown on average comes out in the colour that was asked for
const brown=ownColour({map:1,c:'#ffffff',mean:'#7f5030'},0,{part1:'#30506a'});
console.log(JSON.stringify({count,look:s.MATS['fabric #8a3b2f'],usual:s.MATS.fabric.c,dyes,mean:brown.mean,gain:brown.gain,plain:ownColour({c:'#fff',mean:'#fff'},1,{part1:'#30506a'})}));""" % (((ROOT / 'drafttour').as_posix(),) * 3)
        run = subprocess.run([shutil.which('node') or bake.NODE, '-e', script], input=json.dumps(dict(floor=plan['floors'][0], models=models.used(m.floors))), capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(run.returncode, 0, run.stderr[-800:])
        got = json.loads(run.stdout)
        self.assertEqual(set(got['count']), {'fabric', 'fabric #8a3b2f'})
        self.assertEqual(*got['count'].values())
        self.assertEqual((got['look']['c'], got['usual']), ('#8a3b2f', '#8d8880'))
        self.assertEqual({c for n, c in got['dyes'] if n == 'sofa_2'} & {'#2f6b4f'}, set())
        self.assertEqual({c for n, c in got['dyes'] if n != 'sofa_2'}, {'#2f6b4f'})
        self.assertEqual((got['mean'], got['plain']), ('#30506a', None))
        self.assertLess(got['gain'][0], .2); self.assertGreater(got['gain'][2], 3)

    def test_other_plans_keep_their_light(self):
        """What scene.js has for this lies between marks, which a plan without coloured pieces does not see."""
        drawn = (ROOT / 'drafttour/viewer/scene.js').read_text(encoding='utf-8')
        self.assertEqual(len(re.findall(r'/\*own\*/.*?/\*endOwn\*/', drawn, re.S)), 2)
        self.assertNotIn('.colors', re.sub(r'/\*own\*/.*?/\*endOwn\*/', '', drawn, flags=re.S))

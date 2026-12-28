"""The two example homes of the app, which are also the demos on its web page. They show what the app can do, so what they show is kept."""
import unittest
from pathlib import Path

from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from drafttour import model

ROOT = Path(__file__).resolve().parents[1]


class DemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.house = model.load(ROOT / 'projects/reef-house/plan.yaml')
        cls.rooms = {r.name: r for f in cls.house.floors for r in f.rooms}

    def beside(self, name, door):
        return unary_union([Polygon(p) for p in self.rooms[name].polys]).buffer(10).intersects(box(*door.at))

    def test_every_bedroom_has_a_bathroom_of_its_own(self):
        floor = {r.name: f for f in self.house.floors for r in f.rooms}
        for bedroom, bathroom in (('Guest bedroom', 'Guest bathroom'), ('Dressing room', 'Main bathroom'), ('Bedroom two', 'Bathroom two'), ('Bedroom three', 'Bathroom three')):
            with self.subTest(bedroom=bedroom):
                doors = [d for d in floor[bedroom].doors if all(self.beside(n, d) for n in (bedroom, bathroom))]
                self.assertEqual(len(doors), 1)
        main = floor['Main bedroom']
        self.assertTrue(any(d.passage and self.beside('Main bedroom', d) for d in main.doors))      # and into the dressing room

    def test_shows_what_the_app_can_do(self):
        ground, first = self.house.floors
        self.assertEqual(self.rooms['Balcony'].railing[0], 'glass')
        self.assertEqual([p['name'] for p in self.house.outside.data['pools']], ['Pool', 'Spa'])
        self.assertTrue(all('led_ceiling' in {q['type'] for q in f.fittings} for f in (ground, first)))
        kitchens = [i for i in ground.items if i.type == 'kitchen']
        self.assertEqual([bool(i.opts.get('island')) for i in kitchens], [False, True])

    def test_nothing_is_wrong(self):
        for home in ('reef-house', 'lagoon-apartment'):
            with self.subTest(home=home):
                m = model.load(ROOT / 'projects' / home / 'plan.yaml')
                # without its models on this computer it says so, and nothing else
                self.assertEqual([w for q in (m, *m.floors) for w in q.warnings if 'not on this computer' not in w], [])


if __name__ == '__main__':
    unittest.main()

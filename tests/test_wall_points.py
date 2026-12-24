"""Sockets and water points with a height: which kitchen wall they are on, where, and their own drawing."""
import tempfile
import unittest
from pathlib import Path

import ezdxf
from ezdxf import bbox

from drafttour import cad, elevations, joinery, model, output

ROOT = Path(__file__).resolve().parents[1]
UNITS = [dict(unit='base_unit', width=900), dict(unit='sink_unit', width=800), dict(unit='drawer_unit', width=600)]


def plan(items, services, **more):
    return model.parse(dict(name='T', ceiling=2600, outline=[[0, 0], [6000, 0], [6000, 6000], [0, 6000]],
                            walls=[[0, 0, 6000, 150], [0, 5850, 6000, 6000], [0, 150, 150, 5850], [5850, 150, 6000, 5850], *more.get('walls', [])],
                            rooms=more.get('rooms', [dict(name='Kitchen', rects=[[150, 150, 5850, 5850]], pin=[3000, 3000])]), items=items, services=services), ROOT / 'examples/plan.yaml')


def found(m): return {p.label: (v.side, round(p.x), p.y) for r in joinery.runs(m) for v in r.views for p in v.points}


class WallPoints(unittest.TestCase):
    def test_every_direction(self):
        """300 from the left end, as you face the cabinets, whichever way they look."""
        for face, at, spots in (('down', [1000, 150, 3300, 750], [(1300, 150), (1300, 90), (1300, 400)]), ('up', [1000, 5250, 3300, 5850], [(3000, 5850)]),
                                ('right', [150, 1000, 750, 3300], [(150, 3000)]), ('left', [5250, 1000, 5850, 3300], [(5850, 1300)])):
            m = plan([dict(type='kitchen', at=at, face=face, model=UNITS)], [dict(type='outlet', at=list(p), height=450, label=str(n)) for n, p in enumerate(spots)])
            self.assertEqual(found(m), {str(n): ('main', 300, 450) for n in range(len(spots))}, face)

    def test_joined_walls(self):
        wide = 900 + 900 + 800 + 600 + 900
        m = plan([dict(type='kitchen', at=[150, 150, 150 + wide, 150 + 900 + 1200], face='down', model=UNITS, corner=900, left=dict(model=[dict(unit='base_unit', width=600)] * 2), right=dict(model=[dict(unit='base_unit', width=600)] * 2))],
                 [dict(type='tap', at=[1500, 150], height=500, label='back'), dict(type='outlet', at=[150, 1950], height=500, label='left'), dict(type='outlet', at=[150 + wide, 1950], height=500, label='right')])
        self.assertEqual(found(m), dict(back=('main', 1350, 500), left=('left', 300, 500), right=('right', 1800, 500)))

    def test_island(self):
        for ends, more in ((None, 0), ('waterfall', 30)):
            for back in (True, False):
                q = dict(overhang=300, **(dict(model=UNITS, depth=400) if back else {}), **(dict(ends=ends) if ends else {}))
                long = 2300 + 2 * more; deep = 1300 if back else 900
                m = plan([dict(type='kitchen', at=[1000, 2000, 1000 + long, 2000 + deep], face='down', model=UNITS, island=q)],
                         [dict(type='tap', at=[1300 + more, 2000 + deep - 500], height=500, label='front'), dict(type='outlet', at=[1300 + more, 2100 + (300 if back else 0)], height=500, label='back'), dict(type='outlet', at=[1300, 1900], height=500, label='beside')])
                self.assertEqual(found(m), dict(front=('main', 300, 500), back=('back', 2000, 500)), (ends, back))

    def test_what_is_not_on_the_wall(self):
        rooms = [dict(name='Kitchen', rects=[[150, 1000, 5850, 5850]], pin=[3000, 3000]), dict(name='Store', rects=[[150, 150, 5850, 900]], pin=[3000, 500])]
        m = plan([dict(type='kitchen', at=[1000, 1000, 3300, 1600], face='down', model=UNITS)],
                 [dict(type='outlet', at=[1300, 1000], label='flat'), dict(type='outlet', at=[1300, 900], height=300, label='next room'), dict(type='outlet', at=[3500, 1000], height=300, label='past the end'), dict(type='outlet', at=[1300, 1700], height=300, label='in front')],
                 walls=[[150, 900, 5850, 1000]], rooms=rooms)
        self.assertEqual(found(m), {'past the end': ('main', 2500, 300)})

    def test_past_the_end(self):
        """Points further along the same wall belong to it, up to 2 m away and not around a corner."""
        kitchen = [dict(type='kitchen', at=[2500, 150, 4800, 750], face='down', model=UNITS)]
        spots = dict(left=(1000, 150), right=(5600, 150), far=(400, 150), round_the_corner=(5850, 900), floor=(5200, 600))
        m = plan(kitchen, [dict(type='outlet', at=list(p), height=300, label=k) for k, p in spots.items()])
        self.assertEqual(found(m), dict(left=('main', -1500, 300), right=('main', 3100, 300)))
        nib = plan(kitchen, [dict(type='outlet', at=[1000, 150], height=300, label='left')], walls=[[1800, 150, 1900, 900]], rooms=[dict(name='Kitchen', rects=[[150, 900, 5850, 5850], [150, 150, 1800, 900], [1900, 150, 5850, 900]], pin=[3000, 3000])])
        self.assertEqual(found(nib), {})                   # a piece of wall stands between them
        with tempfile.TemporaryDirectory() as folder:
            elevations.write(m, Path(folder), 'k', joinery.runs(m), points=True); msp = ezdxf.readfile(Path(folder) / 'k.dxf').modelspace()
            self.assertLessEqual({1500, 3100}, {round(d.get_measurement()) for d in msp.query('DIMENSION')})
            floor = [e for e in msp.query('LINE') if e.dxf.layer == 'E-ROOM']; self.assertGreater(floor[0].dxf.end.x - floor[0].dxf.start.x, 1500 + 3100 + 400)

    def test_nearest_of_two_runs(self):
        """A point between two runs goes to the closest end, and one behind cabinets stays with those."""
        run = lambda x: dict(type='kitchen', at=[x, 150, x + 900, 750], face='down', model=[dict(unit='base_unit', width=900)])
        m = plan([run(500), run(2500)], [dict(type='outlet', at=[x, 150], height=300, label=str(x)) for x in (1500, 2300, 2700)])
        self.assertEqual([[p.label for p in r.views[0].points] for r in joinery.runs(m)], [['1500'], ['2300', '2700']])

    def test_wrong_settings(self):
        kitchen = [dict(type='kitchen', at=[1000, 150, 3300, 750], face='down', model=UNITS)]
        for more in (dict(type='outlet', height=-1), dict(type='outlet', height=7000), dict(type='outlet', height='low'), dict(type='tap', count=2), dict(type='switch', amps=16), dict(type='outlet', count=1.5), dict(type='outlet', count=0), dict(type='outlet', amps=True)):
            with self.subTest(more=more), self.assertRaisesRegex(model.PlanError, 'service 1'): plan(kitchen, [dict(at=[1300, 150], **more)])
        with self.assertRaisesRegex(model.PlanError, 'service 1'): plan(kitchen, [dict(type='cold', line=[0, 0, 100, 0], height=300)])

    def test_drawing(self):
        kinds = [dict(type='outlet', count=3), dict(type='outlet', amps=15), dict(type='switch'), dict(type='data'), dict(type='board'), dict(type='tap'), dict(type='drain'), dict(type='valve')]
        m = plan([dict(type='kitchen', at=[1000, 150, 3300, 750], face='down', model=UNITS)], [dict(at=[1100 + 280 * n, 150], height=(0, 200, 450, 1200, 1800, 550, 300, 2700)[n], **k) for n, k in enumerate(kinds)])
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder); scale = elevations.write(m, out, 'k', joinery.runs(m), points=True); doc = ezdxf.readfile(out / 'k.dxf'); msp = doc.modelspace()
            self.assertFalse(doc.audit().errors); self.assertTrue((out / 'k.pdf').is_file())
            sizes = {round(d.get_measurement()) for d in msp.query('DIMENSION')}
            self.assertLessEqual({*(100 + 280 * n for n in range(8)), 200, 450, 1200, 1800, 550, 300, 2700}, sizes)
            self.assertEqual([t.dxf.text for t in msp.query('TEXT') if t.dxf.text.isdigit()], [str(n + 1) for n in range(8)])
            sheets = [n for n in doc.layout_names() if n != 'Model']; ports = [next(p for p in doc.paperspace(n).query('VIEWPORT') if p.dxf.id != 1) for n in sheets]
            for e in msp:                                  # nothing falls outside a sheet
                b = bbox.extents([e], fast=True)
                if b.has_data: self.assertTrue(any(abs(b.center.x - p.dxf.view_center_point.x) + b.size.x / 2 <= cad.VW * scale / 2 and abs(b.center.y - p.dxf.view_center_point.y) + b.size.y / 2 <= cad.VH * scale / 2 for p in ports), e)

    def test_files(self):
        with tempfile.TemporaryDirectory() as folder:
            home, out, m = Path(folder), Path(folder) / 'output', model.load(ROOT / 'examples/island-kitchen.yaml')
            self.assertLessEqual({'k-services.dxf', 'k-services.pdf', 'k-services.png'}, set(output.write(m, home, out, 'k').files))
            for p in m.services: p.pop('height', None)
            output.write(m, home, out, 'k'); self.assertFalse(list(out.glob('k-services*'))); self.assertTrue(list(out.glob('k-elevations*')))


if __name__ == '__main__':
    unittest.main()

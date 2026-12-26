"""The site plan and the sheet of the sales plan with the garden."""
import copy
import tempfile
import unittest
from pathlib import Path

import ezdxf
import yaml
from PIL import Image

import outside_shapes
from drafttour import model, output, salesplan, siteplan

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / 'examples/garden-house.yaml'


class SitePlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = model.load(SAMPLE)
        cls.terrace = model.parse(copy.deepcopy(outside_shapes.TERRACE), SAMPLE)

    def test_the_drawing(self):
        """In true millimetres: the plot, the roof, the pool, the fence and the plants, each on its layer, with the sizes and the areas."""
        with tempfile.TemporaryDirectory() as folder:
            siteplan.write(self.m, Path(folder), 'house-site-plan')
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir()), ['house-site-plan.dxf', 'house-site-plan.pdf', 'house-site-plan.png'])
            self.assertTrue((Path(folder) / 'house-site-plan.pdf').read_bytes().startswith(b'%PDF'))
            with Image.open(Path(folder) / 'house-site-plan.png') as im: self.assertGreater(im.size[0], im.size[1])
            doc = ezdxf.readfile(Path(folder) / 'house-site-plan.dxf')
        self.assertFalse(doc.audit().errors)
        msp = doc.modelspace(); layers = {e.dxf.layer for e in msp}
        for layer in ('L-PLOT', 'L-POOL', 'L-FENCE', 'L-PLANT', 'L-LIGHT', 'A-ROOF', 'A-ROOF-LINE', 'A-DIM'): self.assertIn(layer, layers)
        plot = self.m.outside.data['plot']
        drawn = [[(round(x), round(y)) for x, y, *_ in e.get_points()] for e in msp.query('LWPOLYLINE[layer=="L-PLOT"]')]
        self.assertTrue(any({(round(x), round(-d)) for x, d in plot} <= {*pts} for pts in drawn), drawn)
        wide, deep = (max(p[k] for p in plot) - min(p[k] for p in plot) for k in (0, 1))
        sizes = {round(e.get_measurement()) for e in msp.query('DIMENSION')}
        self.assertTrue({round(wide), round(deep)} <= sizes, sizes)
        self.assertFalse(list(msp.query('*[layer=="0"]')))

    def test_levels(self):
        """Raised ground with its height, steps with an arrow, and low walls."""
        with tempfile.TemporaryDirectory() as folder:
            siteplan.write(self.m, Path(folder), 'house'); msp = ezdxf.readfile(Path(folder) / 'house.dxf').modelspace()
        self.assertLessEqual({'L-LEVEL', 'L-STEPS', 'L-WALL'}, {e.dxf.layer for e in msp}); self.assertLessEqual({'+450', '+150', '+300'}, {e.dxf.text for e in msp.query('TEXT')})

    def test_sunken_ground(self):
        """Its level has one sign, on the plan and in the list of heights, in feet and inches too."""
        raw = copy.deepcopy(outside_shapes.LEVELS); raw['outside']['areas'].append(dict(type='paving', at=[10500, 2000, 14500, 8000], level=-450, name='Sunken seat'))
        with tempfile.TemporaryDirectory() as folder:
            siteplan.write(model.parse(raw, SAMPLE), Path(folder), 'house'); doc = ezdxf.readfile(Path(folder) / 'house.dxf')
            said = {e.dxf.text for sheet in (doc.modelspace(), *doc.layouts) for e in sheet.query('TEXT')}
        self.assertLessEqual({'-450', '+450', 'Sunken ground, -450 on the plan', "-1' 5.7\""}, said); self.assertFalse([t for t in said if '+-' in t])
        self.assertEqual([model.ft_in(mm) for mm in (-450, 0, 450)], ["-1' 5.7\"", "0' 0.0\"", "1' 5.7\""])

    def test_the_figures_add_up(self):
        for m in (self.m, self.terrace):
            (plot, whole), *parts = siteplan.figures(m)
            self.assertEqual(plot, 'Plot'); self.assertAlmostEqual(sum(v for _, v in parts), whole, places=6)
        self.assertAlmostEqual(dict(siteplan.figures(self.terrace))['Water'], 18, delta=.2)      # not the pool on the terrace

    def test_a_build_makes_it(self):
        """With the other drawings, and it goes when the garden goes. The floor plan shows a pool that stands on its floor."""
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder) / 'house'; project.mkdir(); out = project / 'output'
            raw = copy.deepcopy(outside_shapes.TERRACE)
            def build():
                (project / 'plan.yaml').write_text(yaml.safe_dump(raw), encoding='utf-8')
                return output.write(model.load(project / 'plan.yaml', project), project, out, 'house').files
            files = build()
            for name in ('house-site-plan.dxf', 'house-site-plan.pdf', 'house-site-plan.png', 'house-sales-plan-garden.pdf'): self.assertIn(name, files)
            words = lambda name: {e.dxf.text for e in ezdxf.readfile(out / name).modelspace().query('TEXT')}
            for kind in ('pdf', 'png', 'csv'): self.assertIn(f'house-garden-schedule.{kind}', files)
            self.assertIn('POOL', words('house-floor-plan-first-floor.dxf')); self.assertNotIn('POOL', words('house-floor-plan-ground-floor.dxf'))
            del raw['outside']; build()
            self.assertFalse([p.name for p in out.iterdir() if 'site-plan' in p.name or 'garden' in p.name])

    def test_the_garden_sheet(self):
        """The sales plan gets one sheet more, of the ground floor on its plot."""
        with tempfile.TemporaryDirectory() as folder:
            made = salesplan.write(self.terrace, Path(folder), 'house')
            self.assertEqual(made, ['house-sales-plan-ground-floor', 'house-sales-plan-first-floor', 'house-sales-plan-garden'])
            for name in made:
                for ext in ('.pdf', '.png'): self.assertTrue((Path(folder) / (name + ext)).stat().st_size > 5000)
            with Image.open(Path(folder) / 'house-sales-plan-garden.png') as im:
                pixels = im.convert('RGB').getcolors(1 << 24)
            green = sum(n for n, (r, g, b) in pixels if g > r + 6 and g > b + 20)
            self.assertGreater(green, im.size[0] * im.size[1] * .08)
        plain = model.load(ROOT / 'projects/_starter/plan.yaml')
        with tempfile.TemporaryDirectory() as folder: self.assertFalse([n for n in salesplan.write(plain, Path(folder), 'house') if 'garden' in n])


if __name__ == '__main__':
    unittest.main()

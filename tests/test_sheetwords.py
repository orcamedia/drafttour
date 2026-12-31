"""The drawings and lists in another language: which texts are translated, which stay, and with which letters."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import ezdxf
from shapely.geometry import Polygon

from drafttour import cabinetlist, cad, elevations, gardenlist, joinery, languages, model, openinglist, output, roomnames, salesplan, schedule, sheetwords, siteplan

ROOT = Path(__file__).resolve().parents[1]
# Every kind of sheet, and what these examples say themselves
SHOWN = {'examples/garden-house.yaml': {'Box'}, 'examples/wall-finishes.yaml': set(), 'examples/windows-and-doors.yaml': set(), 'examples/door-looks.yaml': {'Showroom', 'SHOWROOM'}, 'examples/window-shapes.yaml': set(), 'examples/roof-windows.yaml': set(), 'examples/joined-kitchen.yaml': set(), 'tests/projects/reef-house/plan.yaml': set()}


def draw(m, out):
    for n, f in enumerate(m.floors): cad.draw(f, out, f'plan{n}')
    schedule.write(m, out, 'rooms'); salesplan.write(m, out, 'sales'); openinglist.write(m, out, 'openings'); schedule.walls(m, out, 'walls')
    if getattr(m, 'outside', None): siteplan.write(m, out, 'site'); gardenlist.write(m, out, 'garden')
    if kitchens := joinery.runs(m):
        cabinetlist.write(m, out, 'cabinets', kitchens); elevations.write(m, out, 'elevations', kitchens)
        if any(v.points for r in kitchens for v in r.views): elevations.write(m, out, 'services', kitchens, points=True)


class SheetWords(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, sheetwords, 'MISSED', None)

    def test_english_is_left_alone(self):
        for text in ('LIFT', 'Opens into Hall, hinged on its left side', 'Sizes in mm.', 'Bedroom 2'): self.assertIs(sheetwords.say(text), text)
        self.assertEqual(sheetwords.families(), ['Arial', 'Helvetica', 'DejaVu Sans'])
        self.assertEqual(sheetwords.lines(['one', 'two'], 5), ['one', 'two'])

    def test_every_text_of_the_sheets(self):
        for name, own in SHOWN.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as folder, sheetwords.use('de'):
                sheetwords.MISSED = set(); draw(model.load(ROOT / name), Path(folder))
                self.assertEqual(sheetwords.MISSED - own, set(), 'without a translation: add them to "sheets" in drafttour/languages')

    def test_how_a_text_is_put_together(self):
        with sheetwords.use('de'):
            for text, said in {'LIFT': 'AUFZUG', 'Bedroom 2': 'Schlafzimmer 2', 'MAIN BEDROOM': 'HAUPTSCHLAFZIMMER', 'Hall – Outside': 'Diele – Außen', 'Room schedule  ·  sheet 2 of 3': 'Raumliste  ·  Blatt 2 von 3',
                               '8.4 × 4.6 m, 1.00 to 1.80 m deep': '8.4 × 4.6 m, 1.00 bis 1.80 m tief', 'Nook': 'Nook', '#c2a37d': '#c2a37d', 'W1': 'W1'}.items():
                with self.subTest(text): self.assertEqual(sheetwords.say(text), said)
            self.assertEqual(sheetwords.say(sheetwords.own('Kitchen')), 'Kitchen')       # the name of a project is nobody's to translate
        with sheetwords.use('ja'): self.assertNotIn('深さ4.6', sheetwords.say('8.4 × 4.6 m, 1.00 to 1.80 m deep'))
        with sheetwords.use('tr'): self.assertEqual(sheetwords._upper('merdiven'), 'MERDİVEN')
        self.assertEqual(sheetwords.say('LIFT'), 'LIFT')

    def test_plants_keep_their_names(self):
        m = model.load(ROOT / 'examples/garden-house.yaml')
        with sheetwords.use('de'): rows = gardenlist.rows(m)['plants']
        self.assertTrue(any(isinstance(r['name'], sheetwords.Own) and isinstance(r['botanical'], sheetwords.Own) for r in rows))

    def test_the_setting_of_a_plan(self):
        raw = model.read_yaml((ROOT / 'examples/plain-kitchen.yaml').read_text(encoding='utf-8')); path = ROOT / 'examples/plain-kitchen.yaml'
        self.assertEqual(model.parse(dict(raw), path).language, 'en')
        self.assertEqual(model.parse(dict(raw, language='pl'), path).language, 'pl')
        for wrong in ('xx', 'German', 5, ['de']):
            with self.assertRaisesRegex(model.PlanError, 'language: there are no drawings in'): model.parse(dict(raw, language=wrong), path)

    def test_a_build_uses_it(self):
        path = ROOT / 'examples/plain-kitchen.yaml'; raw = model.read_yaml(path.read_text(encoding='utf-8')); m = model.parse(dict(raw, language='de'), path)
        words = lambda file: {e.dxf.text for e in ezdxf.readfile(file).paperspace().query('TEXT')}
        with tempfile.TemporaryDirectory() as folder:
            done = output.write(m, path.parent, Path(folder), 'a'); self.assertIn('MASSSTAB', words(Path(folder) / 'a-floor-plan.dxf')); self.assertFalse([w for w in done.warnings if 'no font' in w])
            self.assertIn('Base cabinet', (Path(folder) / 'a-cabinet-list.csv').read_text(encoding='utf-8'))      # a program can read it as before
            with mock.patch.object(sheetwords, '_families', lambda code: None):
                done = output.write(m, path.parent, Path(folder), 'a'); self.assertIn('SCALE', words(Path(folder) / 'a-floor-plan.dxf')); self.assertTrue([w for w in done.warnings if 'no font' in w])

    def test_a_longer_name_stays_in_its_room(self):
        m = model.load(ROOT / 'tests/projects/reef-house/plan.yaml').floors[1]; r = next(r for r in m.rooms if r.name == 'Main bedroom')
        with sheetwords.use('fr'):
            at = roomnames.places(m)[m.rooms.index(r)]
            self.assertTrue(r.U.contains(roomnames.around(r, 1)(*at))); self.assertNotEqual(at, r.pin)
        self.assertEqual(roomnames.places(m)[m.rooms.index(r)], r.pin)

    def test_where_a_note_breaks(self):
        texts = ['Check all sizes on site before building or ordering.'] * 2
        for code in languages.CODES:
            if sheetwords.lacks(code): continue
            with self.subTest(code), sheetwords.use(code):
                note = sheetwords.say(' '.join(texts)); got = sheetwords.lines(texts, 44)
                self.assertGreater(len(got), 1); self.assertLessEqual(max(map(sheetwords._wide, got)), 44)
                self.assertEqual(''.join(got).replace(' ', ''), note.replace(' ', ''))
                if code not in ('ja', 'zh', 'zh-Hant'): self.assertEqual(' '.join(got).split(), note.split())      # never inside a word, which could part a letter from its vowel

    def test_letters_have_their_holes(self):
        if sheetwords.lacks('ja'): self.skipTest('no Japanese font on this computer')
        with sheetwords.use('ja'):
            rings = sheetwords._shape('直', tuple(sheetwords.families())); area = sum(abs(Polygon(r).area) for r in rings if len(r) > 3)
            self.assertLess(area, .5 * 100 * 100)           # the box in the middle of it is not one black spot
            self.assertGreater(len(max(rings, key=len)), 12)


if __name__ == '__main__':
    unittest.main()

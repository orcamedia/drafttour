"""The spreadsheet for people who correct a translation: every text is in it once, and what they write comes back to the right place."""
import json
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import corrections


def fill(path, put, shared=False):
    """Writes {(English, column): text} into the rows, as a person would. shared: with the words in a list of their own, as Excel saves them."""
    with zipfile.ZipFile(path) as z: files = {n: z.read(n).decode('utf-8') for n in z.namelist()}
    words = []
    for name in [n for n in files if 'worksheets' in n]:
        def row(m):
            line = m[0]
            for (english, col), text in put.items():
                if f'<c r="B{m[1]}" s="4" t="inlineStr"><is><t xml:space="preserve">{corrections.escape(english)}</t>' in m[0]:
                    line = re.sub(rf'<c r="{col}{m[1]}" s="(\d)"(?:/>| t="inlineStr">.*?</c>)', lambda c: corrections.cell(f'{col}{m[1]}', text, int(c[1])), line)
            return line
        files[name] = re.sub(r'<row r="(\d+)">.*?</row>', row, files[name])
        if shared: files[name] = re.sub(r't="inlineStr"><is>(.*?)</is>', lambda m: words.append(m[1]) or f't="s"><v>{len(words) - 1}</v>', files[name])
    if shared: files['xl/sharedStrings.xml'] = f'<sst xmlns="{corrections.NS[1:-1]}">' + ''.join(f'<si>{w}</si>' for w in words) + '</sst>'
    with zipfile.ZipFile(path, 'w') as z:
        for n, t in files.items(): z.writestr(n, t)


class Corrections(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup); self.at = Path(folder.name)
        shutil.copytree(corrections.FOLDER, self.at / 'languages'); patch = mock.patch.object(corrections, 'FOLDER', self.at / 'languages'); patch.start(); self.addCleanup(patch.stop)
        self.sheet = self.at / 'dv.xlsx'; self.main, self.studio = corrections.files('dv')

    def said(self): return json.loads(self.main.read_text(encoding='utf-8')), json.loads(self.studio.read_text(encoding='utf-8'))

    def test_every_text_is_there_once(self):
        corrections.make('dv', self.sheet); main, studio = self.said(); want = {(k, v) for part in (*main.values(), studio) for k, v in part.items()}
        got = [(line[6], line[2]) for _, _, line in corrections.read(self.sheet)]
        self.assertEqual(len(got), len(set(got))); self.assertEqual(set(got), want)
        before = self.main.read_bytes(), self.studio.read_bytes()
        self.assertEqual(corrections.take('dv', self.sheet), (0, [], [])); self.assertEqual((self.main.read_bytes(), self.studio.read_bytes()), before)

    def test_what_is_written_comes_back(self):
        for shared in (False, True):
            with self.subTest(shared=shared):
                corrections.make('dv', self.sheet); old = self.said(); hole = next(k for k in old[1] if '{1}' in k and '#' not in k)
                fill(self.sheet, {('Kitchen', 'D'): f'\u200fއާ ބަދިގެ {shared}\u200e', ('Undo', 'D'): 'އަނބުރާ', ('Undo', 'E'): 'shorter', (hole, 'D'): 'nothing', ('Redo', 'D'): '<b>x</b>', ('Projects', 'C'): 'އެހެން'}, shared)
                done, bad, notes = corrections.take('dv', self.sheet); main, studio = self.said()
                self.assertEqual(main['names']['Kitchen'], f'އާ ބަދިގެ {shared}'); self.assertEqual(studio['Undo'], 'އަނބުރާ'); self.assertGreaterEqual(done, 1)
                self.assertEqual((studio[hole], studio['Redo'], studio['Projects']), (old[1][hole], old[1]['Redo'], old[1]['Projects']))
                self.assertTrue(any('places' in b for b in bad)); self.assertTrue(any('signs' in b for b in bad)); self.assertTrue(any('"Now" was changed' in b for b in bad)); self.assertEqual(sum('shorter' in n for n in notes), 1)

    def test_other_files_are_refused(self):
        with self.assertRaises(SystemExit): corrections.files('../dv')
        corrections.make('dv', self.sheet)
        with zipfile.ZipFile(self.sheet) as z: files = {n: z.read(n) for n in z.namelist()}
        with zipfile.ZipFile(self.sheet, 'w') as z:
            for n, t in files.items(): z.writestr(n, t.replace(b'<workbook ', b'<!DOCTYPE a [<!ENTITY b "c">]><workbook '))
        with self.assertRaises(SystemExit): corrections.take('dv', self.sheet)


if __name__ == '__main__': unittest.main()

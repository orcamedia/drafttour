"""The guide for AI agents stays true and short, and the files for each agent only load it."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
read = lambda name: (ROOT / name).read_text(encoding='utf-8')


class Agents(unittest.TestCase):
    def test_one_guide_for_all(self):
        self.assertEqual((read('CLAUDE.md').strip(), read('GEMINI.md').strip()), ('@AGENTS.md', '@./AGENTS.md'))
        self.assertLess(len(read('AGENTS.md').splitlines()), 200, 'an agent reads it at every start, so keep it short')

    def test_what_it_names_is_there(self):
        text = read('AGENTS.md')
        for name in re.findall(r'\]\((?!https?:)([^)#]+)\)', text): self.assertTrue((ROOT / name).exists(), name)
        for name in re.findall(r'\btests\.(test_\w+)', text): self.assertTrue((ROOT / f'tests/{name}.py').exists(), name)
        for name in re.findall(r'`([\w./-]+\.(?:py|js|md|sh)|[\w.-]+/)`', text):
            if name != 'output/': self.assertTrue(any((ROOT / d / name).exists() for d in ('', 'drafttour', 'tests')), name)
        self.assertIn('def test_mirror(', read('tests/editor_browser.py'))
        self.assertIn('class Stairs(', read('tests/test_dxf.py'))

    def test_settings_of_claude(self):
        rules = json.loads(read('.claude/settings.json'))
        for rule in rules['permissions']['deny']:
            place = re.fullmatch(r'Read\(\./(.+?)/(?:\*\*|\*\.html)\)', rule)[1]
            if 'output' not in place: self.assertTrue(list(ROOT.glob(place)), rule)
        self.assertIn('tools/setup.sh', rules['hooks']['SessionStart'][0]['hooks'][0]['command'])


if __name__ == '__main__':
    unittest.main()

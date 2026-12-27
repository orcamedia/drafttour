"""The languages of the tour, the client packet and the 360° tour: every text has a translation, with the same places in it."""
import json
import re
import shutil
import subprocess
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

from drafttour import languages

sys.path.insert(0, str(Path(__file__).parent.parent / 'tools'))
import texts  # noqa: E402

HERE = Path(__file__).parent.parent / 'drafttour'
PLACES = re.compile(r'\{\w+\}')
NOT_TEXT = {'textContent', 'aria-label', 'data-tip', 'title'}


class Page(HTMLParser):
    """The texts of a page, read as viewer/languages.js reads them."""

    def __init__(self, text):
        super().__init__()
        self.found, self.closed = set(), []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        own = dict(attrs)
        shut = tag in ('script', 'style') or own.get('translate') == 'no' or any(self.closed)
        if tag not in ('meta', 'link', 'img', 'input', 'path', 'br'): self.closed.append(shut)
        if not shut: self.found |= {own[a] for a in ('aria-label', 'data-tip', 'title', 'placeholder') if own.get(a)}

    def handle_endtag(self, tag):
        if tag not in ('meta', 'link', 'img', 'input', 'path', 'br') and self.closed: self.closed.pop()

    def handle_data(self, data):
        if not any(self.closed) and re.search('[A-Za-z]{2}', data) and '{{' not in data: self.found.add(data.strip())


def calls(code, names):
    """What stands between the brackets of every call of these functions."""
    for start in re.finditer(r'(?<![\w.$])(?:%s)\(' % '|'.join(map(re.escape, names)), code):
        depth, quote, i = 1, '', start.end()
        while depth:
            c = code[i]
            if quote:
                if c == '\\': i += 1
                elif c == quote: quote = ''
            elif c in '\'"`': quote = c
            else: depth += (c == '(') - (c == ')')
            i += 1
        yield code[start.end():i - 1]


def spoken(*files, names=('tr', 'SPEECH.say', 'SPEECH.label', 'label')):
    found = set()
    for file in files:
        code = (HERE / file).read_text(encoding='utf-8')
        for inside in calls(code, names):
            for text in re.finditer(r"(?<![=$\w(])(?<!=== )(?<!\()'((?:[^'\\]|\\.)*)'|^'((?:[^'\\]|\\.)*)'", inside):
                said = text[1] or text[2] or ''
                if re.search('[A-Za-z]{2}', said) and said not in NOT_TEXT: found.add(said.replace("\\'", "'"))
    return found


def wanted():
    """Every text of each part, from the code."""
    read = lambda file: (HERE / file).read_text(encoding='utf-8')
    web = read('web.py')
    return dict(
        tour=Page(read('viewer/index.html')).found | spoken(*(f'viewer/{f}.js' for f in ('app', 'mobile', 'vr', 'review'))) | spoken('viewer/languages.js', names=('say',)) | spoken('editor/tour.js', names=('tourSays',))
        | set(re.findall(r"says\('([^']+)'", web)) | set(re.findall(r"\['(\{[^']+)'", web)) | set(re.findall(r"'([^']+)'", re.search(r'const SIGNED = (.*)', read('viewer/review.js'))[1])),
        packet=Page(read('packet/index.html')).found - {'null', 'PACKET_DATA'} | spoken('packet/app.js', names=('tr', 'problem', 'SPEECH.label')) - {'message', 'name', 'USD'} | set(re.findall(r"\['([A-Z][a-z ]+)',", re.search(r'const lines=(.*?\]);', read('estimate.js'), re.S)[1])),
        pano=Page(read('render/pano.html')).found | spoken('render/pano.html', names=('tr', 'SPEECH.label')))


class LanguageTests(unittest.TestCase):
    def test_every_text_has_a_translation(self):
        self.assertEqual(languages.CODES, sorted('am ar bn de dv es fa fr gu ha hi id it ja jv kn ko ml mr ms my or pa pl ps pt ru sw ta te th tl tr uk ur vi yo zh zh-Hant si'.split()))
        names = set(languages.read('de')['names'])
        for part, texts in wanted().items():
            for code in languages.CODES:
                with self.subTest(part=part, code=code):
                    said = languages.read(code)[part]
                    self.assertEqual(texts - set(said), set(), 'without a translation: add them to drafttour/languages')
                    self.assertEqual(set(said) - texts - {', '}, set(), 'translated, but the page no longer says it')
        for code in languages.CODES: self.assertEqual(set(languages.read(code)['names']), names, code)
        sheets = set(languages.read('de')['sheets'])        # test_sheetwords.py finds the texts of the drawings that are missing here
        for code in languages.CODES: self.assertEqual(set(languages.read(code)['sheets']), sheets, code)

    def test_the_menu_has_every_language(self):
        table = re.search(r'const NAMES = \{(.*?)\n  \};', (HERE / 'viewer/languages.js').read_text(encoding='utf-8'), re.S)[1]
        self.assertEqual(sorted(re.findall(r"(?:\b|')([a-z]{2}(?:-[A-Z][a-z]+)?)'?: ", table)), sorted(['en', *languages.CODES]))

    def test_translations_keep_the_places(self):
        for code in languages.CODES:
            for part, texts in languages.read(code).items():
                for text, said in texts.items():
                    with self.subTest(code=code, text=text):
                        self.assertTrue(said.strip())
                        self.assertEqual(sorted(PLACES.findall(said)), sorted(PLACES.findall(text)))
                        self.assertNotRegex(said, r'[<>]')                       # a sentence goes into the page as it is

    def test_studio_and_the_editor(self):
        """The places of a text are the same in every language, and no translation is of a text that is gone. A new text may wait for its
        translation, in English: python tools/texts.py missing lists those."""
        now = texts.everything()
        self.assertGreater(len(now), 3500)
        for code in languages.CODES:
            own = json.loads((HERE / f'languages/studio/{code}.json').read_text(encoding='utf-8'))
            self.assertGreater(len(own), 3500, code)
            self.assertEqual([t for t, said in own.items() if sorted(PLACES.findall(t)) != sorted(PLACES.findall(said)) or not said.strip()], [], code)
            self.assertLess(sum(t not in now for t in own), 100, f'{code}: many texts of Studio have changed. Take the old ones out')


if __name__ == '__main__':
    unittest.main()

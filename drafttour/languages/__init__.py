"""The languages of what a client opens. A file for each: the English text, and what it is in that language, in parts, so that a page
carries only its own. English is the text in the code itself. What is missing in a file stays in English."""
import json
import re
from functools import cache
from pathlib import Path

HERE = Path(__file__).parent
VIEWER = HERE.parent / 'viewer'
CODES = sorted(p.stem for p in HERE.glob('*.json'))


@cache
def read(code):
    return json.loads((HERE / f'{code}.json').read_text(encoding='utf-8'))


@cache
def names():
    """[(code, what the language calls itself)] in the order of the menu, English first."""
    table = re.search(r'const NAMES = \{(.*?)\n  \};', (VIEWER / 'languages.js').read_text(encoding='utf-8'), re.S)[1]
    return [(code, name) for code, name in re.findall(r"([a-z]{2}(?:-[A-Z][a-z]+)?)'?: '([^']+)'", table) if code == 'en' or code in CODES]


def words(*parts):
    """The texts of these parts in every language. Names of rooms and floors go with all of them."""
    return {code: {text: said for part in ('names', *parts) for text, said in read(code).get(part, {}).items()} for code in CODES}


def script(*parts):
    """viewer/languages.js with the words in it: the English texts once, and a list of the same length for each language."""
    said = words(*parts)
    texts = list(dict.fromkeys(t for one in said.values() for t in one))
    table = json.dumps(dict(texts=texts, **{code: [one.get(t, '') for t in texts] for code, one in said.items()}), ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    return (VIEWER / 'languages.js').read_text(encoding='utf-8').replace('/* words */{}', table, 1)

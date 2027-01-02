"""The texts that Studio and the editor can show, for the languages in drafttour/languages: python tools/texts.py
Every string of the scripts, the pages and the Python code is taken apart as a browser would: tags away, and a place such as {1} for what is put in."""
import ast
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'drafttour'
SAID = ('title', 'aria-label', 'placeholder', 'data-tip', 'data-name', 'data-head', 'alt', 'label')       # attributes that a person reads or hears
HOLE = '\ue000'                                                                 # stands for what is put into a text
EITHER = re.compile('\ue001(.*?)\ue002', re.S)                                   # one of a few words, such as room or rooms
WORD = r"""(?:'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*"|`[^`$\\]*`)"""
CHOICE = re.compile(rf'\(?[^?]*[^?.]\?(?![?.])\s*({WORD})\s*:\s*(?:\(?[^?:]*\?\s*({WORD})\s*:\s*)?({WORD})\)?\s*', re.S)


def strings(code):
    """[(text, what is before it, what is after it)] of the strings of a script. Strings that are joined with + are one text. What is put between them or
    into a template is HOLE, and the strings in there come by themselves as well."""
    out, n = [], len(code)

    def blank(i):
        while i < n:
            if code[i].isspace(): i += 1
            elif code.startswith('//', i): i = code.find('\n', i) if code.find('\n', i) >= 0 else n
            elif code.startswith('/*', i): i = code.index('*/', i) + 2
            else: return i
        return n

    def string(i):
        """The text of the string that starts here, and where it ends."""
        c = code[i]
        if c != '`':
            j = i + 1
            while code[j] != c: j += 2 if code[j] == '\\' else 1
            return plain(code[i + 1:j]), j + 1
        text, i = '', i + 1
        while code[i] != '`':
            if code[i] == '\\': text += plain(code[i:i + 2]); i += 2
            elif code.startswith('${', i): at, k = len(out), i + 2; i = run(k, '}'); text += put(code[k:i - 1], at)
            else: text += code[i]; i += 1
        return text, i + 1

    def put(what, at):
        """What stands in a text for a piece of code: one of the words that it chooses from, or HOLE."""
        found = CHOICE.fullmatch(what)
        if not found: return HOLE
        del out[at:]
        return '\ue001' + '\ue003'.join(plain(w[1:-1]) for w in found.groups() if w is not None) + '\ue002'

    def pattern(i):
        j, inside = i + 1, False
        while code[j] != '/' or inside:
            if code[j] == '\\': j += 1
            elif code[j] == '[': inside = True
            elif code[j] == ']': inside = False
            j += 1
        return j + 1

    def starts(i):
        """Whether a / here begins a regular expression, and does not divide."""
        k = i - 1
        while k >= 0 and code[k].isspace(): k -= 1
        return k < 0 or code[k] in '(,=:[!&|?{};+-*%~^<>' or bool(re.search(r'\b(return|typeof|case)$', code[max(0, k - 8):k + 1]))

    def part(i):
        """Past one thing that is joined with +: a name, a call, something in brackets."""
        i = blank(i)
        while i < n:
            c = code[i]
            if c in '([{': i = run(i + 1, {'(': ')', '[': ']', '{': '}'}[c])
            elif c in '\'"`': _, i = string(i)
            elif c == '/' and starts(i): i = pattern(i)
            elif c in ')]},;?:+' and not code.startswith('?.', i) and not code.startswith('??', i) or c == '\n' or code.startswith(('===', '!==', '&&', '||', '=>'), i): return i
            else: i += 2 if code.startswith(('?.', '??'), i) else 1
        return i

    def run(i, until):
        """Past the closing bracket, with every text on the way."""
        while i < n:
            i = blank(i)
            if i >= n or code[i] == until: return i + 1
            c = code[i]
            if c in '\'"`':
                start = i; k = i - 1; at = len(out)
                while k >= 0 and code[k].isspace(): k -= 1
                text = HOLE if k > 0 and code[k] == '+' and code[k - 1] not in '+=' else ''
                got, i = string(i); text += got
                while True:
                    k = blank(i)
                    if k >= n or code[k] != '+' or code[k + 1] in '+=': break
                    k = blank(k + 1)
                    if code[k] in '\'"`':
                        got, i = string(k); text += got
                        if blank(i) < n and code[blank(i)] == '.': i = part(i)      # 'word'.repeat(3)
                    else: was, now = len(out), k; i = part(k); text += put(code[now:i], was)
                out.insert(at, (text, code[max(0, start - 60):start], code[i:i + 40]))
            elif c in '([{': i = run(i + 1, {'(': ')', '[': ']', '{': '}'}[c])
            elif c == '/' and starts(i): i = pattern(i)
            else: i += 1
        return i

    run(0, '')
    return out


def plain(text):
    text = re.sub(r'\\u\{?([0-9a-fA-F]{4,5})\}?', lambda m: chr(int(m[1], 16)), text)
    return re.sub(r'\\(.)', lambda m: {'n': '\n', 't': '\t'}.get(m[1], m[1]), text, flags=re.S)


class Page(HTMLParser):
    """The texts of a piece of a page: between two tags, and in the attributes that are read."""
    def __init__(self, piece):
        super().__init__(convert_charrefs=True); self.out, self.off, self.buffer = [], 0, ''
        self.feed(piece); self.close(); self.flush()

    def flush(self):
        if self.buffer and not self.off: self.out.append(self.buffer)
        self.buffer = ''

    def handle_starttag(self, tag, attrs):
        self.flush()
        if tag in ('script', 'style'): self.off += 1
        for k, v in attrs:
            if v and (k in SAID or k == 'value' and tag == 'input' and ('type', 'button') in attrs): self.out.append(v)

    def handle_endtag(self, tag):
        self.flush()
        if tag in ('script', 'style') and self.off: self.off -= 1

    def handle_data(self, data): self.buffer += data


def shown(text):
    """The texts in a string, with {1}, {2} … for what is put in."""
    if found := EITHER.search(text):
        for word in found[1].split('\ue003'): yield from shown(text[:found.start()] + word + text[found.end():])
        return
    for t in Page(text).out if '<' in text else [html.unescape(text)]:
        t = re.sub(r'\s+', ' ', t).strip()
        if not re.search(r'[^\W\d_]{2}', t.replace(HOLE, ' ')): continue
        for bit in re.split(r' +· +|^· +| +·$', t):                               # the parts of a line are said one by one
            bit = re.sub(HOLE + r'(\s*' + HOLE + ')+', HOLE, bit.strip()); k = iter(range(1, 99))
            bit = re.sub(HOLE, lambda m: '{%d}' % next(k), bit)
            bit = re.sub(r'^\. (?=[A-Z])', '', bit)            # it goes on after another sentence
            if re.search(r'[^\W\d_]{2}', re.sub(r'\{\d+\}', ' ', bit)) and not OWN.search(bit): yield bit


CODE = re.compile(r'^[a-z][a-z0-9]*([-_:.][A-Za-z0-9]+)*$|^[a-z]+[A-Z]\w*$|^[#.\[>*:]|^data:|^(M|matrix|translate|rgb|hsl|url|calc|var)\b.*[\d(]|^[\w-]+/[\w.+-]+$|^https?:|=>|[;{}]\s*$|^--|^\$')


# What is left of the program's own language once a text is taken apart: names of parts, attributes, addresses, commands
OWN = re.compile(r"""^[-_#./@^]|^[-\w.]*[-_]\{|^[-\w]+:\{\d\}$|^\{\d\}[-_A-Za-z.]*$|="|^<|^\w+\(\{|^\S+\.(json|glb|svg|webp|html)$|^\w+/\{|^[a-z]+(\.[a-z]+)+|^[a-z]{1,3}-?\{|^[a-z]+_\w+: |^WF\{|^s-|^VEC\d|charset|^const |^python |^script,|^text/|^M\{|^image/|^\S*\d\S*$|^--|^[a-z]+$|^KHR_|^Key[A-Z]$|^cab[A-Z]|^unit:|^ouSpill|^AbortError|^Object\.|\(\?:|\||^title,|^Translate the following home brief|^POST$|^SELECT$|^HTML\w+$|^SCALAR$|^YXZ$|^\(prefers-|^\d+px |^items-$|^services-$|^area,rooms$|^[a-z]+: \{\d\}$|^\{\d\} floors: |^state bad$|^\{?\{\w+\}?\}?$|^use strict$|^n c mean|^zero one two|^open workspace work space""")


def visible(text, before, after):
    """Whether a string of a script is for people, and not a name of the program's own."""
    if not re.search(r'[^\W\d_]{2}', text): return False
    if re.search(r'(===|!==|\bcase|\bgetElementById\(|\$\(|querySelector(All)?\(|closest\(|matches\(|(add|remove)EventListener\(|createElement(NS)?\(|\[|includes\(|getContext\(|getAttribute\(|hasAttribute\(|removeAttribute\(|toggle\(|fetch\(|setAttribute\(|class(List|Name)\S*\(?=?|\.(id|type|style|href|cursor|dataset\.\w+|role|kind|mode)\s*=)\s*$', before) and not re.search(r'[A-Za-z] [a-z]|^[A-Z][a-z]', text) and '<' not in text: return False
    if re.match(r'\s*(===|!==|\]|:(?!:))', after) and ' ' not in text: return False
    return not CODE.search(text) or '<' in text


def scripts():
    for f in sorted((ROOT / 'editor').glob('*.js')):
        for text, before, after in strings(f.read_text(encoding='utf-8')):
            if visible(text, before, after):
                for t in shown(text): yield f.name, t


def pages():
    for name in ('index', 'home', 'library', 'login'):
        page = (ROOT / f'editor/{name}.html').read_text(encoding='utf-8')
        for t in shown(re.sub(r'<style.*?</style>', '', page, flags=re.S)): yield f'{name}.html', t
        for script in re.findall(r'<script>(.*?)</script>', page, re.S):
            for text, before, after in strings(script):
                if visible(text, before, after):
                    for t in shown(text): yield f'{name}.html', t


def messages():
    """What Python says when something is wrong, and what it warns of: Studio shows it as it is."""
    def put(e):
        if isinstance(e, ast.Constant): return [re.sub(r'\{\w*\}', HOLE, e.value)] if isinstance(e.value, str) else [HOLE]
        if isinstance(e, ast.JoinedStr):
            out = ['']
            for v in e.values: out = [a + b for a in out for b in (put(v.value) if isinstance(v, ast.FormattedValue) and isinstance(v.value, ast.IfExp) else put(v) if isinstance(v, ast.Constant) else [HOLE])]
            return out
        if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add): return [a + b for a in put(e.left) for b in put(e.right)]
        if isinstance(e, ast.IfExp): return put(e.body) + put(e.orelse)
        return [HOLE]
    for f in sorted(ROOT.glob('*.py')):
        if f.stem in QUIET: continue
        tree = ast.parse(f.read_text(encoding='utf-8'))
        if f.stem in ALL:
            inside = {id(v) for q in ast.walk(tree) if isinstance(q, ast.JoinedStr) for v in ast.walk(q) if v is not q} | {id(q.body[0].value) for q in ast.walk(tree) if isinstance(q, (ast.Module, ast.FunctionDef, ast.ClassDef)) and q.body and isinstance(q.body[0], ast.Expr)}
            for node in ast.walk(tree):
                if isinstance(node, (ast.Constant, ast.JoinedStr)) and id(node) not in inside:
                    for text in put(node):
                        if re.match(r'[A-Z\ue000][^=<>#]*$', text) and re.search(r'[a-z]{3}', text): yield from ((f.name, t) for t in shown(text))
        for node in ast.walk(tree):
            call = node.exc if isinstance(node, ast.Raise) else node if isinstance(node, ast.Call) and getattr(node.func, 'attr', getattr(node.func, 'id', '')) in ('append', 'warn', 'say', 'tell', 'refuse', 'wrong', 'fail') else None
            for e in getattr(call, 'args', [])[:1]:
                for text in put(e):
                    if re.search(r'[A-Za-z]{2} [a-z]', text) and (f.stem not in RAW or re.match(r'room "|plot: |The |This |There ', text)): yield from ((f.name, t) for t in shown(text))


ALL = {'layoutcheck', 'check', 'guidelines'}                                                  # what these find is shown in Studio, wherever it stands in them
QUIET = {'packs', 'cli', 'sheetwords'}                                 # say nothing in Studio, or in words of their own
RAW = {'model', 'levels', 'pricing', 'ceilings', 'cabinets', 'parametric', 'openings', 'wall_finishes', 'railings', 'pools', 'outside', 'lights', 'walllights', 'curtains', 'curves', 'stairs', 'lifts'}    # speak of the keys in plan.yaml, which are English


# What the assistant and the plan maker understand by themselves is English, so their examples stay English
COMMANDS = {'12 × 9 m, three bedrooms, two bathrooms and an open kitchen', '12 × 9 m, 3 bedrooms, 2 bathrooms, open kitchen', '90 m², 2 bedrooms, study, separate kitchen',
            'Use Japandi, paint the walls sage and make it brighter', 'Use Coastal and oak floors', 'Sunset lighting and softer shadows', 'Cream walls and navy upholstery', 'Use Ollama',
            'sage green', 'navy blue', 'sky blue', '{1} as', '{1} and', 'more cozy', 'more cosy', 'oak wood', 'Ollama'}
# Words that the code makes out of its own keys, so that they stand nowhere as they are shown
ALSO = ('Morning', 'Noon', 'Sunset', 'Overcast', 'Elevation', 'Sunlight', 'Warmth', 'Exposure', 'Spa', 'Tile', 'Lounge', 'Dining', 'Study', 'Downlight', 'Pendant', 'Track', 'Cove', 'Monitor', 'Laptop', 'Chrome', 'Panes', 'Pattern', 'End', 'From', 'Arrow',
        'One', 'Two', 'Arched', 'Washbasin', '{1} model', '{1} wall', '{1} door', '{1} window', '{1} problem', '{1} problems', '{1} thing could be better', '{1} things could be better',
        '{1} desk in {2} without a window in sight within {3} m', '{1} desks in {2} without a window in sight within {3} m',
        'Pictures {1}', 'Tour check {1}', 'Realistic light {1}', 'Install Blender first.', 'Download {1}', 'Open {1}', '{1}: drag it', 'Set aside: {1}', 'Bring back: {1}', 'Problem {1}: {2}', 'Could be better {1}: {2}',
        '{1} column', '{1} columns', '{1} surround', '{1} surrounds', '{1} finish', '{1} finishes', '{1} part at its own level', '{1} parts at their own level', '{1}: its floor lies {2} lower', '{1}: its floor lies {2} higher',
        '{1} is editing this project', '{1} took over editing', '{1}: Export it as GLB, glTF, FBX or OBJ first.', '{1}: read as centimetres.', 'Saving…', 'Units together {1}', '{1} in {2}', '{1} as it comes', '{1} × {2}',
        'Carpet', 'Label', 'Material', 'Existing', 'Replace', 'Tour', 'My own design', '{1}: this is not a glTF 2 binary file', 'Steps: drag a box where they go',
        '{1}: drag it. The dot is the middle of its front', 'Pool: the water is too shallow for a bench on that side',
        'To read a DWG, install the free ODA File Converter (opendesign.com) or LibreDWG and try again. You can also save the DWG as DXF in any CAD program.',
        'Changed: {1}', 'New: {1}', 'Removed: {1}', '{1}: ceiling {2}', '{1}: open to the floor above',
        *(f'{c} {k}' for c in ('Black', 'Dark grey', 'Grey', 'Light grey', 'Red', 'Orange', 'Yellow', 'Green', 'Blue', 'Purple', 'White') for k in ('filled', 'lettering', 'lines {1}')))


def names():
    """Names in the data that the editor takes with it: the furniture of the library, finishes, kinds of things."""
    sys.path.insert(0, str(ROOT.parent))
    import tempfile
    from drafttour import editor, model, models
    for name, piece in models.LIBRARY.items():
        yield 'names', piece.get('name') or name[0].upper() + name[1:].replace('_', ' ')
        yield from (('names', piece[k]) for k in ('group', 'style') if piece.get(k))
    from drafttour.symbols import SYMBOLS
    yield from (('names', k[0].upper() + k[1:].replace('_', ' ')) for k in SYMBOLS)
    yield from (('names', t) for t in ALSO)
    with tempfile.TemporaryDirectory() as folder:
        page = Path(folder) / 'editor.html'; editor.write(model.load(ROOT.parent / 'examples/plain-kitchen.yaml'), page)
        text = page.read_text(encoding='utf-8'); data = json.loads(re.search(r'const DATA=(\{.*?),"library":', text, re.S)[1] + '}')
    def walk(v):
        if isinstance(v, dict):
            for k, w in v.items():
                if k not in ('raw', 'source', 'models', 'catalog', 'symbols', 'shapes', 'tour', 'viewer', 'custom', 'brand', 'firm', 'languages', 'speech', 'name' if v is data else ''): yield from walk(w)
        elif isinstance(v, list):
            for w in v: yield from walk(w)
        elif isinstance(v, str) and (v[:1].isupper() or ' ' in v) and len(v) < 90 and not CODE.search(v): yield v
    for v in walk(data): yield from (('names', t) for t in shown(v) if not re.search(r'\([A-Z][a-z]+ [a-z-]+\)', t))        # plants keep their names


def everything():
    """{text: the files it is in}"""
    out = {}
    for f, t in (*pages(), *scripts(), *messages(), *names()):
        if t not in COMMANDS: out.setdefault(t, set()).add(f)
    return out


def missing(code, texts):
    """The texts of Studio and the editor that this language does not have yet. They are shown in English."""
    from drafttour import languages
    said = languages.studio(code)
    have = lambda t: said.get(t) or said.get(t[0].swapcase() + t[1:])
    apart = lambda t: re.split(r'(?<=[.!?]) (?=[A-Z])', re.sub(r'\{\d\}', '{}', t))          # speech.js says a text by its sentences too
    plain = {re.sub(r'\{\d\}', '{}', t) for t in said}
    return [t for t in texts if not have(t) and not all(q in plain for q in apart(t))]


if __name__ == '__main__':
    all_ = everything()
    if sys.argv[1:] == ['missing']:
        from drafttour import languages
        gone = {code: missing(code, all_) for code in languages.CODES}
        for t in all_:
            lack = [c for c in gone if t in gone[c]]
            if lack: print(t, '·', 'every language' if len(lack) == len(gone) else ' '.join(lack))
        sys.exit()
    for t in all_: print(','.join(sorted(all_[t])) + '\t' + t)
    print(len(all_), 'texts', file=sys.stderr)

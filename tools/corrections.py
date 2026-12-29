"""A spreadsheet in which somebody who speaks a language corrects its translation, and the way back:
python tools/corrections.py make dv dhivehi.xlsx      writes it
python tools/corrections.py take dv dhivehi.xlsx      puts what was corrected into drafttour/languages, and says what it could not use
"""
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / 'drafttour' / 'languages'
RIGHT = {'ar', 'dv', 'fa', 'ps', 'ur'}
FONT = {'dv': 'Faruma'}
HEAD = ['No.', 'English', 'Now', 'Better', 'Your note', 'Where it is shown', 'Key']
WIDTH = [6, 46, 46, 46, 28, 30, 10]
FIRST, EDITOR, TOOLS, MESSAGES, DRAWINGS, PIECES = TABS = '1 Start here', '2 Editor', '3 Tools', '4 Messages', '5 Drawings', '6 Furniture'
PARTS = {'names': 'Name of a room', 'tour': 'Web tour', 'pano': '360° tour', 'packet': 'Page for clients', 'sheets': 'Drawings and lists'}
PLACES = {'home.html': 'Projects page of Studio', 'index.html': 'Editor', 'library.html': 'Furniture library', 'names': 'Furniture, finishes and choices'}
HIDDEN = re.compile('[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]')      # marks that nobody sees, which a keyboard or a program may add
HOLES = re.compile(r'\{\w+\}')
NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
LINK = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
MOST = 60_000_000


def files(code):
    if not re.fullmatch(r'[A-Za-z-]{2,8}', code) or not (FOLDER / f'{code}.json').is_file(): raise SystemExit(f'There is no language "{code}" in drafttour/languages')
    return FOLDER / f'{code}.json', FOLDER / 'studio' / f'{code}.json'


def rows(code):
    """{tab: [(English, now, where, key)]}. A text that several parts have in the same words is there once."""
    import texts
    main, studio = (json.loads(f.read_text(encoding='utf-8')) for f in files(code)); out = {t: [] for t in TABS}; seen = set()
    source = '\n'.join(f.read_text(encoding='utf-8') for f in (ROOT / 'drafttour').glob('*.py')).lower(); found = texts.everything()
    def add(tab, key, now, where):
        if (key, now) in seen: return
        seen.add((key, now)); text, _, sense = key.partition('#') if re.search(r'\w#[a-z]+$', key) else (key, '', '')
        out[tab].append((text, now, where + (f'. Meant as: {sense}' if sense else ''), key))
    for part in ('names', 'tour', 'pano', 'packet'):
        for key, now in main[part].items(): add(FIRST, key, now, PARTS[part])
    for key, now in main['sheets'].items():
        drawn = '{' in key or key.lower() in source or any(bit.lower() in source for bit in re.split(r', |\. ', key) if len(bit) > 12)
        add(DRAWINGS if drawn else PIECES, key, now, PARTS['sheets'] if drawn else 'Name of a piece of furniture')
    order = ['home.html', 'index.html', 'library.html', 'names']; kept = []
    for key, now in studio.items():
        f = sorted(found.get(key) or found.get(key.split('#')[0]) or {'names'}, key=lambda f: (f not in order, f))[0]
        kept.append(((order.index(f) if f in order else 9, f), f, key, now))
    for _, f, key, now in sorted(kept, key=lambda k: k[0]):
        tab = {'home.html': FIRST, 'index.html': EDITOR, 'library.html': EDITOR, 'names': PIECES}.get(f, MESSAGES if f.endswith('.py') else TOOLS)
        add(tab, key, now, PLACES.get(f) or ('Message: ' if f.endswith('.py') else 'Editor: ') + re.sub(r'\.\w+$', '', f))
    return out


def cell(at, text, style):
    return f'<c r="{at}" s="{style}"' + (f' t="inlineStr"><is><t xml:space="preserve">{escape(text)}</t></is></c>' if isinstance(text, str) and text else f'><v>{text}</v></c>' if isinstance(text, int) else '/>')


def make(code, out):
    tabs = rows(code); font = FONT.get(code, 'Arial'); name = json.loads(files(code)[0].read_text(encoding='utf-8'))['names'].get('Kitchen', '')
    sheets = []
    guide = [('DraftTour: corrections', 1), ('', 0), ('Thank you for reading this translation. It was made by a computer and nobody who speaks the language has read it yet.', 2), ('', 0),
             ('How to fill it in', 1), ('Read "English" and "Now" in each row. When it is right, leave the row as it is.', 2), ('When it is wrong or sounds odd, write the better words in the yellow column "Better".', 2),
             ('In "Your note" you can say why, or ask something. Please change nothing in the other columns.', 2), ('', 0), ('Where to start', 1),
             (f'The tabs go from what people see most to what they see least: {sum(map(len, tabs.values())):,} texts in all, {len(tabs[FIRST]):,} of them on the first tab. The first tab alone helps a lot. Stop wherever you like and send it back.', 2), ('', 0), ('Please keep', 1),
             ('{1}, {n} or {room}: the program puts a number or a name there. Keep it, and put it where it belongs in your sentence.', 2), ('mm, YAML, DXF, PDF, Studio, DraftTour and names of furniture sets such as Onyx, Orbit and Lagoon.', 2),
             ('Short words for buttons: there is little room.', 2), ('The same word for the same thing everywhere. When you change a word that comes back often, one note is enough and we change the rest.', 2), ('', 0), ('An example', 1)]
    body = [f'<row r="{i}">{cell(f"A{i}", t, s)}</row>' for i, (t, s) in enumerate(guide, 1)]; i = len(guide) + 1
    body += [f'<row r="{i}">' + ''.join(cell('ABCD'[k] + str(i), t, 3) for k, t in enumerate(('English', 'Now', 'Better', 'Your note'))) + '</row>',
             f'<row r="{i + 1}">' + ''.join(cell('ABCD'[k] + str(i + 1), t, s) for k, (t, s) in enumerate((('Kitchen', 4), (name, 5), ('(your better word)', 6), ('This is the word people use at home', 6)))) + '</row>']
    sheets.append(('Read me', '<sheetViews><sheetView showGridLines="0" workbookViewId="0"/></sheetViews><cols><col min="1" max="1" width="92" customWidth="1"/><col min="2" max="3" width="30" customWidth="1"/><col min="4" max="4" width="38" customWidth="1"/></cols><sheetData>' + ''.join(body) + '</sheetData>'))
    n = 0
    for tab, lines in tabs.items():
        body = ['<row r="1" ht="24" customHeight="1">' + ''.join(cell('ABCDEFG'[k] + '1', t, 3) for k, t in enumerate(HEAD)) + '</row>']
        for i, (text, now, where, key) in enumerate(lines, 2):
            n += 1; body.append(f'<row r="{i}">' + ''.join(cell('ABCDEFG'[k] + str(i), t, s) for k, (t, s) in enumerate(((n, 7), (text, 4), (now, 5), ('', 8), ('', 6), (where, 7), (key, 7)))) + '</row>')
        cols = ''.join(f'<col min="{k}" max="{k}" width="{w}" customWidth="1"' + (' hidden="1"' if k == 7 else '') + '/>' for k, w in enumerate(WIDTH, 1))
        sheets.append((tab, f'<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>{cols}</cols><sheetData>{"".join(body)}</sheetData><autoFilter ref="A1:F{len(lines) + 1}"/>'
                            '<pageSetup orientation="landscape" paperSize="9" fitToHeight="0"/>'))
    side = '<alignment vertical="top" wrapText="1"/>'; there = '<alignment vertical="top" wrapText="1"' + (' horizontal="right" indent="1" readingOrder="2"' if code in RIGHT else '') + '/>'
    xf = lambda font, fill, line, how: f'<xf numFmtId="0" fontId="{font}" fillId="{fill}" borderId="{line}" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">{how}</xf>'
    styles = ('<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="5"><font><sz val="11"/><name val="Arial"/></font><font><b/><sz val="14"/><name val="Arial"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Arial"/></font>'
              f'<font><sz val="13"/><name val="{font}"/></font><font><sz val="10"/><color rgb="FF6B6B6B"/><name val="Arial"/></font></fonts>'
              '<fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF1D1B18"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFFFF6C9"/></patternFill></fill></fills>'
              '<borders count="2"><border/><border><left/><right/><top/><bottom style="thin"><color rgb="FFD9D6CF"/></bottom></border></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="9">'
              + xf(0, 0, 0, side) + xf(1, 0, 0, side) + xf(0, 0, 0, side) + xf(2, 2, 0, '<alignment vertical="center"/>') + xf(0, 0, 1, side) + xf(3, 0, 1, there) + xf(0, 3, 1, side) + xf(4, 0, 1, side) + xf(3, 3, 1, there) + '</cellXfs></styleSheet>')
    top = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'; rel = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'; kind = 'application/vnd.openxmlformats-officedocument.spreadsheetml.'
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', top + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                   f'<Override PartName="/xl/workbook.xml" ContentType="{kind}sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="{kind}styles+xml"/>' + ''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{kind}worksheet+xml"/>' for i in range(1, len(sheets) + 1)) + '</Types>')
        z.writestr('_rels/.rels', top + f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        names = ''.join(f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">\'{t}\'!$A$1:$F${len(tabs[t]) + 1}</definedName>' for i, t in enumerate(TABS, 1))
        z.writestr('xl/workbook.xml', top + f'<workbook xmlns="{NS[1:-1]}" xmlns:r="{rel}"><sheets>' + ''.join(f'<sheet name="{t}" sheetId="{i}" r:id="rId{i}"/>' for i, (t, _) in enumerate(sheets, 1)) + f'</sheets><definedNames>{names}</definedNames></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels', top + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + ''.join(f'<Relationship Id="rId{i}" Type="{rel}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1))
                   + f'<Relationship Id="rId{len(sheets) + 1}" Type="{rel}/styles" Target="styles.xml"/></Relationships>')
        z.writestr('xl/styles.xml', top + styles)
        for i, (_, inner) in enumerate(sheets, 1): z.writestr(f'xl/worksheets/sheet{i}.xml', top + f'<worksheet xmlns="{NS[1:-1]}"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>{inner}</worksheet>')
    return {t: len(v) for t, v in tabs.items()}


def read(path):
    """[(tab, row number, the seven cells)] of a spreadsheet as Excel, Numbers or Google Sheets saves it."""
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > MOST: raise SystemExit('This file is too large to be one of our sheets')
        def tree(name):
            raw = z.read(name)
            if b'<!DOCTYPE' in raw or b'<!ENTITY' in raw: raise SystemExit('This file is not a plain spreadsheet')
            return ElementTree.fromstring(raw)
        words = lambda e: ''.join(t.text or '' for t in e.iter(NS + 't') if t is not None)
        shared = [words(s) for s in tree('xl/sharedStrings.xml')] if 'xl/sharedStrings.xml' in z.namelist() else []
        links = {r.get('Id'): r.get('Target') for r in tree('xl/_rels/workbook.xml.rels')}; out = []
        for s in tree('xl/workbook.xml').iter(NS + 'sheet'):
            to = links[s.get(LINK)].lstrip('/'); got = []
            for row in tree(to if to.startswith('xl/') else 'xl/' + to).iter(NS + 'row'):
                line = {}
                for c in row.iter(NS + 'c'):
                    v = c.find(NS + 'v'); kind = c.get('t'); col = re.match('[A-Z]+', c.get('r'))[0]
                    line[col] = words(c) if kind == 'inlineStr' else shared[int(v.text)] if kind == 's' and v is not None else (v.text or '') if v is not None else ''
                got.append((int(row.get('r')), [line.get(k, '') for k in 'ABCDEFG']))
            if got and got[0][1][1] == HEAD[1] and got[0][1][6] == HEAD[6]: out += [(s.get('name'), n, line) for n, line in got[1:]]
    if not out: raise SystemExit('None of our tabs are in this file')
    return out


def take(code, path):
    """(how many texts changed, [what could not be used], [notes])"""
    where = files(code); raw = [f.read_text(encoding='utf-8') for f in where]; main, studio = map(json.loads, raw); parts = [*main.values(), studio]; done, bad, notes = 0, [], []
    for tab, n, (_, english, now, better, note, _, key) in read(path):
        at = f'{tab}, row {n}: '; better = HIDDEN.sub('', better).replace('\u00a0', ' ').strip()
        if note.strip(): notes.append(f'{at}{english} · {note.strip()}')
        have = [p for p in parts if p.get(key) == now]
        if not have:
            if key and (better or not any(key in p for p in parts)): bad.append(f'{at}{english} · its translation has changed since, so this was not used: {better}')
            elif key: bad.append(f'{at}{english} · the column "Now" was changed. Was this meant as the better one? {now}')
        elif better and better != now:
            if Counter(HOLES.findall(better)) != Counter(HOLES.findall(key)): bad.append(f'{at}{english} · the places {" ".join(HOLES.findall(key)) or "(none)"} are not the same in: {better}')
            elif re.search(r'[<>\x00-\x08\x0b-\x1f]', better) and not re.search('[<>]', key): bad.append(f'{at}{english} · has signs that do not belong in a text: {better!r}')
            else:
                for p in have: p[key] = better
                done += 1
    for f, before, data in zip(where, raw, (main, studio)):
        step = re.search(r'\n( +)"', before); f.write_text(json.dumps(data, ensure_ascii=False, indent=len(step[1]) if step else 0) + ('\n' if before.endswith('\n') else ''), encoding='utf-8', newline='\n')
    return done, bad, notes


if __name__ == '__main__':
    if len(sys.argv) != 4 or sys.argv[1] not in ('make', 'take'): raise SystemExit(__doc__)
    sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
    if sys.argv[1] == 'make': print('\n'.join(f'{t}: {n}' for t, n in make(sys.argv[2], sys.argv[3]).items()))
    else:
        done, bad, notes = take(sys.argv[2], sys.argv[3]); print(done, 'texts corrected')
        for head, lines in (('Not used:', bad), ('Notes:', notes)):
            if lines: print(head, *lines, sep='\n  ')

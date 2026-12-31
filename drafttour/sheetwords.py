"""The language of the drawings and lists. A plan can say `language: de`, and every sheet then says its own words in German, while what
the plan itself says stays as it is, but for usual names of rooms and floors. In English nothing here does anything.

All text of a sheet goes through say(): a text the language file knows, one with places in it such as "sheet {n} of {pages}", or several
of them with dots or commas between. drafttour/languages has the words, under "names" and "sheets"."""
import re
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache
from pathlib import Path

from . import brand, languages

NOW = ContextVar('language', default='en')
MISSED = None                                              # a set, for a test: the texts that have no translation
RIGHT = {'ar', 'dv', 'fa', 'ps', 'ur'}                     # written from right to left
STOP = {'zh': '。', 'zh-Hant': '。', 'ja': '。', 'hi': '।', 'bn': '।', 'or': '।', 'pa': '।', 'ur': '۔', 'ps': '.', 'my': '။', 'am': '።', 'th': ''}
COMMA = dict.fromkeys(RIGHT, '، ') | {'zh': '，', 'zh-Hant': '，', 'ja': '、'}
PLAIN = ['Arial', 'Helvetica', 'DejaVu Sans']              # what English sheets are written in
# Fonts that a Mac, Windows or Linux has for a script, best first. Those with Latin letters and numbers too come before the others
FONTS = dict(ar=['Arial', 'Segoe UI', 'Noto Sans Arabic', 'DejaVu Sans'], dv=['Noto Sans Thaana', 'MV Boli', 'FreeSerif'],
             am=['Kefa III', 'Kefa', 'Ebrima', 'Nyala', 'Noto Sans Ethiopic', 'Noto Serif Ethiopic', 'Abyssinica SIL', 'Arial Unicode MS'],
             hi=['Kohinoor Devanagari', 'Nirmala UI', 'Nirmala Text', 'Mangal', 'Noto Sans Devanagari', 'Devanagari MT', 'Lohit Devanagari', 'Arial Unicode MS'],
             bn=['Kohinoor Bangla', 'Nirmala UI', 'Nirmala Text', 'Vrinda', 'Noto Sans Bengali', 'Bangla MN', 'Lohit Bengali', 'Arial Unicode MS'],
             pa=['Gurmukhi MN', 'Mukta Mahee', 'Nirmala UI', 'Nirmala Text', 'Raavi', 'Noto Sans Gurmukhi', 'Lohit Gurmukhi', 'Arial Unicode MS'],
             gu=['Kohinoor Gujarati', 'Gujarati MT', 'Nirmala UI', 'Nirmala Text', 'Shruti', 'Noto Sans Gujarati', 'Lohit Gujarati', 'Arial Unicode MS'],
             ta=['Tamil Sangam MN', 'Tamil MN', 'Nirmala UI', 'Nirmala Text', 'Latha', 'Noto Sans Tamil', 'Lohit Tamil', 'Arial Unicode MS'],
             te=['Kohinoor Telugu', 'Telugu MN', 'Nirmala UI', 'Nirmala Text', 'Gautami', 'Noto Sans Telugu', 'Lohit Telugu', 'Arial Unicode MS'],
             kn=['Noto Sans Kannada', 'Kannada MN', 'Nirmala UI', 'Nirmala Text', 'Tunga', 'Lohit Kannada', 'Arial Unicode MS'],
             ml=['Malayalam MN', 'Malayalam Sangam MN', 'Nirmala UI', 'Nirmala Text', 'Kartika', 'Noto Sans Malayalam', 'Lohit Malayalam', 'Arial Unicode MS'],
             si=['Sinhala MN', 'Sinhala Sangam MN', 'Nirmala UI', 'Nirmala Text', 'Iskoola Pota', 'Noto Sans Sinhala'],
             my=['Noto Sans Myanmar', 'Myanmar MN', 'Myanmar Sangam MN', 'Myanmar Text', 'Padauk'],
             th=['Thonburi', 'Leelawadee UI', 'Tahoma', 'Noto Sans Thai', 'Ayuthaya', 'Arial Unicode MS'],
             zh=['PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', 'SimHei', 'Noto Sans CJK SC', 'Noto Sans SC', 'Arial Unicode MS', 'WenQuanYi Micro Hei'],
             ja=['Hiragino Sans', 'Yu Gothic', 'Meiryo', 'MS Gothic', 'Noto Sans CJK JP', 'Noto Sans JP', 'Arial Unicode MS'],
             ko=['Apple SD Gothic Neo', 'Malgun Gothic', 'Noto Sans CJK KR', 'Noto Sans KR', 'AppleGothic', 'Arial Unicode MS'])
FONTS |= {'fa': FONTS['ar'], 'ps': FONTS['ar'], 'ur': FONTS['ar'], 'mr': FONTS['hi'], 'or': ['Noto Sans Oriya', 'Oriya MN', 'Oriya Sangam MN', 'Nirmala UI', 'Nirmala Text', 'Lohit Odia'],
          'zh-Hant': ['PingFang TC', 'Heiti TC', 'Microsoft JhengHei', 'Noto Sans CJK TC', 'Noto Sans TC', 'Arial Unicode MS', 'PingFang SC']}
# The font that a CAD program on Windows opens the DXF with. Arial has every other language, or Windows finds the letters for it
CAD = {'zh': 'msyh.ttc', 'zh-Hant': 'msjh.ttc', 'ja': 'YuGothR.ttc', 'ko': 'malgun.ttf', 'th': 'LeelawUI.ttf', 'dv': 'mvboli.ttf', 'am': 'ebrima.ttf', 'my': 'mmrtext.ttf',
       **dict.fromkeys(('hi', 'mr', 'bn', 'pa', 'gu', 'or', 'ta', 'te', 'kn', 'ml', 'si'), 'Nirmala.ttf')}


@contextmanager
def use(code):
    """The sheets that are written meanwhile are in this language."""
    was = NOW.set(code if code in languages.CODES else 'en')
    try: yield
    finally: NOW.reset(was)


@cache
def _small(code):
    return {t.lower(): s for t, s in languages.read(code).get('sheets', {}).items() if s and '{' not in t}


def foreign():
    return NOW.get() != 'en'


WORDS = {'room', 'floor', 'color', 'depth'}                 # places that take words. The others take a number
NUMBER = r'([-+−~]?\d[\d.,]*)'


def _upper(text):
    return (text.replace('i', 'İ') if NOW.get() == 'tr' else text).upper()


@cache
def _known(code):
    """(texts, the same without regard to capitals, names likewise, [(pattern, places, translation)])"""
    said = languages.read(code); sheets = {t: s for t, s in said.get('sheets', {}).items() if s}
    made, small = [], {}
    for text, there in sorted(sheets.items(), key=lambda q: -len(re.sub(r'\{\w+\}', '', q[0]))):
        keys = re.findall(r'\{(\w+)\}', text); bits = re.split(r'\{\w+\}', text)
        if keys: made.append((re.compile(re.escape(bits[0]) + ''.join(('([^,×]+?)' if k in WORDS else NUMBER) + re.escape(b) for k, b in zip(keys, bits[1:])), re.S), keys, there))
    for text in sorted(sheets): small.setdefault(text.lower(), sheets[text])      # Leaves of a door come before leaves on a wallpaper
    return sheets, small, {t.lower(): s for t, s in said.get('names', {}).items() if s}, made


def foreign():
    return NOW.get() != 'en'


class Own(str):
    """What the plan says itself, such as its name or a note: nobody's to translate."""


def own(text):
    return Own(text) if foreign() and isinstance(text, str) else text


def name(text):
    """A room or a floor in the language, or None. Bedroom 2 is known when Bedroom is."""
    names = _known(NOW.get())[2]; plain, end = re.fullmatch(r'(.*?)(\s+(?:\d+|[A-Z]))?', text, re.S).groups()
    there = names.get(text.lower()) or (names[plain.lower()] + (end or '') if names.get(plain.lower()) else None)
    return there and (_upper(there) if text.isupper() else there)


def say(text):
    """A text of a sheet in its language."""
    if not foreign() or not isinstance(text, str) or isinstance(text, Own) or not re.search(r'[A-Za-z]', text): return text
    sheets, small, _, made = _known(NOW.get())
    if text in sheets: return sheets[text]
    if there := small.get(text.lower()): return _upper(there) if text.isupper() else there
    if there := name(text): return there
    for between in ('  ·  ', ' · ', ' – '):
        if between in text: return between.join(map(say, text.split(between)))
    if found := re.fullmatch(r'(.*\S)( ×\d+)', text): return say(found[1]) + found[2]
    if found := re.fullmatch(r'\((.*)\)', text): return f'({say(found[1])})'
    for pattern, keys, there in made:
        if found := pattern.fullmatch(text):
            put = dict(zip(keys, map(say, found.groups())))
            return re.sub(r'\{(\w+)\}', lambda k: put.get(k[1], ''), there)
    if '. ' in text: return ('' if NOW.get() in ('zh', 'zh-Hant', 'ja') else ' ').join(map(say, re.split(r'(?<=\.) ', text)))
    if text.endswith('.') and re.search(r'[a-z]\.$', text): return say(text[:-1]) + STOP.get(NOW.get(), '.')      # a sentence in a row of them
    if ', ' in text: return COMMA.get(NOW.get(), ', ').join(map(say, text.split(', ')))
    if ' × ' in text: return ' × '.join(map(say, text.split(' × ')))
    if MISSED is not None and not re.fullmatch(r"[A-Z]{1,2}\d*|#[0-9a-fA-F]+\.?|[-+~]?[\d.,]+ (mm|m|m²|A)|[Mm]²|[~\d.,]+ × [~\d.,]+ m|W × H × D", text): MISSED.add(text)
    return text


def _wide(text):
    """How many usual letters wide a text is, for breaking lines."""
    return width(text) / .82


def lines(texts, width):
    """Notes that English sheets break into lines by hand, or the same said in another language and broken where it fits."""
    return texts if not foreign() else list(map(own, brand.wrap(say(' '.join(texts)), width, _wide)))


# ---------- letters
@cache
def _covers(family, letters):
    """Whether a font is on this computer and has these letters."""
    from matplotlib import font_manager
    from matplotlib.ft2font import FT2Font
    try: return letters <= set(FT2Font(font_manager.findfont(font_manager.FontProperties(family=[family]), fallback_to_default=False)).get_charmap())
    except (ValueError, OSError, RuntimeError): return False


@cache
def _own(code):
    """The letters of a language that are no Latin ones: what its font has to have."""
    said = languages.read(code)
    return frozenset(ord(c) for part in ('names', 'sheets') for t in said.get(part, {}).values() for c in t if c.isalpha() or '\u0300' <= c <= '\u1fff' and not c.isspace())


@cache
def _families(code):
    if code == 'en': return PLAIN
    need = _own(code)
    if _covers('Arial', need): return PLAIN
    found = next((f for f in FONTS.get(code, PLAIN) if _covers(f, need - frozenset(range(0x250)))), None)
    return None if found is None else ['Arial', found, 'Helvetica', 'DejaVu Sans']


def families():
    return _families(NOW.get()) or PLAIN


def settle(fig):
    """Texts of a sheet that run into each other get smaller, because another language says some things in more words. For tables: what
    stands in the drawing itself looks for its own place."""
    if not foreign(): return
    draw = fig.canvas.get_renderer(); k = 420 / fig.bbox.width
    for _ in range(6):
        placed = [(t, t.get_window_extent(draw)) for t in fig.axes[0].texts if t.get_text().strip()]; tight = {}
        for i, (t, a) in enumerate(placed):
            if (out := max((a.x1 * k - 409) / (a.width * k), (11 - a.x0 * k) / (a.width * k))) > 0: tight[t] = max(tight.get(t, 0), out)
            for u, b in placed[i + 1:]:
                over = min(a.x1, b.x1) - max(a.x0, b.x0) + 1.2 / k
                if over <= 0 or min(a.y1, b.y1) - max(a.y0, b.y0) < .3 * min(a.height, b.height): continue
                w, box = max((t, a), (u, b), key=lambda q: q[1].width)
                tight[w] = max(tight.get(w, 0), over / box.width)
        if not tight: return
        for t, over in tight.items(): t.set_fontsize(max(3.6, t.get_fontsize() * max(.6, 1 - over)))


def fonts():
    """matplotlib's settings for them. Only a list in font.family lets one text take letters from several fonts."""
    return {'font.family': families()} if foreign() else {'font.family': 'sans-serif', 'font.sans-serif': PLAIN}


def lacks(code):
    """Whether this computer has no font for the language, so that its sheets have to stay in English."""
    return code in languages.CODES and _families(code) is None


@cache
def _path(text, families):
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath
    return TextPath((0, 0), text, size=100, prop=FontProperties(family=list(families)), usetex=False)


@cache
def _shape(text, families):
    """The outline of a text with every overlap inside it gone. The strokes of a Chinese character lie across each other, and ezdxf would take
    some of them for holes. As rings of points, one for each part."""
    from matplotlib.transforms import Affine2D
    from shapely.geometry import Point, Polygon
    from shapely.geometry.polygon import orient
    from shapely.ops import unary_union
    rings = []
    for q in _path(text, families).to_polygons(Affine2D().scale(10), closed_only=True):
        if len(q) > 3 and (p := Polygon(q)).area > .5: rings.append([p.buffer(0), p.exterior.is_ccw, Point(q[0]), True, []])
    rings.sort(key=lambda r: -r[0].area)
    for i, r in enumerate(rings):                          # a ring that runs the other way than the one around it is a hole in it, or stands in its hole
        near = next((q for q in reversed(rings[:i]) if q[0].contains(r[2]) and q[0].covers(r[0].buffer(-.5))), None)
        if near is None: continue
        r[3] = near[3] if near[1] == r[1] else not near[3]
        if not r[3] and near[3]: near[4].append(r[0])
    whole = unary_union([r[0].difference(unary_union(r[4])) if r[4] else r[0] for r in rings if r[3]])
    out = []
    for g in getattr(whole, 'geoms', [whole]):
        if g.geom_type != 'Polygon': continue
        g = orient(g); ring = list(g.exterior.coords)      # to each hole and back on the same line, which shows nothing. So there is one ring, and nothing to guess
        for hole in g.interiors: ring += [*hole.coords, ring[0]]
        out.append([(x / 10, y / 10) for x, y in ring])
    return out


def width(text):
    """How wide a text is when its capitals are 1 high."""
    from ezdxf.fonts import fonts
    if not foreign(): return fonts.make_font('arial.ttf', 1).text_width(text)
    return max(0, _path(text, tuple(families())).get_extents().x1) / CAP


CAP = 71.6                                                 # how high a capital of Arial is at size 100


def letters(frontend):
    """The text of a drawing in the letters that matplotlib makes. ezdxf writes every letter apart, which is wrong for Arabic, and from left to right."""
    if not foreign(): return frontend
    from ezdxf.addons.drawing.unified_text_renderer import UnifiedTextRenderer
    from ezdxf.npshapes import NumpyPath2d
    from ezdxf.path import Path as Outline
    fonts = tuple(families())

    class Renderer(UnifiedTextRenderer):
        def get_text_line_width(self, text, font_face, cap_height=1.0):
            return width(text) * cap_height

        def get_text_path(self, text, font_face, cap_height=1.0):
            out = Outline(); k = cap_height / CAP
            if any(c > '\u024f' and c.isalpha() for c in text):
                for ring in _shape(text, fonts):
                    out.move_to((ring[0][0] * k, ring[0][1] * k))
                    for x, y in ring[1:]: out.line_to((x * k, y * k))
                return NumpyPath2d(out)
            for p, code in _path(text, fonts).iter_segments(simplify=False, curves=True):
                p = [(x * k, y * k) for x, y in zip(p[::2], p[1::2])]
                if code == 1: out.move_to(p[0])
                elif code == 2: out.line_to(p[0])
                elif code == 3: out.curve3_to(p[1], p[0])
                elif code == 4: out.curve4_to(p[2], p[0], p[1])
                elif code == 79: out.close_sub_path()
            return NumpyPath2d(out)

        def get_text_glyph_paths(self, text, font_face, cap_height=1.0):
            return [self.get_text_path(text, font_face, cap_height)]
    frontend.pipeline.text_engine = Renderer()
    return frontend

"""Make the letters of signs: the outlines of Instrument Sans, which the tour has as its font, as plain numbers.

    python tools/letters.py            writes drafttour/viewer/letters.json again

A letter is {its width, its pieces}, and a piece is its outline followed by the holes in it, each as x, y, x, y, ... A capital letter
is 1000 high. Only the letters that a plan uses go into its tour. The font is under the SIL Open Font License, which allows
this: drafttour/vendor/instrument-sans/OFL.txt. Needs Node, which unpacks the font files, unless Python has brotli.
"""
import io
import json
import subprocess
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FONTS, OUT = ROOT / 'drafttour/vendor/instrument-sans', ROOT / 'drafttour/viewer/letters.json'
WEIGHTS = dict(regular=450, bold=700)
STEPS = 6                                                  # straight pieces for each curve of the font
try: import brotli  # noqa: F401
except ImportError:
    unpack = "const z=require('zlib'),b=[];process.stdin.on('data',d=>b.push(d)).on('end',()=>process.stdout.write(z.brotliDecompressSync(Buffer.concat(b))))"
    whole = lambda data: subprocess.run(['node', '-e', unpack], input=bytes(data), capture_output=True, check=True).stdout

    class Decompressor:                                    # as much of brotli as fontTools asks for
        done = False
        def process(self, data, **_): self.done = True; return whole(data)
        def is_finished(self): return self.done
        def can_accept_more_data(self): return not self.done

    sys.modules['brotli'] = types.SimpleNamespace(decompress=whole, Decompressor=Decompressor, error=Exception)

from fontTools.pens.recordingPen import DecomposingRecordingPen  # noqa: E402
from fontTools.ttLib import TTFont  # noqa: E402
from fontTools.varLib import instancer  # noqa: E402
from shapely.geometry import Polygon  # noqa: E402
from shapely.geometry.polygon import orient  # noqa: E402
from shapely.ops import unary_union  # noqa: E402


def rings(glyphs, name):
    """The closed lines of a glyph, with its curves in short pieces."""
    pen, out = DecomposingRecordingPen(glyphs), []
    glyphs[name].draw(pen)
    for op, args in pen.value:
        if op == 'moveTo': out.append([args[0]])
        elif op == 'lineTo': out[-1].append(args[0])
        elif op == 'qCurveTo':
            *offs, end = args
            if end is None: raise ValueError(f'{name}: a line without a corner')
            for i, c in enumerate(offs):
                p, q = out[-1][-1], end if i == len(offs) - 1 else ((c[0] + offs[i + 1][0]) / 2, (c[1] + offs[i + 1][1]) / 2)
                out[-1] += [tuple((1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * e for a, b, e in zip(p, c, q)) for t in (k / STEPS for k in range(1, STEPS + 1))]
        elif op == 'curveTo':
            p, (a, b, q) = out[-1][-1], args
            out[-1] += [tuple((1 - t) ** 3 * i + 3 * t * (1 - t) ** 2 * j + 3 * t * t * (1 - t) * k + t ** 3 * l for i, j, k, l in zip(p, a, b, q)) for t in (k / STEPS for k in range(1, STEPS + 1))]
    return [r for r in out if len(r) > 2]


def pieces(lines):
    """Rings that may lie over each other as pieces with holes: the font turns its holes the other way."""
    signed = lambda r: sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1]))
    solid, gone = (unary_union([Polygon(r).buffer(0) for r in lines if (signed(r) < 0) == want]) for want in (True, False))
    shape = solid.difference(gone)
    return [orient(g, 1) for g in getattr(shape, 'geoms', [shape]) if not g.is_empty and g.area > 20]


def letters(weight):
    out = {}
    for file in ('latin.woff2', 'latin-ext.woff2'):
        font = TTFont(io.BytesIO((FONTS / file).read_bytes()))
        font = instancer.instantiateVariableFont(font, {a.axisTag: weight if a.axisTag == 'wght' else a.defaultValue for a in font['fvar'].axes}) if 'fvar' in font else font
        glyphs, k = font.getGlyphSet(), 1000 / font['OS/2'].sCapHeight
        for code, name in sorted(font.getBestCmap().items()):
            if code < 32 or chr(code) in out or not chr(code).isprintable() or code > 0x17f and code not in (0x2013, 0x2014, 0x2018, 0x2019, 0x201c, 0x201d, 0x2022, 0x2026, 0x20ac): continue
            shape = [] if code in (32, 160) else pieces(rings(glyphs, name))
            out[chr(code)] = [round(glyphs[name].width * k), [[[round(v * k) for p in list(r.coords)[:-1] for v in p] for r in (g.exterior, *g.interiors)] for g in shape]]
    return out


if __name__ == '__main__':
    made = {name: letters(weight) for name, weight in WEIGHTS.items()}
    OUT.write_text(json.dumps(made, ensure_ascii=False, separators=(',', ':')).replace('],"', '],\n"') + '\n', encoding='utf-8', newline='\n')
    print(f'{OUT.name}: {", ".join(f"{len(v)} letters {k}" for k, v in made.items())}, {OUT.stat().st_size / 1024:.0f} KB')

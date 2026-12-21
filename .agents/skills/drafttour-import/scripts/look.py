#!/usr/bin/env python3
"""Look at a drawing before or after it is imported.

  look.py plan.pdf --out DIR                         facts about the file, a picture of the page, and what every layer holds
  look.py plan.pdf --out DIR --crop 5,5,50,50        the same for a part, drawn again in finer detail
  look.py plan.pdf --out DIR --row 40                where the lines are along a row 40 % down the page. --column goes down the page
  look.py plan.dxf --out DIR                         layers of a DXF or DWG
  look.py check-against-original.png --out DIR --crop 0,0,50,50     a part of a picture, enlarged

It writes view.png (part.png with --crop), and layers.png with each layer on its own. It never changes the drawing or a project.
"""
import argparse
import base64
import io
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'build.py').is_file())
sys.path.insert(0, str(ROOT))
from PIL import Image, ImageDraw                           # noqa: E402
from drafttour import dwg, dxf, pdf, pdf_lines              # noqa: E402

COLOURS = dict(wall='#222222', door='#d9480f', window='#1c5fd4', column='#4b5563', partition='#8b3fc6', stair='#a1660a', furniture='#0b7a5c', ignore='#9aa3ab', other='#c2185b')


def sheet(segs, rows, path, most=24):
    """One small picture for each layer, the whole drawing in grey behind it."""
    by = defaultdict(list)
    for s in segs:
        by[s.layer].append(s)
    rows = sorted((r for r in rows if by[r['name']]), key=lambda r: -sum(math.dist(s.a, s.b) for s in by[r['name']]))[:most]
    if not rows:
        return False
    xs, ys = [p[0] for s in segs for p in (s.a, s.b)], [p[1] for s in segs for p in (s.a, s.b)]
    x0, y1, k = min(xs), max(ys), 400 / max(max(xs) - min(xs), max(ys) - min(ys), 1e-9)
    w, h = round((max(xs) - x0) * k) + 20, round((y1 - min(ys)) * k) + 44
    cols = max(1, min(len(rows), 1640 // w))
    out = Image.new('RGB', (cols * w, math.ceil(len(rows) / cols) * h), 'white')
    for n, r in enumerate(rows):
        tile = Image.new('RGB', (w, h), 'white')
        pen, px = ImageDraw.Draw(tile), lambda p: ((p[0] - x0) * k + 10, (y1 - p[1]) * k + 32)
        for s in segs:
            pen.line([px(s.a), px(s.b)], fill='#e6e9ec')
        for s in by[r['name']]:
            pen.line([px(s.a), px(s.b)], fill=COLOURS[r['kind']], width=2)
        pen.text((10, 8), f'{r["name"]}  =  {r["kind"]}', fill='black')
        pen.rectangle((0, 0, w - 1, h - 1), outline='#cfd6dc')
        out.paste(tile, (n % cols * w, n // cols * h))
    out.save(path)
    return True


def measure(path, row, column, per, origin):
    """The dark stretches along one row or column of a picture: lines, walls, and the ends of both."""
    with Image.open(path) as image:
        grey = image.convert('L')
    across = row is not None
    size, along = (grey.height, grey.width) if across else (grey.width, grey.height)
    at = min(size - 1, round((row if across else column) / 100 * size))
    values = [grey.getpixel((n, at) if across else (at, n)) for n in range(along)]
    paper = sorted(values)[len(values) // 2]
    runs = []
    for n, v in enumerate(values):
        if v < paper - 40:
            if runs and runs[-1][1] == n:
                runs[-1][1:] = [n + 1, min(v, runs[-1][2])]
            else:
                runs.append([n, n + 1, v])
    print(f'{"Row" if across else "Column"} {at} of {size}, {len(runs)} dark stretches: from - to in pixels of the whole picture (darkness 0-255)' + (', then in mm of the plan' if per else ''))
    start = origin[0 if across else 1]
    for a, b, v in runs:
        print(f'  {a:5} - {b:<5} ({255 - v:3})' + (f'  {(a - start) * per:8.0f} - {(b - start) * per:<8.0f}' if per else ''))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file', type=Path)
    ap.add_argument('--out', type=Path, required=True, help='folder for the pictures')
    ap.add_argument('--page', type=int, default=1)
    ap.add_argument('--crop', default='0,0,100,100', help='left,top,right,bottom in percent')
    ap.add_argument('--scale', type=float, help='the scale of a PDF, 100 for 1:100. Without it the one written on the sheet, or 100')
    ap.add_argument('--row', type=float, help='list the lines met along this row, in percent from the top')
    ap.add_argument('--column', type=float, help='list the lines met down this column, in percent from the left')
    ap.add_argument('--mm-per-px', type=float, help='with --row or --column: give the positions in mm as well')
    ap.add_argument('--origin', default='0,0', help='with --mm-per-px: pixel of the outer top left corner of the building, x,y')
    a = ap.parse_args()
    try:
        clip = tuple(float(v) / 100 for v in a.crop.split(','))
    except ValueError:
        clip = ()
    if len(clip) != 4 or not (0 <= clip[0] < clip[2] <= 1 and 0 <= clip[1] < clip[3] <= 1):
        ap.error('write --crop as left,top,right,bottom in percent, such as 5,5,70,95')
    whole, lines = clip == (0, 0, 1, 1), [v for v in (a.row, a.column) if v is not None]
    try:
        origin = tuple(float(v) for v in a.origin.split(','))
    except ValueError:
        origin = ()
    if len(origin) != 2:
        ap.error('write --origin as x,y in pixels, such as 465,607')
    if len(lines) > 1 or any(not 0 <= v <= 100 for v in lines) or lines and not whole:
        ap.error('give one of --row and --column, from 0 to 100, without --crop')
    if a.mm_per_px is not None and not 0 < a.mm_per_px < math.inf:
        ap.error('--mm-per-px must be above 0')
    if not a.file.is_file():
        sys.exit(f'{a.file} was not found')
    a.out.mkdir(parents=True, exist_ok=True)
    data, kind = a.file.read_bytes(), a.file.suffix.lower()
    view, doc, kinds = a.out / ('view.png' if whole else 'part.png'), None, {}
    if view.resolve() == a.file.resolve():
        sys.exit('Choose another folder for --out: it would replace the file you look at')
    try:
        if data[:1024].lstrip()[:5] == b'%PDF-':
            p = pdf.page(data, a.page, clip)
            Image.open(io.BytesIO(base64.b64decode(p['image'].split(',')[1]))).save(view)
            print(f'PDF: page {a.page} of {p["pages"]}, {p["paper"][0]} x {p["paper"][1]} mm')
            print('  scale written as text: ' + (', '.join(f'1:{n:g}' for n in p['scales']) or 'none. Read it in the picture, or work it out from a written dimension'))
            print('  content: ' + ('lines, so it can be imported' if p['lines'] else 'a scan or photo without lines. It has to be traced'))
            print(f'  {view}: {p["step"]:.6f} mm on paper for each pixel. mm_per_px is that times the scale' + (f', {p["step"] * a.scale:.4f} at 1:{a.scale:g}' if a.scale else ''))
            if lines:
                return measure(view, a.row, a.column, a.mm_per_px, origin)
            if not p['lines']:
                return
            doc, kinds, _ = pdf_lines.drawing(data, a.page, clip, a.scale or (p['scales'][0] if len(p['scales']) == 1 else 100))
        elif kind in ('.dxf', '.dwg') or dwg.is_dwg(data):
            doc = dxf.load(a.file)
        else:
            if lines:
                return measure(a.file, a.row, a.column, a.mm_per_px, origin)
            with Image.open(a.file) as image:
                w, h = image.size
                part = image.convert('RGB').crop((round(clip[0] * w), round(clip[1] * h), round(clip[2] * w), round(clip[3] * h)))
            k = min(4, 2000 / max(part.size))
            part.resize((max(1, round(part.width * k)), max(1, round(part.height * k))), Image.LANCZOS).save(view)
            print(f'Picture: {w} x {h} pixels. {view} starts at pixel {round(clip[0] * w)}, {round(clip[1] * h)} and is enlarged {k:.3f} times')
            return
    except (pdf.PdfError, dwg.DwgError, dxf.ezdxf.DXFError, OSError, ValueError, ArithmeticError, AttributeError) as error:
        sys.exit(f'{a.file.name} cannot be read: {error}')
    if lines:
        sys.exit('--row and --column measure pictures and PDFs. A DXF or DWG has exact positions: import it')
    kinds = {k.lower(): v for k, v in kinds.items()}
    raw = dxf.collect(doc, kinds, hidden=True)
    rows = dxf.layers(raw, kinds)
    print('Layers, and what the importer takes them for. Change one with --layer "NAME=KIND":')
    for r in rows:
        print(f'  {r["name"]:36} {r["kind"]:10} {r["count"]} objects')
    if raw.names:
        print('Text: ' + ' | '.join(dict.fromkeys(n.text for n in raw.names[:80])))
    if sheet(raw.segs, rows, a.out / 'layers.png'):
        print(f'  {a.out / "layers.png"}: every layer on its own')


if __name__ == '__main__':
    main()

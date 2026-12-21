"""Words written on a drawing, for the scale: the text of a PDF page, and what a picture says."""
import base64
import io
import json
import tempfile
import unittest
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw, ImageFont

from drafttour import pdf, sizes


def sheet_pdf():
    """An A3 sheet with a wall, its size line and two sizes as real text, one written upright."""
    fig = plt.figure(figsize=(420 / 25.4, 297 / 25.4))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 420), ylim=(0, 297))
    ax.axis('off')
    ax.fill([50, 370, 370, 50], [100, 100, 104, 104], color='k')
    ax.plot([50, 370], [130, 130], color='k', lw=.5)
    ax.text(210, 131, '8000', ha='center', va='bottom', fontsize=10)
    ax.text(30, 60, '4200', rotation=90, ha='center', va='center', fontsize=10)
    out = io.BytesIO()
    with matplotlib.rc_context({'pdf.fonttype': 42}):
        fig.savefig(out, format='pdf')
    plt.close(fig)
    return out.getvalue()


class Sizes(unittest.TestCase):
    def test_pdf_words_sit_on_the_page_picture(self):
        data = sheet_pdf()
        words = {w['text']: w['box'] for w in sizes.from_pdf(data, 1)}
        self.assertEqual(set(words), {'8000', '4200'})
        picture = Image.open(io.BytesIO(base64.b64decode(pdf.page(data, 1)['image'].split(',')[1]))).convert('L')
        for text, box in words.items():
            inked = sum(1 for v in picture.crop([round(v) for v in box]).tobytes() if v < 128)
            self.assertGreater(inked, 100, text)         # the box is on the drawn number
        x0, y0, x1, y1 = words['4200']
        self.assertGreater(y1 - y0, x1 - x0)             # written upright, so the box is tall
        part = {w['text']: w['box'] for w in sizes.from_pdf(data, 1, (.25, .4, .75, .9))}
        self.assertEqual(set(part), {'8000'})            # a part of the page is drawn again, larger
        self.assertGreater(part['8000'][2] - part['8000'][0], (words['8000'][2] - words['8000'][0]) * 1.5)

    def test_studio_request(self):
        data = sheet_pdf()
        answer = sizes.read(json.dumps(dict(data=base64.b64encode(data).decode(), page=1)))
        self.assertEqual(answer['source'], 'pdf')
        self.assertEqual(sorted(w['text'] for w in answer['words']), ['4200', '8000'])
        with self.assertRaises(sizes.SizesError):
            sizes.read(json.dumps(dict(image='not a picture')))

    def test_picture(self):
        try:
            sizes.reader()
        except sizes.SizesError as error:
            self.assertIn('pip install rapidocr-onnxruntime', str(error))
            self.skipTest('RapidOCR is not installed')
        im = Image.new('RGB', (900, 500), 'white')
        pen = ImageDraw.Draw(im)
        font = ImageFont.load_default(size=28)
        pen.line((100, 200, 800, 200), fill='black', width=2)
        pen.text((400, 160), '7000', fill='black', font=font)
        upright = Image.new('RGB', (110, 40), 'white')
        ImageDraw.Draw(upright).text((5, 2), '3500', fill='black', font=font)
        im.paste(upright.rotate(90, expand=True), (40, 250))
        out = io.BytesIO()
        im.save(out, 'PNG')
        words = sizes.from_picture(out.getvalue())
        texts = {w['text']: w['box'] for w in words}
        self.assertIn('7000', texts)
        self.assertIn('3500', texts)
        x0, y0, x1, y1 = texts['3500']
        self.assertTrue(30 <= x0 and x1 <= 95 and 240 <= y0 and y1 <= 375, texts['3500'])   # back where it is on the picture

"""Pages of a PDF as pictures for the editor."""
import base64
import io
import unittest
from unittest.mock import patch

import pypdfium2 as pdfium
from PIL import Image, ImageDraw

from plan2tour import pdf

A3 = (420, 297)


def drawing(pages=1, size=(1190.55, 841.89), turn=0):
    """Sheets with a black square in the top left corner, one size larger on each page."""
    out = pdfium.PdfDocument.new()
    for n in range(pages):
        sheet = out.new_page(*size)
        shape = pdfium.raw.FPDFPageObj_CreateNewRect(0, size[1] - 100 * (n + 1), 100 * (n + 1), 100 * (n + 1))
        pdfium.raw.FPDFPageObj_SetFillColor(shape, 0, 0, 0, 255)
        pdfium.raw.FPDFPath_SetDrawMode(shape, pdfium.raw.FPDF_FILLMODE_ALTERNATE, 0)
        pdfium.raw.FPDFPage_InsertObject(sheet, shape)
        sheet.set_rotation(turn)
        sheet.gen_content()
    data = io.BytesIO()
    out.save(data)
    return data.getvalue()


def picture(answer):
    return Image.open(io.BytesIO(base64.b64decode(answer['image'].split(',')[1]))).convert('L')


class Pdf(unittest.TestCase):
    def test_page_and_size(self):
        data = drawing(3)
        for number in (1, 3):
            got = pdf.page(data, number)
            image = picture(got)
            self.assertEqual((got['pages'], got['page'], got['paper'], max(image.size)), (3, number, [420, 297], 3000))
            self.assertAlmostEqual(got['width'], 420, delta=.3)
            side = sum(v < 128 for v in image.crop((0, 5, image.width, 6)).tobytes()) * got['width'] / image.width
            self.assertAlmostEqual(side, number * 100 * 25.4 / 72, delta=.3)
        for number in (0, 4):
            with self.assertRaisesRegex(pdf.PdfError, 'from 1 to 3'):
                pdf.page(data, number)

    def test_part_of_a_page(self):
        for turn, corner in ((0, (0, 0)), (90, (1, 0)), (180, (1, 1)), (270, (0, 1))):     # where the square ends up
            with self.subTest(turn=turn):
                data = drawing(turn=turn)
                x, y = corner
                clip = (x * .8, y * .8, x * .8 + .2, y * .8 + .2)
                got = pdf.page(data, 1, clip)
                image = picture(got)
                self.assertEqual(max(image.size), 3000)                 # drawn again, not enlarged
                self.assertAlmostEqual(got['width'], got['paper'][0] * .2, delta=.5)
                self.assertLess(image.getpixel((x * (image.width - 1), y * (image.height - 1))), 50)
                dark = sum(image.histogram()[:128]) * (got['width'] / image.width) ** 2
                self.assertAlmostEqual(dark, (100 * 25.4 / 72) ** 2, delta=10)
        for clip in ((.5, .5, .5, .9), (.9, 0, .1, 1), (2, 2, 3, 3)):
            with self.assertRaisesRegex(pdf.PdfError, 'larger part'):
                pdf.page(data, 1, clip)

    def test_written_scales(self):
        for text, want in (('SCALE 1:100', [100]), ('Scale 1 : 50 @ A3', [50]), ('1:100 @ A1', [200]), ('1:100 (A4)', [70.7]), ('1:50 plan, 1:100 site', [50, 100]),
                           ('Scale: 1/4" = 1\'-0"', [48]), ('1/8\u201d = 1\u2019-0\u201d', [96]), ('11:50 on 1:37, ratio 1:2', []), ('at 12:1:100', []), ('', [])):
            with self.subTest(text):
                self.assertEqual(pdf.written_scales(text, A3), want)

    def test_photographed_plan(self):
        photo = Image.effect_noise((1800, 1300), 90).convert('RGB')
        ImageDraw.Draw(photo).rectangle((0, 0, 300, 300), 'black')
        data = io.BytesIO()
        photo.save(data, 'pdf')
        got = pdf.page(data.getvalue())
        self.assertTrue(got['image'].startswith('data:image/jpeg;'))
        self.assertLess(picture(got).getpixel((100, 100)), 60)

    def test_what_cannot_be_read(self):
        for data in (b'', b'no pdf', drawing()[:200]):
            with self.assertRaisesRegex(pdf.PdfError, 'could not be read'):
                pdf.page(data)
        with patch('plan2tour.pdf.pdfium.PdfDocument', side_effect=pdfium.PdfiumError('Failed to load document (PDFium: Incorrect password error).')):
            with self.assertRaisesRegex(pdf.PdfError, 'password'):
                pdf.page(b'')


if __name__ == '__main__':
    unittest.main()

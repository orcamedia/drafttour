"""A page of a PDF as a picture for the editor, with its size on paper and the scale that is written on it."""
import base64
import io
import re
import threading

import pypdfium2 as pdfium

PIXELS = 3000                                              # the longer side of the picture
MM = 25.4 / 72
SCALES = {1, 2, 5, 10, 20, 25, 30, 40, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500, 1000}
INCHES = {(3, 32): 128, (1, 8): 96, (3, 16): 64, (1, 4): 48, (3, 8): 32, (1, 2): 24, (3, 4): 16}     # drawn for one foot
SHEETS = {0: (841, 1189), 1: (594, 841), 2: (420, 594), 3: (297, 420), 4: (210, 297)}
LOCK = threading.Lock()                                    # PDFium cannot do two things at the same time


class PdfError(Exception):
    pass


def written_scales(text, paper):
    """Scales named on the sheet, corrected where it says for which paper size and this page is another one."""
    found = set()
    for n, sheet in re.findall(r'(?<![\d:.])1\s*:\s*(\d{1,4})(?![\d:.])(?:\s*(?:@|at|on)?\s*\(?A([0-4])\b)?', text, re.I):
        if int(n) not in SCALES or int(n) < 10:
            continue
        ratio = max(paper) / SHEETS[int(sheet)][1] if sheet else 1
        real = int(n) / ratio
        found.add(next((v for v in sorted(SCALES) if abs(real / v - 1) < .01), round(real, 1)))
    for a, b in re.findall(r'(?<![\d/])(\d{1,2})/(\d{1,2})\s*["\u201d\u2033]\s*=\s*1\s*[\'\u2019\u2032]', text):
        if (int(a), int(b)) in INCHES:
            found.add(INCHES[int(a), int(b)])
    return sorted(found)


def has_lines(sheet):
    """Is it drawn with lines? If not it is a scan or a photo."""
    count = 0
    for i in range(min(5000, pdfium.raw.FPDFPage_CountObjects(sheet))):
        thing = pdfium.raw.FPDFPage_GetObject(sheet, i)
        kind = pdfium.raw.FPDFPageObj_GetType(thing)
        count += pdfium.raw.FPDFPath_CountSegments(thing) if kind == pdfium.raw.FPDF_PAGEOBJ_PATH else pdfium.raw.FPDFFormObj_CountObjects(thing) if kind == pdfium.raw.FPDF_PAGEOBJ_FORM else 0
        if count > 60:
            return True
    return False


def open_page(data, number):
    """The document, to close afterwards, and one page of it. Hold LOCK."""
    try:
        document = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as error:
        raise PdfError('This PDF is locked with a password. Save a copy without one.' if 'password' in str(error).lower() else
                       'This PDF could not be read. Open it, save or print it as a new PDF and retry.')
    try:
        if not 1 <= number <= len(document):
            raise PdfError(f'Choose a page from 1 to {len(document)}.')
        sheet = document[number - 1]
        if min(sheet.get_size()) < 1:
            raise PdfError('This page is empty.')
        return document, sheet
    except pdfium.PdfiumError:
        document.close()
        raise PdfError('This page could not be read. Open the PDF, print the page as a new PDF and retry.')
    except PdfError:
        document.close()
        raise


def page(data, number=1, clip=(0, 0, 1, 1)):
    """One page, or the part of it inside clip: left, top, right, bottom as fractions of the page. A part is drawn again, so it gets sharper."""
    x0, y0, x1, y1 = (min(1, max(0, float(v))) for v in clip)
    if x1 - x0 < .02 or y1 - y0 < .02:
        raise PdfError('Choose a larger part of the page.')
    with LOCK:
        document, sheet = open_page(data, number)
        try:
            pages, (w, h) = len(document), sheet.get_size()
            scale = PIXELS / max(w * (x1 - x0), h * (y1 - y0))
            picture = sheet.render(scale=scale, crop=(w * x0, h * (1 - y1), w * (1 - x1), h * y0)).to_pil().convert('RGB')
            text = sheet.get_textpage().get_text_range()
            lines = has_lines(sheet)
        except pdfium.PdfiumError:
            raise PdfError('This page could not be read. Open the PDF, print the page as a new PDF and retry.')
        finally:
            document.close()
    for kind, options in (('png', dict(optimize=True)), ('jpeg', dict(quality=88))):   # a photographed plan is too large as PNG
        out = io.BytesIO()
        picture.save(out, kind, **options)
        if out.tell() < 3e6:
            break
    paper = [w * MM, h * MM]
    return dict(image=f'data:image/{kind};base64,' + base64.b64encode(out.getvalue()).decode(), pages=pages, page=number, clip=[x0, y0, x1, y1],
                width=picture.width / scale * MM, step=MM / scale, paper=[round(v) for v in paper], scales=written_scales(text, paper), lines=lines)

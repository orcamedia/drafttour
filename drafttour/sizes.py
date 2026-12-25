"""Words written on a drawing, with where they are, so the editor can find the sizes and set the scale from them.

A PDF page gives its own words. A picture is read on this computer with RapidOCR when it is installed:
pip install rapidocr-onnxruntime. Nothing is sent anywhere.
"""
import base64
import io
import threading

import pypdfium2 as pdfium

from . import pdf
from .models import open_image

READER, LOCK = None, threading.Lock()


class SizesError(Exception):
    pass


def from_pdf(data, number=1, clip=(0, 0, 1, 1)):
    """The words of a PDF page, in pixels of the picture pdf.page draws of it."""
    x0, y0, x1, y1 = (min(1, max(0, float(v))) for v in clip)
    with pdf.LOCK:
        document, sheet = pdf.open_page(data, number)
        try:
            w, h = sheet.get_size()
            scale = pdf.PIXELS / max(w * (x1 - x0), h * (y1 - y0))
            page = sheet.get_textpage()
            words = []
            for i in range(page.count_rects()):
                left, bottom, right, top = page.get_rect(i)
                text = page.get_text_bounded(left, bottom, right, top).strip()
                inside = right > w * x0 and left < w * x1 and top > h * (1 - y1) and bottom < h * (1 - y0)
                if text and inside:
                    words.append(dict(text=text, box=[round((left - w * x0) * scale, 1), round((h * (1 - y0) - top) * scale, 1),
                                                       round((right - w * x0) * scale, 1), round((h * (1 - y0) - bottom) * scale, 1)]))
        except pdfium.PdfiumError:
            raise pdf.PdfError('This page could not be read. Open the PDF, print the page as a new PDF and retry.')
        finally:
            document.close()
    return words


def reader():
    global READER
    if READER is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError:
            raise SizesError('Reading sizes from a picture needs RapidOCR on this computer: pip install rapidocr-onnxruntime. '
                             'Set the scale by clicking a size instead.')
        READER = RapidOCR()
    return READER


def from_picture(data):
    """What a picture says. It is read as it is and turned a quarter, for sizes written upright."""
    import numpy as np
    try:
        picture = open_image(io.BytesIO(data)).convert('RGB')
    except (OSError, ValueError):
        raise SizesError('This picture could not be read.')
    w = picture.width
    words = []
    with LOCK:
        read = reader()
        for turn in (0, 90):
            found, _ = read(np.asarray(picture.rotate(turn, expand=True) if turn else picture))
            for corners, text, sure in found or []:
                xs, ys = [p[0] for p in corners], [p[1] for p in corners]
                if turn:                                      # back from the picture turned a quarter to the left
                    xs, ys = [w - 1 - y for y in ys], xs
                box = [round(min(xs), 1), round(min(ys), 1), round(max(xs), 1), round(max(ys), 1)]
                same = next((o for o in words if o['text'] == text.strip() and overlap(o['box'], box) > .5), None)
                if not same and float(sure) >= .6:
                    words.append(dict(text=text.strip(), box=box))
    return words


def overlap(a, b):
    """How much of the smaller box lies in the other."""
    cross = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return cross / max(1e-9, min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])))


def read(body):
    """For Studio: the words of a PDF page when it has them, otherwise those read from the picture."""
    import json
    job = json.loads(body)
    try:
        if job.get('data'):
            words = from_pdf(base64.b64decode(job['data'], validate=True), int(job.get('page') or 1), job.get('clip') or (0, 0, 1, 1))
            if words or not job.get('image'):
                return dict(words=words, source='pdf')
        image = str(job.get('image') or '')
        if not image.startswith('data:image/'):
            raise SizesError('Send a picture or a PDF page.')
        return dict(words=from_picture(base64.b64decode(image.split(',', 1)[1], validate=True)), source='picture')
    except pdf.PdfError as error:
        raise SizesError(str(error))

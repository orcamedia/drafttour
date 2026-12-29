"""Firm name, logo and disclaimer for the printed sheets and the tour."""
import base64
import binascii
import hashlib
import html
import io
import re
from pathlib import Path
from PIL import ImageOps
from . import models

KEYS = {'firm', 'logo', 'disclaimer', 'site_check'}
SITE = 'Check all sizes on site before building or ordering.'
FIRM, DISCLAIMER, LOGO_PX = 80, 280, 4_000_000


def studio(page):
    """A page of Studio with DraftTour's own logo in it: the mark, a line and the name, drawn as outlines, so no font is loaded."""
    return page.replace('<!--logo-->', (Path(__file__).parent / 'editor/logo.svg').read_text(encoding='utf-8'))


def embedded(logo):
    """The bytes of a logo chosen in the editor and not yet saved as a file, or None."""
    found = re.fullmatch(r'data:image/(?:png|jpeg|webp);base64,(.+)', logo, re.S) if len(logo) < 12_000_000 else None
    try:
        return base64.b64decode(found[1], validate=True) if found else None
    except binascii.Error:
        return None


def file_name(logo, content):
    return f'logo-{hashlib.sha256(content).hexdigest()[:10]}.{logo[11:logo.index(";")]}'


def site_note(mark):
    """The line about checking sizes on site, unless it is turned off or the disclaimer already says it."""
    mark = mark or {}
    return [] if mark.get('site_check') is False or SITE.rstrip('.').lower() in mark.get('disclaimer', '').lower() else [SITE]


def read(raw, path, home=None):
    """The brand settings, with the logo path checked against the project folder."""
    brand = raw.get('brand')
    if not brand:
        return {}
    if not isinstance(brand, dict):
        raise ValueError('brand: expected firm, logo, disclaimer or site_check')
    extra = sorted(set(brand) - KEYS)
    if extra:
        raise ValueError(f'brand: unknown setting "{extra[0]}". Allowed: firm, logo, disclaimer, site_check')
    out = {}
    if brand.get('site_check') is not None:
        if not isinstance(brand['site_check'], bool):
            raise ValueError('brand.site_check: write true or false')
        out['site_check'] = brand['site_check']
    if brand.get('firm') is not None:
        firm = ' '.join(str(brand['firm']).split())
        if not firm or len(firm) > FIRM:
            raise ValueError(f'brand.firm: write the firm name, up to {FIRM} characters')
        out['firm'] = firm
    if brand.get('disclaimer') is not None:
        note = ' '.join(str(brand['disclaimer']).split())
        if not note or len(note) > DISCLAIMER:
            raise ValueError(f'brand.disclaimer: write a short note, up to {DISCLAIMER} characters')
        out['disclaimer'] = note
    if brand.get('logo') is not None:
        logo = str(brand['logo']).strip()
        if not logo:
            raise ValueError('brand.logo: give a PNG, JPEG or WebP file inside the project folder')
        if logo.startswith('data:'):
            file, logo = embedded(logo), 'in the plan'
            if not file:
                raise ValueError('brand.logo: the picture inside the plan cannot be read. Choose the logo again')
        else:
            root = Path(home or path.parent).resolve()
            file = (root / logo).resolve()
            if root not in file.parents:
                raise ValueError(f'{logo} has to be inside the project folder. Copy it there first')
            if not file.is_file():
                raise ValueError(f'brand.logo: {logo} was not found')
        try:
            with models.open_image(io.BytesIO(file) if isinstance(file, bytes) else file, LOGO_PX) as im:
                im.load()
        except (ValueError, OSError, SyntaxError) as e:
            raise ValueError(f'brand.logo: {e}') from e
        out['logo'] = logo
        out['path'] = file
    return out


def picture(m):
    """The logo as a small RGBA image, or None."""
    path = (getattr(m, 'brand', None) or {}).get('path')
    if not path:
        return None
    with models.open_image(io.BytesIO(path) if isinstance(path, bytes) else path, LOGO_PX) as source:
        im = ImageOps.exif_transpose(source).convert('RGBA')
    im.thumbnail((640, 240))
    return im


def data_uri(m):
    im = picture(m)
    if im is None:
        return ''
    buf = io.BytesIO()
    im.save(buf, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()


def header(m):
    """The tour header mark: logo, firm name, or nothing."""
    brand = getattr(m, 'brand', None) or {}
    firm, logo = brand.get('firm', ''), data_uri(m)
    if not firm and not logo:
        return ''
    img = f'<img src="{logo}" alt="">' if logo else ''
    name = f'<span>{html.escape(firm)}</span>' if firm else ''
    return f'<p class="brand" translate="no">{img}{name}</p>'


def note(m):
    text = (getattr(m, 'brand', None) or {}).get('disclaimer', '')
    return f'<p class="disclaimer" translate="no">{html.escape(text)}</p>' if text else ''


def wrap(text, width, wide=len):
    """Break a disclaimer into short lines for a title block. Chinese and Japanese break between any two signs."""
    text = str(text); spaced = wide is len or not re.search(r'[\u3040-\u30ff\u4e00-\u9fff]', text); gap = ' ' if spaced else ''
    words, lines, line = text.split() if spaced else re.findall(r'[\x21-\x7e ]+|[^\x21-\x7e][，。、：；）]*', text), [], ''
    for word in words:
        trial = f'{line}{gap}{word}'.strip()
        if line and wide(trial) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + ([line] if line else [])


def fit(m, height, most):
    """Width and height of the logo on a sheet, in mm."""
    im = picture(m)
    if im is None:
        return 0, 0
    scale = min(height / im.height, most / im.width)
    return im.width * scale, im.height * scale


def stamp(ax, m, x, y, height, most=28):
    """Draw the logo on a sheet, in the middle of the given height. Returns the width used, in mm."""
    width, tall = fit(m, height, most)
    if width:
        y += (height - tall) / 2
        ax.imshow(picture(m), extent=(x, x + width, y, y + tall), zorder=5, interpolation='lanczos')
    return width

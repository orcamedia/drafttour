"""retone.py <page.html> [--report]: move the colours of a page's stylesheet onto the editor's palette, close to black and white, with a light and a dark value each.

Every colour in a declaration becomes a token: sand (the neutrals, on the tour's warm black and paper), walnut (the mark in the bar at the top, and nothing
else), and the few reds, ambers and blues that mean something, kept as they are. What is chosen or pressed is ink, not a colour.
The tokens are written once at the top of the stylesheet, plain for a browser without light-dark() and as pairs for the others. Only tokens in use are written.
Run again on a page that already has tokens, it only moves the colours added since.
"""
import colorsys, re, sys
from pathlib import Path

HEX = re.compile(r'#[0-9a-fA-F]{8}\b|#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3,4}\b|(?<![\w-])(?:white|black)(?![\w-])')
SAND = [100, 98, 97, 95, 93, 91, 88, 85, 80, 75, 65, 55, 50, 40, 35, 30, 25, 20, 15, 11]
WALNUT = [96, 94, 92, 88, 84, 78, 72, 67, 60, 50, 45, 40, 36, 33, 30, 27]
# The old teal said what was chosen or pressed. That is ink now, and its tints are greys: each step of walnut it would have had, as a step of sand.
# The bright steps, 60 and 67, are the mark in the bar at the top and stay walnut
INK = {27: 11, 30: 11, 33: 11, 36: 15, 40: 20, 45: 35, 50: 40, 72: 80, 78: 85, 84: 88, 88: 91, 92: 93, 94: 95, 96: 97}
FIXED = {('sand', 100): ('#ffffff', '#282522'), ('sand', 97): ('#f8f7f4', '#1d1b19'), ('sand', 85): ('#dddbd6', '#443f39'), ('sand', 40): ('#6c6760', '#aaa39a'),
         ('sand', 11): ('#1d1b19', '#f3f0ea'), ('walnut', 33): ('#6f4a37', '#cfa587'),
         # the logo's walnut: 67 fills a button under ink words, 60 on the bar, which is black in both modes, 55 on a page that turns dark, and 50 for the ring, which has to show on a light button too
         ('walnut', 67): ('#c97f4e', '#7e492a'), ('walnut', 60): ('#c97f4e', '#c97f4e'), ('walnut', 55): ('#b8693a', '#c97f4e'), ('walnut', 50): ('#b8693a', '#b8693a')}          # the tour's own values
START, END = '/* tokens: made by the palette script */', '/* end of tokens */'


def parts(text):
    h = text.lstrip('#')
    if text == 'white': h = 'ffffff'
    if text == 'black': h = '000000'
    if len(h) in (3, 4): h = ''.join(c * 2 for c in h)
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    hue, light, sat = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return hue * 360, sat, light * 100, max(r, g, b) - min(r, g, b), (h[6:8].lower() if len(h) == 8 else '')


def hexa(hue, sat, light):
    r, g, b = colorsys.hls_to_rgb(hue / 360, max(0, min(100, light)) / 100, max(0, min(1, sat)))
    return '#%02x%02x%02x' % tuple(round(255 * v) for v in (r, g, b))


def along(points, x):
    """The value at x on a line through the points, which are sorted by x."""
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1: return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


def dark_light(light):
    """How light a neutral is in the dark mode: the page turns dark and its ink light, and a raised surface stays a little lighter than the page."""
    return along([(0, 97), (11, 93.5), (40, 63.5), (63.5, 40), (85, 24.5), (97, 10.6), (100, 14.7)], light)


def nearest(steps, light, darker=False):
    if darker:
        under = [s for s in steps if s <= light + .5]
        return under[0] if under else steps[-1]
    return min(steps, key=lambda s: abs(s - light))


def token(text, prop):
    """The family and step a colour belongs to, or None to leave it."""
    hue, sat, light, chroma, alpha = parts(text)
    words = prop in ('color',)
    if sat < .05 or light > 99.5:
        return 'sand', nearest(SAND, light, words and 40 < light < 60), alpha
    if 140 <= hue < 188 and not (sat < .3 and light > 80):                   # the old teal: what is chosen or pressed
        if light <= 34: light += 10
        elif light <= 45: light += 6
        step = nearest(WALNUT, light)
        return ('sand', INK[step], alpha) if step in INK else ('walnut', step, alpha)
    if 140 <= hue < 250:                                                     # the old navy and its greys: the neutrals
        if 188 <= hue and sat >= .4 and chroma >= 40 and light >= 30: return 'keep', text.lower(), alpha     # a sky or a blue mark
        t = max(0, min(1, (light - 20) / 25)); light *= .6 + .4 * t * t * (3 - 2 * t)
        return 'sand', nearest(SAND, light, words and 40 < light < 60), alpha
    if sat < .25 and light > 80: return 'sand', nearest(SAND, light), alpha
    return 'keep', text.lower(), alpha                                        # a red, an amber, a wood: it means something


def pair(family, step):
    """The light and the dark value of a token."""
    if (family, step) in FIXED: return FIXED[family, step]
    if family == 'sand':
        sat = along([(0, .07), (88, .07), (91, .1), (93, .14), (95, .18), (97, .22), (100, .2)], step)
        return hexa(38, sat, step), hexa(33, .08, dark_light(step))
    if family == 'walnut':
        if step <= 45: return hexa(20, .34, step), hexa(25, .43, 100 - step)
        if step <= 80: return hexa(22, .52, step), hexa(22, .5, max(30, min(45, 100 - step)))      # 45 at most: a ring of it shows on a dark panel and on a light button
        return hexa(26, .42, step), hexa(25, .2, 14 + (100 - step) * .9)
    hue, sat, light, chroma, alpha = parts(step)                              # kept: the same colour, as light or as dark as a neutral would be
    turned = dark_light(light)
    return step[:7] if len(step) > 4 else '#' + ''.join(c * 2 for c in step[1:4]), hexa(hue, sat * (.55 if light > 80 else .8), turned + (6 if light > 80 else 0))


def name(family, step, alpha, shadow):
    base = f'--{family}-{step}' if family != 'keep' else '--hue-' + (step[1:7] if len(step) > 4 else ''.join(c * 2 for c in step[1:4]))
    return base + (f'-{"s" if shadow else "a"}{alpha}' if alpha else '')


def values(family, step, alpha, shadow):
    light, dark = pair(family, step)
    if not alpha: return light, dark
    if shadow: return light + alpha, '#000000' + '%02x' % min(255, round(int(alpha, 16) * 1.6))      # a shadow stays dark in the dark mode, and stronger
    if parts(light)[2] < 30: return light + alpha, '#000000' + '%02x' % min(0xb3, round(int(alpha, 16) * 1.15))   # so does a veil over the page
    return light + alpha, dark + alpha


def retone(css):
    """The stylesheet with tokens for colours, and the tokens it uses."""
    used = {}
    if START in css:
        block = css[css.index(START):css.index(END) + len(END)]
        for m in re.finditer(r'(--(sand|walnut|hue)-(\w+?)(?:-([as])(\w\w))?):light-dark', block):       # a token's name says all: its values are worked out again
            family, step = ('keep', '#' + m.group(3)) if m.group(2) == 'hue' else (m.group(2), int(m.group(3)))
            used[m.group(1)] = values(family, step, m.group(5) or '', m.group(4) == 's')
        css = css.replace(block, '')

    def declaration(m):
        prop, value = m.group(1), m.group(2)
        if prop in ('fill', 'stroke', 'stop-color') or prop.startswith('--sand') or prop.startswith('--walnut') or prop.startswith('--hue'): return m.group(0)
        shadow = 'shadow' in prop or 'drop-shadow' in value

        def colour(c):
            family, step, alpha = token(c.group(0), prop)
            n = name(family, step, alpha, shadow)
            used[n] = values(family, step, alpha, shadow)
            return f'var({n})'
        return prop + ':' + HEX.sub(colour, value)
    # comments are left alone: a colon and the word black in one would read as a declaration
    css = ''.join(part if part.startswith('/*') else re.sub(r'([\w-]+)\s*:\s*([^;{}]+)(?=[;}])', declaration, part) for part in re.split(r'(/\*.*?\*/)', css, flags=re.S))
    order = lambda n: (0 if '-sand-' in n else 1 if '-walnut-' in n else 2, -int(re.search(r'-(\d+)', n).group(1)) if '-hue-' not in n else 0, n)
    for m in re.finditer(r'var\((--(sand|walnut|hue)-(\w+?)(?:-([as])(\w\w))?)\)', css):                 # a token written by hand: its name says its values too
        family, step = ('keep', '#' + m.group(3)) if m.group(2) == 'hue' else (m.group(2), int(m.group(3)))
        used.setdefault(m.group(1), values(family, step, m.group(5) or '', m.group(4) == 's'))
    names = sorted((n for n in used if f'var({n})' in css), key=order)
    plain = ''.join(f'{n}:{used[n][0]};' for n in names)
    both = ''.join(f'{n}:light-dark({used[n][0]},{used[n][1]});' for n in names)
    block = (f'{START}\n:root{{{plain}}}\n@supports (color:light-dark(#fff,#000)){{:root{{color-scheme:light dark;{both}}}\n'
             f':root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}}}\n{END}')
    return block + css, used


def main():
    page = Path(sys.argv[1]); text = page.read_text(encoding='utf-8')
    start = text.index('<style>') + 7; end = text.index('</style>', start)
    css, used = retone(text[start:end])
    if '--report' in sys.argv:
        for n, (a, b) in used.items(): print(n, a, b)
        print(len(used), 'tokens'); return
    page.write_text(text[:start] + css + text[end:], encoding='utf-8')
    print(page.name, len(used), 'tokens,', len(HEX.findall(re.sub(re.escape(START) + '.*?' + re.escape(END), '', css, flags=re.S))), 'plain colours left')


if __name__ == '__main__': main()

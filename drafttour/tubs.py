"""A bathtub that stands free, with a tap on the floor behind it, and the clear coloured glass that it and a basin can be made of."""
import math
import re

HEIGHT = (450, 750, 580)                                  # lowest, highest and usual, as in basics.py
LEAST = 1300, 700                                         # the long and the short side, in mm
METALS = 'chrome', 'black', 'brass'
BACK = 140                                                # behind the tub, for its tap
COLOUR = re.compile(r'#[0-9a-fA-F]{6}')


def problem(o, kind, w, l, plain):
    """What is wrong with the size of a tub or the glass of a piece, or nothing. plain: drawn here, without a model."""
    if 'tint' in o:
        if kind not in ('tub', 'basin') or not plain: return 'tint is the colour of clear glass, for a tub or a basin without a model'
        if not isinstance(o['tint'], str) or not COLOUR.fullmatch(o['tint']): return 'tint needs a colour such as "#b5651d"'
        if kind == 'basin' and w < 750 and o.get('design') != 'vanity': return 'tint needs a bowl on a worktop: make the washbasin 750 mm wide or more, or give it design: vanity'
    if kind == 'tub' and plain:
        if max(w, l) < LEAST[0] or min(w, l) < LEAST[1]: return f'a tub needs {LEAST[0]} mm or more one way and {LEAST[1]} the other'
        if 'metal' in o and o['metal'] not in METALS: return f'metal must be {" or ".join(METALS)}'


def ring(w, l, less=0, n=48):
    """The edge of the tub on the plan, y up and the wall at the top: a rounded oval. less: this much inside it."""
    a, b, sign = w / 2 - less, (l - BACK) / 2 - less, lambda v: (v > 0) - (v < 0)
    turn = [(math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)) for i in range(n)]
    return [(a * sign(c) * abs(c) ** (2 / 2.5), b * sign(s) * abs(s) ** (2 / 2.5) - BACK / 2, 0) for c, s in turn]


def mark(o):
    """The tap and the glass in the name of a block: _TBL or _TBR, and _I with the colour."""
    return (f'_T{o["metal"][:2].upper()}' if o.get('metal') else '') + (f'_I{o["tint"][1:].upper()}' if o.get('tint') else '')


def written(name):
    """The settings of such a name, as the plan writes them."""
    metal, tint = re.search(r'_T(BL|BR)(?=_|$|\$)', name), re.search(r'_I([0-9A-F]{6})(?=_|$|\$)', name)
    return (f', metal: {dict(BL="black", BR="brass")[metal[1]]}' if metal else '') + (f', tint: "#{tint[1].lower()}"' if tint else '')

"""Validate the project price book and select the public portion for a packet."""
import math
import re
from decimal import Decimal

from . import joinery


def validate(settings):
    fields = {'delivery', 'installation', 'other', 'budget', 'contingency', 'tax'}
    allowed = fields | {'currency', 'prices', 'share', 'cabinets'}
    if not isinstance(settings, dict) or set(settings) - allowed:
        raise ValueError('expected settings from ' + ', '.join(sorted(allowed)))
    currency = settings.get('currency', 'USD')
    if not isinstance(currency, str) or not re.fullmatch('[A-Z]{3}', currency):
        raise ValueError('currency must be a three-letter code such as USD')
    for key in ('share', 'cabinets'):
        if type(settings.get(key, False)) is not bool:
            raise ValueError(f'{key} must be true or false')

    def check(key, amount, limit=99999999.99):
        if (type(amount) not in (int, float) or not 0 <= amount <= limit or not math.isfinite(amount)
                or Decimal(str(amount)).normalize().as_tuple().exponent < -2):
            raise ValueError(f'{key} must be between 0 and {limit} with up to two decimals')

    for key in fields & settings.keys():
        check(key, settings[key], 100 if key in ('tax', 'contingency') else 99999999.99)
    prices = settings.get('prices', {})
    if not isinstance(prices, dict):
        raise ValueError('prices must map model or type names to amounts')
    for key, price in prices.items():
        if not isinstance(key, str) or not re.fullmatch(r'(model|type|unit):\S.*', key):
            raise ValueError('use price keys such as model:armchair, type:sofa or unit:base_unit 600')
        check(key, price)


def parts(settings, floor, item):
    """[key, quantity] of what one item adds to the estimate: itself, or its cabinets when kitchens are priced by cabinet."""
    if settings.get('cabinets') and item.opts.get('units') and not item.model: return joinery.prices(item, floor.path.parent)
    return [['model:' + item.model if item.model else 'type:' + item.type, 1]]


def public(settings, floors):
    if not settings.get('share'):
        return None
    used = {key for f in floors for i in f.items for key, _ in parts(settings, f, i)}
    result = {k: settings[k] for k in ('currency', 'delivery', 'installation', 'other', 'contingency', 'tax') if k in settings}
    result['prices'] = {k: v for k, v in settings.get('prices', {}).items() if k in used}
    return result

"""Validate the project price book and select the public portion for a packet."""
import math
import re
from decimal import Decimal


def validate(settings):
    fields = {'delivery', 'installation', 'other', 'budget', 'contingency', 'tax'}
    allowed = fields | {'currency', 'prices', 'share'}
    if not isinstance(settings, dict) or set(settings) - allowed:
        raise ValueError('expected settings from ' + ', '.join(sorted(allowed)))
    currency = settings.get('currency', 'USD')
    if not isinstance(currency, str) or not re.fullmatch('[A-Z]{3}', currency):
        raise ValueError('currency must be a three-letter code such as USD')
    if type(settings.get('share', False)) is not bool:
        raise ValueError('share must be true or false')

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
        if not isinstance(key, str) or not re.fullmatch(r'(model|type):\S.*', key):
            raise ValueError('use price keys such as model:armchair or type:sofa')
        check(key, price)


def public(settings, floors):
    if not settings.get('share'):
        return None
    used = {'model:' + i.model if i.model else 'type:' + i.type for f in floors for i in f.items}
    result = {k: settings[k] for k in ('currency', 'delivery', 'installation', 'other', 'contingency', 'tax') if k in settings}
    result['prices'] = {k: v for k, v in settings.get('prices', {}).items() if k in used}
    return result

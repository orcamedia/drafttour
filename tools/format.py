"""Which settings and values a plan may have, as the build knows them, and a record of them for each version of the format.

    python tools/format.py            says what changed since the record
    python tools/format.py --write    writes the record, once drafttour/ids.py has a new version for what changed

A plan says which format it is written in (`schema`), and an older DraftTour asks for an update when that number is higher than
its own. Without a new number it would say "unknown setting" about a plan that is fine. tests/test_ids.py compares
tests/plan-format.json with the code, so a new setting without a new version does not pass.

Covered are the tables of settings and values below. Not covered are words that stand in the middle of the code, such as the
shapes of stairs, the limits of sizes, and the models of the library. Raise the version for new words of that kind by hand.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from drafttour import arches, brand, cabinets, curtains, doors, ids, languages, lifts, lights, model, openings, outside, parametric, photofinish, pools, railings, showers, symbols, tilings, tubs, wall_finishes, walllights

RECORD = ROOT / 'tests/plan-format.json'


def known():
    """{what: its settings or values, in the order of the alphabet}"""
    tables = {
        'arches': arches.SHAPES, 'brand': brand.KEYS,
        'cabinet boards': cabinets.BOARDS, 'cabinet colours': cabinets.COLOURS, 'cabinet handles': cabinets.HANDLES, 'cabinet look': cabinets.LOOK, 'cabinet joined': cabinets.JOINED, 'cabinet limits': cabinets.LIMITS,
        **{f'cabinet {unit}': fronts for unit, fronts in cabinets.WITH.items()},
        'curtain kinds': curtains.KINDS, 'curtains': curtains.KEYS, 'sliding doors': doors.KINDS, 'ids': ids.NAMES, 'languages': languages.CODES, 'lifts': lifts.KEYS,
        'ceiling lights': lights.STYLES, 'items': symbols.SYMBOLS, 'fittings': model.FITTINGS, 'services': model.SERVICES, 'service points': model.POINTS, 'materials': model.MATERIALS,
        'light tones': model.TONES, 'light directions': model.SHINES, 'lighting': model.LIGHT_DEFAULTS, 'sales plan units': model.SALES_UNITS,
        'window panes': openings.KEYS, 'window opens': openings.OPENS, 'window glass': openings.GLASS,
        'outside roofs': outside.ROOFS, 'outside roof covers': outside.COVERS, 'outside grounds': outside.GROUNDS, 'outside pools': pools.FORMS, 'outside pool corners': pools.CORNERS, 'outside pool steps': pools.ENTRIES, 'outside fences': outside.FENCES, 'outside gate leaves': outside.LEAVES, 'outside plants': outside.PLANTS, 'outside lights': outside.LIGHTS, 'outside walls': outside.WALLS,
        'made to measure': parametric.FAMILIES, **{f'made to measure {name}': settings for name, settings in parametric.FAMILIES.items()}, 'made to measure finishes': parametric.FINISHES, 'made to measure strips': parametric.STRIPS, 'made to measure look': [*parametric.LOOK, *parametric.MADE],
        'fabrics': photofinish.COVERS, 'cabinet finishes': photofinish.CABINETS, 'worktop and splashback finishes': photofinish.TOPS, 'photo finishes': photofinish.KINDS, 'tiles in two colours': tilings.KINDS, 'railings': railings.TYPES, 'shower metals': showers.METALS, 'tub metals': tubs.METALS, 'door reliefs': doors.RELIEFS,
        'wall finishes': wall_finishes.KINDS, 'wall finish patterns': wall_finishes.PATTERNS, 'wall finish tiles': wall_finishes.TILES, 'wall finish edges': wall_finishes.EDGES, 'wall finish corners': wall_finishes.CORNERS,
        'wall light metals': walllights.METALS, 'wall light directions': walllights.SHINES,
    }
    tables |= {f'settings of {kind}': words.split() for kind, words in model.KEYS.items()}
    tables |= {f'settings of outside {kind}': words.split() for kind, words in outside.KEYS.items()}
    return {name: sorted(set(map(str, words))) for name, words in sorted(tables.items())}


def changes(was, now):
    """In words, one line for each table that differs."""
    out = []
    for name in sorted({*was, *now}):
        new, gone = sorted({*now.get(name, ())} - {*was.get(name, ())}), sorted({*was.get(name, ())} - {*now.get(name, ())})
        if new or gone: out.append(f'{name}: ' + ', '.join([*('+' + w for w in new), *('-' + w for w in gone)]))
    return out


def problem(record, now=None, schema=None):
    """What has to be done before the record and the code agree, or ''."""
    now, schema = known() if now is None else now, ids.SCHEMA if schema is None else schema
    diff = changes(record['known'], now)
    if diff and schema <= record['schema']:
        return ('What a plan may say has changed, but the version of its format has not:\n  ' + '\n  '.join(diff) +
                f'\nAdd version {record["schema"] + 1} to VERSIONS in drafttour/ids.py, set PLAN_SCHEMA in drafttour/editor/ids.js to it, then run python tools/format.py --write')
    if diff or schema != record['schema']:
        return 'The record of the format is behind:\n  ' + '\n  '.join(diff or [f'version {record["schema"]}, and the code has {schema}']) + '\nRun python tools/format.py --write'
    return ''


def main():
    record = json.loads(RECORD.read_text(encoding='utf-8')) if RECORD.is_file() else dict(schema=0, known={})
    said = problem(record)
    if '--write' not in sys.argv[1:]:
        print(said or f'Version {ids.SCHEMA}: the record is up to date'); return bool(said)
    if changes(record['known'], known()) and ids.SCHEMA <= record['schema']: print(said); return 1
    RECORD.write_text(json.dumps(dict(schema=ids.SCHEMA, known=known()), indent=1) + '\n', encoding='utf-8')
    print(f'Written: version {ids.SCHEMA}'); return 0


if __name__ == '__main__':
    sys.exit(main())

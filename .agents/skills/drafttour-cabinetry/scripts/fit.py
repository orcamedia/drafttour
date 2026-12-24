"""Work out the place that rows of units need, and where every unit stands on the plan.

  fit.py plan.yaml            every kitchen or cabinet that is a list of units, on every floor
  fit.py plan.yaml --item 3   only the third entry under items

For each one it prints the place that gives every unit exactly the width you wrote ("at"), how much the place in the plan
stretches them, and the position of each unit in mm. It also says when a row above is too wide, and when a wall cabinet closes a corner. The corner at the back, at the left end as you face the units, stays
where it is. It never changes the plan.
"""
import argparse
import math
from pathlib import Path
import sys

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from drafttour import cabinets, model, models                # noqa: E402

TURN = dict(down=0, right=1, up=2, left=3)
SIDES = 'left', 'right'


def read(item, home):
    """The item with its units as [name, width, settings], as DraftTour reads them."""
    if wrong := cabinets.settings(item):
        raise ValueError(wrong)
    units = lambda q: {name: models.row(q[key], home)[1] for key, name in (('model', 'units'), ('above', 'above')) if q.get(key) is not None}
    opts = {k: v for k, v in item.items() if k not in ('model', 'above', *SIDES, 'island')} | units(item)
    for k in (*SIDES, 'island'):
        if k in item:
            opts[k] = {q: v for q, v in item[k].items() if q not in ('model', 'above')} | units(item[k])
    return opts


def needs(opts, deep):
    """How wide and how deep the place has to be, in front of the back wall."""
    total = lambda units: sum(u[1] for u in units)
    if 'island' in opts:
        return max(total(opts['units']), total(opts['island'].get('units') or [])) + 2 * cabinets.island(deep, opts)[0], deep
    sides = [k for k in SIDES if k in opts]
    if not sides:
        return total(opts['units']), deep
    return (total(opts['units']) + sum(cabinets.corner(opts, k)[0] + opts[k].get('overhang', 0) for k in sides),
            cabinets.corner(opts, sides[0])[1] + max(total(opts[k]['units']) for k in sides))


def place(at, face, wide, deep):
    """The rectangle of that size with the same back and the same left end."""
    x0, y0, x1, y1 = at
    return dict(down=[x0, y0, x0 + wide, y0 + deep], up=[x1 - wide, y1 - deep, x1, y1],
                left=[x1 - deep, y0, x1, y0 + wide], right=[x0, y1 - wide, x0 + deep, y1])[face]


def standing(at, face, wide, deep, opts):
    """(run, row, name, x0, y0, x1, y1, settings) of every unit. Wall units are as deep as DraftTour makes them."""
    a, mid = TURN[face] * math.pi / 2, ((at[0] + at[2]) / 2, (at[1] + at[3]) / 2)
    legs = cabinets.legs(wide, deep, opts) if cabinets.joined(opts) else [dict(side='main', units=opts['units'], w=wide, l=deep, tall=deep, x=0, z=0, turn=0)]
    for q in legs:
        for row, units in (('base', q['units']), ('above', (opts if q['side'] == 'main' else opts.get(q['side'], {})).get('above') or [])):
            x = -q['w'] / 2
            for name, width, *made in units:
                front = -q['l'] / 2 + (legs[0]['l'] * 350 / 600 if row == 'above' else q['tall'] if name in cabinets.TALL else q['l'])
                if name:
                    ends = [cabinets.turned(q, *p) for p in ((x, -q['l'] / 2), (x + width, front))]
                    page = [(mid[0] + u * math.cos(a) + v * math.sin(a), mid[1] - u * math.sin(a) + v * math.cos(a)) for u, v in ends]
                    yield (q['side'], row, name, *(round(f(p[k] for p in page)) for f in (min, max) for k in (0, 1)), made[0] if made else {})
                x += width


def report(label, item, home, out=print):
    at, face = item['at'], item.get('face', 'down')
    opts = read(item, home)
    w, d = at[2] - at[0], at[3] - at[1]
    have = (w, d) if face in ('down', 'up') else (d, w)
    want = needs(opts, have[1])
    if 'island' in opts:
        if wrong := cabinets.island_problem(*want, opts):
            raise ValueError(wrong)
        end, over, back, front = cabinets.island(want[1], opts)
        out(f'  island: cabinets {front:g} deep at the front' + (f', {back:g} at the back' if back else '') + f', worktop {over:g} past the back, closed ends {end:g} thick')
        if hood := cabinets.island_hood(*want, opts):
            out(f'  hood: {hood[2]:g} wide and {hood[3]:g} deep, from {cabinets.HOOD} above the floor up to the ceiling')
        if bar := cabinets.raised(want[1], opts):
            out(f'  raised bar: {bar[1]:g} deep with its top at {opts["island"]["bar"]:g}, and {want[1] - bar[0]:g} of worktop in front of it')
        both = [sum(u[1] for u in q) for q in (opts['units'], opts['island'].get('units') or []) if q]
        if len(both) > 1 and abs(both[0] - both[1]) > 1:
            out(f'  WRONG: the units at the front are {both[0]:g} wide together and those at the back {both[1]:g}. Make them equal, or the shorter side is stretched')
    exact = [round(v, 1) for v in place(at, face, *want)]
    out(f'{label}, face: {face}')
    out(f'  needs {want[0]:g} along its back and {want[1]:g} out from it. The plan gives {have[0]:g} and {have[1]:g}')
    out('  at: ' + str([int(v) if v == int(v) else v for v in exact]) + ('   as in the plan' if all(abs(a - b) < 1 for a, b in zip(exact, at)) else '   write this to keep every width as written'))
    for side in ('main', *(k for k in SIDES if k in opts)):
        run = opts if side == 'main' else opts[side]
        above = run.get('above')
        if not above:
            continue
        over = sum(u[1] for u in above) - sum(u[1] for u in run['units'])
        if over > 1:
            out(f'  WRONG: above on the {side} run is {over:g} wider than the units below it, so the plan will not build')
        for last, corner in (((False, 'left'), (True, 'right')) if side == 'main' else ((side == 'left', side),)):
            end = above[-1 if last else 0]
            if corner in opts and end[0] in ('wall_unit', 'wall_filler') and (not last or over > -1) and (len(end) < 3 or end[2].get('with') != 'open_shelves'):
                out(f'  the wall cabinet of the {side} run at the {corner} corner is carried on into that corner. {"End" if last else "Start"} its above with a gap of 0 to keep the corner open')
    if 'island' in opts and opts['island'].get('units'):
        k = cabinets.fit(*want, opts, dict(main=both[0], back=both[1]))
        opts['units'], opts['island']['units'] = ([[n, w * v, *made] for n, w, *made in q] for q, v in zip((opts['units'], opts['island']['units']), k))
    for side, row, name, x0, y0, x1, y1, made in standing(exact, face, *want, opts):
        extra = ''.join(f' {k}={v}' for k, v in made.items())
        out(f'  {side:5} {row:5} {name:16} x {x0:6} to {x1:6}   y {y0:6} to {y1:6}{extra}')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--item', type=int, help='which entry under items, counted from 1')
    args = parser.parse_args()
    try:
        raw = model.read_yaml(args.plan.read_text(encoding='utf-8'))
        found = 0
        for floor in raw.get('floors') or [raw]:
            for n, item in enumerate(floor.get('items') or [], 1):
                if not isinstance(item.get('model'), list) or args.item not in (None, n):
                    continue
                found += 1
                label = f'item {n} ({item["type"]})' + (f' on {floor["name"]}' if raw.get('floors') else '')
                try:
                    report(label, item, args.plan.parent)
                except (ValueError, models.ModelError) as exc:
                    parser.error(f'{label}: {exc}')
        if not found:
            parser.error('no item with a list of units in model')
    except (OSError, model.PlanError, yaml.YAMLError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()

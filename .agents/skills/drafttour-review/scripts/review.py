"""Measure how well a DraftTour plan works: routes, seats, doors, space in front of things, daylight and exits.

    review.py plan.yaml                       print the findings, most serious first
    review.py a.yaml b.yaml c.yaml            compare layouts side by side
    options: --home DIR  --out DIR (picture and JSON)  --visitors ROOM  --targets targets.yaml  --judge home|work

Everything is measured on the plan, by drafttour/layoutcheck.py. Nothing is a building permit: targets are planning guidance.
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from drafttour import model
from drafttour.layoutcheck import picture, review


def table(results):
    """The measures that matter most, one column for each layout."""
    def row(facts, found):
        F = facts['floors']; seats = [s for f in F for s in f['seats']]; desks = [s for s in seats if s['type'] != 'table']
        rooms = {k: v for f in F for k, v in f['rooms'].items()}
        return {'Problems': sum(o['level'] == 'problem' for o in found), 'Could be better': sum(o['level'] == 'better' for o in found), 'Desks': len(desks),
                'Seats at tables': len(seats) - len(desks), 'Narrowest way to a room': min((v.get('route_seated', 0) for v in rooms.values()), default='-'),
                'Tightest behind a chair': min((s['behind'] for s in seats), default='-'), 'Desks without a window in sight': sum(s['window'] is None or s['window'] > facts['targets']['window']['good'] for s in desks),
                'Desks passed by visitors': max((v.get('desks_passed', 0) for v in rooms.values()), default=0), 'Longest walk out, m': round(max(f['exit_walk'] for f in F) / 1000, 1)}
    rows = [row(*r) for r in results]
    names = [r[0]['name'][:26] for r in results]
    print('| | ' + ' | '.join(names) + ' |\n|---|' + '---|' * len(names))
    for key in rows[0]: print(f'| {key} | ' + ' | '.join(str(r[key]) for r in rows) + ' |')


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('plans', nargs='+', type=Path)
    a.add_argument('--home', type=Path, help='the project folder, when a plan is a copy that lies elsewhere')
    a.add_argument('--out', type=Path, help='a folder for a picture and a JSON file of each plan')
    a.add_argument('--visitors', action='append', help='a room visitors go to (part of its name). Otherwise the meeting rooms')
    a.add_argument('--targets', type=Path, help='a YAML file with targets of your own, in the form of TARGETS')
    a.add_argument('--judge', choices=('home', 'work'), help='which targets to use, when the plan does not say it by itself')
    o = a.parse_args()
    results = []
    try:
        targets = model.read_yaml(o.targets.read_text(encoding='utf-8')) if o.targets else None
        for p in o.plans:
            m = model.load(p, home=o.home)
            results.append(review(m, o.visitors, targets, home=o.judge and o.judge == 'home'))
            if o.out:
                o.out.mkdir(parents=True, exist_ok=True)
                stem = p.stem if p.stem != 'plan' else p.resolve().parent.name
                picture(*results[-1], o.out / f'{stem}-review.png')
                clean = {**results[-1][0], 'floors': [{k: v for k, v in f.items() if k != '_q'} for f in results[-1][0]['floors']]}
                (o.out / f'{stem}-review.json').write_text(json.dumps(dict(measured=clean, findings=results[-1][1]), indent=1), encoding='utf-8')
    except (OSError, ValueError, model.PlanError) as e:
        a.error(str(e))
    if len(results) > 1: table(results)
    for facts, found in results:
        print(f'\n{facts["name"]}')
        for w in facts['warnings']: print('  check:', w)
        for n, x in enumerate(found, 1):
            print(f'  {n:2} {x["level"]:8} {x["floor"] + ": " if x["floor"] else ""}{x["text"]}' + (f' ({x["mm"]}, aim for {"at most " if x["kind"] == "exit" else ""}{x["good"]})' if x['mm'] is not None and x['good'] else ''))
            if x['fix']: print('     ' + ' ' * 9 + x['fix'])
        for x in facts['fine']: print('   +  fine    ', x)


if __name__ == '__main__':
    main()

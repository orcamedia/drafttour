"""Sliding and folding doors: where the leaves stand when open, their rail, and what they need around them.

The result uses the same description as a swinging leaf (a start point, the direction it runs in, its width and the side its
thickness goes to), so viewer/scene.js draws both. The editor has the same sums in editor/walk.js.
"""
KINDS = dict(wall='hangs on the face of the wall', pocket='slides into the wall', panel='glass panels inside the opening')


def slide(kind, at, v, s, firsts, double, glass):
    """s: the side it hangs on. firsts: for each leaf, whether it slides to the top or left end."""
    a, b = (at[1], at[3]) if v else (at[0], at[2])
    lo, hi = (at[0], at[2]) if v else (at[1], at[3])
    mid, half, sign = (lo + hi) / 2, (hi - lo) / 2, sum(s)
    pt = lambda u, t: [mid + sign * t, u] if v else [u, mid + sign * t]        # u along the wall, t out of its middle

    def rect(u0, u1, t0, t1):
        (x0, d0), (x1, d1) = pt(u0, t0), pt(u1, t1)
        return [min(x0, x1), min(d0, d1), max(x0, x1), max(d0, d1)]
    out = dict(leaves=[], arrow=[], park=[], back=[], block=[], rail=None)
    long = (b - a) / len(firsts)
    for first in firsts:
        u, n = (a, 1) if first else (b, -1)
        leaf = lambda u0, t, w, rest, stay=False: out['leaves'].append(dict(h=pt(u0, t), open=[0, n] if v else [n, 0], shut=list(s), w=w, glass=glass, rest=pt(*rest), stay=stay))
        tail, tip = .85 * long, .25 * long
        if kind == 'wall':
            w = long + (30 if double else 60)
            leaf(u - n * w, half + 28, w, (u, half + 28))
            out['park'].append(rect(u - n * w, u, half + 12, half + 80))
            out['back'].append(rect(u - n * w, u, half - 40, half - 2))
        elif kind == 'pocket':                             # a hand's width stays in sight
            leaf(u - n * (long - 100), -22, long, (u, 0))
            out['back'].append(rect(u - n * (long - 100), u, -half, half))
        else:                                              # half of it stays shut, the other half slides in front of that
            w = long / 2 + 20
            leaf(u, -44, w, (u, -44), True)
            leaf(u + n * 60, 0, w, (u + n * (long / 2), 0))
            out['block'].append(rect(u, u + n * (w + 60), -half, half))
            tail, tip = long * .95, long / 2 + 130
        x, y, c = u + n * tip, u + n * tail, n * 70
        out['arrow'] += [[*pt(y, 0), *pt(x, 0)], [*pt(x, 0), *pt(x + c, 50)], [*pt(x, 0), *pt(x + c, -50)]]
    if kind == 'wall':
        ends = [p for q in out['park'] for p in ((q[1], q[3]) if v else (q[0], q[2]))] + ([] if double else [b + 60 if firsts[0] else a - 60])
        out['rail'] = rect(min(ends), max(ends), half + 14, half + 72)
    for q in out['leaves']:
        q['stay'] = bool(q.get('stay'))
    return out


def fold(at, v, s, firsts, glass):
    """Bifold leaves. firsts: for each pair, whether it stacks to the top or left end. Open, they stand in the swing."""
    a, b = (at[1], at[3]) if v else (at[0], at[2])
    lo, hi = (at[0], at[2]) if v else (at[1], at[3])
    face = (hi if sum(s) > 0 else lo)
    along = [0, 1] if v else [1, 0]
    leaves = []
    span = (b - a) / len(firsts)
    wide = span / 2
    for first in firsts:
        u, n = (a, 1) if first else (b, -1)
        shut = [along[0] * n, along[1] * n]
        hinge = [face, u] if v else [u, face]
        leaves.append(dict(h=hinge, open=list(s), shut=shut, w=wide, glass=glass, fold=1, pair=0))
        joint = [hinge[0] + s[0] * wide, hinge[1] + s[1] * wide]
        leaves.append(dict(h=joint, open=[-s[0], -s[1]], shut=shut, w=wide, glass=glass, fold=-1, pair=1))
    return dict(leaves=leaves, arrow=[], park=[], back=[], block=[], rail=None)

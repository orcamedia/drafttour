"""What light is worked out for: the scene as plain numbers, the same for Blender (blender_bake.py) and for Cycles alone (cycles_bake.py).

The scene only blocks and bounces light, except for what is marked free: it is measured, but light passes through it. What is measured is a
separate copy of each surface, held 2 mm off it and pulled in from its edges, so that touching surfaces do not leave black lines.
Only numpy is needed, because Blender runs this file outside the drafttour package.
"""
import json

import numpy as np

W = lambda a: np.stack([a[..., 0], -a[..., 2], a[..., 1]], -1)        # y up -> z up
FULL = [[0, 0], [1, 0], [1, 1], [0, 1]]                               # the corners of a panel, or the part of it that is there
WHITE = .8, .8, .8
GARDEN = dict(watts=14, color=(1, .78, .5), radius=.06)             # a lamp along a path


class Mesh:
    """at: the corners, z up. faces: which of them. color: as light. normals: one for each corner of each face, or None for flat faces.
    uv: likewise, where it is in its picture. style: belongs to the added furniture."""
    def __init__(self, name, at, faces, color, normals=None, uv=None, style=False):
        self.name, self.at, self.faces, self.color, self.normals, self.uv, self.style = name, np.asarray(at, float), faces, tuple(color), normals, uv, style


def linear(h):
    c = np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) / 255
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def bent(panels):
    """Pieces of a curved wall take light as if they were round: their normals turn from one end to the other."""
    if not any('bent' in p for p in panels) or any(len(p.get('cut', FULL)) != 4 for p in panels): return None
    return W(np.array([p['bent'][a] if 'bent' in p else p['n'] for p in panels for a in (0, 1, 1, 0)], float))


def flat_normals(m):
    """The normals of a mesh of triangles, one for each corner of each face."""
    p = m.at[np.array(m.faces)]; n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]); long = np.linalg.norm(n, axis=1, keepdims=True)
    return np.repeat(n / np.where(long, long, 1), 3, 0)


tris = lambda n: np.arange(n).reshape(-1, 3).tolist()
quads = lambda n: np.arange(n).reshape(-1, 4).tolist()


class Scene:
    """solid: what blocks light. atlas, floor, ceil, small: what is measured. lamps, points: the lights. flip: triangles of small that are turned round."""

    def __init__(self, folder, ears):
        """ears(rings) -> triangles of a flat polygon, as numbers of its points. The rings after the first are holes."""
        self.ears = ears
        S = self.data = json.loads((folder / 'scene.json').read_text(encoding='utf-8'))
        self.plan = json.loads((folder / 'plan.json').read_text(encoding='utf-8'))
        self.size, self.mats, self.solid = S['size'], {k: linear(c) for k, c in S['mats'].items()}, []
        self.panels(S)
        self.parts(S, folder)
        self.sheets(S)
        self.lamps = S['lights']                           # warm lamps
        self.points = [W(np.array([x / 1000, y / 1000 + .05, d / 1000])) for x, d, y in self.plan.get('gardenLights', [])]

    def add(self, name, at, faces, color, **more):
        self.solid.append(Mesh(name, at, faces, color, **more))

    def panels(self, S):
        P, size = S['panels'], self.size
        o, u, v, nrm = (np.array([p[k] for p in P]) for k in 'ouvn')
        for g in sorted({p['g'] for p in P}):
            for mt in sorted({p['mat'] for p in P if p['g'] == g}):
                i = [k for k, p in enumerate(P) if p['g'] == g and p['mat'] == mt and not p.get('free')]
                if not i: continue
                q = np.stack([o[i] + u[i] * a[:, None] + v[i] * b[:, None] for a, b in np.array([P[k].get('cut', FULL) for k in i], float).transpose(1, 2, 0)], 1).reshape(-1, 3)
                self.add(f'{g}-{mt}', W(q), quads(len(q)), self.mats[mt], normals=bent([P[k] for k in i]), style=g == 'style')
        q, t = [], []
        for k, p in enumerate(P):
            x, y, w, h, turn = p['lm']
            nu, nv = (h, w) if turn else (w, h)            # pixels along u and along v
            iu, iv = (min(.008, L * .2) / L for L in p['len'])
            f = lambda a, n, i: i + (a * n - .5) / (n - 1) * (1 - 2 * i)      # patch edge -> place on the panel
            if 'patch' in p:                               # a piece of a wall under a curved ceiling: only pixels within it, as those above it would see the sky
                X, Y, wide, high, _ = p['patch']; (su, eu), (sv, ev) = ((x - X, wide), (y - Y, high))[::-1 if turn else 1]
                inner = lambda a, n, start, end, i: (min(max(start + a * (n - 1), i * (n - 1)), end - 1 - i * (n - 1)) - start) / (n - 1)      # not in the corner with the next wall
                for a, b in p.get('cut', FULL):
                    t.append(((x + .5 + (b if turn else a) * (w - 1)) / size, (y + .5 + (a if turn else b) * (h - 1)) / size))
                    a, b = inner(a, nu, su, eu, iu), inner(b, nv, sv, ev, iv)
                    q.append(o[k] + u[k] * a + v[k] * b + nrm[k] * .002)
                continue
            for a, b in p.get('cut', FULL):
                q.append(o[k] + u[k] * f(a, nu, iu) + v[k] * f(b, nv, iv) + nrm[k] * .002)
                t.append(((x + (b if turn else a) * w) / size, (y + (a if turn else b) * h) / size))
        self.atlas = Mesh('atlas', W(np.array(q)), quads(len(q)), WHITE, normals=bent(P), uv=np.array(t))

    def parts(self, S, folder):
        pos = np.fromfile(folder / 'pos.f32', np.float32).reshape(-1, 3)
        nor = np.fromfile(folder / 'nor.f32', np.float32).reshape(-1, 3)
        bins, at = {}, 0
        for p in S['parts']:
            if not p.get('free'): bins.setdefault((p['g'], p['mat']), []).append((at, at + p['n']))
            at += p['n']
        for (g, mt), r in bins.items():
            a = np.concatenate([pos[i:j] for i, j in r])
            self.add(f'{g}-{mt}-parts', W(a), tris(len(a)), self.mats[mt], style=g == 'style')
        tri = pos.reshape(-1, 3, 3).astype(float)
        tn = nor.reshape(-1, 3, 3).mean(1)
        face = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        flip = self.flip = (face * tn).sum(1) < 0          # leaves are measured on the side that faces up
        mid = tri.mean(1, keepdims=True)
        s = mid + (tri - mid) * .8 + tn[:, None] / np.maximum(np.linalg.norm(tn, axis=1), 1e-6)[:, None, None] * .002
        s[flip] = s[flip][:, [0, 2, 1]]
        self.small = Mesh('small', W(s.reshape(-1, 3)), tris(len(pos)), WHITE)

    def sheet(self, name, y, up, color, rings=None, measured=False, bend=None):
        """A flat polygon of the plan. y: its height, or a slope: the height at 0, 0 and what it gains to the right and down the plan."""
        rings = rings or [self.plan['outline']]
        ring = np.array([p for r in rings for p in r], float) / 1000
        h, hx, hd = y if isinstance(y, (list, tuple)) else (y, 0, 0)
        vs = np.column_stack([ring[:, 0], h + hx * ring[:, 0] + hd * ring[:, 1], ring[:, 1]])
        fs = []
        for f in self.ears(rings):
            a, b, c = (ring[i] for i in f)
            cw = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) > 0    # x right, d down
            fs.append(list(f if cw != up else f[::-1]))
        uv = np.array([(ring[i] + .1) / self.data['span'] for f in fs for i in f]) if measured else None
        normals = None
        if bend:                                           # a strip of a curved ceiling takes light as if it were round
            u, v, s, t, a, b = bend[:6]; g = a + (b - a) * np.clip(((ring[:, 0] * u + ring[:, 1] * v) * 1000 - s) / (t - s), 0, 1)
            n = np.column_stack([-u * g, np.ones(len(g)), -v * g]) * (1 if up else -1); n /= np.linalg.norm(n, axis=1)[:, None]
            normals = W(np.array([n[i] for f in fs for i in f]))
        made = Mesh(name, W(vs), fs, color, normals=normals, uv=uv)
        if measured: return made
        self.solid.append(made)

    def around(self, name, ring, low, high, color):
        """Walls up along a ring of the plan, in mm. The heights are in metres."""
        r = np.array(ring, float) / 1000
        for a, b in zip(r, np.roll(r, -1, 0)):
            self.add(name, W(np.array([(a[0], low, a[1]), (b[0], low, b[1]), (b[0], high, b[1]), (a[0], high, a[1])])), [[0, 1, 2, 3]], color)

    def sheets(self, S):
        plan, H, sheet = self.plan, self.plan['ceil'] / 1000, self.sheet
        ceil, wall, boards, earth = self.mats['ceil'], self.mats['wall'], self.mats['floor'], (.35,) * 3
        tilt = lambda p, down=0: [p[0] / 1000 - down, p[1], p[2]]
        below = -plan['slab']['drop'] / 1000 - .02 if plan.get('slab') else 0      # only a floor above another has openings
        for rings in plan['floor']: sheet('slab', 0, True, boards, rings)
        uneven = plan.get('floorLevels', []) + plan.get('treads', [])      # parts of the floor that lie higher or lower, and steps
        for q in uneven:
            for rings in q['polys']: sheet('slab', q['h'] / 1000, True, boards, rings)
        for rings in plan['roof']: sheet('roof', H, False, ceil, rings)
        for s in plan.get('tops', []) + plan.get('caps', []):          # rooms with their own ceiling, and the roof over them
            for rings in s['polys']: sheet('roof', tilt(s['plane']), False, ceil, rings)
        for q in plan.get('open', []):                     # rooms open to the floor above end in a plain box
            top = q['top'] / 1000
            for rings in q['polys']:
                sheet('lid', top, False, ceil, rings)
                for r in rings: self.around('shaft', r, H, top, wall)
        for v in plan['voids']:
            if v.get('open'): sheet('lid', below, True, boards, [v['ring']])       # the floor of an open room lies a storey lower, but a lid here keeps its colour in the light
            else: sheet('lid', below, True, (.4,) * 3, [v['ring']])               # close the stair openings, so that no daylight comes in from the next floor
        for q in (q for q in plan['stairs'] if not q.get('inside')):
            top = q['rise'] / 1000 + 2.3
            sheet('lid', top, False, ceil, [q['hole']])
            self.around('shaft', q['hole'], H, top, wall)
        def one(name, many):                               # one measured sheet, made of several
            first = np.cumsum([0] + [len(m.at) for m in many])
            return Mesh(name, np.concatenate([m.at for m in many]), [[i + n for i in f] for m, n in zip(many, first) for f in m.faces], WHITE, uv=np.concatenate([m.uv for m in many]),
                        normals=np.concatenate([flat_normals(m) if m.normals is None else m.normals for m in many]) if any(m.normals is not None for m in many) else None)
        if uneven: self.floor = one('floor', [sheet('floor', h / 1000 + .002, True, WHITE, rings, True) for h, polys in plan['bare'] for rings in polys])
        else: self.floor = sheet('floor', .002, True, WHITE, measured=True)
        if plan.get('tops') or plan.get('open') or plan.get('skyholes'):           # one measured sheet, made of every ceiling
            many = [sheet('ceil', H - .002, False, WHITE, rings, True) for rings in plan['roof']] + [sheet('ceil', tilt(s['plane'], .002), False, WHITE, rings, True, s.get('bend')) for s in plan.get('tops', []) for rings in s['polys']]
            self.ceil = one('ceil', many)
        else: self.ceil = sheet('ceil', H - .002, False, WHITE, measured=True)
        k, low, pits = 60, S['ground'], plan.get('gardenPits', [])
        if pits: sheet('ground', low, True, earth, [[[-k * 1000, -k * 1000], [k * 1000, -k * 1000], [k * 1000, k * 1000], [-k * 1000, k * 1000]], *(p[0] for _, hi, polys in pits if hi == max(q[1] for q in pits) for p in polys)])
        else: self.add('ground', [(-k, -k, low), (k, -k, low), (k, k, low), (-k, k, low)], [[0, 1, 2, 3]], earth)
        for h, polys in plan.get('gardenLevels', []):      # raised ground, with the walls that hold it. Just under what stands on it, as above
            top = h / 1000 - .005
            for rings in polys:
                sheet('raised', top, True, earth, rings)
                if top < low: continue
                for r in rings: self.around('raised', r, low, top, earth)
        for foot, head, polys in pits:                     # the walls around sunken ground
            for rings in polys:
                for r in rings: self.around('raised', r, foot / 1000 - .005, head / 1000, earth)

    def directions(self):
        """For every pixel of the walls a direction made up for its patch. The denoiser gets it, so that light does not leak between patches."""
        rs, out = np.random.default_rng(1), np.zeros((self.size, self.size, 3), np.float32)
        for p in self.data['panels']:
            x, y, w, h, _ = p.get('patch', p['lm']); e = rs.normal(size=3)
            out[max(y - 1, 0):y + h + 1, max(x - 1, 0):x + w + 1] = e / np.linalg.norm(e)
        return out

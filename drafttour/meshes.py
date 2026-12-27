"""OBJ, STL and PLY models as a .glb, without another program. collection.py uses it for the studio's library.

    read(name, content, files)        what is in the file: a Mesh
    glb(mesh, files, most, pixels)    the .glb, and what there is to tell about it

These formats say little: triangles or faces with more corners, sometimes how light meets them, and for an OBJ its
materials in a .mtl file with the names of pictures. None says which units it was drawn in, so the size decides.
What a file holds is not trusted: it can come from anywhere, and on a team's server from anyone who signs in.
"""
import io
import json
import re
import struct
from types import SimpleNamespace
from urllib.parse import unquote

import numpy as np
import shapely
from PIL import Image
from scipy.sparse import coo_matrix

from . import models

KINDS = '.obj', '.stl', '.ply'
CORNERS = 6_000_000                                        # in one file, so that a small one cannot ask for all the memory
TINY = 1e-30
PLAIN = dict(name='material', colour=(.8, .8, .8), alpha=1., rough=.8, metal=0.)       # what has no material: light grey and matt
OPTIONS = dict(s=3, o=3, t=3, mm=2, bm=1, blendu=1, blendv=1, clamp=1, cc=1, texres=1, imfchan=1, boost=1, type=1)      # of a picture in a .mtl, and how many words each has at most
WORDS = 'blendu', 'blendv', 'clamp', 'cc', 'imfchan', 'type'      # of these the word is not a number


class MeshError(Exception):
    pass


def named(files, name):
    """(the name, the file) that a model names, found by its name alone: a browser hands over files without their folders."""
    name = unquote(str(name)).strip().strip('"').replace('\\', '/').rsplit('/', 1)[-1]
    return name, next((content for other, content in files.items() if other.lower() == name.lower()), None)


def text(raw):
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        return raw.decode('latin-1')


def read(name, content, files):
    """points (n, 3) in the units of the file with y up. For each corner of each triangle its point, its place on the
    picture (or none) and its normal: at (t, 3), uv (t, 3, 2), normal (t, 3, 3). of (t): its material. materials, missing, notes."""
    kind = name[name.rfind('.'):].lower()
    try:
        mesh = dict(zip(KINDS, (obj, stl, ply)))[kind](name, content, files)
    except (ValueError, IndexError, KeyError, TypeError, OverflowError, struct.error):
        raise MeshError(f'this is not {"an" if kind == ".obj" else "a"} {kind[1:].upper()} file that can be read') from None
    if not len(mesh.at):
        raise MeshError('there is nothing to show in it')
    if mesh.at.min() < 0 or mesh.at.max() >= len(mesh.points):
        raise MeshError('it points to corners that do not exist')
    if not np.isfinite(mesh.points[mesh.at]).all() or np.abs(mesh.points[mesh.at]).max() > 1e9:
        raise MeshError('it has corners without a position')
    p = mesh.points[mesh.at]
    face = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    mesh.given = mesh.normal is not None                   # by the file
    if not mesh.given: mesh.normal = np.zeros((*mesh.at.shape, 3))
    own = np.isfinite(mesh.normal).all(-1) & (np.linalg.norm(mesh.normal, axis=-1) > 1e-6)
    mesh.normal = np.where(own[..., None], mesh.normal, smooth(mesh, face))
    mesh.normal /= np.maximum(np.linalg.norm(mesh.normal, axis=-1, keepdims=True), TINY)
    if mesh.uv is not None: mesh.uv = np.nan_to_num(mesh.uv, nan=0, posinf=0, neginf=0).clip(-1e4, 1e4)
    keep = np.linalg.norm(face, axis=1) > 0                # a triangle without an area shows nothing
    if not keep.any():
        raise MeshError('there is nothing to show in it')
    return pick(mesh, keep)


def pick(mesh, keep):
    return SimpleNamespace(**{**vars(mesh), 'at': mesh.at[keep], 'of': mesh.of[keep], 'group': mesh.group[keep], 'normal': mesh.normal[keep], 'uv': None if mesh.uv is None else mesh.uv[keep]})


def smooth(mesh, face):
    """The normals where the file has none: flat, and round within a group of faces that the file calls smooth."""
    out = np.repeat(face[:, None], 3, 1)
    round_ = mesh.group > 0
    if round_.any():
        which = np.stack([mesh.at[round_].ravel(), np.repeat(mesh.group[round_], 3)], 1)
        _, at = np.unique(which, axis=0, return_inverse=True)
        total = np.zeros((at.max() + 1, 3))
        np.add.at(total, at.ravel(), np.repeat(face[round_], 3, 0))
        out[round_] = total[at.ravel()].reshape(-1, 3, 3)
    return out


def made(points, at, of=None, group=None, uv=None, normal=None, materials=None, missing=(), notes=()):
    n = len(at)
    return SimpleNamespace(points=np.asarray(points, float).reshape(-1, 3), at=np.asarray(at, np.int64).reshape(-1, 3), of=np.zeros(n, int) if of is None else np.asarray(of),
                           group=np.zeros(n, int) if group is None else np.asarray(group), uv=uv, normal=normal, materials=materials or [PLAIN], missing=list(missing), notes=list(notes))


def upright(a):
    """From z up, as programs for making things have it, to y up."""
    return np.stack([a[..., 0], a[..., 2], -a[..., 1]], -1)


def split(corners):
    """The triangles of one face, as places in its list of corners. corners: (n, 3)."""
    n = len(corners)
    if n == 3: return [(0, 1, 2)]
    if n == 4:                                             # nearly every face there is: without numpy, which is slow for so few numbers
        first, *rest = corners.tolist()
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = ((q - p for p, q in zip(o, to)) for o, to in ((first, c) for c in rest))
        x, y, z = by * az - bz * ay, bz * ax - bx * az, bx * ay - by * ax
        if x * (cy * bz - cz * by) + y * (cz * bx - cx * bz) + z * (cx * by - cy * bx) >= 0: return [(0, 1, 2), (0, 2, 3)]
        return [(1, 2, 3), (1, 3, 0)]                      # one of its corners points inwards, and this line stays inside
    fan = [(0, i, i + 1) for i in range(1, n - 1)]
    turn = np.cross(corners, np.roll(corners, -1, 0)).sum(0)
    ahead = np.roll(corners, -1, 0) - corners
    if (np.cross(ahead, np.roll(ahead, -1, 0)) @ turn >= 0).all() and n < 64: return fan      # no corner points inwards
    axis = int(np.abs(turn).argmax())
    flat = np.delete(corners, axis, 1)
    place = {tuple(p): i for i, p in enumerate(flat.tolist())}
    if len(place) < n or not np.isfinite(flat).all(): return fan
    shape = shapely.Polygon(flat)
    if not shape.is_valid or not shape.area: return fan
    out = [[place.get(p) for p in t.exterior.coords[:3]] for t in shapely.constrained_delaunay_triangles(shape).geoms]
    if any(i is None for t in out for i in t): return fan
    way = lambda t: np.cross(corners[t[1]] - corners[t[0]], corners[t[2]] - corners[t[0]]) @ turn
    return [t if way(t) >= 0 else t[::-1] for t in out]


# ---------- OBJ

def obj(name, content, files):
    lists = dict(v=[], vt=[], vn=[])
    faces, of, group = [], [], []                          # the corners of each face as (point, place on the picture, normal), from 0. -1: none
    sheets, names, now, soft, corners, seen = [], {}, 0, 0, 0, {}
    for line in re.sub(r'\\\r?\n', ' ', text(content)).splitlines():
        word, _, rest = line.strip().partition(' ')
        if '\t' in word: word, _, rest = line.strip().partition('\t')
        if word in lists:
            lists[word].append(rest)
        elif word == 'f':
            face = []
            for corner in rest.split():
                if corner == '#': break
                got = seen.get(corner)
                if got is None:
                    got = [-1, -1, -1]
                    for k, number in enumerate(corner.split('/')[:3]):
                        if number:
                            i = int(number)
                            got[k] = i - 1 if i > 0 else len(lists[('v', 'vt', 'vn')[k]]) + i
                            if i == 0 or got[k] < 0: raise MeshError('it points to corners that do not exist')
                    if '-' not in corner: seen[corner] = got      # counted from the end, the same words mean another corner later
                face.append(got)
            corners += len(face)
            if corners > CORNERS: raise MeshError('it has too many corners')
            if len(face) > 2:
                faces.append(face); of.append(now); group.append(soft)
        elif word == 'usemtl':
            now = names.setdefault(rest.strip(), len(names) + 1)
        elif word == 's':
            soft = 0 if rest.strip() in ('off', '0', '') else int(rest) if rest.strip().isdigit() else 1
        elif word == 'mtllib':
            sheets.append(rest.strip())
    if not faces: raise MeshError('there is nothing to show in it')

    def numbers(lines, wide):
        a = np.zeros((len(lines), wide))
        for i, line in enumerate(lines):
            some = line.split()[:wide]
            a[i, :len(some)] = [float(q) for q in some]
        return a
    points, places, normals = (numbers(lists[k], n) for k, n in (('v', 3), ('vt', 2), ('vn', 3)))
    tri, own = [], []
    for i, face in enumerate(faces):
        if max(c[0] for c in face) >= len(points): raise MeshError('it points to corners that do not exist')
        for a, b, c in ((0, 1, 2),) if len(face) == 3 else split(points[[c[0] for c in face]]):
            tri.append((face[a], face[b], face[c])); own.append(i)
    tri, own = np.array(tri), np.array(own)
    for k, a in ((1, places), (2, normals)):
        if tri[..., k].max() >= len(a): raise MeshError('it points to corners that do not exist')
    given = lambda k, a: np.where((tri[..., k] >= 0)[..., None], a[tri[..., k]], 0.) if len(a) else None

    known, missing = {}, []
    for sheet in sheets:
        whole = named(files, sheet)                        # one name with spaces in it, or several names
        for q in [whole] if whole[1] is not None else [named(files, s) for s in sheet.split()]:
            if q[1] is not None: known = {**materials(text(q[1])), **known}
            elif re.search(r'\.\w+$', q[0]) or q == whole: missing.append(q[0])
    if not known:
        beside = named(files, name[:-4] + '.mtl')[1]       # called otherwise in the file, as after renaming it
        if beside is not None: known, missing = materials(text(beside)), []
    looks = [PLAIN] + [{**PLAIN, 'name': q[:80], **known.get(q, {})} for q in names]
    uv = given(1, places)
    of = np.array(of)[own]
    if uv is not None:
        for i, look in enumerate(looks):
            turned = look.get('place')
            if turned: uv[of == i] = uv[of == i] * turned[0] + turned[1]
        uv[..., 1] = 1 - uv[..., 1]                        # counted from the lower edge of a picture, and in a .glb from the upper
        uv[tri[..., 1] < 0] = 0
    return made(points, tri[..., 0], of, np.array(group)[own], uv, given(2, normals), looks, missing)


def materials(sheet):
    """What a .mtl says about each material that a .glb can say as well: {name: look}. picture, relief, holes: names of pictures."""
    out, q, ambient = {}, {}, 0
    for line in sheet.splitlines():
        word, _, rest = line.strip().replace('\t', ' ').partition(' ')
        word, rest = word.lower(), rest.strip()
        if word == 'newmtl':
            q, ambient = {}, 0
            out[rest] = q
            continue
        try:
            if word == 'kd':
                some = [float(v) for v in rest.split()[:3]]
                q['colour'] = tuple(float(np.clip(v, 0, 1)) for v in (some * 3 if len(some) == 1 else some)[:3])
                if len(q['colour']) < 3 or not np.isfinite(q['colour']).all(): del q['colour']
            elif word in ('d', 'tr'):
                solid = float(rest.split()[-1])
                solid = solid if word == 'd' else 1 - solid
                if 0 < solid <= 1: q['alpha'] = solid      # nothing to see at all is a program that means it the other way round
            elif word == 'ns': q['rough'] = 1 - (min(max(float(rest), 0), 1000) / 1000) ** .5
            elif word == 'ka': ambient = float(np.clip(np.mean([float(v) for v in rest.split()[:3]]), 0, 1))
            elif word == 'illum' and int(rest) == 3: q.setdefault('metal', ambient)      # as Blender writes it
            elif word == 'pr': q['rough'] = min(max(float(rest), 0), 1)
            elif word == 'pm': q['metal'] = min(max(float(rest), 0), 1)
            elif word in ('map_kd', 'map_d', 'norm', 'map_kn', 'map_bump', 'bump'):
                file, place = picture_name(rest)
                if file: q[dict(map_kd='picture', map_d='holes').get(word, 'relief')] = file
                if file and word == 'map_kd' and place: q['place'] = place
        except (ValueError, IndexError):
            continue                                       # one line that is not understood does not cost the material
    return out


def picture_name(rest):
    """(the picture that a line of a .mtl names, how it is turned and moved or None). The name comes last and may have spaces."""
    words, scale, move = rest.split(' '), [1, 1], [0, 0]
    while words and words[0][:1] == '-' and words[0][1:].lower() in OPTIONS:
        option, some = words.pop(0)[1:].lower(), []
        while words and len(some) < OPTIONS[option] and (option in WORDS or re.fullmatch(r'[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?', words[0], re.I)) and len(words) > 1:
            some.append(words.pop(0))
        if option in 'so' and some:
            got = [float(v) for v in some[:2]]
            (scale if option == 's' else move)[:len(got)] = got
    place = (np.array(scale, float), np.array(move, float)) if (scale, move) != ([1, 1], [0, 0]) else None
    return ' '.join(words).strip(), place


# ---------- STL

def stl(name, content, files):
    n = struct.unpack_from('<I', content, 80)[0] if len(content) >= 84 else -1
    if n >= 0 and len(content) >= 84 + 50 * n and (len(content) == 84 + 50 * n or not content.lstrip()[:5].lower() == b'solid'):
        a = np.frombuffer(content, np.dtype([('normal', '<f4', 3), ('at', '<f4', (3, 3)), ('more', '<u2')]), n, 84)['at'].reshape(-1, 3)
    elif content.lstrip()[:5].lower() == b'solid':         # as text
        a = np.array([line.split()[1:4] for line in content.lower().splitlines() if line.lstrip().startswith(b'vertex')], float).reshape(-1, 3)
        a = a[:len(a) // 3 * 3]
    else:
        raise ValueError
    if len(a) > CORNERS: raise MeshError('it has too many corners')
    if not len(a): raise MeshError('there is nothing to show in it')
    points, at = np.unique(a.astype('<f4') + np.float32(0), axis=0, return_inverse=True)
    return made(upright(points), at.reshape(-1, 3))


# ---------- PLY

NUMBER = dict(char='i1', int8='i1', uchar='u1', uint8='u1', short='i2', int16='i2', ushort='u2', uint16='u2', int='i4', int32='i4', uint='u4', uint32='u4', float='f4', float32='f4', double='f8', float64='f8')


def ply(name, content, files):
    end = re.search(rb'\bend_header[ \t]*\r?\n', content[:65536])
    if content[:3] != b'ply' or not end: raise ValueError
    kind, elements = None, []                              # [name, how many, [(property, number, number of its length or None)]]
    for words in (line.split() for line in content[:end.start()].decode('latin-1').splitlines()):
        if words[:1] == ['format']: kind = words[1]
        elif words[:1] == ['element']: elements.append((words[1], int(words[2]), []))
        elif words[:1] == ['property']:
            elements[-1][2].append((words[4], NUMBER[words[3]], NUMBER[words[2]]) if words[1] == 'list' else (words[2], NUMBER[words[1]], None))
    if kind not in ('ascii', 'binary_little_endian', 'binary_big_endian'): raise ValueError
    order, at = '>' if 'big' in kind else '<', end.end()
    lines = iter(content[at:].splitlines()) if kind == 'ascii' else None
    found = {}
    for element, count, properties in elements:
        if not 0 <= count <= len(content): raise ValueError
        lists = [p for p in properties if p[2]]
        if lines is None and not lists:
            shape = np.dtype([(f'{i} {p[0]}', order + p[1]) for i, p in enumerate(properties)])
            a = np.frombuffer(content, shape, count, at)
            at += count * shape.itemsize
            found.setdefault(element, {p[0]: a[f'{i} {p[0]}'].astype(float) for i, p in enumerate(properties)})
            continue
        rows, same = {p[0]: [] for p in properties}, None
        if lines is None and len(properties) == 1 and count:           # nearly every file: the same number of corners for all
            _, number, length = properties[0]
            n = int(np.frombuffer(content, order + length, 1, at)[0])
            shape = np.dtype([('n', order + length), ('a', order + number, (n,))])
            if count * shape.itemsize <= len(content) - at:
                a = np.frombuffer(content, shape, count, at)
                if (a['n'] == n).all():
                    same, at = a['a'].astype(np.int64) if number[0] != 'f' else a['a'], at + count * shape.itemsize
        if same is not None:
            found.setdefault(element, {properties[0][0]: same})
            continue
        for _ in range(count):
            words = next(lines, b'').split() if lines is not None else None
            for p, number, length in properties:
                if words is not None:
                    n = int(words.pop(0)) if length else 1
                    if not 0 <= n <= len(words): raise ValueError
                    some, words = [float(w) for w in words[:n]], words[n:]
                else:
                    n = 1
                    if length: n = int(np.frombuffer(content, order + length, 1, at)[0]); at += int(length[1])
                    if n < 0: raise ValueError
                    some = np.frombuffer(content, order + number, n, at).tolist(); at += n * int(number[1])
                rows[p].append(some if length else some[0])
        found.setdefault(element, rows)
    points = found['vertex']
    column = lambda *names: next((np.stack([np.asarray(points[q], float) for q in some], -1) for some in names if all(q in points for q in some)), None)
    xyz, normal, uv = column(('x', 'y', 'z')), column(('nx', 'ny', 'nz')), column(('s', 't'), ('u', 'v'), ('texture_u', 'texture_v'))
    faces = next((v for k, v in found.get('face', {}).items() if k in ('vertex_indices', 'vertex_index')), [])
    if not len(faces): raise MeshError('there is nothing to show in it: it has points, and no faces between them' if len(xyz) else 'there is nothing to show in it')
    if isinstance(faces, np.ndarray) and faces.shape[1] == 3: at = faces
    else:
        at = []
        for face in faces:
            face = [int(i) for i in face]
            if len(face) < 3: continue
            if min(face) < 0 or max(face) >= len(xyz): raise MeshError('it points to corners that do not exist')
            at.extend([face[i] for i in t] for t in split(xyz[face]))
        at = np.array(at, np.int64).reshape(-1, 3)
    if len(at) * 3 > CORNERS: raise MeshError('it has too many corners')
    if len(at) and (at.min() < 0 or at.max() >= len(xyz)): raise MeshError('it points to corners that do not exist')
    look, notes = PLAIN, []
    colour = column(('red', 'green', 'blue'), ('r', 'g', 'b'))
    if colour is not None and len(at):
        most = {'u1': 255, 'u2': 65535}.get(next(p[1] for e in elements if e[0] == 'vertex' for p in e[2] if p[0] in ('red', 'r')), 1)
        c = np.nan_to_num(colour[at].reshape(-1, 3).mean(0) / most).clip(0, 1)
        look = dict(PLAIN, colour=tuple(np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)))
        if np.ptp(colour[at].reshape(-1, 3), axis=0).max() > most / 50: notes = ['its many colours became one']
    if uv is not None: uv = np.stack([uv[:, 0], 1 - uv[:, 1]], -1)[at]
    return made(upright(xyz), at, uv=uv, normal=None if normal is None else upright(normal)[at], materials=[look], notes=notes)


# ---------- lighter

def lighter(mesh, most):
    """Fewer triangles: again and again a corner moves onto its neighbour where that changes the shape the least, measured by
    how far the surface leaves the planes it was made of (Garland and Heckbert). Edges of the surface, of a picture and of a
    material keep their line, and no corner gets a new place on the picture, so nothing smears. Many corners go at a time."""
    points, at = np.unique(mesh.points[mesh.at].reshape(-1, 3), axis=0, return_inverse=True)      # what lies in one place is one corner here
    at = at.reshape(-1, 3)
    if len(points) > len(mesh.at) * 2:                     # triangles by themselves, which nothing holds together
        return mesh
    size = np.ptp(points, axis=0).max()
    spots = (points - points.min(0)) / size
    of = np.repeat(mesh.of[:, None], 3, 1)
    picture = np.zeros((*at.shape, 2)) if mesh.uv is None else np.round(mesh.uv, 5)
    own = lambda *more: np.unique(np.concatenate([at[..., None], of[..., None], picture, *more], -1).reshape(-1, 4 + sum(q.shape[-1] for q in more)), axis=0, return_inverse=True)[1].reshape(-1, 3)
    creases = mesh.group.max() == 0 and not mesh.given
    if not creases:
        left, which = fewer(spots, at, own(np.round(mesh.normal, 2)), mesh.normal, most)
        creases = len(left) > most                         # every face has its own normals, and so nothing could move: they are made again
    if creases: left, which = fewer(spots, at, own(), None, most)
    corner = lambda a: a.reshape(-1, a.shape[-1])[which]
    out = SimpleNamespace(**{**vars(mesh), 'points': points, 'at': left, 'of': of.ravel()[which[:, 0]], 'group': mesh.group[which[:, 0] // 3],
                             'uv': None if mesh.uv is None else corner(mesh.uv), 'normal': corner(mesh.normal)})
    if creases: out.normal = creased(points[left], left)
    return out


def fewer(spots, at, own, normal, most):
    """at: the place of each corner of each triangle. own: the same, but with one number for each look that a place has.
    Returns the triangles that are left, and for each of their corners one of the corners in the file that looks so."""
    n = len(spots)
    first = np.zeros(own.max() + 1, int)
    first[own.ravel()] = np.arange(own.size)
    way = None if normal is None else normal.reshape(-1, 3)[first]
    p = spots[at]
    face = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    area = np.linalg.norm(face, axis=1)
    unit = face / np.maximum(area, TINY)[:, None]
    plane = np.concatenate([unit, -(unit * p[:, 0]).sum(1)[:, None]], 1)
    error = np.zeros((n, 4, 4))
    outer = plane[:, :, None] * plane[:, None, :] * area[:, None, None]
    for c in range(3): np.add.at(error, at[:, c], outer)
    a, b = at.ravel(), np.roll(at, -1, 1).ravel()          # a wall along every edge of the surface, of a picture and of a material
    wa, wb = own.ravel(), np.roll(own, -1, 1).ravel()
    low = a < b
    pair, many = np.unique(np.where(low, a, b) * n + np.where(low, b, a), return_inverse=True, return_counts=True)[1:]
    looks = np.unique(np.stack([pair.ravel(), np.where(low, wa, wb), np.where(low, wb, wa)], 1), axis=0)[:, 0]
    edge = (many[pair.ravel()] != 2) | (np.bincount(looks, minlength=len(many))[pair.ravel()] > 1)
    along = spots[b[edge]] - spots[a[edge]]
    side = np.cross(along, np.repeat(unit, 3, 0)[edge])
    long = np.linalg.norm(along, axis=1)
    side /= np.maximum(np.linalg.norm(side, axis=1), TINY)[:, None]
    wall = np.concatenate([side, -(side * spots[a[edge]]).sum(1)[:, None]], 1)
    outer = wall[:, :, None] * wall[:, None, :] * (long ** 2 * 10)[:, None, None]
    for c in (a[edge], b[edge]): np.add.at(error, c, outer)
    full = np.concatenate([spots, np.ones((n, 1))], 1)
    refused, dice = np.zeros(0, int), np.random.default_rng(1)
    for _ in range(200):
        if len(at) <= most: break
        a = at[:, [0, 1, 2, 1, 2, 0]].ravel(); b = at[:, [1, 2, 0, 0, 1, 2]].ravel()
        wa = own[:, [0, 1, 2, 1, 2, 0]].ravel(); wb = own[:, [1, 2, 0, 0, 1, 2]].ravel()
        # every way from a corner to a neighbour, first for each look of the corner by itself
        order = np.argsort(wa * n + b)
        line = wa[order] * n + b[order]
        begin = np.flatnonzero(np.r_[True, line[1:] != line[:-1]])
        some, to = np.diff(np.r_[begin, len(line)]), wb[order]
        torn = np.minimum.reduceat(to, begin) != np.maximum.reduceat(to, begin)
        head = order[begin]
        key, start, e = np.unique(a[head] * n + b[head], return_index=True, return_inverse=True)
        start = head[start]
        many = np.bincount(e, some).astype(int)            # the triangles beside it
        u, v = a[start], b[start]
        # each look of a corner has to find its like beside the edge, or a picture would tear
        there = np.unique(own.ravel(), return_index=True)[1]
        looks = np.bincount(at.ravel()[there], minlength=n)
        rim = np.zeros(n, bool)
        rim[u[many != 2]] = True
        good = (np.bincount(e, torn) == 0) & (np.bincount(e) == looks[u]) & (~rim[u] | (many != 2)) & ~np.isin(key, refused, assume_unique=True)
        if not good.any():
            if not len(refused): break
            refused = np.zeros(0, int); continue
        key, start, u, v, many = key[good], start[good], u[good], v[good], many[good]
        far = ((spots[u] - spots[v]) ** 2).sum(1)
        cost = np.einsum('ij,ijk,ik->i', full[v], error[u] + error[v], full[v]).clip(0) + far ** 2 * 1e-3
        if way is not None: cost += (1 - (way[wa[start]] * way[wb[start]]).sum(1)).clip(0) * far ** 2 * .1
        cost = (cost + 1e-18) * dice.uniform(1, 1.5, n)[u]  # on a flat piece all cost the same, and then hardly any would be the least
        mine = np.full(n, np.inf)                          # the best neighbour of every corner
        np.minimum.at(mine, u, cost)
        best = np.flatnonzero(cost == mine[u])
        best = best[np.unique(u[best], return_index=True)[1]]
        need = (len(at) - most) // 2 + 1
        limit = np.partition(mine[u[best]], min(need * 2, len(best) - 1))[min(need * 2, len(best) - 1)]
        least = mine.copy()                                # and of those only one among neighbours, so that they do not disturb each other
        t = mine[at].min(1)
        for c in range(3): np.minimum.at(least, at[:, c], t)
        take = best[(mine[u[best]] <= least[u[best]]) & (mine[u[best]] <= limit)]
        goes = np.full(n, -1); goes[u[take]] = v[take]
        # no triangle may turn over, and no two sheets may close on each other
        c = np.argmax(goes[at] >= 0, 1); row = np.flatnonzero((goes[at] >= 0).any(1))
        c = c[row]; to = goes[at[row, c]]
        stay = (at[row] != to[:, None]).all(1)
        row, c, to = row[stay], c[stay], to[stay]
        p = spots[at[row]]
        before = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        p[np.arange(len(row)), c] = spots[to]
        after = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        turned = (before * after).sum(1) <= .3 * np.linalg.norm(before, axis=1) * np.linalg.norm(after, axis=1)
        no = np.zeros(n, bool); no[at[row, c][turned]] = True
        net = coo_matrix((np.ones(len(a), np.int32), (a, b)), (n, n)).tocsr(); net.data[:] = 1
        shared = np.asarray(net[u[take]].multiply(net[v[take]]).sum(1)).ravel()
        no[u[take][shared != many[take]]] = True
        refused = np.union1d(refused, key[take][no[u[take]]])
        take = take[~no[u[take]]]
        if not len(take): continue
        take = take[np.argsort(cost[take])][:need]
        goes[:] = -1; goes[u[take]] = v[take]
        np.add.at(error, v[take], error[u[take]])
        becomes = np.arange(own.max() + 1)
        moved = goes[a] == b
        becomes[wa[moved]] = wb[moved]
        own = becomes[own]
        at = np.where(goes[at] >= 0, goes[at], at)
        keep = (at[:, 0] != at[:, 1]) & (at[:, 1] != at[:, 2]) & (at[:, 2] != at[:, 0])
        at, own = at[keep], own[keep]
    return at, first[own]


def creased(p, at):
    """Normals for a surface that has none: round where its faces meet at less than about 35 degrees, and a sharp edge elsewhere."""
    face = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    unit = face / np.maximum(np.linalg.norm(face, axis=1), TINY)[:, None]
    net = coo_matrix((np.ones(at.size, np.int32), (np.repeat(np.arange(len(at)), 3), at.ravel())), (len(at), at.max() + 1)).tocsr()
    around, start = net.T.tocsr().indices, net.T.tocsr().indptr
    corner = at.ravel()
    many = np.diff(start)[corner]
    mine = np.repeat(np.arange(at.size), many)
    other = around[np.repeat(start[corner], many) + np.arange(many.sum()) - np.repeat(np.cumsum(many) - many, many)]
    near = (unit[mine // 3] * unit[other]).sum(1) > .82
    out = np.zeros((at.size, 3))
    np.add.at(out, mine[near], face[other[near]])
    out /= np.maximum(np.linalg.norm(out, axis=1), TINY)[:, None]
    return out.reshape(-1, 3, 3)


# ---------- .glb

def glb(mesh, files, most, pixels):
    """(the .glb, notes). pixels: the most across a picture."""
    lo, hi = (f(mesh.points[mesh.at].reshape(-1, 3), axis=0) for f in (np.min, np.max))
    longest = float((hi - lo).max())
    if not longest > 0: raise MeshError('it has no size')
    # 10 m is longer than nearly anything that stands in a room, and 300 is far more often a chair in mm than a wall in cm
    k, unit = (1, '') if longest <= 10 else (.01, 'centimetres') if longest <= 300 else (.001, 'millimetres')
    notes, had, missing = [f'read as {unit}'] if unit else [], len(mesh.at), list(mesh.missing)
    if had > most:
        mesh = lighter(mesh, int(most * .97))
        notes.append(f'made lighter, from {had:,} to {len(mesh.at):,} triangles')
    notes += mesh.notes
    middle = (lo + hi) / 2 * [1, 0, 1] + lo * [0, 1, 0]    # far from its origin the numbers of a .glb would be too coarse
    blob, views, numbers, pictures, looks, parts = bytearray(), [], [], [], [], []

    def view(raw, **more):
        blob.extend(bytes(-len(blob) % 4))
        views.append(dict(buffer=0, byteOffset=len(blob), byteLength=len(raw), **more))
        blob.extend(raw)
        return len(views) - 1

    def number(a, kind, **more):
        numbers.append(dict(bufferView=view(a.tobytes(), target=34963 if kind == 'SCALAR' else 34962), componentType=5125 if kind == 'SCALAR' else 5126, count=len(a), type=kind, **more))
        return len(numbers) - 1
    kept, unread = {}, set()

    def picture(key, make):
        if key not in kept:
            raw = make()
            if raw:
                pictures.append(dict(bufferView=view(raw), mimeType='image/png' if raw[:4] == b'\x89PNG' else 'image/jpeg'))
            kept[key] = len(pictures) - 1 if raw else None
        return kept[key]

    def opened(name):
        name, raw = named(files, name)
        if raw is None:
            if name not in missing: missing.append(name)
            return None, None
        try:
            im = models.open_image(io.BytesIO(raw), also=('TGA', 'BMP'))
            im.load()
        except (OSError, ValueError, SyntaxError, IndexError, struct.error):
            unread.add(name)
            return None, None
        return im, raw
    for i in np.unique(mesh.of):
        look, mine = mesh.materials[i], mesh.of == i
        pbr = dict(baseColorFactor=[*(round(float(v), 5) for v in look['colour']), round(look['alpha'], 5)], roughnessFactor=round(look['rough'], 4), metallicFactor=round(look['metal'], 4))
        entry = dict(name=look['name'], pbrMetallicRoughness=pbr, doubleSided=True)      # which side is the front, many such files have wrong
        if look['alpha'] < 1: entry['alphaMode'] = 'BLEND'
        if mesh.uv is not None:
            holes = look.get('holes')
            if look.get('picture') or holes:
                shown = picture((look.get('picture'), holes), lambda: painted(opened, look.get('picture'), holes, pixels))
                if shown is not None:
                    pbr['baseColorTexture'] = dict(index=shown)
                    if look.get('picture'): pbr['baseColorFactor'][:3] = [1, 1, 1]
                    if holes: entry.update(alphaMode='MASK', alphaCutoff=.5); pbr['baseColorFactor'][3] = 1
            if look.get('relief'):
                shown = picture(('relief', look['relief']), lambda: relief(opened, look['relief'], pixels))
                if shown is not None: entry['normalTexture'] = dict(index=shown)
        point = (mesh.points[mesh.at[mine]] - middle) * k
        rows = np.concatenate([point, mesh.normal[mine]] + ([mesh.uv[mine]] if mesh.uv is not None else []), -1)
        rows = rows.reshape(-1, rows.shape[-1]).astype('<f4') + np.float32(0)
        rows[:, 3:6] = np.round(rows[:, 3:6], 4)
        own, at = np.unique(rows, axis=0, return_inverse=True)
        a = dict(POSITION=number(own[:, :3], 'VEC3', min=own[:, :3].min(0).tolist(), max=own[:, :3].max(0).tolist()), NORMAL=number(own[:, 3:6], 'VEC3'))
        if mesh.uv is not None: a['TEXCOORD_0'] = number(own[:, 6:], 'VEC2')
        parts.append(dict(attributes=a, indices=number(at.ravel().astype('<u4'), 'SCALAR'), material=len(looks)))
        looks.append(entry)
    g = dict(asset=dict(version='2.0', generator='DraftTour'), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0)], meshes=[dict(primitives=parts)], materials=looks,
             accessors=numbers, bufferViews=views)
    if pictures: g.update(images=pictures, textures=[dict(source=i) for i in range(len(pictures))])
    blob.extend(bytes(-len(blob) % 4))
    g['buffers'] = [dict(byteLength=len(blob))]
    line = json.dumps(g, separators=(',', ':')).encode()
    line += b' ' * (-len(line) % 4)
    if missing:
        few = sorted(set(missing))
        what = 'files' if any(q.lower().endswith('.mtl') for q in few) else 'pictures'
        notes.append(f'without {", ".join(few[:4])}{" and more" * (len(few) > 4)}: choose the {what} together with the model')
    if unread: notes.append(f'without {", ".join(sorted(unread)[:4])}, which could not be read: save the picture as PNG or JPEG')
    return b'glTF' + struct.pack('<II', 2, 28 + len(line) + len(blob)) + struct.pack('<I4s', len(line), b'JSON') + line + struct.pack('<I4s', len(blob), b'BIN\0') + bytes(blob), notes


def written(im, pixels, raw=None):
    """A picture as a .glb may have it. raw: as it came, when nothing has to change."""
    if raw and im.format in ('PNG', 'JPEG') and max(im.size) <= pixels: return raw
    clear = 'A' in im.mode or 'transparency' in im.info
    im = im.convert('RGBA' if clear else 'RGB')
    im.thumbnail((pixels, pixels))
    out = io.BytesIO()
    if clear: im.save(out, 'PNG')
    else: im.save(out, 'JPEG', quality=92)
    return out.getvalue()


def painted(opened, name, holes, pixels):
    """The picture of a material, with the holes that another picture says."""
    im, raw = opened(name) if name else (None, None)
    if not holes: return written(im, pixels, raw) if im else None
    cut, _ = opened(holes)
    if not cut: return written(im, pixels, raw) if im else None
    cut = cut.convert('RGBA').getchannel('A') if 'A' in cut.mode or 'transparency' in cut.info else cut.convert('L')
    im = (im or Image.new('RGB', cut.size, 'white')).convert('RGB')
    im.thumbnail((pixels, pixels))
    im.putalpha(cut.resize(im.size))
    return written(im, pixels)


def relief(opened, name, pixels):
    """A picture of the relief, if it says which way the surface leans: that kind is mostly blue. One of heights is left out."""
    im, raw = opened(name)
    if not im: return None
    r, g, b = np.asarray(im.convert('RGB').resize((32, 32)), float).reshape(-1, 3).mean(0)
    return written(im, pixels, raw) if b > 150 and b > r + 30 and b > g + 30 else None

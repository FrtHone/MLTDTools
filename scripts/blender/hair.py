"""Approximate follow-through for the long, single rear hair chain."""
import numpy as np


def _unit(q):
    return q / np.linalg.norm(q, axis=1, keepdims=True).clip(min=1e-8)


def _mul(a, b):
    u, v = a[:, :3], b[:, :3]
    return np.column_stack((a[:, 3:] * v + b[:, 3:] * u + np.cross(u, v),
                            a[:, 3] * b[:, 3] - (u * v).sum(axis=1)))


def _inverse(q):
    return q * [-1, -1, -1, 1]


def _rotate(q, v):
    t = 2 * np.cross(q[:, :3], v)
    return v + q[:, 3:] * t + np.cross(q[:, :3], t)


def _counter(q, fraction):
    # Blend the inverse rotation with identity on the shortest arc.
    q = np.where(q[:, 3:] < 0, -q, q)
    return _unit(_inverse(q) * fraction + [0, 0, 0, 1 - fraction])


def _smooth(values):
    return np.convolve(np.pad(values, 2, mode='edge'), [1, 2, 3, 2, 1], 'valid') / 9


def add_hair(bones, tracks):
    """Add editable PMX-space keys. Leave authored hair tracks untouched."""
    lookup = {b.name: b for b in bones}
    body = ['グルーブ', '上半身', '上半身2', '首', 'KUBI', '頭']
    hair = [f'hair_ushiro{i}' for i in range(9)]
    chain = body + ['HAIR'] + hair
    if (not all(name in lookup for name in chain)
            or not all(name in tracks for name in body)
            or any(name in tracks for name in hair)
            or any(lookup[b].parent < 0 or bones[lookup[b].parent].name != a
                   for a, b in zip(chain, chain[1:]))):
        return 0
    frames = tracks[body[0]][:, 0]
    if not len(frames) or any(not np.array_equal(tracks[b][:, 0], frames) for b in body):
        return 0
    nape = np.subtract(lookup[hair[0]].pos, lookup['首'].pos)
    shoulder = np.subtract(lookup[hair[1]].pos, lookup['首'].pos)
    if not (nape[1] > 0 > shoulder[1] and shoulder[2] > nape[2] > 0):
        return 0

    pelvis, spine1, spine2, neck, base, face = (_unit(tracks[b][:, 4:]) for b in body)
    spine = _mul(spine1, spine2)
    head = _mul(neck, _mul(base, face))
    # Keep the roots attached. Guide the second link back behind the
    # shoulders in chest space, then convert that displacement to local keys.
    root = _counter(head, 0.20)
    parent = _mul(head, root)
    current = _rotate(head, nape) + _rotate(parent, shoulder - nape)
    shift = 0.86 * (shoulder - current)
    shift[:, 2] += shoulder[2] * (0.28 + 0.30 * np.linalg.norm(head[:, :3], axis=1))

    # The wide side locks share the rear chain. Lift them slightly when
    # either sleeve rises above its resting position.
    lift = np.zeros(len(frames))
    for side in ('左', '右'):
        a, b = side + '肩', side + '腕'
        if not all(k in lookup and k in tracks and np.array_equal(tracks[k][:, 0], frames)
                   for k in (a, b)):
            continue
        span = np.subtract(lookup[b].pos, lookup[a].pos)
        joint, arm = _unit(tracks[a][:, 4:]), _unit(tracks[b][:, 4:])
        sleeve = _rotate(joint, span) + _rotate(_mul(joint, arm), 0.72 * span)
        lift = np.maximum(lift, sleeve[:, 1] - 0.12 * abs(span[0]))
    clearance = _smooth(lift)[:, None] * [0., 0.22, 0.36]

    # A few frames of lag give the ends a small lateral swing on turns.
    # Use relative yaw, not Euler differences across the +/-180 degree seam.
    facing = _mul(pelvis, _mul(spine, head))
    previous = facing[np.maximum(0, np.arange(len(frames)) - 4)]
    turn = _mul(_inverse(facing), previous)
    sway = np.clip(turn[:, 1] * turn[:, 3] * 0.20, -0.065, 0.065)
    roll = np.zeros_like(head)
    roll[:, 2], roll[:, 3] = _smooth(sway), 1

    for index, rotation, offset in (
        (0, root, _rotate(_inverse(head), clearance)),
        (1, _counter(head, 0.74), _rotate(_inverse(parent), shift)),
        (3, _mul(_counter(spine, 0.68), _unit(roll)), np.zeros_like(shift)),
    ):
        tracks[hair[index]] = np.column_stack((frames, offset, rotation))
    return 3

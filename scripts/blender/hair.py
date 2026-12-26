"""Bake editable follow-through on supported rear hair and front braid chains."""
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


def _braid_clearance(targets, tracks, lookup, size, neck_pos):
    # Estimate forearm and hand capsules in chest space. Choose a small bend
    # for the braid as a whole, avoiding independent jumps between links.
    capsules = []
    for side in ('左', '右'):
        arm = [side + name for name in ('肩', '腕', 'ひじ', '手首', '中指１', '中指２', '中指３')]
        if not all(b in lookup and b in tracks and len(tracks[b]) == len(targets[0]) for b in arm):
            continue
        rotation = _unit(tracks[arm[0]][:, 4:])
        point = np.subtract(lookup[arm[0]].pos, neck_pos)
        for i, (a, b) in enumerate(zip(arm, arm[1:])):
            delta = _rotate(rotation, np.subtract(lookup[b].pos, lookup[a].pos))
            if i >= 1:
                capsules.append((point, delta, (.0, .53, .47, .46, .43, .37)[i] * size))
            point = point + delta
            rotation = _mul(rotation, _unit(tracks[b][:, 4:]))
    if not capsules:
        return
    bends = np.array([(0, 0, .11), (-.05, 0, .51), (.19, 0, .43), (-.32, 0, .12),
                      (.33, 0, .17), (-.30, 0, -.12), (.25, 0, -.16),
                      (-.45, 0, .25), (.43, 0, .30)]) * size
    cost = np.broadcast_to(np.sum(bends**2, axis=1) * .02, (len(targets[0]), len(bends))).copy()
    weights = (0, 0, 0, .08, .65, 1.)
    # The final weighted bone extends below its pivot, down to the end marker.
    tip = np.subtract(lookup['hair_tail6'].pos, lookup['hair_tail5'].pos)
    for i, offset in ((3, 0), (4, 0), (5, 0), (5, .48 * tip), (5, .91 * tip)):
        tested = targets[i][:, None, :] + weights[i] * bends + offset
        for point, delta, radius in capsules:
            diff = tested - point[:, None, :]
            line = delta[:, None, :]
            t = np.sum(diff * line, axis=2) / np.maximum(1e-8, np.sum(line * line, axis=2))
            dist = np.linalg.norm(diff - np.clip(t, 0, 1)[:, :, None] * line, axis=2)
            cost += np.maximum(0, radius * 1.12 - dist) ** 2
    bend = bends[np.argmin(cost, axis=1)]
    bend = np.column_stack([_smooth(b) for b in bend.T])
    for i in (3, 4, 5):
        targets[i] += bend * weights[i]


def _front_braid(bones, tracks, lookup, body):
    # A braid that runs over the shoulder (039kon). A rear-hair correction
    # would drag its tip backward through the torso.
    tail = [f'hair_tail{i}' for i in range(7)]
    chain = body + ['HAIR'] + tail
    if (not all(b in lookup for b in chain)
            or not all(b in tracks for b in body)
            or any(b in tracks for b in tail)
            or any(lookup[b].parent < 0 or bones[lookup[b].parent].name != a
                   for a, b in zip(chain, chain[1:]))):
        return 0
    frames = tracks[body[0]][:, 0]
    if not len(frames) or any(not np.array_equal(tracks[b][:, 0], frames) for b in body):
        return 0
    neck_pos = np.asarray(lookup['首'].pos)
    pivot = np.subtract(lookup['頭'].pos, neck_pos)
    rest = np.array([lookup[b].pos for b in tail]) - neck_pos
    if not (rest[0, 2] > 0 > rest[2, 2] > rest[5, 2] and
            rest[2, 1] > 0 > rest[4, 1] and rest[2, 0] > 0):
        return 0

    pelvis, spine, chest, neck, base, face = (_unit(tracks[b][:, 4:]) for b in body)
    parent = _mul(neck, base)
    head = _mul(parent, face)
    origin = _rotate(parent, pivot)
    facing = _mul(_mul(pelvis, _mul(spine, chest)), head)
    turn = _mul(_inverse(facing), facing[np.maximum(0, np.arange(len(frames)) - 4)])
    sway = _smooth(np.clip(turn[:, 1] * turn[:, 3] * .25, -.08, .08))
    size = rest[2, 0]
    lift = np.zeros_like(sway)
    if all(b in tracks and b in lookup and np.array_equal(tracks[b][:, 0], frames)
           for b in ('左肩', '左腕')):
        span = np.subtract(lookup['左腕'].pos, lookup['左肩'].pos)
        shoulder, arm = (_unit(tracks[b][:, 4:]) for b in ('左肩', '左腕'))
        lift = _smooth(np.maximum(0, (_rotate(shoulder, span) + _rotate(_mul(shoulder, arm), span * .70))[:, 1]))

    # Work in chest space. Keep the roots attached, guide the braid over
    # the shoulder, then let the end swing slightly as the dancer turns.
    fractions = (.12, .53, .87, .89, .86, .79)
    targets = []
    for i, fraction in enumerate(fractions):
        pos = rest[i]
        anchor = origin + _rotate(head, pos - pivot)
        target = anchor + fraction * (pos - anchor)
        target[:, 1] += (.0, .47, .72, .38, .12, .04)[i] * (lift + .08 * size)
        target[:, 0] += (.0, .0, -.05, -.21, -.20, -.17)[i] * lift
        target[:, 2] -= (.0, .03, .14, .31, .28, .18)[i] * (lift + .33 * size)
        target[:, 0] += (i / 5) ** 2 * sway * size
        targets.append(target)
    _braid_clearance(targets, tracks, lookup, size, neck_pos)
    parent_q, parent_p, parent_rest = head, origin, pivot
    for i, (target, fraction) in enumerate(zip(targets, fractions)):
        pos = rest[i]
        world_q = _mul(head, _counter(head, fraction))
        inv = _inverse(parent_q)
        local = _rotate(inv, target - parent_p) - (pos - parent_rest)
        tracks[tail[i]] = np.column_stack((frames, local, _mul(inv, world_q)))
        parent_q, parent_p, parent_rest = world_q, target, pos
    return 6


def add_hair(bones, tracks):
    """Add editable PMX-space keys. Leave authored hair tracks untouched."""
    lookup = {b.name: b for b in bones}
    body = ['グルーブ', '上半身', '上半身2', '首', 'KUBI', '頭']
    hair = [f'hair_ushiro{i}' for i in range(9)]
    if hair[0] not in lookup:
        return _front_braid(bones, tracks, lookup, body)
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

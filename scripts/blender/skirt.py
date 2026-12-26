"""Approximate skirt follow for the MLTD rig with editable local rotations."""
import numpy as np


def _swing(samples):
    # Rotate the rest thigh direction (0,-1,0) in the pelvis space. Tracking
    # direction instead of copying the quaternion filters out thigh twist.
    q = samples[:, 4:8]
    q = q / np.maximum(1e-9, np.linalg.norm(q, axis=1, keepdims=True))
    x, y, z, w = q.T
    horiz = 2 * np.column_stack((z*w - x*y, -x*w - y*z))
    down = 1 - 2 * (x*x + z*z)
    length = np.linalg.norm(horiz, axis=1)
    angle = np.arctan2(length, down)
    return horiz * (np.minimum(angle, 1.3) / np.maximum(length, 1e-9))[:, None]


def add_skirt(bones, tracks):
    """Add motion only to unkeyed MLTD skirt roots. Return the track count."""
    legs = ('左足', '右足')
    index = {b.name: i for i, b in enumerate(bones)}
    if not all(n in tracks and n in index for n in legs):
        return 0
    left, right = (tracks[n] for n in legs)
    if not len(left) or not np.array_equal(left[:, 0], right[:, 0]):
        return 0
    hip = bones[index[legs[0]]].parent
    if hip < 0 or bones[index[legs[1]]].parent != hip:
        return 0

    # The standard skirt group has an unanimated transform under the pelvis,
    # and one weighted root per panel. Its child marks the panel direction.
    panels = {}
    for child in bones:
        if child.parent < 0:
            continue
        root = bones[child.parent]
        if root.parent < 0 or not root.name.lower().startswith(('skirt_', 'skrt_')):
            continue
        group = bones[root.parent]
        if group.parent == hip and group.name not in tracks and child.pos[1] < root.pos[1]:
            panels[root.name] = (child.pos[0], child.pos[2])
    if len(panels) < 4:
        return 0
    # The ex017 skirt alternates one- and two-link panels down to the knee.
    # Identify the layout and length, so shorter, single-link skirts keep
    # their original motion and clearance.
    knee_length = (len(panels) == 12 and
                   all(name in index for name in ('skirt_F2', 'skirt_B2', '左ひざ')) and
                   abs(bones[index['skirt_F2']].pos[1] - bones[index['左ひざ']].pos[1])
                   < .05 * abs(bones[index['左足']].pos[1] - bones[index['左ひざ']].pos[1]))
    pos = np.array(list(panels.values()), dtype=float)
    width = np.max(np.abs(pos), axis=0)
    if np.min(width) < 1e-6:
        return 0
    pos /= width
    x, z = (pos / np.maximum(np.linalg.norm(pos, axis=1, keepdims=True), 1e-9)).T
    # Spread the front-to-back gradient around the hem so side panels do not
    # take all of the stretch when one leg lifts.
    z = np.arcsin(.99 * z) / np.arcsin(.99)

    lx, lz = _swing(left).T[:, :, None]
    rx, rz = _swing(right).T[:, :, None]
    # Follow the near thigh laterally. Front and rear panels follow the two
    # limits of the stride, with a small clearance as the feet separate.
    sx = .68 * ((lx + rx) / 2 + (lx - rx) / 2 * x)
    front = np.minimum(lz, rz)
    rear = np.maximum(lz, rz)
    if knee_length:
        # When both thighs rise, the rear hem must still clear the seat.
        front = np.minimum(front, 0)
        rear = np.maximum(rear, 0)
    rear += np.minimum(.03, .15 * np.abs(lz - rz))
    sz = .85 * ((front + rear) / 2 + (rear - front) / 2 * z)
    sz += .05 * (1 - z*z) * x * (lz - rz)
    if knee_length:
        # A small radial opening keeps the inner layer off the thighs.
        sx += .095 * x
        sz += .095 * z

    # A little free movement at rest and a symmetric filter avoid jitter or
    # frame lag. The rotation axis is cross((0,-1,0), (sx,0,sz)).
    v = np.stack((-sz, sx), axis=-1)
    padded = np.pad(v, ((1, 1), (0, 0), (0, 0)), mode='edge')
    v = .2 * padded[:-2] + .6 * v + .2 * padded[2:]
    length = np.linalg.norm(v, axis=-1)
    half = np.clip(length - (.01 if knee_length else .04), 0, .96) * .5
    v *= (np.sin(half) / np.maximum(length, 1e-9))[:, :, None]

    added = 0
    for i, name in enumerate(panels):
        if name in tracks:
            continue
        out = np.zeros((len(left), 8), dtype=float)
        out[:, 0] = left[:, 0]
        out[:, 4] = v[:, i, 0]
        out[:, 6] = v[:, i, 1]
        out[:, 7] = np.cos(half[:, i])
        tracks[name] = out
        added += 1
    return added

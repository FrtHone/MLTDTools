"""Build the Blender camera from MillionDance's native CameraAnimation samples."""

import json
import math
from pathlib import Path

import bpy
from mathutils import Quaternion, Vector


# The focal lengths 35.195, 43.576, 49.0569 and 75.835 mm give horizontal
# fields of view of 60, 50, 45 and 30 degrees on this film back.
SENSOR_WIDTH = 40.64


def _point(sample, name, scale):
    # MillionDance's FixUnityToMmd flips X and Z, then the Blender importer
    # swaps Y and Z. CameraAnimation stores meters, not PMX units.
    return Vector((-sample[name + "X"], -sample[name + "Z"], sample[name + "Y"])) * scale


def _shot_starts(samples):
    starts = {0}
    for i in range(1, len(samples)):
        if samples[i]["Cut"] == samples[i - 1]["Cut"]:
            continue
        # CameraAnimation.GetLowerClampedValue can report the old cut ID
        # exactly on a key. Find the real jump in the two adjacent intervals.
        def jump(k):
            a, b = samples[k - 1], samples[k]
            return sum((a[name + axis] - b[name + axis]) ** 2
                       for name in ("Position", "Target") for axis in "XYZ")

        starts.add(i - 1 if i > 1 and jump(i - 1) > jump(i) else i)
    return starts


def _animate(owner, title, channels, starts):
    action = bpy.data.actions.new(title)
    slot = action.slots.new(owner.id_type, owner.name)
    keys = action.layers.new(title).strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    for name, rows in channels.items():
        for index, values in enumerate(zip(*rows)):
            curve = keys.fcurves.new(name, index=index)
            points = curve.keyframe_points
            points.add(len(values))
            points.foreach_set("co", [n for pair in enumerate(values, start=1) for n in pair])
            for frame, key in enumerate(points, start=1):
                # Hold the last key before each hard cut for subframe evaluation.
                key.interpolation = "CONSTANT" if frame in starts else "LINEAR"
            curve.update()
    owner.animation_data_create()
    owner.animation_data.action = action
    owner.animation_data.action_slot = slot


def import_camera(path, scale):
    """Read camera.json at 60 Hz. Sample frame zero at Blender frame one."""
    scene = bpy.context.scene
    original = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not original:
        raise ValueError(f"No camera samples in {path}")
    fps = scene.render.fps / scene.render.fps_base
    if fps not in (30, 60):
        raise ValueError("MLTD camera requires 30 or 60 fps")
    step = int(60 / fps)
    samples = original[::step]
    starts = {(i + step - 1) // step for i in _shot_starts(original)}
    starts.discard(len(samples))

    locations, rotations, lenses = [], [], []
    for i, sample in enumerate(samples):
        position = _point(sample, "Position", scale / 0.08)
        forward = _point(sample, "Target", scale / 0.08) - position
        focal = sample["FocalLength"]
        if not (forward.length > 1e-7 and focal > 0):
            raise ValueError(f"Invalid camera at frame {i + 1}")
        # Blender cameras look along local -Z. Apply roll in camera space.
        rotation = forward.to_track_quat("-Z", "Y")
        rotation @= Quaternion((0, 0, 1), math.radians(sample["AngleZ"]))
        if rotations and rotations[-1].dot(rotation) < 0:
            rotation.negate()
        locations.append(position)
        rotations.append(rotation)
        lenses.append((focal,))

    lens = bpy.data.cameras.new("MLTD Lens")
    lens.sensor_fit = "HORIZONTAL"
    lens.sensor_width = SENSOR_WIDTH
    lens.clip_start = 0.01
    lens.display_size = 0.1
    camera = bpy.data.objects.new("MLTD Camera", lens)
    scene.collection.objects.link(camera)
    camera.rotation_mode = "QUATERNION"
    _animate(camera, "MLTD Camera", {"location": locations, "rotation_quaternion": rotations}, starts)
    _animate(lens, "MLTD Focal Length", {"lens": lenses}, starts)
    for number, i in enumerate(sorted(starts), 1):
        scene.timeline_markers.new(f"Shot {number:02d}", frame=i + 1)
    scene.camera = camera
    print(f"MLTD Camera: {len(samples)} frames, {len(starts)} shots")
    return camera

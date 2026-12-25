"""Bake MLTD sampled local transforms onto Blender's editable pose bones."""
import bpy
import numpy as np

from character import xyz


class Action:
    def __init__(self, owner, title):
        action = bpy.data.actions.new(title)
        slot = action.slots.new(owner.id_type, owner.name)
        strip = action.layers.new(title).strips.new(type='KEYFRAME')
        self.bag = strip.channelbag(slot, ensure=True)
        owner.animation_data_create()
        owner.animation_data.action = action
        owner.animation_data.action_slot = slot

    def write(self, path, frames, channels, label):
        group = self.bag.groups.get(label) or self.bag.groups.new(label)
        for i, values in enumerate(channels.T):
            curve = self.bag.fcurves.new(path, index=i)
            curve.group = group
            points = curve.keyframe_points
            points.add(len(frames))
            co = np.column_stack((frames, values)).astype(np.float32)
            points.foreach_set('co', co.ravel())
            linear = bpy.types.Keyframe.bl_rna.properties['interpolation'].enum_items['LINEAR'].value
            points.foreach_set('interpolation', np.full(len(frames), linear, dtype=np.int32))
            curve.update()


def animate(model, rig, names, mesh, tracks, shapes, scale):
    end = 1
    if tracks:
        lookup = {bone.name: name for bone, name in zip(model.bones, names)}
        action = Action(rig, 'Dance')
        for name, samples in tracks.items():
            pose = rig.pose.bones[lookup[name]]
            pose.rotation_mode = 'QUATERNION'
            frames = samples[:, 0]
            end = max(end, int(frames[-1]))
            # PMX rest axes coincide with world axes. Blender's rest frame B
            # follows the edit bone. Use B^-1 t and B^-1 Q B in that local basis.
            # For row vectors the inverse is a right multiply by B. Reflection
            # changes the sign of the quaternion vector part, not the scalar.
            basis = np.asarray(pose.bone.matrix_local.to_3x3())
            t = (xyz(samples[:, 1:4]) * scale) @ basis
            q = np.column_stack((samples[:, 7], -xyz(samples[:, 4:7]) @ basis))
            q /= np.linalg.norm(q, axis=1)[:, None]
            if not np.all(np.isfinite(q)) or not np.all(np.isfinite(t)):
                raise ValueError(f'Invalid bone transform on {name}')
            flip = np.sum(q[1:] * q[:-1], axis=1) < 0
            q[1:] *= np.cumprod(np.where(flip, -1., 1.))[:, None]
            if np.max(np.abs(t)) > 1e-7:
                action.write(pose.path_from_id('location'), frames, t, pose.name)
            action.write(pose.path_from_id('rotation_quaternion'), frames, q, pose.name)
    if shapes and mesh.data.shape_keys:
        keys = mesh.data.shape_keys
        facial = Action(keys, 'Expressions & Lip Sync')
        for name, values in shapes.items():
            key = keys.key_blocks.get(name)
            if key is None:
                print('Skipped unmapped expression:', name)
                continue
            if min(values) > 1:
                values[1] = 0.
            rows = np.array(sorted(values.items()))
            key.slider_min = min(0, min(values.values()))
            key.slider_max = max(1, max(values.values()))
            facial.write(key.path_from_id('value'), rows[:, 0], rows[:, 1:], name)
            end = max(end, int(rows[-1, 0]))
    return end

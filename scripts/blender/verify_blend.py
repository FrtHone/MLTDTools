"""Reopen a generated project with Blender in background mode and check its data.

blender -b scene.blend --python-exit-code 1 --python verify_blend.py -- 160 [--s03tmg]
blender -b scene.blend --python-exit-code 1 --python verify_blend.py -- 164 --s03nor
blender -b scene.blend --python-exit-code 1 --python verify_blend.py -- 155 --s03yuk
"""
import sys
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree


def check_scene(cm, sample):
    scene = bpy.context.scene
    mesh, rig = (bpy.data.objects[name] for name in ('Character', 'Rig'))
    assert mesh.parent == rig and mesh.modifiers['Skin'].object == rig
    assert abs(np.ptp([v.co.z for v in mesh.data.vertices]) - cm / 100) < .0001
    assert rig['height_cm'] == cm and scene.unit_settings.system == 'METRIC'
    assert all(v.groups and abs(sum(g.weight for g in v.groups) - 1.) < .01 for v in mesh.data.vertices)
    assert mesh.data.shape_keys and len(mesh.data.uv_layers) == 2
    images = {node.image for mat in mesh.data.materials for node in mat.node_tree.nodes
              if node.type == 'TEX_IMAGE'}
    assert images and all(img.packed_file and min(img.size) > 0 for img in images)
    assert scene.camera and scene.render.fps == 30
    assert not bpy.data.libraries
    print('Model OK:', cm, 'cm,', len(rig.data.bones), 'bones,', len(images), 'packed images')
    if not sample:
        return
    if sample == '--s03yuk':
        assert cm == 155 and len(images) == 9 and len(rig.data.bones) == 204
        assert len(mesh.data.vertices) == 6536 and len(mesh.data.shape_keys.key_blocks) == 39
        assert scene.frame_end == 3820 and len(scene.timeline_markers) == 76
        assert scene.camera.constraints['Height Correction'].target
        groups = 77
    elif sample == '--s03nor':
        from bpy_extras.object_utils import world_to_camera_view
        assert cm == 164 and len(images) == 18 and len(rig.data.bones) == 211
        assert len(mesh.data.vertices) == 9328 and len(mesh.data.shape_keys.key_blocks) == 37
        assert scene.frame_end == 4398 and len(scene.timeline_markers) == 1
        assert scene.camera.constraints['Height Correction'].target
        head = rig.pose.bones['頭']
        for point in (head.head, head.tail):
            p = world_to_camera_view(scene, scene.camera, rig.matrix_world @ point)
            assert p.z > 0 and 0 < p.x < 1 and 0 < p.y < 1, 'Opening preview is off camera'
        groups = 57
    else:
        assert len(images) == 13 and len(rig.data.bones) == 197
        assert len(mesh.data.shape_keys.key_blocks) == 39
        assert scene.frame_end == 4400 and len(scene.timeline_markers) == 65
        groups = 82
    assert scene.frame_start == 1 and scene.camera.name == 'MLTD Camera'
    for owner, count in [(rig, groups), (mesh.data.shape_keys, 32), (scene.camera, 2), (scene.camera.data, 1)]:
        anim = owner.animation_data
        bag = anim.action.layers[0].strips[0].channelbag(anim.action_slot)
        curves = bag.fcurves
        assert curves and all(curve.is_valid for curve in curves)
        if owner == rig:
            assert len(bag.groups) == count
        elif owner == scene.camera:
            assert len({curve.data_path for curve in curves}) == count
        else:
            assert len(curves) == count
    check_dance(scene, mesh, rig, sample)


def skirt_surfaces(mesh, rig):
    # Fixture-specific check on actual deformed vertices, in Blender coordinates.
    # Test only the outer skirt and the thigh/knee skin. Trim the waistband
    # and ankle region. These indices identify material 0 on cb_pr001_051tmg.
    data = mesh.data
    faces = np.array([p.vertices[:] for p in data.polygons])
    pos = np.array([v.co[:] for v in data.vertices]) / rig['meters_per_pmx_unit']
    names = [g.name for g in mesh.vertex_groups]
    skirt = np.array([sum(g.weight for g in v.groups if names[g.group].startswith('skirt_'))
                      for v in data.vertices])
    legs = np.array([p.material_index == 0 for p in data.polygons])
    legs &= (pos[faces, 2].max(axis=1) < 10.8) & (pos[faces, 2].min(axis=1) > 4.3)
    panels = np.all(skirt[faces] > .89, axis=1)

    def subset(mask):
        ids = np.unique(faces[mask])
        idx = np.searchsorted(ids, faces[mask]).tolist()
        return lambda xyz: BVHTree.FromPolygons(xyz[ids].tolist(), idx, all_triangles=True)

    print('Surface triangles:', legs.sum(), 'leg,', panels.sum(), 'skirt')
    assert legs.any() and panels.any()
    return subset(legs), subset(panels)


def check_dance(scene, mesh, rig, sample):
    data = mesh.data
    if sample == '--s03tmg':
        leg_tree, skirt_tree = skirt_surfaces(mesh, rig)
    coords = np.empty((len(data.vertices), 3), dtype=np.float32)
    graph = bpy.context.evaluated_depsgraph_get()
    intersections, eye, mouth, lens, center = [], [], [], [], []
    keys = data.shape_keys.key_blocks
    for frame in range(1, scene.frame_end + 1):
        scene.frame_set(frame)
        mesh.evaluated_get(graph).data.vertices.foreach_get('co', coords.ravel())
        assert np.isfinite(coords).all() and np.max(np.ptp(coords, axis=0)) < 2.5, frame
        if sample == '--s03tmg' and leg_tree(coords).overlap(skirt_tree(coords)):
            intersections.append(frame)
        mouth.append(sum(keys[name].value for name in 'あいうえおん'))
        eye.append(max(keys[a].value + keys[b].value for a, b in (
            ('ウィンク', 'ウィンク２'), ('ウィンク右', 'ｳｨﾝｸ２右'))))
        lens.append(scene.camera.data.lens)
        center.append(rig.pose.bones['センター'].head.y)
    if sample == '--s03tmg':
        print('Intersections:', len(intersections), 'frames, first 10:', intersections[:10])
    elif sample == '--s03yuk':
        # The shared track closes at 108.964 s (Blender frame 3269).
        # The two later vowels at 120.114 s are for separate appeals only.
        assert max(mouth[3264:3268]) > .99, 'Final shared vowel is missing'
        assert max(mouth[3268:]) < .0001, 'Appeal-only lip cues leaked into the ending'
    print('Peak mouth and eyelid weights:', max(mouth), max(eye))
    assert .5 < max(mouth) <= 1.0001 and .5 < max(eye) <= 1.0001
    assert np.ptp(lens) > 20 and np.ptp(center) > 1
    assert not intersections, intersections[:10]
    print(sample[2:], 'dance, camera and face OK')


args = sys.argv[sys.argv.index('--') + 1:]
if not 1 <= len(args) <= 2 or (len(args) == 2 and args[1] not in ('--s03tmg', '--s03nor', '--s03yuk')):
    raise ValueError('Expected height in cm and optionally --s03tmg, --s03nor or --s03yuk')
check_scene(int(args[0]), args[1] if len(args) > 1 else None)

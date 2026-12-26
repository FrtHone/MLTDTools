"""Run via Blender --background --factory-startup --python-exit-code 1."""
import argparse
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from milliondance_data import Model, read_motion
from character import skeleton, character
from animation import animate
from camera import import_camera


def studio(scene):
    scene.unit_settings.system = 'METRIC'
    scene.render.fps, scene.render.fps_base = 30, 1.
    scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
    scene.render.resolution_percentage = 100
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 12
    scene.cycles.use_denoising = False
    scene.view_settings.view_transform = 'Standard'
    scene.world = bpy.data.worlds.new('Studio')
    scene.world.color = (.84, .885, .955)


def study_camera(scene, rig, height):
    """A continuous front view for inspecting the choreography between cuts."""
    data = bpy.data.cameras.new('Study Lens')
    data.type = 'ORTHO'
    data.ortho_scale = height * 2.4
    data.display_size = .14
    camera = bpy.data.objects.new('Study Camera', data)
    scene.collection.objects.link(camera)
    camera.location = (0, -height * 4, height * .56)
    camera.rotation_euler = (1.5707963268, 0, 0)
    if 'センター' in rig.pose.bones:
        follow = camera.constraints.new('COPY_LOCATION')
        follow.target = rig
        follow.subtarget = 'センター'
        follow.use_offset = True
        follow.use_z = False
    return camera


def front_view(scene, mesh, height):
    # Keep the camera available on Numpad 0, but show the entire character by default.
    bpy.context.view_layer.objects.active = mesh
    mesh.select_set(True)
    mesh.parent.select_set(False)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    box = mesh.evaluated_get(depsgraph).bound_box
    center = sum((Vector(corner) for corner in box), Vector()) / 8
    for area in bpy.context.screen.areas:
        if area.type != 'VIEW_3D':
            continue
        view = area.spaces.active
        view.region_3d.view_perspective = 'ORTHO'
        view.region_3d.view_rotation = Vector((0, 1, 0)).to_track_quat('-Z', 'Y')
        view.region_3d.view_location = center
        view.region_3d.view_distance = height * 1.44
        view.shading.type = 'SOLID'
        view.shading.color_type = 'TEXTURE'
        view.shading.light = 'FLAT'
        view.shading.show_specular_highlight = False
        view.shading.show_object_outline = False
        view.overlay.show_floor = False
        view.overlay.show_axis_x = view.overlay.show_axis_y = False
        view.overlay.show_cursor = False
        view.overlay.show_extras = False
        view.overlay.show_relationship_lines = False
        view.overlay.show_outline_selected = False


def main(args):
    if bpy.app.version < (4, 5, 0):
        raise RuntimeError('Blender 4.5 or newer is required')
    model = Model(args.input / 'model.pmx')
    tracks, shapes = read_motion(args.input)
    print(f'MLTD: {len(model.bones)} bones, {len(tracks)} dance channels, {len(shapes)} facial channels')
    if tracks and not args.raw:
        from skirt import add_skirt
        from hair import add_hair
        print('Added skirt tracks:', add_skirt(model.bones, tracks))
        print('Added hair tracks:', add_hair(model.bones, tracks))
    # The launcher uses --factory-startup. Remove its cube, light and camera
    # without resetting Blender a second time or updating the extensions cache.
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError('Run this script through Export-Blender.ps1 in a fresh background process')
    bpy.data.batch_remove(list(bpy.data.objects) + list(bpy.data.collections))
    scene = bpy.context.scene
    studio(scene)
    folder = bpy.data.collections.new(args.input_name)
    scene.collection.children.link(folder)
    # Preserve the exporter's relative character heights. Apply the same unit
    # conversion to the rig, translations and the original camera trajectory.
    y = [p[1] for p in model.verts]
    scale = args.height / 100 / (max(y) - min(y))
    rig, names = skeleton(model, folder, scale)
    mesh = character(model, rig, names, folder, scale)
    rig['height_cm'] = args.height
    rig['meters_per_pmx_unit'] = scale
    end = animate(model, rig, names, mesh, tracks, shapes, scale)
    scene.camera = study_camera(scene, rig, args.height / 100)
    path = args.input / 'camera.json'
    start = 1
    if path.exists():
        camera = import_camera(path, scale, args.height)
        end = max(end, round(camera.animation_data.action.frame_range[1]))
        # An establishing shot can be empty when no stage is supplied.
        from bpy_extras.object_utils import world_to_camera_view
        scene.frame_set(1)
        def visible(point):
            screen = world_to_camera_view(scene, camera, point)
            return screen.z > 0 and .12 < screen.x < .88 and .12 < screen.y < .88

        def in_frame(prefer_head=False):
            head = rig.pose.bones.get('頭')
            if prefer_head and head is not None:
                return visible(head.head) and visible(head.tail)
            focus = Vector((0, 0, args.height / 200))
            if 'センター' in rig.pose.bones:
                focus += rig.pose.bones['センター'].head
            return visible(focus) or (head is not None and visible(head.head))

        if not in_frame():
            # Some long opening shots pan onto the dancer well before the cut.
            # A continuous shot has no next cut. Look for a framed head during
            # the opening pan, keeping the full animation and frame 1 fallback.
            cut = min((m.frame for m in scene.timeline_markers if m.frame > 1), default=None)
            start = cut or 1
            fps = scene.render.fps
            stop = min(cut or end + 1, 1 + fps * (8 if cut else 12))
            for frame in range(1 + fps, stop, fps):
                scene.frame_set(frame)
                if in_frame(prefer_head=cut is None):
                    start = frame
                    break
    scene.frame_start = 1
    scene.frame_end = end if end > 1 else 250
    scene.frame_set(start)
    front_view(scene, mesh, args.height / 100)
    bpy.context.preferences.filepaths.save_version = 0
    result = bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()), compress=True)
    if 'FINISHED' not in result:
        raise RuntimeError(f'Cannot save {args.output}')
    print(f'Blender: {len(mesh.data.vertices)} vertices, {len(mesh.data.polygons)} faces, '
          f'{len(model.textures)} textures, {len(model.morphs)} shape keys, {end} frames')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--height', type=int, required=True)
    parser.add_argument('--input-name', default='MillionDance')
    parser.add_argument('--raw', action='store_true', help='Skip secondary hair and skirt animation')
    main(parser.parse_args(sys.argv[sys.argv.index('--') + 1:]))

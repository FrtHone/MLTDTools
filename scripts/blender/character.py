"""Create an editable MLTD armature, shaded skin and expression keys in Blender."""
from collections import defaultdict

import bpy
import numpy as np
from mathutils import Vector


def xyz(points):
    # Left-handed MMD +Y up to right-handed Blender +Z up, character facing -Y.
    return np.asarray(points, dtype=np.float32)[:, [0, 2, 1]]


def skeleton(model, collection, scale):
    data = bpy.data.armatures.new('MLTD')
    rig = bpy.data.objects.new('Rig', data)
    collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    data.display_type = 'STICK'
    collections = {s: data.collections.new(s) for s in ('Body', 'Hands', 'Hair', 'Skirt', 'Helpers')}
    collections['Helpers'].is_visible = False
    bpy.ops.object.mode_set(mode='EDIT')
    heads = [Vector(pos) for pos in xyz([b.pos for b in model.bones]) * scale]
    children = defaultdict(list)
    for i, bone in enumerate(model.bones):
        children[bone.parent].append(i)
    names = []
    for i, bone in enumerate(model.bones):
        name = bone.name or 'Root'
        edit = data.edit_bones.new(name)
        names.append(edit.name)  # Blender disambiguates repeated, unanimated helper names.
        edit.head = heads[i]
        targets = [bone.tail] if bone.tail >= 0 else children[i]
        targets = [j for j in targets if (heads[j] - heads[i]).length > .0001]
        if targets:
            direction = sum((heads[j] - heads[i] for j in targets), Vector()) / len(targets)
        elif bone.parent >= 0:
            direction = (heads[i] - heads[bone.parent]).normalized() * .025
        else:
            direction = Vector()
        if direction.length < .001:
            direction = Vector((0, 0, .025))
        if name == 'Root':
            direction = Vector((0, -.1, 0))
        if name == 'センター':
            direction = Vector((0, 0, .13))
        if name == '頭':
            direction = Vector((0, 0, .17))
        edit.tail = edit.head + direction
        if not bone.visible or name.endswith('__null') or (i and not heads[i].length and name != 'センター'):
            group = 'Helpers'
        elif name.lower().startswith('hair'):
            group = 'Hair'
        elif name.lower().startswith(('skirt', 'skrt')):
            group = 'Skirt'
        elif '指' in name:
            group = 'Hands'
        else:
            group = 'Body'
        collections[group].assign(edit)
    for i, bone in enumerate(model.bones):
        if bone.parent >= 0:
            data.edit_bones[names[i]].parent = data.edit_bones[names[bone.parent]]
    bpy.ops.object.mode_set(mode='OBJECT')
    return rig, names


def material(source, images):
    mat = bpy.data.materials.new(source.name)
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()

    def node(kind, x, y):
        obj = tree.nodes.new('ShaderNode' + kind)
        obj.location = x, y
        return obj

    def texture(idx, uv_name, y):
        uv = node('UVMap', -1120, y)
        uv.uv_map = uv_name
        tex = node('TexImage', -920, y)
        tex.image = images[idx]
        tree.links.new(uv.outputs[0], tex.inputs[0])
        return tex

    base = texture(source.base, 'UVMap', 320)
    color = base.outputs['Color']
    if source.overlay >= 0:
        layer = texture(source.overlay, 'UVMap' if 'eye' in source.name else 'Highlights', -20)
        mix = node('MixRGB', -600, 250)
        mix.label = 'Highlights'
        tree.links.new(layer.outputs['Alpha'], mix.inputs[0])
        tree.links.new(color, mix.inputs[1])
        tree.links.new(layer.outputs['Color'], mix.inputs[2])
        color = mix.outputs[0]

    # Soft two-tone ramp. Emission keeps the painted colors independent of HDRIs.
    geo = node('NewGeometry', -600, -100)
    dot = node('VectorMath', -390, -100)
    dot.operation = 'DOT_PRODUCT'
    dot.inputs[1].default_value = (-.38, -.5, .78)
    tree.links.new(geo.outputs['Normal'], dot.inputs[0])
    ramp = node('ValToRGB', -160, -100)
    ramp.color_ramp.elements[0].position = .01
    ramp.color_ramp.elements[0].color = (.77, .71, .8, 1.)
    ramp.color_ramp.elements[1].position = .28
    tree.links.new(dot.outputs['Value'], ramp.inputs[0])
    tint = node('MixRGB', 130, 270)
    tint.blend_type = 'MULTIPLY'
    tint.inputs[0].default_value = .32 if 'face' in source.name or 'eye' in source.name else .85
    tree.links.new(color, tint.inputs[1])
    tree.links.new(ramp.outputs[0], tint.inputs[2])
    emit = node('Emission', 340, 270)
    tree.links.new(tint.outputs[0], emit.inputs[0])
    shader = emit.outputs[0]
    if any(s in source.name.lower() for s in ('alp', 'cut', 'rct', 'acc', 'hair', 'eye')):
        transparent = node('BsdfTransparent', 340, 510)
        mix = node('MixShader', 560, 350)
        tree.links.new(base.outputs['Alpha'], mix.inputs[0])
        tree.links.new(transparent.outputs[0], mix.inputs[1])
        tree.links.new(shader, mix.inputs[2])
        shader = mix.outputs[0]
    tree.links.new(shader, node('OutputMaterial', 800, 270).inputs['Surface'])
    tree.nodes.active = base
    return mat


def character(model, rig, names, collection, scale):
    # MillionDance appends duplicate triangles for MMD eye/hair highlights.
    # Composite those textures on the original faces so blinks deform them too.
    materials = [m for m in model.materials if m.base >= 0]
    layers = [m for m in model.materials if m.base < 0]
    highlights = [m for m in materials if 'eye' in m.name or 'hair' in m.name]
    if len(layers) != len(highlights):
        raise ValueError('Unexpected MillionDance highlight layout')
    for target, layer in zip(highlights, layers):
        target.overlay = layer.overlay
    face_count = sum(m.triangles for m in materials)
    # Axis swap reverses handedness. Each duplicate vertex was appended after the base mesh.
    faces = model.faces[:face_count, ::-1]
    count = len(model.verts) - 3 * sum(m.triangles for m in layers)
    if not 0 <= faces.min() <= faces.max() < count:
        raise ValueError('Invalid vertex references in MillionDance mesh')
    coords = xyz(model.verts[:count]) * scale
    data = bpy.data.meshes.new('Character')
    obj = bpy.data.objects.new('Character', data)
    collection.objects.link(obj)
    data.from_pydata(coords.tolist(), [], faces.tolist())
    data.update()
    data.polygons.foreach_set('use_smooth', np.ones(len(faces), dtype=bool))
    data.normals_split_custom_set_from_vertices(xyz(model.normals[:count]).tolist())
    for title, source in [('UVMap', model.uv), ('Highlights', model.uv2)]:
        uv = data.uv_layers.new(name=title)
        values = np.asarray(source, dtype=np.float32)[faces.ravel()]
        values[:, 1] = 1 - values[:, 1]
        uv.data.foreach_set('uv', values.ravel())
    data.uv_layers.active_index = 0
    images = []
    for path in model.textures:
        image = bpy.data.images.load(str(path), check_existing=True)
        image.pack()
        image.filepath = '//tex/' + path.name
        images.append(image)
    for m in materials:
        data.materials.append(material(m, images))
    indices = np.repeat(np.arange(len(materials), dtype=np.int32), [m.triangles for m in materials])
    data.polygons.foreach_set('material_index', indices)
    groups = [obj.vertex_groups.new(name=name) for name in names]
    for i, skin in enumerate(model.skin[:count]):
        for index, weight in skin:
            groups[index].add([i], weight, 'ADD')
    obj.parent = rig
    obj.modifiers.new('Skin', 'ARMATURE').object = rig
    if model.morphs:
        obj.shape_key_add(name='Basis', from_mix=False)
    for name, offsets in model.morphs.items():
        key = obj.shape_key_add(name=name, from_mix=False)
        values = coords.copy()
        for index, x, y, z in offsets:
            if index < count:
                values[index] += np.array((x, z, y)) * scale
        key.data.foreach_set('co', values.ravel())
    obj['source'] = model.credit
    return obj

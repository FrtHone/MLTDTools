"""Regression checks for MillionDance PMX 2.0 model exports (Python 3.9+)."""
import argparse
import io
import math
import struct
import sys
import zlib
from pathlib import Path


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def png_size(path):
    """Verify PNG chunk checksums, image size and complete zlib data for GDI+ output."""
    src = io.BytesIO(path.read_bytes())
    check(src.read(8) == b"\x89PNG\r\n\x1a\n", f"bad PNG signature: {path}")
    data = bytearray()
    width = height = channels = 0
    while True:
        n, kind = struct.unpack(">I4s", src.read(8))
        block = src.read(n)
        crc, = struct.unpack(">I", src.read(4))
        check(zlib.crc32(kind + block) == crc, f"bad PNG CRC: {path} {kind}")
        if kind == b"IHDR":
            width, height, depth, mode, comp, filt, interlace = struct.unpack(">2I5B", block)
            check(0 < width <= 16384 and 0 < height <= 16384 and depth == 8 and
                  mode in (2, 6) and comp == filt == interlace == 0, f"unsupported PNG: {path}")
            channels = 4 if mode == 6 else 3
        elif kind == b"IDAT":
            data.extend(block)
        elif kind == b"IEND":
            break
    stride = width * channels + 1
    scanlines = zlib.decompress(data)
    check(width and len(scanlines) == stride * height and max(scanlines[::stride]) <= 4,
          f"invalid PNG data: {path}")
    return f"{width}x{height}"


def verify(path, src, static, require_sliders=False):
    def read(fmt):
        return struct.unpack("<" + fmt, src.read(struct.calcsize("<" + fmt)))

    def integer():
        return read("i")[0]

    def count(required=False):
        n = integer()
        check(int(required) <= n <= 10_000_000, f"invalid count {n}")
        return n

    def byte(limit=255):
        value = read("B")[0]
        check(value <= limit, f"unexpected byte {value} > {limit}")
        return value

    def string():
        n = count()
        data = src.read(n)
        check(len(data) == n, "truncated string")
        return data.decode("utf-16-le")

    def floats(n):
        v = read(f"{n}f")
        check(all(map(math.isfinite, v)), f"nonfinite float in {v}")
        return v

    def index(size, label, optional=False):
        i = integer()
        check(-int(optional) <= i < size, f"{label} index {i} out of range for {size} entries")
        return i

    check(read("4sfBB") == (b"PMX ", 2., 8, 0), "expected PMX 2.0 UTF-16")
    extra_uv = byte(4)
    check(read("6B") == (4,) * 6, "expected 32-bit indices")
    for _ in range(4):
        string()

    vertices = count(True)
    positions = []
    used_bones = set()
    all_bones = set()
    max_weight_error = 0.
    bad_weights = 0
    bad_normals = 0
    for v in range(vertices):
        positions.append(floats(3))
        bad_normals += abs(math.hypot(*floats(3)) - 1) > .05
        floats(2 + 4 * extra_uv)
        kind = byte(3)
        ids = read(("i", "ii", "4i", "ii")[kind])
        if kind == 0:
            weights = [1.]
        elif kind == 2:
            weights = floats(4)
        else:
            w, = floats(1)
            weights = [w, 1 - w]
            if kind == 3:
                floats(9)
        for bone, w in zip(ids, weights):
            check(-.0001 <= w <= 1.0001, f"vertex {v} weight {w}")
            all_bones.add(bone)
            if w > 0:
                used_bones.add(bone)
        err = abs(math.fsum(weights) - 1)
        max_weight_error = max(max_weight_error, err)
        bad_weights += err >= .01
        floats(1)
    check(not bad_weights, f"{bad_weights} vertices with incorrect skin weights, max error {max_weight_error}")
    bounds = [(min(a), max(a)) for a in zip(*positions)]
    check(all(lo < hi and max(abs(lo), abs(hi)) < 10000 for lo, hi in bounds),
          f"unreasonable bounds {bounds}")
    check(bad_normals < vertices, "no unit normals")

    indices = count(True)
    check(indices % 3 == 0, f"index count {indices} not divisible by 3")
    referenced = {index(vertices, "triangle") for _ in range(indices)}
    check(len(referenced) >= 3, "no triangles")
    textures = count(True)
    dimensions = []
    for _ in range(textures):
        name = string().replace("\\", "/")
        texture = (path.parent / name).resolve()
        check(texture.is_relative_to(path.parent.resolve()), f"invalid texture path {name}")
        dimensions.append(png_size(texture))

    materials = count(True)
    material_indices = 0
    refs = set()
    for _ in range(materials):
        name = string()
        string()
        floats(11)
        byte()
        floats(5)
        main = index(textures, "base texture", True)
        sphere = index(textures, "sphere texture", True)
        refs.update((main, sphere))
        check(main != -1 or sphere != -1, f"missing texture for {name}")
        byte(3)
        if byte(1):
            byte(9)
        else:
            refs.add(index(textures, "toon texture", True))
        string()
        n = count()
        check(n % 3 == 0, f"material uses {n} indices")
        material_indices += n
    check(material_indices == indices, f"material indices total {material_indices} != {indices}")
    check(refs - {-1} == set(range(textures)), "unreferenced textures")

    bones = count(True)
    check(used_bones.issubset(range(bones)), f"invalid weighted bones {used_bones - set(range(bones))}")
    check(all_bones.issubset(range(-1, bones)), "invalid zero-weight bone ID")
    parents = []
    pivots = []
    for _ in range(bones):
        string(), string()
        pivots.append(floats(3))
        parents.append(index(bones, "parent", True))
        integer()
        flags, = read("H")
        if flags & 1:
            index(bones, "tail", True)
        else:
            floats(3)
        if flags & 0x300:
            index(bones, "append")
            floats(1)
        if flags & 0x400:
            floats(3)
        if flags & 0x800:
            floats(6)
        if flags & 0x2000:
            integer()
        if flags & 0x20:
            index(bones, "IK target")
            count()
            floats(1)
            for _ in range(count()):
                index(bones, "IK link")
                if byte(1):
                    floats(6)
    for bone in range(bones):
        seen = set()
        while bone != -1:
            check(bone not in seen, f"cyclic parent at bone {bone}")
            seen.add(bone)
            bone = parents[bone]

    morphs = count(True)
    moved = set()
    controls = {"SkirtWide", "SkirtFront", "HairOut", "HairBack", "HairLift"}
    sliders = {}
    for _ in range(morphs):
        name, english = string(), string()
        panel = byte(4)
        kind = byte(8)
        elements = count()
        if name in controls:
            check(name == english and name not in sliders, f"duplicate or mismatched name: {name}")
            check(kind == 1 and panel == 4 and elements, f"bad clearance morph: {name}")
            sliders[name] = set()
        for _ in range(elements):
            if kind == 0:
                index(morphs, "group morph")
                floats(1)
            elif kind == 1:
                v = index(vertices, "vertex morph")
                delta = floats(3)
                if name in controls:
                    check(v not in sliders[name], f"duplicate vertex in {name}")
                    sliders[name].add(v)
                    if name == "SkirtFront":
                        check(delta[2] < 0, "front skirt slider must move toward -Z")
                    if name == "HairLift":
                        check(delta[1] > 0, "hair lift must move toward +Y")
                    if name == "HairBack":
                        check(delta[2] > 0, "rear hair must move toward +Z")
                if any(delta):
                    moved.add(v)
            elif kind == 2:
                index(bones, "bone morph")
                floats(7)
            elif kind < 8:
                index(vertices, "UV morph")
                floats(4)
            else:
                index(materials, "material morph", True)
                byte(1)
                floats(28)
    check(moved & referenced, "no morph affects a visible vertex")
    if require_sliders:
        check(controls == set(sliders), f"missing clearance morphs: {controls - set(sliders)}")
        check(sliders["SkirtFront"] <= sliders["SkirtWide"], "inconsistent skirt controls")
        check(sliders["HairBack"] <= sliders["HairOut"] == sliders["HairLift"], "inconsistent hair controls")
        check(not sliders["SkirtWide"] & sliders["HairOut"], "skirt and hair share vertices")
    nodes = count(True)
    for _ in range(nodes):
        string(), string()
        byte(1)
        for _ in range(count()):
            index(morphs if byte(1) else bones, "display frame")
    bodies = count(not static)
    body_bones = []
    dynamic = set()
    spheres = []
    capsules = []
    for i in range(bodies):
        name = string()
        string()
        body_bones.append(index(bones, "rigid body"))
        group, mask, shape = byte(15), read("H")[0], byte(2)
        size, pos, rot = floats(3), floats(3), floats(3)
        mass, linear, angular, _, _ = floats(5)
        mode = byte(2)
        check(size[0] > 0 and 0 <= linear <= 1 and 0 <= angular <= 1, f"bad body: {name}")
        if mode:
            check(mode == 1 and shape == 0 and mass > 0, f"bad dynamic sphere: {name}")
            dynamic.add(i)
            spheres.append((name, group, mask, pos, size[0]))
        elif shape == 2:
            pitch, yaw, roll = rot
            check(yaw == 0 and size[1] > 0, f"bad capsule: {name}")
            axis = (-math.sin(roll)*math.cos(pitch), math.cos(roll)*math.cos(pitch), math.sin(pitch))
            capsules.append((name, group, mask, pos, size, axis))
        else:
            check(mask == 0, f"colliding anchor: {name}")
    for name, group, mask, pos, radius in spheres:
        for other, g, bits, center, size, axis in capsules:
            if mask & (1 << g) and bits & (1 << group):
                half = size[1] / 2
                t = sum((p-c)*v for p, c, v in zip(pos, center, axis))
                closest = [c + min(half, max(-half, t))*v for c, v in zip(center, axis)]
                check(math.dist(pos, closest) >= radius + size[0], f"overlap: {name}, {other}")
    check(len({body_bones[i] for i in dynamic}) == len(dynamic), "multiple drivers for one bone")
    joints = count(not static)
    links = {}
    for _ in range(joints):
        name = string()
        string()
        byte(0)
        a = index(bodies, "first joint body")
        b = index(bodies, "second joint body")
        check(b in dynamic and b not in links and a != b, f"bad joint: {name}")
        links[b] = a
        check(body_bones[a] == parents[body_bones[b]], f"wrong parent: {name}")
        check(floats(3) == pivots[body_bones[b]], f"wrong pivot: {name}")
        floats(3)
        lower, upper = floats(3), floats(3)
        check(lower == upper and all(abs(t) < 1e-4 for t in lower), f"free translation: {name}")
        lo, hi = floats(3), floats(3)
        check(all(-math.pi <= x <= 0 <= y <= math.pi for x, y in zip(lo, hi)), f"bad limit: {name}")
        floats(3)
        check(min(floats(3)) > 0, f"missing angular spring: {name}")
    # The bone hierarchy was checked for cycles above and each link follows
    # a direct parent, so every connected dynamic chain ends in a static body.
    check(dynamic == set(links), f"unanchored bodies: {dynamic - set(links)}")
    check(not static or bodies == joints == 0, "physics present in static export")
    check(not src.read(1), "unexpected trailing data")
    print(f"PASS {path}: {vertices} vertices ({len(referenced)} used), {indices//3} triangles, "
          f"{materials} materials, {textures} textures {dimensions}, {bones} bones "
          f"({len(used_bones)} weighted), {morphs} morphs ({len(moved)} affected vertices), "
          f"{nodes} frames, {bodies} bodies, {joints} joints")
    print(f"  XYZ ranges {[(round(lo, 4), round(hi, 4)) for lo, hi in bounds]}, "
          f"max weight sum error {max_weight_error:.3g}, non-unit normals {bad_normals}")
    if "1x1" in dimensions:
        print("  WARNING: 1x1 PNG detected, possible missing texture fallback")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--static", action="store_true", help="expect Import physics to be off")
    parser.add_argument("--sliders", action="store_true", help="expect all five clearance morphs on the two example outfits")
    parser.add_argument("models", type=Path, nargs="+")
    args = parser.parse_args()
    rc = 0
    for arg in args.models:
        stream = io.BytesIO()
        try:
            stream = io.BytesIO(arg.read_bytes())
            verify(arg, stream, args.static, args.sliders)
        except (OSError, ValueError, struct.error, zlib.error) as exc:
            print(f"FAIL {arg} at {stream.tell()}: {exc}", file=sys.stderr)
            rc = 1
    sys.exit(rc)
